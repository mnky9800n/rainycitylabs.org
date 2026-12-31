#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""
Harvest CMS NPPES (NPI-2) records for youth residential facilities and operators
listed in facilities.json using the CMS NPPES REST API v2.1.

Resource-safe design for low-disk/low-RAM hosts:
- Never downloads the multi-GB bulk NPPES CSV dump.
- Uses polite bounded async concurrency with retry/backoff.
- Caches deduplicated NPI records and completed query keys in JSONL under
  data/nppes/cache/ so runs are fully resumable.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import difflib
import json
import os
import re
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx

NPPES_API_URL = "https://npiregistry.cms.hhs.gov/api/"
DEFAULT_FACILITIES_PATH = Path(
    "/home/mnky9800n/repos/mnky9800n.github.io/troubled-teens-map/data/facilities.json"
)
DEFAULT_OUT_DIR = Path("/home/mnky9800n/repos/rainy-city-labs-data/data/nppes")

# Core youth residential / behavioral health residential taxonomies (Phase 1 sweep)
CORE_TAXONOMY_SWEEP: list[tuple[str, str]] = [
    ("322D00000X", "Residential Treatment Facility, Emotionally Disturbed Children"),
    ("323P00000X", "Psychiatric Residential Treatment Facility"),
    ("320800000X", "Community Based Residential Treatment Facility, Mental Illness"),
    ("3245S0500X", "Substance Abuse Treatment, Children"),
    (
        "320600000X",
        "Residential Treatment Facility, Intellectual and/or Developmental Disabilities",
    ),
]

# Targeted behavioral taxonomies for ZIP-based lookup of unmatched high-priority facilities
DEATH_ZIP_TAXONOMIES: list[tuple[str, str]] = [
    ("283Q00000X", "Psychiatric Hospital"),
    ("324500000X", "Substance Abuse Rehabilitation Facility"),
    ("251S00000X", "Community/Behavioral Health"),
]

YOUTH_RTC_TAXONOMY_CODES = {
    "322D00000X",
    "323P00000X",
    "320800000X",
    "3245S0500X",
    "320600000X",
    "320700000X",
    "320900000X",
    "324500000X",
}

# Strict behavioral/residential/psych/addiction/youth taxonomies (required for fuzzy & operator matches)
STRICT_BEHAVIORAL_CODES = YOUTH_RTC_TAXONOMY_CODES | {
    "283Q00000X",  # Psychiatric Hospital
    "273R00000X",  # Psychiatric Unit
    "276400000X",  # Substance Use Disorder Unit
    "251S00000X",  # Community/Behavioral Health
    "253J00000X",  # Foster Care Agency
    "251B00000X",  # Case Management
    "261QM0801X",  # Clinic/Center - Mental Health
    "261QM0850X",  # Adult Mental Health
    "261QM0855X",  # Adolescent and Children Mental Health
    "261QR0405X",  # Rehabilitation, Substance Use Disorder
    "3104A0630X",  # Assisted Living, Behavioral Disturbances
    "311Z00000X",  # Custodial Care Facility
    "315P00000X",  # Intermediate Care Facility, IDD
    "2084P0800X",  # Psychiatry
    "2084P0804X",  # Child & Adolescent Psychiatry
    "2084A0401X",  # Addiction Medicine
}

BEHAVIORAL_RELATED_CODES = STRICT_BEHAVIORAL_CODES | {
    "273Y00000X",  # Rehabilitation Unit
    "282NC2000X",  # Children's Hospital
    "282N00000X",  # General Acute Care Hospital
    "251300000X",  # Local Education Agency (LEA)
    "252Y00000X",  # Early Intervention Provider Agency
    "251C00000X",  # Day Training, Developmentally Disabled Services
    "251K00000X",  # Public Health or Welfare
    "251T00000X",  # PACE Provider
    "251V00000X",  # Voluntary or Charitable
    "261QC1500X",  # Community Health
    "261QF0400X",  # Federally Qualified Health Center
    "261Q00000X",  # Clinic/Center
    "310400000X",  # Assisted Living Facility
    "193200000X",  # Multi-Specialty Group
    "193400000X",  # Single Specialty Group
    "171M00000X",  # Case Manager/Care Coordinator
    "172V00000X",  # Community Health Worker
    "174400000X",  # Specialist
}

OUTPATIENT_COUNTY_CLINIC_CODES = {
    "261QM0801X",
    "261QM0850X",
    "261QM0855X",
    "251S00000X",
}

BEHAVIORAL_PREFIXES = (
    "32",     # Residential Treatment Facilities
    "2084P",  # Psychiatry
)

OUTPATIENT_THERAPY_PREFIXES = (
    "101Y",   # Counselor
    "103T",   # Psychologist
    "1041",   # Social Worker
    "106H",   # Marriage & Family Therapist
    "103K",   # Behavioral Analyst
    "103G",   # Clinical Neuropsychologist
)

# Clearly unrelated specialties to block on name-only / fuzzy matches
UNRELATED_PREFIXES = (
    "11",     # Chiropractic
    "12",     # Dental
    "15",     # Eye and Vision
    "18",     # Pharmacy Service Providers
    "21",     # Podiatric
    "22",     # Respiratory, Developmental, Rehabilitative and Restorative (PT/OT/SLP)
    "23",     # Speech, Language and Hearing
    "29",     # Laboratories
    "33",     # Suppliers (DME, Pharmacy, Eyewear)
    "34",     # Transportation (Ambulance, Taxi)
    "207L",   # Anesthesiology
    "207N",   # Dermatology
    "207P",   # Emergency Medicine
    "207R",   # Internal Medicine
    "207T",   # Neurological Surgery
    "207V",   # OB/GYN
    "207W",   # Ophthalmology
    "207X",   # Orthopaedic Surgery
    "207Y",   # Otolaryngology
    "207Z",   # Pathology
    "2085",   # Radiology
    "2086",   # Surgery
    "2088",   # Urology
    "204",    # Dentistry/Oral/Neuromusculoskeletal
    "261QD",  # Dental Clinic
    "261QP",  # Physical Therapy / Podiatric / Ambulatory Surgical Clinic
    "261QR02", # Radiology Clinic
    "261QU",  # Urgent Care
    "251E",   # Home Health
    "251G",   # Hospice Care
    "251J",   # Nursing Care
    "3140",   # Skilled Nursing Facility
)

LEGAL_SUFFIXES = {
    "INC",
    "INCORPORATED",
    "LLC",
    "LLP",
    "LP",
    "LTD",
    "LIMITED",
    "CORP",
    "CORPORATION",
    "CO",
    "COMPANY",
    "PC",
    "PA",
    "PLLC",
    "PLC",
    "LC",
    "SC",
    "PS",
    "L3C",
    "NP",
    "NFP",
    "DBA",
    "A",
    "AN",
    "THE",
    "USA",
    "US",
    "II",
    "III",
}

GENERIC_FACILITY_WORDS = {
    "ACADEMY",
    "ADOLESCENT",
    "ADOLESCENTS",
    "ADULT",
    "ALTERNATIVE",
    "ALTERNATIVES",
    "AND",
    "AT",
    "BEHAVIORAL",
    "BOARDING",
    "BOOT",
    "BOY",
    "BOYS",
    "CAMP",
    "CAMPUS",
    "CARE",
    "CENTER",
    "CENTERS",
    "CENTRE",
    "CHILD",
    "CHILDREN",
    "CHILDRENS",
    "CHRISTIAN",
    "CLINIC",
    "COMMUNITY",
    "CORRECTIONAL",
    "COUNSELING",
    "COUNTY",
    "CRISIS",
    "DAY",
    "DEPARTMENT",
    "DEPT",
    "DETENTION",
    "DEVELOPMENT",
    "DEVELOPMENTAL",
    "EDUCATION",
    "EDUCATIONAL",
    "EMERGENCY",
    "FACILITIES",
    "FACILITY",
    "FAMILIES",
    "FAMILY",
    "FOR",
    "FOSTER",
    "FOUNDATION",
    "GIRL",
    "GIRLS",
    "GROUP",
    "HALL",
    "HEALTH",
    "HEALTHCARE",
    "HELP",
    "HOME",
    "HOMES",
    "HOSPITAL",
    "HOUSE",
    "HUMAN",
    "IN",
    "INSTITUTE",
    "INTERVENTION",
    "JUSTICE",
    "JUVENILE",
    "KIDS",
    "LEARNING",
    "LIFE",
    "LIVING",
    "MANAGEMENT",
    "MEDICAL",
    "MENTAL",
    "MINISTRIES",
    "MINISTRY",
    "NATIONAL",
    "NETWORK",
    "OF",
    "ON",
    "ORGANIZATION",
    "OUTDOOR",
    "PARTNERS",
    "PLACE",
    "PREPARATORY",
    "PREP",
    "PROGRAM",
    "PROGRAMS",
    "PROJECT",
    "PRTF",
    "PSYCHIATRIC",
    "PSYCHOLOGICAL",
    "RANCH",
    "RECOVERY",
    "REHAB",
    "REHABILITATION",
    "RESIDENCE",
    "RESIDENTIAL",
    "RESOURCES",
    "RTC",
    "SCHOOL",
    "SCHOOLS",
    "SERVICE",
    "SERVICES",
    "SHELTER",
    "SOCIAL",
    "SOLUTIONS",
    "SPECIAL",
    "SPECIALTY",
    "STATE",
    "SUBSTANCE",
    "SUPPORT",
    "SYSTEM",
    "SYSTEMS",
    "TEEN",
    "TEENS",
    "THERAPEUTIC",
    "THERAPY",
    "TRAINING",
    "TRANSITIONAL",
    "TREATMENT",
    "VILLAGE",
    "WELLNESS",
    "WILDERNESS",
    "YOUNG",
    "YOUTH",
    "YOUTHS",
}

# Single ambiguous names that should never match state-wide without city/address
AMBIGUOUS_SINGLE_WORDS = {
    "ALLIANCE",
    "ALPHA",
    "ALTERNATIVES",
    "ANCHOR",
    "ASCENT",
    "ASPEN",
    "AURORA",
    "BEACON",
    "BETHANY",
    "BRIDGE",
    "BRIDGES",
    "BRIDGEWAY",
    "CALVARY",
    "CANYON",
    "CASCADE",
    "CATALYST",
    "CEDAR",
    "CHOICES",
    "CHANGES",
    "COMPASS",
    "CONNECTIONS",
    "CORNERSTONE",
    "COURAGE",
    "COVENANT",
    "CROSSING",
    "CROSSROADS",
    "DESTINY",
    "DISCOVERY",
    "EAGLE",
    "ELEVATE",
    "EMPOWER",
    "EVERGREEN",
    "FAITH",
    "FOUNDATIONS",
    "FREEDOM",
    "GATEWAY",
    "GENESIS",
    "GRACE",
    "HARBOR",
    "HARMONY",
    "HARVEST",
    "HAVEN",
    "HEARTLAND",
    "HERITAGE",
    "HIGHLAND",
    "HIGHLANDS",
    "HOPE",
    "HORIZON",
    "HORIZONS",
    "IMPACT",
    "INSIGHT",
    "INTEGRITY",
    "JOURNEY",
    "JOURNEYS",
    "KEYSTONE",
    "LAKESIDE",
    "LEGACY",
    "LIBERTY",
    "LIGHTHOUSE",
    "MEADOWS",
    "MERCY",
    "MILESTONE",
    "MILESTONES",
    "MOUNTAIN",
    "NEW",
    "NORTHSTAR",
    "OAK",
    "OASIS",
    "ODYSSEY",
    "OPTIONS",
    "OUTREACH",
    "PARADIGM",
    "PATHWAY",
    "PATHWAYS",
    "PHOENIX",
    "PINE",
    "PINNACLE",
    "PIONEER",
    "PROMISE",
    "PROVIDENCE",
    "QUEST",
    "RECOVERY",
    "REFLECTIONS",
    "REFUGE",
    "RENEWAL",
    "RESTORATION",
    "RIDGE",
    "RIVER",
    "RIVERSIDE",
    "SANCTUARY",
    "SERENITY",
    "SHEPHERD",
    "SIERRA",
    "SOLUTIONS",
    "SPECTRUM",
    "SPRING",
    "SPRINGS",
    "STEPPING",
    "SUMMIT",
    "SUNRISE",
    "SUNSET",
    "SYNERGY",
    "THRESHOLD",
    "TIMBERLINE",
    "TRANSITIONS",
    "TRINITY",
    "TRIUMPH",
    "TURNING",
    "UNITY",
    "VALLEY",
    "VICTORY",
    "VIEWPOINT",
    "VISION",
    "VISIONS",
    "VISTA",
    "WILLOW",
    "WINGS",
}

GENERIC_PHRASES = {
    "TURNING POINT",
    "NEW BEGINNINGS",
    "SECOND CHANCE",
    "NEW HORIZONS",
    "NEW HORIZON",
    "NEW HOPE",
    "NEW LIFE",
    "NEW DAY",
    "NEW PATH",
    "NEW PATHWAYS",
    "NEW DIRECTION",
    "NEW DIRECTIONS",
    "NEW CREATION",
    "NEW VISION",
    "NEW VISIONS",
    "NEW PERSPECTIVES",
    "NEW LEAF",
    "NEW JOURNEY",
    "NEW ROADS",
    "NEW START",
    "STEPPING STONES",
    "STEPPING STONE",
    "HELPING HANDS",
    "GUIDING HANDS",
    "LOVING HANDS",
    "CARING HANDS",
    "HEALING HANDS",
    "OPEN ARMS",
    "OPEN HANDS",
    "GIVING TREE",
    "LIVING WATER",
    "SECOND WIND",
    "INNER PEACE",
    "FULL CIRCLE",
    "TRUE NORTH",
    "HIGH POINT",
    "HIGH ROAD",
    "CLEAR VIEW",
    "CLEARVIEW",
    "MOUNTAIN VIEW",
    "VALLEY VIEW",
    "CREEK VIEW",
    "RIVER VIEW",
    "LAKE VIEW",
    "OAK GROVE",
    "PINE GROVE",
    "CEDAR RIDGE",
    "PINE RIDGE",
    "OAK RIDGE",
    "SILVER CREEK",
    "CEDAR CREEK",
    "WILLOW CREEK",
    "SPRING CREEK",
    "BEAR CREEK",
    "RED ROCK",
    "BLUE RIDGE",
    "GREEN VALLEY",
    "GOLDEN VALLEY",
    "SUN VALLEY",
    "HAPPY VALLEY",
    "PLEASANT VALLEY",
    "GULF COAST",
    "WEST COAST",
    "EAST COAST",
    "NORTH COAST",
    "SOUTH COAST",
    "TREASURE COAST",
    "SPACE COAST",
    "FIRST COAST",
    "GOLD COAST",
    "EMERALD COAST",
    "SUN COAST",
    "SUNCOAST",
    "CENTRAL VALLEY",
    "BAY AREA",
    "TAMPA BAY",
    "TWIN CITIES",
    "HIGH DESERT",
    "BIG SKY",
    "FOUR CORNERS",
    "FIRST STEP",
    "NEXT STEP",
    "SAFE HAVEN",
    "SAFE HARBOR",
    "OPEN DOOR",
    "FRESH START",
    "BRIGHT FUTURES",
    "BRIGHT HORIZONS",
    "BETTER FUTURES",
    "POSITIVE CHANGES",
    "INNER HARBOR",
    "ST JOSEPH",
    "ST MARY",
    "ST MARYS",
    "ST JUDE",
    "ST FRANCIS",
    "ST VINCENT",
    "ST ANNE",
    "ST ANTHONY",
    "ST CHARLES",
    "ST MICHAEL",
    "ST JOHN",
    "ST JOHNS",
    "GOOD SHEPHERD",
    "CROSSROADS",
    "SAN FRANCISCO",
    "LOS ANGELES",
    "SAN DIEGO",
    "SANTA CRUZ",
    "SANTA BARBARA",
    "SANTA MONICA",
    "SANTA CLARA",
    "SANTA FE",
    "SANTA ROSA",
    "SAN JOSE",
    "SAN ANTONIO",
    "SAN MATEO",
    "PALM BEACH",
    "PALM SPRINGS",
    "WEST PALM",
    "SALT LAKE",
    "LAS VEGAS",
    "FORT WORTH",
    "KANSAS CITY",
    "NEW ORLEANS",
    "ST LOUIS",
    "SAINT LOUIS",
    "TWIN FALLS",
    "GRAND RAPIDS",
    "COLORADO SPRINGS",
    "VIRGINIA BEACH",
    "MYRTLE BEACH",
    "DAYTONA BEACH",
    "LONG BEACH",
}

WEAK_GEO_WORDS = {
    "NORTH", "SOUTH", "EAST", "WEST", "NORTHERN", "SOUTHERN", "EASTERN", "WESTERN",
    "CENTRAL", "COAST", "COASTAL", "GULF", "PACIFIC", "ATLANTIC", "VALLEY",
    "MOUNTAIN", "MOUNTAINS", "DESERT", "PLAINS", "PIEDMONT", "MIDWEST",
    "NORTHEAST", "NORTHWEST", "SOUTHEAST", "SOUTHWEST", "METRO", "METROPOLITAN",
    "REGIONAL", "TRI", "COUNTY", "CITY", "BAY", "LAKE", "RIVER", "CREEK", "RIDGE",
    "HILLS", "HEIGHTS", "PARK", "VIEW", "WOOD", "WOODS", "GROVE", "OAKS", "PINES",
    "SPRINGS", "MEADOW", "MEADOWS", "CANYON", "SUNSET", "SUNRISE", "GOLDEN",
    "SILVER", "BLUE", "GREEN", "RED", "WHITE", "BLACK", "GREAT", "GRAND",
    "FIRST", "SECOND", "THIRD", "NEW", "OLD", "GOOD", "BETTER", "BEST", "BRIGHT",
    "SAFE", "OPEN", "FRESH", "POSITIVE", "INNER", "OUTER", "UPPER", "LOWER",
    "UNIVERSAL", "AMERICAN", "NATIONAL", "UNITED", "WESTERN", "EASTERN",
    "IMPERIAL", "ORANGE", "RIVERSIDE", "MERCED", "FRESNO", "KERN", "TULARE",
    "KINGS", "MARION", "CLARK", "JEFFERSON", "WASHINGTON", "FRANKLIN", "JACKSON",
    "MADISON", "MONROE", "LINCOLN", "UNION", "WAYNE", "WARREN", "GRANT", "CLAY",
    "POLK", "SCOTT", "HENRY", "LEE", "CARROLL", "GREENE", "SHELBY", "FAYETTE",
    "MORGAN", "MONTGOMERY", "POINT", "STEP", "STEPS", "PATH", "WAY", "DOOR",
    "STAR", "LIGHT", "TREE", "OAK", "PINE", "CEDAR", "WILLOW", "MAPLE", "ASPEN",
    "CYPRESS", "PALM", "SIERRA", "CASCADE", "SUMMIT", "CREST", "PEAK",
}

US_STATE_NAMES = {
    "ALABAMA", "ALASKA", "ARIZONA", "ARKANSAS", "CALIFORNIA", "COLORADO",
    "CONNECTICUT", "DELAWARE", "FLORIDA", "GEORGIA", "HAWAII", "IDAHO",
    "ILLINOIS", "INDIANA", "IOWA", "KANSAS", "KENTUCKY", "LOUISIANA",
    "MAINE", "MARYLAND", "MASSACHUSETTS", "MICHIGAN", "MINNESOTA",
    "MISSISSIPPI", "MISSOURI", "MONTANA", "NEBRASKA", "NEVADA",
    "NEW", "HAMPSHIRE", "JERSEY", "MEXICO", "YORK", "NORTH", "CAROLINA",
    "DAKOTA", "OHIO", "OKLAHOMA", "OREGON", "PENNSYLVANIA", "RHODE",
    "ISLAND", "SOUTH", "TENNESSEE", "TEXAS", "UTAH", "VERMONT",
    "VIRGINIA", "WASHINGTON", "WEST", "WISCONSIN", "WYOMING",
    "COLUMBIA", "PUERTO", "RICO",
}

STREET_TYPE_MAP = {
    "ALLEY": "ALY", "AVENUE": "AVE", "AVE": "AVE", "AV": "AVE",
    "BOULEVARD": "BLVD", "BLVD": "BLVD", "BYPASS": "BYP",
    "CAUSEWAY": "CSWY", "CENTER": "CTR", "CIRCLE": "CIR", "CIR": "CIR",
    "COURT": "CT", "CT": "CT", "COVE": "CV", "CREEK": "CRK",
    "CROSSING": "XING", "DRIVE": "DR", "DR": "DR", "EXPRESSWAY": "EXPY",
    "FREEWAY": "FWY", "HIGHWAY": "HWY", "HWY": "HWY",
    "INTERSTATE": "I", "JUNCTION": "JCT", "LANE": "LN", "LN": "LN",
    "LOOP": "LOOP", "PARKWAY": "PKWY", "PKWY": "PKWY", "PASS": "PASS",
    "PATH": "PATH", "PIKE": "PIKE", "PLACE": "PL", "PL": "PL",
    "PLAZA": "PLZ", "POINT": "PT", "ROAD": "RD", "RD": "RD",
    "ROUTE": "RTE", "RTE": "RTE", "RT": "RTE", "ROW": "ROW",
    "RUN": "RUN", "SQUARE": "SQ", "STREET": "ST", "ST": "ST",
    "STR": "ST", "TERRACE": "TER", "TER": "TER", "TRACE": "TRCE",
    "TRAIL": "TRL", "TRL": "TRL", "TURNPIKE": "TPKE", "WAY": "WAY",
}

DIRECTIONAL_MAP = {
    "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W",
    "NORTHEAST": "NE", "NORTHWEST": "NW", "SOUTHEAST": "SE", "SOUTHWEST": "SW",
    "N": "N", "S": "S", "E": "E", "W": "W",
    "NE": "NE", "NW": "NW", "SE": "SE", "SW": "SW",
}

SUITE_RE = re.compile(
    r"\b(?:STE|SUITE|UNIT|APT|APARTMENT|BLDG|BUILDING|FL|FLOOR|RM|ROOM|LOT|SPC|SPACE|DEPT|BOX)\b.*$",
    re.IGNORECASE,
)

SUITE_EXTRACT_RE = re.compile(
    r"(?:\b(?:STE|SUITE|UNIT|APT|APARTMENT|RM|ROOM|FL|FLOOR|BLDG|BUILDING)\.?|#)\s*([A-Z0-9][A-Z0-9-]{0,7})\b",
    re.IGNORECASE,
)


def extract_suite(addr_1: str | None, addr_2: str | None = None) -> str:
    """Extract a normalized suite/unit identifier (e.g. '110', '306', 'B') if present."""
    parts = []
    if addr_1:
        # Check street portion (and second comma chunk if it's a suite like '5500 S Marginal Rd, Ste 110, Cleveland, OH')
        chunks = [c.strip() for c in str(addr_1).split(",")]
        parts.append(chunks[0])
        if len(chunks) >= 2 and SUITE_EXTRACT_RE.search(chunks[1]):
            parts.append(chunks[1])
    if addr_2:
        parts.append(str(addr_2).strip())
    combined = " ".join(p for p in parts if p).upper()
    if not combined:
        return ""
    if re.search(r"\bP\.?\s*O\.?\s*BOX\b|\bPO\s+BOX\b", combined):
        return ""
    m = SUITE_EXTRACT_RE.search(combined)
    if not m:
        return ""
    tok = m.group(1).strip("-").upper()
    # Ignore pure state/zip noise
    if len(tok) == 5 and tok.isdigit():
        return ""
    return tok

# Standard 2-digit ZIP prefix ranges per US state/territory (for sharding if any state hits 1,200 cap)
STATE_ZIP2_RANGES: dict[str, list[str]] = {
    "CA": [f"{z:02d}" for z in range(90, 97)],
    "TX": [f"{z:02d}" for z in range(75, 80)] + ["73", "88"],
    "NY": [f"{z:02d}" for z in range(10, 15)] + ["00", "06"],
    "FL": [f"{z:02d}" for z in range(32, 35)],
    "NC": [f"{z:02d}" for z in range(27, 29)],
    "PA": [f"{z:02d}" for z in range(15, 20)],
    "OH": [f"{z:02d}" for z in range(43, 46)],
    "IL": [f"{z:02d}" for z in range(60, 63)],
    "MI": [f"{z:02d}" for z in range(48, 50)],
    "GA": [f"{z:02d}" for z in range(30, 32)] + ["39"],
    "VA": [f"{z:02d}" for z in range(20, 25)],
    "MA": [f"{z:02d}" for z in range(1, 3)] + ["05"],
    "NJ": [f"{z:02d}" for z in range(7, 9)],
    "AZ": ["85", "86"],
    "UT": ["84"],
    "WA": ["98", "99"],
    "CO": ["80", "81"],
    "MO": ["63", "64", "65"],
    "MN": ["55", "56"],
    "IN": ["46", "47"],
    "TN": ["37", "38"],
    "WI": ["53", "54"],
    "MD": ["20", "21"],
    "OR": ["97"],
}


def strip_parens(text: str) -> str:
    return re.sub(r"\s*\([^)]*\)\s*", " ", text or "").strip()


def norm_name(text: str) -> str:
    """Normalize an organization or facility name for exact/fuzzy comparison."""
    s = strip_parens(text)
    s = s.upper()
    s = s.replace("&", " AND ")
    s = s.replace("'", "").replace("\u2019", "").replace("`", "")
    s = re.sub(r"[^A-Z0-9]+", " ", s)
    return " ".join(s.split())


def norm_name_no_legal(text: str) -> str:
    """Normalized name with leading THE and trailing legal suffixes removed."""
    tokens = norm_name(text).split()
    while tokens and tokens[0] in {"THE", "A", "AN"}:
        tokens.pop(0)
    while tokens and tokens[-1] in LEGAL_SUFFIXES:
        tokens.pop()
    return " ".join(tokens)


def core_distinctive_tokens(text: str, city: str = "", state_name_tokens: set[str] | None = None) -> list[str]:
    """Return distinctive tokens excluding legal suffixes and generic facility words."""
    tokens = norm_name_no_legal(text).split()
    city_toks = set(norm_name(city).split()) if city else set()
    out = []
    for tok in tokens:
        if len(tok) <= 1:
            continue
        if tok in LEGAL_SUFFIXES or tok in GENERIC_FACILITY_WORDS:
            continue
        if state_name_tokens and tok in state_name_tokens:
            continue
        if city_toks and tok in city_toks:
            continue
        out.append(tok)
    return out


def core_name_no_generic(text: str) -> str:
    """Strip legal suffixes and generic facility terms from a name."""
    tokens = norm_name_no_legal(text).split()
    kept = [t for t in tokens if t not in GENERIC_FACILITY_WORDS and t not in LEGAL_SUFFIXES]
    return " ".join(kept)


def is_generic_name(norm_nl: str) -> bool:
    """Return True if a normalized name (without legal suffixes) is too generic for state-wide matching."""
    if not norm_nl or len(norm_nl) < 4:
        return True
    core = core_name_no_generic(norm_nl)
    if core in GENERIC_PHRASES or norm_nl in GENERIC_PHRASES:
        return True
    toks = norm_nl.split()
    non_generic = [t for t in toks if t not in GENERIC_FACILITY_WORDS and t not in US_STATE_NAMES]
    if not non_generic:
        return True
    if len(toks) == 1 and (toks[0] in AMBIGUOUS_SINGLE_WORDS or len(toks[0]) < 5):
        return True
    if len(non_generic) == 1 and (
        non_generic[0] in AMBIGUOUS_SINGLE_WORDS or non_generic[0] in WEAK_GEO_WORDS
    ):
        return True
    if all(t in WEAK_GEO_WORDS or t in AMBIGUOUS_SINGLE_WORDS or t in US_STATE_NAMES for t in non_generic):
        return True
    return False


def norm_city(city: str | None) -> str:
    if not city:
        return ""
    s = re.sub(r"[^A-Z0-9]+", " ", city.upper())
    s = re.sub(r"\bSAINT\b", "ST", s)
    s = re.sub(r"\bMOUNT\b", "MT", s)
    s = re.sub(r"\bFORT\b", "FT", s)
    return " ".join(s.split())


def extract_zip5(text: str | None) -> str:
    if not text:
        return ""
    s = str(text).strip()
    # 1. Pure postal code field (5 or 9 digits, optional hyphen)
    m_pure = re.match(r"^(\d{5})(?:-?\d{4})?$", s)
    if m_pure:
        return m_pure.group(1)
    # 2. ZIP immediately following a 2-letter US state abbreviation
    m_st = re.search(r"(?:,|\s)[A-Z]{2}\s+(\d{5})(?:-\d{4})?\b", s.upper())
    if m_st:
        return m_st.group(1)
    # 3. Last 5-digit token in string (avoids grabbing 5-digit street numbers like '18646 W Oxnard St')
    all_z = re.findall(r"\b(\d{5})(?:-\d{4})?\b", s)
    if all_z:
        # If there's only one 5-digit number and it's at the very start of an address, don't mistake street num for ZIP
        if len(all_z) == 1 and s.startswith(all_z[0]) and "," in s:
            return ""
        return all_z[-1]
    return ""


def parse_street(addr_line: str | None) -> tuple[str, str, bool]:
    """
    Parse a street line into (street_num, street_core_no_dir, is_po_box).
    Example: '20061 S Rittenhouse Rd Ste 105' -> ('20061', 'RITTENHOUSE', False)
    """
    if not addr_line:
        return ("", "", False)
    raw = str(addr_line).split(",")[0].strip().upper()
    if re.search(r"\bP\.?\s*O\.?\s*BOX\b|\bPO\s+BOX\b", raw):
        m = re.search(r"BOX\s+(\w+)", raw)
        return (m.group(1) if m else "", "POBOX", True)

    raw = re.sub(r"#\s*\w+.*$", "", raw)
    raw = SUITE_RE.sub("", raw)
    # Normalize fused route/highway identifiers like FM487 -> FM 487, HWY99 -> HWY 99
    raw = re.sub(r"\b(FM|RM|HWY|SR|CR|US|SH|RT|RTE|RR)(\d+)\b", r"\1 \2", raw)
    raw = re.sub(r"[^A-Z0-9]+", " ", raw).strip()
    toks = raw.split()
    if not toks:
        return ("", "", False)

    # Require leading street number (digits, optionally with trailing letter like 123A)
    if not re.match(r"^\d+[A-Z]?$", toks[0]):
        return ("", "", False)
    num = re.sub(r"[A-Z]$", "", toks[0])
    rest = toks[1:]
    if not rest:
        return (num, "", False)

    # Normalize directionals and street types
    norm_rest = []
    for t in rest:
        if t in DIRECTIONAL_MAP:
            norm_rest.append(DIRECTIONAL_MAP[t])
        elif t in STREET_TYPE_MAP:
            norm_rest.append(STREET_TYPE_MAP[t])
        else:
            norm_rest.append(t)

    # Strip leading directional (e.g. S Rittenhouse -> Rittenhouse)
    if len(norm_rest) > 1 and norm_rest[0] in {"N", "S", "E", "W", "NE", "NW", "SE", "SW"}:
        norm_rest = norm_rest[1:]
    # Strip trailing directional
    if len(norm_rest) > 1 and norm_rest[-1] in {"N", "S", "E", "W", "NE", "NW", "SE", "SW"}:
        norm_rest = norm_rest[:-1]
    # Strip trailing street type (RD, ST, AVE, etc.)
    if len(norm_rest) > 1 and norm_rest[-1] in set(STREET_TYPE_MAP.values()):
        norm_rest = norm_rest[:-1]

    # Normalize ordinal suffixes on numbered streets: 4TH -> 4, 1ST -> 1, 2ND -> 2, 3RD -> 3
    clean_core = []
    for t in norm_rest:
        m = re.match(r"^(\d+)(?:ST|ND|RD|TH)$", t)
        clean_core.append(m.group(1) if m else t)

    core = " ".join(clean_core).strip()
    return (num, core, False)


def classify_npi_taxonomy(taxonomies: list[dict[str, Any]]) -> tuple[bool, bool, bool, bool, bool]:
    """
    Returns (is_youth_rtc, is_strict_beh, is_behavioral_related, is_clearly_unrelated, is_outpatient_only).
    """
    if not taxonomies:
        return (False, False, False, False, False)
    codes = [(t.get("code") or "").strip().upper() for t in taxonomies if t.get("code")]
    if not codes:
        return (False, False, False, False, False)

    is_rtc = any(c in YOUTH_RTC_TAXONOMY_CODES or c.startswith("32") for c in codes)
    is_strict_beh = is_rtc or any(
        c in STRICT_BEHAVIORAL_CODES or c.startswith(BEHAVIORAL_PREFIXES)
        for c in codes
    )
    is_beh = is_strict_beh or any(
        c in BEHAVIORAL_RELATED_CODES or c.startswith(OUTPATIENT_THERAPY_PREFIXES)
        for c in codes
    )
    is_outpatient_only = (not is_rtc) and all(c in OUTPATIENT_COUNTY_CLINIC_CODES for c in codes)
    if is_beh:
        return (is_rtc, is_strict_beh, True, False, is_outpatient_only)

    all_unrelated = all(c.startswith(UNRELATED_PREFIXES) for c in codes)
    return (False, False, False, all_unrelated, False)


def parse_nppes_record(raw: dict[str, Any]) -> dict[str, Any]:
    """Extract EVERY relevant NPPES field into a clean normalized schema."""
    basic = raw.get("basic") or {}
    npi = str(raw.get("number") or "").strip()

    other_names = []
    for o in raw.get("other_names") or []:
        oname = (o.get("organization_name") or "").strip()
        if oname:
            other_names.append(
                {
                    "organization_name": oname,
                    "type": o.get("type") or "",
                    "code": o.get("code") or "",
                }
            )

    taxonomies = []
    primary_code = ""
    primary_desc = ""
    for t in raw.get("taxonomies") or []:
        entry = {
            "code": (t.get("code") or "").strip(),
            "desc": (t.get("desc") or "").strip(),
            "primary": bool(t.get("primary")),
            "license": (t.get("license") or "").strip() if t.get("license") else "",
            "state": (t.get("state") or "").strip() if t.get("state") else "",
            "taxonomy_group": (t.get("taxonomy_group") or "").strip(),
        }
        taxonomies.append(entry)
        if entry["primary"] and not primary_code:
            primary_code = entry["code"]
            primary_desc = entry["desc"]
    if not primary_code and taxonomies:
        primary_code = taxonomies[0]["code"]
        primary_desc = taxonomies[0]["desc"]

    def _clean_addr(a: dict[str, Any]) -> dict[str, Any]:
        return {
            "address_1": (a.get("address_1") or "").strip(),
            "address_2": (a.get("address_2") or "").strip(),
            "city": (a.get("city") or "").strip(),
            "state": (a.get("state") or "").strip(),
            "postal_code": (a.get("postal_code") or "").strip(),
            "country_code": (a.get("country_code") or "").strip(),
            "telephone_number": (a.get("telephone_number") or "").strip(),
            "fax_number": (a.get("fax_number") or "").strip(),
        }

    practice_addr = None
    mailing_addr = None
    for a in raw.get("addresses") or []:
        purpose = (a.get("address_purpose") or "").upper()
        if purpose == "LOCATION" and practice_addr is None:
            practice_addr = _clean_addr(a)
        elif purpose == "MAILING" and mailing_addr is None:
            mailing_addr = _clean_addr(a)

    practice_locations = [_clean_addr(pl) for pl in (raw.get("practiceLocations") or [])]

    auth_official = {
        "first_name": (basic.get("authorized_official_first_name") or "").strip(),
        "middle_name": (basic.get("authorized_official_middle_name") or "").strip(),
        "last_name": (basic.get("authorized_official_last_name") or "").strip(),
        "name_prefix": (basic.get("authorized_official_name_prefix") or "").strip(),
        "title": (basic.get("authorized_official_title_or_position") or "").strip(),
        "credential": (basic.get("authorized_official_credential") or "").strip(),
        "phone": (basic.get("authorized_official_telephone_number") or "").strip(),
    }

    identifiers = []
    for ident in raw.get("identifiers") or []:
        identifiers.append(
            {
                "code": (ident.get("code") or "").strip(),
                "desc": (ident.get("desc") or "").strip(),
                "issuer": (ident.get("issuer") or "").strip(),
                "identifier": (ident.get("identifier") or "").strip(),
                "state": (ident.get("state") or "").strip(),
            }
        )

    phone = ""
    if practice_addr and practice_addr.get("telephone_number"):
        phone = practice_addr["telephone_number"]
    elif mailing_addr and mailing_addr.get("telephone_number"):
        phone = mailing_addr["telephone_number"]
    elif auth_official.get("phone"):
        phone = auth_official["phone"]

    is_rtc, _, _, _, _ = classify_npi_taxonomy(taxonomies)

    return {
        "npi": npi,
        "legal_name": (basic.get("organization_name") or "").strip(),
        "other_names": other_names,
        "status": (basic.get("status") or "").strip(),
        "enumeration_date": (basic.get("enumeration_date") or "").strip(),
        "last_updated": (basic.get("last_updated") or "").strip(),
        "certification_date": (basic.get("certification_date") or "").strip(),
        "organizational_subpart": (basic.get("organizational_subpart") or "").strip(),
        "parent_organization_lbn": (basic.get("parent_organization_lbn") or "").strip(),
        "parent_organization_tin": (basic.get("parent_organization_tin") or "").strip(),
        "taxonomies": taxonomies,
        "primary_taxonomy_code": primary_code,
        "primary_taxonomy_desc": primary_desc,
        "practice_address": practice_addr,
        "mailing_address": mailing_addr,
        "practice_locations": practice_locations,
        "phone": phone,
        "authorized_official": auth_official,
        "identifiers": identifiers,
        "is_youth_rtc_taxonomy": is_rtc,
    }


class NPPESCache:
    """Resumable JSONL store for deduplicated NPI records and completed API queries."""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.queries_path = cache_dir / "completed_queries.jsonl"
        self.npis_path = cache_dir / "npi_store.jsonl"
        self.completed: dict[str, dict[str, Any]] = {}
        self.npis: dict[str, dict[str, Any]] = {}
        self.source_tags: dict[str, set[str]] = defaultdict(set)
        self._load()

    def _load(self) -> None:
        if self.queries_path.exists():
            with self.queries_path.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                        self.completed[rec["key"]] = rec
                    except json.JSONDecodeError:
                        continue
        if self.npis_path.exists():
            with self.npis_path.open("r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                        npi = rec["npi"]
                        tags = rec.pop("_tags", [])
                        self.npis[npi] = rec
                        self.source_tags[npi].update(tags)
                    except (json.JSONDecodeError, KeyError):
                        continue

    def is_done(self, key: str) -> bool:
        return key in self.completed

    def record_query(
        self,
        key: str,
        params: dict[str, str],
        raw_results: list[dict[str, Any]],
        tag: str,
    ) -> int:
        new_npis = []
        for raw in raw_results:
            parsed = parse_nppes_record(raw)
            npi = parsed["npi"]
            if not npi:
                continue
            self.source_tags[npi].add(tag)
            if npi not in self.npis:
                self.npis[npi] = parsed
                rec_to_write = dict(parsed)
                rec_to_write["_tags"] = sorted(self.source_tags[npi])
                new_npis.append(rec_to_write)

        if new_npis:
            with self.npis_path.open("a", encoding="utf-8") as f:
                for rec in new_npis:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")

        meta = {
            "key": key,
            "params": params,
            "count": len(raw_results),
            "new_npis": len(new_npis),
            "tag": tag,
        }
        self.completed[key] = meta
        with self.queries_path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(meta, ensure_ascii=False) + "\n")
        return len(new_npis)


class NPPESHarvester:
    """Async CMS NPPES REST API v2.1 client with concurrency control and backoff."""

    def __init__(self, cache: NPPESCache, concurrency: int = 8) -> None:
        self.cache = cache
        self.sem = asyncio.Semaphore(concurrency)
        self.api_calls = 0
        self.cache_hits = 0
        self.errors = 0

    async def fetch_page(
        self,
        client: httpx.AsyncClient,
        params: dict[str, str],
        tag: str,
    ) -> tuple[int, bool]:
        """Fetch one page of NPPES results (cached). Returns (result_count, from_cache)."""
        req_params = {"version": "2.1", "enumeration_type": "NPI-2", **params}
        key = "|".join(f"{k}={v}" for k, v in sorted(req_params.items()))
        if self.cache.is_done(key):
            self.cache_hits += 1
            return (int(self.cache.completed[key]["count"]), True)

        async with self.sem:
            backoff = 1.0
            for attempt in range(6):
                try:
                    resp = await client.get(NPPES_API_URL, params=req_params, timeout=30.0)
                    if resp.status_code == 429 or resp.status_code >= 500:
                        await asyncio.sleep(backoff)
                        backoff = min(backoff * 2.0, 30.0)
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    self.api_calls += 1
                    if "Errors" in data and data["Errors"]:
                        # Valid API error (e.g. invalid wildcard), cache as 0 results
                        self.cache.record_query(key, req_params, [], tag)
                        return (0, False)
                    results = data.get("results") or []
                    self.cache.record_query(key, req_params, results, tag)
                    return (len(results), False)
                except (httpx.HTTPError, json.JSONDecodeError, ValueError):
                    if attempt == 5:
                        self.errors += 1
                        return (0, False)
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2.0, 30.0)
        return (0, False)

    async def fetch_all_pages(
        self,
        client: httpx.AsyncClient,
        base_params: dict[str, str],
        tag: str,
        max_skip: int = 1000,
    ) -> tuple[int, bool]:
        """Paginate up to skip=max_skip (NPPES max 1,200 rows). Returns (total, hit_cap)."""
        total = 0
        hit_cap = False
        for skip in range(0, max_skip + 1, 200):
            params = dict(base_params, limit="200")
            if skip > 0:
                params["skip"] = str(skip)
            count, _ = await self.fetch_page(client, params, tag)
            total += count
            if count < 200:
                break
            if skip == max_skip and count == 200:
                hit_cap = True
        return (total, hit_cap)

    async def run_taxonomy_sweep(
        self, client: httpx.AsyncClient, states: list[str]
    ) -> None:
        print(
            f"[Phase 1] Sweeping {len(CORE_TAXONOMY_SWEEP)} core youth-RTC taxonomies "
            f"across {len(states)} states...",
            flush=True,
        )
        t0 = time.time()
        capped_buckets: list[tuple[str, str, str]] = []

        async def _sweep_one(code: str, desc: str, st: str) -> None:
            tag = f"taxonomy_sweep:{code}"
            _, hit_cap = await self.fetch_all_pages(
                client,
                {"taxonomy_description": desc, "state": st},
                tag=tag,
            )
            if hit_cap:
                capped_buckets.append((code, desc, st))

        tasks = [
            _sweep_one(code, desc, st)
            for code, desc in CORE_TAXONOMY_SWEEP
            for st in states
        ]
        await asyncio.gather(*tasks)

        # If any (taxonomy, state) hit the 1,200-row API cap, shard by 2-digit postal code
        if capped_buckets:
            print(
                f"[Phase 1b] Sharding {len(capped_buckets)} capped state-taxonomy buckets by ZIP prefix...",
                flush=True,
            )
            shard_tasks = []
            for code, desc, st in capped_buckets:
                prefixes = STATE_ZIP2_RANGES.get(st) or [f"{z:02d}" for z in range(100)]
                tag = f"taxonomy_sweep:{code}:zipshard"
                for zp in prefixes:
                    shard_tasks.append(
                        self.fetch_all_pages(
                            client,
                            {
                                "taxonomy_description": desc,
                                "state": st,
                                "postal_code": f"{zp}*",
                            },
                            tag=tag,
                        )
                    )
            await asyncio.gather(*shard_tasks)

        print(
            f"[Phase 1] Done in {time.time() - t0:.1f}s | unique NPIs={len(self.cache.npis)} "
            f"| api_calls={self.api_calls} | cache_hits={self.cache_hits}",
            flush=True,
        )


def make_org_query_strings(raw_name: str) -> list[str]:
    """
    Generate 1-2 clean NPPES organization_name query strings (prefix with '*').
    Preserves apostrophes (NPPES requires exact apostrophe matching) and strips periods.
    """
    s = strip_parens(raw_name)
    # Remove trailing/leading punctuation and periods (NPPES 'ST JOSEPH*' works, 'ST. JOSEPH*' fails)
    s = s.replace(".", " ").replace(",", " ").replace('"', "").replace("/", " ")
    s = re.sub(r"\s*[-–—]\s*", " ", s)
    s = " ".join(s.split()).upper()
    if not s or len(s) < 2:
        return []

    # Strip leading THE / A
    if s.startswith("THE "):
        s = s[4:].strip()
    elif s.startswith("A ") and len(s) > 4:
        s = s[2:].strip()

    # Strip trailing legal suffixes
    toks = s.split()
    while toks and toks[-1].replace("'", "") in LEGAL_SUFFIXES:
        toks.pop()
    if not toks:
        return []

    full_clean = " ".join(toks)
    queries: list[str] = []

    # Build a shorter distinctive prefix (first 2-3 words) that captures legal/suffix variations
    # e.g. "PROVO CANYON SCHOOL" -> "PROVO CANYON*"
    # Avoid overly short or generic 1-word prefixes like "NEW*" or "YOUTH*"
    prefix_toks = list(toks)
    while (
        len(prefix_toks) > 2
        and prefix_toks[-1].replace("'", "") in GENERIC_FACILITY_WORDS
    ):
        prefix_toks.pop()
    if len(prefix_toks) > 3:
        prefix_toks = prefix_toks[:3]
    short_prefix = " ".join(prefix_toks)

    # If the 2-word prefix is still generic (like "YOUTH SERVICES" or "NEW BEGINNINGS"), use full_clean
    if len(prefix_toks) == 1 and (
        prefix_toks[0].replace("'", "") in GENERIC_FACILITY_WORDS
        or prefix_toks[0].replace("'", "") in AMBIGUOUS_SINGLE_WORDS
        or len(prefix_toks[0]) < 4
    ):
        short_prefix = full_clean

    # Enforce NPPES rule: wildcards require >= 2 leading characters (and avoid punctuation right before *)
    def _to_wildcard(q: str) -> str:
        q = q.strip()
        if len(q) < 2:
            return ""
        # Cap query length to 60 chars to avoid API errors
        if len(q) > 60:
            q = q[:60].rsplit(" ", 1)[0].strip()
        if len(q) < 2:
            return ""
        return f"{q}*"

    w_short = _to_wildcard(short_prefix)
    if w_short:
        queries.append(w_short)

    # If '&' is present, also generate an 'AND' variant or pre-'&' prefix
    if "&" in full_clean:
        before_amp = full_clean.split("&", 1)[0].strip()
        if len(before_amp.split()) >= 2 or len(before_amp) >= 6:
            w_amp = _to_wildcard(before_amp)
            if w_amp and w_amp not in queries:
                queries.append(w_amp)
        else:
            w_and = _to_wildcard(full_clean.replace("&", "AND"))
            if w_and and w_and not in queries:
                queries.append(w_and)

    return queries


# ---------------------------------------------------------------------------
# Indexing & High-Precision Facility <-> NPPES Matcher
# ---------------------------------------------------------------------------

TIER_RANK = {
    "exact_address_state": 5,
    "exact_name_city": 4,
    "exact_name_state": 3,
    "fuzzy_high": 2,
    "operator_state": 1,
}


class NPIIndex:
    """In-memory normalized index of harvested NPIs for fast, strict matching."""

    def __init__(self, npis: dict[str, dict[str, Any]]) -> None:
        self.npis = npis
        self.meta: dict[str, dict[str, Any]] = {}
        self.by_addr_state: dict[tuple[str, str, str], list[str]] = defaultdict(list)
        self.by_exact_name_state: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.by_core_name_state: dict[tuple[str, str], list[str]] = defaultdict(list)
        self.by_token_state: dict[tuple[str, str], list[str]] = defaultdict(list)
        self._build()

    def _build(self) -> None:
        # Track distinct legal entity cores and suite presence per street to identify multi-tenant buildings
        self.street_legal_cores: dict[tuple[str, str, str], set[str]] = defaultdict(set)
        self.street_has_suite: dict[tuple[str, str, str], bool] = defaultdict(bool)

        for npi, rec in self.npis.items():
            is_rtc, is_strict_beh, is_beh, is_unrel, is_outpatient_only = classify_npi_taxonomy(
                rec.get("taxonomies") or []
            )
            legal = rec.get("legal_name") or ""
            other_list = [o.get("organization_name") or "" for o in (rec.get("other_names") or [])]

            all_names_nl: list[tuple[str, str]] = []  # (norm_no_legal, source: 'legal'|'dba')
            l_nl = norm_name_no_legal(legal)
            if l_nl:
                all_names_nl.append((l_nl, "legal"))
            for on in other_list:
                o_nl = norm_name_no_legal(on)
                if o_nl and o_nl != l_nl:
                    all_names_nl.append((o_nl, "dba"))

            # Collect ONLY practice addresses (primary LOCATION + secondary practice_locations).
            # Never index mailing_address for state/city/ZIP matching to avoid cross-state leakage.
            loc_addrs: list[tuple[dict[str, Any], bool]] = []  # (addr_dict, is_secondary)
            if rec.get("practice_address"):
                loc_addrs.append((rec["practice_address"], False))
            for pl in rec.get("practice_locations") or []:
                loc_addrs.append((pl, True))

            states: set[str] = set()
            loc_states: set[str] = set()
            cities_by_state: dict[str, set[str]] = defaultdict(set)
            zips_by_state: dict[str, set[str]] = defaultdict(set)
            parsed_loc_streets: list[tuple[str, str, str, str, str, bool, str, bool]] = []
            # (state, street_num, street_core, city_norm, zip5, is_po_box, suite, is_secondary)

            legal_core_id = core_name_no_generic(l_nl) or l_nl

            for a, is_sec in loc_addrs:
                st = (a.get("state") or "").strip().upper()
                c = norm_city(a.get("city"))
                z = extract_zip5(a.get("postal_code"))
                if st:
                    states.add(st)
                    loc_states.add(st)
                    if c:
                        cities_by_state[st].add(c)
                    if z:
                        zips_by_state[st].add(z)
                snum, score, is_po = parse_street(a.get("address_1"))
                suite = extract_suite(a.get("address_1"), a.get("address_2"))
                if st and snum and score:
                    parsed_loc_streets.append((st, snum, score, c, z, is_po, suite, is_sec))
                    if not is_po and len(score) >= 3:
                        key = (st, snum, score)
                        self.by_addr_state[key].append(npi)
                        if legal_core_id:
                            self.street_legal_cores[key].add(legal_core_id)
                        if suite:
                            self.street_has_suite[key] = True

            core_names: list[tuple[str, str]] = []
            name_token_sets: list[tuple[set[str], str, str]] = []
            for nl, src in all_names_nl:
                cn = core_name_no_generic(nl)
                if cn:
                    core_names.append((cn, src))
                toks = set(nl.split())
                name_token_sets.append((toks, nl, src))
                for st in states:
                    self.by_exact_name_state[(st, nl)].append(npi)
                    if cn and len(cn) >= 4:
                        self.by_core_name_state[(st, cn)].append(npi)
                    if is_beh:
                        for t in core_distinctive_tokens(nl):
                            if len(t) >= 4 and t not in AMBIGUOUS_SINGLE_WORDS:
                                self.by_token_state[(st, t)].append(npi)

            self.meta[npi] = {
                "is_rtc": is_rtc,
                "is_strict_beh": is_strict_beh,
                "is_beh": is_beh,
                "is_unrel": is_unrel,
                "is_outpatient_only": is_outpatient_only,
                "names_nl": all_names_nl,
                "core_names": core_names,
                "name_token_sets": name_token_sets,
                "states": states,
                "loc_states": loc_states,
                "cities_by_state": cities_by_state,
                "zips_by_state": zips_by_state,
                "parsed_loc_streets": parsed_loc_streets,
            }


def _name_overlap_ratio(fac_names: list[str], npi_names: list[tuple[str, str]]) -> float:
    best = 0.0
    for fn in fac_names:
        ftoks = set(core_distinctive_tokens(fn))
        if not ftoks:
            ftoks = set(fn.split())
        for nn, _ in npi_names:
            ntoks = set(core_distinctive_tokens(nn))
            if not ntoks:
                ntoks = set(nn.split())
            if not ftoks or not ntoks:
                continue
            inter = len(ftoks & ntoks)
            if inter:
                ratio = inter / min(len(ftoks), len(ntoks))
                if ratio > best:
                    best = ratio
    return best


def match_facility(
    fac: dict[str, Any], index: NPIIndex
) -> list[dict[str, Any]]:
    """
    Find all strictly-validated NPI matches for a single facility.
    Returns a list of match dicts sorted by (tier_rank, score) descending.
    """
    st = (fac.get("st") or "").strip().upper()
    if not st:
        return []
    fcity = norm_city(fac.get("c"))
    faddr = fac.get("a") or ""
    fzip = extract_zip5(faddr)
    f_snum, f_score, f_ispo = parse_street(faddr)
    f_suite = extract_suite(faddr)

    fname_raw = fac.get("n") or ""
    fname_nl = norm_name_no_legal(fname_raw)
    akas_raw = fac.get("aka") or []
    ops_raw = fac.get("op") or []

    # (norm_no_legal, field_tag, original_raw)
    fac_name_variants: list[tuple[str, str, str]] = []
    if fname_nl:
        fac_name_variants.append((fname_nl, "n", fname_raw))
    for aka in akas_raw:
        anl = norm_name_no_legal(aka)
        if anl and anl != fname_nl:
            fac_name_variants.append((anl, "aka", aka))

    op_variants: list[tuple[str, str]] = []
    for op in ops_raw:
        onl = norm_name_no_legal(op)
        if onl and len(onl) >= 4:
            op_variants.append((onl, op))

    all_fac_name_strings = [v[0] for v in fac_name_variants] + [v[0] for v in op_variants]

    # Map npi -> best match tuple (tier_rank, score, tier, basis, matched_field)
    candidates: dict[str, tuple[int, float, str, str, str]] = {}

    def _consider(npi: str, tier: str, score: float, basis: str, matched_field: str) -> None:
        rank = TIER_RANK[tier]
        prev = candidates.get(npi)
        if prev is None or (rank, score) > (prev[0], prev[1]):
            candidates[npi] = (rank, round(score, 4), tier, basis, matched_field)

    # 1. Exact Street Address + State (+ City or ZIP5) with suite and multi-tenant guards
    if f_snum and f_score and not f_ispo and len(f_score) >= 3:
        street_key = (st, f_snum, f_score)
        is_multitenant_bldg = (
            bool(f_suite)
            or index.street_has_suite.get(street_key, False)
            or len(index.street_legal_cores.get(street_key, set())) >= 2
        )
        for npi in set(index.by_addr_state.get(street_key, [])):
            m = index.meta[npi]
            overlap = _name_overlap_ratio(all_fac_name_strings, m["names_nl"])
            # Confirm city or zip5 match and check suite compatibility on the matching street entry
            matched_entry = None
            for (ast, asnum, ascore, acity, azip, aispo, asuite, ais_sec) in m["parsed_loc_streets"]:
                if aispo or ast != st or asnum != f_snum or ascore != f_score:
                    continue
                if not ((fzip and azip and fzip == azip) or (fcity and acity and fcity == acity)):
                    continue
                # Reject explicit suite mismatch unless strong name/operator overlap
                if f_suite and asuite and f_suite != asuite and overlap < 0.5:
                    continue
                # Prefer primary location or exact suite match
                if matched_entry is None or (f_suite and asuite == f_suite) or (matched_entry[7] and not ais_sec):
                    matched_entry = (ast, asnum, ascore, acity, azip, aispo, asuite, ais_sec)

            if matched_entry is None:
                continue

            _, _, _, _, _, _, n_suite, is_sec_loc = matched_entry
            suites_exact_match = bool(f_suite and n_suite and f_suite == n_suite)

            # Reject multi-tenant commercial/office collisions with zero name overlap
            if overlap < 0.35 and not suites_exact_match:
                # Secondary practice_locations with zero name overlap in a multi-tenant building -> reject
                if is_sec_loc and is_multitenant_bldg:
                    continue
                # Non-RTC entity in a multi-tenant building (or with a suite/unit) with zero name overlap -> reject
                if not m["is_rtc"] and (is_multitenant_bldg or bool(n_suite) or bool(f_suite) or is_sec_loc):
                    continue

            if m["is_rtc"]:
                sc = 1.0 if overlap >= 0.4 else 0.97
                _consider(
                    npi,
                    "exact_address_state",
                    sc,
                    f"exact street {f_snum} {f_score} ({st}, {fzip or fcity}) + youth RTC taxonomy",
                    "address",
                )
            elif m["is_beh"]:
                sc = 0.99 if overlap >= 0.4 else 0.95
                _consider(
                    npi,
                    "exact_address_state",
                    sc,
                    f"exact street {f_snum} {f_score} ({st}, {fzip or fcity}) + behavioral taxonomy",
                    "address",
                )
            elif not m["is_unrel"] and overlap >= 0.4:
                _consider(
                    npi,
                    "exact_address_state",
                    0.96,
                    f"exact street {f_snum} {f_score} ({st}) + name overlap {overlap:.2f}",
                    "address",
                )
            elif overlap >= 0.75:
                _consider(
                    npi,
                    "exact_address_state",
                    0.95,
                    f"exact street {f_snum} {f_score} ({st}) + strong name overlap {overlap:.2f}",
                    "address",
                )

    # 2. Exact Normalized Name + City/ZIP + State  AND  Exact Normalized Name + State
    for fnl, ffield, fraw in fac_name_variants:
        generic = is_generic_name(fnl)
        for npi in set(index.by_exact_name_state.get((st, fnl), [])):
            m = index.meta[npi]
            city_or_zip_ok = (
                (fcity and fcity in m["cities_by_state"].get(st, set()))
                or (fzip and fzip in m["zips_by_state"].get(st, set()))
            )
            # Determine if match was via legal or DBA
            src_label = "legal"
            for nn, src in m["names_nl"]:
                if nn == fnl:
                    src_label = src
                    break

            if city_or_zip_ok:
                # Guard: reject clearly unrelated medical specialties (dentist, pharmacy, etc.)
                if m["is_unrel"] and (generic or len(fnl.split()) <= 2):
                    continue
                if m["is_unrel"] and not m["is_beh"]:
                    continue
                sc = 0.98 if m["is_rtc"] else (0.95 if m["is_beh"] else 0.92)
                _consider(
                    npi,
                    "exact_name_city",
                    sc,
                    f"exact {ffield}->{src_label} '{fnl}' in {fcity or fzip}, {st}",
                    ffield,
                )
            else:
                # State-only exact name match: strict guards against generic/unrelated collisions
                if generic:
                    continue
                if m["is_unrel"]:
                    continue
                distinctive = core_distinctive_tokens(fnl, city=fcity, state_name_tokens=US_STATE_NAMES)
                if not m["is_beh"] and len(distinctive) < 2:
                    continue
                if m["is_beh"] and len(distinctive) < 1:
                    continue
                sc = 0.91 if m["is_rtc"] else (0.88 if m["is_beh"] else 0.85)
                _consider(
                    npi,
                    "exact_name_state",
                    sc,
                    f"exact {ffield}->{src_label} '{fnl}' in {st}",
                    ffield,
                )

    # 3. Fuzzy High (strict behavioral-taxonomy + distinctive core name or city+containment)
    is_detention_fac = any(
        kw in fname_nl
        for kw in ("JUVENILE HALL", "DETENTION", "CORRECTIONAL", "PROBATION CAMP")
    )
    for fnl, ffield, fraw in fac_name_variants:
        fcore = core_name_no_generic(fnl)
        if not fcore or fcore in GENERIC_PHRASES:
            continue
        fdist = core_distinctive_tokens(fnl, city=fcity, state_name_tokens=US_STATE_NAMES)
        if not fdist:
            continue
        strong_fdist = [
            t for t in fdist if t not in WEAK_GEO_WORDS and t not in AMBIGUOUS_SINGLE_WORDS
        ]
        if not strong_fdist:
            continue

        # Gather candidate NPIs from core-name index and distinctive-token index
        cand_npis: set[str] = set()
        if fcore and len(fcore) >= 4:
            cand_npis.update(index.by_core_name_state.get((st, fcore), []))
        for tok in strong_fdist:
            if len(tok) >= 4:
                tok_list = index.by_token_state.get((st, tok), [])
                if len(tok_list) <= 150:
                    cand_npis.update(tok_list)

        for npi in cand_npis:
            if npi in candidates and candidates[npi][0] >= TIER_RANK["fuzzy_high"]:
                continue
            m = index.meta[npi]
            # Fuzzy matches MUST have a strict behavioral/residential/psych/youth taxonomy
            if not m["is_strict_beh"]:
                continue
            # Do not fuzzy-match a county juvenile hall/detention center to non-RTC outpatient clinics
            if is_detention_fac and not m["is_rtc"]:
                continue
            city_or_zip_ok = (
                (fcity and fcity in m["cities_by_state"].get(st, set()))
                or (fzip and fzip in m["zips_by_state"].get(st, set()))
            )

            best_fuzzy_sc = 0.0
            best_fuzzy_reason = ""
            fdist_set = set(fdist)

            for nn, src in m["names_nl"]:
                ncore = core_name_no_generic(nn)
                if not ncore or ncore in GENERIC_PHRASES:
                    continue
                ndist = core_distinctive_tokens(nn, city=fcity, state_name_tokens=US_STATE_NAMES)
                ndist_set = set(ndist)
                if not ndist_set:
                    continue

                shared_dist = fdist_set & ndist_set
                if not shared_dist:
                    continue
                strong_shared = [
                    t
                    for t in shared_dist
                    if t not in WEAK_GEO_WORDS
                    and t not in AMBIGUOUS_SINGLE_WORDS
                    and t not in US_STATE_NAMES
                    and len(t) >= 4
                ]
                if not strong_shared:
                    continue

                # Block single-token county-name collisions (e.g. 'CABARRUS' vs 'CABARRUS COUNTY GROUP HOMES')
                if len(shared_dist) == 1:
                    only_tok = next(iter(shared_dist))
                    if f"{only_tok} COUNTY" in fnl or f"{only_tok} COUNTY" in nn:
                        continue

                # Block generic/metro phrase collisions (e.g. shared=['BAY', 'TAMPA'] -> 'TAMPA BAY')
                shared_in_order = [t for t in fnl.split() if t in shared_dist]
                shared_phrase = " ".join(shared_in_order)
                if shared_phrase in GENERIC_PHRASES:
                    continue

                sim_full = difflib.SequenceMatcher(None, fnl, nn).ratio()

                # Case A: Core non-generic name is identical
                if fcore and ncore and fcore == ncore:
                    if city_or_zip_ok:
                        strong_core = (
                            len(shared_dist) >= 2
                            or (len(strong_shared) == 1 and len(strong_shared[0]) >= 7 and sim_full >= 0.65)
                        )
                        if strong_core and (sim_full >= 0.60 or len(strong_shared) >= 2):
                            sc = 0.89
                            if sc > best_fuzzy_sc:
                                best_fuzzy_sc = sc
                                best_fuzzy_reason = (
                                    f"core match {ffield}->{src} '{fcore}' "
                                    f"(sim={sim_full:.2f}, city_ok=True)"
                                )
                    else:
                        # Diff-city core match: require >= 2 strong tokens AND high full-name similarity (>= 0.80)
                        if len(strong_shared) >= 2 and sim_full >= 0.80:
                            sc = 0.85 if m["is_rtc"] else 0.82
                            if sc > best_fuzzy_sc:
                                best_fuzzy_sc = sc
                                best_fuzzy_reason = (
                                    f"core match {ffield}->{src} '{fcore}' "
                                    f"(sim={sim_full:.2f}, city_ok=False)"
                                )

                # Case B: Same city/ZIP + strong distinctive-token containment/Jaccard
                if city_or_zip_ok:
                    jacc = len(shared_dist) / len(fdist_set | ndist_set)
                    contain = len(shared_dist) / min(len(fdist_set), len(ndist_set))
                    sim_core = difflib.SequenceMatcher(None, fcore or fnl, ncore or nn).ratio()
                    prefix_match = (
                        bool(fcore and ncore)
                        and (fcore.startswith(ncore) or ncore.startswith(fcore))
                    )
                    if (
                        (
                            len(shared_dist) >= 2
                            and len(strong_shared) >= 1
                            and (jacc >= 0.65 or contain >= 1.0)
                            and (sim_full >= 0.60 or prefix_match)
                        )
                        or (
                            len(strong_shared) >= 1
                            and len(strong_shared[0]) >= 6
                            and jacc >= 0.75
                            and sim_core >= 0.82
                            and sim_full >= 0.62
                        )
                    ):
                        sc = min(0.89, 0.80 + 0.08 * max(jacc, sim_core))
                        if sc > best_fuzzy_sc:
                            best_fuzzy_sc = sc
                            best_fuzzy_reason = (
                                f"city+token fuzzy {ffield}->{src} '{fnl}'~'{nn}' "
                                f"(shared={sorted(shared_dist)}, jacc={jacc:.2f})"
                            )
                else:
                    # Diff-city fuzzy: require high similarity (>= 0.84) on >= 2 strong distinctive tokens
                    jacc = len(shared_dist) / len(fdist_set | ndist_set)
                    if len(strong_shared) >= 2 and jacc >= 0.75 and sim_full >= 0.84:
                        sc = 0.81 + 0.06 * sim_full
                        if sc > best_fuzzy_sc:
                            best_fuzzy_sc = sc
                            best_fuzzy_reason = (
                                f"state high-sim fuzzy {ffield}->{src} '{fnl}'~'{nn}' "
                                f"(jacc={jacc:.2f}, sim={sim_full:.2f})"
                            )

            if best_fuzzy_sc >= 0.80:
                _consider(npi, "fuzzy_high", best_fuzzy_sc, best_fuzzy_reason, ffield)

    # 4. Operator + State match (strict: exact operator name or >= 2 strong core tokens;
    #    NEVER collapse 'Universal Health Services' -> 'UNIVERSAL' or match a different facility DBA!)
    has_strong_match = any(
        v[0] >= TIER_RANK["exact_name_state"] for v in candidates.values()
    )
    for onl, oraw in op_variants:
        if is_generic_name(onl):
            continue
        op_cand_npis: set[str] = set()
        op_cand_npis.update(index.by_exact_name_state.get((st, onl), []))
        ocore = core_name_no_generic(onl)
        ocore_strong = [
            t
            for t in ocore.split()
            if t not in WEAK_GEO_WORDS and t not in AMBIGUOUS_SINGLE_WORDS and t not in US_STATE_NAMES
        ]
        allow_core_op = len(ocore.split()) >= 2 and len(ocore_strong) >= 2
        if allow_core_op and len(ocore) >= 6:
            op_cand_npis.update(index.by_core_name_state.get((st, ocore), []))

        # Filter to valid operator NPIs in this state
        valid_op_npis: list[tuple[str, bool]] = []
        for npi in op_cand_npis:
            if npi in candidates:
                continue
            m = index.meta[npi]
            if not m["is_strict_beh"]:
                continue
            op_name_ok = False
            for nn, _ in m["names_nl"]:
                if nn == onl or (allow_core_op and core_name_no_generic(nn) == ocore):
                    op_name_ok = True
                    break
            if not op_name_ok:
                continue

            city_or_zip_ok = (
                (fcity and fcity in m["cities_by_state"].get(st, set()))
                or (fzip and fzip in m["zips_by_state"].get(st, set()))
            )

            # Check if NPI's OTHER name (DBA or legal_name not matching operator) names a different facility
            other_fac_names = [
                nn
                for nn, _ in m["names_nl"]
                if nn != onl and not (allow_core_op and core_name_no_generic(nn) == ocore)
            ]
            if other_fac_names and not city_or_zip_ok:
                # Ignore generic operator-word aliases like 'YOUTH OPPORTUNITY' vs 'YOUTH OPPORTUNITY INVESTMENTS'
                non_op_names = [
                    d
                    for d in other_fac_names
                    if _name_overlap_ratio([onl], [(d, "other")]) < 0.5
                ]
                if non_op_names:
                    fac_overlap = _name_overlap_ratio(
                        [v[0] for v in fac_name_variants], [(d, "other") for d in non_op_names]
                    )
                    if fac_overlap < 0.35:
                        continue

            valid_op_npis.append((npi, city_or_zip_ok))

        city_hits = [npi for npi, cok in valid_op_npis if cok]
        if city_hits:
            for npi in city_hits[:5]:
                _consider(
                    npi,
                    "operator_state",
                    0.80,
                    f"operator '{onl}' in same city/ZIP ({fcity or fzip}, {st})",
                    "op",
                )
        elif not has_strong_match and 1 <= len(valid_op_npis) <= 3:
            for npi, _ in valid_op_npis:
                _consider(
                    npi,
                    "operator_state",
                    0.74,
                    f"operator '{onl}' in {st} ({len(valid_op_npis)} state NPI(s))",
                    "op",
                )

    # Sort descending by (tier_rank, score, npi)
    sorted_items = sorted(
        candidates.items(),
        key=lambda kv: (-kv[1][0], -kv[1][1], kv[0]),
    )
    if not sorted_items:
        return []

    top_rank = sorted_items[0][1][0]
    top_score = sorted_items[0][1][1]

    # If we have an exact_address_state or exact_name_city match, drop weaker fuzzy/operator noise
    # If best match is fuzzy_high, cap to top 5 to prevent multi-campus fan-out
    results = []
    fuzzy_kept = 0
    for npi, (rank, score, tier, basis, mfield) in sorted_items:
        if top_rank >= TIER_RANK["exact_name_city"] and rank < TIER_RANK["exact_name_state"]:
            continue
        if tier == "fuzzy_high":
            if fuzzy_kept >= 5:
                continue
            fuzzy_kept += 1
        results.append(
            {
                "npi": npi,
                "confidence_tier": tier,
                "match_score": score,
                "match_basis": basis,
                "matched_field": mfield,
                "is_best_match_for_facility": (rank == top_rank and score >= top_score - 0.02),
            }
        )
    return results


async def run_harvest(
    facilities: list[dict[str, Any]],
    cache: NPPESCache,
    concurrency: int = 8,
    skip_network: bool = False,
) -> tuple[NPPESHarvester, dict[int, list[dict[str, Any]]]]:
    harvester = NPPESHarvester(cache, concurrency=concurrency)
    states = sorted({(f.get("st") or "").strip().upper() for f in facilities if f.get("st")})

    if not skip_network:
        limits = httpx.Limits(max_connections=concurrency + 4, max_keepalive_connections=concurrency)
        headers = {
            "User-Agent": "RainyCityLabs-NPPES-Research/1.0 (https://rainycitylabs.org)"
        }
        async with httpx.AsyncClient(limits=limits, headers=headers, http2=False) as client:
            # Phase 1: Complete national youth-RTC taxonomy sweep
            await harvester.run_taxonomy_sweep(client, states)

            # Phase 2a: All unique operators (state-scoped + nationwide first page)
            op_state_pairs: set[tuple[str, str]] = set()
            unique_ops: set[str] = set()
            for f in facilities:
                st = (f.get("st") or "").strip().upper()
                for op in f.get("op") or []:
                    clean_op = strip_parens(op)
                    if clean_op:
                        unique_ops.add(clean_op)
                        if st:
                            op_state_pairs.add((clean_op, st))

            print(
                f"[Phase 2a] Querying {len(unique_ops)} unique operators across "
                f"{len(op_state_pairs)} (operator, state) pairs...",
                flush=True,
            )
            t0 = time.time()
            op_tasks = []
            seen_op_q: set[tuple[str, str]] = set()
            for op, st in sorted(op_state_pairs):
                for qstr in make_org_query_strings(op):
                    if (qstr, st) not in seen_op_q:
                        seen_op_q.add((qstr, st))
                        op_tasks.append(
                            harvester.fetch_all_pages(
                                client,
                                {"organization_name": qstr, "state": st},
                                tag="direct_operator_query",
                                max_skip=400,
                            )
                        )
            for op in sorted(unique_ops):
                for qstr in make_org_query_strings(op):
                    if (qstr, "") not in seen_op_q:
                        seen_op_q.add((qstr, ""))
                        op_tasks.append(
                            harvester.fetch_page(
                                client,
                                {"organization_name": qstr, "limit": "200"},
                                tag="direct_operator_national",
                            )
                        )
            await asyncio.gather(*op_tasks)
            print(
                f"[Phase 2a] Done in {time.time() - t0:.1f}s | unique NPIs={len(cache.npis)} "
                f"| api_calls={harvester.api_calls} | cache_hits={harvester.cache_hits}",
                flush=True,
            )

            # Interim match to see which facilities are STILL unmatched after Phase 1 + 2a
            interim_index = NPIIndex(cache.npis)
            unmatched_facs = []
            for f in facilities:
                hits = match_facility(f, interim_index)
                has_good = any(
                    TIER_RANK[h["confidence_tier"]] >= TIER_RANK["exact_name_state"]
                    for h in hits
                )
                if not has_good:
                    unmatched_facs.append(f)

            # Phase 2b: Direct org-name + state queries for all unmatched facilities & their AKAs
            query_jobs: list[tuple[str, str, str]] = []  # (qstr, state, full_fallback)
            seen_jobs: set[tuple[str, str]] = set()
            for f in unmatched_facs:
                st = (f.get("st") or "").strip().upper()
                if not st:
                    continue
                raw_names = [f.get("n") or ""] + list(f.get("aka") or [])
                for rn in raw_names:
                    qstrs = make_org_query_strings(rn)
                    full_clean = strip_parens(rn).replace(".", " ").replace(",", " ")
                    full_clean = " ".join(full_clean.split()).upper()
                    for qstr in qstrs:
                        if (qstr, st) not in seen_jobs:
                            seen_jobs.add((qstr, st))
                            query_jobs.append((qstr, st, full_clean))

            print(
                f"[Phase 2b] {len(facilities) - len(unmatched_facs)}/{len(facilities)} matched after Phase 1+2a; "
                f"running {len(query_jobs)} direct name+state queries for {len(unmatched_facs)} unmatched facilities...",
                flush=True,
            )
            t0 = time.time()

            async def _run_name_job(qstr: str, st: str, full_clean: str) -> None:
                cnt, _ = await harvester.fetch_page(
                    client,
                    {"organization_name": qstr, "state": st, "limit": "200"},
                    tag="direct_facility_query",
                )
                # If prefix query hit 200 cap, also try more specific full name + '*'
                if cnt == 200 and full_clean and len(full_clean) > len(qstr):
                    fc = full_clean[:60].strip()
                    if fc.startswith("THE "):
                        fc = fc[4:].strip()
                    if len(fc) >= 3 and f"{fc}*" != qstr:
                        await harvester.fetch_page(
                            client,
                            {"organization_name": f"{fc}*", "state": st, "limit": "200"},
                            tag="direct_facility_query_exact",
                        )

            # Process in chunks of 400 to keep progress visible and memory flat
            chunk_size = 400
            for i in range(0, len(query_jobs), chunk_size):
                chunk = query_jobs[i : i + chunk_size]
                await asyncio.gather(*[_run_name_job(q, s, fc) for q, s, fc in chunk])
                done_n = min(i + chunk_size, len(query_jobs))
                print(
                    f"[Phase 2b] {done_n}/{len(query_jobs)} queries | unique NPIs={len(cache.npis)} "
                    f"| api_calls={harvester.api_calls} | elapsed={time.time() - t0:.1f}s",
                    flush=True,
                )

            # Phase 2c: Targeted ZIP + behavioral taxonomy sweep for unmatched death facilities
            # (catches hidden legal LLCs billing under Psychiatric Hospital / Substance Abuse / Community BH)
            mid_index = NPIIndex(cache.npis)
            death_zips: set[tuple[str, str]] = set()
            for f in facilities:
                if (f.get("d") or 0) <= 0:
                    continue
                hits = match_facility(f, mid_index)
                if any(TIER_RANK[h["confidence_tier"]] >= TIER_RANK["exact_name_city"] for h in hits):
                    continue
                st = (f.get("st") or "").strip().upper()
                z = extract_zip5(f.get("a"))
                if st and z:
                    death_zips.add((z, st))

            if death_zips:
                print(
                    f"[Phase 2c] Querying {len(death_zips)} unmatched death-facility ZIPs "
                    f"across {len(DEATH_ZIP_TAXONOMIES)} supplemental behavioral taxonomies...",
                    flush=True,
                )
                t0 = time.time()
                dz_tasks = [
                    harvester.fetch_page(
                        client,
                        {
                            "postal_code": z,
                            "state": st,
                            "taxonomy_description": desc,
                            "limit": "200",
                        },
                        tag=f"death_zip_sweep:{code}",
                    )
                    for z, st in sorted(death_zips)
                    for code, desc in DEATH_ZIP_TAXONOMIES
                ]
                await asyncio.gather(*dz_tasks)
                print(
                    f"[Phase 2c] Done in {time.time() - t0:.1f}s | unique NPIs={len(cache.npis)} "
                    f"| api_calls={harvester.api_calls}",
                    flush=True,
                )

    # Final matching pass over ALL facilities
    print(f"[Matching] Indexing {len(cache.npis)} cached NPIs and matching {len(facilities)} facilities...", flush=True)
    t0 = time.time()
    final_index = NPIIndex(cache.npis)
    matches_by_fac: dict[int, list[dict[str, Any]]] = {}
    for f in facilities:
        hits = match_facility(f, final_index)
        if hits:
            matches_by_fac[int(f["id"])] = hits
    print(
        f"[Matching] Done in {time.time() - t0:.1f}s | matched facilities={len(matches_by_fac)}/{len(facilities)}",
        flush=True,
    )
    return harvester, matches_by_fac


def fmt_addr(a: dict[str, Any] | None) -> str:
    if not a:
        return ""
    parts = [a.get("address_1") or ""]
    if a.get("address_2"):
        parts.append(a["address_2"])
    street = " ".join(p for p in parts if p).strip()
    csz = " ".join(
        p for p in [a.get("city") or "", a.get("state") or "", a.get("postal_code") or ""] if p
    ).strip()
    if street and csz:
        return f"{street}, {csz}"
    return street or csz


def fmt_official_name(ao: dict[str, Any]) -> str:
    parts = [ao.get("first_name") or "", ao.get("middle_name") or "", ao.get("last_name") or ""]
    return " ".join(p.strip() for p in parts if p and p.strip())


def norm_official_key(ao: dict[str, Any]) -> str:
    first = re.sub(r"[^A-Z]+", "", (ao.get("first_name") or "").upper())
    last = re.sub(r"[^A-Z]+", "", (ao.get("last_name") or "").upper())
    if not first or not last:
        return ""
    return f"{first} {last}"


def dir_size_bytes(path: Path) -> int:
    total = 0
    for root, _, files in os.walk(path):
        for fn in files:
            try:
                total += (Path(root) / fn).stat().st_size
            except OSError:
                pass
    return total


def write_outputs(
    facilities: list[dict[str, Any]],
    cache: NPPESCache,
    matches_by_fac: dict[int, list[dict[str, Any]]],
    harvester: NPPESHarvester,
    out_dir: Path,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    fac_by_id = {int(f["id"]): f for f in facilities}

    # Map NPI -> list of matched facility dicts
    npi_to_facs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for fid, hits in matches_by_fac.items():
        fac = fac_by_id[fid]
        for h in hits:
            npi_to_facs[h["npi"]].append(fac)

    # 1. Write nppes_orgs.jsonl (all youth-RTC taxonomy NPIs + all matched NPIs)
    orgs_path = out_dir / "nppes_orgs.jsonl"
    kept_npis: list[dict[str, Any]] = []
    for npi in sorted(cache.npis.keys()):
        rec = cache.npis[npi]
        mcount = len(npi_to_facs.get(npi, []))
        if not rec.get("is_youth_rtc_taxonomy") and mcount == 0:
            continue
        out_rec = dict(rec)
        out_rec["matched_facility_count"] = mcount
        out_rec["source_tags"] = sorted(cache.source_tags.get(npi, set()))
        kept_npis.append(out_rec)

    with orgs_path.open("w", encoding="utf-8") as f:
        for rec in kept_npis:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    # 2. Write facility_nppes_matches.jsonl and facility_nppes_matches.csv
    matches_jsonl = out_dir / "facility_nppes_matches.jsonl"
    matches_csv = out_dir / "facility_nppes_matches.csv"

    csv_fields = [
        "facility_id",
        "facility_name",
        "facility_state",
        "facility_city",
        "facility_address",
        "facility_status",
        "facility_type",
        "facility_deaths",
        "facility_operators",
        "npi",
        "npi_legal_name",
        "npi_other_names",
        "npi_status",
        "npi_enumeration_date",
        "npi_practice_address",
        "npi_practice_city",
        "npi_practice_state",
        "npi_practice_zip",
        "npi_phone",
        "npi_primary_taxonomy_code",
        "npi_primary_taxonomy_desc",
        "npi_all_taxonomy_codes",
        "authorized_official_name",
        "authorized_official_title",
        "authorized_official_credential",
        "authorized_official_phone",
        "medicaid_or_license_ids",
        "confidence_tier",
        "match_score",
        "match_basis",
        "matched_field",
        "is_best_match_for_facility",
    ]

    tier_pair_counts: Counter[str] = Counter()
    best_tier_fac_counts: Counter[str] = Counter()
    state_matched_counts: Counter[str] = Counter()
    total_pairs = 0
    matched_death_facs = 0
    matched_death_sum = 0

    with (
        matches_jsonl.open("w", encoding="utf-8") as jf,
        matches_csv.open("w", encoding="utf-8", newline="") as cf,
    ):
        writer = csv.DictWriter(cf, fieldnames=csv_fields)
        writer.writeheader()

        for fac in sorted(facilities, key=lambda r: int(r["id"])):
            fid = int(fac["id"])
            hits = matches_by_fac.get(fid)
            if not hits:
                continue

            best_tier_fac_counts[hits[0]["confidence_tier"]] += 1
            state_matched_counts[(fac.get("st") or "").upper()] += 1
            deaths = int(fac.get("d") or 0)
            if deaths > 0:
                matched_death_facs += 1
                matched_death_sum += deaths

            for h in hits:
                npi = h["npi"]
                rec = cache.npis[npi]
                pa = rec.get("practice_address") or {}
                ao = rec.get("authorized_official") or {}
                other_names = [o["organization_name"] for o in (rec.get("other_names") or [])]
                tax_codes = [t["code"] for t in (rec.get("taxonomies") or []) if t.get("code")]
                ident_strs = [
                    f"{i.get('desc') or i.get('code')}:{i.get('state')}:{i.get('identifier')}"
                    for i in (rec.get("identifiers") or [])
                    if i.get("identifier")
                ]

                row_json = {
                    "facility_id": fid,
                    "facility_name": fac.get("n") or "",
                    "facility_state": fac.get("st") or "",
                    "facility_city": fac.get("c") or "",
                    "facility_address": fac.get("a") or "",
                    "facility_status": fac.get("s") or "",
                    "facility_type": fac.get("t") or "",
                    "facility_deaths": deaths,
                    "facility_operators": fac.get("op") or [],
                    "npi": npi,
                    "npi_legal_name": rec.get("legal_name") or "",
                    "npi_other_names": other_names,
                    "npi_status": rec.get("status") or "",
                    "npi_enumeration_date": rec.get("enumeration_date") or "",
                    "npi_practice_address": fmt_addr(pa),
                    "npi_practice_city": pa.get("city") or "",
                    "npi_practice_state": pa.get("state") or "",
                    "npi_practice_zip": extract_zip5(pa.get("postal_code")),
                    "npi_phone": rec.get("phone") or "",
                    "npi_primary_taxonomy_code": rec.get("primary_taxonomy_code") or "",
                    "npi_primary_taxonomy_desc": rec.get("primary_taxonomy_desc") or "",
                    "npi_all_taxonomy_codes": tax_codes,
                    "authorized_official_name": fmt_official_name(ao),
                    "authorized_official_title": ao.get("title") or "",
                    "authorized_official_credential": ao.get("credential") or "",
                    "authorized_official_phone": ao.get("phone") or "",
                    "medicaid_or_license_ids": ident_strs,
                    "confidence_tier": h["confidence_tier"],
                    "match_score": h["match_score"],
                    "match_basis": h["match_basis"],
                    "matched_field": h["matched_field"],
                    "is_best_match_for_facility": h["is_best_match_for_facility"],
                }
                jf.write(json.dumps(row_json, ensure_ascii=False) + "\n")

                row_csv = dict(row_json)
                row_csv["facility_operators"] = "; ".join(row_json["facility_operators"])
                row_csv["npi_other_names"] = "; ".join(other_names)
                row_csv["npi_all_taxonomy_codes"] = "; ".join(tax_codes)
                row_csv["medicaid_or_license_ids"] = "; ".join(ident_strs)
                writer.writerow(row_csv)

                tier_pair_counts[h["confidence_tier"]] += 1
                total_pairs += 1

    # 3. Write authorized_officials.csv
    official_npis: dict[str, set[str]] = defaultdict(set)
    official_facs: dict[str, set[int]] = defaultdict(set)
    for rec in kept_npis:
        ao = rec.get("authorized_official") or {}
        okey = norm_official_key(ao)
        if not okey:
            continue
        official_npis[okey].add(rec["npi"])
        for fac in npi_to_facs.get(rec["npi"], []):
            official_facs[okey].add(int(fac["id"]))

    ao_path = out_dir / "authorized_officials.csv"
    ao_fields = [
        "npi",
        "legal_name",
        "other_names",
        "practice_city",
        "practice_state",
        "primary_taxonomy_code",
        "primary_taxonomy_desc",
        "official_first_name",
        "official_middle_name",
        "official_last_name",
        "official_full_name",
        "official_title",
        "official_credential",
        "official_phone",
        "matched_facility_count",
        "matched_facility_ids",
        "matched_facility_names",
        "matched_death_count",
        "official_total_npis",
        "official_total_matched_facilities",
    ]
    ao_rows = 0
    with ao_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ao_fields)
        writer.writeheader()
        for rec in kept_npis:
            ao = rec.get("authorized_official") or {}
            if not (ao.get("last_name") or "").strip():
                continue
            okey = norm_official_key(ao)
            pa = rec.get("practice_address") or {}
            mfacs = npi_to_facs.get(rec["npi"], [])
            # Deduplicate facilities per NPI
            uniq_facs = {int(mf["id"]): mf for mf in mfacs}
            writer.writerow(
                {
                    "npi": rec["npi"],
                    "legal_name": rec.get("legal_name") or "",
                    "other_names": "; ".join(
                        o["organization_name"] for o in (rec.get("other_names") or [])
                    ),
                    "practice_city": pa.get("city") or "",
                    "practice_state": pa.get("state") or "",
                    "primary_taxonomy_code": rec.get("primary_taxonomy_code") or "",
                    "primary_taxonomy_desc": rec.get("primary_taxonomy_desc") or "",
                    "official_first_name": ao.get("first_name") or "",
                    "official_middle_name": ao.get("middle_name") or "",
                    "official_last_name": ao.get("last_name") or "",
                    "official_full_name": okey or fmt_official_name(ao).upper(),
                    "official_title": ao.get("title") or "",
                    "official_credential": ao.get("credential") or "",
                    "official_phone": ao.get("phone") or "",
                    "matched_facility_count": len(uniq_facs),
                    "matched_facility_ids": "; ".join(str(k) for k in sorted(uniq_facs)),
                    "matched_facility_names": "; ".join(
                        uniq_facs[k].get("n") or "" for k in sorted(uniq_facs)
                    ),
                    "matched_death_count": sum(int(mf.get("d") or 0) for mf in uniq_facs.values()),
                    "official_total_npis": len(official_npis.get(okey, set())) if okey else 1,
                    "official_total_matched_facilities": len(official_facs.get(okey, set()))
                    if okey
                    else len(uniq_facs),
                }
            )
            ao_rows += 1

    # Top multi-facility authorized officials
    top_officials = [
        {
            "official_full_name": k,
            "matched_facilities": len(fids),
            "total_npis": len(official_npis[k]),
        }
        for k, fids in sorted(
            official_facs.items(), key=lambda kv: (-len(kv[1]), -len(official_npis[kv[0]]), kv[0])
        )[:25]
        if len(fids) >= 2
    ]

    total_death_facs = sum(1 for f in facilities if int(f.get("d") or 0) > 0)
    total_deaths = sum(int(f.get("d") or 0) for f in facilities)
    youth_rtc_orgs = sum(1 for r in kept_npis if r.get("is_youth_rtc_taxonomy"))
    matched_unique_npis = len(npi_to_facs)
    matched_non_rtc_npis = sum(
        1 for r in kept_npis if not r.get("is_youth_rtc_taxonomy") and r["matched_facility_count"] > 0
    )

    summary = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "input_facilities_total": len(facilities),
        "input_facilities_with_deaths": total_death_facs,
        "input_total_deaths": total_deaths,
        "nppes_cached_unique_npis": len(cache.npis),
        "nppes_orgs_jsonl_total": len(kept_npis),
        "nppes_orgs_youth_rtc_taxonomy": youth_rtc_orgs,
        "nppes_orgs_matched_non_rtc": matched_non_rtc_npis,
        "matched_unique_facilities": len(matches_by_fac),
        "matched_facility_pct": round(100.0 * len(matches_by_fac) / max(1, len(facilities)), 2),
        "matched_unique_npis": matched_unique_npis,
        "total_facility_npi_match_pairs": total_pairs,
        "matched_facilities_by_best_tier": dict(best_tier_fac_counts),
        "match_pairs_by_tier": dict(tier_pair_counts),
        "matched_facilities_with_deaths": matched_death_facs,
        "matched_deaths_sum": matched_death_sum,
        "authorized_officials_csv_rows": ao_rows,
        "unique_named_officials_matched": sum(1 for v in official_facs.values() if v),
        "multi_facility_officials_count": sum(1 for v in official_facs.values() if len(v) >= 2),
        "top_multi_facility_officials": top_officials,
        "top_states_matched": state_matched_counts.most_common(15),
        "api_calls_this_run": harvester.api_calls,
        "cache_hits_this_run": harvester.cache_hits,
        "api_errors_this_run": harvester.errors,
        "disk_bytes_data_nppes": dir_size_bytes(out_dir),
        "disk_mb_data_nppes": round(dir_size_bytes(out_dir) / (1024 * 1024), 2),
    }

    summary_path = out_dir / "summary.json"
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    # Refresh disk size after writing summary.json
    summary["disk_bytes_data_nppes"] = dir_size_bytes(out_dir)
    summary["disk_mb_data_nppes"] = round(summary["disk_bytes_data_nppes"] / (1024 * 1024), 2)
    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Harvest CMS NPPES NPI-2 records for Rainy City Labs.")
    parser.add_argument("--facilities", type=Path, default=DEFAULT_FACILITIES_PATH)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    parser.add_argument("--concurrency", type=int, default=8)
    parser.add_argument(
        "--match-only",
        action="store_true",
        help="Skip API requests and re-run matching + output generation from cache.",
    )
    args = parser.parse_args()

    with args.facilities.open("r", encoding="utf-8") as f:
        raw = json.load(f)
    facilities = raw["facilities"] if isinstance(raw, dict) else raw

    cache = NPPESCache(args.out_dir / "cache")
    harvester, matches_by_fac = asyncio.run(
        run_harvest(
            facilities=facilities,
            cache=cache,
            concurrency=args.concurrency,
            skip_network=args.match_only,
        )
    )
    summary = write_outputs(facilities, cache, matches_by_fac, harvester, args.out_dir)
    print("\n=== NPPES HARVEST SUMMARY ===", flush=True)
    print(json.dumps(summary, indent=2), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
