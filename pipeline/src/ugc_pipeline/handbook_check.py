"""Read-only audit helper: two independent readings of one UGC Handbook page.

    uv run python -m ugc_pipeline.handbook_check <pdf> <page> [uni_code]

With a Uni-Code: the (course, university) cells of that code's row in the Uni-Code list,
read by the pdfplumber table grid and by camelot lattice (pdfium backend). Without one:
the page text from pdfplumber and from pypdfium2 (independent text extractors). Prints
only; writes nothing.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import camelot
import pdfplumber
import pypdfium2 as pdfium


def _clean(cell: object) -> str:
    return " ".join(str(cell or "").split())


def _row_for(rows: list[list[str]], code: str) -> list[str] | None:
    for row in rows:
        cells = [_clean(c) for c in row]
        if code in cells:
            at = cells.index(code)
            if at >= 2:
                return [cells[at - 2], cells[at - 1]]
    return None


def unicode_row(pdf: Path, page: int, code: str) -> tuple[list[str] | None, list[str] | None]:
    """(course, university) of a Uni-Code row: (pdfplumber, camelot)."""
    with pdfplumber.open(pdf) as doc:
        plumber_rows = [row for t in doc.pages[page - 1].extract_tables() for row in t]
    tables = camelot.read_pdf(str(pdf), pages=str(page), flavor="lattice", backend="pdfium")
    camelot_rows = [row for t in tables for row in t.df.values.tolist()]
    return _row_for(plumber_rows, code), _row_for(camelot_rows, code)


def page_readings(pdf: Path, page: int) -> dict[str, str]:
    with pdfplumber.open(pdf) as doc:
        plumber = doc.pages[page - 1].extract_text() or ""
    document = pdfium.PdfDocument(str(pdf))
    try:
        text = document[page - 1].get_textpage().get_text_range()
    finally:
        document.close()
    return {"pdfplumber": plumber, "pdfium": text.replace("\r\n", "\n")}


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pdf", type=Path)
    parser.add_argument("page", type=int, help="1-based PDF page")
    parser.add_argument("uni_code", nargs="?")
    args = parser.parse_args(argv)
    if args.uni_code:
        plumber, camelot_cells = unicode_row(args.pdf, args.page, args.uni_code)
        print(f"pdfplumber: {plumber}")
        print(f"camelot:    {camelot_cells}")
        print("AGREE" if plumber == camelot_cells and plumber else "DISAGREE OR NOT FOUND")
        return
    for reader, text in page_readings(args.pdf, args.page).items():
        print(f"===== {reader} (PDF p.{args.page}) =====")
        print(text)


if __name__ == "__main__":
    main()
