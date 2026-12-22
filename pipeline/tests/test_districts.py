"""Reference table checks for data/reference/districts.csv."""

import pytest

from ugc_pipeline.reference import District, load_districts

UGC_ORDER = [
    "Colombo",
    "Gampaha",
    "Kalutara",
    "Kandy",
    "Matale",
    "Nuwara Eliya",
    "Galle",
    "Matara",
    "Hambantota",
    "Jaffna",
    "Kilinochchi",
    "Mannar",
    "Vavuniya",
    "Mullaitivu",
    "Batticaloa",
    "Ampara",
    "Trincomalee",
    "Kurunegala",
    "Puttalam",
    "Anuradhapura",
    "Polonnaruwa",
    "Badulla",
    "Monaragala",
    "Ratnapura",
    "Kegalle",
]

EDDS = {
    "Nuwara Eliya",
    "Hambantota",
    "Jaffna",
    "Kilinochchi",
    "Mannar",
    "Mullaitivu",
    "Vavuniya",
    "Trincomalee",
    "Batticaloa",
    "Ampara",
    "Puttalam",
    "Anuradhapura",
    "Polonnaruwa",
    "Badulla",
    "Monaragala",
    "Ratnapura",
}


@pytest.fixture(scope="module")
def districts() -> list[District]:
    return load_districts()


def test_there_are_25_districts(districts: list[District]) -> None:
    assert len(districts) == 25


def test_there_are_16_educationally_disadvantaged_districts(districts: list[District]) -> None:
    assert sum(d.is_edd for d in districts) == 16


def test_edd_flags_match_the_official_list(districts: list[District]) -> None:
    assert {d.name_en for d in districts if d.is_edd} == EDDS


def test_districts_are_in_ugc_column_order(districts: list[District]) -> None:
    assert [d.name_en for d in districts] == UGC_ORDER
    assert [d.ugc_order for d in districts] == list(range(1, 26))


def test_ids_are_unique_slugs(districts: list[District]) -> None:
    ids = [d.id for d in districts]
    assert len(set(ids)) == 25
    for district_id in ids:
        assert district_id == district_id.lower()
        assert " " not in district_id
