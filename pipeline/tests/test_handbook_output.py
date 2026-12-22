"""Checks on the committed handbook-derived tables and the uni_code join."""

import re

import pandas as pd
import pytest

from ugc_pipeline.reference import REPO_ROOT, load_districts

REFERENCE = REPO_ROOT / "data" / "reference"
REPORTS = REPO_ROOT / "data" / "reports"
MAPPINGS = REPO_ROOT / "mappings"
UNICODES = REFERENCE / "unicodes.csv"
COURSE_STREAM = REFERENCE / "course_stream.csv"
CUTOFFS = REPO_ROOT / "data" / "processed" / "cutoffs.parquet"

# Handbooks with a text layer, and the total each states in section 3.1.
STATED_TOTALS = {
    "2019/2020": 225,
    "2020/2021": 244,
    "2022/2023": 257,
    "2023/2024": 257,
    "2024/2025": 261,
    "2025/2026": 255,
}
UNICODE_COLUMNS = [
    "academic_year",
    "uni_code",
    "course_raw",
    "university_raw",
    "course_id",
    "university_id",
    "course_proposed_intake",
    "intake_source",
    "media",
    "media_source",
    "aptitude_test",
    "has_history",
    "source_page",
]
STREAM_COLUMNS = [
    "course_code",
    "course_id",
    "stream",
    "rule_note",
    "has_subject_prerequisite",
    "clause",
    "source_page",
    "eligibility_uncertain",
]
STREAMS = {"ARTS", "COMMERCE", "BIO", "PHYS", "ET", "BST", "OTHER"}


@pytest.fixture(scope="module")
def unicodes() -> pd.DataFrame:
    return pd.read_csv(UNICODES, dtype={"uni_code": str, "academic_year": str})


@pytest.fixture(scope="module")
def streams() -> pd.DataFrame:
    return pd.read_csv(COURSE_STREAM, dtype={"course_code": str})


@pytest.fixture(scope="module")
def cutoffs() -> pd.DataFrame:
    return pd.read_parquet(CUTOFFS)


def test_unicodes_schema_and_uniqueness(unicodes: pd.DataFrame) -> None:
    assert list(unicodes.columns) == UNICODE_COLUMNS
    assert not unicodes.duplicated(["academic_year", "uni_code"]).any()
    assert unicodes["uni_code"].map(lambda c: bool(re.fullmatch(r"\d{3}[A-Z]", c))).all()
    assert unicodes["source_page"].gt(0).all()
    assert set(unicodes["aptitude_test"].unique()) <= {True, False}
    assert unicodes["course_raw"].notna().all()
    assert unicodes["university_raw"].notna().all()


def test_intake_and_media_cite_clause_and_page(unicodes: pd.DataFrame) -> None:
    with_intake = unicodes[unicodes["course_proposed_intake"].notna()]
    assert (
        with_intake["intake_source"].str.fullmatch(r"§2\.2\.[\d.]+(?: \(\d+\))?, PDF p\.\d+").all()
    )
    with_media = unicodes[unicodes["media"].notna()]
    assert with_media["media_source"].str.fullmatch(r"§2\.2\.[\d.]+(?: \(\d+\))?, PDF p\.\d+").all()
    assert {lang for value in with_media["media"] for lang in value.split(", ")} <= {
        "Sinhala",
        "Tamil",
        "English",
    }


def test_one_row_per_unicode_per_text_handbook(unicodes: pd.DataFrame) -> None:
    assert unicodes.groupby("academic_year").size().to_dict() == STATED_TOTALS


def test_course_stream_schema(streams: pd.DataFrame) -> None:
    assert list(streams.columns) == STREAM_COLUMNS
    assert set(streams["stream"]) <= STREAMS
    assert streams["course_code"].str.fullmatch(r"\d{3}").all()
    assert set(streams["has_subject_prerequisite"].unique()) <= {True, False}
    assert streams["clause"].str.startswith("2.2.").all()
    assert not streams.duplicated(["course_code", "stream"]).any()


def test_uncertain_eligibility_flags_only_codes_in_the_mapping(streams: pd.DataFrame) -> None:
    # The maintainer lists unsettled codes in mappings/eligibility_uncertain.csv; the app
    # shows them to every stream with a warning.
    uncertain = pd.read_csv(MAPPINGS / "eligibility_uncertain.csv", dtype=str)
    assert list(uncertain.columns) == ["course_code", "reason", "decided"]
    assert set(streams["eligibility_uncertain"].unique()) <= {True, False}
    flagged = set(streams.loc[streams["eligibility_uncertain"], "course_code"])
    # No code is uncertain after PR #3; the file stays (header only) for future years.
    assert flagged == set(uncertain["course_code"]) == set()


def test_029_communication_studies_is_open_to_every_stream(streams: pd.DataFrame) -> None:
    # Maintainer decision in PR #3 (mappings/course_stream_decisions.csv).
    rows = streams[streams["course_code"] == "029"]
    assert set(rows["stream"]) == STREAMS
    assert len(rows) == len(STREAMS)
    assert rows["has_subject_prerequisite"].all()
    assert not rows["eligibility_uncertain"].any()
    assert set(rows["rule_note"]) == {
        "§2.2.1.1(3): any stream; one A/L subject must be a C in Sinhala, Tamil or English; "
        "C in English at O/L (English medium)"
    }
    assert set(rows["clause"].astype(str)) == {"2.2.1.1"}


def test_118_applied_chemistry_is_bio_and_phys(streams: pd.DataFrame) -> None:
    # Maintainer decision in PR #3 (mappings/course_stream_decisions.csv).
    rows = streams[streams["course_code"] == "118"]
    assert sorted(rows["stream"]) == ["BIO", "PHYS"]
    assert rows["has_subject_prerequisite"].all()
    assert not rows["eligibility_uncertain"].any()
    assert set(rows["rule_note"]) == {
        "§2.2.3.32: S in Chemistry and Physics + Biology / Combined Mathematics / "
        "Mathematics / Higher Mathematics / Agricultural Science"
    }


def test_every_2025_26_pair_has_exactly_one_uni_code(cutoffs: pd.DataFrame) -> None:
    pairs = cutoffs[cutoffs["academic_year"] == "2025/2026"]
    per_pair = pairs.groupby(["course", "university"])["uni_code"].agg(
        lambda s: s.dropna().nunique()
    )
    assert (per_pair == 1).all(), per_pair[per_pair != 1].index.tolist()


def test_every_2025_26_pair_has_an_eligible_stream(
    cutoffs: pd.DataFrame, streams: pd.DataFrame
) -> None:
    pairs = cutoffs[cutoffs["academic_year"] == "2025/2026"].drop_duplicates(
        ["course", "university"]
    )
    codes = set(streams["course_code"])
    missing = pairs[~pairs["uni_code"].str[:3].isin(codes)]
    assert missing.empty, missing[["course", "university", "uni_code"]].values.tolist()


def test_split_unicodes_have_two_series_per_district(cutoffs: pd.DataFrame) -> None:
    split = cutoffs[cutoffs["stream_quota"].notna() & cutoffs["uni_code"].notna()]
    assert not split.empty
    # 2019/20 has separate old- and new-syllabus series: syllabus is part of the key.
    keys = ["academic_year", "syllabus", "uni_code", "district_id"]
    groups = split.groupby(keys)["stream_quota"]
    assert (groups.size() == 2).all()
    assert (groups.nunique() == 2).all()


def test_series_key_is_unique(cutoffs: pd.DataFrame) -> None:
    keyed = cutoffs[cutoffs["uni_code"].notna()]
    key = ["academic_year", "syllabus", "uni_code", "stream_quota", "district_id"]
    assert not keyed.duplicated(key).any()


def test_stream_quota_only_on_split_courses(cutoffs: pd.DataFrame) -> None:
    allowed = {"ARTS", "COMMERCE", "BIO", "PHYS", "OTHER", "ANY", "BIO+PHYS"}
    assert set(cutoffs["stream_quota"].dropna()) <= allowed
    split_courses = set(pd.read_csv(REPO_ROOT / "mappings" / "stream_quota.csv")["course"])
    assert set(cutoffs.loc[cutoffs["stream_quota"].notna(), "course"]) <= split_courses


def test_has_history_flags_new_courses(unicodes: pd.DataFrame) -> None:
    gis = unicodes[
        (unicodes["academic_year"] == "2025/2026")
        & (unicodes["course_raw"] == "GEOGRAPHICAL INFORMATION SYSTEMS")
    ]
    assert gis["has_history"].astype(str).tolist() == ["False"]
    med = unicodes[(unicodes["academic_year"] == "2025/2026") & (unicodes["uni_code"] == "001A")]
    assert med["has_history"].astype(str).tolist() == ["True"]


def test_review_reports_exist() -> None:
    for name in ("handbook_todo.md", "rename_candidates.md", "edd_check.md"):
        assert (REPORTS / name).exists(), name
    coverage = (REPORTS / "coverage.md").read_text(encoding="utf-8")
    assert "Handbook" in coverage


def test_districts_csv_edds_match_the_2025_26_handbook() -> None:
    report = (REPORTS / "edd_check.md").read_text(encoding="utf-8")
    edds = sorted(d.name_en for d in load_districts() if d.is_edd)
    assert "Result: MATCH" in report
    for name in edds:
        assert name in report


def test_every_stream_quota_label_has_members(cutoffs: pd.DataFrame) -> None:
    members = pd.read_csv(REFERENCE / "stream_quota_members.csv", dtype=str)
    assert list(members.columns) == ["stream_quota", "stream", "evidence", "rule_note"]
    assert not members.duplicated(["stream_quota", "stream"]).any()
    assert set(members["stream"]) <= STREAMS | {"*REST*"}
    assert set(cutoffs["stream_quota"].dropna()) <= set(members["stream_quota"])
    by_label = members.groupby("stream_quota")["stream"].agg(set)
    assert by_label["ANY"] == STREAMS
    assert by_label["BIO+PHYS"] == {"BIO", "PHYS"}
    # OTHER is a rule, not a fixed list (maintainer decision, PR #3).
    assert by_label["OTHER"] == {"*REST*"}
    rest = members[members["stream"] == "*REST*"]
    assert rest["rule_note"].str.contains("§2.2.8.2", regex=False).all()
    assert rest["rule_note"].str.contains("other relevant subject combinations").all()
    assert members["evidence"].str.len().gt(0).all()


def test_stream_quota_series_resolve_every_split_series(cutoffs: pd.DataFrame) -> None:
    series = pd.read_csv(REFERENCE / "stream_quota_series.csv", dtype=str)
    assert list(series.columns) == ["course_code", "course_id", "stream_quota", "stream", "rule"]
    assert set(series["stream"]) <= STREAMS
    split = cutoffs.dropna(subset=["stream_quota"])
    expected = set(zip(split["course_id"], split["stream_quota"], strict=True))
    assert set(zip(series["course_id"], series["stream_quota"], strict=True)) == expected


def test_mit_series_cover_its_eligible_streams_without_overlap(streams: pd.DataFrame) -> None:
    series = pd.read_csv(REFERENCE / "stream_quota_series.csv", dtype=str)
    mit = series[series["course_code"] == "027"]
    by_quota = mit.groupby("stream_quota")["stream"].agg(set)
    assert set(by_quota.index) == {"BIO", "OTHER"}
    assert by_quota["BIO"].isdisjoint(by_quota["OTHER"])
    eligible = set(streams.loc[streams["course_code"] == "027", "stream"])
    assert by_quota["BIO"] | by_quota["OTHER"] == eligible


def test_handbook_years_without_a_uni_code_are_only_the_known_open_columns(
    cutoffs: pd.DataFrame,
) -> None:
    # Ayurvedic Medicine & Surgery 2019/20-2023/24 and Management (Public) Special 2019/20
    # join via approved aliases (PR #3); this one remains open in handbook_todo.md.
    years = {"2019/2020", "2020/2021", "2022/2023", "2023/2024", "2024/2025", "2025/2026"}
    open_cols = cutoffs[cutoffs["academic_year"].isin(years) & cutoffs["uni_code"].isna()]
    assert set(zip(open_cols["academic_year"], open_cols["course"], strict=True)) == {
        ("2019/2020", "AGRICULTURAL RESOURCE MANAGEMENT & TECHNOLOGY"),
    }


def test_2019_20_management_public_special_has_the_special_course_id(
    unicodes: pd.DataFrame,
) -> None:
    # Its name key collides with MANAGEMENT (PUBLIC) (SPECIAL); an explicit Handbook alias
    # (mappings/handbook_course_aliases.csv) resolves it (PR #3).
    aliases = pd.read_csv(MAPPINGS / "course_aliases.csv", dtype=str, keep_default_na=False)
    special = set(aliases.loc[aliases["alias"] == "MANAGEMENT (PUBLIC) (SPECIAL)", "course_id"])
    row = unicodes[(unicodes["academic_year"] == "2019/2020") & (unicodes["uni_code"] == "028C")]
    assert len(row) == 1
    assert set(row["course_id"]) == special == {"management-public-special"}


def test_split_course_streams_equal_the_union_of_their_series(streams: pd.DataFrame) -> None:
    # A split course admits exactly the streams its stream_quota series admit (PR #3).
    series = pd.read_csv(REFERENCE / "stream_quota_series.csv", dtype=str)
    assert not series.empty
    for code, group in series.groupby("course_code"):
        eligible = set(streams.loc[streams["course_code"] == code, "stream"])
        assert eligible == set(group["stream"]), code
