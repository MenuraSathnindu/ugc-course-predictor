"""Import the madukamalruk/sri-lanka-ugc-cutoffs-dataset reference dataset.

Reads the dataset's long-format CSV (one row per course x university x district x year),
maps it to our cutoffs schema, validates it, and writes:

- data/processed/cutoffs_reference.parquet
- mappings/course_aliases.csv and mappings/university_aliases.csv
- data/reports/reference_summary.md

The dataset is MIT licensed (c) 2026 Geeganage Maduka Malruk; its cut-off values come
from UGC Sri Lanka publications. See DATA_NOTICE.md.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

from ugc_pipeline.reference import REPO_ROOT, District, load_districts

DATASET_REPO = "madukamalruk/sri-lanka-ugc-cutoffs-dataset"
DATASET_URL = f"https://github.com/{DATASET_REPO}.git"
DATASET_COMMIT = "578ee9d008129163714862b3f319cf50465b5a78"
SOURCE = f"{DATASET_REPO}@{DATASET_COMMIT[:7]}"

EXTERNAL_DIR = REPO_ROOT / "data" / "external" / "sri-lanka-ugc-cutoffs-dataset"
OUTPUT_PARQUET = REPO_ROOT / "data" / "processed" / "cutoffs_reference.parquet"
COURSE_ALIASES_CSV = REPO_ROOT / "mappings" / "course_aliases.csv"
UNIVERSITY_ALIASES_CSV = REPO_ROOT / "mappings" / "university_aliases.csv"
SUMMARY_MD = REPO_ROOT / "data" / "reports" / "reference_summary.md"

OUTPUT_COLUMNS = [
    "academic_year",
    "exam_year",
    "syllabus",
    "uni_code",
    "course",
    "university",
    "district_id",
    "z",
    "status",
    "all_island_merit",
    "aptitude_test",
    "source",
    "source_pdf",
    "page",
    "course_name_raw",
    "university_raw",
]
COURSE_ALIAS_COLUMNS = [
    "alias",
    "uni_code",
    "course_name_en",
    "academic_year_from",
    "academic_year_to",
    "notes",
]

STATUS_MAP = {"PUBLISHED": "VALUE", "NQC": "NQC", "NOT_OFFERED": "NOT_OFFERED"}
SYLLABI = {"combined", "old", "new"}
Z_PATTERN = re.compile(r"-?\d\.\d{4}")
BOOL_MAP = {"true": True, "false": False}

# Coverage notes that must accompany any use of this dataset.
COVERAGE_GAPS = [
    "2017/2018 is missing from the reference dataset; our own PDF extractor will cover it.",
    "2020/2021 is new-syllabus only in the reference dataset (unverified; to be checked "
    "against UGC publications).",
]

CUTOFF_SCHEMA = pa.DataFrameSchema(
    {
        "academic_year": pa.Column(str, pa.Check.str_matches(r"^\d{4}/\d{4}$")),
        "exam_year": pa.Column(int, pa.Check.in_range(2000, 2100)),
        "syllabus": pa.Column(str, pa.Check.isin(sorted(SYLLABI))),
        "uni_code": pa.Column(object, nullable=True),
        "course": pa.Column(str, pa.Check.str_length(min_value=1)),
        "university": pa.Column(str, pa.Check.str_length(min_value=1)),
        "district_id": pa.Column(str),
        "z": pa.Column(float, pa.Check.in_range(-3.5, 3.5), nullable=True),
        "status": pa.Column(str, pa.Check.isin(["VALUE", "NQC", "NOT_OFFERED"])),
        "all_island_merit": pa.Column(bool),
        "aptitude_test": pa.Column(bool),
        "source": pa.Column(str),
        "source_pdf": pa.Column(str, pa.Check.str_length(min_value=1)),
        "page": pa.Column(int, pa.Check.ge(1)),
        "course_name_raw": pa.Column(str),
        "university_raw": pa.Column(str),
    },
    checks=[
        pa.Check(
            lambda df: (df["status"] == "VALUE") == df["z"].notna(),
            error="z must be set for VALUE and null for NQC / NOT_OFFERED",
        ),
    ],
    strict=True,
    ordered=True,
    unique=["academic_year", "syllabus", "course", "university", "district_id"],
)


# ---------------------------------------------------------------------------
# Fetch
# ---------------------------------------------------------------------------


def fetch(dest: Path = EXTERNAL_DIR, commit: str = DATASET_COMMIT) -> Path:
    """Shallow-fetch the dataset at a pinned commit into data/external/ (git-ignored)."""

    def git(*args: str) -> str:
        return subprocess.run(
            ["git", "-C", str(dest), *args], check=True, capture_output=True, text=True
        ).stdout.strip()

    dest.mkdir(parents=True, exist_ok=True)
    if not (dest / ".git").exists():
        git("init", "-q")
        git("remote", "add", "origin", DATASET_URL)
    elif git("rev-parse", "HEAD") == commit:
        return dest
    git("fetch", "-q", "--depth", "1", "origin", commit)
    git("-c", "advice.detachedHead=false", "checkout", "-q", "FETCH_HEAD")
    return dest


# ---------------------------------------------------------------------------
# Mapping
# ---------------------------------------------------------------------------


def _strip_markers(name: str) -> str:
    return " ".join(name.replace("*", " ").replace("#", " ").split())


def _parse_bools(series: pd.Series, column: str) -> pd.Series:
    parsed = series.str.strip().str.lower().map(BOOL_MAP)
    if parsed.isna().any():
        bad = sorted(series[parsed.isna()].unique())[:5]
        raise ValueError(f"{column}: expected True/False, got {bad}")
    return parsed.astype(bool)


def _fail(message: str, rows: pd.DataFrame) -> None:
    sample = rows.head(5).to_dict("records")
    raise ValueError(f"{message} ({len(rows)} rows), e.g. {sample}")


def map_reference(raw: pd.DataFrame, districts: Iterable[District]) -> pd.DataFrame:
    """Map the reference dataset's long format (all columns as text) to our schema.

    Raises ValueError on anything that doesn't fit: unknown status, syllabus or district,
    a VALUE without exactly 4 decimals, an NQC carrying a number, or `*`/`#` flags that
    disagree with the markers printed in the raw course name.
    """
    df = raw.fillna("")

    status = df["status"].str.strip().map(STATUS_MAP)
    if status.isna().any():
        _fail("unknown status", df[status.isna()])

    z_text = df["cutoff_zscore"].str.strip()
    is_value = status == "VALUE"
    bad_value = is_value & ~z_text.str.fullmatch(Z_PATTERN.pattern)
    if bad_value.any():
        _fail("VALUE z-score must have exactly 4 decimals", df[bad_value])
    if (~is_value & (z_text != "")).any():
        _fail("NQC / NOT_OFFERED must not carry a z-score", df[~is_value & (z_text != "")])

    syllabus = df["syllabus_type"].str.strip().str.lower()
    if not syllabus.isin(SYLLABI).all():
        _fail("unknown syllabus", df[~syllabus.isin(SYLLABI)])

    by_name = {d.name_en.casefold(): d.id for d in districts}
    district_id = df["district"].map(lambda name: by_name.get(" ".join(name.split()).casefold()))
    if district_id.isna().any():
        _fail("unknown district", df[district_id.isna()])

    all_island = _parse_bools(df["is_all_island_merit"], "is_all_island_merit")
    aptitude = _parse_bools(df["requires_aptitude_test"], "requires_aptitude_test")
    marker_mismatch = (all_island != df["course_name_raw"].str.contains("*", regex=False)) | (
        aptitude != df["course_name_raw"].str.contains("#", regex=False)
    )
    if marker_mismatch.any():
        _fail("*/# flags disagree with the marker in course_name_raw", df[marker_mismatch])

    out = pd.DataFrame(
        {
            "academic_year": df["academic_year"].str.strip(),
            "exam_year": df["exam_year"].astype(int),
            "syllabus": syllabus,
            "uni_code": pd.Series([None] * len(df), index=df.index, dtype=object),
            "course": df["course_name"].map(lambda s: " ".join(s.split())),
            "university": df["university"].map(lambda s: " ".join(s.split())),
            "district_id": district_id,
            "z": pd.to_numeric(z_text.where(is_value), errors="raise").round(4),
            "status": status,
            "all_island_merit": all_island,
            "aptitude_test": aptitude,
            "source": SOURCE,
            "source_pdf": df["source_pdf"].str.strip(),
            "page": df["source_page"].astype(int),
            "course_name_raw": df["course_name_raw"],
            "university_raw": df["university_raw"],
        },
        columns=OUTPUT_COLUMNS,
    )
    return out.reset_index(drop=True)


def _year_key(academic_year: str) -> int:
    return int(academic_year.split("/")[0])


def build_course_aliases(raw: pd.DataFrame, stream_lookup: Mapping[str, str]) -> pd.DataFrame:
    """One row per printed course name (markers stripped) -> canonical course name."""
    df = raw.assign(alias=raw["course_name_raw"].map(_strip_markers))
    rows = []
    for (alias, canonical), group in df.groupby(["alias", "course_name"], sort=True):
        years = sorted(group["academic_year"].unique(), key=_year_key)
        notes = [f"from {DATASET_REPO}"]
        if canonical in stream_lookup:
            notes.append(f"handbook name: {stream_lookup[canonical]}")
        rows.append(
            {
                "alias": alias,
                "uni_code": "",
                "course_name_en": " ".join(str(canonical).split()),
                "academic_year_from": years[0],
                "academic_year_to": years[-1],
                "notes": "; ".join(notes),
            }
        )
    return pd.DataFrame(rows, columns=COURSE_ALIAS_COLUMNS)


def build_university_aliases(raw_to_canonical: Mapping[str, str]) -> pd.DataFrame:
    rows = [
        {"alias": alias, "university_name_en": canonical, "notes": f"from {DATASET_REPO}"}
        for alias, canonical in sorted(raw_to_canonical.items())
    ]
    return pd.DataFrame(rows, columns=["alias", "university_name_en", "notes"])


# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------


def summarise(cutoffs: pd.DataFrame) -> pd.DataFrame:
    keys = ["academic_year", "syllabus"]
    blocks = cutoffs.drop_duplicates([*keys, "course", "university"])
    summary = (
        cutoffs.groupby(keys)
        .agg(
            rows=("status", "size"),
            value=("status", lambda s: int((s == "VALUE").sum())),
            nqc=("status", lambda s: int((s == "NQC").sum())),
            not_offered=("status", lambda s: int((s == "NOT_OFFERED").sum())),
        )
        .join(
            blocks.groupby(keys).agg(
                courses=("course", "nunique"),
                course_university_pairs=("course", "size"),
                all_island=("all_island_merit", "sum"),
                aptitude=("aptitude_test", "sum"),
            )
        )
        .reset_index()
    )
    order = ["academic_year", "syllabus", "courses", "course_university_pairs", "rows"]
    order += ["value", "nqc", "not_offered", "all_island", "aptitude"]
    summary = summary[order]
    summary = summary.sort_values(
        ["academic_year", "syllabus"],
        key=lambda s: s.map(_year_key) if s.name == "academic_year" else s,
    )
    return summary.reset_index(drop=True)


def summary_markdown(summary: pd.DataFrame) -> str:
    headers = [
        "Academic year",
        "Syllabus",
        "Courses",
        "Course-university pairs",
        "Rows",
        "VALUE",
        "NQC",
        "NOT_OFFERED",
        "All-island (`*`)",
        "Aptitude (`#`)",
    ]
    lines = [
        "# Reference dataset import summary",
        "",
        f"Source: [{DATASET_REPO}](https://github.com/{DATASET_REPO}) at commit "
        f"`{DATASET_COMMIT}` (MIT, (c) 2026 Geeganage Maduka Malruk). Cut-off values "
        "originate from UGC Sri Lanka publications.",
        "",
        "Generated by `pipeline/ingest_reference.py`; do not edit by hand.",
        "",
        "| " + " | ".join(headers) + " |",
        "| :--- | :--- | " + " | ".join(["---:"] * (len(headers) - 2)) + " |",
    ]
    for row in summary.itertuples(index=False):
        lines.append("| " + " | ".join(str(v) for v in row) + " |")
    total = summary[["course_university_pairs", "rows", "value", "nqc", "not_offered"]].sum()
    lines += [
        "",
        f"Totals: {total['course_university_pairs']:,} course-university pairs, "
        f"{total['rows']:,} rows ({total['value']:,} VALUE, {total['nqc']:,} NQC, "
        f"{total['not_offered']:,} NOT_OFFERED).",
        "",
        "`uni_code` is null for every row: the reference dataset has no Uni-Codes. Rows are "
        "keyed on (course, university) until the Handbook Uni-Code list is added.",
        "",
        "## Coverage gaps",
        "",
        *[f"- {gap}" for gap in COVERAGE_GAPS],
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def _write_csv(df: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, lineterminator="\n", encoding="utf-8")


def run(source_dir: Path = EXTERNAL_DIR) -> pd.DataFrame:
    raw = pd.read_csv(
        source_dir / "data" / "processed" / "ugc_cutoffs.csv",
        dtype=str,
        keep_default_na=False,
    )
    cutoffs = CUTOFF_SCHEMA.validate(map_reference(raw, load_districts()))

    courses_json = json.loads((source_dir / "mappings" / "courses.json").read_text("utf-8"))
    universities_json = json.loads(
        (source_dir / "mappings" / "universities.json").read_text("utf-8")
    )

    OUTPUT_PARQUET.parent.mkdir(parents=True, exist_ok=True)
    cutoffs.to_parquet(OUTPUT_PARQUET, index=False)
    _write_csv(
        build_course_aliases(raw, courses_json.get("course_aliases_for_stream_lookup", {})),
        COURSE_ALIASES_CSV,
    )
    _write_csv(
        build_university_aliases(universities_json.get("raw_to_canonical", {})),
        UNIVERSITY_ALIASES_CSV,
    )

    summary = summary_markdown(summarise(cutoffs))
    SUMMARY_MD.parent.mkdir(parents=True, exist_ok=True)
    SUMMARY_MD.write_text(summary, encoding="utf-8", newline="\n")
    return cutoffs


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--fetch", action="store_true", help=f"fetch the dataset at {DATASET_COMMIT[:7]} first"
    )
    parser.add_argument(
        "--fetch-only", action="store_true", help="fetch the dataset and stop (used by CI)"
    )
    args = parser.parse_args(argv)

    if args.fetch or args.fetch_only:
        path = fetch()
        print(f"Fetched {DATASET_REPO}@{DATASET_COMMIT[:7]} into {path}")
        if args.fetch_only:
            return
    if not EXTERNAL_DIR.exists():
        raise SystemExit(f"{EXTERNAL_DIR} not found; run with --fetch")

    cutoffs = run()
    print(summarise(cutoffs).to_string(index=False))
    print(f"\nWrote {len(cutoffs):,} rows to {OUTPUT_PARQUET.relative_to(REPO_ROOT)}")
    for gap in COVERAGE_GAPS:
        print(f"Coverage gap: {gap}")
