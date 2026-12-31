#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""
Harvest public state licensing registries, inspection/complaint findings,
deficiency citations, and enforcement actions for California and Texas youth
residential facilities into normalized JSONL files under:
  data/inspections/ca/{licenses,facility_matches,citations}.jsonl + summary.json
  data/inspections/tx/{licenses,facility_matches,citations}.jsonl + summary.json

Official un-gated open-data sources used:
- Texas (data.texas.gov Socrata API):
    * bc5r-88dy: HHSC CCL Daycare and Residential Operations Data
      (filtered to General Residential Operation & Child Placing Agency)
    * m5q4-3y3d: HHSC CCL Inspection Investigation Assessment Data
    * tqgd-mf4x: HHSC CCL Non-Compliance Data (verbatim rule codes & narratives)
    * dubt-pjrz: DFPS CCI 4.2 Completed Abuse/Neglect RCCI Investigations (statewide context)
- California (data.chhs.ca.gov & www.cdss.ca.gov):
    * CDSS ccl-facilities CSVs (24-Hour Residential Care for Children,
      Foster Family Agencies, Adult Residential Facilities matched subset)
    * CDSS CDSS_CCL_Facilities ArcGIS FeatureServer (CHILDRENS RESIDENTIAL excl. RFH)
    * CDSS AB 388 Facility-Level Administrative & Incident Excel Workbooks (2016-2024):
      complaints, Priority 1-4 complaints, substantiated allegations, complaint citations,
      staff exclusions, license suspensions/revocations/surrenders, and law enforcement contacts
    * DHCS Certified and Approved Residential Mental Health Programs (STRTP/CTF/MHRC)
    * DHCS Licensed MHRC and PHF
    * DHCS SUD Recovery Treatment Facilities (ArcGIS FeatureServer; youth/adolescent + matched)
    * DHCS Medi-Cal Provider Suspended and Ineligible (S&I) List (matched enforcement records)
    * CDPH Licensed Healthcare Facility Locations & State Enforcement Actions 1997-2023

Strict compliance rules:
- Never bypass CAPTCHA, WAF, or network blocks; blocked portals are logged honestly in summary.json.
- Keep disk usage lean: parse downloads in memory / stream without keeping bulk temporary dumps.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import difflib
import io
import json
import os
import re
import sqlite3
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FACILITIES_PATH = Path(
    "/home/mnky9800n/repos/mnky9800n.github.io/troubled-teens-map/data/facilities.json"
)
DEFAULT_SQLITE_PATH = REPO_ROOT / "data" / "rainy_city_labs.sqlite"
DEFAULT_OUT_ROOT = REPO_ROOT / "data" / "inspections"

USER_AGENT = "RainyCityLabsPublicRecordsResearch/1.0 (https://github.com/mnky9800n)"

# Texas Socrata endpoints
TX_SOCRATA_BASE = "https://data.texas.gov/resource"
TX_DS_OPS = "bc5r-88dy"
TX_DS_ACTS = "m5q4-3y3d"
TX_DS_NC = "tqgd-mf4x"
TX_DS_RCCI = "dubt-pjrz"

# California official open-data endpoints
CA_CHHS_24HR_URL = (
    "https://data.chhs.ca.gov/dataset/46ffcbdf-4874-4cc1-92c2-fb715e3ad014/"
    "resource/c9df723a-437f-4dcd-be37-ec73ae518bb9/download/tmp8fw7esa8.csv"
)
CA_CHHS_FFA_URL = (
    "https://data.chhs.ca.gov/dataset/46ffcbdf-4874-4cc1-92c2-fb715e3ad014/"
    "resource/5f5f7124-1a38-4b61-93b9-4e4be3b3b07d/download/tmpsbmchusr.csv"
)
CA_CHHS_ARF_URL = (
    "https://data.chhs.ca.gov/dataset/46ffcbdf-4874-4cc1-92c2-fb715e3ad014/"
    "resource/9f5d1d00-6b24-4f44-a158-9cbe4b43f117/download/tmpx8kml5z4.csv"
)
CA_ARCGIS_CDSS_URL = (
    "https://services.arcgis.com/XLPEppdz2H9dOiqp/arcgis/rest/services/"
    "CDSS_CCL_Facilities/FeatureServer/0/query"
)
CA_CDSS_AB388_INDEX = (
    "https://www.cdss.ca.gov/inforesources/childrens-residential/ab-388-data"
)
CA_DHCS_MH_URL = (
    "https://data.chhs.ca.gov/dataset/35142766-91db-4f06-83ac-c2eec1c88dbc/"
    "resource/c687007e-5b9a-4b5b-a92d-1ccd07008382/download/"
    "mhpc-data-portal-fy-26-27-q2-final.csv"
)
CA_DHCS_MHRC_URL = (
    "https://data.chhs.ca.gov/dataset/272b9ce1-1bcf-4bf4-8294-ab3704b79608/"
    "resource/ef9f4daf-892c-45f6-b46a-3037c5a93b23/download/"
    "mhls-mhrc-phf-facilities-december-2026.csv"
)
CA_DHCS_SUD_ARCGIS_URL = (
    "https://services7.arcgis.com/7MUwsS9z05YumJRZ/arcgis/rest/services/"
    "SUD_Recovery_Treatment_Facilities/FeatureServer/0/query"
)
CA_DHCS_SI_URL = (
    "https://data.chhs.ca.gov/dataset/8f70e05d-baa5-4296-a5ab-36318d530670/"
    "resource/48630a37-b5ba-4d3d-af54-e82b30e658a0/download/"
    "suspended-ineligible-list-november-2026.csv"
)
CA_CDPH_LOC_URL = (
    "https://data.chhs.ca.gov/dataset/3b5b80e8-6b8d-4715-b3c0-2699af6e72e5/"
    "resource/f0ae5731-fef8-417f-839d-54a0ed3a126e/download/"
    "health_facility_locations.csv"
)
CA_CDPH_SEA_URL = (
    "https://data.chhs.ca.gov/dataset/1e1e2904-1bfb-448c-97e1-cf3e228c9159/"
    "resource/7c885969-3349-427f-8696-fba4374cd7f8/download/"
    "sea_final_20240730.xlsx"
)

# ---------------------------------------------------------------------------
# Normalization & Matching Constants (Strict Anti-False-Positive Guards)
# ---------------------------------------------------------------------------

LEGAL_SUFFIXES = {
    "INC", "INCORPORATED", "LLC", "LLP", "LP", "LTD", "LIMITED",
    "CORP", "CORPORATION", "CO", "COMPANY", "PC", "PA", "PLLC", "PLC",
    "LC", "SC", "PS", "NP", "NFP", "DBA", "THE", "OF", "AND", "FOR",
    "A", "AN", "AT", "IN", "ON", "USA", "US",
}

GENERIC_WORDS = {
    "ACADEMY", "ADOLESCENT", "ADOLESCENTS", "ADULT", "ADULTS", "AGENCY",
    "ALTERNATIVE", "ALTERNATIVES", "ASSN", "ASSOCIATION", "BEHAVIOR",
    "BEHAVIORAL", "BOARDING", "BOOT", "BOY", "BOYS", "CALIFORNIA", "CAMP",
    "CAMPUS", "CARE", "CENTER", "CENTERS", "CENTRE", "CHILD", "CHILDREN",
    "CHILDRENS", "CHRISTIAN", "CLINIC", "COMMUNITY", "CORRECTIONAL",
    "COUNSELING", "COUNTY", "CRISIS", "DAY", "DEPARTMENT", "DEPT",
    "DETENTION", "DEVELOPMENT", "DEVELOPMENTAL", "EDUCATION", "EDUCATIONAL",
    "EMERGENCY", "FACILITIES", "FACILITY", "FAMILIES", "FAMILY", "FOSTER",
    "FOUNDATION", "GIRL", "GIRLS", "GROUP", "HALL", "HEALTH", "HEALTHCARE",
    "HELP", "HOME", "HOMES", "HOSPITAL", "HOUSE", "HOUSES", "HOUSING",
    "HUMAN", "INSTITUTE", "INTERVENTION", "JUSTICE", "JUVENILE", "KIDS",
    "LEARNING", "LIFE", "LIVING", "MANAGEMENT", "MEDICAL", "MENTAL",
    "MINISTRIES", "MINISTRY", "NATIONAL", "NETWORK", "ORGANIZATION",
    "OUTDOOR", "PARTNERS", "PLACE", "PLACING", "PREP", "PREPARATORY",
    "PROGRAM", "PROGRAMS", "PROJECT", "PRTF", "PSYCHIATRIC", "PSYCHOLOGICAL",
    "RANCH", "RECOVERY", "REHAB", "REHABILITATION", "RESIDENCE",
    "RESIDENTIAL", "RESOURCES", "RTC", "SCHOOL", "SCHOOLS", "SERVICE",
    "SERVICES", "SHELTER", "SHORT", "SOCIAL", "SOLUTIONS", "SPECIAL",
    "SPECIALTY", "STATE", "STRTP", "SUBSTANCE", "SUPPORT", "SYSTEM",
    "SYSTEMS", "TEEN", "TEENS", "TERM", "TEXAS", "THERAPEUTIC", "THERAPY",
    "TRAINING", "TRANSITIONAL", "TREATMENT", "VILLAGE", "WELLNESS",
    "WILDERNESS", "YOUNG", "YOUTH", "YOUTHS",
}

AMBIGUOUS_SINGLE_WORDS = {
    "ALLIANCE", "ALPHA", "ANCHOR", "ANGELS", "ASCENT", "ASPEN", "AURORA",
    "BAY", "BEACON", "BETHANY", "BRIDGE", "BRIDGES", "BRIDGEWAY", "CALVARY",
    "CANYON", "CASCADE", "CATALYST", "CEDAR", "CHANGES", "CHOICES",
    "COASTAL", "COMPASS", "CONNECTIONS", "CORNERSTONE", "COURAGE", "COVENANT",
    "CREEK", "CROSSING", "CROSSROADS", "DESTINY", "DISCOVERY", "EAGLE",
    "ELEVATE", "EMPOWER", "EVERGREEN", "FAITH", "FOUNDATIONS", "FREEDOM",
    "GATEWAY", "GENESIS", "GRACE", "GROVE", "HARBOR", "HARMONY", "HAVEN",
    "HEART", "HERITAGE", "HIGHLAND", "HILL", "HILLCREST", "HILLS", "HOPE",
    "HORIZON", "HORIZONS", "IMPACT", "INDEPENDENCE", "JOURNEY", "JOY",
    "KINGDOM", "LEGACY", "LIBERTY", "LIGHT", "LIGHTHOUSE", "LONE", "MEADOW",
    "MERCY", "MILESTONE", "MISSION", "MONARCH", "MOUNTAIN", "NEW", "NORTH",
    "OAK", "OAKS", "OASIS", "ODYSSEY", "OMEGA", "OPEN", "OPPORTUNITY",
    "PACIFIC", "PALM", "PATH", "PATHWAY", "PATHWAYS", "PEACE", "PHOENIX",
    "PINE", "PINNACLE", "PIONEER", "PROMISE", "PROVIDENCE", "QUEST",
    "RAINBOW", "REACH", "REDWOOD", "REFUGE", "RENAISSANCE", "RIDGE",
    "RISING", "RIVER", "SACRED", "SAFE", "SERENITY", "SHEPHERD", "SIERRA",
    "SOUTH", "SPECTRUM", "SPIRIT", "SPRING", "SPRINGS", "STAR", "STEPPING",
    "STONE", "SUMMIT", "SUNRISE", "SUNSET", "TRINITY", "TURNING", "UNITED",
    "UNITY", "VALLEY", "VICTORY", "VIEW", "VISION", "WEST", "WILLOW",
}

STREET_REPLACEMENTS = {
    "STREET": "ST", "ROAD": "RD", "AVENUE": "AVE", "BOULEVARD": "BLVD",
    "DRIVE": "DR", "LANE": "LN", "COURT": "CT", "CIRCLE": "CIR",
    "PARKWAY": "PKWY", "HIGHWAY": "HWY", "PLACE": "PL", "TERRACE": "TER",
    "TRAIL": "TRL", "WAY": "WAY", "NORTH": "N", "SOUTH": "S", "EAST": "E",
    "WEST": "W", "NORTHEAST": "NE", "NORTHWEST": "NW", "SOUTHEAST": "SE",
    "SOUTHWEST": "SW", "COUNTY": "CR", "FARM": "FM", "MARKET": "FM",
    "INTERSTATE": "I", "IH": "I", "STATE": "SH", "ROUTE": "RT",
}

UNIT_RE = re.compile(
    r"(?:\b(?:STE|SUITE|APT|APARTMENT|UNIT|BLDG|BUILDING|SPC|SPACE|LOT|RM|ROOM|FL|FLOOR)\b\.?\s*|#\s*)([A-Z0-9-]+)",
    re.I,
)

# Risk flag regexes
FLAG_PATTERNS: list[tuple[str, re.Pattern[str], re.Pattern[str] | None]] = [
    (
        "abuse",
        re.compile(
            r"\b(abuse[ds]?|abusive|maltreat\w*|corporal punishment|"
            r"physical punishment|hit(?:ting)?|struck|slap(?:ped|ping)?|"
            r"chok(?:e|ed|ing)|assault\w*|battery|cruel\w*|humiliat\w*|"
            r"verbal abuse|emotional abuse|physical abuse|priority 1)\b",
            re.I,
        ),
        re.compile(r"\bno\s+(?:evidence\s+of\s+|allegation\w*\s+of\s+)?abuse\b", re.I),
    ),
    (
        "neglect",
        re.compile(
            r"\b(neglect\w*|abandon\w*|deprive[ds]?|withhold(?:ing)?\s+food|"
            r"malnourish\w*|unsanitary|vermin|infest\w*|filth\w*|"
            r"failure\s+to\s+protect|unsafe\s+condition\w*)\b",
            re.I,
        ),
        None,
    ),
    (
        "sexual",
        re.compile(
            r"\b(sexual\w*|molest\w*|rape[ds]?|sodomy|indecent|"
            r"inappropriate\s+touch\w*|grooming|sex\s+traffick\w*|"
            r"sexual\s+exploitation|fondl\w*)\b",
            re.I,
        ),
        None,
    ),
    (
        "restraint",
        re.compile(
            r"\b(restraint\w*|restrain(?:ed|ing)?|prone\s+(?:hold|restraint)|"
            r"supine|mechanical\s+restraint|chemical\s+restraint|"
            r"emergency\s+behavior\s+intervention|personal\s+restraint|"
            r"physical\s+hold|takedown|handcuff\w*|shackle\w*)\b",
            re.I,
        ),
        None,
    ),
    (
        "seclusion",
        re.compile(
            r"\b(seclusion|seclude[ds]?|locked\s+room|time[- ]?out\s+room|"
            r"locked\s+in\s+a\s+room|seclusion\s+room)\b",
            re.I,
        ),
        None,
    ),
    (
        "isolation",
        re.compile(r"\b(isolation|isolate[ds]?|solitary)\b", re.I),
        None,
    ),
    (
        "death",
        re.compile(
            r"\b(death[s]?|died|fatal\w*|deceased|homicide|manslaughter|"
            r"mortality|death_related\s*=\s*y)\b",
            re.I,
        ),
        None,
    ),
    (
        "suicide",
        re.compile(
            r"\b(suicid\w*|self[- ]?harm\w*|self[- ]?injur\w*|ligature|"
            r"hanging|attempt(?:ed)?\s+to\s+hang|overdose[ds]?)\b",
            re.I,
        ),
        None,
    ),
    (
        "injury",
        re.compile(
            r"\b(injur\w*|fracture[ds]?|broken\s+bone|bruis\w*|lacerat\w*|"
            r"concussion|burn(?:ed|s)?|bleeding|hospitaliz\w*|"
            r"emergency\s+room|er\s+visit|ambulance|911|serious\s+bodily)\b",
            re.I,
        ),
        re.compile(r"\b(?:no|without|zero)\s+(?:apparent\s+|reported\s+)?injur\w*\b", re.I),
    ),
    (
        "medical",
        re.compile(
            r"\b(medic(?:al|ation)\w*|psychotropic|prescrib\w*|prescription|"
            r"dosage|missed\s+dose|wrong\s+dose|untreated|first\s+aid|"
            r"immunization|health\s+exam|dental\s+care|nurse|physician)\b",
            re.I,
        ),
        None,
    ),
    (
        "runaway",
        re.compile(
            r"\b(runaway\w*|ran\s+away|awol|unauthorized\s+absence|"
            r"elop(?:e|ed|ement|ing)|abscond\w*|missing\s+(?:child|youth)|"
            r"left\s+without\s+permission)\b",
            re.I,
        ),
        None,
    ),
    (
        "supervision",
        re.compile(
            r"\b(supervis\w*|unsupervised|caregiver\s+ratio|child/caregiver\s+ratio|"
            r"out\s+of\s+ratio|line\s+of\s+sight|1:1|one[- ]on[- ]one|"
            r"bed\s+check|headcount|awake\s+night|unattended|left\s+alone)\b",
            re.I,
        ),
        None,
    ),
    (
        "revocation_suspension",
        re.compile(
            r"\b(revok\w*|revocation|suspend\w*|suspension|\btso\b|probation|"
            r"adverse\s+action|corrective\s+action|license\s+surrender\w*|"
            r"cease\s+and\s+desist|ineligible|enforcement\s+action|"
            r"administrative\s+penalty|class\s+aa\b|class\s+a\b)\b",
            re.I,
        ),
        None,
    ),
    (
        "staff_exclusion",
        re.compile(
            r"\b(excluded\s+from\s+facilit\w*|individuals?\s+excluded|"
            r"background\s+check|criminal\s+history|central\s+registry|"
            r"fingerprint\w*|barred\s+from)\b",
            re.I,
        ),
        None,
    ),
    (
        "law_enforcement_arrest",
        re.compile(
            r"\b(arrest\w*|juvenile\s+hall|detained|law\s+enforcement\s+contact\w*)\b",
            re.I,
        ),
        None,
    ),
]


# ---------------------------------------------------------------------------
# Generic Helpers
# ---------------------------------------------------------------------------


def clean_str(val: Any) -> str:
    if val is None:
        return ""
    s = str(val).replace("\xa0", " ").replace("\r", " ").replace("\n", " ")
    s = re.sub(r"\s+", " ", s).strip()
    if s.lower() in {"unavailable", "n/a", "none", "null"}:
        return ""
    return s


def to_int(val: Any) -> int | None:
    s = clean_str(val).replace(",", "")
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
    s = clean_str(val).replace(",", "").replace("$", "")
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def excel_serial_to_iso(val: Any) -> str:
    s = clean_str(val)
    if not s:
        return ""
    # Already ISO or MM/DD/YYYY?
    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
    if m_iso:
        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"
    m_us = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2,4})", s)
    if m_us:
        mo, dy, yr = int(m_us.group(1)), int(m_us.group(2)), int(m_us.group(3))
        if yr < 100:
            yr += 2000 if yr < 50 else 1900
        try:
            return date(yr, mo, dy).isoformat()
        except ValueError:
            return ""
    # Excel serial date (days since 1899-12-30)
    try:
        num = float(s)
        if 20000 <= num <= 60000:
            return (date(1899, 12, 30) + timedelta(days=int(num))).isoformat()
    except ValueError:
        pass
    return ""


def norm_zip5(val: Any) -> str:
    m = re.search(r"\b(\d{5})\b", clean_str(val))
    return m.group(1) if m else ""


def norm_phone(val: Any) -> str:
    digits = re.sub(r"\D", "", clean_str(val))
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return digits if len(digits) == 10 else ""


def norm_city(val: Any) -> str:
    s = clean_str(val).upper()
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    s = re.sub(r"\b(?:CA|TX|CALIFORNIA|TEXAS)\b$", "", s).strip()
    s = re.sub(r"\s+", " ", s).strip()
    return s


def norm_county(val: Any) -> str:
    s = clean_str(val).upper()
    s = re.sub(r"\bCOUNTY\b", "", s)
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_name(val: Any) -> str:
    s = clean_str(val).upper()
    s = s.replace("\u2019", "'").replace("\u2018", "'").replace("'", "")
    s = s.replace("&", " AND ")
    # Remove parenthetical abbreviations like (STRTP), (GH), (RTC)
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"[^A-Z0-9 ]+", " ", s)
    tokens = [t for t in s.split() if t and t not in LEGAL_SUFFIXES]
    return " ".join(tokens)


def distinctive_tokens(normed_name: str) -> set[str]:
    return {
        t
        for t in normed_name.split()
        if len(t) >= 3 and t not in GENERIC_WORDS and not t.isdigit()
    }


def is_too_generic_name(normed_name: str) -> bool:
    if not normed_name:
        return True
    dist = distinctive_tokens(normed_name)
    if not dist:
        return True
    if len(dist) == 1:
        only = next(iter(dist))
        if only in AMBIGUOUS_SINGLE_WORDS or len(only) <= 3:
            return True
    return False


def parse_address(raw_addr: str) -> dict[str, str]:
    """Parse physical street address into (street_num, street_core, unit)."""
    s = clean_str(raw_addr).upper()
    if not s or "PO BOX" in s or "P.O. BOX" in s or "P O BOX" in s or "FAKE ADDRESS" in s:
        return {"street_num": "", "street_core": "", "unit": "", "raw": s}
    # Take street part before first comma if full address string
    street_part = s.split(",")[0].strip()
    # Strip trailing state/zip if glued without comma (e.g. TX location_address)
    street_part = re.sub(r"\s+(?:CA|TX)\b.*$", "", street_part).strip()
    # Extract unit/suite
    unit = ""
    m_unit = UNIT_RE.search(street_part)
    if m_unit:
        unit = re.sub(r"[^A-Z0-9]", "", m_unit.group(1).upper())
        street_part = (street_part[: m_unit.start()] + " " + street_part[m_unit.end() :]).strip()
    # Leading house number
    m_num = re.match(r"^(\d+[A-Z]?)\s+(.+)$", street_part)
    if not m_num:
        return {"street_num": "", "street_core": "", "unit": unit, "raw": s}
    street_num = m_num.group(1)
    rest = re.sub(r"[^A-Z0-9 ]+", " ", m_num.group(2))
    # Handle "FM 487" / "FM487" / "CR 26" / "IH 35"
    rest = re.sub(r"\b(FM|CR|SH|IH|US|SR|HWY)(\d+)\b", r"\1 \2", rest)
    tokens = []
    for tok in rest.split():
        tokens.append(STREET_REPLACEMENTS.get(tok, tok))
    # Collapse consecutive FM/CR abbreviations like "FARM TO MARKET" -> "FM"
    joined = " ".join(tokens)
    joined = re.sub(r"\bFM TO FM\b|\bFM MARKET\b", "FM", joined)
    joined = re.sub(r"\bCR RD\b", "CR", joined)
    joined = re.sub(r"\s+", " ", joined).strip()
    return {"street_num": street_num, "street_core": joined, "unit": unit, "raw": s}


def address_core_matches(a1: dict[str, str], a2: dict[str, str]) -> tuple[bool, bool]:
    """Return (matched, unit_conflict). Requires exact street_num and compatible street_core."""
    if not a1["street_num"] or not a2["street_num"]:
        return False, False
    if a1["street_num"] != a2["street_num"]:
        return False, False
    # Suite/unit conflict guard
    if a1["unit"] and a2["unit"] and a1["unit"] != a2["unit"]:
        return False, True
    c1, c2 = a1["street_core"], a2["street_core"]
    if not c1 or not c2:
        return False, False
    if c1 == c2:
        return True, False
    # Strip directionals/suffixes for minor variation (e.g. "S RITTENHOUSE RD" vs "RITTENHOUSE RD")
    dirs_sufs = {"N", "S", "E", "W", "NE", "NW", "SE", "SW", "ST", "RD", "AVE", "BLVD", "DR", "LN", "CT", "CIR", "PKWY", "HWY", "PL", "TER", "TRL", "WAY"}
    t1 = [t for t in c1.split() if t not in dirs_sufs]
    t2 = [t for t in c2.split() if t not in dirs_sufs]
    if t1 and t2 and t1 == t2:
        return True, False
    # High similarity on core street name (handles minor spelling typo like "PECHACEK" vs "PECHACEK RD")
    if t1 and t2 and difflib.SequenceMatcher(None, " ".join(t1), " ".join(t2)).ratio() >= 0.90:
        return True, False
    return False, False


def extract_flags(
    text: str,
    extra_flags: list[str] | None = None,
    narrative_only_text: str | None = None,
) -> list[str]:
    """
    Extract risk flags. When `narrative_only_text` is provided (e.g. TX inspector narrative
    separate from statutory rule title), high-gravity incident flags (death, suicide,
    sexual, injury) are evaluated ONLY against `narrative_only_text` so boilerplate rule
    titles like 'Destroying medication upon discharge, expiration, or death' never
    trigger false incident flags.
    """
    flags: set[str] = set(extra_flags or [])
    incident_only = {"death", "suicide", "sexual", "injury"}
    for flag, pat, neg_pat in FLAG_PATTERNS:
        target = narrative_only_text if (narrative_only_text is not None and flag in incident_only) else text
        if not target:
            continue
        if pat.search(target):
            if neg_pat and neg_pat.search(target):
                cleaned = neg_pat.sub(" ", target)
                if not pat.search(cleaned):
                    continue
            flags.add(flag)
    return sorted(flags)


def col_letters_to_idx(ref: str) -> int:
    m = re.match(r"^([A-Z]+)", ref)
    if not m:
        return 0
    idx = 0
    for ch in m.group(1):
        idx = idx * 26 + (ord(ch) - ord("A") + 1)
    return idx - 1


def parse_xlsx_first_sheet(content: bytes) -> list[list[str]]:
    """Parse first worksheet of an XLSX archive accurately, preserving blank columns via cell refs."""
    z = zipfile.ZipFile(io.BytesIO(content))
    names = z.namelist()
    sheets = sorted(
        n for n in names if n.startswith("xl/worksheets/sheet") and n.endswith(".xml")
    )
    if not sheets:
        return []
    ss: list[str] = []
    if "xl/sharedStrings.xml" in names:
        ss_root = ET.fromstring(z.read("xl/sharedStrings.xml"))
        ns_t = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
        ns_si = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}si"
        for si in ss_root.findall(ns_si):
            ss.append("".join(t.text or "" for t in si.iter(ns_t)))

    ns_row = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"
    ns_c = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}c"
    ns_v = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}v"
    ns_is = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}is"
    ns_t = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"

    root = ET.fromstring(z.read(sheets[0]))
    rows: list[list[str]] = []
    for r in root.iter(ns_row):
        row_map: dict[int, str] = {}
        max_col = -1
        for c in r.findall(ns_c):
            ref = c.attrib.get("r", "")
            col_idx = col_letters_to_idx(ref) if ref else (max_col + 1)
            if col_idx > max_col:
                max_col = col_idx
            ctype = c.attrib.get("t")
            v = c.find(ns_v)
            val = ""
            if ctype == "s" and v is not None and v.text is not None:
                s_idx = int(v.text)
                val = ss[s_idx] if 0 <= s_idx < len(ss) else ""
            elif ctype == "inlineStr":
                isel = c.find(ns_is)
                if isel is not None:
                    val = "".join(t.text or "" for t in isel.iter(ns_t))
            elif v is not None and v.text is not None:
                val = v.text
            row_map[col_idx] = val
        if max_col >= 0:
            rows.append([row_map.get(i, "") for i in range(max_col + 1)])
    return rows


# ---------------------------------------------------------------------------
# Load facilities.json + verified high-confidence NPPES aliases from SQLite
# ---------------------------------------------------------------------------


def load_target_facilities(
    facilities_path: Path, sqlite_path: Path, state_code: str
) -> list[dict[str, Any]]:
    with open(facilities_path, encoding="utf-8") as f:
        raw = json.load(f)
    facs = [x for x in raw["facilities"] if (x.get("st") or "").upper() == state_code]

    # Pull verified high-confidence NPPES practice names/addresses/NPIs from SQLite
    nppes_by_fac: dict[int, list[dict[str, Any]]] = defaultdict(list)
    if sqlite_path.exists():
        con = sqlite3.connect(str(sqlite_path))
        cur = con.cursor()
        rows = cur.execute(
            """
            SELECT facility_id, npi, confidence_tier, npi_legal_name,
                   npi_other_names_json, npi_practice_address,
                   npi_practice_city, npi_practice_zip, is_best_match_for_facility
            FROM facility_nppes_matches
            WHERE npi_practice_state = ? AND confidence_tier = 'high'
            """,
            (state_code,),
        ).fetchall()
        con.close()
        for r in rows:
            others: list[str] = []
            if r[4]:
                try:
                    parsed = json.loads(r[4])
                    if isinstance(parsed, list):
                        for item in parsed:
                            if isinstance(item, str):
                                others.append(item)
                            elif isinstance(item, dict) and item.get("organization_name"):
                                others.append(str(item["organization_name"]))
                except Exception:
                    pass
            nppes_by_fac[int(r[0])].append(
                {
                    "npi": r[1],
                    "legal_name": clean_str(r[3]),
                    "other_names": others,
                    "practice_address": clean_str(r[5]),
                    "practice_city": clean_str(r[6]),
                    "practice_zip": norm_zip5(r[7]),
                    "is_best": bool(r[8]),
                }
            )

    enriched: list[dict[str, Any]] = []
    for x in facs:
        fid = int(x["id"])
        names = [clean_str(x.get("n"))]
        for aka in x.get("aka") or []:
            if clean_str(aka):
                names.append(clean_str(aka))
        for fn in x.get("fn") or []:
            if clean_str(fn):
                names.append(clean_str(fn))

        # Only accept NPPES names when practice city matches facility city (prevents corporate HQ leakage)
        fac_city = norm_city(x.get("c"))
        nppes_names: list[str] = []
        nppes_npis: set[str] = set()
        for nm in nppes_by_fac.get(fid, []):
            nppes_npis.add(nm["npi"])
            if not fac_city or norm_city(nm["practice_city"]) == fac_city:
                if nm["legal_name"]:
                    nppes_names.append(nm["legal_name"])
                nppes_names.extend(nm["other_names"])

        prec = clean_str(x.get("p")).lower()
        raw_addr = clean_str(x.get("a"))
        parsed_addr = parse_address(raw_addr) if prec == "address" else {"street_num": "", "street_core": "", "unit": "", "raw": ""}

        enriched.append(
            {
                "id": fid,
                "name": clean_str(x.get("n")),
                "status": clean_str(x.get("s")),
                "state": state_code,
                "city": clean_str(x.get("c")),
                "city_norm": fac_city,
                "zip5": norm_zip5(raw_addr),
                "address": raw_addr,
                "addr_parsed": parsed_addr,
                "geocode_precision": prec,
                "facility_type": clean_str(x.get("t")),
                "deaths": int(x.get("d") or 0),
                "operators": [clean_str(o) for o in (x.get("op") or []) if clean_str(o)],
                "names_raw": list(dict.fromkeys(n for n in names if n)),
                "names_norm": list(dict.fromkeys(norm_name(n) for n in names if norm_name(n))),
                "nppes_names_norm": list(
                    dict.fromkeys(norm_name(n) for n in nppes_names if norm_name(n))
                ),
                "nppes_npis": sorted(nppes_npis),
            }
        )
    return enriched


# ---------------------------------------------------------------------------
# Strict Facility <-> State License Matcher
# ---------------------------------------------------------------------------


def name_pair_similarity(n1: str, n2: str) -> tuple[float, int, bool]:
    """Return (seq_ratio, shared_distinctive_count, exact_match)."""
    if not n1 or not n2:
        return 0.0, 0, False
    if n1 == n2:
        return 1.0, len(distinctive_tokens(n1)), True
    d1, d2 = distinctive_tokens(n1), distinctive_tokens(n2)
    shared = d1 & d2
    ratio = difflib.SequenceMatcher(None, n1, n2).ratio()
    return ratio, len(shared), False


def has_conflicting_gender_qualifier(raw1: str, raw2: str) -> bool:
    """Reject matches pairing a Boys/Male facility with a Girls/Female facility."""
    t1 = set(re.findall(r"[A-Z]+", raw1.upper()))
    t2 = set(re.findall(r"[A-Z]+", raw2.upper()))
    male = {"BOY", "BOYS", "MALE", "MEN", "YOUNGMAN"}
    female = {"GIRL", "GIRLS", "FEMALE", "WOMEN", "WOMAN"}
    m1, f1 = bool(t1 & male), bool(t1 & female)
    m2, f2 = bool(t2 & male), bool(t2 & female)
    if (m1 and not f1 and f2 and not m2) or (f1 and not m1 and m2 and not f2):
        return True
    return False


def has_conflicting_house_qualifier(raw1: str, raw2: str) -> bool:
    """Reject matches like 'House #1' vs 'House #2' or numbered sibling cottages."""
    s1, s2 = raw1.upper(), raw2.upper()
    nums1 = set(re.findall(r"(?:#|HOUSE|HOME|UNIT|CAMPUS|NO\.?|CENTER|FACILITY)\s*(\d+|[IVX]{1,3})\b", s1))
    nums2 = set(re.findall(r"(?:#|HOUSE|HOME|UNIT|CAMPUS|NO\.?|CENTER|FACILITY)\s*(\d+|[IVX]{1,3})\b", s2))
    if nums1 and nums2 and nums1 != nums2:
        return True
    # Also catch trailing numerals/romans like 'PROGRAM 2' vs 'PROGRAM 3'
    t1 = re.search(r"\b(\d+|II|III|IV|V)\s*$", s1)
    t2 = re.search(r"\b(\d+|II|III|IV|V)\s*$", s2)
    if t1 and t2 and t1.group(1) != t2.group(1):
        return True
    return False


def has_conflicting_distinctive_tokens(n1: str, n2: str) -> bool:
    """
    On non-exact fuzzy matches, reject when BOTH sides contain distinctive tokens
    that do not match any token on the opposite side (e.g. 'Joann' vs 'Johnson',
    'Clover' vs 'Lane', 'Barstow' vs 'Niles'). Allows spelling/plural variants
    (ratio >= 0.85) or one-sided omissions.
    """
    d1 = distinctive_tokens(n1)
    d2 = distinctive_tokens(n2)
    only1 = d1 - d2
    only2 = d2 - d1
    if not only1 or not only2:
        return False
    # Check whether every token in only1 has a close spelling match in d2 (or vice versa)
    unmatched1 = [
        w1 for w1 in only1
        if not any(difflib.SequenceMatcher(None, w1, w2).ratio() >= 0.85 for w2 in d2)
    ]
    unmatched2 = [
        w2 for w2 in only2
        if not any(difflib.SequenceMatcher(None, w2, w1).ratio() >= 0.85 for w1 in d1)
    ]
    return bool(unmatched1 and unmatched2)


def match_facilities_to_licenses(
    facilities: list[dict[str, Any]],
    licenses: list[dict[str, Any]],
    city_to_county: dict[str, str] | None = None,
    allow_county_only_agencies: set[str] | None = None,
    strict_name_required_agencies: set[str] | None = None,
) -> list[dict[str, Any]]:
    """
    Match facilities.json entries to state licensing records with strict guards:
      - Zero mailing-address leakage (licenses only store physical location address)
      - Zero multi-tenant suite collisions
      - Zero cross-city generic collisions
      - County-only fallback ONLY for historical AB 388 records lacking street/city
    """
    city_to_county = city_to_county or {}
    allow_county_only_agencies = allow_county_only_agencies or set()
    strict_name_required_agencies = strict_name_required_agencies or set()

    # Precompute license parsed fields and address occupancy counts (to spot multi-tenant plazas)
    addr_occupancy: Counter[tuple[str, str, str]] = Counter()
    lic_pre: list[dict[str, Any]] = []
    for lic in licenses:
        pa = parse_address(lic.get("address", ""))
        c_norm = norm_city(lic.get("city", ""))
        z5 = norm_zip5(lic.get("zip", ""))
        cnty = norm_county(lic.get("county", ""))
        if pa["street_num"] and pa["street_core"] and (c_norm or z5):
            addr_occupancy[(pa["street_num"], pa["street_core"], c_norm or z5)] += 1
        nm_norm = norm_name(lic.get("facility_name", ""))
        lic_pre.append(
            {
                "lic": lic,
                "addr": pa,
                "city_norm": c_norm,
                "zip5": z5,
                "county_norm": cnty,
                "name_norm": nm_norm,
                "licensee_norm": norm_name(lic.get("licensee_or_operator", "")),
                "dist": distinctive_tokens(nm_norm),
            }
        )

    # Index licenses by (street_num, city_norm/zip5), city_norm, and county_norm
    by_street_num: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_city: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_county: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for lp in lic_pre:
        if lp["addr"]["street_num"]:
            by_street_num[lp["addr"]["street_num"]].append(lp)
        if lp["city_norm"]:
            by_city[lp["city_norm"]].append(lp)
        if lp["county_norm"]:
            by_county[lp["county_norm"]].append(lp)

    matches: list[dict[str, Any]] = []
    seen_pairs: set[tuple[int, str, str]] = set()

    for fac in facilities:
        fac_matches: list[dict[str, Any]] = []
        fac_addr = fac["addr_parsed"]
        fac_city = fac["city_norm"]
        fac_zip = fac["zip5"]
        fac_county = city_to_county.get(fac_city, "")

        # Candidate pool: same street_num OR same city OR (same county for AB388-only)
        cand_ids: set[int] = set()
        candidates: list[dict[str, Any]] = []

        def add_cands(lst: list[dict[str, Any]]) -> None:
            for item in lst:
                oid = id(item)
                if oid not in cand_ids:
                    cand_ids.add(oid)
                    candidates.append(item)

        if fac_addr["street_num"]:
            add_cands(by_street_num.get(fac_addr["street_num"], []))
        if fac_city:
            add_cands(by_city.get(fac_city, []))
        if fac_county:
            for item in by_county.get(fac_county, []):
                if not item["city_norm"] and item["lic"]["agency"] in allow_county_only_agencies:
                    add_cands([item])

        for lp in candidates:
            lic = lp["lic"]
            agency = lic["agency"]
            same_city = bool(fac_city and lp["city_norm"] and fac_city == lp["city_norm"])
            same_zip = bool(fac_zip and lp["zip5"] and fac_zip == lp["zip5"])
            same_loc = same_city or same_zip

            # 1. Check address match
            addr_ok, unit_conflict = address_core_matches(fac_addr, lp["addr"])
            if unit_conflict:
                continue  # Strict zero multi-tenant suite collision guard
            if addr_ok and not same_loc:
                # Must also agree on city or zip5 so "100 Main St" in City A never matches City B
                addr_ok = False

            # 2. Check best name similarity across facility primary/aka names & verified same-city NPPES names
            if has_conflicting_gender_qualifier(fac["name"], lic["facility_name"]):
                continue

            best_ratio = 0.0
            best_shared = 0
            best_exact = False
            best_fn = fac["names_norm"][0] if fac["names_norm"] else ""
            matched_via_nppes = False
            for fn in fac["names_norm"]:
                r, sh, ex = name_pair_similarity(fn, lp["name_norm"])
                if (ex and not best_exact) or (ex == best_exact and (r > best_ratio or (r == best_ratio and sh > best_shared))):
                    best_ratio, best_shared, best_exact, best_fn = r, sh, ex, fn
                    matched_via_nppes = False
            for fn in fac["nppes_names_norm"]:
                if is_too_generic_name(fn):
                    continue
                r, sh, ex = name_pair_similarity(fn, lp["name_norm"])
                if (ex and not best_exact) or (ex == best_exact and r > best_ratio + 0.03):
                    best_ratio, best_shared, best_exact, best_fn = r, sh, ex, fn
                    matched_via_nppes = True

            # Also check operator / licensee token overlap for address matches
            op_overlap = False
            if addr_ok and lp["licensee_norm"]:
                lic_dist = distinctive_tokens(lp["licensee_norm"])
                for op in fac["operators"] + fac["names_raw"]:
                    if lic_dist & distinctive_tokens(norm_name(op)):
                        op_overlap = True
                        break

            # Evaluate strict match tiers (zero address-only cross-operator reuse!)
            tier = ""
            score = 0.0
            basis = ""

            if addr_ok:
                if best_exact or best_ratio >= 0.65 or best_shared >= 1 or op_overlap:
                    # Reject if both sides have conflicting specific cottage/house names at a shared HQ address
                    if not best_exact and has_conflicting_house_qualifier(fac["name"], lic["facility_name"]):
                        continue
                    tier = "high"
                    score = 0.99 if best_exact else round(0.92 + 0.06 * best_ratio, 3)
                    basis = "address_exact_and_name" if not matched_via_nppes else "address_exact_and_nppes_name"
            elif same_city:
                # Name-based match within the EXACT same city
                if is_too_generic_name(lp["name_norm"]):
                    continue
                both_have_streets = bool(fac_addr["street_num"] and lp["addr"]["street_num"])
                diff_street = both_have_streets and fac_addr["street_num"] != lp["addr"]["street_num"]
                if has_conflicting_house_qualifier(fac["name"], lic["facility_name"]):
                    continue

                if best_exact:
                    if not diff_street:
                        tier = "high"
                        score = 0.94 if not matched_via_nppes else 0.91
                        basis = "name_exact_city" if not matched_via_nppes else "nppes_name_exact_city"
                    elif best_shared >= 2 or (best_shared == 1 and next(iter(lp["dist"])) not in AMBIGUOUS_SINGLE_WORDS):
                        tier = "medium"
                        score = 0.82
                        basis = "name_exact_city_diff_street"
                elif not diff_street and best_ratio >= 0.88 and best_shared >= 1:
                    if has_conflicting_distinctive_tokens(best_fn, lp["name_norm"]):
                        continue
                    if best_shared >= 2 or not is_too_generic_name(lp["name_norm"]):
                        tier = "high" if best_ratio >= 0.93 and best_shared >= 2 else "medium"
                        score = round(best_ratio * 0.95, 3)
                        basis = "name_high_sim_city" if not matched_via_nppes else "nppes_name_high_sim_city"
                elif not diff_street and best_shared >= 2:
                    if has_conflicting_distinctive_tokens(best_fn, lp["name_norm"]):
                        continue
                    best_jacc = 0.0
                    for fn in fac["names_norm"]:
                        d1 = distinctive_tokens(fn)
                        d2 = lp["dist"]
                        if d1 and d2:
                            j = len(d1 & d2) / len(d1 | d2)
                            if j > best_jacc:
                                best_jacc = j
                    if best_jacc >= 0.75 and best_ratio >= 0.70:
                        tier = "medium"
                        score = round(0.80 + 0.10 * best_jacc, 3)
                        basis = "name_distinctive_tokens_city"
            elif (
                not lp["city_norm"]
                and agency in allow_county_only_agencies
                and fac_county
                and lp["county_norm"] == fac_county
            ):
                # Historical CA AB 388 license lacking street/city metadata
                if is_too_generic_name(lp["name_norm"]):
                    continue
                if has_conflicting_house_qualifier(fac["name"], lic["facility_name"]):
                    continue
                if best_exact and best_shared >= 1:
                    tier = "high" if best_shared >= 2 else "medium"
                    score = 0.90 if best_shared >= 2 else 0.84
                    basis = "ab388_exact_name_county"
                elif best_ratio >= 0.92 and best_shared >= 2:
                    if has_conflicting_distinctive_tokens(best_fn, lp["name_norm"]):
                        continue
                    tier = "medium"
                    score = round(best_ratio * 0.90, 3)
                    basis = "ab388_high_sim_county"

            if not tier:
                continue

            pair_key = (fac["id"], agency, lic["license_number"])
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)

            fac_matches.append(
                {
                    "facility_id": fac["id"],
                    "facility_name": fac["name"],
                    "facility_status": fac["status"],
                    "facility_city": fac["city"],
                    "facility_state": fac["state"],
                    "facility_deaths": fac["deaths"],
                    "state": lic["state"],
                    "agency": agency,
                    "license_number": lic["license_number"],
                    "license_facility_name": lic["facility_name"],
                    "license_type": lic["facility_type"],
                    "license_status": lic["license_status"],
                    "license_address": lic["address"],
                    "license_city": lic["city"],
                    "confidence_tier": tier,
                    "match_score": score,
                    "match_basis": basis,
                    "is_best_match_for_facility": False,
                    "citation_count": 0,
                    "severe_citation_count": 0,
                }
            )

        if fac_matches:
            # Drop ambiguous county-only AB388 fuzzy matches if facility already has a direct street/city CDSS match
            has_direct_cdss = any(
                m["agency"] == "CA_CDSS_CCLD" and not m["match_basis"].startswith("ab388_")
                for m in fac_matches
            )
            if has_direct_cdss:
                fac_matches = [
                    m for m in fac_matches if m["match_basis"] != "ab388_high_sim_county"
                ]
            # Sort by confidence_tier (high before medium), then match_score desc
            fac_matches.sort(
                key=lambda m: (0 if m["confidence_tier"] == "high" else 1, -m["match_score"], m["license_number"])
            )
            fac_matches[0]["is_best_match_for_facility"] = True
            matches.extend(fac_matches)

    return matches


# ---------------------------------------------------------------------------
# TEXAS HARVEST (data.texas.gov Socrata API)
# ---------------------------------------------------------------------------


def tx_program_category(op_type: str, care_type: str) -> str:
    ot = op_type.upper()
    ct = care_type.upper()
    if "CHILD PLACING" in ot:
        return "CHILD_PLACING_AGENCY"
    if "RESIDENTIAL TREATMENT" in ct:
        return "RTC_GRO"
    if "EMERGENCY" in ct:
        return "SHELTER_GRO"
    if "MULTIPLE" in ct:
        return "MULTIPLE_SERVICES_GRO"
    return "OTHER_GRO"


async def fetch_socrata_paged(
    client: httpx.AsyncClient,
    dataset_id: str,
    params: dict[str, str],
    page_size: int = 5000,
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    offset = 0
    url = f"{TX_SOCRATA_BASE}/{dataset_id}.json"
    while True:
        q = dict(params)
        q["$limit"] = str(page_size)
        q["$offset"] = str(offset)
        for attempt in range(4):
            try:
                r = await client.get(url, params=q)
                r.raise_for_status()
                batch = r.json()
                break
            except Exception as e:
                if attempt == 3:
                    raise RuntimeError(f"Socrata {dataset_id} failed at offset {offset}: {e}") from e
                await asyncio.sleep(1.5 * (attempt + 1))
        if not batch:
            break
        rows.extend(batch)
        if len(batch) < page_size:
            break
        offset += page_size
    return rows


async def harvest_texas(
    client: httpx.AsyncClient,
    facilities_path: Path,
    sqlite_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    t0 = time.monotonic()
    print("[TX] Fetching HHSC CCL residential operations (GRO + CPA) from data.texas.gov...", flush=True)
    ops_raw = await fetch_socrata_paged(
        client,
        TX_DS_OPS,
        {"$where": "operation_type in('General Residential Operation','Child Placing Agency')"},
    )
    print(f"[TX] Downloaded {len(ops_raw)} residential operations.", flush=True)

    licenses: list[dict[str, Any]] = []
    op_ids: list[str] = []
    op_by_id: dict[str, dict[str, Any]] = {}

    for r in ops_raw:
        op_id = clean_str(r.get("operation_id"))
        if not op_id:
            continue
        op_ids.append(op_id)
        op_type = clean_str(r.get("operation_type"))
        care_type = clean_str(r.get("care_type"))
        full_type = f"{op_type} - {care_type}" if care_type else op_type
        status_flag = clean_str(r.get("operation_status")).upper()
        temp_closed = clean_str(r.get("temporarily_closed")).upper()
        if status_flag == "Y":
            lic_status = "TEMPORARILY CLOSED" if temp_closed == "YES" else "ACTIVE"
        elif status_flag == "N":
            lic_status = "INACTIVE/CLOSED"
        else:
            lic_status = status_flag or "UNKNOWN"

        # Strict physical address only (NEVER mailing_address!)
        addr_line = clean_str(r.get("address_line"))
        if not addr_line:
            loc_addr = clean_str(r.get("location_address"))
            # Strip trailing city/state/zip if present
            addr_line = re.sub(r"\s+TX\b.*$", "", loc_addr, flags=re.I).strip()

        lic = {
            "state": "TX",
            "agency": "TX_HHSC_CCR",
            "license_number": op_id,
            "secondary_id": clean_str(r.get("operation_number")),
            "facility_name": clean_str(r.get("operation_name")),
            "licensee_or_operator": "",
            "administrator_name": clean_str(r.get("administrator_director_name")),
            "facility_type": full_type,
            "program_category": tx_program_category(op_type, care_type),
            "license_status": lic_status,
            "address": addr_line,
            "city": clean_str(r.get("city")),
            "zip": norm_zip5(r.get("zipcode") or r.get("location_address")),
            "county": clean_str(r.get("county")),
            "phone": norm_phone(r.get("phone_number")),
            "capacity": to_int(r.get("total_capacity")),
            "ages_or_population": clean_str(r.get("licensed_to_serve_ages")),
            "initial_license_date": excel_serial_to_iso(r.get("issuance_date")),
            "closed_or_expiration_date": "",
            "corrective_action": clean_str(r.get("corrective_action")).upper() == "YES",
            "adverse_action": clean_str(r.get("adverse_action")).upper() == "YES",
            "conditions_on_permit": clean_str(r.get("conditions_on_permit")).upper() == "YES",
            "total_inspections": to_int(r.get("total_inspections")) or 0,
            "total_citations": 0,
            "severe_citations": 0,
            "source_dataset": f"data.texas.gov:{TX_DS_OPS}",
            "source_url": f"https://childcare.hhs.texas.gov/Public/OperationDetails?operationId={op_id}",
        }
        licenses.append(lic)
        op_by_id[op_id] = lic

    # Fetch inspection/investigation activities (m5q4-3y3d) and non-compliances (tqgd-mf4x) in batches
    batch_size = 50
    activities_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    non_compliances: list[dict[str, Any]] = []

    print(f"[TX] Fetching inspections & non-compliances across {len(op_ids)} residential operations...", flush=True)
    sem = asyncio.Semaphore(4)

    async def fetch_batch(batch_ids: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        in_clause = ",".join(batch_ids)
        async with sem:
            acts = await fetch_socrata_paged(
                client, TX_DS_ACTS, {"$where": f"operation_id in({in_clause})"}
            )
            ncs = await fetch_socrata_paged(
                client, TX_DS_NC, {"$where": f"operation_id in({in_clause})"}
            )
            return acts, ncs

    tasks = [
        fetch_batch(op_ids[i : i + batch_size])
        for i in range(0, len(op_ids), batch_size)
    ]
    results = await asyncio.gather(*tasks)
    total_activities = 0
    for acts, ncs in results:
        total_activities += len(acts)
        for a in acts:
            oid = clean_str(a.get("operation_id"))
            aid = clean_str(a.get("activity_id"))
            if oid and aid:
                activities_by_key[(oid, aid)] = a
        non_compliances.extend(ncs)

    print(
        f"[TX] Downloaded {total_activities} inspection/investigation activities and "
        f"{len(non_compliances)} non-compliance citations.",
        flush=True,
    )

    # Fetch statewide RCCI completed abuse/neglect summary (dubt-pjrz) for summary context
    rcci_summary: dict[str, Any] = {}
    try:
        rcci_rows = await fetch_socrata_paged(
            client,
            TX_DS_RCCI,
            {
                "$select": "operation_type, disposition, validated_investigation, sum(nbr_of_completed_inv) as total",
                "$group": "operation_type, disposition, validated_investigation",
            },
        )
        rcci_by_type_disp: dict[str, int] = {}
        rcci_total = 0
        rcci_rtb = 0
        for rr in rcci_rows:
            cnt = to_int(rr.get("total")) or 0
            rcci_total += cnt
            disp = clean_str(rr.get("disposition"))
            otype = clean_str(rr.get("operation_type"))
            key = f"{otype} | {disp}"
            rcci_by_type_disp[key] = rcci_by_type_disp.get(key, 0) + cnt
            if "reason to believe" in disp.lower():
                rcci_rtb += cnt
        rcci_summary = {
            "dataset": f"data.texas.gov:{TX_DS_RCCI}",
            "fiscal_years": "FY2016-FY2025",
            "total_completed_abuse_neglect_investigations": rcci_total,
            "reason_to_believe_substantiated_total": rcci_rtb,
            "by_operation_type_and_disposition": dict(sorted(rcci_by_type_disp.items())),
        }
    except Exception as e:
        rcci_summary = {"error": str(e)}

    # Match TX facilities.json against TX HHSC residential licenses
    tx_facs = load_target_facilities(facilities_path, sqlite_path, "TX")
    matches = match_facilities_to_licenses(tx_facs, licenses)
    matched_facs_by_lic: dict[str, list[int]] = defaultdict(list)
    for m in matches:
        matched_facs_by_lic[m["license_number"]].append(m["facility_id"])

    # Normalize citations
    citations: list[dict[str, Any]] = []
    seen_cit_ids: set[str] = set()

    for nc in non_compliances:
        op_id = clean_str(nc.get("operation_id"))
        act_id = clean_str(nc.get("activity_id"))
        nc_id = clean_str(nc.get("non_compliance_id"))
        if not op_id or not nc_id:
            continue
        cit_id = f"TX_NC_{nc_id}"
        if cit_id in seen_cit_ids:
            continue
        seen_cit_ids.add(cit_id)

        act = activities_by_key.get((op_id, act_id), {})
        act_date = excel_serial_to_iso(act.get("activity_date"))
        act_type = clean_str(act.get("activity_type")) or "INSPECTION"
        self_rep = clean_str(act.get("self_report"))

        std_desc = clean_str(nc.get("standard_number_description"))
        m_code = re.match(r"^([0-9A-Za-z.()-]+)\s*[-–]\s*(.*)$", std_desc)
        cit_code = m_code.group(1) if m_code else std_desc[:40]
        severity = clean_str(nc.get("standard_risk_level"))
        narrative = clean_str(nc.get("narrative"))

        flag_text = f"{std_desc} {narrative}"
        flags = extract_flags(flag_text, narrative_only_text=narrative)
        is_severe = bool(flags) or severity.lower() in {"high", "medium high"}

        citations.append(
            {
                "citation_id": cit_id,
                "state": "TX",
                "agency": "TX_HHSC_CCR",
                "license_number": op_id,
                "matched_facility_ids": sorted(set(matched_facs_by_lic.get(op_id, []))),
                "record_type": "deficiency_citation",
                "activity_id": act_id,
                "activity_type": act_type,
                "citation_date": act_date,
                "citation_code": cit_code,
                "citation_title": std_desc,
                "severity": severity,
                "description": narrative,
                "corrected_at_inspection": clean_str(nc.get("corrected_at_inspection")),
                "corrected_date": excel_serial_to_iso(nc.get("corrected_date")),
                "penalty_amount_usd": None,
                "self_report": self_rep,
                "flags": flags,
                "is_severe": is_severe,
                "source_dataset": f"data.texas.gov:{TX_DS_NC}",
                "source_url": f"https://data.texas.gov/resource/{TX_DS_NC}.json?non_compliance_id={nc_id}",
            }
        )

    # Emit explicit enforcement action records for operations flagged with adverse_action / corrective_action
    for lic in licenses:
        op_id = lic["license_number"]
        actions: list[tuple[str, str, str]] = []
        if lic["adverse_action"]:
            actions.append(
                (
                    f"TX_ENF_{op_id}_ADVERSE",
                    "ADVERSE_ACTION",
                    "Texas HHSC CCR active/recorded Adverse Action on operation permit (revocation, suspension, denial, or refusal to renew).",
                )
            )
        if lic["corrective_action"]:
            actions.append(
                (
                    f"TX_ENF_{op_id}_CORRECTIVE",
                    "CORRECTIVE_ACTION",
                    "Texas HHSC CCR active/recorded Corrective Action (evaluation or probation) on operation permit.",
                )
            )
        for cit_id, code, desc in actions:
            citations.append(
                {
                    "citation_id": cit_id,
                    "state": "TX",
                    "agency": "TX_HHSC_CCR",
                    "license_number": op_id,
                    "matched_facility_ids": sorted(set(matched_facs_by_lic.get(op_id, []))),
                    "record_type": "enforcement_action",
                    "activity_id": "",
                    "activity_type": "ENFORCEMENT",
                    "citation_date": "",
                    "citation_code": code,
                    "citation_title": f"HHSC CCR {code.replace('_', ' ').title()}",
                    "severity": "High",
                    "description": desc,
                    "corrected_at_inspection": "",
                    "corrected_date": "",
                    "penalty_amount_usd": None,
                    "self_report": "",
                    "flags": ["revocation_suspension"],
                    "is_severe": True,
                    "source_dataset": f"data.texas.gov:{TX_DS_OPS}",
                    "source_url": f"https://data.texas.gov/resource/{TX_DS_OPS}.json?operation_id={op_id}",
                }
            )

    # Update citation counts on licenses and facility_matches
    cit_counts = Counter(c["license_number"] for c in citations)
    sev_counts = Counter(c["license_number"] for c in citations if c["is_severe"])
    for lic in licenses:
        lic["total_citations"] = cit_counts.get(lic["license_number"], 0)
        lic["severe_citations"] = sev_counts.get(lic["license_number"], 0)
    for m in matches:
        m["citation_count"] = cit_counts.get(m["license_number"], 0)
        m["severe_citation_count"] = sev_counts.get(m["license_number"], 0)

    # Write outputs
    out_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(out_dir / "licenses.jsonl", licenses)
    write_jsonl(out_dir / "facility_matches.jsonl", matches)
    write_jsonl(out_dir / "citations.jsonl", citations)

    summary = build_state_summary(
        state="TX",
        facilities=tx_facs,
        licenses=licenses,
        matches=matches,
        citations=citations,
        elapsed_sec=time.monotonic() - t0,
        open_sources=[
            {
                "name": "Texas Open Data HHSC CCL Operations (GRO + CPA)",
                "url": f"https://data.texas.gov/resource/{TX_DS_OPS}.json",
                "status": "open",
                "records_fetched": len(ops_raw),
            },
            {
                "name": "Texas Open Data HHSC CCL Inspections/Investigations/Assessments",
                "url": f"https://data.texas.gov/resource/{TX_DS_ACTS}.json",
                "status": "open",
                "records_fetched": total_activities,
            },
            {
                "name": "Texas Open Data HHSC CCL Non-Compliance Citations",
                "url": f"https://data.texas.gov/resource/{TX_DS_NC}.json",
                "status": "open",
                "records_fetched": len(non_compliances),
            },
            {
                "name": "Texas Open Data DFPS CCI 4.2 RCCI Abuse/Neglect Investigations",
                "url": f"https://data.texas.gov/resource/{TX_DS_RCCI}.json",
                "status": "open",
                "summary": rcci_summary,
            },
        ],
        blocked_or_limited_endpoints=[
            {
                "url": "https://childcare.hhs.texas.gov/Public/ChildCareSearch",
                "status": "spa_interactive_only",
                "note": "React SPA protected by Dynatrace/Cloudflare; official structured Socrata API (data.texas.gov) harvested instead. Operations closed prior to HHSC's rolling open-data retention window are not in bc5r-88dy and require a Texas Public Information Act (TPIA) request.",
            },
            {
                "url": "https://www.hhs.texas.gov/providers/health-care-facilities-regulation/chemical-dependency-treatment-facilities",
                "status": "pdf_only_no_structured_api",
                "note": "Texas HHSC psychiatric hospital & chemical dependency facility enforcement lists are published as non-API PDFs rather than structured feeds; covered by TPIA request.",
            },
        ],
    )
    with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(
        f"[TX] Done in {time.monotonic()-t0:.1f}s: {len(licenses)} licenses, "
        f"{len(matches)} facility matches ({summary['unique_facilities_matched']} unique facilities), "
        f"{len(citations)} citations ({summary['matched_citations_count']} linked to facilities.json).",
        flush=True,
    )
    return summary


# ---------------------------------------------------------------------------
# CALIFORNIA HARVEST (data.chhs.ca.gov + cdss.ca.gov AB 388 + DHCS + CDPH)
# ---------------------------------------------------------------------------


def norm_ca_fac_num(val: Any) -> str:
    digits = re.sub(r"\D", "", clean_str(val))
    if not digits:
        return ""
    return digits.zfill(9)


def ca_cdss_category(ftype: str) -> str:
    ft = ftype.upper()
    if "SHORT TERM" in ft or "STRTP" in ft:
        return "STRTP"
    if "COMMUNITY TREATMENT" in ft or ft == "CTF":
        return "CTF"
    if "GROUP HOME" in ft or " - GH" in ft or "GH -" in ft:
        return "GROUP_HOME"
    if "SMALL FAMILY" in ft:
        return "SMALL_FAMILY_HOME"
    if "FOSTER FAMILY" in ft or "ADOPTION" in ft:
        return "FOSTER_FAMILY_AGENCY"
    if "SHELTER" in ft or "CRISIS" in ft or "HOMELESS" in ft or "RUNAWAY" in ft:
        return "SHELTER_CRISIS"
    if "TRANSITIONAL HOUSING" in ft or "THPP" in ft:
        return "TRANSITIONAL_HOUSING"
    if "ADULT" in ft:
        return "ADULT_RESIDENTIAL"
    return "OTHER_RESIDENTIAL"


def parse_ab388_url_meta(url_path: str) -> dict[str, Any] | None:
    low = url_path.lower()
    if "aggregate" in low or "description" in low:
        return None
    m_yr = re.search(r"(201[6-9]|202[0-5])", url_path)
    if not m_yr:
        return None
    year = int(m_yr.group(1))
    if "admin" in low:
        kind = "admin"
    elif "incident" in low:
        kind = "incident"
    else:
        return None

    # Program type code
    if "strtp" in low:
        ptype = "STRTP"
    elif "community-treatment" in low or "community treatment" in low or "_ctf_" in low or "-ctf-" in low or "ctf_" in low:
        ptype = "CTF"
    elif "group-home" in low or "group home" in low or "_gh_" in low or "-gh-" in low or "gh_" in low:
        ptype = "GROUP_HOME"
    elif "thpp" in low or "transitional-housing" in low or "transitional housing" in low:
        ptype = "THPP"
    elif "tempscf" in low or "temporaray-shelter" in low or "temporary-shelter" in low:
        ptype = "TEMP_SCF"
    elif "transscf" in low or "trscf" in low or "transitional-shelter" in low:
        ptype = "TRANS_SCF"
    elif "tscf" in low:
        ptype = "TSCF"
    elif "yhpc" in low or "youth-homelessness" in low:
        ptype = "YHPC"
    elif "rhys" in low or "runaway" in low:
        ptype = "RHYS"
    else:
        ptype = "OTHER"

    is_accessible = "accessible" in low
    return {"year": year, "kind": kind, "ptype": ptype, "accessible": is_accessible, "path": url_path}


def parse_ab388_workbook(
    content: bytes, year: int, kind: str, ptype: str, source_url: str
) -> list[dict[str, Any]]:
    rows = parse_xlsx_first_sheet(content)
    if not rows:
        return []
    header_idx = -1
    headers: list[str] = []
    for idx, row in enumerate(rows[:20]):
        joined = " ".join(clean_str(x).lower() for x in row)
        if "facility name" in joined and ("license" in joined or "facility number" in joined or "county" in joined):
            header_idx = idx
            headers = [clean_str(x) for x in row]
            break
    if header_idx < 0:
        return []

    # Map normalized header labels to column indices
    def find_col(*needles: str) -> int:
        for i, h in enumerate(headers):
            hl = re.sub(r"\s+", " ", h.lower())
            if all(n in hl for n in needles):
                return i
        return -1

    c_name = find_col("facility name")
    c_county = find_col("county")
    c_lic = find_col("facility license number")
    if c_lic < 0:
        c_lic = find_col("facility number")
    c_cap = find_col("capacity")
    c_status = find_col("facility status")
    c_first = find_col("license first date")
    c_closed = find_col("closed date")

    out: list[dict[str, Any]] = []
    if kind == "admin":
        c_tot_comp = find_col("total complaints")
        c_p1 = find_col("priority 1")
        c_p2 = find_col("priority 2")
        c_p3 = find_col("priority 3")
        c_p4 = find_col("priority 4")
        c_subst = find_col("substantiated")
        c_cit = find_col("citation")
        c_excl = find_col("excluded")
        c_susp = find_col("suspension")
        c_rev = find_col("revocation")
        c_surr = find_col("surrender")

        for row in rows[header_idx + 1 :]:
            if c_name < 0 or c_name >= len(row):
                continue
            fname = clean_str(row[c_name])
            if not fname or fname.lower().startswith(("total", "note", "source", "*", "1", "2", "3", "data ")):
                continue
            fnum = norm_ca_fac_num(row[c_lic]) if 0 <= c_lic < len(row) else ""
            if not fnum or len(fnum) < 7:
                continue
            def g(col_i: int) -> int:
                return (to_int(row[col_i]) or 0) if 0 <= col_i < len(row) else 0

            out.append(
                {
                    "year": year,
                    "kind": "admin",
                    "ptype": ptype,
                    "facility_number": fnum,
                    "facility_name": fname,
                    "county": clean_str(row[c_county]) if 0 <= c_county < len(row) else "",
                    "capacity": to_int(row[c_cap]) if 0 <= c_cap < len(row) else None,
                    "facility_status": clean_str(row[c_status]) if 0 <= c_status < len(row) else "",
                    "license_first_date": excel_serial_to_iso(row[c_first]) if 0 <= c_first < len(row) else "",
                    "closed_date": excel_serial_to_iso(row[c_closed]) if 0 <= c_closed < len(row) else "",
                    "total_complaints": g(c_tot_comp),
                    "priority_1": g(c_p1),
                    "priority_2": g(c_p2),
                    "priority_3": g(c_p3),
                    "priority_4": g(c_p4),
                    "substantiated_allegations": g(c_subst),
                    "complaint_citations": g(c_cit),
                    "individuals_excluded": g(c_excl),
                    "license_suspension": g(c_susp),
                    "license_revocation": g(c_rev),
                    "license_surrendered": g(c_surr),
                    "source_url": source_url,
                }
            )
    else:
        c_tot_le = find_col("total law enforcement")
        c_ua = find_col("ua")
        if c_ua < 0:
            c_ua = find_col("awol")
        c_assault = find_col("assaultive")
        c_other_t = find_col("all other contacts")
        c_out_cit = find_col("outcome", "citation")
        c_out_ret = find_col("returned")
        c_out_det = find_col("detained")
        c_out_arr = find_col("arrest")
        c_out_jh = find_col("juvenile hall")
        c_out_oth = find_col("outcome", "all other")

        for row in rows[header_idx + 1 :]:
            if c_name < 0 or c_name >= len(row):
                continue
            fname = clean_str(row[c_name])
            if not fname or fname.lower().startswith(("total", "note", "source", "*", "1", "2", "3", "data ")):
                continue
            fnum = norm_ca_fac_num(row[c_lic]) if 0 <= c_lic < len(row) else ""
            if not fnum or len(fnum) < 7:
                continue
            def g(col_i: int) -> int:
                return (to_int(row[col_i]) or 0) if 0 <= col_i < len(row) else 0

            out.append(
                {
                    "year": year,
                    "kind": "incident",
                    "ptype": ptype,
                    "facility_number": fnum,
                    "facility_name": fname,
                    "county": clean_str(row[c_county]) if 0 <= c_county < len(row) else "",
                    "capacity": to_int(row[c_cap]) if 0 <= c_cap < len(row) else None,
                    "total_le_contacts": g(c_tot_le),
                    "le_ua_runaway": g(c_ua),
                    "le_assaultive": g(c_assault),
                    "le_other": g(c_other_t),
                    "outcome_citation": g(c_out_cit),
                    "outcome_returned": g(c_out_ret),
                    "outcome_detained": g(c_out_det),
                    "outcome_arrest": g(c_out_arr),
                    "outcome_juvenile_hall": g(c_out_jh),
                    "outcome_other": g(c_out_oth),
                    "source_url": source_url,
                }
            )
    return out


async def fetch_arcgis_all(
    client: httpx.AsyncClient, url: str, where: str, out_fields: str = "*"
) -> list[dict[str, Any]]:
    feats: list[dict[str, Any]] = []
    offset = 0
    page = 1000
    while True:
        params = {
            "where": where,
            "outFields": out_fields,
            "returnGeometry": "false",
            "resultOffset": str(offset),
            "resultRecordCount": str(page),
            "f": "json",
        }
        r = await client.get(url, params=params)
        r.raise_for_status()
        data = r.json()
        batch = [f["attributes"] for f in data.get("features", [])]
        if not batch:
            break
        feats.extend(batch)
        if len(batch) < page and not data.get("exceededTransferLimit"):
            break
        offset += len(batch)
    return feats


async def harvest_california(
    client: httpx.AsyncClient,
    facilities_path: Path,
    sqlite_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    t0 = time.monotonic()
    ca_facs = load_target_facilities(facilities_path, sqlite_path, "CA")
    city_to_county: dict[str, str] = {}

    # ------------------------------------------------------------------
    # 1. CDSS CHHS 24-Hour Residential Care for Children + FFA + ArcGIS
    # ------------------------------------------------------------------
    print("[CA] Downloading CDSS CHHS 24-Hour Children's Residential, FFA, and ArcGIS FeatureServer...", flush=True)
    r_24hr, r_ffa, r_mh, r_mhrc, r_si = await asyncio.gather(
        client.get(CA_CHHS_24HR_URL),
        client.get(CA_CHHS_FFA_URL),
        client.get(CA_DHCS_MH_URL),
        client.get(CA_DHCS_MHRC_URL),
        client.get(CA_DHCS_SI_URL),
    )
    r_24hr.raise_for_status()
    r_ffa.raise_for_status()
    r_mh.raise_for_status()
    r_mhrc.raise_for_status()
    r_si.raise_for_status()

    cdss_by_num: dict[str, dict[str, Any]] = {}

    def ingest_cdss_csv(text: str, dataset_label: str, keep_all: bool = True) -> list[dict[str, Any]]:
        rows_out: list[dict[str, Any]] = []
        for row in csv.DictReader(io.StringIO(text)):
            fnum = norm_ca_fac_num(row.get("facility_number"))
            if not fnum:
                continue
            city = clean_str(row.get("facility_city"))
            county = clean_str(row.get("county_name"))
            if city and county:
                city_to_county[norm_city(city)] = norm_county(county)
            ftype = clean_str(row.get("facility_type"))
            lic = {
                "state": "CA",
                "agency": "CA_CDSS_CCLD",
                "license_number": fnum,
                "secondary_id": "",
                "facility_name": clean_str(row.get("facility_name")),
                "licensee_or_operator": clean_str(row.get("licensee")),
                "administrator_name": clean_str(row.get("facility_administrator")),
                "facility_type": ftype,
                "program_category": ca_cdss_category(ftype),
                "license_status": clean_str(row.get("facility_status")),
                "address": clean_str(row.get("facility_address")),
                "city": city,
                "zip": norm_zip5(row.get("facility_zip")),
                "county": county,
                "phone": norm_phone(row.get("facility_telephone_number")),
                "capacity": to_int(row.get("facility_capacity")),
                "ages_or_population": "Children/Youth" if "children" in dataset_label.lower() else "",
                "initial_license_date": excel_serial_to_iso(row.get("license_first_date")),
                "closed_or_expiration_date": excel_serial_to_iso(row.get("closed_date")),
                "corrective_action": False,
                "adverse_action": clean_str(row.get("facility_status")).upper() in {"ON PROBATION", "REVOKED", "SUSPENDED"},
                "conditions_on_permit": False,
                "total_inspections": None,
                "total_citations": 0,
                "severe_citations": 0,
                "source_dataset": dataset_label,
                "source_url": f"https://www.ccld.dss.ca.gov/carefacilitysearch/FacDetail/{fnum}",
            }
            if keep_all:
                cdss_by_num[fnum] = lic
            rows_out.append(lic)
        return rows_out

    c24_rows = ingest_cdss_csv(r_24hr.text, "data.chhs.ca.gov:ccl-facilities:24hr-children", keep_all=True)
    ffa_rows = ingest_cdss_csv(r_ffa.text, "data.chhs.ca.gov:ccl-facilities:ffa", keep_all=True)

    # Also pull ArcGIS CDSS_CCL_Facilities (CHILDRENS RESIDENTIAL excl. RESOURCE FAMILY HOME)
    arcgis_cdss = await fetch_arcgis_all(
        client,
        CA_ARCGIS_CDSS_URL,
        "PROGRAM_TYPE = 'CHILDRENS RESIDENTIAL' AND FAC_TYPE_DESC <> 'RESOURCE FAMILY HOME'",
    )
    arcgis_status_map = {3: "LICENSED", 4: "PENDING", 5: "ON PROBATION", 6: "CLOSED", 12: "APPROVED"}
    arcgis_added = 0
    for a in arcgis_cdss:
        fnum = norm_ca_fac_num(a.get("FAC_NBR"))
        if not fnum:
            continue
        city = clean_str(a.get("RES_CITY"))
        county = clean_str(a.get("COUNTY"))
        if city and county:
            city_to_county[norm_city(city)] = norm_county(county)
        if fnum in cdss_by_num:
            # Fill missing address/city/zip if CHHS CSV had "Unavailable"
            ex = cdss_by_num[fnum]
            if not ex["address"] and clean_str(a.get("RES_STREET_ADDR")):
                ex["address"] = clean_str(a.get("RES_STREET_ADDR"))
            if not ex["city"] and city:
                ex["city"] = city
            if not ex["zip"] and norm_zip5(a.get("RES_ZIP_CODE")):
                ex["zip"] = norm_zip5(a.get("RES_ZIP_CODE"))
        else:
            ftype = clean_str(a.get("FAC_TYPE_DESC"))
            st_code = to_int(a.get("STATUS"))
            st_str = arcgis_status_map.get(st_code, str(st_code or ""))
            cdss_by_num[fnum] = {
                "state": "CA",
                "agency": "CA_CDSS_CCLD",
                "license_number": fnum,
                "secondary_id": "",
                "facility_name": clean_str(a.get("NAME")),
                "licensee_or_operator": "",
                "administrator_name": "",
                "facility_type": ftype,
                "program_category": ca_cdss_category(ftype),
                "license_status": st_str,
                "address": clean_str(a.get("RES_STREET_ADDR")),
                "city": city,
                "zip": norm_zip5(a.get("RES_ZIP_CODE")),
                "county": county,
                "phone": norm_phone(a.get("FAC_PHONE_NBR")),
                "capacity": to_int(a.get("CAPACITY")),
                "ages_or_population": "Children/Youth",
                "initial_license_date": "",
                "closed_or_expiration_date": "",
                "corrective_action": False,
                "adverse_action": st_str == "ON PROBATION",
                "conditions_on_permit": False,
                "total_inspections": None,
                "total_citations": 0,
                "severe_citations": 0,
                "source_dataset": "data.chhs.ca.gov:CDSS_CCL_Facilities_ArcGIS",
                "source_url": f"https://www.ccld.dss.ca.gov/carefacilitysearch/FacDetail/{fnum}",
            }
            arcgis_added += 1

    print(
        f"[CA] CDSS base licenses: {len(c24_rows)} 24hr-children + {len(ffa_rows)} FFA + "
        f"{arcgis_added} ArcGIS additions = {len(cdss_by_num)} unique CDSS licenses.",
        flush=True,
    )

    # ------------------------------------------------------------------
    # 2. CDSS AB 388 Facility-Level Admin & Incident Workbooks (2016-2024)
    # ------------------------------------------------------------------
    print("[CA] Fetching CDSS AB 388 index and 2016-2024 facility-level Excel workbooks...", flush=True)
    r_ab_idx = await client.get(CA_CDSS_AB388_INDEX)
    r_ab_idx.raise_for_status()
    raw_xlsx_links = sorted(set(re.findall(r'href=["\']([^"\']*\.xlsx[^"\']*)["\']', r_ab_idx.text, re.I)))

    # Deduplicate by (year, kind, ptype), preferring Accessible version
    ab_selected: dict[tuple[int, str, str], dict[str, Any]] = {}
    for link in raw_xlsx_links:
        meta = parse_ab388_url_meta(link)
        if not meta:
            continue
        key = (meta["year"], meta["kind"], meta["ptype"])
        prev = ab_selected.get(key)
        if prev is None or (meta["accessible"] and not prev["accessible"]):
            ab_selected[key] = meta

    print(f"[CA] Downloading {len(ab_selected)} deduplicated AB 388 workbooks (2016-2024)...", flush=True)
    sem = asyncio.Semaphore(4)
    ab_admin_rows: list[dict[str, Any]] = []
    ab_incident_rows: list[dict[str, Any]] = []
    ab_errors: list[str] = []

    async def download_ab(meta: dict[str, Any]) -> None:
        path = meta["path"]
        if path.startswith("/"):
            encoded_path = urllib.parse.quote(path, safe="/?:=&%-_.~+")
            url = "https://www.cdss.ca.gov" + encoded_path
        else:
            url = path
        async with sem:
            for attempt in range(4):
                try:
                    rr = await client.get(url)
                    if rr.status_code == 200 and rr.content[:2] == b"PK":
                        parsed = parse_ab388_workbook(
                            rr.content, meta["year"], meta["kind"], meta["ptype"], url
                        )
                        if meta["kind"] == "admin":
                            ab_admin_rows.extend(parsed)
                        else:
                            ab_incident_rows.extend(parsed)
                        return
                    if attempt == 3:
                        ab_errors.append(f"HTTP {rr.status_code} {url}")
                except Exception as e:
                    if attempt == 3:
                        ab_errors.append(f"ERR {url}: {e}")
                await asyncio.sleep(0.8 * (attempt + 1))

    await asyncio.gather(*(download_ab(m) for m in ab_selected.values()))
    print(
        f"[CA] Parsed AB 388: {len(ab_admin_rows)} facility-year admin rows, "
        f"{len(ab_incident_rows)} facility-year incident rows ({len(ab_errors)} workbook errors).",
        flush=True,
    )

    # Register historical/closed AB 388 licenses not in 2025 CHHS CSV
    ab_added_licenses = 0
    for row in ab_admin_rows + ab_incident_rows:
        fnum = row["facility_number"]
        if fnum not in cdss_by_num:
            cdss_by_num[fnum] = {
                "state": "CA",
                "agency": "CA_CDSS_CCLD",
                "license_number": fnum,
                "secondary_id": "",
                "facility_name": row["facility_name"],
                "licensee_or_operator": "",
                "administrator_name": "",
                "facility_type": row["ptype"],
                "program_category": ca_cdss_category(row["ptype"]),
                "license_status": row.get("facility_status") or "HISTORICAL_AB388",
                "address": "",
                "city": "",
                "zip": "",
                "county": row["county"],
                "phone": "",
                "capacity": row["capacity"],
                "ages_or_population": "Children/Youth",
                "initial_license_date": row.get("license_first_date", ""),
                "closed_or_expiration_date": row.get("closed_date", ""),
                "corrective_action": False,
                "adverse_action": False,
                "conditions_on_permit": False,
                "total_inspections": None,
                "total_citations": 0,
                "severe_citations": 0,
                "source_dataset": "cdss.ca.gov:AB388-2016-2024",
                "source_url": f"https://www.ccld.dss.ca.gov/carefacilitysearch/FacDetail/{fnum}",
            }
            ab_added_licenses += 1
        else:
            # Fill closed_date or initial_license_date if missing
            ex = cdss_by_num[fnum]
            if not ex["initial_license_date"] and row.get("license_first_date"):
                ex["initial_license_date"] = row["license_first_date"]
            if not ex["closed_or_expiration_date"] and row.get("closed_date"):
                ex["closed_or_expiration_date"] = row["closed_date"]

    # Mark adverse_action on CDSS license if AB 388 ever recorded suspension/revocation/surrender
    for row in ab_admin_rows:
        if row["license_suspension"] > 0 or row["license_revocation"] > 0 or row["license_surrendered"] > 0:
            cdss_by_num[row["facility_number"]]["adverse_action"] = True

    print(f"[CA] Added {ab_added_licenses} historical AB 388 licenses (total CDSS={len(cdss_by_num)}).", flush=True)

    # ------------------------------------------------------------------
    # 3. DHCS Mental Health (STRTP/CTF/MHRC/PHF) + DHCS SUD Recovery
    # ------------------------------------------------------------------
    dhcs_licenses: list[dict[str, Any]] = []
    # 3a. DHCS Certified and Approved Residential Mental Health Programs
    for row in csv.DictReader(io.StringIO(r_mh.text)):
        cert = clean_str(row.get("CERTIFICATE NUMBER"))
        pname = clean_str(row.get("PROGRAM NAME"))
        if not cert and not pname:
            continue
        city = clean_str(row.get("CITY"))
        county = clean_str(row.get("COUNTY"))
        if city and county:
            city_to_county[norm_city(city)] = norm_county(county)
        ftype = clean_str(row.get("TYPE"))
        dhcs_licenses.append(
            {
                "state": "CA",
                "agency": "CA_DHCS_MH",
                "license_number": cert or f"DHCS_MH_{re.sub(r'[^A-Z0-9]+', '_', pname.upper())[:40]}",
                "secondary_id": "",
                "facility_name": pname,
                "licensee_or_operator": clean_str(row.get("LICENSEE")),
                "administrator_name": "",
                "facility_type": ftype,
                "program_category": ca_cdss_category(ftype) if ftype.upper() in {"STRTP", "CTF"} else "MHRC_PHF",
                "license_status": clean_str(row.get("TYPE OF APPLICATION")) or "CERTIFIED",
                "address": clean_str(row.get("FACILITY ADDRESS")),
                "city": city,
                "zip": norm_zip5(row.get("ZIP CODE")),
                "county": county,
                "phone": "",
                "capacity": to_int(row.get("BEDS")),
                "ages_or_population": "Children/Youth" if ftype.upper() in {"STRTP", "CTF"} else "",
                "initial_license_date": "",
                "closed_or_expiration_date": "",
                "corrective_action": False,
                "adverse_action": False,
                "conditions_on_permit": False,
                "total_inspections": None,
                "total_citations": 0,
                "severe_citations": 0,
                "source_dataset": "data.chhs.ca.gov:certified-and-approved-residential-mental-health-programs",
                "source_url": CA_DHCS_MH_URL,
            }
        )

    # 3b. DHCS Licensed MHRC and PHF
    for row in csv.DictReader(io.StringIO(r_mhrc.text)):
        rec_id = clean_str(row.get("Record ID"))
        if not rec_id:
            continue
        city = clean_str(row.get("Physical City"))
        addr = clean_str(row.get("Physical Address"))
        addr2 = clean_str(row.get("Physical Address 2"))
        if addr2:
            addr = f"{addr} {addr2}".strip()
        dhcs_licenses.append(
            {
                "state": "CA",
                "agency": "CA_DHCS_MH",
                "license_number": f"MHRC_{rec_id.replace(' ', '_')}",
                "secondary_id": rec_id,
                "facility_name": clean_str(row.get("Facility Name")),
                "licensee_or_operator": clean_str(row.get("Legal Name")),
                "administrator_name": "",
                "facility_type": clean_str(row.get("Service Type")),
                "program_category": "MHRC_PHF",
                "license_status": clean_str(row.get("Type of Application")) or "LICENSED",
                "address": addr,
                "city": city,
                "zip": norm_zip5(row.get("Physical Zip")),
                "county": "",
                "phone": norm_phone(row.get("Facility Phone")),
                "capacity": to_int(row.get("Client/Patient Capacity")),
                "ages_or_population": clean_str(row.get("Target Population")),
                "initial_license_date": "",
                "closed_or_expiration_date": excel_serial_to_iso(row.get("Expiration Date")),
                "corrective_action": False,
                "adverse_action": False,
                "conditions_on_permit": False,
                "total_inspections": None,
                "total_citations": 0,
                "severe_citations": 0,
                "source_dataset": "data.chhs.ca.gov:licensed-mhrc-and-phf",
                "source_url": CA_DHCS_MHRC_URL,
            }
        )

    # 3c. DHCS SUD Recovery Treatment Facilities (ArcGIS)
    print("[CA] Fetching DHCS SUD Recovery Treatment Facilities (ArcGIS)...", flush=True)
    sud_raw = await fetch_arcgis_all(client, CA_DHCS_SUD_ARCGIS_URL, "1=1")
    sud_all: list[dict[str, Any]] = []
    for a in sud_raw:
        app_no = clean_str(a.get("Application_Number"))
        if not app_no:
            continue
        city = clean_str(a.get("Facility_City"))
        county = clean_str(a.get("CountyName"))
        if city and county:
            city_to_county[norm_city(city)] = norm_county(county)
        addr1 = clean_str(a.get("Facility_Address1"))
        addr2 = clean_str(a.get("Facility_Address2"))
        addr = f"{addr1} {addr2}".strip() if addr2 else addr1
        tpop = clean_str(a.get("Target_Population"))
        waiver = clean_str(a.get("Adolescent_Waiver"))
        is_youth = (
            waiver.upper() in {"Y", "YES", "TRUE", "1"}
            or any(k in tpop.upper() for k in ["ADOL", "YOUTH", "TEEN", "MINOR", "CHILD"])
        )
        exp_ms = a.get("Expiration_Date")
        exp_iso = ""
        if isinstance(exp_ms, (int, float)) and exp_ms > 0:
            try:
                exp_iso = datetime.fromtimestamp(exp_ms / 1000.0, tz=timezone.utc).date().isoformat()
            except Exception:
                pass
        sud_all.append(
            {
                "state": "CA",
                "agency": "CA_DHCS_SUD",
                "license_number": app_no,
                "secondary_id": clean_str(a.get("Program_Code")),
                "facility_name": clean_str(a.get("Facility_Name")),
                "licensee_or_operator": clean_str(a.get("Legal_Entity_Name")),
                "administrator_name": "",
                "facility_type": f"SUD Recovery Treatment ({clean_str(a.get('Type_of_Application'))})".strip(),
                "program_category": "SUD_ADOLESCENT" if is_youth else "SUD_RESIDENTIAL",
                "license_status": "LICENSED",
                "address": addr,
                "city": city,
                "zip": norm_zip5(a.get("Facility_Zip")),
                "county": county,
                "phone": norm_phone(a.get("Facility_Phone")),
                "capacity": to_int(a.get("Total_Capacity")) or to_int(a.get("Treatment_Capacity")),
                "ages_or_population": f"{tpop} (Adolescent Waiver: {waiver})".strip() if waiver else tpop,
                "initial_license_date": "",
                "closed_or_expiration_date": exp_iso,
                "corrective_action": False,
                "adverse_action": False,
                "conditions_on_permit": False,
                "total_inspections": None,
                "total_citations": 0,
                "severe_citations": 0,
                "source_dataset": "data.chhs.ca.gov:sud-recovery-treatment-facilities",
                "source_url": "https://gis.dhcs.ca.gov/datasets/CADHCS::sud-recovery-treatment-facilities",
                "_is_youth": is_youth,
            }
        )

    # ------------------------------------------------------------------
    # 4. CDPH Licensed Healthcare Facilities + State Enforcement Actions 1997-2023
    # ------------------------------------------------------------------
    print("[CA] Downloading CDPH Healthcare Facility Locations & State Enforcement Actions (1997-2023)...", flush=True)
    r_cdph_loc, r_cdph_sea = await asyncio.gather(
        client.get(CA_CDPH_LOC_URL),
        client.get(CA_CDPH_SEA_URL),
    )
    r_cdph_loc.raise_for_status()
    r_cdph_sea.raise_for_status()

    cdph_all: dict[str, dict[str, Any]] = {}
    psych_codes = {"APH", "PHF", "CDRH", "CLHF"}
    for row in csv.DictReader(io.StringIO(r_cdph_loc.text)):
        facid = clean_str(row.get("FACID"))
        if not facid:
            continue
        city = clean_str(row.get("CITY"))
        county = clean_str(row.get("COUNTY_NAME"))
        if city and county:
            city_to_county[norm_city(city)] = norm_county(county)
        fcode = clean_str(row.get("FAC_TYPE_CODE")).upper()
        fdr = clean_str(row.get("FAC_FDR"))
        # Only consider psychiatric/behavioral/hospital/ICF facilities (skip dialysis, SNF, clinics)
        if fcode not in {"APH", "PHF", "CDRH", "GACH", "ICFDD", "ICFDDH", "ICFDDN", "ICF", "CTC"}:
            continue
        cdph_all[facid] = {
            "state": "CA",
            "agency": "CA_CDPH",
            "license_number": facid,
            "secondary_id": clean_str(row.get("NPI") or row.get("CCN")),
            "facility_name": clean_str(row.get("FACNAME")),
            "licensee_or_operator": clean_str(row.get("BUSINESS_NAME") or row.get("FACADMIN")),
            "administrator_name": clean_str(row.get("FACADMIN")),
            "facility_type": f"{fcode} - {fdr}" if fdr else fcode,
            "program_category": "ACUTE_PSYCH_HOSPITAL" if fcode in psych_codes else f"CDPH_{fcode}",
            "license_status": clean_str(row.get("FAC_STATUS_TYPE_CODE")) or "OPEN",
            "address": clean_str(row.get("ADDRESS")),
            "city": city,
            "zip": norm_zip5(row.get("ZIP")),
            "county": county,
            "phone": norm_phone(row.get("CONTACT_PHONE_NUMBER")),
            "capacity": to_int(row.get("CAPACITY")),
            "ages_or_population": "",
            "initial_license_date": excel_serial_to_iso(row.get("PARTICIPATION_DATE")),
            "closed_or_expiration_date": "",
            "corrective_action": False,
            "adverse_action": False,
            "conditions_on_permit": False,
            "total_inspections": None,
            "total_citations": 0,
            "severe_citations": 0,
            "source_dataset": "data.chhs.ca.gov:healthcare-facility-locations",
            "source_url": CA_CDPH_LOC_URL,
            "_fcode": fcode,
        }

    # Also check Adult Residential Facilities CSV strictly for matches to CA facilities.json
    print("[CA] Checking CDSS Adult Residential Facilities for matched youth/transitional programs...", flush=True)
    r_arf = await client.get(CA_CHHS_ARF_URL)
    r_arf.raise_for_status()
    arf_all = ingest_cdss_csv(r_arf.text, "data.chhs.ca.gov:ccl-facilities:arf", keep_all=False)
    for rec in arf_all:
        rec["agency"] = "CA_CDSS_ARF"

    # ------------------------------------------------------------------
    # 5. Run Strict Matching across ALL CA agency pools
    # ------------------------------------------------------------------
    cdss_list = list(cdss_by_num.values())
    all_candidate_licenses = cdss_list + dhcs_licenses + sud_all + list(cdph_all.values()) + arf_all

    print(
        f"[CA] Matching 703 CA facilities against {len(all_candidate_licenses)} state license candidates "
        f"(city->county table has {len(city_to_county)} cities)...",
        flush=True,
    )
    matches = match_facilities_to_licenses(
        ca_facs,
        all_candidate_licenses,
        city_to_county=city_to_county,
        allow_county_only_agencies={"CA_CDSS_CCLD"},
        strict_name_required_agencies={"CA_CDPH", "CA_CDSS_ARF", "CA_DHCS_SUD"},
    )

    matched_lic_keys = {(m["agency"], m["license_number"]) for m in matches}
    matched_facs_by_lic_key: dict[tuple[str, str], list[int]] = defaultdict(list)
    for m in matches:
        matched_facs_by_lic_key[(m["agency"], m["license_number"])].append(m["facility_id"])

    # Keep lean filtered licenses.jsonl:
    # - ALL CDSS Children's Residential & FFA & AB 388 licenses
    # - ALL DHCS Mental Health (STRTP/CTF/MHRC/PHF)
    # - DHCS SUD: youth/adolescent waiver OR matched to facilities.json
    # - CDPH: Acute Psychiatric Hospital (APH) / PHF / CDRH OR matched to facilities.json
    # - CDSS ARF: matched to facilities.json ONLY
    kept_licenses: list[dict[str, Any]] = []
    kept_keys: set[tuple[str, str]] = set()

    def add_lic(rec: dict[str, Any]) -> None:
        key = (rec["agency"], rec["license_number"])
        if key in kept_keys:
            return
        kept_keys.add(key)
        clean_rec = {k: v for k, v in rec.items() if not k.startswith("_")}
        kept_licenses.append(clean_rec)

    for rec in cdss_list:
        add_lic(rec)
    for rec in dhcs_licenses:
        add_lic(rec)
    for rec in sud_all:
        if rec.get("_is_youth") or (rec["agency"], rec["license_number"]) in matched_lic_keys:
            add_lic(rec)
    for rec in cdph_all.values():
        if rec.get("_fcode") in {"APH", "PHF", "CDRH"} or (rec["agency"], rec["license_number"]) in matched_lic_keys:
            add_lic(rec)
    for rec in arf_all:
        if (rec["agency"], rec["license_number"]) in matched_lic_keys:
            add_lic(rec)

    # ------------------------------------------------------------------
    # 6. Build California Citations / Compliance Findings
    # ------------------------------------------------------------------
    citations: list[dict[str, Any]] = []
    seen_cit_ids: set[str] = set()

    # 6a. AB 388 Administrative (Complaints, Priority 1, Substantiated, Citations, Exclusions, Revocations/Suspensions/Surrenders)
    for row in ab_admin_rows:
        fnum = row["facility_number"]
        tot = row["total_complaints"]
        p1 = row["priority_1"]
        subst = row["substantiated_allegations"]
        ccit = row["complaint_citations"]
        excl = row["individuals_excluded"]
        susp = row["license_suspension"]
        rev = row["license_revocation"]
        surr = row["license_surrendered"]
        if (tot + p1 + subst + ccit + excl + susp + rev + surr) == 0:
            continue

        cit_id = f"CA_AB388_{row['year']}_{fnum}_ADMIN"
        if cit_id in seen_cit_ids:
            continue
        seen_cit_ids.add(cit_id)

        parts = [
            f"CY {row['year']} CDSS AB 388 Administrative Summary ({row['ptype']}):",
            f"Total Complaints={tot} (Priority 1={p1}, Priority 2={row['priority_2']}, Priority 3={row['priority_3']}, Priority 4={row['priority_4']});",
            f"Substantiated Allegations={subst}; Citations from Complaints={ccit};",
            f"Individuals Excluded={excl}; License Suspensions={susp}; License Revocations={rev}; License Surrendered={surr}.",
        ]
        desc = " ".join(parts)

        extra_flags: list[str] = []
        if p1 > 0:
            extra_flags.append("abuse")
        if excl > 0:
            extra_flags.append("staff_exclusion")
        if susp > 0 or rev > 0 or surr > 0:
            extra_flags.append("revocation_suspension")

        if rev > 0 or susp > 0:
            sev = "Revocation/Suspension"
        elif excl > 0 or p1 > 0:
            sev = "Priority 1 / Exclusion"
        elif subst > 0 or ccit > 0:
            sev = "Substantiated Citation"
        else:
            sev = "Complaint Received"

        is_severe = bool(rev or susp or surr or excl or p1 or subst or ccit)

        citations.append(
            {
                "citation_id": cit_id,
                "state": "CA",
                "agency": "CA_CDSS_CCLD",
                "license_number": fnum,
                "matched_facility_ids": sorted(set(matched_facs_by_lic_key.get(("CA_CDSS_CCLD", fnum), []))),
                "record_type": "ab388_complaint_enforcement_summary",
                "activity_id": f"AB388-{row['year']}-ADMIN",
                "activity_type": "ANNUAL_AB388_ADMIN",
                "citation_date": f"{row['year']}-12-31",
                "citation_code": f"AB388-ADMIN-{row['year']}",
                "citation_title": f"CDSS AB 388 {row['year']} Complaints, Citations, and Enforcement Actions ({row['ptype']})",
                "severity": sev,
                "description": desc,
                "corrected_at_inspection": "",
                "corrected_date": "",
                "penalty_amount_usd": None,
                "self_report": "",
                "flags": sorted(set(extra_flags)),
                "is_severe": is_severe,
                "source_dataset": f"cdss.ca.gov:AB388-{row['year']}-admin",
                "source_url": row["source_url"],
            }
        )

    # 6b. AB 388 Law Enforcement Incident Summaries (UA/Runaways, Assaultive Behavior, Arrests, Juvenile Hall)
    for row in ab_incident_rows:
        fnum = row["facility_number"]
        tot_le = row["total_le_contacts"]
        if tot_le == 0:
            continue
        cit_id = f"CA_AB388_{row['year']}_{fnum}_INCIDENT"
        if cit_id in seen_cit_ids:
            continue
        seen_cit_ids.add(cit_id)

        desc = (
            f"CY {row['year']} CDSS AB 388 Law Enforcement Incident Summary ({row['ptype']}): "
            f"Total LE Contacts={tot_le} "
            f"(Unauthorized Absence/Runaway={row['le_ua_runaway']}, Assaultive/Aggressive={row['le_assaultive']}, Other={row['le_other']}); "
            f"Outcomes: Arrest={row['outcome_arrest']}, Juvenile Hall={row['outcome_juvenile_hall']}, "
            f"Detained={row['outcome_detained']}, Citation={row['outcome_citation']}, "
            f"Returned to Facility={row['outcome_returned']}, Other={row['outcome_other']}."
        )
        extra_flags = []
        if row["le_ua_runaway"] > 0:
            extra_flags.append("runaway")
        if row["le_assaultive"] > 0:
            extra_flags.append("abuse")
        if row["outcome_arrest"] > 0 or row["outcome_juvenile_hall"] > 0 or row["outcome_detained"] > 0:
            extra_flags.append("law_enforcement_arrest")

        if row["outcome_arrest"] > 0 or row["outcome_juvenile_hall"] > 0:
            sev = "Arrest / Juvenile Hall"
        elif row["le_assaultive"] > 0:
            sev = "Assaultive Incident"
        else:
            sev = "Law Enforcement Contact"

        is_severe = bool(row["outcome_arrest"] or row["outcome_juvenile_hall"] or row["le_assaultive"] or row["le_ua_runaway"] >= 10)

        citations.append(
            {
                "citation_id": cit_id,
                "state": "CA",
                "agency": "CA_CDSS_CCLD",
                "license_number": fnum,
                "matched_facility_ids": sorted(set(matched_facs_by_lic_key.get(("CA_CDSS_CCLD", fnum), []))),
                "record_type": "ab388_law_enforcement_incident_summary",
                "activity_id": f"AB388-{row['year']}-INCIDENT",
                "activity_type": "ANNUAL_AB388_INCIDENT",
                "citation_date": f"{row['year']}-12-31",
                "citation_code": f"AB388-LE-{row['year']}",
                "citation_title": f"CDSS AB 388 {row['year']} Law Enforcement Contacts ({row['ptype']})",
                "severity": sev,
                "description": desc,
                "corrected_at_inspection": "",
                "corrected_date": "",
                "penalty_amount_usd": None,
                "self_report": "",
                "flags": sorted(set(extra_flags)),
                "is_severe": is_severe,
                "source_dataset": f"cdss.ca.gov:AB388-{row['year']}-incident",
                "source_url": row["source_url"],
            }
        )

    # 6c. CDPH Health Facilities State Enforcement Actions 1997-2023 (for kept CDPH licenses: APH/PHF/CDRH + matched)
    kept_cdph_ids = {lic["license_number"] for lic in kept_licenses if lic["agency"] == "CA_CDPH"}
    sea_rows = parse_xlsx_first_sheet(r_cdph_sea.content)
    cdph_sea_kept = 0
    if sea_rows:
        hdr = [clean_str(x) for x in sea_rows[0]]
        hidx = {h: i for i, h in enumerate(hdr)}

        def sval(row: list[str], col: str) -> str:
            i = hidx.get(col, -1)
            return clean_str(row[i]) if 0 <= i < len(row) else ""

        for row in sea_rows[1:]:
            facid = sval(row, "FACID")
            fcode = sval(row, "FAC_TYPE_CODE").upper()
            if facid not in kept_cdph_ids and fcode not in {"APH", "PHF", "CDRH"}:
                continue
            # Ensure APH/PHF/CDRH from SEA even if closed & absent from current locations CSV is in kept_licenses
            if facid and ("CA_CDPH", facid) not in kept_keys:
                add_lic(
                    {
                        "state": "CA",
                        "agency": "CA_CDPH",
                        "license_number": facid,
                        "secondary_id": "",
                        "facility_name": sval(row, "FACILITY_NAME"),
                        "licensee_or_operator": "",
                        "administrator_name": "",
                        "facility_type": f"{fcode} - {sval(row, 'FAC_FDR')}",
                        "program_category": "ACUTE_PSYCH_HOSPITAL",
                        "license_status": "HISTORICAL_CDPH_SEA",
                        "address": "",
                        "city": "",
                        "zip": "",
                        "county": "",
                        "phone": "",
                        "capacity": None,
                        "ages_or_population": "",
                        "initial_license_date": "",
                        "closed_or_expiration_date": "",
                        "corrective_action": False,
                        "adverse_action": True,
                        "conditions_on_permit": False,
                        "total_inspections": None,
                        "total_citations": 0,
                        "severe_citations": 0,
                        "source_dataset": "data.chhs.ca.gov:healthcare-facility-state-enforcement-actions",
                        "source_url": CA_CDPH_SEA_URL,
                    }
                )
                kept_cdph_ids.add(facid)

            pnum = sval(row, "PENALTY_NUMBER") or f"{facid}_{cdph_sea_kept}"
            cit_id = f"CA_CDPH_{pnum}"
            if cit_id in seen_cit_ids:
                continue
            seen_cit_ids.add(cit_id)
            cdph_sea_kept += 1

            pdetail = sval(row, "PENALTY_DETAIL")
            pcat = sval(row, "PENALTY_CATEGORY")
            pcat_oth = sval(row, "PENALTY_CATEGORY_OTHER")
            ptype = sval(row, "PENALTY_TYPE")
            disp = sval(row, "DISPOSITION")
            cls_init = sval(row, "CLASS_ASSESSED_INITIAL")
            cls_fin = sval(row, "CLASS_ASSESSED_FINAL")
            death_rel = sval(row, "DEATH_RELATED").upper()
            amt_init = to_float(sval(row, "TOTAL_AMOUNT_INITIAL"))
            amt_fin = to_float(sval(row, "TOTAL_AMOUNT_DUE_FINAL"))
            issue_dt = excel_serial_to_iso(sval(row, "PENALTY_ISSUE_DATE"))
            viol_dt = excel_serial_to_iso(sval(row, "VIOLATION_FROM_DATE"))

            sev = f"Class {cls_fin or cls_init}" if (cls_fin or cls_init) else (ptype or "Enforcement")
            death_note = "; Death-related violation" if death_rel == "Y" else ""
            desc = (
                f"CDPH {ptype} ({pdetail}); Category: {pcat}"
                + (f" ({pcat_oth})" if pcat_oth else "")
                + f"; Disposition: {disp}{death_note}; "
                + f"Initial Penalty: ${amt_init or 0:,.0f}, Final Due: ${amt_fin or 0:,.0f}."
            )
            extra_flags = ["revocation_suspension"]
            if death_rel == "Y":
                extra_flags.append("death")
            flags = extract_flags(f"{pdetail} {pcat} {pcat_oth}", extra_flags)

            citations.append(
                {
                    "citation_id": cit_id,
                    "state": "CA",
                    "agency": "CA_CDPH",
                    "license_number": facid,
                    "matched_facility_ids": sorted(set(matched_facs_by_lic_key.get(("CA_CDPH", facid), []))),
                    "record_type": "enforcement_action",
                    "activity_id": sval(row, "ACLAIMS_VISIT_NUMBER") or sval(row, "EVENTID"),
                    "activity_type": "ENFORCEMENT",
                    "citation_date": issue_dt or viol_dt,
                    "citation_code": pdetail or ptype,
                    "citation_title": f"CDPH {ptype} - {pcat or pdetail}",
                    "severity": sev,
                    "description": desc,
                    "corrected_at_inspection": "",
                    "corrected_date": "",
                    "penalty_amount_usd": amt_fin if amt_fin is not None else amt_init,
                    "self_report": "",
                    "flags": flags,
                    "is_severe": True,
                    "source_dataset": "data.chhs.ca.gov:healthcare-facility-state-enforcement-actions",
                    "source_url": CA_CDPH_SEA_URL,
                }
            )

    # 6d. DHCS Medi-Cal Provider Suspended & Ineligible (S&I) List — match strictly by verified NPI or exact org name+city
    npi_to_facs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fac in ca_facs:
        for npi in fac["nppes_npis"]:
            npi_to_facs[npi].append(fac)

    si_hits = 0
    for row in csv.DictReader(io.StringIO(r_si.text)):
        prov_nums = re.findall(r"\b(\d{10})\b", clean_str(row.get("Provider Number")))
        hit_facs: list[dict[str, Any]] = []
        matched_npi = ""
        for pn in prov_nums:
            if pn in npi_to_facs:
                hit_facs = npi_to_facs[pn]
                matched_npi = pn
                break
        if not hit_facs:
            continue
        si_hits += 1
        org_name = " ".join(
            p for p in [clean_str(row.get("First Name")), clean_str(row.get("Last Name"))] if p
        )
        susp_dt = excel_serial_to_iso(row.get("Date of Suspension"))
        lic_no = clean_str(row.get("License Number")) or matched_npi
        si_key = f"SI_{matched_npi}"
        if ("CA_DHCS_SI", si_key) not in kept_keys:
            add_lic(
                {
                    "state": "CA",
                    "agency": "CA_DHCS_SI",
                    "license_number": si_key,
                    "secondary_id": lic_no,
                    "facility_name": org_name,
                    "licensee_or_operator": clean_str(row.get("A/K/A-Also Known As\nD/B/A-Doing Business as")),
                    "administrator_name": "",
                    "facility_type": clean_str(row.get("Provider Type")),
                    "program_category": "MEDI_CAL_SUSPENDED",
                    "license_status": "SUSPENDED_INELIGIBLE",
                    "address": clean_str(row.get("Address(es)")),
                    "city": "",
                    "zip": norm_zip5(row.get("Address(es)")),
                    "county": "",
                    "phone": "",
                    "capacity": None,
                    "ages_or_population": "",
                    "initial_license_date": "",
                    "closed_or_expiration_date": susp_dt,
                    "corrective_action": False,
                    "adverse_action": True,
                    "conditions_on_permit": False,
                    "total_inspections": None,
                    "total_citations": 0,
                    "severe_citations": 0,
                    "source_dataset": "data.chhs.ca.gov:provider-suspended-and-ineligible-list-s-i-list",
                    "source_url": CA_DHCS_SI_URL,
                }
            )
        for hf in hit_facs:
            matches.append(
                {
                    "facility_id": hf["id"],
                    "facility_name": hf["name"],
                    "facility_status": hf["status"],
                    "facility_city": hf["city"],
                    "facility_state": "CA",
                    "facility_deaths": hf["deaths"],
                    "state": "CA",
                    "agency": "CA_DHCS_SI",
                    "license_number": si_key,
                    "license_facility_name": org_name,
                    "license_type": clean_str(row.get("Provider Type")),
                    "license_status": "SUSPENDED_INELIGIBLE",
                    "license_address": clean_str(row.get("Address(es)")),
                    "license_city": "",
                    "confidence_tier": "high",
                    "match_score": 0.99,
                    "match_basis": "npi_exact_dhcs_si_list",
                    "is_best_match_for_facility": False,
                    "citation_count": 1,
                    "severe_citation_count": 1,
                }
            )
        cit_id = f"CA_DHCS_SI_{matched_npi}_{susp_dt or 'NA'}"
        if cit_id not in seen_cit_ids:
            seen_cit_ids.add(cit_id)
            citations.append(
                {
                    "citation_id": cit_id,
                    "state": "CA",
                    "agency": "CA_DHCS_SI",
                    "license_number": si_key,
                    "matched_facility_ids": sorted({hf["id"] for hf in hit_facs}),
                    "record_type": "medicaid_suspension",
                    "activity_id": matched_npi,
                    "activity_type": "ENFORCEMENT",
                    "citation_date": susp_dt,
                    "citation_code": "DHCS-SI-SUSPENSION",
                    "citation_title": "DHCS Medi-Cal Provider Suspended and Ineligible List",
                    "severity": "Suspended/Ineligible",
                    "description": (
                        f"Listed on California DHCS Medi-Cal Suspended & Ineligible List: "
                        f"{org_name} (Provider Type: {clean_str(row.get('Provider Type'))}, "
                        f"NPI: {matched_npi}, Effective: {susp_dt}, Period: {clean_str(row.get('Active Period'))})."
                    ),
                    "corrected_at_inspection": "",
                    "corrected_date": "",
                    "penalty_amount_usd": None,
                    "self_report": "",
                    "flags": ["revocation_suspension"],
                    "is_severe": True,
                    "source_dataset": "data.chhs.ca.gov:provider-suspended-and-ineligible-list-s-i-list",
                    "source_url": CA_DHCS_SI_URL,
                }
            )

    # Update citation counts on kept_licenses and matches
    cit_counts = Counter((c["agency"], c["license_number"]) for c in citations)
    sev_counts = Counter((c["agency"], c["license_number"]) for c in citations if c["is_severe"])
    for lic in kept_licenses:
        k = (lic["agency"], lic["license_number"])
        lic["total_citations"] = cit_counts.get(k, 0)
        lic["severe_citations"] = sev_counts.get(k, 0)
    for m in matches:
        k = (m["agency"], m["license_number"])
        m["citation_count"] = cit_counts.get(k, 0)
        m["severe_citation_count"] = sev_counts.get(k, 0)

    # Write outputs
    out_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(out_dir / "licenses.jsonl", kept_licenses)
    write_jsonl(out_dir / "facility_matches.jsonl", matches)
    write_jsonl(out_dir / "citations.jsonl", citations)

    summary = build_state_summary(
        state="CA",
        facilities=ca_facs,
        licenses=kept_licenses,
        matches=matches,
        citations=citations,
        elapsed_sec=time.monotonic() - t0,
        open_sources=[
            {
                "name": "CA CHHS CDSS 24-Hour Residential Care for Children + FFA + ArcGIS",
                "url": CA_CHHS_24HR_URL,
                "status": "open",
                "records_fetched": len(cdss_by_num),
            },
            {
                "name": "CA CDSS AB 388 Facility-Level Administrative & Incident Workbooks (2016-2024)",
                "url": CA_CDSS_AB388_INDEX,
                "status": "open",
                "workbooks_selected": len(ab_selected),
                "admin_rows_parsed": len(ab_admin_rows),
                "incident_rows_parsed": len(ab_incident_rows),
                "workbook_errors": ab_errors,
            },
            {
                "name": "CA CHHS DHCS Certified Residential Mental Health Programs + MHRC/PHF",
                "url": CA_DHCS_MH_URL,
                "status": "open",
                "records_fetched": len(dhcs_licenses),
            },
            {
                "name": "CA CHHS DHCS SUD Recovery Treatment Facilities (ArcGIS)",
                "url": CA_DHCS_SUD_ARCGIS_URL,
                "status": "open",
                "records_fetched": len(sud_all),
            },
            {
                "name": "CA CHHS CDPH Healthcare Facility Locations & State Enforcement Actions 1997-2023",
                "url": CA_CDPH_SEA_URL,
                "status": "open",
                "enforcement_actions_kept": cdph_sea_kept,
            },
            {
                "name": "CA CHHS DHCS Medi-Cal Provider Suspended and Ineligible List",
                "url": CA_DHCS_SI_URL,
                "status": "open",
                "matched_suspensions": si_hits,
            },
        ],
        blocked_or_limited_endpoints=[
            {
                "url": "https://www.ccld.dss.ca.gov/carefacilitysearch/",
                "status": "network_timeout_blocked",
                "note": "TCP connection to 162.2.15.153:443 timed out after 10s from homebase (CDSS network firewall/IP block). Individual LIC 809 inspection reports and DownloadData Type A/B citation CSVs on ccld.dss.ca.gov are unavailable from this host and require a CPRA request or unblocked network.",
            },
            {
                "url": "https://secure.dss.ca.gov/CareFacilitySearch/",
                "status": "connection_refused",
                "note": "TCP connection refused on 162.2.15.20:443.",
            },
            {
                "url": "https://www.dhcs.ca.gov/individuals/Pages/Probationary-Status-Suspended-and-Revoked-Programs.aspx",
                "status": "waf_blocked_incapsula_403",
                "note": "HTTP 403 Imperva Incapsula WAF challenge (/_Incapsula_Resource). Not bypassed per strict policy; DHCS CHHS open data feeds used instead and detailed revocations covered by CPRA request.",
            },
        ],
    )
    with open(out_dir / "summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print(
        f"[CA] Done in {time.monotonic()-t0:.1f}s: {len(kept_licenses)} licenses, "
        f"{len(matches)} facility matches ({summary['unique_facilities_matched']} unique facilities), "
        f"{len(citations)} citations ({summary['matched_citations_count']} linked to facilities.json).",
        flush=True,
    )
    return summary


# ---------------------------------------------------------------------------
# Output & Summary Utilities
# ---------------------------------------------------------------------------


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    with open(path, "w", encoding="utf-8") as f:
        for rec in records:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def build_state_summary(
    state: str,
    facilities: list[dict[str, Any]],
    licenses: list[dict[str, Any]],
    matches: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    elapsed_sec: float,
    open_sources: list[dict[str, Any]],
    blocked_or_limited_endpoints: list[dict[str, Any]],
) -> dict[str, Any]:
    unique_fac_ids = {m["facility_id"] for m in matches}
    unique_high_ids = {m["facility_id"] for m in matches if m["confidence_tier"] == "high"}
    death_facs = [f for f in facilities if f["deaths"] > 0]
    death_matches = [m for m in matches if m["facility_deaths"] > 0]
    unique_death_matched = {m["facility_id"] for m in death_matches}

    matched_cits = [c for c in citations if c["matched_facility_ids"]]
    sev_cits = [c for c in citations if c["is_severe"]]
    matched_sev_cits = [c for c in matched_cits if c["is_severe"]]

    flag_counts_all: Counter[str] = Counter()
    flag_counts_matched: Counter[str] = Counter()
    for c in citations:
        for fl in c["flags"]:
            flag_counts_all[fl] += 1
            if c["matched_facility_ids"]:
                flag_counts_matched[fl] += 1

    # Top matched facilities by severe citations
    fac_cit_tot: Counter[int] = Counter()
    fac_cit_sev: Counter[int] = Counter()
    fac_meta = {f["id"]: f for f in facilities}
    for c in matched_cits:
        for fid in c["matched_facility_ids"]:
            fac_cit_tot[fid] += 1
            if c["is_severe"]:
                fac_cit_sev[fid] += 1

    top_facilities = []
    for fid, sev_cnt in fac_cit_sev.most_common(25):
        fm = fac_meta.get(fid, {})
        top_facilities.append(
            {
                "facility_id": fid,
                "facility_name": fm.get("name", ""),
                "city": fm.get("city", ""),
                "status": fm.get("status", ""),
                "deaths": fm.get("deaths", 0),
                "total_citations": fac_cit_tot[fid],
                "severe_citations": sev_cnt,
            }
        )

    return {
        "state": state,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "elapsed_seconds": round(elapsed_sec, 2),
        "target_facilities_count": len(facilities),
        "target_death_facilities_count": len(death_facs),
        "licenses_count": len(licenses),
        "licenses_by_agency": dict(Counter(l["agency"] for l in licenses)),
        "licenses_by_category": dict(Counter(l["program_category"] for l in licenses)),
        "licenses_by_status": dict(Counter(l["license_status"] for l in licenses)),
        "facility_matches_count": len(matches),
        "unique_facilities_matched": len(unique_fac_ids),
        "unique_facilities_matched_high_confidence": len(unique_high_ids),
        "unique_death_facilities_matched": len(unique_death_matched),
        "death_facility_matches": [
            {
                "facility_id": m["facility_id"],
                "facility_name": m["facility_name"],
                "deaths": m["facility_deaths"],
                "agency": m["agency"],
                "license_number": m["license_number"],
                "license_facility_name": m["license_facility_name"],
                "confidence_tier": m["confidence_tier"],
                "match_basis": m["match_basis"],
                "citation_count": m["citation_count"],
                "severe_citation_count": m["severe_citation_count"],
            }
            for m in death_matches
        ],
        "matches_by_tier": dict(Counter(m["confidence_tier"] for m in matches)),
        "matches_by_basis": dict(Counter(m["match_basis"] for m in matches)),
        "matches_by_agency": dict(Counter(m["agency"] for m in matches)),
        "citations_count": len(citations),
        "severe_citations_count": len(sev_cits),
        "matched_citations_count": len(matched_cits),
        "matched_severe_citations_count": len(matched_sev_cits),
        "citations_by_agency": dict(Counter(c["agency"] for c in citations)),
        "citations_by_record_type": dict(Counter(c["record_type"] for c in citations)),
        "citations_by_severity": dict(Counter(c["severity"] for c in citations)),
        "flag_counts_all_citations": dict(flag_counts_all.most_common()),
        "flag_counts_matched_facilities": dict(flag_counts_matched.most_common()),
        "top_matched_facilities_by_severe_citations": top_facilities,
        "open_sources": open_sources,
        "blocked_or_limited_endpoints": blocked_or_limited_endpoints,
    }


async def main_async(args: argparse.Namespace) -> None:
    timeout = httpx.Timeout(45.0, connect=15.0)
    headers = {"User-Agent": USER_AGENT}
    async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
        if args.state in ("all", "tx"):
            await harvest_texas(
                client,
                Path(args.facilities),
                Path(args.sqlite),
                Path(args.out_dir) / "tx",
            )
        if args.state in ("all", "ca"):
            await harvest_california(
                client,
                Path(args.facilities),
                Path(args.sqlite),
                Path(args.out_dir) / "ca",
            )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Harvest CA and TX public state licensing and inspection/citation records."
    )
    parser.add_argument("--state", choices=["all", "ca", "tx"], default="all")
    parser.add_argument("--facilities", default=str(DEFAULT_FACILITIES_PATH))
    parser.add_argument("--sqlite", default=str(DEFAULT_SQLITE_PATH))
    parser.add_argument("--out-dir", default=str(DEFAULT_OUT_ROOT))
    args = parser.parse_args()
    asyncio.run(main_async(args))


if __name__ == "__main__":
    main()
