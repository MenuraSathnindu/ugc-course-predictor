"""Reconcile our extraction: uv run python reconcile.py [--year 2024_2025]"""

from ugc_pipeline.reconcile import main

if __name__ == "__main__":
    raise SystemExit(main())
