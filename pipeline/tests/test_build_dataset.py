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
