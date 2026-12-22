"""Web data export (courses, series, districts, universities, streams) and engine fixtures."""

from __future__ import annotations

import gzip
import json
import math

import pandas as pd
import pytest

from ugc_pipeline.backtest import (
    GH_NODES,
    GH_WEIGHTS,
    PARAMS_JSON,
    cdf_raw,
    mixture_cdf,
    preference_walk,
)
from ugc_pipeline.export_web import (
    FIXTURES_DIR,
    MAX_GZIP_BYTES,
    STUDENT_STREAMS,
    WEB_DATA_DIR,
    build_web_data,
)
from ugc_pipeline.reference import REPO_ROOT

CUTOFFS = REPO_ROOT / "data" / "processed" / "cutoffs.parquet"
UNICODES = REPO_ROOT / "data" / "reference" / "unicodes.csv"


def _load(name: str) -> dict:
    return json.loads((WEB_DATA_DIR / name).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def regenerated() -> dict:
    return build_web_data()


@pytest.fixture(scope="module")
def courses() -> dict[str, dict]:
    return {c["uni_code"]: c for c in _load("courses.json")["courses"]}


# --- committed outputs -------------------------------------------------------------------


def test_committed_files_match_a_regeneration(regenerated: dict) -> None:
    assert set(regenerated) == {
        WEB_DATA_DIR / "courses.json",
        WEB_DATA_DIR / "series.json",
        WEB_DATA_DIR / "districts.json",
        WEB_DATA_DIR / "universities.json",
        WEB_DATA_DIR / "streams.json",
        FIXTURES_DIR / "walks.json",
        FIXTURES_DIR / "estimates.json",
    }
    for path, text in regenerated.items():
        assert path.read_text(encoding="utf-8") == text, f"{path.name} is stale"


def test_regeneration_is_deterministic(regenerated: dict) -> None:
    again = build_web_data()
    assert again == regenerated


def test_every_file_carries_the_params_data_version() -> None:
    version = json.loads(PARAMS_JSON.read_text(encoding="utf-8"))["data_version"]
    for name in ("courses.json", "series.json", "districts.json", "universities.json"):
        assert _load(name)["data_version"] == version, name
    assert _load("streams.json")["data_version"] == version


def test_web_data_is_under_the_size_budget() -> None:
    names = ["courses.json", "series.json", "districts.json", "universities.json"]
    names += ["streams.json", "params.json"]
    total = sum(len(gzip.compress((WEB_DATA_DIR / n).read_bytes(), 9)) for n in names)
    assert total < MAX_GZIP_BYTES


# --- courses.json ------------------------------------------------------------------------


def test_every_2025_26_uni_code_is_exported(courses: dict[str, dict]) -> None:
    unicodes = pd.read_csv(UNICODES, dtype=str)
    expected = set(unicodes.loc[unicodes["academic_year"] == "2025/2026", "uni_code"])
    assert set(courses) == expected
    assert len(courses) == 255


def test_course_records_carry_the_handbook_fields(courses: dict[str, dict]) -> None:
    keys = {
        "uni_code",
        "course_code",
        "course_id",
        "university_id",
        "course",
        "university",
        "streams",
        "series",
        "has_subject_prerequisite",
        "rule_note",
        "eligibility_uncertain",
        "aptitude_test",
        "all_island_merit",
        "media",
        "proposed_intake",
        "has_history",
        "open_to_all_streams",
        "source",
    }
    for c in courses.values():
        assert set(c) == keys, c["uni_code"]
        assert c["streams"], c["uni_code"]
        assert all(s in STUDENT_STREAMS for s in c["streams"])
        assert c["series"], c["uni_code"]
        union = sorted({s for se in c["series"] for s in se["streams"]}, key=STUDENT_STREAMS.index)
        assert c["streams"] == union, c["uni_code"]
    assert courses["020S"]["aptitude_test"] is True
    assert courses["020S"]["media"] == ["Sinhala"]
    assert courses["012T"]["media"] == ["English"]
    assert courses["001A"]["media"] == []
    assert [c for c in courses.values() if not c["has_history"]] != []


def test_split_courses_list_one_series_per_stream_quota(courses: dict[str, dict]) -> None:
    tv = {s["stream_quota"]: s["streams"] for s in courses["022R"]["series"]}
    assert tv == {"ANY": list(STUDENT_STREAMS), "COMMERCE": ["COMMERCE"]}
    mit = {s["stream_quota"]: s["streams"] for s in courses["027D"]["series"]}
    assert mit == {"BIO": ["BIO"], "OTHER": ["PHYS"]}  # OTHER is not a student stream
    fbm = {s["stream_quota"]: s["streams"] for s in courses["107L"]["series"]}
    assert fbm == {"BIO+PHYS": ["BIO", "PHYS"], "COMMERCE": ["COMMERCE"]}
    plain = courses["001A"]["series"]
    assert plain == [{"stream_quota": None, "streams": ["BIO"], "stream_group": "BIO"}]


def test_course_eligibility_from_course_stream(courses: dict[str, dict]) -> None:
    assert courses["029W"]["streams"] == list(STUDENT_STREAMS)
    assert courses["029W"]["has_subject_prerequisite"] is True
    assert courses["118D"]["streams"] == ["BIO", "PHYS"]


def test_every_course_series_has_all_25_districts(courses: dict[str, dict]) -> None:
    series = _load("series.json")
    keys = {(r[0], r[1], r[2], r[3]) for r in series["rows"]}
    districts = [d["id"] for d in _load("districts.json")["districts"]]
    assert len(districts) == 25
    for c in courses.values():
        for se in c["series"]:
            for d in districts:
                assert (c["course_id"], c["university_id"], se["stream_quota"], d) in keys


# --- series.json -------------------------------------------------------------------------


def test_series_round_trip_to_cutoffs() -> None:
    doc = _load("series.json")
    cols = doc["columns"]
    assert cols == [
        "course_id",
        "university_id",
        "stream_quota",
        "district_id",
        "stream_group",
        "aptitude",
        "all_island_merit",
        "z",
    ]
    years = doc["years"]
    got: dict[tuple, tuple[str, float | None]] = {}
    for row in doc["rows"]:
        assert len(row[7]) == len(years)
        for year, v in zip(years, row[7], strict=True):
            if v == "-":
                continue
            got[(row[0], row[1], row[2], row[3], year)] = (
                ("NQC", None)
                if v is None
                else (
                    "VALUE",
                    v,
                )
            )
    cut = pd.read_parquet(CUTOFFS)
    cut = cut[cut["syllabus"] != "old"]
    want = {}
    for r in cut.itertuples(index=False):
        quota = None if pd.isna(r.stream_quota) or r.stream_quota == "" else r.stream_quota
        key = (r.course_id, r.university_id, quota, r.district_id, r.academic_year)
        want[key] = (r.status, None if r.status != "VALUE" else float(r.z))
    assert got == want
    assert all(v != 0 for _, v in got.values() if v is not None)


# --- Python reference walk -----------------------------------------------------------------


def _q() -> list[float]:
    return [round(-0.5 + i / 100, 4) for i in range(1, 100)]


def test_walk_slots_and_none_sum_to_one() -> None:
    q = _q()
    items = [(0.1, q, 0.05), None, (-0.2, q, 0.0), (0.4, q, 0.08)]
    slots, none = preference_walk(items)
    assert slots[1] is None
    assert math.fsum([s for s in slots if s is not None]) + none == pytest.approx(1.0, abs=1e-9)


def test_walk_of_one_course_is_its_unclamped_mixture_p() -> None:
    q = _q()
    for x in (-3.0, -0.2, 0.0, 0.3, 3.0):
        slots, none = preference_walk([(x, q, 0.06)])
        assert slots[0] == pytest.approx(mixture_cdf(x, q, 0.06), abs=1e-9)
        assert none == pytest.approx(1 - mixture_cdf(x, q, 0.06), abs=1e-9)
    slots, _ = preference_walk([(-3.0, q, 0.06)])
    assert slots[0] == 0.0  # unclamped inside the walk


def test_walk_conditions_on_the_shared_shock() -> None:
    q = _q()
    items = [(0.0, q, 0.1), (0.0, q, 0.1)]
    _, none = preference_walk(items)
    expected_none = sum(
        w * (1 - cdf_raw(-0.1 * n, q)) ** 2 for n, w in zip(GH_NODES, GH_WEIGHTS, strict=True)
    )
    assert none == pytest.approx(expected_none, abs=1e-12)


# --- fixtures for the TS engine ---------------------------------------------------------------


def test_walk_fixture_has_three_full_walks() -> None:
    doc = json.loads((FIXTURES_DIR / "walks.json").read_text(encoding="utf-8"))
    assert len(doc["walks"]) == 3
    for w in doc["walks"]:
        total = sum(s["p"] for s in w["slots"] if s["p"] is not None) + w["none"]
        assert total == pytest.approx(1.0, abs=1e-6)
        assert w["approximate"] is True
        assert any(c["status"] == "not_eligible" for c in w["courses"]) or w["id"] != "walk-1"
    split = [c for w in doc["walks"] for c in w["courses"] if len(c.get("candidates", [])) > 1]
    assert split, "a split course with more than one eligible series"
    for c in split:
        best = max(c["candidates"], key=lambda s: s["p"])
        assert c["series_used"] == best["stream_quota"]


def test_estimates_fixture_covers_every_fallback_method() -> None:
    doc = json.loads((FIXTURES_DIR / "estimates.json").read_text(encoding="utf-8"))
    methods = {row["method"] for row in doc["estimates"]}
    assert {"own", "f1", "f2", "f3"} <= methods
    assert sum(r["method"] == "own" for r in doc["estimates"]) == 300


# --- Handbook section 2.2.8: courses open to students from different streams -----------------


def test_students_choose_one_of_six_streams() -> None:
    assert STUDENT_STREAMS == ("ARTS", "COMMERCE", "BIO", "PHYS", "ET", "BST")
    streams = _load("streams.json")["streams"]
    assert [s["id"] for s in streams] == list(STUDENT_STREAMS)


def test_section_2_2_8_courses_are_shown_to_every_stream(courses: dict[str, dict]) -> None:
    """OTHER in course_stream marks a 2.2.8 course (eligibility by subjects, not stream):
    the course is shown to all six streams, flagged so the app shows the subject badge."""
    for code in ("026G", "011G", "025A", "066U", "131C", "029W", "141D"):
        assert courses[code]["streams"] == list(STUDENT_STREAMS), code
        assert courses[code]["open_to_all_streams"] is True, code
    for code in ("001A", "118D", "012T", "022R", "027D", "107L"):
        assert courses[code]["open_to_all_streams"] is False, code
    assert courses["118D"]["streams"] == ["BIO", "PHYS"]
    for c in courses.values():
        assert "OTHER" not in c["streams"], c["uni_code"]
        assert all("OTHER" not in se["streams"] for se in c["series"]), c["uni_code"]
