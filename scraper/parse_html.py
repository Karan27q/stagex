"""Parse scraped Freshworks HTML pages and public API JSON files into data/interim/parsed_raw.json."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from bs4 import BeautifulSoup

ROOT_DIR = Path(__file__).resolve().parent.parent
RAW_DIR = ROOT_DIR / "data" / "raw"
INTERIM_DIR = ROOT_DIR / "data" / "interim"


def _load_next_data(html_path: Path) -> dict[str, Any]:
    soup = BeautifulSoup(html_path.read_text(encoding="utf-8"), "html.parser")
    script = soup.find("script", id="__NEXT_DATA__")
    if not script or not script.string:
        return {}
    return json.loads(script.string)


def _walk_typename(obj: Any, typename: str):
    if isinstance(obj, dict):
        if obj.get("__typename") == typename:
            yield obj
        for val in obj.values():
            yield from _walk_typename(val, typename)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk_typename(item, typename)


def _extract_rich_text(node: Any) -> tuple[str, list[str]]:
    """Flatten Contentful rich-text JSON into clean prose and collected hyperlinks."""
    parts: list[str] = []
    links: list[str] = []

    def _visit(n: Any) -> None:
        if isinstance(n, dict):
            ntype = n.get("nodeType", "")
            if ntype == "text":
                val = n.get("value", "")
                if val:
                    parts.append(val)
            elif ntype == "hyperlink":
                uri = (n.get("data") or {}).get("uri")
                if uri:
                    links.append(uri.strip())
            for child in n.get("content", []):
                _visit(child)
            if ntype in ("paragraph", "heading-1", "heading-2", "heading-3", "list-item"):
                parts.append("\n")
        elif isinstance(n, list):
            for item in n:
                _visit(item)

    if isinstance(node, dict) and "json" in node:
        _visit(node["json"])
    else:
        _visit(node)

    text = re.sub(r"[ \t]+", " ", "".join(parts).replace("\xa0", " "))
    text = re.sub(r"\n{2,}", "\n", text).strip()
    text = re.sub(r"\n?\s*LinkedIn bio\s*$", "", text, flags=re.I).strip()
    return text, list(dict.fromkeys(links))


def _extract_image_url(media_ref: dict[str, Any] | None) -> str | None:
    if not isinstance(media_ref, dict):
        return None
    bynder = media_ref.get("bynderImage") or []
    if bynder and isinstance(bynder, list) and isinstance(bynder[0], dict):
        return bynder[0].get("src") or bynder[0].get("original")
    return None


def parse_leadership(raw_dir: Path) -> list[dict[str, Any]]:
    data = _load_next_data(raw_dir / "freshworks_leadership.html")
    cards = {c["sys"]["id"]: c for c in _walk_typename(data, "ComponentBasicCard")}
    modals = {m["sys"]["id"]: m for m in _walk_typename(data, "ComponentStaticModalPopup")}

    modal_by_name: dict[str, dict[str, Any]] = {}
    for m in modals.values():
        heading = (m.get("heading") or "").strip()
        if heading:
            # Prefer executive modal over -bod modal if both exist
            key = heading.lower()
            if key not in modal_by_name or "-bod" not in (m.get("internalName") or ""):
                modal_by_name[key] = m

    records: list[dict[str, Any]] = []
    for c in cards.values():
        name = (c.get("heading") or "").strip()
        title = (c.get("body") or "").strip()
        internal = (c.get("internalName") or "").lower()
        if not name or not title:
            continue

        group = "Board of Directors" if "directors-card" in internal else "Executive Team"
        modal = modal_by_name.get(name.lower(), {})
        bio_text, links = _extract_rich_text(modal.get("body"))
        linkedin_url = next((u for u in links if "linkedin.com" in u.lower()), None)
        image_url = _extract_image_url(c.get("mediaReference")) or _extract_image_url(modal.get("image"))

        records.append(
            {
                "name": name,
                "title": title,
                "group": group,
                "bio": bio_text,
                "linkedin_url": linkedin_url,
                "external_links": links,
                "image_url": image_url,
                "source_url": "https://www.freshworks.com/company/leadership/",
                "source_type": "official_website",
            }
        )
    return records


def parse_locations(raw_dir: Path) -> list[dict[str, Any]]:
    data = _load_next_data(raw_dir / "freshworks_contact.html")
    tc = next(_walk_typename(data, "TemplateContactUs2026"), None)
    if not tc:
        return []

    offices = tc.get("offices", {}).get("featureCardsCollection", {}).get("items", [])
    records: list[dict[str, Any]] = []
    for o in offices:
        heading = (o.get("heading") or "").strip()
        sub = (o.get("subheading") or "").strip()
        lines = [ln.strip() for ln in re.split(r"<br\s*/?>|\n", sub) if ln.strip()]
        phone = next((ln for ln in lines if ln.startswith("+")), None)
        addr_lines = [ln for ln in lines if ln != phone]
        is_hq = heading.upper().startswith("HQ:")
        clean_heading = heading.replace("HQ:", "").strip()

        city = clean_heading.split(",")[0].strip()
        region_hint = clean_heading.split(",")[1].strip() if "," in clean_heading else ""

        if region_hint in {"CA", "CO", "WA", "MA"}:
            country = "United States"
            region = "Americas"
        elif region_hint == "India":
            country = "India"
            region = "APAC"
        elif region_hint == "Australia":
            country = "Australia"
            region = "APAC"
        else:
            country = region_hint or "Unknown"
            region = "EMEA"

        records.append(
            {
                "office_name": heading,
                "city": city,
                "country": country,
                "region": region,
                "is_hq": is_hq,
                "address": ", ".join(addr_lines),
                "phone": phone,
                "source_url": "https://www.freshworks.com/contact-us/",
            }
        )
    return records


def parse_products(raw_dir: Path) -> list[dict[str, Any]]:
    data = _load_next_data(raw_dir / "freshworks_products.html")
    gw = next(_walk_typename(data, "Templategatewaypage"), None)
    if not gw:
        return []

    products: list[dict[str, Any]] = []
    for item in gw.get("items", []):
        fields = item.get("fields", {})
        name = (fields.get("title") or fields.get("name") or "").strip()
        if not name:
            continue
        desc = (fields.get("shortDescription") or "").strip()
        cat = (fields.get("gatewayCategoryName") or "Enterprise Software").strip()
        abbr = (fields.get("gatewayCategoryExperienceAbbreviation") or "").strip()
        caps = []
        for cap in fields.get("capabilities") or []:
            cf = cap.get("fields", {}) if isinstance(cap, dict) else {}
            ctitle = cf.get("title") or cf.get("name")
            if ctitle:
                caps.append(ctitle.strip())
        raw_url = fields.get("cardLink") or fields.get("freeTrialUrl") or "/products/"
        full_url = raw_url if raw_url.startswith("http") else f"https://www.freshworks.com{raw_url}"
        products.append(
            {
                "name": name,
                "category": cat,
                "category_code": abbr,
                "description": desc,
                "capabilities": caps,
                "url": full_url,
                "source_url": "https://www.freshworks.com/products/",
            }
        )
    return products


def parse_partners_and_socials(raw_dir: Path) -> dict[str, Any]:
    about_soup = BeautifulSoup((raw_dir / "freshworks_about.html").read_text(encoding="utf-8"), "html.parser")
    socials: dict[str, str] = {}
    for a in about_soup.find_all("a", href=True):
        href = a["href"].strip()
        low = href.lower()
        if "linkedin.com/company/" in low:
            socials["linkedin"] = href
        elif "twitter.com/" in low or "x.com/" in low:
            socials["twitter"] = href
        elif "facebook.com/" in low:
            socials["facebook"] = href
        elif "youtube.com/" in low:
            socials["youtube"] = href

    part_data = _load_next_data(raw_dir / "freshworks_partners.html")
    stats = [
        {"label": s.get("name"), "value": s.get("value")}
        for s in _walk_typename(part_data, "EntityStat")
        if s.get("name") and s.get("value")
    ]
    seen_stats: dict[str, dict[str, Any]] = {}
    for st in stats:
        seen_stats[st["label"]] = st

    trust_bar = next(_walk_typename(part_data, "ComponentTrustBar"), None)
    featured_partners: list[str] = []
    if trust_bar:
        for comp in trust_bar.get("companyCollection", {}).get("items", []):
            raw_name = (comp.get("name") or "").strip()
            clean = re.sub(r"-trustbar-logo-color\d*$", "", raw_name, flags=re.I)
            clean = re.sub(r"([a-z])([A-Z])", r"\1 \2", clean).strip()
            if clean and clean not in featured_partners:
                featured_partners.append(clean)

    return {
        "social_links": socials,
        "partner_stats": list(seen_stats.values()),
        "featured_partners": featured_partners,
    }


def parse_wikipedia_and_sec(raw_dir: Path) -> dict[str, Any]:
    wp_summary = json.loads((raw_dir / "wikipedia_summary.json").read_text(encoding="utf-8"))
    wp_parse = json.loads((raw_dir / "wikipedia_parse.json").read_text(encoding="utf-8"))
    sec = json.loads((raw_dir / "sec_edgar_frsh.json").read_text(encoding="utf-8"))

    wsoup = BeautifulSoup(wp_parse["parse"]["text"]["*"], "html.parser")
    infobox: dict[str, str] = {}
    table = wsoup.select_one("table.infobox")
    if table:
        for tr in table.select("tr"):
            th = tr.find("th")
            td = tr.find("td")
            if th and td:
                k = th.get_text(" ", strip=True).replace("\xa0", " ")
                v = re.sub(r"\[\d+\]", "", td.get_text(" ", strip=True).replace("\xa0", " ")).strip()
                infobox[k] = v

    paragraphs = []
    for p in wsoup.select("p"):
        t = re.sub(r"\[\d+\]", "", p.get_text(" ", strip=True).replace("\xa0", " ")).strip()
        if len(t) > 40:
            paragraphs.append(t)

    recent = sec.get("filings", {}).get("recent", {})
    forms = recent.get("form", [])
    dates = recent.get("filingDate", [])
    sec_filings = [
        {"form": f, "filing_date": d}
        for f, d in zip(forms, dates)
        if f in {"10-K", "10-Q", "8-K", "DEF 14A"}
    ][:8]

    return {
        "wikipedia_summary": wp_summary.get("extract", ""),
        "wikipedia_url": wp_summary.get("content_urls", {}).get("desktop", {}).get("page"),
        "wikidata_id": wp_summary.get("wikibase_item"),
        "infobox": infobox,
        "wikipedia_paragraphs": paragraphs,
        "sec_edgar": {
            "cik": str(sec.get("cik", "")).zfill(10),
            "legal_name": sec.get("name"),
            "tickers": sec.get("tickers", []),
            "exchanges": sec.get("exchanges", []),
            "sic": sec.get("sic"),
            "sic_description": sec.get("sicDescription"),
            "state_of_incorporation": sec.get("stateOfIncorporation"),
            "fiscal_year_end": sec.get("fiscalYearEnd"),
            "recent_filings": sec_filings,
            "source_url": f"https://data.sec.gov/submissions/CIK{str(sec.get('cik', '')).zfill(10)}.json",
        },
    }


def parse_all(raw_dir: Path = RAW_DIR, out_dir: Path = INTERIM_DIR) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    payload = {
        "leadership_cards": parse_leadership(raw_dir),
        "locations": parse_locations(raw_dir),
        "products": parse_products(raw_dir),
        "partners_and_socials": parse_partners_and_socials(raw_dir),
        "public_filings_and_wiki": parse_wikipedia_and_sec(raw_dir),
    }
    out_path = out_dir / "parsed_raw.json"
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


if __name__ == "__main__":
    result = parse_all()
    print(f"Parsed leadership_cards={len(result['leadership_cards'])}, "
          f"locations={len(result['locations'])}, "
          f"products={len(result['products'])}, "
          f"partners={len(result['partners_and_socials']['featured_partners'])}")
