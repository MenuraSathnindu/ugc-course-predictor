"""Read UGC cut-off PDF pages by table grid position (for audits and spot checks).

`pdftotext -layout` misplaces rows in some years (2016/17 prints Gampaha's values on the
Kalutara line), and the course headers are rotated text. This module uses pdfplumber's
ruled table grid instead: every value is read from its own cell, and each header is
rebuilt from its rotated characters.

CLI (read-only):
    uv run python -m ugc_pipeline.pdf_cells <pdf> <page> [district]
"""

from __future__ import annotations

import sys
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

import pdfplumber
from pdfplumber.page import Page

# A gap (in PDF points) between rotated characters wider than this is a word break.
_WORD_GAP = 1.0


@dataclass(frozen=True)
class PageGrid:
    headers: list[str]
    """Course headers, left to right, e.g. 'MEDICINE (University of Colombo)'."""
    rows: dict[str, list[str]]
    """District label as printed -> cell text per header ('' when blank)."""


@dataclass(frozen=True)
class TableRow:
    label: str
    """Text of the first cell, whitespace collapsed ('' if missing)."""
    cells: list[str | None]
    """Text per header column; None where the grid has no cell (merged footer rows)."""


@dataclass(frozen=True)
class PageTable:
    page: int
    headers: list[str]
    rows: list[TableRow]
    """Every grid row under the header row, top to bottom (districts, then footer rows)."""


def _normalise(text: str) -> str:
    return "".join(text.split()).casefold()


def _rotated_text(page: Page, bbox: tuple[float, float, float, float]) -> str:
    chars = [c for c in page.crop(bbox).chars if c["text"].strip()]
    lines: dict[int, list[dict]] = {}
    for char in chars:
        lines.setdefault(round(char["x0"] / 3), []).append(char)

    parts: list[str] = []
    for key in sorted(lines):
        line = sorted(lines[key], key=lambda c: -c["top"])  # rotated text reads bottom-up
        text = line[0]["text"]
        for prev, cur in pairwise(line):
            if prev["top"] - cur["bottom"] > _WORD_GAP:
                text += " "
            text += cur["text"]
        parts.append(text)
    return " ".join(" ".join(parts).split())


def _cell_text(page: Page, bbox: tuple[float, float, float, float] | None) -> str | None:
    if bbox is None:
        return None
    return " ".join((page.crop(bbox).extract_text() or "").split())


def read_page_table(page: Page, page_no: int) -> PageTable | None:
    """Read the cut-off table on a pdfplumber page, or None if the page has no table.

    A page can hold several ruled tables (the cut-off table plus 1-column legend boxes,
    in any order), so the table with the most cells and more than one column is used.
    """
    tables = [t for t in page.find_tables() if t.rows and len(t.rows[0].cells) > 1]
    if not tables:
        return None
    table = max(tables, key=lambda t: sum(len(r.cells) for r in t.rows))
    header_row, *body = table.rows
    headers = [_rotated_text(page, cell) if cell else "" for cell in header_row.cells[1:]]
    rows = []
    for row in body:
        label = _cell_text(page, row.cells[0]) or ""
        cells = [_cell_text(page, cell) for cell in row.cells[1:]]
        rows.append(TableRow(label=label, cells=cells))
    return PageTable(page=page_no, headers=headers, rows=rows)


def read_page_grid(pdf_path: Path | str, page: int) -> PageGrid:
    """Return headers and labelled rows of the cut-off table on a 1-based page."""
    with pdfplumber.open(pdf_path) as pdf:
        table = read_page_table(pdf.pages[page - 1], page)
    if table is None:
        raise ValueError(f"no ruled table on page {page} of {pdf_path}")
    rows = {row.label: [c or "" for c in row.cells] for row in table.rows if row.label}
    return PageGrid(headers=table.headers, rows=rows)


def find_cell(
    pdf_path: Path | str, page: int, course: str, university: str, district: str
) -> str | None:
    """Return the printed text of one cell, or None if the column or row isn't on the page.

    Course and university are matched ignoring case, spaces and `*`/`#` markers.
    """
    grid = read_page_grid(pdf_path, page)
    wanted_course = _normalise(course.replace("*", "").replace("#", ""))
    wanted_university = _normalise(university)
    column = next(
        (
            i
            for i, header in enumerate(grid.headers)
            if _normalise(header.replace("*", "").replace("#", "")).startswith(wanted_course)
            and wanted_university in _normalise(header)
        ),
        None,
    )
    row = next(
        (cells for label, cells in grid.rows.items() if _normalise(label) == _normalise(district)),
        None,
    )
    if column is None or row is None:
        return None
    return row[column]


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if len(args) < 2:
        raise SystemExit("usage: python -m ugc_pipeline.pdf_cells <pdf> <page> [district]")
    grid = read_page_grid(args[0], int(args[1]))
    district = _normalise(args[2]) if len(args) > 2 else None
    for i, header in enumerate(grid.headers, 1):
        print(f"col {i:2}: {header}")
    for label, cells in grid.rows.items():
        if district is None or _normalise(label) == district:
            values = " | ".join(f"{i}={v or '<blank>'}" for i, v in enumerate(cells, 1))
            print(f"{label}: {values}")


if __name__ == "__main__":
    main()
