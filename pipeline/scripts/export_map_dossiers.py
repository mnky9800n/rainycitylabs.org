#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
# Copyright (c) 2026 Rainy City Labs (John M. Aiken)
"""Export static map enrichment summary and sharded facility dossiers from SQLite."""

from __future__ import annotations

import argparse
import contextlib
import gzip
import json
import re
import shutil
import sqlite3
import tempfile
from collections import defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

DEFAULT_DB = Path("/home/mnky9800n/repos/rainy-city-labs-data/data/rainy_city_labs.sqlite")
DEFAULT_OUT_DIR = Path("/home/mnky9800n/repos/rainycitylabs.org/data")

HARM_FLAG_COLUMNS: list[tuple[str, str]] = [
    ("flag_death", "death"),
    ("flag_suicide", "suicide"),
    ("flag_sexual", "sexual"),
    ("flag_abuse", "abuse"),
    ("flag_restraint", "restraint"),
    ("flag_seclusion", "seclusion"),
    ("flag_isolation", "isolation"),
    ("flag_neglect", "neglect"),
    ("flag_injury", "injury"),
    ("flag_medical", "medical"),
    ("flag_runaway", "runaway"),
    ("flag_supervision", "supervision"),
    ("flag_law_enforcement_arrest", "law_enforcement_arrest"),
    ("flag_revocation_suspension", "revocation_suspension"),
    ("flag_staff_exclusion", "staff_exclusion"),
    ("flag_background_check", "background_check"),
]

OIG_EXCL_TYPE_LABELS: dict[str, str] = {
    "1128a1": "1128(a)(1) Program-related fraud conviction",
    "1128a2": "1128(a)(2) Patient abuse or neglect conviction",
    "1128a3": "1128(a)(3) Felony healthcare fraud conviction",
    "1128a4": "1128(a)(4) Felony controlled substance conviction",
    "1128b1": "1128(b)(1) Misdemeanor fraud or obstruction",
    "1128b4": "1128(b)(4) License revocation or suspension",
    "1128b5": "1128(b)(5) Exclusion from federal or state health program",
    "1128b7": "1128(b)(7) Fraud, kickbacks, or prohibited activities",
    "1128b8": "1128(b)(8) Entities controlled by a sanctioned individual",
    "1128b14": "1128(b)(14) Default on health education loan",
}

WHITESPACE_RE = re.compile(r"\s+")


def clean_text(value: Any, max_len: int | None = None) -> str:
    if value is None:
        return ""
    text = WHITESPACE_RE.sub(" ", str(value)).strip()
    if max_len is not None and len(text) > max_len:
        cut = text[: max_len - 3].rsplit(" ", 1)[0]
        if len(cut) < max_len // 2:
            cut = text[: max_len - 3]
        return cut.rstrip(" ,;.") + "..."
    return text


def normalize_person_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


def table_exists(conn: sqlite3.Connection, table_name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table_name,),
    ).fetchone()
    return row is not None


def table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    return {
        row[1]
        for row in conn.execute(f'PRAGMA table_info("{table_name}")').fetchall()
    }


def extract_facility_ids_from_row(row: dict[str, Any]) -> list[int]:
    ids: list[int] = []
    if row.get("facility_id") is not None:
        try:
            ids.append(int(row["facility_id"]))
        except (TypeError, ValueError):
            pass
    raw_list = row.get("facility_ids_json") or row.get("facility_ids")
    if raw_list:
        parsed: Any = raw_list
        if isinstance(raw_list, str):
            try:
                parsed = json.loads(raw_list)
            except json.JSONDecodeError:
                parsed = [part.strip() for part in raw_list.split(",") if part.strip()]
        if isinstance(parsed, list):
            for val in parsed:
                try:
                    fid = int(val)
                    if fid not in ids:
                        ids.append(fid)
                except (TypeError, ValueError):
                    pass
    return ids


def is_criminal_case(row: dict[str, Any]) -> bool:
    for key in ("is_criminal", "criminal"):
        val = row.get(key)
        if isinstance(val, bool):
            return val
        if isinstance(val, int) and val in (0, 1):
            return bool(val)
    classification = str(
        row.get("classification")
        or row.get("case_classification")
        or row.get("case_type")
        or ""
    ).lower()
    return classification.startswith("criminal") or "criminal" in classification


def load_court_cases(conn: sqlite3.Connection) -> dict[int, list[dict[str, Any]]]:
    by_facility: dict[int, list[dict[str, Any]]] = defaultdict(list)
    if not table_exists(conn, "court_cases"):
        return by_facility

    cols = table_columns(conn, "court_cases")
    join_table = None
    for candidate in ("facility_court_matches", "facility_court_cases", "court_case_facilities"):
        if table_exists(conn, candidate):
            join_table = candidate
            break

    case_id_col = "case_id" if "case_id" in cols else ("id" if "id" in cols else None)

    conn.row_factory = sqlite3.Row
    rows_with_fid: list[tuple[int, dict[str, Any]]] = []

    if join_table and case_id_col:
        jcols = table_columns(conn, join_table)
        j_case_col = "case_id" if "case_id" in jcols else ("court_case_id" if "court_case_id" in jcols else None)
        if j_case_col and "facility_id" in jcols:
            extra_match_tier = ", j.match_tier AS join_match_tier" if "match_tier" in jcols else ""
            sql = (
                f'SELECT j.facility_id AS join_facility_id{extra_match_tier}, c.* '
                f'FROM "{join_table}" j JOIN court_cases c ON c."{case_id_col}" = j."{j_case_col}"'
            )
            for r in conn.execute(sql).fetchall():
                d = dict(r)
                fid = int(d["join_facility_id"])
                if d.get("join_match_tier") and not d.get("match_tier"):
                    d["match_tier"] = d["join_match_tier"]
                rows_with_fid.append((fid, d))

    if not rows_with_fid:
        for r in conn.execute("SELECT * FROM court_cases").fetchall():
            d = dict(r)
            for fid in extract_facility_ids_from_row(d):
                rows_with_fid.append((fid, d))

    seen: dict[int, set[str]] = defaultdict(set)
    for fid, d in rows_with_fid:
        case_name = clean_text(
            d.get("case_name") or d.get("title") or d.get("caption") or d.get("defendant") or "",
            220,
        )
        docket = clean_text(d.get("docket_number") or d.get("docket") or "", 100)
        source_url = clean_text(d.get("source_url") or d.get("url") or "")
        dedup_key = str(d.get("case_id") or d.get("id") or f"{case_name}|{docket}|{source_url}")
        if dedup_key in seen[fid]:
            continue
        seen[fid].add(dedup_key)

        classification = clean_text(
            d.get("classification") or d.get("case_classification") or d.get("case_type") or ""
        )
        criminal = is_criminal_case(d)
        record: dict[str, Any] = {
            "classification": classification or ("criminal" if criminal else "civil"),
            "is_criminal": criminal,
            "case_name": case_name,
            "court": clean_text(d.get("court") or d.get("jurisdiction") or "", 160),
            "docket_number": docket,
            "date_filed": clean_text(d.get("date_filed") or d.get("filing_date") or d.get("date") or "", 32),
            "summary": clean_text(d.get("summary") or d.get("description") or d.get("charges") or "", 650),
            "source_url": source_url,
        }
        status = clean_text(d.get("status") or d.get("disposition") or d.get("outcome") or "", 120)
        if status:
            record["status"] = status
        match_tier = clean_text(d.get("match_tier") or d.get("confidence_tier") or "", 60)
        if match_tier:
            record["match_tier"] = match_tier
        source = clean_text(d.get("source") or d.get("source_name") or "", 80)
        if source:
            record["source"] = source
        by_facility[fid].append(record)

    for fid in by_facility:
        by_facility[fid].sort(
            key=lambda x: (1 if x["is_criminal"] else 0, x.get("date_filed") or "", x.get("case_name") or ""),
            reverse=True,
        )
    return by_facility


def load_oig_exclusions(conn: sqlite3.Connection) -> dict[int, list[dict[str, Any]]]:
    by_facility: dict[int, list[dict[str, Any]]] = defaultdict(list)
    if not table_exists(conn, "oig_exclusions"):
        return by_facility

    cols = table_columns(conn, "oig_exclusions")
    join_table = None
    for candidate in ("facility_oig_matches", "facility_oig_exclusions", "oig_exclusion_facilities"):
        if table_exists(conn, candidate):
            join_table = candidate
            break

    excl_id_col = "exclusion_id" if "exclusion_id" in cols else ("id" if "id" in cols else None)

    conn.row_factory = sqlite3.Row
    rows_with_fid: list[tuple[int, dict[str, Any]]] = []

    if join_table and excl_id_col:
        jcols = table_columns(conn, join_table)
        j_excl_col = (
            "exclusion_id"
            if "exclusion_id" in jcols
            else ("oig_exclusion_id" if "oig_exclusion_id" in jcols else None)
        )
        if j_excl_col and "facility_id" in jcols:
            extra_match_tier = ", j.match_tier AS join_match_tier" if "match_tier" in jcols else ""
            sql = (
                f'SELECT j.facility_id AS join_facility_id{extra_match_tier}, o.* '
                f'FROM "{join_table}" j JOIN oig_exclusions o ON o."{excl_id_col}" = j."{j_excl_col}"'
            )
            for r in conn.execute(sql).fetchall():
                d = dict(r)
                fid = int(d["join_facility_id"])
                if d.get("join_match_tier") and not d.get("match_tier"):
                    d["match_tier"] = d["join_match_tier"]
                rows_with_fid.append((fid, d))

    if not rows_with_fid:
        for r in conn.execute("SELECT * FROM oig_exclusions").fetchall():
            d = dict(r)
            for fid in extract_facility_ids_from_row(d):
                rows_with_fid.append((fid, d))

    seen: dict[int, set[str]] = defaultdict(set)
    for fid, d in rows_with_fid:
        entity_name = clean_text(
            d.get("busname") or d.get("entity_name") or d.get("business_name") or d.get("matched_name") or "",
            180,
        )
        person_parts = [
            clean_text(d.get("firstname") or d.get("first_name") or ""),
            clean_text(d.get("midname") or d.get("middle_name") or ""),
            clean_text(d.get("lastname") or d.get("last_name") or ""),
        ]
        person_name = clean_text(
            d.get("person_name") or d.get("full_name") or " ".join(p for p in person_parts if p),
            160,
        )
        excl_type = clean_text(d.get("excltype") or d.get("excl_type") or d.get("exclusion_type") or "", 40)
        excl_date = clean_text(d.get("excldate") or d.get("excl_date") or d.get("exclusion_date") or "", 32)
        dedup_key = str(
            d.get("exclusion_id")
            or d.get("id")
            or f"{entity_name}|{person_name}|{excl_type}|{excl_date}"
        )
        if dedup_key in seen[fid]:
            continue
        seen[fid].add(dedup_key)

        normalized_code = re.sub(r"[^a-z0-9]", "", excl_type.lower())
        excl_label = clean_text(
            d.get("excl_type_label") or d.get("excl_type_desc") or OIG_EXCL_TYPE_LABELS.get(normalized_code, excl_type),
            160,
        )
        classification = clean_text(
            d.get("classification")
            or ("oig_exclusion_patient_abuse" if normalized_code == "1128a2" else "oig_exclusion_fraud_or_other")
        )
        source_url = clean_text(
            d.get("source_url") or d.get("url") or "https://exclusions.oig.hhs.gov/"
        )
        record: dict[str, Any] = {
            "classification": classification,
            "excl_type": excl_type,
            "excl_type_label": excl_label,
            "entity_name": entity_name,
            "person_name": person_name,
            "excl_date": excl_date,
            "state": clean_text(d.get("state") or "", 16),
            "source_url": source_url,
        }
        reinstate_date = clean_text(d.get("reindate") or d.get("reinstate_date") or "", 32)
        if reinstate_date and reinstate_date != "00000000":
            record["reinstate_date"] = reinstate_date
        summary = clean_text(d.get("summary") or d.get("match_reason") or "", 400)
        if summary:
            record["summary"] = summary
        match_tier = clean_text(d.get("match_tier") or d.get("confidence_tier") or "", 60)
        if match_tier:
            record["match_tier"] = match_tier
        by_facility[fid].append(record)

    for fid in by_facility:
        by_facility[fid].sort(
            key=lambda x: (
                1 if "abuse" in x.get("classification", "") else 0,
                x.get("excl_date") or "",
                x.get("entity_name") or x.get("person_name") or "",
            ),
            reverse=True,
        )
    return by_facility


@contextlib.contextmanager
def open_sqlite_readonly(db_path: Path) -> Iterator[sqlite3.Connection]:
    tmp_db_path: Path | None = None
    active_db_path = db_path
    if db_path.suffix == ".gz":
        with tempfile.NamedTemporaryFile(suffix=".sqlite", delete=False) as tf:
            tmp_db_path = Path(tf.name)
        with gzip.open(db_path, "rb") as src, tmp_db_path.open("wb") as dst:
            shutil.copyfileobj(src, dst)
        active_db_path = tmp_db_path

    conn = sqlite3.connect(f"file:{active_db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()
        if tmp_db_path is not None and tmp_db_path.exists():
            tmp_db_path.unlink()


def load_facility_ids_from_json(facilities_json: Path) -> set[int]:
    payload = json.loads(facilities_json.read_text(encoding="utf-8"))
    records = payload["facilities"] if isinstance(payload, dict) and "facilities" in payload else payload
    ids: set[int] = set()
    for rec in records:
        if isinstance(rec, dict) and rec.get("id") is not None:
            ids.add(int(rec["id"]))
    return ids


def export_dossiers(
    db_path: Path,
    out_dir: Path,
    severe_text_cap: int = 650,
    other_text_cap: int = 350,
    facilities_json: Path | None = None,
) -> dict[str, Any]:
    valid_fids: set[int] | None = None
    if facilities_json is not None:
        valid_fids = load_facility_ids_from_json(facilities_json)

    with open_sqlite_readonly(db_path) as conn:
        return _export_from_conn(
            conn=conn,
            out_dir=out_dir,
            severe_text_cap=severe_text_cap,
            other_text_cap=other_text_cap,
            valid_fids=valid_fids,
        )


def _export_from_conn(
    conn: sqlite3.Connection,
    out_dir: Path,
    severe_text_cap: int,
    other_text_cap: int,
    valid_fids: set[int] | None,
) -> dict[str, Any]:

    # 1. Load state licenses linked to facilities
    licenses_by_fid: dict[int, list[dict[str, Any]]] = defaultdict(list)
    lic_rows = conn.execute(
        """
        SELECT
            fl.facility_id,
            fl.license_key,
            fl.confidence_tier,
            fl.match_score,
            sl.state,
            sl.agency,
            sl.license_number,
            sl.facility_name,
            sl.licensee_or_operator,
            sl.administrator_name,
            sl.license_status,
            sl.capacity,
            sl.adverse_action,
            sl.corrective_action,
            sl.source_url
        FROM facility_license_matches fl
        JOIN state_licenses sl ON sl.license_key = fl.license_key
        ORDER BY fl.facility_id, fl.is_best_match_for_facility DESC, fl.match_score DESC, fl.license_key
        """
    ).fetchall()
    for r in lic_rows:
        fid = int(r["facility_id"])
        rec: dict[str, Any] = {
            "state": clean_text(r["state"]),
            "agency": clean_text(r["agency"], 140),
            "license_number": clean_text(r["license_number"], 80),
            "facility_name": clean_text(r["facility_name"], 160),
            "license_status": clean_text(r["license_status"], 60),
            "confidence_tier": clean_text(r["confidence_tier"], 40),
            "source_url": clean_text(r["source_url"]),
        }
        if r["capacity"] is not None:
            rec["capacity"] = int(r["capacity"])
        admin = clean_text(r["administrator_name"], 120)
        if admin:
            rec["administrator"] = admin
        operator = clean_text(r["licensee_or_operator"], 140)
        if operator:
            rec["operator"] = operator
        adverse = clean_text(r["adverse_action"], 220)
        if adverse:
            rec["adverse_action"] = adverse
        licenses_by_fid[fid].append(rec)

    # 2. Load ALL inspection citations linked to facilities (deduplicated per facility)
    flag_select = ", ".join(f"ic.{col}" for col, _ in HARM_FLAG_COLUMNS)
    citations_by_fid: dict[int, list[dict[str, Any]]] = defaultdict(list)
    seen_cits: dict[int, set[str]] = defaultdict(set)
    flag_counts_by_fid: dict[int, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    severe_counts_by_fid: dict[int, int] = defaultdict(int)

    cit_sql = f"""
        SELECT
            fl.facility_id,
            ic.citation_id,
            ic.state,
            ic.agency,
            ic.license_number,
            ic.citation_date,
            ic.citation_code,
            ic.citation_title,
            ic.severity,
            ic.enforcement_action,
            ic.description,
            ic.correction_status,
            ic.penalty_amount_usd,
            ic.is_severe,
            COALESCE(NULLIF(ic.source_url, ''), sl.source_url) AS resolved_source_url,
            {flag_select}
        FROM facility_license_matches fl
        JOIN inspection_citations ic ON ic.license_key = fl.license_key
        LEFT JOIN state_licenses sl ON sl.license_key = fl.license_key
        ORDER BY fl.facility_id, COALESCE(ic.citation_date, '') DESC, ic.is_severe DESC, ic.citation_id
    """
    for r in conn.execute(cit_sql):
        fid = int(r["facility_id"])
        cid = str(r["citation_id"])
        if cid in seen_cits[fid]:
            continue
        seen_cits[fid].add(cid)

        is_sev = bool(r["is_severe"])
        if is_sev:
            severe_counts_by_fid[fid] += 1

        active_flags: list[str] = []
        for col, short_name in HARM_FLAG_COLUMNS:
            if r[col]:
                active_flags.append(short_name)
                flag_counts_by_fid[fid][short_name] += 1

        cap = severe_text_cap if is_sev else other_text_cap
        code = clean_text(r["citation_code"], 100)
        title = clean_text(r["citation_title"], 180)
        text = clean_text(r["description"], cap)
        severity = clean_text(r["severity"], 80)
        enforcement = clean_text(r["enforcement_action"], 120)

        cit_obj: dict[str, Any] = {
            "date": clean_text(r["citation_date"], 32),
            "agency": clean_text(r["agency"], 120),
            "license_number": clean_text(r["license_number"], 60),
            "code": code,
            "is_severe": 1 if is_sev else 0,
            "flags": active_flags,
            "text": text,
            "source_url": clean_text(r["resolved_source_url"]),
        }
        if title and title != code:
            cit_obj["title"] = title
        if severity:
            cit_obj["severity"] = severity
        if enforcement and enforcement != severity:
            cit_obj["enforcement_action"] = enforcement
        if r["penalty_amount_usd"] is not None and float(r["penalty_amount_usd"]) > 0:
            cit_obj["penalty"] = round(float(r["penalty_amount_usd"]), 2)
        corr = clean_text(r["correction_status"], 60)
        if corr:
            cit_obj["correction_status"] = corr

        citations_by_fid[fid].append(cit_obj)

    # 3. Load NPPES matches and named Authorized Officials
    nppes_by_fid: dict[int, list[dict[str, Any]]] = defaultdict(list)
    official_keys_by_fid: dict[int, set[str]] = defaultdict(set)
    nppes_rows = conn.execute(
        """
        SELECT
            fn.facility_id,
            fn.npi,
            fn.confidence_tier,
            fn.match_score,
            fn.is_best_match_for_facility,
            COALESCE(NULLIF(fn.npi_legal_name, ''), nr.legal_name) AS legal_name,
            COALESCE(NULLIF(fn.authorized_official_name, ''), nr.official_full_name) AS official_name,
            COALESCE(NULLIF(fn.authorized_official_title, ''), nr.official_title) AS official_title,
            COALESCE(NULLIF(fn.authorized_official_credential, ''), nr.official_credential) AS official_credential,
            COALESCE(NULLIF(fn.npi_primary_taxonomy_desc, ''), nr.primary_taxonomy_desc) AS taxonomy,
            nr.parent_organization_lbn AS parent_org
        FROM facility_nppes_matches fn
        LEFT JOIN nppes_records nr ON nr.npi = fn.npi
        ORDER BY fn.facility_id, fn.is_best_match_for_facility DESC, fn.match_score DESC, fn.npi
        """
    ).fetchall()
    for r in nppes_rows:
        fid = int(r["facility_id"])
        npi = clean_text(r["npi"], 20)
        official_name = clean_text(r["official_name"], 120)
        if official_name:
            norm = normalize_person_key(official_name)
            if norm:
                official_keys_by_fid[fid].add(norm)
        rec = {
            "npi": npi,
            "legal_name": clean_text(r["legal_name"], 180),
            "official_name": official_name,
            "official_title": clean_text(r["official_title"], 100),
            "confidence_tier": clean_text(r["confidence_tier"], 40),
            "source_url": f"https://npiregistry.cms.hhs.gov/provider-view/{npi}",
        }
        cred = clean_text(r["official_credential"], 40)
        if cred:
            rec["official_credential"] = cred
        parent_org = clean_text(r["parent_org"], 160)
        if parent_org:
            rec["parent_org"] = parent_org
        taxonomy = clean_text(r["taxonomy"], 140)
        if taxonomy:
            rec["taxonomy"] = taxonomy
        nppes_by_fid[fid].append(rec)

    # 4. Load top officers per matched IRS 990 EIN (latest available tax year)
    officers_by_ein: dict[str, list[dict[str, Any]]] = defaultdict(list)
    people_rows = conn.execute(
        """
        WITH matched_eins AS (
            SELECT DISTINCT ein FROM facility_990_matches
        ),
        latest_year AS (
            SELECT p.ein, MAX(p.tax_year) AS max_year
            FROM irs990_people p
            JOIN matched_eins m ON m.ein = p.ein
            GROUP BY p.ein
        )
        SELECT
            p.ein,
            p.tax_year,
            p.person_name,
            p.title,
            COALESCE(p.total_comp, p.sched_j_total_comp, p.reportable_comp_org, 0) AS comp,
            COALESCE(p.is_officer, 0) AS is_officer,
            COALESCE(p.is_key_employee, 0) AS is_key_employee,
            COALESCE(p.is_highest_compensated, 0) AS is_highest_compensated
        FROM irs990_people p
        JOIN latest_year ly ON ly.ein = p.ein AND p.tax_year = ly.max_year
        ORDER BY p.ein, comp DESC, is_officer DESC, is_key_employee DESC, p.person_name
        """
    ).fetchall()
    seen_officers_by_ein: dict[str, set[str]] = defaultdict(set)
    for r in people_rows:
        ein = str(r["ein"])
        if len(officers_by_ein[ein]) >= 5:
            continue
        pname = clean_text(r["person_name"], 120)
        if not pname:
            continue
        pkey = normalize_person_key(pname)
        if pkey in seen_officers_by_ein[ein]:
            continue
        seen_officers_by_ein[ein].add(pkey)
        officer_rec: dict[str, Any] = {
            "name": pname,
            "title": clean_text(r["title"], 100),
            "year": int(r["tax_year"]) if r["tax_year"] is not None else None,
        }
        comp = int(r["comp"]) if r["comp"] is not None else 0
        if comp > 0:
            officer_rec["comp"] = comp
        officers_by_ein[ein].append(officer_rec)

    # 5. Load IRS 990 matches per facility
    irs990_by_fid: dict[int, list[dict[str, Any]]] = defaultdict(list)
    primary_rev_by_fid: dict[int, tuple[int | None, int | None]] = {}
    f9_rows = conn.execute(
        """
        SELECT
            f9.facility_id,
            f9.ein,
            f9.ein_formatted,
            f9.confidence_tier,
            f9.match_score,
            o.name AS org_name,
            o.latest_tax_prd_yr,
            o.latest_totrevenue,
            o.latest_totfuncexpns,
            o.latest_totassetsend,
            o.latest_compnsatncurrofcr,
            o.propublica_url
        FROM facility_990_matches f9
        JOIN irs990_orgs o ON o.ein = f9.ein
        ORDER BY f9.facility_id, f9.match_score DESC, COALESCE(o.latest_totrevenue, -1) DESC, f9.ein
        """
    ).fetchall()
    for r in f9_rows:
        fid = int(r["facility_id"])
        ein = str(r["ein"])
        rev = int(r["latest_totrevenue"]) if r["latest_totrevenue"] is not None else None
        yr = int(r["latest_tax_prd_yr"]) if r["latest_tax_prd_yr"] is not None else None
        if fid not in primary_rev_by_fid:
            primary_rev_by_fid[fid] = (rev, yr)
        rec = {
            "ein": clean_text(r["ein_formatted"], 20),
            "org_name": clean_text(r["org_name"], 180),
            "tax_year": yr,
            "revenue": rev,
            "confidence_tier": clean_text(r["confidence_tier"], 40),
            "propublica_url": clean_text(
                r["propublica_url"] or f"https://projects.propublica.org/nonprofits/organizations/{ein}"
            ),
            "officers": officers_by_ein.get(ein, []),
        }
        if r["latest_totfuncexpns"] is not None:
            rec["expenses"] = int(r["latest_totfuncexpns"])
        if r["latest_totassetsend"] is not None:
            rec["assets"] = int(r["latest_totassetsend"])
        if r["latest_compnsatncurrofcr"] is not None and int(r["latest_compnsatncurrofcr"]) > 0:
            rec["officer_comp"] = int(r["latest_compnsatncurrofcr"])
        irs990_by_fid[fid].append(rec)

    # 6. Load court cases and OIG exclusions (gracefully empty if tables absent)
    court_cases_by_fid = load_court_cases(conn)
    oig_by_fid = load_oig_exclusions(conn)

    # 7. Assemble summary and 100 deterministic shards
    all_enriched_fids = (
        set(licenses_by_fid)
        | set(citations_by_fid)
        | set(nppes_by_fid)
        | set(irs990_by_fid)
        | set(court_cases_by_fid)
        | set(oig_by_fid)
    )
    skipped_unmapped_fids = 0
    if valid_fids is not None:
        skipped_unmapped_fids = len(all_enriched_fids - valid_fids)
        enriched_fids = sorted(all_enriched_fids & valid_fids)
    else:
        enriched_fids = sorted(all_enriched_fids)

    enrichment_summary: dict[str, dict[str, Any]] = {}
    shards: dict[str, dict[str, dict[str, Any]]] = {
        f"{i:02d}": {} for i in range(100)
    }

    total_citations = 0
    total_severe = 0
    total_court_cases = 0
    total_criminal_cases = 0
    total_oig = 0

    for fid in enriched_fids:
        cits = citations_by_fid.get(fid, [])
        lics = licenses_by_fid.get(fid, [])
        npis = nppes_by_fid.get(fid, [])
        orgs = irs990_by_fid.get(fid, [])
        cases = court_cases_by_fid.get(fid, [])
        excls = oig_by_fid.get(fid, [])

        sev_count = severe_counts_by_fid.get(fid, 0)
        crim_count = sum(1 for c in cases if c.get("is_criminal"))
        rev, rev_year = primary_rev_by_fid.get(fid, (None, None))

        ordered_flags = {
            short_name: flag_counts_by_fid[fid][short_name]
            for _, short_name in HARM_FLAG_COLUMNS
            if flag_counts_by_fid[fid].get(short_name, 0) > 0
        }

        summary_entry: dict[str, Any] = {
            "citations": len(cits),
            "severe": sev_count,
            "flags": ordered_flags,
            "licenses": len(lics),
            "npi_count": len(npis),
            "official_count": len(official_keys_by_fid.get(fid, set())),
            "revenue": rev,
            "revenue_year": rev_year,
            "court_cases": len(cases),
            "criminal_cases": crim_count,
            "oig_exclusions": len(excls),
        }

        fid_key = str(fid)
        shard_key = str(fid % 100).zfill(2)
        enrichment_summary[fid_key] = summary_entry
        shards[shard_key][fid_key] = {
            "id": fid,
            "summary": summary_entry,
            "licenses": lics,
            "citations": cits,
            "nppes": npis,
            "irs990": orgs,
            "court_cases": cases,
            "oig_exclusions": excls,
        }

        total_citations += len(cits)
        total_severe += sev_count
        total_court_cases += len(cases)
        total_criminal_cases += crim_count
        total_oig += len(excls)

    out_dir.mkdir(parents=True, exist_ok=True)
    dossiers_dir = out_dir / "dossiers"
    dossiers_dir.mkdir(parents=True, exist_ok=True)

    summary_path = out_dir / "enrichment_summary.json"
    summary_path.write_text(
        json.dumps(enrichment_summary, separators=(",", ":"), ensure_ascii=False),
        encoding="utf-8",
    )

    shard_bytes_total = 0
    max_shard_bytes = 0
    for shard_key, shard_data in shards.items():
        shard_path = dossiers_dir / f"{shard_key}.json"
        payload = json.dumps(shard_data, separators=(",", ":"), ensure_ascii=False)
        shard_path.write_text(payload, encoding="utf-8")
        sz = shard_path.stat().st_size
        shard_bytes_total += sz
        if sz > max_shard_bytes:
            max_shard_bytes = sz

    result: dict[str, Any] = {
        "enriched_facilities": len(enriched_fids),
        "facilities_with_citations": sum(1 for v in enrichment_summary.values() if v["citations"] > 0),
        "facilities_with_severe": sum(1 for v in enrichment_summary.values() if v["severe"] > 0),
        "facilities_with_nppes": sum(1 for v in enrichment_summary.values() if v["npi_count"] > 0),
        "facilities_with_990": sum(1 for fid in enriched_fids if fid in irs990_by_fid),
        "facilities_with_court_cases": sum(1 for v in enrichment_summary.values() if v["court_cases"] > 0),
        "facilities_with_criminal_cases": sum(1 for v in enrichment_summary.values() if v["criminal_cases"] > 0),
        "facilities_with_oig": sum(1 for v in enrichment_summary.values() if v["oig_exclusions"] > 0),
        "total_citations": total_citations,
        "total_severe_citations": total_severe,
        "total_court_cases": total_court_cases,
        "total_criminal_cases": total_criminal_cases,
        "total_oig_exclusions": total_oig,
        "summary_bytes": summary_path.stat().st_size,
        "dossiers_bytes": shard_bytes_total,
        "max_shard_bytes": max_shard_bytes,
    }
    if valid_fids is not None:
        result["facilities_json_total"] = len(valid_fids)
        result["skipped_unmapped_fids"] = skipped_unmapped_fids
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="Export Rainy City Labs map enrichment JSON and dossier shards.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Path to full rainy_city_labs.sqlite")
    parser.add_argument(
        "--public-db",
        type=Path,
        default=None,
        help="Path to sanitized rainy_city_labs_public.sqlite (or .sqlite.gz) from a public release",
    )
    parser.add_argument(
        "--facilities-json",
        type=Path,
        default=None,
        help="Path to upstream Kids Over Profits facilities.json for filtering/joining facility_id keys",
    )
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output data directory on rainycitylabs.org")
    parser.add_argument("--severe-text-cap", type=int, default=650, help="Max character length for severe citation text")
    parser.add_argument("--other-text-cap", type=int, default=350, help="Max character length for non-severe citation text")
    args = parser.parse_args()

    target_db = args.public_db if args.public_db is not None else args.db
    stats = export_dossiers(
        db_path=target_db,
        out_dir=args.out_dir,
        severe_text_cap=args.severe_text_cap,
        other_text_cap=args.other_text_cap,
        facilities_json=args.facilities_json,
    )
    print(json.dumps(stats, indent=2))


if __name__ == "__main__":
    main()
