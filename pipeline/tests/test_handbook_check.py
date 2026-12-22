"""Audit helper: two independent readings of one Handbook page."""

from pathlib import Path

from ugc_pipeline.handbook_check import page_readings, unicode_row

HANDBOOK = Path(__file__).parent / "fixtures" / "pdf" / "handbook.pdf"


def test_both_readers_find_a_unicode_row() -> None:
    plumber, camelot = unicode_row(HANDBOOK, 4, "022W")

    assert plumber == [
        "MANAGEMENT STUDIES (TV)",
        "TRINCOMALEE CAMPUS, EASTERN UNIVERSITY, SRI LANKA",
    ]
    assert camelot == plumber


def test_missing_code_reads_as_none() -> None:
    assert unicode_row(HANDBOOK, 4, "999Z") == (None, None)


def test_page_text_from_two_extractors() -> None:
    readings = page_readings(HANDBOOK, 2)

    assert "(Course Code - 027)" in readings["pdfplumber"]
    assert "(Course Code - 027)" in readings["pdfium"]
