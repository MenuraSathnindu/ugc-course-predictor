"""Assemble the per-year Handbook extractions with the cut-offs.

Run by `python -m ugc_pipeline.handbook` after reading the PDFs. Reads
data/processed/handbook_<yyyy_yyyy>.json and the cut-offs (before the Handbook join) and
writes:

- mappings/course_aliases.csv `course_id` (course identity: ugc_pipeline.course_identity)
  and mappings/university_aliases.csv `university_id`. Re-running ingest_reference
  rewrites those files without the ids; run the Handbook step again afterwards.
- data/reference/unicodes.csv: one row per Uni-Code per readable Handbook.
- data/reference/course_stream.csv: eligible streams per course code, from the newest
  Handbook read.
- data/reports/handbook_todo.md, rename_candidates.md, edd_check.md.

Handbook names are matched to cut-off names through the alias tables only, ignoring
case, spaces and punctuation. Names that do not match are listed for a human, never
fuzzy-matched.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ugc_pipeline.build_dataset import (
    MAPPINGS_DIR,
    SOURCES_JSON,
    UNICODES_CSV,
    JoinProblem,
    attach_handbook,
    load_base,
    stream_quota_map,
)
from ugc_pipeline.course_identity import IdentityResult, assign_course_ids, slug, year_start
from ugc_pipeline.extract_pdf import PROCESSED_DIR, REPORTS_DIR
from ugc_pipeline.handbook import HandbookYear, Todo
from ugc_pipeline.reference import REPO_ROOT, load_districts

REFERENCE_DIR = REPO_ROOT / "data" / "reference"
COURSE_STREAM_CSV = REFERENCE_DIR / "course_stream.csv"
UNICODE_COLUMNS = [
    "academic_year",
    "uni_code",
    "course_raw",
    "university_raw",
    "course_id",
    "university_id",
    "course_proposed_intake",
    "intake_source",
    "media",
    "media_source",
    "aptitude_test",
    "has_history",
    "source_page",
]
STREAM_CODES = ["ARTS", "COMMERCE", "BIO", "PHYS", "ET", "BST", "OTHER"]
STREAM_COLUMNS = [
    "course_code",
    "course_id",
    "stream",
    "rule_note",
    "has_subject_prerequisite",
    "clause",
    "source_page",
    "eligibility_uncertain",
]


def name_key(text: str) -> str:
    """Case, spaces and punctuation ignored; '&' and 'AND' stay different."""
    return re.sub(r"[^0-9a-z&]", "", text.casefold())


@dataclass
class NameLookup:
    """Printed name -> canonical name, through an alias table; None when not unique."""

    table: dict[str, set[str]]

    @classmethod
    def from_pairs(cls, pairs: list[tuple[str, str]]) -> NameLookup:
        table: dict[str, set[str]] = defaultdict(set)
        for alias, canonical in pairs:
            table[name_key(alias)].add(canonical)
            table[name_key(canonical)].add(canonical)
        return cls(dict(table))

    def get(self, printed: str) -> str | None:
        found = self.table.get(name_key(printed), set())
        return next(iter(found)) if len(found) == 1 else None


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False)


def _write_csv(frame: pd.DataFrame, path: Path) -> None:
    frame.to_csv(path, index=False, lineterminator="\n", encoding="utf-8")


def _write_md(path: Path, lines: list[str]) -> None:
    path.write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8", newline="\n")


def _insert_after(frame: pd.DataFrame, after: str, column: str, values: pd.Series) -> pd.DataFrame:
    frame = frame.drop(columns=[column], errors="ignore")
    frame.insert(frame.columns.get_loc(after) + 1, column, values)
    return frame


def _handbook_course_aliases(
    path: Path, canonical: set[str]
) -> dict[tuple[str, str], tuple[str, str]]:
    """(academic_year, uni_code) -> (printed course, canonical course) for Handbook rows
    whose name key is ambiguous (mappings/handbook_course_aliases.csv)."""
    if not path.exists():
        return {}
    table = _read_csv(path)
    if unknown := sorted(set(table["course_name_en"]) - canonical):
        raise ValueError(f"handbook_course_aliases.csv: not a canonical course: {unknown}")
    if table.duplicated(["academic_year", "uni_code"]).any():
        raise ValueError("handbook_course_aliases.csv: duplicate (academic_year, uni_code)")
    return {
        (r["academic_year"], r["uni_code"]): (r["course_raw"], r["course_name_en"])
        for r in table.to_dict("records")
    }


def _handbook_course(
    year: str,
    uni_code: str,
    printed: str,
    explicit: dict[tuple[str, str], tuple[str, str]],
    split_handbook: dict[str, str],
    courses: NameLookup,
) -> str | None:
    if (year, uni_code) in explicit:
        raw, canonical = explicit[(year, uni_code)]
        if " ".join(printed.split()) != " ".join(raw.split()):
            raise ValueError(f"handbook_course_aliases.csv {year} {uni_code}: printed {printed!r}")
        return canonical
    if name_key(printed) in split_handbook:
        return None
    return courses.get(printed)


def load_years(processed_dir: Path = PROCESSED_DIR) -> list[HandbookYear]:
    paths = sorted(processed_dir.glob("handbook_*.json"))
    return [HandbookYear.from_json(p.read_text(encoding="utf-8")) for p in paths]


def assemble(
    processed_dir: Path = PROCESSED_DIR,
    reference_dir: Path = REFERENCE_DIR,
    reports_dir: Path = REPORTS_DIR,
    mappings_dir: Path = MAPPINGS_DIR,
) -> None:
    years = load_years(processed_dir)
    if not years:
        raise SystemExit("no data/processed/handbook_*.json: run ugc_pipeline.handbook first")
    base, _ = load_base(processed_dir)
    course_aliases = _read_csv(mappings_dir / "course_aliases.csv")
    university_aliases = _read_csv(mappings_dir / "university_aliases.csv")
    split = _read_csv(mappings_dir / "stream_quota.csv")
    merges_csv = mappings_dir / "course_merges.csv"
    manual = (
        [tuple(r) for r in _read_csv(merges_csv)[["a", "b", "note"]].itertuples(index=False)]
        if merges_csv.exists()
        else []
    )

    courses = NameLookup.from_pairs(
        list(zip(course_aliases["alias"], course_aliases["course_name_en"], strict=True))
    )
    universities = NameLookup.from_pairs(
        list(
            zip(university_aliases["alias"], university_aliases["university_name_en"], strict=True)
        )
    )
    handbook_aliases = _handbook_course_aliases(
        mappings_dir / "handbook_course_aliases.csv", set(course_aliases["course_name_en"])
    )
    split_handbook = {
        name_key(name): course_id
        for name, course_id in zip(
            split["base_handbook_course"], split["base_course_id"], strict=True
        )
    }

    rows = [
        {
            "academic_year": y.academic_year,
            "uni_code": r.uni_code,
            "course_raw": r.course_raw,
            "university_raw": r.university_raw,
            "course": _handbook_course(
                y.academic_year, r.uni_code, r.course_raw, handbook_aliases, split_handbook, courses
            ),
            "university": universities.get(r.university_raw),
            "course_proposed_intake": y.intakes.get(r.uni_code[:3]),
            "intake_source": y.intake_sources.get(r.uni_code[:3]),
            "media": y.media.get(r.uni_code[:3]),
            "media_source": y.media_sources.get(r.uni_code[:3]),
            "aptitude_test": r.uni_code in y.aptitude,
            "source_page": r.page,
        }
        for y in years
        for r in y.unicodes
    ]
    handbook = pd.DataFrame(rows)

    identity = assign_course_ids(
        base,
        handbook[["academic_year", "uni_code", "course", "university"]],
        [y.academic_year for y in years],
        split_base=dict(zip(split["course"], split["base_course_id"], strict=True)),
        manual=manual,
    )
    university_ids = {name: slug(name) for name in university_aliases["university_name_en"]}
    handbook["course_id"] = [
        split_handbook.get(name_key(raw)) or identity.course_ids.get(course)
        for raw, course in zip(handbook["course_raw"], handbook["course"], strict=True)
    ]
    handbook["university_id"] = handbook["university"].map(university_ids)

    _write_csv(
        _insert_after(
            course_aliases,
            "course_name_en",
            "course_id",
            course_aliases["course_name_en"].map(identity.course_ids).fillna(""),
        ),
        mappings_dir / "course_aliases.csv",
    )
    _write_csv(
        _insert_after(
            university_aliases,
            "university_name_en",
            "university_id",
            university_aliases["university_name_en"].map(university_ids),
        ),
        mappings_dir / "university_aliases.csv",
    )
    if not merges_csv.exists():
        _write_csv(pd.DataFrame(columns=["a", "b", "note"]), merges_csv)

    joined, problems = attach_handbook(
        base,
        handbook[["academic_year", "uni_code", "course_id", "university_id"]],
        identity.course_ids,
        university_ids,
        stream_quota_map(mappings_dir),
    )
    first_year = (
        joined.dropna(subset=["course_id", "university_id"])
        .assign(_y=lambda f: f["academic_year"].map(year_start))
        .groupby(["course_id", "university_id"])["_y"]
        .min()
        .to_dict()
    )
    handbook["has_history"] = [
        None
        if pd.isna(cid) or pd.isna(uid)
        else (first_year.get((cid, uid), 9999) < year_start(year))
        for cid, uid, year in zip(
            handbook["course_id"], handbook["university_id"], handbook["academic_year"], strict=True
        )
    ]
    unicodes = handbook[UNICODE_COLUMNS].sort_values(["academic_year", "uni_code"])
    unicodes["course_proposed_intake"] = unicodes["course_proposed_intake"].astype("Int64")
    _write_csv(unicodes, reference_dir / UNICODES_CSV.name)

    latest = max(years, key=lambda y: year_start(y.academic_year))
    uncertain_csv = mappings_dir / "eligibility_uncertain.csv"
    uncertain = set(_read_csv(uncertain_csv)["course_code"]) if uncertain_csv.exists() else set()
    decisions_csv = mappings_dir / "course_stream_decisions.csv"
    decisions = _read_csv(decisions_csv) if decisions_csv.exists() else pd.DataFrame()
    _write_course_stream(
        latest, unicodes, reference_dir / COURSE_STREAM_CSV.name, uncertain, decisions
    )
    _write_md(reports_dir / "edd_check.md", edd_report(latest))
    matched_codes = set(zip(joined["academic_year"], joined["uni_code"].fillna(""), strict=True))
    _write_md(
        reports_dir / "handbook_todo.md",
        todo_report(years, handbook, problems, matched_codes, base),
    )
    _write_md(reports_dir / "rename_candidates.md", rename_report(identity))
    print(
        f"unicodes.csv: {len(unicodes)} rows ({len(years)} Handbooks); "
        f"{len(identity.merges)} evidence merges, {len(identity.candidates)} rename candidates; "
        f"{len(problems)} cut-off columns without a Uni-Code in Handbook years"
    )


def _write_course_stream(
    latest: HandbookYear,
    unicodes: pd.DataFrame,
    path: Path,
    uncertain: set[str],
    decisions: pd.DataFrame,
) -> None:
    """Eligible streams per course code. `eligibility_uncertain` marks codes whose streams
    the maintainer has not settled (mappings/eligibility_uncertain.csv). A row in
    mappings/course_stream_decisions.csv replaces a code's streams, prerequisite flag and
    rule note; the Handbook clause and page are kept."""
    rows = unicodes[unicodes["academic_year"] == latest.academic_year]
    ids: dict[str, set[str]] = defaultdict(set)
    for code, course_id in zip(rows["uni_code"].str[:3], rows["course_id"], strict=True):
        if isinstance(course_id, str):
            ids[code].add(course_id)
    decided = {d["course_code"]: d for d in decisions.to_dict("records")}
    known = {s.course_code for s in latest.streams}
    if missing := sorted(set(decided) - known):
        raise ValueError(f"course_stream_decisions.csv: codes not in the Handbook: {missing}")
    if both := sorted(set(decided) & uncertain):
        raise ValueError(f"codes both decided and uncertain: {both}")
    out: list[dict[str, object]] = []
    done: set[str] = set()
    for s in latest.streams:
        base = {
            "course_code": s.course_code,
            "course_id": "|".join(sorted(ids.get(s.course_code, set()))),
            "clause": s.clause,
            "source_page": s.page,
            "eligibility_uncertain": s.course_code in uncertain,
        }
        d = decided.get(s.course_code)
        if d is None:
            out.append(
                base
                | {
                    "stream": s.stream,
                    "rule_note": s.rule_note,
                    "has_subject_prerequisite": s.has_subject_prerequisite,
                }
            )
            continue
        if s.course_code in done:
            continue
        done.add(s.course_code)
        streams = d["streams"].split()
        if unknown := set(streams) - set(STREAM_CODES):
            raise ValueError(f"course_stream_decisions.csv {s.course_code}: {sorted(unknown)}")
        flag = {"True": True, "False": False}[d["has_subject_prerequisite"]]
        out.extend(
            base | {"stream": st, "rule_note": d["rule_note"], "has_subject_prerequisite": flag}
            for st in streams
        )
    _write_csv(pd.DataFrame(out, columns=STREAM_COLUMNS), path)


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


def _district_key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.casefold())


def edd_report(latest: HandbookYear) -> list[str]:
    districts = {_district_key(d.name_en): d for d in load_districts()}
    edds = sorted((d for d in districts.values() if d.is_edd), key=lambda d: d.name_en)
    printed = {_district_key(n): n for n in latest.edd}
    rows = []
    for key, name in printed.items():
        d = districts.get(key)
        state = "EDD" if d and d.is_edd else ("not EDD in districts.csv" if d else "not found")
        rows.append(f"| {name} | {d.id if d else ''} | {d.name_en if d else ''} | {state} |")
    missing = [d for d in edds if _district_key(d.name_en) not in printed]
    names = ", ".join(d.name_en for d in missing)
    match = len(latest.edd) == 16 and not missing and all(r.endswith("| EDD |") for r in rows)
    return [
        "# Educationally disadvantaged districts: districts.csv vs the Handbook",
        "",
        f"Handbook {latest.academic_year} section 1.1, PDF p.{latest.edd_page} "
        f"(`{latest.pdf}`), read by `ugc_pipeline.handbook`.",
        "",
        f"Result: {'MATCH' if match else 'MISMATCH'} ({len(latest.edd)} districts in the "
        f"Handbook, {len(edds)} with is_edd=true in data/reference/districts.csv).",
        "",
        "| Handbook (printed order) | districts.csv id | districts.csv name | is_edd |",
        "| :--- | :--- | :--- | :--- |",
        *rows,
        "",
        *([f"In districts.csv as EDD but not in the Handbook: {names}."] if missing else []),
    ]


def _scanned_handbooks() -> list[dict]:
    sources = json.loads(SOURCES_JSON.read_text("utf-8"))["sources"]
    return [s for s in sources if s.get("kind") == "handbook" and not s.get("text_layer")]


def todo_report(
    years: list[HandbookYear],
    handbook: pd.DataFrame,
    problems: list[JoinProblem],
    matched_codes: set[tuple[str, str]],
    base: pd.DataFrame,
) -> list[str]:
    latest = max(y.academic_year for y in years)
    lines = [
        "# Handbook: open questions",
        "",
        "Generated by `ugc_pipeline.handbook`; do not edit by hand. Answer here or in the PR;",
        "the answers become alias rows, `mappings/course_merges.csv` rows or code changes.",
        "Nothing below was guessed or fuzzy-matched into the data.",
        "",
        "## Handbooks not read",
        "",
    ]
    for entry in _scanned_handbooks():
        lines.append(
            f"- {entry['academic_year']}: `{Path(entry['path']).name}` is an image-only scan "
            "(no text layer). `uni_code` stays null for this year. Read it by OCR, or by hand?"
        )
    lines += ["", f"## {latest} cut-off columns without exactly one Uni-Code", ""]
    lines += _problem_table(
        [p for p in problems if p.academic_year == latest], handbook, matched_codes, latest
    )
    unmatched = handbook[
        (handbook["academic_year"] == latest)
        & ~handbook.apply(lambda r: (r["academic_year"], r["uni_code"]) in matched_codes, axis=1)
    ]
    lines += [
        "",
        f"## {latest} Uni-Codes with no cut-off column",
        "",
        "Not matched to any cut-off column (a new course, or a name the alias tables do",
        "not know). `has_history` is empty where the names are not in the alias tables.",
        "",
        "| Uni-Code | Handbook course | Handbook university | course_id | university_id |",
        "| :--- | :--- | :--- | :--- | :--- |",
        *[
            f"| {r.uni_code} | {r.course_raw} | {r.university_raw} | {_cell(r.course_id)} | "
            f"{_cell(r.university_id)} |"
            for r in unmatched.itertuples()
        ],
    ]
    lines += ["", "## Questions from reading the Handbooks", ""]
    for y in sorted(years, key=lambda y: y.academic_year, reverse=True):
        lines += [f"### {y.academic_year} (`{y.pdf}`)", ""]
        lines += [f"- p.{t.page}: {t.question}" for t in _sorted(y.todo)] or ["- none"]
        lines.append("")
    earlier = [p for p in problems if p.academic_year != latest]
    lines += [
        "## Earlier Handbook years: cut-off columns without exactly one Uni-Code",
        "",
        "| Year | Cut-off course (printed) | Cut-off university (printed) | Problem |",
        "| :--- | :--- | :--- | :--- |",
        *[
            f"| {p.academic_year} | {p.course_name_raw} | {p.university_raw} | {p.problem} |"
            for p in sorted(earlier, key=lambda p: (p.academic_year, p.course, p.university))
        ],
    ]
    return lines


def _cell(value: object) -> str:
    return "" if value is None or pd.isna(value) else str(value)


def _sorted(todo: list[Todo]) -> list[Todo]:
    return sorted(todo, key=lambda t: (t.page, t.question))


def _problem_table(
    problems: list[JoinProblem],
    handbook: pd.DataFrame,
    matched_codes: set[tuple[str, str]],
    year: str,
) -> list[str]:
    if not problems:
        return ["None."]
    free = handbook[
        (handbook["academic_year"] == year)
        & ~handbook.apply(lambda r: (r["academic_year"], r["uni_code"]) in matched_codes, axis=1)
    ]
    lines = [
        "The cut-off PDF and the Handbook spell these differently; both spellings are given.",
        "The possible Handbook counterpart (same university, or same course) is a suggestion",
        "only and was NOT applied. To accept one, add the Handbook spelling as an alias.",
        "",
        "| Cut-off course (printed) | Cut-off university (printed) | Problem | "
        "Possible Handbook counterpart (not applied) |",
        "| :--- | :--- | :--- | :--- |",
    ]
    for p in sorted(problems, key=lambda p: (p.course, p.university)):
        words = set(re.findall(r"[a-z]+", p.course.casefold())) - {"and", "of", "the"}
        hits = []
        for r in free.itertuples():
            hb_words = set(re.findall(r"[a-z]+", r.course_raw.casefold())) - {"and", "of", "the"}
            same_univ = r.university == p.university
            close = len(words & hb_words) >= max(1, len(words) // 2)
            if (same_univ and close) or (r.course == p.course and pd.isna(r.university)):
                hits.append(f"{r.uni_code} {r.course_raw} / {r.university_raw}")
        lines.append(
            f"| {p.course_name_raw} | {p.university_raw} | {p.problem} | "
            f"{'; '.join(hits) or 'none found'} |"
        )
    return lines


def rename_report(identity: IdentityResult) -> list[str]:
    lines = [
        "# Course rename series",
        "",
        "Generated by `ugc_pipeline.handbook`; do not edit by hand. A `course_id` joins",
        "printed course names into one series only with evidence:",
        "",
        "- (a) the same Uni-Code at the same university in two consecutive readable",
        "  Handbooks, and the names do not conflict (one name's words contain the other's);",
        "- (b) the names differ only in punctuation/spacing or by one character, at the same",
        "  university, with no overlapping years there;",
        "- (manual) a pair approved in `mappings/course_merges.csv`.",
        "",
        "## Merged with evidence",
        "",
        "| Rule | Name | Name | Evidence | course_id |",
        "| :--- | :--- | :--- | :--- | :--- |",
        *[
            f"| {m.rule} | {m.a} | {m.b} | {m.evidence} | {identity.course_ids[m.a]} |"
            for m in identity.merges
        ],
        "",
        "## Candidates: for you to decide (not merged)",
        "",
        "To merge a pair, add `a,b,note` to `mappings/course_merges.csv` and re-run",
        "`uv run python -m ugc_pipeline.handbook --all`.",
        "",
        "| Name | Name | Why it is listed |",
        "| :--- | :--- | :--- |",
        *[f"| {c.a} | {c.b} | {c.reason} |" for c in identity.candidates],
    ]
    if not identity.candidates:
        lines.append("| none | | |")
    return lines
