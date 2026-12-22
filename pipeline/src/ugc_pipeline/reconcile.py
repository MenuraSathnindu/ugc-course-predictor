"""Compare our PDF extraction with the reference dataset, cell by cell.

    uv run python -m ugc_pipeline.reconcile                      # 2023/24-2025/26
    uv run python -m ugc_pipeline.reconcile --year 2024_2025

Writes data/reports/reconcile_<year>.md and data/reports/overrides.md. A mismatch is
settled by an independent second reading of the PDF (camelot, or raw word coordinates
on pages the extractor read with camelot): if it agrees with our value, ours becomes an
override (data/processed/overrides_<year>.parquet). The run fails if 0.5% or more of
the cells mismatch, or if any mismatch can't be settled.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from ugc_pipeline.crosscheck import header_key, second_reading
from ugc_pipeline.extract_pdf import PROCESSED_DIR, RAW_DIR, REPORTS_DIR, YearSpec
from ugc_pipeline.ingest_reference import OUTPUT_PARQUET as REFERENCE_PARQUET

KEYS = ["academic_year", "syllabus", "course", "university", "district_id"]
DEFAULT_YEARS = ["2023_2024", "2024_2025", "2025_2026"]
MAX_MISMATCH_PCT = 0.5


def _printed(status: str, z: float | None) -> str:
    if status == "NQC":
        return "NQC"
    if status == "NOT_OFFERED":
        return ""
    return f"{z:.4f}"


def _with_printed(df: pd.DataFrame) -> pd.DataFrame:
    return df.assign(printed=[_printed(s, z) for s, z in zip(df["status"], df["z"], strict=True)])


@dataclass
class Comparison:
    total: int
    matches: int
    mismatches: pd.DataFrame
    only_ours: pd.DataFrame
    only_reference: pd.DataFrame

    @property
    def match_pct(self) -> float:
        return 100 * self.matches / self.total if self.total else 0.0

    @property
    def mismatch_pct(self) -> float:
        return 100 * (self.total - self.matches) / self.total if self.total else 0.0


def compare(ours: pd.DataFrame, reference: pd.DataFrame) -> Comparison:
    """Join on (year, syllabus, course, university, district) and compare status and z."""
    left = _with_printed(ours)
    right = _with_printed(reference)
    both = left.merge(right, on=KEYS, how="inner", suffixes=("_ours", "_reference"))
    differ = both["printed_ours"] != both["printed_reference"]
    mismatches = both.loc[
        differ,
        [
            *KEYS,
            "course_name_raw_ours",
            "university_raw_ours",
            "source_pdf_ours",
            "printed_ours",
            "printed_reference",
            "page_ours",
            "page_reference",
        ],
    ].rename(
        columns={
            "printed_ours": "ours",
            "printed_reference": "reference",
            "course_name_raw_ours": "course_name_raw",
            "university_raw_ours": "university_raw",
            "source_pdf_ours": "source_pdf",
        }
    )
    keys_ours = left[KEYS].apply(tuple, axis=1)
    keys_reference = right[KEYS].apply(tuple, axis=1)
    return Comparison(
        total=len(both),
        matches=int((~differ).sum()),
        mismatches=mismatches.reset_index(drop=True),
        only_ours=left.loc[~keys_ours.isin(set(keys_reference)), KEYS].reset_index(drop=True),
        only_reference=right.loc[~keys_reference.isin(set(keys_ours)), KEYS].reset_index(drop=True),
    )


def resolve(
    mismatches: pd.DataFrame, second_reader: Callable[[pd.Series], str | None]
) -> pd.DataFrame:
    """Add the independent reading of each mismatched cell and a verdict."""
    readings = [second_reader(row) for _, row in mismatches.iterrows()]
    verdicts = []
    for reading, ours, reference in zip(
        readings, mismatches["ours"], mismatches["reference"], strict=True
    ):
        if reading is not None and reading == ours:
            verdicts.append("ours")
        elif reading is not None and reading == reference:
            verdicts.append("reference")
        else:
            verdicts.append("unresolved")
    return mismatches.assign(second_reader=readings, verdict=verdicts)


def pdf_second_reader(pdf_dir: Path, camelot_pages: dict[str, set[int]]):
    """Second reader for mismatches: camelot, or word coordinates on camelot pages."""
    cache: dict[tuple[str, int], dict] = {}

    def read(row: pd.Series) -> str | None:
        pdf, page = row["source_pdf"], int(row["page_ours"])
        if (pdf, page) not in cache:
            cache[(pdf, page)] = second_reading(
                pdf_dir / pdf, page, extracted_with_camelot=page in camelot_pages.get(pdf, set())
            )
        return cache[(pdf, page)].get(
            (header_key(row["course_name_raw"], row["university_raw"]), row["district_id"])
        )

    return read


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


def _report(folder: str, comparison: Comparison, resolved: pd.DataFrame) -> str:
    lines = [
        f"# Reconcile {folder}: our PDF extraction vs reference dataset",
        "",
        "Generated by `ugc_pipeline.reconcile`; do not edit by hand.",
        "",
        f"- Cells compared: {comparison.total:,}",
        f"- Match: {comparison.matches:,} ({comparison.match_pct:.3f}%)",
        f"- Mismatch: {len(comparison.mismatches):,} ({comparison.mismatch_pct:.3f}%; "
        f"limit {MAX_MISMATCH_PCT}%)",
        f"- Only in our extraction: {len(comparison.only_ours):,}",
        f"- Only in the reference: {len(comparison.only_reference):,}",
        "",
    ]
    if len(resolved):
        lines += [
            "## Mismatches",
            "",
            "`second reader` is an independent re-reading of the PDF cell (camelot, or word",
            "coordinates on camelot pages). `verdict` says which value it confirms.",
            "",
            "| Course | University | District | Ours | Reference | Page (ours) | Page (ref) "
            "| Second reader | Verdict |",
            "| :--- | :--- | :--- | :--- | :--- | ---: | ---: | :--- | :--- |",
        ]
        for row in resolved.itertuples(index=False):
            lines.append(
                f"| {row.course} | {row.university} | {row.district_id} | "
                f"{row.ours or '(blank)'} | {row.reference or '(blank)'} | {row.page_ours} | "
                f"{row.page_reference} | {row.second_reader or '(none)'} | {row.verdict} |"
            )
        lines.append("")
    else:
        lines += ["No mismatches.", ""]
    for title, frame in [
        ("Only in our extraction", comparison.only_ours),
        ("Only in the reference", comparison.only_reference),
    ]:
        if len(frame):
            blocks = frame.drop_duplicates(["course", "university"])
            lines += [
                f"## {title}",
                "",
                *[
                    f"- {c} ({u})"
                    for c, u in blocks[["course", "university"]].itertuples(index=False)
                ],
                "",
            ]
    return "\n".join(lines)


def _overrides_report(all_overrides: dict[str, pd.DataFrame]) -> str:
    lines = [
        "# Overrides of reference cells",
        "",
        "Cells where our PDF extraction and the reference dataset disagree, and an",
        "independent second reading of the official PDF confirms our value. These rows",
        "replace the reference rows in `data/processed/cutoffs.parquet`, with",
        "`source = ugc-pdf:<file>`. Generated by `ugc_pipeline.reconcile`.",
        "",
    ]
    total = sum(len(df) for df in all_overrides.values())
    if not total:
        lines += ["No overrides: every compared cell matched the reference.", ""]
        return "\n".join(lines)
    lines += [
        "| Year | Course | University | District | Reference | Ours (confirmed) | PDF | Page |",
        "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | ---: |",
    ]
    for frame in all_overrides.values():
        for row in frame.itertuples(index=False):
            lines.append(
                f"| {row.academic_year} | {row.course} | {row.university} | {row.district_id} | "
                f"{row.reference or '(blank)'} | {row.ours or '(blank)'} | {row.source_pdf} | "
                f"{row.page_ours} |"
            )
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Runner
# ---------------------------------------------------------------------------


def reconcile_year(
    folder: str,
    *,
    reference: pd.DataFrame,
    processed_dir: Path = PROCESSED_DIR,
    reports_dir: Path = REPORTS_DIR,
    raw_dir: Path = RAW_DIR,
) -> tuple[Comparison, pd.DataFrame]:
    spec = YearSpec.from_folder(folder)
    ours = pd.read_parquet(processed_dir / f"cutoffs_extracted_{folder}.parquet")
    ref = reference[
        (reference["academic_year"] == spec.academic_year)
        & (reference["syllabus"] == spec.syllabus)
    ]
    comparison = compare(ours, ref)
    readers = json.loads((reports_dir / f"extraction_{folder}.json").read_text("utf-8"))
    camelot_pages = {
        pdf: {int(p) for p, r in pages.items() if r == "camelot"} for pdf, pages in readers.items()
    }
    resolved = resolve(comparison.mismatches, pdf_second_reader(raw_dir / folder, camelot_pages))
    (reports_dir / f"reconcile_{folder}.md").write_text(
        _report(folder, comparison, resolved), encoding="utf-8", newline="\n"
    )

    confirmed = resolved[resolved["verdict"] == "ours"]
    override_rows = ours.merge(confirmed[KEYS], on=KEYS, how="inner")
    override_path = processed_dir / f"overrides_{folder}.parquet"
    if len(override_rows):
        override_rows.to_parquet(override_path, index=False)
    elif override_path.exists():
        override_path.unlink()
    return comparison, resolved


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconcile our extraction with the reference.")
    parser.add_argument("--year", action="append", help="year folder (default: 2023/24-2025/26)")
    args = parser.parse_args(argv)
    folders = args.year or DEFAULT_YEARS

    reference = pd.read_parquet(REFERENCE_PARQUET)
    failed = False
    overrides: dict[str, pd.DataFrame] = {}
    for folder in folders:
        comparison, resolved = reconcile_year(folder, reference=reference)
        overrides[folder] = resolved[resolved["verdict"] == "ours"]
        unresolved = int((resolved["verdict"] != "ours").sum())
        print(
            f"{folder}: {comparison.total:,} cells, match {comparison.match_pct:.3f}%, "
            f"mismatches {len(resolved)} (ours confirmed {len(overrides[folder])}, "
            f"not settled in our favour {unresolved}), only ours {len(comparison.only_ours)}, "
            f"only reference {len(comparison.only_reference)}"
        )
        if comparison.mismatch_pct >= MAX_MISMATCH_PCT or unresolved:
            failed = True
        if len(comparison.only_ours) or len(comparison.only_reference):
            failed = True
    (REPORTS_DIR / "overrides.md").write_text(
        _overrides_report(overrides), encoding="utf-8", newline="\n"
    )
    if failed:
        print("Reconcile FAILED: see data/reports/reconcile_<year>.md", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
