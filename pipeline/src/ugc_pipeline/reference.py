"""Loaders for hand-checked reference tables in data/reference/."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[3]
REFERENCE_DIR = REPO_ROOT / "data" / "reference"


@dataclass(frozen=True, slots=True)
class District:
    id: str
    name_en: str
    ugc_order: int
    is_edd: bool


def _parse_bool(value: str) -> bool:
    normalised = value.strip().lower()
    if normalised not in {"true", "false"}:
        raise ValueError(f"expected 'true' or 'false', got {value!r}")
    return normalised == "true"


def load_districts(path: Path | None = None) -> list[District]:
    """Return the 25 districts sorted by their row order in UGC cut-off tables (ugc_order)."""
    csv_path = path or REFERENCE_DIR / "districts.csv"
    with csv_path.open(newline="", encoding="utf-8") as handle:
        rows = [
            District(
                id=row["id"].strip(),
                name_en=row["name_en"].strip(),
                ugc_order=int(row["ugc_order"]),
                is_edd=_parse_bool(row["is_edd"]),
            )
            for row in csv.DictReader(handle)
        ]
    return sorted(rows, key=lambda d: d.ugc_order)
