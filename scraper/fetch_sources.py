"""Fetch official company web pages and public APIs into data/raw/."""

from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import requests

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"

DEFAULT_HEADERS = {
    "User-Agent": "StageX-CompanyIntelligenceBot/1.0 (DataAnalystAssessment; +https://github.com)",
    "Accept-Language": "en-US,en;q=0.9",
}

SEC_HEADERS = {
    "User-Agent": "StageXCompanyIntelligence research@stagex-assessment.local",
    "Accept": "application/json",
}

OFFICIAL_PAGES: dict[str, str] = {
    "freshworks_about.html": "https://www.freshworks.com/company/about/",
    "freshworks_leadership.html": "https://www.freshworks.com/company/leadership/",
    "freshworks_contact.html": "https://www.freshworks.com/contact-us/",
    "freshworks_products.html": "https://www.freshworks.com/products/",
    "freshworks_partners.html": "https://www.freshworks.com/company/partners/",
    "freshworks_newsroom.html": "https://www.freshworks.com/company/newsroom/",
}

PUBLIC_APIS: dict[str, str] = {
    "wikipedia_summary.json": "https://en.wikipedia.org/api/rest_v1/page/summary/Freshworks",
    "wikipedia_parse.json": (
        "https://en.wikipedia.org/w/api.php?action=parse&page=Freshworks"
        "&format=json&prop=text|links|externallinks"
    ),
}


def _fetch_url(url: str, headers: dict[str, str], timeout: int = 20) -> tuple[int, str, float]:
    """Perform an HTTP GET and return (status_code, text_body, elapsed_ms)."""
    start = time.perf_counter()
    resp = requests.get(url, headers=headers, timeout=timeout)
    elapsed_ms = round((time.perf_counter() - start) * 1000, 1)
    resp.raise_for_status()
    return resp.status_code, resp.text, elapsed_ms


def _save_text(path: Path, content: str) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return len(content.encode("utf-8"))


def fetch_all(output_dir: Path = RAW_DIR) -> dict[str, Any]:
    """Fetch all configured official pages and public APIs, recording a manifest."""
    output_dir.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "company": "Freshworks Inc.",
        "fetched_at_utc": datetime.now(timezone.utc).isoformat(),
        "sources": [],
    }

    # 1. Official HTML pages
    for filename, url in OFFICIAL_PAGES.items():
        record: dict[str, Any] = {"file": filename, "url": url, "source_type": "official_html"}
        try:
            status, body, elapsed = _fetch_url(url, DEFAULT_HEADERS)
            size = _save_text(output_dir / filename, body)
            record.update({"status": status, "bytes": size, "elapsed_ms": elapsed, "ok": True})
        except Exception as exc:
            record.update({"ok": False, "error": str(exc)})
        manifest["sources"].append(record)

    # 2. Wikipedia REST & Parse APIs
    wikidata_qid: str | None = None
    for filename, url in PUBLIC_APIS.items():
        record = {"file": filename, "url": url, "source_type": "public_api"}
        try:
            status, body, elapsed = _fetch_url(url, DEFAULT_HEADERS)
            size = _save_text(output_dir / filename, body)
            record.update({"status": status, "bytes": size, "elapsed_ms": elapsed, "ok": True})
            if filename == "wikipedia_summary.json":
                wikidata_qid = json.loads(body).get("wikibase_item")
        except Exception as exc:
            record.update({"ok": False, "error": str(exc)})
        manifest["sources"].append(record)

    # 3. Wikidata Entity API (discovered dynamically from Wikipedia summary)
    if wikidata_qid:
        wd_url = f"https://www.wikidata.org/wiki/Special:EntityData/{wikidata_qid}.json"
        record = {"file": "wikidata_entity.json", "url": wd_url, "source_type": "public_api"}
        try:
            status, body, elapsed = _fetch_url(wd_url, DEFAULT_HEADERS)
            size = _save_text(output_dir / "wikidata_entity.json", body)
            record.update({"status": status, "bytes": size, "elapsed_ms": elapsed, "ok": True})
        except Exception as exc:
            record.update({"ok": False, "error": str(exc)})
        manifest["sources"].append(record)

    # 4. SEC EDGAR Submissions API for FRSH (Freshworks Inc.)
    sec_tickers_url = "https://www.sec.gov/files/company_tickers.json"
    try:
        status, tickers_raw, elapsed = _fetch_url(sec_tickers_url, SEC_HEADERS)
        tickers = json.loads(tickers_raw)
        frsh_entry = next(
            (v for v in tickers.values() if str(v.get("ticker", "")).upper() == "FRSH"),
            None,
        )
        if frsh_entry:
            cik_padded = str(frsh_entry["cik_str"]).zfill(10)
            sub_url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
            s_status, sub_raw, s_elapsed = _fetch_url(sub_url, SEC_HEADERS)
            sub_size = _save_text(output_dir / "sec_edgar_frsh.json", sub_raw)
            manifest["sources"].append(
                {
                    "file": "sec_edgar_frsh.json",
                    "url": sub_url,
                    "source_type": "sec_edgar_api",
                    "status": s_status,
                    "bytes": sub_size,
                    "elapsed_ms": s_elapsed,
                    "ok": True,
                }
            )
    except Exception as exc:
        manifest["sources"].append(
            {
                "file": "sec_edgar_frsh.json",
                "url": sec_tickers_url,
                "source_type": "sec_edgar_api",
                "ok": False,
                "error": str(exc),
            }
        )

    _save_text(output_dir / "fetch_manifest.json", json.dumps(manifest, indent=2))
    return manifest


if __name__ == "__main__":
    result = fetch_all()
    ok_count = sum(1 for s in result["sources"] if s.get("ok"))
    print(f"Fetched {ok_count}/{len(result['sources'])} sources into {RAW_DIR}")
    for s in result["sources"]:
        status_txt = f"OK ({s.get('status')}, {s.get('bytes')} B)" if s.get("ok") else f"FAIL ({s.get('error')})"
        print(f"  - {s['file']}: {status_txt}")
