"""Extract minimum Z-score cut-offs from official UGC cut-off PDFs.

Reads every page with the shared pdfplumber grid reader (`ugc_pipeline.pdf_cells`). If a
page's grid is broken, that page falls back to camelot lattice, and every fallback is
logged. The output uses the same schema as the reference import (`CUTOFF_SCHEMA`).

    uv run python -m ugc_pipeline.extract_pdf --year 2025_2026
    uv run python -m ugc_pipeline.extract_pdf --all

PDFs are read from data/raw/<year folder>/ (folder names like 2017_2018 or 2020_2021_old).
Nothing under data/raw/ is ever written.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import camelot
import pandas as pd
import pandera.errors
import pdfplumber

from ugc_pipeline.ingest_reference import CUTOFF_SCHEMA, OUTPUT_COLUMNS
from ugc_pipeline.pdf_cells import PageTable, TableRow, read_page_table
from ugc_pipeline.reference import REPO_ROOT, District, load_districts

RAW_DIR = REPO_ROOT / "data" / "raw"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"
REPORTS_DIR = REPO_ROOT / "data" / "reports"
COURSE_ALIASES_CSV = REPO_ROOT / "mappings" / "course_aliases.csv"
UNIVERSITY_ALIASES_CSV = REPO_ROOT / "mappings" / "university_aliases.csv"

VALUE_RE = re.compile(r"-?\d\.\d{4}")
HEADER_RE = re.compile(r"^(?P<course>.*)\((?P<university>[^()]*)\)\s*$", re.S)
FOLDER_RE = re.compile(r"(?P<start>\d{4})_(?P<end>\d{4})(?:_(?P<syllabus>old|new))?")


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------


class ExtractionError(ValueError):
    """The PDF doesn't look the way we expect. Never guessed around, always raised."""


class DistrictOrderError(ExtractionError):
    pass


class CellFormatError(ExtractionError):
    pass


class FooterValueError(ExtractionError):
    pass


class EmptyColumnError(ExtractionError):
    pass


class HeaderFormatError(ExtractionError):
    pass


@dataclass(frozen=True)
class UnmappedName:
    page: int
    kind: str  # "course" or "university"
    printed: str


class UnmappedNamesError(ExtractionError):
    def __init__(self, names: list[UnmappedName]):
        self.names = names
        listed = "; ".join(f"{n.kind} {n.printed!r} (page {n.page})" for n in names)
        super().__init__(f"{len(names)} unmapped name(s): {listed}")


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class YearSpec:
    academic_year: str
    exam_year: int
    syllabus: str

    @classmethod
    def from_folder(cls, folder: str) -> YearSpec:
        match = FOLDER_RE.fullmatch(folder)
        if not match or int(match["end"]) != int(match["start"]) + 1:
            raise ValueError(f"year folder must look like 2017_2018 or 2020_2021_old: {folder!r}")
        return cls(
            academic_year=f"{match['start']}/{match['end']}",
            exam_year=int(match["start"]),
            syllabus=match["syllabus"] or "combined",
        )


def _key(text: str) -> str:
    """Comparison key: case and all whitespace ignored (header text wraps unpredictably)."""
    return "".join(text.split()).casefold()


def _strip_markers(name: str) -> str:
    return " ".join(name.replace("*", " ").replace("#", " ").split())


@dataclass
class NameMaps:
    courses: dict[str, str]
    universities: dict[str, str]

    @classmethod
    def load(
        cls,
        course_csv: Path = COURSE_ALIASES_CSV,
        university_csv: Path = UNIVERSITY_ALIASES_CSV,
    ) -> NameMaps:
        with course_csv.open(newline="", encoding="utf-8") as handle:
            courses = {_key(r["alias"]): r["course_name_en"] for r in csv.DictReader(handle)}
        with university_csv.open(newline="", encoding="utf-8") as handle:
            universities = {
                _key(r["alias"]): r["university_name_en"] for r in csv.DictReader(handle)
            }
        return cls(courses=courses, universities=universities)

    def course(self, printed: str) -> str | None:
        return self.courses.get(_key(_strip_markers(printed)))

    def university(self, printed: str) -> str | None:
        return self.universities.get(_key(printed))


# ---------------------------------------------------------------------------
# Page reading
# ---------------------------------------------------------------------------


@dataclass
class PageLog:
    page: int
    reader: str  # "pdfplumber", "camelot" or "none" (no cut-off table on the page)
    columns: int = 0
    notes: list[str] = field(default_factory=list)


@dataclass
class Extraction:
    rows: pd.DataFrame
    pages: list[PageLog]

    @property
    def camelot_pages(self) -> set[int]:
        return {p.page for p in self.pages if p.reader == "camelot"}


def _clean(text: str | None) -> str:
    return " ".join((text or "").split())


def camelot_table(pdf_path: Path, page_no: int) -> PageTable | None:
    """Read a page's cut-off table with camelot lattice (pdfium backend, no Ghostscript)."""
    tables = camelot.read_pdf(str(pdf_path), pages=str(page_no), flavor="lattice", backend="pdfium")
    candidates = [t.df for t in tables if t.df.shape[1] > 1]
    if not candidates:
        return None
    df = max(candidates, key=lambda d: d.size)
    headers = [_clean(str(h)) for h in df.iloc[0, 1:]]
    rows = [
        TableRow(label=_clean(str(df.iat[i, 0])), cells=[_clean(str(v)) for v in df.iloc[i, 1:]])
        for i in range(1, len(df))
    ]
    return PageTable(page=page_no, headers=headers, rows=rows)


def _district_row_count(table: PageTable | None, district_keys: set[str]) -> int:
    if table is None:
        return 0
    return sum(1 for row in table.rows if _key(row.label) in district_keys)


def _grid_problem(table: PageTable | None, districts: list[District]) -> str | None:
    """Why a pdfplumber grid can't be used as is (None if it can)."""
    if table is None:
        return "no ruled table found"
    keys = {_key(d.name_en) for d in districts}
    district_rows = [row for row in table.rows if _key(row.label) in keys]
    if len(district_rows) != len(districts):
        return f"found {len(district_rows)} district rows, expected {len(districts)}"
    if not table.headers:
        return "no header columns"
    for row in district_rows:
        if len(row.cells) != len(table.headers) or any(c is None for c in row.cells):
            return f"row {row.label} has missing or merged cells"
    return None


def _page_has_cutoff_text(page: pdfplumber.page.Page, districts: list[District]) -> bool:
    text = _key(page.extract_text() or "")
    return _key(districts[0].name_en) in text and _key(districts[-1].name_en) in text


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------


def parse_header(text: str, page: int) -> tuple[str, str]:
    """Split 'COURSE * # (University)' into the printed course and university."""
    match = HEADER_RE.match(text)
    if not match or not match["course"].strip() or not match["university"].strip():
        raise HeaderFormatError(f"page {page}: can't split course header {text!r}")
    course = _clean(match["course"])
    university = _clean(match["university"])
    if "*" in university or "#" in university:
        raise HeaderFormatError(f"page {page}: marker inside the university name {text!r}")
    return course, university


def parse_cell(
    text: str | None, *, page: int, header: str, district: str
) -> tuple[str, str | None]:
    """Return (status, z text). Blank = NOT_OFFERED; anything unexpected raises."""
    value = _clean(text)
    if value == "":
        return "NOT_OFFERED", None
    if value == "NQC":
        return "NQC", None
    if VALUE_RE.fullmatch(value):
        return "VALUE", value
    raise CellFormatError(
        f"page {page}, column '{header}', district {district}: {value!r} is not a "
        "4-decimal number, NQC or blank"
    )


def _check_district_order(table: PageTable, districts: list[District]) -> list[TableRow]:
    """The first 25 rows under the header must be the districts in UGC order."""
    expected = [d.name_en for d in districts]
    found = [row.label for row in table.rows[: len(expected)]]
    if [_key(f) for f in found] != [_key(e) for e in expected]:
        first = next(
            i
            for i, (f, e) in enumerate(zip(found + [""] * 25, expected, strict=False))
            if _key(f) != _key(e)
        )
        raise DistrictOrderError(
            f"page {table.page}: district rows don't match districts.csv at row {first + 1}: "
            f"found {found[first : first + 3]}, expected {expected[first : first + 3]}. "
            f"Full order on page: {found}"
        )
    return table.rows[: len(expected)]


def _check_footer(table: PageTable, n_districts: int) -> None:
    for row in table.rows[n_districts:]:
        for text in [row.label, *row.cells]:
            cleaned = _clean(text)
            if cleaned == "NQC" or any(VALUE_RE.fullmatch(tok) for tok in cleaned.split()):
                raise FooterValueError(
                    f"page {table.page}: value-like text {cleaned!r} below the district rows"
                )


def _rows_for_page(
    table: PageTable,
    *,
    spec: YearSpec,
    districts: list[District],
    names: NameMaps,
    source_pdf: str,
    log: PageLog,
    unmapped: dict[tuple[str, str], UnmappedName],
) -> list[dict]:
    district_rows = _check_district_order(table, districts)
    _check_footer(table, len(districts))

    out: list[dict] = []
    for j, header in enumerate(table.headers):
        cells = [row.cells[j] if j < len(row.cells) else None for row in district_rows]
        if not _clean(header):
            filled = [(d.name_en.upper(), _clean(c)) for d, c in zip(districts, cells, strict=True)]
            filled = [(name, text) for name, text in filled if text]
            if filled:
                raise EmptyColumnError(
                    f"page {table.page}: column {j + 1} has no header but has values: {filled[:3]}"
                )
            log.notes.append(f"empty column {j + 1} skipped (no header, all cells blank)")
            continue

        course_raw, university_raw = parse_header(header, table.page)
        course = names.course(course_raw)
        university = names.university(university_raw)
        if course is None:
            printed = _strip_markers(course_raw)
            unmapped.setdefault(("course", printed), UnmappedName(table.page, "course", printed))
        if university is None:
            unmapped.setdefault(
                ("university", university_raw),
                UnmappedName(table.page, "university", university_raw),
            )
        if course is None or university is None:
            continue

        log.columns += 1
        for district, text in zip(districts, cells, strict=True):
            status, z_text = parse_cell(
                text, page=table.page, header=header, district=district.name_en.upper()
            )
            out.append(
                {
                    "academic_year": spec.academic_year,
                    "exam_year": spec.exam_year,
                    "syllabus": spec.syllabus,
                    "uni_code": None,
                    "course": course,
                    "university": university,
                    "district_id": district.id,
                    "z": round(float(z_text), 4) if z_text is not None else None,
                    "status": status,
                    "all_island_merit": "*" in course_raw,
                    "aptitude_test": "#" in course_raw,
                    "source": f"ugc-pdf:{source_pdf}",
                    "source_pdf": source_pdf,
                    "page": table.page,
                    "course_name_raw": course_raw,
                    "university_raw": university_raw,
                }
            )
    return out


def _to_frame(records: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame.from_records(records, columns=OUTPUT_COLUMNS)
    df["exam_year"] = df["exam_year"].astype(int)
    df["page"] = df["page"].astype(int)
    df["z"] = df["z"].astype(float)
    df["uni_code"] = pd.Series([None] * len(df), dtype=object)
    df["all_island_merit"] = df["all_island_merit"].astype(bool)
    df["aptitude_test"] = df["aptitude_test"].astype(bool)
    return df


def extract_pdf(
    pdf_path: Path | str,
    spec: YearSpec,
    *,
    districts: list[District] | None = None,
    names: NameMaps | None = None,
    force_camelot_pages: Iterable[int] = (),
) -> Extraction:
    """Extract every cut-off table in one PDF. Raises ExtractionError on anything odd."""
    pdf_path = Path(pdf_path)
    districts = districts or load_districts()
    names = names or NameMaps.load()
    forced = set(force_camelot_pages)
    district_keys = {_key(d.name_en) for d in districts}

    records: list[dict] = []
    logs: list[PageLog] = []
    unmapped: dict[tuple[str, str], UnmappedName] = {}
    with pdfplumber.open(pdf_path) as pdf:
        for page_no, page in enumerate(pdf.pages, 1):
            log = PageLog(page=page_no, reader="pdfplumber")
            if page.rotation:
                log.notes.append(f"page rotated {page.rotation}°")
            table = read_page_table(page, page_no)
            problem = "forced" if page_no in forced else _grid_problem(table, districts)
            if problem is not None:
                is_notice_page = (
                    page_no not in forced
                    and _district_row_count(table, district_keys) == 0
                    and not _page_has_cutoff_text(page, districts)
                )
                if is_notice_page:
                    logs.append(PageLog(page=page_no, reader="none", notes=["no cut-off table"]))
                    continue
                table = camelot_table(pdf_path, page_no)
                log.reader = "camelot"
                log.notes.append(f"camelot fallback: {problem}")
                camelot_problem = _grid_problem(table, districts)
                if camelot_problem is not None:
                    raise ExtractionError(
                        f"page {page_no}: pdfplumber ({problem}) and camelot "
                        f"({camelot_problem}) both failed to read the table"
                    )
            assert table is not None
            records += _rows_for_page(
                table,
                spec=spec,
                districts=districts,
                names=names,
                source_pdf=pdf_path.name,
                log=log,
                unmapped=unmapped,
            )
            logs.append(log)

    if unmapped:
        raise UnmappedNamesError(sorted(unmapped.values(), key=lambda u: (u.page, u.kind)))
    if not records:
        raise ExtractionError(f"{pdf_path.name}: no cut-off cells found")

    rows = _to_frame(records)
    try:
        CUTOFF_SCHEMA.validate(rows, lazy=True)
    except pandera.errors.SchemaErrors as error:
        raise ExtractionError(
            f"{pdf_path.name}: output fails the cutoffs schema:\n{error}"
        ) from error
    return Extraction(rows=rows, pages=logs)


# ---------------------------------------------------------------------------
# Per-year runner and reports
# ---------------------------------------------------------------------------


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_unmapped_report(path: Path, folder: str, names: list[UnmappedName]) -> None:
    lines = [
        f"# Unmapped names: {folder}",
        "",
        "These printed names are not in `mappings/course_aliases.csv` or",
        "`mappings/university_aliases.csv`. The run failed; no mapping was guessed.",
        "Add a row for each (with the PDF page in `notes`) after checking it by hand.",
        "",
        "| Kind | Printed name | First page |",
        "| :--- | :--- | ---: |",
        *[f"| {n.kind} | {n.printed} | {n.page} |" for n in names],
        "",
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def _write_extraction_report(
    path: Path, folder: str, spec: YearSpec, results: list[tuple[Path, Extraction]]
) -> None:
    lines = [
        f"# Extraction report: {folder}",
        "",
        f"Academic year {spec.academic_year}, syllabus `{spec.syllabus}`. "
        "Generated by `ugc_pipeline.extract_pdf`; do not edit by hand.",
        "",
    ]
    for pdf, result in results:
        rows = result.rows
        camelot_pages = sorted(result.camelot_pages)
        lines += [
            f"## {pdf.name}",
            "",
            f"- sha256: `{_sha256(pdf)}`",
            f"- Rows: {len(rows):,} ({rows.groupby(['course', 'university']).ngroups} "
            f"course-university pairs x 25 districts)",
            f"- VALUE {int((rows['status'] == 'VALUE').sum()):,}, "
            f"NQC {int((rows['status'] == 'NQC').sum()):,}, "
            f"NOT_OFFERED {int((rows['status'] == 'NOT_OFFERED').sum()):,}",
            f"- Pages read with camelot fallback: {camelot_pages or 'none'}",
            "",
            "| Page | Reader | Columns | Notes |",
            "| ---: | :--- | ---: | :--- |",
            *[
                f"| {p.page} | {p.reader} | {p.columns} | {'; '.join(p.notes)} |"
                for p in result.pages
            ],
            "",
        ]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8", newline="\n")


def page_readers_path(reports_dir: Path, folder: str) -> Path:
    return reports_dir / f"extraction_{folder}.json"


def run_year(
    folder: str,
    *,
    raw_dir: Path = RAW_DIR,
    processed_dir: Path = PROCESSED_DIR,
    reports_dir: Path = REPORTS_DIR,
    crosscheck: bool = True,
) -> Path:
    """Extract every PDF in raw_dir/<folder>/ and write the year's parquet and reports."""
    spec = YearSpec.from_folder(folder)
    pdfs = sorted((raw_dir / folder).glob("*.pdf"))
    if not pdfs:
        raise FileNotFoundError(f"no PDF in {raw_dir / folder}")

    results: list[tuple[Path, Extraction]] = []
    for pdf in pdfs:
        try:
            results.append((pdf, extract_pdf(pdf, spec)))
        except UnmappedNamesError as error:
            write_unmapped_report(reports_dir / f"unmapped_{folder}.md", folder, error.names)
            raise

    _write_extraction_report(reports_dir / f"extraction_{folder}.md", folder, spec, results)
    page_readers_path(reports_dir, folder).write_text(
        json.dumps(
            {pdf.name: {str(p.page): p.reader for p in r.pages} for pdf, r in results}, indent=2
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    rows = pd.concat([r.rows for _, r in results], ignore_index=True)
    CUTOFF_SCHEMA.validate(rows)

    if crosscheck:
        from ugc_pipeline.crosscheck import run_crosscheck

        run_crosscheck(folder, results, reports_dir=reports_dir)

    out = processed_dir / f"cutoffs_extracted_{folder}.parquet"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows.to_parquet(out, index=False)
    return out


def year_folders(raw_dir: Path = RAW_DIR) -> list[str]:
    return sorted(p.name for p in raw_dir.iterdir() if p.is_dir() and FOLDER_RE.fullmatch(p.name))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Extract cut-offs from UGC PDFs in data/raw/.")
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--year", action="append", help="year folder, e.g. 2025_2026")
    target.add_argument("--all", action="store_true", help="every year folder in data/raw/")
    parser.add_argument(
        "--no-crosscheck", action="store_true", help="skip the camelot / word cross-check"
    )
    args = parser.parse_args(argv)

    folders = year_folders() if args.all else args.year
    failed = False
    for folder in folders:
        try:
            out = run_year(folder, crosscheck=not args.no_crosscheck)
        except (ExtractionError, FileNotFoundError) as error:
            failed = True
            print(f"{folder}: FAILED: {error}", file=sys.stderr)
            continue
        rows = pd.read_parquet(out)
        print(f"{folder}: {len(rows):,} rows -> {out.relative_to(REPO_ROOT)}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
