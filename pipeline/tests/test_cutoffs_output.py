"""Schema checks on the merged data/processed/cutoffs.parquet."""

import pandas as pd
import pytest

from ugc_pipeline.ingest_reference import CUTOFF_SCHEMA
from ugc_pipeline.reference import REPO_ROOT

CUTOFFS = REPO_ROOT / "data" / "processed" / "cutoffs.parquet"
EXPECTED_YEARS = [f"{y}/{y + 1}" for y in range(2016, 2026)]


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
