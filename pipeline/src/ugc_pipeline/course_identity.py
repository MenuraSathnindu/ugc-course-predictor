"""Course identity across years: one `course_id` per course series.

Two printed course names are merged into one series only with evidence:

(a) the same Uni-Code, at the same university, in the Handbooks of two consecutive
    academic years, and the names do not conflict (one name's words contain the
    other's, e.g. "PHYSICAL SCIENCE" -> "PHYSICAL SCIENCE (GENERAL)");
(b) the names differ only in punctuation/spacing or by one character, they share a
    university, and their years at every shared university do not overlap;
(manual) a pair the maintainer approved in mappings/course_merges.csv.

Everything else that looks related is listed as a candidate for a human to decide;
nothing is merged on name similarity alone. A series' `course_id` is the slug of its
most recent name. Stream-split columns (e.g. ARTS (SAB) - A / - B) take the course_id of
their base course from mappings/stream_quota.csv.
"""

from __future__ import annotations

import itertools
import re
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

import pandas as pd


@dataclass(frozen=True)
class Merge:
    rule: str
    a: str
    b: str
    evidence: str


@dataclass(frozen=True)
class Candidate:
    a: str
    b: str
    reason: str


@dataclass
class IdentityResult:
    course_ids: dict[str, str]
    merges: list[Merge] = field(default_factory=list)
    candidates: list[Candidate] = field(default_factory=list)


def slug(name: str) -> str:
    """Stable id from a name; '&' is kept as 'amp' so '&' and 'AND' stay distinct."""
    text = name.casefold().replace("&", " amp ")
    return re.sub(r"[^0-9a-z]+", "-", text).strip("-")


def _words(name: str) -> set[str]:
    return set(re.findall(r"[0-9a-z]+", name.casefold().replace("&", " and ")))


def names_conflict(a: str, b: str) -> bool:
    """True when neither name's words contain the other's."""
    wa, wb = _words(a), _words(b)
    return not (wa <= wb or wb <= wa)


def _punct_key(name: str) -> str:
    return re.sub(r"[^0-9a-z]", "", name.casefold())


def _within_one_edit(a: str, b: str) -> bool:
    a, b = " ".join(a.casefold().split()), " ".join(b.casefold().split())
    if a == b:
        return True
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) > len(b):
        a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]:
        i += 1
    if len(a) == len(b):
        return a[i + 1 :] == b[i + 1 :]
    return a[i:] == b[i + 1 :]


def year_start(academic_year: str) -> int:
    return int(academic_year[:4])


class _UnionFind:
    def __init__(self, items: Iterable[str]) -> None:
        self.parent = {item: item for item in items}

    def find(self, item: str) -> str:
        while self.parent[item] != item:
            self.parent[item] = self.parent[self.parent[item]]
            item = self.parent[item]
        return item

    def union(self, a: str, b: str) -> None:
        self.parent[self.find(a)] = self.find(b)


def assign_course_ids(
    cutoffs: pd.DataFrame,
    handbook: pd.DataFrame,
    text_years: Iterable[str],
    split_base: Mapping[str, str],
    manual: Iterable[tuple[str, str, str]] = (),
) -> IdentityResult:
    """Group the cut-off course names into series and give each a course_id.

    cutoffs: academic_year, course, university (canonical cut-off names).
    handbook: academic_year, uni_code, course, university, with the handbook names
        already mapped to canonical cut-off names (None where they do not map).
    text_years: the academic years whose Handbook could be read.
    split_base: stream-split course name -> course_id of its base course.
    manual: (a, b, note) merges approved by the maintainer.
    """
    pairs = cutoffs[["academic_year", "course", "university"]].drop_duplicates()
    names = sorted(set(pairs["course"]) - set(split_base))
    uf = _UnionFind(names)
    merges: list[Merge] = []
    candidates: dict[frozenset[str], Candidate] = {}

    def candidate(a: str, b: str, reason: str) -> None:
        candidates.setdefault(frozenset((a, b)), Candidate(*sorted((a, b)), reason))

    def merge(rule: str, a: str, b: str, evidence: str) -> None:
        if uf.find(a) != uf.find(b):
            uf.union(a, b)
            merges.append(Merge(rule, *sorted((a, b)), evidence))

    # (a) same Uni-Code + same university in consecutive readable Handbooks.
    readable = {year_start(y) for y in text_years}
    hb = handbook.dropna(subset=["course", "university"])
    hb = hb[hb["course"].isin(names)]
    for code, group in hb.groupby("uni_code"):
        rows = group.assign(_y=group["academic_year"].map(year_start)).sort_values("_y")
        records = rows.to_dict("records")
        for r1, r2 in itertools.pairwise(records):
            if r1["course"] == r2["course"] or r1["university"] != r2["university"]:
                continue
            where = f"Uni-Code {code} at {r1['university']}, {r1['academic_year']} -> "
            where += r2["academic_year"]
            gap = [y for y in range(r1["_y"] + 1, r2["_y"]) if y not in readable]
            if gap:
                missing = ", ".join(f"{y}/{y + 1}" for y in gap)
                candidate(r1["course"], r2["course"], f"{where}; Handbook {missing} not readable")
            elif names_conflict(r1["course"], r2["course"]):
                candidate(r1["course"], r2["course"], f"{where}; names conflict")
            else:
                merge("a", r1["course"], r2["course"], where)

    # (b) punctuation-only or one-character difference, same university, no year overlap.
    years: dict[tuple[str, str], set[int]] = defaultdict(set)
    for row in pairs.itertuples(index=False):
        years[(row.course, row.university)].add(year_start(row.academic_year))
    universities: dict[str, set[str]] = defaultdict(set)
    for course, university in years:
        universities[course].add(university)
    for i, a in enumerate(names):
        for b in names[i + 1 :]:
            shared = universities[a] & universities[b]
            if not shared or any(years[(a, u)] & years[(b, u)] for u in shared):
                continue
            university = sorted(shared)[0]
            span = (
                f"{university}: {_span(years[(a, university)])} vs {_span(years[(b, university)])}"
            )
            if _punct_key(a) == _punct_key(b) or _within_one_edit(a, b):
                merge("b", a, b, span)
            elif not names_conflict(a, b):
                candidate(a, b, f"similar names, no Uni-Code evidence ({span})")

    for a, b, note in manual:
        if a in uf.parent and b in uf.parent:
            merge("manual", a, b, note or "approved in mappings/course_merges.csv")

    last_year = pairs.groupby("course")["academic_year"].max().map(year_start)
    groups: dict[str, list[str]] = defaultdict(list)
    for name in names:
        groups[uf.find(name)].append(name)
    course_ids = dict(split_base)
    owner: dict[str, str] = {}
    base_ids = set(split_base.values())
    for members in groups.values():
        latest = max(members, key=lambda n: (last_year[n], n))
        course_id = slug(latest)
        if course_id in owner and course_id not in base_ids:
            raise ValueError(f"course_id {course_id!r} for {owner[course_id]!r} and {latest!r}")
        owner[course_id] = latest
        course_ids.update(dict.fromkeys(members, course_id))

    merged_pairs = {frozenset((m.a, m.b)) for m in merges}
    kept = [
        c
        for key, c in sorted(candidates.items(), key=lambda kv: (kv[1].a, kv[1].b))
        if key not in merged_pairs and course_ids.get(c.a) != course_ids.get(c.b)
    ]
    return IdentityResult(course_ids=course_ids, merges=merges, candidates=kept)


def _span(years: set[int]) -> str:
    lo, hi = min(years), max(years)
    return f"{lo}/{lo + 1}" if lo == hi else f"{lo}/{lo + 1}-{hi}/{hi + 1}"
