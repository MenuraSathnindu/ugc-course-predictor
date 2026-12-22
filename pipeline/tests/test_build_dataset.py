"""Merging the reference rows, our extra years and confirmed overrides."""

import pandas as pd
import pytest

from ugc_pipeline.build_dataset import build_cutoffs
from ugc_pipeline.ingest_reference import OUTPUT_COLUMNS
from ugc_pipeline.reference import load_districts

DISTRICT_IDS = [d.id for d in load_districts()]


def block(year: str, source: str, z: float = 1.5, syllabus: str = "combined") -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "academic_year": year,
                "exam_year": int(year[:4]),
                "syllabus": syllabus,
                "uni_code": None,
                "course": "MEDICINE",
                "university": "University of Colombo",
                "district_id": district,
                "z": z,
                "status": "VALUE",
                "all_island_merit": False,
                "aptitude_test": False,
                "source": source,
                "source_pdf": "x.pdf",
                "page": 1,
                "course_name_raw": "MEDICINE",
                "university_raw": "University of Colombo",
            }
            for district in DISTRICT_IDS
        ],
        columns=OUTPUT_COLUMNS,
    )


REFERENCE = pd.concat([block("2016/2017", "ref"), block("2018/2019", "ref")], ignore_index=True)


def test_extra_years_are_appended_with_their_source() -> None:
    merged = build_cutoffs(REFERENCE, extra=[block("2017/2018", "ugc-pdf:COP_2017.pdf")])

    assert len(merged) == 75
    assert set(merged.loc[merged["academic_year"] == "2017/2018", "source"]) == {
        "ugc-pdf:COP_2017.pdf"
    }
    assert list(merged["academic_year"].unique()) == ["2016/2017", "2017/2018", "2018/2019"]


def test_override_replaces_one_reference_cell_and_keeps_its_origin() -> None:
    override = block("2018/2019", "ugc-pdf:COP_2018.pdf", z=1.4242).iloc[[3]]
    merged = build_cutoffs(REFERENCE, extra=[], overrides=override)

    changed = merged[(merged["academic_year"] == "2018/2019") & (merged["source"] != "ref")]
    assert len(changed) == 1
    assert changed.iloc[0]["district_id"] == DISTRICT_IDS[3]
    assert changed.iloc[0]["z"] == pytest.approx(1.4242)
    assert changed.iloc[0]["source"] == "ugc-pdf:COP_2018.pdf"
    assert len(merged) == len(REFERENCE)


def test_override_for_a_cell_not_in_reference_fails() -> None:
    override = block("2017/2018", "ugc-pdf:x.pdf").iloc[[0]]
    with pytest.raises(ValueError, match="not in the reference"):
        build_cutoffs(REFERENCE, extra=[], overrides=override)


def test_extra_year_that_overlaps_reference_fails() -> None:
    with pytest.raises(ValueError, match="already in the reference"):
        build_cutoffs(REFERENCE, extra=[block("2016/2017", "ugc-pdf:x.pdf")])


# --- Handbook join: uni_code, course_id, university_id, stream_quota ---------------------

from ugc_pipeline.build_dataset import attach_handbook  # noqa: E402


def _pair(course: str, university: str, year: str = "2025/2026") -> pd.DataFrame:
    frame = block(year, "ref")
    return frame.assign(course=course, university=university, course_name_raw=course)


def _unicodes(rows: list[tuple[str, str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["academic_year", "uni_code", "course_id", "university_id"])


def test_attach_fills_uni_code_by_year_course_id_and_university_id() -> None:
    cut = pd.concat([_pair("MEDICINE", "Uni X"), _pair("NEW THING", "Uni X")], ignore_index=True)
    out, problems = attach_handbook(
        cut,
        _unicodes([("2025/2026", "001A", "medicine", "uni-x")]),
        course_ids={"MEDICINE": "medicine", "NEW THING": "new-thing"},
        university_ids={"Uni X": "uni-x"},
        stream_quota={},
    )

    med = out[out["course"] == "MEDICINE"]
    assert set(med["uni_code"]) == {"001A"}
    assert set(med["course_id"]) == {"medicine"}
    assert set(med["university_id"]) == {"uni-x"}
    assert out.loc[out["course"] == "NEW THING", "uni_code"].isna().all()
    assert [(p.academic_year, p.course, p.problem) for p in problems] == [
        ("2025/2026", "NEW THING", "unmatched")
    ]


def test_attach_maps_stream_split_columns_to_one_unicode() -> None:
    cut = pd.concat(
        [
            _pair("ARTS (SAB) - A [Arts Stream]", "Uni X"),
            _pair("ARTS (SAB) - B [Commerce Stream]", "Uni X"),
        ],
        ignore_index=True,
    )
    out, problems = attach_handbook(
        cut,
        _unicodes([("2025/2026", "021L", "arts-sab", "uni-x")]),
        course_ids={
            "ARTS (SAB) - A [Arts Stream]": "arts-sab",
            "ARTS (SAB) - B [Commerce Stream]": "arts-sab",
        },
        university_ids={"Uni X": "uni-x"},
        stream_quota={
            "ARTS (SAB) - A [Arts Stream]": "ARTS",
            "ARTS (SAB) - B [Commerce Stream]": "COMMERCE",
        },
    )

    assert problems == []
    assert set(out["uni_code"]) == {"021L"}
    per_district = out.groupby("district_id")["stream_quota"].agg(lambda s: sorted(s))
    assert (per_district.map(tuple) == ("ARTS", "COMMERCE")).all()


def test_attach_reports_ambiguous_matches_without_filling() -> None:
    out, problems = attach_handbook(
        _pair("MEDICINE", "Uni X"),
        _unicodes(
            [("2025/2026", "001A", "medicine", "uni-x"), ("2025/2026", "001Z", "medicine", "uni-x")]
        ),
        course_ids={"MEDICINE": "medicine"},
        university_ids={"Uni X": "uni-x"},
        stream_quota={},
    )

    assert out["uni_code"].isna().all()
    assert [p.problem for p in problems] == ["ambiguous: 001A, 001Z"]


def test_years_without_a_handbook_keep_uni_code_null_and_are_not_problems() -> None:
    out, problems = attach_handbook(
        _pair("MEDICINE", "Uni X", year="2017/2018"),
        _unicodes([("2025/2026", "001A", "medicine", "uni-x")]),
        course_ids={"MEDICINE": "medicine"},
        university_ids={"Uni X": "uni-x"},
        stream_quota={},
    )

    assert out["uni_code"].isna().all()
    assert out["course_id"].eq("medicine").all()
    assert problems == []


def test_merged_schema_adds_the_handbook_columns_after_uni_code() -> None:
    from ugc_pipeline.build_dataset import MERGED_COLUMNS

    assert MERGED_COLUMNS[3:7] == ["uni_code", "course_id", "university_id", "stream_quota"]
    assert [c for c in MERGED_COLUMNS if c not in OUTPUT_COLUMNS] == [
        "course_id",
        "university_id",
        "stream_quota",
    ]
