#!/usr/bin/env python3
# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""Harvest IRS Form 990 records (EO BMF + ProPublica API v2 + IRS XML e-files)
for nonprofit youth residential facilities and operators in facilities.json
(plus optional supplemental legal names from NPPES matches).

Resource-safe for low-disk / low-RAM hosts:
- Streams IRS EO BMF and IRS XML index CSVs directly in memory (zero bulk dumps on disk).
- Fetches individual IRS Form 990 XMLs in memory from GivingTuesday S3 (with
  IRS HTTP Range single-entry ZIP fallback), caching only compact parsed JSON.
- All network calls are politely rate-limited, retried with backoff, and resumable
  via JSONL caches under data/irs990/cache/.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import difflib
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import httpx
from lxml import etree

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_FACILITIES = Path(
    "/home/mnky9800n/repos/mnky9800n.github.io/troubled-teens-map/data/facilities.json"
)
DEFAULT_NPPES_MATCHES = REPO_ROOT / "data" / "nppes" / "facility_nppes_matches.jsonl"
DEFAULT_NPPES_ORGS = REPO_ROOT / "data" / "nppes" / "nppes_orgs.jsonl"
DEFAULT_OUT_DIR = REPO_ROOT / "data" / "irs990"

USER_AGENT = "RainyCityLabsResearch/1.0 (https://rainycitylabs.org; investigative public records)"
PP_SEARCH_URL = "https://projects.propublica.org/nonprofits/api/v2/search.json"
PP_ORG_URL = "https://projects.propublica.org/nonprofits/api/v2/organizations/{ein}.json"
EO_BMF_URLS = [f"https://www.irs.gov/pub/irs-soi/eo{i}.csv" for i in (1, 2, 3, 4)]
IRS_INDEX_YEARS = (2026, 2025, 2024, 2023, 2022, 2021)
IRS_INDEX_URL = "https://apps.irs.gov/pub/epostcard/990/xml/{year}/index_{year}.csv"
IRS_ZIP_URL = "https://apps.irs.gov/pub/epostcard/990/xml/{year}/{batch_id}.zip"
GT_XML_URL = "https://gt990datalake-rawdata.s3.amazonaws.com/EfileData/XmlFiles/{object_id}_public.xml"

# Verified nonprofit operators whose legal IRS name differs from facilities.json `op`
# or whose headquarters sits in another state.
VERIFIED_OPERATOR_EINS: dict[str, tuple[str, str]] = {
    "devereux advanced behavioral health": ("231390618", "Devereux Foundation"),
    "eckerd connects": ("592551416", "Eckerd Youth Alternatives Inc"),
    "justice resource institute": ("042526357", "Justice Resource Institute Inc"),
    "perseus house": ("237123683", "Perseus House Inc"),
    "trillium family services": ("930386966", "Trillium Family Services Inc"),
    "j bar j youth services": ("930677650", "J Bar J Youth Services Inc"),
    "childrens home of northern kentucky": ("237068704", "Childrens Home Of Northern Kentucky Inc"),
    "mercy multiplied": ("720973419", "Mercy Multiplied America Inc"),
    "elk mountain academy": ("820478366", "Elk Mountain Academy"),
}

# Known for-profit chains, private-equity operators, or government agencies:
# never match their `op` string to an unrelated charity via operator_name_match.
FOR_PROFIT_OR_GOV_OPERATORS: set[str] = {
    "universal health services uhs",
    "universal health services",
    "psychiatric solutions",
    "newport healthcare",
    "aspen education group",
    "rite of passage",
    "sequel tsi",
    "world wide association of specialty programs and schools wwasps",
    "youth opportunity investments",
    "family help and wellness",
    "three springs",
    "embark behavioral health",
    "evolve adolescent behavioral health",
    "acadia healthcare",
    "brown schools",
    "g4s youth services",
    "ramsay youth services",
    "youth services international",
    "straight",
    "roloff homes",
    "truecore behavioral solutions",
    "wayne halfway house",
    "cedu",
    "ascent companies",
    "innerchange",
    "charter behavioral health systems",
    "certs group",
    "altior healthcare",
    "eosis",
    "vivant behavioral health",
    "nevada division of child and family services",
    "brighter path alabama",
    "correctional services corporation",
    "kids centers of america",
    "centers for adolescent recovery and education care",
    "three points center",
    "spectrum care academy",
    "magellan health services",
    "swis purchase",
    "k and b health",
    "kc 1",
    "connecticut department of children and families",
    "fresh start youth center",
    "youth health associates",
    "dallas county juvenile department",
    "treanor consulting",
    "successful dreams",
    "clearview horizon",
    "willow grove",
    "pathway of madison county",
    "abraxas youth and family services",
    "geo group",
}

US_STATE_NAMES = {
    "alabama", "alaska", "arizona", "arkansas", "california", "colorado",
    "connecticut", "delaware", "florida", "georgia", "hawaii", "idaho",
    "illinois", "indiana", "iowa", "kansas", "kentucky", "louisiana",
    "maine", "maryland", "massachusetts", "michigan", "minnesota",
    "mississippi", "missouri", "montana", "nebraska", "nevada",
    "new", "hampshire", "jersey", "mexico", "york", "north", "carolina",
    "dakota", "ohio", "oklahoma", "oregon", "pennsylvania", "rhode", "island",
    "south", "tennessee", "texas", "utah", "vermont", "virginia",
    "washington", "west", "wisconsin", "wyoming", "district", "columbia",
    "puerto", "rico",
}
US_STATE_ABBRS = {
    "al", "ak", "az", "ar", "ca", "co", "ct", "de", "fl", "ga", "hi", "id",
    "il", "in", "ia", "ks", "ky", "la", "me", "md", "ma", "mi", "mn", "ms",
    "mo", "mt", "ne", "nv", "nh", "nj", "nm", "ny", "nc", "nd", "oh", "ok",
    "or", "pa", "ri", "sc", "sd", "tn", "tx", "ut", "vt", "va", "wa", "wv",
    "wi", "wy", "dc", "pr",
}

GENERIC_WORDS: set[str] = {
    "academy", "school", "schools", "boarding", "center", "centers", "centre",
    "ranch", "ranches", "home", "homes", "house", "houses", "haven", "hope",
    "new", "youth", "youths", "teen", "teens", "adolescent", "adolescents",
    "children", "child", "childrens", "boy", "boys", "girl", "girls", "young",
    "family", "families", "community", "behavioral", "behavioural", "health",
    "healthcare", "mental", "psychiatric", "residential", "treatment",
    "recovery", "rehabilitation", "rehab", "services", "service", "program",
    "programs", "solutions", "group", "care", "foundation", "ministries",
    "ministry", "christian", "church", "first", "united", "national",
    "american", "state", "county", "regional", "city", "valley", "mountain",
    "mountains", "creek", "river", "lake", "lakes", "oak", "oaks", "pine",
    "pines", "cedar", "spring", "springs", "meadow", "meadows", "hill",
    "hills", "park", "view", "point", "points", "bridge", "path", "pathway",
    "pathways", "way", "life", "living", "learning", "education", "educational",
    "therapeutic", "wilderness", "camp", "farm", "farms", "institute",
    "hospital", "clinic", "north", "south", "east", "west", "central",
    "northern", "southern", "eastern", "western", "upper", "lower", "mid",
    "of", "for", "and", "at", "in", "on", "to", "a", "an", "by", "with",
    "from", "the", "st", "saint", "mt", "mount", "dr", "assoc", "association",
    "society", "network", "alliance", "project", "initiative", "place",
    "lodge", "manor", "village", "hall", "campus", "rtc", "prtf", "llc",
    "inc", "corp", "corporation", "incorporated", "ltd", "co", "company",
    "organization", "org", "trust", "fund", "board", "council", "coalition",
    "america", "international", "world", "global", "usa", "us", "adult",
    "adults", "men", "women", "mens", "womens", "human", "social", "crisis",
    "intervention", "outreach", "support", "guidance", "counseling",
    "alternative", "alternatives", "opportunity", "opportunities", "future",
    "futures", "second", "chance", "start", "fresh", "open", "door", "doors",
    "step", "steps", "day", "one", "two", "three", "four", "five", "six",
    "seven", "eight", "nine", "ten", "star", "sun", "sunrise", "sunset",
    "blue", "red", "green", "white", "gold", "golden", "silver", "cross",
    "roads", "crossroads", "cornerstone", "lighthouse", "harbor", "harbour",
    "horizon", "horizons", "summit", "peak", "ridge", "forest", "woods",
    "wood", "tree", "trees", "trail", "trails", "canyon", "desert", "bay",
    "coast", "coastal", "island", "prairie", "plains", "mesa", "vista",
    "grace", "faith", "mercy", "victory", "freedom", "liberty", "heritage",
    "legacy", "beacon", "compass", "anchor", "bridgeway", "stepping", "stone",
    "stones", "turning", "leaf", "leaves", "seed", "seeds", "tree", "ark",
    "academy", "prep", "preparatory", "high", "middle", "elementary", "day",
    "special", "needs", "development", "developmental", "resource", "resources",
    "management", "systems", "system", "partners", "holdings", "enterprises",
    "operations", "behavioral", "medical", "wellness", "integrated", "comprehensive",
} | US_STATE_NAMES | US_STATE_ABBRS

# Additional non-brand words (common names, denominations, generic adjectives)
# that must NOT be the sole basis of a fuzzy match.
NON_BRAND_FOR_FUZZY: set[str] = {
    "thomas", "james", "john", "paul", "peter", "mary", "joseph", "david",
    "michael", "william", "robert", "charles", "george", "henry", "edward",
    "richard", "elizabeth", "anne", "anna", "maria", "sarah", "grace",
    "capital", "capitol", "beginnings", "beginning", "primary", "premier",
    "castle", "country", "metro", "metropolitan", "greater", "tri", "inter",
    "baptist", "methodist", "lutheran", "catholic", "presbyterian", "episcopal",
    "pentecostal", "evangelical", "apostolic", "adventist", "nazarene",
    "reformed", "orthodox", "calvary", "bethel", "zion", "shiloh", "trinity",
    "covenant", "emmanuel", "immanuel", "agape", "fellowship", "tabernacle",
    "temple", "chapel", "mission", "missions", "gospel", "bible", "sacred",
    "holy", "blessed", "divine", "redeemer", "savior", "shepherd", "abundant",
    "living", "word", "truth", "light", "harvest", "kingdom", "glory",
    "challenge", "transition", "transitions", "vision", "visions", "promise",
    "destiny", "purpose", "impact", "quest", "journey", "compass", "summit",
    "pioneer", "frontier", "pacific", "atlantic", "midwest", "heartland",
    "desert", "coastal", "mountain", "valley", "highland", "highlands",
    "lakeview", "oakwood", "pinewood", "woodland", "riverview", "hillside",
    "hillcrest", "parkview", "meadowbrook", "springfield", "fairview",
    "pleasant", "brookside", "creekside", "lakeside", "riverside", "westside",
    "eastside", "northside", "southside", "midtown", "downtown", "uptown",
    "san", "santa", "los", "las", "del", "de", "la", "el",
    "helping", "hands", "hand", "heart", "hearts", "wings", "steps",
}

RELIGIOUS_ORG_WORDS = (
    "church", "chapel", "parish", "cathedral", "mosque", "synagogue",
    "tabernacle", "fellowship", "assembly of god", "ministries", "ministry",
    "baptist", "methodist", "lutheran", "catholic", "presbyterian", "pentecostal",
)
RELIGIOUS_FAC_HINTS = (
    "church", "chapel", "christian", "baptist", "methodist", "lutheran",
    "catholic", "presbyterian", "ministry", "ministries", "bible", "gospel",
    "faith", "grace", "mercy", "teen challenge", "agape", "bethel", "calvary",
    "mission", "religious", "saint", "st ", "st.", "holy", "sacred", "jesus",
    "christ", "god", "trinity", "covenant", "salvation", "adventist", "episcopal",
    "mbch", "bumfs", "umch", "lss", "boys ranch", "girls ranch",
)

# Substrings in an IRS org name that indicate a non-facility entity unless
# the facility name itself contains the same term.
EXCLUDED_ORG_KEYWORDS = (
    " pto", " pta", "parent teacher", "parent-teacher", "booster",
    "alumni", "scholarship", "lions club", "rotary club", "kiwanis",
    "vfw", "american legion", "cemetery", "fire department", "firefighters",
    "police", "fraternal order", "chamber of commerce", "homeowners",
    "condominium", "historical society", "garden club", "little league",
    "youth football", "youth soccer", "youth baseball", "youth basketball",
    "youth hockey", "swimming", "marching band", "symphony", "philharmonic",
    "museum", "public library", "friends of the library", "credit union",
    "labor union", "local union", "laundryowners", "good roads",
    "animal shelter", "humane society", "spca", "kennel", "golf",
    "country club", "yacht club", "bowling", "bar association",
    "bar foundation", "medical society", "dental", "veterinary",
    "realty", "realtors", "home builders", "farmers market", "grange",
    "knights of columbus", "masonic", "elks", "moose lodge", "shriners",
    "optimist club", "exchange club", "toastmasters", "girl scouts",
    "boy scouts", "cub scouts", "4-h", "ymca", "ywca", "crimestoppers",
    "crime stoppers", "k9", "pregnancy", "music teachers", "brain team",
    "education foundation", "volunteer service", "task force", "athletics",
    "athletic", "sports", "endowment fund", "university", "college",
)

GOV_AGENCY_RE = re.compile(
    r"^(county of |city of |state of |commonwealth of |department of |dept of |"
    r".+\s+county(\s+(probation|juvenile|sheriff|health|human|social|child|children|dept|department|mental|behavioral|services|government))?$)",
    re.I,
)

# NTEE major groups compatible with youth residential / behavioral / schools / religious homes
GOOD_NTEE_MAJOR = {"B", "E", "F", "G", "I", "L", "O", "P", "X"}
BAD_NTEE_MAJOR = {"A", "C", "D", "H", "J", "K", "M", "N", "Q", "R", "S", "U", "V", "W", "Y", "Z"}

SUFFIX_RE = re.compile(
    r"\b(inc|incorporated|corp|corporation|llc|llp|ltd|limited|co|company|nfp|pllc|pa|pc|the)\b",
    re.I,
)
APOS_RE = re.compile(r"['’`]")
PUNCT_RE = re.compile(r"[^a-z0-9\s]")
SPACE_RE = re.compile(r"\s+")
PAST_RE = re.compile(r"\s*\(past\)\s*$", re.I)
SUITE_RE = re.compile(r"\b(ste|suite|apt|unit|bldg|building|floor|fl|rm|room|#)\s*[a-z0-9-]*", re.I)
SUITE_VAL_RE = re.compile(r"\b(?:ste|suite|apt|unit|rm|room|#)\s*([a-z0-9-]+)", re.I)
LLC_RE = re.compile(r"\b(llc|l\.l\.c\.?|pllc|lp|l\.p\.|llp)\b", re.I)
POBOX_RE = re.compile(r"\b(p\.?\s*o\.?\s*box|post\s+office\s+box|pmb)\b", re.I)
ZIP_RE = re.compile(r"\b(\d{5})(?:-\d{4})?\b")

STREET_SUBS = {
    "street": "st", "avenue": "ave", "road": "rd", "drive": "dr", "lane": "ln",
    "boulevard": "blvd", "court": "ct", "circle": "cir", "highway": "hwy",
    "parkway": "pkwy", "place": "pl", "terrace": "ter", "trail": "trl",
    "north": "n", "south": "s", "east": "e", "west": "w",
    "northeast": "ne", "northwest": "nw", "southeast": "se", "southwest": "sw",
    "route": "rt", "mount": "mt", "saint": "st",
}


def norm_ein(val: Any) -> str:
    digits = re.sub(r"\D", "", str(val or ""))
    if not digits:
        return ""
    return digits.zfill(9)[-9:]


def fmt_ein(ein: str) -> str:
    e = norm_ein(ein)
    return f"{e[:2]}-{e[2:]}" if len(e) == 9 else e


def norm_name(s: str | None) -> str:
    if not s:
        return ""
    s = PAST_RE.sub("", str(s))
    s = APOS_RE.sub("", s)
    s = s.replace("&", " and ")
    s = PUNCT_RE.sub(" ", s.lower())
    return SPACE_RE.sub(" ", s).strip()


def core_name(s: str | None) -> str:
    n = norm_name(s)
    n = SUFFIX_RE.sub(" ", n)
    return SPACE_RE.sub(" ", n).strip()


def norm_city(s: str | None) -> str:
    if not s:
        return ""
    s = APOS_RE.sub("", str(s).lower())
    s = PUNCT_RE.sub(" ", s)
    s = re.sub(r"\b(n|north)\b", "north", s)
    s = re.sub(r"\b(s|south)\b", "south", s)
    s = re.sub(r"\b(e|east)\b", "east", s)
    s = re.sub(r"\b(w|west)\b", "west", s)
    s = re.sub(r"\b(st|saint)\b", "saint", s)
    s = re.sub(r"\b(ft|fort)\b", "fort", s)
    s = re.sub(r"\b(mt|mount)\b", "mount", s)
    s = re.sub(r"\b(boro|borough)\b", "borough", s)
    return SPACE_RE.sub(" ", s).strip()


def extract_zip5(s: str | None) -> str:
    if not s:
        return ""
    m = ZIP_RE.search(str(s))
    return m.group(1) if m else ""


def extract_suite(a: str | None) -> str:
    if not a:
        return ""
    m = SUITE_VAL_RE.search(str(a).split(",")[0])
    return m.group(1).lower() if m else ""


def has_suite_or_unit(a: str | None) -> bool:
    if not a:
        return False
    return bool(SUITE_RE.search(a.split(",")[0]))


def norm_street(a: str | None) -> str:
    if not a:
        return ""
    first = str(a).split(",")[0]
    if POBOX_RE.search(first):
        return ""
    s = SUITE_RE.sub(" ", first.lower())
    s = APOS_RE.sub("", s)
    s = PUNCT_RE.sub(" ", s)
    toks = [STREET_SUBS.get(t, t) for t in s.split()]
    if len(toks) < 2 or not toks[0].isdigit():
        return ""
    return " ".join(toks[:4])


def distinctive_tokens(s: str) -> set[str]:
    return {t for t in core_name(s).split() if len(t) >= 3 and t not in GENERIC_WORDS and not t.isdigit()}


def all_tokens(s: str) -> set[str]:
    return {t for t in core_name(s).split() if len(t) >= 2}


def has_excluded_keyword(org_name: str, fac_name: str) -> bool:
    on = f" {norm_name(org_name)} "
    fn = f" {norm_name(fac_name)} "
    for kw in EXCLUDED_ORG_KEYWORDS:
        kw_clean = kw.strip()
        if kw in on or f" {kw_clean} " in on:
            if kw_clean not in fn:
                return True
    return False


def ntee_major(ntee: str | None) -> str:
    if not ntee:
        return ""
    s = str(ntee).strip().upper()
    return s[0] if s and s[0].isalpha() else ""


def load_jsonl_cache(path: Path, key_field: str) -> dict[str, dict[str, Any]]:
    cache: dict[str, dict[str, Any]] = {}
    if not path.exists():
        return cache
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
                k = str(obj.get(key_field, ""))
                if k:
                    cache[k] = obj
            except json.JSONDecodeError:
                continue
    return cache


class SafeJSONLWriter:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._fh = self.path.open("a", encoding="utf-8")

    def append(self, obj: dict[str, Any]) -> None:
        line = json.dumps(obj, ensure_ascii=False) + "\n"
        with self._lock:
            self._fh.write(line)
            self._fh.flush()

    def close(self) -> None:
        with self._lock:
            self._fh.close()


class RateLimiter:
    def __init__(self, rate_per_sec: float):
        self.min_interval = 1.0 / max(rate_per_sec, 0.1)
        self._lock = threading.Lock()
        self._next_time = 0.0

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if now < self._next_time:
                sleep_for = self._next_time - now
                self._next_time += self.min_interval
            else:
                sleep_for = 0.0
                self._next_time = now + self.min_interval
        if sleep_for > 0:
            time.sleep(sleep_for)


def http_get_retry(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    limiter: RateLimiter | None = None,
    max_retries: int = 5,
    allow_404: bool = True,
) -> httpx.Response | None:
    for attempt in range(max_retries):
        if limiter:
            limiter.wait()
        try:
            resp = client.get(url, params=params, headers=headers)
            if resp.status_code == 200:
                return resp
            if resp.status_code == 404 and allow_404:
                return resp
            if resp.status_code in (429, 500, 502, 503, 504):
                backoff = min(30.0, (1.5 ** attempt) * (2.0 if resp.status_code == 429 else 1.0))
                time.sleep(backoff)
                continue
            return resp
        except (httpx.TimeoutException, httpx.TransportError):
            time.sleep(min(20.0, 1.5 ** attempt))
    return None


# ---------------------------------------------------------------------------
# Stage 1: Load facilities.json + optional NPPES supplemental legal names
# ---------------------------------------------------------------------------

def load_facilities(
    facilities_path: Path,
    nppes_matches_path: Path | None = None,
    nppes_orgs_path: Path | None = None,
) -> tuple[list[dict[str, Any]], dict[int, list[str]]]:
    with facilities_path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    facs = data["facilities"] if isinstance(data, dict) else data

    nppes_legal_by_fid: dict[int, list[str]] = defaultdict(list)
    npi_to_org: dict[str, dict[str, Any]] = {}
    if nppes_orgs_path and nppes_orgs_path.exists():
        with nppes_orgs_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    o = json.loads(line)
                    npi = str(o.get("npi", ""))
                    if npi:
                        npi_to_org[npi] = o
                except json.JSONDecodeError:
                    continue

    fac_by_id = {int(r["id"]): r for r in facs}
    if nppes_matches_path and nppes_matches_path.exists():
        matches_by_fid: dict[int, list[dict[str, Any]]] = defaultdict(list)
        with nppes_matches_path.open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    m = json.loads(line)
                except json.JSONDecodeError:
                    continue
                fid = m.get("facility_id")
                if fid is None:
                    continue
                matches_by_fid[int(fid)].append(m)

        for fid, mlist in matches_by_fid.items():
            fac = fac_by_id.get(fid)
            if not fac:
                continue
            f_st = (fac.get("st") or "").upper()
            f_city = norm_city(fac.get("c") or "")
            f_suite = extract_suite(fac.get("a") or "")
            f_names_all = [fac.get("n") or ""] + list(fac.get("aka") or []) + list(fac.get("op") or [])
            f_overlap_toks: set[str] = set()
            for nm in f_names_all:
                f_overlap_toks |= distinctive_tokens(nm)
                f_overlap_toks |= {t for t in all_tokens(nm) if len(t) >= 5}

            # Detect multi-tenant exact_address_state collisions (>1 distinct legal name at same street)
            addr_legal_cores: set[str] = set()
            for m in mlist:
                if str(m.get("confidence_tier") or m.get("tier") or "") == "exact_address_state":
                    lnm = str(m.get("npi_legal_name") or m.get("legal_name") or "").strip()
                    if lnm:
                        addr_legal_cores.add(core_name(lnm))
            is_multi_tenant_addr = len(addr_legal_cores) > 1

            seen = set(nppes_legal_by_fid[fid])
            for m in mlist:
                tier = str(m.get("confidence_tier") or m.get("tier") or "")
                if tier and tier not in (
                    "exact_address_state",
                    "exact_name_state",
                    "exact_name_city",
                    "operator_state",
                    "fuzzy_high",
                ):
                    continue
                # Guard 1: reject wrong-state practice addresses
                p_st = str(m.get("npi_practice_state") or "").upper()
                if p_st and f_st and p_st != f_st:
                    continue
                # Guard 2: skip diff-city fuzzy_high NPPES matches to avoid propagating fuzzy errors
                p_city = norm_city(m.get("npi_practice_city") or "")
                if tier == "fuzzy_high" and f_city and p_city and f_city != p_city:
                    continue
                # Guard 3: reject conflicting suite/unit numbers on exact_address_state
                p_suite = extract_suite(m.get("npi_practice_address") or "")
                if tier == "exact_address_state" and f_suite and p_suite and f_suite != p_suite:
                    continue

                names_here = []
                for field in ("npi_legal_name", "legal_name", "nppes_legal_name", "organization_name"):
                    if m.get(field):
                        names_here.append(str(m[field]).strip())
                npi = str(m.get("npi") or "")
                if npi and npi in npi_to_org:
                    org = npi_to_org[npi]
                    if org.get("legal_name"):
                        names_here.append(str(org["legal_name"]).strip())
                    for on in (org.get("other_names") or []):
                        nm = (on.get("organization_name") or on.get("name")) if isinstance(on, dict) else str(on)
                        if nm:
                            names_here.append(str(nm).strip())

                # Guard 4: on multi-tenant addresses (>1 distinct legal name), require suite match or name/operator overlap
                if tier == "exact_address_state" and is_multi_tenant_addr:
                    suite_agreed = bool(f_suite and p_suite and f_suite == p_suite)
                    cand_toks: set[str] = set()
                    for nm in names_here:
                        cand_toks |= distinctive_tokens(nm)
                        cand_toks |= {t for t in all_tokens(nm) if len(t) >= 5}
                    if not suite_agreed and not (cand_toks & f_overlap_toks):
                        continue

                for nm in names_here:
                    if nm and nm not in seen:
                        nppes_legal_by_fid[fid].append(nm)
                        seen.add(nm)

    return facs, nppes_legal_by_fid


# ---------------------------------------------------------------------------
# Stage 2A: IRS EO BMF in-memory streaming candidate discovery
# ---------------------------------------------------------------------------

def run_eobmf_stream(
    facs: list[dict[str, Any]],
    nppes_legal_by_fid: dict[int, list[str]],
    cache_path: Path,
    force_refresh: bool = False,
) -> dict[str, dict[str, Any]]:
    """Stream IRS eo1..eo4.csv in memory and retain only rows matching a facility
    by name, sort_name, street address, city+distinctive-token, or state+rare-token.
    """
    cache_meta = cache_path.with_suffix(".meta.json")
    nppes_sig = sum(len(v) for v in nppes_legal_by_fid.values())
    if not force_refresh and cache_path.exists() and cache_meta.exists():
        try:
            meta = json.loads(cache_meta.read_text(encoding="utf-8"))
            if meta.get("fac_count") == len(facs) and meta.get("nppes_sig", 0) >= nppes_sig:
                cached = load_jsonl_cache(cache_path, "ein")
                print(f"[eobmf] Loaded {len(cached):,} cached EO BMF candidates (nppes_sig={nppes_sig})", flush=True)
                return cached
        except Exception:
            pass

    core_st_set: set[tuple[str, str]] = set()
    addr_st_set: set[tuple[str, str]] = set()
    city_st_tokens: dict[tuple[str, str], set[str]] = defaultdict(set)
    state_rare_tokens: dict[tuple[str, str], set[int]] = defaultdict(set)
    teen_challenge_states: set[str] = set()
    verified_eins: set[str] = {ein for ein, _ in VERIFIED_OPERATOR_EINS.values()}

    for r in facs:
        fid = int(r["id"])
        st = (r.get("st") or "").upper()
        city = norm_city(r.get("c") or "")
        all_names = [r.get("n") or ""] + list(r.get("aka") or []) + list(nppes_legal_by_fid.get(fid, []))
        for nm in all_names:
            cn = core_name(nm)
            if cn and len(cn) >= 4:
                core_st_set.add((cn, st))
            if "teen challenge" in cn:
                teen_challenge_states.add(st)
            dtoks = distinctive_tokens(nm)
            if city and st:
                for t in dtoks:
                    city_st_tokens[(city, st)].add(t)
                # Also index 2-word non-stopword tokens for city-level names like "childrens center"
                if not dtoks:
                    for t in all_tokens(nm):
                        if len(t) >= 5:
                            city_st_tokens[(city, st)].add(t)
            for t in dtoks:
                if len(t) >= 5:
                    state_rare_tokens[(st, t)].add(fid)
        for o in (r.get("op") or []):
            if "teen challenge" in norm_name(o):
                teen_challenge_states.add(st)
        ns = norm_street(r.get("a") or "")
        if ns and st:
            addr_st_set.add((ns, st))

    # Keep only genuinely selective state-level tokens (<= 15 facilities in that state)
    selective_state_tokens: set[tuple[str, str]] = {
        k for k, fids in state_rare_tokens.items() if len(fids) <= 15
    }

    print(
        f"[eobmf] Streaming IRS eo1..eo4.csv in memory "
        f"(core_st={len(core_st_set)}, addr_st={len(addr_st_set)}, "
        f"city_st={len(city_st_tokens)}, state_toks={len(selective_state_tokens)})...",
        flush=True,
    )
    t0 = time.time()
    kept: dict[str, dict[str, Any]] = {}
    addr_counts: Counter[tuple[str, str, str]] = Counter()
    total_rows = 0

    with httpx.Client(timeout=90.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        for url in EO_BMF_URLS:
            with client.stream("GET", url) as resp:
                resp.raise_for_status()
                reader = csv.DictReader(resp.iter_lines())
                for row in reader:
                    total_rows += 1
                    ein = norm_ein(row.get("EIN"))
                    if not ein:
                        continue
                    st = (row.get("STATE") or "").upper()
                    nm = row.get("NAME") or ""
                    sn = row.get("SORT_NAME") or ""
                    street = row.get("STREET") or ""
                    city = norm_city(row.get("CITY") or "")
                    zip5 = extract_zip5(row.get("ZIP") or "")
                    ns = norm_street(street)
                    if ns and st and (ns, st) in addr_st_set:
                        addr_counts[(ns, st, zip5 or city)] += 1

                    cn = core_name(nm)
                    csn = core_name(sn) if sn else ""
                    hit = False
                    if ein in verified_eins:
                        hit = True
                    elif (cn, st) in core_st_set or (csn and (csn, st) in core_st_set):
                        hit = True
                    elif ns and (ns, st) in addr_st_set:
                        hit = True
                    elif "teen challenge" in cn and st in teen_challenge_states:
                        hit = True
                    elif city and (city, st) in city_st_tokens:
                        cset = city_st_tokens[(city, st)]
                        row_toks = distinctive_tokens(nm) | (distinctive_tokens(sn) if sn else set())
                        if row_toks & cset:
                            hit = True
                        elif all_tokens(nm) & cset:
                            hit = True
                    else:
                        # Check selective state-level distinctive tokens (only for compatible NTEE!)
                        nmaj = ntee_major(row.get("NTEE_CD"))
                        if nmaj in GOOD_NTEE_MAJOR or nmaj == "":
                            row_dtoks = distinctive_tokens(nm)
                            for t in row_dtoks:
                                if len(t) >= 5 and (st, t) in selective_state_tokens:
                                    hit = True
                                    break

                    if hit and ein not in kept:
                        kept[ein] = {
                            "ein": ein,
                            "name": nm.strip(),
                            "sort_name": sn.strip(),
                            "ico": (row.get("ICO") or "").strip(),
                            "street": street.strip(),
                            "city": (row.get("CITY") or "").strip(),
                            "state": st,
                            "zip": (row.get("ZIP") or "").strip(),
                            "subsection": (row.get("SUBSECTION") or "").strip(),
                            "ntee_code": (row.get("NTEE_CD") or "").strip(),
                            "ruling": (row.get("RULING") or "").strip(),
                            "status": (row.get("STATUS") or "").strip(),
                            "tax_period": (row.get("TAX_PERIOD") or "").strip(),
                            "asset_amt": row.get("ASSET_AMT") or "",
                            "income_amt": row.get("INCOME_AMT") or "",
                            "revenue_amt": row.get("REVENUE_AMT") or "",
                            "source": "eobmf",
                        }

    # Annotate exact address multiplicity so single-tenant campus checks are exact
    for rec in kept.values():
        ns = norm_street(rec["street"])
        z = extract_zip5(rec["zip"]) or norm_city(rec["city"])
        rec["addr_eo_count"] = addr_counts.get((ns, rec["state"], z), 0) if ns else 0

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for rec in kept.values():
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    tmp.replace(cache_path)
    cache_meta.write_text(
        json.dumps({"fac_count": len(facs), "nppes_sig": nppes_sig, "kept": len(kept), "total_rows": total_rows}),
        encoding="utf-8",
    )
    print(
        f"[eobmf] Streamed {total_rows:,} rows in {time.time() - t0:.1f}s -> {len(kept):,} candidates cached",
        flush=True,
    )
    return kept


# ---------------------------------------------------------------------------
# Stage 2B: ProPublica Nonprofit Explorer API v2 Search Pass
# ---------------------------------------------------------------------------

def clean_search_query(name: str) -> str:
    s = PAST_RE.sub("", name or "")
    s = re.sub(r"\([^)]*\)", " ", s)
    s = re.sub(r"\b(inc|llc|corp|ltd|pllc)\b\.?", " ", s, flags=re.I)
    s = SPACE_RE.sub(" ", s).strip(" ,.-")
    return s


def run_propublica_search(
    facs: list[dict[str, Any]],
    nppes_legal_by_fid: dict[int, list[str]],
    eobmf_exact_fids: set[int],
    cache_path: Path,
    workers: int = 6,
    rate_per_sec: float = 12.0,
) -> dict[str, dict[str, Any]]:
    """Query ProPublica Nonprofit Explorer API v2 search for unmatched facilities,
    all closed facilities, all facilities with student deaths, akas, and NPPES legal names.
    Fully resumable via JSONL cache.
    """
    existing = load_jsonl_cache(cache_path, "key")
    queries: dict[str, tuple[str, str]] = {}

    for r in facs:
        fid = int(r["id"])
        st = (r.get("st") or "").upper()
        is_priority = (fid not in eobmf_exact_fids) or (r.get("s") != "Open") or bool(r.get("d"))
        if is_priority:
            q = clean_search_query(r.get("n") or "")
            if len(q) >= 4:
                k = f"{q.lower()}|{st}"
                queries[k] = (q, st)
            for ak in (r.get("aka") or []):
                qak = clean_search_query(ak)
                if len(qak) >= 4:
                    k = f"{qak.lower()}|{st}"
                    queries[k] = (qak, st)
        # Always query newly discovered NPPES legal names
        for lnm in nppes_legal_by_fid.get(fid, []):
            ql = clean_search_query(lnm)
            if len(ql) >= 4:
                k = f"{ql.lower()}|{st}"
                queries[k] = (ql, st)

    todo = [(k, q, st) for k, (q, st) in queries.items() if k not in existing]
    print(
        f"[pp-search] Total unique search keys={len(queries):,}, cached={len(existing):,}, to_fetch={len(todo):,}",
        flush=True,
    )
    if not todo:
        return existing

    writer = SafeJSONLWriter(cache_path)
    limiter = RateLimiter(rate_per_sec)
    t0 = time.time()
    done_cnt = 0
    hits_cnt = 0

    def fetch_one(item: tuple[str, str, str]) -> dict[str, Any]:
        key, q, st = item
        params: dict[str, Any] = {"q": q}
        if st:
            params["state[id]"] = st
        resp = http_get_retry(client, PP_SEARCH_URL, params=params, limiter=limiter, allow_404=True)
        orgs_compact = []
        status = resp.status_code if resp is not None else 0
        total_results = 0
        if resp is not None and resp.status_code == 200:
            try:
                payload = resp.json()
                total_results = int(payload.get("total_results") or 0)
                for o in (payload.get("organizations") or [])[:15]:
                    ein = norm_ein(o.get("ein"))
                    if not ein:
                        continue
                    orgs_compact.append(
                        {
                            "ein": ein,
                            "name": (o.get("name") or "").strip(),
                            "sub_name": (o.get("sub_name") or "").strip(),
                            "city": (o.get("city") or "").strip(),
                            "state": (o.get("state") or "").upper(),
                            "ntee_code": (o.get("ntee_code") or "").strip(),
                            "subseccd": o.get("subseccd"),
                            "score": o.get("score"),
                        }
                    )
            except Exception:
                status = -1
        return {
            "key": key,
            "q": q,
            "state": st,
            "status": status,
            "total_results": total_results,
            "organizations": orgs_compact,
        }

    with httpx.Client(
        timeout=20.0,
        headers={"User-Agent": USER_AGENT},
        limits=httpx.Limits(max_connections=workers + 4, max_keepalive_connections=workers + 2),
    ) as client:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(fetch_one, item) for item in todo]
            for fut in as_completed(futs):
                rec = fut.result()
                existing[rec["key"]] = rec
                writer.append(rec)
                done_cnt += 1
                if rec["organizations"]:
                    hits_cnt += 1
                if done_cnt % 500 == 0 or done_cnt == len(todo):
                    elapsed = time.time() - t0
                    rate = done_cnt / max(elapsed, 0.1)
                    print(
                        f"[pp-search] {done_cnt:,}/{len(todo):,} ({rate:.1f} req/s, hits={hits_cnt:,})",
                        flush=True,
                    )

    writer.close()
    return existing


# ---------------------------------------------------------------------------
# Stage 3: Strict Match Scoring & Anti-False-Positive Selection
# ---------------------------------------------------------------------------

TIER_RANK = {
    "exact_name_city": 4,
    "exact_name_state": 3,
    "operator_name_match": 2,
    "fuzzy_high": 1,
}


def is_gov_agency_name(s: str) -> bool:
    cn = core_name(s)
    if not cn:
        return True
    if GOV_AGENCY_RE.match(cn):
        return True
    if any(
        p in cn
        for p in (
            "juvenile detention",
            "juvenile hall",
            "juvenile correctional",
            "correctional facility",
            "department of corrections",
            "department of juvenile",
            "department of children",
            "department of human services",
            "division of youth",
            "county probation",
        )
    ):
        return True
    return False


def acronym_of(s: str) -> str:
    words = [w for w in norm_name(s).split() if w not in ("of", "the", "and", "for", "inc", "llc", "corp")]
    return "".join(w[0] for w in words if w)


def place_tokens_of(fac: dict[str, Any], fac_name_variant: str) -> set[str]:
    """Tokens that come from the facility's city name or '<X> county' — not brand-distinctive."""
    ptoks: set[str] = set()
    for w in norm_city(fac.get("c") or "").split():
        if len(w) >= 2:
            ptoks.add(w)
    fn = norm_name(fac_name_variant)
    for m in re.finditer(r"\b([a-z]{3,})\s+county\b", fn):
        ptoks.add(m.group(1))
    return ptoks


def score_candidate(
    fac: dict[str, Any],
    fac_name_variant: str,
    match_source: str,
    cand: dict[str, Any],
) -> tuple[str, float, str] | None:
    """Return (confidence_tier, score, reason) or None if rejected."""
    f_st = (fac.get("st") or "").upper()
    c_st = (cand.get("state") or "").upper()
    if not f_st or not c_st or f_st != c_st:
        return None

    c_name = cand.get("name") or ""
    c_sub = cand.get("sub_name") or cand.get("sort_name") or ""
    if not c_name:
        return None

    # Never match pure county/state government names (e.g. "CONTRA COSTA COUNTY") to 501(c)s
    if match_source == "nppes_legal_name" and GOV_AGENCY_RE.match(core_name(fac_name_variant)):
        return None

    # Exclude PTA/PTO/sports/chamber/booster/civic/university/bar-foundation false positives
    if has_excluded_keyword(c_name, fac_name_variant):
        return None

    ntee = cand.get("ntee_code") or ""
    nmaj = ntee_major(ntee)

    f_city = norm_city(fac.get("c") or "")
    c_city = norm_city(cand.get("city") or "")
    f_zip = extract_zip5(fac.get("a") or "")
    c_zip = extract_zip5(cand.get("zip") or "")
    same_city = bool((f_city and c_city and f_city == c_city) or (f_zip and c_zip and f_zip == c_zip))

    # Block LLC/for-profit entity queries from matching non-LLC nonprofits in a different city
    query_is_llc = bool(LLC_RE.search(fac_name_variant))
    cand_is_llc = bool(LLC_RE.search(c_name))
    if query_is_llc and not cand_is_llc and not same_city:
        return None

    f_street = norm_street(fac.get("a") or "")
    c_street = norm_street(cand.get("street") or "")
    same_street = bool(f_street and c_street and f_street == c_street and same_city)

    fn_core = core_name(fac_name_variant)
    if not fn_core or len(fn_core) < 4:
        return None

    f_dtoks = distinctive_tokens(fac_name_variant)
    f_atoks = all_tokens(fac_name_variant)
    place_toks = place_tokens_of(fac, fac_name_variant)
    f_brand_toks = f_dtoks - place_toks - NON_BRAND_FOR_FUZZY

    # Check if org is a church/ministry while facility has no religious hint
    c_name_norm = norm_name(c_name)
    f_all_text = norm_name((fac.get("n") or "") + " " + fac_name_variant + " " + (fac.get("t") or ""))
    org_is_church = any(w in c_name_norm for w in RELIGIOUS_ORG_WORDS)
    fac_has_religious = any(w in f_all_text for w in RELIGIOUS_FAC_HINTS)

    best_res: tuple[str, float, str] | None = None

    def consider(tier: str, score: float, reason: str) -> None:
        nonlocal best_res
        if best_res is None:
            best_res = (tier, score, reason)
            return
        if (TIER_RANK[tier], score) > (TIER_RANK[best_res[0]], best_res[1]):
            best_res = (tier, score, reason)

    for cand_label, cand_str in (("name", c_name), ("sub", c_sub)):
        if not cand_str:
            continue
        cn_core = core_name(cand_str)
        if not cn_core or len(cn_core) < 4:
            continue
        # Guard EO BMF SORT_NAME (often just a county/city/chapter name like "CONTRA COSTA COUNTY")
        if cand_label == "sub":
            if GOV_AGENCY_RE.match(cn_core) or cn_core == f_city or len(cn_core.split()) < 2:
                continue
            if nmaj in BAD_NTEE_MAJOR or (nmaj == "" and not same_street):
                continue

        c_dtoks = distinctive_tokens(cand_str)
        c_atoks = all_tokens(cand_str)
        c_brand_toks = c_dtoks - place_toks - NON_BRAND_FOR_FUZZY
        shared_d = f_dtoks & c_dtoks
        shared_brand = f_brand_toks & c_brand_toks
        shared_a = f_atoks & c_atoks

        # 1. Exact core name match
        if fn_core == cn_core:
            if same_street or same_city:
                if nmaj in BAD_NTEE_MAJOR and not same_street:
                    continue
                if len(f_atoks) == 1 and not f_dtoks and not same_street:
                    continue
                consider(
                    "exact_name_city",
                    1.0 if same_street else 0.98,
                    f"exact_{cand_label}+{'street' if same_street else 'city'}",
                )
            else:
                if nmaj in BAD_NTEE_MAJOR:
                    continue
                if nmaj == "T" and not f_dtoks:
                    continue
                if not f_dtoks and len(f_atoks) < 2:
                    continue
                # Guard against generic 2-word names (e.g. "Hope House", "Kids Place", "Anchor Academy")
                # and generic 3-word school/center names (e.g. "Victory Christian Academy", "Family Life Center")
                # matching an unrelated org in a different city.
                if not f_brand_toks and match_source != "nppes_legal_name":
                    if len(f_atoks) <= 2:
                        continue
                    if len(f_atoks) == 3 and (f_city and c_city and f_city != c_city):
                        last_tok = fn_core.split()[-1] if fn_core else ""
                        if last_tok in ("academy", "school", "center", "home", "house", "ranch", "ministries", "church", "services"):
                            continue
                if not f_dtoks and len(f_atoks) == 2 and nmaj not in GOOD_NTEE_MAJOR:
                    continue
                consider("exact_name_state", 0.94, f"exact_{cand_label}+state")
            continue

        # Reject bad NTEE, grantmaking-only T, and pure government facilities for all fuzzy tiers
        if nmaj in BAD_NTEE_MAJOR or nmaj == "T":
            continue
        if is_gov_agency_name(fac_name_variant) and match_source != "nppes_legal_name":
            continue

        seq = difflib.SequenceMatcher(None, fn_core, cn_core).ratio()
        jacc = len(shared_a) / max(len(f_atoks | c_atoks), 1)

        # 2. Address + City/ZIP verified match (must have token overlap, sequence similarity, or acronym match)
        if same_street:
            f_acr = acronym_of(fac_name_variant)
            c_acr = acronym_of(cand_str)
            f_compact = fn_core.replace(" ", "")
            c_compact = cn_core.replace(" ", "")
            acronym_hit = bool(
                (len(c_acr) >= 4 and c_acr in fn_core.split())
                or (len(f_acr) >= 4 and f_acr in cn_core.split())
                or (len(f_compact) >= 4 and f_compact == c_compact)
                or any(len(tok) >= 4 and tok == c_acr for tok in fn_core.split())
                or any(len(tok) >= 4 and tok == f_acr for tok in cn_core.split())
            )
            if (shared_d - place_toks) or (len(shared_a - place_toks) >= 2 and seq >= 0.45) or seq >= 0.72 or acronym_hit:
                consider(
                    "fuzzy_high",
                    round(0.92 + 0.05 * max(seq, 0.75 if acronym_hit else seq), 4),
                    f"street+city+{cand_label}_{'acronym' if acronym_hit and not (shared_d - place_toks) else 'overlap'}(seq={seq:.2f})",
                )
                continue

        # Do not fuzzy-match secular facility names to churches/ministries without street match
        if org_is_church and not fac_has_religious:
            continue

        # 3. City/ZIP verified high-similarity match -> fuzzy_high (strict brand-token + similarity rules)
        if same_city and cand_label == "name":
            # Case A: Full substring containment of a multi-word core name (e.g. "Natchez Childrens Home" in "Natchez Childrens Home Services")
            if (
                (len(f_atoks) >= 2 and fn_core in cn_core and len(fn_core) >= 12)
                or (len(c_atoks) >= 2 and cn_core in fn_core and len(cn_core) >= 12)
            ) and (shared_brand or (shared_d and seq >= 0.78)) and seq >= 0.72:
                if nmaj in GOOD_NTEE_MAJOR or seq >= 0.80:
                    consider(
                        "fuzzy_high",
                        round(0.87 + 0.08 * seq, 4),
                        f"city+containment(shared={sorted(shared_brand or shared_d)},seq={seq:.2f})",
                    )
            # Case B: Strong brand-distinctive token overlap + high sequence similarity
            elif f_brand_toks and c_brand_toks and shared_brand:
                min_b = min(len(f_brand_toks), len(c_brand_toks))
                if len(shared_brand) == min_b and seq >= 0.76 and jacc >= 0.55 and (nmaj in GOOD_NTEE_MAJOR or seq >= 0.85):
                    consider(
                        "fuzzy_high",
                        round(0.85 + 0.08 * seq, 4),
                        f"city+brand_match(shared={sorted(shared_brand)},seq={seq:.2f})",
                    )
                elif len(shared_brand) >= 2 and seq >= 0.68 and jacc >= 0.50 and nmaj in GOOD_NTEE_MAJOR:
                    consider(
                        "fuzzy_high",
                        round(0.84 + 0.08 * seq, 4),
                        f"city+2brand_match(shared={sorted(shared_brand)},seq={seq:.2f})",
                    )
            # Case C: High-similarity non-brand multi-word name in same city (e.g. "St Augustine Youth Academy" <-> "St Augustine Youth Services")
            elif shared_d and seq >= 0.84 and jacc >= 0.65 and len(f_atoks) >= 3 and len(c_atoks) >= 3:
                if nmaj in GOOD_NTEE_MAJOR or seq >= 0.88:
                    consider(
                        "fuzzy_high",
                        round(0.84 + 0.08 * seq, 4),
                        f"city+high_sim(shared={sorted(shared_d)},seq={seq:.2f})",
                    )

        # 4. State-level very high similarity (requires brand-distinctive tokens + high seq + good NTEE)
        if cand_label == "name" and nmaj in GOOD_NTEE_MAJOR and f_brand_toks and c_brand_toks and shared_brand:
            min_b = min(len(f_brand_toks), len(c_brand_toks))
            if len(shared_brand) == min_b:
                if min_b >= 2 and seq >= 0.86 and jacc >= 0.68:
                    consider(
                        "fuzzy_high",
                        round(0.82 + 0.08 * seq, 4),
                        f"state+2brand_high_sim(shared={sorted(shared_brand)},seq={seq:.2f})",
                    )
                elif min_b == 1 and len(next(iter(shared_brand))) >= 7 and seq >= 0.90 and jacc >= 0.78 and len(f_atoks) >= 2:
                    consider(
                        "fuzzy_high",
                        round(0.80 + 0.08 * seq, 4),
                        f"state+1brand_very_high_sim(shared={sorted(shared_brand)},seq={seq:.2f})",
                    )

    return best_res


def match_facilities(
    facs: list[dict[str, Any]],
    nppes_legal_by_fid: dict[int, list[str]],
    eobmf_by_ein: dict[str, dict[str, Any]],
    pp_search_cache: dict[str, dict[str, Any]],
) -> tuple[list[dict[str, Any]], set[str]]:
    """Build strict, deduplicated facility -> EIN matches across all tiers."""
    # Index EO BMF candidates for fast O(1) lookup (avoid O(N*M) big-city scans)
    eo_by_core_st: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    eo_by_addr_st: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    eo_by_city_st_tok: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    eo_by_state_tok: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    eo_teen_challenge_by_st: dict[str, list[dict[str, Any]]] = defaultdict(list)

    for rec in eobmf_by_ein.values():
        st = rec["state"]
        cn = core_name(rec["name"])
        csn = core_name(rec.get("sort_name") or "")
        if cn:
            eo_by_core_st[(cn, st)].append(rec)
        if csn and csn != cn:
            eo_by_core_st[(csn, st)].append(rec)
        ns = norm_street(rec.get("street") or "")
        if ns:
            eo_by_addr_st[(ns, st)].append(rec)
        nc = norm_city(rec.get("city") or "")
        dtoks = distinctive_tokens(rec["name"])
        if nc:
            for t in (dtoks if dtoks else {w for w in all_tokens(rec["name"]) if len(w) >= 5}):
                eo_by_city_st_tok[(nc, st, t)].append(rec)
        if "teen challenge" in cn:
            eo_teen_challenge_by_st[st].append(rec)
        for t in dtoks:
            if len(t) >= 5:
                eo_by_state_tok[(st, t)].append(rec)

    all_matches: list[dict[str, Any]] = []
    matched_eins: set[str] = set()

    for r in facs:
        fid = int(r["id"])
        st = (r.get("st") or "").upper()
        f_city = norm_city(r.get("c") or "")
        f_street = norm_street(r.get("a") or "")

        # Collect candidate (ein -> merged candidate dict) for this facility
        cands: dict[str, dict[str, Any]] = {}

        def add_cand(c: dict[str, Any]) -> None:
            ein = norm_ein(c.get("ein"))
            if not ein:
                return
            if ein in eobmf_by_ein:
                merged = dict(eobmf_by_ein[ein])
                if c.get("sub_name") and not merged.get("sub_name"):
                    merged["sub_name"] = c["sub_name"]
                cands[ein] = merged
            elif ein not in cands:
                cands[ein] = dict(c)

        name_variants: list[tuple[str, str]] = [("facility_name", r.get("n") or "")]
        for ak in (r.get("aka") or []):
            name_variants.append(("aka", ak))
        for lnm in nppes_legal_by_fid.get(fid, []):
            name_variants.append(("nppes_legal_name", lnm))

        # Gather from EO BMF indexes
        for _, vname in name_variants:
            cn = core_name(vname)
            for rec in eo_by_core_st.get((cn, st), ()):
                add_cand(rec)
            vdtoks = distinctive_tokens(vname)
            if f_city:
                city_toks = vdtoks if vdtoks else {w for w in all_tokens(vname) if len(w) >= 5}
                for t in city_toks:
                    bucket = eo_by_city_st_tok.get((f_city, st, t))
                    if bucket and len(bucket) <= 120:
                        for rec in bucket:
                            add_cand(rec)
            for t in vdtoks:
                if len(t) >= 5:
                    bucket = eo_by_state_tok.get((st, t))
                    if bucket and len(bucket) <= 80:
                        for rec in bucket:
                            add_cand(rec)
            # Gather from ProPublica search cache
            q = clean_search_query(vname)
            if len(q) >= 4:
                sk = f"{q.lower()}|{st}"
                srec = pp_search_cache.get(sk)
                if srec:
                    for o in srec.get("organizations") or []:
                        add_cand(o)

        if f_street:
            for rec in eo_by_addr_st.get((f_street, st), ()):
                add_cand(rec)

        # Score all facility-level candidates
        scored_by_ein: dict[str, tuple[str, float, str, str, str, dict[str, Any]]] = {}
        for ein, cand in cands.items():
            for src, vname in name_variants:
                res = score_candidate(r, vname, src, cand)
                if res is None:
                    continue
                tier, sc, reason = res
                prev = scored_by_ein.get(ein)
                if prev is None or (TIER_RANK[tier], sc) > (TIER_RANK[prev[0]], prev[1]):
                    scored_by_ein[ein] = (tier, sc, reason, src, vname, cand)

        # Teen Challenge state-chapter fallback if facility is Teen Challenge and unmatched
        is_tc = "teen challenge" in norm_name(r.get("n") or "") or any(
            "teen challenge" in norm_name(o) for o in (r.get("op") or [])
        )
        if is_tc and not scored_by_ein and st in eo_teen_challenge_by_st:
            tc_cands = eo_teen_challenge_by_st[st]
            best_tc = None
            fn_norm = norm_name(r.get("n") or "")
            for rec in tc_cands:
                c_city = norm_city(rec.get("city") or "")
                seq = difflib.SequenceMatcher(None, fn_norm, norm_name(rec["name"])).ratio()
                bonus = 0.25 if (f_city and c_city == f_city) else 0.0
                val = seq + bonus
                if best_tc is None or val > best_tc[0]:
                    best_tc = (val, rec, seq, bonus > 0)
            if best_tc and (best_tc[3] or len(tc_cands) == 1 or best_tc[2] >= 0.72):
                _, rec, seq, city_hit = best_tc
                scored_by_ein[rec["ein"]] = (
                    "fuzzy_high",
                    round(0.83 + 0.08 * seq, 4),
                    f"teen_challenge_state_chapter(city={city_hit},seq={seq:.2f})",
                    "facility_name",
                    r.get("n") or "",
                    rec,
                )

        # Pick the single best facility-level EIN (if any)
        chosen_eins_for_fac: dict[str, dict[str, Any]] = {}
        if scored_by_ein:
            # Prefer non-single-tenant name-overlapping match over zero-overlap street match
            best_ein, best_tuple = max(
                scored_by_ein.items(),
                key=lambda kv: (
                    TIER_RANK[kv[1][0]],
                    0 if "single_tenant" in kv[1][2] else 1,
                    kv[1][1],
                    1 if kv[1][5].get("source") == "eobmf" else 0,
                ),
            )
            tier, sc, reason, src, vname, cand = best_tuple
            chosen_eins_for_fac[best_ein] = {
                "facility_id": fid,
                "facility_name": r.get("n") or "",
                "facility_city": r.get("c") or "",
                "facility_state": st,
                "facility_status": r.get("s") or "",
                "facility_deaths": int(r.get("d") or 0),
                "ein": best_ein,
                "ein_formatted": fmt_ein(best_ein),
                "org_name": cand.get("name") or "",
                "org_city": cand.get("city") or "",
                "org_state": cand.get("state") or "",
                "ntee_code": cand.get("ntee_code") or "",
                "confidence_tier": tier,
                "match_score": sc,
                "match_source": src,
                "matched_query": vname,
                "match_reason": reason,
            }

        # Verified nonprofit operator match (add if not already the exact same EIN)
        for op_raw in (r.get("op") or []):
            op_core = core_name(op_raw)
            if op_core in FOR_PROFIT_OR_GOV_OPERATORS:
                continue
            if op_core in VERIFIED_OPERATOR_EINS:
                op_ein, op_legal = VERIFIED_OPERATOR_EINS[op_core]
                if op_ein not in chosen_eins_for_fac:
                    eo = eobmf_by_ein.get(op_ein, {})
                    chosen_eins_for_fac[op_ein] = {
                        "facility_id": fid,
                        "facility_name": r.get("n") or "",
                        "facility_city": r.get("c") or "",
                        "facility_state": st,
                        "facility_status": r.get("s") or "",
                        "facility_deaths": int(r.get("d") or 0),
                        "ein": op_ein,
                        "ein_formatted": fmt_ein(op_ein),
                        "org_name": eo.get("name") or op_legal,
                        "org_city": eo.get("city") or "",
                        "org_state": eo.get("state") or "",
                        "ntee_code": eo.get("ntee_code") or "",
                        "confidence_tier": "operator_name_match",
                        "match_score": 0.95,
                        "match_source": "operator",
                        "matched_query": op_raw,
                        "match_reason": f"verified_nonprofit_operator({op_raw})",
                    }

        for ein, mrow in chosen_eins_for_fac.items():
            all_matches.append(mrow)
            matched_eins.add(ein)

    return all_matches, matched_eins


# ---------------------------------------------------------------------------
# Stage 4: ProPublica Full Org JSON for every matched EIN
# ---------------------------------------------------------------------------

def fetch_propublica_orgs(
    eins: set[str],
    cache_path: Path,
    workers: int = 6,
    rate_per_sec: float = 10.0,
) -> dict[str, dict[str, Any]]:
    existing = load_jsonl_cache(cache_path, "ein")
    todo = sorted(e for e in eins if e not in existing)
    print(f"[pp-orgs] Matched EINs={len(eins):,}, cached={len(existing):,}, to_fetch={len(todo):,}", flush=True)
    if not todo:
        return existing

    writer = SafeJSONLWriter(cache_path)
    limiter = RateLimiter(rate_per_sec)
    t0 = time.time()
    done = 0

    def fetch_one(ein: str) -> dict[str, Any]:
        # ProPublica API accepts integer EIN (no leading zero) or 9-digit EIN; integer string works reliably
        ein_int = str(int(ein))
        resp = http_get_retry(client, PP_ORG_URL.format(ein=ein_int), limiter=limiter, allow_404=True)
        if resp is not None and resp.status_code == 200:
            try:
                data = resp.json()
                return {"ein": ein, "status": 200, "data": data}
            except Exception:
                return {"ein": ein, "status": -1, "data": None}
        return {"ein": ein, "status": resp.status_code if resp else 0, "data": None}

    with httpx.Client(
        timeout=25.0,
        headers={"User-Agent": USER_AGENT},
        limits=httpx.Limits(max_connections=workers + 4, max_keepalive_connections=workers + 2),
    ) as client:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(fetch_one, e) for e in todo]
            for fut in as_completed(futs):
                rec = fut.result()
                existing[rec["ein"]] = rec
                writer.append(rec)
                done += 1
                if done % 200 == 0 or done == len(todo):
                    print(f"[pp-orgs] {done:,}/{len(todo):,} ({done / max(time.time() - t0, 0.1):.1f} req/s)", flush=True)

    writer.close()
    return existing


# ---------------------------------------------------------------------------
# Stage 5: IRS XML Index Stream + Targeted XML Fetch & Full Schedule Parsing
# ---------------------------------------------------------------------------

def stream_irs_xml_indices(
    target_eins: set[str],
    pp_orgs: dict[str, dict[str, Any]],
    cache_path: Path,
    max_per_ein: int = 3,
    force_refresh: bool = False,
) -> dict[str, list[dict[str, Any]]]:
    """Stream IRS index_2021..2026.csv in memory (zero disk storage) to collect
    the newest `max_per_ein` XML object_ids for every matched EIN, supplemented
    by ProPublica's `latest_object_id`.
    """
    cache_meta = cache_path.with_suffix(".meta.json")
    ein_sig = len(target_eins)
    if not force_refresh and cache_path.exists() and cache_meta.exists():
        try:
            meta = json.loads(cache_meta.read_text(encoding="utf-8"))
            if set(meta.get("eins", [])) >= target_eins:
                cached = load_jsonl_cache(cache_path, "ein")
                out = {e: cached[e]["filings"] for e in target_eins if e in cached}
                print(f"[irs-idx] Loaded cached XML index hits for {len(out):,} EINs", flush=True)
                return out
        except Exception:
            pass

    hits_by_ein: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen_oids: set[str] = set()

    print(f"[irs-idx] Streaming IRS index CSVs {IRS_INDEX_YEARS} for {len(target_eins):,} EINs...", flush=True)
    t0 = time.time()
    with httpx.Client(timeout=90.0, headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        for yr in IRS_INDEX_YEARS:
            url = IRS_INDEX_URL.format(year=yr)
            try:
                with client.stream("GET", url) as resp:
                    if resp.status_code != 200:
                        print(f"[irs-idx] Skipping {yr}: HTTP {resp.status_code}", flush=True)
                        continue
                    reader = csv.DictReader(resp.iter_lines())
                    yr_hits = 0
                    for row in reader:
                        ein = norm_ein(row.get("EIN"))
                        if ein not in target_eins:
                            continue
                        oid = (row.get("OBJECT_ID") or "").strip()
                        if not oid or oid in seen_oids:
                            continue
                        seen_oids.add(oid)
                        hits_by_ein[ein].append(
                            {
                                "object_id": oid,
                                "tax_period": (row.get("TAX_PERIOD") or "").strip(),
                                "sub_date": (row.get("SUB_DATE") or "").strip(),
                                "return_type": (row.get("RETURN_TYPE") or "").strip(),
                                "xml_batch_id": (row.get("XML_BATCH_ID") or "").strip(),
                                "index_year": yr,
                            }
                        )
                        yr_hits += 1
                    print(f"[irs-idx] index_{yr}.csv -> {yr_hits:,} XML filings matched", flush=True)
            except Exception as exc:
                print(f"[irs-idx] Warning streaming {yr}: {exc}", flush=True)

    # Also add ProPublica latest_object_id if missing from IRS index
    pp_added = 0
    for ein in target_eins:
        rec = pp_orgs.get(ein)
        if not rec or not rec.get("data"):
            continue
        org = rec["data"].get("organization") or {}
        oid = str(org.get("latest_object_id") or "").strip()
        if oid and oid not in seen_oids:
            seen_oids.add(oid)
            tp = str(org.get("tax_period") or "").replace("-", "")[:6]
            hits_by_ein[ein].append(
                {
                    "object_id": oid,
                    "tax_period": tp,
                    "sub_date": oid[:4] if len(oid) >= 4 else "",
                    "return_type": "990",
                    "xml_batch_id": "",
                    "index_year": int(oid[:4]) if oid[:4].isdigit() else 0,
                }
            )
            pp_added += 1

    # Keep newest up to max_per_ein distinct tax periods per EIN (preferring 990 > 990EZ > 990PF)
    rt_pref = {"990": 3, "990EO": 3, "990EZ": 2, "990PF": 1}
    selected: dict[str, list[dict[str, Any]]] = {}
    for ein, lst in hits_by_ein.items():
        lst.sort(
            key=lambda x: (
                x.get("tax_period") or "",
                rt_pref.get((x.get("return_type") or "").upper(), 0),
                x.get("index_year") or 0,
                x.get("object_id") or "",
            ),
            reverse=True,
        )
        # Keep up to max_per_ein distinct tax periods, plus 1 backup candidate in case latest 2026 404s on S3
        by_tp: list[dict[str, Any]] = []
        seen_tp: set[str] = set()
        for item in lst:
            tp = item.get("tax_period") or item["object_id"]
            if tp in seen_tp:
                continue
            seen_tp.add(tp)
            by_tp.append(item)
            if len(by_tp) >= max_per_ein + 1:
                break
        selected[ein] = by_tp

    cache_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache_path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        for ein, filings in selected.items():
            f.write(json.dumps({"ein": ein, "filings": filings}) + "\n")
    tmp.replace(cache_path)
    cache_meta.write_text(json.dumps({"eins": sorted(target_eins), "pp_added": pp_added}), encoding="utf-8")
    print(
        f"[irs-idx] Done in {time.time() - t0:.1f}s: {len(selected):,}/{ein_sig:,} EINs have XML object_ids "
        f"(+{pp_added} from ProPublica)",
        flush=True,
    )
    return selected


# --- XML parsing helpers (handles 2013+ modern and pre-2013 legacy IRS schemas) ---

def _local(el: etree._Element) -> str:
    tag = el.tag
    if isinstance(tag, str) and "}" in tag:
        return tag.split("}", 1)[1]
    return str(tag)


def _child_map(el: etree._Element) -> dict[str, list[etree._Element]]:
    m: dict[str, list[etree._Element]] = defaultdict(list)
    for c in el:
        if isinstance(c.tag, str):
            m[_local(c)].append(c)
    return m


def _text(el: etree._Element | None, *names: str) -> str:
    if el is None:
        return ""
    cm = _child_map(el)
    for nm in names:
        if nm in cm:
            val = (cm[nm][0].text or "").strip()
            if val:
                return val
    return ""


def _nested_text(el: etree._Element | None, *paths: tuple[str, ...]) -> str:
    if el is None:
        return ""
    for path in paths:
        cur = el
        ok = True
        for step in path:
            found = None
            for c in cur:
                if isinstance(c.tag, str) and _local(c) == step:
                    found = c
                    break
            if found is None:
                ok = False
                break
            cur = found
        if ok and cur is not None:
            t = (cur.text or "").strip()
            if t:
                return t
    return ""


def _int(val: str | None) -> int | None:
    if val is None or val == "":
        return None
    try:
        return int(round(float(str(val).replace(",", "").strip())))
    except ValueError:
        return None


def _float(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        return float(str(val).replace(",", "").strip())
    except ValueError:
        return None


def _bool_ind(val: str | None) -> int:
    if not val:
        return 0
    v = val.strip().lower()
    return 1 if v in ("x", "true", "1", "yes") else 0


def _extract_business_name(el: etree._Element | None) -> str:
    if el is None:
        return ""
    parts = []
    for tag in ("BusinessNameLine1Txt", "BusinessNameLine2Txt", "BusinessNameLine1", "BusinessNameLine2"):
        t = _text(el, tag)
        if t:
            parts.append(t)
    if parts:
        return " ".join(parts)
    for container in (
        "BusinessName", "DisregardedEntityName", "RelatedOrganizationName",
        "OtherOrganizationName", "NameOfInterested", "DirectControllingEntityName",
        "ContractorName", "Name",
    ):
        for c in el:
            if isinstance(c.tag, str) and _local(c) == container:
                sub = _extract_business_name(c)
                if sub:
                    return sub
                t = (c.text or "").strip()
                if t:
                    return t
    return ""


def _extract_person_or_biz(el: etree._Element | None) -> str:
    if el is None:
        return ""
    p = _text(el, "PersonNm", "NamePerson", "PersonFullNm")
    if p:
        return p
    p = _nested_text(
        el,
        ("NameOfInterested", "PersonNm"),
        ("NameOfInterested", "BusinessName", "BusinessNameLine1Txt"),
        ("NameOfInterested", "BusinessName", "BusinessNameLine1"),
        ("BusinessName", "BusinessNameLine1Txt"),
        ("BusinessName", "BusinessNameLine1"),
        ("NameBusiness", "BusinessNameLine1"),
        ("NameOfPerson", "PersonNm"),
    )
    if p:
        return p
    return _extract_business_name(el)


def parse_990_xml(xml_bytes: bytes, ein: str, object_id: str) -> dict[str, Any]:
    """Parse an IRS Form 990 / 990EZ / 990PF XML document into compact structured records."""
    parser = etree.XMLParser(recover=True, huge_tree=True)
    root = etree.fromstring(xml_bytes, parser=parser)
    if root is None:
        raise ValueError("Empty XML root")

    hdr = root.find(".//{*}ReturnHeader")
    rd = root.find(".//{*}ReturnData")
    if rd is None:
        raise ValueError("Missing ReturnData")

    tax_period_end = _text(hdr, "TaxPeriodEndDt", "TaxPeriodEndDate")
    tax_period = tax_period_end.replace("-", "")[:6] if tax_period_end else ""
    tax_year = _text(hdr, "TaxYr", "TaxYear")
    if not tax_year and len(tax_period) >= 4:
        tax_year = tax_period[:4]
    return_type = _text(hdr, "ReturnTypeCd", "ReturnType")
    filer_ein = norm_ein(_nested_text(hdr, ("Filer", "EIN"))) or ein
    filer_name = _nested_text(
        hdr,
        ("Filer", "BusinessName", "BusinessNameLine1Txt"),
        ("Filer", "Name", "BusinessNameLine1"),
    )

    # Locate forms & schedules
    rd_map = _child_map(rd)
    f990 = (rd_map.get("IRS990") or [None])[0]
    f990ez = (rd_map.get("IRS990EZ") or [None])[0]
    f990pf = (rd_map.get("IRS990PF") or [None])[0]
    sched_j = (rd_map.get("IRS990ScheduleJ") or [None])[0]
    sched_l = (rd_map.get("IRS990ScheduleL") or [None])[0]
    sched_r = (rd_map.get("IRS990ScheduleR") or [None])[0]

    # --- 1. Part VIII / IX Financials & Contractors ---
    fin: dict[str, Any] = {
        "ein": filer_ein,
        "object_id": object_id,
        "tax_period": tax_period,
        "tax_year": _int(tax_year),
        "return_type": return_type or ("990" if f990 is not None else "990EZ" if f990ez is not None else "990PF"),
        "filer_name_xml": filer_name,
        "government_grants_amt": None,
        "program_service_revenue_amt": None,
        "total_contributions_amt": None,
        "total_revenue_xml": None,
        "total_expenses_xml": None,
        "program_service_expenses_amt": None,
        "management_general_expenses_amt": None,
        "fundraising_expenses_amt": None,
        "fees_management_amt": None,
        "fees_legal_amt": None,
        "fees_accounting_amt": None,
        "fees_lobbying_amt": None,
        "fees_other_prof_amt": None,
        "employee_cnt": None,
        "volunteer_cnt": None,
        "top_program_revenue_descs": "",
        "top_contractors": [],
    }

    if f990 is not None:
        fin["government_grants_amt"] = _int(_text(f990, "GovernmentGrantsAmt", "GovernmentGrants"))
        fin["program_service_revenue_amt"] = _int(
            _text(f990, "TotalProgramServiceRevenueAmt", "CYProgramServiceRevenueAmt", "TotalProgramServiceRevenue")
        )
        fin["total_contributions_amt"] = _int(
            _text(f990, "TotalContributionsAmt", "CYContributionsGrantsAmt", "TotalContributions")
        )
        fin["total_revenue_xml"] = _int(
            _text(f990, "CYTotalRevenueAmt")
            or _nested_text(f990, ("TotalRevenueGrp", "TotalRevenueColumnAmt"), ("TotalRevenue", "TotalRevenueColumn"))
        )
        fin["total_expenses_xml"] = _int(
            _text(f990, "CYTotalExpensesAmt")
            or _nested_text(f990, ("TotalFunctionalExpensesGrp", "TotalAmt"), ("TotalFunctionalExpenses", "Total"))
        )
        fin["program_service_expenses_amt"] = _int(
            _text(f990, "TotalProgramServiceExpensesAmt")
            or _nested_text(f990, ("TotalFunctionalExpensesGrp", "ProgramServicesAmt"), ("TotalFunctionalExpenses", "ProgramServices"))
        )
        fin["management_general_expenses_amt"] = _int(
            _nested_text(f990, ("TotalFunctionalExpensesGrp", "ManagementAndGeneralAmt"), ("TotalFunctionalExpenses", "ManagementAndGeneral"))
        )
        fin["fundraising_expenses_amt"] = _int(
            _text(f990, "CYTotalFundraisingExpenseAmt")
            or _nested_text(f990, ("TotalFunctionalExpensesGrp", "FundraisingAmt"), ("TotalFunctionalExpenses", "Fundraising"))
        )
        fin["fees_management_amt"] = _int(
            _nested_text(f990, ("FeesForServicesManagementGrp", "TotalAmt"), ("FeesForServicesManagement", "Total"))
        )
        fin["fees_legal_amt"] = _int(
            _nested_text(f990, ("FeesForServicesLegalGrp", "TotalAmt"), ("FeesForServicesLegal", "Total"))
        )
        fin["fees_accounting_amt"] = _int(
            _nested_text(f990, ("FeesForServicesAccountingGrp", "TotalAmt"), ("FeesForServicesAccounting", "Total"))
        )
        fin["fees_lobbying_amt"] = _int(
            _nested_text(f990, ("FeesForServicesLobbyingGrp", "TotalAmt"), ("FeesForServicesLobbying", "Total"))
        )
        fin["fees_other_prof_amt"] = _int(
            _nested_text(f990, ("FeesForServicesOtherGrp", "TotalAmt"), ("FeesForServicesOther", "Total"))
        )
        fin["employee_cnt"] = _int(_text(f990, "TotalEmployeeCnt", "EmployeeCnt", "TotalNbrEmployees"))
        fin["volunteer_cnt"] = _int(_text(f990, "TotalVolunteersCnt", "TotalNbrVolunteers"))

        # Top program service revenue lines
        prog_lines = []
        for g in f990.findall("{*}ProgramServiceRevenueGrp") + f990.findall("{*}ProgramServiceRevenue"):
            desc = _text(g, "Desc", "Description")
            amt = _int(_text(g, "TotalRevenueColumnAmt", "TotalRevenueColumn"))
            if desc and amt is not None:
                prog_lines.append((amt, f"{desc}: ${amt:,}"))
        prog_lines.sort(reverse=True)
        fin["top_program_revenue_descs"] = "; ".join(s for _, s in prog_lines[:5])

        # Independent contractors (> $100k)
        contractors = []
        for g in f990.findall("{*}ContractorCompensationGrp") + f990.findall("{*}CompensationOfHighestPaidCntr"):
            cname = _extract_person_or_biz(g)
            svc = _text(g, "ServicesDesc", "DescriptionOfServices")
            amt = _int(_text(g, "CompensationAmt", "Compensation"))
            if cname or amt is not None:
                contractors.append({"name": cname, "service": svc, "amount": amt})
        fin["top_contractors"] = contractors[:10]

    elif f990ez is not None:
        fin["program_service_revenue_amt"] = _int(_text(f990ez, "ProgramServiceRevenueAmt", "ProgramServiceRevenue"))
        fin["total_contributions_amt"] = _int(_text(f990ez, "ContributionsGiftsGrantsEtcAmt", "ContributionsGiftsGrantsEtc"))
        fin["total_revenue_xml"] = _int(_text(f990ez, "TotalRevenueAmt", "TotalRevenue"))
        fin["total_expenses_xml"] = _int(_text(f990ez, "TotalExpensesAmt", "TotalExpenses"))
        fin["fees_other_prof_amt"] = _int(_text(f990ez, "FeesAndOtherPymtToIndContractAmt"))
    elif f990pf is not None:
        fin["total_revenue_xml"] = _int(_nested_text(f990pf, ("AnalysisOfRevenueAndExpenses", "TotalRevAndExpnssAmt")))
        fin["total_expenses_xml"] = _int(_nested_text(f990pf, ("AnalysisOfRevenueAndExpenses", "TotalExpensesRevAndExpnssAmt")))

    # --- 2. Part VII & Schedule J People ---
    people: list[dict[str, Any]] = []
    people_by_norm: dict[str, dict[str, Any]] = {}

    if f990 is not None:
        for g in f990.findall("{*}Form990PartVIISectionAGrp") + f990.findall("{*}Form990PartVIISectionA"):
            pname = _extract_person_or_biz(g)
            if not pname:
                continue
            r_org = _int(_text(g, "ReportableCompFromOrgAmt", "ReportableCompFromOrganization")) or 0
            r_rel = _int(_text(g, "ReportableCompFromRltdOrgAmt", "ReportableCompFromRelatedOrgs")) or 0
            oth = _int(_text(g, "OtherCompensationAmt", "OtherCompensation")) or 0
            row = {
                "ein": filer_ein,
                "object_id": object_id,
                "tax_period": tax_period,
                "tax_year": fin["tax_year"],
                "return_type": fin["return_type"],
                "source_section": "PartVII",
                "person_name": pname,
                "title": _text(g, "TitleTxt", "Title"),
                "avg_hours_per_week": _float(_text(g, "AverageHoursPerWeekRt", "AverageHoursPerWeek")),
                "avg_hours_related_org": _float(_text(g, "AverageHoursPerWeekRltdOrgRt", "AverageHoursPerWeekRelated")),
                "is_trustee_or_director": _bool_ind(
                    _text(g, "IndividualTrusteeOrDirectorInd", "IndividualTrusteeOrDirector", "InstitutionalTrusteeInd")
                ),
                "is_officer": _bool_ind(_text(g, "OfficerInd", "Officer")),
                "is_key_employee": _bool_ind(_text(g, "KeyEmployeeInd", "KeyEmployee")),
                "is_highest_compensated": _bool_ind(_text(g, "HighestCompensatedEmployeeInd", "HighestCompensatedEmployee")),
                "is_former": _bool_ind(_text(g, "FormerOfcrDirectorTrusteeInd", "Former")),
                "reportable_comp_org": r_org,
                "reportable_comp_related": r_rel,
                "other_comp": oth,
                "total_comp": r_org + r_rel + oth,
                "sched_j_base_comp": None,
                "sched_j_bonus_comp": None,
                "sched_j_other_reportable_comp": None,
                "sched_j_deferred_comp": None,
                "sched_j_nontaxable_benefits": None,
                "sched_j_total_comp": None,
            }
            people.append(row)
            people_by_norm[norm_name(pname)] = row

    elif f990ez is not None:
        for g in f990ez.findall("{*}OfficerDirectorTrusteeEmplGrp") + f990ez.findall("{*}OfficerDirectorTrusteeKeyEmpl"):
            pname = _extract_person_or_biz(g)
            if not pname:
                continue
            r_org = _int(_text(g, "CompensationAmt", "Compensation")) or 0
            oth = (_int(_text(g, "EmployeeBenefitProgramAmt", "ContriToEmplBenefitPlansEtc")) or 0) + (
                _int(_text(g, "ExpenseAccountOtherAllwncAmt", "ExpenseAccountOtherAllowances")) or 0
            )
            people.append(
                {
                    "ein": filer_ein,
                    "object_id": object_id,
                    "tax_period": tax_period,
                    "tax_year": fin["tax_year"],
                    "return_type": "990EZ",
                    "source_section": "PartIV_990EZ",
                    "person_name": pname,
                    "title": _text(g, "TitleTxt", "Title"),
                    "avg_hours_per_week": _float(_text(g, "AverageHrsPerWkDevotedToPosRt", "AvgHoursPerWkDevotedToPosition")),
                    "avg_hours_related_org": None,
                    "is_trustee_or_director": 0,
                    "is_officer": 1,
                    "is_key_employee": 0,
                    "is_highest_compensated": 0,
                    "is_former": 0,
                    "reportable_comp_org": r_org,
                    "reportable_comp_related": 0,
                    "other_comp": oth,
                    "total_comp": r_org + oth,
                    "sched_j_base_comp": None,
                    "sched_j_bonus_comp": None,
                    "sched_j_other_reportable_comp": None,
                    "sched_j_deferred_comp": None,
                    "sched_j_nontaxable_benefits": None,
                    "sched_j_total_comp": None,
                }
            )
    elif f990pf is not None:
        for g in f990pf.findall(".//{*}OfficerDirTrstKeyEmplGrp") + f990pf.findall(".//{*}OfficerDirTrstKeyEmpl"):
            pname = _extract_person_or_biz(g)
            if not pname:
                continue
            r_org = _int(_text(g, "CompensationAmt", "Compensation")) or 0
            oth = _int(_text(g, "EmployeeBenefitProgramAmt", "ContriToEmplBenefitPlansEtc")) or 0
            people.append(
                {
                    "ein": filer_ein,
                    "object_id": object_id,
                    "tax_period": tax_period,
                    "tax_year": fin["tax_year"],
                    "return_type": "990PF",
                    "source_section": "PartVIII_990PF",
                    "person_name": pname,
                    "title": _text(g, "TitleTxt", "Title"),
                    "avg_hours_per_week": _float(_text(g, "AverageHrsPerWkDevotedToPosRt", "AvgHoursPerWkDevotedToPosition")),
                    "avg_hours_related_org": None,
                    "is_trustee_or_director": 1,
                    "is_officer": 1,
                    "is_key_employee": 0,
                    "is_highest_compensated": 0,
                    "is_former": 0,
                    "reportable_comp_org": r_org,
                    "reportable_comp_related": 0,
                    "other_comp": oth,
                    "total_comp": r_org + oth,
                    "sched_j_base_comp": None,
                    "sched_j_bonus_comp": None,
                    "sched_j_other_reportable_comp": None,
                    "sched_j_deferred_comp": None,
                    "sched_j_nontaxable_benefits": None,
                    "sched_j_total_comp": None,
                }
            )

    # Merge Schedule J details onto matching Part VII person (avoids double-counting compensation)
    if sched_j is not None:
        for g in sched_j.findall("{*}RltdOrgOfficerTrstKeyEmplGrp") + sched_j.findall("{*}Form990ScheduleJPartII"):
            pname = _extract_person_or_biz(g)
            if not pname:
                continue
            base = (_int(_text(g, "BaseCompensationFilingOrgAmt", "BaseCompensationFilingOrg")) or 0) + (
                _int(_text(g, "CompensationBasedOnRltdOrgsAmt", "CompBasedOnRelatedOrgs")) or 0
            )
            bonus = (_int(_text(g, "BonusFilingOrganizationAmount", "BonusFilingOrg")) or 0) + (
                _int(_text(g, "BonusRelatedOrganizationsAmt", "BonusRelatedOrgs")) or 0
            )
            oth_rep = (_int(_text(g, "OtherCompensationFilingOrgAmt", "OtherCompensationFilingOrg")) or 0) + (
                _int(_text(g, "OtherCompensationRltdOrgsAmt", "OtherCompensationRelatedOrgs")) or 0
            )
            def_c = (_int(_text(g, "DeferredCompensationFlngOrgAmt", "DeferredCompFilingOrg")) or 0) + (
                _int(_text(g, "DeferredCompRltdOrgsAmt", "DeferredCompRelatedOrgs")) or 0
            )
            nontax = (_int(_text(g, "NontaxableBenefitsFilingOrgAmt", "NontaxableBenefitsFilingOrg")) or 0) + (
                _int(_text(g, "NontaxableBenefitsRltdOrgsAmt", "NontaxableBenefitsRelatedOrgs")) or 0
            )
            tot_j = (_int(_text(g, "TotalCompensationFilingOrgAmt", "TotalCompensationFilingOrg")) or 0) + (
                _int(_text(g, "TotalCompensationRltdOrgsAmt", "TotalCompensationRelatedOrgs")) or 0
            )
            pnorm = norm_name(pname)
            if pnorm in people_by_norm:
                row = people_by_norm[pnorm]
                row["source_section"] = "PartVII+ScheduleJ"
                row["sched_j_base_comp"] = base
                row["sched_j_bonus_comp"] = bonus
                row["sched_j_other_reportable_comp"] = oth_rep
                row["sched_j_deferred_comp"] = def_c
                row["sched_j_nontaxable_benefits"] = nontax
                row["sched_j_total_comp"] = tot_j
            else:
                people.append(
                    {
                        "ein": filer_ein,
                        "object_id": object_id,
                        "tax_period": tax_period,
                        "tax_year": fin["tax_year"],
                        "return_type": fin["return_type"],
                        "source_section": "ScheduleJ",
                        "person_name": pname,
                        "title": _text(g, "TitleTxt", "Title"),
                        "avg_hours_per_week": None,
                        "avg_hours_related_org": None,
                        "is_trustee_or_director": 0,
                        "is_officer": 0,
                        "is_key_employee": 0,
                        "is_highest_compensated": 1,
                        "is_former": 0,
                        "reportable_comp_org": base + bonus + oth_rep,
                        "reportable_comp_related": 0,
                        "other_comp": def_c + nontax,
                        "total_comp": tot_j or (base + bonus + oth_rep + def_c + nontax),
                        "sched_j_base_comp": base,
                        "sched_j_bonus_comp": bonus,
                        "sched_j_other_reportable_comp": oth_rep,
                        "sched_j_deferred_comp": def_c,
                        "sched_j_nontaxable_benefits": nontax,
                        "sched_j_total_comp": tot_j,
                    }
                )

    # --- 3. Schedule L Insider / Interested-Person Transactions & Loans ---
    sched_l_rows: list[dict[str, Any]] = []

    def _add_sched_l(row: dict[str, Any]) -> None:
        # Drop empty tax-software placeholder elements (e.g. <DisqualifiedPersonExBnftTrGrp><TransactionCorrectedInd>false</...>)
        if not (
            row["person_or_entity_name"]
            or row["relationship"]
            or row["purpose_or_desc"]
            or row["amount"] is not None
            or row["balance_due"] is not None
            or row["original_principal"] is not None
        ):
            return
        sched_l_rows.append(row)

    if sched_l is not None:
        # Part I Excess Benefit
        for g in sched_l.findall("{*}DisqualifiedPersonExBnftTrGrp") + sched_l.findall("{*}Form990ScheduleLPartI"):
            pname = _extract_person_or_biz(g) or _nested_text(
                g,
                ("DisqualifiedPersonName", "PersonNm"),
                ("DisqualifiedPersonName", "BusinessName", "BusinessNameLine1Txt"),
                ("DisqualifiedPersonName", "BusinessName", "BusinessNameLine1"),
            )
            _add_sched_l(
                {
                    "ein": filer_ein,
                    "object_id": object_id,
                    "tax_period": tax_period,
                    "tax_year": fin["tax_year"],
                    "part": "PartI_ExcessBenefit",
                    "person_or_entity_name": pname,
                    "relationship": _text(g, "RelationshipWithOrgTxt", "RelationshipDescriptionTxt", "Relationship"),
                    "purpose_or_desc": _text(g, "TransactionDesc", "DescriptionOfTransaction"),
                    "amount": _int(_text(g, "ExcessBenefitAmt")),
                    "balance_due": None,
                    "original_principal": None,
                    "default_ind": "",
                    "approved_by_board_ind": "",
                    "written_agreement_ind": "",
                    "sharing_revenues_ind": "",
                }
            )
        # Part II Loans
        for g in (
            sched_l.findall("{*}LoanInvolveInterestedPrsnGrp")
            + sched_l.findall("{*}LoansBtwnOrgInterestedPrsnGrp")
            + sched_l.findall("{*}Form990ScheduleLPartII")
        ):
            _add_sched_l(
                {
                    "ein": filer_ein,
                    "object_id": object_id,
                    "tax_period": tax_period,
                    "tax_year": fin["tax_year"],
                    "part": "PartII_Loans",
                    "person_or_entity_name": _extract_person_or_biz(g),
                    "relationship": _text(g, "RelationshipWithOrgTxt", "Relationship"),
                    "purpose_or_desc": _text(g, "LoanPurposeTxt", "LoanPurpose"),
                    "amount": _int(_text(g, "BalanceDueAmt", "BalanceDue")),
                    "balance_due": _int(_text(g, "BalanceDueAmt", "BalanceDue")),
                    "original_principal": _int(_text(g, "OriginalPrincipalAmt", "OriginalPrincipalAmount")),
                    "default_ind": _text(g, "DefaultInd", "Default"),
                    "approved_by_board_ind": _text(g, "BoardOrCommitteeApprovalInd", "ApprovedByBoard"),
                    "written_agreement_ind": _text(g, "WrittenAgreementInd", "WrittenAgreement"),
                    "sharing_revenues_ind": "",
                }
            )
        # Part III Grants/Assistance
        for g in sched_l.findall("{*}GrntAsstBnftInterestedPrsnGrp") + sched_l.findall("{*}Form990ScheduleLPartIII"):
            _add_sched_l(
                {
                    "ein": filer_ein,
                    "object_id": object_id,
                    "tax_period": tax_period,
                    "tax_year": fin["tax_year"],
                    "part": "PartIII_Grants",
                    "person_or_entity_name": _extract_person_or_biz(g),
                    "relationship": _text(g, "RelationshipWithOrgTxt", "RelationshipWithOrganization"),
                    "purpose_or_desc": _text(g, "TypeOfAssistanceTxt", "PurposeOfAssistanceTxt", "TypeOfAssistance"),
                    "amount": _int(_text(g, "CashGrantAmt", "AmountOfGrant")),
                    "balance_due": None,
                    "original_principal": None,
                    "default_ind": "",
                    "approved_by_board_ind": "",
                    "written_agreement_ind": "",
                    "sharing_revenues_ind": "",
                }
            )
        # Part IV Business Transactions
        for g in sched_l.findall("{*}BusTrInvolveInterestedPrsnGrp") + sched_l.findall("{*}Form990ScheduleLPartIV"):
            _add_sched_l(
                {
                    "ein": filer_ein,
                    "object_id": object_id,
                    "tax_period": tax_period,
                    "tax_year": fin["tax_year"],
                    "part": "PartIV_BusinessTxn",
                    "person_or_entity_name": _extract_person_or_biz(g),
                    "relationship": _text(g, "RelationshipDescriptionTxt", "Relationship"),
                    "purpose_or_desc": _text(g, "TransactionDesc", "DescriptionOfTransaction"),
                    "amount": _int(_text(g, "TransactionAmt", "AmountOfTransaction")),
                    "balance_due": None,
                    "original_principal": None,
                    "default_ind": "",
                    "approved_by_board_ind": "",
                    "written_agreement_ind": "",
                    "sharing_revenues_ind": _text(g, "SharingOfRevenuesInd", "SharingOfRevenues"),
                }
            )

    # --- 4. Schedule R Related Organizations & Transactions ---
    sched_r_rows: list[dict[str, Any]] = []
    if sched_r is not None:
        r_specs = [
            ("PartI_DisregardedEntity", ("IdDisregardedEntitiesGrp", "Form990ScheduleRPartI")),
            ("PartII_TaxExemptOrg", ("IdRelatedTaxExemptOrgGrp", "Form990ScheduleRPartII")),
            ("PartIII_Partnership", ("IdRelatedOrgTxblPartnershipGrp", "Form990ScheduleRPartIII")),
            ("PartIV_CorpOrTrust", ("IdRelatedOrgTxblCorpTrGrp", "Form990ScheduleRPartIV")),
        ]
        for part_label, tag_names in r_specs:
            nodes = []
            for tn in tag_names:
                nodes.extend(sched_r.findall(f"{{*}}{tn}"))
            for g in nodes:
                rname = _extract_business_name(g)
                rein = norm_ein(_text(g, "EIN"))
                rcity = _nested_text(g, ("USAddress", "CityNm"), ("AddressUS", "City"))
                rstate = _nested_text(g, ("USAddress", "StateAbbreviationCd"), ("AddressUS", "State"))
                ctrl = _nested_text(
                    g,
                    ("DirectControllingEntityName", "BusinessNameLine1Txt"),
                    ("DirectControllingEntityName", "BusinessNameLine1"),
                ) or _text(g, "DirectControllingEntityNA")
                sched_r_rows.append(
                    {
                        "ein": filer_ein,
                        "object_id": object_id,
                        "tax_period": tax_period,
                        "tax_year": fin["tax_year"],
                        "part": part_label,
                        "related_name": rname,
                        "related_ein": rein,
                        "related_city": rcity,
                        "related_state": rstate,
                        "primary_activity": _text(g, "PrimaryActivitiesTxt", "PrimaryActivities"),
                        "legal_domicile_state": _text(g, "LegalDomicileStateCd", "LegalDomicileState"),
                        "exempt_code_section": _text(g, "ExemptCodeSectionTxt", "ExemptCodeSection"),
                        "direct_controlling_entity": ctrl,
                        "entity_type": _text(g, "EntityTypeTxt", "TypeOfEntity"),
                        "total_income": _int(_text(g, "TotalIncomeAmt", "TotalIncome")),
                        "end_of_year_assets": _int(_text(g, "EndOfYearAssetsAmt", "EndOfYearAssets")),
                        "ownership_pct": _float(_text(g, "PercentageOwnershipRt", "PercentageOwnership")),
                        "transaction_type": "",
                        "transaction_amount": None,
                        "transaction_method": "",
                    }
                )
        for g in sched_r.findall("{*}TransactionsRelatedOrgGrp") + sched_r.findall("{*}Form990ScheduleRPartV"):
            rname = _extract_business_name(g)
            sched_r_rows.append(
                {
                    "ein": filer_ein,
                    "object_id": object_id,
                    "tax_period": tax_period,
                    "tax_year": fin["tax_year"],
                    "part": "PartV_Transaction",
                    "related_name": rname,
                    "related_ein": "",
                    "related_city": "",
                    "related_state": "",
                    "primary_activity": "",
                    "legal_domicile_state": "",
                    "exempt_code_section": "",
                    "direct_controlling_entity": "",
                    "entity_type": "",
                    "total_income": None,
                    "end_of_year_assets": None,
                    "ownership_pct": None,
                    "transaction_type": _text(g, "TransactionTypeTxt", "TransactionType"),
                    "transaction_amount": _int(_text(g, "InvolvedAmt", "AmountInvolved")),
                    "transaction_method": _text(g, "MethodOfAmountDeterminationTxt", "MethodOfAmtDetermination"),
                }
            )

    return {
        "object_id": object_id,
        "ein": filer_ein,
        "status": "ok",
        "financials": fin,
        "people": people,
        "schedule_l": sched_l_rows,
        "schedule_r": sched_r_rows,
    }


def fetch_xml_via_irs_range(
    client: httpx.Client,
    year: int,
    batch_id: str,
    object_id: str,
    cd_cache: dict[str, dict[bytes, tuple[bytes, int, int]]],
    cd_lock: threading.Lock,
) -> bytes | None:
    """Fallback: read ONLY the ZIP central directory + single XML entry via HTTP Range
    from apps.irs.gov (never downloads the full ZIP to disk). Uses unzip -p on a tiny
    in-memory single-entry synthetic ZIP to support IRS Deflate64 compression.
    """
    if not year or not batch_id:
        return None
    url = IRS_ZIP_URL.format(year=year, batch_id=batch_id)
    with cd_lock:
        index = cd_cache.get(url)
    if index is None:
        try:
            head = client.head(url, timeout=20.0)
            if head.status_code != 200 or "content-length" not in head.headers:
                return None
            size = int(head.headers["content-length"])
            tail_start = max(0, size - 65536)
            tail = client.get(url, headers={"Range": f"bytes={tail_start}-{size - 1}"}, timeout=30.0).content
            eocd = tail.rfind(b"PK\x05\x06")
            if eocd < 0:
                return None
            cd_size, cd_offset = struct.unpack_from("<II", tail, eocd + 12)
            # Guard against huge CD or ZIP64 sentinel
            if cd_size == 0xFFFFFFFF or cd_offset == 0xFFFFFFFF or cd_size > 25_000_000:
                return None
            cd = client.get(url, headers={"Range": f"bytes={cd_offset}-{cd_offset + cd_size - 1}"}, timeout=60.0).content
            parsed_index: dict[bytes, tuple[bytes, int, int]] = {}
            pos = 0
            while pos + 46 <= len(cd) and cd[pos : pos + 4] == b"PK\x01\x02":
                vals = struct.unpack_from("<HHHHHHIIIHHHHHII", cd, pos + 4)
                comp_size = vals[7]
                fn_len, ex_len, cm_len = vals[9], vals[10], vals[11]
                lfh_off = vals[15]
                rec_end = pos + 46 + fn_len + ex_len + cm_len
                fn = cd[pos + 46 : pos + 46 + fn_len]
                base = fn.rsplit(b"/", 1)[-1]
                parsed_index[base] = (cd[pos:rec_end], comp_size, lfh_off)
                pos = rec_end
            with cd_lock:
                cd_cache[url] = parsed_index
            index = parsed_index
        except Exception:
            return None

    target = f"{object_id}_public.xml".encode("ascii")
    entry = index.get(target)
    if not entry:
        return None
    cd_entry, comp_size, lfh_off = entry
    try:
        chunk = client.get(
            url,
            headers={"Range": f"bytes={lfh_off}-{lfh_off + 30 + 256 + comp_size}"},
            timeout=30.0,
        ).content
        lfn_len, lex_len = struct.unpack_from("<HH", chunk, 26)
        local_rec = chunk[: 30 + lfn_len + lex_len + comp_size]
        patched_cd = cd_entry[:42] + struct.pack("<I", 0) + cd_entry[46:]
        eocd_rec = struct.pack("<4sHHHHIIH", b"PK\x05\x06", 0, 0, 1, 1, len(patched_cd), len(local_rec), 0)
        syn_zip = local_rec + patched_cd + eocd_rec
        with tempfile.NamedTemporaryFile(suffix=".zip", delete=False) as tf:
            tf.write(syn_zip)
            tpath = tf.name
        try:
            return subprocess.check_output(["unzip", "-p", tpath], stderr=subprocess.DEVNULL, timeout=15)
        finally:
            try:
                os.unlink(tpath)
            except OSError:
                pass
    except Exception:
        return None


def fetch_and_parse_xmls(
    xml_targets_by_ein: dict[str, list[dict[str, Any]]],
    cache_path: Path,
    max_per_ein: int = 3,
    workers: int = 10,
) -> tuple[dict[str, dict[str, Any]], dict[str, int]]:
    """Fetch up to `max_per_ein` XML e-files per matched EIN from GivingTuesday S3
    (with IRS HTTP Range fallback for 2026-only EINs), parse in memory, and cache
    compact JSON results in `cache_path`.
    """
    existing = load_jsonl_cache(cache_path, "object_id")
    writer = SafeJSONLWriter(cache_path)
    limiter = RateLimiter(25.0)  # Public S3 easily handles 25 req/s
    cd_cache: dict[str, dict[bytes, tuple[bytes, int, int]]] = {}
    cd_lock = threading.Lock()

    # Build per-EIN queue so each EIN aims for up to max_per_ein successfully parsed XMLs
    eins_list = sorted(xml_targets_by_ein.keys())
    print(f"[xml] Fetching & parsing up to {max_per_ein} XML filings per EIN for {len(eins_list):,} EINs...", flush=True)

    stats = Counter()
    t0 = time.time()
    done_eins = 0

    def process_ein(ein: str) -> None:
        cands = xml_targets_by_ein[ein]
        ok_for_ein = 0
        fallback_cands = []
        for item in cands:
            if ok_for_ein >= max_per_ein:
                break
            oid = item["object_id"]
            if oid in existing:
                if existing[oid].get("status") == "ok":
                    ok_for_ein += 1
                    stats["cached_ok"] += 1
                else:
                    stats["cached_miss"] += 1
                    fallback_cands.append(item)
                continue
            resp = http_get_retry(client, GT_XML_URL.format(object_id=oid), limiter=limiter, allow_404=True, max_retries=3)
            if resp is not None and resp.status_code == 200 and resp.content:
                try:
                    parsed = parse_990_xml(resp.content, ein, oid)
                    parsed["xml_source"] = "givingtuesday_s3"
                    existing[oid] = parsed
                    writer.append(parsed)
                    ok_for_ein += 1
                    stats["fetched_s3_ok"] += 1
                except Exception as exc:
                    err = {"object_id": oid, "ein": ein, "status": "parse_error", "error": str(exc)[:200]}
                    existing[oid] = err
                    writer.append(err)
                    stats["parse_error"] += 1
            else:
                fallback_cands.append(item)

        # If an EIN got ZERO S3 hits (e.g. brand-new 2026-only filer), try IRS Range ZIP fallback on its top item
        if ok_for_ein == 0 and fallback_cands:
            for item in fallback_cands[:1]:
                oid = item["object_id"]
                if oid in existing and existing[oid].get("status") == "ok":
                    ok_for_ein += 1
                    break
                xml_bytes = fetch_xml_via_irs_range(
                    client,
                    int(item.get("index_year") or 0),
                    item.get("xml_batch_id") or "",
                    oid,
                    cd_cache,
                    cd_lock,
                )
                if xml_bytes:
                    try:
                        parsed = parse_990_xml(xml_bytes, ein, oid)
                        parsed["xml_source"] = "irs_range_zip"
                        existing[oid] = parsed
                        writer.append(parsed)
                        ok_for_ein += 1
                        stats["fetched_irs_range_ok"] += 1
                    except Exception as exc:
                        err = {"object_id": oid, "ein": ein, "status": "parse_error", "error": str(exc)[:200]}
                        existing[oid] = err
                        writer.append(err)
                        stats["parse_error"] += 1
                else:
                    if oid not in existing:
                        miss = {"object_id": oid, "ein": ein, "status": "not_found"}
                        existing[oid] = miss
                        writer.append(miss)
                    stats["not_found"] += 1

        if ok_for_ein > 0:
            stats["eins_with_xml"] += 1
        else:
            stats["eins_without_xml"] += 1

    with httpx.Client(
        timeout=30.0,
        headers={"User-Agent": USER_AGENT},
        limits=httpx.Limits(max_connections=workers + 4, max_keepalive_connections=workers + 2),
    ) as client:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(process_ein, e) for e in eins_list]
            for fut in as_completed(futs):
                fut.result()
                done_eins += 1
                if done_eins % 150 == 0 or done_eins == len(eins_list):
                    print(
                        f"[xml] {done_eins:,}/{len(eins_list):,} EINs "
                        f"(ok_eins={stats['eins_with_xml']:,}, s3_ok={stats['fetched_s3_ok']:,}, "
                        f"cached_ok={stats['cached_ok']:,}, irs_ok={stats['fetched_irs_range_ok']:,}, "
                        f"elapsed={time.time() - t0:.1f}s)",
                        flush=True,
                    )

    writer.close()
    return existing, dict(stats)


# ---------------------------------------------------------------------------
# Stage 6: Write all output JSONL, CSV, and summary.json files
# ---------------------------------------------------------------------------

def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def write_outputs(
    out_dir: Path,
    facs: list[dict[str, Any]],
    matches: list[dict[str, Any]],
    matched_eins: set[str],
    eobmf_by_ein: dict[str, dict[str, Any]],
    pp_orgs: dict[str, dict[str, Any]],
    xml_targets_by_ein: dict[str, list[dict[str, Any]]],
    xml_parsed: dict[str, dict[str, Any]],
    xml_stats: dict[str, int],
    nppes_legal_count: int,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)

    # Gather parsed XMLs belonging to matched_eins
    ok_xmls_by_ein: dict[str, list[dict[str, Any]]] = defaultdict(list)
    ok_xml_by_ein_tp: dict[tuple[str, str], dict[str, Any]] = {}
    for ein in matched_eins:
        for item in xml_targets_by_ein.get(ein, []):
            rec = xml_parsed.get(item["object_id"])
            if rec and rec.get("status") == "ok":
                ok_xmls_by_ein[ein].append(rec)
                tp = (rec.get("financials") or {}).get("tax_period") or item.get("tax_period") or ""
                if tp and (ein, tp) not in ok_xml_by_ein_tp:
                    ok_xml_by_ein_tp[(ein, tp)] = rec

    # 1. irs990_orgs.jsonl
    orgs_rows: list[dict[str, Any]] = []
    org_name_by_ein: dict[str, str] = {}
    for ein in sorted(matched_eins):
        eo = eobmf_by_ein.get(ein) or {}
        pp_wrap = pp_orgs.get(ein) or {}
        pp_data = pp_wrap.get("data") or {}
        org = pp_data.get("organization") or {}
        filings_wd = pp_data.get("filings_with_data") or []
        filings_wod = pp_data.get("filings_without_data") or []

        latest_f = filings_wd[0] if filings_wd else {}
        name = (org.get("name") or eo.get("name") or "").strip()
        org_name_by_ein[ein] = name

        orec = {
            "ein": ein,
            "ein_formatted": fmt_ein(ein),
            "name": name,
            "sort_name": (org.get("sort_name") or eo.get("sort_name") or "").strip(),
            "care_of_name": (org.get("careofname") or eo.get("ico") or "").strip(),
            "address": (org.get("address") or eo.get("street") or "").strip(),
            "city": (org.get("city") or eo.get("city") or "").strip(),
            "state": (org.get("state") or eo.get("state") or "").upper(),
            "zipcode": (org.get("zipcode") or eo.get("zip") or "").strip(),
            "subsection_code": org.get("subsection_code") if org.get("subsection_code") is not None else _int(eo.get("subsection")),
            "ntee_code": (org.get("ntee_code") or eo.get("ntee_code") or "").strip(),
            "ruling_date": (org.get("ruling_date") or eo.get("ruling") or "").strip(),
            "tax_period": (org.get("tax_period") or eo.get("tax_period") or "").strip(),
            "asset_amount": org.get("asset_amount") if org.get("asset_amount") is not None else _int(eo.get("asset_amt")),
            "income_amount": org.get("income_amount") if org.get("income_amount") is not None else _int(eo.get("income_amt")),
            "revenue_amount": org.get("revenue_amount") if org.get("revenue_amount") is not None else _int(eo.get("revenue_amt")),
            "latest_totrevenue": latest_f.get("totrevenue"),
            "latest_totfuncexpns": latest_f.get("totfuncexpns"),
            "latest_totassetsend": latest_f.get("totassetsend"),
            "latest_totnetassetend": latest_f.get("totnetassetend"),
            "latest_compnsatncurrofcr": latest_f.get("compnsatncurrofcr"),
            "latest_tax_prd_yr": latest_f.get("tax_prd_yr"),
            "latest_object_id": str(org.get("latest_object_id") or "").strip(),
            "propublica_filings_with_data_count": len(filings_wd),
            "propublica_filings_without_data_count": len(filings_wod),
            "xml_filings_parsed_count": len(ok_xmls_by_ein.get(ein, [])),
            "propublica_url": f"https://projects.propublica.org/nonprofits/organizations/{int(ein)}",
        }
        orgs_rows.append(orec)

    orgs_path = out_dir / "irs990_orgs.jsonl"
    with orgs_path.open("w", encoding="utf-8") as f:
        for o in orgs_rows:
            f.write(json.dumps(o, ensure_ascii=False) + "\n")

    # 2. facility_990_matches.jsonl & .csv (refresh canonical org_name from PP/EO)
    matches.sort(key=lambda m: (m["facility_id"], -TIER_RANK[m["confidence_tier"]], -m["match_score"], m["ein"]))
    for m in matches:
        if m["ein"] in org_name_by_ein and org_name_by_ein[m["ein"]]:
            m["org_name"] = org_name_by_ein[m["ein"]]

    matches_jsonl = out_dir / "facility_990_matches.jsonl"
    with matches_jsonl.open("w", encoding="utf-8") as f:
        for m in matches:
            f.write(json.dumps(m, ensure_ascii=False) + "\n")

    match_fields = [
        "facility_id", "facility_name", "facility_city", "facility_state",
        "facility_status", "facility_deaths", "ein", "ein_formatted",
        "org_name", "org_city", "org_state", "ntee_code",
        "confidence_tier", "match_score", "match_source", "matched_query", "match_reason",
    ]
    write_csv(out_dir / "facility_990_matches.csv", match_fields, matches)

    # 3. irs990_filings.csv (all ProPublica historical filings + XML Part VIII/IX enrichment + XML-only newest years)
    filings_rows: list[dict[str, Any]] = []
    for ein in sorted(matched_eins):
        pp_data = (pp_orgs.get(ein) or {}).get("data") or {}
        org = pp_data.get("organization") or {}
        seen_tps: set[str] = set()
        for fitem in (pp_data.get("filings_with_data") or []):
            tp = str(fitem.get("tax_prd") or "")
            seen_tps.add(tp)
            xml_rec = ok_xml_by_ein_tp.get((ein, tp))
            xfin = (xml_rec.get("financials") or {}) if xml_rec else {}
            form_map = {0: "990", 1: "990EZ", 2: "990PF"}
            ft = form_map.get(fitem.get("formtype"), str(fitem.get("formtype") or ""))
            filings_rows.append(
                {
                    "ein": ein,
                    "ein_formatted": fmt_ein(ein),
                    "org_name": org_name_by_ein.get(ein, ""),
                    "tax_period": tp,
                    "tax_year": fitem.get("tax_prd_yr"),
                    "form_type": xfin.get("return_type") or ft,
                    "subsection_code": fitem.get("subseccd") or org.get("subsection_code"),
                    "ntee_code": org.get("ntee_code") or "",
                    "totrevenue": fitem.get("totrevenue"),
                    "totfuncexpns": fitem.get("totfuncexpns"),
                    "totassetsend": fitem.get("totassetsend"),
                    "totliabend": fitem.get("totliabend"),
                    "totnetassetend": fitem.get("totnetassetend"),
                    "totcntrbgfts": fitem.get("totcntrbgfts"),
                    "totprgmrevnue": fitem.get("totprgmrevnue"),
                    "invstmntinc": fitem.get("invstmntinc"),
                    "compnsatncurrofcr": fitem.get("compnsatncurrofcr"),
                    "othrsalwages": fitem.get("othrsalwages"),
                    "payrolltx": fitem.get("payrolltx"),
                    "profndraising": fitem.get("profndraising"),
                    "xml_object_id": xfin.get("object_id") or "",
                    "government_grants_amt": xfin.get("government_grants_amt"),
                    "program_service_revenue_xml": xfin.get("program_service_revenue_amt"),
                    "program_service_expenses_amt": xfin.get("program_service_expenses_amt"),
                    "management_general_expenses_amt": xfin.get("management_general_expenses_amt"),
                    "fundraising_expenses_amt": xfin.get("fundraising_expenses_amt"),
                    "fees_management_amt": xfin.get("fees_management_amt"),
                    "fees_legal_amt": xfin.get("fees_legal_amt"),
                    "fees_accounting_amt": xfin.get("fees_accounting_amt"),
                    "fees_lobbying_amt": xfin.get("fees_lobbying_amt"),
                    "fees_other_prof_amt": xfin.get("fees_other_prof_amt"),
                    "employee_cnt": xfin.get("employee_cnt"),
                    "volunteer_cnt": xfin.get("volunteer_cnt"),
                    "top_program_revenue_descs": xfin.get("top_program_revenue_descs") or "",
                    "top_contractors_json": json.dumps(xfin.get("top_contractors"), ensure_ascii=False)
                    if xfin.get("top_contractors")
                    else "",
                    "pdf_url": fitem.get("pdf_url") or "",
                }
            )
        # Include any newer XML-only filings (e.g. 2025/2026 filings not yet in ProPublica filings_with_data)
        for xml_rec in ok_xmls_by_ein.get(ein, []):
            xfin = xml_rec.get("financials") or {}
            tp = xfin.get("tax_period") or ""
            if tp and tp in seen_tps:
                continue
            seen_tps.add(tp)
            filings_rows.append(
                {
                    "ein": ein,
                    "ein_formatted": fmt_ein(ein),
                    "org_name": org_name_by_ein.get(ein, ""),
                    "tax_period": tp,
                    "tax_year": xfin.get("tax_year"),
                    "form_type": xfin.get("return_type") or "",
                    "subsection_code": org.get("subsection_code"),
                    "ntee_code": org.get("ntee_code") or "",
                    "totrevenue": xfin.get("total_revenue_xml"),
                    "totfuncexpns": xfin.get("total_expenses_xml"),
                    "totassetsend": None,
                    "totliabend": None,
                    "totnetassetend": None,
                    "totcntrbgfts": xfin.get("total_contributions_amt"),
                    "totprgmrevnue": xfin.get("program_service_revenue_amt"),
                    "invstmntinc": None,
                    "compnsatncurrofcr": None,
                    "othrsalwages": None,
                    "payrolltx": None,
                    "profndraising": None,
                    "xml_object_id": xfin.get("object_id") or "",
                    "government_grants_amt": xfin.get("government_grants_amt"),
                    "program_service_revenue_xml": xfin.get("program_service_revenue_amt"),
                    "program_service_expenses_amt": xfin.get("program_service_expenses_amt"),
                    "management_general_expenses_amt": xfin.get("management_general_expenses_amt"),
                    "fundraising_expenses_amt": xfin.get("fundraising_expenses_amt"),
                    "fees_management_amt": xfin.get("fees_management_amt"),
                    "fees_legal_amt": xfin.get("fees_legal_amt"),
                    "fees_accounting_amt": xfin.get("fees_accounting_amt"),
                    "fees_lobbying_amt": xfin.get("fees_lobbying_amt"),
                    "fees_other_prof_amt": xfin.get("fees_other_prof_amt"),
                    "employee_cnt": xfin.get("employee_cnt"),
                    "volunteer_cnt": xfin.get("volunteer_cnt"),
                    "top_program_revenue_descs": xfin.get("top_program_revenue_descs") or "",
                    "top_contractors_json": json.dumps(xfin.get("top_contractors"), ensure_ascii=False)
                    if xfin.get("top_contractors")
                    else "",
                    "pdf_url": "",
                }
            )

    filing_fields = [
        "ein", "ein_formatted", "org_name", "tax_period", "tax_year", "form_type",
        "subsection_code", "ntee_code", "totrevenue", "totfuncexpns", "totassetsend",
        "totliabend", "totnetassetend", "totcntrbgfts", "totprgmrevnue", "invstmntinc",
        "compnsatncurrofcr", "othrsalwages", "payrolltx", "profndraising",
        "xml_object_id", "government_grants_amt", "program_service_revenue_xml",
        "program_service_expenses_amt", "management_general_expenses_amt",
        "fundraising_expenses_amt", "fees_management_amt", "fees_legal_amt",
        "fees_accounting_amt", "fees_lobbying_amt", "fees_other_prof_amt",
        "employee_cnt", "volunteer_cnt", "top_program_revenue_descs",
        "top_contractors_json", "pdf_url",
    ]
    write_csv(out_dir / "irs990_filings.csv", filing_fields, filings_rows)

    # 4. irs990_people.csv, irs990_schedule_r.csv, irs990_schedule_l.csv
    people_rows: list[dict[str, Any]] = []
    sched_r_rows: list[dict[str, Any]] = []
    sched_l_rows: list[dict[str, Any]] = []
    for ein in sorted(matched_eins):
        oname = org_name_by_ein.get(ein, "")
        for xml_rec in ok_xmls_by_ein.get(ein, []):
            for p in xml_rec.get("people") or []:
                pr = dict(p)
                pr["ein_formatted"] = fmt_ein(ein)
                pr["org_name"] = oname
                people_rows.append(pr)
            for sr in xml_rec.get("schedule_r") or []:
                srr = dict(sr)
                srr["ein_formatted"] = fmt_ein(ein)
                srr["org_name"] = oname
                sched_r_rows.append(srr)
            for sl in xml_rec.get("schedule_l") or []:
                # Also filter empty placeholder rows when reading pre-fix cached xml_parsed.jsonl
                if not (
                    sl.get("person_or_entity_name")
                    or sl.get("relationship")
                    or sl.get("purpose_or_desc")
                    or sl.get("amount") is not None
                    or sl.get("balance_due") is not None
                    or sl.get("original_principal") is not None
                ):
                    continue
                slr = dict(sl)
                slr["ein_formatted"] = fmt_ein(ein)
                slr["org_name"] = oname
                sched_l_rows.append(slr)

    people_fields = [
        "ein", "ein_formatted", "org_name", "object_id", "tax_period", "tax_year",
        "return_type", "source_section", "person_name", "title", "avg_hours_per_week",
        "avg_hours_related_org", "is_trustee_or_director", "is_officer", "is_key_employee",
        "is_highest_compensated", "is_former", "reportable_comp_org",
        "reportable_comp_related", "other_comp", "total_comp",
        "sched_j_base_comp", "sched_j_bonus_comp", "sched_j_other_reportable_comp",
        "sched_j_deferred_comp", "sched_j_nontaxable_benefits", "sched_j_total_comp",
    ]
    write_csv(out_dir / "irs990_people.csv", people_fields, people_rows)

    sched_r_fields = [
        "ein", "ein_formatted", "org_name", "object_id", "tax_period", "tax_year",
        "part", "related_name", "related_ein", "related_city", "related_state",
        "primary_activity", "legal_domicile_state", "exempt_code_section",
        "direct_controlling_entity", "entity_type", "total_income", "end_of_year_assets",
        "ownership_pct", "transaction_type", "transaction_amount", "transaction_method",
    ]
    write_csv(out_dir / "irs990_schedule_r.csv", sched_r_fields, sched_r_rows)

    sched_l_fields = [
        "ein", "ein_formatted", "org_name", "object_id", "tax_period", "tax_year",
        "part", "person_or_entity_name", "relationship", "purpose_or_desc", "amount",
        "balance_due", "original_principal", "default_ind", "approved_by_board_ind",
        "written_agreement_ind", "sharing_revenues_ind",
    ]
    write_csv(out_dir / "irs990_schedule_l.csv", sched_l_fields, sched_l_rows)

    # 5. summary.json
    unique_matched_fids = {m["facility_id"] for m in matches}
    death_matched_fids = {m["facility_id"] for m in matches if m["facility_deaths"] > 0}
    tier_counts = Counter(m["confidence_tier"] for m in matches)
    # Best tier per unique facility
    best_tier_by_fid: dict[int, str] = {}
    for m in matches:
        fid = m["facility_id"]
        t = m["confidence_tier"]
        if fid not in best_tier_by_fid or TIER_RANK[t] > TIER_RANK[best_tier_by_fid[fid]]:
            best_tier_by_fid[fid] = t
    best_tier_counts = Counter(best_tier_by_fid.values())
    source_counts = Counter(m["match_source"] for m in matches)

    eins_with_pp = sum(1 for e in matched_eins if (pp_orgs.get(e) or {}).get("status") == 200)
    eins_with_xml = sum(1 for e in matched_eins if len(ok_xmls_by_ein.get(e, [])) > 0)
    total_xml_parsed = sum(len(v) for v in ok_xmls_by_ein.values())
    eins_with_xml_index = sum(1 for e in matched_eins if len(xml_targets_by_ein.get(e, [])) > 0)

    # Top organizations by latest revenue
    top_orgs = sorted(
        [o for o in orgs_rows if (o.get("latest_totrevenue") or o.get("revenue_amount") or 0) > 0],
        key=lambda o: o.get("latest_totrevenue") or o.get("revenue_amount") or 0,
        reverse=True,
    )[:15]
    # Top compensated individuals (latest filing per EIN)
    latest_tp_by_ein: dict[str, str] = {}
    for p in people_rows:
        e = p["ein"]
        tp = p.get("tax_period") or ""
        if tp > latest_tp_by_ein.get(e, ""):
            latest_tp_by_ein[e] = tp
    top_people = sorted(
        [p for p in people_rows if (p.get("tax_period") or "") == latest_tp_by_ein.get(p["ein"], "") and (p.get("total_comp") or 0) > 0],
        key=lambda p: p.get("total_comp") or 0,
        reverse=True,
    )[:15]

    summary = {
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "total_facilities_input": len(facs),
        "nppes_legal_names_ingested": nppes_legal_count,
        "unique_facilities_matched": len(unique_matched_fids),
        "facilities_with_deaths_matched": len(death_matched_fids),
        "total_facility_ein_links": len(matches),
        "unique_matched_eins": len(matched_eins),
        "match_links_by_tier": dict(tier_counts),
        "unique_facilities_by_best_tier": dict(best_tier_counts),
        "match_links_by_source": dict(source_counts),
        "propublica_orgs_fetched": eins_with_pp,
        "eins_in_irs_xml_index": eins_with_xml_index,
        "eins_with_parsed_xml": eins_with_xml,
        "xml_parse_rate_of_indexed_eins": round(eins_with_xml / max(eins_with_xml_index, 1), 4),
        "xml_parse_rate_of_all_matched_eins": round(eins_with_xml / max(len(matched_eins), 1), 4),
        "total_xml_filings_parsed": total_xml_parsed,
        "xml_fetch_stats": xml_stats,
        "counts": {
            "irs990_orgs": len(orgs_rows),
            "facility_990_matches": len(matches),
            "irs990_filings": len(filings_rows),
            "irs990_people": len(people_rows),
            "irs990_schedule_r": len(sched_r_rows),
            "irs990_schedule_l": len(sched_l_rows),
        },
        "top_15_orgs_by_revenue": [
            {
                "ein": o["ein_formatted"],
                "name": o["name"],
                "state": o["state"],
                "latest_revenue": o.get("latest_totrevenue") or o.get("revenue_amount"),
                "tax_year": o.get("latest_tax_prd_yr"),
            }
            for o in top_orgs
        ],
        "top_15_compensated_people_latest_filing": [
            {
                "person_name": p["person_name"],
                "title": p["title"],
                "org_name": p["org_name"],
                "ein": p["ein_formatted"],
                "tax_year": p["tax_year"],
                "total_comp": p["total_comp"],
            }
            for p in top_people
        ],
    }

    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return summary


# ---------------------------------------------------------------------------
# Main CLI
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description="Harvest IRS Form 990 records & XML schedules for Rainy City Labs.")
    ap.add_argument("--facilities", type=Path, default=DEFAULT_FACILITIES)
    ap.add_argument("--nppes-matches", type=Path, default=DEFAULT_NPPES_MATCHES)
    ap.add_argument("--nppes-orgs", type=Path, default=DEFAULT_NPPES_ORGS)
    ap.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--max-xml-per-ein", type=int, default=3)
    ap.add_argument("--pp-workers", type=int, default=6)
    ap.add_argument("--pp-rate", type=float, default=12.0)
    ap.add_argument("--xml-workers", type=int, default=10)
    ap.add_argument("--skip-pp-search", action="store_true", help="Skip new ProPublica search queries (use cache + EO BMF).")
    ap.add_argument("--refresh-eobmf", action="store_true")
    ap.add_argument("--refresh-irs-index", action="store_true")
    args = ap.parse_args()

    cache_dir = args.out_dir / "cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    t_start = time.time()
    facs, nppes_legal_by_fid = load_facilities(args.facilities, args.nppes_matches, args.nppes_orgs)
    nppes_legal_count = sum(len(v) for v in nppes_legal_by_fid.values())
    print(
        f"[init] Loaded {len(facs):,} facilities, {len(nppes_legal_by_fid):,} facilities with NPPES legal names ({nppes_legal_count:,} names)",
        flush=True,
    )

    # 1. Stream IRS EO BMF in memory
    eobmf_by_ein = run_eobmf_stream(
        facs,
        nppes_legal_by_fid,
        cache_dir / "eobmf_candidates.jsonl",
        force_refresh=args.refresh_eobmf,
    )

    # Identify facilities already exact-matched in EO BMF so ProPublica search can focus on unmatched/closed/deaths/NPPES
    eo_exact_keys = {
        (core_name(rec["name"]), rec["state"]) for rec in eobmf_by_ein.values()
    } | {
        (core_name(rec.get("sort_name") or ""), rec["state"])
        for rec in eobmf_by_ein.values()
        if rec.get("sort_name")
    }
    eobmf_exact_fids = {
        int(r["id"])
        for r in facs
        if (core_name(r.get("n") or ""), (r.get("st") or "").upper()) in eo_exact_keys
    }
    print(f"[init] Exact EO BMF name+state pre-matches: {len(eobmf_exact_fids):,} facilities", flush=True)

    # 2. ProPublica Nonprofit Explorer API v2 Search Pass
    if args.skip_pp_search:
        pp_search_cache = load_jsonl_cache(cache_dir / "pp_search.jsonl", "key")
        print(f"[pp-search] Skipped new queries; loaded {len(pp_search_cache):,} cached searches", flush=True)
    else:
        pp_search_cache = run_propublica_search(
            facs,
            nppes_legal_by_fid,
            eobmf_exact_fids,
            cache_dir / "pp_search.jsonl",
            workers=args.pp_workers,
            rate_per_sec=args.pp_rate,
        )

    # 3. Strict scoring & matching
    matches, matched_eins = match_facilities(facs, nppes_legal_by_fid, eobmf_by_ein, pp_search_cache)
    print(
        f"[match] Matched {len({m['facility_id'] for m in matches}):,} unique facilities -> "
        f"{len(matched_eins):,} unique EINs ({len(matches):,} links)",
        flush=True,
    )

    # 4. ProPublica full organization JSON for every matched EIN
    pp_orgs = fetch_propublica_orgs(
        matched_eins,
        cache_dir / "pp_orgs.jsonl",
        workers=args.pp_workers,
        rate_per_sec=max(8.0, args.pp_rate - 2.0),
    )

    # 5. Stream IRS index_2021..2026.csv to collect XML object_ids for matched EINs
    xml_targets_by_ein = stream_irs_xml_indices(
        matched_eins,
        pp_orgs,
        cache_dir / "irs_index_hits.jsonl",
        max_per_ein=args.max_xml_per_ein,
        force_refresh=args.refresh_irs_index,
    )

    # 6. Fetch & parse up to 3 IRS Form 990 XML e-files per matched EIN
    xml_parsed, xml_stats = fetch_and_parse_xmls(
        xml_targets_by_ein,
        cache_dir / "xml_parsed.jsonl",
        max_per_ein=args.max_xml_per_ein,
        workers=args.xml_workers,
    )

    # 7. Write all outputs
    summary = write_outputs(
        args.out_dir,
        facs,
        matches,
        matched_eins,
        eobmf_by_ein,
        pp_orgs,
        xml_targets_by_ein,
        xml_parsed,
        xml_stats,
        nppes_legal_count,
    )

    print(f"[done] Complete in {time.time() - t_start:.1f}s", flush=True)
    print(json.dumps(summary, indent=2), flush=True)


if __name__ == "__main__":
    main()
