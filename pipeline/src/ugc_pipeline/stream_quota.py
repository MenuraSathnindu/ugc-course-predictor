"""Resolve the streams each stream_quota series admits.

`data/reference/stream_quota_members.csv` lists the streams of each label. A member
`*REST*` is a rule, not a stream: the series admits every stream the course admits
(`course_stream.csv`) except the streams of the course's other series. It is used for
OTHER (MIT, Handbook section 2.2.8.2: "the remaining will be selected from other relevant
subject combinations"). The resolved table is `data/reference/stream_quota_series.csv`.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ugc_pipeline.reference import REPO_ROOT

REFERENCE_DIR = REPO_ROOT / "data" / "reference"
MEMBERS_CSV = REFERENCE_DIR / "stream_quota_members.csv"
SERIES_CSV = REFERENCE_DIR / "stream_quota_series.csv"
COURSE_STREAM_CSV = REFERENCE_DIR / "course_stream.csv"
REST = "*REST*"
SERIES_COLUMNS = ["course_code", "course_id", "stream_quota", "stream", "rule"]


class StreamQuotaError(ValueError):
    pass


def resolve_series(
    series: pd.DataFrame, members: pd.DataFrame, course_streams: pd.DataFrame
) -> pd.DataFrame:
    """One row per (course, stream_quota, stream).

    `series` has course_code, course_id, stream_quota (one row per split series);
    `members` has stream_quota, stream; `course_streams` has course_code, stream.
    """
    fixed: dict[str, list[str]] = {}
    rest_labels: set[str] = set()
    for label, group in members.groupby("stream_quota"):
        streams = list(group["stream"])
        if REST in streams:
            if len(streams) != 1:
                raise StreamQuotaError(f"{label}: {REST} cannot be mixed with streams")
            rest_labels.add(str(label))
        else:
            fixed[str(label)] = streams
    eligible = course_streams.groupby("course_code")["stream"].agg(set).to_dict()
    rows: list[dict[str, str]] = []
    for (code, course_id), group in series.groupby(["course_code", "course_id"], dropna=False):
        labels = list(dict.fromkeys(group["stream_quota"]))
        if unknown := [q for q in labels if q not in fixed and q not in rest_labels]:
            raise StreamQuotaError(f"{course_id}: labels not in stream_quota_members: {unknown}")
        taken = {s for q in labels if q in fixed for s in fixed[q]}
        for label in labels:
            if label in fixed:
                rows += [
                    {
                        "course_code": code,
                        "course_id": course_id,
                        "stream_quota": label,
                        "stream": s,
                        "rule": "members",
                    }
                    for s in fixed[label]
                ]
                continue
            if not isinstance(code, str) or code not in eligible:
                raise StreamQuotaError(f"{course_id} ({code}): {label} needs the course streams")
            rest = [s for s in sorted(eligible[code]) if s not in taken]
            if not rest:
                raise StreamQuotaError(f"{course_id} ({code}): {label} leaves no stream")
            rows += [
                {
                    "course_code": code,
                    "course_id": course_id,
                    "stream_quota": label,
                    "stream": s,
                    "rule": REST,
                }
                for s in rest
            ]
    return pd.DataFrame(rows, columns=SERIES_COLUMNS)


def split_series(cutoffs: pd.DataFrame) -> pd.DataFrame:
    """The (course_code, course_id, stream_quota) series in the merged cut-offs."""
    split = cutoffs.dropna(subset=["stream_quota"])
    codes = (
        split.dropna(subset=["uni_code"])
        .assign(course_code=lambda f: f["uni_code"].str[:3])
        .groupby("course_id")["course_code"]
        .agg(lambda c: "|".join(sorted(set(c))))
    )
    out = split[["course_id", "stream_quota"]].drop_duplicates().copy()
    out["course_code"] = out["course_id"].map(codes)
    if (bad := out["course_code"].dropna()).str.contains("|", regex=False).any():
        raise StreamQuotaError(f"split course with several codes: {sorted(set(bad))}")
    return out.sort_values(["course_id", "stream_quota"])[
        ["course_code", "course_id", "stream_quota"]
    ]


def write_series(cutoffs: pd.DataFrame, path: Path = SERIES_CSV) -> pd.DataFrame:
    members = pd.read_csv(MEMBERS_CSV, dtype=str, keep_default_na=False)
    course_streams = pd.read_csv(COURSE_STREAM_CSV, dtype=str, keep_default_na=False)
    out = resolve_series(split_series(cutoffs), members, course_streams)
    out.to_csv(path, index=False, lineterminator="\n")
    return out
