"""End-to-end orchestrator for scraping, parsing, AI enrichment, and SQLite export."""

from __future__ import annotations

import argparse
import json

from processor.ai_enrich import enrich_all
from processor.build_database import build_and_export
from scraper.fetch_sources import fetch_all
from scraper.parse_html import parse_all


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Freshworks Company Intelligence pipeline.")
    parser.add_argument(
        "--scrape",
        action="store_true",
        help="Re-fetch live web pages and public APIs into data/raw/ before parsing.",
    )
    args = parser.parse_args()

    if args.scrape:
        print("[1/4] Fetching live official pages & public APIs...")
        manifest = fetch_all()
        ok = sum(1 for s in manifest["sources"] if s.get("ok"))
        print(f"      Fetched {ok}/{len(manifest['sources'])} sources.")
    else:
        print("[1/4] Using cached raw snapshots in data/raw/ (pass --scrape to re-fetch).")

    print("[2/4] Parsing HTML (__NEXT_DATA__) & API payloads...")
    parsed = parse_all()
    print(
        f"      Parsed {len(parsed['leadership_cards'])} leadership cards, "
        f"{len(parsed['locations'])} locations, {len(parsed['products'])} products."
    )

    print("[3/4] Running AI enrichment, deduplication & data quality audit...")
    enriched = enrich_all()
    print(
        f"      Mode: {enriched['audit']['ai_mode']} | "
        f"Deduplicated executives: {len(enriched['executives'])} "
        f"(removed {enriched['audit']['duplicates_removed']} duplicate)"
    )

    print("[4/4] Building SQLite database & exporting CSV/JSON datasets...")
    summary = build_and_export(enriched)
    print("Done:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
