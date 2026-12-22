"""Build the merged cut-off dataset the app uses.

    uv run python -m ugc_pipeline.build_dataset

data/processed/cutoffs.parquet =
    reference rows (cutoffs_reference.parquet)
  + our extracted years that the reference lacks (e.g. 2017/18, 2020/21 old syllabus)
  - reference cells replaced by PDF-confirmed overrides (overrides_<year>.parquet).

Every row keeps `source`, so each row's origin stays visible. Rows are then joined with
the Handbook tables (`ugc_pipeline.handbook`): `course_id` and `university_id` from the
alias tables, `uni_code` from data/reference/unicodes.csv on (academic_year, course_id,
university_id), and `stream_quota` for stream-split columns from mappings/stream_quota.csv.
A cut-off series is keyed on (uni_code, stream_quota, district_id). Also writes
data/reports/coverage.md with the final row counts per year and syllabus.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from ugc_pipeline.extract_pdf import PROCESSED_DIR, RAW_DIR, REPORTS_DIR
from ugc_pipeline.ingest_reference import CUTOFF_SCHEMA, OUTPUT_COLUMNS
from ugc_pipeline.ingest_reference import OUTPUT_PARQUET as REFERENCE_PARQUET
from ugc_pipeline.reference import REPO_ROOT
from ugc_pipeline.stream_quota import write_series

CUTOFFS_PARQUET = PROCESSED_DIR / "cutoffs.parquet"
MAPPINGS_DIR = REPO_ROOT / "mappings"
UNICODES_CSV = REPO_ROOT / "data" / "reference" / "unicodes.csv"
HANDBOOK_COLUMNS = ["course_id", "university_id", "stream_quota"]
MERGED_COLUMNS = [
    *OUTPUT_COLUMNS[: OUTPUT_COLUMNS.index("uni_code") + 1],
    *HANDBOOK_COLUMNS,
    *OUTPUT_COLUMNS[OUTPUT_COLUMNS.index("uni_code") + 1 :],
]
STREAM_QUOTAS = ["ARTS", "COMMERCE", "BIO", "PHYS", "OTHER", "ANY", "BIO+PHYS"]
MERGED_SCHEMA = pa.DataFrameSchema(
    {
        **{
            name: CUTOFF_SCHEMA.columns[name]
            for name in OUTPUT_COLUMNS[: OUTPUT_COLUMNS.index("uni_code")]
        },
        "uni_code": pa.Column(
            str, pa.Check.str_matches(r"^\d{3}[A-Z]$"), nullable=True, coerce=True
        ),
        "course_id": pa.Column(str, nullable=True, coerce=True),
        "university_id": pa.Column(str, nullable=True, coerce=True),
        "stream_quota": pa.Column(str, pa.Check.isin(STREAM_QUOTAS), nullable=True, coerce=True),
        **{
            name: CUTOFF_SCHEMA.columns[name]
            for name in OUTPUT_COLUMNS[OUTPUT_COLUMNS.index("uni_code") + 1 :]
        },
    },
    checks=CUTOFF_SCHEMA.checks,
    strict=True,
    ordered=True,
    unique=CUTOFF_SCHEMA.unique,
)
COVERAGE_MD = REPORTS_DIR / "coverage.md"
SOURCES_JSON = REPO_ROOT / "data" / "sources.json"
KEYS = ["academic_year", "syllabus", "course", "university", "district_id"]
SYLLABUS_ORDER = {"combined": 0, "old": 1, "new": 2}


def _key_tuples(df: pd.DataFrame) -> pd.Series:
    return df[KEYS].apply(tuple, axis=1)


def build_cutoffs(
    reference: pd.DataFrame,
    extra: list[pd.DataFrame],
    overrides: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Merge reference rows, extra (year, syllabus) tables and confirmed overrides."""
    reference_tables = set(zip(reference["academic_year"], reference["syllabus"], strict=True))
    for frame in extra:
        overlap = set(zip(frame["academic_year"], frame["syllabus"], strict=True))
        overlap &= reference_tables
        if overlap:
            raise ValueError(f"extra rows for {sorted(overlap)} are already in the reference")

    merged = reference.copy()
    if overrides is not None and len(overrides):
        reference_keys = _key_tuples(merged)
        override_keys = _key_tuples(overrides)
        missing = override_keys[~override_keys.isin(set(reference_keys))]
        if len(missing):
            raise ValueError(f"override cells not in the reference: {missing.tolist()[:5]}")
        merged = merged[~reference_keys.isin(set(override_keys))]
        merged = pd.concat([merged, overrides[OUTPUT_COLUMNS]], ignore_index=True)

    merged = pd.concat([merged, *[f[OUTPUT_COLUMNS] for f in extra]], ignore_index=True)
    merged["uni_code"] = merged["uni_code"].astype(object)
    order = merged.assign(
        _year=merged["academic_year"].str[:4].astype(int),
        _syllabus=merged["syllabus"].map(SYLLABUS_ORDER),
    ).sort_values(["_year", "_syllabus"], kind="stable")
    merged = order[OUTPUT_COLUMNS].reset_index(drop=True)
    CUTOFF_SCHEMA.validate(merged)
    return merged


# ---------------------------------------------------------------------------
# Handbook join
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class JoinProblem:
    academic_year: str
    course: str
    university: str
    problem: str
    course_name_raw: str = ""
    university_raw: str = ""


def attach_handbook(
    cutoffs: pd.DataFrame,
    unicodes: pd.DataFrame,
    course_ids: dict[str, str],
    university_ids: dict[str, str],
    stream_quota: dict[str, str],
) -> tuple[pd.DataFrame, list[JoinProblem]]:
    """Add course_id, university_id and stream_quota; fill uni_code from the Handbook.

    A (year, course, university) pair takes the Uni-Code listed for its (year, course_id,
    university_id), only when exactly one is listed. Years without a Handbook keep
    uni_code null and are not problems."""
    out = cutoffs.copy()
    out["course_id"] = out["course"].map(course_ids)
    out["university_id"] = out["university"].map(university_ids)
    out["stream_quota"] = out["course"].map(stream_quota)
    for column in HANDBOOK_COLUMNS:
        out[column] = out[column].astype(object).where(out[column].notna(), None)
    codes: dict[tuple[str, str, str], list[str]] = {}
    listed = unicodes.dropna(subset=["course_id", "university_id"])
    for key, group in listed.groupby(["academic_year", "course_id", "university_id"]):
        codes[key] = sorted(group["uni_code"])  # type: ignore[index]
    years = set(unicodes["academic_year"])
    problems: list[JoinProblem] = []
    filled: dict[tuple[str, str, str], str] = {}
    pairs = out.drop_duplicates(["academic_year", "course", "university"])
    for row in pairs.itertuples(index=False):
        if row.academic_year not in years:
            continue
        found = codes.get((row.academic_year, row.course_id, row.university_id), [])
        if len(found) == 1:
            filled[(row.academic_year, row.course, row.university)] = found[0]
            continue
        problems.append(
            JoinProblem(
                row.academic_year,
                row.course,
                row.university,
                "unmatched" if not found else f"ambiguous: {', '.join(found)}",
                row.course_name_raw,
                row.university_raw,
            )
        )
    keys = list(zip(out["academic_year"], out["course"], out["university"], strict=True))
    out["uni_code"] = pd.Series([filled.get(k) for k in keys], index=out.index, dtype=object)
    return out[MERGED_COLUMNS], problems


def course_id_map(mappings_dir: Path = MAPPINGS_DIR) -> dict[str, str]:
    aliases = pd.read_csv(mappings_dir / "course_aliases.csv", dtype=str, keep_default_na=False)
    if "course_id" not in aliases:
        return {}
    pairs = aliases[aliases["course_id"] != ""][["course_name_en", "course_id"]]
    return dict(pairs.drop_duplicates().itertuples(index=False, name=None))


def university_id_map(mappings_dir: Path = MAPPINGS_DIR) -> dict[str, str]:
    aliases = pd.read_csv(mappings_dir / "university_aliases.csv", dtype=str, keep_default_na=False)
    if "university_id" not in aliases:
        return {}
    pairs = aliases[aliases["university_id"] != ""][["university_name_en", "university_id"]]
    return dict(pairs.drop_duplicates().itertuples(index=False, name=None))


def stream_quota_map(mappings_dir: Path = MAPPINGS_DIR) -> dict[str, str]:
    path = mappings_dir / "stream_quota.csv"
    if not path.exists():
        return {}
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return dict(zip(table["course"], table["stream_quota"], strict=True))


def load_unicodes(path: Path = UNICODES_CSV) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame(columns=["academic_year", "uni_code", "course_id", "university_id"])
    table = pd.read_csv(path, dtype=str, keep_default_na=False)
    return table.replace("", None)


# ---------------------------------------------------------------------------
# Coverage report
# ---------------------------------------------------------------------------


def _origin(source: str) -> str:
    return "our PDF extraction" if source.startswith("ugc-pdf:") else "reference dataset"


def coverage_markdown(cutoffs: pd.DataFrame, notes: list[str]) -> str:
    lines = [
        "# Coverage of data/processed/cutoffs.parquet",
        "",
        "Generated by `ugc_pipeline.build_dataset`; do not edit by hand. The reference",
        "dataset is credited in DATA_NOTICE.md; official PDFs are listed in",
        "data/sources.json.",
        "",
        "| Academic year | Syllabus | Course-university pairs | Rows | VALUE | NQC "
        "| NOT_OFFERED | Source |",
        "| :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]
    for (year, syllabus), group in cutoffs.groupby(["academic_year", "syllabus"], sort=False):
        origins = group["source"].map(_origin).value_counts()
        source = "; ".join(f"{name} ({count:,} rows)" for name, count in origins.items())
        status = group["status"].value_counts()
        lines.append(
            f"| {year} | {syllabus} | {group.groupby(['course', 'university']).ngroups} | "
            f"{len(group):,} | {status.get('VALUE', 0):,} | {status.get('NQC', 0):,} | "
            f"{status.get('NOT_OFFERED', 0):,} | {source} |"
        )
    status = cutoffs["status"].value_counts()
    lines += [
        "",
        f"Totals: {len(cutoffs):,} rows ({status.get('VALUE', 0):,} VALUE, "
        f"{status.get('NQC', 0):,} NQC, {status.get('NOT_OFFERED', 0):,} NOT_OFFERED).",
        "",
        "## Notes",
        "",
        *[f"- {note}" for note in notes],
        "",
    ]
    return "\n".join(lines)


def _coverage_notes(cutoffs: pd.DataFrame, overrides: pd.DataFrame, raw_dir: Path) -> list[str]:
    years = set(cutoffs["academic_year"])
    notes: list[str] = []
    if "2017/2018" not in years:
        sources = json.loads(SOURCES_JSON.read_text("utf-8")) if SOURCES_JSON.exists() else {}
        tried = [n for n in sources.get("not_found", []) if n.get("academic_year") == "2017/2018"]
        detail = f" (tried {tried[0]['url_tried']}: {tried[0]['result']})" if tried else ""
        notes.append(f"2017/2018 is missing: no official PDF in data/raw/2017_2018/ yet{detail}.")
    sources = json.loads(SOURCES_JSON.read_text("utf-8")) if SOURCES_JSON.exists() else {}
    ours = cutoffs[cutoffs["source"].str.startswith("ugc-pdf:")]
    for entry in sources.get("sources", []):
        if entry["academic_year"] in set(ours["academic_year"]):
            notes.append(
                f"{entry['academic_year']} comes from our extraction of "
                f"`{Path(entry['path']).name}` (origin: {entry['origin']}; sha256 "
                f"`{entry['sha256'][:12]}...`; every cell cross-checked with camelot, see "
                f"crosscheck_{entry['academic_year'].replace('/', '_')}.md)."
            )
    old_dir = raw_dir / "2020_2021_old"
    if not old_dir.is_dir() or not any(old_dir.glob("*.pdf")):
        notes.append(
            "2020/2021: no separate old-syllabus 2020/21 table found "
            "(data/raw/2020_2021_old/ is empty or missing); only the new syllabus is covered."
        )
    notes.append("2019/2020 has separate old- and new-syllabus tables; they are never mixed.")
    notes.append(
        f"Reference cells replaced by PDF-confirmed overrides: {len(overrides)} (see overrides.md)."
    )
    notes.append(
        "2023/2024-2025/2026 were re-extracted from the official PDFs and reconciled with "
        "the reference cell by cell (see reconcile_<year>.md)."
    )
    notes.extend(_handbook_notes(cutoffs))
    return notes


def _handbook_notes(cutoffs: pd.DataFrame) -> list[str]:
    sources = json.loads(SOURCES_JSON.read_text("utf-8")) if SOURCES_JSON.exists() else {}
    handbooks = [s for s in sources.get("sources", []) if s.get("kind") == "handbook"]
    if not handbooks:
        return ["`uni_code` is null: no UGC Student Handbook is recorded in data/sources.json."]
    lines = []
    for entry in sorted(handbooks, key=lambda e: e["academic_year"]):
        year = entry["academic_year"]
        rows = cutoffs[cutoffs["academic_year"] == year]
        pairs = rows.drop_duplicates(["syllabus", "course", "university"])
        if not entry.get("text_layer"):
            state = "found, image-only scan (no text layer); not read, `uni_code` null"
        elif pairs["uni_code"].notna().any():
            state = (
                f"read; `uni_code` filled for {pairs['uni_code'].notna().sum()} of "
                f"{len(pairs)} cut-off columns (any others are listed in handbook_todo.md)"
            )
        else:
            state = "read; no cut-off columns matched"
        lines.append(f"UGC Student Handbook {year} (English, data/sources.json): {state}.")
    return lines


def _extracted_tables(processed_dir: Path) -> list[pd.DataFrame]:
    return [pd.read_parquet(p) for p in sorted(processed_dir.glob("cutoffs_extracted_*.parquet"))]


def load_base(processed_dir: Path = PROCESSED_DIR) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The merged cut-offs before the Handbook join, and the overrides applied."""
    reference = pd.read_parquet(REFERENCE_PARQUET)
    reference_tables = set(zip(reference["academic_year"], reference["syllabus"], strict=True))
    extra = [
        frame
        for frame in _extracted_tables(processed_dir)
        if not set(zip(frame["academic_year"], frame["syllabus"], strict=True)) & reference_tables
    ]
    override_files = sorted(processed_dir.glob("overrides_*.parquet"))
    overrides = (
        pd.concat([pd.read_parquet(p) for p in override_files], ignore_index=True)
        if override_files
        else pd.DataFrame(columns=OUTPUT_COLUMNS)
    )
    return build_cutoffs(reference, extra=extra, overrides=overrides), overrides


def run(
    processed_dir: Path = PROCESSED_DIR,
    reports_dir: Path = REPORTS_DIR,
    raw_dir: Path = RAW_DIR,
) -> pd.DataFrame:
    base, overrides = load_base(processed_dir)
    cutoffs, _ = attach_handbook(
        base, load_unicodes(), course_id_map(), university_id_map(), stream_quota_map()
    )
    MERGED_SCHEMA.validate(cutoffs)
    cutoffs.to_parquet(processed_dir / CUTOFFS_PARQUET.name, index=False)
    (reports_dir / COVERAGE_MD.name).write_text(
        coverage_markdown(cutoffs, _coverage_notes(cutoffs, overrides, raw_dir)),
        encoding="utf-8",
        newline="\n",
    )
    return cutoffs


def main() -> None:
    cutoffs = run()
    write_series(cutoffs)
    print(
        f"{len(cutoffs):,} rows, years {sorted(cutoffs['academic_year'].unique())} "
        f"-> {CUTOFFS_PARQUET.relative_to(REPO_ROOT)}"
    )


if __name__ == "__main__":
    main()
