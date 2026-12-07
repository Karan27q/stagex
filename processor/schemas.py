"""Pydantic schemas for validated Company Intelligence data."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class CompanyProfile(BaseModel):
    name: str
    legal_name: str
    ticker: Optional[str] = None
    exchange: Optional[str] = None
    cik: Optional[str] = None
    sic_description: Optional[str] = None
    founded_year: Optional[int] = None
    founded_location: Optional[str] = None
    headquarters: str
    industry: str
    revenue_reported: Optional[str] = None
    net_income_reported: Optional[str] = None
    operating_income_reported: Optional[str] = None
    employee_count_reported: Optional[str] = None
    website: str
    social_links: dict[str, str] = Field(default_factory=dict)
    ai_executive_summary: str
    business_pillars: list[str] = Field(default_factory=list)
    partner_stats: list[dict[str, str]] = Field(default_factory=list)
    recent_sec_filings: list[dict[str, str]] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)


class ExecutiveProfile(BaseModel):
    id: str
    name: str
    title: str
    role_tier: Literal["Founder", "C-Suite", "Board of Directors"]
    department: str
    is_founder: bool = False
    is_c_suite: bool = False
    is_board_member: bool = False
    status: Literal["Active", "Former / Historical"] = "Active"
    ai_summary: str
    bio: str
    prior_companies: list[str] = Field(default_factory=list)
    education: list[str] = Field(default_factory=list)
    linkedin_url: Optional[str] = None
    image_url: Optional[str] = None
    source_url: str
    provenance: Literal["REPORTED_OFFICIAL", "VERIFIED_WIKIPEDIA"] = "REPORTED_OFFICIAL"


class OfficeLocation(BaseModel):
    id: str
    office_name: str
    city: str
    country: str
    region: Literal["Americas", "EMEA", "APAC"]
    is_hq: bool = False
    address: str
    phone: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    source_url: str


class ProductService(BaseModel):
    id: str
    name: str
    category: str
    category_code: str
    description: str
    url: str
    source_url: str


class NetworkEntity(BaseModel):
    id: str
    name: str
    entity_type: Literal["Investor", "Acquisition", "Strategic Partner", "Founder", "Key Executive"]
    relationship_detail: str
    year_or_stage: Optional[str] = None
    source_url: str
    provenance: str


class NetworkEdge(BaseModel):
    source: str
    target: str
    relation: str


class AuditFinding(BaseModel):
    entity_type: str
    record_name: str
    missing_field: str
    severity: Literal["Info", "Warning"]
    note: str


class DataQualityAudit(BaseModel):
    raw_executive_records: int
    deduplicated_executive_records: int
    duplicates_removed: int
    ai_mode: str
    completeness_score_pct: float
    last_scraped_utc: Optional[str] = None
    pipeline_updated_utc: Optional[str] = None
    missing_findings: list[AuditFinding] = Field(default_factory=list)
    source_manifest: list[dict] = Field(default_factory=list)
