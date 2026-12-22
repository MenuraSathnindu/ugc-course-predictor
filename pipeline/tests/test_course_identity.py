"""Course identity across years: merge rename series only with evidence."""

import pandas as pd

from ugc_pipeline.course_identity import assign_course_ids, names_conflict, slug

TEXT_YEARS = ["2019/2020", "2020/2021", "2022/2023", "2023/2024"]


def series(rows: list[tuple[str, str, str]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["academic_year", "course", "university"])


def handbook(rows: list[tuple[str, str, str | None, str | None]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["academic_year", "uni_code", "course", "university"])


def test_slug_is_stable_and_readable() -> None:
    assert slug("ARTS (SP) / MASS MEDIA") == "arts-sp-mass-media"
    assert slug("SPEECH & HEARING SCIENCES") == "speech-amp-hearing-sciences"


def test_names_conflict_only_when_neither_name_contains_the_other() -> None:
    assert not names_conflict("PHYSICAL SCIENCE", "PHYSICAL SCIENCE (GENERAL)")
    assert not names_conflict("SCIENCE & TECHNOLOGY", "SCIENCE AND TECHNOLOGY")
    assert names_conflict("AGRICULTURE", "FOOD SCIENCE")


def test_rule_a_same_unicode_and_university_in_consecutive_handbooks() -> None:
    cut = series(
        [
            ("2019/2020", "PHYSICAL SCIENCE", "Uni X"),
            ("2020/2021", "PHYSICAL SCIENCE (GENERAL)", "Uni X"),
        ]
    )
    hb = handbook(
        [
            ("2019/2020", "013X", "PHYSICAL SCIENCE", "Uni X"),
            ("2020/2021", "013X", "PHYSICAL SCIENCE (GENERAL)", "Uni X"),
        ]
    )
    result = assign_course_ids(cut, hb, TEXT_YEARS, split_base={})

    assert result.course_ids["PHYSICAL SCIENCE"] == result.course_ids["PHYSICAL SCIENCE (GENERAL)"]
    assert [(m.rule, m.a, m.b) for m in result.merges] == [
        ("a", "PHYSICAL SCIENCE", "PHYSICAL SCIENCE (GENERAL)")
    ]


def test_rule_a_conflicting_names_go_to_candidates() -> None:
    cut = series([("2022/2023", "AGRICULTURE", "Uni X"), ("2023/2024", "FOOD SCIENCE", "Uni X")])
    hb = handbook(
        [
            ("2022/2023", "007X", "AGRICULTURE", "Uni X"),
            ("2023/2024", "007X", "FOOD SCIENCE", "Uni X"),
        ]
    )
    result = assign_course_ids(cut, hb, TEXT_YEARS, split_base={})

    assert result.course_ids["AGRICULTURE"] != result.course_ids["FOOD SCIENCE"]
    assert any(
        {c.a, c.b} == {"AGRICULTURE", "FOOD SCIENCE"} and "conflict" in c.reason
        for c in result.candidates
    )


def test_rule_a_needs_the_same_university_and_consecutive_years() -> None:
    cut = series(
        [
            ("2020/2021", "SCIENCE & TECHNOLOGY", "Uni X"),
            ("2022/2023", "SCIENCE AND TECHNOLOGY", "Uni X"),  # 2021/22 handbook missing
        ]
    )
    hb = handbook(
        [
            ("2020/2021", "064X", "SCIENCE & TECHNOLOGY", "Uni X"),
            ("2022/2023", "064X", "SCIENCE AND TECHNOLOGY", "Uni X"),
        ]
    )
    result = assign_course_ids(cut, hb, TEXT_YEARS, split_base={})

    assert result.course_ids["SCIENCE & TECHNOLOGY"] != result.course_ids["SCIENCE AND TECHNOLOGY"]
    assert any(
        {c.a, c.b} == {"SCIENCE & TECHNOLOGY", "SCIENCE AND TECHNOLOGY"} for c in result.candidates
    )


def test_rule_b_punctuation_or_one_character_without_year_overlap() -> None:
    cut = series(
        [
            ("2016/2017", "ARTS (SAB)", "Uni X"),
            ("2017/2018", "ARTS(SAB)", "Uni X"),
            ("2016/2017", "PHARMACY", "Uni Y"),
            ("2017/2018", "PHARMACYS", "Uni Y"),
        ]
    )
    result = assign_course_ids(cut, handbook([]), TEXT_YEARS, split_base={})

    assert result.course_ids["ARTS (SAB)"] == result.course_ids["ARTS(SAB)"]
    assert result.course_ids["PHARMACY"] == result.course_ids["PHARMACYS"]
    assert {m.rule for m in result.merges} == {"b"}


def test_rule_b_does_not_merge_and_vs_ampersand_or_overlapping_years() -> None:
    cut = series(
        [
            ("2016/2017", "SPEECH & HEARING SCIENCES", "Uni X"),
            ("2017/2018", "SPEECH AND HEARING SCIENCES", "Uni X"),
            ("2016/2017", "ENGINEERING (EM)", "Uni Y"),
            ("2016/2017", "ENGINEERING (TM)", "Uni Y"),  # same year: two different courses
            ("2016/2017", "ARTS", "Uni Z"),
            ("2017/2018", "ART", "Uni W"),  # different university
        ]
    )
    result = assign_course_ids(cut, handbook([]), TEXT_YEARS, split_base={})
    ids = result.course_ids

    assert ids["SPEECH & HEARING SCIENCES"] != ids["SPEECH AND HEARING SCIENCES"]
    assert ids["ENGINEERING (EM)"] != ids["ENGINEERING (TM)"]
    assert ids["ARTS"] != ids["ART"]
    assert any(
        {c.a, c.b} == {"SPEECH & HEARING SCIENCES", "SPEECH AND HEARING SCIENCES"}
        for c in result.candidates
    )


def test_stream_split_courses_share_their_base_course_id() -> None:
    cut = series(
        [
            ("2025/2026", "ARTS (SAB) - A [Arts Stream]", "Uni X"),
            ("2025/2026", "ARTS (SAB) - B [Commerce Stream]", "Uni X"),
        ]
    )
    split = {
        "ARTS (SAB) - A [Arts Stream]": "arts-sab",
        "ARTS (SAB) - B [Commerce Stream]": "arts-sab",
    }
    result = assign_course_ids(cut, handbook([]), TEXT_YEARS, split_base=split)

    assert result.course_ids["ARTS (SAB) - A [Arts Stream]"] == "arts-sab"
    assert result.course_ids["ARTS (SAB) - B [Commerce Stream]"] == "arts-sab"


def test_course_id_of_a_series_is_the_slug_of_its_latest_name() -> None:
    cut = series([("2016/2017", "ARTS (SAB)", "Uni X"), ("2017/2018", "ARTS(SAB)", "Uni X")])
    result = assign_course_ids(cut, handbook([]), TEXT_YEARS, split_base={})

    assert result.course_ids["ARTS (SAB)"] == slug("ARTS(SAB)")
