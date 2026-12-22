"""Cell-by-cell comparison of our extraction against the reference dataset."""

import pandas as pd
import pytest

from ugc_pipeline.reconcile import compare, resolve


def rows(*cells: tuple[str, str, float | None, int]) -> pd.DataFrame:
    """cells: (district_id, status, z, page) for one course-university block."""
    return pd.DataFrame(
        [
            {
                "academic_year": "2099/2100",
                "syllabus": "combined",
                "course": "MEDICINE",
                "university": "University of Colombo",
                "district_id": district,
                "status": status,
                "z": z,
                "page": page,
                "course_name_raw": "MEDICINE",
                "university_raw": "University of Colombo",
                "source_pdf": "x.pdf",
            }
            for district, status, z, page in cells
        ]
    )


OURS = rows(
    ("colombo", "VALUE", 2.2721, 3),
    ("gampaha", "VALUE", 2.2624, 3),
    ("kalutara", "NQC", None, 3),
    ("matale", "VALUE", 1.1111, 3),
)
REFERENCE = rows(
    ("colombo", "VALUE", 2.2721, 1),
    ("gampaha", "VALUE", 2.2642, 1),  # transposed digits
    ("kalutara", "NQC", None, 1),
    ("kandy", "VALUE", 1.5, 1),  # only in reference
)


def test_compare_counts_matches_and_mismatches() -> None:
    result = compare(OURS, REFERENCE)

    assert result.total == 3  # keys present on both sides
    assert result.matches == 2
    assert result.match_pct == pytest.approx(200 / 3)
    assert result.mismatch_pct == pytest.approx(100 / 3)
    assert list(result.only_ours["district_id"]) == ["matale"]
    assert list(result.only_reference["district_id"]) == ["kandy"]


def test_mismatch_lists_both_values_and_pages() -> None:
    mismatch = compare(OURS, REFERENCE).mismatches.iloc[0]

    assert mismatch["district_id"] == "gampaha"
    assert (mismatch["ours"], mismatch["reference"]) == ("2.2624", "2.2642")
    assert (mismatch["page_ours"], mismatch["page_reference"]) == (3, 1)


def test_nqc_versus_value_is_a_mismatch() -> None:
    ours = rows(("colombo", "NQC", None, 1))
    reference = rows(("colombo", "VALUE", 1.0, 1))

    mismatch = compare(ours, reference).mismatches.iloc[0]
    assert (mismatch["ours"], mismatch["reference"]) == ("NQC", "1.0000")


def test_resolve_uses_the_second_reader_as_tie_breaker() -> None:
    mismatches = compare(OURS, REFERENCE).mismatches
    resolved = resolve(mismatches, second_reader=lambda row: "2.2624")
    assert list(resolved["verdict"]) == ["ours"]
    assert list(resolved["second_reader"]) == ["2.2624"]

    assert list(resolve(mismatches, second_reader=lambda row: "2.2642")["verdict"]) == ["reference"]
    assert list(resolve(mismatches, second_reader=lambda row: None)["verdict"]) == ["unresolved"]
    assert list(resolve(mismatches, second_reader=lambda row: "9.9999")["verdict"]) == [
        "unresolved"
    ]
