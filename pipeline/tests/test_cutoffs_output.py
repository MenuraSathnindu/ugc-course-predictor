"""Schema checks on the merged data/processed/cutoffs.parquet."""

import pandas as pd
import pytest

from ugc_pipeline.ingest_reference import CUTOFF_SCHEMA
from ugc_pipeline.reference import REPO_ROOT

CUTOFFS = REPO_ROOT / "data" / "processed" / "cutoffs.parquet"
EXPECTED_YEARS = [f"{y}/{y + 1}" for y in range(2016, 2026)]

# Rows per (academic_year, syllabus): the reference counts (test_reference_output.py)
# plus our own 2017/18 extraction (219 course-university pairs x 25 districts).
EXPECTED_ROWS = {
    ("2016/2017", "combined"): 5325,
    ("2017/2018", "combined"): 5475,
    ("2018/2019", "combined"): 5550,
    ("2019/2020", "new"): 5700,
    ("2019/2020", "old"): 5700,
    ("2020/2021", "new"): 6175,
    ("2021/2022", "combined"): 6375,
    ("2022/2023", "combined"): 6525,
    ("2023/2024", "combined"): 6550,
    ("2024/2025", "combined"): 6650,
    ("2025/2026", "combined"): 6500,
}


@pytest.fixture(scope="module")
def cutoffs() -> pd.DataFrame:
    assert CUTOFFS.exists(), f"{CUTOFFS} missing; run `uv run python -m ugc_pipeline.build_dataset`"
    return pd.read_parquet(CUTOFFS)


def test_matches_the_cutoffs_schema(cutoffs: pd.DataFrame) -> None:
    CUTOFF_SCHEMA.validate(cutoffs)


def test_25_districts_per_course_university_year(cutoffs: pd.DataFrame) -> None:
    keys = ["academic_year", "syllabus", "course", "university"]
    per_block = cutoffs.groupby(keys)["district_id"].nunique()
    assert (per_block == 25).all(), per_block[per_block != 25].head()


def test_z_in_range_with_4_decimals(cutoffs: pd.DataFrame) -> None:
    z = cutoffs["z"].dropna()
    assert z.between(-3.5, 3.5).all()
    assert ((z * 10_000).round() - z * 10_000).abs().max() < 1e-6


def test_nqc_means_z_is_null(cutoffs: pd.DataFrame) -> None:
    assert cutoffs.loc[cutoffs["status"] == "NQC", "z"].isna().all()


def test_every_year_from_2016_17_to_2025_26_is_present(cutoffs: pd.DataFrame) -> None:
    assert sorted(cutoffs["academic_year"].unique()) == EXPECTED_YEARS


def test_2019_20_has_old_and_new_syllabus(cutoffs: pd.DataFrame) -> None:
    assert {"old", "new"} <= set(cutoffs.loc[cutoffs["academic_year"] == "2019/2020", "syllabus"])


def test_every_row_says_where_it_came_from(cutoffs: pd.DataFrame) -> None:
    sources = cutoffs["source"]
    assert sources.notna().all()
    assert (
        sources.str.startswith("ugc-pdf:")
        | sources.str.startswith("madukamalruk/sri-lanka-ugc-cutoffs-dataset@")
    ).all()
    assert cutoffs["page"].notna().all()


def test_row_counts_per_year(cutoffs: pd.DataFrame) -> None:
    counts = cutoffs.groupby(["academic_year", "syllabus"]).size().to_dict()
    assert counts == EXPECTED_ROWS
    assert len(cutoffs) == 66525


def test_2017_18_comes_from_the_official_pdf(cutoffs: pd.DataFrame) -> None:
    rows = cutoffs[cutoffs["academic_year"] == "2017/2018"]
    assert set(rows["source"]) == {"ugc-pdf:2021_COP_2017_2018-ENGLISH.pdf"}
    assert set(rows["page"]) == set(range(1, 9))


def test_star_courses_keep_per_district_values(cutoffs: pd.DataFrame) -> None:
    """`*` = selection on all-island merit, but the published cut-off can still differ
    by district (district floor rule): ARTS * did so in 2016/17-2020/21. Every * block
    must keep its 25 per-district rows, never collapsed to one value."""
    star = cutoffs[cutoffs["all_island_merit"]]
    keys = ["academic_year", "syllabus", "course", "university"]
    assert (star.groupby(keys)["district_id"].nunique() == 25).all()

    early = star[
        star["academic_year"].isin([f"{y}/{y + 1}" for y in range(2016, 2021)])
        & (star["status"] == "VALUE")
    ]
    distinct = early.groupby(keys)["z"].nunique()
    assert (distinct > 1).any(), "no * course varies by district in 2016/17-2020/21"
