#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""
Harvest public state licensing inspection reports, deficiency citations,
enforcement sanctions, and severe harm findings for Utah (UT) and all other
non-CA/TX US states with open public datasets.

Sources (all public, un-gated, no CAPTCHA/WAF bypass):
1. Kids Over Profits Open Data (CC BY-SA 4.0, daily-rebuilt archive of state
   licensing tracker records for UT + 25 other non-CA/TX states):
   - https://kidsoverprofits.org/wp-content/uploads/kop-open-data/manifest.json
   - https://kidsoverprofits.org/wp-content/uploads/kop-open-data/inspection-facilities.json
   - https://kidsoverprofits.org/wp-content/uploads/kop-open-data/severe-findings.json
   - https://kidsoverprofits.org/wp-content/uploads/kop-open-data/inspection-reports-full-text.jsonl.gz
     (streamed in memory via multi-member gzip decompression; zero temp dump on disk)
2. Direct official North Carolina DHHS DHSR MHLCS licensing & sanction feed:
   - https://info.ncdhhs.gov/dhsr/mhlcs/doc/MHPC_REPORT.txt
3. Direct official New York State Open Data (Socrata JSON API):
   - NY OMH Local Mental Health Programs (6nvr-tbv8, Residential & Inpatient)
   - NY OCFS Residential Juvenile Justice Facilities (jn2j-7x6a)
4. Live official state portal availability audit (recorded cleanly in summary.json
   without bypassing any Cloudflare, WAF, reCAPTCHA, or login gate).

Outputs:
- data/inspections/ut/{licenses.jsonl,facility_matches.jsonl,citations.jsonl,summary.json}
- data/inspections/other/{licenses.jsonl,facility_matches.jsonl,citations.jsonl,summary.json}
"""

from __future__ import annotations

import argparse
import csv
import difflib
import io
import json
import re
import time
import zlib
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

import httpx

USER_AGENT = "RainyCityLabs-Research/0.1 (+https://github.com/mnky9800n)"
DEFAULT_FACILITIES_PATH = Path(
    "/home/mnky9800n/repos/mnky9800n.github.io/troubled-teens-map/data/facilities.json"
)
DEFAULT_OUT_ROOT = Path("/home/mnky9800n/repos/rainy-city-labs-data/data/inspections")

KOP_BASE = "https://kidsoverprofits.org/wp-content/uploads/kop-open-data/"
NC_MHPC_URL = "https://info.ncdhhs.gov/dhsr/mhlcs/doc/MHPC_REPORT.txt"
NY_OMH_URL = "https://data.ny.gov/resource/6nvr-tbv8.json"
NY_OCFS_URL = "https://data.ny.gov/resource/jn2j-7x6a.json"

# Owned by @ca-tx-worker; exclude from this harvester to prevent overlap.
EXCLUDED_STATES = {"CA", "TX"}

STATE_AGENCY_MAP: dict[str, str] = {
    "AR": "Arkansas DHS / Disability Rights Arkansas",
    "AZ": "Arizona Department of Health Services (ADHS)",
    "CT": "Connecticut Department of Children and Families (DCF)",
    "FL": "Florida DJJ / DCF / AHCA",
    "GA": "Georgia DHS Residential Child Care Licensing (RCCL)",
    "HI": "Hawaii Department of Health",
    "IA": "Iowa Department of Inspections, Appeals, and Licensing (DIAL)",
    "ID": "Idaho Department of Health and Welfare",
    "MD": "Maryland Department of Human Services (DHS)",
    "ME": "Maine DHHS Division of Licensing and Certification",
    "MI": "Michigan LARA / MDHHS Child Welfare Licensing",
    "MN": "Minnesota Department of Human Services (DHS) Licensing",
    "MT": "Montana DPHHS Quality Assurance Division",
    "NC": "North Carolina DHHS DHSR Mental Health Licensure and Certification Section",
    "NH": "New Hampshire DHHS Health Facilities Administration",
    "NV": "Nevada DPBH Bureau of Health Care Quality and Compliance",
    "NY": "New York State OMH / OCFS (data.ny.gov)",
    "OH": "Ohio Department of Children and Youth / ODJFS",
    "OK": "Oklahoma Department of Human Services (OKDHS)",
    "OR": "Oregon Department of Human Services (ODHS) Children's Care Licensing",
    "PA": "Pennsylvania Department of Human Services (DHS)",
    "SD": "South Dakota Department of Social Services (DSS)",
    "UT": "Utah DHHS Division of Licensing and Background Checks (DLBC)",
    "VA": "Virginia DSS / DBHDS",
    "WA": "Washington State Department of Health / DCYF",
    "WV": "West Virginia DHHR Office of Health Facility Licensure and Certification",
    "WY": "Wyoming Department of Family Services (DFS)",
}

# Official state portals probed cleanly (read-only GET, never bypassing gates)
PORTAL_PROBES: list[tuple[str, str, str, str]] = [
    ("UT", "ut_dlbc", "https://dlbc.utah.gov/", "Utah DHHS Division of Licensing and Background Checks"),
    ("UT", "ut_hslic", "https://hslic.utah.gov/", "Utah DHHS Human Services Licensing"),
    ("UT", "ut_ccl", "https://ccl.utah.gov/ccl/", "Utah DHHS Office of Licensing SPA"),
    ("UT", "ut_opendata", "https://opendata.utah.gov/", "Utah Open Data Portal"),
    ("AZ", "az_carecheck", "https://azcarecheck.azdhs.gov/s/", "Arizona DHS AZCareCheck"),
    ("FL", "fl_healthfinder", "https://quality.healthfinder.fl.gov/", "Florida AHCA HealthFinder"),
    ("FL", "fl_dcf_cares", "https://cares.myflfamilies.com/PublicSearch", "Florida DCF CARES Public Search"),
    ("FL", "fl_djj", "https://www.djj.state.fl.us/", "Florida Dept. of Juvenile Justice"),
    ("NC", "nc_dhhs_mhpc", NC_MHPC_URL, "North Carolina DHHS DHSR MHLCS Facility & Sanction Feed"),
    ("NC", "nc_dhhs_sods", "https://info.ncdhhs.gov/dhsr/mhlcs/sods/search.asp", "North Carolina DHHS Statements of Deficiencies"),
    ("NY", "ny_omh_socrata", f"{NY_OMH_URL}?$limit=1", "New York OMH Local Mental Health Programs (Socrata)"),
    ("NY", "ny_ocfs_socrata", f"{NY_OCFS_URL}?$limit=1", "New York OCFS Residential Juvenile Justice (Socrata)"),
    ("VA", "va_dss_crf", "https://www.dss.virginia.gov/licensed-care/search-licensing-programs/childrens-residential-facility-search/", "Virginia DSS Children's Residential Facility Search"),
    ("OR", "or_odhs_rc", "https://www.oregon.gov/odhs/licensing/childrens-care-agencies/Pages/rc.aspx", "Oregon ODHS Child Caring Agencies"),
    ("MI", "mi_lara_cwl", "https://michildwelfarepubliclicensingsearch.michigan.gov/licagencysrch/", "Michigan Child Welfare Public Licensing Search"),
    ("MT", "mt_dphhs_qad", "https://dphhs.mt.gov/qad/", "Montana DPHHS Quality Assurance Division"),
    ("WA", "wa_doh_helms", "https://fortress.wa.gov/doh/facilitysearch/", "Washington DOH Facility Search (HELMS)"),
    ("WA", "wa_dcyf_find", "https://www.findchildcarewa.org/", "Washington DCYF Provider Search"),
    ("US", "kop_open_data", f"{KOP_BASE}manifest.json", "Kids Over Profits Open Data (CC BY-SA 4.0)"),
]

# Controlled category flags required by brief
CATEGORY_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("abuse", re.compile(
        r"\b(physical abuse|child abuse|verbal abuse|emotional abuse|abusive|maltreatment|assault(?:ed|ing)?|struck|punched|slapped|choked|bruis(?:e|ed|ing)|hit(?:ting)?\s+(?:a\s+)?(?:youth|client|resident|child)|grabbed\s+(?:a\s+)?(?:youth|client|resident|child)|excessive\s+force|corporal\s+punishment|humiliating|degrading)\b",
        re.I,
    )),
    ("neglect", re.compile(
        r"\b(neglect(?:ed|ing)?|fail(?:ed|ure)\s+to\s+protect|uninhabitable|unsanitary|inadequate\s+(?:food|nutrition|clothing|hygiene)|withholding\s+(?:food|water|bathroom)|vermin|rodent|cockroach|mold|sewage)\b",
        re.I,
    )),
    ("sexual", re.compile(
        r"\b(sexual(?:ly)?\s+(?:abuse|assault|misconduct|harassment|contact|exploitation|behavior|acting\s+out|touching)|inappropriately\s+touching|rape|molest|prea|grooming|fondl(?:e|ed|ing)|voyeur|indecent\s+exposure)\b",
        re.I,
    )),
    ("restraint", re.compile(
        r"\b(restraint|restrained|restraining|restrictive\s+intervention|physical\s+hold|prone\s+(?:restraint|hold)|supine\s+(?:restraint|hold)|chemical\s+restraint|mechanical\s+restraint|emergency\s+safety\s+intervention|takedown|handcuff|shackle)\b",
        re.I,
    )),
    ("seclusion", re.compile(
        r"\b(seclusion|secluded|isolation|isolated|solitary|locked\s+(?:in\s+a\s+)?room|time[- ]?out\s+room|quiet\s+room|confinement|confined\s+to\s+(?:room|cell))\b",
        re.I,
    )),
    ("death", re.compile(
        r"\b(death\s+of\s+(?:a\s+)?(?:youth|client|resident|child|patient)|client\s+death|resident\s+death|youth\s+death|child\s+death|fatality|died\s+(?:while|at|in|after)|deceased|homicide|manslaughter|asphyxia|positional\s+asphyxiation)\b",
        re.I,
    )),
    ("suicide", re.compile(
        r"\b(suicid(?:e|al)|self[- ]?harm|self[- ]?injur|ligature|hanging|cut(?:ting)?\s+(?:themselves|himself|herself|wrists?)|overdos(?:e|ed|ing)|ingested\s+(?:pills|chemicals|bleach|cleaning))\b",
        re.I,
    )),
    ("injury", re.compile(
        r"\b(injur(?:y|ed|ies)|fractur(?:e|ed)|broken\s+(?:bone|arm|nose|rib|wrist|finger|jaw)|concussion|laceration|emergency\s+room|hospitaliz(?:ed|ation)|stitches|sutures|burn(?:ed|s)?|bleeding|unconscious|sprain)\b",
        re.I,
    )),
    ("medical", re.compile(
        r"\b(medical\s+(?:care|attention|neglect|error|emergency|treatment)|medication\s+(?:error|administration|log|storage|refusal|omission)|psychotropic|prescription|untreated|missed\s+dose|wrong\s+(?:dose|medication)|first\s+aid|nursing|physician\s+order|controlled\s+substance)\b",
        re.I,
    )),
    ("supervision", re.compile(
        r"\b(supervision|unsupervised|unattended|staff[- ]?to[- ]?(?:client|resident|youth|child)\s+ratio|staffing\s+ratio|inadequate\s+staffing|sight\s+and\s+sound|line\s+of\s+sight|bed\s+check|room\s+check|15[- ]?minute\s+check|watch\s+protocol|asleep\s+on\s+duty|sleeping\s+on\s+duty|left\s+alone)\b",
        re.I,
    )),
    ("runaway", re.compile(
        r"\b(runaway|ran\s+away|awol|elope(?:d|ment)|abscond(?:ed|ing)?|missing\s+(?:youth|client|resident|child)|left\s+without\s+permission|unauthorized\s+absence|escaped)\b",
        re.I,
    )),
    ("background_check", re.compile(
        r"\b(background\s+(?:check|screening|clearance)|criminal\s+history|fingerprint|child\s+abuse\s+registry|central\s+registry|dacs|fbi\s+check|sex\s+offender\s+registry|unscreened\s+staff|clearance\s+determination)\b",
        re.I,
    )),
    ("revocation", re.compile(
        r"\b(revok(?:e|ed|ing|ation)|intent\s+to\s+revoke|summary\s+suspension|suspension\s+of\s+admission|admissions?\s+hold|cease\s+and\s+desist|conditional\s+license|provisional\s+license|probation(?:ary)?\s+license|notice\s+of\s+agency\s+action|license\s+denied|license\s+suspended|order\s+to\s+pay\s+a\s+fine|civil\s+money\s+penalty|type\s+a\d?\s+(?:violation|penalty|sanction)|immediate\s+jeopardy)\b",
        re.I,
    )),
]

SEVERE_FLAGS = {"abuse", "neglect", "sexual", "restraint", "seclusion", "death", "suicide", "revocation"}
SEVERE_SEVERITY_RE = re.compile(
    r"\b(high|critical|immediate\s+jeopardy|type\s*a|revoke|revocation|summary\s+suspension|suspension\s+of\s+admission|intent\s+to\s+revoke|safety\s+risk|severe|substantiated|founded)\b",
    re.I,
)

# Matching normalization constants (strict anti-collision guards)
LEGAL_SUFFIXES = {
    "INC", "INCORPORATED", "LLC", "LLP", "LP", "LTD", "LIMITED", "CORP",
    "CORPORATION", "CO", "COMPANY", "PC", "PA", "PLLC", "PLC", "LC", "SC",
    "PS", "L3C", "NP", "NFP", "DBA", "THE", "A", "AN", "USA", "US",
}

GENERIC_WORDS = {
    "ACADEMY", "ADOLESCENT", "ADOLESCENTS", "ADULT", "ALTERNATIVE", "ALTERNATIVES",
    "AND", "AT", "BEHAVIORAL", "BOARDING", "BOOT", "BOY", "BOYS", "CAMP", "CAMPUS",
    "CARE", "CENTER", "CENTERS", "CENTRE", "CHILD", "CHILDREN", "CHILDRENS",
    "CHRISTIAN", "CLINIC", "COMMUNITY", "CORRECTIONAL", "COUNSELING", "COUNTY",
    "CRISIS", "DAY", "DEPARTMENT", "DEPT", "DETENTION", "DEVELOPMENT",
    "DEVELOPMENTAL", "EDUCATION", "EDUCATIONAL", "EMERGENCY", "FACILITIES",
    "FACILITY", "FAMILIES", "FAMILY", "FOR", "FOSTER", "FOUNDATION", "GIRL",
    "GIRLS", "GROUP", "HALL", "HEALTH", "HEALTHCARE", "HELP", "HOME", "HOMES",
    "HOSPITAL", "HOUSE", "HUMAN", "IN", "INSTITUTE", "INTERVENTION", "JUSTICE",
    "JUVENILE", "KIDS", "LEARNING", "LIFE", "LIVING", "MANAGEMENT", "MEDICAL",
    "MENTAL", "MINISTRIES", "MINISTRY", "NATIONAL", "NETWORK", "OF", "ON",
    "ORGANIZATION", "OUTDOOR", "PARTNERS", "PLACE", "PREPARATORY", "PREP",
    "PROGRAM", "PROGRAMS", "PROJECT", "PRTF", "PSYCHIATRIC", "PSYCHOLOGICAL",
    "RANCH", "RECOVERY", "REHAB", "REHABILITATION", "RESIDENCE", "RESIDENTIAL",
    "RESOURCES", "RTC", "SCHOOL", "SCHOOLS", "SERVICE", "SERVICES", "SHELTER",
    "SOCIAL", "SOLUTIONS", "SPECIAL", "SPECIALTY", "STATE", "SUBSTANCE", "SUPPORT",
    "SYSTEM", "SYSTEMS", "TEEN", "TEENS", "THERAPEUTIC", "THERAPY", "TRAINING",
    "TRANSITIONAL", "TREATMENT", "VILLAGE", "WELLNESS", "WILDERNESS", "YOUNG",
    "YOUTH", "YOUTHS", "RT", "GH", "BHRF", "CCI", "CRF", "GH", "SUD", "MH",
}

AMBIGUOUS_SINGLE_WORDS = {
    "ALLIANCE", "ALPHA", "ALTERNATIVES", "ANCHOR", "ASCENT", "ASPEN", "AURORA",
    "BEACON", "BETHANY", "BRIDGE", "BRIDGES", "BRIDGEWAY", "BRIGHT", "CALVARY",
    "CANYON", "CASCADE", "CATALYST", "CEDAR", "CHOICES", "CHANGES", "COMPASS",
    "CONNECTIONS", "CORNERSTONE", "COURAGE", "COVENANT", "CROSSING", "CROSSROADS",
    "DISCOVERY", "EAGLE", "ELEVATE", "EMBARK", "EVERGREEN", "FAITH", "FREEDOM",
    "FUTURES", "GATEWAY", "GENESIS", "GRACE", "HARBOR", "HARVEST", "HAVEN",
    "HEARTLAND", "HERITAGE", "HIGHLAND", "HILLCREST", "HOPE", "HORIZON", "HORIZONS",
    "JOURNEY", "KEYSTONE", "LAKEVIEW", "LEGACY", "LIBERTY", "LIGHTHOUSE", "MAPLE",
    "MEADOW", "MERCY", "MILESTONE", "MOUNTAIN", "NEW", "NORTH", "OAK", "OAKRIDGE",
    "OASIS", "ODYSSEY", "OPPORTUNITY", "PACIFIC", "PATHWAY", "PATHWAYS", "PEAK",
    "PHOENIX", "PINE", "PIONEER", "PROMISE", "QUEST", "RAINBOW", "REDWOOD",
    "RENEWAL", "RIDGE", "RIVER", "RIVERSIDE", "SECOND", "SERENITY", "SIERRA",
    "SOLUTIONS", "SOUTH", "SPRING", "SPRINGS", "STAR", "STEPPING", "SUMMIT",
    "SUNRISE", "SUNSET", "TIMBERLINE", "TRANSITIONS", "TREEHOUSE", "TRINITY",
    "TURNING", "UNITED", "UNITY", "VALLEY", "VICTORY", "VIEW", "VISION", "WEST",
    "WILLOW", "WINGS",
}

# Multi-campus chain prefixes that should NOT match across different cities
CHAIN_TOKENS = {
    "DEVEREUX", "SEQUEL", "ACADIA", "NEWPORT", "EMBARK", "RITE", "PASSAGE",
    "YOUTH", "VILLAGES", "BOYS", "TOWN", "COVENANT", "METHODIST", "LUTHERAN",
    "CATHOLIC", "CHARITIES", "BENCHMARK", "CAMELOT", "KEYSTONE", "UHS",
    "UNIVERSAL", "SALVATION", "ARMY", "BAPTIST", "EASTERSEALS", "MENTOR",
    "ADAPT", "ADELBROOK", "OMNI", "THREE", "RIVERS", "FOUR", "WINDS", "AVALON",
    "CATALYST", "DISCOVERY", "ELEVATIONS", "HERITAGE", "ALPINE", "ASPEN",
    "CLEARVIEW", "CORNERSTONE", "CROSSROADS", "DAYBREAK", "ECHELON", "FOOTHILLS",
    "HIGHLAND", "MONARCH", "MOUNTAIN", "NEW", "HAVEN", "OAKRIDGE", "ODYSSEY",
    "PHOENIX", "PINEY", "PROVO", "REDCLIFF", "SOLSTICE", "SUMMIT", "TIMBERLINE",
    "TURNING", "POINT", "VISTA", "WINGATE",
}

STREET_ABBREV = {
    "STREET": "ST", "STR": "ST",
    "AVENUE": "AVE", "AV": "AVE",
    "ROAD": "RD",
    "DRIVE": "DR", "DRV": "DR",
    "LANE": "LN",
    "BOULEVARD": "BLVD",
    "COURT": "CT",
    "CIRCLE": "CIR",
    "PLACE": "PL",
    "PARKWAY": "PKWY", "PKY": "PKWY",
    "HIGHWAY": "HWY", "HGWY": "HWY",
    "TERRACE": "TER", "TERR": "TER",
    "TRAIL": "TRL",
    "WAY": "WAY",
    "NORTH": "N", "SOUTH": "S", "EAST": "E", "WEST": "W",
    "NORTHEAST": "NE", "NORTHWEST": "NW", "SOUTHEAST": "SE", "SOUTHWEST": "SW",
    "STATE": "SR", "ROUTE": "RT", "COUNTY": "CR",
}

UNIT_RE = re.compile(
    r"\b(?:SUITE|STE|UNIT|APT|APARTMENT|BLDG|BUILDING|LOT|RM|ROOM|FL|FLOOR|HOUSE|COTTAGE|#)\s*([A-Z0-9-]+)\b",
    re.I,
)
CAMPUS_ID_RE = re.compile(
    r"\b(I|II|III|IV|V|VI|VII|VIII|IX|X|[1-9]|10|NORTH|SOUTH|EAST|WEST|BOYS|GIRLS|RED|GRAY|GREY|BLUE|GREEN|WHITE|GOLD|SILVER|EVALUATION|ACHIEVEMENT)\b"
)

STATE_FULL_NAMES: dict[str, str] = {
    "AL": "ALABAMA", "AK": "ALASKA", "AZ": "ARIZONA", "AR": "ARKANSAS",
    "CA": "CALIFORNIA", "CO": "COLORADO", "CT": "CONNECTICUT", "DE": "DELAWARE",
    "DC": "DISTRICT OF COLUMBIA", "FL": "FLORIDA", "GA": "GEORGIA", "HI": "HAWAII",
    "ID": "IDAHO", "IL": "ILLINOIS", "IN": "INDIANA", "IA": "IOWA", "KS": "KANSAS",
    "KY": "KENTUCKY", "LA": "LOUISIANA", "ME": "MAINE", "MD": "MARYLAND",
    "MA": "MASSACHUSETTS", "MI": "MICHIGAN", "MN": "MINNESOTA", "MS": "MISSISSIPPI",
    "MO": "MISSOURI", "MT": "MONTANA", "NE": "NEBRASKA", "NV": "NEVADA",
    "NH": "NEW HAMPSHIRE", "NJ": "NEW JERSEY", "NM": "NEW MEXICO", "NY": "NEW YORK",
    "NC": "NORTH CAROLINA", "ND": "NORTH DAKOTA", "OH": "OHIO", "OK": "OKLAHOMA",
    "OR": "OREGON", "PA": "PENNSYLVANIA", "RI": "RHODE ISLAND", "SC": "SOUTH CAROLINA",
    "SD": "SOUTH DAKOTA", "TN": "TENNESSEE", "TX": "TEXAS", "UT": "UTAH",
    "VT": "VERMONT", "VA": "VIRGINIA", "WA": "WASHINGTON", "WV": "WEST VIRGINIA",
    "WI": "WISCONSIN", "WY": "WYOMING",
}


def clean_ws(s: Any) -> str:
    if s is None:
        return ""
    return re.sub(r"\s+", " ", str(s)).strip()


def truncate(s: str, max_len: int = 2400) -> str:
    s = s.strip()
    if len(s) <= max_len:
        return s
    return s[: max_len - 3].rstrip() + "..."


def parse_iso_date(raw: Any) -> str:
    s = clean_ws(raw)
    if not s or s in {"-", "-   -", "None", "null", "N/A"}:
        return ""
    # Handle date ranges like "11/4/2024 - 11/14/2024" or "07/28/2026 to 07/29/2026"
    m_range = re.split(r"\s+(?:-|to)\s+", s, maxsplit=1)
    cand = m_range[0].strip()
    # Strip trailing time if ISO timestamp
    if re.match(r"^\d{4}-\d{2}-\d{2}T", cand):
        return cand[:10]
    if re.match(r"^\d{4}-\d{2}-\d{2}$", cand):
        return cand
    for fmt in (
        "%m/%d/%Y",
        "%m/%d/%y",
        "%Y/%m/%d",
        "%d-%b-%y",
        "%d-%b-%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%B %d %Y",
        "%b %d %Y",
        "%m-%d-%Y",
    ):
        try:
            dt = datetime.strptime(cand, fmt)
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    # Fallback regex YYYY-MM-DD inside string
    m = re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", s)
    if m:
        return m.group(0)
    m2 = re.search(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", s)
    if m2:
        try:
            dt = datetime(int(m2.group(3)), int(m2.group(1)), int(m2.group(2)))
            return dt.strftime("%Y-%m-%d")
        except ValueError:
            pass
    return s[:32]


def parse_int_or_none(val: Any) -> int | None:
    s = clean_ws(val)
    if not s:
        return None
    m = re.search(r"-?\d+", s.replace(",", ""))
    if not m:
        return None
    try:
        return int(m.group(0))
    except ValueError:
        return None


def parse_float_or_none(val: Any) -> float | None:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    s = clean_ws(val).replace("$", "").replace(",", "")
    try:
        return float(s)
    except ValueError:
        return None


def extract_flags(text: str, extra_tags: list[str] | None = None) -> list[str]:
    hay = text or ""
    if extra_tags:
        hay = hay + " " + " ".join(str(t) for t in extra_tags)
    flags: list[str] = []
    for name, pat in CATEGORY_PATTERNS:
        if pat.search(hay):
            flags.append(name)
    return flags


def is_citation_severe(
    flags: list[str],
    severity: str,
    enforcement_action: str,
    is_kop_sf: bool = False,
) -> bool:
    if is_kop_sf:
        return True
    if any(f in SEVERE_FLAGS for f in flags):
        return True
    if SEVERE_SEVERITY_RE.search(f"{severity} {enforcement_action}"):
        return True
    return False


def norm_city(city: str) -> str:
    s = clean_ws(city).upper()
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    s = re.sub(r"\b(?:MT|MOUNT)\b", "MOUNT", s)
    s = re.sub(r"\b(?:ST|SAINT)\b", "SAINT", s)
    s = re.sub(r"\b(?:FT|FORT)\b", "FORT", s)
    return re.sub(r"\s+", " ", s).strip()


def norm_zip(z: str) -> str:
    s = str(z or "").strip()
    if not s:
        return ""
    # Prefer a 5-digit ZIP at or near the end (avoids Utah 5-digit house numbers like "10380 E 22000 N")
    m_end = re.search(r"(?:[A-Za-z]{2,}\s*,?\s*)(\d{5})(?:-\d{4})?(?:\s*,?\s*USA)?\s*$", s)
    if m_end:
        return m_end.group(1)
    if re.fullmatch(r"\d{5}(?:-\d{4})?", s):
        return s[:5]
    all_5 = re.findall(r"\b(\d{5})(?:-\d{4})?\b", s)
    return all_5[-1] if all_5 else ""


def parse_address_parts(full_addr: str, state: str = "") -> tuple[str, str, str, str]:
    """Parse freeform full_address into (street, city, zip5, county)."""
    raw = clean_ws(full_addr)
    if not raw:
        return "", "", "", ""
    # Strip trailing phone numbers embedded in CT/other addresses ("-Phone: (860) ...")
    raw = re.sub(r"[-–—\s]*Phone\s*:.*$", "", raw, flags=re.I).strip()
    county = ""
    m_cty = re.search(r"\b([A-Za-z\s]+?)\s+County\b", raw, re.I)
    if m_cty:
        county = clean_ws(m_cty.group(1))
        raw = re.sub(r"\b[A-Za-z\s]+?\s+County\b", "", raw, flags=re.I).strip(" ,")

    zip5 = norm_zip(raw)
    # Remove ONLY trailing ZIP+4 (not leading 5-digit house numbers!)
    work = re.sub(r",?\s*\bUSA\b\s*$", "", raw, flags=re.I).strip(" ,")
    if zip5:
        work = re.sub(rf",?\s*\b{re.escape(zip5)}(?:-\d{{4}})?\s*$", "", work).strip(" ,")
    if state:
        st_up = state.upper()
        st_full = STATE_FULL_NAMES.get(st_up, "")
        if st_full:
            work = re.sub(rf",?\s*\b{re.escape(st_full)}\b\s*$", "", work, flags=re.I).strip(" ,")
        work = re.sub(rf",?\s*\b{re.escape(st_up)}\b\s*$", "", work, flags=re.I).strip(" ,")

    parts = [p.strip() for p in work.split(",") if p.strip()]
    street = ""
    city = ""
    if len(parts) >= 2:
        street = parts[0]
        # Sometimes "123 Main St, Suite 2, Provo" -> street is first (+ unit), city is last
        if len(parts) >= 3 and UNIT_RE.search(parts[1]):
            street = f"{parts[0]} {parts[1]}"
        city = parts[-1]
    elif len(parts) == 1:
        p0 = parts[0]
        if re.match(r"^\d+\s+", p0):
            # Try splitting off trailing city after street suffix (e.g., "1815 E. CLAY STREET THOMASVILLE")
            m_st = re.match(
                r"^(\d+[A-Z0-9-]*\s+.+?\b(?:ST|STREET|AVE|AVENUE|RD|ROAD|DR|DRIVE|LN|LANE|BLVD|BOULEVARD|CT|COURT|CIR|CIRCLE|PL|PLACE|PKWY|HWY|HIGHWAY|TER|TRL|WAY|PIKE|LOOP|RUN|TRAIL|SQ|SQUARE|EXPY|ROUTE|RT|SR)\b(?:\s*(?:#|STE|SUITE|UNIT|APT|BLDG)[.\s]*[A-Z0-9-]+)?)\.?\s+([A-Za-z][A-Za-z\s.'-]{1,30})$",
                p0,
                re.I,
            )
            if m_st:
                street = m_st.group(1).strip()
                city = m_st.group(2).strip()
            else:
                street = p0
        else:
            # City-only string (e.g., "Mt. Pleasant")
            city = p0
    return clean_ws(street), clean_ws(city), zip5, county


def norm_street_and_unit(street: str) -> tuple[str, str, str]:
    """Return (house_num, norm_street_core, unit_token). Rejects PO Boxes."""
    s = clean_ws(street).upper()
    if not s:
        return "", "", ""
    if re.search(r"\bP\.?\s*O\.?\s*BOX\b|\bPOST\s+OFFICE\s+BOX\b", s):
        return "", "", ""
    # Extract unit/suite/apt token before stripping it from street core
    unit = ""
    m_u = UNIT_RE.search(s)
    if m_u:
        unit = re.sub(r"[^A-Z0-9]", "", m_u.group(1).upper())
        s = s[: m_u.start()] + " " + s[m_u.end() :]
    # Normalize punctuation
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    tokens = s.split()
    if not tokens:
        return "", "", ""
    # Require leading numeric house number
    m_num = re.match(r"^(\d+)([A-Z]?)$", tokens[0])
    if not m_num:
        return "", "", ""
    house_num = m_num.group(1)
    if m_num.group(2) and not unit:
        unit = m_num.group(2)
    rest: list[str] = []
    for tok in tokens[1:]:
        # Collapse ordinal suffixes: 1ST -> 1, 2ND -> 2, 3RD -> 3, 4TH -> 4
        tok = re.sub(r"^(\d+)(?:ST|ND|RD|TH)$", r"\1", tok)
        tok = STREET_ABBREV.get(tok, tok)
        rest.append(tok)
    # Collapse "STATE ROUTE" -> "SR", "HWY" variants
    core_tokens = [house_num] + rest
    core = " ".join(core_tokens).strip()
    if len(rest) == 0:
        return "", "", ""
    return house_num, core, unit


def norm_name_full(name: str) -> str:
    s = clean_ws(name).upper()
    s = s.replace("&", " AND ")
    s = re.sub(r"['’`]", "", s)
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    toks = [t for t in s.split() if t and t not in LEGAL_SUFFIXES]
    return " ".join(toks)


def extract_name_variants(name: str) -> list[str]:
    """Extract normalized full name plus right-hand DBA/slash variants without leaking parent corporate prefixes."""
    raw = clean_ws(name)
    if not raw:
        return []
    candidates: list[str] = [raw]
    # Remove trailing generic parentheticals like "(RT)", "(Provo)" ONLY when they are short qualifiers
    stripped_paren = re.sub(r"\s*\([^)]{1,24}\)\s*$", "", raw).strip()
    if stripped_paren and stripped_paren != raw:
        # Keep stripped version only if parenthetical did NOT identify a specific house/campus
        paren_m = re.search(r"\(([^)]{1,24})\)\s*$", raw)
        paren_txt = paren_m.group(1).upper() if paren_m else ""
        if not re.search(r"\b(HOUSE|CAMPUS|EAST|WEST|NORTH|SOUTH|EVALUATION|BOYS|GIRLS|UNIT|COTTAGE)\b", paren_txt):
            candidates.append(stripped_paren)

    # Split on DBA / D/B/A / FKA / AKA: keep RIGHT-hand program name (never bare parent entity on the left!)
    for pat in (r"\bd/?b/?a\.?\b", r"\bf/?k/?a\.?\b", r"\ba/?k/?a\.?\b"):
        parts = re.split(pat, raw, flags=re.I)
        if len(parts) > 1:
            rhs = parts[-1].strip()
            if rhs:
                candidates.append(rhs)
                # Handle "Rite Of Passage Inc/Lava Heights Academy" after dba -> keep right-most slash segment
                if "/" in rhs:
                    sub = rhs.split("/")[-1].strip()
                    if sub:
                        candidates.append(sub)
            # Only keep LHS if RHS is purely generic (e.g. "Behavioral Health", "Residential Treatment")
            lhs = parts[0].strip()
            if lhs and not distinctive_tokens(norm_name_full(rhs)):
                candidates.append(lhs)

    # Handle "A / B" when both sides are distinct program aliases (not campus names)
    if "/" in raw and not re.search(r"\bd/?b/?a\.?\b", raw, re.I):
        for seg in raw.split("/"):
            seg = seg.strip()
            if seg and len(distinctive_tokens(norm_name_full(seg))) >= 2:
                candidates.append(seg)

    out: list[str] = []
    seen: set[str] = set()
    for c in candidates:
        n = norm_name_full(c)
        if n and len(n) >= 3 and n not in seen:
            seen.add(n)
            out.append(n)
    return out


def distinctive_tokens(norm_name: str) -> list[str]:
    return [t for t in norm_name.split() if t not in GENERIC_WORDS and len(t) >= 2]


def is_safe_statewide_name(norm_name: str) -> bool:
    """True only if norm_name is sufficiently unique to match without city confirmation."""
    dtoks = distinctive_tokens(norm_name)
    if len(dtoks) < 2:
        return False
    # Require at least one truly specific token (not purely chain or ambiguous words like "NEW HOPE")
    specific = [t for t in dtoks if t not in CHAIN_TOKENS and t not in AMBIGUOUS_SINGLE_WORDS]
    if not specific:
        return False
    return len(norm_name) >= 10


def campus_markers(norm_name: str) -> set[str]:
    return set(CAMPUS_ID_RE.findall(norm_name))


def has_campus_conflict(name_a: str, name_b: str) -> bool:
    """Prevent House 1 matching House 2, Red matching Gray, or North matching South."""
    ma = campus_markers(name_a)
    mb = campus_markers(name_b)
    if not ma or not mb:
        return False
    dirs = {"NORTH", "SOUTH", "EAST", "WEST"}
    if (ma & dirs) and (mb & dirs) and not (ma & mb & dirs):
        return True
    genders = {"BOYS", "GIRLS"}
    if (ma & genders) and (mb & genders) and not (ma & mb & genders):
        return True
    colors = {"RED", "GRAY", "GREY", "BLUE", "GREEN", "WHITE", "GOLD", "SILVER"}
    ca = {"GRAY" if c == "GREY" else c for c in (ma & colors)}
    cb = {"GRAY" if c == "GREY" else c for c in (mb & colors)}
    if ca and cb and not (ca & cb):
        return True
    special = {"EVALUATION", "ACHIEVEMENT"}
    if (ma & special) and (mb & special) and not (ma & mb & special):
        return True
    nums = ma - dirs - genders - colors - special
    nums_b = mb - dirs - genders - colors - special
    if nums and nums_b and not (nums & nums_b):
        return True
    return False


def iter_multigzip_lines(byte_iter: Iterator[bytes]) -> Iterator[bytes]:
    """Stream multi-member gzip HTTP response line-by-line without touching disk."""
    decomp = zlib.decompressobj(16 + zlib.MAX_WBITS)
    buf = b""
    for chunk in byte_iter:
        data = chunk
        while data:
            buf += decomp.decompress(data)
            if b"\n" in buf:
                parts = buf.split(b"\n")
                buf = parts.pop()
                for line in parts:
                    if line.strip():
                        yield line
            if decomp.eof:
                data = decomp.unused_data
                decomp = zlib.decompressobj(16 + zlib.MAX_WBITS)
            else:
                data = b""
    buf += decomp.flush()
    if buf.strip():
        yield buf


# ---------------------------------------------------------------------------
# Portal Status Probing (read-only, strictly no CAPTCHA/WAF bypass)
# ---------------------------------------------------------------------------


def probe_state_portals(client: httpx.Client) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    for state, portal_id, url, label in PORTAL_PROBES:
        entry: dict[str, Any] = {
            "state": state,
            "portal_id": portal_id,
            "agency_portal": label,
            "url": url,
            "checked_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        try:
            r = client.get(url, timeout=12.0)
            body_l = r.text[:4000].lower()
            cf_gate = (
                "cf-mitigated" in r.headers
                or "just a moment" in body_l
                or "turnstile" in body_l
                or "challenge-platform" in body_l
            )
            captcha_gate = "recaptcha" in body_l or "hcaptcha" in body_l or "captcha" in body_l
            waf_block = r.status_code == 403 or "access denied" in body_l or "incapsula" in body_l
            entry["http_status"] = r.status_code
            entry["final_url"] = str(r.url)
            entry["content_type"] = r.headers.get("content-type", "").split(";")[0].strip()
            if cf_gate:
                entry["access_status"] = "blocked_cloudflare"
                entry["notes"] = "Cloudflare challenge / bot gate (403); not bypassed."
            elif captcha_gate:
                entry["access_status"] = "blocked_captcha"
                entry["notes"] = "Interactive CAPTCHA / Salesforce Aura SPA gate; not bypassed."
            elif waf_block:
                entry["access_status"] = "blocked_waf"
                entry["notes"] = f"HTTP {r.status_code} WAF/Access Denied; not bypassed."
            elif portal_id == "ut_ccl":
                entry["access_status"] = "spa_no_public_bulk_api"
                entry["notes"] = "200 OK Vite SPA shell; no documented public bulk JSON/CSV API."
            elif portal_id == "ut_opendata":
                entry["access_status"] = "open_no_licensing_datasets"
                entry["notes"] = f"HTTP {r.status_code}; Utah Open Data portal publishes 0 youth residential licensing datasets."
            elif r.status_code == 200:
                entry["access_status"] = "open"
                entry["notes"] = "200 OK un-gated public endpoint."
            else:
                entry["access_status"] = f"http_{r.status_code}"
                entry["notes"] = f"Returned HTTP {r.status_code}."
        except httpx.TimeoutException as e:
            entry["http_status"] = None
            entry["access_status"] = "timeout"
            entry["notes"] = f"Timeout connecting from host: {type(e).__name__}"
        except Exception as e:
            entry["http_status"] = None
            msg = str(e)
            if "CERTIFICATE_VERIFY_FAILED" in msg:
                entry["access_status"] = "tls_cert_error"
                entry["notes"] = "Server TLS intermediate certificate chain verification failed."
            else:
                entry["access_status"] = "connection_error"
                entry["notes"] = f"{type(e).__name__}: {msg[:120]}"
        results.append(entry)
    return results


# ---------------------------------------------------------------------------
# Per-State Citation Extractors (preserving verbatim state codes & narratives)
# ---------------------------------------------------------------------------


def pick_report_url(obj: dict[str, Any], flds: dict[str, Any]) -> str:
    for cand in (
        obj.get("report_url"),
        flds.get("pdf_url"),
        flds.get("sod_url"),
        flds.get("doc_page_url"),
        flds.get("source_page"),
    ):
        s = clean_ws(cand)
        if s.startswith("http"):
            return s
    return f"{KOP_BASE}inspection-reports-full-text.jsonl.gz"


def extract_ut_raw_map(raw_content: str) -> dict[str, tuple[str, str]]:
    """Map UT rule code -> (rule_title, verbatim narrative) from raw_content lines."""
    out: dict[str, tuple[str, str]] = {}
    if not raw_content:
        return out
    for line in raw_content.splitlines():
        line = line.strip()
        if not line:
            continue
        # Format: "R380-80-5(10): Title — Narrative..." or "R501-14-5(2)(a)-(b): Title - Narrative..."
        m = re.match(r"^([R]\d{3}-[A-Z0-9().-]+)\s*:\s*(.+)$", line)
        if not m:
            continue
        rule = m.group(1).strip()
        rest = m.group(2).strip()
        parts = re.split(r"\s+[—–-]\s+", rest, maxsplit=1)
        if len(parts) == 2:
            out[rule] = (parts[0].strip(), parts[1].strip())
        else:
            out[rule] = ("", rest)
    return out


def extract_nc_sod_citations(raw: str) -> list[tuple[str, str, str]]:
    """Extract verbatim CMS-2567 / NC DHSR deficiency blocks from NC SOD text."""
    if not raw or len(raw) < 200:
        return []
    low = raw.lower()
    if "no deficiencies were cited" in low or "no deficiencies cited" in low or "no deficiency was cited" in low:
        return []
    # Match CMS-2567 prefix tags like "V 118", "V 114", "M 105", "G 100", "A 100" excluding "000"
    pat = re.compile(
        r"(?m)^\s*([A-Z]\s+\d{3,4})\s*[\]\}\)|:]?\s*(.{5,160})$"
    )
    matches = list(pat.finditer(raw))
    out: list[tuple[str, str, str]] = []
    seen_codes: set[str] = set()
    for i, m in enumerate(matches):
        tag = re.sub(r"\s+", " ", m.group(1).strip())
        if tag.endswith(" 000") or tag.endswith(" 0000"):
            continue
        title = clean_ws(m.group(2))
        # Strip repeated trailing tag from title
        title = re.sub(rf"\s*{re.escape(tag)}\s*$", "", title).strip()
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        body = clean_ws(raw[start:end])
        # Look for explicit 10A NCAC rule code in title or body
        m_ncac = re.search(r"\b10A\s+NCAC\s+[0-9A-Z.]+\s*\.?\d+[A-Za-z0-9()]*\b", title + " " + body[:300])
        code = f"{tag} / {clean_ws(m_ncac.group(0))}" if m_ncac else tag
        if code in seen_codes:
            continue
        seen_codes.add(code)
        if len(body) >= 40:
            out.append((code, title[:200], truncate(body, 2200)))
    # Fallback only if explicit deficiency evidence appears outside Initial Comments
    if not out and any(w in low for w in ("not met as evidenced", "failed to ensure", "a deficiency was cited", "deficiencies were cited")):
        body_after = raw
        idx_ev = low.find("not met as evidenced")
        if idx_ev < 0:
            idx_ev = low.find("failed to ")
        if idx_ev > 0:
            body_after = raw[max(0, idx_ev - 200):]
        m_ncac = re.search(r"\b10A\s+NCAC\s+[0-9A-Z.]+\s*\.?\d+[A-Za-z0-9()]*\b", body_after[:600])
        code = clean_ws(m_ncac.group(0)) if m_ncac else "NC DHSR Deficiency"
        out.append((code, "NC DHSR Statement of Deficiency", truncate(clean_ws(body_after), 2200)))
    return out


def extract_ga_sod_citations(raw: str) -> list[tuple[str, str, str, str]]:
    """Extract verbatim GA DHS RCCL TAG NUMBER deficiency blocks (code, title, severity, body)."""
    if not raw or len(raw) < 200:
        return []
    low = raw.lower()
    if "no deficiencies" in low and "not met" not in low:
        return []
    pat = re.compile(r"(?m)^\s*(\d{4})\s+Severity\s*:\s*([A-Z0-9-]+)\b.*$")
    matches = list(pat.finditer(raw))
    out: list[tuple[str, str, str, str]] = []
    for i, m in enumerate(matches):
        tag = m.group(1)
        sev = m.group(2).strip()
        if tag == "0000" or sev == "0":
            continue
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(raw)
        block = raw[start:end].strip()
        lines = [clean_ws(ln) for ln in block.splitlines() if clean_ws(ln)]
        first_line = lines[0] if lines else ""
        m_rule = re.search(r"\b290-2-\d+-[0-9.()a-zA-Z-]+\b", first_line + " " + block[:300])
        code = f"TAG {tag} / {m_rule.group(0)}" if m_rule else f"TAG {tag}"
        title = first_line[:200]
        # Prefer the "This Requirement is not met..." evidence section if present
        idx_ev = block.lower().find("this requirement is not met")
        desc = clean_ws(block[idx_ev:] if idx_ev >= 0 else block)
        if len(desc) >= 30:
            out.append((code, title, f"Severity {sev}", truncate(desc, 2200)))
    return out


def extract_citations_from_report(
    obj: dict[str, Any],
    license_key: str,
    license_number: str,
) -> list[dict[str, Any]]:
    """Extract normalized verbatim citation records from a single KOP full-text report."""
    state = clean_ws(obj.get("state")).upper()
    kop_rid = obj.get("id")
    report_id = clean_ws(obj.get("report_id")) or str(kop_rid)
    facility_name = clean_ws(obj.get("facility_name"))
    flds = obj.get("fields") or {}
    if not isinstance(flds, dict):
        flds = {}
    raw = obj.get("raw_content") or ""
    summary = clean_ws(obj.get("summary"))
    insp_date = parse_iso_date(
        obj.get("report_date")
        or flds.get("Inspection Date")
        or flds.get("inspection_date")
        or flds.get("survey_start_date")
        or flds.get("visit_date")
    )
    insp_type = clean_ws(
        flds.get("Inspection Type")
        or flds.get("inspection_type")
        or flds.get("report_type")
        or flds.get("survey_type")
        or flds.get("doc_type")
        or flds.get("kind")
        or flds.get("report_category")
        or ""
    )
    src_url = pick_report_url(obj, flds)

    out: list[dict[str, Any]] = []

    def emit(
        idx: int,
        code: str,
        title: str,
        desc: str,
        severity: str = "",
        enforcement: str = "",
        fine: float | None = None,
        corr_status: str = "",
        corr_date: str = "",
        extra_tags: list[str] | None = None,
    ) -> None:
        desc_c = truncate(clean_ws(desc), 2400)
        code_c = clean_ws(code)[:160]
        title_c = clean_ws(title)[:240]
        if not desc_c and not code_c and not title_c:
            return
        flags = extract_flags(f"{code_c} {title_c} {desc_c} {severity} {enforcement}", extra_tags)
        sev_bool = is_citation_severe(flags, severity, enforcement, is_kop_sf=False)
        out.append({
            "citation_id": f"{state}:kop:{kop_rid}:c{idx}",
            "license_key": license_key,
            "state": state,
            "license_number": license_number,
            "facility_name": facility_name,
            "report_id": report_id,
            "inspection_date": insp_date,
            "inspection_type": insp_type[:120],
            "citation_code": code_c,
            "citation_title": title_c,
            "violation_description": desc_c,
            "severity": clean_ws(severity)[:80],
            "enforcement_action": clean_ws(enforcement)[:120],
            "fine_amount": fine,
            "correction_status": clean_ws(corr_status)[:120],
            "correction_date": parse_iso_date(corr_date),
            "category_flags": flags,
            "is_severe": sev_bool,
            "source_dataset": "kop_inspection_report",
            "source_url": src_url,
        })

    # --- UTAH ---
    if state == "UT":
        raw_map = extract_ut_raw_map(raw)
        findings = flds.get("Findings")
        if isinstance(findings, list) and findings:
            for idx, item in enumerate(findings):
                if not isinstance(item, dict):
                    continue
                rule = clean_ws(item.get("rule"))
                cat = clean_ws(item.get("category"))
                lvl = clean_ws(item.get("level"))
                cmp_amt = parse_float_or_none(item.get("cmp_amount"))
                warn_amt = parse_float_or_none(item.get("warn_cmp_amount"))
                corr_act = clean_ws(item.get("correction_action"))
                corr_dt = clean_ws(item.get("correction_date"))
                corr_ver = clean_ws(item.get("correction_verification"))
                title, narrative = raw_map.get(rule, ("", ""))
                if not narrative and rule and raw_map:
                    # Try normalized/prefix rule match in raw_map
                    r_norm = re.sub(r"\s+", "", rule).upper()
                    for rk, rv in raw_map.items():
                        rk_n = re.sub(r"\s+", "", rk).upper()
                        if rk_n == r_norm or rk_n.startswith(r_norm) or r_norm.startswith(rk_n):
                            title, narrative = rv
                            break
                if not narrative:
                    narrative = corr_act or summary
                elif corr_act:
                    narrative = f"{narrative} | Correction: {corr_act}"
                enf_parts = [p for p in (cat, f"CMP ${int(cmp_amt)}" if cmp_amt else "") if p]
                if not cmp_amt and warn_amt:
                    enf_parts.append(f"Warn CMP ${int(warn_amt)}")
                if item.get("under_appeal"):
                    enf_parts.append("Under Appeal")
                emit(
                    idx,
                    code=rule,
                    title=title,
                    desc=narrative,
                    severity=lvl,
                    enforcement="; ".join(enf_parts),
                    fine=cmp_amt,
                    corr_status=corr_ver,
                    corr_date=corr_dt,
                )
            return out
        # Fallback for the ~41 UT reports where Findings Count > 0 or raw has rule lines without Findings array
        fc = parse_int_or_none(flds.get("Findings Count")) or 0
        if raw_map:
            for idx, (rule, (title, narrative)) in enumerate(raw_map.items()):
                emit(idx, code=rule, title=title, desc=narrative, enforcement="CITED")
            return out
        if fc > 0:
            emit(0, code="", title=summary, desc=raw or summary, enforcement=f"{fc} findings")
        return out

    # --- PENNSYLVANIA ---
    if state == "PA":
        cits = flds.get("citations")
        if isinstance(cits, list) and cits:
            for idx, item in enumerate(cits):
                if isinstance(item, dict):
                    emit(
                        idx,
                        code=clean_ws(item.get("regulation") or item.get("rule")),
                        title="",
                        desc=clean_ws(item.get("violation") or item.get("description") or item.get("finding")),
                        corr_status=clean_ws(item.get("status") or ""),
                    )
        return out

    # --- ARIZONA ---
    if state == "AZ":
        defs = flds.get("deficiencies")
        if isinstance(defs, list) and defs:
            for idx, item in enumerate(defs):
                if isinstance(item, dict):
                    rule_raw = clean_ws(item.get("rule"))
                    m_code = re.match(r"^([A-Z0-9.-]+(?:\.[A-Z0-9]+)*)\b", rule_raw)
                    code = m_code.group(1) if m_code else rule_raw[:60]
                    emit(
                        idx,
                        code=code,
                        title=rule_raw[:240],
                        desc=clean_ws(item.get("evidence") or item.get("finding") or rule_raw),
                    )
        return out

    # --- FLORIDA ---
    if state == "FL":
        defs = flds.get("deficiencies")
        if isinstance(defs, list) and defs:
            for idx, item in enumerate(defs):
                if isinstance(item, dict):
                    emit(
                        idx,
                        code=clean_ws(item.get("deficiency") or item.get("rule") or item.get("tag")),
                        title=clean_ws(item.get("inspection_type") or ""),
                        desc=clean_ws(item.get("requirement_description") or item.get("description") or item.get("excerpt")),
                        corr_date=clean_ws(item.get("correction_date")),
                    )
            return out
        fnds = flds.get("findings")
        if isinstance(fnds, list) and fnds:
            for idx, item in enumerate(fnds):
                if isinstance(item, dict):
                    rating = clean_ws(item.get("rating"))
                    if rating.lower() in ("full compliance", "satisfactory", "compliant", "met"):
                        continue
                    emit(
                        idx,
                        code=clean_ws(item.get("rule") or item.get("indicator")),
                        title=clean_ws(item.get("excerpt") or ""),
                        desc=clean_ws(item.get("finding") or item.get("description") or item.get("excerpt")),
                        severity=rating,
                    )
        return out

    # --- VIRGINIA ---
    if state == "VA":
        idx = 0
        for key in ("violations", "citations"):
            lst = flds.get(key)
            if isinstance(lst, list) and lst:
                for item in lst:
                    if not isinstance(item, dict):
                        continue
                    code = clean_ws(item.get("standard") or item.get("code") or item.get("rule"))
                    desc_parts = [
                        clean_ws(item.get("description")),
                        clean_ws(item.get("findings")),
                        clean_ws(item.get("noncompliance")),
                    ]
                    desc = " | ".join(p for p in desc_parts if p)
                    emit(
                        idx,
                        code=code,
                        title=clean_ws(item.get("location") or ""),
                        desc=desc,
                        corr_status=clean_ws(item.get("response_status") or ""),
                        corr_date=clean_ws(item.get("response_date") or item.get("planned_date") or ""),
                    )
                    idx += 1
        return out

    # --- MICHIGAN ---
    if state == "MI":
        idx = 0
        allegs = flds.get("allegations")
        if isinstance(allegs, list) and allegs:
            for item in allegs:
                if not isinstance(item, dict):
                    continue
                outcome = clean_ws(item.get("finding") or item.get("outcome") or item.get("status") or "")
                desc = " | ".join(
                    p for p in (
                        clean_ws(item.get("allegation")),
                        clean_ws(item.get("findings")),
                        clean_ws(item.get("conclusion")),
                        outcome,
                    ) if p
                )
                emit(
                    idx,
                    code=clean_ws(item.get("rule")),
                    title=clean_ws(item.get("rule_title")),
                    desc=desc,
                    severity=outcome,
                    enforcement="CAP Required" if flds.get("cap_required") else "",
                )
                idx += 1
        viols = flds.get("violations")
        if isinstance(viols, list) and viols:
            for item in viols:
                if not isinstance(item, dict):
                    continue
                rule = clean_ws(item.get("rule"))
                title = clean_ws(item.get("title") or item.get("rule_title"))
                desc = clean_ws(item.get("description") or item.get("finding") or title)
                emit(
                    idx,
                    code=f"CCI Rule {rule}" if rule and not rule.upper().startswith("CCI") else rule,
                    title=title,
                    desc=desc or summary,
                    enforcement="CAP Required" if flds.get("cap_required") else "",
                )
                idx += 1
        return out

    # --- OREGON ---
    if state == "OR":
        abuse_types = flds.get("abuse_types") if isinstance(flds.get("abuse_types"), list) else []
        fnds = flds.get("findings")
        if isinstance(fnds, list) and fnds:
            for idx, item in enumerate(fnds):
                if isinstance(item, dict):
                    rule = clean_ws(item.get("rule"))
                    code = f"OAR {rule}" if rule and not rule.upper().startswith("OAR") else rule
                    emit(
                        idx,
                        code=code,
                        title=clean_ws(flds.get("report_type") or ""),
                        desc=clean_ws(item.get("excerpt") or item.get("finding") or item.get("description")),
                        extra_tags=[str(x) for x in abuse_types],
                    )
            return out
        if abuse_types:
            emit(
                0,
                code="ODHS Abuse Finding",
                title=", ".join(str(x) for x in abuse_types),
                desc=summary or truncate(raw, 1800),
                severity="Substantiated",
                extra_tags=[str(x) for x in abuse_types],
            )
        return out

    # --- OKLAHOMA ---
    if state == "OK":
        items = flds.get("items")
        if isinstance(items, list) and items:
            for idx, item in enumerate(items):
                if isinstance(item, dict):
                    desc = " | ".join(
                        p for p in (
                            clean_ws(item.get("description")),
                            f"Observed: {clean_ws(item.get('observed'))}" if item.get("observed") else "",
                            f"Plan: {clean_ws(item.get('plan'))}" if item.get("plan") else "",
                        ) if p
                    )
                    emit(
                        idx,
                        code=clean_ws(item.get("requirement") or item.get("rule")),
                        title="",
                        desc=desc,
                        severity="NRS" if item.get("nrs") else "",
                        corr_date=clean_ws(item.get("correction_date")),
                    )
            return out
        fnds = flds.get("findings")
        if isinstance(fnds, list) and any(str(x).lower() not in ("", "unsubstantiated", "none") for x in fnds):
            emit(0, code="OKDHS Investigation", title=", ".join(str(x) for x in fnds), desc=summary or truncate(raw, 1800), severity=", ".join(str(x) for x in fnds))
        return out

    # --- CONNECTICUT ---
    if state == "CT":
        idx = 0
        rnc = flds.get("regulatory_non_compliance")
        if isinstance(rnc, list):
            for item in rnc:
                if not isinstance(item, dict):
                    continue
                t = clean_ws(item.get("type"))
                d = clean_ws(item.get("description"))
                dl = d.lower().strip(" .")
                if dl in ("none", "n/a", "not applicable", "", "no citations", "no non-compliance", "no regulatory non-compliance", "none noted", "no violations"):
                    continue
                if t.lower() in ("none", "n/a", "") and dl in ("none", "n/a", "not applicable", ""):
                    continue
                emit(idx, code=t, title="Regulatory Non-Compliance", desc=d)
                idx += 1
        incs = flds.get("incidents")
        if isinstance(incs, list):
            for inc in incs:
                s = clean_ws(inc)
                if s and s.lower() not in ("none", "n/a", "not applicable"):
                    emit(idx, code="CT-DCF Incident", title="Reported Incident", desc=s)
                    idx += 1
        return out

    # --- MONTANA ---
    if state == "MT":
        issues = flds.get("Issues")
        if isinstance(issues, list) and issues:
            for idx, item in enumerate(issues):
                if not isinstance(item, dict):
                    continue
                rule_full = clean_ws(item.get("Rule") or item.get("rule"))
                m_c = re.match(r"^([0-9.A-Z-]+)\b", rule_full)
                code = f"ARM {m_c.group(1)}" if m_c else rule_full[:60]
                desc = clean_ws(item.get("Findings") or item.get("findings"))
                if not desc:
                    # Fall back to report raw excerpt for single/short issues
                    desc = truncate(raw, 1800) if len(issues) == 1 else rule_full
                emit(
                    idx,
                    code=code,
                    title=rule_full[:240],
                    desc=desc,
                    severity="Repeat Deficiency" if item.get("Repeat Deficiency") else "",
                )
        return out

    # --- WASHINGTON ---
    if state == "WA":
        fnds = flds.get("findings")
        if isinstance(fnds, list) and fnds:
            for idx, item in enumerate(fnds):
                if isinstance(item, dict):
                    rule_raw = clean_ws(item.get("rule"))
                    m_wac = re.search(r"\bWAC\s+[0-9-]+(?:\([0-9a-zA-Z]+\))*", rule_raw)
                    code = m_wac.group(0) if m_wac else rule_raw[:60]
                    emit(idx, code=code, title=rule_raw[:240], desc=clean_ws(item.get("findings") or item.get("description") or rule_raw))
            return out
        defs = flds.get("deficiencies")
        if isinstance(defs, list) and defs:
            for idx, item in enumerate(defs):
                s = clean_ws(item)
                m_wac = re.search(r"\bWAC\s+[0-9-]+(?:\([0-9a-zA-Z]+\))*", s)
                code = m_wac.group(0) if m_wac else ""
                emit(idx, code=code, title="", desc=s)
        return out

    # --- MARYLAND ---
    if state == "MD":
        idx = 0
        for key, sev_lbl in (("safety_citations", "Safety Risk"), ("other_citations", "Citation"), ("unrated_citations", "Unrated")):
            lst = flds.get(key)
            if isinstance(lst, list):
                for item in lst:
                    if not isinstance(item, dict):
                        continue
                    emit(
                        idx,
                        code=clean_ws(item.get("citation")),
                        title=clean_ws(item.get("site") or ""),
                        desc=clean_ws(item.get("comment") or item.get("description") or summary),
                        severity=sev_lbl,
                        corr_status=clean_ws(item.get("status") or ""),
                    )
                    idx += 1
        return out

    # --- IDAHO / HAWAII / MAINE ---
    if state in ("ID", "HI", "ME"):
        defs = flds.get("deficiencies")
        if isinstance(defs, list) and defs:
            for idx, item in enumerate(defs):
                if isinstance(item, dict):
                    code = clean_ws(item.get("rule") or item.get("section") or item.get("tag"))
                    title = clean_ws(item.get("heading") or item.get("section") or "")
                    desc = " | ".join(
                        p for p in (
                            clean_ws(item.get("finding") or item.get("evidence") or item.get("description")),
                            clean_ws(item.get("rule_text")),
                        ) if p
                    )
                    emit(idx, code=code, title=title, desc=desc)
        return out

    # --- NEW HAMPSHIRE ---
    if state == "NH":
        items = flds.get("items")
        if isinstance(items, list) and items:
            idx = 0
            for item in items:
                if not isinstance(item, dict):
                    continue
                res = clean_ws(item.get("result"))
                if res.lower() in ("met", "compliant", "unfounded", "in compliance", "not applicable"):
                    continue
                desc = " | ".join(
                    p for p in (
                        clean_ws(item.get("observations")),
                        clean_ws(item.get("rule_text")),
                    ) if p
                )
                emit(
                    idx,
                    code=clean_ws(item.get("rule")),
                    title=clean_ws(item.get("domain")),
                    desc=desc,
                    severity="High Risk" if item.get("high_risk") else res,
                )
                idx += 1
        return out

    # --- OHIO ---
    if state == "OH":
        fnds = flds.get("findings")
        if isinstance(fnds, list) and fnds:
            for idx, item in enumerate(fnds):
                if isinstance(item, dict):
                    emit(
                        idx,
                        code=clean_ws(item.get("rule") or item.get("tool")),
                        title=clean_ws(item.get("tool") or ""),
                        desc=" | ".join(p for p in (clean_ws(item.get("question")), clean_ws(item.get("finding") or item.get("comment"))) if p),
                    )
        return out

    # --- SOUTH DAKOTA ---
    if state == "SD":
        idx = 0
        for key in ("failed", "not_met"):
            lst = flds.get(key)
            if isinstance(lst, list):
                for item in lst:
                    if isinstance(item, dict):
                        emit(
                            idx,
                            code=clean_ws(item.get("rule") or item.get("section")),
                            title=clean_ws(item.get("section") or ""),
                            desc=clean_ws(item.get("comment") or item.get("text") or ""),
                            severity="Not Met",
                        )
                        idx += 1
        return out

    # --- WEST VIRGINIA / IOWA ---
    if state in ("WV", "IA"):
        tags = flds.get("tags")
        if isinstance(tags, list) and tags:
            for idx, item in enumerate(tags):
                if isinstance(item, dict):
                    tag_c = clean_ws(item.get("tag"))
                    reg_c = clean_ws(item.get("regulation"))
                    code = f"{tag_c} / {reg_c}" if (tag_c and reg_c) else (tag_c or reg_c)
                    emit(
                        idx,
                        code=code,
                        title=reg_c[:200],
                        desc=clean_ws(item.get("finding") or item.get("description") or reg_c),
                        severity=clean_ws(item.get("scope") or ""),
                        corr_status="Corrected" if item.get("corrected") else "",
                        corr_date=clean_ws(item.get("completion_date") or ""),
                    )
        return out

    # --- WYOMING ---
    if state == "WY":
        rules = flds.get("rules")
        if isinstance(rules, list) and rules:
            for idx, item in enumerate(rules):
                if isinstance(item, dict):
                    ch = clean_ws(item.get("chapter"))
                    sec = clean_ws(item.get("section"))
                    code = f"WY DFS Ch.{ch} Sec.{sec}" if (ch or sec) else ""
                    emit(
                        idx,
                        code=code,
                        title=clean_ws(item.get("title") or summary[:160]),
                        desc=summary or truncate(raw, 1800),
                        enforcement="Notice of Non-Compliance",
                    )
            return out
        if any(w in (summary + " " + raw[:400]).lower() for w in ("non-compliance", "noncompliance", "violation", "deficien")):
            emit(0, code="WY DFS", title=summary[:200], desc=summary or truncate(raw, 1800))
        return out

    # --- NORTH CAROLINA (CMS-2567 SOD raw_content) ---
    if state == "NC":
        for idx, (code, title, desc) in enumerate(extract_nc_sod_citations(raw)):
            emit(idx, code=code, title=title, desc=desc)
        return out

    # --- GEORGIA (DHS RCCL SOD raw_content) ---
    if state == "GA":
        for idx, (code, title, sev, desc) in enumerate(extract_ga_sod_citations(raw)):
            emit(idx, code=code, title=title, desc=desc, severity=sev)
        return out

    # --- MINNESOTA (Correction Orders / Sanctions) ---
    if state == "MN":
        doc_type = clean_ws(flds.get("doc_type") or "")
        tags = flds.get("tags") if isinstance(flds.get("tags"), list) else []
        m_rule = re.findall(r"\b(?:245A|245C|245D|260E|2960|626)\.[0-9A-Za-z.()-]+", raw[:6000])
        uniq_rules = list(dict.fromkeys(m_rule))[:5]
        code = ", ".join(uniq_rules) if uniq_rules else (doc_type or "MN DHS Order")
        if raw or summary:
            emit(
                0,
                code=code,
                title=doc_type or "MN DHS Licensing Action",
                desc=summary if len(summary) > 120 else truncate(raw, 2200),
                enforcement=doc_type,
                extra_tags=[str(t) for t in tags],
            )
        return out

    # --- ARKANSAS (DHS / Disability Rights AR incident & investigation docs) ---
    if state == "AR":
        doc_type = clean_ws(flds.get("doc_type") or "")
        tags = [str(t) for t in (flds.get("tags") or [])] if isinstance(flds.get("tags"), list) else []
        hay = f"{doc_type} {' '.join(tags)} {summary}".lower()
        # Keep only substantive compliance/maltreatment/incident/deficiency/police reports
        if any(w in hay for w in (
            "deficien", "violat", "maltreatment", "abuse", "neglect", "restraint",
            "seclusion", "incident", "police", "investigation", "sanction", "corrective",
            "death", "suicide", "injury", "runaway", "sexual", "non-compliance", "finding",
        )):
            emit(
                0,
                code=doc_type or "AR Record",
                title=", ".join(tags[:4]),
                desc=summary or truncate(raw, 1800),
                extra_tags=tags,
            )
        return out

    # --- NEVADA ---
    if state == "NV":
        low = (summary + " " + raw[:1500]).lower()
        if any(w in low for w in ("deficien", "violat", "non-compliance", "nac ", "nrs ", "plan of correction")):
            m_rule = re.findall(r"\b(?:NAC|NRS)\s+\d+[A-Z]?\.\d+[A-Za-z0-9()]*", raw[:5000])
            code = ", ".join(list(dict.fromkeys(m_rule))[:5]) or "NV DPBH"
            emit(0, code=code, title=summary[:200], desc=truncate(raw or summary, 2200))
        return out

    return out


# ---------------------------------------------------------------------------
# Direct Official State Harvesters (NC DHHS MHPC + NY OMH/OCFS Socrata)
# ---------------------------------------------------------------------------


def harvest_nc_dhhs_mhpc(
    client: httpx.Client,
    nc_facilities: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fetch official NC DHHS DHSR MHLCS tab-delimited facility & sanction feed."""
    r = client.get(NC_MHPC_URL, timeout=30.0)
    r.raise_for_status()
    rows = list(csv.DictReader(io.StringIO(r.text), delimiter="\t"))

    # Build quick NC facility lookup set for youth/matched filtering
    nc_names = set()
    nc_zips = set()
    for f in nc_facilities:
        for v in extract_name_variants(f.get("n", "")):
            nc_names.add(v)
        for aka in f.get("aka") or []:
            for v in extract_name_variants(aka):
                nc_names.add(v)
        z = norm_zip(f.get("a", ""))
        if z:
            nc_zips.add(z)

    by_fid: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        fid = clean_ws(row.get("fid"))
        if fid:
            by_fid[fid].append(row)

    licenses: list[dict[str, Any]] = []
    citations: list[dict[str, Any]] = []

    for fid, grp in by_fid.items():
        r0 = grp[0]
        agecode = clean_ws(r0.get("agecode")).upper()
        factype = clean_ws(r0.get("factype")).upper()
        services = " ; ".join(sorted({clean_ws(x.get("services")) for x in grp if clean_ws(x.get("services"))}))
        fac_name = clean_ws(r0.get("facility"))
        lic_no = clean_ws(r0.get("licenseno"))

        # Keep youth-serving residential facilities OR any facility matching facilities.json name/zip
        is_youth_res = (
            ("RES" in factype)
            and any(tok in agecode for tok in ("C", "ADOL"))
        )
        is_prtf = "PRTF" in services.upper() or "PSYCHIATRIC RESIDENTIAL" in services.upper() or "27G.1700" in clean_ws(r0.get("progcode")) or "27G.1900" in clean_ws(r0.get("progcode"))
        name_hit = any(v in nc_names for v in extract_name_variants(fac_name))
        if not (is_youth_res or is_prtf or name_hit):
            continue

        street = clean_ws(r0.get("siteaddr"))
        city = clean_ws(r0.get("sitecity"))
        zip5 = norm_zip(r0.get("sitezip"))
        county = clean_ws(r0.get("county"))
        addr_full = ", ".join(p for p in (street, city, f"NC {zip5}".strip()) if p)
        lkey = f"NC:dhhs:{fid}"

        sanctions_for_fac = []
        seen_sanc: set[tuple[str, str, str]] = set()
        for row in grp:
            stype = clean_ws(row.get("sanctype"))
            if not stype:
                continue
            bdate = parse_iso_date(row.get("begindate"))
            edate = parse_iso_date(row.get("enddate"))
            prog = clean_ws(row.get("progcode"))
            svc = clean_ws(row.get("services"))
            dedup_k = (stype, bdate, prog)
            if dedup_k in seen_sanc:
                continue
            seen_sanc.add(dedup_k)
            idx = len(sanctions_for_fac)
            desc = (
                f"NC DHHS DHSR MHLCS enforcement sanction: {stype}"
                + (f" (program {prog}: {svc})" if (prog or svc) else "")
                + (f"; effective {bdate}" if bdate else "")
                + (f" through {edate}" if edate else " (open/no end date)")
                + f". Licensee: {clean_ws(row.get('licensee'))}."
            )
            flags = extract_flags(f"{stype} {desc}")
            if "revocation" not in flags and any(w in stype.lower() for w in ("revoke", "suspension", "type a", "provisional")):
                flags.append("revocation")
            sev_bool = is_citation_severe(flags, stype, stype, is_kop_sf=False)
            cit = {
                "citation_id": f"NC:dhhs_sanction:{fid}:{bdate or 'nodate'}:{idx}",
                "license_key": lkey,
                "state": "NC",
                "license_number": lic_no,
                "facility_name": fac_name,
                "report_id": f"MHPC-{fid}-{bdate or idx}",
                "inspection_date": bdate,
                "inspection_type": "NC DHHS Enforcement Sanction",
                "citation_code": f"{stype}" + (f" ({prog})" if prog else ""),
                "citation_title": svc[:200],
                "violation_description": desc,
                "severity": stype,
                "enforcement_action": stype,
                "fine_amount": None,
                "correction_status": "Ended" if edate else "Active/Open",
                "correction_date": edate,
                "category_flags": flags,
                "is_severe": sev_bool,
                "source_dataset": "nc_dhhs_mhpc_sanction",
                "source_url": NC_MHPC_URL,
            }
            sanctions_for_fac.append(cit)
            citations.append(cit)

        licenses.append({
            "license_key": lkey,
            "state": "NC",
            "license_number": lic_no,
            "agency": STATE_AGENCY_MAP["NC"],
            "facility_name": fac_name,
            "licensee_name": clean_ws(r0.get("licensee")),
            "program_type": f"{factype} ({agecode}): {services[:140]}",
            "status": sanctions_for_fac[0]["enforcement_action"] if sanctions_for_fac else "Licensed",
            "address_full": addr_full,
            "street": street,
            "city": city,
            "zip_code": zip5,
            "county": county,
            "phone": clean_ws(r0.get("facphone")),
            "executive_director": "",
            "bed_capacity": parse_int_or_none(r0.get("beds")),
            "license_exp_date": parse_iso_date(r0.get("expires")),
            "report_count": len(sanctions_for_fac),
            "citation_count": len(sanctions_for_fac),
            "severe_citation_count": sum(1 for c in sanctions_for_fac if c["is_severe"]),
            "source_dataset": "nc_dhhs_mhpc",
            "source_url": NC_MHPC_URL,
        })

    return licenses, citations


def harvest_ny_open_data(client: httpx.Client) -> list[dict[str, Any]]:
    """Fetch official NY OMH Residential/Inpatient programs + NY OCFS Juvenile Justice facilities."""
    licenses: list[dict[str, Any]] = []

    # 1. NY OMH Local Mental Health Programs (Residential & Inpatient)
    offset = 0
    limit = 2000
    seen_omh: set[str] = set()
    while True:
        r = client.get(
            NY_OMH_URL,
            params={
                "$where": "program_category_description in ('Residential','Inpatient')",
                "$limit": limit,
                "$offset": offset,
            },
            timeout=30.0,
        )
        r.raise_for_status()
        batch = r.json()
        if not batch:
            break
        for row in batch:
            pops = clean_ws(row.get("populations_served"))
            ptype = clean_ws(row.get("program_type_description"))
            psub = clean_ws(row.get("program_subcategory_description"))
            cat = clean_ws(row.get("program_category_description"))
            # Filter to child/adolescent/youth programs OR Residential Treatment Facility / Children's Residence
            is_youth = any(w in (pops + " " + ptype + " " + psub).lower() for w in (
                "child", "adolescent", "youth", "rtf", "residential treatment facility",
            ))
            if not is_youth:
                continue
            fcode = clean_ws(row.get("facility_code"))
            pcode = clean_ws(row.get("program_code"))
            acode = clean_ws(row.get("agency_code"))
            uid = f"{acode}-{fcode}-{pcode}"
            if uid in seen_omh:
                continue
            seen_omh.add(uid)
            street = clean_ws(row.get("program_address_1"))
            city = clean_ws(row.get("program_city"))
            zip5 = norm_zip(row.get("program_zip"))
            addr_full = ", ".join(p for p in (street, city, f"NY {zip5}".strip()) if p)
            fname = clean_ws(row.get("program_name")) or clean_ws(row.get("facility_name"))
            fac_parent = clean_ws(row.get("facility_name"))
            if fac_parent and fac_parent.lower() not in fname.lower():
                fname = f"{fac_parent} - {fname}"
            licenses.append({
                "license_key": f"NY:omh:{uid}",
                "state": "NY",
                "license_number": uid,
                "agency": "New York State Office of Mental Health (OMH)",
                "facility_name": fname,
                "licensee_name": clean_ws(row.get("agency_name")) or clean_ws(row.get("sponsor_name")),
                "program_type": f"{cat} - {ptype}" + (f" ({pops})" if pops else ""),
                "status": "Active",
                "address_full": addr_full,
                "street": street,
                "city": city,
                "zip_code": zip5,
                "county": clean_ws(row.get("program_county")),
                "phone": clean_ws(row.get("program_phone") or row.get("agency_phone")),
                "executive_director": "",
                "bed_capacity": None,
                "license_exp_date": "",
                "report_count": 0,
                "citation_count": 0,
                "severe_citation_count": 0,
                "source_dataset": "ny_omh_socrata",
                "source_url": "https://data.ny.gov/d/6nvr-tbv8",
            })
        if len(batch) < limit:
            break
        offset += limit

    # 2. NY OCFS Residential Juvenile Justice Facilities
    r2 = client.get(NY_OCFS_URL, params={"$limit": 500}, timeout=30.0)
    r2.raise_for_status()
    for idx, row in enumerate(r2.json()):
        fname = clean_ws(row.get("facility"))
        if not fname:
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", fname.lower()).strip("-")[:48]
        street = clean_ws(row.get("address"))
        city = clean_ws(row.get("city"))
        zip5 = norm_zip(row.get("zip"))
        addr_full = ", ".join(p for p in (street, city, f"NY {zip5}".strip()) if p)
        licenses.append({
            "license_key": f"NY:ocfs:{slug}-{idx}",
            "state": "NY",
            "license_number": f"OCFS-{slug}",
            "agency": "New York State Office of Children and Family Services (OCFS)",
            "facility_name": fname,
            "licensee_name": "New York State OCFS",
            "program_type": f"Residential Juvenile Justice ({clean_ws(row.get('security'))})",
            "status": "Active",
            "address_full": addr_full,
            "street": street,
            "city": city,
            "zip_code": zip5,
            "county": clean_ws(row.get("county")),
            "phone": clean_ws(row.get("phone")),
            "executive_director": "",
            "bed_capacity": None,
            "license_exp_date": "",
            "report_count": 0,
            "citation_count": 0,
            "severe_citation_count": 0,
            "source_dataset": "ny_ocfs_socrata",
            "source_url": "https://data.ny.gov/d/jn2j-7x6a",
        })

    return licenses


# ---------------------------------------------------------------------------
# Strict Facility-to-License Matcher (Zero Generic / Suite / City Collisions)
# ---------------------------------------------------------------------------


def build_facility_matches(
    facilities: list[dict[str, Any]],
    licenses: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Strictly link facilities.json entries to state licenses within the same state."""
    facs_by_state: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in facilities:
        st = clean_ws(f.get("st")).upper()
        if not st or st in EXCLUDED_STATES:
            continue
        street, parsed_city, zip5, _ = parse_address_parts(f.get("a", ""), st)
        city = clean_ws(f.get("c")) or parsed_city
        # Only trust street address when precision is 'address' or street starts with house number
        hnum, scode, unit = norm_street_and_unit(street) if f.get("p") == "address" or re.match(r"^\d+\s+", street) else ("", "", "")
        primary_vars = extract_name_variants(f.get("n", ""))
        aka_vars: list[str] = []
        for a in f.get("aka") or []:
            aka_vars.extend(extract_name_variants(a))
        aka_vars = [v for v in dict.fromkeys(aka_vars) if v not in primary_vars]
        facs_by_state[st].append({
            "raw": f,
            "id": int(f["id"]),
            "name": clean_ws(f.get("n")),
            "state": st,
            "city_n": norm_city(city),
            "zip5": zip5,
            "hnum": hnum,
            "scode": scode,
            "unit": unit,
            "primary_vars": primary_vars,
            "aka_vars": aka_vars,
            "all_vars": primary_vars + aka_vars,
        })

    # Pre-index facilities per state for fast & exact candidate lookup
    idx_street_city: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    idx_street_zip: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    idx_name_city: dict[tuple[str, str, str], list[tuple[dict[str, Any], bool]]] = defaultdict(list)
    idx_name_state: dict[tuple[str, str], list[tuple[dict[str, Any], bool]]] = defaultdict(list)

    for st, flist in facs_by_state.items():
        for fi in flist:
            if fi["scode"] and fi["city_n"]:
                idx_street_city[(st, fi["scode"], fi["city_n"])].append(fi)
            if fi["scode"] and fi["zip5"]:
                idx_street_zip[(st, fi["scode"], fi["zip5"])].append(fi)
            for v in fi["primary_vars"]:
                if fi["city_n"]:
                    idx_name_city[(st, v, fi["city_n"])].append((fi, False))
                idx_name_state[(st, v)].append((fi, False))
            for v in fi["aka_vars"]:
                if fi["city_n"]:
                    idx_name_city[(st, v, fi["city_n"])].append((fi, True))
                idx_name_state[(st, v)].append((fi, True))

    # Count how many licenses share the same street+city (detect shared multi-cottage campuses like 2 Compton Dr)
    lic_street_counts: Counter[tuple[str, str, str]] = Counter()
    for lic in licenses:
        _, ls, _ = norm_street_and_unit(lic.get("street", ""))
        lc = norm_city(lic.get("city", ""))
        if ls and lc:
            lic_street_counts[(lic["state"], ls, lc)] += 1

    best_matches: dict[tuple[int, str], dict[str, Any]] = {}

    def record_match(
        fi: dict[str, Any],
        lic: dict[str, Any],
        tier: str,
        score: float,
        reason: str,
    ) -> None:
        key = (fi["id"], lic["license_key"])
        prev = best_matches.get(key)
        if prev is None or score > prev["match_score"]:
            best_matches[key] = {
                "facility_id": fi["id"],
                "facility_name": fi["name"],
                "state": lic["state"],
                "license_key": lic["license_key"],
                "license_number": lic["license_number"],
                "licensed_facility_name": lic["facility_name"],
                "match_tier": tier,
                "match_score": round(score, 4),
                "match_reason": reason,
                "source_dataset": lic["source_dataset"],
            }

    for lic in licenses:
        st = lic["state"]
        if st not in facs_by_state:
            continue
        l_city_n = norm_city(lic.get("city", ""))
        l_zip5 = norm_zip(lic.get("zip_code", ""))
        l_hnum, l_scode, l_unit = norm_street_and_unit(lic.get("street", ""))
        l_vars = extract_name_variants(lic.get("facility_name", ""))
        l_name_full = norm_name_full(lic.get("facility_name", ""))
        l_dtoks = set(distinctive_tokens(l_name_full))

        matched_for_lic: set[int] = set()

        # Tier 1: Exact street + city (or exact street + zip5), with strict unit/suite guard
        if l_scode:
            cand_sc = list(idx_street_city.get((st, l_scode, l_city_n), [])) if l_city_n else []
            cand_sz = list(idx_street_zip.get((st, l_scode, l_zip5), [])) if l_zip5 else []
            seen_ids: set[int] = set()
            for fi, tier_name, sc in (
                [(x, "exact_street_city", 0.99) for x in cand_sc]
                + [(x, "exact_street_zip", 0.97) for x in cand_sz]
            ):
                if fi["id"] in seen_ids:
                    continue
                seen_ids.add(fi["id"])
                # Suite/unit collision guard
                if fi["unit"] and l_unit and fi["unit"] != l_unit:
                    continue
                # If both have cities and they conflict, reject zip-only street match
                if tier_name == "exact_street_zip" and fi["city_n"] and l_city_n and fi["city_n"] != l_city_n:
                    continue
                # Check name similarity or shared distinctive token to guard multi-tenant office parks
                f_dtoks = set(distinctive_tokens(" ".join(fi["all_vars"])))
                name_sim = max(
                    (difflib.SequenceMatcher(None, lv, fv).ratio() for lv in l_vars for fv in fi["all_vars"]),
                    default=0.0,
                )
                shared_tok = bool(l_dtoks & f_dtoks)
                # Multi-tenant suite check: if either side has a suite/unit number and names are completely unrelated, reject
                if (fi["unit"] or l_unit) and not shared_tok and name_sim < 0.55:
                    continue
                # Shared-campus guard: if >1 license OR >1 map facility shares this exact street+city, require name overlap
                shared_campus = (
                    (l_city_n and lic_street_counts[(st, l_scode, l_city_n)] > 1)
                    or (l_city_n and len(idx_street_city.get((st, l_scode, l_city_n), [])) > 1)
                )
                if shared_campus and not shared_tok and name_sim < 0.45:
                    continue
                # Campus conflict check at same street
                if has_campus_conflict(l_name_full, norm_name_full(fi["name"])) and not shared_tok:
                    continue
                score = sc if (shared_tok or name_sim >= 0.65) else sc - 0.04
                record_match(
                    fi,
                    lic,
                    tier_name,
                    score,
                    f"{tier_name}: {l_scode} ({l_city_n or l_zip5}); name_sim={name_sim:.2f}",
                )
                matched_for_lic.add(fi["id"])

        # Tier 2: Exact normalized name + city (primary or AKA)
        if l_city_n:
            for lv in l_vars:
                # Reject pure generic phrases like "GROUP HOME" or "RESIDENTIAL TREATMENT"
                if not distinctive_tokens(lv):
                    continue
                for fi, is_aka in idx_name_city.get((st, lv, l_city_n), []):
                    if fi["id"] in matched_for_lic:
                        continue
                    if has_campus_conflict(l_name_full, norm_name_full(fi["name"])):
                        continue
                    # HARD street-conflict guard: different house numbers in same city = different physical campuses
                    if fi["hnum"] and l_hnum and fi["hnum"] != l_hnum:
                        continue
                    tier = "aka_name_city" if is_aka else "exact_name_city"
                    score = 0.92 if is_aka else 0.95
                    record_match(fi, lic, tier, score, f"{tier}: '{lv}' in {l_city_n}")
                    matched_for_lic.add(fi["id"])

        # Tier 3: Exact distinctive name + state ONLY when city is missing on at least one side
        # (never override conflicting cities or conflicting street numbers!)
        for lv in l_vars:
            if not is_safe_statewide_name(lv):
                continue
            for fi, is_aka in idx_name_state.get((st, lv), []):
                if fi["id"] in matched_for_lic:
                    continue
                if fi["city_n"] and l_city_n and fi["city_n"] != l_city_n:
                    continue
                if fi["hnum"] and l_hnum and fi["hnum"] != l_hnum:
                    continue
                if has_campus_conflict(l_name_full, norm_name_full(fi["name"])):
                    continue
                tier = "aka_name_state" if is_aka else "exact_name_state"
                score = 0.87 if is_aka else 0.90
                record_match(fi, lic, tier, score, f"{tier}: '{lv}' (city missing on one side)")
                matched_for_lic.add(fi["id"])

        # Tier 4: High-similarity fuzzy name within the EXACT SAME CITY (or same ZIP5)
        if l_city_n or l_zip5:
            for fi in facs_by_state[st]:
                if fi["id"] in matched_for_lic:
                    continue
                same_city = bool(l_city_n and fi["city_n"] and l_city_n == fi["city_n"])
                same_zip = bool(l_zip5 and fi["zip5"] and l_zip5 == fi["zip5"])
                if not same_city:
                    # Allow same_zip only if cities do not conflict OR both are rural/adjacent same-ZIP towns (e.g. Erda/Tooele 84074)
                    if not same_zip:
                        continue
                # HARD street-conflict guard: different numeric street addresses = different campuses
                if fi["hnum"] and l_hnum and fi["hnum"] != l_hnum:
                    continue
                if has_campus_conflict(l_name_full, norm_name_full(fi["name"])):
                    continue
                best_sim = 0.0
                best_pair = ("", "")
                for lv in l_vars:
                    ld = set(distinctive_tokens(lv))
                    if not ld:
                        continue
                    for fv in fi["all_vars"]:
                        fd = set(distinctive_tokens(fv))
                        if not fd:
                            continue
                        shared = ld & fd
                        if not shared:
                            continue
                        # Prevent sibling DBAs under same operator (e.g. "YHA Bridges Academy" vs "YHA Lakeside Academy")
                        union = ld | fd
                        jaccard = len(shared) / len(union)
                        # Check if both sides have conflicting specific non-shared distinctive tokens
                        l_only = {t for t in (ld - fd) if t not in CHAIN_TOKENS and len(t) >= 3}
                        f_only = {t for t in (fd - ld) if t not in CHAIN_TOKENS and len(t) >= 3}
                        if l_only and f_only and jaccard < 0.75:
                            continue
                        non_ambig_shared = [t for t in shared if t not in AMBIGUOUS_SINGLE_WORDS and t not in CHAIN_TOKENS]
                        sim = difflib.SequenceMatcher(None, lv, fv).ratio()
                        min_req = 0.86 if non_ambig_shared else 0.92
                        if sim >= min_req and sim > best_sim:
                            best_sim = sim
                            best_pair = (lv, fv)
                if best_sim >= 0.86:
                    record_match(
                        fi,
                        lic,
                        "high_fuzzy_city",
                        min(0.89, best_sim * 0.95),
                        f"high_fuzzy_city ({l_city_n or l_zip5}): '{best_pair[0]}' ~ '{best_pair[1]}' ({best_sim:.2f})",
                    )
                    matched_for_lic.add(fi["id"])

    return sorted(best_matches.values(), key=lambda x: (x["state"], x["facility_id"], -x["match_score"], x["license_key"]))


# ---------------------------------------------------------------------------
# Main Pipeline
# ---------------------------------------------------------------------------


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        for row in rows:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")


def build_bucket_summary(
    bucket: str,
    licenses: list[dict[str, Any]],
    matches: list[dict[str, Any]],
    citations: list[dict[str, Any]],
    facilities: list[dict[str, Any]],
    report_counts_by_state: Counter[str],
    portal_status: list[dict[str, Any]],
    kop_manifest_meta: dict[str, Any],
) -> dict[str, Any]:
    states_present = sorted({x["state"] for x in licenses} | {x["state"] for x in citations})
    fac_by_id = {int(f["id"]): f for f in facilities}
    matched_fac_ids = {m["facility_id"] for m in matches}
    matched_with_deaths = [fid for fid in matched_fac_ids if fac_by_id.get(fid, {}).get("d")]
    total_deaths_linked = sum(int(fac_by_id[fid].get("d") or 0) for fid in matched_with_deaths)

    lic_with_cits = {c["license_key"] for c in citations}
    matched_lic_keys = {m["license_key"] for m in matches}
    matched_facs_with_cits = {
        m["facility_id"] for m in matches if m["license_key"] in lic_with_cits
    }

    flag_counts: Counter[str] = Counter()
    for c in citations:
        for fl in c.get("category_flags") or []:
            flag_counts[fl] += 1

    per_state: dict[str, dict[str, Any]] = {}
    for st in states_present:
        st_lics = [x for x in licenses if x["state"] == st]
        st_matches = [x for x in matches if x["state"] == st]
        st_cits = [x for x in citations if x["state"] == st]
        st_matched_fids = {m["facility_id"] for m in st_matches}
        st_facs_total = sum(1 for f in facilities if clean_ws(f.get("st")).upper() == st)
        st_death_fids = [fid for fid in st_matched_fids if fac_by_id.get(fid, {}).get("d")]
        st_cits_on_matched = sum(1 for c in st_cits if c["license_key"] in matched_lic_keys)
        st_severe_cits = sum(1 for c in st_cits if c["is_severe"])
        st_flags = Counter(fl for c in st_cits for fl in (c.get("category_flags") or []))
        per_state[st] = {
            "facilities_in_map": st_facs_total,
            "licenses_harvested": len(st_lics),
            "inspection_reports_processed": int(report_counts_by_state.get(st, 0)),
            "citations_extracted": len(st_cits),
            "severe_citations": st_severe_cits,
            "matched_facilities": len(st_matched_fids),
            "matched_facilities_with_citations": len({m["facility_id"] for m in st_matches if m["license_key"] in lic_with_cits}),
            "matched_facility_links": len(st_matches),
            "matched_death_facilities": len(st_death_fids),
            "citations_on_matched_facilities": st_cits_on_matched,
            "sources": sorted({x["source_dataset"] for x in st_lics} | {c["source_dataset"] for c in st_cits}),
            "category_flags": dict(sorted(st_flags.items())),
        }

    return {
        "bucket": bucket,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "sources": {
            "kop_open_data": kop_manifest_meta,
            "nc_dhhs_mhpc": NC_MHPC_URL if bucket == "other" else None,
            "ny_omh_socrata": "https://data.ny.gov/d/6nvr-tbv8" if bucket == "other" else None,
            "ny_ocfs_socrata": "https://data.ny.gov/d/jn2j-7x6a" if bucket == "other" else None,
        },
        "totals": {
            "states": len(states_present),
            "licenses": len(licenses),
            "inspection_reports_processed": sum(report_counts_by_state.get(st, 0) for st in states_present),
            "citations": len(citations),
            "severe_citations": sum(1 for c in citations if c["is_severe"]),
            "facility_match_links": len(matches),
            "unique_matched_facilities": len(matched_fac_ids),
            "matched_facilities_with_citations": len(matched_facs_with_cits),
            "matched_death_facilities": len(matched_with_deaths),
            "matched_student_deaths": total_deaths_linked,
            "match_tiers": dict(Counter(m["match_tier"] for m in matches)),
            "citation_sources": dict(Counter(c["source_dataset"] for c in citations)),
            "category_flags": dict(sorted(flag_counts.items())),
        },
        "per_state": per_state,
        "portal_status": [
            p for p in portal_status
            if (bucket == "ut" and p["state"] in ("UT", "US"))
            or (bucket == "other" and p["state"] != "UT")
        ],
    }


def run_pipeline(facilities_path: Path, out_root: Path, skip_portal_probe: bool = False) -> None:
    t0 = time.time()
    print(f"[info] Loading facilities from {facilities_path}")
    with facilities_path.open("r", encoding="utf-8") as fh:
        facilities: list[dict[str, Any]] = json.load(fh)["facilities"]
    print(f"[info] Loaded {len(facilities)} facilities")

    with httpx.Client(
        follow_redirects=True,
        timeout=httpx.Timeout(connect=15.0, read=180.0, write=30.0, pool=30.0),
        headers={"User-Agent": USER_AGENT},
    ) as client:
        # 1. Official portal availability audit (strictly read-only, no bypass)
        if skip_portal_probe:
            portal_status: list[dict[str, Any]] = []
        else:
            print("[info] Auditing live official state portal availability...")
            portal_status = probe_state_portals(client)
            for p in portal_status:
                print(f"  portal {p['state']:2s} {p['portal_id']:16s} -> {p['access_status']} (HTTP {p.get('http_status')})")

        # 2. Fetch KOP Open Data manifest, inspection-facilities, and severe-findings
        print("[info] Fetching Kids Over Profits Open Data manifest, facilities, and severe findings...")
        manifest = client.get(f"{KOP_BASE}manifest.json", timeout=30.0).json()
        kop_meta = {
            "url": f"{KOP_BASE}manifest.json",
            "generated_at": manifest.get("generated_at"),
            "license": manifest.get("license"),
            "license_url": manifest.get("license_url"),
        }
        kop_facs_raw = client.get(f"{KOP_BASE}inspection-facilities.json", timeout=60.0).json()
        kop_sf_raw = client.get(f"{KOP_BASE}severe-findings.json", timeout=60.0).json()

        # Build license map for non-CA/TX states from KOP inspection-facilities
        licenses_by_key: dict[str, dict[str, Any]] = {}
        kop_id_to_lkey: dict[int, str] = {}
        kop_name_to_lkey: dict[tuple[str, str], str] = {}

        for kf in kop_facs_raw:
            st = clean_ws(kf.get("state")).upper()
            if not st or st in EXCLUDED_STATES:
                continue
            kid = int(kf["id"])
            lkey = f"{st}:kop:{kid}"
            street, city, zip5, county = parse_address_parts(kf.get("full_address") or "", st)
            lic_no = clean_ws(kf.get("program_name"))
            lic_rec = {
                "license_key": lkey,
                "state": st,
                "license_number": lic_no,
                "agency": STATE_AGENCY_MAP.get(st, f"{st} State Licensing Agency"),
                "facility_name": clean_ws(kf.get("facility_name")),
                "licensee_name": "",
                "program_type": clean_ws(kf.get("program_category")),
                "status": clean_ws(kf.get("action")),
                "address_full": clean_ws(kf.get("full_address")),
                "street": street,
                "city": city,
                "zip_code": zip5,
                "county": county,
                "phone": clean_ws(kf.get("phone")),
                "executive_director": clean_ws(kf.get("executive_director")),
                "bed_capacity": parse_int_or_none(kf.get("bed_capacity")),
                "license_exp_date": parse_iso_date(kf.get("license_exp_date")),
                "report_count": 0,
                "citation_count": 0,
                "severe_citation_count": 0,
                "source_dataset": "kop_open_data",
                "source_url": f"{KOP_BASE}inspection-facilities.json",
            }
            licenses_by_key[lkey] = lic_rec
            kop_id_to_lkey[kid] = lkey
            nfull = norm_name_full(lic_rec["facility_name"])
            if nfull:
                kop_name_to_lkey[(st, nfull)] = lkey

        print(f"[info] Loaded {len(licenses_by_key)} non-CA/TX KOP inspection-facility licenses")

        # 3. Stream KOP inspection-reports-full-text.jsonl.gz in memory (ZERO raw dump on disk)
        print("[info] Streaming inspection-reports-full-text.jsonl.gz in memory...")
        all_citations: list[dict[str, Any]] = []
        report_counts_by_state: Counter[str] = Counter()
        streamed_total = 0
        kept_reports = 0

        with client.stream("GET", f"{KOP_BASE}inspection-reports-full-text.jsonl.gz") as resp:
            resp.raise_for_status()
            for line in iter_multigzip_lines(resp.iter_bytes(131072)):
                streamed_total += 1
                obj = json.loads(line)
                st = clean_ws(obj.get("state")).upper()
                if not st or st in EXCLUDED_STATES:
                    continue
                kept_reports += 1
                report_counts_by_state[st] += 1

                kfid = obj.get("facility_id")
                lkey = kop_id_to_lkey.get(int(kfid)) if kfid is not None else None
                if lkey is None:
                    # Synthesize license entry if report references a facility_id absent from inspection-facilities
                    lkey = f"{st}:kop:{kfid or obj.get('id')}"
                    if lkey not in licenses_by_key:
                        licenses_by_key[lkey] = {
                            "license_key": lkey,
                            "state": st,
                            "license_number": "",
                            "agency": STATE_AGENCY_MAP.get(st, f"{st} State Licensing Agency"),
                            "facility_name": clean_ws(obj.get("facility_name")),
                            "licensee_name": "",
                            "program_type": "",
                            "status": "",
                            "address_full": "",
                            "street": "",
                            "city": "",
                            "zip_code": "",
                            "county": "",
                            "phone": "",
                            "executive_director": "",
                            "bed_capacity": None,
                            "license_exp_date": "",
                            "report_count": 0,
                            "citation_count": 0,
                            "severe_citation_count": 0,
                            "source_dataset": "kop_open_data",
                            "source_url": f"{KOP_BASE}inspection-reports-full-text.jsonl.gz",
                        }
                        if kfid is not None:
                            kop_id_to_lkey[int(kfid)] = lkey

                lic_rec = licenses_by_key[lkey]
                lic_rec["report_count"] += 1

                # Enrich missing licensee_name / source_url from report fields when available
                flds = obj.get("fields") or {}
                if isinstance(flds, dict):
                    if not lic_rec["licensee_name"]:
                        lic_rec["licensee_name"] = clean_ws(
                            flds.get("licensee") or flds.get("agency_name") or ""
                        )[:160]
                    if not lic_rec["executive_director"]:
                        lic_rec["executive_director"] = clean_ws(
                            flds.get("chief_administrator") or flds.get("executive_director") or flds.get("administrator") or ""
                        )[:120]
                    if lic_rec["source_url"].startswith(KOP_BASE):
                        ru = clean_ws(obj.get("report_url") or flds.get("source_page") or "")
                        if ru.startswith("http"):
                            lic_rec["source_url"] = ru

                cits = extract_citations_from_report(obj, lkey, lic_rec["license_number"])
                if cits:
                    all_citations.extend(cits)
                    lic_rec["citation_count"] += len(cits)
                    lic_rec["severe_citation_count"] += sum(1 for c in cits if c["is_severe"])

        print(
            f"[info] Streamed {streamed_total} total KOP reports; processed {kept_reports} non-CA/TX reports -> "
            f"{len(all_citations)} extracted citations in {time.time() - t0:.1f}s"
        )

        # 4. Ingest KOP reviewed severe-findings.json (non-CA/TX)
        sf_added = 0
        for sf in kop_sf_raw:
            st = clean_ws(sf.get("state")).upper()
            if not st or st in EXCLUDED_STATES:
                continue
            sf_id = sf.get("id")
            fname = clean_ws(sf.get("facility_name"))
            nfull = norm_name_full(fname)
            lkey = kop_name_to_lkey.get((st, nfull))
            if lkey is None:
                # Try fuzzy match to existing KOP license in same state before synthesizing
                best_k = None
                best_r = 0.0
                for (lst, lname), lk in kop_name_to_lkey.items():
                    if lst != st:
                        continue
                    ratio = difflib.SequenceMatcher(None, nfull, lname).ratio()
                    if ratio > best_r:
                        best_r = ratio
                        best_k = lk
                if best_k and best_r >= 0.90:
                    lkey = best_k
                else:
                    lkey = f"{st}:kop_sf:{sf_id}"
                    if lkey not in licenses_by_key:
                        licenses_by_key[lkey] = {
                            "license_key": lkey,
                            "state": st,
                            "license_number": "",
                            "agency": STATE_AGENCY_MAP.get(st, f"{st} State Licensing Agency"),
                            "facility_name": fname,
                            "licensee_name": "",
                            "program_type": "",
                            "status": "",
                            "address_full": "",
                            "street": "",
                            "city": "",
                            "zip_code": "",
                            "county": "",
                            "phone": "",
                            "executive_director": "",
                            "bed_capacity": None,
                            "license_exp_date": "",
                            "report_count": 0,
                            "citation_count": 0,
                            "severe_citation_count": 0,
                            "source_dataset": "kop_severe_finding",
                            "source_url": f"{KOP_BASE}severe-findings.json",
                        }
            lic_rec = licenses_by_key[lkey]
            harms = [clean_ws(h) for h in (sf.get("kinds_of_harm") or []) if clean_ws(h)]
            excerpt = clean_ws(sf.get("excerpt"))
            std = clean_ws(sf.get("standard"))
            slabel = clean_ws(sf.get("state_label"))
            flags = extract_flags(f"{std} {slabel} {excerpt}", harms)
            cit = {
                "citation_id": f"{st}:kop_sf:{sf_id}",
                "license_key": lkey,
                "state": st,
                "license_number": lic_rec["license_number"],
                "facility_name": fname,
                "report_id": f"kop-sf-{sf_id}",
                "inspection_date": parse_iso_date(sf.get("finding_date") or sf.get("report_date")),
                "inspection_type": slabel or "Severe Finding",
                "citation_code": std[:160],
                "citation_title": "; ".join(harms)[:240],
                "violation_description": truncate(excerpt, 2400),
                "severity": "Severe Finding",
                "enforcement_action": slabel[:120],
                "fine_amount": None,
                "correction_status": clean_ws(sf.get("corrected_on_site")),
                "correction_date": "",
                "category_flags": flags,
                "is_severe": True,
                "source_dataset": "kop_severe_finding",
                "source_url": clean_ws(sf.get("report_url")) or f"{KOP_BASE}severe-findings.json",
            }
            all_citations.append(cit)
            lic_rec["citation_count"] += 1
            lic_rec["severe_citation_count"] += 1
            sf_added += 1
        print(f"[info] Added {sf_added} non-CA/TX KOP reviewed severe findings")

        # 5. Direct official NC DHHS DHSR MHLCS licensing & sanction feed
        print("[info] Harvesting direct official NC DHHS DHSR MHLCS feed...")
        nc_facs = [f for f in facilities if clean_ws(f.get("st")).upper() == "NC"]
        nc_lics, nc_sancs = harvest_nc_dhhs_mhpc(client, nc_facs)
        for lr in nc_lics:
            licenses_by_key[lr["license_key"]] = lr
        all_citations.extend(nc_sancs)
        report_counts_by_state["NC"] += len(nc_sancs)
        print(f"[info] NC DHHS direct: {len(nc_lics)} youth/matched licenses, {len(nc_sancs)} official sanctions")

        # 6. Direct official NY OMH & OCFS Socrata Open Data feeds
        print("[info] Harvesting direct official NY OMH & OCFS Open Data...")
        ny_lics = harvest_ny_open_data(client)
        for lr in ny_lics:
            licenses_by_key[lr["license_key"]] = lr
        print(f"[info] NY Socrata direct: {len(ny_lics)} youth residential/inpatient licenses")

    # 7. Match licenses strictly against facilities.json
    all_licenses = sorted(licenses_by_key.values(), key=lambda x: (x["state"], x["license_key"]))
    print(f"[info] Matching {len(all_licenses)} state licenses against facilities.json...")
    all_matches = build_facility_matches(facilities, all_licenses)
    print(f"[info] Produced {len(all_matches)} strict facility-to-license matches")

    # 8. Split into data/inspections/ut/ and data/inspections/other/
    for bucket, pred in (
        ("ut", lambda st: st == "UT"),
        ("other", lambda st: st != "UT" and st not in EXCLUDED_STATES),
    ):
        b_dir = out_root / bucket
        b_lics = [x for x in all_licenses if pred(x["state"])]
        b_matches = [x for x in all_matches if pred(x["state"])]
        b_cits = [x for x in all_citations if pred(x["state"])]
        b_summary = build_bucket_summary(
            bucket=bucket,
            licenses=b_lics,
            matches=b_matches,
            citations=b_cits,
            facilities=facilities,
            report_counts_by_state=report_counts_by_state,
            portal_status=portal_status,
            kop_manifest_meta=kop_meta,
        )
        write_jsonl(b_dir / "licenses.jsonl", b_lics)
        write_jsonl(b_dir / "facility_matches.jsonl", b_matches)
        write_jsonl(b_dir / "citations.jsonl", b_cits)
        with (b_dir / "summary.json").open("w", encoding="utf-8") as fh:
            json.dump(b_summary, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        t = b_summary["totals"]
        print(
            f"[done:{bucket}] states={t['states']} licenses={t['licenses']} "
            f"reports={t['inspection_reports_processed']} citations={t['citations']} "
            f"severe={t['severe_citations']} matched_facilities={t['unique_matched_facilities']} "
            f"matched_death_facs={t['matched_death_facilities']} ({t['matched_student_deaths']} deaths)"
        )

    print(f"[info] Completed full pipeline in {time.time() - t0:.1f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Harvest UT and non-CA/TX state licensing inspections & citations.")
    parser.add_argument("--facilities", type=Path, default=DEFAULT_FACILITIES_PATH)
    parser.add_argument("--out-root", type=Path, default=DEFAULT_OUT_ROOT)
    parser.add_argument("--skip-portal-probe", action="store_true")
    args = parser.parse_args()
    run_pipeline(args.facilities, args.out_root, skip_portal_probe=args.skip_portal_probe)


if __name__ == "__main__":
    main()
