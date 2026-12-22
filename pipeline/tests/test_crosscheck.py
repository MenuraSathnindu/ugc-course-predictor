"""Independent second readings of extracted cells (camelot, or raw word coordinates)."""

from pathlib import Path

import pytest

from ugc_pipeline.crosscheck import camelot_cells, crosscheck, header_key, word_cells
from ugc_pipeline.extract_pdf import YearSpec, extract_pdf

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"
SPEC = YearSpec(academic_year="2099/2100", exam_year=2099, syllabus="combined")
MED_COLOMBO = header_key("MEDICINE", "University of Colombo")
TRANSLATION = header_key("TRANSLATION STUDIES", "Eastern University, Sri Lanka")
MUSIC_JAFFNA = header_key("MUSIC #", "University of Jaffna")


@pytest.fixture(scope="module")
def normal_rows():
    return extract_pdf(FIXTURES / "normal.pdf", SPEC).rows


def test_header_key_ignores_spacing_and_case() -> None:
    assert header_key("ARTS (SP) / MASS MEDIA* #", "University of Colombo") == header_key(
        "arts (sp)/mass media *#", "University  of Colombo"
    )


def test_camelot_reads_cells_by_header_and_district() -> None:
    cells = camelot_cells(FIXTURES / "normal.pdf", 1)
    assert cells[(MED_COLOMBO, "gampaha")] == "2.2708"
    assert cells[(TRANSLATION, "kandy")] == "-0.4030"


def test_word_coordinates_read_cells_without_the_grid() -> None:
    cells = word_cells(FIXTURES / "normal.pdf", 1)
    assert cells[(MED_COLOMBO, "gampaha")] == "2.2708"
    assert cells[(TRANSLATION, "galle")] == "1.8000"
    markers = word_cells(FIXTURES / "markers.pdf", 1)
    assert markers[(MUSIC_JAFFNA, "gampaha")] == "NQC"
    assert markers[(MUSIC_JAFFNA, "colombo")] == ""


def test_word_coordinates_work_on_a_rotated_page() -> None:
    cells = word_cells(FIXTURES / "rotated.pdf", 1)
    assert cells[(MED_COLOMBO, "gampaha")] == "2.2283"


def test_extraction_agrees_with_camelot(normal_rows) -> None:
    result = crosscheck(normal_rows, FIXTURES / "normal.pdf", camelot_pages=set())

    assert result.checked == 125
    assert result.disagreements == []
    assert result.unchecked == []
    assert result.readers == {1: "camelot"}


def test_pages_extracted_with_camelot_are_checked_with_word_coordinates(normal_rows) -> None:
    result = crosscheck(normal_rows, FIXTURES / "normal.pdf", camelot_pages={1})

    assert result.readers == {1: "words"}
    assert result.checked == 125
    assert result.disagreements == []


def test_a_wrong_value_is_a_disagreement(normal_rows) -> None:
    tampered = normal_rows.copy()
    target = (
        (tampered["course"] == "MEDICINE")
        & (tampered["university"] == "University of Colombo")
        & (tampered["district_id"] == "gampaha")
    )
    tampered.loc[target, "z"] = 2.2709

    result = crosscheck(tampered, FIXTURES / "normal.pdf", camelot_pages=set())

    assert len(result.disagreements) == 1
    disagreement = result.disagreements[0]
    assert (disagreement["extracted"], disagreement["second_reader"]) == ("2.2709", "2.2708")
    assert disagreement["page"] == 1
    assert disagreement["district_id"] == "gampaha"
