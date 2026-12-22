"""Generate SYNTHETIC fixture PDFs that mimic the layout of UGC cut-off PDFs.

The values are made up. They are not UGC data, and every page says so. Layout features
copied from the real PDFs (2016/17 to 2025/26):

- landscape page, title lines, then one ruled table per page
- header row: "COURSE OF STUDY / DISTRICT" cell, then one column per course with the
  course and "(University)" printed as rotated text (reading bottom-to-top), wrapped
  onto several vertical lines when long
- 25 district rows in UGC order; cells hold a 4-decimal z-score, "NQC" or nothing
- footer rows under the districts with no column separators (merged), holding legend
  text, plus a separate 1-column legend box below the table
- `*` / `#` markers after course names
- a notice page without a table, an empty artefact column (blank header and cells),
  blocks continuing on the next page, and a page with /Rotate 90 (as in 2016/17)

Run from pipeline/:  uv run python tests/fixtures/make_fixtures.py
Output: tests/fixtures/pdf/*.pdf (committed; regenerate after changing this script).
"""

from __future__ import annotations

import csv
import textwrap
from dataclasses import dataclass, field
from pathlib import Path

from reportlab.pdfgen import canvas

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "pdf"
DISTRICTS_CSV = HERE.parents[2] / "data" / "reference" / "districts.csv"

PAGE = (1190.0, 842.0)  # landscape, points
TABLE_LEFT = 20.0
TABLE_TOP = 90.0  # distance from the top edge
LABEL_W = 100.0
COL_W = 38.0
HEADER_H = 190.0
ROW_H = 14.0
FOOTER_ROWS = 3
FONT = "Helvetica"
FONT_BOLD = "Helvetica-Bold"
WRAP = 26
SYNTHETIC = "SYNTHETIC TEST FIXTURE - NOT REAL UGC DATA"


def district_names(order: list[str] | None = None) -> list[str]:
    with DISTRICTS_CSV.open(newline="", encoding="utf-8") as handle:
        rows = sorted(csv.DictReader(handle), key=lambda r: int(r["ugc_order"]))
    names = [r["name_en"].upper() for r in rows]
    return order or names


@dataclass
class Column:
    course: str  # as printed, including any * / # markers
    university: str  # without parentheses; "" for an empty artefact column
    cells: list[str]  # 25 cells, top to bottom


@dataclass
class Page:
    columns: list[Column] = field(default_factory=list)
    notice_only: bool = False
    rotated: bool = False
    districts: list[str] | None = None
    footer_text: str = "NQC - No Qualified Candidates."


def values(start: float, step: float) -> list[str]:
    return [f"{start - step * i:.4f}" for i in range(25)]


def with_cells(cells: list[str], **overrides: str) -> list[str]:
    """Replace cells by district name, e.g. with_cells(v, MANNAR="NQC")."""
    names = district_names()
    out = list(cells)
    for name, text in overrides.items():
        out[names.index(name.replace("_", " "))] = text
    return out


# ---------------------------------------------------------------------------
# Fixture specs. Tests hard-code a few of these cells as golden values.
# ---------------------------------------------------------------------------

NORMAL = [
    Page(
        columns=[
            Column("MEDICINE", "University of Colombo", values(2.2721, 0.0013)),
            Column("MEDICINE", "University of Peradeniya", values(2.0762, 0.0021)),
            Column("DENTAL SURGERY", "University of Peradeniya", values(1.9512, 0.0100)),
            Column(
                "TRANSLATION STUDIES",
                "Eastern University, Sri Lanka",
                with_cells(values(0.9000, 0.0500), KANDY="-0.4030", GALLE="1.8000"),
            ),
            Column(
                "INDUSTRIAL STATISTICS & MATHEMATICAL FINANCE",
                "University of Colombo",
                values(1.5000, 0.0007),
            ),
        ]
    )
]

MARKERS = [
    Page(
        columns=[
            Column("ARTS *", "University of Colombo", ["1.7686"] * 25),
            Column(
                "ARTS (SP) / MASS MEDIA* #",
                "University of Colombo - Sri Palee Campus",
                with_cells(["1.2500"] * 25, MANNAR="NQC", KILINOCHCHI="NQC"),
            ),
            Column(
                "MUSIC #",
                "University of Jaffna",
                with_cells(values(0.7792, 0.0100), GAMPAHA="NQC", COLOMBO="", BADULLA=""),
            ),
        ]
    )
]

TWO_PAGE = [
    Page(notice_only=True),
    Page(
        columns=[
            Column("ARTS *", "University of Colombo", ["1.7686"] * 25),
            Column("ARTS *", "University of Peradeniya", ["1.6501"] * 25),
            Column("ARTS *", "University of Sri Jayewardenepura", ["1.5999"] * 25),
        ]
    ),
    Page(
        columns=[
            Column("ARTS *", "University of Kelaniya", ["1.5432"] * 25),
            Column("MUSIC #", "University of Sri Jayewardenepura", values(0.9001, 0.0200)),
            Column("", "", [""] * 25),  # empty artefact column, as on 2025/26 p10
        ]
    ),
]

ROTATED = [
    Page(
        rotated=True,
        columns=[
            Column("MEDICINE", "University of Colombo", values(2.2294, 0.0011)),
            Column("MEDICINE", "University of Peradeniya", values(2.0948, 0.0017)),
        ],
    )
]

_SWAPPED = district_names()
_SWAPPED[3], _SWAPPED[4] = _SWAPPED[4], _SWAPPED[3]  # KANDY before MATALE

ERRORS = {
    "error_district_order.pdf": [
        Page(
            districts=_SWAPPED,
            columns=[Column("MEDICINE", "University of Colombo", values(2.2, 0.001))],
        )
    ],
    "error_bad_cell.pdf": [
        Page(
            columns=[
                Column(
                    "MEDICINE",
                    "University of Colombo",
                    with_cells(values(2.2, 0.001), KANDY="2.233"),
                )
            ]
        )
    ],
    "error_unmapped.pdf": [
        Page(
            columns=[
                Column("MEDICINE", "University of Colombo", values(2.2, 0.001)),
                Column("UNDERWATER BASKET WEAVING", "University of Colombo", values(0.5, 0.001)),
                Column("MEDICINE", "University of Atlantis", values(2.1, 0.001)),
            ]
        )
    ],
    "error_footer_value.pdf": [
        Page(
            footer_text="1.2345",
            columns=[Column("MEDICINE", "University of Colombo", values(2.2, 0.001))],
        )
    ],
    "error_empty_column_with_value.pdf": [
        Page(
            columns=[
                Column("MEDICINE", "University of Colombo", values(2.2, 0.001)),
                Column("", "", with_cells([""] * 25, MATARA="1.1111")),
            ]
        )
    ],
}

FIXTURES = {
    "normal.pdf": NORMAL,
    "markers.pdf": MARKERS,
    "two_page.pdf": TWO_PAGE,
    "rotated.pdf": ROTATED,
    **ERRORS,
}


# ---------------------------------------------------------------------------
# Drawing
# ---------------------------------------------------------------------------


def _y(top: float) -> float:
    """Convert a distance from the top edge to reportlab's bottom-up y."""
    return PAGE[1] - top


def _title(c: canvas.Canvas) -> None:
    c.setFont(FONT_BOLD, 11)
    c.drawCentredString(PAGE[0] / 2, _y(30), "UNIVERSITY ADMISSION - ACADEMIC YEAR 2099/2100")
    c.setFont(FONT, 8)
    c.drawCentredString(PAGE[0] / 2, _y(44), SYNTHETIC)
    c.drawCentredString(
        PAGE[0] / 2,
        _y(56),
        'Minimum "Z" Scores for selection to various Courses of Study of Universities',
    )


def _header_lines(column: Column) -> list[str]:
    if not column.course and not column.university:
        return []
    return textwrap.wrap(column.course, WRAP) + textwrap.wrap(f"({column.university})", WRAP)


def _draw_table(c: canvas.Canvas, page: Page) -> None:
    names = page.districts or district_names()
    ncols = len(page.columns)
    left = TABLE_LEFT
    right = left + LABEL_W + COL_W * ncols
    top = TABLE_TOP
    header_bottom = top + HEADER_H
    districts_bottom = header_bottom + ROW_H * 25
    table_bottom = districts_bottom + ROW_H * FOOTER_ROWS

    c.setLineWidth(0.6)
    # Horizontal rules: top, under the header, under each district row, footer rows.
    for top_y in [top, header_bottom] + [
        header_bottom + ROW_H * (i + 1) for i in range(25 + FOOTER_ROWS)
    ]:
        c.line(left, _y(top_y), right, _y(top_y))
    # Vertical rules: outer edges span everything; inner ones stop at the districts.
    c.line(left, _y(top), left, _y(table_bottom))
    c.line(right, _y(top), right, _y(table_bottom))
    for i in range(ncols):
        x = left + LABEL_W + COL_W * i
        c.line(x, _y(top), x, _y(districts_bottom))

    # Header label cell.
    c.setFont(FONT_BOLD, 7)
    c.drawRightString(left + LABEL_W - 4, _y(top + 14), "COURSE OF")
    c.drawRightString(left + LABEL_W - 4, _y(top + 23), "STUDY")
    c.drawString(left + 4, _y(header_bottom - 6), "DISTRICT")

    # Rotated course headers, one vertical line of text per wrapped line.
    c.setFont(FONT_BOLD, 7)
    for i, column in enumerate(page.columns):
        x0 = left + LABEL_W + COL_W * i
        for k, line in enumerate(_header_lines(column)):
            c.saveState()
            c.translate(x0 + 9 + k * 9, _y(header_bottom - 4))
            c.rotate(90)
            c.drawString(0, 0, line)
            c.restoreState()

    # District labels and cells.
    for r, name in enumerate(names):
        baseline = _y(header_bottom + ROW_H * (r + 1) - 4)
        c.setFont(FONT_BOLD, 7.5)
        c.drawString(left + 4, baseline, name)
        c.setFont(FONT, 7.5)
        for i, column in enumerate(page.columns):
            text = column.cells[r]
            if text:
                cx = left + LABEL_W + COL_W * i + COL_W / 2
                c.drawCentredString(cx, baseline, text)

    # Footer rows (merged, no column separators) with legend text.
    c.setFont(FONT, 7)
    c.drawString(left + 4, _y(districts_bottom + ROW_H * 2 - 4), page.footer_text)

    # Separate 1-column legend box under the table.
    box_top = table_bottom + 12
    c.rect(left, _y(box_top + 30), 420, 30)
    c.line(left, _y(box_top + 15), left + 420, _y(box_top + 15))
    c.drawString(left + 4, _y(box_top + 11), "1. NQC - No Qualified Candidates.")
    c.drawString(left + 4, _y(box_top + 26), "2. * - Selection on All Island Merit basis only.")


def _draw_notice(c: canvas.Canvas) -> None:
    c.setFont(FONT_BOLD, 14)
    c.drawString(60, _y(120), "University Grants Commission - Notice")
    c.setFont(FONT, 10)
    c.drawString(60, _y(150), SYNTHETIC)
    c.drawString(60, _y(170), "The following tables show minimum Z-scores (illustrative only).")


def build(path: Path, pages: list[Page]) -> None:
    c = canvas.Canvas(str(path), pagesize=PAGE, invariant=1)
    c.setTitle(SYNTHETIC)
    c.setAuthor("ugc-course-predictor test suite")
    for page in pages:
        c.setPageSize(PAGE)
        c.setPageRotation(90 if page.rotated else 0)
        c.saveState()
        if page.rotated:
            # As in the 2016/17 PDF: the raw MediaBox is portrait with /Rotate 90 and the
            # content is drawn sideways, so viewers (and pdfplumber) see an upright
            # landscape page. reportlab swaps the MediaBox when the page is rotated;
            # this transform turns the drawing to match.
            c.translate(PAGE[1], 0)
            c.rotate(90)
        _title(c)
        if page.notice_only:
            _draw_notice(c)
        else:
            _draw_table(c, page)
        c.restoreState()
        c.showPage()
    c.save()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name, pages in FIXTURES.items():
        build(OUT_DIR / name, pages)
        print(f"wrote {OUT_DIR / name}")


if __name__ == "__main__":
    main()
