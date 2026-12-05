"""Persist enriched intelligence records into SQLite (SQLAlchemy) and export CSV/JSON datasets."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pandas as pd
from sqlalchemy import Boolean, Column, Float, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

from processor.ai_enrich import enrich_all

ROOT_DIR = Path(__file__).resolve().parent.parent
DB_PATH = ROOT_DIR / "database" / "company_intel.db"
DATA_DIR = ROOT_DIR / "data"
WEB_DATA_DIR = ROOT_DIR / "web" / "data"

Base = declarative_base()


class CompanyRow(Base):
    __tablename__ = "companies"
    id = Column(Integer, primary_key=True)
    name = Column(String, nullable=False)
    legal_name = Column(String, nullable=False)
    ticker = Column(String)
    exchange = Column(String)
    cik = Column(String)
    sic_description = Column(String)
    founded_year = Column(Integer)
    founded_location = Column(String)
    headquarters = Column(String)
    industry = Column(String)
    revenue_reported = Column(String)
    net_income_reported = Column(String)
    operating_income_reported = Column(String)
    employee_count_reported = Column(String)
    website = Column(String)
    ai_executive_summary = Column(Text)
    metadata_json = Column(Text)


class ExecutiveRow(Base):
    __tablename__ = "executives"
    id = Column(String, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    name = Column(String, nullable=False)
    title = Column(String, nullable=False)
    role_tier = Column(String, nullable=False)
    department = Column(String, nullable=False)
    is_founder = Column(Boolean, default=False)
    is_c_suite = Column(Boolean, default=False)
    is_board_member = Column(Boolean, default=False)
    status = Column(String, nullable=False)
    ai_summary = Column(Text)
    bio = Column(Text)
    prior_companies_json = Column(Text)
    education_json = Column(Text)
    linkedin_url = Column(String)
    image_url = Column(String)
    source_url = Column(String)
    provenance = Column(String)


class LocationRow(Base):
    __tablename__ = "locations"
    id = Column(String, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    office_name = Column(String, nullable=False)
    city = Column(String, nullable=False)
    country = Column(String, nullable=False)
    region = Column(String, nullable=False)
    is_hq = Column(Boolean, default=False)
    address = Column(Text)
    phone = Column(String)
    latitude = Column(Float)
    longitude = Column(Float)
    source_url = Column(String)


class ProductRow(Base):
    __tablename__ = "products_services"
    id = Column(String, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    category_code = Column(String)
    description = Column(Text)
    url = Column(String)
    source_url = Column(String)


class NetworkEntityRow(Base):
    __tablename__ = "network_entities"
    id = Column(String, primary_key=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    name = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    relationship_detail = Column(Text)
    year_or_stage = Column(String)
    source_url = Column(String)
    provenance = Column(String)


class NetworkEdgeRow(Base):
    __tablename__ = "network_edges"
    id = Column(Integer, primary_key=True, autoincrement=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False)
    source = Column(String, nullable=False)
    target = Column(String, nullable=False)
    relation = Column(String, nullable=False)


def build_and_export(payload: dict[str, Any] | None = None) -> dict[str, Any]:
    if payload is None:
        payload = enrich_all()

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    if DB_PATH.exists():
        DB_PATH.unlink()

    engine = create_engine(f"sqlite:///{DB_PATH}", future=True)
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, future=True)

    comp = payload["company"]
    with Session() as session:
        c_row = CompanyRow(
            id=1,
            name=comp["name"],
            legal_name=comp["legal_name"],
            ticker=comp.get("ticker"),
            exchange=comp.get("exchange"),
            cik=comp.get("cik"),
            sic_description=comp.get("sic_description"),
            founded_year=comp.get("founded_year"),
            founded_location=comp.get("founded_location"),
            headquarters=comp["headquarters"],
            industry=comp["industry"],
            revenue_reported=comp.get("revenue_reported"),
            net_income_reported=comp.get("net_income_reported"),
            operating_income_reported=comp.get("operating_income_reported"),
            employee_count_reported=comp.get("employee_count_reported"),
            website=comp["website"],
            ai_executive_summary=comp["ai_executive_summary"],
            metadata_json=json.dumps(
                {
                    "social_links": comp.get("social_links", {}),
                    "business_pillars": comp.get("business_pillars", []),
                    "partner_stats": comp.get("partner_stats", []),
                    "recent_sec_filings": comp.get("recent_sec_filings", []),
                    "sources": comp.get("sources", []),
                }
            ),
        )
        session.add(c_row)

        for ex in payload["executives"]:
            session.add(
                ExecutiveRow(
                    id=ex["id"],
                    company_id=1,
                    name=ex["name"],
                    title=ex["title"],
                    role_tier=ex["role_tier"],
                    department=ex["department"],
                    is_founder=ex["is_founder"],
                    is_c_suite=ex["is_c_suite"],
                    is_board_member=ex["is_board_member"],
                    status=ex["status"],
                    ai_summary=ex["ai_summary"],
                    bio=ex["bio"],
                    prior_companies_json=json.dumps(ex["prior_companies"]),
                    education_json=json.dumps(ex["education"]),
                    linkedin_url=ex.get("linkedin_url"),
                    image_url=ex.get("image_url"),
                    source_url=ex["source_url"],
                    provenance=ex["provenance"],
                )
            )

        for loc in payload["locations"]:
            session.add(
                LocationRow(
                    id=loc["id"],
                    company_id=1,
                    office_name=loc["office_name"],
                    city=loc["city"],
                    country=loc["country"],
                    region=loc["region"],
                    is_hq=loc["is_hq"],
                    address=loc["address"],
                    phone=loc.get("phone"),
                    latitude=loc.get("latitude"),
                    longitude=loc.get("longitude"),
                    source_url=loc["source_url"],
                )
            )

        for prod in payload["products"]:
            session.add(
                ProductRow(
                    id=prod["id"],
                    company_id=1,
                    name=prod["name"],
                    category=prod["category"],
                    category_code=prod["category_code"],
                    description=prod["description"],
                    url=prod["url"],
                    source_url=prod["source_url"],
                )
            )

        for ent in payload["network_entities"]:
            session.add(
                NetworkEntityRow(
                    id=ent["id"],
                    company_id=1,
                    name=ent["name"],
                    entity_type=ent["entity_type"],
                    relationship_detail=ent["relationship_detail"],
                    year_or_stage=ent.get("year_or_stage"),
                    source_url=ent["source_url"],
                    provenance=ent["provenance"],
                )
            )

        for edge in payload["network_edges"]:
            session.add(
                NetworkEdgeRow(
                    company_id=1,
                    source=edge["source"],
                    target=edge["target"],
                    relation=edge["relation"],
                )
            )
        session.commit()

    # Query back via pandas from SQLite to verify relational retrieval & export CSVs
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with engine.connect() as conn:
        pd.read_sql(
            "SELECT id, name, legal_name, ticker, exchange, cik, sic_description, founded_year, "
            "founded_location, headquarters, industry, revenue_reported, net_income_reported, "
            "employee_count_reported, website FROM companies",
            conn,
        ).to_csv(DATA_DIR / "company_profile.csv", index=False)
        pd.read_sql(
            "SELECT id, name, title, role_tier, department, is_founder, is_c_suite, "
            "is_board_member, status, linkedin_url, provenance, source_url, ai_summary FROM executives",
            conn,
        ).to_csv(DATA_DIR / "executives.csv", index=False)
        pd.read_sql(
            "SELECT id, office_name, city, country, region, is_hq, address, phone, "
            "latitude, longitude FROM locations",
            conn,
        ).to_csv(DATA_DIR / "locations.csv", index=False)
        pd.read_sql(
            "SELECT id, name, category, category_code, description, url FROM products_services",
            conn,
        ).to_csv(DATA_DIR / "products_services.csv", index=False)
        pd.read_sql(
            "SELECT id, name, entity_type, relationship_detail, year_or_stage, "
            "provenance, source_url FROM network_entities",
            conn,
        ).to_csv(DATA_DIR / "company_network.csv", index=False)

    # Export unified JSON + audit JSON + web bundle data copy
    unified_json = json.dumps(payload, indent=2)
    (DATA_DIR / "company_intelligence.json").write_text(unified_json, encoding="utf-8")
    (DATA_DIR / "data_quality_audit.json").write_text(json.dumps(payload["audit"], indent=2), encoding="utf-8")

    WEB_DATA_DIR.mkdir(parents=True, exist_ok=True)
    (WEB_DATA_DIR / "company_intelligence.json").write_text(unified_json, encoding="utf-8")
    csv_files = [
        "company_profile.csv",
        "executives.csv",
        "locations.csv",
        "products_services.csv",
        "company_network.csv",
    ]
    for csv_name in csv_files:
        shutil.copy2(DATA_DIR / csv_name, WEB_DATA_DIR / csv_name)

    return {
        "db_path": str(DB_PATH),
        "json_path": str(DATA_DIR / "company_intelligence.json"),
        "executives_count": len(payload["executives"]),
        "locations_count": len(payload["locations"]),
        "products_count": len(payload["products"]),
        "network_entities_count": len(payload["network_entities"]),
    }


if __name__ == "__main__":
    summary = build_and_export()
    print("Database & exports built:", json.dumps(summary, indent=2))
