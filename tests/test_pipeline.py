"""Automated verification tests for the Freshworks Company Intelligence pipeline."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from processor.ai_enrich import enrich_all
from processor.build_database import build_and_export
from scraper.parse_html import parse_all

ROOT = Path(__file__).resolve().parent.parent


def test_parse_raw_extracts_all_entities():
    parsed = parse_all()
    assert len(parsed["leadership_cards"]) == 17
    assert len(parsed["locations"]) == 12
    assert len(parsed["products"]) == 11
    assert len(parsed["partners_and_socials"]["featured_partners"]) >= 8
    assert parsed["public_filings_and_wiki"]["sec_edgar"]["cik"] == "0001544522"


def test_ai_enrichment_deduplicates_and_audits():
    enriched = enrich_all()
    audit = enriched["audit"]
    assert audit["duplicates_removed"] == 1
    assert len(enriched["executives"]) == 18

    names = [e["name"] for e in enriched["executives"]]
    assert len(names) == len(set(names)), "Executive names must be deduplicated"

    dennis = next(e for e in enriched["executives"] if e["name"] == "Dennis Woodside")
    assert dennis["is_c_suite"] is True
    assert dennis["is_board_member"] is True
    assert "Google" in dennis["prior_companies"]

    # Frank Pelzer has no public LinkedIn in the scraped bio; must be flagged rather than invented
    frank = next(e for e in enriched["executives"] if e["name"] == "Frank Pelzer")
    assert frank["linkedin_url"] is None
    assert any(
        f["record_name"] == "Frank Pelzer" and f["missing_field"] == "linkedin_url"
        for f in audit["missing_findings"]
    )


def test_sqlite_database_and_web_exports():
    summary = build_and_export()
    db_path = Path(summary["db_path"])
    assert db_path.exists()

    with sqlite3.connect(db_path) as conn:
        exec_cnt = conn.execute("SELECT COUNT(*) FROM executives").fetchone()[0]
        loc_cnt = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
        prod_cnt = conn.execute("SELECT COUNT(*) FROM products_services").fetchone()[0]
        net_cnt = conn.execute("SELECT COUNT(*) FROM network_entities").fetchone()[0]

    assert exec_cnt == 18
    assert loc_cnt == 12
    assert prod_cnt == 11
    assert net_cnt >= 15

    web_json = ROOT / "web" / "data" / "company_intelligence.json"
    assert web_json.exists()
    loaded = json.loads(web_json.read_text(encoding="utf-8"))
    assert loaded["company"]["ticker"] == "FRSH"
    csv_files = [
        "company_profile.csv",
        "executives.csv",
        "locations.csv",
        "products_services.csv",
        "company_network.csv",
    ]
    for csv_name in csv_files:
        assert (ROOT / "data" / csv_name).exists()
        assert (ROOT / "web" / "data" / csv_name).exists()
