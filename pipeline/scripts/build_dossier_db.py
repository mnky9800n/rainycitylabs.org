#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""Build the unified Rainy City Labs SQLite dossier database and coverage report."""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import sqlite3
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FACILITIES = Path(
    "/home/mnky9800n/repos/mnky9800n.github.io/troubled-teens-map/data/facilities.json"
)
DEFAULT_NPPES_DIR = REPO_ROOT / "data" / "nppes"
DEFAULT_IRS990_DIR = REPO_ROOT / "data" / "irs990"
DEFAULT_INSPECTIONS_DIR = REPO_ROOT / "data" / "inspections"
DEFAULT_COURTS_DIR = REPO_ROOT / "data" / "courts"
DEFAULT_DB_PATH = REPO_ROOT / "data" / "rainy_city_labs.sqlite"
DEFAULT_REPORT_PATH = REPO_ROOT / "reports" / "coverage_report.md"

INSPECTION_BUCKETS = ("ca", "tx", "ut", "other")

CANONICAL_FLAGS = (
    "abuse",
    "neglect",
    "sexual",
    "restraint",
    "seclusion",
    "isolation",
    "death",
    "suicide",
    "injury",
    "medical",
    "runaway",
    "supervision",
    "revocation_suspension",
    "background_check",
    "law_enforcement_arrest",
    "staff_exclusion",
)


def to_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return int(val)
    if isinstance(val, int):
        return val
    if isinstance(val, float):
        return int(round(val))
    s = str(val).strip()
    if not s:
        return None
    try:
        return int(s)
    except ValueError:
        try:
            return int(round(float(s)))
        except ValueError:
            return None


def to_float(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = str(val).strip()
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def to_bool_int(val: Any) -> int | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        return 1 if val else 0
    s = str(val).strip().lower()
    if s in {"1", "true", "t", "yes", "y", "x"}:
        return 1
    if s in {"0", "false", "f", "no", "n"}:
        return 0
    return to_int(s)


def norm_official_name(first: str, last: str) -> str:
    f = re.sub(r"\s+", " ", (first or "").strip()).upper()
    l = re.sub(r"\s+", " ", (last or "").strip()).upper()
    if f and l:
        return f"{f} {l}"
    return f or l


def make_license_key(rec: dict[str, Any]) -> str:
    if rec.get("license_key"):
        return str(rec["license_key"])
    st = str(rec.get("state") or "").strip()
    ag = str(rec.get("agency") or "").strip()
    ln = str(rec.get("license_number") or "").strip()
    return f"{st}:{ag}:{ln}"


def normalize_flags(raw_flags: list[str] | None) -> list[str]:
    out: set[str] = set()
    for f in raw_flags or []:
        s = str(f).strip().lower()
        if not s:
            continue
        if s == "revocation":
            s = "revocation_suspension"
        out.add(s)
    return sorted(out)


def fmt_int(val: int | None) -> str:
    if val is None:
        return "-"
    return f"{int(val):,}"


def fmt_usd(val: int | None) -> str:
    if val is None:
        return "-"
    n = int(val)
    if n < 0:
        return f"-${abs(n):,}"
    return f"${n:,}"


def fmt_pct(num: int, den: int) -> str:
    if not den:
        return "0.00%"
    return f"{100.0 * num / den:.2f}%"


def md_cell(val: Any, max_len: int = 80) -> str:
    if val is None or val == "":
        return "-"
    s = str(val).replace("|", "/").replace("\n", " ").replace("\r", " ")
    s = s.replace("\u2014", ", ").replace("\u2013", "-")
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) > max_len:
        s = s[: max_len - 3].rstrip() + "..."
    return s


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE build_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE facilities (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    status TEXT,
    state TEXT,
    city TEXT,
    address TEXT,
    lat REAL,
    lng REAL,
    geocode_precision TEXT,
    facility_type TEXT,
    year_opened TEXT,
    year_closed TEXT,
    operators_json TEXT,
    operators_text TEXT,
    aka_json TEXT,
    aka_text TEXT,
    url TEXT,
    deaths INTEGER NOT NULL DEFAULT 0,
    death_sources_json TEXT,
    death_notes_json TEXT,
    former_names_json TEXT
);

CREATE TABLE nppes_records (
    npi TEXT PRIMARY KEY,
    legal_name TEXT,
    other_names_json TEXT,
    status TEXT,
    enumeration_date TEXT,
    last_updated TEXT,
    certification_date TEXT,
    organizational_subpart TEXT,
    parent_organization_lbn TEXT,
    parent_organization_tin TEXT,
    primary_taxonomy_code TEXT,
    primary_taxonomy_desc TEXT,
    taxonomies_json TEXT,
    practice_address_1 TEXT,
    practice_address_2 TEXT,
    practice_city TEXT,
    practice_state TEXT,
    practice_postal_code TEXT,
    practice_phone TEXT,
    mailing_address_1 TEXT,
    mailing_city TEXT,
    mailing_state TEXT,
    mailing_postal_code TEXT,
    phone TEXT,
    official_first_name TEXT,
    official_middle_name TEXT,
    official_last_name TEXT,
    official_full_name TEXT,
    official_title TEXT,
    official_credential TEXT,
    official_phone TEXT,
    identifiers_json TEXT,
    practice_locations_json TEXT,
    is_youth_rtc_taxonomy INTEGER NOT NULL DEFAULT 0,
    matched_facility_count INTEGER NOT NULL DEFAULT 0,
    source_tags_json TEXT
);

CREATE TABLE facility_nppes_matches (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    npi TEXT NOT NULL REFERENCES nppes_records(npi),
    confidence_tier TEXT NOT NULL,
    match_score REAL NOT NULL,
    match_basis TEXT,
    matched_field TEXT,
    is_best_match_for_facility INTEGER NOT NULL DEFAULT 0,
    npi_legal_name TEXT,
    npi_other_names_json TEXT,
    npi_practice_address TEXT,
    npi_practice_city TEXT,
    npi_practice_state TEXT,
    npi_practice_zip TEXT,
    npi_primary_taxonomy_code TEXT,
    npi_primary_taxonomy_desc TEXT,
    authorized_official_name TEXT,
    authorized_official_title TEXT,
    authorized_official_credential TEXT,
    authorized_official_phone TEXT,
    medicaid_or_license_ids_json TEXT,
    PRIMARY KEY (facility_id, npi)
);

CREATE TABLE irs990_orgs (
    ein TEXT PRIMARY KEY,
    ein_formatted TEXT NOT NULL,
    name TEXT NOT NULL,
    sort_name TEXT,
    care_of_name TEXT,
    address TEXT,
    city TEXT,
    state TEXT,
    zipcode TEXT,
    subsection_code TEXT,
    ntee_code TEXT,
    ruling_date TEXT,
    tax_period TEXT,
    asset_amount INTEGER,
    income_amount INTEGER,
    revenue_amount INTEGER,
    latest_totrevenue INTEGER,
    latest_totfuncexpns INTEGER,
    latest_totassetsend INTEGER,
    latest_totnetassetend INTEGER,
    latest_compnsatncurrofcr INTEGER,
    latest_tax_prd_yr INTEGER,
    latest_object_id TEXT,
    propublica_filings_with_data_count INTEGER,
    propublica_filings_without_data_count INTEGER,
    xml_filings_parsed_count INTEGER,
    propublica_url TEXT
);

CREATE TABLE facility_990_matches (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    ein TEXT NOT NULL REFERENCES irs990_orgs(ein),
    ein_formatted TEXT NOT NULL,
    org_name TEXT,
    org_city TEXT,
    org_state TEXT,
    ntee_code TEXT,
    confidence_tier TEXT NOT NULL,
    match_score REAL NOT NULL,
    match_source TEXT,
    matched_query TEXT,
    match_reason TEXT,
    PRIMARY KEY (facility_id, ein)
);

CREATE TABLE irs990_filings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ein TEXT NOT NULL REFERENCES irs990_orgs(ein),
    ein_formatted TEXT,
    org_name TEXT,
    tax_period TEXT,
    tax_year INTEGER,
    form_type TEXT,
    subsection_code TEXT,
    ntee_code TEXT,
    totrevenue INTEGER,
    totfuncexpns INTEGER,
    totassetsend INTEGER,
    totliabend INTEGER,
    totnetassetend INTEGER,
    totcntrbgfts INTEGER,
    totprgmrevnue INTEGER,
    invstmntinc INTEGER,
    compnsatncurrofcr INTEGER,
    othrsalwages INTEGER,
    payrolltx INTEGER,
    profndraising INTEGER,
    xml_object_id TEXT,
    government_grants_amt INTEGER,
    program_service_revenue_xml INTEGER,
    program_service_expenses_amt INTEGER,
    management_general_expenses_amt INTEGER,
    fundraising_expenses_amt INTEGER,
    fees_management_amt INTEGER,
    fees_legal_amt INTEGER,
    fees_accounting_amt INTEGER,
    fees_lobbying_amt INTEGER,
    fees_other_prof_amt INTEGER,
    employee_cnt INTEGER,
    volunteer_cnt INTEGER,
    top_program_revenue_descs TEXT,
    top_contractors_json TEXT,
    pdf_url TEXT
);

CREATE TABLE irs990_people (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ein TEXT NOT NULL REFERENCES irs990_orgs(ein),
    ein_formatted TEXT,
    org_name TEXT,
    object_id TEXT,
    tax_period TEXT,
    tax_year INTEGER,
    return_type TEXT,
    source_section TEXT,
    person_name TEXT,
    title TEXT,
    avg_hours_per_week REAL,
    avg_hours_related_org REAL,
    is_trustee_or_director INTEGER,
    is_officer INTEGER,
    is_key_employee INTEGER,
    is_highest_compensated INTEGER,
    is_former INTEGER,
    reportable_comp_org INTEGER,
    reportable_comp_related INTEGER,
    other_comp INTEGER,
    total_comp INTEGER,
    sched_j_base_comp INTEGER,
    sched_j_bonus_comp INTEGER,
    sched_j_other_reportable_comp INTEGER,
    sched_j_deferred_comp INTEGER,
    sched_j_nontaxable_benefits INTEGER,
    sched_j_total_comp INTEGER
);

CREATE TABLE irs990_schedule_r (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ein TEXT NOT NULL REFERENCES irs990_orgs(ein),
    ein_formatted TEXT,
    org_name TEXT,
    object_id TEXT,
    tax_period TEXT,
    tax_year INTEGER,
    part TEXT,
    related_name TEXT,
    related_ein TEXT,
    related_city TEXT,
    related_state TEXT,
    primary_activity TEXT,
    legal_domicile_state TEXT,
    exempt_code_section TEXT,
    direct_controlling_entity TEXT,
    entity_type TEXT,
    total_income INTEGER,
    end_of_year_assets INTEGER,
    ownership_pct REAL,
    transaction_type TEXT,
    transaction_amount INTEGER,
    transaction_method TEXT
);

CREATE TABLE irs990_schedule_l (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ein TEXT NOT NULL REFERENCES irs990_orgs(ein),
    ein_formatted TEXT,
    org_name TEXT,
    object_id TEXT,
    tax_period TEXT,
    tax_year INTEGER,
    part TEXT,
    person_or_entity_name TEXT,
    relationship TEXT,
    purpose_or_desc TEXT,
    amount INTEGER,
    balance_due INTEGER,
    original_principal INTEGER,
    default_ind INTEGER,
    approved_by_board_ind INTEGER,
    written_agreement_ind INTEGER,
    sharing_revenues_ind INTEGER
);

CREATE TABLE state_licenses (
    license_key TEXT PRIMARY KEY,
    bucket TEXT NOT NULL,
    state TEXT NOT NULL,
    agency TEXT,
    license_number TEXT,
    secondary_id TEXT,
    facility_name TEXT,
    licensee_or_operator TEXT,
    administrator_name TEXT,
    facility_type TEXT,
    program_category TEXT,
    license_status TEXT,
    address TEXT,
    city TEXT,
    zip TEXT,
    county TEXT,
    phone TEXT,
    capacity INTEGER,
    ages_or_population TEXT,
    initial_license_date TEXT,
    closed_or_expiration_date TEXT,
    corrective_action TEXT,
    adverse_action TEXT,
    conditions_on_permit TEXT,
    total_inspections INTEGER,
    total_citations INTEGER,
    severe_citations INTEGER,
    source_dataset TEXT,
    source_url TEXT
);

CREATE TABLE facility_license_matches (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    license_key TEXT NOT NULL REFERENCES state_licenses(license_key),
    bucket TEXT NOT NULL,
    state TEXT NOT NULL,
    agency TEXT,
    license_number TEXT,
    license_facility_name TEXT,
    confidence_tier TEXT NOT NULL,
    match_score REAL NOT NULL,
    match_basis TEXT,
    is_best_match_for_facility INTEGER NOT NULL DEFAULT 0,
    source_dataset TEXT,
    PRIMARY KEY (facility_id, license_key)
);

CREATE TABLE inspection_citations (
    citation_id TEXT PRIMARY KEY,
    license_key TEXT NOT NULL REFERENCES state_licenses(license_key),
    bucket TEXT NOT NULL,
    state TEXT NOT NULL,
    agency TEXT,
    license_number TEXT,
    facility_name TEXT,
    record_type TEXT,
    activity_id TEXT,
    activity_type TEXT,
    citation_date TEXT,
    citation_code TEXT,
    citation_title TEXT,
    severity TEXT,
    enforcement_action TEXT,
    description TEXT,
    correction_status TEXT,
    correction_date TEXT,
    penalty_amount_usd REAL,
    is_severe INTEGER NOT NULL DEFAULT 0,
    flags_json TEXT,
    flag_abuse INTEGER NOT NULL DEFAULT 0,
    flag_neglect INTEGER NOT NULL DEFAULT 0,
    flag_sexual INTEGER NOT NULL DEFAULT 0,
    flag_restraint INTEGER NOT NULL DEFAULT 0,
    flag_seclusion INTEGER NOT NULL DEFAULT 0,
    flag_isolation INTEGER NOT NULL DEFAULT 0,
    flag_death INTEGER NOT NULL DEFAULT 0,
    flag_suicide INTEGER NOT NULL DEFAULT 0,
    flag_injury INTEGER NOT NULL DEFAULT 0,
    flag_medical INTEGER NOT NULL DEFAULT 0,
    flag_runaway INTEGER NOT NULL DEFAULT 0,
    flag_supervision INTEGER NOT NULL DEFAULT 0,
    flag_revocation_suspension INTEGER NOT NULL DEFAULT 0,
    flag_background_check INTEGER NOT NULL DEFAULT 0,
    flag_law_enforcement_arrest INTEGER NOT NULL DEFAULT 0,
    flag_staff_exclusion INTEGER NOT NULL DEFAULT 0,
    source_dataset TEXT,
    source_url TEXT
);

CREATE TABLE court_cases (
    case_id TEXT PRIMARY KEY,
    classification TEXT NOT NULL,
    is_criminal INTEGER NOT NULL DEFAULT 0,
    death_related INTEGER NOT NULL DEFAULT 0,
    case_name TEXT,
    operator_name TEXT,
    state TEXT,
    jurisdiction TEXT,
    court TEXT,
    docket_number TEXT,
    date_filed TEXT,
    status TEXT,
    outcome TEXT,
    claims_json TEXT,
    summary TEXT,
    source_name TEXT,
    source_url TEXT,
    additional_urls_json TEXT,
    match_tier TEXT,
    match_basis TEXT,
    facility_ids_json TEXT,
    facility_names_json TEXT
);

CREATE TABLE facility_court_matches (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    case_id TEXT NOT NULL REFERENCES court_cases(case_id),
    match_tier TEXT,
    PRIMARY KEY (facility_id, case_id)
);

CREATE TABLE oig_exclusions (
    exclusion_id TEXT PRIMARY KEY,
    classification TEXT NOT NULL,
    excl_type TEXT,
    excl_type_desc TEXT,
    excl_date TEXT,
    reinstate_date TEXT,
    is_reinstated INTEGER NOT NULL DEFAULT 0,
    entity_type TEXT,
    linked_to_kop_facility INTEGER NOT NULL DEFAULT 0,
    npi TEXT,
    matched_npi_2 TEXT,
    person_name TEXT,
    business_name TEXT,
    general_category TEXT,
    specialty TEXT,
    city TEXT,
    state TEXT,
    zip TEXT,
    match_tier TEXT,
    match_basis TEXT,
    summary TEXT,
    source_url TEXT,
    facility_ids_json TEXT,
    facility_names_json TEXT
);

CREATE TABLE facility_oig_matches (
    facility_id INTEGER NOT NULL REFERENCES facilities(id),
    exclusion_id TEXT NOT NULL REFERENCES oig_exclusions(exclusion_id),
    match_tier TEXT,
    PRIMARY KEY (facility_id, exclusion_id)
);

CREATE INDEX idx_facilities_state ON facilities(state);
CREATE INDEX idx_facilities_deaths ON facilities(deaths);
CREATE INDEX idx_facilities_status ON facilities(status);

CREATE INDEX idx_nppes_state ON nppes_records(practice_state);
CREATE INDEX idx_nppes_official ON nppes_records(official_full_name);
CREATE INDEX idx_nppes_taxonomy ON nppes_records(primary_taxonomy_code);

CREATE INDEX idx_fnm_facility ON facility_nppes_matches(facility_id);
CREATE INDEX idx_fnm_npi ON facility_nppes_matches(npi);
CREATE INDEX idx_fnm_tier ON facility_nppes_matches(confidence_tier);

CREATE INDEX idx_irs990_orgs_state ON irs990_orgs(state);
CREATE INDEX idx_irs990_orgs_rev ON irs990_orgs(latest_totrevenue);

CREATE INDEX idx_f9m_facility ON facility_990_matches(facility_id);
CREATE INDEX idx_f9m_ein ON facility_990_matches(ein);
CREATE INDEX idx_f9m_tier ON facility_990_matches(confidence_tier);

CREATE INDEX idx_filings_ein_year ON irs990_filings(ein, tax_year);
CREATE INDEX idx_filings_xml ON irs990_filings(xml_object_id);

CREATE INDEX idx_people_ein_year ON irs990_people(ein, tax_year);
CREATE INDEX idx_people_comp ON irs990_people(total_comp);
CREATE INDEX idx_people_name ON irs990_people(person_name);

CREATE INDEX idx_sched_r_ein ON irs990_schedule_r(ein, tax_year);
CREATE INDEX idx_sched_r_part ON irs990_schedule_r(part);
CREATE INDEX idx_sched_r_related_ein ON irs990_schedule_r(related_ein);

CREATE INDEX idx_sched_l_ein ON irs990_schedule_l(ein, tax_year);
CREATE INDEX idx_sched_l_amount ON irs990_schedule_l(amount);

CREATE INDEX idx_state_licenses_state ON state_licenses(state);
CREATE INDEX idx_state_licenses_agency ON state_licenses(agency);
CREATE INDEX idx_state_licenses_status ON state_licenses(license_status);

CREATE INDEX idx_flm_facility ON facility_license_matches(facility_id);
CREATE INDEX idx_flm_license ON facility_license_matches(license_key);
CREATE INDEX idx_flm_state ON facility_license_matches(state);
CREATE INDEX idx_flm_tier ON facility_license_matches(confidence_tier);

CREATE INDEX idx_citations_license ON inspection_citations(license_key);
CREATE INDEX idx_citations_state ON inspection_citations(state);
CREATE INDEX idx_citations_date ON inspection_citations(citation_date);
CREATE INDEX idx_citations_severe ON inspection_citations(is_severe);
CREATE INDEX idx_citations_flags ON inspection_citations(
    flag_abuse, flag_restraint, flag_death, flag_revocation_suspension
);

CREATE INDEX idx_court_cases_class ON court_cases(classification);
CREATE INDEX idx_court_cases_criminal ON court_cases(is_criminal);
CREATE INDEX idx_court_cases_state ON court_cases(state);
CREATE INDEX idx_fcm_facility ON facility_court_matches(facility_id);
CREATE INDEX idx_fcm_case ON facility_court_matches(case_id);

CREATE INDEX idx_oig_class ON oig_exclusions(classification);
CREATE INDEX idx_oig_type ON oig_exclusions(excl_type);
CREATE INDEX idx_oig_linked ON oig_exclusions(linked_to_kop_facility);
CREATE INDEX idx_fom_facility ON facility_oig_matches(facility_id);
CREATE INDEX idx_fom_excl ON facility_oig_matches(exclusion_id);

CREATE VIEW v_facility_dossier AS
SELECT
    f.id AS facility_id,
    f.name AS facility_name,
    f.status,
    f.state,
    f.city,
    f.address,
    f.facility_type,
    f.operators_text,
    f.deaths,
    (SELECT COUNT(*) FROM facility_nppes_matches fn WHERE fn.facility_id = f.id) AS nppes_match_count,
    (SELECT MIN(CASE fn.confidence_tier
        WHEN 'exact_address_state' THEN 1
        WHEN 'exact_name_city' THEN 2
        WHEN 'exact_name_state' THEN 3
        WHEN 'fuzzy_high' THEN 4
        WHEN 'operator_state' THEN 5
        ELSE 9 END) FROM facility_nppes_matches fn WHERE fn.facility_id = f.id) AS nppes_best_tier_rank,
    (SELECT COUNT(*) FROM facility_990_matches f9 WHERE f9.facility_id = f.id) AS irs990_match_count,
    (SELECT o.ein_formatted FROM facility_990_matches f9 JOIN irs990_orgs o ON o.ein = f9.ein
        WHERE f9.facility_id = f.id ORDER BY f9.match_score DESC LIMIT 1) AS primary_ein_formatted,
    (SELECT o.name FROM facility_990_matches f9 JOIN irs990_orgs o ON o.ein = f9.ein
        WHERE f9.facility_id = f.id ORDER BY f9.match_score DESC LIMIT 1) AS primary_990_org_name,
    (SELECT o.latest_totrevenue FROM facility_990_matches f9 JOIN irs990_orgs o ON o.ein = f9.ein
        WHERE f9.facility_id = f.id ORDER BY f9.match_score DESC LIMIT 1) AS primary_990_latest_revenue,
    (SELECT COUNT(*) FROM facility_license_matches fl WHERE fl.facility_id = f.id) AS license_match_count,
    (SELECT COUNT(DISTINCT ic.citation_id)
        FROM facility_license_matches fl
        JOIN inspection_citations ic ON ic.license_key = fl.license_key
        WHERE fl.facility_id = f.id) AS citation_count,
    (SELECT COUNT(DISTINCT ic.citation_id)
        FROM facility_license_matches fl
        JOIN inspection_citations ic ON ic.license_key = fl.license_key
        WHERE fl.facility_id = f.id AND ic.is_severe = 1) AS severe_citation_count,
    (SELECT COUNT(*) FROM facility_court_matches fc WHERE fc.facility_id = f.id) AS court_case_count,
    (SELECT COUNT(*)
        FROM facility_court_matches fc
        JOIN court_cases cc ON cc.case_id = fc.case_id
        WHERE fc.facility_id = f.id AND cc.is_criminal = 1) AS criminal_case_count,
    (SELECT COUNT(*) FROM facility_oig_matches fo WHERE fo.facility_id = f.id) AS oig_exclusion_count
FROM facilities f;
"""


def load_facilities(conn: sqlite3.Connection, facilities_path: Path) -> dict[str, Any]:
    with facilities_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    facs = payload["facilities"]
    rows = []
    for f in facs:
        ops = f.get("op") or []
        akas = f.get("aka") or []
        rows.append(
            (
                int(f["id"]),
                f.get("n") or "",
                f.get("s"),
                f.get("st"),
                f.get("c"),
                f.get("a"),
                to_float(f.get("lat")),
                to_float(f.get("lng")),
                f.get("p"),
                f.get("t"),
                f.get("y1"),
                f.get("y2"),
                json.dumps(ops, ensure_ascii=False),
                " | ".join(ops),
                json.dumps(akas, ensure_ascii=False),
                " | ".join(akas),
                f.get("u"),
                int(f.get("d") or 0),
                json.dumps(f.get("ds") or [], ensure_ascii=False),
                json.dumps(f.get("dn") or [], ensure_ascii=False),
                json.dumps(f.get("fn") or [], ensure_ascii=False),
            )
        )
    conn.executemany(
        """
        INSERT INTO facilities (
            id, name, status, state, city, address, lat, lng, geocode_precision,
            facility_type, year_opened, year_closed, operators_json, operators_text,
            aka_json, aka_text, url, deaths, death_sources_json, death_notes_json,
            former_names_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    return payload.get("meta") or {}


def load_nppes(conn: sqlite3.Connection, nppes_dir: Path) -> tuple[int, int]:
    orgs_path = nppes_dir / "nppes_orgs.jsonl"
    matches_path = nppes_dir / "facility_nppes_matches.jsonl"

    org_rows = []
    with orgs_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            pa = r.get("practice_address") or {}
            ma = r.get("mailing_address") or {}
            ao = r.get("authorized_official") or {}
            first = ao.get("first_name") or ""
            middle = ao.get("middle_name") or ""
            last = ao.get("last_name") or ""
            full = norm_official_name(first, last)
            org_rows.append(
                (
                    str(r["npi"]),
                    r.get("legal_name") or "",
                    json.dumps(r.get("other_names") or [], ensure_ascii=False),
                    r.get("status") or "",
                    r.get("enumeration_date") or "",
                    r.get("last_updated") or "",
                    r.get("certification_date") or "",
                    r.get("organizational_subpart") or "",
                    r.get("parent_organization_lbn") or "",
                    r.get("parent_organization_tin") or "",
                    r.get("primary_taxonomy_code") or "",
                    r.get("primary_taxonomy_desc") or "",
                    json.dumps(r.get("taxonomies") or [], ensure_ascii=False),
                    pa.get("address_1") or "",
                    pa.get("address_2") or "",
                    pa.get("city") or "",
                    pa.get("state") or "",
                    pa.get("postal_code") or "",
                    pa.get("telephone_number") or "",
                    ma.get("address_1") or "",
                    ma.get("city") or "",
                    ma.get("state") or "",
                    ma.get("postal_code") or "",
                    r.get("phone") or "",
                    first,
                    middle,
                    last,
                    full,
                    ao.get("title") or "",
                    ao.get("credential") or "",
                    ao.get("phone") or "",
                    json.dumps(r.get("identifiers") or [], ensure_ascii=False),
                    json.dumps(r.get("practice_locations") or [], ensure_ascii=False),
                    1 if r.get("is_youth_rtc_taxonomy") else 0,
                    int(r.get("matched_facility_count") or 0),
                    json.dumps(r.get("source_tags") or [], ensure_ascii=False),
                )
            )

    conn.executemany(
        """
        INSERT INTO nppes_records (
            npi, legal_name, other_names_json, status, enumeration_date, last_updated,
            certification_date, organizational_subpart, parent_organization_lbn,
            parent_organization_tin, primary_taxonomy_code, primary_taxonomy_desc,
            taxonomies_json, practice_address_1, practice_address_2, practice_city,
            practice_state, practice_postal_code, practice_phone, mailing_address_1,
            mailing_city, mailing_state, mailing_postal_code, phone,
            official_first_name, official_middle_name, official_last_name,
            official_full_name, official_title, official_credential, official_phone,
            identifiers_json, practice_locations_json, is_youth_rtc_taxonomy,
            matched_facility_count, source_tags_json
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        org_rows,
    )

    match_rows = []
    with matches_path.open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            match_rows.append(
                (
                    int(r["facility_id"]),
                    str(r["npi"]),
                    r.get("confidence_tier") or "",
                    float(r.get("match_score") or 0.0),
                    r.get("match_basis") or "",
                    r.get("matched_field") or "",
                    1 if r.get("is_best_match_for_facility") else 0,
                    r.get("npi_legal_name") or "",
                    json.dumps(r.get("npi_other_names") or [], ensure_ascii=False),
                    r.get("npi_practice_address") or "",
                    r.get("npi_practice_city") or "",
                    r.get("npi_practice_state") or "",
                    r.get("npi_practice_zip") or "",
                    r.get("npi_primary_taxonomy_code") or "",
                    r.get("npi_primary_taxonomy_desc") or "",
                    r.get("authorized_official_name") or "",
                    r.get("authorized_official_title") or "",
                    r.get("authorized_official_credential") or "",
                    r.get("authorized_official_phone") or "",
                    json.dumps(r.get("medicaid_or_license_ids") or [], ensure_ascii=False),
                )
            )

    conn.executemany(
        """
        INSERT INTO facility_nppes_matches (
            facility_id, npi, confidence_tier, match_score, match_basis,
            matched_field, is_best_match_for_facility, npi_legal_name,
            npi_other_names_json, npi_practice_address, npi_practice_city,
            npi_practice_state, npi_practice_zip, npi_primary_taxonomy_code,
            npi_primary_taxonomy_desc, authorized_official_name,
            authorized_official_title, authorized_official_credential,
            authorized_official_phone, medicaid_or_license_ids_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        match_rows,
    )
    return len(org_rows), len(match_rows)


def load_irs990(conn: sqlite3.Connection, irs990_dir: Path) -> dict[str, int]:
    counts: dict[str, int] = {}

    org_rows = []
    with (irs990_dir / "irs990_orgs.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            org_rows.append(
                (
                    str(r["ein"]),
                    r.get("ein_formatted") or "",
                    r.get("name") or "",
                    r.get("sort_name") or "",
                    r.get("care_of_name") or "",
                    r.get("address") or "",
                    r.get("city") or "",
                    r.get("state") or "",
                    r.get("zipcode") or "",
                    str(r.get("subsection_code") or ""),
                    r.get("ntee_code") or "",
                    r.get("ruling_date") or "",
                    str(r.get("tax_period") or ""),
                    to_int(r.get("asset_amount")),
                    to_int(r.get("income_amount")),
                    to_int(r.get("revenue_amount")),
                    to_int(r.get("latest_totrevenue")),
                    to_int(r.get("latest_totfuncexpns")),
                    to_int(r.get("latest_totassetsend")),
                    to_int(r.get("latest_totnetassetend")),
                    to_int(r.get("latest_compnsatncurrofcr")),
                    to_int(r.get("latest_tax_prd_yr")),
                    r.get("latest_object_id") or "",
                    to_int(r.get("propublica_filings_with_data_count")),
                    to_int(r.get("propublica_filings_without_data_count")),
                    to_int(r.get("xml_filings_parsed_count")),
                    r.get("propublica_url") or "",
                )
            )
    conn.executemany(
        """
        INSERT INTO irs990_orgs (
            ein, ein_formatted, name, sort_name, care_of_name, address, city,
            state, zipcode, subsection_code, ntee_code, ruling_date, tax_period,
            asset_amount, income_amount, revenue_amount, latest_totrevenue,
            latest_totfuncexpns, latest_totassetsend, latest_totnetassetend,
            latest_compnsatncurrofcr, latest_tax_prd_yr, latest_object_id,
            propublica_filings_with_data_count, propublica_filings_without_data_count,
            xml_filings_parsed_count, propublica_url
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        org_rows,
    )
    counts["irs990_orgs"] = len(org_rows)

    match_rows = []
    with (irs990_dir / "facility_990_matches.jsonl").open("r", encoding="utf-8") as fh:
        for line in fh:
            if not line.strip():
                continue
            r = json.loads(line)
            match_rows.append(
                (
                    int(r["facility_id"]),
                    str(r["ein"]),
                    r.get("ein_formatted") or "",
                    r.get("org_name") or "",
                    r.get("org_city") or "",
                    r.get("org_state") or "",
                    r.get("ntee_code") or "",
                    r.get("confidence_tier") or "",
                    float(r.get("match_score") or 0.0),
                    r.get("match_source") or "",
                    r.get("matched_query") or "",
                    r.get("match_reason") or "",
                )
            )
    conn.executemany(
        """
        INSERT INTO facility_990_matches (
            facility_id, ein, ein_formatted, org_name, org_city, org_state,
            ntee_code, confidence_tier, match_score, match_source, matched_query,
            match_reason
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        match_rows,
    )
    counts["facility_990_matches"] = len(match_rows)

    filing_rows = []
    with (irs990_dir / "irs990_filings.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            filing_rows.append(
                (
                    r["ein"],
                    r["ein_formatted"],
                    r["org_name"],
                    r["tax_period"],
                    to_int(r["tax_year"]),
                    r["form_type"],
                    r["subsection_code"],
                    r["ntee_code"],
                    to_int(r["totrevenue"]),
                    to_int(r["totfuncexpns"]),
                    to_int(r["totassetsend"]),
                    to_int(r["totliabend"]),
                    to_int(r["totnetassetend"]),
                    to_int(r["totcntrbgfts"]),
                    to_int(r["totprgmrevnue"]),
                    to_int(r["invstmntinc"]),
                    to_int(r["compnsatncurrofcr"]),
                    to_int(r["othrsalwages"]),
                    to_int(r["payrolltx"]),
                    to_int(r["profndraising"]),
                    r["xml_object_id"],
                    to_int(r["government_grants_amt"]),
                    to_int(r["program_service_revenue_xml"]),
                    to_int(r["program_service_expenses_amt"]),
                    to_int(r["management_general_expenses_amt"]),
                    to_int(r["fundraising_expenses_amt"]),
                    to_int(r["fees_management_amt"]),
                    to_int(r["fees_legal_amt"]),
                    to_int(r["fees_accounting_amt"]),
                    to_int(r["fees_lobbying_amt"]),
                    to_int(r["fees_other_prof_amt"]),
                    to_int(r["employee_cnt"]),
                    to_int(r["volunteer_cnt"]),
                    r["top_program_revenue_descs"],
                    r["top_contractors_json"],
                    r["pdf_url"],
                )
            )
    conn.executemany(
        """
        INSERT INTO irs990_filings (
            ein, ein_formatted, org_name, tax_period, tax_year, form_type,
            subsection_code, ntee_code, totrevenue, totfuncexpns, totassetsend,
            totliabend, totnetassetend, totcntrbgfts, totprgmrevnue, invstmntinc,
            compnsatncurrofcr, othrsalwages, payrolltx, profndraising, xml_object_id,
            government_grants_amt, program_service_revenue_xml,
            program_service_expenses_amt, management_general_expenses_amt,
            fundraising_expenses_amt, fees_management_amt, fees_legal_amt,
            fees_accounting_amt, fees_lobbying_amt, fees_other_prof_amt,
            employee_cnt, volunteer_cnt, top_program_revenue_descs,
            top_contractors_json, pdf_url
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        filing_rows,
    )
    counts["irs990_filings"] = len(filing_rows)

    people_rows = []
    with (irs990_dir / "irs990_people.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            people_rows.append(
                (
                    r["ein"],
                    r["ein_formatted"],
                    r["org_name"],
                    r["object_id"],
                    r["tax_period"],
                    to_int(r["tax_year"]),
                    r["return_type"],
                    r["source_section"],
                    r["person_name"],
                    r["title"],
                    to_float(r["avg_hours_per_week"]),
                    to_float(r["avg_hours_related_org"]),
                    to_bool_int(r["is_trustee_or_director"]),
                    to_bool_int(r["is_officer"]),
                    to_bool_int(r["is_key_employee"]),
                    to_bool_int(r["is_highest_compensated"]),
                    to_bool_int(r["is_former"]),
                    to_int(r["reportable_comp_org"]),
                    to_int(r["reportable_comp_related"]),
                    to_int(r["other_comp"]),
                    to_int(r["total_comp"]),
                    to_int(r["sched_j_base_comp"]),
                    to_int(r["sched_j_bonus_comp"]),
                    to_int(r["sched_j_other_reportable_comp"]),
                    to_int(r["sched_j_deferred_comp"]),
                    to_int(r["sched_j_nontaxable_benefits"]),
                    to_int(r["sched_j_total_comp"]),
                )
            )
    conn.executemany(
        """
        INSERT INTO irs990_people (
            ein, ein_formatted, org_name, object_id, tax_period, tax_year,
            return_type, source_section, person_name, title, avg_hours_per_week,
            avg_hours_related_org, is_trustee_or_director, is_officer,
            is_key_employee, is_highest_compensated, is_former,
            reportable_comp_org, reportable_comp_related, other_comp, total_comp,
            sched_j_base_comp, sched_j_bonus_comp, sched_j_other_reportable_comp,
            sched_j_deferred_comp, sched_j_nontaxable_benefits, sched_j_total_comp
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        people_rows,
    )
    counts["irs990_people"] = len(people_rows)

    sched_r_rows = []
    with (irs990_dir / "irs990_schedule_r.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            sched_r_rows.append(
                (
                    r["ein"],
                    r["ein_formatted"],
                    r["org_name"],
                    r["object_id"],
                    r["tax_period"],
                    to_int(r["tax_year"]),
                    r["part"],
                    r["related_name"],
                    r["related_ein"],
                    r["related_city"],
                    r["related_state"],
                    r["primary_activity"],
                    r["legal_domicile_state"],
                    r["exempt_code_section"],
                    r["direct_controlling_entity"],
                    r["entity_type"],
                    to_int(r["total_income"]),
                    to_int(r["end_of_year_assets"]),
                    to_float(r["ownership_pct"]),
                    r["transaction_type"],
                    to_int(r["transaction_amount"]),
                    r["transaction_method"],
                )
            )
    conn.executemany(
        """
        INSERT INTO irs990_schedule_r (
            ein, ein_formatted, org_name, object_id, tax_period, tax_year, part,
            related_name, related_ein, related_city, related_state, primary_activity,
            legal_domicile_state, exempt_code_section, direct_controlling_entity,
            entity_type, total_income, end_of_year_assets, ownership_pct,
            transaction_type, transaction_amount, transaction_method
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        sched_r_rows,
    )
    counts["irs990_schedule_r"] = len(sched_r_rows)

    sched_l_rows = []
    with (irs990_dir / "irs990_schedule_l.csv").open("r", encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            sched_l_rows.append(
                (
                    r["ein"],
                    r["ein_formatted"],
                    r["org_name"],
                    r["object_id"],
                    r["tax_period"],
                    to_int(r["tax_year"]),
                    r["part"],
                    r["person_or_entity_name"],
                    r["relationship"],
                    r["purpose_or_desc"],
                    to_int(r["amount"]),
                    to_int(r["balance_due"]),
                    to_int(r["original_principal"]),
                    to_bool_int(r["default_ind"]),
                    to_bool_int(r["approved_by_board_ind"]),
                    to_bool_int(r["written_agreement_ind"]),
                    to_bool_int(r["sharing_revenues_ind"]),
                )
            )
    conn.executemany(
        """
        INSERT INTO irs990_schedule_l (
            ein, ein_formatted, org_name, object_id, tax_period, tax_year, part,
            person_or_entity_name, relationship, purpose_or_desc, amount,
            balance_due, original_principal, default_ind, approved_by_board_ind,
            written_agreement_ind, sharing_revenues_ind
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        sched_l_rows,
    )
    counts["irs990_schedule_l"] = len(sched_l_rows)

    return counts


def load_inspections(conn: sqlite3.Connection, inspections_dir: Path) -> dict[str, int]:
    lic_count = 0
    match_count = 0
    cit_count = 0
    lic_agency_map: dict[str, str] = {}

    for bucket in INSPECTION_BUCKETS:
        bdir = inspections_dir / bucket
        if not bdir.exists():
            continue

        lic_rows = []
        with (bdir / "licenses.jsonl").open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                lk = make_license_key(r)
                ag = r.get("agency") or ""
                lic_agency_map[lk] = ag
                addr = r.get("address") or r.get("address_full") or r.get("street") or ""
                lic_rows.append(
                    (
                        lk,
                        bucket,
                        r.get("state") or "",
                        ag,
                        str(r.get("license_number") or ""),
                        str(r.get("secondary_id") or ""),
                        r.get("facility_name") or "",
                        r.get("licensee_or_operator") or r.get("licensee_name") or "",
                        r.get("administrator_name") or r.get("executive_director") or "",
                        r.get("facility_type") or r.get("program_type") or "",
                        r.get("program_category") or "",
                        r.get("license_status") or r.get("status") or "",
                        addr,
                        r.get("city") or "",
                        str(r.get("zip") or r.get("zip_code") or ""),
                        r.get("county") or "",
                        str(r.get("phone") or ""),
                        to_int(r.get("capacity") if "capacity" in r else r.get("bed_capacity")),
                        r.get("ages_or_population") or "",
                        r.get("initial_license_date") or "",
                        r.get("closed_or_expiration_date") or r.get("license_exp_date") or "",
                        str(r.get("corrective_action") or ""),
                        str(r.get("adverse_action") or ""),
                        str(r.get("conditions_on_permit") or ""),
                        to_int(r.get("total_inspections") if "total_inspections" in r else r.get("report_count")),
                        to_int(r.get("total_citations") if "total_citations" in r else r.get("citation_count")),
                        to_int(r.get("severe_citations") if "severe_citations" in r else r.get("severe_citation_count")),
                        r.get("source_dataset") or "",
                        r.get("source_url") or "",
                    )
                )
        conn.executemany(
            """
            INSERT INTO state_licenses (
                license_key, bucket, state, agency, license_number, secondary_id,
                facility_name, licensee_or_operator, administrator_name, facility_type,
                program_category, license_status, address, city, zip, county, phone,
                capacity, ages_or_population, initial_license_date,
                closed_or_expiration_date, corrective_action, adverse_action,
                conditions_on_permit, total_inspections, total_citations,
                severe_citations, source_dataset, source_url
            ) VALUES (
                ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
            )
            """,
            lic_rows,
        )
        lic_count += len(lic_rows)

        match_rows = []
        with (bdir / "facility_matches.jsonl").open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                lk = make_license_key(r)
                match_rows.append(
                    (
                        int(r["facility_id"]),
                        lk,
                        bucket,
                        r.get("state") or r.get("facility_state") or "",
                        r.get("agency") or lic_agency_map.get(lk, ""),
                        str(r.get("license_number") or ""),
                        r.get("license_facility_name") or r.get("licensed_facility_name") or "",
                        r.get("confidence_tier") or r.get("match_tier") or "",
                        float(r.get("match_score") or 0.0),
                        r.get("match_basis") or r.get("match_reason") or "",
                        1 if r.get("is_best_match_for_facility") else 0,
                        r.get("source_dataset") or "",
                    )
                )
        conn.executemany(
            """
            INSERT INTO facility_license_matches (
                facility_id, license_key, bucket, state, agency, license_number,
                license_facility_name, confidence_tier, match_score, match_basis,
                is_best_match_for_facility, source_dataset
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            match_rows,
        )
        match_count += len(match_rows)

        cit_batch = []
        with (bdir / "citations.jsonl").open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                lk = make_license_key(r)
                norm_flags = normalize_flags(r.get("flags") or r.get("category_flags"))
                flag_set = set(norm_flags)
                corr_status = r.get("correction_status")
                if corr_status is None and "corrected_at_inspection" in r:
                    v = r.get("corrected_at_inspection")
                    corr_status = "" if v is None else str(v)
                cit_batch.append(
                    (
                        str(r["citation_id"]),
                        lk,
                        bucket,
                        r.get("state") or "",
                        r.get("agency") or lic_agency_map.get(lk, ""),
                        str(r.get("license_number") or ""),
                        r.get("facility_name") or "",
                        r.get("record_type") or "",
                        str(r.get("activity_id") or r.get("report_id") or ""),
                        r.get("activity_type") or r.get("inspection_type") or "",
                        r.get("citation_date") or r.get("inspection_date") or "",
                        str(r.get("citation_code") or ""),
                        r.get("citation_title") or "",
                        str(r.get("severity") or ""),
                        r.get("enforcement_action") or "",
                        r.get("description") or r.get("violation_description") or "",
                        str(corr_status or ""),
                        r.get("corrected_date") or r.get("correction_date") or "",
                        to_float(
                            r.get("penalty_amount_usd")
                            if "penalty_amount_usd" in r
                            else r.get("fine_amount")
                        ),
                        1 if r.get("is_severe") else 0,
                        json.dumps(norm_flags, ensure_ascii=False),
                        *(1 if fl in flag_set else 0 for fl in CANONICAL_FLAGS),
                        r.get("source_dataset") or "",
                        r.get("source_url") or "",
                    )
                )
                if len(cit_batch) >= 5000:
                    _insert_citations(conn, cit_batch)
                    cit_count += len(cit_batch)
                    cit_batch.clear()
        if cit_batch:
            _insert_citations(conn, cit_batch)
            cit_count += len(cit_batch)
            cit_batch.clear()

    return {
        "state_licenses": lic_count,
        "facility_license_matches": match_count,
        "inspection_citations": cit_count,
    }


def _insert_citations(conn: sqlite3.Connection, rows: list[tuple[Any, ...]]) -> None:
    conn.executemany(
        """
        INSERT INTO inspection_citations (
            citation_id, license_key, bucket, state, agency, license_number,
            facility_name, record_type, activity_id, activity_type, citation_date,
            citation_code, citation_title, severity, enforcement_action, description,
            correction_status, correction_date, penalty_amount_usd, is_severe,
            flags_json,
            flag_abuse, flag_neglect, flag_sexual, flag_restraint, flag_seclusion,
            flag_isolation, flag_death, flag_suicide, flag_injury, flag_medical,
            flag_runaway, flag_supervision, flag_revocation_suspension,
            flag_background_check, flag_law_enforcement_arrest, flag_staff_exclusion,
            source_dataset, source_url
        ) VALUES (
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?,
            ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?
        )
        """,
        rows,
    )


def load_courts_and_oig(conn: sqlite3.Connection, courts_dir: Path) -> dict[str, int]:
    court_rows: list[tuple[Any, ...]] = []
    court_link_rows: list[tuple[Any, ...]] = []
    oig_rows: list[tuple[Any, ...]] = []
    oig_link_rows: list[tuple[Any, ...]] = []

    cases_path = courts_dir / "court_cases.jsonl"
    if cases_path.exists():
        seen_links: set[tuple[int, str]] = set()
        with cases_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                cid = str(r["case_id"])
                fids = [int(x) for x in (r.get("facility_ids") or [])]
                mtier = r.get("match_tier") or ""
                court_rows.append(
                    (
                        cid,
                        r.get("case_category") or r.get("classification") or "",
                        1 if r.get("is_criminal") else 0,
                        1 if r.get("death_related") else 0,
                        r.get("case_name") or "",
                        r.get("operator_name") or "",
                        r.get("state") or "",
                        r.get("jurisdiction") or "",
                        r.get("court") or "",
                        str(r.get("docket_number") or ""),
                        r.get("date_filed") or "",
                        r.get("status") or "",
                        r.get("outcome") or "",
                        json.dumps(r.get("claims") or [], ensure_ascii=False),
                        r.get("summary") or "",
                        r.get("source_name") or "",
                        r.get("source_url") or "",
                        json.dumps(r.get("additional_urls") or [], ensure_ascii=False),
                        mtier,
                        r.get("match_basis") or "",
                        json.dumps(fids, ensure_ascii=False),
                        json.dumps(r.get("facility_names") or [], ensure_ascii=False),
                    )
                )
                for fid in fids:
                    if (fid, cid) not in seen_links:
                        seen_links.add((fid, cid))
                        court_link_rows.append((fid, cid, mtier))

    conn.executemany(
        """
        INSERT INTO court_cases (
            case_id, classification, is_criminal, death_related, case_name,
            operator_name, state, jurisdiction, court, docket_number, date_filed,
            status, outcome, claims_json, summary, source_name, source_url,
            additional_urls_json, match_tier, match_basis, facility_ids_json,
            facility_names_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        court_rows,
    )
    conn.executemany(
        "INSERT INTO facility_court_matches (facility_id, case_id, match_tier) VALUES (?, ?, ?)",
        court_link_rows,
    )

    oig_path = courts_dir / "oig_exclusions.jsonl"
    if oig_path.exists():
        seen_oig_links: set[tuple[int, str]] = set()
        with oig_path.open("r", encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                r = json.loads(line)
                eid = str(r["exclusion_id"])
                fids = [int(x) for x in (r.get("facility_ids") or [])]
                mtier = r.get("match_tier") or ""
                summary = r.get("verification_note") or r.get("match_basis") or ""
                oig_rows.append(
                    (
                        eid,
                        r.get("exclusion_category") or r.get("classification") or "",
                        r.get("excl_type") or "",
                        r.get("excl_type_desc") or "",
                        r.get("excl_date") or "",
                        r.get("rein_date") or "",
                        1 if r.get("is_reinstated") else 0,
                        r.get("entity_type") or "",
                        1 if r.get("linked_to_kop_facility") else 0,
                        str(r.get("npi") or ""),
                        str(r.get("matched_npi_2") or ""),
                        r.get("person_name") or "",
                        r.get("business_name") or "",
                        r.get("general_category") or "",
                        r.get("specialty") or "",
                        r.get("city") or "",
                        r.get("state") or "",
                        str(r.get("zip") or ""),
                        mtier,
                        r.get("match_basis") or "",
                        summary,
                        r.get("source_url") or "",
                        json.dumps(fids, ensure_ascii=False),
                        json.dumps(r.get("facility_names") or [], ensure_ascii=False),
                    )
                )
                for fid in fids:
                    if (fid, eid) not in seen_oig_links:
                        seen_oig_links.add((fid, eid))
                        oig_link_rows.append((fid, eid, mtier))

    conn.executemany(
        """
        INSERT INTO oig_exclusions (
            exclusion_id, classification, excl_type, excl_type_desc, excl_date,
            reinstate_date, is_reinstated, entity_type, linked_to_kop_facility,
            npi, matched_npi_2, person_name, business_name, general_category,
            specialty, city, state, zip, match_tier, match_basis, summary,
            source_url, facility_ids_json, facility_names_json
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        oig_rows,
    )
    conn.executemany(
        "INSERT INTO facility_oig_matches (facility_id, exclusion_id, match_tier) VALUES (?, ?, ?)",
        oig_link_rows,
    )

    return {
        "court_cases": len(court_rows),
        "facility_court_matches": len(court_link_rows),
        "oig_exclusions": len(oig_rows),
        "facility_oig_matches": len(oig_link_rows),
    }


def build_database(
    facilities_path: Path,
    nppes_dir: Path,
    irs990_dir: Path,
    inspections_dir: Path,
    courts_dir: Path,
    db_path: Path,
) -> dict[str, int]:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = db_path.with_suffix(".sqlite.tmp")
    if tmp_path.exists():
        tmp_path.unlink()

    conn = sqlite3.connect(str(tmp_path))
    try:
        conn.execute("PRAGMA journal_mode = OFF;")
        conn.execute("PRAGMA synchronous = OFF;")
        conn.executescript(SCHEMA_SQL)

        with conn:
            meta = load_facilities(conn, facilities_path)
            nppes_orgs_n, nppes_matches_n = load_nppes(conn, nppes_dir)
            irs_counts = load_irs990(conn, irs990_dir)
            insp_counts = load_inspections(conn, inspections_dir)
            court_counts = load_courts_and_oig(conn, courts_dir)

            fk_errors = conn.execute("PRAGMA foreign_key_check;").fetchall()
            if fk_errors:
                raise RuntimeError(f"Foreign key violations found: {fk_errors[:5]}")

            fac_count = conn.execute("SELECT COUNT(*) FROM facilities").fetchone()[0]
            table_counts = {
                "facilities": fac_count,
                "nppes_records": nppes_orgs_n,
                "facility_nppes_matches": nppes_matches_n,
                **irs_counts,
                **insp_counts,
                **court_counts,
            }

            now_utc = datetime.now(timezone.utc).isoformat()
            meta_rows = [
                ("built_at_utc", now_utc),
                ("facilities_source", str(facilities_path)),
                ("facilities_generated_at", str(meta.get("generated_at", ""))),
                ("nppes_dir", str(nppes_dir)),
                ("irs990_dir", str(irs990_dir)),
                ("inspections_dir", str(inspections_dir)),
                ("courts_dir", str(courts_dir)),
            ] + [(f"count_{k}", str(v)) for k, v in table_counts.items()]
            conn.executemany(
                "INSERT INTO build_metadata (key, value) VALUES (?, ?)", meta_rows
            )

        conn.execute("ANALYZE;")
        conn.execute("VACUUM;")
    finally:
        conn.close()

    os.replace(tmp_path, db_path)
    return table_counts


def collect_portal_audit(inspections_dir: Path) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    seen_urls: set[str] = set()

    for bucket, st in (("ca", "CA"), ("tx", "TX")):
        sp = inspections_dir / bucket / "summary.json"
        if not sp.exists():
            continue
        d = json.loads(sp.read_text(encoding="utf-8"))
        for src in d.get("open_sources") or []:
            url = src.get("url") or ""
            if url in seen_urls:
                continue
            seen_urls.add(url)
            rows.append(
                {
                    "state": st,
                    "portal": src.get("name") or "",
                    "status": "open",
                    "url": url,
                    "notes": f"Harvested ({fmt_int(src.get('records_fetched') or src.get('enforcement_actions_kept') or src.get('admin_rows_parsed'))} rows)"
                    if (src.get("records_fetched") or src.get("enforcement_actions_kept") or src.get("admin_rows_parsed"))
                    else "Open public feed harvested",
                }
            )
        for blk in d.get("blocked_or_limited_endpoints") or []:
            url = blk.get("url") or ""
            if url in seen_urls:
                continue
            seen_urls.add(url)
            rows.append(
                {
                    "state": st,
                    "portal": blk.get("name") or url,
                    "status": blk.get("status") or "blocked",
                    "url": url,
                    "notes": blk.get("note") or "",
                }
            )

    for bucket in ("ut", "other"):
        sp = inspections_dir / bucket / "summary.json"
        if not sp.exists():
            continue
        d = json.loads(sp.read_text(encoding="utf-8"))
        for ps in d.get("portal_status") or []:
            url = ps.get("url") or ""
            if url in seen_urls:
                continue
            seen_urls.add(url)
            rows.append(
                {
                    "state": ps.get("state") or "",
                    "portal": ps.get("agency_portal") or "",
                    "status": ps.get("access_status") or "",
                    "url": url,
                    "notes": ps.get("notes") or "",
                }
            )

    rows.sort(key=lambda r: (r["state"], 0 if r["status"] == "open" else 1, r["portal"]))
    return rows


def generate_coverage_report(
    db_path: Path,
    inspections_dir: Path,
    report_path: Path,
) -> None:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row

    def q(sql: str) -> list[dict[str, Any]]:
        return [dict(r) for r in conn.execute(sql).fetchall()]

    db_size_mb = db_path.stat().st_size / (1024 * 1024)

    table_order = [
        ("facilities", "Source US youth residential facilities from Kids Over Profits"),
        ("nppes_records", "CMS NPPES NPI-2 organizations (youth RTC universe and matched non-RTC NPIs)"),
        ("facility_nppes_matches", "Scored facility-to-NPI links with confidence tiers"),
        ("irs990_orgs", "Matched nonprofit organizations from ProPublica and IRS EO BMF"),
        ("facility_990_matches", "Scored facility-to-EIN links with confidence tiers"),
        ("irs990_filings", "Historical Form 990 filings enriched with parsed XML Part VIII and IX totals"),
        ("irs990_people", "Parsed Form 990 Part VII and Schedule J officers, directors, and key staff"),
        ("irs990_schedule_r", "Parsed Schedule R related entities and Part V intercompany transactions"),
        ("irs990_schedule_l", "Parsed Schedule L insider loans, grants, and business transactions"),
        ("state_licenses", "Harvested state youth residential licenses across 29 US states"),
        ("facility_license_matches", "Scored facility-to-state-license links"),
        ("inspection_citations", "Verbatim state deficiency citations, AB 388 summaries, and enforcement actions"),
        ("court_cases", "Verified federal and state criminal prosecutions and civil abuse/FCA lawsuits"),
        ("facility_court_matches", "Facility-to-court-case foreign-key links"),
        ("oig_exclusions", "Verified HHS OIG LEIE exclusions linked to officials and youth-RTC NPIs"),
        ("facility_oig_matches", "Facility-to-OIG-exclusion foreign-key links"),
    ]
    table_counts = {
        t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t, _ in table_order
    }

    court_by_cat = q(
        """
        SELECT cc.classification, COUNT(DISTINCT cc.case_id) AS cases,
          COUNT(DISTINCT fc.facility_id) AS linked_facilities,
          COUNT(DISTINCT CASE WHEN f.deaths > 0 THEN fc.facility_id END) AS death_facilities
        FROM court_cases cc
        LEFT JOIN facility_court_matches fc ON fc.case_id = cc.case_id
        LEFT JOIN facilities f ON f.id = fc.facility_id
        GROUP BY cc.classification
        ORDER BY MAX(cc.is_criminal) DESC, cases DESC
        """
    )

    court_ov = q(
        """
        WITH sev_facs AS (
          SELECT DISTINCT fl.facility_id
          FROM facility_license_matches fl
          JOIN inspection_citations ic ON ic.license_key = fl.license_key
          WHERE ic.is_severe = 1
        )
        SELECT
          (SELECT COUNT(*) FROM court_cases) AS total_cases,
          (SELECT COUNT(*) FROM court_cases WHERE is_criminal = 1) AS criminal_cases,
          (SELECT COUNT(*) FROM court_cases WHERE is_criminal = 0) AS civil_cases,
          (SELECT COUNT(DISTINCT facility_id) FROM facility_court_matches) AS fac_any_court,
          (SELECT COUNT(DISTINCT fc.facility_id) FROM facility_court_matches fc
             JOIN court_cases cc ON cc.case_id = fc.case_id WHERE cc.is_criminal = 1) AS fac_any_criminal,
          (SELECT COUNT(DISTINCT fc.facility_id) FROM facility_court_matches fc
             JOIN facilities f ON f.id = fc.facility_id WHERE f.deaths > 0) AS death_fac_any_court,
          (SELECT COUNT(DISTINCT fc.facility_id) FROM facility_court_matches fc
             JOIN court_cases cc ON cc.case_id = fc.case_id
             JOIN facilities f ON f.id = fc.facility_id WHERE f.deaths > 0 AND cc.is_criminal = 1) AS death_fac_criminal,
          (SELECT COUNT(DISTINCT fc.facility_id) FROM facility_court_matches fc
             JOIN court_cases cc ON cc.case_id = fc.case_id
             JOIN facilities f ON f.id = fc.facility_id WHERE f.deaths > 0 AND cc.is_criminal = 1 AND cc.death_related = 1) AS death_fac_death_criminal,
          (SELECT COUNT(*) FROM sev_facs) AS severe_cited_facs,
          (SELECT COUNT(DISTINCT fc.facility_id) FROM facility_court_matches fc
             JOIN sev_facs sf ON sf.facility_id = fc.facility_id) AS sev_fac_any_court,
          (SELECT COUNT(DISTINCT fc.facility_id) FROM facility_court_matches fc
             JOIN court_cases cc ON cc.case_id = fc.case_id
             JOIN sev_facs sf ON sf.facility_id = fc.facility_id WHERE cc.is_criminal = 1) AS sev_fac_criminal,
          (SELECT COUNT(*) FROM oig_exclusions) AS oig_total,
          (SELECT COUNT(*) FROM oig_exclusions WHERE linked_to_kop_facility = 1) AS oig_linked_kop,
          (SELECT COUNT(*) FROM oig_exclusions WHERE excl_type = '1128a2') AS oig_abuse_1128a2
        """
    )[0]

    ov = q(
        """
        WITH flags AS (
          SELECT f.id, f.status, f.deaths,
            EXISTS(SELECT 1 FROM facility_nppes_matches fn WHERE fn.facility_id = f.id) AS has_nppes,
            EXISTS(SELECT 1 FROM facility_990_matches f9 WHERE f9.facility_id = f.id) AS has_990,
            EXISTS(SELECT 1 FROM facility_license_matches fl WHERE fl.facility_id = f.id) AS has_lic,
            EXISTS(
              SELECT 1 FROM facility_license_matches fl
              JOIN inspection_citations ic ON ic.license_key = fl.license_key
              WHERE fl.facility_id = f.id
            ) AS has_cit
          FROM facilities f
        )
        SELECT
          COUNT(*) AS total_facilities,
          SUM(deaths) AS total_deaths,
          SUM(CASE WHEN deaths > 0 THEN 1 ELSE 0 END) AS death_facilities,
          SUM(has_nppes) AS nppes_matched,
          SUM(has_990) AS irs990_matched,
          SUM(has_lic) AS license_matched,
          SUM(has_cit) AS citation_matched,
          SUM(CASE WHEN has_nppes AND has_990 THEN 1 ELSE 0 END) AS both_fed_matched,
          SUM(CASE WHEN has_nppes AND NOT has_990 THEN 1 ELSE 0 END) AS nppes_only_fed,
          SUM(CASE WHEN NOT has_nppes AND has_990 THEN 1 ELSE 0 END) AS irs990_only_fed,
          SUM(CASE WHEN has_nppes OR has_990 THEN 1 ELSE 0 END) AS any_fed_matched,
          SUM(CASE WHEN NOT has_nppes AND NOT has_990 THEN 1 ELSE 0 END) AS neither_fed_matched,
          SUM(CASE WHEN has_nppes OR has_990 OR has_lic THEN 1 ELSE 0 END) AS any_record_matched,
          SUM(CASE WHEN NOT has_nppes AND NOT has_990 AND NOT has_lic THEN 1 ELSE 0 END) AS unmatched_all,
          SUM(CASE WHEN deaths > 0 AND has_nppes THEN 1 ELSE 0 END) AS death_fac_nppes,
          SUM(CASE WHEN deaths > 0 AND has_990 THEN 1 ELSE 0 END) AS death_fac_990,
          SUM(CASE WHEN deaths > 0 AND has_lic THEN 1 ELSE 0 END) AS death_fac_lic,
          SUM(CASE WHEN deaths > 0 AND has_cit THEN 1 ELSE 0 END) AS death_fac_cit,
          SUM(CASE WHEN deaths > 0 AND has_nppes AND has_990 THEN 1 ELSE 0 END) AS death_fac_both_fed,
          SUM(CASE WHEN deaths > 0 AND has_nppes AND NOT has_990 THEN 1 ELSE 0 END) AS death_fac_nppes_only,
          SUM(CASE WHEN deaths > 0 AND NOT has_nppes AND has_990 THEN 1 ELSE 0 END) AS death_fac_990_only,
          SUM(CASE WHEN deaths > 0 AND (has_nppes OR has_990) THEN 1 ELSE 0 END) AS death_fac_any_fed,
          SUM(CASE WHEN deaths > 0 AND NOT has_nppes AND NOT has_990 THEN 1 ELSE 0 END) AS death_fac_neither_fed,
          SUM(CASE WHEN deaths > 0 AND (has_nppes OR has_990 OR has_lic) THEN 1 ELSE 0 END) AS death_fac_any_record,
          SUM(CASE WHEN deaths > 0 AND has_nppes THEN deaths ELSE 0 END) AS deaths_nppes,
          SUM(CASE WHEN deaths > 0 AND has_990 THEN deaths ELSE 0 END) AS deaths_990,
          SUM(CASE WHEN deaths > 0 AND has_lic THEN deaths ELSE 0 END) AS deaths_lic,
          SUM(CASE WHEN deaths > 0 AND has_nppes AND has_990 THEN deaths ELSE 0 END) AS deaths_both_fed,
          SUM(CASE WHEN deaths > 0 AND has_nppes AND NOT has_990 THEN deaths ELSE 0 END) AS deaths_nppes_only,
          SUM(CASE WHEN deaths > 0 AND NOT has_nppes AND has_990 THEN deaths ELSE 0 END) AS deaths_990_only,
          SUM(CASE WHEN deaths > 0 AND (has_nppes OR has_990) THEN deaths ELSE 0 END) AS deaths_any_fed,
          SUM(CASE WHEN deaths > 0 AND NOT has_nppes AND NOT has_990 THEN deaths ELSE 0 END) AS deaths_neither_fed,
          SUM(CASE WHEN deaths > 0 AND (has_nppes OR has_990 OR has_lic) THEN deaths ELSE 0 END) AS deaths_any_record
        FROM flags
        """
    )[0]

    unique_matched_npis = conn.execute(
        "SELECT COUNT(DISTINCT npi) FROM facility_nppes_matches"
    ).fetchone()[0]
    eins_with_xml = conn.execute(
        "SELECT COUNT(*) FROM irs990_orgs WHERE xml_filings_parsed_count > 0"
    ).fetchone()[0]
    total_xml_parsed = conn.execute(
        "SELECT COALESCE(SUM(xml_filings_parsed_count), 0) FROM irs990_orgs"
    ).fetchone()[0]
    total_latest_rev = conn.execute(
        "SELECT COALESCE(SUM(latest_totrevenue), 0) FROM irs990_orgs WHERE latest_totrevenue IS NOT NULL"
    ).fetchone()[0]

    insp_totals = q(
        """
        WITH linked_cits AS (
          SELECT DISTINCT ic.citation_id, ic.is_severe
          FROM inspection_citations ic
          JOIN facility_license_matches fl ON fl.license_key = ic.license_key
        )
        SELECT
          (SELECT COUNT(DISTINCT state) FROM state_licenses) AS states_covered,
          (SELECT COUNT(*) FROM inspection_citations) AS total_citations,
          (SELECT SUM(is_severe) FROM inspection_citations) AS severe_citations,
          (SELECT COUNT(*) FROM linked_cits) AS linked_citations,
          (SELECT COALESCE(SUM(is_severe), 0) FROM linked_cits) AS linked_severe_citations
        """
    )[0]

    status_rows = q(
        """
        WITH flags AS (
          SELECT f.id, f.status,
            EXISTS(SELECT 1 FROM facility_nppes_matches fn WHERE fn.facility_id = f.id) AS has_nppes,
            EXISTS(SELECT 1 FROM facility_990_matches f9 WHERE f9.facility_id = f.id) AS has_990,
            EXISTS(SELECT 1 FROM facility_license_matches fl WHERE fl.facility_id = f.id) AS has_lic
          FROM facilities f
        )
        SELECT status, COUNT(*) AS total, SUM(has_nppes) AS nppes, SUM(has_990) AS irs990,
          SUM(has_lic) AS state_lic,
          SUM(CASE WHEN has_nppes OR has_990 OR has_lic THEN 1 ELSE 0 END) AS any_match
        FROM flags GROUP BY status ORDER BY total DESC
        """
    )

    state_rows = q(
        """
        WITH flags AS (
          SELECT f.id, f.state, f.deaths,
            EXISTS(SELECT 1 FROM facility_nppes_matches fn WHERE fn.facility_id = f.id) AS has_nppes,
            EXISTS(SELECT 1 FROM facility_990_matches f9 WHERE f9.facility_id = f.id) AS has_990,
            EXISTS(SELECT 1 FROM facility_license_matches fl WHERE fl.facility_id = f.id) AS has_lic
          FROM facilities f
        )
        SELECT state, COUNT(*) AS total, SUM(has_nppes) AS nppes, SUM(has_990) AS irs990,
          SUM(has_lic) AS state_lic,
          SUM(CASE WHEN has_nppes OR has_990 OR has_lic THEN 1 ELSE 0 END) AS any_match,
          SUM(CASE WHEN deaths > 0 THEN 1 ELSE 0 END) AS death_facs,
          SUM(deaths) AS total_deaths,
          SUM(CASE WHEN deaths > 0 AND (has_nppes OR has_990 OR has_lic) THEN 1 ELSE 0 END) AS linked_death_facs
        FROM flags GROUP BY state ORDER BY total DESC LIMIT 12
        """
    )

    nppes_tiers = q(
        """
        WITH best AS (
          SELECT facility_id, confidence_tier,
            ROW_NUMBER() OVER (PARTITION BY facility_id ORDER BY CASE confidence_tier
              WHEN 'exact_address_state' THEN 1
              WHEN 'exact_name_city' THEN 2
              WHEN 'exact_name_state' THEN 3
              WHEN 'fuzzy_high' THEN 4
              WHEN 'operator_state' THEN 5
              ELSE 9 END, match_score DESC) AS rn
          FROM facility_nppes_matches
        ),
        best_cnt AS (
          SELECT confidence_tier, COUNT(*) AS best_facilities FROM best WHERE rn = 1 GROUP BY confidence_tier
        ),
        pair_cnt AS (
          SELECT confidence_tier, COUNT(*) AS pairs, COUNT(DISTINCT npi) AS unique_npis
          FROM facility_nppes_matches GROUP BY confidence_tier
        )
        SELECT p.confidence_tier, p.pairs, COALESCE(b.best_facilities, 0) AS best_facilities, p.unique_npis
        FROM pair_cnt p
        LEFT JOIN best_cnt b ON b.confidence_tier = p.confidence_tier
        ORDER BY CASE p.confidence_tier
          WHEN 'exact_address_state' THEN 1
          WHEN 'exact_name_city' THEN 2
          WHEN 'exact_name_state' THEN 3
          WHEN 'fuzzy_high' THEN 4
          WHEN 'operator_state' THEN 5
          ELSE 9 END
        """
    )

    irs_tiers = q(
        """
        WITH best AS (
          SELECT facility_id, confidence_tier,
            ROW_NUMBER() OVER (PARTITION BY facility_id ORDER BY CASE confidence_tier
              WHEN 'exact_name_city' THEN 1
              WHEN 'exact_name_state' THEN 2
              WHEN 'fuzzy_high' THEN 3
              WHEN 'operator_name_match' THEN 4
              ELSE 9 END, match_score DESC) AS rn
          FROM facility_990_matches
        ),
        best_cnt AS (
          SELECT confidence_tier, COUNT(*) AS best_facilities FROM best WHERE rn = 1 GROUP BY confidence_tier
        ),
        pair_cnt AS (
          SELECT confidence_tier, COUNT(*) AS pairs, COUNT(DISTINCT ein) AS unique_eins
          FROM facility_990_matches GROUP BY confidence_tier
        )
        SELECT p.confidence_tier, p.pairs, COALESCE(b.best_facilities, 0) AS best_facilities, p.unique_eins
        FROM pair_cnt p
        LEFT JOIN best_cnt b ON b.confidence_tier = p.confidence_tier
        ORDER BY CASE p.confidence_tier
          WHEN 'exact_name_city' THEN 1
          WHEN 'exact_name_state' THEN 2
          WHEN 'fuzzy_high' THEN 3
          WHEN 'operator_name_match' THEN 4
          ELSE 9 END
        """
    )

    irs_sources = q(
        """
        SELECT match_source, COUNT(*) AS pairs, COUNT(DISTINCT facility_id) AS facilities,
          COUNT(DISTINCT ein) AS unique_eins
        FROM facility_990_matches
        GROUP BY match_source
        ORDER BY pairs DESC
        """
    )

    insp_per_state = q(
        """
        WITH fac_st AS (
          SELECT state, COUNT(*) AS map_facilities,
            SUM(CASE WHEN deaths > 0 THEN 1 ELSE 0 END) AS map_death_facs
          FROM facilities GROUP BY state
        ),
        lic_st AS (
          SELECT state, COUNT(*) AS licenses FROM state_licenses GROUP BY state
        ),
        mat_st AS (
          SELECT fl.state, COUNT(DISTINCT fl.facility_id) AS matched_facs,
            COUNT(DISTINCT CASE WHEN f.deaths > 0 THEN fl.facility_id END) AS matched_death_facs
          FROM facility_license_matches fl
          JOIN facilities f ON f.id = fl.facility_id
          GROUP BY fl.state
        ),
        cit_st AS (
          SELECT state, COUNT(*) AS citations, SUM(is_severe) AS severe_citations
          FROM inspection_citations GROUP BY state
        ),
        linked_cit_st AS (
          SELECT state, COUNT(*) AS linked_citations, SUM(is_severe) AS linked_severe
          FROM (
            SELECT DISTINCT ic.state, ic.citation_id, ic.is_severe
            FROM inspection_citations ic
            JOIN facility_license_matches fl ON fl.license_key = ic.license_key
          )
          GROUP BY state
        )
        SELECT l.state, COALESCE(fs.map_facilities, 0) AS map_facilities, l.licenses,
          COALESCE(m.matched_facs, 0) AS matched_facs,
          COALESCE(m.matched_death_facs, 0) AS matched_death_facs,
          COALESCE(c.citations, 0) AS citations,
          COALESCE(c.severe_citations, 0) AS severe_citations,
          COALESCE(lc.linked_citations, 0) AS linked_citations,
          COALESCE(lc.linked_severe, 0) AS linked_severe
        FROM lic_st l
        LEFT JOIN fac_st fs ON fs.state = l.state
        LEFT JOIN mat_st m ON m.state = l.state
        LEFT JOIN cit_st c ON c.state = l.state
        LEFT JOIN linked_cit_st lc ON lc.state = l.state
        ORDER BY citations DESC, licenses DESC, l.state ASC
        """
    )

    flag_selects = ", ".join(f"SUM(flag_{fl}) AS f_{fl}" for fl in CANONICAL_FLAGS)
    all_flag_row = q(f"SELECT {flag_selects} FROM inspection_citations")[0]
    linked_flag_row = q(
        f"""
        WITH linked AS (
          SELECT DISTINCT ic.citation_id, {", ".join(f"ic.flag_{fl}" for fl in CANONICAL_FLAGS)}
          FROM inspection_citations ic
          JOIN facility_license_matches fl ON fl.license_key = ic.license_key
        )
        SELECT {flag_selects} FROM linked
        """
    )[0]

    top_cited_facilities = q(
        """
        WITH fac_cits AS (
          SELECT fl.facility_id,
            COUNT(DISTINCT fl.license_key) AS matched_licenses,
            COUNT(DISTINCT ic.citation_id) AS citations,
            COUNT(DISTINCT CASE WHEN ic.is_severe = 1 THEN ic.citation_id END) AS severe_citations,
            COUNT(DISTINCT CASE WHEN ic.flag_abuse = 1 THEN ic.citation_id END) AS abuse_cits,
            COUNT(DISTINCT CASE WHEN ic.flag_restraint = 1 THEN ic.citation_id END) AS restraint_cits,
            COUNT(DISTINCT CASE WHEN ic.flag_death = 1 THEN ic.citation_id END) AS death_flag_cits,
            COUNT(DISTINCT CASE WHEN ic.flag_revocation_suspension = 1 THEN ic.citation_id END) AS rev_cits
          FROM facility_license_matches fl
          JOIN inspection_citations ic ON ic.license_key = fl.license_key
          GROUP BY fl.facility_id
        ),
        best_nppes AS (
          SELECT facility_id, npi,
            ROW_NUMBER() OVER (PARTITION BY facility_id ORDER BY is_best_match_for_facility DESC, match_score DESC) AS rn
          FROM facility_nppes_matches
        ),
        best_990 AS (
          SELECT facility_id, ein_formatted,
            ROW_NUMBER() OVER (PARTITION BY facility_id ORDER BY match_score DESC) AS rn
          FROM facility_990_matches
        )
        SELECT f.id, f.name, f.state, f.status, f.deaths,
          fc.matched_licenses, fc.citations, fc.severe_citations,
          fc.abuse_cits, fc.restraint_cits, fc.death_flag_cits, fc.rev_cits,
          bn.npi, b9.ein_formatted
        FROM fac_cits fc
        JOIN facilities f ON f.id = fc.facility_id
        LEFT JOIN best_nppes bn ON bn.facility_id = f.id AND bn.rn = 1
        LEFT JOIN best_990 b9 ON b9.facility_id = f.id AND b9.rn = 1
        ORDER BY fc.severe_citations DESC, fc.citations DESC, f.name ASC
        LIMIT 25
        """
    )

    death_cited_facilities = q(
        """
        WITH fac_cits AS (
          SELECT fl.facility_id,
            COUNT(DISTINCT fl.license_key) AS matched_licenses,
            COUNT(DISTINCT ic.citation_id) AS citations,
            COUNT(DISTINCT CASE WHEN ic.is_severe = 1 THEN ic.citation_id END) AS severe_citations,
            COUNT(DISTINCT CASE WHEN ic.flag_abuse = 1 THEN ic.citation_id END) AS abuse_cits,
            COUNT(DISTINCT CASE WHEN ic.flag_restraint = 1 THEN ic.citation_id END) AS restraint_cits,
            COUNT(DISTINCT CASE WHEN ic.flag_death = 1 THEN ic.citation_id END) AS death_flag_cits,
            COUNT(DISTINCT CASE WHEN ic.flag_revocation_suspension = 1 THEN ic.citation_id END) AS rev_cits
          FROM facility_license_matches fl
          LEFT JOIN inspection_citations ic ON ic.license_key = fl.license_key
          GROUP BY fl.facility_id
        )
        SELECT f.id, f.name, f.state, f.status, f.deaths,
          fc.matched_licenses, fc.citations, fc.severe_citations,
          fc.abuse_cits, fc.restraint_cits, fc.death_flag_cits, fc.rev_cits
        FROM fac_cits fc
        JOIN facilities f ON f.id = fc.facility_id
        WHERE f.deaths > 0
        ORDER BY fc.severe_citations DESC, fc.citations DESC, f.deaths DESC, f.name ASC
        LIMIT 20
        """
    )

    death_top = q(
        """
        WITH latest_exec AS (
          SELECT p.ein, p.person_name, p.title, p.total_comp, p.tax_year,
            ROW_NUMBER() OVER (PARTITION BY p.ein ORDER BY p.tax_year DESC, p.total_comp DESC) AS rn
          FROM irs990_people p
          WHERE p.total_comp IS NOT NULL AND p.total_comp > 0
        ),
        best_nppes AS (
          SELECT fn.facility_id, fn.npi, fn.npi_legal_name, fn.confidence_tier,
            nr.official_full_name, nr.official_title,
            ROW_NUMBER() OVER (PARTITION BY fn.facility_id ORDER BY fn.is_best_match_for_facility DESC, fn.match_score DESC) AS rn
          FROM facility_nppes_matches fn
          JOIN nppes_records nr ON nr.npi = fn.npi
        ),
        best_990 AS (
          SELECT f9.facility_id, o.ein, o.ein_formatted, o.name AS org_name,
            o.latest_totrevenue, o.latest_tax_prd_yr, f9.confidence_tier, f9.match_source,
            ROW_NUMBER() OVER (PARTITION BY f9.facility_id ORDER BY f9.match_score DESC) AS rn
          FROM facility_990_matches f9
          JOIN irs990_orgs o ON o.ein = f9.ein
        )
        SELECT f.id, f.name, f.state, f.status, f.deaths,
          bn.npi, bn.npi_legal_name, bn.official_full_name, bn.confidence_tier AS nppes_tier,
          b9.ein_formatted, b9.org_name, b9.latest_totrevenue, b9.latest_tax_prd_yr,
          b9.confidence_tier AS irs_tier, b9.match_source,
          le.person_name AS top_exec, le.total_comp AS top_exec_comp
        FROM facilities f
        LEFT JOIN best_nppes bn ON bn.facility_id = f.id AND bn.rn = 1
        LEFT JOIN best_990 b9 ON b9.facility_id = f.id AND b9.rn = 1
        LEFT JOIN latest_exec le ON le.ein = b9.ein AND le.rn = 1
        WHERE f.deaths > 0 AND (bn.npi IS NOT NULL OR b9.ein IS NOT NULL)
        ORDER BY f.deaths DESC, COALESCE(b9.latest_totrevenue, 0) DESC, f.name ASC
        LIMIT 25
        """
    )

    death_nonprofit_top = q(
        """
        WITH latest_exec AS (
          SELECT p.ein, p.person_name, p.title, p.total_comp, p.tax_year,
            ROW_NUMBER() OVER (PARTITION BY p.ein ORDER BY p.tax_year DESC, p.total_comp DESC) AS rn
          FROM irs990_people p
          WHERE p.total_comp IS NOT NULL AND p.total_comp > 0
        ),
        best_nppes AS (
          SELECT fn.facility_id, fn.npi, nr.official_full_name, fn.confidence_tier,
            ROW_NUMBER() OVER (PARTITION BY fn.facility_id ORDER BY fn.is_best_match_for_facility DESC, fn.match_score DESC) AS rn
          FROM facility_nppes_matches fn
          JOIN nppes_records nr ON nr.npi = fn.npi
        )
        SELECT f.id, f.name, f.state, f.status, f.deaths,
          bn.npi, bn.official_full_name,
          o.ein_formatted, o.name AS org_name, o.latest_totrevenue, o.latest_tax_prd_yr,
          f9.confidence_tier AS irs_tier, f9.match_source,
          le.person_name AS top_exec, le.total_comp AS top_exec_comp
        FROM facilities f
        JOIN facility_990_matches f9 ON f9.facility_id = f.id
        JOIN irs990_orgs o ON o.ein = f9.ein
        LEFT JOIN best_nppes bn ON bn.facility_id = f.id AND bn.rn = 1
        LEFT JOIN latest_exec le ON le.ein = o.ein AND le.rn = 1
        WHERE f.deaths > 0 AND o.latest_totrevenue IS NOT NULL AND o.latest_totrevenue > 0
        ORDER BY o.latest_totrevenue DESC, f.deaths DESC
        LIMIT 15
        """
    )

    top_orgs_all = q(
        """
        WITH fac_agg AS (
          SELECT f9.ein, COUNT(DISTINCT f9.facility_id) AS matched_facilities,
            SUM(f.deaths) AS matched_deaths
          FROM facility_990_matches f9
          JOIN facilities f ON f.id = f9.facility_id
          GROUP BY f9.ein
        ),
        latest_f AS (
          SELECT ein, government_grants_amt, employee_cnt,
            ROW_NUMBER() OVER (PARTITION BY ein ORDER BY tax_year DESC, tax_period DESC) AS rn
          FROM irs990_filings
        )
        SELECT o.ein_formatted, o.name, o.state, o.ntee_code, o.latest_tax_prd_yr,
          o.latest_totrevenue, lf.government_grants_amt, lf.employee_cnt,
          fa.matched_facilities, fa.matched_deaths
        FROM irs990_orgs o
        JOIN fac_agg fa ON fa.ein = o.ein
        LEFT JOIN latest_f lf ON lf.ein = o.ein AND lf.rn = 1
        ORDER BY o.latest_totrevenue DESC
        LIMIT 15
        """
    )

    top_orgs_youth = q(
        """
        WITH fac_agg AS (
          SELECT f9.ein, COUNT(DISTINCT f9.facility_id) AS matched_facilities,
            SUM(f.deaths) AS matched_deaths
          FROM facility_990_matches f9
          JOIN facilities f ON f.id = f9.facility_id
          GROUP BY f9.ein
        ),
        latest_f AS (
          SELECT ein, government_grants_amt, employee_cnt,
            ROW_NUMBER() OVER (PARTITION BY ein ORDER BY tax_year DESC, tax_period DESC) AS rn
          FROM irs990_filings
        )
        SELECT o.ein_formatted, o.name, o.state, o.ntee_code, o.latest_tax_prd_yr,
          o.latest_totrevenue, lf.government_grants_amt, lf.employee_cnt,
          fa.matched_facilities, fa.matched_deaths
        FROM irs990_orgs o
        JOIN fac_agg fa ON fa.ein = o.ein
        LEFT JOIN latest_f lf ON lf.ein = o.ein AND lf.rn = 1
        WHERE (o.ntee_code NOT LIKE 'E2%' OR o.ntee_code IS NULL OR o.ntee_code = '')
          AND UPPER(o.name) NOT LIKE '%HOSPITAL%'
          AND UPPER(o.name) NOT LIKE '%HEALTHCARE SYSTEM%'
          AND UPPER(o.name) NOT LIKE '%CENTRA HEALTH%'
          AND UPPER(o.name) NOT LIKE '%AVERA%'
          AND UPPER(o.name) NOT LIKE '%RURAL HEALTH%'
          AND UPPER(o.name) NOT LIKE '%SEA MAR COMMUNITY HEALTH%'
        ORDER BY o.latest_totrevenue DESC
        LIMIT 15
        """
    )

    top_execs_all = q(
        """
        WITH latest_xml AS (
          SELECT ein, MAX(tax_year) AS max_yr FROM irs990_people GROUP BY ein
        ),
        latest_obj AS (
          SELECT p.ein, p.tax_year, MAX(p.object_id) AS obj_id
          FROM irs990_people p
          JOIN latest_xml lx ON lx.ein = p.ein AND lx.max_yr = p.tax_year
          GROUP BY p.ein, p.tax_year
        )
        SELECT p.person_name, p.title, p.org_name, p.ein_formatted, p.tax_year,
          p.reportable_comp_org, p.reportable_comp_related, p.other_comp, p.total_comp
        FROM irs990_people p
        JOIN latest_obj lo ON lo.ein = p.ein AND lo.tax_year = p.tax_year AND lo.obj_id = p.object_id
        WHERE p.total_comp IS NOT NULL
        ORDER BY p.total_comp DESC
        LIMIT 15
        """
    )

    top_execs_youth = q(
        """
        WITH latest_xml AS (
          SELECT ein, MAX(tax_year) AS max_yr FROM irs990_people GROUP BY ein
        ),
        latest_obj AS (
          SELECT p.ein, p.tax_year, MAX(p.object_id) AS obj_id
          FROM irs990_people p
          JOIN latest_xml lx ON lx.ein = p.ein AND lx.max_yr = p.tax_year
          GROUP BY p.ein, p.tax_year
        )
        SELECT p.person_name, p.title, p.org_name, p.ein_formatted, o.state, p.tax_year,
          p.reportable_comp_org, p.reportable_comp_related, p.other_comp, p.total_comp
        FROM irs990_people p
        JOIN latest_obj lo ON lo.ein = p.ein AND lo.tax_year = p.tax_year AND lo.obj_id = p.object_id
        JOIN irs990_orgs o ON o.ein = p.ein
        WHERE p.reportable_comp_org > 0
          AND (o.ntee_code NOT LIKE 'E2%' OR o.ntee_code IS NULL OR o.ntee_code = '')
          AND UPPER(o.name) NOT LIKE '%HOSPITAL%'
          AND UPPER(o.name) NOT LIKE '%HEALTHCARE SYSTEM%'
          AND UPPER(o.name) NOT LIKE '%CENTRA HEALTH%'
          AND UPPER(o.name) NOT LIKE '%AVERA%'
          AND UPPER(o.name) NOT LIKE '%RURAL HEALTH%'
          AND UPPER(o.name) NOT LIKE '%SEA MAR COMMUNITY HEALTH%'
        ORDER BY p.total_comp DESC
        LIMIT 15
        """
    )

    official_stats = q(
        """
        WITH per_off AS (
          SELECT nr.official_full_name, COUNT(DISTINCT fn.facility_id) AS facs
          FROM facility_nppes_matches fn
          JOIN nppes_records nr ON nr.npi = fn.npi
          WHERE nr.official_full_name != ''
          GROUP BY nr.official_full_name
        )
        SELECT COUNT(*) AS unique_officials,
          SUM(CASE WHEN facs >= 2 THEN 1 ELSE 0 END) AS multi_facility_officials,
          SUM(CASE WHEN facs >= 10 THEN 1 ELSE 0 END) AS ten_plus_officials
        FROM per_off
        """
    )[0]

    top_officials = q(
        """
        SELECT
          nr.official_full_name,
          COUNT(DISTINCT fn.facility_id) AS matched_facilities,
          COUNT(DISTINCT fn.npi) AS matched_npis,
          (SELECT COUNT(*) FROM nppes_records nr2 WHERE nr2.official_full_name = nr.official_full_name) AS total_npis_in_db,
          COUNT(DISTINCT f.state) AS states_cnt,
          (SELECT COUNT(DISTINCT f2.id) FROM facility_nppes_matches fn2
             JOIN nppes_records nr2 ON nr2.npi = fn2.npi
             JOIN facilities f2 ON f2.id = fn2.facility_id
             WHERE nr2.official_full_name = nr.official_full_name AND f2.deaths > 0) AS unique_death_facs,
          (SELECT COALESCE(SUM(deaths), 0) FROM (
             SELECT DISTINCT f2.id, f2.deaths FROM facility_nppes_matches fn2
             JOIN nppes_records nr2 ON nr2.npi = fn2.npi
             JOIN facilities f2 ON f2.id = fn2.facility_id
             WHERE nr2.official_full_name = nr.official_full_name AND f2.deaths > 0)) AS unique_deaths,
          MIN(nr.official_title) AS sample_title,
          MIN(nr.legal_name) AS sample_legal_name
        FROM facility_nppes_matches fn
        JOIN nppes_records nr ON nr.npi = fn.npi
        JOIN facilities f ON f.id = fn.facility_id
        WHERE nr.official_full_name != ''
        GROUP BY nr.official_full_name
        HAVING COUNT(DISTINCT fn.facility_id) >= 2
        ORDER BY matched_facilities DESC, unique_deaths DESC, nr.official_full_name ASC
        LIMIT 20
        """
    )

    sched_r_parts = q(
        """
        SELECT part, COUNT(*) AS rows, COUNT(DISTINCT ein) AS eins
        FROM irs990_schedule_r GROUP BY part ORDER BY rows DESC
        """
    )

    sched_r_top = q(
        """
        WITH latest_r AS (
          SELECT ein, MAX(tax_year) AS max_yr FROM irs990_schedule_r GROUP BY ein
        ),
        latest_obj AS (
          SELECT sr.ein, sr.tax_year, MAX(sr.object_id) AS obj_id
          FROM irs990_schedule_r sr
          JOIN latest_r lr ON lr.ein = sr.ein AND lr.max_yr = sr.tax_year
          GROUP BY sr.ein, sr.tax_year
        )
        SELECT sr.ein_formatted, sr.org_name, sr.tax_year,
          COUNT(DISTINCT CASE WHEN sr.part != 'PartV_Transaction' THEN sr.related_name END) AS related_entities,
          SUM(CASE WHEN sr.part = 'PartI_DisregardedEntity' THEN 1 ELSE 0 END) AS disregarded_llcs,
          SUM(CASE WHEN sr.part = 'PartII_TaxExemptOrg' THEN 1 ELSE 0 END) AS tax_exempt_orgs,
          SUM(CASE WHEN sr.part = 'PartIII_Partnership' THEN 1 ELSE 0 END) AS partnerships,
          SUM(CASE WHEN sr.part = 'PartIV_CorpOrTrust' THEN 1 ELSE 0 END) AS corps_trusts,
          (SELECT COUNT(DISTINCT facility_id) FROM facility_990_matches f9 WHERE f9.ein = sr.ein) AS matched_facs
        FROM irs990_schedule_r sr
        JOIN latest_obj lo ON lo.ein = sr.ein AND lo.tax_year = sr.tax_year AND lo.obj_id = sr.object_id
        GROUP BY sr.ein_formatted, sr.org_name, sr.tax_year
        ORDER BY related_entities DESC, sr.org_name ASC
        LIMIT 15
        """
    )

    sched_r_partv = q(
        """
        WITH latest_r AS (
          SELECT ein, MAX(tax_year) AS max_yr
          FROM irs990_schedule_r WHERE part = 'PartV_Transaction' GROUP BY ein
        ),
        latest_obj AS (
          SELECT sr.ein, sr.tax_year, MAX(sr.object_id) AS obj_id
          FROM irs990_schedule_r sr
          JOIN latest_r lr ON lr.ein = sr.ein AND lr.max_yr = sr.tax_year
          WHERE sr.part = 'PartV_Transaction'
          GROUP BY sr.ein, sr.tax_year
        )
        SELECT sr.ein_formatted, sr.org_name, sr.tax_year, COUNT(*) AS txns,
          SUM(COALESCE(sr.transaction_amount, 0)) AS total_amt
        FROM irs990_schedule_r sr
        JOIN latest_obj lo ON lo.ein = sr.ein AND lo.tax_year = sr.tax_year AND lo.obj_id = sr.object_id
        WHERE sr.part = 'PartV_Transaction'
        GROUP BY sr.ein_formatted, sr.org_name, sr.tax_year
        ORDER BY total_amt DESC
        LIMIT 10
        """
    )

    edges = q(
        """
        SELECT DISTINCT sr.ein AS a, sr.related_ein AS b
        FROM irs990_schedule_r sr
        JOIN irs990_orgs o2 ON o2.ein = sr.related_ein
        WHERE sr.related_ein != '' AND sr.related_ein != sr.ein
        """
    )
    adj: dict[str, set[str]] = defaultdict(set)
    for e in edges:
        adj[e["a"]].add(e["b"])
        adj[e["b"]].add(e["a"])
    ein_info = {
        r["ein"]: (r["ein_formatted"], r["name"], r["state"])
        for r in q("SELECT ein, ein_formatted, name, state FROM irs990_orgs")
    }
    seen: set[str] = set()
    clusters: list[list[str]] = []
    for node in sorted(adj):
        if node in seen:
            continue
        stack = [node]
        comp: list[str] = []
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            comp.append(cur)
            stack.extend(sorted(adj[cur] - seen))
        clusters.append(sorted(comp))
    clusters.sort(key=lambda c: (-len(c), c[0]))

    sched_l_parts = q(
        """
        SELECT part, COUNT(*) AS rows, COUNT(DISTINCT ein) AS eins
        FROM irs990_schedule_l GROUP BY part ORDER BY rows DESC
        """
    )

    sched_l_top = q(
        """
        WITH latest_l AS (
          SELECT ein, MAX(tax_year) AS max_yr FROM irs990_schedule_l GROUP BY ein
        )
        SELECT sl.ein_formatted, sl.org_name, sl.tax_year, sl.part,
          sl.person_or_entity_name, sl.relationship, sl.purpose_or_desc,
          COALESCE(sl.amount, sl.balance_due, sl.original_principal) AS reported_amt
        FROM irs990_schedule_l sl
        JOIN latest_l ll ON ll.ein = sl.ein AND ll.max_yr = sl.tax_year
        WHERE COALESCE(sl.amount, sl.balance_due, sl.original_principal, 0) > 0
        ORDER BY reported_amt DESC, sl.org_name ASC
        LIMIT 12
        """
    )

    portal_rows = collect_portal_audit(inspections_dir)
    conn.close()

    lines: list[str] = []
    add = lines.append

    add("# Rainy City Labs Public Registry Dossier Coverage Report")
    add("")
    add(
        f"This report summarizes the unified SQLite dossier (`data/rainy_city_labs.sqlite`, {db_size_mb:.2f} MB) "
        f"joining {fmt_int(ov['total_facilities'])} US youth residential facilities from Kids Over Profits with "
        f"CMS NPPES (NPI-2) records, IRS Form 990 filings and XML schedules, and public state licensing and "
        f"inspection records across {fmt_int(insp_totals['states_covered'])} states. "
        f"Every figure below comes directly from SQL queries against the built database."
    )
    add("")
    add("## Executive Summary")
    add("")
    add(
        f"Across {fmt_int(ov['total_facilities'])} facilities ({fmt_int(ov['death_facilities'])} with documented student deaths, "
        f"totaling {fmt_int(ov['total_deaths'])} deaths), {fmt_int(ov['any_record_matched'])} facilities "
        f"({fmt_pct(ov['any_record_matched'], ov['total_facilities'])}) link to at least one federal or state registry "
        f"({fmt_int(ov['any_fed_matched'])} to federal records and {fmt_int(ov['license_matched'])} to state licensing records). "
        f"CMS NPPES matches {fmt_int(ov['nppes_matched'])} facilities ({fmt_pct(ov['nppes_matched'], ov['total_facilities'])}) "
        f"across {fmt_int(unique_matched_npis)} unique NPIs, IRS Form 990 matches {fmt_int(ov['irs990_matched'])} facilities "
        f"({fmt_pct(ov['irs990_matched'], ov['total_facilities'])}) across {fmt_int(table_counts['irs990_orgs'])} unique nonprofit EINs, "
        f"and state licensing datasets match {fmt_int(ov['license_matched'])} facilities "
        f"({fmt_pct(ov['license_matched'], ov['total_facilities'])}) across {fmt_int(table_counts['facility_license_matches'])} "
        f"facility-to-license links. Among facilities with documented student deaths, {fmt_int(ov['death_fac_any_record'])} "
        f"of {fmt_int(ov['death_facilities'])} ({fmt_pct(ov['death_fac_any_record'], ov['death_facilities'])}) link to "
        f"federal or state records, covering {fmt_int(ov['deaths_any_record'])} of {fmt_int(ov['total_deaths'])} deaths "
        f"({fmt_pct(ov['deaths_any_record'], ov['total_deaths'])})."
    )
    add("")
    add(
        f"Of {fmt_int(table_counts['irs990_orgs'])} matched nonprofit EINs, {fmt_int(eins_with_xml)} "
        f"({fmt_pct(eins_with_xml, table_counts['irs990_orgs'])}) have parsed IRS Form 990 XML returns "
        f"({fmt_int(total_xml_parsed)} filings parsed across up to three recent tax years per organization), with "
        f"{fmt_usd(total_latest_rev)} in combined latest-year revenue, {fmt_int(table_counts['irs990_people'])} personnel rows, "
        f"{fmt_int(table_counts['irs990_schedule_r'])} Schedule R rows, and {fmt_int(table_counts['irs990_schedule_l'])} Schedule L rows. "
        f"Across {fmt_int(insp_totals['states_covered'])} states, the database holds {fmt_int(table_counts['state_licenses'])} "
        f"state licenses and {fmt_int(insp_totals['total_citations'])} inspection citations and enforcement records "
        f"({fmt_int(insp_totals['severe_citations'])} severe), of which {fmt_int(insp_totals['linked_citations'])} citations "
        f"({fmt_int(insp_totals['linked_severe_citations'])} severe) link directly to {fmt_int(ov['citation_matched'])} "
        f"facilities in `facilities.json`. Court and federal exclusion tracking adds {fmt_int(court_ov['total_cases'])} "
        f"verified cases ({fmt_int(court_ov['criminal_cases'])} criminal, {fmt_int(court_ov['civil_cases'])} civil) across "
        f"{fmt_int(court_ov['fac_any_court'])} facilities and {fmt_int(court_ov['oig_total'])} HHS OIG LEIE exclusions "
        f"({fmt_int(court_ov['oig_linked_kop'])} linked to facility authorized officials, {fmt_int(court_ov['oig_abuse_1128a2'])} "
        f"under 1128(a)(2) patient abuse). Only {fmt_int(court_ov['sev_fac_criminal'])} of {fmt_int(court_ov['severe_cited_facs'])} "
        f"severe-cited facilities ({fmt_pct(court_ov['sev_fac_criminal'], court_ov['severe_cited_facs'])}) and "
        f"{fmt_int(court_ov['death_fac_criminal'])} of {fmt_int(ov['death_facilities'])} death facilities "
        f"({fmt_pct(court_ov['death_fac_criminal'], ov['death_facilities'])}) have any criminal case in verified public records "
        f"(see `reports/court_accountability_report.md` for full case tables and county-court boundaries)."
    )
    add("")
    add("## Database Inventory and Registry Overlap")
    add("")
    add("| Table | Rows | Contents |")
    add("| --- | ---: | --- |")
    for tname, desc in table_order:
        add(f"| `{tname}` | {fmt_int(table_counts[tname])} | {desc} |")
    add("")
    add("### Facility Linkage Overlap")
    add("")
    add("| Linkage Segment | Facilities | Share of All Facilities | Death Facilities | Documented Deaths |")
    add("| --- | ---: | ---: | ---: | ---: |")
    segments = [
        ("Both NPPES and IRS Form 990", ov["both_fed_matched"], ov["death_fac_both_fed"], ov["deaths_both_fed"]),
        ("NPPES only (federal)", ov["nppes_only_fed"], ov["death_fac_nppes_only"], ov["deaths_nppes_only"]),
        ("IRS Form 990 only (federal)", ov["irs990_only_fed"], ov["death_fac_990_only"], ov["deaths_990_only"]),
        ("Any federal registry (NPPES or IRS Form 990)", ov["any_fed_matched"], ov["death_fac_any_fed"], ov["deaths_any_fed"]),
        ("State licensing registry (29 states)", ov["license_matched"], ov["death_fac_lic"], ov["deaths_lic"]),
        ("Any federal or state registry", ov["any_record_matched"], ov["death_fac_any_record"], ov["deaths_any_record"]),
        ("Unmatched across all registries", ov["unmatched_all"], ov["death_facilities"] - ov["death_fac_any_record"], ov["total_deaths"] - ov["deaths_any_record"]),
        ("Total input facilities", ov["total_facilities"], ov["death_facilities"], ov["total_deaths"]),
    ]
    for label, facs, dfacs, dths in segments:
        add(
            f"| {label} | {fmt_int(facs)} | {fmt_pct(facs, ov['total_facilities'])} | "
            f"{fmt_int(dfacs)} | {fmt_int(dths)} |"
        )
    add("")
    add("### Coverage by Facility Status")
    add("")
    add("| Status | Total | NPPES | IRS 990 | State License | Any Match | Any Match Share |")
    add("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in status_rows:
        add(
            f"| {md_cell(r['status'])} | {fmt_int(r['total'])} | {fmt_int(r['nppes'])} | "
            f"{fmt_int(r['irs990'])} | {fmt_int(r['state_lic'])} | "
            f"{fmt_int(r['any_match'])} | {fmt_pct(r['any_match'], r['total'])} |"
        )
    add("")
    add("### Top 12 States by Facility Count")
    add("")
    add("| State | Facilities | NPPES | IRS 990 | State License | Any Match | Any Share | Death Facilities | Linked Death Facilities | Total Deaths |")
    add("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in state_rows:
        add(
            f"| {r['state']} | {fmt_int(r['total'])} | {fmt_int(r['nppes'])} | {fmt_int(r['irs990'])} | "
            f"{fmt_int(r['state_lic'])} | {fmt_int(r['any_match'])} | {fmt_pct(r['any_match'], r['total'])} | "
            f"{fmt_int(r['death_facs'])} | {fmt_int(r['linked_death_facs'])} | {fmt_int(r['total_deaths'])} |"
        )
    add("")
    add("## State Licensing and Inspection Coverage")
    add("")
    add(
        f"Public state licensing registries and inspection citation feeds were harvested across "
        f"{fmt_int(insp_totals['states_covered'])} states from direct state open-data endpoints (Texas HHSC Socrata API, "
        f"California CHHS Open Data and CDSS AB 388 workbooks, North Carolina DHHS DHSR MHLCS sanctions, New York OMH/OCFS "
        f"directories) and Kids Over Profits Open Data (CC BY-SA 4.0) for Utah and 25 additional states. "
        f"Across all states, {fmt_int(ov['license_matched'])} facilities in `facilities.json` match "
        f"{fmt_int(table_counts['facility_license_matches'])} state license records, and {fmt_int(ov['citation_matched'])} "
        f"matched facilities carry at least one inspection citation ({fmt_int(insp_totals['linked_citations'])} linked "
        f"citations, including {fmt_int(insp_totals['linked_severe_citations'])} severe citations). "
        f"Among death facilities, {fmt_int(ov['death_fac_lic'])} match a state license and {fmt_int(ov['death_fac_cit'])} "
        f"carry linked inspection citations."
    )
    add("")
    add("### Per-State Licensing and Inspection Summary")
    add("")
    add("| State | Map Facilities | Licenses Harvested | Matched Facilities | Matched Death Facilities | Total Citations | Severe Citations | Linked Citations | Linked Severe |")
    add("| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in insp_per_state:
        add(
            f"| {r['state']} | {fmt_int(r['map_facilities'])} | {fmt_int(r['licenses'])} | "
            f"{fmt_int(r['matched_facs'])} | {fmt_int(r['matched_death_facs'])} | "
            f"{fmt_int(r['citations'])} | {fmt_int(r['severe_citations'])} | "
            f"{fmt_int(r['linked_citations'])} | {fmt_int(r['linked_severe'])} |"
        )
    add("")
    add("### Harm and Enforcement Citation Flag Counts")
    add("")
    add("| Category Flag | All Harvested Citations | Linked to Matched Facilities |")
    add("| --- | ---: | ---: |")
    flag_pairs = [
        (fl, int(all_flag_row[f"f_{fl}"] or 0), int(linked_flag_row[f"f_{fl}"] or 0))
        for fl in CANONICAL_FLAGS
    ]
    flag_pairs.sort(key=lambda x: (-x[2], -x[1], x[0]))
    for fl, all_cnt, lnk_cnt in flag_pairs:
        add(f"| `{fl}` | {fmt_int(all_cnt)} | {fmt_int(lnk_cnt)} |")
    add("")
    add("### Matched Facilities with the Most Severe Citations")
    add("")
    add("| Facility | State | Status | Deaths | Licenses | Citations | Severe | Abuse | Restraint | Death Flag | Revocation/Susp | Primary NPI | Primary EIN |")
    add("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |")
    for r in top_cited_facilities:
        add(
            f"| {md_cell(r['name'], 32)} | {r['state']} | {r['status']} | {r['deaths']} | "
            f"{r['matched_licenses']} | {fmt_int(r['citations'])} | {fmt_int(r['severe_citations'])} | "
            f"{fmt_int(r['abuse_cits'])} | {fmt_int(r['restraint_cits'])} | {fmt_int(r['death_flag_cits'])} | "
            f"{fmt_int(r['rev_cits'])} | {md_cell(r['npi'], 12)} | {md_cell(r['ein_formatted'], 12)} |"
        )
    add("")
    add("### Death Facilities Linked to State Licensing Citations")
    add("")
    add("| Facility | State | Status | Deaths | Licenses | Citations | Severe | Abuse | Restraint | Death Flag | Revocation/Susp |")
    add("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in death_cited_facilities:
        add(
            f"| {md_cell(r['name'], 34)} | {r['state']} | {r['status']} | {r['deaths']} | "
            f"{r['matched_licenses']} | {fmt_int(r['citations'])} | {fmt_int(r['severe_citations'])} | "
            f"{fmt_int(r['abuse_cits'])} | {fmt_int(r['restraint_cits'])} | {fmt_int(r['death_flag_cits'])} | "
            f"{fmt_int(r['rev_cits'])} |"
        )
    add("")
    add("### State Portal Availability Audit")
    add("")
    add(
        "No CAPTCHA, WAF, or anti-bot challenge was bypassed during collection. Sealed or gated portals are logged "
        "below alongside open endpoints, and ready-to-file public records requests covering Utah, Texas, California, "
        "North Carolina, and Florida live in `records_requests/`."
    )
    add("")
    add("| State | Portal or Dataset | Access Status | Notes |")
    add("| --- | --- | --- | --- |")
    for r in portal_rows:
        add(
            f"| {r['state']} | {md_cell(r['portal'], 46)} | `{r['status']}` | {md_cell(r['notes'], 72)} |"
        )
    add("")
    add("## Court Cases and HHS OIG Exclusions")
    add("")
    add(
        f"The dossier integrates {fmt_int(court_ov['total_cases'])} verified court records ({fmt_int(court_ov['criminal_cases'])} "
        f"criminal and {fmt_int(court_ov['civil_cases'])} civil) spanning {fmt_int(court_ov['fac_any_court'])} unique facilities "
        f"({fmt_int(court_ov['fac_any_criminal'])} with any criminal case) plus {fmt_int(court_ov['oig_total'])} HHS OIG LEIE "
        f"exclusions ({fmt_int(court_ov['oig_linked_kop'])} linked to facility authorized officials and "
        f"{fmt_int(court_ov['oig_total'] - court_ov['oig_linked_kop'])} in the broader youth-RTC NPI universe, with "
        f"{fmt_int(court_ov['oig_abuse_1128a2'])} under 1128(a)(2) patient abuse). Among {fmt_int(court_ov['severe_cited_facs'])} "
        f"matched facilities with severe state citations, {fmt_int(court_ov['sev_fac_criminal'])} "
        f"({fmt_pct(court_ov['sev_fac_criminal'], court_ov['severe_cited_facs'])}) has a criminal case and "
        f"{fmt_int(court_ov['sev_fac_any_court'])} ({fmt_pct(court_ov['sev_fac_any_court'], court_ov['severe_cited_facs'])}) "
        f"have any court case. Among {fmt_int(ov['death_facilities'])} death facilities, "
        f"{fmt_int(court_ov['death_fac_criminal'])} ({fmt_pct(court_ov['death_fac_criminal'], ov['death_facilities'])}) have any "
        f"criminal case ({fmt_int(court_ov['death_fac_death_criminal'])} tied directly to a student death) and "
        f"{fmt_int(court_ov['death_fac_any_court'])} ({fmt_pct(court_ov['death_fac_any_court'], ov['death_facilities'])}) have "
        f"any court case. Full case-by-case tables, OIG crosswalk verification, and county-court boundary notes appear in "
        f"`reports/court_accountability_report.md`."
    )
    add("")
    add("| Case Classification | Cases | Unique Linked Facilities | Linked Death Facilities |")
    add("| --- | ---: | ---: | ---: |")
    for r in court_by_cat:
        add(
            f"| `{r['classification']}` | {fmt_int(r['cases'])} | "
            f"{fmt_int(r['linked_facilities'])} | {fmt_int(r['death_facilities'])} |"
        )
    add("")
    add("## Match Counts by Confidence Tier")
    add("")
    add("### CMS NPPES Matches")
    add("")
    add("| Confidence Tier | Facility-NPI Pairs | Unique Facilities (Best Tier) | Unique NPIs in Tier |")
    add("| --- | ---: | ---: | ---: |")
    for r in nppes_tiers:
        add(
            f"| `{r['confidence_tier']}` | {fmt_int(r['pairs'])} | "
            f"{fmt_int(r['best_facilities'])} | {fmt_int(r['unique_npis'])} |"
        )
    add(
        f"| **Total** | **{fmt_int(table_counts['facility_nppes_matches'])}** | "
        f"**{fmt_int(ov['nppes_matched'])}** | **{fmt_int(unique_matched_npis)}** |"
    )
    add("")
    add("### IRS Form 990 Matches")
    add("")
    add("| Confidence Tier | Facility-EIN Pairs | Unique Facilities (Best Tier) | Unique EINs in Tier |")
    add("| --- | ---: | ---: | ---: |")
    for r in irs_tiers:
        add(
            f"| `{r['confidence_tier']}` | {fmt_int(r['pairs'])} | "
            f"{fmt_int(r['best_facilities'])} | {fmt_int(r['unique_eins'])} |"
        )
    add(
        f"| **Total** | **{fmt_int(table_counts['facility_990_matches'])}** | "
        f"**{fmt_int(ov['irs990_matched'])}** | **{fmt_int(table_counts['irs990_orgs'])}** |"
    )
    add("")
    add("### IRS Form 990 Match Sources")
    add("")
    nppes_src_links = next(
        (r["pairs"] for r in irs_sources if r["match_source"] == "nppes_legal_name"), 0
    )
    add(
        f"Feeding legal organization names harvested from CMS NPPES into the Form 990 linker accounted for "
        f"{fmt_int(nppes_src_links)} of {fmt_int(table_counts['facility_990_matches'])} facility-to-EIN links "
        f"({fmt_pct(nppes_src_links, table_counts['facility_990_matches'])}), capturing facilities operating under "
        f"DBA names that differ from their filing nonprofit name."
    )
    add("")
    add("| Match Source | Links | Unique Facilities | Unique EINs |")
    add("| --- | ---: | ---: | ---: |")
    for r in irs_sources:
        add(
            f"| `{r['match_source']}` | {fmt_int(r['pairs'])} | "
            f"{fmt_int(r['facilities'])} | {fmt_int(r['unique_eins'])} |"
        )
    add("")
    add("## Facilities with Documented Student Deaths")
    add("")
    add(
        f"Of {fmt_int(ov['death_facilities'])} facilities with documented student deaths ({fmt_int(ov['total_deaths'])} total deaths), "
        f"{fmt_int(ov['death_fac_nppes'])} link to CMS NPPES ({fmt_int(ov['deaths_nppes'])} deaths), "
        f"{fmt_int(ov['death_fac_990'])} link to IRS Form 990 ({fmt_int(ov['deaths_990'])} deaths), "
        f"{fmt_int(ov['death_fac_both_fed'])} link to both federal registries ({fmt_int(ov['deaths_both_fed'])} deaths), "
        f"and {fmt_int(ov['death_fac_lic'])} link to state licensing records ({fmt_int(ov['deaths_lic'])} deaths)."
    )
    add("")
    add("### Highest-Death Facilities Linked to Federal Registries")
    add("")
    add("| Facility | State | Status | Deaths | Primary NPI | NPPES Authorized Official | Form 990 EIN | Latest 990 Revenue | Top Executive Comp |")
    add("| --- | --- | --- | ---: | --- | --- | --- | ---: | ---: |")
    for r in death_top:
        exec_str = (
            f"{md_cell(r['top_exec'], 26)} ({fmt_usd(r['top_exec_comp'])})"
            if r["top_exec"]
            else "-"
        )
        add(
            f"| {md_cell(r['name'], 34)} | {r['state']} | {r['status']} | {r['deaths']} | "
            f"{md_cell(r['npi'], 12)} | {md_cell(r['official_full_name'], 24)} | "
            f"{md_cell(r['ein_formatted'], 12)} | {fmt_usd(r['latest_totrevenue'])} | {exec_str} |"
        )
    add("")
    add("### Nonprofit Death Facilities Ranked by Latest Form 990 Revenue")
    add("")
    add(
        "Match tiers and sources are listed alongside each facility so readers can inspect how each "
        "facility-to-EIN link was established."
    )
    add("")
    add("| Facility | State | Deaths | EIN | Form 990 Organization | Tax Year | Latest Revenue | Top Executive | Top Comp | 990 Tier and Source |")
    add("| --- | --- | ---: | --- | --- | ---: | ---: | --- | ---: | --- |")
    for r in death_nonprofit_top:
        add(
            f"| {md_cell(r['name'], 28)} | {r['state']} | {r['deaths']} | {r['ein_formatted']} | "
            f"{md_cell(r['org_name'], 32)} | {r['latest_tax_prd_yr'] or '-'} | "
            f"{fmt_usd(r['latest_totrevenue'])} | {md_cell(r['top_exec'], 24)} | "
            f"{fmt_usd(r['top_exec_comp'])} | `{r['irs_tier']}` ({r['match_source']}) |"
        )
    add("")
    add("## Top Nonprofit Operators by Form 990 Revenue")
    add("")
    add(
        "Several top revenue filers are large acute-care hospital systems or regional health networks that operate "
        "an adolescent behavioral unit alongside general medical hospitals. Both the overall ranking and a filtered "
        "ranking of dedicated youth-care and behavioral health operators appear below."
    )
    add("")
    add("### Top 15 Matched Nonprofits Overall")
    add("")
    add("| EIN | Organization | State | NTEE | Tax Year | Latest Revenue | Government Grants | Employees | Matched Facilities | Deaths |")
    add("| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in top_orgs_all:
        add(
            f"| {r['ein_formatted']} | {md_cell(r['name'], 36)} | {r['state']} | {md_cell(r['ntee_code'], 8)} | "
            f"{r['latest_tax_prd_yr'] or '-'} | {fmt_usd(r['latest_totrevenue'])} | "
            f"{fmt_usd(r['government_grants_amt'])} | {fmt_int(r['employee_cnt'])} | "
            f"{fmt_int(r['matched_facilities'])} | {fmt_int(r['matched_deaths'])} |"
        )
    add("")
    add("### Top 15 Dedicated Youth-Care and Behavioral Health Nonprofits")
    add("")
    add("| EIN | Organization | State | NTEE | Tax Year | Latest Revenue | Government Grants | Employees | Matched Facilities | Deaths |")
    add("| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in top_orgs_youth:
        add(
            f"| {r['ein_formatted']} | {md_cell(r['name'], 36)} | {r['state']} | {md_cell(r['ntee_code'], 8)} | "
            f"{r['latest_tax_prd_yr'] or '-'} | {fmt_usd(r['latest_totrevenue'])} | "
            f"{fmt_usd(r['government_grants_amt'])} | {fmt_int(r['employee_cnt'])} | "
            f"{fmt_int(r['matched_facilities'])} | {fmt_int(r['matched_deaths'])} |"
        )
    add("")
    add("## Top Compensated Executives")
    add("")
    add(
        "Compensation rows come from each organization's most recent parsed Form 990 XML filing (Part VII merged "
        "with Schedule J without double-counting). In hospital-affiliated subsidiaries, senior system executives are "
        "often paid by a related parent entity (`reportable_comp_related`) while reporting $0 directly from the "
        "filing subsidiary (`reportable_comp_org`)."
    )
    add("")
    add("### Top 15 Compensated Individuals Overall (Latest XML Filing per EIN)")
    add("")
    add("| Person | Title | Organization | EIN | Tax Year | Org Comp | Related Org Comp | Other Comp | Total Comp |")
    add("| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for r in top_execs_all:
        add(
            f"| {md_cell(r['person_name'], 26)} | {md_cell(r['title'], 30)} | {md_cell(r['org_name'], 32)} | "
            f"{r['ein_formatted']} | {r['tax_year']} | {fmt_usd(r['reportable_comp_org'])} | "
            f"{fmt_usd(r['reportable_comp_related'])} | {fmt_usd(r['other_comp'])} | {fmt_usd(r['total_comp'])} |"
        )
    add("")
    add("### Top 15 Executives Paid Directly by Youth-Care and Behavioral Nonprofits")
    add("")
    add("| Person | Title | Organization | State | EIN | Tax Year | Org Comp | Related Org Comp | Other Comp | Total Comp |")
    add("| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for r in top_execs_youth:
        add(
            f"| {md_cell(r['person_name'], 26)} | {md_cell(r['title'], 30)} | {md_cell(r['org_name'], 32)} | "
            f"{r['state']} | {r['ein_formatted']} | {r['tax_year']} | "
            f"{fmt_usd(r['reportable_comp_org'])} | {fmt_usd(r['reportable_comp_related'])} | "
            f"{fmt_usd(r['other_comp'])} | {fmt_usd(r['total_comp'])} |"
        )
    add("")
    add("## Multi-Facility Authorized Officials in NPPES")
    add("")
    add(
        f"Across matched NPPES records, {fmt_int(official_stats['unique_officials'])} distinct named authorized "
        f"officials appear on at least one matched facility. Of those, {fmt_int(official_stats['multi_facility_officials'])} "
        f"officials sign NPI records across two or more matched facilities, and {fmt_int(official_stats['ten_plus_officials'])} "
        f"appear across ten or more facilities. This field links corporate chains operating under separate LLCs or "
        f"state DBAs, including Universal Health Services (Steve Filton), Embark Behavioral Health (Keith Thompson), "
        f"Acadia Healthcare (Brian Farley), Sequel/Vivant-affiliated programs (Sharnell Spencer), and Rite of Passage "
        f"(Rusty Alexander)."
    )
    add("")
    add("| Authorized Official | Sample Title | Sample Legal Entity | Matched Facilities | Matched NPIs | Total NPIs in DB | States | Death Facilities | Documented Deaths |")
    add("| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in top_officials:
        add(
            f"| {md_cell(r['official_full_name'], 24)} | {md_cell(r['sample_title'], 28)} | "
            f"{md_cell(r['sample_legal_name'], 30)} | {fmt_int(r['matched_facilities'])} | "
            f"{fmt_int(r['matched_npis'])} | {fmt_int(r['total_npis_in_db'])} | "
            f"{fmt_int(r['states_cnt'])} | {fmt_int(r['unique_death_facs'])} | {fmt_int(r['unique_deaths'])} |"
        )
    add("")
    add("## Schedule R Related-Entity Clusters and Intercompany Flows")
    add("")
    add(
        f"Form 990 Schedule R discloses disregarded LLCs, related tax-exempt organizations, partnerships, related "
        f"corporations or trusts, and intercompany transactions (`PartV_Transaction`). Across all parsed XML returns, "
        f"the database holds {fmt_int(table_counts['irs990_schedule_r'])} Schedule R rows."
    )
    add("")
    add("| Schedule R Part | Rows | Distinct Filing EINs |")
    add("| --- | ---: | ---: |")
    for r in sched_r_parts:
        add(f"| `{r['part']}` | {fmt_int(r['rows'])} | {fmt_int(r['eins'])} |")
    add("")
    add("### Largest Related-Entity Networks (Latest XML Filing per EIN)")
    add("")
    add("| EIN | Filing Organization | Tax Year | Distinct Related Entities | Disregarded LLCs | Tax-Exempt Orgs | Partnerships | Corps or Trusts | Matched Facilities |")
    add("| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in sched_r_top:
        add(
            f"| {r['ein_formatted']} | {md_cell(r['org_name'], 36)} | {r['tax_year']} | "
            f"{fmt_int(r['related_entities'])} | {fmt_int(r['disregarded_llcs'])} | "
            f"{fmt_int(r['tax_exempt_orgs'])} | {fmt_int(r['partnerships'])} | "
            f"{fmt_int(r['corps_trusts'])} | {fmt_int(r['matched_facs'])} |"
        )
    add("")
    add("### Cross-EIN Clusters Within Matched Organizations")
    add("")
    add(
        f"Joining `irs990_schedule_r.related_ein` back to `irs990_orgs.ein` identifies {len(clusters)} connected "
        f"clusters linking {len(seen)} matched nonprofits that file separate Form 990 returns under common control "
        f"or affiliation."
    )
    add("")
    add("| Cluster Size | Linked Matched Organizations (EIN, Name, State) |")
    add("| ---: | --- |")
    for comp in clusters:
        members = "; ".join(
            f"{ein_info[e][0]} {md_cell(ein_info[e][1], 40)} ({ein_info[e][2]})"
            for e in comp
        )
        add(f"| {len(comp)} | {members} |")
    add("")
    add("### Top Schedule R Part V Intercompany Transaction Totals (Latest Filing)")
    add("")
    add("| EIN | Filing Organization | Tax Year | Transaction Rows | Reported Total |")
    add("| --- | --- | ---: | ---: | ---: |")
    for r in sched_r_partv:
        add(
            f"| {r['ein_formatted']} | {md_cell(r['org_name'], 40)} | {r['tax_year']} | "
            f"{fmt_int(r['txns'])} | {fmt_usd(r['total_amt'])} |"
        )
    add("")
    add("## Schedule L Insider Transactions and Loans")
    add("")
    add(
        f"Form 990 Schedule L reports excess benefit transactions, loans to or from interested persons, grants to "
        f"interested persons, and business transactions involving officers, directors, or 35%-controlled entities. "
        f"Parsed XML returns contain {fmt_int(table_counts['irs990_schedule_l'])} Schedule L rows."
    )
    add("")
    add("| Schedule L Part | Rows | Distinct Filing EINs |")
    add("| --- | ---: | ---: |")
    for r in sched_l_parts:
        add(f"| `{r['part']}` | {fmt_int(r['rows'])} | {fmt_int(r['eins'])} |")
    add("")
    add("### Largest Schedule L Disclosures (Latest Filing per EIN)")
    add("")
    add("| EIN | Organization | Tax Year | Part | Counterparty | Relationship | Purpose | Reported Amount |")
    add("| --- | --- | ---: | --- | --- | --- | --- | ---: |")
    for r in sched_l_top:
        add(
            f"| {r['ein_formatted']} | {md_cell(r['org_name'], 30)} | {r['tax_year']} | `{r['part']}` | "
            f"{md_cell(r['person_or_entity_name'], 26)} | {md_cell(r['relationship'], 32)} | "
            f"{md_cell(r['purpose_or_desc'], 34)} | {fmt_usd(r['reported_amt'])} |"
        )
    add("")
    add("## Linkage Methodology and Data Quality Notes")
    add("")
    add(
        "1. **For-profit vs nonprofit coverage.** Publicly traded and private-equity-backed youth residential chains "
        "(Universal Health Services, Acadia Healthcare, Rite of Passage, Embark Behavioral Health, Sequel-affiliated "
        "LLCs) hold active CMS NPIs but do not file IRS Form 990. That structural split accounts for most of the "
        f"{fmt_int(ov['nppes_only_fed'])} facilities matched only in NPPES on the federal side."
    )
    add(
        "2. **Practice-location and suite guards.** In `facility_nppes_matches` and `facility_license_matches`, "
        "state and city matching runs against physical practice or licensed site addresses, excluding mailing "
        "addresses so out-of-state headquarters do not leak across state lines. Explicit suite or unit mismatches "
        "and zero-overlap multi-tenant commercial collisions are rejected."
    )
    add(
        "3. **Cross-city fuzzy and LLC guards.** Diff-city `fuzzy_high` matches require at least two distinctive "
        "tokens and high full-name similarity (`>= 0.80`), blocking single-token county or generic-phrase "
        "collisions. In `facility_990_matches`, cross-city LLC queries cannot match non-LLC nonprofits, and "
        "`nppes_legal_name` ingestion skips diff-city fuzzy matches and multi-tenant zero-overlap names. "
        "Single-facility investigative profiles should still confirm corporate succession and DBA history against "
        "state licensing records."
    )
    status_map = {r["status"]: r for r in status_rows}
    closed_st = status_map.get("Closed", {"total": 0, "any_match": 0})
    open_st = status_map.get("Open", {"total": 0, "any_match": 0})
    add(
        f"4. **Historical closures and non-medical programs.** Among the {fmt_int(closed_st['total'])} closed "
        f"facilities, {fmt_int(closed_st['any_match'])} ({fmt_pct(closed_st['any_match'], closed_st['total'])}) "
        f"link to at least one federal or state record, compared to {fmt_int(open_st['any_match'])} of "
        f"{fmt_int(open_st['total'])} open facilities ({fmt_pct(open_st['any_match'], open_st['total'])}). "
        f"Unlicensed boarding schools, wilderness programs that did not bill insurers under NPI-2, and sites closed "
        f"outside state rolling retention windows account for most unmatched rows. Ready-to-file public records "
        f"requests in `records_requests/` target those historical gaps."
    )
    add("")

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Rainy City Labs SQLite dossier and report.")
    parser.add_argument("--facilities", type=Path, default=DEFAULT_FACILITIES)
    parser.add_argument("--nppes-dir", type=Path, default=DEFAULT_NPPES_DIR)
    parser.add_argument("--irs990-dir", type=Path, default=DEFAULT_IRS990_DIR)
    parser.add_argument("--inspections-dir", type=Path, default=DEFAULT_INSPECTIONS_DIR)
    parser.add_argument("--courts-dir", type=Path, default=DEFAULT_COURTS_DIR)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH)
    parser.add_argument("--report", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument("--skip-report", action="store_true")
    args = parser.parse_args()

    counts = build_database(
        args.facilities,
        args.nppes_dir,
        args.irs990_dir,
        args.inspections_dir,
        args.courts_dir,
        args.db,
    )
    size_mb = args.db.stat().st_size / (1024 * 1024)
    print(f"Built {args.db} ({size_mb:.2f} MB)")
    for k, v in counts.items():
        print(f"  {k}: {v:,}")

    if not args.skip_report:
        generate_coverage_report(args.db, args.inspections_dir, args.report)
        print(f"Wrote {args.report} ({args.report.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
