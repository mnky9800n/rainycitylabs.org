#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""Package the public Rainy City Labs dataset release for GitHub Releases."""

from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import tarfile
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SOURCE_DB = REPO_ROOT / "data" / "rainy_city_labs.sqlite"
DEFAULT_RELEASE_TAG = "v2026-12-31"
DEFAULT_RELEASE_DATE = "2026-12-31"
DEFAULT_GITHUB_REPO = "mnky9800n/rainycitylabs.org"
CONTACT_EMAIL = "johnm.aiken@gmail.com"
WEBSITE_URL = "https://rainycitylabs.org"

PUBLIC_HARVESTED_TABLES = (
    "nppes_records",
    "facility_nppes_matches",
    "irs990_orgs",
    "irs990_filings",
    "irs990_people",
    "irs990_schedule_r",
    "irs990_schedule_l",
    "facility_990_matches",
    "state_licenses",
    "facility_license_matches",
    "inspection_citations",
    "court_cases",
    "facility_court_matches",
    "oig_exclusions",
    "facility_oig_matches",
)

# Columns omitted from public SQLite and CSV/JSONL exports to strip phone fields.
STRIPPED_COLUMNS: dict[str, set[str]] = {
    "nppes_records": {"practice_phone", "phone", "official_phone"},
    "facility_nppes_matches": {"authorized_official_phone"},
    "state_licenses": {"phone"},
}

BUNDLES: list[dict[str, Any]] = [
    {
        "filename": "nppes_bundle.tar.gz",
        "prefix": "nppes",
        "description": "CMS NPPES NPI-2 organization records and facility linkage table (CSV and JSONL, phone fields removed)",
        "tables": ["nppes_records", "facility_nppes_matches"],
    },
    {
        "filename": "irs990_bundle.tar.gz",
        "prefix": "irs990",
        "description": "IRS Form 990 organizations, filings, Part VII and Schedule J personnel, Schedule R, Schedule L, and facility linkage table (CSV and JSONL)",
        "tables": [
            "irs990_orgs",
            "irs990_filings",
            "irs990_people",
            "irs990_schedule_r",
            "irs990_schedule_l",
            "facility_990_matches",
        ],
    },
    {
        "filename": "inspections_29states_bundle.tar.gz",
        "prefix": "inspections_29states",
        "description": "State youth residential licenses, facility linkage table, and inspection citations across 29 US states (CSV and JSONL, phone field removed)",
        "tables": [
            "state_licenses",
            "facility_license_matches",
            "inspection_citations",
        ],
    },
    {
        "filename": "courts_and_oig_bundle.tar.gz",
        "prefix": "courts_and_oig",
        "description": "Verified federal and state criminal cases, civil abuse and False Claims Act lawsuits, HHS OIG LEIE exclusions, and facility linkage tables (CSV and JSONL)",
        "tables": [
            "court_cases",
            "facility_court_matches",
            "oig_exclusions",
            "facility_oig_matches",
        ],
    },
]

PUBLIC_SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE dataset_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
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
    mailing_address_1 TEXT,
    mailing_city TEXT,
    mailing_state TEXT,
    mailing_postal_code TEXT,
    official_first_name TEXT,
    official_middle_name TEXT,
    official_last_name TEXT,
    official_full_name TEXT,
    official_title TEXT,
    official_credential TEXT,
    identifiers_json TEXT,
    practice_locations_json TEXT,
    is_youth_rtc_taxonomy INTEGER NOT NULL DEFAULT 0,
    matched_facility_count INTEGER NOT NULL DEFAULT 0,
    source_tags_json TEXT
);

CREATE TABLE facility_nppes_matches (
    facility_id INTEGER NOT NULL,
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
    facility_id INTEGER NOT NULL,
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
    id INTEGER PRIMARY KEY,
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
    id INTEGER PRIMARY KEY,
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
    id INTEGER PRIMARY KEY,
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
    id INTEGER PRIMARY KEY,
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
    facility_id INTEGER NOT NULL,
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
    facility_id INTEGER NOT NULL,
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
    facility_id INTEGER NOT NULL,
    exclusion_id TEXT NOT NULL REFERENCES oig_exclusions(exclusion_id),
    match_tier TEXT,
    PRIMARY KEY (facility_id, exclusion_id)
);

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
"""

TABLE_DESCRIPTIONS: dict[str, str] = {
    "dataset_metadata": "Release provenance, build timestamps, table row counts, licensing terms, and redaction flags.",
    "nppes_records": "CMS NPPES NPI-2 organization providers covering youth residential taxonomies and matched providers (phone fields stripped).",
    "facility_nppes_matches": "Scored linkage rows joining upstream facility_id keys to CMS NPPES NPI-2 records (phone fields stripped).",
    "irs990_orgs": "Matched nonprofit organizations from IRS Exempt Organizations BMF and ProPublica Nonprofit Explorer v2.",
    "irs990_filings": "Historical IRS Form 990 filings enriched with parsed XML Part VIII and Part IX revenue, grants, fees, and staffing counts.",
    "irs990_people": "Parsed IRS Form 990 Part VII and Schedule J officers, directors, trustees, key employees, and highest-paid personnel.",
    "irs990_schedule_r": "Parsed IRS Form 990 Schedule R related tax-exempt organizations, disregarded LLCs, partnerships, corporations, and Part V transactions.",
    "irs990_schedule_l": "Parsed IRS Form 990 Schedule L excess benefit disclosures, insider loans, grants, and business transactions.",
    "facility_990_matches": "Scored linkage rows joining upstream facility_id keys to nonprofit EINs.",
    "state_licenses": "State-licensed youth residential programs harvested across 29 US states (phone field stripped).",
    "facility_license_matches": "Scored linkage rows joining upstream facility_id keys to state licensing records.",
    "inspection_citations": "State deficiency citations, AB 388 summaries, enforcement sanctions, and normalized harm flags across 29 US states.",
    "court_cases": "Verified federal and state criminal prosecutions and civil abuse, wrongful death, and False Claims Act lawsuits.",
    "facility_court_matches": "Linkage rows joining upstream facility_id keys to verified court cases.",
    "oig_exclusions": "Verified HHS OIG LEIE exclusions linked to matched authorized officials and youth-RTC NPIs.",
    "facility_oig_matches": "Linkage rows joining upstream facility_id keys to verified HHS OIG exclusions.",
}

COLUMN_DESCRIPTIONS: dict[str, str] = {
    "key": "Metadata property name.",
    "value": "Metadata property value.",
    "id": "Auto-increment integer row identifier.",
    "facility_id": "Upstream Kids Over Profits facility integer ID used to join external facilities.json.",
    "npi": "10-digit CMS National Provider Identifier (NPI-2 organization).",
    "legal_name": "Organization legal business name reported to CMS NPPES.",
    "other_names_json": "JSON array of doing-business-as and former organization names from NPPES.",
    "status": "Record status string from the source registry.",
    "enumeration_date": "Date CMS enumerated the NPI.",
    "last_updated": "Date the NPPES record was last updated.",
    "certification_date": "Date the organization certified its NPPES record.",
    "organizational_subpart": "NPPES subpart indicator (YES or NO).",
    "parent_organization_lbn": "Parent organization legal business name if declared in NPPES.",
    "parent_organization_tin": "Parent organization tax ID field from NPPES (blank where unavailable).",
    "primary_taxonomy_code": "Primary NUCC healthcare provider taxonomy code.",
    "primary_taxonomy_desc": "Description of the primary NUCC taxonomy code.",
    "taxonomies_json": "JSON array of all declared NUCC taxonomies and state licenses.",
    "practice_address_1": "Primary practice street address line 1.",
    "practice_address_2": "Primary practice street address line 2.",
    "practice_city": "Primary practice city.",
    "practice_state": "Primary practice two-letter state code.",
    "practice_postal_code": "Primary practice postal code.",
    "mailing_address_1": "Mailing street address line 1.",
    "mailing_city": "Mailing city.",
    "mailing_state": "Mailing two-letter state code.",
    "mailing_postal_code": "Mailing postal code.",
    "official_first_name": "Authorized official first name from NPPES.",
    "official_middle_name": "Authorized official middle name from NPPES.",
    "official_last_name": "Authorized official last name from NPPES.",
    "official_full_name": "Normalized uppercase authorized official full name.",
    "official_title": "Authorized official title or position from NPPES.",
    "official_credential": "Authorized official credential text from NPPES.",
    "identifiers_json": "JSON array of Medicaid, state license, and other provider identifiers.",
    "practice_locations_json": "JSON array of secondary practice addresses with telephone and fax keys removed.",
    "is_youth_rtc_taxonomy": "1 if the provider carries a youth residential treatment taxonomy code, else 0.",
    "matched_facility_count": "Count of upstream facility_id records matched to this NPI.",
    "source_tags_json": "JSON array of harvester provenance tags.",
    "confidence_tier": "Match confidence tier (for example exact_address_state, exact_name_city, exact_name_state, fuzzy_high, operator_state).",
    "match_score": "Numeric match similarity score between 0 and 1.",
    "match_basis": "Short rule summary explaining why the records matched.",
    "matched_field": "Source field used to establish the match.",
    "is_best_match_for_facility": "1 if this row is the highest-scoring match for the facility_id, else 0.",
    "npi_legal_name": "Denormalized NPPES organization legal name.",
    "npi_other_names_json": "JSON array of NPPES other/DBA names.",
    "npi_practice_address": "Denormalized NPPES practice street address.",
    "npi_practice_city": "Denormalized NPPES practice city.",
    "npi_practice_state": "Denormalized NPPES practice state.",
    "npi_practice_zip": "Denormalized NPPES practice postal code.",
    "npi_primary_taxonomy_code": "Denormalized primary NUCC taxonomy code.",
    "npi_primary_taxonomy_desc": "Denormalized primary NUCC taxonomy description.",
    "authorized_official_name": "Authorized official full name from NPPES.",
    "authorized_official_title": "Authorized official title from NPPES.",
    "authorized_official_credential": "Authorized official credential from NPPES.",
    "medicaid_or_license_ids_json": "JSON array of Medicaid or state identifiers from NPPES.",
    "ein": "9-digit IRS Employer Identification Number without hyphen.",
    "ein_formatted": "IRS Employer Identification Number formatted as XX-XXXXXXX.",
    "name": "Nonprofit organization name from IRS EO BMF and ProPublica.",
    "sort_name": "Secondary sort name from IRS EO BMF.",
    "care_of_name": "In-care-of name from IRS EO BMF.",
    "address": "Street address from source registry.",
    "city": "City from source registry.",
    "state": "Two-letter US state abbreviation.",
    "zipcode": "Postal code from IRS EO BMF.",
    "zip": "Postal code from state or federal source.",
    "subsection_code": "IRS 501(c) subsection code.",
    "ntee_code": "National Taxonomy of Exempt Entities classification code.",
    "ruling_date": "IRS tax-exempt ruling date (YYYYMM).",
    "tax_period": "Filing tax period end (YYYYMM).",
    "asset_amount": "BMF reported asset amount in USD.",
    "income_amount": "BMF reported income amount in USD.",
    "revenue_amount": "BMF reported revenue amount in USD.",
    "latest_totrevenue": "Latest Form 990 total revenue in USD.",
    "latest_totfuncexpns": "Latest Form 990 total functional expenses in USD.",
    "latest_totassetsend": "Latest Form 990 end-of-year total assets in USD.",
    "latest_totnetassetend": "Latest Form 990 end-of-year net assets in USD.",
    "latest_compnsatncurrofcr": "Latest Form 990 current officer compensation total in USD.",
    "latest_tax_prd_yr": "Tax year of the latest filing in ProPublica metadata.",
    "latest_object_id": "IRS e-file XML object ID of the latest parsed return.",
    "propublica_filings_with_data_count": "Count of ProPublica filings with parsed financial summaries.",
    "propublica_filings_without_data_count": "Count of ProPublica filings listed as PDF-only.",
    "xml_filings_parsed_count": "Count of IRS Form 990 XML returns parsed by Rainy City Labs.",
    "propublica_url": "Canonical ProPublica Nonprofit Explorer URL for the EIN.",
    "org_name": "Nonprofit organization name.",
    "org_city": "Nonprofit organization city.",
    "org_state": "Nonprofit organization state.",
    "match_source": "Origin of the search term used to match the EIN.",
    "matched_query": "Query text that produced the match.",
    "match_reason": "Rule summary explaining the facility-to-EIN match.",
    "tax_year": "Four-digit tax year of the filing.",
    "form_type": "IRS form type (990, 990EZ, 990PF).",
    "totrevenue": "Total revenue reported on the filing in USD.",
    "totfuncexpns": "Total functional expenses reported on the filing in USD.",
    "totassetsend": "Total assets at year end in USD.",
    "totliabend": "Total liabilities at year end in USD.",
    "totnetassetend": "Net assets or fund balances at year end in USD.",
    "totcntrbgfts": "Total contributions and grants in USD.",
    "totprgmrevnue": "Total program service revenue in USD.",
    "invstmntinc": "Investment income in USD.",
    "compnsatncurrofcr": "Compensation of current officers, directors, trustees, and key employees in USD.",
    "othrsalwages": "Other salaries and wages in USD.",
    "payrolltx": "Payroll taxes in USD.",
    "profndraising": "Professional fundraising fees in USD.",
    "xml_object_id": "IRS e-file XML object identifier.",
    "government_grants_amt": "Part VIII government grants amount parsed from XML in USD.",
    "program_service_revenue_xml": "Part VIII program service revenue parsed from XML in USD.",
    "program_service_expenses_amt": "Part IX program service expenses parsed from XML in USD.",
    "management_general_expenses_amt": "Part IX management and general expenses parsed from XML in USD.",
    "fundraising_expenses_amt": "Part IX fundraising expenses parsed from XML in USD.",
    "fees_management_amt": "Part IX management fees parsed from XML in USD.",
    "fees_legal_amt": "Part IX legal fees parsed from XML in USD.",
    "fees_accounting_amt": "Part IX accounting fees parsed from XML in USD.",
    "fees_lobbying_amt": "Part IX lobbying fees parsed from XML in USD.",
    "fees_other_prof_amt": "Part IX other professional fees parsed from XML in USD.",
    "employee_cnt": "Total employee count parsed from XML.",
    "volunteer_cnt": "Total volunteer count parsed from XML.",
    "top_program_revenue_descs": "Top Part VIII program service revenue descriptions from XML.",
    "top_contractors_json": "JSON array of top Part VII Section B independent contractors from XML.",
    "pdf_url": "ProPublica PDF URL for the filing when available.",
    "object_id": "IRS e-file XML object identifier for the source return.",
    "return_type": "IRS XML return type (990 or 990EZ).",
    "source_section": "XML section where the person row appeared (Part VII or Schedule J).",
    "person_name": "Individual name reported in the public filing or exclusion record.",
    "title": "Reported officer, director, or employee title.",
    "avg_hours_per_week": "Average hours per week devoted to the filing organization.",
    "avg_hours_related_org": "Average hours per week devoted to related organizations.",
    "is_trustee_or_director": "1 if marked as individual trustee or director, else 0.",
    "is_officer": "1 if marked as officer, else 0.",
    "is_key_employee": "1 if marked as key employee, else 0.",
    "is_highest_compensated": "1 if marked as highest compensated employee, else 0.",
    "is_former": "1 if marked as former officer, director, or key employee, else 0.",
    "reportable_comp_org": "Reportable W-2/1099 compensation from the filing organization in USD.",
    "reportable_comp_related": "Reportable compensation from related organizations in USD.",
    "other_comp": "Estimated other compensation from organization and related entities in USD.",
    "total_comp": "Sum of reportable and other compensation in USD.",
    "sched_j_base_comp": "Schedule J base compensation in USD.",
    "sched_j_bonus_comp": "Schedule J bonus and incentive compensation in USD.",
    "sched_j_other_reportable_comp": "Schedule J other reportable compensation in USD.",
    "sched_j_deferred_comp": "Schedule J retirement and deferred compensation in USD.",
    "sched_j_nontaxable_benefits": "Schedule J nontaxable benefits in USD.",
    "sched_j_total_comp": "Schedule J total compensation in USD.",
    "part": "Schedule R or Schedule L part identifier.",
    "related_name": "Related entity name disclosed on Schedule R.",
    "related_ein": "Related entity EIN disclosed on Schedule R.",
    "related_city": "Related entity city.",
    "related_state": "Related entity state.",
    "primary_activity": "Primary activity of the related entity.",
    "legal_domicile_state": "State or country of legal domicile.",
    "exempt_code_section": "Tax-exempt code section of the related organization.",
    "direct_controlling_entity": "Direct controlling entity declared on Schedule R.",
    "entity_type": "Entity classification (for example LLC, Corporation, Individual, Business).",
    "total_income": "Related entity total income in USD.",
    "end_of_year_assets": "Related entity end-of-year assets in USD.",
    "ownership_pct": "Declared percentage ownership in the related entity.",
    "transaction_type": "Schedule R Part V transaction code.",
    "transaction_amount": "Schedule R Part V intercompany transaction amount in USD.",
    "transaction_method": "Valuation method for the intercompany transaction.",
    "person_or_entity_name": "Interested person or entity named on Schedule L.",
    "relationship": "Relationship between interested person and filing organization.",
    "purpose_or_desc": "Description or purpose of the Schedule L loan, grant, or business transaction.",
    "amount": "Transaction or grant amount in USD.",
    "balance_due": "Loan balance due at year end in USD.",
    "original_principal": "Original loan principal amount in USD.",
    "default_ind": "1 if loan was reported in default, else 0.",
    "approved_by_board_ind": "1 if approved by governing body, else 0.",
    "written_agreement_ind": "1 if covered by written agreement, else 0.",
    "sharing_revenues_ind": "1 if transaction involved revenue sharing, else 0.",
    "license_key": "Composite key (STATE:AGENCY:LICENSE_NUMBER) identifying a state license record.",
    "bucket": "Harvesting pipeline group (ca, tx, ut, or other).",
    "agency": "Licensing or oversight state agency.",
    "license_number": "State-issued license or facility permit number.",
    "secondary_id": "Secondary agency identifier where present.",
    "facility_name": "Program or facility name as published by the state licensing agency.",
    "licensee_or_operator": "Licensed legal entity or operator recorded by the state.",
    "administrator_name": "Administrator or executive director listed on the public state license.",
    "facility_type": "State program or license category.",
    "program_category": "Sub-category or regulatory classification from the state.",
    "license_status": "State licensing status (for example Active, Closed, Revoked).",
    "county": "County name from the state licensing registry.",
    "capacity": "Licensed bed or client capacity.",
    "ages_or_population": "Licensed age range or population description.",
    "initial_license_date": "Initial licensing date reported by the state.",
    "closed_or_expiration_date": "Closure or license expiration date reported by the state.",
    "corrective_action": "Corrective action status or notes from state data.",
    "adverse_action": "Adverse licensing action notes from state data.",
    "conditions_on_permit": "Conditions or restrictions placed on the permit.",
    "total_inspections": "Reported inspection count for the license.",
    "total_citations": "Reported total citation count for the license.",
    "severe_citations": "Reported severe citation count for the license.",
    "source_dataset": "Harvester source dataset identifier.",
    "source_url": "Canonical public URL for the source record, agency portal, or docket.",
    "license_facility_name": "Facility name on the matched state license record.",
    "citation_id": "Deterministic unique identifier for the citation or enforcement record.",
    "record_type": "Citation, inspection finding, AB 388 summary, or enforcement sanction type.",
    "activity_id": "State inspection or investigation activity ID.",
    "activity_type": "Type of inspection or complaint investigation.",
    "citation_date": "Date of citation, inspection, or enforcement action (YYYY-MM-DD where available).",
    "citation_code": "Statutory or administrative regulation code cited.",
    "citation_title": "Short title or heading of the cited regulation.",
    "severity": "State-assigned severity level or risk weight.",
    "enforcement_action": "Enforcement measure imposed by the regulator.",
    "description": "Verbatim or structured citation narrative from the public state record.",
    "correction_status": "Reported compliance or correction status.",
    "correction_date": "Date the deficiency was marked corrected.",
    "penalty_amount_usd": "Monetary civil penalty in USD when assessed.",
    "is_severe": "1 if the citation meets severe harm or high-risk criteria, else 0.",
    "flags_json": "JSON array of normalized harm and enforcement category flags.",
    "flag_abuse": "1 if citation flags physical, emotional, or institutional abuse.",
    "flag_neglect": "1 if citation flags neglect.",
    "flag_sexual": "1 if citation flags sexual abuse, assault, or misconduct.",
    "flag_restraint": "1 if citation flags physical, mechanical, or chemical restraint.",
    "flag_seclusion": "1 if citation flags seclusion.",
    "flag_isolation": "1 if citation flags isolation.",
    "flag_death": "1 if citation flags a resident death.",
    "flag_suicide": "1 if citation flags suicide or self-harm.",
    "flag_injury": "1 if citation flags resident injury.",
    "flag_medical": "1 if citation flags medical or medication safety failures.",
    "flag_runaway": "1 if citation flags runaway or elopement.",
    "flag_supervision": "1 if citation flags supervision or staffing failures.",
    "flag_revocation_suspension": "1 if record flags license revocation, suspension, or probation.",
    "flag_background_check": "1 if citation flags staff background-check failures.",
    "flag_law_enforcement_arrest": "1 if citation flags law enforcement involvement or arrest.",
    "flag_staff_exclusion": "1 if citation flags staff exclusion or disqualification.",
    "case_id": "Unique identifier for the verified court case.",
    "classification": "Case or exclusion category (criminal_federal, criminal_state, civil_abuse_or_wrongful_death, civil_fraud_or_fca, oig_exclusion_fraud_or_other).",
    "is_criminal": "1 if the case is a criminal prosecution, else 0.",
    "death_related": "1 if the case involves a documented resident death, else 0.",
    "case_name": "Case caption or title.",
    "operator_name": "Corporate operator or defendant organization associated with the case.",
    "jurisdiction": "Federal or state jurisdiction indicator.",
    "court": "Court name where the case was filed or decided.",
    "docket_number": "Official docket or case number.",
    "date_filed": "Filing or decision date.",
    "outcome": "Recorded case disposition, plea, verdict, or settlement outcome.",
    "claims_json": "JSON array of charges or legal claims.",
    "summary": "Concise factual summary grounded in the linked primary source.",
    "source_name": "Source feed identifier (courtlistener_recap_v4, courtlistener_opinions_v4, doj_press_releases_api, verified_county_criminal_record, kids_over_profits_lawsuits).",
    "additional_urls_json": "JSON array of corroborating primary source URLs.",
    "match_tier": "Facility linkage verification tier.",
    "facility_ids_json": "JSON array of matched upstream facility_id integers.",
    "facility_names_json": "JSON array of matched facility names referenced in the case record.",
    "exclusion_id": "Unique identifier for the verified HHS OIG LEIE exclusion record.",
    "excl_type": "HHS OIG statutory exclusion authority code (for example 1128a1).",
    "excl_type_desc": "Description of the HHS OIG exclusion authority.",
    "excl_date": "Effective date of OIG exclusion (YYYY-MM-DD).",
    "reinstate_date": "Date of reinstatement if reinstated, else empty.",
    "is_reinstated": "1 if reinstated on the LEIE, else 0.",
    "linked_to_kop_facility": "1 if linked to an upstream facility_id via verified official match, else 0.",
    "matched_npi_2": "Associated organization NPI-2 where matched via an authorized official.",
    "business_name": "Excluded business name on the OIG LEIE.",
    "general_category": "General provider category on the OIG LEIE.",
    "specialty": "Provider specialty on the OIG LEIE.",
}

BANNED_WORDS_PATTERN = re.compile(
    r"\b(genuinely|rather than|moreover|furthermore|calls|land|load-bearing)\b",
    re.IGNORECASE,
)

SECRET_PATTERNS = [
    re.compile(r"gho_[A-Za-z0-9]{20,}"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    re.compile(r"COURTLISTENER_API_TOKEN\s*=\s*['\"]?[A-Za-z0-9]{16,}"),
]

FORBIDDEN_PHONE_TOKEN = re.compile(r"(phone|telephone|\bfax\b|fax_number)", re.IGNORECASE)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def scrub_practice_locations_json(raw: str | None) -> str:
    if not raw:
        return "[]"
    try:
        items = json.loads(raw)
    except Exception:
        return "[]"
    if not isinstance(items, list):
        return "[]"
    cleaned = []
    for item in items:
        if isinstance(item, dict):
            cleaned.append(
                {
                    k: v
                    for k, v in item.items()
                    if not FORBIDDEN_PHONE_TOKEN.search(str(k))
                }
            )
    return json.dumps(cleaned, ensure_ascii=False)


def build_public_sqlite(
    source_db: Path,
    public_sqlite: Path,
    release_tag: str,
    release_date: str,
    generated_at_utc: str,
    github_repo: str = DEFAULT_GITHUB_REPO,
) -> tuple[dict[str, int], dict[str, str], dict[str, Any]]:
    if public_sqlite.exists():
        public_sqlite.unlink()

    src = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    dst = sqlite3.connect(public_sqlite)
    try:
        dst.executescript(PUBLIC_SCHEMA_SQL)

        src_meta = dict(
            src.execute("SELECT key, value FROM build_metadata ORDER BY key").fetchall()
        )

        row_counts: dict[str, int] = {}
        for table in PUBLIC_HARVESTED_TABLES:
            dst_cols = [
                r[1] for r in dst.execute(f'PRAGMA table_info("{table}")').fetchall()
            ]
            select_sql = f'SELECT {", ".join(f"""\"{c}\"""" for c in dst_cols)} FROM "{table}"'
            insert_sql = (
                f'INSERT INTO "{table}" ({", ".join(f"""\"{c}\"""" for c in dst_cols)}) '
                f'VALUES ({", ".join("?" for _ in dst_cols)})'
            )

            loc_idx = (
                dst_cols.index("practice_locations_json")
                if table == "nppes_records" and "practice_locations_json" in dst_cols
                else None
            )

            batch: list[tuple[Any, ...]] = []
            count = 0
            for row in src.execute(select_sql):
                vals = list(row)
                if loc_idx is not None:
                    vals[loc_idx] = scrub_practice_locations_json(vals[loc_idx])
                batch.append(tuple(vals))
                count += 1
                if len(batch) >= 2000:
                    dst.executemany(insert_sql, batch)
                    batch.clear()
            if batch:
                dst.executemany(insert_sql, batch)
                batch.clear()
            row_counts[table] = count

        # Gather summary stats for metadata and documentation.
        summary_stats = {
            "unique_matched_nppes_facilities": dst.execute(
                "SELECT COUNT(DISTINCT facility_id) FROM facility_nppes_matches"
            ).fetchone()[0],
            "unique_matched_990_facilities": dst.execute(
                "SELECT COUNT(DISTINCT facility_id) FROM facility_990_matches"
            ).fetchone()[0],
            "unique_matched_license_facilities": dst.execute(
                "SELECT COUNT(DISTINCT facility_id) FROM facility_license_matches"
            ).fetchone()[0],
            "unique_matched_court_facilities": dst.execute(
                "SELECT COUNT(DISTINCT facility_id) FROM facility_court_matches"
            ).fetchone()[0],
            "unique_matched_oig_facilities": dst.execute(
                "SELECT COUNT(DISTINCT facility_id) FROM facility_oig_matches"
            ).fetchone()[0],
            "severe_citations_total": dst.execute(
                "SELECT COUNT(*) FROM inspection_citations WHERE is_severe = 1"
            ).fetchone()[0],
            "states_covered": dst.execute(
                "SELECT COUNT(DISTINCT state) FROM state_licenses"
            ).fetchone()[0],
            "criminal_cases_total": dst.execute(
                "SELECT COUNT(*) FROM court_cases WHERE is_criminal = 1"
            ).fetchone()[0],
            "civil_cases_total": dst.execute(
                "SELECT COUNT(*) FROM court_cases WHERE is_criminal = 0"
            ).fetchone()[0],
        }

        metadata_rows = [
            ("release_tag", release_tag),
            ("release_date", release_date),
            ("generated_at_utc", generated_at_utc),
            ("source_db_built_at_utc", src_meta.get("built_at_utc", "")),
            ("repository", f"https://github.com/{github_repo}"),
            ("website", WEBSITE_URL),
            ("contact_email", CONTACT_EMAIL),
            ("data_license", "CC BY 4.0"),
            ("code_license", "LicenseRef-MITNC-1.0"),
            (
                "upstream_attribution",
                "Kids Over Profits Open Data (CC BY-SA 4.0, https://kidsoverprofits.org/open-data/) and Unsilenced Facility Deaths (https://www.unsilenced.org/facility-deaths/)",
            ),
            ("kop_facilities_table_included", "false"),
            ("unsilenced_data_included", "false"),
            ("phone_columns_stripped", "true"),
            ("join_key", "facility_id (matches facilities[].id in upstream Kids Over Profits facilities.json)"),
        ]
        for tbl in PUBLIC_HARVESTED_TABLES:
            metadata_rows.append((f"count_{tbl}", str(row_counts[tbl])))

        dst.executemany(
            "INSERT INTO dataset_metadata (key, value) VALUES (?, ?)", metadata_rows
        )
        row_counts["dataset_metadata"] = len(metadata_rows)

        dst.commit()

        fk_errors = dst.execute("PRAGMA foreign_key_check").fetchall()
        if fk_errors:
            raise RuntimeError(f"Foreign key violations in public DB: {fk_errors[:5]}")
        integrity = dst.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError(f"PRAGMA integrity_check failed: {integrity}")

        dst.execute("VACUUM")
        dst.commit()
    finally:
        src.close()
        dst.close()

    return row_counts, src_meta, summary_stats


def compress_gzip(src_path: Path, dst_path: Path) -> None:
    with src_path.open("rb") as f_in, dst_path.open("wb") as raw_out:
        with gzip.GzipFile(
            filename=src_path.name, mode="wb", fileobj=raw_out, compresslevel=9, mtime=0
        ) as f_out:
            shutil.copyfileobj(f_in, f_out, length=1024 * 1024)


def export_table_to_csv_and_jsonl(
    conn: sqlite3.Connection, table: str, out_dir: Path
) -> tuple[Path, Path, int]:
    cols = [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")').fetchall()]
    csv_path = out_dir / f"{table}.csv"
    jsonl_path = out_dir / f"{table}.jsonl"

    json_col_indices = {i for i, c in enumerate(cols) if c.endswith("_json")}
    count = 0
    with (
        csv_path.open("w", encoding="utf-8", newline="") as f_csv,
        jsonl_path.open("w", encoding="utf-8") as f_jsonl,
    ):
        writer = csv.writer(f_csv)
        writer.writerow(cols)
        for row in conn.execute(f'SELECT * FROM "{table}"'):
            writer.writerow(["" if v is None else v for v in row])
            obj: dict[str, Any] = {}
            for i, c in enumerate(cols):
                val = row[i]
                if i in json_col_indices and isinstance(val, str):
                    try:
                        obj[c] = json.loads(val)
                    except Exception:
                        obj[c] = val
                else:
                    obj[c] = val
            f_jsonl.write(json.dumps(obj, ensure_ascii=False) + "\n")
            count += 1
    return csv_path, jsonl_path, count


def build_tar_gz_bundle(
    conn: sqlite3.Connection,
    bundle_spec: dict[str, Any],
    output_dir: Path,
    work_dir: Path,
) -> tuple[Path, dict[str, int]]:
    prefix = bundle_spec["prefix"]
    bundle_work = work_dir / prefix
    bundle_work.mkdir(parents=True, exist_ok=True)
    bundle_row_counts: dict[str, int] = {}
    exported_files: list[Path] = []

    for table in bundle_spec["tables"]:
        csv_p, jsonl_p, cnt = export_table_to_csv_and_jsonl(conn, table, bundle_work)
        bundle_row_counts[table] = cnt
        exported_files.extend([csv_p, jsonl_p])

    tar_path = output_dir / bundle_spec["filename"]
    with tar_path.open("wb") as raw_out:
        with gzip.GzipFile(
            filename="", mode="wb", fileobj=raw_out, compresslevel=9, mtime=0
        ) as gz_out:
            with tarfile.open(fileobj=gz_out, mode="w") as tf:
                for fp in sorted(exported_files):
                    arcname = f"{prefix}/{fp.name}"
                    ti = tf.gettarinfo(str(fp), arcname=arcname)
                    ti.uid = 0
                    ti.gid = 0
                    ti.uname = ""
                    ti.gname = ""
                    ti.mtime = 0
                    with fp.open("rb") as fh:
                        tf.addfile(ti, fh)

    # Free staging files immediately to keep peak disk usage small.
    shutil.rmtree(bundle_work)
    return tar_path, bundle_row_counts


def build_data_license_text(
    release_tag: str, release_date: str, github_repo: str = DEFAULT_GITHUB_REPO
) -> str:
    return f"""Rainy City Labs Public Dataset License ({release_tag}, {release_date})
========================================================================

1. Rainy City Labs Original Data Compilations and Linkage Tables (CC BY 4.0)

Unless noted otherwise in Section 2 or Section 3 below, the Rainy City Labs
compiled datasets, facility linkage tables, normalized harm flags, schemas,
and documentation in this release are licensed under the Creative Commons
Attribution 4.0 International License (CC BY 4.0).

To view the full legal code, visit:
https://creativecommons.org/licenses/by/4.0/legalcode

Summary of CC BY 4.0 terms:
- You are free to Share (copy and redistribute the material in any medium or
  format) and Adapt (remix, transform, and build upon the material) for any
  purpose, including commercial use.
- Attribution: You must give appropriate credit to Rainy City Labs
  (https://rainycitylabs.org), provide a link to the license, and indicate if
  changes were made. You may do so in any reasonable manner, but not in any
  way that suggests Rainy City Labs endorses you or your use.
- No additional restrictions: You may not apply legal terms or technological
  measures that legally restrict others from doing anything the license
  permits.
- No warranties: The dataset is provided as-is without warranties of any kind.

Recommended attribution:
  Rainy City Labs ({release_date}). Rainy City Labs Youth Residential Facility
  Public Registry Dataset ({release_tag}). Licensed under CC BY 4.0.
  https://github.com/{github_repo}/releases/tag/{release_tag}


2. Upstream Third-Party Open Data Subsets (CC BY-SA 4.0) and Non-Rehosted Data

This release does NOT re-host the Kids Over Profits mapped facilities directory
(facilities.json) or the Unsilenced Facility Deaths dataset. Researchers should
obtain facilities.json directly from Kids Over Profits Open Data
(https://kidsoverprofits.org/open-data/, CC BY-SA 4.0) and student death
records from Unsilenced (https://www.unsilenced.org/facility-deaths/), then
join on facility_id.

Portions of state_licenses and inspection_citations covering 25 US states
(rows tagged source_dataset in kop_open_data, kop_inspection_report, or
kop_severe_finding) and portions of court_cases (rows tagged source_name =
kids_over_profits_lawsuits) incorporate public state inspection and lawsuit
records compiled by Kids Over Profits Open Data. Those upstream subsets remain
subject to the Creative Commons Attribution-ShareAlike 4.0 International
License (CC BY-SA 4.0, https://creativecommons.org/licenses/by-sa/4.0/legalcode)
with attribution to Kids Over Profits (https://kidsoverprofits.org/open-data/).


3. Public US Federal and State Government Records

Underlying records harvested directly from US federal and state agencies (CMS
NPPES, IRS Form 990 XML and Exempt Organizations BMF via ProPublica Nonprofit
Explorer, HHS OIG LEIE, US Department of Justice press releases, federal and
state court filings via CourtListener / Free Law Project, California CHHS and
CDSS AB 388, Texas HHSC Socrata, North Carolina DHHS DHSR, and New York OMH
and OCFS) are public government records.


4. Pipeline Code and Reports

Source code, harvesting scripts, packaging scripts, reports, and public-records
request templates in the repository https://github.com/{github_repo} are
licensed separately under the MIT + NO CLAUDE License (MITNC-1.0,
SPDX-License-Identifier: LicenseRef-MITNC-1.0). See LICENSE in the repository.


5. Public Records Corrections Contact

To report data errors, submit updated public records, or request a correction,
contact {CONTACT_EMAIL} or visit {WEBSITE_URL}/#contact.
"""


def build_data_dictionary(
    conn: sqlite3.Connection,
    row_counts: dict[str, int],
    src_meta: dict[str, str],
    summary_stats: dict[str, Any],
    release_tag: str,
    release_date: str,
    github_repo: str = DEFAULT_GITHUB_REPO,
) -> str:
    tag_base = f"https://github.com/{github_repo}/releases/download/{release_tag}"
    release_url = f"https://github.com/{github_repo}/releases/tag/{release_tag}"
    lines: list[str] = []
    lines.append(f"# Rainy City Labs Public Dataset Dictionary ({release_tag})")
    lines.append("")
    lines.append(
        f"This document describes the Rainy City Labs public dataset release `{release_tag}` "
        f"(released {release_date}, built from verified SQLite snapshot `{src_meta.get('built_at_utc', '')}`, "
        f"published at `{release_url}`). "
        "It packages Rainy City Labs harvested federal registry records, nonprofit IRS Form 990 filings, "
        "state licensing and inspection records across 29 US states, verified federal and state court cases, "
        "and HHS OIG LEIE exclusions."
    )
    lines.append("")
    lines.append(
        "This release does not re-host the Kids Over Profits `facilities.json` directory or Unsilenced "
        "Facility Deaths data. All linkage tables carry an integer `facility_id` key so researchers can join "
        "these tables directly to upstream `facilities.json`."
    )
    lines.append("")
    lines.append("## Release Assets")
    lines.append("")
    lines.append("| Asset | Format | Download URL | Contents |")
    lines.append("| --- | --- | --- | --- |")
    lines.append(
        f"| `rainy_city_labs_public.sqlite.gz` | Gzipped SQLite 3 | `{tag_base}/rainy_city_labs_public.sqlite.gz` | Unified public database containing all 15 harvested tables plus `dataset_metadata` (0 Kids Over Profits `facilities` rows, 0 phone columns) |"
    )
    lines.append(
        f"| `nppes_bundle.tar.gz` | Tar-gzipped CSV and JSONL | `{tag_base}/nppes_bundle.tar.gz` | `nppes_records` and `facility_nppes_matches` (phone fields stripped) |"
    )
    lines.append(
        f"| `irs990_bundle.tar.gz` | Tar-gzipped CSV and JSONL | `{tag_base}/irs990_bundle.tar.gz` | `irs990_orgs`, `irs990_filings`, `irs990_people`, `irs990_schedule_r`, `irs990_schedule_l`, and `facility_990_matches` |"
    )
    lines.append(
        f"| `inspections_29states_bundle.tar.gz` | Tar-gzipped CSV and JSONL | `{tag_base}/inspections_29states_bundle.tar.gz` | `state_licenses`, `facility_license_matches`, and `inspection_citations` across 29 US states (phone field stripped) |"
    )
    lines.append(
        f"| `courts_and_oig_bundle.tar.gz` | Tar-gzipped CSV and JSONL | `{tag_base}/courts_and_oig_bundle.tar.gz` | `court_cases`, `facility_court_matches`, `oig_exclusions`, and `facility_oig_matches` |"
    )
    lines.append(
        f"| `DATA_LICENSE_CC_BY_4.0.txt` | Plain text | `{tag_base}/DATA_LICENSE_CC_BY_4.0.txt` | CC BY 4.0 data license, upstream CC BY-SA 4.0 attribution notice, and public-record scope |"
    )
    lines.append(
        f"| `DATA_DICTIONARY.md` | Markdown | `{tag_base}/DATA_DICTIONARY.md` | Exact row counts, column schemas, privacy redactions, upstream attribution, and join example |"
    )
    lines.append(
        f"| `release_manifest.json` | JSON | `{tag_base}/release_manifest.json` | Exact asset filenames, byte sizes, SHA-256 checksums, row counts, and GitHub Release download URLs |"
    )
    lines.append(
        f"| `SHA256SUMS.txt` | Plain text | `{tag_base}/SHA256SUMS.txt` | Standard `sha256sum` verification manifest for all release files |"
    )
    lines.append("")
    lines.append("## Exact Table Row Counts")
    lines.append("")
    lines.append("| Table | Rows | Primary Key | Description |")
    lines.append("| --- | ---: | --- | --- |")

    ordered_tables = ("dataset_metadata",) + PUBLIC_HARVESTED_TABLES
    for table in ordered_tables:
        col_info = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
        pk_cols = [c[1] for c in sorted((r for r in col_info if r[5] > 0), key=lambda r: r[5])]
        pk_str = ", ".join(pk_cols) if len(pk_cols) == 1 else f"({', '.join(pk_cols)})"
        lines.append(
            f"| `{table}` | {row_counts[table]:,} | `{pk_str}` | {TABLE_DESCRIPTIONS[table]} |"
        )

    lines.append("")
    lines.append("### Coverage Snapshot")
    lines.append("")
    lines.append(
        f"- Unique `facility_id` keys matched to CMS NPPES (`facility_nppes_matches`): `{summary_stats['unique_matched_nppes_facilities']:,}`"
    )
    lines.append(
        f"- Unique `facility_id` keys matched to IRS Form 990 (`facility_990_matches`): `{summary_stats['unique_matched_990_facilities']:,}`"
    )
    lines.append(
        f"- Unique `facility_id` keys matched to state licenses (`facility_license_matches`): `{summary_stats['unique_matched_license_facilities']:,}` across `{summary_stats['states_covered']}` US states"
    )
    lines.append(
        f"- Severe inspection citations (`is_severe = 1`): `{summary_stats['severe_citations_total']:,}` of `{row_counts['inspection_citations']:,}` total citations"
    )
    lines.append(
        f"- Verified court cases (`court_cases`): `{row_counts['court_cases']:,}` (`{summary_stats['criminal_cases_total']:,}` criminal, `{summary_stats['civil_cases_total']:,}` civil) across `{summary_stats['unique_matched_court_facilities']:,}` unique `facility_id` keys"
    )
    lines.append(
        f"- Verified HHS OIG LEIE exclusions (`oig_exclusions`): `{row_counts['oig_exclusions']:,}` (`{summary_stats['unique_matched_oig_facilities']:,}` unique `facility_id` keys linked via authorized officials)"
    )
    lines.append("")
    lines.append("## Privacy and Redaction Notes")
    lines.append("")
    lines.append(
        "All telephone and fax fields have been removed from the public SQLite database and from every CSV and JSONL bundle export. "
        "Specifically, `authorized_official_telephone` / `authorized_official_phone`, `official_phone`, `practice_phone`, `phone`, "
        "`state_licenses.phone`, and `telephone_number` / `fax_number` entries inside `nppes_records.practice_locations_json` are omitted. "
        "No personal email addresses, residential addresses, Social Security numbers, or API tokens appear in any table."
    )
    lines.append("")
    lines.append("## Upstream Sources and Attribution")
    lines.append("")
    lines.append(
        "Rainy City Labs compiles and links public records around upstream facility identifiers without re-hosting core upstream directories:"
    )
    lines.append("")
    lines.append(
        "- **Kids Over Profits Open Data** (`https://kidsoverprofits.org/open-data/`, CC BY-SA 4.0) supplies the upstream US facility directory (`facilities.json`, NOT re-hosted here) whose integer `id` serves as the `facility_id` join key across all Rainy City Labs match tables. Inspection records tagged `kop_open_data`, `kop_inspection_report`, or `kop_severe_finding` across 25 states and lawsuit records tagged `kids_over_profits_lawsuits` derive from Kids Over Profits Open Data and carry CC BY-SA 4.0 attribution."
    )
    lines.append(
        "- **Unsilenced Facility Deaths** (`https://www.unsilenced.org/facility-deaths/`) documents student deaths referenced upstream in `facilities.json` (NOT re-hosted here)."
    )
    lines.append(
        "- **CMS NPPES REST API v2.1** (`https://npiregistry.cms.hhs.gov/`) supplies public NPI-2 organization enrollments, taxonomies, and authorized officials."
    )
    lines.append(
        "- **IRS Form 990 XML and Exempt Organizations BMF via ProPublica Nonprofit Explorer** (`https://projects.propublica.org/nonprofits/`) supplies nonprofit financial filings, Part VII and Schedule J compensation, Schedule R related entities, and Schedule L insider transactions."
    )
    lines.append(
        "- **State Licensing and Inspection Portals** supply direct public state records for California (CHHS Open Data, CDSS AB 388, DHCS, CDPH), Texas (HHSC Socrata), North Carolina (DHHS DHSR MHLCS), and New York (OMH and OCFS Socrata), alongside 25 additional states indexed via Kids Over Profits Open Data."
    )
    lines.append(
        "- **CourtListener / Free Law Project** (`https://www.courtlistener.com/`), **US Department of Justice Press Releases** (`https://www.justice.gov/`), **verified county criminal records**, and **HHS OIG LEIE** (`https://oig.hhs.gov/exclusions/`) supply verified criminal prosecutions, civil lawsuits, and federal healthcare exclusions."
    )
    lines.append("")
    lines.append("## Joining to Upstream `facilities.json`")
    lines.append("")
    lines.append(
        "Download `facilities.json` from Kids Over Profits Open Data, decompress `rainy_city_labs_public.sqlite.gz`, "
        "and join on `facility_id` in Python:"
    )
    lines.append("")
    lines.append("```python")
    lines.append("import json, sqlite3")
    lines.append("")
    lines.append('facilities = {f["id"]: f for f in json.load(open("facilities.json"))["facilities"]}')
    lines.append('conn = sqlite3.connect("rainy_city_labs_public.sqlite")')
    lines.append('rows = conn.execute("""')
    lines.append("    SELECT fl.facility_id, COUNT(ic.citation_id) AS cites, SUM(ic.is_severe) AS severe")
    lines.append("    FROM facility_license_matches fl JOIN inspection_citations ic ON ic.license_key = fl.license_key")
    lines.append("    GROUP BY fl.facility_id ORDER BY severe DESC LIMIT 10")
    lines.append('""").fetchall()')
    lines.append('for fid, cites, severe in rows:')
    lines.append('    f = facilities.get(fid, {})')
    lines.append('    print(fid, f.get("n"), f.get("st"), f"citations={cites}", f"severe={severe}")')
    lines.append("```")
    lines.append("")
    lines.append("## Table Schemas")
    lines.append("")

    for table in ordered_tables:
        col_info = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
        fks = {
            r[3]: f"{r[2]}({r[4]})"
            for r in conn.execute(f'PRAGMA foreign_key_list("{table}")').fetchall()
        }
        lines.append(f"### `{table}` ({row_counts[table]:,} rows)")
        lines.append("")
        lines.append(TABLE_DESCRIPTIONS[table])
        lines.append("")
        lines.append("| Column | Type | Key | Description |")
        lines.append("| --- | --- | --- | --- |")
        for _, col_name, col_type, notnull, _default, pk_pos in col_info:
            key_parts = []
            if pk_pos > 0:
                key_parts.append("PK")
            if col_name in fks:
                key_parts.append(f"FK -> {fks[col_name]}")
            elif col_name == "facility_id":
                key_parts.append("Join key -> upstream facilities.json id")
            key_str = "; ".join(key_parts) if key_parts else "-"
            desc = COLUMN_DESCRIPTIONS.get(col_name, "Public record field from source registry.")
            lines.append(f"| `{col_name}` | `{col_type}` | {key_str} | {desc} |")
        lines.append("")

    lines.append("## Public Records Corrections Contact")
    lines.append("")
    lines.append(
        f"To report an error in a matched record, submit certified public records, or request a correction, "
        f"email `{CONTACT_EMAIL}` or visit `{WEBSITE_URL}/#contact`. "
        "Corrections backed by official agency or court documentation are reviewed and logged in the next release."
    )
    lines.append("")
    return "\n".join(lines)


def lint_markdown_text(text: str, label: str) -> list[str]:
    errors: list[str] = []
    if "\u2014" in text:
        errors.append(f"{label}: contains em dash")
    if "\u2013" in text:
        errors.append(f"{label}: contains en dash")

    in_code_block = False
    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue
        if stripped.startswith("#") and ":" in stripped:
            errors.append(f"{label}:{lineno}: heading contains colon: {stripped}")
        # Check banned words outside inline code spans and URLs.
        prose_only = re.sub(r"`[^`]*`", " ", line)
        prose_only = re.sub(r"https?://\S+", " ", prose_only)
        m = BANNED_WORDS_PATTERN.search(prose_only)
        if m:
            errors.append(f"{label}:{lineno}: banned word '{m.group(0)}'")
    return errors


def verify_release(
    output_dir: Path,
    source_db: Path,
    expected_row_counts: dict[str, int],
) -> dict[str, Any]:
    # 1. Verify SHA256SUMS.txt matches every listed file.
    sums_path = output_dir / "SHA256SUMS.txt"
    checked_files: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        digest, fname = line.split("  ", 1)
        fp = output_dir / fname
        if not fp.exists():
            raise RuntimeError(f"Missing file listed in SHA256SUMS.txt: {fname}")
        actual = sha256_file(fp)
        if actual != digest:
            raise RuntimeError(f"SHA256 mismatch for {fname}: expected {digest}, got {actual}")
        checked_files[fname] = actual

    # 2. Verify decompressed public SQLite DB.
    sqlite_gz = output_dir / "rainy_city_labs_public.sqlite.gz"
    with tempfile.TemporaryDirectory(dir=output_dir) as tmpdir:
        tmp_db = Path(tmpdir) / "verify.sqlite"
        with gzip.open(sqlite_gz, "rb") as f_in, tmp_db.open("wb") as f_out:
            shutil.copyfileobj(f_in, f_out, length=1024 * 1024)

        conn = sqlite3.connect(f"file:{tmp_db}?mode=ro", uri=True)
        try:
            integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(f"Public SQLite integrity_check failed: {integrity}")
            fk_issues = conn.execute("PRAGMA foreign_key_check").fetchall()
            if fk_issues:
                raise RuntimeError(f"Public SQLite foreign_key_check failed: {fk_issues[:5]}")

            tables = sorted(
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            )
            expected_tables = sorted(("dataset_metadata",) + PUBLIC_HARVESTED_TABLES)
            if tables != expected_tables:
                raise RuntimeError(f"Unexpected table list: {tables} != {expected_tables}")
            if "facilities" in tables:
                raise RuntimeError("Kids Over Profits facilities table found in public SQLite")

            phone_cols: list[str] = []
            for t in tables:
                cnt = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
                if cnt != expected_row_counts[t]:
                    raise RuntimeError(f"Row count mismatch on {t}: {cnt} != {expected_row_counts[t]}")
                for col in conn.execute(f'PRAGMA table_info("{t}")').fetchall():
                    if FORBIDDEN_PHONE_TOKEN.search(col[1]):
                        phone_cols.append(f"{t}.{col[1]}")
            if phone_cols:
                raise RuntimeError(f"Forbidden phone columns found in public SQLite: {phone_cols}")

            # Verify practice_locations_json has zero phone/fax keys.
            for (loc_json,) in conn.execute(
                "SELECT practice_locations_json FROM nppes_records WHERE practice_locations_json != '[]'"
            ):
                items = json.loads(loc_json)
                for item in items:
                    for k in item.keys():
                        if FORBIDDEN_PHONE_TOKEN.search(str(k)):
                            raise RuntimeError(f"Forbidden key in practice_locations_json: {k}")
        finally:
            conn.close()

    # 3. Verify tar.gz bundles for phone fields, KOP columns, and row counts.
    forbidden_kop_cols = {
        "facility_deaths",
        "facility_address",
        "facility_operators",
        "facility_status",
        "death_sources_json",
        "death_notes_json",
    }
    for spec in BUNDLES:
        tar_path = output_dir / spec["filename"]
        with tarfile.open(tar_path, "r:gz") as tf:
            members = {m.name: m for m in tf.getmembers() if m.isfile()}
            for table in spec["tables"]:
                csv_name = f"{spec['prefix']}/{table}.csv"
                jsonl_name = f"{spec['prefix']}/{table}.jsonl"
                if csv_name not in members or jsonl_name not in members:
                    raise RuntimeError(f"Bundle {tar_path.name} missing {csv_name} or {jsonl_name}")

                f_csv = tf.extractfile(members[csv_name])
                assert f_csv is not None
                reader = csv.reader(io.TextIOWrapper(f_csv, encoding="utf-8", newline=""))
                header = next(reader)
                for col in header:
                    if FORBIDDEN_PHONE_TOKEN.search(col):
                        raise RuntimeError(f"Phone column in {tar_path.name}:{csv_name}: {col}")
                    if col in forbidden_kop_cols:
                        raise RuntimeError(f"KOP column in {tar_path.name}:{csv_name}: {col}")
                csv_rows = sum(1 for _ in reader)
                if csv_rows != expected_row_counts[table]:
                    raise RuntimeError(
                        f"CSV row count mismatch in {csv_name}: {csv_rows} != {expected_row_counts[table]}"
                    )

                f_jsonl = tf.extractfile(members[jsonl_name])
                assert f_jsonl is not None
                jsonl_rows = 0
                for raw_line in io.TextIOWrapper(f_jsonl, encoding="utf-8"):
                    if not raw_line.strip():
                        continue
                    jsonl_rows += 1
                    if jsonl_rows <= 25:
                        obj = json.loads(raw_line)
                        for k in obj.keys():
                            if FORBIDDEN_PHONE_TOKEN.search(str(k)):
                                raise RuntimeError(f"Phone key in {jsonl_name}: {k}")
                            if k in forbidden_kop_cols:
                                raise RuntimeError(f"KOP key in {jsonl_name}: {k}")
                if jsonl_rows != expected_row_counts[table]:
                    raise RuntimeError(
                        f"JSONL row count mismatch in {jsonl_name}: {jsonl_rows} != {expected_row_counts[table]}"
                    )

    # 4. Secret scan on text outputs + env token check.
    env_token = os.environ.get("COURTLISTENER_API_TOKEN", "").strip()
    text_files = [
        output_dir / "DATA_LICENSE_CC_BY_4.0.txt",
        output_dir / "DATA_DICTIONARY.md",
        output_dir / "release_manifest.json",
        output_dir / "SHA256SUMS.txt",
    ]
    for tfp in text_files:
        txt = tfp.read_text(encoding="utf-8")
        if env_token and len(env_token) >= 8 and env_token in txt:
            raise RuntimeError(f"Secret COURTLISTENER_API_TOKEN leaked in {tfp.name}")
        for pat in SECRET_PATTERNS:
            if pat.search(txt):
                raise RuntimeError(f"Secret pattern {pat.pattern} matched in {tfp.name}")

    # 5. Prose lint on DATA_DICTIONARY.md.
    dict_text = (output_dir / "DATA_DICTIONARY.md").read_text(encoding="utf-8")
    lint_errors = lint_markdown_text(dict_text, "DATA_DICTIONARY.md")
    if lint_errors:
        raise RuntimeError("Markdown lint errors:\n" + "\n".join(lint_errors))

    # 6. Size and disk space check.
    total_bytes = sum(p.stat().st_size for p in output_dir.iterdir() if p.is_file())
    if total_bytes > 120 * 1024 * 1024:
        raise RuntimeError(
            f"Release directory exceeds 120 MiB budget: {total_bytes / (1024 * 1024):.2f} MiB"
        )
    usage = shutil.disk_usage("/")
    return {
        "integrity_check": "ok",
        "foreign_key_violations": 0,
        "kop_facilities_rows": 0,
        "phone_columns": 0,
        "secrets_found": 0,
        "lint_errors": 0,
        "verified_sha256_files": len(checked_files),
        "total_release_bytes": total_bytes,
        "total_release_mb": round(total_bytes / (1024 * 1024), 2),
        "root_free_gb": round(usage.free / (1024 ** 3), 2),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Package the public Rainy City Labs dataset release."
    )
    parser.add_argument("--source-db", type=Path, default=DEFAULT_SOURCE_DB)
    parser.add_argument("--release-tag", default=DEFAULT_RELEASE_TAG)
    parser.add_argument("--release-date", default=DEFAULT_RELEASE_DATE)
    parser.add_argument("--github-repo", default=DEFAULT_GITHUB_REPO)
    parser.add_argument("--output-dir", type=Path, default=None)
    args = parser.parse_args()

    output_dir = args.output_dir or (REPO_ROOT / "dist" / f"release-{args.release_tag}")
    if output_dir.exists():
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    generated_at_utc = datetime.now(timezone.utc).isoformat()
    work_dir = Path(tempfile.mkdtemp(prefix="rcl_pkg_", dir=output_dir))

    try:
        public_sqlite = work_dir / "rainy_city_labs_public.sqlite"
        row_counts, src_meta, summary_stats = build_public_sqlite(
            source_db=args.source_db,
            public_sqlite=public_sqlite,
            release_tag=args.release_tag,
            release_date=args.release_date,
            generated_at_utc=generated_at_utc,
            github_repo=args.github_repo,
        )

        sqlite_gz = output_dir / "rainy_city_labs_public.sqlite.gz"
        compress_gzip(public_sqlite, sqlite_gz)

        pub_conn = sqlite3.connect(f"file:{public_sqlite}?mode=ro", uri=True)
        try:
            bundle_results: list[tuple[dict[str, Any], Path, dict[str, int]]] = []
            for spec in BUNDLES:
                tar_path, b_counts = build_tar_gz_bundle(pub_conn, spec, output_dir, work_dir)
                bundle_results.append((spec, tar_path, b_counts))

            license_path = output_dir / "DATA_LICENSE_CC_BY_4.0.txt"
            license_path.write_text(
                build_data_license_text(args.release_tag, args.release_date, args.github_repo),
                encoding="utf-8",
            )

            dict_path = output_dir / "DATA_DICTIONARY.md"
            dict_path.write_text(
                build_data_dictionary(
                    pub_conn,
                    row_counts,
                    src_meta,
                    summary_stats,
                    args.release_tag,
                    args.release_date,
                    args.github_repo,
                ),
                encoding="utf-8",
            )
        finally:
            pub_conn.close()
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)

    # Assemble release_manifest.json for the 7 content assets.
    tag_base = f"https://github.com/{args.github_repo}/releases/download/{args.release_tag}"
    assets: list[dict[str, Any]] = []

    def add_asset(
        path: Path,
        fmt: str,
        description: str,
        tables: list[str],
        r_counts: dict[str, int],
    ) -> None:
        assets.append(
            {
                "filename": path.name,
                "bytes": path.stat().st_size,
                "sha256": sha256_file(path),
                "download_url": f"{tag_base}/{path.name}",
                "format": fmt,
                "description": description,
                "tables": tables,
                "row_counts": r_counts,
            }
        )

    all_public_tables = ["dataset_metadata"] + list(PUBLIC_HARVESTED_TABLES)
    add_asset(
        sqlite_gz,
        "sqlite3+gzip",
        "Unified Rainy City Labs public SQLite database (15 harvested tables plus dataset_metadata; no Kids Over Profits facilities table; phone fields stripped)",
        all_public_tables,
        {t: row_counts[t] for t in all_public_tables},
    )
    for spec, tar_path, b_counts in bundle_results:
        add_asset(
            tar_path,
            "tar+gzip (csv, jsonl)",
            spec["description"],
            spec["tables"],
            b_counts,
        )
    add_asset(
        output_dir / "DATA_LICENSE_CC_BY_4.0.txt",
        "text/plain",
        "CC BY 4.0 data license, upstream CC BY-SA 4.0 attribution notice, and public-record scope",
        [],
        {},
    )
    add_asset(
        output_dir / "DATA_DICTIONARY.md",
        "text/markdown",
        "Public dataset dictionary with exact row counts, schemas, upstream attribution, join snippet, and corrections contact",
        [],
        {},
    )

    manifest_path = output_dir / "release_manifest.json"
    manifest = {
        "release_tag": args.release_tag,
        "release_date": args.release_date,
        "generated_at_utc": generated_at_utc,
        "source_db_built_at_utc": src_meta.get("built_at_utc", ""),
        "repository": args.github_repo,
        "release_url": f"https://github.com/{args.github_repo}/releases/tag/{args.release_tag}",
        "manifest_url": f"{tag_base}/release_manifest.json",
        "sha256sums_url": f"{tag_base}/SHA256SUMS.txt",
        "data_license": "CC BY 4.0",
        "code_license": "LicenseRef-MITNC-1.0",
        "contact_email": CONTACT_EMAIL,
        "upstream_not_rehosted": [
            {
                "name": "Kids Over Profits Open Data (facilities.json)",
                "url": "https://kidsoverprofits.org/open-data/",
                "license": "CC BY-SA 4.0",
            },
            {
                "name": "Unsilenced Facility Deaths",
                "url": "https://www.unsilenced.org/facility-deaths/",
            },
        ],
        "privacy_redactions": {
            "phone_columns_stripped": True,
            "stripped_columns": {k: sorted(v) for k, v in STRIPPED_COLUMNS.items()},
            "stripped_json_keys": ["practice_locations_json[].telephone_number", "practice_locations_json[].fax_number"],
        },
        "summary_stats": summary_stats,
        "table_row_counts": {t: row_counts[t] for t in all_public_tables},
        "total_content_asset_bytes": sum(a["bytes"] for a in assets),
        "assets": assets,
    }
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Write SHA256SUMS.txt covering all 7 assets plus release_manifest.json.
    sum_targets = sorted(
        [output_dir / a["filename"] for a in assets] + [manifest_path],
        key=lambda p: p.name,
    )
    sums_lines = [f"{sha256_file(p)}  {p.name}" for p in sum_targets]
    (output_dir / "SHA256SUMS.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    verification = verify_release(output_dir, args.source_db, row_counts)
    print(json.dumps({"output_dir": str(output_dir), "verification": verification}, indent=2))


if __name__ == "__main__":
    main()
