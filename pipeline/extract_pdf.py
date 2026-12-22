"""Extract cut-offs from UGC PDFs. Usage: uv run python extract_pdf.py --year 2025_2026 | --all"""

from ugc_pipeline.extract_pdf import main

if __name__ == "__main__":
    raise SystemExit(main())
