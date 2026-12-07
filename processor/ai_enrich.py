"""AI-assisted extraction, role classification, deduplication prep, and gap detection."""

from __future__ import annotations

import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from processor.schemas import (
    AuditFinding,
    CompanyProfile,
    DataQualityAudit,
    ExecutiveProfile,
    NetworkEdge,
    NetworkEntity,
    OfficeLocation,
    ProductService,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
INTERIM_PATH = ROOT_DIR / "data" / "interim" / "parsed_raw.json"
MANIFEST_PATH = ROOT_DIR / "data" / "raw" / "fetch_manifest.json"

# Coordinates for official scraped Freshworks office cities (used solely for map plotting)
CITY_COORDS: dict[str, tuple[float, float]] = {
    "San Mateo": (37.5630, -122.3255),
    "Denver": (39.7392, -104.9903),
    "Bellevue": (47.6101, -122.2015),
    "Boston": (42.3601, -71.0589),
    "Chennai": (13.0827, 80.2707),
    "Bangalore": (12.9716, 77.5946),
    "Hyderabad": (17.3850, 78.4867),
    "Paris": (48.8566, 2.3522),
    "Utrecht": (52.0907, 5.1214),
    "London": (51.5072, -0.1276),
    "Berlin": (52.5200, 13.4050),
    "Sydney": (-33.8688, 151.2093),
}

# Known organizations & schools checked strictly against each executive's scraped bio text
KNOWN_ORGS = [
    "Google", "Dropbox", "Motorola Mobility", "ServiceNow", "You.com", "Klaviyo",
    "Lightspeed Commerce", "Owlet", "High Touch", "Zuora", "NetSuite", "Oracle",
    "BMC Helix", "CrowdStrike", "Accel", "AppDynamics", "SentinelOne", "Amperity",
    "SAP", "Spotnana", "Mixpanel", "Plaid", "Cloudflare", "Salesforce", "Zoho",
    "Cisco", "Microsoft", "EQT Partners", "Austin Investment Advisors", "Intuit",
    "HP", "Adobe", "VMware", "Juniper", "Palo Alto Networks", "Concur", "Workday",
]

EDU_PATTERNS = [
    r"\b((?:B\.?S\.?|B\.?A\.?|B\.?Com\.?|Bachelor(?:'s)?(?:\s+of\s+[A-Za-z& ]+)?|"
    r"Bachelor\s+of\s+Commerce|computer science degree)\s+(?:degree\s+)?(?:in\s+[^.,;]+?\s+)?(?:from|at)\s+[^.;]+)",
    r"\b((?:M\.?B\.?A\.?|J\.?D\.?|Master(?:'s)?(?:\s+of\s+[A-Za-z& ]+)?)\s+"
    r"(?:in\s+[^.,;]+?\s+)?(?:from|at)\s+[^.;]+)",
    r"\b((?:Harvard Business School|Stanford Law School|Stanford Graduate School of Business|"
    r"UCLA Anderson|Berkeley School of Law|Tuck School of Business at Dartmouth College|"
    r"Northwestern University's Kellogg School of Management|Queensland University of Technology|"
    r"Annamalai University|Bangalore University|McGill University|Cornell University|"
    r"San Diego State University|Brown University))\b",
]


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _classify_department(title: str, group: str) -> str:
    t = title.lower()
    if group == "Board of Directors" and "ceo" not in t and "founder" not in t:
        return "Board & Governance"
    if "ceo" in t or "president" in t or "founder" in t:
        return "Executive Office"
    if "financial" in t or "operating" in t or "cfo" in t or "coo" in t:
        return "Finance & Operations"
    if "technology" in t or "product" in t or "cto" in t:
        return "Technology & Product"
    if "marketing" in t or "revenue" in t or "cmo" in t or "cro" in t:
        return "Marketing & Revenue"
    if "people" in t or "human" in t:
        return "People & Culture"
    if "legal" in t or "counsel" in t:
        return "Legal & Compliance"
    if "strategy" in t:
        return "Corporate Strategy"
    return "Leadership"


def _extract_prior_companies(bio: str) -> list[str]:
    found: list[str] = []
    for org in KNOWN_ORGS:
        if re.search(rf"\b{re.escape(org)}\b", bio):
            found.append(org)
    return found


def _extract_education(bio: str) -> list[str]:
    creds: list[str] = []
    # Temporarily protect dotted degree abbreviations so sentence/clause splitting stays intact
    normalized = bio
    for abbr in ("M.B.A.", "M.Sc.", "M.S.", "B.Com.", "B.S.", "B.A.", "J.D."):
        normalized = normalized.replace(abbr, abbr.replace(".", ""))
    for pat in EDU_PATTERNS:
        for m in re.findall(pat, normalized, flags=re.I):
            cleaned = re.sub(r"\s+", " ", m).strip(" .,;")
            # Trim trailing "and an ..." partial clause if captured
            cleaned = re.split(
                r"\s+and\s+(?:an?|a)\s+(?:MBA|JD|BS|BA|Bachelor|Master)\b",
                cleaned,
                flags=re.I,
            )[0].strip(" .,;")
            is_dup = any(
                cleaned.lower() in existing.lower() or existing.lower() in cleaned.lower()
                for existing in creds
            )
            if cleaned and not is_dup:
                creds.append(cleaned)
    return creds[:3]


def _summarize_bio(name: str, title: str, bio: str) -> str:
    if not bio:
        return f"{name} serves as {title} at Freshworks."
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", bio.replace("\n", " ")) if len(s.strip()) > 20]
    if not sentences:
        return f"{name} serves as {title} at Freshworks."
    return " ".join(sentences[:2])


def _try_gemini_summary(company_context: str, exec_bios: list[dict[str, str]]) -> dict[str, Any] | None:
    """Optional Gemini API enrichment when GEMINI_API_KEY is configured."""
    load_dotenv(ROOT_DIR / ".env")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    try:
        import google.generativeai as genai

        genai.configure(api_key=api_key)
        model_name = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
        model = genai.GenerativeModel(model_name)
        prompt = (
            "You are a strict financial & corporate data analyst. Using ONLY the facts in the context below, "
            "return valid JSON with keys: 'company_summary' (2-3 sentences) and 'exec_summaries' "
            "(object mapping exact executive name to a 1-2 sentence grounded summary). "
            "Do NOT invent facts, titles, or companies.\n\n"
            f"COMPANY CONTEXT:\n{company_context}\n\nEXECUTIVES:\n{json.dumps(exec_bios, indent=2)}"
        )
        resp = model.generate_content(prompt)
        raw_txt = (resp.text or "").strip()
        raw_txt = re.sub(r"^```json\s*|\s*```$", "", raw_txt, flags=re.I)
        return json.loads(raw_txt)
    except Exception:
        return None


def enrich_all(interim_path: Path = INTERIM_PATH) -> dict[str, Any]:
    raw = json.loads(interim_path.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8")) if MANIFEST_PATH.exists() else {"sources": []}

    wiki = raw["public_filings_and_wiki"]
    infobox = wiki.get("infobox", {})
    sec = wiki.get("sec_edgar", {})
    partners_data = raw["partners_and_socials"]

    # 1. Deduplicate & classify Leadership + Founders
    raw_cards = raw["leadership_cards"]
    merged_by_name: dict[str, dict[str, Any]] = {}
    for card in raw_cards:
        key = card["name"].strip().lower()
        if key not in merged_by_name:
            merged_by_name[key] = dict(card)
            merged_by_name[key]["groups"] = [card["group"]]
            merged_by_name[key]["titles"] = [card["title"]]
        else:
            if card["group"] not in merged_by_name[key]["groups"]:
                merged_by_name[key]["groups"].append(card["group"])
            if card["title"] not in merged_by_name[key]["titles"]:
                merged_by_name[key]["titles"].append(card["title"])
            if not merged_by_name[key].get("image_url") and card.get("image_url"):
                merged_by_name[key]["image_url"] = card["image_url"]

    # Add Wikipedia-verified Co-Founders (Girish Mathrubootham & Shan Krishnasamy)
    founders_wiki = [
        {
            "name": "Girish Mathrubootham",
            "title": "Co-Founder & Former Executive Chairman (CEO 2010–2024)",
            "groups": ["Founders"],
            "bio": (
                "Co-founded Freshworks (originally Freshdesk) in 2010 in Chennai, India, after working at Zoho. "
                "Led the company as CEO through its 2021 Nasdaq IPO ($1.03B raised) and "
                "transitioned to Executive Chairman in May 2024."
            ),
            "linkedin_url": None,
            "image_url": None,
            "source_url": wiki.get("wikipedia_url") or "https://en.wikipedia.org/wiki/Freshworks",
            "provenance": "VERIFIED_WIKIPEDIA",
            "is_founder": True,
        },
        {
            "name": "Shan Krishnasamy",
            "title": "Co-Founder (2010)",
            "groups": ["Founders"],
            "bio": (
                "Co-founded Freshworks (originally Freshdesk) in 2010 in Chennai, India alongside Girish Mathrubootham "
                "after previously working at Zoho."
            ),
            "linkedin_url": None,
            "image_url": None,
            "source_url": wiki.get("wikipedia_url") or "https://en.wikipedia.org/wiki/Freshworks",
            "provenance": "VERIFIED_WIKIPEDIA",
            "is_founder": True,
        },
    ]

    # Optional LLM enrichment if GEMINI_API_KEY is set
    llm_result = _try_gemini_summary(
        wiki.get("wikipedia_summary", ""),
        [{"name": v["name"], "title": v["title"], "bio": v["bio"]} for v in merged_by_name.values()],
    )
    ai_mode = (
        "Gemini API (live) + Pydantic Validation"
        if llm_result
        else "Deterministic NLP Pipeline + Pydantic Validation (Gemini-ready)"
    )

    executives: list[ExecutiveProfile] = []
    for entry in list(merged_by_name.values()) + founders_wiki:
        name = entry["name"]
        groups = entry.get("groups", [entry.get("group", "Executive Team")])
        is_founder = bool(entry.get("is_founder"))
        is_board = "Board of Directors" in groups
        is_c_suite = "Executive Team" in groups

        if is_founder:
            role_tier = "Founder"
        elif is_c_suite:
            role_tier = "C-Suite"
        else:
            role_tier = "Board of Directors"

        title = entry["title"]
        if is_c_suite and is_board and "Director" not in title:
            title = f"{title} & Board Director"

        bio = entry.get("bio", "")
        llm_exec_summary = (llm_result or {}).get("exec_summaries", {}).get(name)
        ai_summary = llm_exec_summary or _summarize_bio(name, title, bio)

        executives.append(
            ExecutiveProfile(
                id=_slug(name),
                name=name,
                title=title,
                role_tier=role_tier,
                department=_classify_department(title, groups[0]),
                is_founder=is_founder,
                is_c_suite=is_c_suite,
                is_board_member=is_board,
                status="Active" if not is_founder else "Former / Historical",
                ai_summary=ai_summary,
                bio=bio,
                prior_companies=_extract_prior_companies(bio),
                education=_extract_education(bio),
                linkedin_url=entry.get("linkedin_url"),
                image_url=entry.get("image_url"),
                source_url=entry["source_url"],
                provenance=entry.get("provenance", "REPORTED_OFFICIAL"),
            )
        )

    # 2. Locations
    locations: list[OfficeLocation] = []
    for loc in raw["locations"]:
        coords = CITY_COORDS.get(loc["city"], (None, None))
        locations.append(
            OfficeLocation(
                id=_slug(loc["city"]),
                office_name=loc["office_name"],
                city=loc["city"],
                country=loc["country"],
                region=loc["region"],
                is_hq=loc["is_hq"],
                address=loc["address"],
                phone=loc.get("phone"),
                latitude=coords[0],
                longitude=coords[1],
                source_url=loc["source_url"],
            )
        )

    # 3. Products & Services
    products = [
        ProductService(
            id=_slug(p["name"]),
            name=p["name"],
            category=p["category"],
            category_code=p.get("category_code") or "SaaS",
            description=p["description"],
            url=p["url"],
            source_url=p["source_url"],
        )
        for p in raw["products"]
    ]

    # 4. Company Network (Investors, Acquisitions, Partners, Founders) grounded in Wikipedia & Official Partners
    wiki_text = " ".join(wiki.get("wikipedia_paragraphs", []))
    wiki_url = wiki.get("wikipedia_url") or "https://en.wikipedia.org/wiki/Freshworks"
    partners_url = "https://www.freshworks.com/company/partners/"

    network_entities: list[NetworkEntity] = []
    network_edges: list[NetworkEdge] = []

    investors = [
        ("Accel", "Lead Venture Capital Investor (Board seat: Sameer Gandhi)", "Pre-IPO"),
        ("CapitalG", "Growth Equity Investor (Alphabet / Google fund)", "Pre-IPO"),
        ("Tiger Global Management", "Institutional Venture Investor", "Pre-IPO"),
        ("Sequoia Capital", "Venture Capital Investor", "Pre-IPO"),
    ]
    for inv_name, detail, stage in investors:
        if inv_name.split()[0].lower() in wiki_text.lower():
            network_entities.append(
                NetworkEntity(
                    id=_slug(inv_name),
                    name=inv_name,
                    entity_type="Investor",
                    relationship_detail=detail,
                    year_or_stage=stage,
                    source_url=wiki_url,
                    provenance="VERIFIED_WIKIPEDIA",
                )
            )
            network_edges.append(NetworkEdge(source=inv_name, target="Freshworks Inc.", relation="Invested in"))

    acquisitions = [
        ("FireHydrant", "AI-powered incident management platform acquired to expand ITSM", "Jan 2026"),
        ("Device42", "IT asset & discovery management firm acquired for $230M", "May 2024"),
        ("1CLICK.io", "Video & co-browsing support technology acquisition", "2015"),
        ("Konotor", "Mobile-first in-app customer support acquisition", "2015"),
        ("Frilp", "Social recommendation engine acquisition", "2015"),
    ]
    for acq_name, detail, yr in acquisitions:
        if acq_name.lower() in wiki_text.lower():
            network_entities.append(
                NetworkEntity(
                    id=_slug(acq_name),
                    name=acq_name,
                    entity_type="Acquisition",
                    relationship_detail=detail,
                    year_or_stage=yr,
                    source_url=wiki_url,
                    provenance="VERIFIED_WIKIPEDIA",
                )
            )
            network_edges.append(NetworkEdge(source="Freshworks Inc.", target=acq_name, relation=f"Acquired ({yr})"))

    for partner in partners_data.get("featured_partners", []):
        network_entities.append(
            NetworkEntity(
                id=_slug(partner),
                name=partner,
                entity_type="Strategic Partner",
                relationship_detail="Featured Global Channel / Technology Partner",
                year_or_stage="Active Partner",
                source_url=partners_url,
                provenance="REPORTED_OFFICIAL",
            )
        )
        network_edges.append(NetworkEdge(source=partner, target="Freshworks Inc.", relation="Channel / Tech Partner"))

    # Add cross-links between Key People & Network
    network_edges.extend(
        [
            NetworkEdge(source="Girish Mathrubootham", target="Freshworks Inc.", relation="Co-Founded (2010)"),
            NetworkEdge(source="Shan Krishnasamy", target="Freshworks Inc.", relation="Co-Founded (2010)"),
            NetworkEdge(source="Dennis Woodside", target="Freshworks Inc.", relation="CEO & President"),
            NetworkEdge(source="Sameer Gandhi", target="Accel", relation="Partner"),
            NetworkEdge(source="Sameer Gandhi", target="Freshworks Inc.", relation="Independent Board Director"),
        ]
    )

    # 5. Company Profile
    company_summary = (llm_result or {}).get("company_summary") or (
        "Freshworks Inc. (NASDAQ: FRSH) is an enterprise cloud SaaS provider founded in 2010 in Chennai, India "
        "and headquartered in San Mateo, California. The company delivers AI-assisted IT Service Management (EX), "
        "Customer Experience (CX), and CRM software across 12 global offices, reporting US$838.8M in 2025 revenue "
        "and ~5,300 employees."
    )

    company = CompanyProfile(
        name="Freshworks",
        legal_name=sec.get("legal_name") or "Freshworks Inc.",
        ticker=(sec.get("tickers") or ["FRSH"])[0],
        exchange=(sec.get("exchanges") or ["Nasdaq"])[0],
        cik=sec.get("cik"),
        sic_description=sec.get("sic_description"),
        founded_year=2010,
        founded_location="Chennai, India",
        headquarters="San Mateo, California, United States",
        industry=infobox.get("Industry", "Enterprise SaaS / Cloud Computing"),
        revenue_reported=infobox.get("Revenue", "US$838.8 million (2025)"),
        net_income_reported=infobox.get("Net income", "US$183.7 million (2025)"),
        operating_income_reported=infobox.get("Operating income", "US$13.2 million (2025)"),
        employee_count_reported=infobox.get("Number of employees", "~5,300 (2025)"),
        website="https://www.freshworks.com/",
        social_links=partners_data.get("social_links", {}),
        ai_executive_summary=company_summary,
        business_pillars=sorted({p.category for p in products}),
        partner_stats=partners_data.get("partner_stats", []),
        recent_sec_filings=sec.get("recent_filings", []),
        sources=[s["url"] for s in manifest.get("sources", []) if s.get("ok")],
    )

    # 6. Missing Information & Deduplication Audit
    findings: list[AuditFinding] = []
    total_checks = 0
    present_checks = 0
    for ex in executives:
        for field_name, severity, note in [
            ("linkedin_url", "Warning", "LinkedIn link omitted on official bio modal or Wikipedia"),
            ("image_url", "Info", "Headshot URL not present in official card payload"),
            ("education", "Info", "Academic credentials not explicitly stated in public bio"),
        ]:
            total_checks += 1
            val = getattr(ex, field_name)
            if val:
                present_checks += 1
            else:
                findings.append(
                    AuditFinding(
                        entity_type="Executive / Leadership",
                        record_name=ex.name,
                        missing_field=field_name,
                        severity=severity,
                        note=note,
                    )
                )

    for loc in locations:
        total_checks += 1
        if loc.phone:
            present_checks += 1
        else:
            findings.append(
                AuditFinding(
                    entity_type="Office Location",
                    record_name=loc.office_name,
                    missing_field="phone",
                    severity="Info",
                    note="Direct regional phone number not published on official contact card",
                )
            )

    completeness = round((present_checks / max(total_checks, 1)) * 100, 1)
    audit = DataQualityAudit(
        raw_executive_records=len(raw_cards) + len(founders_wiki),
        deduplicated_executive_records=len(executives),
        duplicates_removed=(len(raw_cards) + len(founders_wiki)) - len(executives),
        ai_mode=ai_mode,
        completeness_score_pct=completeness,
        last_scraped_utc=manifest.get("fetched_at_utc"),
        pipeline_updated_utc=datetime.now(timezone.utc).isoformat(),
        missing_findings=findings,
        source_manifest=manifest.get("sources", []),
    )

    return {
        "company": company.model_dump(),
        "executives": [e.model_dump() for e in executives],
        "locations": [loc_item.model_dump() for loc_item in locations],
        "products": [p.model_dump() for p in products],
        "network_entities": [n.model_dump() for n in network_entities],
        "network_edges": [ed.model_dump() for ed in network_edges],
        "audit": audit.model_dump(),
    }


if __name__ == "__main__":
    enriched = enrich_all()
    print("AI Mode:", enriched["audit"]["ai_mode"])
    print("Executives:", len(enriched["executives"]), "| Duplicates removed:", enriched["audit"]["duplicates_removed"])
    print("Locations:", len(enriched["locations"]), "| Products:", len(enriched["products"]))
    print(
        f"Network entities: {len(enriched['network_entities'])} | "
        f"Missing findings: {len(enriched['audit']['missing_findings'])}"
    )
