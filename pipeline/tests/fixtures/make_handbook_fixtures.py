"""Generate synthetic UGC Student Handbook fixture PDFs for the handbook parser tests.

The real Handbooks are the UGC's copyright and are never committed. These PDFs only mimic
the layout the parser relies on (section numbering, '(Course Code - nnn)' lines, the
ruled Uni-Code list, the aptitude-test list, the O/L requirements table and the EDD
list). Every page is labelled as synthetic; names and numbers are made up or generic.

    uv run python tests/fixtures/make_handbook_fixtures.py
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

OUT_DIR = Path(__file__).parent / "pdf"
SYNTHETIC = "SYNTHETIC TEST FIXTURE - NOT REAL UGC HANDBOOK CONTENT"
W, H = A4
FONT = "Helvetica"
LINE = 13

EDD = [
    "Nuwara Eliya", "Hambantota", "Jaffna", "Kilinochchi", "Mannar", "Mullaitivu",
    "Vavuniya", "Trincomalee", "Batticaloa", "Ampara", "Puttalam", "Anuradhapura",
    "Polonnaruwa", "Badulla", "Monaragala", "Ratnapura",
]  # fmt: skip

SECTION_2 = [
    "2.2 G.C.E. (Advanced Level) subject pre-requisites",
    "2.2.1 ARTS STREAM",
    "2.2.1.1 Arts",
    "(Course Code - 019)",
    "(Proposed Intake - 6983)",
    "Candidates must have obtained at least 'S' grades for three subjects considered.",
    "2. Course of Study in Music offered by an institute",
    "(Course Codes : Music - 068; Dance - 069)",
    "(Proposed Intakes : Music - 300; Dance - 300)",
    "Medium : University of Jaffna - Tamil",
    "3. Course of Study in Music offered by a university",
    "(Course Code : 068)",
    "(Proposed Intake - 50)",
    "2.2.2 COMMERCE STREAM",
    "2.2.2.5 Management Studies (TV)",
    "(Course Code - 022)",
    "(Proposed Intake - 462)",
    "Candidates having offered any three subjects are eligible.",
    "At least 60% of the intake will be from the students in the Commerce Stream.",
    "2.2.7 Information Communication Technology",
    "(Course Code - 104)",
    "(Proposed Intake - 1023)",
    "At least 'S' grades for Information & Communication Technology (ICT), Science for",
    "Technology (SFT) and Engineering Technology (ET) or Biosystems Technology (BST).",
    "2.2.8 COURSES OF STUDY FOR WHICH STUDENTS FROM DIFFERENT",
    "SUBJECT STREAMS ARE ELIGIBLE",
    "2.2.8.2 Management and Information Technology (MIT)",
    "(Course Code - 027)",
    "(Proposed Intake - 119)",
    "Having obtained at least a 'C' grade in Combined Mathematics or Physics",
    "(i). Three subjects in Biological Science Stream or Physical Science Stream;",
    "40% from the proposed intake will be selected from the Biological Science Stream.",
    "Medium : English",
]

UNICODE_ROWS = [
    ("MEDICINE", "UNIVERSITY OF COLOMBO", "001A"),
    ("ARTS", "UNIVERSITY OF COLOMBO", "019A"),
    ("MANAGEMENT STUDIES (TV)", "UNIVERSITY OF VAVUNIYA, SRI LANKA", "022Y"),
    ("MANAGEMENT STUDIES (TV)", "TRINCOMALEE CAMPUS, EASTERN UNIVERSITY, SRI\nLANKA", "022W"),
    ("MANAGEMENT AND INFORMATION TECHNOLOGY (MIT)", "UNIVERSITY OF KELANIYA", "027D"),
    ("MUSIC", "UNIVERSITY OF JAFFNA", "068E"),
    ("INFORMATION COMMUNICATION TECHNOLOGY", "UNIVERSITY OF KELANIYA", "104D"),
]


def _label(c: canvas.Canvas) -> None:
    c.setFont(FONT, 7)
    c.drawString(30, 20, SYNTHETIC)
    c.drawString(W - 200, H - 20, "ACADEMIC YEAR 2099/2100")


def _text(c: canvas.Canvas, lines: list[str], top: float = H - 60) -> None:
    c.setFont(FONT, 9)
    y = top
    for line in lines:
        c.drawString(50, y, line)
        y -= LINE


def _table(c: canvas.Canvas, top: float, widths: list[float], rows: list[tuple[str, ...]]) -> float:
    """Draw a fully ruled table; a cell may hold '\n' for a wrapped line."""
    x0 = 50
    heights = [LINE * (1 + max(cell.count("\n") for cell in row)) + 6 for row in rows]
    total_w = sum(widths)
    y = top
    c.setFont(FONT, 8)
    c.line(x0, y, x0 + total_w, y)
    for row, h in zip(rows, heights, strict=True):
        x = x0
        for cell, w in zip(row, widths, strict=True):
            for k, part in enumerate(cell.split("\n")):
                c.drawString(x + 3, y - 11 - k * LINE, part)
            x += w
        y -= h
        c.line(x0, y, x0 + total_w, y)
    x = x0
    for w in [0, *widths]:
        x += w
        c.line(x, top, x, y)
    return y


def build(path: Path, *, stated_total: int) -> None:
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    c.setTitle(SYNTHETIC)

    # Page 1: section 1.1 EDD list, laid out in three columns like the real Handbook.
    _label(c)
    _text(c, ["1.1 Admissions Policy", "The 16 districts categorized as 'educationally"])
    c.drawString(50, H - 60 - 2 * LINE, "disadvantaged' are,")
    for k, name in enumerate(EDD):
        col, row = divmod(k, 6)
        c.drawString(60 + col * 160, H - 60 - (4 + row) * LINE, f"{k + 1}. {name}")
    c.drawString(50, H - 60 - 12 * LINE, "Above calculations are done based on population data.")
    c.showPage()

    # Page 2: section 2.2 clauses.
    _label(c)
    _text(c, SECTION_2)
    c.showPage()

    # Page 3: section 3.1 statement of the total.
    _label(c)
    _text(
        c,
        [
            "3.1 Introduction to Uni-Codes system",
            f"4. In total, there are {stated_total} Uni-Codes.",
        ],
    )
    c.showPage()

    # Pages 4-5: the Uni-Code list, header repeated on each page.
    header = ("", "COURSE OF STUDY", "UNIVERSITY", "UNI - CODE")
    widths = [20, 220, 220, 50]
    for chunk in (UNICODE_ROWS[:4], UNICODE_ROWS[4:]):
        _label(c)
        _table(c, H - 60, widths, [header, *[("o", *row) for row in chunk]])
        c.showPage()

    # Page 6: O/L requirements table (has Uni-Codes, must be ignored) and aptitude list.
    _label(c)
    c.setFont(FONT, 9)
    c.drawString(50, H - 45, "G.C.E. (ORDINARY LEVEL) EXAMINATION REQUIREMENTS")
    bottom = _table(
        c,
        H - 60,
        [60, 200, 40, 40],
        [("Uni-Codes", "Course of Study", "Eng.", "Mat."), ("027D", "MIT", "C", "B")],
    )
    c.drawString(50, bottom - 30, "REQUIREMENT TO PASS THE PRACTICAL/ APTITUDE TEST")
    _table(
        c,
        bottom - 45,
        [200, 220, 60],
        [
            ("Course of Study", "University / Campus / Institute", "Uni-Code"),
            ("MUSIC", "UNIVERSITY OF JAFFNA", "068E"),
        ],
    )
    c.showPage()
    c.save()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    build(OUT_DIR / "handbook.pdf", stated_total=len(UNICODE_ROWS))
    build(OUT_DIR / "handbook_bad_total.pdf", stated_total=len(UNICODE_ROWS) + 1)
    print(f"wrote handbook fixtures to {OUT_DIR}")


if __name__ == "__main__":
    main()
