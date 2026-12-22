"""districts.csv ugc_order must match the district row order printed in real UGC PDFs.

The order is read from the PDFs (not hard-coded) so it cannot drift again. The PDFs come
from the reference dataset fetched into data/external/ (`ingest_reference.py --fetch`);
the test is skipped when they are absent.
"""

from pathlib import Path

import pdfplumber
import pytest

from ugc_pipeline.reference import REPO_ROOT, load_districts

PDF_DIR = REPO_ROOT / "data" / "external" / "sri-lanka-ugc-cutoffs-dataset" / "data" / "raw"
SAMPLE_PDFS = ["COP_2016_2017-ENGLISH.pdf", "COP_2025_2026-ENGLISH_Final.pdf"]

# District labels sit in the left-most column of every table page.
LEFT_COLUMN_MAX_X = 110


def _normalise(text: str) -> str:
    return " ".join(text.split()).casefold()


def read_district_row_order(pdf_path: Path, known_names: set[str]) -> list[str]:
    """Return district names in top-to-bottom order from page 1 of a UGC cut-off PDF."""
    with pdfplumber.open(pdf_path) as pdf:
        words = pdf.pages[0].extract_words()

    lines: dict[int, list[dict]] = {}
    for word in words:
        if word["x0"] < LEFT_COLUMN_MAX_X:
            lines.setdefault(round(word["top"]), []).append(word)

    by_normalised = {_normalise(name): name for name in known_names}
    order: list[str] = []
    for top in sorted(lines):
        label = _normalise(" ".join(w["text"] for w in sorted(lines[top], key=lambda w: w["x0"])))
        if label in by_normalised:
            order.append(by_normalised[label])
    return order


@pytest.mark.needs_pdf
@pytest.mark.parametrize("pdf_name", SAMPLE_PDFS)
def test_ugc_order_matches_district_rows_in_pdf(pdf_name: str) -> None:
    pdf_path = PDF_DIR / pdf_name
    if not pdf_path.exists():
        pytest.skip(f"{pdf_path} not found; run `uv run python ingest_reference.py --fetch`")

    districts = load_districts()
    from_pdf = read_district_row_order(pdf_path, {d.name_en for d in districts})

    assert len(from_pdf) == 25, f"found {len(from_pdf)} district rows in {pdf_name}: {from_pdf}"
    assert [d.name_en for d in districts] == from_pdf
