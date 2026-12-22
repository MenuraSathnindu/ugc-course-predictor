"""The audit cell reader must read values by grid position, not by text layout."""

import pytest

from ugc_pipeline.pdf_cells import find_cell, read_page_grid
from ugc_pipeline.reference import REPO_ROOT

PDF_DIR = REPO_ROOT / "data" / "external" / "sri-lanka-ugc-cutoffs-dataset" / "data" / "raw"


def _pdf(name: str):
    path = PDF_DIR / name
    if not path.exists():
        pytest.skip(f"{path} not found; run `uv run python ingest_reference.py --fetch`")
    return path


@pytest.mark.needs_pdf
def test_reads_rotated_headers_and_district_rows_2016() -> None:
    grid = read_page_grid(_pdf("COP_2016_2017-ENGLISH.pdf"), page=1)

    assert grid.headers[0] == "MEDICINE (University of Colombo)"
    assert len(grid.rows) == 25
    # pdftotext -layout shows 2.2330 on the Kalutara line; it belongs to Gampaha.
    assert grid.rows["Gampaha"][0] == "2.2330"
    assert grid.rows["Kalutara"][0] == "2.2512"


@pytest.mark.needs_pdf
def test_find_cell_matches_course_and_university_2025() -> None:
    pdf = _pdf("COP_2025_2026-ENGLISH_Final.pdf")

    assert find_cell(pdf, 1, "MEDICINE", "University of Colombo", "Gampaha") == "2.2624"
    assert find_cell(pdf, 1, "MEDICINE", "University of Peradeniya", "gampaha") == "2.0793"


@pytest.mark.needs_pdf
def test_find_cell_reports_nqc_as_printed() -> None:
    pdf = _pdf("COP_2016_2017-ENGLISH.pdf")

    assert find_cell(pdf, 1, "MEDICINE", "University of Colombo", "Kilinochchi") == "NQC"


@pytest.mark.needs_pdf
def test_find_cell_ignores_markers_in_the_course_argument() -> None:
    # Raw course names carry */# markers (e.g. "ARTS *"); the lookup must still match.
    pdf = _pdf("COP_2018_2019-ENGLISH.pdf")

    assert find_cell(pdf, 4, "ARTS *", "Eastern University, Sri Lanka", "Vavuniya") == "1.0985"
    assert find_cell(pdf, 4, "ARTS", "Eastern University, Sri Lanka", "Vavuniya") == "1.0985"


FIXTURES = REPO_ROOT / "pipeline" / "tests" / "fixtures" / "pdf"


def test_picks_the_district_table_not_the_legend_box_on_a_rotated_page() -> None:
    # On this /Rotate 90 page pdfplumber lists the 1-column legend box first.
    grid = read_page_grid(FIXTURES / "rotated.pdf", page=1)

    assert grid.headers == [
        "MEDICINE (University of Colombo)",
        "MEDICINE (University of Peradeniya)",
    ]
    assert grid.rows["GAMPAHA"] == ["2.2283", "2.0931"]
