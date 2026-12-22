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


def read_page_grid(pdf_path: Path | str, page: int) -> PageGrid:
    """Return headers and district rows of the cut-off table on a 1-based page."""
    with pdfplumber.open(pdf_path) as pdf:
        pdf_page = pdf.pages[page - 1]
        tables = pdf_page.find_tables()
        if not tables:
            raise ValueError(f"no ruled table on page {page} of {pdf_path}")
        grid_rows = tables[0].rows

        headers = [_rotated_text(pdf_page, cell) if cell else "" for cell in grid_rows[0].cells[1:]]
        rows: dict[str, list[str]] = {}
        for row in grid_rows[1:]:
            cells = [
                (pdf_page.crop(cell).extract_text() or "").strip() if cell else ""
                for cell in row.cells
            ]
            label = " ".join(cells[0].split())
            if label:
                rows[label] = cells[1:]
    return PageGrid(headers=headers, rows=rows)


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
