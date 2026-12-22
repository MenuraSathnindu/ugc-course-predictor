"""Handbook parser: synthetic fixtures (tests/fixtures/make_handbook_fixtures.py) and,
when fetched, golden cells on the real 2025/26 Handbook (never committed)."""

from pathlib import Path

import pytest

from ugc_pipeline.handbook import (
    Clause,
    HandbookError,
    course_intakes,
    course_media,
    course_streams,
    extract_year,
    intake_sources,
    media_sources,
    read_aptitude_codes,
    read_clauses,
    read_edd_names,
    read_unicode_list,
    stated_total,
)
from ugc_pipeline.reference import REPO_ROOT

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"
HANDBOOK = FIXTURES / "handbook.pdf"
REAL_2025 = REPO_ROOT / "data" / "raw" / "handbooks" / "2025_2026" / "student_handbook_english.pdf"
REAL_2025_CI = REPO_ROOT / "data" / "external" / "ugc-handbooks" / "2025_2026.pdf"


# --- Uni-Code list --------------------------------------------------------------------


def test_reads_the_unicode_list_across_pages_and_joins_wrapped_names() -> None:
    rows = read_unicode_list(HANDBOOK)

    assert [r.uni_code for r in rows] == ["001A", "019A", "022Y", "022W", "027D", "068E", "104D"]
    assert rows[0].course_raw == "MEDICINE"
    assert rows[0].university_raw == "UNIVERSITY OF COLOMBO"
    assert rows[0].page == 4
    assert rows[3].university_raw == "TRINCOMALEE CAMPUS, EASTERN UNIVERSITY, SRI LANKA"
    assert rows[4].page == 5


def test_ignores_other_tables_that_hold_unicodes() -> None:
    # The O/L requirements table (4 columns too) and the aptitude list are not the list.
    codes = [r.uni_code for r in read_unicode_list(HANDBOOK)]
    assert codes.count("027D") == 1
    assert codes.count("068E") == 1


def test_reads_the_aptitude_list() -> None:
    assert read_aptitude_codes(HANDBOOK) == {"068E": 6}


def test_reads_the_stated_total() -> None:
    assert stated_total(HANDBOOK) == 7


def test_extract_year_fails_when_the_list_disagrees_with_the_stated_total() -> None:
    with pytest.raises(HandbookError, match=r"states 8 Uni-Codes.*found 7"):
        extract_year(FIXTURES / "handbook_bad_total.pdf", "2099/2100")


# --- Section 2.2 clauses ----------------------------------------------------------------


def test_reads_clauses_with_their_course_codes_and_pages() -> None:
    clauses = {c.number: c for c in read_clauses(HANDBOOK)}

    assert clauses["2.2.1.1"].codes == ["019"]
    assert clauses["2.2.1.1 (2)"].codes == ["068", "069"]
    assert clauses["2.2.1.1 (3)"].codes == ["068"]
    assert clauses["2.2.2.5"].codes == ["022"]
    assert clauses["2.2.7"].codes == ["104"]
    assert clauses["2.2.8.2"].codes == ["027"]
    assert clauses["2.2.8.2"].section == "2.2.8"
    assert all(c.page == 2 for c in clauses.values())


def test_intake_is_per_course_code_and_ambiguous_codes_go_to_todo() -> None:
    intakes, todo = course_intakes(read_clauses(HANDBOOK), "2099/2100")

    assert intakes["019"] == 6983
    assert intakes["022"] == 462
    assert intakes["069"] == 300
    assert intakes["068"] is None  # printed twice with different figures (300 and 50)
    assert any("068" in t.question and t.page == 2 for t in todo)


def test_media_only_from_explicit_statements() -> None:
    media, todo = course_media(read_clauses(HANDBOOK), "2099/2100")

    assert media["027"] == "English"
    assert "019" not in media  # nothing stated
    assert "068" not in media  # university-specific statement: not applied to the code
    assert any("University of Jaffna - Tamil" in t.question for t in todo)


def test_streams_from_section_and_explicit_stream_mentions() -> None:
    rows, todo = course_streams(read_clauses(HANDBOOK), "2099/2100")
    streams = {}
    for r in rows:
        streams.setdefault(r.course_code, set()).add(r.stream)

    assert streams["019"] == {"ARTS"}
    assert streams["022"] == {"COMMERCE"}
    assert streams["027"] == {"OTHER", "BIO", "PHYS"}
    assert streams["104"] == {"ET", "BST"}  # interpreted from the required subjects
    assert any("2.2.7" in t.question for t in todo)  # ...so it is listed for confirmation


def test_stream_rows_carry_clause_page_and_prerequisite_flag() -> None:
    rows, _ = course_streams(read_clauses(HANDBOOK), "2099/2100")
    by_code = {r.course_code: r for r in rows}

    assert by_code["027"].clause == "2.2.8.2"
    assert by_code["027"].page == 2
    assert "40%" in by_code["027"].rule_note
    assert "60%" in by_code["022"].rule_note
    assert by_code["027"].has_subject_prerequisite is True  # 'C' grade in named subjects
    assert by_code["022"].has_subject_prerequisite is False  # any three subjects


# --- Section 1.1 EDD list -----------------------------------------------------------------


def test_reads_the_16_edds_in_printed_order() -> None:
    names = read_edd_names(HANDBOOK)

    assert len(names) == 16
    assert names[:3] == ["Nuwara Eliya", "Hambantota", "Jaffna"]
    assert names[-1] == "Ratnapura"


# --- Real 2025/26 Handbook (fetched in CI, never committed) --------------------------------


def _real_2025() -> Path:
    for path in (REAL_2025, REAL_2025_CI):
        if path.exists():
            return path
    pytest.skip("2025/26 Handbook not fetched")


@pytest.mark.needs_pdf
def test_real_2025_26_unicode_list() -> None:
    pdf = _real_2025()
    rows = {r.uni_code: r for r in read_unicode_list(pdf)}

    assert len(rows) == 255 == stated_total(pdf)
    assert (rows["001A"].course_raw, rows["001A"].university_raw, rows["001A"].page) == (
        "MEDICINE",
        "UNIVERSITY OF COLOMBO",
        149,
    )
    assert rows["012W"].university_raw == "TRINCOMALEE CAMPUS, EASTERN UNIVERSITY, SRI LANKA"
    assert rows["141D"].course_raw == "SPORTS SCIENCE"
    aptitude = read_aptitude_codes(pdf)
    assert {"020S", "041S", "023G", "024G"} <= set(aptitude)
    assert set(aptitude.values()) == {158}


@pytest.mark.needs_pdf
def test_real_2025_26_clauses_and_edds() -> None:
    pdf = _real_2025()
    clauses = {c.number: c for c in read_clauses(pdf)}
    intakes, _ = course_intakes(list(clauses.values()), "2025/2026")

    assert clauses["2.2.8.2"].codes == ["027"]
    assert clauses["2.2.8.2"].page == 90
    assert intakes["027"] == 119
    assert intakes["019"] == 6983
    assert read_edd_names(pdf) == [
        "Nuwara Eliya", "Hambantota", "Jaffna", "Kilinochchi", "Mannar", "Mullaitivu",
        "Vavuniya", "Trincomalee", "Batticaloa", "Ampara", "Puttalam", "Anuradhapura",
        "Polonnaruwa", "Badulla", "Monaragala", "Ratnapura",
    ]  # fmt: skip


# --- Regressions found by the data-auditor ----------------------------------------------


def _clause(number: str, codes: list[str], lines: list[str], page: int = 9) -> Clause:
    section = ".".join(number.split(" ")[0].split(".")[:3])
    return Clause(number, "t", section, codes, [None] * len(codes), [], page, lines)


def test_prerequisite_passage_is_not_cut_at_degree_programmes_in_a_sentence() -> None:
    # 2025/26 §2.2.1.1 (1), codes 020/041: the subject conditions follow a sentence that
    # mentions "these two degree programmes".
    clause = _clause(
        "2.2.1.1 (1)",
        ["020", "041"],
        [
            "Required three subjects and the special requirements for these two degree",
            "programmes are given below. Not more than one of Accounting, Economics.",
            "Degree Programme : Bachelor of Arts",
        ],
    )
    rows, _ = course_streams([clause], "2099/2100")
    assert {r.has_subject_prerequisite for r in rows} == {True}


def test_sources_cite_every_clause_of_a_code() -> None:
    clauses = [
        _clause("2.2.1.1 (8)", ["068", "069"], [], page=45),
        _clause("2.2.1.1 (10)", ["068"], [], page=46),
    ]
    assert intake_sources(clauses)["068"] == "§2.2.1.1 (8), PDF p.45; §2.2.1.1 (10), PDF p.46"
    assert intake_sources(clauses)["069"] == "§2.2.1.1 (8), PDF p.45"
    assert media_sources(clauses)["068"] == intake_sources(clauses)["068"]


def test_prerequisite_passage_stops_at_the_programme_description() -> None:
    # 2025/26 §2.2.1.2 (112) and §2.2.2.5 (022): the medium sentence and the degree names
    # after the eligibility text are not subject prerequisites.
    social_work = _clause(
        "2.2.1.2",
        ["112"],
        [
            "Candidates must have three subjects selected according to the conditions.",
            "Duration of the degree programme is 04 years. The medium of instructions is",
            "English.",
        ],
    )
    tv = _clause(
        "2.2.2.5",
        ["022"],
        [
            "Candidates having offered any three subjects are eligible.",
            "Names of the universities and the degree programmes available:",
            "Bachelor of Business Management Honours in Accounting & Finance",
        ],
    )
    rows, _ = course_streams([social_work, tv], "2099/2100")
    assert {r.has_subject_prerequisite for r in rows} == {False}


def test_a_pointer_to_another_clause_counts_as_a_subject_prerequisite() -> None:
    # Approved in PR #3: 2025/26 §2.2.1.2 (112) and §2.2.8.43 (142) take their Arts
    # subjects "according to the conditions specified in the Section 2.2.1.1".
    gis = _clause(
        "2.2.8.43",
        ["142"],
        [
            "Minimum eligibility requirements for admission :",
            "At least 'S' grades in any three subjects in the Arts Stream selected",
            "according to the conditions specified in the Section 2.2.1.1 of this",
            "handbook, Biological Science Stream or Physical Science Stream.",
        ],
    )
    rows, _ = course_streams([gis], "2099/2100")
    assert {r.has_subject_prerequisite for r in rows} == {True}
    assert {r.rule_note for r in rows} == {"§2.2.8.43, PDF p.9; see §2.2.1.1"}


def test_a_clause_naming_its_own_number_is_not_a_pointer() -> None:
    clause = _clause(
        "2.2.1.1",
        ["019"],
        ["Candidates having offered any three subjects (see Section 2.2.1.1) are eligible."],
    )
    rows, _ = course_streams([clause], "2099/2100")
    assert {r.has_subject_prerequisite for r in rows} == {False}
