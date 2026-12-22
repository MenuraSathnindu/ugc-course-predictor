"""Back-test the cut-off estimators and calibrate P(admit).

Series identity across years is (course_id, university_id, stream_quota, district_id).
Rows: `combined` and `new` syllabus (2019/20 uses the new-syllabus rows; old-syllabus rows
are dropped, never mixed in). A missing year is a gap; NQC is never a value.

Everything that estimates is a pure function of a `Context`, which holds only the
observations from years before the origin (no look-ahead by construction).

    uv run python -m ugc_pipeline.backtest

writes web/public/data/params.json, web/src/engine/__fixtures__/golden.json and
data/reports/backtest.md.
"""

from __future__ import annotations

import bisect
import hashlib
import json
import math
import statistics
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from functools import lru_cache

import numpy as np
import pandas as pd

from ugc_pipeline.reference import REPO_ROOT

CUTOFFS_PARQUET = REPO_ROOT / "data" / "processed" / "cutoffs.parquet"
DISTRICTS_CSV = REPO_ROOT / "data" / "reference" / "districts.csv"
COURSE_STREAM_CSV = REPO_ROOT / "data" / "reference" / "course_stream.csv"
QUOTA_SERIES_CSV = REPO_ROOT / "data" / "reference" / "stream_quota_series.csv"
PARAMS_JSON = REPO_ROOT / "web" / "public" / "data" / "params.json"
GOLDEN_JSON = REPO_ROOT / "web" / "src" / "engine" / "__fixtures__" / "golden.json"
REPORT_MD = REPO_ROOT / "data" / "reports" / "backtest.md"

TUNING_ORIGINS = ("2021/2022", "2022/2023", "2023/2024", "2024/2025")
HELD_OUT = "2025/2026"
MIN_POOL = 200
P_MIN, P_MAX = 0.005, 0.995
LABEL_THRESHOLDS = {"Safe": 0.9, "Likely": 0.7, "Borderline": 0.3, "Reach": 0.1}
LABELS = ("Safe", "Likely", "Borderline", "Reach", "Unlikely")
STUDENT_OFFSETS = (0.02, 0.05, 0.1, 0.2, 0.3)
COVERAGE_BAND = (0.75, 0.85)
HIGH_MIN_YEARS = 3
QUANTILE_DECIMALS = 4
GOLDEN_DECIMALS = 6
POOL_LEVELS = (
    "stream_group|aptitude|confidence",
    "*|aptitude|confidence",
    "*|*|confidence",
    "*|*|*",
)
GOLDEN_COUNTS = {
    "normal": 4,
    "star": 3,
    "aptitude": 3,
    "stream_quota": 3,
    "fallback": 3,
    "nqc_only": 2,
    "edd": 2,
}
SHIFT_SHRINK = 0.5
SHIFT_CONFIDENCES = ("high", "medium")
SHIFT_NOTE = (
    "Cut-offs often rise or fall together across a whole stream in a given year; "
    "the ranges include this."
)
_GH_X, _GH_W = np.polynomial.hermite.hermgauss(9)
# 9-node Gauss-Hermite rule for E[f(S)], S ~ Normal(0, 1): S_k = sqrt(2) x_k, w_k / sqrt(pi)
GH_NODES: tuple[float, ...] = tuple(float(v) for v in np.sqrt(2.0) * _GH_X)
GH_WEIGHTS: tuple[float, ...] = tuple(float(v) for v in _GH_W / np.sqrt(np.pi))
PROBE_OFFSETS = (-5.0, -0.3, -0.2, -0.1, -0.05, -0.02, 0.0, 0.02, 0.05, 0.1, 0.2, 0.3, 5.0)


# ---------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class SeriesKey:
    course_id: str
    university_id: str
    stream_quota: str | None
    district_id: str

    def sort_key(self) -> tuple[str, str, str, str]:
        return (self.course_id, self.university_id, self.stream_quota or "", self.district_id)

    def __str__(self) -> str:
        return "|".join(self.sort_key())

    def to_json(self) -> dict[str, str | None]:
        return {
            "course_id": self.course_id,
            "university_id": self.university_id,
            "stream_quota": self.stream_quota,
            "district_id": self.district_id,
        }


@dataclass(frozen=True)
class Obs:
    year: str
    status: str
    z: float | None
    aptitude: bool


@dataclass(frozen=True)
class Series:
    key: SeriesKey
    obs: tuple[Obs, ...]
    all_island: bool
    edd: bool
    stream_group: str

    def values(self) -> list[tuple[str, float]]:
        return [(o.year, o.z) for o in self.obs if o.status == "VALUE" and o.z is not None]


@dataclass(frozen=True)
class Dataset:
    years: tuple[str, ...]
    series: dict[SeriesKey, Series]


def _quota(value: object) -> str | None:
    if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NA:
        return None
    text = str(value)
    return text or None


def build_dataset(
    records: Iterable[Mapping[str, object]],
    edd: set[str],
    stream_groups: Mapping[tuple[str, str | None], str],
) -> Dataset:
    """Series from cut-off rows. Old-syllabus rows are dropped."""
    grouped: dict[SeriesKey, dict[str, Obs]] = defaultdict(dict)
    star: dict[SeriesKey, bool] = defaultdict(bool)
    for r in records:
        if r["syllabus"] == "old":
            continue
        key = SeriesKey(
            str(r["course_id"]),
            str(r["university_id"]),
            _quota(r["stream_quota"]),
            str(r["district_id"]),
        )
        year = str(r["academic_year"])
        if year in grouped[key]:
            raise ValueError(f"two rows for {key} in {year}")
        value = r["status"] == "VALUE"
        z = float(r["z"]) if value else None  # type: ignore[arg-type]
        grouped[key][year] = Obs(year, str(r["status"]), z, bool(r["aptitude_test"]))
        star[key] = star[key] or bool(r["all_island_merit"])
    series = {
        key: Series(
            key=key,
            obs=tuple(obs[y] for y in sorted(obs)),
            all_island=star[key],
            edd=key.district_id in edd,
            stream_group=stream_groups.get((key.course_id, key.stream_quota), "UNKNOWN"),
        )
        for key, obs in grouped.items()
    }
    years = tuple(sorted({o.year for s in series.values() for o in s.obs}))
    return Dataset(years=years, series=series)


# ---------------------------------------------------------------------------
# Estimators
# ---------------------------------------------------------------------------

WEIGHT_SETS = ((0.5, 0.3, 0.2), (0.6, 0.3, 0.1), (0.4, 0.35, 0.25))
DAMPINGS = (0.25, 0.5, 0.75)


@dataclass(frozen=True)
class EstimatorConfig:
    name: str
    weights: tuple[float, ...] = (0.5, 0.3, 0.2)
    damping: float = 0.5

    @property
    def key(self) -> str:
        w = ",".join(f"{x:g}" for x in self.weights)
        if self.name == "ewm":
            return f"ewm[{w}]"
        if self.name == "ewm_trend":
            return f"ewm_trend[{w};d={self.damping:g}]"
        return self.name

    def to_json(self) -> dict[str, object]:
        return {
            "key": self.key,
            "name": self.name,
            "weights": list(self.weights),
            "damping": self.damping,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, object]) -> EstimatorConfig:
        return cls(
            str(data["name"]),
            tuple(float(w) for w in data["weights"]),  # type: ignore[union-attr]
            float(data["damping"]),  # type: ignore[arg-type]
        )


GRID: tuple[EstimatorConfig, ...] = (
    EstimatorConfig("naive"),
    EstimatorConfig("median3"),
    *(EstimatorConfig("ewm", weights=w) for w in WEIGHT_SETS),
    *(EstimatorConfig("ewm_trend", weights=w, damping=d) for w in WEIGHT_SETS for d in DAMPINGS),
)


def _ewm(values: Sequence[float], weights: Sequence[float]) -> float:
    newest_first = list(values)[::-1]
    w = list(weights[: len(newest_first)])
    total = sum(w)
    if total == 0:
        return newest_first[0]
    return sum(wi * vi for wi, vi in zip(w, newest_first, strict=False)) / total


def _slope(points: Sequence[tuple[str, float]]) -> float:
    if len(points) < 2:
        return 0.0
    xs = [float(int(y[:4])) for y, _ in points]
    ys = [z for _, z in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / den


def own_estimate(history: Sequence[tuple[str, float]], cfg: EstimatorConfig) -> float:
    """Estimate from a series' own non-NQC values (chronological, all before the origin)."""
    if not history:
        raise ValueError("own_estimate needs at least one value")
    last = list(history[-3:])
    values = [z for _, z in last]
    if cfg.name == "naive":
        return values[-1]
    if cfg.name == "median3":
        return float(statistics.median(values))
    if cfg.name == "ewm":
        return _ewm(values, cfg.weights)
    if cfg.name == "ewm_trend":
        return _ewm(values, cfg.weights) + cfg.damping * _slope(last)
    raise ValueError(f"unknown estimator {cfg.name}")


# ---------------------------------------------------------------------------
# Context: the past only, with fallbacks
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Prediction:
    estimate: float | None
    confidence: str | None
    method: str | None
    own_years: int
    reason: str | None = None
    inputs: dict[str, object] = field(default_factory=dict)


class Context:
    """Every observation from years before `before`; nothing later is kept."""

    def __init__(self, dataset: Dataset, before: str) -> None:
        self.before = before
        kept: dict[SeriesKey, Series] = {}
        for key, s in dataset.series.items():
            obs = tuple(o for o in s.obs if o.year < before)
            if obs:
                kept[key] = replace(s, obs=obs)
        self.past = Dataset(years=tuple(y for y in dataset.years if y < before), series=kept)
        self._own = {k: s.values() for k, s in kept.items()}
        self._by_cuq: dict[tuple[str, str, str | None], dict[str, list[float]]] = defaultdict(
            lambda: defaultdict(list)
        )
        self._by_cqd: dict[tuple[str, str | None, str], dict[str, dict[str, float]]] = defaultdict(
            dict
        )
        self._by_course: dict[str, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
        groups: dict[tuple[str, str | None, str, str], dict[str, float]] = defaultdict(dict)
        for key in sorted(kept, key=SeriesKey.sort_key):
            k = key
            for year, z in self._own[key]:
                self._by_cuq[(k.course_id, k.university_id, k.stream_quota)][year].append(z)
                cqd = self._by_cqd[(k.course_id, k.stream_quota, k.district_id)]
                cqd.setdefault(k.university_id, {})[year] = z
                self._by_course[k.course_id][year].append(z)
                groups[(k.course_id, k.stream_quota, k.district_id, year)][k.university_id] = z
        diffs: dict[str, list[float]] = defaultdict(list)
        for _, by_univ in sorted(groups.items(), key=lambda g: _group_sort(g[0])):
            if len(by_univ) < 2:
                continue
            for univ, z in sorted(by_univ.items()):
                others = sorted(v for u, v in by_univ.items() if u != univ)
                diffs[univ].append(z - statistics.median(others))
        self._offsets = {u: float(statistics.median(d)) for u, d in diffs.items()}

    def university_offset(self, university_id: str) -> float:
        return self._offsets.get(university_id, 0.0)

    def university_offsets(self) -> dict[str, float]:
        return dict(sorted(self._offsets.items()))

    def predict(self, key: SeriesKey, cfg: EstimatorConfig) -> Prediction:
        history = self._own.get(key, [])
        if history:
            confidence = "high" if len(history) >= HIGH_MIN_YEARS else "medium"
            return Prediction(own_estimate(history, cfg), confidence, "own", len(history))
        return self.fallback(key)

    def fallback(self, key: SeriesKey) -> Prediction:
        cuq = self._by_cuq.get((key.course_id, key.university_id, key.stream_quota))
        if cuq:
            year = max(cuq)
            values = sorted(cuq[year])
            return Prediction(
                float(statistics.median(values)),
                "low",
                "f1",
                0,
                inputs={"year": year, "values": values},
            )
        cqd = self._by_cqd.get((key.course_id, key.stream_quota, key.district_id), {})
        others = {u: yz for u, yz in cqd.items() if u != key.university_id}
        if others:
            year = max(y for yz in others.values() for y in yz)
            values = sorted(yz[year] for yz in others.values() if year in yz)
            offset = self.university_offset(key.university_id)
            return Prediction(
                float(statistics.median(values)) + offset,
                "low",
                "f2",
                0,
                inputs={"year": year, "values": values, "university_offset": offset},
            )
        family = self._by_course.get(key.course_id)
        if family:
            year = max(family)
            values = sorted(family[year])
            return Prediction(
                float(statistics.median(values)),
                "low",
                "f3",
                0,
                inputs={"year": year, "values": values},
            )
        return Prediction(None, None, None, 0, reason="no cut-off history for this course")


def _group_sort(g: tuple[str, str | None, str, str]) -> tuple[str, str, str, str]:
    return (g[0], g[1] or "", g[2], g[3])


# ---------------------------------------------------------------------------
# Residual pools, P(admit), labels
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class PoolKey:
    stream_group: str
    aptitude: bool
    confidence: str

    def levels(self) -> list[str]:
        apt = "apt" if self.aptitude else "noapt"
        return [
            f"{self.stream_group}|{apt}|{self.confidence}",
            f"*|{apt}|{self.confidence}",
            f"*|*|{self.confidence}",
            "*|*|*",
        ]


@dataclass(frozen=True)
class Pool:
    n: int
    quantiles: tuple[float, ...]


def quantiles_of(values: Sequence[float]) -> tuple[float, ...]:
    qs = np.percentile(np.asarray(values, dtype=float), list(range(1, 100)), method="linear")
    return tuple(round(float(q), QUANTILE_DECIMALS) for q in qs)


def build_pools(
    records: Iterable[tuple[PoolKey, float]], min_size: int = MIN_POOL
) -> dict[str, Pool]:
    """Quantiles q1..q99 for every pool level with at least `min_size` residuals."""
    groups: dict[str, list[float]] = defaultdict(list)
    for key, r in records:
        for level in key.levels():
            groups[level].append(r)
    pools = {
        k: Pool(len(v), quantiles_of(v)) for k, v in sorted(groups.items()) if len(v) >= min_size
    }
    if "*|*|*" not in pools:
        raise ValueError(f"fewer than {min_size} residuals in total")
    return pools


def pools_from_params(params: Mapping[str, object]) -> dict[str, Pool]:
    stored: Mapping[str, Mapping[str, object]] = params["pools"]  # type: ignore[assignment]
    return {
        k: Pool(int(v["n"]), tuple(float(q) for q in v["quantiles"]))  # type: ignore[arg-type, union-attr]
        for k, v in stored.items()
    }


def resolve_pool(pools: Mapping[str, Pool], key: PoolKey) -> str:
    for level in key.levels():
        if level in pools:
            return level
    raise KeyError(f"no pool for {key}")


def cdf_raw(x: float, quantiles: Sequence[float]) -> float:
    """Residual CDF through q1..q99, linear between quantiles: 0 below q1, 1 above q99."""
    q = quantiles
    if x < q[0]:
        return 0.0
    if x > q[-1]:
        return 1.0
    i = bisect.bisect_right(q, x)  # q[i-1] <= x < q[i]
    if i >= len(q):
        return len(q) / 100
    lo, hi = q[i - 1], q[i]
    return i / 100 + (x - lo) / (hi - lo) / 100


def p_admit(x: float, quantiles: Sequence[float]) -> float:
    """P(cut-off <= z) for x = z - estimate: the residual CDF through q1..q99, linear
    between quantiles, clamped to [P_MIN, P_MAX] (never 0 or 1)."""
    return min(max(cdf_raw(x, quantiles), P_MIN), P_MAX)


def mixture_cdf(x: float, quantiles: Sequence[float], sigma: float) -> float:
    """E_S[F_e(x - S)], S ~ Normal(0, sigma^2), by the fixed 9-node Gauss-Hermite rule."""
    if sigma == 0:
        return cdf_raw(x, quantiles)
    return sum(
        w * cdf_raw(x - sigma * n, quantiles) for n, w in zip(GH_NODES, GH_WEIGHTS, strict=True)
    )


def p_admit_shift(x: float, quantiles: Sequence[float], sigma: float) -> float:
    """P(admit) with a stream-wide year shift; sigma = 0 is exactly `p_admit`."""
    if sigma == 0:
        return p_admit(x, quantiles)
    return min(max(mixture_cdf(x, quantiles, sigma), P_MIN), P_MAX)


def mixture_quantile(level: float, quantiles: Sequence[float], sigma: float) -> float:
    """Smallest x with mixture_cdf(x) >= level (bisection, fixed 100 steps). With sigma = 0
    and level k/100 it is q_k exactly."""
    return _mixture_quantile(level, tuple(quantiles), sigma)


@lru_cache(maxsize=65536)
def _mixture_quantile(level: float, q: tuple[float, ...], sigma: float) -> float:
    if sigma == 0:
        k = round(level * 100)
        if abs(level * 100 - k) > 1e-9 or not 1 <= k <= len(q):
            raise ValueError(f"level {level} is not one of the stored quantiles")
        return q[k - 1]
    lo = q[0] + sigma * GH_NODES[0] - 1.0
    hi = q[-1] + sigma * GH_NODES[-1] + 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if mixture_cdf(mid, q, sigma) >= level:
            hi = mid
        else:
            lo = mid
    return hi


WalkItem = tuple[float, Sequence[float], float]  # (z - estimate, quantiles, sigma)


def preference_walk(
    items: Sequence[WalkItem | None],
    nodes: Sequence[float] = GH_NODES,
    weights: Sequence[float] = GH_WEIGHTS,
) -> tuple[list[float | None], float]:
    """P(placed at each preference) and P(no placement), conditioning on the shared
    stream-wide shock: at node k every course's shift is sigma_g * nodes[k], the walk
    runs with those (unclamped) p_j, and the results are averaged with the weights.
    None items (no estimate, not eligible) are skipped. Approximate: courses are
    independent given the shock."""
    slots: list[float | None] = [None if it is None else 0.0 for it in items]
    none = 0.0
    for n, w in zip(nodes, weights, strict=True):
        remaining = 1.0
        for j, it in enumerate(items):
            if it is None:
                continue
            x, q, sigma = it
            p = cdf_raw(x - sigma * n, q)
            slots[j] += w * remaining * p  # type: ignore[operator]
            remaining *= 1 - p
        none += w * remaining
    return slots, none


def label_for(p: float, thresholds: Mapping[str, float] = LABEL_THRESHOLDS) -> str:
    for name in ("Safe", "Likely", "Borderline", "Reach"):
        if p >= thresholds[name]:
            return name
    return "Unlikely"


def choose_estimator(rows: Sequence[Mapping[str, object]]) -> tuple[str, bool]:
    """Lowest tuning MAE among rows whose 80% coverage is in the band; if none is, the
    lowest MAE overall (and False)."""
    lo, hi = COVERAGE_BAND
    in_band = [r for r in rows if lo <= float(r["cov80"]) <= hi]  # type: ignore[arg-type]
    best = min(in_band or rows, key=lambda r: (float(r["mae"]), str(r["key"])))  # type: ignore[arg-type]
    return str(best["key"]), bool(in_band)


# ---------------------------------------------------------------------------
# Back-test
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Scored:
    key: SeriesKey
    year: str
    actual: float
    estimate: float
    confidence: str
    method: str
    pool_key: PoolKey
    star: bool
    edd: bool
    aptitude: bool
    stream_group: str

    @property
    def residual(self) -> float:
        return self.actual - self.estimate


def origin_targets(
    dataset: Dataset, origin: str, configs: Sequence[EstimatorConfig]
) -> tuple[dict[EstimatorConfig, list[Scored]], int]:
    """Every VALUE cell in the origin year, estimated from earlier years only."""
    ctx = Context(dataset, before=origin)
    out: dict[EstimatorConfig, list[Scored]] = {c: [] for c in configs}
    missing = 0
    for key in sorted(dataset.series, key=SeriesKey.sort_key):
        s = dataset.series[key]
        target = next((o for o in s.obs if o.year == origin), None)
        if target is None or target.status != "VALUE" or target.z is None:
            continue
        for cfg in configs:
            pred = ctx.predict(key, cfg)
            if pred.estimate is None:
                missing += cfg is configs[0]
                continue
            out[cfg].append(
                Scored(
                    key=key,
                    year=origin,
                    actual=target.z,
                    estimate=pred.estimate,
                    confidence=str(pred.confidence),
                    method=str(pred.method),
                    pool_key=PoolKey(s.stream_group, target.aptitude, str(pred.confidence)),
                    star=s.all_island,
                    edd=s.edd,
                    aptitude=target.aptitude,
                    stream_group=s.stream_group,
                )
            )
    return out, missing


@dataclass
class Metrics:
    n: int = 0
    abs_errors: list[float] = field(default_factory=list)
    error_sum: float = 0.0
    cov50: int = 0
    cov80: int = 0
    brier_sum: float = 0.0
    students: int = 0
    bins: list[list[float]] = field(default_factory=lambda: [[0, 0.0, 0.0] for _ in range(10)])
    labels: dict[str, list[int]] = field(default_factory=lambda: {k: [0, 0] for k in LABELS})

    def add(self, s: Scored, quantiles: Sequence[float], sigma: float = 0.0) -> None:
        r = s.residual
        self.n += 1
        self.abs_errors.append(abs(r))
        self.error_sum += r
        lo50, hi50, lo80, hi80 = (
            mixture_quantile(level, quantiles, sigma) for level in (0.25, 0.75, 0.1, 0.9)
        )
        self.cov50 += lo50 <= r <= hi50
        self.cov80 += lo80 <= r <= hi80
        for d in STUDENT_OFFSETS:
            for sign in (-1, 1):
                z = s.actual + sign * d
                admitted = 1 if sign > 0 else 0  # z >= actual
                p = p_admit_shift(z - s.estimate, quantiles, sigma)
                self.brier_sum += (p - admitted) ** 2
                self.students += 1
                b = self.bins[min(int(p * 10), 9)]
                b[0] += 1
                b[1] += p
                b[2] += admitted
                lab = self.labels[label_for(p)]
                lab[0] += 1
                lab[1] += admitted

    def summary(self) -> dict[str, float | int | None]:
        if not self.n:
            return {"n": 0}
        safe_n, safe_ok = self.labels["Safe"]
        return {
            "n": self.n,
            "mae": float(np.mean(self.abs_errors)),
            "medae": float(np.median(self.abs_errors)),
            "bias": self.error_sum / self.n,
            "cov50": self.cov50 / self.n,
            "cov80": self.cov80 / self.n,
            "brier": self.brier_sum / self.students,
            "safe_admitted": safe_ok / safe_n if safe_n else None,
        }


def score(scored: Iterable[Scored], pools: Mapping[str, Pool]) -> Metrics:
    m = Metrics()
    for s in scored:
        m.add(s, pools[resolve_pool(pools, s.pool_key)].quantiles)
    return m


@dataclass
class EstimatorResult:
    cfg: EstimatorConfig
    per_origin: dict[str, Metrics]
    tuning: Metrics
    held_out: Metrics
    tuning_scored: list[tuple[Scored, tuple[float, ...], float]]  # leave-one-origin-out
    held_out_scored: list[tuple[Scored, tuple[float, ...], float]]  # (target, quantiles, sigma)
    pools: dict[str, Pool]
    shift: StreamShift | None = None
    shifts: dict[tuple[str, str], float] = field(default_factory=dict)


def evaluate(
    by_origin: Mapping[str, Mapping[EstimatorConfig, list[Scored]]], cfg: EstimatorConfig
) -> EstimatorResult:
    records = {t: [(s.pool_key, s.residual) for s in by_origin[t][cfg]] for t in TUNING_ORIGINS}
    per_origin: dict[str, Metrics] = {}
    tuning = Metrics()
    tuning_scored: list[tuple[Scored, tuple[float, ...], float]] = []
    for t in TUNING_ORIGINS:
        loo = build_pools(r for o in TUNING_ORIGINS if o != t for r in records[o])
        m = Metrics()
        for s in by_origin[t][cfg]:
            level = resolve_pool(loo, s.pool_key)
            m.add(s, loo[level].quantiles)
            tuning.add(s, loo[level].quantiles)
            tuning_scored.append((s, loo[level].quantiles, 0.0))
        per_origin[t] = m
    pools = build_pools(r for t in TUNING_ORIGINS for r in records[t])
    held_out = Metrics()
    held_out_scored: list[tuple[Scored, tuple[float, ...], float]] = []
    for s in by_origin[HELD_OUT][cfg]:
        level = resolve_pool(pools, s.pool_key)
        held_out.add(s, pools[level].quantiles)
        held_out_scored.append((s, pools[level].quantiles, 0.0))
    per_origin[HELD_OUT] = held_out
    return EstimatorResult(cfg, per_origin, tuning, held_out, tuning_scored, held_out_scored, pools)


@dataclass(frozen=True)
class StreamShift:
    """Scale of the stream-wide year shift S ~ Normal(0, sigma^2) per stream group."""

    sigmas: dict[str, float]
    sigma_all: float

    def sigma(self, group: str) -> float:
        return self.sigmas.get(group, self.sigma_all)

    @classmethod
    def from_params(cls, params: Mapping[str, object]) -> StreamShift | None:
        block = params.get("stream_shift")
        if not isinstance(block, Mapping) or not block.get("enabled"):
            return None
        return cls(
            {str(k): float(v) for k, v in block["sigma"].items()},  # type: ignore[union-attr]
            float(block["sigma_all"]),  # type: ignore[arg-type]
        )

    def rounded(self) -> StreamShift:
        return StreamShift(
            {g: round(v, GOLDEN_DECIMALS) for g, v in sorted(self.sigmas.items())},
            round(self.sigma_all, GOLDEN_DECIMALS),
        )


def stream_shifts(scored: Iterable[Scored]) -> dict[tuple[str, str], float]:
    """Mean residual per (stream group, year) over high/medium-confidence targets."""
    sums: dict[tuple[str, str], list[float]] = defaultdict(list)
    for s in scored:
        if s.confidence in SHIFT_CONFIDENCES:
            sums[(s.stream_group, s.year)].append(s.residual)
    return {k: sum(v) / len(v) for k, v in sorted(sums.items())}


def _rms(values: Sequence[float]) -> float:
    return math.sqrt(sum(v * v for v in values) / len(values)) if values else 0.0


def shock_sigmas(
    shifts: Mapping[tuple[str, str], float], shrink: float = SHIFT_SHRINK
) -> tuple[dict[str, float], float]:
    """sigma_g = shrink * RMS(shift[g, t] over t) + (1 - shrink) * RMS(all shifts)."""
    by_group: dict[str, list[float]] = defaultdict(list)
    for (group, _), v in sorted(shifts.items()):
        by_group[group].append(v)
    sigma_all = _rms([v for _, v in sorted(shifts.items())])
    sigmas = {g: shrink * _rms(v) + (1 - shrink) * sigma_all for g, v in by_group.items()}
    return sigmas, sigma_all


def keep_stream_shift(
    current: Mapping[str, object], shifted: Mapping[str, object]
) -> tuple[bool, str]:
    """Keep the shift model only if tuning Brier is not worse and 80% coverage moves closer
    to 80% overall and in the stream group worst under the current model."""
    groups_c: Mapping[str, float] = current["groups"]  # type: ignore[assignment]
    groups_s: Mapping[str, float] = shifted["groups"]  # type: ignore[assignment]
    worst = max(sorted(groups_c), key=lambda g: abs(groups_c[g] - 0.8))

    def closer(a: float, b: float) -> bool:
        return abs(b - 0.8) < abs(a - 0.8)

    keep = (
        float(shifted["brier"]) <= float(current["brier"])  # type: ignore[arg-type]
        and closer(float(current["cov80"]), float(shifted["cov80"]))  # type: ignore[arg-type]
        and closer(groups_c[worst], groups_s[worst])
    )
    return keep, worst


def evaluate_shift(
    by_origin: Mapping[str, Mapping[EstimatorConfig, list[Scored]]], cfg: EstimatorConfig
) -> EstimatorResult:
    """The same estimator with a stream-wide year shift: pools from idiosyncratic
    residuals e = r - shift[g, t]; P(admit) and intervals from the Normal mixture.
    Leave-one-origin-out on the tuning years."""
    scored = {t: by_origin[t][cfg] for t in (*TUNING_ORIGINS, HELD_OUT)}
    shifts = {t: stream_shifts(scored[t]) for t in TUNING_ORIGINS}
    records = {
        t: [(s.pool_key, s.residual - shifts[t].get((s.stream_group, t), 0.0)) for s in scored[t]]
        for t in TUNING_ORIGINS
    }
    per_origin: dict[str, Metrics] = {}
    tuning = Metrics()
    tuning_scored: list[tuple[Scored, tuple[float, ...], float]] = []
    for t in TUNING_ORIGINS:
        others = [o for o in TUNING_ORIGINS if o != t]
        loo = build_pools(r for o in others for r in records[o])
        shift = StreamShift(*shock_sigmas({k: v for o in others for k, v in shifts[o].items()}))
        m = Metrics()
        for s in scored[t]:
            q = loo[resolve_pool(loo, s.pool_key)].quantiles
            sigma = shift.sigma(s.stream_group)
            m.add(s, q, sigma)
            tuning.add(s, q, sigma)
            tuning_scored.append((s, q, sigma))
        per_origin[t] = m
    pools = build_pools(r for t in TUNING_ORIGINS for r in records[t])
    final = StreamShift(
        *shock_sigmas({k: v for t in TUNING_ORIGINS for k, v in shifts[t].items()})
    ).rounded()
    held_out = Metrics()
    held_out_scored: list[tuple[Scored, tuple[float, ...], float]] = []
    for s in scored[HELD_OUT]:
        q = pools[resolve_pool(pools, s.pool_key)].quantiles
        sigma = final.sigma(s.stream_group)
        held_out.add(s, q, sigma)
        held_out_scored.append((s, q, sigma))
    per_origin[HELD_OUT] = held_out
    all_shifts = {k: v for t in TUNING_ORIGINS for k, v in shifts[t].items()}
    all_shifts.update(stream_shifts(scored[HELD_OUT]))  # reported only, never used
    return EstimatorResult(
        cfg,
        per_origin,
        tuning,
        held_out,
        tuning_scored,
        held_out_scored,
        pools,
        shift=final,
        shifts=all_shifts,
    )


def group_cov80(scored: Iterable[tuple[Scored, tuple[float, ...], float]]) -> dict[str, float]:
    out: dict[str, Metrics] = defaultdict(Metrics)
    for s, q, sigma in scored:
        out[s.stream_group].add(s, q, sigma)
    return {g: float(m.summary()["cov80"]) for g, m in sorted(out.items())}  # type: ignore[arg-type]


def nqc_flips(dataset: Dataset) -> dict[str, dict[str, int]]:
    """Per year: series observed, value -> NQC, NQC -> value (consecutive observations)."""
    out: dict[str, dict[str, int]] = {
        y: {"series": 0, "nqc": 0, "to_nqc": 0, "from_nqc": 0} for y in dataset.years
    }
    for s in dataset.series.values():
        for i, o in enumerate(s.obs):
            row = out[o.year]
            row["series"] += 1
            row["nqc"] += o.status == "NQC"
            if i == 0:
                continue
            prev = s.obs[i - 1]
            if prev.status == "VALUE" and o.status == "NQC":
                row["to_nqc"] += 1
            if prev.status == "NQC" and o.status == "VALUE":
                row["from_nqc"] += 1
    return out


# ---------------------------------------------------------------------------
# Golden fixture
# ---------------------------------------------------------------------------


def _spread(items: Sequence[SeriesKey], k: int) -> list[SeriesKey]:
    if k <= 0 or not items:
        return []
    if len(items) <= k:
        return list(items)
    return [items[(2 * i + 1) * len(items) // (2 * k)] for i in range(k)]


def _hypothetical_keys(dataset: Dataset) -> list[SeriesKey]:
    """Course offerings that do not exist: a university that never had the course, in a
    district where other universities have it (exercises the fallbacks)."""
    universities = sorted({k.university_id for k in dataset.series})
    by_course: dict[tuple[str, str | None], set[str]] = defaultdict(set)
    districts: dict[tuple[str, str | None], set[str]] = defaultdict(set)
    for k in dataset.series:
        by_course[(k.course_id, k.stream_quota)].add(k.university_id)
        districts[(k.course_id, k.stream_quota)].add(k.district_id)
    out = []
    for (course, quota), univs in sorted(
        by_course.items(), key=lambda kv: (kv[0][0], kv[0][1] or "")
    ):
        missing = [u for u in universities if u not in univs]
        if len(univs) >= 2 and missing:
            out.append(SeriesKey(course, missing[0], quota, sorted(districts[(course, quota)])[0]))
    return out


def _flags_for(dataset: Dataset, key: SeriesKey) -> tuple[bool, bool, bool, str]:
    """(aptitude, all_island, edd, stream_group) for a key, from the key's own series or,
    for a hypothetical key, the first sibling series of the same course."""
    s = dataset.series.get(key)
    if s is None:
        siblings = sorted(
            (
                v
                for k, v in dataset.series.items()
                if k.course_id == key.course_id and k.stream_quota == key.stream_quota
            ),
            key=lambda v: v.key.sort_key(),
        )
        s = siblings[0]
        edd = any(v.edd for k, v in dataset.series.items() if k.district_id == key.district_id)
        return s.obs[-1].aptitude, s.all_island, edd, s.stream_group
    return s.obs[-1].aptitude, s.all_island, s.edd, s.stream_group


def golden_document(
    dataset: Dataset,
    cfg: EstimatorConfig,
    pools: Mapping[str, Pool],
    target: str,
    cases: int = 20,
    shift: StreamShift | None = None,
) -> dict[str, object]:
    """Cases for the TS engine: inputs plus the expected estimate, quantiles and P(admit).
    Deterministic: candidates sorted by key, picked at evenly spaced positions."""
    ctx = Context(dataset, before=target)
    keys = sorted(ctx.past.series, key=SeriesKey.sort_key)
    preds = {k: ctx.predict(k, cfg) for k in keys}
    kinds: dict[str, list[SeriesKey]] = {k: [] for k in GOLDEN_COUNTS}
    for key in keys:
        s, pred = ctx.past.series[key], preds[key]
        if pred.estimate is None:
            continue
        apt = s.obs[-1].aptitude
        if pred.method != "own":
            kinds["nqc_only"].append(key)
            continue
        if s.all_island:
            kinds["star"].append(key)
        if apt:
            kinds["aptitude"].append(key)
        if key.stream_quota is not None:
            kinds["stream_quota"].append(key)
        plain = not s.all_island and not apt and key.stream_quota is None
        if plain and s.edd:
            kinds["edd"].append(key)
        if plain and not s.edd and pred.confidence == "high":
            kinds["normal"].append(key)
    kinds["fallback"] = [
        k for k in _hypothetical_keys(ctx.past) if ctx.predict(k, cfg).estimate is not None
    ]
    if cases == sum(GOLDEN_COUNTS.values()):
        counts = dict(GOLDEN_COUNTS)
    else:
        counts = dict.fromkeys(GOLDEN_COUNTS, 0)
        order = [k for k in GOLDEN_COUNTS if kinds[k]]
        for i in range(cases):
            counts[order[i % len(order)]] += 1
    chosen: list[tuple[str, SeriesKey]] = []
    used: set[SeriesKey] = set()
    for kind, k in counts.items():
        pool = [key for key in kinds[kind] if key not in used]
        picked = _spread(pool, k)
        if len(picked) < k:
            raise ValueError(f"golden: only {len(picked)} '{kind}' cases, need {k}")
        used.update(picked)
        chosen += [(kind, key) for key in picked]
    out = []
    for i, (kind, key) in enumerate(chosen, start=1):
        pred = ctx.predict(key, cfg)
        apt, star, edd, group = _flags_for(ctx.past, key)
        pool_key = PoolKey(group, apt, str(pred.confidence))
        level = resolve_pool(pools, pool_key)
        quantiles = pools[level].quantiles
        sigma = shift.sigma(group) if shift else 0.0
        estimate = float(pred.estimate)  # type: ignore[arg-type]
        probes = []
        for d in PROBE_OFFSETS:
            z = round(estimate + d, 4)
            p = p_admit_shift(z - estimate, quantiles, sigma)
            probes.append({"z": z, "p": round(p, GOLDEN_DECIMALS), "label": label_for(p)})
        s = ctx.past.series.get(key)
        out.append(
            {
                "id": f"case-{i:02d}",
                "kind": kind,
                "key": key.to_json(),
                "flags": {
                    "aptitude": apt,
                    "all_island_merit": star,
                    "edd": edd,
                    "stream_group": group,
                },
                "history": [
                    {"academic_year": o.year, "status": o.status, "z": o.z}
                    for o in (s.obs if s else ())
                ],
                "prediction": {
                    "estimate": round(estimate, GOLDEN_DECIMALS),
                    "confidence": pred.confidence,
                    "method": pred.method,
                    "own_years": pred.own_years,
                    "inputs": _round_inputs(pred.inputs),
                },
                "pool": level,
                "quantiles": list(quantiles),
                "sigma": sigma,
                "interval80": _interval(estimate, quantiles, sigma, 0.1, 0.9),
                "interval50": _interval(estimate, quantiles, sigma, 0.25, 0.75),
                "probes": probes,
            }
        )
    return {
        "engine": {
            "estimator": cfg.to_json(),
            "target_year": target,
            "p_clamp": [P_MIN, P_MAX],
            "label_thresholds": dict(LABEL_THRESHOLDS),
            "stream_shift": shift is not None,
        },
        "cases": out,
    }


def _interval(
    estimate: float, quantiles: Sequence[float], sigma: float, lo: float, hi: float
) -> list[float]:
    """Cut-off range: estimate + the lo/hi points of the residual mixture."""
    return [
        round(estimate + mixture_quantile(lo, quantiles, sigma), GOLDEN_DECIMALS),
        round(estimate + mixture_quantile(hi, quantiles, sigma), GOLDEN_DECIMALS),
    ]


def _round_inputs(inputs: Mapping[str, object]) -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in inputs.items():
        if isinstance(v, float):
            out[k] = round(v, GOLDEN_DECIMALS)
        elif isinstance(v, list):
            out[k] = [round(x, GOLDEN_DECIMALS) if isinstance(x, float) else x for x in v]
        else:
            out[k] = v
    return out


def dumps(obj: object) -> str:
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


# ---------------------------------------------------------------------------
# Inputs and outputs (I/O lives below this line)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Inputs:
    cutoffs: pd.DataFrame
    dataset: Dataset


def data_version(cutoffs: pd.DataFrame) -> str:
    """sha256 of a canonical CSV of the rows (stable across parquet writers)."""
    cols = sorted(cutoffs.columns)
    order = ["academic_year", "syllabus", "course_id", "university_id", "stream_quota"]
    frame = cutoffs[cols].sort_values([*order, "district_id"], na_position="first")
    text = frame.to_csv(index=False, lineterminator="\n", float_format="%.4f")
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def stream_groups(
    course_stream: pd.DataFrame, quota_series: pd.DataFrame
) -> dict[tuple[str, str | None], str]:
    """Pooling group per (course_id, stream_quota): the single stream, else MULTI."""
    streams: dict[str, set[str]] = defaultdict(set)
    for ids, stream in zip(course_stream["course_id"], course_stream["stream"], strict=True):
        for cid in str(ids).split("|"):
            if cid:
                streams[cid].add(stream)
    out: dict[tuple[str, str | None], str] = {
        (cid, None): (next(iter(s)) if len(s) == 1 else "MULTI") for cid, s in streams.items()
    }
    for (cid, quota), g in quota_series.groupby(["course_id", "stream_quota"]):
        s = set(g["stream"])
        out[(str(cid), str(quota))] = next(iter(s)) if len(s) == 1 else "MULTI"
    return out


def load_inputs() -> Inputs:
    cutoffs = pd.read_parquet(CUTOFFS_PARQUET)
    districts = pd.read_csv(DISTRICTS_CSV, dtype=str)
    edd = set(districts.loc[districts["is_edd"].str.lower() == "true", "id"])
    groups = stream_groups(
        pd.read_csv(COURSE_STREAM_CSV, dtype=str, keep_default_na=False),
        pd.read_csv(QUOTA_SERIES_CSV, dtype=str, keep_default_na=False),
    )
    cols = [
        "course_id",
        "university_id",
        "stream_quota",
        "district_id",
        "academic_year",
        "syllabus",
        "status",
        "z",
        "aptitude_test",
        "all_island_merit",
    ]
    records = cutoffs[cols].to_dict("records")
    return Inputs(cutoffs, build_dataset(records, edd, groups))


def next_year(year: str) -> str:
    a, b = (int(x) for x in year.split("/"))
    return f"{a + 1}/{b + 1}"


@dataclass
class Run:
    results: dict[str, EstimatorResult]
    chosen: EstimatorResult  # the version written to params.json
    naive: EstimatorResult
    met_band: bool
    missing: dict[str, int]
    flips: dict[str, dict[str, int]]
    target: str
    current: EstimatorResult  # chosen estimator, no stream shift
    shifted: EstimatorResult  # chosen estimator with the stream shift
    shift_kept: bool
    worst_group: str
    shift_check: dict[str, dict[str, object]]


def _shift_summary(result: EstimatorResult) -> dict[str, object]:
    t = result.tuning.summary()
    return {
        "brier": t["brier"],
        "cov80": t["cov80"],
        "groups": group_cov80(result.tuning_scored),
    }


def run_backtest(inputs: Inputs) -> Run:
    ds = inputs.dataset
    by_origin: dict[str, dict[EstimatorConfig, list[Scored]]] = {}
    missing: dict[str, int] = {}
    for origin in (*TUNING_ORIGINS, HELD_OUT):
        by_origin[origin], missing[origin] = origin_targets(ds, origin, GRID)
    results = {cfg.key: evaluate(by_origin, cfg) for cfg in GRID}
    rows = [
        {"key": k, "mae": r.tuning.summary()["mae"], "cov80": r.tuning.summary()["cov80"]}
        for k, r in results.items()
    ]
    chosen_key, met = choose_estimator(rows)
    current = results[chosen_key]
    shifted = evaluate_shift(by_origin, current.cfg)
    check = {"current": _shift_summary(current), "stream_shift": _shift_summary(shifted)}
    kept, worst = keep_stream_shift(check["current"], check["stream_shift"])
    return Run(
        results=results,
        chosen=shifted if kept else current,
        naive=results["naive"],
        met_band=met,
        missing=missing,
        flips=nqc_flips(ds),
        target=next_year(ds.years[-1]),
        current=current,
        shifted=shifted,
        shift_kept=kept,
        worst_group=worst,
        shift_check=check,
    )


def params_document(
    run: Run, version: str, generated_at: str, offsets: Mapping[str, float]
) -> dict[str, object]:
    t, h = run.chosen.tuning.summary(), run.chosen.held_out.summary()
    nt, nh = run.naive.tuning.summary(), run.naive.held_out.summary()
    return {
        "schema": 1,
        "data_version": version,
        "generated_at": generated_at,
        "target_year": run.target,
        "estimator": run.chosen.cfg.to_json(),
        "confidence": {"high_min_own_years": HIGH_MIN_YEARS, "medium_min_own_years": 1},
        "fallbacks": [
            "f1: median over all districts of the same course, university and stream_quota "
            "in its latest year",
            "f2: median of other universities' value for the same course, stream_quota and "
            "district in their latest year, plus the university offset",
            "f3: median of the course over all universities and districts in its latest year",
        ],
        "university_offsets": {u: round(o, GOLDEN_DECIMALS) for u, o in offsets.items()},
        "min_pool_size": MIN_POOL,
        "pool_levels": list(POOL_LEVELS),
        "pools": {
            k: {"n": p.n, "quantiles": list(p.quantiles)} for k, p in run.chosen.pools.items()
        },
        "p_clamp": [P_MIN, P_MAX],
        "label_thresholds": dict(LABEL_THRESHOLDS),
        "stream_shift": _shift_block(run),
        "accuracy": _accuracy_block(run),
        "selection": {
            "tuning_origins": list(TUNING_ORIGINS),
            "held_out": HELD_OUT,
            "coverage_band": list(COVERAGE_BAND),
            "met_band": run.met_band,
            "chosen": {
                "key": run.chosen.cfg.key,
                "tuning_mae": _r(t["mae"]),
                "tuning_cov80": _r(t["cov80"]),
                "held_out_mae": _r(h["mae"]),
                "held_out_cov80": _r(h["cov80"]),
            },
            "naive": {"tuning_mae": _r(nt["mae"]), "held_out_mae": _r(nh["mae"])},
        },
    }


def _accuracy_block(run: Run) -> dict[str, object]:
    """Plain-English numbers for the app's About page (same as data/reports/backtest.md)."""
    t, h = run.chosen.tuning, run.chosen.held_out
    hs = h.summary()

    def admitted(m: Metrics, label: str) -> float | None:
        n, ok = m.labels[label]
        return _r(ok / n) if n else None

    recent = (TUNING_ORIGINS[-1], HELD_OUT)
    return {
        "held_out_year": HELD_OUT,
        "mae_held_out": _r(hs["mae"]),
        "cov80_held_out": _r(hs["cov80"]),
        "safe_admitted_tuning": admitted(t, "Safe"),
        "safe_admitted_held_out": admitted(h, "Safe"),
        "unlikely_admitted_held_out": admitted(h, "Unlikely"),
        "et_shift": {y: _r(run.shifted.shifts.get(("ET", y))) for y in recent},
    }


def _shift_block(run: Run) -> dict[str, object]:
    shift = run.shifted.shift
    assert shift is not None

    def rounded(check: Mapping[str, object]) -> dict[str, object]:
        groups: Mapping[str, float] = check["groups"]  # type: ignore[assignment]
        return {
            "brier": _r(check["brier"]),
            "cov80": _r(check["cov80"]),
            "groups_cov80": {g: _r(v) for g, v in groups.items()},
        }

    return {
        "enabled": run.shift_kept,
        "description": "P(admit) = E_S[F_e(z - estimate - S)], S ~ Normal(0, sigma_g^2), "
        "by 9-node Gauss-Hermite quadrature: sum_k weights[k] * F_e(x - sigma_g * nodes[k])",
        "shrinkage": SHIFT_SHRINK,
        "shift_confidences": list(SHIFT_CONFIDENCES),
        "sigma": dict(shift.sigmas),
        "sigma_all": shift.sigma_all,
        "quadrature": {"nodes": list(GH_NODES), "weights": list(GH_WEIGHTS)},
        "evaluation": {
            "current": rounded(run.shift_check["current"]),
            "stream_shift": rounded(run.shift_check["stream_shift"]),
            "kept": run.shift_kept,
            "worst_group": run.worst_group,
        },
    }


def _r(x: object, d: int = 6) -> float | None:
    return None if x is None else round(float(x), d)  # type: ignore[arg-type]


def main() -> None:
    inputs = load_inputs()
    run = run_backtest(inputs)
    ctx = Context(inputs.dataset, before=run.target)
    generated_at = datetime.now(UTC).replace(microsecond=0).isoformat()
    params = params_document(
        run, data_version(inputs.cutoffs), generated_at, ctx.university_offsets()
    )
    PARAMS_JSON.write_text(dumps(params), encoding="utf-8", newline="\n")
    GOLDEN_JSON.parent.mkdir(parents=True, exist_ok=True)
    golden = golden_document(
        inputs.dataset,
        run.chosen.cfg,
        run.chosen.pools,
        run.target,
        shift=run.shifted.shift if run.shift_kept else None,
    )
    GOLDEN_JSON.write_text(dumps(golden), encoding="utf-8", newline="\n")
    from ugc_pipeline.backtest_report import report_markdown

    REPORT_MD.write_text(report_markdown(run), encoding="utf-8", newline="\n")
    t, h = run.chosen.tuning.summary(), run.chosen.held_out.summary()
    print(
        f"chosen {run.chosen.cfg.key}: tuning MAE {t['mae']:.4f} cov80 {t['cov80']:.3f}; "
        f"held-out MAE {h['mae']:.4f} cov80 {h['cov80']:.3f}; band met: {run.met_band}; "
        f"stream shift kept: {run.shift_kept} (worst group {run.worst_group})"
    )


if __name__ == "__main__":
    main()
