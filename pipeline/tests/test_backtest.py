"""Back-test: estimators, fallbacks, residual pools, P(admit), golden fixture."""

from __future__ import annotations

import itertools
import json
import random
from dataclasses import replace

import pytest

from ugc_pipeline.backtest import (
    GRID,
    HELD_OUT,
    MIN_POOL,
    P_MAX,
    P_MIN,
    TUNING_ORIGINS,
    Context,
    EstimatorConfig,
    Obs,
    PoolKey,
    SeriesKey,
    build_dataset,
    build_pools,
    choose_estimator,
    data_version,
    dumps,
    golden_document,
    label_for,
    load_inputs,
    own_estimate,
    p_admit,
    resolve_pool,
)
from ugc_pipeline.reference import REPO_ROOT

PARAMS_JSON = REPO_ROOT / "web" / "public" / "data" / "params.json"
GOLDEN_JSON = REPO_ROOT / "web" / "src" / "engine" / "__fixtures__" / "golden.json"
BACKTEST_MD = REPO_ROOT / "data" / "reports" / "backtest.md"


def yr(i: int) -> str:
    return f"{2016 + i}/{2017 + i}"


def rec(
    course: str,
    univ: str,
    district: str,
    year: str,
    z: float | None,
    *,
    quota: str | None = None,
    syllabus: str = "combined",
    aptitude: bool = False,
    star: bool = False,
) -> dict[str, object]:
    return {
        "course_id": course,
        "university_id": univ,
        "stream_quota": quota,
        "district_id": district,
        "academic_year": year,
        "syllabus": syllabus,
        "status": "NQC" if z is None else "VALUE",
        "z": z,
        "aptitude_test": aptitude,
        "all_island_merit": star,
    }


NAIVE = EstimatorConfig("naive")
EWM = EstimatorConfig("ewm", weights=(0.5, 0.3, 0.2))
MEDIAN3 = EstimatorConfig("median3")
TREND = EstimatorConfig("ewm_trend", weights=(0.5, 0.3, 0.2), damping=0.5)


# --- own-series estimators ---------------------------------------------------------------


def test_own_estimators_on_three_years() -> None:
    history = [(yr(0), 1.0), (yr(1), 1.2), (yr(2), 1.6)]
    assert own_estimate(history, NAIVE) == pytest.approx(1.6)
    assert own_estimate(history, EWM) == pytest.approx(0.5 * 1.6 + 0.3 * 1.2 + 0.2 * 1.0)
    assert own_estimate(history, MEDIAN3) == pytest.approx(1.2)
    # least-squares slope over years 2016, 2017, 2018 is 0.3; damped by 0.5
    assert own_estimate(history, TREND) == pytest.approx(1.36 + 0.5 * 0.3)


def test_only_the_last_three_values_count() -> None:
    history = [(yr(0), 9.0), (yr(1), 1.0), (yr(2), 1.2), (yr(3), 1.6)]
    assert own_estimate(history, MEDIAN3) == pytest.approx(1.2)
    assert own_estimate(history, EWM) == pytest.approx(1.36)


def test_ewm_renormalises_weights_with_fewer_than_three_values() -> None:
    history = [(yr(0), 1.0), (yr(1), 2.0)]
    assert own_estimate(history, EWM) == pytest.approx((0.5 * 2.0 + 0.3 * 1.0) / 0.8)
    assert own_estimate(history, MEDIAN3) == pytest.approx(1.5)
    assert own_estimate([(yr(0), 1.0)], TREND) == pytest.approx(1.0)


def test_trend_slope_uses_the_year_gap() -> None:
    # 2016 -> 2018 is two years: slope 0.25 per year, not 0.5
    history = [(yr(0), 1.0), (yr(2), 1.5)]
    cfg = EstimatorConfig("ewm_trend", weights=(1.0, 0.0, 0.0), damping=1.0)
    assert own_estimate(history, cfg) == pytest.approx(1.5 + 0.25)


# --- confidence and fallbacks ------------------------------------------------------------


def _fallback_dataset():
    rows = []
    for i, z in enumerate([1.0, 1.1, 1.2]):
        rows += [rec("a", "u1", "d1", yr(i), z), rec("a", "u1", "d2", yr(i), z + 0.2)]
        rows += [rec("b", "u1", "d1", yr(i), 0.8), rec("b", "u2", "d1", yr(i), 0.5)]
    rows += [rec("a", "u1", "d4", yr(1), 1.5)]  # one own year
    rows += [rec("a", "u1", "d5", yr(i), None) for i in range(3)]  # NQC only
    return build_dataset(rows, edd={"d2"}, stream_groups={("a", None): "BIO"})


def test_confidence_levels() -> None:
    ctx = Context(_fallback_dataset(), before=yr(3))
    high = ctx.predict(SeriesKey("a", "u1", None, "d1"), EWM)
    assert (high.confidence, high.method, high.own_years) == ("high", "own", 3)
    medium = ctx.predict(SeriesKey("a", "u1", None, "d4"), EWM)
    assert (medium.confidence, medium.method, medium.estimate) == ("medium", "own", 1.5)


def test_nqc_only_series_is_low_confidence_with_the_fallback() -> None:
    ctx = Context(_fallback_dataset(), before=yr(3))
    pred = ctx.predict(SeriesKey("a", "u1", None, "d5"), EWM)
    assert (pred.confidence, pred.method, pred.own_years) == ("low", "f1", 0)
    # same course+university, all districts, latest year (2018/19): d1 1.2, d2 1.4
    assert pred.estimate == pytest.approx(1.3)


def test_fallback_two_uses_other_universities_plus_a_university_offset() -> None:
    ctx = Context(_fallback_dataset(), before=yr(3))
    pred = ctx.predict(SeriesKey("a", "u2", None, "d1"), EWM)
    # u1 has 1.2 at d1 in 2018/19; u2 runs 0.3 below u1 on course b
    assert (pred.confidence, pred.method) == ("low", "f2")
    assert pred.estimate == pytest.approx(1.2 - 0.3)


def test_fallback_three_is_the_course_family_median() -> None:
    ctx = Context(_fallback_dataset(), before=yr(3))
    pred = ctx.predict(SeriesKey("a", "u3", None, "d9"), EWM)
    # course a in its latest year (2018/19): d1 1.2, d2 1.4 -> 1.3
    assert (pred.confidence, pred.method) == ("low", "f3")
    assert pred.estimate == pytest.approx(1.3)


def test_no_estimate_without_any_history() -> None:
    ctx = Context(_fallback_dataset(), before=yr(3))
    pred = ctx.predict(SeriesKey("zzz", "u1", None, "d1"), EWM)
    assert pred.estimate is None
    assert pred.confidence is None
    assert pred.reason


def test_old_syllabus_rows_are_dropped_and_new_kept() -> None:
    rows = [
        rec("a", "u1", "d1", "2019/2020", 1.0, syllabus="old"),
        rec("a", "u1", "d1", "2019/2020", 1.4, syllabus="new"),
    ]
    ds = build_dataset(rows, edd=set(), stream_groups={})
    (series,) = ds.series.values()
    assert series.obs == (Obs("2019/2020", "VALUE", 1.4, False),)


# --- no look-ahead -----------------------------------------------------------------------


def _random_dataset(rng: random.Random, perturb_from: str | None = None):
    rows = []
    for course in ("a", "b", "c"):
        for univ in ("u1", "u2", "u3"):
            if rng.random() < 0.2:
                continue
            for district in ("d1", "d2", "d3"):
                base = rng.uniform(-0.5, 2.0)
                for i in range(10):
                    if rng.random() < 0.15:
                        continue
                    z = None if rng.random() < 0.15 else round(base + rng.gauss(0, 0.2), 4)
                    rows.append(rec(course, univ, district, yr(i), z, aptitude=course == "c"))
    if perturb_from is not None:
        noise = random.Random(99)
        out = []
        for r in rows:
            if r["academic_year"] >= perturb_from:
                z = None if noise.random() < 0.3 else round(noise.uniform(-3, 4), 4)
                r = {**r, "z": z, "status": "NQC" if z is None else "VALUE"}
            out.append(r)
        # series that only exist from the origin on
        out += [rec("a", "u9", "d1", y, 3.0) for y in sorted({perturb_from, HELD_OUT})]
        out += [rec("new", "u1", "d1", perturb_from, 2.0)]
        rows = out
    return build_dataset(rows, edd={"d3"}, stream_groups={("a", None): "BIO"})


@pytest.mark.parametrize("origin", [*TUNING_ORIGINS, HELD_OUT])
def test_no_estimator_or_fallback_reads_the_origin_year_or_later(origin: str) -> None:
    clean = _random_dataset(random.Random(7))
    perturbed = _random_dataset(random.Random(7), perturb_from=origin)
    keys = sorted(set(clean.series) | set(perturbed.series), key=str)
    a, b = Context(clean, before=origin), Context(perturbed, before=origin)
    for cfg in GRID:
        for key in keys:
            assert a.predict(key, cfg) == b.predict(key, cfg), (cfg, key)


def test_context_holds_no_observation_from_the_origin_on() -> None:
    ctx = Context(_random_dataset(random.Random(7)), before=yr(5))
    years = {o.year for s in ctx.past.series.values() for o in s.obs}
    assert years
    assert max(years) < yr(5)


# --- P(admit) and labels -----------------------------------------------------------------


def _quantiles(rng: random.Random) -> list[float]:
    raw = sorted(round(rng.gauss(0, 0.3), 2) for _ in range(99))  # rounding makes ties
    return raw


def test_p_admit_is_monotonic_in_z() -> None:
    rng = random.Random(3)
    for _ in range(20):
        q = _quantiles(rng)
        xs = [i / 1000 for i in range(-3000, 3001)]
        ps = [p_admit(x, q) for x in xs]
        assert all(p1 <= p2 for p1, p2 in itertools.pairwise(ps))


def test_p_admit_is_never_exactly_0_or_1() -> None:
    rng = random.Random(4)
    q = _quantiles(rng)
    for x in (-1e9, -50.0, q[0] - 1e-9, q[0], 0.0, q[-1], q[-1] + 1e-9, 50.0, 1e9):
        p = p_admit(x, q)
        assert P_MIN <= p <= P_MAX
        assert 0.0 < p < 1.0
    assert p_admit(-1e9, q) == P_MIN == 0.005
    assert p_admit(1e9, q) == P_MAX == 0.995


def test_p_admit_interpolates_between_quantiles() -> None:
    q = [i / 100 for i in range(1, 100)]  # q_k = k/100
    assert p_admit(0.5, q) == pytest.approx(0.5)
    assert p_admit(0.255, q) == pytest.approx(0.255)
    assert p_admit(0.99, q) == pytest.approx(0.99)
    assert p_admit(0.01, q) == pytest.approx(0.01)


def test_p_admit_takes_the_highest_tied_quantile() -> None:
    q = [0.0] * 50 + [i / 100 for i in range(1, 50)]  # q1..q50 all 0.0
    assert p_admit(0.0, q) == pytest.approx(0.5)


@pytest.mark.parametrize(
    ("p", "expected"),
    [
        (0.995, "Safe"),
        (0.9, "Safe"),
        (0.8999, "Likely"),
        (0.7, "Likely"),
        (0.6999, "Borderline"),
        (0.3, "Borderline"),
        (0.2999, "Reach"),
        (0.1, "Reach"),
        (0.0999, "Unlikely"),
        (0.005, "Unlikely"),
    ],
)
def test_label_boundaries_are_inclusive(p: float, expected: str) -> None:
    assert label_for(p) == expected


# --- residual pools ----------------------------------------------------------------------


def _residuals(key: PoolKey, n: int, shift: float) -> list[tuple[PoolKey, float]]:
    return [(key, shift + i / 1000) for i in range(n)]


def test_pool_with_199_residuals_falls_back_to_its_parent() -> None:
    bio = PoolKey("BIO", aptitude=True, confidence="high")
    phys = PoolKey("PHYS", aptitude=True, confidence="high")
    pools = build_pools(_residuals(bio, 199, 0.0) + _residuals(phys, 500, 1.0))
    assert MIN_POOL == 200
    assert "BIO|apt|high" not in pools
    assert resolve_pool(pools, bio) == "*|apt|high"
    assert resolve_pool(pools, phys) == "PHYS|apt|high"
    assert len(pools["*|apt|high"].quantiles) == 99
    assert pools["*|apt|high"].n == 699


def test_pool_with_200_residuals_is_used() -> None:
    bio = PoolKey("BIO", aptitude=False, confidence="medium")
    pools = build_pools(_residuals(bio, 200, 0.0))
    assert resolve_pool(pools, bio) == "BIO|noapt|medium"
    assert pools["BIO|noapt|medium"].n == 200


def test_pool_fallback_walks_up_to_the_root() -> None:
    a = PoolKey("ARTS", aptitude=False, confidence="low")
    b = PoolKey("BIO", aptitude=True, confidence="high")
    pools = build_pools(_residuals(a, 150, 0.0) + _residuals(b, 150, 0.0))
    assert resolve_pool(pools, a) == "*|*|*"
    assert resolve_pool(pools, b) == "*|*|*"


def test_pools_need_a_root() -> None:
    with pytest.raises(ValueError, match="200"):
        build_pools(_residuals(PoolKey("ARTS", aptitude=False, confidence="low"), 10, 0.0))


# --- estimator choice --------------------------------------------------------------------


def test_choose_estimator_takes_the_lowest_mae_within_the_coverage_band() -> None:
    rows = [
        {"key": "naive", "mae": 0.20, "cov80": 0.80},
        {"key": "ewm", "mae": 0.15, "cov80": 0.70},  # best MAE but under-covers
        {"key": "median3", "mae": 0.18, "cov80": 0.78},
        {"key": "trend", "mae": 0.19, "cov80": 0.85},
    ]
    assert choose_estimator(rows) == ("median3", True)


def test_choose_estimator_reports_when_none_meets_the_band() -> None:
    rows = [{"key": "naive", "mae": 0.2, "cov80": 0.6}, {"key": "ewm", "mae": 0.1, "cov80": 0.9}]
    assert choose_estimator(rows) == ("ewm", False)


# --- golden fixture ----------------------------------------------------------------------


def test_golden_document_is_deterministic_on_synthetic_data() -> None:
    ds = _random_dataset(random.Random(11))
    pools = build_pools(
        [(PoolKey("BIO", aptitude=False, confidence="high"), i / 300 - 0.5) for i in range(300)]
    )
    first = dumps(golden_document(ds, EWM, pools, target=HELD_OUT, cases=6))
    again = dumps(golden_document(ds, EWM, pools, target=HELD_OUT, cases=6))
    shuffled = replace(ds, series=dict(reversed(list(ds.series.items()))))
    third = dumps(golden_document(shuffled, EWM, pools, target=HELD_OUT, cases=6))
    assert first == again == third
    assert len(json.loads(first)["cases"]) == 6


def test_committed_outputs_match_a_regeneration() -> None:
    params = json.loads(PARAMS_JSON.read_text(encoding="utf-8"))
    inputs = load_inputs()
    assert params["data_version"] == data_version(inputs.cutoffs)
    golden = GOLDEN_JSON.read_text(encoding="utf-8")
    cfg = EstimatorConfig.from_json(params["estimator"])
    pools = _pools_from_params(params)
    regenerated = dumps(golden_document(inputs.dataset, cfg, pools, target=params["target_year"]))
    assert golden == regenerated


def _pools_from_params(params: dict) -> dict:
    from ugc_pipeline.backtest import Pool

    return {k: Pool(n=v["n"], quantiles=tuple(v["quantiles"])) for k, v in params["pools"].items()}


def test_golden_covers_every_required_kind() -> None:
    cases = json.loads(GOLDEN_JSON.read_text(encoding="utf-8"))["cases"]
    assert len(cases) == 20
    kinds = {c["kind"] for c in cases}
    assert kinds == {"normal", "star", "aptitude", "stream_quota", "fallback", "nqc_only", "edd"}
    for case in cases:
        assert len(case["quantiles"]) == 99
        ps = [probe["p"] for probe in case["probes"]]
        assert ps == sorted(ps)
        assert all(P_MIN <= p <= P_MAX for p in ps)


def test_params_carry_the_contract() -> None:
    params = json.loads(PARAMS_JSON.read_text(encoding="utf-8"))
    assert params["label_thresholds"] == {
        "Safe": 0.9,
        "Likely": 0.7,
        "Borderline": 0.3,
        "Reach": 0.1,
    }
    assert params["p_clamp"] == [P_MIN, P_MAX]
    assert params["min_pool_size"] == MIN_POOL
    assert "*|*|*" in params["pools"]
    assert all(len(p["quantiles"]) == 99 for p in params["pools"].values())
    assert all(p["n"] >= MIN_POOL for p in params["pools"].values())
    assert params["generated_at"]
    sel = params["selection"]
    assert sel["tuning_origins"] == list(TUNING_ORIGINS)
    assert sel["held_out"] == HELD_OUT
    # acceptance: the chosen estimator is no worse than naive on the tuning set
    assert sel["chosen"]["tuning_mae"] <= sel["naive"]["tuning_mae"]


def test_backtest_report_exists() -> None:
    text = BACKTEST_MD.read_text(encoding="utf-8")
    assert "Held-out 2025/26" in text
    assert "Safe" in text
