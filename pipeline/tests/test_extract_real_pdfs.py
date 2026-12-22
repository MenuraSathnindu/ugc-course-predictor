"""Golden cells on real UGC PDFs (from the reference dataset fetch; CI fetches them).

Each value was checked by hand / by the data-auditor against the printed PDF. The
2017/18 cells were read by eye from page images rendered with pypdfium2.
"""

import re
from pathlib import Path

import pandas as pd
import pytest

from ugc_pipeline.crosscheck import camelot_cells, word_cells
from ugc_pipeline.extract_pdf import YearSpec, extract_pdf
from ugc_pipeline.reference import REPO_ROOT

PDF_DIR = REPO_ROOT / "data" / "external" / "sri-lanka-ugc-cutoffs-dataset" / "data" / "raw"
# Official PDFs not in the reference fetch: data/raw locally, data/external/ugc-pdfs in CI.
PDF_DIRS = [
    PDF_DIR,
    REPO_ROOT / "data" / "raw" / "2017_2018",
    REPO_ROOT / "data" / "external" / "ugc-pdfs",
]


def _find_pdf(name: str) -> Path:
    for folder in PDF_DIRS:
        if (folder / name).exists():
            return folder / name
    pytest.skip(f"{name} not found in {[str(d) for d in PDF_DIRS]}")


GOLDEN = {
    # file: [(page, course, university, district_id, printed)]
    "2021_COP_2017_2018-ENGLISH.pdf": [  # rotated pages, not in the reference dataset
        (1, "MEDICINE", "University of Colombo", "gampaha", "2.1886"),
        (1, "MEDICINE", "University of Colombo", "nuwara-eliya", "NQC"),
        (1, "MEDICINE", "Rajarata University of Sri Lanka", "batticaloa", "1.8400"),
        (
            3,
            "ESTATE MANAGEMENT & VALUATION",
            "University of Sri Jayewardenepura",
            "ratnapura",
            "1.5990",
        ),
        (3, "FINANCIAL ENGINEERING", "University of Kelaniya", "kandy", "1.3000"),
        (3, "ARTS", "University of Colombo", "colombo", "1.6342"),
        (3, "ARTS", "University of Colombo", "kilinochchi", "NQC"),
        (8, "DANCE", "Ramanathan Academy of Fine Arts", "ratnapura", "-0.0030"),
        (8, "DANCE", "Swami Vipulananda Institute of Aesthetic Studies", "colombo", "-0.5236"),
    ],
    "COP_2016_2017-ENGLISH.pdf": [
        (1, "MEDICINE", "University of Colombo", "gampaha", "2.2330"),
        (1, "MEDICINE", "University of Colombo", "kilinochchi", "NQC"),
    ],
    "COP_2023_2024-ENGLISH_AR_A4.pdf": [
        (12, "DANCE", "University of the Visual & Performing Arts", "colombo", "0.8351"),
        (
            10,
            "POLYMER SCIENCE AND INDUSTRIAL MANAGEMENT",
            "University of Sri Jayewardenepura",
            "nuwara-eliya",
            "1.2350",
        ),
        (9, "PHARMACY", "University of Peradeniya", "vavuniya", "NQC"),
    ],
    "COP_2024_2025-ENGLISH_Final.pdf": [
        (2, "BIOLOGICAL SCIENCE", "University of Kelaniya", "kegalle", "1.4115"),
        (3, "MANAGEMENT", "University of Sri Jayewardenepura", "nuwara-eliya", "1.6614"),
    ],
    "COP_2025_2026-ENGLISH_Final.pdf": [
        (1, "MEDICINE", "University of Colombo", "gampaha", "2.2624"),
        (10, "MUSIC", "University of Jaffna", "gampaha", "NQC"),
        (4, "ARTS", "University of Peradeniya", "matale", "1.5201"),
    ],
}


def _printed(row: pd.Series) -> str:
    return "NQC" if row["status"] == "NQC" else f"{row['z']:.4f}"


@pytest.mark.needs_pdf
@pytest.mark.parametrize("pdf_name", sorted(GOLDEN))
def test_golden_cells(pdf_name: str) -> None:
    path = _find_pdf(pdf_name)
    year = re.search(r"(\d{4})_\d{4}", pdf_name)[1]
    spec = YearSpec(
        academic_year=f"{year}/{int(year) + 1}", exam_year=int(year), syllabus="combined"
    )

    rows = extract_pdf(Path(path), spec).rows

    for page, course, university, district, printed in GOLDEN[pdf_name]:
        match = rows[
            (rows["course"] == course)
            & (rows["university"] == university)
            & (rows["district_id"] == district)
        ]
        assert len(match) == 1, (course, university, district)
        assert match.iloc[0]["page"] == page
        assert _printed(match.iloc[0]) == printed, (course, university, district)
    assert (rows.groupby(["course", "university"])["district_id"].nunique() == 25).all()


WORD_READER_PAGES = [
    ("2021_COP_2017_2018-ENGLISH.pdf", 1),  # rotated page
    ("2021_COP_2017_2018-ENGLISH.pdf", 3),
    ("COP_2016_2017-ENGLISH.pdf", 1),  # rotated page
    ("COP_2023_2024-ENGLISH_AR_A4.pdf", 12),
    ("COP_2024_2025-ENGLISH_Final.pdf", 3),
    ("COP_2025_2026-ENGLISH_Final.pdf", 1),
    ("COP_2025_2026-ENGLISH_Final.pdf", 10),  # has an empty artefact column
]


@pytest.mark.needs_pdf
@pytest.mark.parametrize(("pdf_name", "page"), WORD_READER_PAGES)
def test_word_reader_agrees_with_camelot_on_every_cell(pdf_name: str, page: int) -> None:
    """The no-grid word reader is the second opinion on camelot pages, so it must work
    on real pages, where rotated header glyphs can carry upright=True from float noise."""
    pdf = _find_pdf(pdf_name)

    words = word_cells(pdf, page)
    camelot = camelot_cells(pdf, page)

    assert len(camelot) >= 25 * 10
    assert words == camelot
