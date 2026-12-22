"""Independent second reading of extracted cells.

The extractor reads pages with pdfplumber's ruled grid (`pdf_cells`). A bug in that
reader would also fool any check that uses it, so cells are re-read another way:

- camelot lattice (pdfium backend), which detects the grid from the rendered page;
- for pages the extractor already read with camelot, pdfplumber's raw word coordinates
  with no grid at all: district rows come from the label words, columns from clusters
  of value words, and headers from the rotated characters above each column.

Cells the second reader can't place are listed for manual review, never passed.

CLI (read-only), used by the data-auditor:
    uv run python -m ugc_pipeline.crosscheck <pdf> <page> <course> <university> <district>
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from statistics import mean
from typing import TYPE_CHECKING

import pandas as pd
import pdfplumber

from ugc_pipeline.pdf_cells import find_cell, rotated_chars_text
from ugc_pipeline.reference import REPO_ROOT, load_districts

if TYPE_CHECKING:
    from ugc_pipeline.extract_pdf import Extraction

REPORTS_DIR = REPO_ROOT / "data" / "reports"
CellMap = dict[tuple[str, str], str]


def _key(text: str) -> str:
    return "".join(text.split()).casefold()


def header_key(course_raw: str, university_raw: str) -> str:
    """Column identity: printed course (markers kept) + university, spacing/case ignored."""
    return f"{_key(course_raw)}|{_key(university_raw)}"


def _header_key_from_text(text: str) -> str | None:
    from ugc_pipeline.extract_pdf import HEADER_RE

    match = HEADER_RE.match(text)
    if not match:
        return None
    return header_key(match["course"], match["university"])


def _district_ids() -> dict[str, str]:
    return {_key(d.name_en): d.id for d in load_districts()}


def printed(row: pd.Series) -> str:
    """The text the PDF should show for an extracted row."""
    if row["status"] == "NQC":
        return "NQC"
    if row["status"] == "NOT_OFFERED":
        return ""
    return f"{row['z']:.4f}"


# ---------------------------------------------------------------------------
# Second readers
# ---------------------------------------------------------------------------


def camelot_cells(pdf_path: Path | str, page: int) -> CellMap:
    from ugc_pipeline.extract_pdf import camelot_table

    table = camelot_table(Path(pdf_path), page)
    if table is None:
        return {}
    ids = _district_ids()
    cells: CellMap = {}
    keys = [_header_key_from_text(h) for h in table.headers]
    for row in table.rows:
        district_id = ids.get(_key(row.label))
        if district_id is None:
            continue
        for key, text in zip(keys, row.cells, strict=False):
            if key is not None:
                cells[(key, district_id)] = " ".join((text or "").split())
    return cells


def _is_value(text: str) -> bool:
    from ugc_pipeline.extract_pdf import VALUE_RE

    return text == "NQC" or bool(VALUE_RE.fullmatch(text))


def _is_rotated(char: dict) -> bool:
    """True for glyphs drawn sideways. Judged from the text matrix, not pdfminer's
    `upright` flag, which float noise in real PDFs (a = d = -4e-09) sets to True."""
    a, b, _c, _d, _e, _f = char["matrix"]
    return abs(b) > abs(a)


def word_cells(pdf_path: Path | str, page: int) -> CellMap:
    """Read a page from word coordinates only (no ruling lines, no table grid)."""
    ids = _district_ids()
    with pdfplumber.open(pdf_path) as pdf:
        pdf_page = pdf.pages[page - 1]
        horizontal = pdf_page.filter(
            lambda obj: obj.get("object_type") != "char" or not _is_rotated(obj)
        )
        words = horizontal.extract_words()
        rotated = [c for c in pdf_page.chars if _is_rotated(c) and c["text"].strip()]

    # 1. District rows: the left-most words of a line that spell a district name.
    lines: dict[int, list[dict]] = {}
    for word in words:
        lines.setdefault(round(word["top"]), []).append(word)
    rows: list[tuple[str, float, float, float]] = []  # (district_id, top, bottom, label_x1)
    for line in lines.values():
        line.sort(key=lambda w: w["x0"])
        for n in (1, 2, 3):
            district_id = ids.get(_key("".join(w["text"] for w in line[:n])))
            if district_id:
                label = line[:n]
                rows.append(
                    (
                        district_id,
                        min(w["top"] for w in label),
                        max(w["bottom"] for w in label),
                        max(w["x1"] for w in label),
                    )
                )
                break
    if not rows:
        return {}
    rows.sort(key=lambda r: r[1])
    table_top = rows[0][1]

    # 2. Value words on each district row.
    row_values: dict[str, list[dict]] = {}
    for district_id, top, bottom, label_x1 in rows:
        row_values[district_id] = [
            w
            for w in words
            if w["x0"] > label_x1
            and abs((w["top"] + w["bottom"]) / 2 - (top + bottom) / 2) < 3
            and _is_value(w["text"])
        ]

    # 3. Columns: cluster the x-centres of all value words.
    centres = sorted((w["x0"] + w["x1"]) / 2 for ws in row_values.values() for w in ws)
    clusters: list[list[float]] = []
    for x in centres:
        if clusters and x - clusters[-1][-1] < 12:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    columns = [mean(c) for c in clusters]
    if not columns:
        return {}
    spacing = min((b - a for a, b in pairwise(columns)), default=40.0)
    reach = spacing / 2

    # 4. Headers: rotated characters above the first district row, by nearest column.
    header_chars: dict[int, list[dict]] = {}
    for char in rotated:
        if char["bottom"] > table_top:
            continue
        cx = (char["x0"] + char["x1"]) / 2
        nearest = min(range(len(columns)), key=lambda i: abs(columns[i] - cx))
        if abs(columns[nearest] - cx) <= reach:
            header_chars.setdefault(nearest, []).append(char)

    cells: CellMap = {}
    for i, centre in enumerate(columns):
        key = _header_key_from_text(rotated_chars_text(header_chars.get(i, [])))
        if key is None:
            continue
        for district_id, values in row_values.items():
            hits = [w for w in values if abs((w["x0"] + w["x1"]) / 2 - centre) <= reach]
            cells[(key, district_id)] = hits[0]["text"] if len(hits) == 1 else ""
    return cells


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------


@dataclass
class CrossCheck:
    checked: int = 0
    disagreements: list[dict] = field(default_factory=list)
    unchecked: list[dict] = field(default_factory=list)
    readers: dict[int, str] = field(default_factory=dict)


def second_reading(pdf_path: Path | str, page: int, *, extracted_with_camelot: bool) -> CellMap:
    if extracted_with_camelot:
        return word_cells(pdf_path, page)
    return camelot_cells(pdf_path, page)


def crosscheck(rows: pd.DataFrame, pdf_path: Path | str, camelot_pages: set[int]) -> CrossCheck:
    """Compare every extracted cell of one PDF with an independent second reading."""
    result = CrossCheck()
    for page, page_rows in rows.groupby("page", sort=True):
        page = int(page)
        uses_words = page in camelot_pages
        result.readers[page] = "words" if uses_words else "camelot"
        cells = second_reading(pdf_path, page, extracted_with_camelot=uses_words)
        for _, row in page_rows.iterrows():
            info = {
                "page": page,
                "course_name_raw": row["course_name_raw"],
                "university_raw": row["university_raw"],
                "district_id": row["district_id"],
                "extracted": printed(row),
                "reader": result.readers[page],
            }
            key = (header_key(row["course_name_raw"], row["university_raw"]), row["district_id"])
            if key not in cells:
                result.unchecked.append(info)
                continue
            result.checked += 1
            if cells[key] != info["extracted"]:
                result.disagreements.append({**info, "second_reader": cells[key]})
    return result


class CrossCheckError(ValueError):
    pass


def _cell_table(items: list[dict], with_second: bool) -> list[str]:
    header = "| Page | Course (printed) | University (printed) | District | Extracted |"
    rule = "| ---: | :--- | :--- | :--- | :--- |"
    if with_second:
        header += " Second reader |"
        rule += " :--- |"
    out = [header, rule]
    for d in items:
        line = (
            f"| {d['page']} | {d['course_name_raw']} | {d['university_raw']} | "
            f"{d['district_id']} | {d['extracted'] or '(blank)'} |"
        )
        if with_second:
            line += f" {d['second_reader'] or '(blank)'} ({d['reader']}) |"
        out.append(line)
    return out


def run_crosscheck(
    folder: str, results: list[tuple[Path, Extraction]], *, reports_dir: Path = REPORTS_DIR
) -> None:
    """Cross-check every cell of a year; write reports; raise on any disagreement."""
    lines = [
        f"# Cross-check: {folder}",
        "",
        "Every extracted cell re-read independently: camelot lattice, or raw word",
        "coordinates on pages the extractor read with camelot. Generated by",
        "`ugc_pipeline.crosscheck`; do not edit by hand.",
        "",
    ]
    disagreements: list[dict] = []
    unchecked: list[dict] = []
    for pdf, extraction in results:
        check = crosscheck(extraction.rows, pdf, extraction.camelot_pages)
        disagreements += check.disagreements
        unchecked += check.unchecked
        readers = ", ".join(f"p{p}: {r}" for p, r in sorted(check.readers.items()))
        lines += [
            f"## {pdf.name}",
            "",
            f"- Cells: {len(extraction.rows):,}; agreed: "
            f"{check.checked - len(check.disagreements):,}; disagreed: "
            f"{len(check.disagreements)}; not checkable: {len(check.unchecked)}",
            f"- Second reader per page: {readers}",
            "",
        ]
    if disagreements:
        lines += ["## Disagreements", "", *_cell_table(disagreements, with_second=True), ""]
    lines += [f"Result: {'FAIL' if disagreements else 'PASS'}", ""]
    reports_dir.mkdir(parents=True, exist_ok=True)
    (reports_dir / f"crosscheck_{folder}.md").write_text(
        "\n".join(lines), encoding="utf-8", newline="\n"
    )

    review = reports_dir / f"manual_review_{folder}.md"
    if unchecked:
        review.write_text(
            "\n".join(
                [
                    f"# Manual review: {folder}",
                    "",
                    "The second reader could not place these cells. Check each one",
                    "against the PDF by hand.",
                    "",
                    *_cell_table(unchecked, with_second=False),
                    "",
                ]
            ),
            encoding="utf-8",
            newline="\n",
        )
    elif review.exists():
        review.unlink()

    if disagreements:
        raise CrossCheckError(
            f"{folder}: {len(disagreements)} cell(s) disagree with the second reader; "
            f"see {reports_dir / f'crosscheck_{folder}.md'}"
        )


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 5:
        raise SystemExit(
            "usage: python -m ugc_pipeline.crosscheck <pdf> <page> <course> <university> "
            "<district name>"
        )
    pdf, page, course, university, district = args[0], int(args[1]), *args[2:]
    district_id = _district_ids().get(_key(district), district)
    key = (header_key(course, university), district_id)
    grid = find_cell(pdf, page, course, university, district)
    camelot_value = camelot_cells(pdf, page).get(key)
    words_value = word_cells(pdf, page).get(key)
    print(f"pdf_cells (pdfplumber grid): {grid!r}")
    print(f"camelot lattice:             {camelot_value!r}")
    print(f"word coordinates:            {words_value!r}")


if __name__ == "__main__":
    main()
