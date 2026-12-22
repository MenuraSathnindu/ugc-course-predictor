"""Checks on the committed output data/processed/cutoffs_reference.parquet."""

import csv

import pandas as pd
import pytest

from ugc_pipeline.reference import REPO_ROOT, load_districts

OUTPUT = REPO_ROOT / "data" / "processed" / "cutoffs_reference.parquet"
COURSE_ALIASES = REPO_ROOT / "mappings" / "course_aliases.csv"

# Rows per (academic_year, syllabus): courses x 25 districts, as published by the
# reference dataset's extraction report.
EXPECTED_ROWS = {
    ("2016/2017", "combined"): 5325,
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
    assert OUTPUT.exists(), f"{OUTPUT} missing; run `uv run python ingest_reference.py`"
    return pd.read_parquet(OUTPUT)


def test_row_counts_per_year(cutoffs: pd.DataFrame) -> None:
    counts = cutoffs.groupby(["academic_year", "syllabus"]).size().to_dict()
    assert counts == EXPECTED_ROWS
    assert len(cutoffs) == 61050


def test_25_districts_per_course_university_year(cutoffs: pd.DataFrame) -> None:
    keys = ["academic_year", "syllabus", "course", "university"]
    per_block = cutoffs.groupby(keys)["district_id"].nunique()
    assert (per_block == 25).all(), per_block[per_block != 25].head()
    assert not cutoffs.duplicated([*keys, "district_id"]).any()


def test_district_ids_are_known(cutoffs: pd.DataFrame) -> None:
    assert set(cutoffs["district_id"]) == {d.id for d in load_districts()}


def test_z_within_range(cutoffs: pd.DataFrame) -> None:
    z = cutoffs["z"].dropna()
    assert z.between(-3.5, 3.5).all(), z[~z.between(-3.5, 3.5)].head()


def test_z_has_at_most_4_decimals(cutoffs: pd.DataFrame) -> None:
    z = cutoffs["z"].dropna()
    assert ((z * 10_000).round() - z * 10_000).abs().max() < 1e-6


def test_nqc_is_never_zero(cutoffs: pd.DataFrame) -> None:
    nqc = cutoffs[cutoffs["status"] == "NQC"]
    assert len(nqc) > 0
    assert nqc["z"].isna().all(), "NQC must be stored as null, never 0"


def test_status_and_z_agree(cutoffs: pd.DataFrame) -> None:
    assert set(cutoffs["status"]) <= {"VALUE", "NQC", "NOT_OFFERED"}
    assert cutoffs.loc[cutoffs["status"] == "VALUE", "z"].notna().all()
    assert cutoffs.loc[cutoffs["status"] != "VALUE", "z"].isna().all()


def test_2019_20_has_old_and_new_syllabus(cutoffs: pd.DataFrame) -> None:
    syllabi = set(cutoffs.loc[cutoffs["academic_year"] == "2019/2020", "syllabus"])
    assert syllabi == {"old", "new"}


def test_every_row_keeps_provenance(cutoffs: pd.DataFrame) -> None:
    for column in ["source", "source_pdf", "page"]:
        assert cutoffs[column].notna().all(), column
    assert (cutoffs["page"] >= 1).all()


def test_uni_code_is_null_until_handbook_phase(cutoffs: pd.DataFrame) -> None:
    assert cutoffs["uni_code"].isna().all()


def test_every_course_is_in_course_aliases(cutoffs: pd.DataFrame) -> None:
    with COURSE_ALIASES.open(newline="", encoding="utf-8") as handle:
        canonical = {row["course_name_en"] for row in csv.DictReader(handle)}
    missing = set(cutoffs["course"]) - canonical
    assert not missing, sorted(missing)[:10]
