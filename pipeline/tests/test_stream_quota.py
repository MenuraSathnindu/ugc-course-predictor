import pandas as pd
import pytest

from ugc_pipeline.stream_quota import StreamQuotaError, resolve_series

MEMBERS = pd.DataFrame(
    {
        "stream_quota": ["BIO", "COMMERCE", "BIO+PHYS", "BIO+PHYS", "OTHER"],
        "stream": ["BIO", "COMMERCE", "BIO", "PHYS", "*REST*"],
    }
)


def _course_streams(code: str, streams: list[str]) -> pd.DataFrame:
    return pd.DataFrame({"course_code": code, "stream": streams})


def _series(code: str, course_id: str, quotas: list[str]) -> pd.DataFrame:
    return pd.DataFrame({"course_code": code, "course_id": course_id, "stream_quota": quotas})


def test_rest_is_every_course_stream_minus_the_other_series() -> None:
    out = resolve_series(
        _series("027", "mit", ["BIO", "OTHER"]),
        MEMBERS,
        _course_streams("027", ["BIO", "PHYS", "OTHER"]),
    )
    got = out.groupby("stream_quota")["stream"].agg(set).to_dict()
    assert got == {"BIO": {"BIO"}, "OTHER": {"PHYS", "OTHER"}}
    assert set(out.loc[out["stream_quota"] == "OTHER", "rule"]) == {"*REST*"}
    assert set(out.loc[out["stream_quota"] == "BIO", "rule"]) == {"members"}


def test_fixed_members_are_copied() -> None:
    out = resolve_series(
        _series("107", "fbm", ["BIO+PHYS", "COMMERCE"]),
        MEMBERS,
        _course_streams("107", ["BIO", "PHYS", "COMMERCE"]),
    )
    assert sorted(out.loc[out["stream_quota"] == "BIO+PHYS", "stream"]) == ["BIO", "PHYS"]


def test_rest_that_leaves_nothing_is_an_error() -> None:
    with pytest.raises(StreamQuotaError, match="027"):
        resolve_series(
            _series("027", "mit", ["BIO", "OTHER"]), MEMBERS, _course_streams("027", ["BIO"])
        )


def test_rest_needs_the_course_streams() -> None:
    with pytest.raises(StreamQuotaError, match="027"):
        resolve_series(
            _series("027", "mit", ["BIO", "OTHER"]), MEMBERS, _course_streams("999", ["BIO"])
        )


def test_an_unknown_label_is_an_error() -> None:
    with pytest.raises(StreamQuotaError, match="ARTS"):
        resolve_series(_series("021", "sab", ["ARTS"]), MEMBERS, _course_streams("021", ["ARTS"]))
