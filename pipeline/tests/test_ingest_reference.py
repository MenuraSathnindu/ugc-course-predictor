"""Unit tests for mapping the reference dataset's long format to our cutoffs schema."""

import pandas as pd
import pytest

from ugc_pipeline.ingest_reference import (
    OUTPUT_COLUMNS,
    SOURCE,
    build_course_aliases,
    map_reference,
)
from ugc_pipeline.reference import load_districts

RAW_COLUMNS = [
    "academic_year",
    "exam_year",
    "syllabus_type",
    "course_name",
    "course_name_raw",
    "university",
    "university_raw",
    "course_code",
    "stream",
    "district",
    "cutoff_zscore",
    "status",
    "is_all_island_merit",
    "requires_aptitude_test",
    "source_pdf",
    "source_page",
]


def raw_row(**overrides: str) -> dict[str, str]:
    row = {
        "academic_year": "2016/2017",
        "exam_year": "2016",
        "syllabus_type": "combined",
        "course_name": "MEDICINE",
        "course_name_raw": "MEDICINE",
        "university": "University of Colombo",
        "university_raw": "University of Colombo",
        "course_code": "",
        "stream": "Biological Science",
        "district": "Colombo",
        "cutoff_zscore": "2.2294",
        "status": "PUBLISHED",
        "is_all_island_merit": "False",
        "requires_aptitude_test": "False",
        "source_pdf": "COP_2016_2017-ENGLISH.pdf",
        "source_page": "1",
    }
    row.update(overrides)
    return row


def frame(*rows: dict[str, str]) -> pd.DataFrame:
    return pd.DataFrame(list(rows), columns=RAW_COLUMNS, dtype=str)


@pytest.fixture(scope="module")
def districts():
    return load_districts()


def test_published_value_maps_to_value_with_4dp_z(districts) -> None:
    out = map_reference(frame(raw_row(cutoff_zscore="2.2330", district="Gampaha")), districts)

    row = out.iloc[0]
    assert list(out.columns) == OUTPUT_COLUMNS
    assert row["status"] == "VALUE"
    assert row["z"] == pytest.approx(2.2330, abs=1e-9)
    assert f"{row['z']:.4f}" == "2.2330"
    assert row["district_id"] == "gampaha"
    assert row["academic_year"] == "2016/2017"
    assert row["exam_year"] == 2016
    assert row["syllabus"] == "combined"
    assert row["course"] == "MEDICINE"
    assert row["university"] == "University of Colombo"
    assert pd.isna(row["uni_code"])
    assert row["source"] == SOURCE
    assert row["source_pdf"] == "COP_2016_2017-ENGLISH.pdf"
    assert row["page"] == 1


def test_nqc_maps_to_null_z_never_zero(districts) -> None:
    out = map_reference(frame(raw_row(status="NQC", cutoff_zscore="")), districts)

    assert out.iloc[0]["status"] == "NQC"
    assert pd.isna(out.iloc[0]["z"])


def test_nqc_with_a_number_is_rejected(districts) -> None:
    with pytest.raises(ValueError, match="NQC"):
        map_reference(frame(raw_row(status="NQC", cutoff_zscore="0.0000")), districts)


@pytest.mark.parametrize("bad", ["2.233", "2.23301", "", "abc", "2,2330"])
def test_value_without_exactly_4_decimals_is_rejected(districts, bad: str) -> None:
    with pytest.raises(ValueError, match="4 decimals"):
        map_reference(frame(raw_row(cutoff_zscore=bad)), districts)


def test_unknown_status_is_rejected(districts) -> None:
    with pytest.raises(ValueError, match="status"):
        map_reference(frame(raw_row(status="WITHHELD")), districts)


def test_unknown_district_is_rejected(districts) -> None:
    with pytest.raises(ValueError, match="district"):
        map_reference(frame(raw_row(district="Atlantis")), districts)


def test_district_names_match_case_insensitively(districts) -> None:
    out = map_reference(frame(raw_row(district="NUWARA ELIYA")), districts)

    assert out.iloc[0]["district_id"] == "nuwara-eliya"


def test_markers_map_to_flags(districts) -> None:
    out = map_reference(
        frame(
            raw_row(
                course_name="ARTS (SP) / MASS MEDIA",
                course_name_raw="ARTS (SP) / MASS MEDIA* #",
                is_all_island_merit="True",
                requires_aptitude_test="True",
            )
        ),
        districts,
    )

    row = out.iloc[0]
    assert bool(row["all_island_merit"]) is True
    assert bool(row["aptitude_test"]) is True
    assert row["course"] == "ARTS (SP) / MASS MEDIA"
    assert row["course_name_raw"] == "ARTS (SP) / MASS MEDIA* #"


def test_flags_must_agree_with_markers_in_raw_name(districts) -> None:
    with pytest.raises(ValueError, match="marker"):
        map_reference(
            frame(
                raw_row(course_name_raw="ARTS *", course_name="ARTS", is_all_island_merit="False")
            ),
            districts,
        )


@pytest.mark.parametrize("syllabus", ["old", "new", "combined"])
def test_syllabus_is_kept(districts, syllabus: str) -> None:
    out = map_reference(
        frame(raw_row(academic_year="2019/2020", syllabus_type=syllabus)), districts
    )

    assert out.iloc[0]["syllabus"] == syllabus


def test_unknown_syllabus_is_rejected(districts) -> None:
    with pytest.raises(ValueError, match="syllabus"):
        map_reference(frame(raw_row(syllabus_type="mixed")), districts)


def test_course_aliases_strip_markers_and_track_years() -> None:
    raw = frame(
        raw_row(course_name="ARTS", course_name_raw="ARTS *", academic_year="2016/2017"),
        raw_row(course_name="ARTS", course_name_raw="ARTS  *", academic_year="2018/2019"),
        raw_row(
            course_name="ARTS",
            course_name_raw="ARTS *",
            academic_year="2025/2026",
            district="Gampaha",
        ),
        raw_row(course_name="SIDDHA MEDICINE", course_name_raw="SIDDHA MEDICINE"),
    )
    aliases = build_course_aliases(raw, {"SIDDHA MEDICINE": "SIDDHA MEDICINE & SURGERY"})

    assert list(aliases.columns) == [
        "alias",
        "uni_code",
        "course_name_en",
        "academic_year_from",
        "academic_year_to",
        "notes",
    ]
    arts = aliases[aliases["alias"] == "ARTS"].iloc[0]
    assert arts["course_name_en"] == "ARTS"
    assert (arts["academic_year_from"], arts["academic_year_to"]) == ("2016/2017", "2025/2026")
    assert arts["uni_code"] == ""
    assert len(aliases[aliases["alias"] == "ARTS"]) == 1
    siddha = aliases[aliases["alias"] == "SIDDHA MEDICINE"].iloc[0]
    assert "SIDDHA MEDICINE & SURGERY" in siddha["notes"]
