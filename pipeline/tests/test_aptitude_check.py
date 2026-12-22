"""Counting `#` (aptitude test) columns straight from PDF headers."""

from pathlib import Path

from ugc_pipeline.aptitude_check import marker_columns

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"


def test_counts_hash_and_star_columns_from_headers() -> None:
    columns = marker_columns(FIXTURES / "markers.pdf")

    assert len(columns) == 3
    assert sorted(c.header for c in columns if c.aptitude) == [
        "ARTS (SP) / MASS MEDIA* # (University of Colombo - Sri Palee Campus)",
        "MUSIC # (University of Jaffna)",
    ]
    assert sum(c.all_island for c in columns) == 2
    assert {c.page for c in columns} == {1}


def test_skips_pages_without_a_table_and_empty_columns() -> None:
    columns = marker_columns(FIXTURES / "two_page.pdf")

    assert [c.page for c in columns] == [2, 2, 2, 3, 3]
    assert sum(c.aptitude for c in columns) == 1
