"""Web data for the app and fixtures for the TypeScript engine.

`uv run python -m ugc_pipeline.export_web` (after `ugc_pipeline.backtest`) writes
web/public/data/{courses,series,districts,universities,streams}.json, all stamped with
params.json's data_version, and web/src/engine/__fixtures__/{walks,estimates}.json:
Python reference results the TS engine must reproduce.

series.json holds every cut-off series (old-syllabus 2019/20 rows dropped, as in the
back-test), so the engine runs the same fallback chain as `backtest.Context`. In a
row's z list a number is a published cut-off, null is NQC and "-" means the series was
not published that year.
"""

from __future__ import annotations

import gzip
import json
import statistics
from collections.abc import Mapping, Sequence
from pathlib import Path

import pandas as pd

from ugc_pipeline.backtest import (
    COURSE_STREAM_CSV,
    DISTRICTS_CSV,
    GH_NODES,
    GH_WEIGHTS,
    GOLDEN_DECIMALS,
    PARAMS_JSON,
    QUOTA_SERIES_CSV,
    Context,
    Dataset,
    EstimatorConfig,
    Pool,
    PoolKey,
    SeriesKey,
    StreamShift,
    _flags_for,
    _hypothetical_keys,
    _interval,
    _spread,
    data_version,
    dumps,
    label_for,
    load_inputs,
    p_admit_shift,
    pools_from_params,
    preference_walk,
    resolve_pool,
    stream_groups,
)
from ugc_pipeline.reference import REPO_ROOT

WEB_DATA_DIR = REPO_ROOT / "web" / "public" / "data"
FIXTURES_DIR = REPO_ROOT / "web" / "src" / "engine" / "__fixtures__"
UNICODES_CSV = REPO_ROOT / "data" / "reference" / "unicodes.csv"

SCHEMA = 1
CURRENT_YEAR = "2025/2026"  # the Handbook year whose Uni-Codes the app offers
MAX_GZIP_BYTES = 1_500_000
MISSING = "-"
ESTIMATE_SAMPLE = 300
WALK_DECIMALS = 9

# Which streams see a course: exactly the streams course_stream.csv allows (split courses:
# stream_quota_series.csv). OTHER is the "other relevant subject combinations" of Handbook
# 2025/26 §2.2.8.2 (PDF p.90): a student whose A/L subjects fit none of the six streams.
# One exception, from the Handbook: a §2.2.8 entry that names no stream ("courses of study for
# which students from different subject streams are eligible", eligibility by subjects only)
# is OTHER-only in course_stream.csv and is shown to every stream (`open_to_all_streams`).
STUDENT_STREAMS = ("ARTS", "COMMERCE", "BIO", "PHYS", "ET", "BST", "OTHER")
OTHER = "OTHER"
STREAM_NAMES = {
    "ARTS": "Arts",
    "COMMERCE": "Commerce",
    "BIO": "Biological Science",
    "PHYS": "Physical Science",
    "ET": "Engineering Technology",
    "BST": "Biosystems Technology",
    "OTHER": "Other subject combination",
}
SERIES_COLUMNS = [
    "course_id",
    "university_id",
    "stream_quota",
    "district_id",
    "stream_group",
    "aptitude",
    "all_island_merit",
    "z",
]

# Three full preference lists for the walk fixture. walk-1 ends with a course the
# student is not eligible for (skipped and flagged); 022R, 027D and 107L are split.
WALK_STUDENTS: tuple[dict[str, object], ...] = (
    {
        "id": "walk-1",
        "district": "colombo",
        "stream": "COMMERCE",
        "medium": "Sinhala",
        "preferences": ["016A", "022R", "018C", "021L", "029W", "019A"],
    },
    {
        "id": "walk-2",
        "district": "monaragala",
        "stream": "BIO",
        "medium": "Tamil",
        "preferences": ["001E", "027D", "107L", "118D", "142F", "006E"],
    },
    {
        "id": "walk-3",
        "district": "kurunegala",
        "stream": "PHYS",
        "medium": "English",
        "preferences": ["008G", "143B", "027D", "118D", "012T", "102A"],
    },
)


def _ordered(streams: Sequence[str]) -> list[str]:
    unknown = set(streams) - set(STUDENT_STREAMS)
    if unknown:
        raise ValueError(f"unknown streams {sorted(unknown)}")
    return sorted(set(streams), key=STUDENT_STREAMS.index)


def _quota(value: object) -> str | None:
    if value is None or value is pd.NA or (isinstance(value, float) and pd.isna(value)):
        return None
    return str(value) or None


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------


def series_document(dataset: Dataset, version: str) -> dict[str, object]:
    years = list(dataset.years)
    rows = []
    for key in sorted(dataset.series, key=SeriesKey.sort_key):
        s = dataset.series[key]
        by_year = {o.year: o for o in s.obs}
        z: list[float | str | None] = []
        for y in years:
            o = by_year.get(y)
            z.append(MISSING if o is None else (o.z if o.status == "VALUE" else None))
        rows.append(
            [
                key.course_id,
                key.university_id,
                key.stream_quota,
                key.district_id,
                s.stream_group,
                s.obs[-1].aptitude,
                s.all_island,
                z,
            ]
        )
    return {
        "schema": SCHEMA,
        "data_version": version,
        "years": years,
        "columns": SERIES_COLUMNS,
        "rows": rows,
    }


def courses_document(
    unicodes: pd.DataFrame,
    course_stream: pd.DataFrame,
    quota_series: pd.DataFrame,
    cutoffs: pd.DataFrame,
    groups: Mapping[tuple[str, str | None], str],
    version: str,
) -> dict[str, object]:
    current = unicodes[unicodes["academic_year"] == CURRENT_YEAR].sort_values("uni_code")
    rows_now = cutoffs[cutoffs["academic_year"] == CURRENT_YEAR]
    out = []
    for r in current.itertuples(index=False):
        code = r.uni_code[:3]
        cs = course_stream[course_stream["course_code"] == code]
        if cs.empty:
            raise ValueError(f"{r.uni_code}: no course_stream row")
        cut = rows_now[rows_now["uni_code"] == r.uni_code]
        if cut.empty:
            raise ValueError(f"{r.uni_code}: no {CURRENT_YEAR} cut-off rows")
        quotas = sorted({_quota(q) for q in cut["stream_quota"]}, key=lambda q: q or "")
        qs = quota_series[quota_series["course_code"] == code]
        open_to_all = False
        if quotas == [None]:
            if not qs.empty:
                raise ValueError(f"{r.uni_code}: split in the Handbook but not in the cut-offs")
            allowed = _ordered(cs["stream"])
            open_to_all = allowed == [OTHER]  # a §2.2.8 entry that names no stream
            if open_to_all and not all(str(c).startswith("2.2.8.") for c in cs["clause"]):
                raise ValueError(f"{r.uni_code}: OTHER-only outside §2.2.8")
            series = [
                {
                    "stream_quota": None,
                    "streams": list(STUDENT_STREAMS) if open_to_all else allowed,
                    "stream_group": groups.get((r.course_id, None), "UNKNOWN"),
                }
            ]
        else:
            if sorted(set(qs["stream_quota"])) != quotas:
                raise ValueError(f"{r.uni_code}: stream_quota series {quotas} not resolved")
            series = [
                {
                    "stream_quota": q,
                    "streams": _ordered(qs.loc[qs["stream_quota"] == q, "stream"]),
                    "stream_group": groups.get((r.course_id, q), "UNKNOWN"),
                }
                for q in quotas
            ]
        intake = str(r.course_proposed_intake)
        out.append(
            {
                "uni_code": r.uni_code,
                "course_code": code,
                "course_id": r.course_id,
                "university_id": r.university_id,
                "course": str(cut["course"].iloc[0]),
                "university": str(cut["university"].iloc[0]),
                "streams": _ordered([s for se in series for s in se["streams"]]),
                "series": series,
                "has_subject_prerequisite": bool((cs["has_subject_prerequisite"] == "True").any()),
                "rule_note": str(cs["rule_note"].iloc[0]),
                "eligibility_uncertain": bool((cs["eligibility_uncertain"] == "True").any()),
                "aptitude_test": r.aptitude_test == "True",
                "all_island_merit": bool(cut["all_island_merit"].astype(bool).any()),
                "media": [m.strip() for m in str(r.media).split(",") if m.strip()],
                "proposed_intake": int(intake) if intake.isdigit() else None,
                "has_history": r.has_history == "True",
                "open_to_all_streams": open_to_all,
                "source": {"academic_year": CURRENT_YEAR, "page": int(r.source_page)},
            }
        )
    return {"schema": SCHEMA, "data_version": version, "courses": out}


def districts_document(districts: pd.DataFrame, version: str) -> dict[str, object]:
    rows = sorted(districts.itertuples(index=False), key=lambda d: int(d.ugc_order))
    return {
        "schema": SCHEMA,
        "data_version": version,
        "districts": [
            {
                "id": d.id,
                "name_en": d.name_en,
                "ugc_order": int(d.ugc_order),
                "is_edd": str(d.is_edd).lower() == "true",
            }
            for d in rows
        ],
    }


def universities_document(cutoffs: pd.DataFrame, version: str) -> dict[str, object]:
    latest = cutoffs.sort_values("academic_year").groupby("university_id")["university"].last()
    return {
        "schema": SCHEMA,
        "data_version": version,
        "universities": [{"id": u, "name_en": str(n)} for u, n in sorted(latest.items())],
    }


def streams_document(version: str) -> dict[str, object]:
    return {
        "schema": SCHEMA,
        "data_version": version,
        "streams": [{"id": s, "name_en": STREAM_NAMES[s]} for s in STUDENT_STREAMS],
    }


# ---------------------------------------------------------------------------
# Python reference for the TS engine (eligibility, course prediction, walk)
# ---------------------------------------------------------------------------


def eligible_series(course: Mapping[str, object], stream: str) -> list[Mapping[str, object]]:
    """Series the student competes in; eligibility-uncertain courses use every series."""
    series: list[Mapping[str, object]] = course["series"]  # type: ignore[assignment]
    if course["eligibility_uncertain"]:
        return list(series)
    return [s for s in series if stream in s["streams"]]  # type: ignore[operator]


class Engine:
    def __init__(
        self,
        ctx: Context,
        cfg: EstimatorConfig,
        pools: Mapping[str, Pool],
        shift: StreamShift | None,
        thresholds: Mapping[str, float],
    ) -> None:
        self.ctx, self.cfg, self.pools, self.shift = ctx, cfg, pools, shift
        self.thresholds = thresholds

    def series_prediction(self, key: SeriesKey, z: float) -> dict[str, object] | None:
        pred = self.ctx.predict(key, self.cfg)
        if pred.estimate is None:
            return None
        apt, _, _, group = _flags_for(self.ctx.past, key)
        level = resolve_pool(self.pools, PoolKey(group, apt, str(pred.confidence)))
        q = self.pools[level].quantiles
        sigma = self.shift.sigma(group) if self.shift else 0.0
        x = z - pred.estimate
        return {
            "stream_quota": key.stream_quota,
            "estimate": pred.estimate,
            "confidence": pred.confidence,
            "method": pred.method,
            "stream_group": group,
            "pool": level,
            "sigma": sigma,
            "x": x,
            "quantiles": q,
            "p": p_admit_shift(x, q, sigma),
        }

    def predict_course(
        self, course: Mapping[str, object], district: str, stream: str, z: float
    ) -> dict[str, object]:
        base = {"uni_code": course["uni_code"]}
        series = eligible_series(course, stream)
        if not series:
            return {**base, "status": "not_eligible"}
        candidates = []
        for s in series:
            key = SeriesKey(
                str(course["course_id"]),
                str(course["university_id"]),
                s["stream_quota"],  # type: ignore[arg-type]
                district,
            )
            c = self.series_prediction(key, z)
            if c is not None:
                candidates.append(c)
        if not candidates:
            return {**base, "status": "no_history"}
        best = candidates[0]
        for c in candidates[1:]:
            if c["p"] > best["p"]:  # type: ignore[operator]
                best = c
        est = float(best["estimate"])  # type: ignore[arg-type]
        return {
            **base,
            "status": "scored",
            "series_used": best["stream_quota"],
            "estimate": est,
            "confidence": best["confidence"],
            "method": best["method"],
            "stream_group": best["stream_group"],
            "pool": best["pool"],
            "sigma": best["sigma"],
            "p": best["p"],
            "label": label_for(float(best["p"]), self.thresholds),  # type: ignore[arg-type]
            "interval80": _interval(est, best["quantiles"], float(best["sigma"]), 0.1, 0.9),  # type: ignore[arg-type]
            "candidates": [{"stream_quota": c["stream_quota"], "p": c["p"]} for c in candidates],
            "_walk": (best["x"], best["quantiles"], best["sigma"]),
        }

    def walk(
        self,
        courses: Mapping[str, Mapping[str, object]],
        student: Mapping[str, object],
        z: float,
    ) -> dict[str, object]:
        prefs: list[str] = student["preferences"]  # type: ignore[assignment]
        district, stream = str(student["district"]), str(student["stream"])
        preds = [self.predict_course(courses[u], district, stream, z) for u in prefs]
        items = [p.pop("_walk", None) for p in preds]
        nodes, weights = ((0.0,), (1.0,)) if self.shift is None else (GH_NODES, GH_WEIGHTS)
        slots, none = preference_walk(items, nodes, weights)  # type: ignore[arg-type]
        return {
            "id": student["id"],
            "student": {
                "district": district,
                "stream": stream,
                "z": z,
                "medium": student["medium"],
            },
            "preferences": prefs,
            "courses": [_rounded(p) for p in preds],
            "slots": [
                {"uni_code": u, "p": None if s is None else round(s, WALK_DECIMALS)}
                for u, s in zip(prefs, slots, strict=True)
            ],
            "none": round(none, WALK_DECIMALS),
            "approximate": True,
        }


def _rounded(pred: Mapping[str, object]) -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in pred.items():
        if k == "_walk":
            continue
        if isinstance(v, float):
            out[k] = round(v, GOLDEN_DECIMALS)
        elif k == "candidates":
            out[k] = [
                {"stream_quota": c["stream_quota"], "p": round(c["p"], GOLDEN_DECIMALS)}
                for c in v  # type: ignore[union-attr]
            ]
        else:
            out[k] = v
    return out


def walks_document(
    engine: Engine, courses: Mapping[str, Mapping[str, object]], version: str
) -> dict[str, object]:
    walks = []
    for student in WALK_STUDENTS:
        # z = median estimate of the list, so the walk has courses on both sides
        prefs: list[str] = student["preferences"]  # type: ignore[assignment]
        first = [
            engine.predict_course(courses[u], str(student["district"]), str(student["stream"]), 0)
            for u in prefs
        ]
        estimates = [float(p["estimate"]) for p in first if p["status"] == "scored"]  # type: ignore[arg-type]
        z = round(statistics.median(estimates), 4)
        walks.append(engine.walk(courses, student, z))
    return {"schema": SCHEMA, "data_version": version, "walks": walks}


def _f3_keys(ctx: Context, cfg: EstimatorConfig) -> list[SeriesKey]:
    """Hypothetical offerings that only the course-family fallback (f3) can estimate."""
    universities = sorted({k.university_id for k in ctx.past.series})
    districts = sorted({k.district_id for k in ctx.past.series})
    by_course: dict[tuple[str, str | None], set[str]] = {}
    for k in ctx.past.series:
        by_course.setdefault((k.course_id, k.stream_quota), set()).add(k.university_id)
    out = []
    for (course, quota), univs in sorted(
        by_course.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")
    ):
        missing = [u for u in universities if u not in univs]
        if not missing:
            continue
        for d in districts:
            key = SeriesKey(course, missing[0], quota, d)
            if ctx.predict(key, cfg).method == "f3":
                out.append(key)
                break
    return out


def estimates_document(engine: Engine, version: str) -> dict[str, object]:
    ctx, cfg = engine.ctx, engine.cfg
    keys = sorted(ctx.past.series, key=SeriesKey.sort_key)
    own, fallback = [], []
    for k in keys:
        (own if ctx.predict(k, cfg).method == "own" else fallback).append(k)
    hypothetical = sorted(
        set(_hypothetical_keys(ctx.past)) | set(_f3_keys(ctx, cfg)), key=SeriesKey.sort_key
    )
    chosen = _spread(own, ESTIMATE_SAMPLE) + fallback + hypothetical
    rows = []
    for k in chosen:
        pred = ctx.predict(k, cfg)
        row: dict[str, object] = {
            "key": k.to_json(),
            "estimate": None if pred.estimate is None else round(pred.estimate, GOLDEN_DECIMALS),
            "confidence": pred.confidence,
            "method": pred.method,
            "own_years": pred.own_years,
        }
        if pred.estimate is not None:
            apt, _, _, group = _flags_for(ctx.past, k)
            row["pool"] = resolve_pool(engine.pools, PoolKey(group, apt, str(pred.confidence)))
            row["sigma"] = engine.shift.sigma(group) if engine.shift else 0.0
        rows.append(row)
    missing = SeriesKey("no-such-course", "no-such-university", None, "colombo")
    rows.append(
        {
            "key": missing.to_json(),
            "estimate": None,
            "confidence": None,
            "method": None,
            "own_years": 0,
        }
    )
    return {
        "schema": SCHEMA,
        "data_version": version,
        "target_year": ctx.before,
        "university_offsets": {
            u: round(o, GOLDEN_DECIMALS) for u, o in ctx.university_offsets().items()
        },
        "estimates": rows,
    }


# ---------------------------------------------------------------------------
# I/O
# ---------------------------------------------------------------------------


def build_web_data() -> dict[Path, str]:
    params = json.loads(PARAMS_JSON.read_text(encoding="utf-8"))
    inputs = load_inputs()
    version = data_version(inputs.cutoffs)
    if version != params["data_version"]:
        raise ValueError("params.json is from other data: run `python -m ugc_pipeline.backtest`")
    course_stream = pd.read_csv(COURSE_STREAM_CSV, dtype=str, keep_default_na=False)
    quota_series = pd.read_csv(QUOTA_SERIES_CSV, dtype=str, keep_default_na=False)
    unicodes = pd.read_csv(UNICODES_CSV, dtype=str, keep_default_na=False)
    districts = pd.read_csv(DISTRICTS_CSV, dtype=str)
    groups = stream_groups(course_stream, quota_series)
    courses = courses_document(
        unicodes, course_stream, quota_series, inputs.cutoffs, groups, version
    )
    engine = Engine(
        Context(inputs.dataset, before=str(params["target_year"])),
        EstimatorConfig.from_json(params["estimator"]),
        pools_from_params(params),
        StreamShift.from_params(params),
        params["label_thresholds"],
    )
    by_code = {c["uni_code"]: c for c in courses["courses"]}  # type: ignore[union-attr]
    return {
        WEB_DATA_DIR / "courses.json": dumps(courses),
        WEB_DATA_DIR / "series.json": _compact(series_document(inputs.dataset, version)),
        WEB_DATA_DIR / "districts.json": dumps(districts_document(districts, version)),
        WEB_DATA_DIR / "universities.json": dumps(universities_document(inputs.cutoffs, version)),
        WEB_DATA_DIR / "streams.json": dumps(streams_document(version)),
        FIXTURES_DIR / "walks.json": dumps(walks_document(engine, by_code, version)),
        FIXTURES_DIR / "estimates.json": dumps(estimates_document(engine, version)),
    }


def _compact(doc: Mapping[str, object]) -> str:
    """One series row per line: small, and diffs stay readable."""
    head = {k: v for k, v in doc.items() if k != "rows"}
    lines = [json.dumps(r, ensure_ascii=False, separators=(",", ":")) for r in doc["rows"]]  # type: ignore[union-attr]
    text = json.dumps(head, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return text[:-1] + ',"rows":[\n' + ",\n".join(lines) + "\n]}\n"


def main() -> None:
    files = build_web_data()
    for path, text in files.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    sizes = []
    for name in ("courses", "series", "districts", "universities", "streams", "params"):
        raw = (WEB_DATA_DIR / f"{name}.json").read_bytes()
        sizes.append((name, len(raw), len(gzip.compress(raw, 9))))
        print(f"{name}.json: {len(raw) / 1024:.0f} KiB, gzip {sizes[-1][2] / 1024:.0f} KiB")
    total = sum(s[2] for s in sizes)
    print(f"total gzip: {total / 1024:.0f} KiB (budget {MAX_GZIP_BYTES / 1024:.0f} KiB)")


if __name__ == "__main__":
    main()
