"""Extractor tests on SYNTHETIC fixture PDFs (tests/fixtures/make_fixtures.py).

Golden values below are the cells printed in the fixtures; the fixtures are not UGC data.
"""

from pathlib import Path

import pandas as pd
import pytest

from ugc_pipeline.extract_pdf import (
    CellFormatError,
    DistrictOrderError,
    EmptyColumnError,
    FooterValueError,
    UnmappedNamesError,
    YearSpec,
    extract_pdf,
    run_year,
)
from ugc_pipeline.ingest_reference import CUTOFF_SCHEMA, OUTPUT_COLUMNS

FIXTURES = Path(__file__).parent / "fixtures" / "pdf"
SPEC = YearSpec(academic_year="2099/2100", exam_year=2099, syllabus="combined")


def cell(rows: pd.DataFrame, course: str, university: str, district_id: str) -> pd.Series:
    match = rows[
        (rows["course"] == course)
        & (rows["university"] == university)
        & (rows["district_id"] == district_id)
    ]
    assert len(match) == 1, f"{course} / {university} / {district_id}: {len(match)} rows"
    return match.iloc[0]


@pytest.fixture(scope="module")
def normal():
    return extract_pdf(FIXTURES / "normal.pdf", SPEC)


@pytest.fixture(scope="module")
def markers():
    return extract_pdf(FIXTURES / "markers.pdf", SPEC)


@pytest.fixture(scope="module")
def two_page():
    return extract_pdf(FIXTURES / "two_page.pdf", SPEC)


@pytest.fixture(scope="module")
def rotated():
    return extract_pdf(FIXTURES / "rotated.pdf", SPEC)


# --- normal page -----------------------------------------------------------------


def test_normal_page_has_25_rows_per_column_in_our_schema(normal) -> None:
    rows = normal.rows
    assert list(rows.columns) == OUTPUT_COLUMNS
    assert len(rows) == 5 * 25
    CUTOFF_SCHEMA.validate(rows)
    assert (rows.groupby(["course", "university"])["district_id"].nunique() == 25).all()


def test_normal_page_golden_cells(normal) -> None:
    rows = normal.rows
    gampaha = cell(rows, "MEDICINE", "University of Colombo", "gampaha")
    assert (gampaha["status"], f"{gampaha['z']:.4f}") == ("VALUE", "2.2708")
    assert f"{cell(rows, 'DENTAL SURGERY', 'University of Peradeniya', 'colombo')['z']:.4f}" == (
        "1.9512"
    )
    negative = cell(rows, "TRANSLATION STUDIES", "Eastern University, Sri Lanka", "kandy")
    assert f"{negative['z']:.4f}" == "-0.4030"
    trailing_zeros = cell(rows, "TRANSLATION STUDIES", "Eastern University, Sri Lanka", "galle")
    assert f"{trailing_zeros['z']:.4f}" == "1.8000"


def test_wrapped_header_names_are_joined(normal) -> None:
    row = cell(
        normal.rows,
        "INDUSTRIAL STATISTICS & MATHEMATICAL FINANCE",
        "University of Colombo",
        "ratnapura",
    )
    assert f"{row['z']:.4f}" == "1.4832"


def test_rows_carry_provenance(normal) -> None:
    rows = normal.rows
    assert set(rows["source"]) == {"ugc-pdf:normal.pdf"}
    assert set(rows["source_pdf"]) == {"normal.pdf"}
    assert set(rows["page"]) == {1}
    assert set(rows["academic_year"]) == {"2099/2100"}
    assert set(rows["exam_year"]) == {2099}
    assert set(rows["syllabus"]) == {"combined"}
    assert rows["uni_code"].isna().all()


def test_page_log_records_reader(normal) -> None:
    assert [(p.page, p.reader) for p in normal.pages] == [(1, "pdfplumber")]


# --- markers, NQC, blanks --------------------------------------------------------


def test_star_and_hash_become_flags_and_are_stripped(markers) -> None:
    rows = markers.rows
    arts = cell(rows, "ARTS", "University of Colombo", "kandy")
    assert (bool(arts["all_island_merit"]), bool(arts["aptitude_test"])) == (True, False)
    assert arts["course_name_raw"] == "ARTS *"

    mass_media = cell(
        rows, "ARTS (SP) / MASS MEDIA", "University of Colombo - Sri Palee Campus", "colombo"
    )
    assert (bool(mass_media["all_island_merit"]), bool(mass_media["aptitude_test"])) == (
        True,
        True,
    )

    music = cell(rows, "MUSIC", "University of Jaffna", "matara")
    assert (bool(music["all_island_merit"]), bool(music["aptitude_test"])) == (False, True)


def test_nqc_is_null_never_zero(markers) -> None:
    rows = markers.rows
    for course, university, district in [
        ("ARTS (SP) / MASS MEDIA", "University of Colombo - Sri Palee Campus", "mannar"),
        ("ARTS (SP) / MASS MEDIA", "University of Colombo - Sri Palee Campus", "kilinochchi"),
        ("MUSIC", "University of Jaffna", "gampaha"),
    ]:
        row = cell(rows, course, university, district)
        assert row["status"] == "NQC"
        assert pd.isna(row["z"])


def test_blank_cell_is_not_offered(markers) -> None:
    for district in ["colombo", "badulla"]:
        row = cell(markers.rows, "MUSIC", "University of Jaffna", district)
        assert row["status"] == "NOT_OFFERED"
        assert pd.isna(row["z"])


# --- multi-page, notice page, empty artefact column -----------------------------


def test_blocks_continue_across_pages_with_page_per_cell(two_page) -> None:
    rows = two_page.rows
    assert len(rows) == 5 * 25
    arts = rows[rows["course"] == "ARTS"]
    assert sorted(arts["university"].unique()) == [
        "University of Colombo",
        "University of Kelaniya",
        "University of Peradeniya",
        "University of Sri Jayewardenepura",
    ]
    assert set(arts.loc[arts["university"] == "University of Colombo", "page"]) == {2}
    assert set(arts.loc[arts["university"] == "University of Kelaniya", "page"]) == {3}
    music = cell(rows, "MUSIC", "University of Sri Jayewardenepura", "gampaha")
    assert (f"{music['z']:.4f}", music["page"]) == ("0.8801", 3)


def test_notice_page_and_empty_column_are_logged_not_extracted(two_page) -> None:
    pages = {p.page: p for p in two_page.pages}
    assert pages[1].reader == "none"
    assert any("empty column" in note for note in pages[3].notes)


# --- rotated page ----------------------------------------------------------------


def test_rotated_page_is_read(rotated) -> None:
    rows = rotated.rows
    assert len(rows) == 2 * 25
    assert f"{cell(rows, 'MEDICINE', 'University of Colombo', 'gampaha')['z']:.4f}" == "2.2283"
    assert f"{cell(rows, 'MEDICINE', 'University of Peradeniya', 'ratnapura')['z']:.4f}" == (
        "2.0540"
    )


# --- camelot fallback ------------------------------------------------------------


def test_camelot_fallback_gives_the_same_rows_and_is_logged(normal) -> None:
    fallback = extract_pdf(FIXTURES / "normal.pdf", SPEC, force_camelot_pages={1})

    assert [(p.page, p.reader) for p in fallback.pages] == [(1, "camelot")]
    keys = ["course", "university", "district_id"]
    left = normal.rows.sort_values(keys).reset_index(drop=True)
    right = fallback.rows.sort_values(keys).reset_index(drop=True)
    pd.testing.assert_frame_equal(left, right)


# --- loud failures ---------------------------------------------------------------


def test_district_order_mismatch_fails_loudly() -> None:
    with pytest.raises(DistrictOrderError, match=r"page 1.*KANDY") as info:
        extract_pdf(FIXTURES / "error_district_order.pdf", SPEC)
    assert "MATALE" in str(info.value)


def test_bad_cell_names_page_column_and_district() -> None:
    with pytest.raises(CellFormatError) as info:
        extract_pdf(FIXTURES / "error_bad_cell.pdf", SPEC)
    message = str(info.value)
    for part in ["page 1", "MEDICINE (University of Colombo)", "KANDY", "'2.233'"]:
        assert part in message


def test_unmapped_names_are_all_listed() -> None:
    with pytest.raises(UnmappedNamesError) as info:
        extract_pdf(FIXTURES / "error_unmapped.pdf", SPEC)
    printed = {(u.kind, u.printed) for u in info.value.names}
    assert printed == {
        ("course", "UNDERWATER BASKET WEAVING"),
        ("university", "University of Atlantis"),
    }
    assert all(u.page == 1 for u in info.value.names)


def test_value_in_footer_rows_fails() -> None:
    with pytest.raises(FooterValueError, match=r"1\.2345"):
        extract_pdf(FIXTURES / "error_footer_value.pdf", SPEC)


def test_empty_header_column_with_a_value_fails() -> None:
    with pytest.raises(EmptyColumnError, match="MATARA"):
        extract_pdf(FIXTURES / "error_empty_column_with_value.pdf", SPEC)


# --- year folders and the per-year runner ---------------------------------------


@pytest.mark.parametrize(
    ("folder", "expected"),
    [
        ("2017_2018", ("2017/2018", 2017, "combined")),
        ("2020_2021_old", ("2020/2021", 2020, "old")),
        ("2019_2020_new", ("2019/2020", 2019, "new")),
    ],
)
def test_year_spec_from_folder(folder: str, expected: tuple) -> None:
    spec = YearSpec.from_folder(folder)
    assert (spec.academic_year, spec.exam_year, spec.syllabus) == expected


def _raw_dir(tmp_path: Path, folder: str, fixture: str) -> Path:
    raw = tmp_path / "raw" / folder
    raw.mkdir(parents=True)
    (raw / fixture).write_bytes((FIXTURES / fixture).read_bytes())
    return tmp_path / "raw"


def test_run_year_writes_parquet_and_report(tmp_path: Path) -> None:
    raw = _raw_dir(tmp_path, "2099_2100", "normal.pdf")
    out = run_year(
        "2099_2100",
        raw_dir=raw,
        processed_dir=tmp_path / "processed",
        reports_dir=tmp_path / "reports",
    )

    assert out == tmp_path / "processed" / "cutoffs_extracted_2099_2100.parquet"
    assert len(pd.read_parquet(out)) == 125
    report = (tmp_path / "reports" / "extraction_2099_2100.md").read_text(encoding="utf-8")
    assert "normal.pdf" in report
    assert "pdfplumber" in report


def test_run_year_writes_unmapped_report_and_fails(tmp_path: Path) -> None:
    raw = _raw_dir(tmp_path, "2099_2100", "error_unmapped.pdf")
    with pytest.raises(UnmappedNamesError):
        run_year(
            "2099_2100",
            raw_dir=raw,
            processed_dir=tmp_path / "processed",
            reports_dir=tmp_path / "reports",
        )

    report = (tmp_path / "reports" / "unmapped_2099_2100.md").read_text(encoding="utf-8")
    assert "UNDERWATER BASKET WEAVING" in report
    assert "University of Atlantis" in report
    assert not (tmp_path / "processed" / "cutoffs_extracted_2099_2100.parquet").exists()
