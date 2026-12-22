"""Command-line entry point. Extraction commands are added in later phases."""

from ugc_pipeline.reference import load_districts


def main() -> None:
    districts = load_districts()
    edd_count = sum(d.is_edd for d in districts)
    print(f"ugc-pipeline: {len(districts)} districts loaded ({edd_count} EDDs).")
