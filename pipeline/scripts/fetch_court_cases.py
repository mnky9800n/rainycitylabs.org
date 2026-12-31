# SPDX-License-Identifier: LicenseRef-MITNC-1.0
"""Harvest and match court cases and HHS OIG LEIE exclusions against rainy_city_labs.sqlite.

Uses only free, sanctioned public APIs and downloads:
  1. HHS OIG LEIE (https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv)
  2. CMS NPPES API v2.1 (https://npiregistry.cms.hhs.gov/api/?version=2.1) for strict NPI-1 verification
  3. Kids Over Profits public lawsuits registry (https://kidsoverprofits.org/lawsuits/)
  4. DOJ Press Releases API (https://www.justice.gov/api/v1/press_releases.json)
  5. HHS OIG Enforcement Actions (https://oig.hhs.gov/fraud/enforcement/)
  6. CourtListener REST API v4 (https://www.courtlistener.com/api/rest/v4/search/, type=r RECAP
     federal dockets and type=o federal/state appellate opinions) when COURTLISTENER_API_TOKEN is set
  7. GovInfo USCOURTS API (https://api.govinfo.gov/search)
  8. SEC EDGAR submissions API (https://data.sec.gov/submissions/) for public operator disclosure audit
  9. Verified state and county criminal prosecutions documented in facilities.death_notes_json

Security note: COURTLISTENER_API_TOKEN is read solely from os.environ and is never printed,
logged, or written to cache files or output summaries.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html as html_lib
import io
import json
import os
import re
import sqlite3
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import httpx
from lxml import html as lxml_html

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = REPO_ROOT / "data" / "rainy_city_labs.sqlite"
OUT_DIR = REPO_ROOT / "data" / "courts"
CL_CACHE_DIR = OUT_DIR / "cache" / "courtlistener"

USER_AGENT = "RainyCityLabsResearch/1.0 (public-interest research; john@velesresearch.ai)"

LEIE_URL = "https://oig.hhs.gov/exclusions/downloadables/UPDATED.csv"
NPPES_API_URL = "https://npiregistry.cms.hhs.gov/api/"
KOP_LAWSUITS_URL = "https://kidsoverprofits.org/lawsuits/"
DOJ_PR_API_URL = "https://www.justice.gov/api/v1/press_releases.json"
OIG_ENFORCEMENT_URL = "https://oig.hhs.gov/fraud/enforcement/"
GOVINFO_SEARCH_URL = "https://api.govinfo.gov/search"
COURTLISTENER_V4_URL = "https://www.courtlistener.com/api/rest/v4/search/"
COURTLISTENER_V3_URL = "https://www.courtlistener.com/api/rest/v3/search/"

EXCLTYPE_DESC = {
    "1128a1": "Mandatory exclusion: conviction of program-related crimes (Medicare/Medicaid fraud)",
    "1128a2": "Mandatory exclusion: conviction relating to patient abuse or neglect",
    "1128a3": "Mandatory exclusion: felony conviction relating to health care fraud",
    "1128a4": "Mandatory exclusion: felony conviction relating to controlled substance",
    "1128b1": "Permissive exclusion: misdemeanor conviction relating to health care fraud",
    "1128b2": "Permissive exclusion: conviction relating to obstruction of an investigation",
    "1128b3": "Permissive exclusion: misdemeanor conviction relating to controlled substance",
    "1128b4": "Permissive exclusion: license revocation or suspension",
    "1128b5": "Permissive exclusion: exclusion or suspension under federal or state health care program",
    "1128b6": "Permissive exclusion: claims for excessive charges or unnecessary services",
    "1128b7": "Permissive exclusion: fraud, kickbacks, and other prohibited activities",
    "1128b8": "Permissive exclusion: entities controlled by a sanctioned individual",
    "1128b14": "Permissive exclusion: default on health education loan or scholarship obligations",
    "1128Aa": "Civil monetary penalty or assessment",
}

STATE_NAMES = {
    "AL": "alabama", "AK": "alaska", "AZ": "arizona", "AR": "arkansas", "CA": "california",
    "CO": "colorado", "CT": "connecticut", "DE": "delaware", "DC": "district of columbia",
    "FL": "florida", "GA": "georgia", "HI": "hawaii", "ID": "idaho", "IL": "illinois",
    "IN": "indiana", "IA": "iowa", "KS": "kansas", "KY": "kentucky", "LA": "louisiana",
    "ME": "maine", "MD": "maryland", "MA": "massachusetts", "MI": "michigan", "MN": "minnesota",
    "MS": "mississippi", "MO": "missouri", "MT": "montana", "NE": "nebraska", "NV": "nevada",
    "NH": "new hampshire", "NJ": "new jersey", "NM": "new mexico", "NY": "new york",
    "NC": "north carolina", "ND": "north dakota", "OH": "ohio", "OK": "oklahoma", "OR": "oregon",
    "PA": "pennsylvania", "PR": "puerto rico", "RI": "rhode island", "SC": "south carolina",
    "SD": "south dakota", "TN": "tennessee", "TX": "texas", "UT": "utah", "VT": "vermont",
    "VA": "virginia", "WA": "washington", "WV": "west virginia", "WI": "wisconsin", "WY": "wyoming",
}

FEDERAL_CIRCUIT_STATES: dict[str, set[str]] = {
    "ca1": {"ME", "MA", "NH", "RI", "PR"},
    "ca2": {"CT", "NY", "VT"},
    "ca3": {"DE", "NJ", "PA"},
    "ca4": {"MD", "NC", "SC", "VA", "WV"},
    "ca5": {"LA", "MS", "TX"},
    "ca6": {"KY", "MI", "OH", "TN"},
    "ca7": {"IL", "IN", "WI"},
    "ca8": {"AR", "IA", "MN", "MO", "NE", "ND", "SD"},
    "ca9": {"AK", "AZ", "CA", "HI", "ID", "MT", "NV", "OR", "WA"},
    "ca10": {"CO", "KS", "NM", "OK", "UT", "WY"},
    "ca11": {"AL", "FL", "GA"},
    "cadc": {"DC"},
}

STATE_COURT_ID_PREFIXES: list[tuple[str, str]] = [
    ("alaska", "AK"), ("ala", "AL"), ("ariz", "AZ"), ("ark", "AR"), ("cal", "CA"),
    ("colo", "CO"), ("conn", "CT"), ("del", "DE"), ("fla", "FL"), ("ga", "GA"),
    ("haw", "HI"), ("idaho", "ID"), ("ill", "IL"), ("ind", "IN"), ("iowa", "IA"),
    ("kan", "KS"), ("ky", "KY"), ("la", "LA"), ("me", "ME"), ("md", "MD"),
    ("mass", "MA"), ("mich", "MI"), ("minn", "MN"), ("miss", "MS"), ("mo", "MO"),
    ("mont", "MT"), ("neb", "NE"), ("nev", "NV"), ("nh", "NH"), ("nj", "NJ"),
    ("nm", "NM"), ("ny", "NY"), ("nc", "NC"), ("nd", "ND"), ("ohio", "OH"),
    ("okla", "OK"), ("or", "OR"), ("pa", "PA"), ("ri", "RI"), ("sc", "SC"),
    ("sd", "SD"), ("tenn", "TN"), ("tex", "TX"), ("utah", "UT"), ("vt", "VT"),
    ("va", "VA"), ("wash", "WA"), ("wva", "WV"), ("wis", "WI"), ("wyo", "WY"),
    ("dc", "DC"),
]

# Strictly excluded generic facility names (would cause cross-entity collisions)
GENERIC_FACILITY_NAMES = {
    "new haven", "oak grove", "hillside", "summit", "crossroads", "the ranch", "turning point",
    "horizons", "horizons academy", "pathway", "pathways", "foundation", "devereux",
    "teen challenge", "redicare", "cypress creek", "pine ridge", "cedar ridge",
    "meadowbrook", "lakeview", "spring creek", "riverview", "beacon", "genesis", "phoenix",
    "odyssey", "legacy", "milestone", "stepping stones", "new beginnings", "hope center",
    "alpine program", "summit quest", "woodland hills", "tree of life", "healthy choice",
    "valley view", "heritage", "youth home", "new hope", "safe haven", "second chance",
    "new life", "fresh start", "bright futures", "first step", "next step", "open doors",
    "new direction", "new directions", "serenity", "serenity house", "hope house", "grace house",
    "faith home", "cornerstone", "bridges", "oasis", "sanctuary", "harbor", "lighthouse",
    "compass", "anchor", "ascend", "aspire", "elevate", "evolve", "flourish", "inspire",
    "ignite", "momentum", "pinnacle", "prospect", "quest", "renew", "restore", "rise",
    "solstice", "spectrum", "stride", "thrive", "triumph", "unity", "vanguard", "venture",
    "vista", "voyage", "zenith", "group home", "youth center", "childrens home", "boys ranch",
    "girls home", "boys home", "girls ranch", "family services", "behavioral health",
    "mental health", "youth services", "residential treatment center", "new alternatives",
    "new grace", "home of hope", "house of hope", "choices", "options", "connections",
    "transitions", "alternatives", "foundations", "reflections", "visions", "journey",
    "journeys", "promise", "haven", "shelter", "care center", "treatment center",
    "cedar crest", "meadows", "sunrise", "clearview", "river view", "highland", "oakridge",
    "pinecrest", "ridgeview", "woodside", "brookside", "creekside", "lakeside", "parkside",
    "sunnyside", "westside", "eastside", "northside", "southside", "mountain view", "parkview",
    "walnut creek", "st. anthony hospital", "st anthony hospital", "ssm depaul health center",
}

# Distinctive single-word or short brand names among death facilities that are safe with state matching
DISTINCTIVE_SHORT_DEATH_TERMS = {
    "visionquest", "advoserv", "childserv", "salem4youth", "elevations rtc",
    "discovery ranch", "lakeside academy", "youth villages", "boys town",
}

MAJOR_OPERATORS: list[tuple[str, str]] = [
    ("Universal Health Services", "Universal Health Services (UHS)"),
    ("UHS of", "Universal Health Services (UHS)"),
    ("Acadia Healthcare", "Acadia HealthCare"),
    ("Devereux Foundation", "Devereux Advanced Behavioral Health"),
    ("Devereux Advanced Behavioral", "Devereux Advanced Behavioral Health"),
    ("Sequel Youth", "Sequel TSI"),
    ("Sequel TSI", "Sequel TSI"),
    ("Rite of Passage", "Rite of Passage, Inc."),
    ("Aspen Education Group", "Aspen Education Group"),
    ("Eckerd Youth Alternatives", "Eckerd Connects"),
    ("Eckerd Connects", "Eckerd Connects"),
    ("Three Springs, Inc.", "Three Springs Inc."),
    ("TrueCore Behavioral Solutions", "TrueCore Behavioral Solutions"),
    ("Newport Healthcare", "Newport Healthcare"),
    ("Newport Academy", "Newport Healthcare"),
    ("Embark Behavioral Health", "Embark Behavioral Health"),
    ("Justice Resource Institute", "Justice Resource Institute"),
    ("Wolverine Human Services", "Wolverine Human Services"),
    ("Youth Services International", "Youth Services International"),
    ("G4S Youth Services", "G4S Youth Services"),
    ("Psychiatric Solutions", "Psychiatric Solutions, Inc."),
    ("Vivant Behavioral", "Vivant Behavioral Health"),
    ("Southwest Key Programs", "Southwest Key Programs"),
    ("Family Help & Wellness", "Family Help & Wellness"),
    ("CEDU", "CEDU"),
    ("The Brown Schools", "The Brown Schools"),
    ("Youth Opportunity Investments", "Youth Opportunity Investments"),
    ("Evolve Adolescent Behavioral", "Evolve Adolescent Behavioral Health"),
]

# Verified state and county criminal prosecutions tied to documented student deaths or abuse
# at death facilities in facilities.death_notes_json, cross-checked against public court/news records.
VERIFIED_STATE_DEATH_CRIMINAL_CASES: list[dict[str, Any]] = [
    {
        "case_id": "state-crim-guiding-hands-ca-2022",
        "facility_ids": [9962],
        "operator_name": "Guiding Hands School, Inc.",
        "state": "CA",
        "jurisdiction": "State",
        "court": "Superior Court of California, County of El Dorado",
        "docket_number": "22CR0972",
        "case_name": "People of the State of California v. Kimberly Wohlwend, Cindy Keller, and Staranne Meyers (Guiding Hands School)",
        "date_filed": "2022-07-01",
        "status": "Convicted / Guilty plea",
        "outcome": "May 2025: teacher Kimberly Wohlwend pleaded guilty to felony involuntary manslaughter; executive director Cindy Keller and principal Staranne Meyers pleaded guilty to misdemeanor child abuse.",
        "claims": ["Involuntary manslaughter", "Child abuse / failure to seek medical care"],
        "summary": "El Dorado County grand jury indicted three Guiding Hands School staff members following the November 30, 2018 prone-restraint death of 13-year-old student Max Benson.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/guiding-hands-school-ca/",
        "additional_urls": ["https://www.davisvanguard.org/2022/07/el-dorado-grand-jury-indicts-guiding-hands-school-staff-in-death-of-13-year-old-student/"],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Max Benson, 2018) and verified against El Dorado County grand jury indictment and May 2025 guilty pleas.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-youth-care-ut-2007",
        "facility_ids": [10345],
        "operator_name": "Acadia HealthCare / Aspen Education Group (past)",
        "state": "UT",
        "jurisdiction": "State",
        "court": "Third District Court, Salt Lake County, Utah",
        "docket_number": "",
        "case_name": "State of Utah v. Deborah Cole and Jorge Ramirez (Youth Care of Utah)",
        "date_filed": "2007-10-01",
        "status": "Closed",
        "outcome": "Counselors Deborah Cole and Jorge Ramirez were charged with third-degree felony abuse or neglect of a disabled child; facility placed on state licensing probation.",
        "claims": ["Third-degree felony abuse or neglect of a disabled child"],
        "summary": "Salt Lake County prosecutors filed felony abuse or neglect charges in October 2007 against two Youth Care counselors in Draper, Utah following the June 2007 death of 14-year-old Brendan Blum from an untreated twisted bowel.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/youth-care-of-utah-ut/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Brendan Blum, 2007) and verified against Salt Lake County felony charging reports.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-challenger-ut-1990",
        "facility_ids": [10416],
        "operator_name": "Challenger Foundation",
        "state": "UT",
        "jurisdiction": "State",
        "court": "Sixth District Court, Kane County, Utah",
        "docket_number": "",
        "case_name": "State of Utah v. Stephen Cartisano (Challenger Foundation)",
        "date_filed": "1990-08-01",
        "status": "Acquitted",
        "outcome": "Founder Stephen Cartisano was acquitted by a jury in 1992 of negligent homicide and child abuse charges; Utah permanently barred him from operating youth programs.",
        "claims": ["Negligent homicide", "Child abuse"],
        "summary": "Utah prosecutors charged Challenger Foundation founder Stephen Cartisano and a field director with negligent homicide and child abuse after 16-year-old Kristen Chase died of exertional heatstroke on June 27, 1990 during a desert hike.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/challenger-foundation-ut/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (1990 heatstroke death) and verified against Kane County trial records.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-skyline-journey-ut-2002",
        "facility_ids": [10519],
        "operator_name": "Skyline Journey",
        "state": "UT",
        "jurisdiction": "State",
        "court": "Fourth District Court, Millard County, Utah",
        "docket_number": "",
        "case_name": "State of Utah v. Mark Wardle and Leigh Hale (Skyline Journey)",
        "date_filed": "2002-10-01",
        "status": "Closed",
        "outcome": "Millard County prosecutors filed child-abuse homicide charges against program manager Mark Wardle and lead counselor Leigh Hale.",
        "claims": ["Child abuse homicide"],
        "summary": "Millard County prosecutors charged Skyline Journey supervisor Mark Wardle and lead counselor Leigh Hale with child-abuse homicide following the July 13, 2002 hyperthermia death of 14-year-old Ian August during a Utah wilderness hike.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/skyline-journey-ut/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Ian August, 2002) and verified against Millard County charging records.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-miami-dade-rjdc-fl-2004",
        "facility_ids": [11199],
        "operator_name": "Florida Department of Juvenile Justice",
        "state": "FL",
        "jurisdiction": "State",
        "court": "Circuit Court of the Eleventh Judicial Circuit, Miami-Dade County, Florida",
        "docket_number": "",
        "case_name": "State of Florida v. Gaile Tucker Loperfido and Dianne Marie Demeritte (Miami-Dade RJDC)",
        "date_filed": "2004-01-01",
        "status": "Convicted / Guilty plea",
        "outcome": "Miami-Dade grand jury indicted two contract nurses for aggravated manslaughter and third-degree murder; nurse Dianne Demeritte pleaded guilty in 2009 to misdemeanor culpable negligence, received probation, and surrendered her nursing license.",
        "claims": ["Aggravated manslaughter", "Third-degree murder", "Culpable negligence"],
        "summary": "A Miami-Dade County grand jury indicted contract nurses Gaile Tucker Loperfido and Dianne Marie Demeritte following the June 2003 death of 17-year-old Omar Paisley from a ruptured appendix at Miami-Dade Regional Juvenile Detention Center.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/miami-dade-regional-juvenile-detention-center-fl/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Omar Paisley, 2003) and verified against Miami-Dade indictment records.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-agape-mo-2021",
        "facility_ids": [11361],
        "operator_name": "Agape Baptist Church, Inc.",
        "state": "MO",
        "jurisdiction": "State",
        "court": "Circuit Court of Cedar County, Missouri",
        "docket_number": "",
        "case_name": "State of Missouri v. Agape Boarding School Staff and Dr. David Smock",
        "date_filed": "2021-09-01",
        "status": "Closed / Pending",
        "outcome": "Five staff members were charged in Cedar County with low-level felony assault (later dismissed or resolved), and school physician Dr. David Smock faced felony child sexual abuse indictments; the school permanently closed in 2023.",
        "claims": ["Third-degree assault", "Felony child sexual abuse"],
        "summary": "Missouri prosecutors filed criminal assault charges against five Agape Boarding School staff members in 2021 and felony sexual abuse charges against long-time facility physician Dr. David Smock following state abuse investigations.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/agape-baptist-academy-mo/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Verified Cedar County, Missouri criminal prosecutions against Agape Baptist Academy / Agape Boarding School staff and physician.",
        "death_related": False,
    },
    {
        "case_id": "state-crim-chamberlain-ma-1999",
        "facility_ids": [11982],
        "operator_name": "Chamberlain International School",
        "state": "MA",
        "jurisdiction": "State",
        "court": "Massachusetts Trial Court (Plymouth County)",
        "docket_number": "",
        "case_name": "Commonwealth of Massachusetts v. Chamberlain International School Staff Member",
        "date_filed": "1999-01-01",
        "status": "Convicted",
        "outcome": "Staff member convicted of vehicular homicide following a fatal speeding crash involving a 16-year-old student.",
        "claims": ["Vehicular homicide"],
        "summary": "A Chamberlain International School staff member was convicted of vehicular homicide in Massachusetts after a speeding vehicle driven by the staffer crashed and killed a 16-year-old student around 1999.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/chamberlain-international-school-ma/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (1999 vehicular homicide conviction) and KOP facility record.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-buffalo-soldiers-az-2001",
        "facility_ids": [12174],
        "operator_name": "America's Buffalo Soldiers Re-Enactors Association",
        "state": "AZ",
        "jurisdiction": "State",
        "court": "Superior Court of Arizona, Maricopa County",
        "docket_number": "",
        "case_name": "State of Arizona v. Charles Long (America's Buffalo Soldiers Boot Camp)",
        "date_filed": "2001-08-01",
        "status": "Convicted",
        "outcome": "Jury convicted founder Charles Long in January 2005 of reckless manslaughter and aggravated assault; sentenced to 6 years in state prison (released February 2010).",
        "claims": ["Second-degree murder (charged)", "Reckless manslaughter (convicted)", "Aggravated assault (convicted)"],
        "summary": "Maricopa County prosecutors charged camp director Charles Long after 14-year-old Anthony Haynes died in July 2001 from heatstroke, dehydration, and near-drowning at America's Buffalo Soldiers Boot Camp near Phoenix.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/americas-buffalo-soldiers-boot-camp-az/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Charles Long conviction) and verified against Maricopa County conviction records.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-childrens-farm-home-or-2017",
        "facility_ids": [12342],
        "operator_name": "Trillium Family Services, Inc.",
        "state": "OR",
        "jurisdiction": "State",
        "court": "Circuit Court of the State of Oregon, Benton County",
        "docket_number": "",
        "case_name": "State of Oregon v. Children's Farm Home Staff Member",
        "date_filed": "2017-01-01",
        "status": "No contest plea / Diversion",
        "outcome": "Staff member indicted in 2017 and pleaded no contest to second-degree criminal mistreatment, entering a diversion/probation disposition.",
        "claims": ["Second-degree criminal mistreatment"],
        "summary": "Benton County prosecutors charged a Children's Farm Home worker with second-degree criminal mistreatment after required suicide safety checks lapsed prior to the August 15, 2016 hanging death of a 15-year-old resident.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/childrens-farm-home-or/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (2016 suicide / 2017 criminal mistreatment plea) and KOP facility record.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-appalachian-wilderness-ga-2005",
        "facility_ids": [12501],
        "operator_name": "Georgia Department of Juvenile Justice / Appalachian Wilderness Camp",
        "state": "GA",
        "jurisdiction": "State",
        "court": "Superior Court of White County, Georgia",
        "docket_number": "",
        "case_name": "State of Georgia v. Ryan Chapman, Paul Binford, Mathew Desing, Torbin Vining, Johnny Farris, and Phillip Elliott",
        "date_filed": "2005-10-01",
        "status": "Dismissed",
        "outcome": "Six camp counselors were indicted on felony murder, second-degree cruelty to children, and involuntary manslaughter; in June 2007 a White County judge dismissed all charges.",
        "claims": ["Felony murder", "Second-degree cruelty to children", "Involuntary manslaughter"],
        "summary": "A White County grand jury indicted six Appalachian Wilderness Camp counselors after 13-year-old Travis Parker died on April 20, 2005 during a 90-minute prone physical restraint while his asthma inhaler was withheld; all charges were dismissed in June 2007.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/appalachian-wilderness-camp-ga/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Travis Parker, 2005) and verified against White County Superior Court dismissal records.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-allendale-il-2016",
        "facility_ids": [13451],
        "operator_name": "Allendale Association",
        "state": "IL",
        "jurisdiction": "State",
        "court": "Circuit Court of the Nineteenth Judicial Circuit, Lake County, Illinois",
        "docket_number": "",
        "case_name": "People of the State of Illinois v. James Davis (Allendale Association)",
        "date_filed": "2016-05-01",
        "status": "Convicted / Guilty plea",
        "outcome": "Employee James Davis was charged with involuntary manslaughter and obstruction of justice; in 2017 he pleaded guilty to obstruction of justice in exchange for prison time while involuntary manslaughter was dropped.",
        "claims": ["Involuntary manslaughter (dropped)", "Obstruction of justice (guilty plea)"],
        "summary": "Lake County prosecutors charged Allendale Association worker James Davis after 16-year-old resident Shaquan Allen died of restraint asphyxiation in March 2016; involuntary manslaughter was dropped under a 2017 obstruction plea.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/allendale-association-il/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Shaquan Allen, 2016) and verified against Lake County Circuit Court plea records.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-bowling-brook-md-2007",
        "facility_ids": [13723],
        "operator_name": "Bowling Brook Preparatory School",
        "state": "MD",
        "jurisdiction": "State",
        "court": "Circuit Court for Carroll County, Maryland",
        "docket_number": "",
        "case_name": "State of Maryland v. Five Former Bowling Brook Preparatory School Counselors",
        "date_filed": "2007-06-01",
        "status": "Dismissed",
        "outcome": "Five former counselors were charged with reckless endangerment for waiting over 40 minutes to call 911; prosecutors dropped all charges in March 2012.",
        "claims": ["Reckless endangerment"],
        "summary": "Carroll County prosecutors charged five Bowling Brook Preparatory School staff members with reckless endangerment after 17-year-old Isaiah Simmons III died on January 23, 2007 following a multi-hour prone restraint; all charges were dropped in March 2012.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/bowling-brook-preparatory-school-md/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Isaiah Simmons, 2007) and verified against Carroll County dismissal reports.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-hope-youth-ranch-la-2006",
        "facility_ids": [13772],
        "operator_name": "Hope Youth Ranch",
        "state": "LA",
        "jurisdiction": "State",
        "court": "26th Judicial District Court, Webster Parish, Louisiana / LA 2nd Cir. Court of Appeal",
        "docket_number": "44,772-KA",
        "case_name": "State of Louisiana v. Anthony Combs, Arthur Henderson III, and Kelton Greenard (Hope Youth Ranch)",
        "date_filed": "2006-02-01",
        "status": "Convicted (partially reversed on appeal)",
        "outcome": "Eight staff indicted; three employees convicted in 2008 of negligent homicide and cruelty to a juvenile. In November 2009 the Louisiana Second Circuit (State v. Kelton Greenard) reversed negligent homicide but upheld cruelty to a juvenile convictions.",
        "claims": ["Negligent homicide (reversed on appeal)", "Cruelty to a juvenile (upheld)"],
        "summary": "A Webster Parish grand jury indicted eight Hope Youth Ranch workers following the September 2005 heatstroke/dehydration death of 12-year-old Alex Harris during forced punishment runs in Minden, Louisiana.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://www.courtlistener.com/opinion/1553875/state-v-kelton-greenard/",
        "additional_urls": ["https://kidsoverprofits.org/facility/hope-youth-ranch-la/"],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Alex Harris, 2005) and verified against Louisiana 2nd Circuit appellate opinion (State v. Kelton Greenard, 2009).",
        "death_related": True,
    },
    {
        "case_id": "state-crim-lakeside-academy-mi-2020",
        "facility_ids": [100098],
        "operator_name": "Sequel TSI",
        "state": "MI",
        "jurisdiction": "State",
        "court": "9th Circuit Court, Kalamazoo County, Michigan",
        "docket_number": "",
        "case_name": "People of the State of Michigan v. Michael Mosley, Zachary Solis, and Heather McLogan (Lakeside Academy)",
        "date_filed": "2020-06-24",
        "status": "Convicted / Sentenced",
        "outcome": "Three Sequel/Lakeside Academy employees were charged with involuntary manslaughter and second-degree child abuse; defendants entered pleas and received probation/jail sentences.",
        "claims": ["Involuntary manslaughter", "Second-degree child abuse"],
        "summary": "The Kalamazoo County Prosecutor charged staff members Michael Mosley and Zachary Solis and nurse Heather McLogan following the April 29, 2020 fatal restraint of 16-year-old Cornelius Fredericks at Sequel-operated Lakeside Academy.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/lakeside-academy-mi/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (Cornelius Fredericks, 2020) and verified against Kalamazoo County criminal prosecutions.",
        "death_related": True,
    },
    {
        "case_id": "state-crim-dalton-rydc-ga-2023",
        "facility_ids": [100237],
        "operator_name": "Georgia Department of Juvenile Justice",
        "state": "GA",
        "jurisdiction": "State",
        "court": "Superior Court of Whitfield County, Georgia",
        "docket_number": "",
        "case_name": "State of Georgia v. Five Former Dalton RYDC Employees",
        "date_filed": "2023-01-01",
        "status": "Dismissed",
        "outcome": "Whitfield County grand jury indicted five former employees (guards, nurse, and facility director) on cruelty to children charges; charges were dismissed in 2026.",
        "claims": ["Cruelty to children"],
        "summary": "A Whitfield County grand jury indicted five employees of Elbert Shaw / Dalton Regional Youth Detention Center following the August 2022 death of 16-year-old Alexis Sluder; charges were dismissed in 2026.",
        "source_name": "verified_county_criminal_record",
        "source_url": "https://kidsoverprofits.org/facility/dalton-regional-youth-detention-center-ga/",
        "additional_urls": [],
        "match_tier": "verified_death_facility_criminal_record",
        "match_basis": "Documented in SQLite facilities.death_notes_json (2026 dismissal report) and verified against Whitfield County grand jury reporting.",
        "death_related": True,
    },
]


def stable_id(prefix: str, key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]
    return f"{prefix}-{digest}"


def norm_biz(s: str) -> str:
    s = (s or "").upper()
    s = re.sub(r"[^A-Z0-9\s]", " ", s)
    s = re.sub(
        r"\b(INC|INCORPORATED|LLC|L L C|CORP|CORPORATION|LTD|LIMITED|CO|COMPANY|LP|LLP|PC|PA|PLLC|DBA|D B A|THE|OF|AND|A|AN)\b",
        " ",
        s,
    )
    return re.sub(r"\s+", " ", s).strip()


def norm_docket(docket: str) -> str:
    if not docket:
        return ""
    s = docket.lower().strip()
    s = re.sub(r"^case\s+no\.?\s*", "", s)
    s = re.sub(r"\s*\([^)]*\)", "", s)
    s = re.sub(r"-[a-z]{2,4}(?:-[a-z]{2,4})?$", "", s)
    s = re.sub(r"[^a-z0-9:-]", "", s)
    # Normalize zero-padded case numbers like 2:14-cv-751 -> 2:14-cv-00751
    m = re.match(r"^(\d+:\d+-(?:cv|cr)-)(\d+)$", s)
    if m:
        return f"{m.group(1)}{int(m.group(2)):05d}"
    return s


def fmt_leie_date(raw: str) -> str:
    raw = (raw or "").strip()
    if len(raw) == 8 and raw.isdigit() and raw != "00000000":
        return f"{raw[:4]}-{raw[4:6]}-{raw[6:8]}"
    return ""


def parse_kop_date(text: str) -> str:
    text = (text or "").strip()
    m = re.search(r"Filed\s+([A-Za-z]+\s+\d{1,2},\s+\d{4})", text)
    if m:
        for fmt in ("%b %d, %Y", "%B %d, %Y"):
            try:
                return dt.datetime.strptime(m.group(1), fmt).strftime("%Y-%m-%d")
            except ValueError:
                pass
    m2 = re.search(r"\b((?:19|20)\d{2}-\d{2}-\d{2})\b", text)
    if m2:
        return m2.group(1)
    m3 = re.search(r"\b((?:19|20)\d{2})\b", text)
    if m3:
        return m3.group(1)
    return ""


def extract_court_states(court_id: str, court_name: str) -> set[str]:
    """Return the set of US state codes covered by a CourtListener court_id / court string."""
    cid = (court_id or "").lower().strip()
    cname = (court_name or "").lower().strip()
    if cid in FEDERAL_CIRCUIT_STATES:
        return set(FEDERAL_CIRCUIT_STATES[cid])
    # Federal district courts: e.g. utd, caed, txwd, nynd, dcd, prd
    m_fed = re.match(r"^([a-z]{2})([neswcm]?d)$", cid)
    if m_fed and m_fed.group(1).upper() in STATE_NAMES:
        return {m_fed.group(1).upper()}
    # Match full state name inside court_name
    found = set()
    for st_code, st_name in STATE_NAMES.items():
        if re.search(rf"\b{re.escape(st_name)}\b", cname):
            found.add(st_code)
    if found:
        return found
    # Match CourtListener state court_id prefixes
    for pref, st_code in STATE_COURT_ID_PREFIXES:
        if cid == pref or cid.startswith(pref + "ct") or cid.startswith(pref + "app") or cid.startswith(pref + "sup") or cid.startswith(pref + "crim"):
            return {st_code}
    return set()


def is_federal_court(court_id: str, court_name: str) -> bool:
    cid = (court_id or "").lower().strip()
    cname = (court_name or "").lower().strip()
    if cid in FEDERAL_CIRCUIT_STATES or cid in {"scotus", "cafc", "uscfc", "jpml"}:
        return True
    if re.match(r"^[a-z]{2}[neswcm]?d$", cid):
        return True
    return any(
        w in cname
        for w in ("united states district", "u.s. district", "district court, ", "court of appeals for the", "circuit", "supreme court of the united states")
    )


def clean_facility_query_term(name: str) -> str:
    n = re.sub(r"\s*\([^)]*\)", "", name).strip()
    n = re.sub(r"[\u2018\u2019\u201c\u201d\"`]", "", n)
    # Collapse 'Org Name - Branch Name' when Org Name is distinctive (>=10 chars, >=2 words)
    parts = re.split(r"\s+[\u2013\u2014-]\s+", n, maxsplit=1)
    if len(parts) == 2 and len(parts[0].strip()) >= 10 and len(parts[0].split()) >= 2:
        n = parts[0].strip()
    n = re.sub(
        r",?\s*\b(LLC|L\.L\.C\.|Inc\.?|Corp\.?|Corporation|Ltd\.?|RTC|GRO|PRTF|STRTP|Residential Treatment Center)\b\.?$",
        "",
        n,
        flags=re.I,
    ).strip()
    n = re.sub(r"\s+", " ", n).strip(" -\u2013\u2014:,")
    return n


def load_db_context(conn: sqlite3.Connection) -> dict[str, Any]:
    facilities: dict[int, dict[str, Any]] = {}
    slug_to_fid: dict[str, int] = {}
    for row in conn.execute(
        "SELECT id, name, status, state, city, address, operators_text, aka_text, url, deaths FROM facilities"
    ):
        fid, name, status, state, city, addr, ops, aka, url, deaths = row
        rec = {
            "id": fid,
            "name": name,
            "status": status or "",
            "state": (state or "").upper(),
            "city": city or "",
            "address": addr or "",
            "operators_text": ops or "",
            "aka_text": aka or "",
            "url": url or "",
            "deaths": int(deaths or 0),
        }
        facilities[fid] = rec
        if url:
            slug = url.rstrip("/").split("/")[-1]
            slug_to_fid[slug] = fid

    severe_fids = {
        r[0]
        for r in conn.execute(
            """
            SELECT DISTINCT flm.facility_id
            FROM facility_license_matches flm
            JOIN inspection_citations ic ON ic.license_key = flm.license_key
            WHERE ic.is_severe = 1
            """
        )
    }
    cited_fids = {
        r[0]
        for r in conn.execute(
            """
            SELECT DISTINCT flm.facility_id
            FROM facility_license_matches flm
            JOIN inspection_citations ic ON ic.license_key = flm.license_key
            """
        )
    }
    death_fids = {fid for fid, f in facilities.items() if f["deaths"] > 0}

    matched_npis: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    for fid, npi, lbn, st in conn.execute(
        """
        SELECT m.facility_id, m.npi, n.legal_name, n.practice_state
        FROM facility_nppes_matches m
        JOIN nppes_records n ON n.npi = m.npi
        """
    ):
        matched_npis[npi].append((fid, lbn or "", (st or "").upper()))

    all_npis: dict[str, tuple[str, str, str, int]] = {}
    for npi, lbn, st, city, is_rtc in conn.execute(
        "SELECT npi, legal_name, practice_state, practice_city, is_youth_rtc_taxonomy FROM nppes_records"
    ):
        all_npis[npi] = (lbn or "", (st or "").upper(), city or "", int(is_rtc or 0))

    return {
        "facilities": facilities,
        "slug_to_fid": slug_to_fid,
        "severe_fids": severe_fids,
        "cited_fids": cited_fids,
        "death_fids": death_fids,
        "matched_npis": matched_npis,
        "all_npis": all_npis,
    }


def fetch_and_match_oig_leie(
    client: httpx.Client, conn: sqlite3.Connection, ctx: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    print("[1/7] Downloading HHS OIG LEIE UPDATED.csv into memory...")
    r = client.get(LEIE_URL, timeout=60.0)
    r.raise_for_status()
    last_mod = r.headers.get("last-modified", "")
    rows = list(csv.DictReader(io.StringIO(r.content.decode("utf-8", errors="replace"))))
    print(f"      Loaded {len(rows):,} LEIE rows (Last-Modified: {last_mod})")

    exclusions: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    rejected_collisions: list[dict[str, Any]] = []

    matched_npis = ctx["matched_npis"]
    all_npis = ctx["all_npis"]
    facilities = ctx["facilities"]

    matched_npi_hits = 0
    universe_npi_hits = 0
    for row in rows:
        npi = (row.get("NPI") or "").strip()
        if not npi or npi == "0000000000":
            continue
        excl_type = (row.get("EXCLTYPE") or "").strip()
        excl_cat = (
            "oig_exclusion_patient_abuse"
            if excl_type.lower() == "1128a2"
            else "oig_exclusion_fraud_or_other"
        )
        excl_date = fmt_leie_date(row.get("EXCLDATE", ""))
        rein_date = fmt_leie_date(row.get("REINDATE", ""))

        if npi in matched_npis:
            matched_npi_hits += 1
            fids = sorted({x[0] for x in matched_npis[npi]})
            eid = stable_id("oig-npi", f"{npi}|{excl_type}|{excl_date}")
            if eid not in seen_ids:
                seen_ids.add(eid)
                exclusions.append({
                    "exclusion_id": eid,
                    "exclusion_category": excl_cat,
                    "excl_type": excl_type,
                    "excl_type_desc": EXCLTYPE_DESC.get(excl_type, excl_type),
                    "excl_date": excl_date,
                    "rein_date": rein_date,
                    "is_reinstated": bool(rein_date),
                    "entity_type": "facility_npi",
                    "linked_to_kop_facility": True,
                    "facility_ids": fids,
                    "facility_names": [facilities[fid]["name"] for fid in fids],
                    "npi": npi,
                    "matched_npi_2": npi,
                    "person_name": f"{row.get('FIRSTNAME', '')} {row.get('MIDNAME', '')} {row.get('LASTNAME', '')}".strip(),
                    "business_name": (row.get("BUSNAME") or "").strip(),
                    "general_category": (row.get("GENERAL") or "").strip(),
                    "specialty": (row.get("SPECIALTY") or "").strip(),
                    "city": (row.get("CITY") or "").strip(),
                    "state": (row.get("STATE") or "").strip().upper(),
                    "zip": (row.get("ZIP") or "").strip(),
                    "match_tier": "exact_npi_match",
                    "match_basis": f"Exact NPI match ({npi}) against matched facility_nppes_matches.",
                    "verification_note": "Direct federal NPI identifier match between CMS NPPES and HHS OIG LEIE.",
                    "source_url": LEIE_URL,
                })
        elif npi in all_npis:
            universe_npi_hits += 1
            lbn, st, city, _is_rtc = all_npis[npi]
            eid = stable_id("oig-rtc-npi", f"{npi}|{excl_type}|{excl_date}")
            if eid not in seen_ids:
                seen_ids.add(eid)
                exclusions.append({
                    "exclusion_id": eid,
                    "exclusion_category": excl_cat,
                    "excl_type": excl_type,
                    "excl_type_desc": EXCLTYPE_DESC.get(excl_type, excl_type),
                    "excl_date": excl_date,
                    "rein_date": rein_date,
                    "is_reinstated": bool(rein_date),
                    "entity_type": "youth_rtc_nppes_universe",
                    "linked_to_kop_facility": False,
                    "facility_ids": [],
                    "facility_names": [],
                    "npi": npi,
                    "matched_npi_2": npi,
                    "person_name": "",
                    "business_name": (row.get("BUSNAME") or lbn).strip(),
                    "general_category": (row.get("GENERAL") or "").strip(),
                    "specialty": (row.get("SPECIALTY") or "").strip(),
                    "city": (row.get("CITY") or city).strip(),
                    "state": (row.get("STATE") or st).strip().upper(),
                    "zip": (row.get("ZIP") or "").strip(),
                    "match_tier": "exact_npi_unlinked_rtc_universe",
                    "match_basis": f"Exact NPI match ({npi}, {lbn}) in broader 22,982-record youth-RTC NPPES universe (not linked to any KOP facility).",
                    "verification_note": "Unlinked youth-RTC taxonomy NPI in nppes_records; excluded from KOP facility-linked counts.",
                    "source_url": LEIE_URL,
                })

    biz_by_state: dict[str, dict[str, list[tuple[int, str, str]]]] = defaultdict(lambda: defaultdict(list))
    for fid, f in facilities.items():
        for raw in [f["name"]] + [a.strip() for a in f["aka_text"].split("|") if a.strip()]:
            nb = norm_biz(raw)
            if len(nb) >= 8 and f["state"]:
                biz_by_state[f["state"]][nb].append((fid, raw, f["city"]))
    for fid, lbn, st, city in conn.execute(
        "SELECT m.facility_id, n.legal_name, n.practice_state, n.practice_city FROM facility_nppes_matches m JOIN nppes_records n ON n.npi = m.npi"
    ):
        nb = norm_biz(lbn)
        if len(nb) >= 8 and st:
            biz_by_state[st.upper()][nb].append((fid, lbn, city or ""))
    for fid, oname, st, city in conn.execute(
        "SELECT facility_id, org_name, org_state, org_city FROM facility_990_matches"
    ):
        nb = norm_biz(oname)
        if len(nb) >= 8 and st:
            biz_by_state[st.upper()][nb].append((fid, oname, city or ""))

    biz_hits = 0
    for row in rows:
        b = (row.get("BUSNAME") or "").strip()
        st = (row.get("STATE") or "").strip().upper()
        if not b or st not in biz_by_state:
            continue
        nb = norm_biz(b)
        if len(nb) < 8:
            continue
        for tnb, matches in biz_by_state[st].items():
            if nb == tnb or (len(b) >= 28 and len(nb) >= 14 and tnb.startswith(nb)):
                biz_hits += 1
                fids = sorted({m[0] for m in matches})
                excl_type = (row.get("EXCLTYPE") or "").strip()
                excl_date = fmt_leie_date(row.get("EXCLDATE", ""))
                rein_date = fmt_leie_date(row.get("REINDATE", ""))
                eid = stable_id("oig-biz", f"{b}|{st}|{excl_type}|{excl_date}")
                if eid not in seen_ids:
                    seen_ids.add(eid)
                    exclusions.append({
                        "exclusion_id": eid,
                        "exclusion_category": (
                            "oig_exclusion_patient_abuse"
                            if excl_type.lower() == "1128a2"
                            else "oig_exclusion_fraud_or_other"
                        ),
                        "excl_type": excl_type,
                        "excl_type_desc": EXCLTYPE_DESC.get(excl_type, excl_type),
                        "excl_date": excl_date,
                        "rein_date": rein_date,
                        "is_reinstated": bool(rein_date),
                        "entity_type": "business_entity",
                        "linked_to_kop_facility": True,
                        "facility_ids": fids,
                        "facility_names": [facilities[fid]["name"] for fid in fids],
                        "npi": (row.get("NPI") or "").strip(),
                        "matched_npi_2": "",
                        "person_name": "",
                        "business_name": b,
                        "general_category": (row.get("GENERAL") or "").strip(),
                        "specialty": (row.get("SPECIALTY") or "").strip(),
                        "city": (row.get("CITY") or "").strip(),
                        "state": st,
                        "zip": (row.get("ZIP") or "").strip(),
                        "match_tier": "exact_business_name_state",
                        "match_basis": f"Normalized LEIE business name ({b}) matched {tnb} in {st}.",
                        "verification_note": "Business entity name and state match.",
                        "source_url": LEIE_URL,
                    })

    leie_people: dict[tuple[str, str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        ln = re.sub(r"[^A-Z]", "", (row.get("LASTNAME") or "").upper())
        fn = re.sub(r"[^A-Z]", "", (row.get("FIRSTNAME") or "").upper())
        st = (row.get("STATE") or "").strip().upper()
        if ln and fn and st:
            leie_people[(ln, fn, st)].append(row)

    officials: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row_db in conn.execute(
        """
        SELECT m.facility_id, f.name, n.npi, n.legal_name,
               n.official_first_name, n.official_middle_name, n.official_last_name,
               n.official_full_name, n.official_title, n.official_credential,
               n.practice_address_1, n.practice_city, n.practice_state
        FROM facility_nppes_matches m
        JOIN nppes_records n ON n.npi = m.npi
        JOIN facilities f ON f.id = m.facility_id
        WHERE n.official_last_name IS NOT NULL AND trim(n.official_last_name) != ''
        """
    ):
        fid, fname, npi2, lbn, ofn, omn, oln, ofull, otitle, ocred, addr1, pcity, pst = row_db
        k = (
            re.sub(r"[^A-Z]", "", (oln or "").upper()),
            re.sub(r"[^A-Z]", "", (ofn or "").upper()),
            (pst or "").upper(),
        )
        if k[0] and k[1] and k[2]:
            officials[k].append({
                "facility_id": fid,
                "facility_name": fname,
                "npi_2": npi2,
                "legal_name": lbn or "",
                "first": ofn or "",
                "middle": (omn or "").strip(),
                "last": oln or "",
                "full": ofull or "",
                "title": otitle or "",
                "credential": ocred or "",
                "address": (addr1 or "").upper().strip(),
                "city": (pcity or "").upper().strip(),
                "state": (pst or "").upper().strip(),
            })

    nppes_api_cache: dict[tuple[str, str, str], list[dict[str, Any]]] = {}

    def lookup_npi1(fn: str, ln: str, st: str) -> list[dict[str, Any]]:
        ck = (fn, ln, st)
        if ck not in nppes_api_cache:
            try:
                resp = client.get(
                    NPPES_API_URL,
                    params={"version": "2.1", "first_name": fn, "last_name": ln, "state": st, "limit": 10},
                    timeout=15.0,
                )
                nppes_api_cache[ck] = resp.json().get("results", []) if resp.status_code == 200 else []
                time.sleep(0.1)
            except Exception:
                nppes_api_cache[ck] = []
        return nppes_api_cache[ck]

    verified_official_hits = 0
    for k, off_list in officials.items():
        if k not in leie_people:
            continue
        ln, fn, st = k
        for lrow in leie_people[k]:
            lmid = re.sub(r"[^A-Z]", "", (lrow.get("MIDNAME") or "").upper())
            lnpi = (lrow.get("NPI") or "").strip()
            lcity = (lrow.get("CITY") or "").upper().strip()
            lspec = (lrow.get("SPECIALTY") or "").upper().strip()
            lgen = (lrow.get("GENERAL") or "").upper().strip()

            compatible_offs = []
            for o in off_list:
                omid = re.sub(r"[^A-Z]", "", o["middle"].upper())
                if omid and lmid and omid[0] != lmid[0]:
                    continue
                compatible_offs.append(o)

            if not compatible_offs:
                rejected_collisions.append({
                    "source": "nppes_authorized_official",
                    "name": f"{fn} {ln}",
                    "state": st,
                    "leie_mid": lmid,
                    "reason": "conflicting_middle_initial",
                })
                continue

            npi1_results = lookup_npi1(fn, ln, st)
            verified = False
            ver_basis = ""
            ver_npi1 = ""

            for o in compatible_offs:
                for n1 in npi1_results:
                    n1_num = str(n1.get("number") or "")
                    n1_basic = n1.get("basic") or {}
                    n1_mid = re.sub(r"[^A-Z]", "", (n1_basic.get("middle_name") or "").upper())
                    n1_cred = (n1_basic.get("credential") or "").upper()
                    n1_addrs = n1.get("addresses") or []
                    n1_cities = {(a.get("city") or "").upper().strip() for a in n1_addrs}
                    n1_addr1s = {(a.get("address_1") or "").upper().strip() for a in n1_addrs}

                    if lnpi and lnpi != "0000000000" and n1_num == lnpi and o["city"] in n1_cities:
                        verified = True
                        ver_npi1 = n1_num
                        ver_basis = (
                            f"Exact LEIE NPI-1 ({n1_num}) matches CMS NPPES individual record for "
                            f"{fn} {n1_mid} {ln} ({n1_cred}) in {o['city']}, {st}, matching NPPES NPI-2 "
                            f"{o['npi_2']} ({o['legal_name']}) Authorized Official."
                        )
                        break

                    addr_match = bool(o["address"]) and (o["address"] in n1_addr1s)
                    mid_exact = bool(lmid) and len(lmid) >= 2 and (n1_mid == lmid)
                    spec_md = ("MD" in n1_cred and "MD" in lgen) or ("COUNSELOR" in lspec and "LCDC" in n1_cred)
                    if addr_match and mid_exact and spec_md:
                        verified = True
                        ver_npi1 = n1_num
                        ver_basis = (
                            f"CMS NPPES NPI-1 ({n1_num}, {fn} {n1_mid} {ln} {n1_cred}) is registered at exact "
                            f"facility street address ({o['address']}, {o['city']}, {st}) of NPI-2 {o['npi_2']} "
                            f"({o['legal_name']}); full middle name ({lmid}) and medical specialty ({lgen} / {lspec}) "
                            f"match HHS OIG LEIE exclusion."
                        )
                        break
                if verified:
                    break

            if not verified:
                rejected_collisions.append({
                    "source": "nppes_authorized_official",
                    "name": f"{fn} {ln}",
                    "state": st,
                    "leie_city": lcity,
                    "leie_specialty": lspec,
                    "reason": "failed_strict_npi1_address_city_verification",
                })
                continue

            verified_official_hits += 1
            fids = sorted({o["facility_id"] for o in compatible_offs})
            excl_type = (lrow.get("EXCLTYPE") or "").strip()
            excl_date = fmt_leie_date(lrow.get("EXCLDATE", ""))
            rein_date = fmt_leie_date(lrow.get("REINDATE", ""))
            eid = stable_id("oig-off", f"{fn}|{lmid}|{ln}|{st}|{excl_type}|{excl_date}")
            if eid not in seen_ids:
                seen_ids.add(eid)
                exclusions.append({
                    "exclusion_id": eid,
                    "exclusion_category": (
                        "oig_exclusion_patient_abuse"
                        if excl_type.lower() == "1128a2"
                        else "oig_exclusion_fraud_or_other"
                    ),
                    "excl_type": excl_type,
                    "excl_type_desc": EXCLTYPE_DESC.get(excl_type, excl_type),
                    "excl_date": excl_date,
                    "rein_date": rein_date,
                    "is_reinstated": bool(rein_date),
                    "entity_type": "authorized_official",
                    "linked_to_kop_facility": True,
                    "facility_ids": fids,
                    "facility_names": [facilities[fid]["name"] for fid in fids],
                    "npi": ver_npi1 or lnpi,
                    "matched_npi_2": compatible_offs[0]["npi_2"],
                    "person_name": " ".join(x for x in [lrow.get("FIRSTNAME", ""), lrow.get("MIDNAME", ""), lrow.get("LASTNAME", "")] if x).strip(),
                    "business_name": compatible_offs[0]["legal_name"],
                    "general_category": lgen,
                    "specialty": lspec,
                    "city": lcity,
                    "state": st,
                    "zip": (lrow.get("ZIP") or "").strip(),
                    "match_tier": "verified_nppes_official_npi1_crosswalk",
                    "match_basis": ver_basis,
                    "verification_note": "Cross-verified against CMS NPPES NPI-1 registry.",
                    "source_url": LEIE_URL,
                })

    for _ein, _oname, st, city, pname in conn.execute(
        """
        SELECT DISTINCT p.ein, p.org_name, o.state, o.city, p.person_name
        FROM irs990_people p
        JOIN irs990_orgs o ON o.ein = p.ein
        WHERE (p.is_officer = 1 OR p.is_key_employee = 1 OR p.is_highest_compensated = 1)
          AND p.person_name IS NOT NULL AND trim(p.person_name) != ''
        """
    ):
        toks = [
            t
            for t in re.findall(r"[A-Za-z]+", pname.upper())
            if t not in {"DR", "MR", "MS", "MRS", "JR", "SR", "II", "III", "MD", "PHD", "LCSW", "RN", "CPA", "ESQ", "MBA", "MSW", "EDD"}
        ]
        if len(toks) < 2 or not st:
            continue
        k = (toks[-1], toks[0], st.upper())
        if k not in leie_people:
            continue
        for lrow in leie_people[k]:
            lmid = re.sub(r"[^A-Z]", "", (lrow.get("MIDNAME") or "").upper())
            city_match = bool(city) and city.upper().strip() == (lrow.get("CITY") or "").upper().strip()
            mid_conflict = len(toks) >= 3 and bool(lmid) and toks[1][0] != lmid[0]
            if city_match and mid_conflict:
                rejected_collisions.append({
                    "source": "irs990_officer",
                    "name": pname,
                    "state": st.upper(),
                    "leie_name": f"{lrow.get('FIRSTNAME')} {lmid} {lrow.get('LASTNAME')}",
                    "reason": "conflicting_middle_name_same_city",
                })

    audit = {
        "source_url": LEIE_URL,
        "last_modified": last_mod,
        "total_leie_rows": len(rows),
        "total_leie_1128a2_patient_abuse_rows": sum(1 for x in rows if (x.get("EXCLTYPE") or "").lower() == "1128a2"),
        "matched_facility_npi_hits": matched_npi_hits,
        "unlinked_youth_rtc_nppes_universe_npi_hits": universe_npi_hits,
        "matched_facility_business_name_hits": biz_hits,
        "verified_nppes_authorized_official_hits": verified_official_hits,
        "verified_state_administrator_hits": 0,
        "verified_irs990_officer_hits": 0,
        "rejected_name_collisions_count": len(rejected_collisions),
        "rejected_name_collisions_sample": rejected_collisions[:20],
    }
    print(
        f"      OIG LEIE matched: {verified_official_hits} verified authorized officials, "
        f"{matched_npi_hits} facility NPIs, {biz_hits} business names, "
        f"{universe_npi_hits} unlinked youth-RTC NPPES universe NPIs "
        f"(rejected {len(rejected_collisions)} common-name collisions)"
    )
    return exclusions, audit


def fetch_and_match_kop_lawsuits(
    client: httpx.Client, ctx: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    print("[2/7] Fetching Kids Over Profits public lawsuits registry...")
    r = client.get(KOP_LAWSUITS_URL, timeout=30.0)
    r.raise_for_status()
    doc = lxml_html.fromstring(r.text)
    cards = doc.xpath('//div[contains(@class, "kop-record-card")]')
    print(f"      Parsed {len(cards)} KOP lawsuit cards")

    slug_to_fid = ctx["slug_to_fid"]
    facilities = ctx["facilities"]

    explicit_title_to_fid: list[tuple[str, int]] = [
        ("discovery ranch", 10335),
        ("hyde school at south woodstock", 12680),
        ("devereux glenholme", 12669),
        ("devereux pocono", 11602),
        ("southstone behavioral health", 12904),
        ("vista rtc", 10566),
    ]
    verified_explicit = [
        (pat, fid)
        for pat, fid in explicit_title_to_fid
        if fid in facilities and pat.split()[0] in facilities[fid]["name"].lower()
    ]

    skip_ids = {
        "lawsuit-111": "State v. O'Hara (Me. 1993) firearm manslaughter appeal unrelated to facility abuse",
        "lawsuit-113": "State v. O'Hara (Me. 1993) firearm manslaughter appeal unrelated to facility abuse",
        "lawsuit-235": "State v. Turner (NC 2002) probation violation appeal, not facility prosecution",
        "lawsuit-236": "Smith v. State community control revocation appeal, not facility abuse",
        "lawsuit-283": "Wells Fargo Vendor Financial Services equipment lease dispute, not abuse",
        "lawsuit-167": "Empty stub card (archive-only link, no court, docket, or summary)",
        "lawsuit-238": "Empty stub card (archive-only link, no court, docket, or summary)",
        "lawsuit-122": "Empty stub card (no court, docket, or summary)",
        "lawsuit-124": "Broken stub card ('complaints': CM/ECF PACER login page)",
        "lawsuit-125": "Broken stub card ('dismissed': empty record)",
        "lawsuit-170": "Broken stub card ('lawsuit': empty record)",
        "lawsuit-110": "Duplicate KOP card for Milonas v. Williams (covered by lawsuit-107)",
    }
    davis_dup_ids = {"lawsuit-161", "lawsuit-162", "lawsuit-164", "lawsuit-165"}

    cases: list[dict[str, Any]] = []
    skipped_log: list[dict[str, str]] = []
    filtered_commercial = 0

    for card in cards:
        lid = card.get("id") or ""
        title_els = card.xpath('.//h2[contains(@class, "kop-card-title")]')
        title = title_els[0].text_content().strip() if title_els else ""
        if lid in skip_ids:
            skipped_log.append({"kop_id": lid, "title": title, "reason": skip_ids[lid]})
            continue
        if lid in davis_dup_ids:
            skipped_log.append({
                "kop_id": lid,
                "title": title,
                "reason": "Merged into canonical prosecution record lawsuit-163 (State v. Mark W. Davis, 213-2021-CR-00030)",
            })
            continue

        status = (card.get("data-status") or "").strip()
        jurisdiction = (card.get("data-jurisdiction") or "").strip()
        claims_raw = card.get("data-claims") or "[]"
        try:
            claims = json.loads(html_lib.unescape(claims_raw))
            if not isinstance(claims, list):
                claims = []
        except Exception:
            claims = []

        meta_spans = [
            re.sub(r"\s+", " ", s.text_content()).strip()
            for s in card.xpath('.//div[contains(@class, "kop-card-meta")]/span')
        ]
        court = ""
        docket = ""
        date_filed = ""
        for sp in meta_spans:
            if sp == jurisdiction:
                continue
            if sp.startswith("Filed "):
                date_filed = parse_kop_date(sp)
            elif re.search(r"Court|Circuit|Division|Judicial|District|Superior|Chancery|Supreme|Tribunal", sp, re.I):
                court = sp
            elif re.search(r"\d", sp) and len(sp) <= 45:
                docket = sp
        if not docket:
            m_dock = re.search(r"\(([^)]*\d+:\d+-(?:cv|cr)-\d+[^)]*)\)", title, re.I)
            if m_dock:
                docket = m_dock.group(1).strip()

        summary_els = card.xpath('.//div[contains(@class, "kop-card-summary")]')
        summary = ""
        outcome = ""
        if summary_els:
            full_sum = re.sub(r"\s+", " ", summary_els[0].text_content()).strip()
            m_out = re.search(r"Outcome:\s*(.+)$", full_sum)
            if m_out:
                outcome = m_out.group(1).strip()
                summary = full_sum[: m_out.start()].strip()
            else:
                summary = full_sum

        fac_hrefs = card.xpath('.//a[contains(@href, "/facility/")]/@href')
        op_hrefs = card.xpath('.//a[contains(@href, "/operator/")]/@href')
        src_hrefs = card.xpath('.//a[contains(@class, "kop-card-link")]/@href')
        all_non_fac_hrefs = [
            u for u in src_hrefs if "/facility/" not in u and "/submit-lawsuit" not in u
        ]

        def url_rank(u: str) -> int:
            if any(d in u for d in ("courtlistener.com", "govinfo.gov", "uscourts.gov", "courts.gov", ".gov/")):
                return 0
            if any(d in u for d in ("justia.com", "findlaw.com", "casetext.com", "pacermonitor.com")):
                return 1
            if "kidsoverprofits.org/wp-content/" in u:
                return 2
            return 3

        all_non_fac_hrefs = sorted(dict.fromkeys(all_non_fac_hrefs), key=url_rank)
        source_url = all_non_fac_hrefs[0] if all_non_fac_hrefs else f"{KOP_LAWSUITS_URL}#{lid}"
        extra_urls = all_non_fac_hrefs[1:5]

        fids: list[int] = []
        match_tier = ""
        match_basis = ""
        for href in fac_hrefs:
            slug = href.rstrip("/").split("/")[-1]
            if slug in slug_to_fid and slug_to_fid[slug] not in fids:
                fids.append(slug_to_fid[slug])
        if fids:
            match_tier = "exact_kop_facility_slug"
            match_basis = "Exact Kids Over Profits facility URL slug match against facilities.url."
        else:
            t_low = title.lower()
            for pat, fid in verified_explicit:
                if pat in t_low:
                    fids.append(fid)
                    match_tier = "exact_facility_name_match"
                    match_basis = f"Unambiguous facility name ({pat}) in KOP lawsuit title matched facilities.id={fid}."
                    break

        op_name = ""
        if op_hrefs:
            op_name = op_hrefs[0].rstrip("/").split("/")[-1].replace("-", " ").title()
        else:
            for op_kw, op_label in [
                ("universal health services", "Universal Health Services (UHS)"),
                ("devereux", "Devereux Advanced Behavioral Health"),
                ("acadia healthcare", "Acadia HealthCare"),
                ("sequel", "Sequel TSI"),
                ("truecore", "TrueCore Behavioral Solutions"),
                ("teen challenge", "Teen Challenge"),
                ("aspen education", "Aspen Education Group"),
                ("rite of passage", "Rite of Passage, Inc."),
                ("wwasps", "WWASPS"),
                ("cedu", "CEDU"),
                ("family help", "Family Help & Wellness"),
                ("meridian behavioral", "EOSIS"),
            ]:
                if op_kw in (title + " " + summary).lower():
                    op_name = op_label
                    break
        if not fids and op_name:
            match_tier = "operator_level_kop_record"
            match_basis = f"KOP verified lawsuit naming operator {op_name} (no single facility slug tagged)."
        elif not fids:
            skipped_log.append({"kop_id": lid, "title": title, "reason": "No matched facility or tracked operator"})
            continue

        combined_text = f"{title} {' '.join(claims)} {summary}".lower()
        is_insurance_declaratory = bool(
            re.search(
                r"\b(insurance co\.?|insurance company|insurance corp\.?|indemnity insurance|homeland insurance|brotherhood mutual|markel american|markel insurance|kinsale insurance|nautilus insurance|scottsdale insurance|equipment lease|vendor financial)\b",
                title.lower(),
            )
        )
        is_pure_non_abuse_commercial = is_insurance_declaratory or (
            bool(
                re.search(
                    r"\b(trademark action|flsa action|fair labor standards|zoning|land use|board of supervisors|lane county|metropolitan government|equitable subordination|chapter 7|chapter 11)\b",
                    combined_text,
                )
            )
            and not re.search(
                r"\b(abuse|wrongful death|negligence|false claims|qui tam|rico|criminal|indict|assault|restraint|suicide|neglect|fraud)\b",
                combined_text,
            )
        )
        if is_pure_non_abuse_commercial:
            filtered_commercial += 1
            skipped_log.append({
                "kop_id": lid,
                "title": title,
                "reason": "Filtered non-abuse commercial/insurance/zoning/employment suit",
            })
            continue

        is_fed_crim = (
            lid == "lawsuit-117"
            or (
                jurisdiction.lower() == "federal"
                and (
                    bool(re.search(r"-cr-\d+", docket, re.I))
                    or (title.lower().startswith("united states v.") and "ex rel" not in title.lower())
                )
            )
        )
        is_state_crim = lid in {"lawsuit-49", "lawsuit-50", "lawsuit-163"}
        is_fca_fraud = (
            not is_fed_crim
            and not is_state_crim
            and bool(
                re.search(
                    r"\b(ex rel\.?|false claims act|qui tam|medicaid fraud|medicare fraud|securities fraud|billing fraud|kickback)\b",
                    combined_text,
                )
            )
        )

        if is_fed_crim:
            case_cat = "criminal_federal"
        elif is_state_crim:
            case_cat = "criminal_state"
        elif is_fca_fraud:
            case_cat = "civil_fraud_or_fca"
        else:
            case_cat = "civil_abuse_or_wrongful_death"

        if lid == "lawsuit-163":
            summary = (
                "State of New Hampshire criminal prosecution of Mark W. Davis (Cheshire County Superior Court, "
                "213-2021-CR-00030) for four counts of possession of child sexual abuse images; merges five "
                "Cheshire County indictment and arraignment filings tracked by KOP."
            )

        state_code = ""
        if fids:
            state_code = facilities[fids[0]]["state"]
        elif jurisdiction:
            for st_k, st_v in STATE_NAMES.items():
                if st_v == jurisdiction.lower():
                    state_code = st_k
                    break

        cases.append({
            "case_id": f"kop-{lid}",
            "case_category": case_cat,
            "is_criminal": case_cat in ("criminal_federal", "criminal_state"),
            "facility_ids": fids,
            "facility_names": [facilities[fid]["name"] for fid in fids],
            "operator_name": op_name,
            "state": state_code,
            "jurisdiction": jurisdiction or ("Federal" if "united states district" in court.lower() else "State"),
            "court": court,
            "docket_number": docket,
            "case_name": title,
            "date_filed": date_filed,
            "status": status,
            "outcome": outcome,
            "claims": claims,
            "summary": summary[:1200],
            "source_name": "kids_over_profits_lawsuits",
            "source_url": source_url,
            "additional_urls": extra_urls,
            "match_tier": match_tier,
            "match_basis": match_basis,
        })

    audit = {
        "source_url": KOP_LAWSUITS_URL,
        "total_cards_parsed": len(cards),
        "retained_cases": len(cases),
        "filtered_non_abuse_commercial": filtered_commercial,
        "skipped_or_merged_count": len(skipped_log),
        "skipped_or_merged_details": skipped_log[:25],
    }
    print(f"      KOP retained {len(cases)} verified court cases (filtered {filtered_commercial} commercial/insurance/zoning)")
    return cases, audit


def fetch_and_match_doj_and_oig_enforcement(
    client: httpx.Client, ctx: dict[str, Any]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    print("[3/7] Querying DOJ Press Releases API and HHS OIG Enforcement Actions...")
    facilities = ctx["facilities"]

    doj_queries = [
        "Universal Health",
        "Devereux",
        "Acadia Healthcare",
        "residential treatment",
        "psychiatric residential",
        "youth facility",
        "juvenile facility",
        "juvenile detention",
        "youth center",
    ]
    raw_releases: dict[str, dict[str, Any]] = {}
    for q in doj_queries:
        try:
            r = client.get(
                DOJ_PR_API_URL,
                params={"pagesize": 50, "sort": "date", "direction": "DESC", "parameters[title]": q},
                timeout=20.0,
            )
            if r.status_code == 200:
                for item in r.json().get("results", []):
                    u = item.get("url") or item.get("uuid")
                    if u and u not in raw_releases:
                        raw_releases[u] = item
        except Exception as exc:
            print(f"      [warn] DOJ query {q!r} error: {exc}")
        time.sleep(0.15)

    oig_links_by_op: dict[str, list[str]] = {}
    for op_q in ["Universal Health", "Acadia Healthcare", "Devereux"]:
        try:
            r = client.get(OIG_ENFORCEMENT_URL, params={"text": op_q}, timeout=15.0)
            if r.status_code == 200:
                links = [
                    "https://oig.hhs.gov" + m
                    for m in re.findall(r'href="(/fraud/enforcement/[^"]+)"', r.text)
                    if m not in ("/fraud/enforcement/about/", "/fraud/enforcement/civil-monetary-penalty-authorities/")
                ]
                oig_links_by_op[op_q] = list(dict.fromkeys(links))[:5]
        except Exception:
            oig_links_by_op[op_q] = []

    rules: list[dict[str, Any]] = [
        {
            "key": "doj-fox-run-mackendrick-2026",
            "match_fn": lambda t, b: "mackendrick" in b and "belmont county" in b,
            "case_category": "criminal_federal",
            "facility_ids": [13227],
            "operator_name": "Universal Health Services (UHS)",
            "state": "OH",
            "court": "United States District Court for the Southern District of Ohio",
            "docket_number": "",
            "case_name": "United States v. Randall J. MacKendrick (Former CEO, Fox Run Center for Children and Adolescents)",
            "claims": ["Attempted coercion and enticement of a minor", "Possession of child pornography"],
            "match_basis": "USAO S.D. Ohio federal arrest of Randall J. MacKendrick (St. Clairsville, Belmont County, OH), verified former CEO of Fox Run Center for Children and Adolescents (facility_id=13227).",
        },
        {
            "key": "doj-miami-dade-rjdc-johnson-2018",
            "match_fn": lambda t, b: "miami-dade juvenile detention officer" in t and "antwan lenard johnson" in b,
            "case_category": "criminal_federal",
            "facility_ids": [11199],
            "operator_name": "Florida Department of Juvenile Justice",
            "state": "FL",
            "court": "United States District Court for the Southern District of Florida",
            "docket_number": "1:18-cr-20337",
            "case_name": "United States v. Antwan Lenard Johnson (Miami-Dade Regional Juvenile Detention Center)",
            "claims": ["Deprivation of rights under color of law resulting in death (18 U.S.C. 242)"],
            "match_basis": "DOJ Civil Rights Division and USAO S.D. Fla. federal indictment for beating death of detainee Elord Revolte at Miami-Dade RJDC (facility_id=11199, deaths=2).",
        },
        {
            "key": "doj-horizon-bronx-seymour-2023",
            "match_fn": lambda t, b: "horizon juvenile center" in b and ("daquan seymour" in b or "rashawn walker" in b),
            "case_category": "criminal_federal",
            "facility_ids": [12068],
            "operator_name": "NYC Administration for Children's Services",
            "state": "NY",
            "court": "United States District Court for the Southern District of New York",
            "docket_number": "1:23-cr-00373",
            "case_name": "United States v. Daquan Seymour and Rashawn Walker (Horizon Juvenile Center)",
            "claims": ["Deprivation of civil rights under color of law", "False report / obstruction"],
            "match_basis": "USAO S.D.N.Y. federal criminal prosecution (1:23-cr-00373) and Nov 2024 guilty plea of Horizon Juvenile Center supervisor Daquan Seymour (facility_id=12068).",
        },
        {
            "key": "doj-crossroads-brooklyn-contraband-2024",
            "match_fn": lambda t, b: "crossroads juvenile center" in b and ("bolton" in b or "contraband" in t or "bribes" in t),
            "case_category": "criminal_federal",
            "facility_ids": [12049],
            "operator_name": "NYC Administration for Children's Services",
            "state": "NY",
            "court": "United States District Court for the Eastern District of New York",
            "docket_number": "",
            "case_name": "United States v. Da'Vante Bolton, Roger Francis, Christopher Craig, Nigel King, and Octavia Napier (Crossroads Juvenile Center)",
            "claims": ["Travel Act bribery conspiracy (smuggling weapons, drugs, and contraband into juvenile detention)"],
            "match_basis": "USAO E.D.N.Y. federal criminal complaints (June 2024) and guilty pleas (Oct 2024) of five Youth Development Specialists at Crossroads Juvenile Center (facility_id=12049). Note: contraband bribery prosecution, unrelated to the 2026 death.",
        },
        {
            "key": "doj-green-hill-wa-2021",
            "match_fn": lambda t, b: "green hill school" in b and ("contraband" in b or "bribes" in b),
            "case_category": "criminal_federal",
            "facility_ids": [12948],
            "operator_name": "Washington Department of Children, Youth, and Families",
            "state": "WA",
            "court": "United States District Court for the Western District of Washington",
            "docket_number": "",
            "case_name": "United States v. Former Green Hill School Guard (Extortion / Contraband Bribery)",
            "claims": ["Extortion under color of official right", "Bribery / smuggling contraband"],
            "match_basis": "USAO W.D. Wash. federal grand jury indictment (Mar 2021) and guilty plea (Jul 2021) of former Green Hill School guard in Chehalis, WA (facility_id=12948).",
        },
        {
            "key": "doj-white-river-ar-2017",
            "match_fn": lambda t, b: "white river" in b and "juvenile detention" in b and ("kendrick" in b or "benton" in b or "fuller" in b),
            "case_category": "criminal_federal",
            "facility_ids": [11556],
            "operator_name": "White River Regional Juvenile Detention Center",
            "state": "AR",
            "court": "United States District Court for the Eastern District of Arkansas",
            "docket_number": "",
            "case_name": "United States v. Peggy Kendrick, Dennis Fuller, Jason Benton, Will Ray, and Thomas Farris (White River JDC)",
            "claims": ["Conspiracy to assault juvenile detainees under color of law", "Deprivation of civil rights", "Obstruction of justice"],
            "match_basis": "DOJ Civil Rights Division and USAO E.D. Ark. federal criminal indictments (2017), guilty pleas, and prison sentences (2019) for five White River JDC officers/supervisors (facility_id=11556).",
        },
        {
            "key": "doj-leflore-ms-crim-2018",
            "match_fn": lambda t, b: ("leflore county juvenile detention" in b or ("edward gibson" in b and "dianne williams" in b)) and ("indicted" in t or "plead guilty" in t),
            "case_category": "criminal_federal",
            "facility_ids": [13948],
            "operator_name": "Leflore County, Mississippi",
            "state": "MS",
            "court": "United States District Court for the Northern District of Mississippi",
            "docket_number": "",
            "case_name": "United States v. Edward Gibson and Dianne Williams (Leflore County Juvenile Detention Center)",
            "claims": ["Deprivation of civil rights under color of law (assault of juvenile detainees)", "Obstruction / cover-up"],
            "match_basis": "DOJ Civil Rights Division federal indictment (Mar 2018) and guilty pleas (May 2018) for officer assault and supervisor cover-up at Leflore County JDC, Greenwood, MS (facility_id=13948).",
        },
        {
            "key": "doj-shuman-pa-2015",
            "match_fn": lambda t, b: "shuman center" in t and "color of law" in b,
            "case_category": "criminal_federal",
            "facility_ids": [11619],
            "operator_name": "Allegheny County / Shuman Juvenile Detention Center",
            "state": "PA",
            "court": "United States District Court for the Western District of Pennsylvania",
            "docket_number": "",
            "case_name": "United States v. Shuman Center Youth Care Worker (18 U.S.C. 242)",
            "claims": ["Deprivation of civil rights under color of law (federal misdemeanor)"],
            "match_basis": "USAO W.D. Pa. federal criminal conviction and sentencing (May 2015) of former Shuman Center youth care worker in Pittsburgh, PA (facility_id=11619).",
        },
        {
            "key": "doj-southwest-key-pacheco-2018",
            "match_fn": lambda t, b: "levian d. pacheco" in b and "southwest key" in b,
            "case_category": "criminal_federal",
            "facility_ids": [],
            "operator_name": "Southwest Key Programs",
            "state": "AZ",
            "court": "United States District Court for the District of Arizona",
            "docket_number": "",
            "case_name": "United States v. Levian D. Pacheco (Southwest Key Casa Kokopelli Facility)",
            "claims": ["Sexual abuse of a ward (3 counts)", "Abusive sexual contact with a ward (7 counts)"],
            "match_basis": "USAO D. Ariz. federal jury conviction (Sep 2018) and 19-year federal prison sentence (Jan 2019) at Southwest Key Casa Kokopelli in Mesa, AZ (operator-level match; Casa Kokopelli branch not in KOP table).",
        },
        {
            "key": "doj-uhs-fca-122m-2020",
            "match_fn": lambda t, b: "universal health services" in t and ("122 million" in t or "117 million" in t),
            "case_category": "civil_fraud_or_fca",
            "facility_ids": [],
            "operator_name": "Universal Health Services (UHS)",
            "state": "PA",
            "court": "U.S. Department of Justice Civil Division / USAO E.D. Pa., N.D. Ga., M.D. Fla.",
            "docket_number": "",
            "case_name": "United States et al. v. Universal Health Services, Inc. and UHS of Delaware, Inc. ($122M FCA Settlement)",
            "claims": ["False Claims Act (medically unnecessary inpatient behavioral health billing, inadequate care, illegal kickbacks)"],
            "match_basis": "DOJ national False Claims Act civil settlement ($122M) with Universal Health Services (operator of 79 facilities in database); includes 5-year OIG Corporate Integrity Agreement.",
            "extra_oig_op": "Universal Health",
        },
        {
            "key": "doj-uhs-keystone-marion-fca-2012",
            "match_fn": lambda t, b: "marion, virginia" in t and "universal health services" in b,
            "case_category": "civil_fraud_or_fca",
            "facility_ids": [12880],
            "operator_name": "Universal Health Services (UHS)",
            "state": "VA",
            "court": "U.S. Department of Justice / Commonwealth of Virginia (False Claims Act)",
            "docket_number": "",
            "case_name": "United States and Virginia v. Universal Health Services, Inc. and Keystone Marion, LLC",
            "claims": ["False Claims Act (Medicaid billing at residential youth treatment facility)"],
            "match_basis": "DOJ March 2012 False Claims Act settlement directly naming UHS subsidiary Keystone Marion, LLC in Marion, VA (facility_id=12880, Keystone Marion Youth Center).",
        },
        {
            "key": "doj-devereux-prtf-fca-2026",
            "match_fn": lambda t, b: "devereux foundation" in t and "7.75 million" in t,
            "case_category": "civil_fraud_or_fca",
            "facility_ids": [],
            "operator_name": "Devereux Advanced Behavioral Health",
            "state": "PA",
            "court": "United States Attorney's Office, Eastern District of Pennsylvania (False Claims Act)",
            "docket_number": "",
            "case_name": "United States v. The Devereux Foundation d/b/a Devereux Advanced Behavioral Health ($7.75M FCA Settlement)",
            "claims": ["False Claims Act (Medicaid billing at Pennsylvania PRTFs despite inadequate staffing, assaults, elopements, and abuse)"],
            "match_basis": "USAO E.D. Pa. December 22, 2026 False Claims Act settlement ($7.75M) directly naming Devereux Advanced Behavioral Health (operator of 46 facilities in database).",
            "extra_oig_op": "Devereux",
        },
        {
            "key": "doj-acadia-fca-2024",
            "match_fn": lambda t, b: "acadia healthcare" in t and "19.85m" in t,
            "case_category": "civil_fraud_or_fca",
            "facility_ids": [],
            "operator_name": "Acadia HealthCare",
            "state": "TN",
            "court": "U.S. Department of Justice Civil Division / USAO M.D. Fla. (False Claims Act)",
            "docket_number": "",
            "case_name": "United States et al. v. Acadia Healthcare Company, Inc. ($19.85M FCA Settlement)",
            "claims": ["False Claims Act (medically unnecessary inpatient behavioral health services)"],
            "match_basis": "DOJ September 26, 2024 False Claims Act settlement ($19.85M) directly naming Acadia Healthcare Company, Inc. (operator of 13 facilities in database).",
            "extra_oig_op": "Acadia Healthcare",
        },
        {
            "key": "doj-pathway-al-fca-2022",
            "match_fn": lambda t, b: "pathway, inc." in b and "baldwin county" in b and "false claims" in t,
            "case_category": "civil_fraud_or_fca",
            "facility_ids": [13679],
            "operator_name": "Pathway, Inc.",
            "state": "AL",
            "court": "United States Attorney's Office, Southern District of Alabama (False Claims Act)",
            "docket_number": "",
            "case_name": "United States v. Pathway, Inc. and Pathway of Baldwin County, LLC ($3.50M FCA Settlement)",
            "claims": ["False Claims Act (wrongful Medicaid billing for unprovided youth rehabilitation services)"],
            "match_basis": "USAO S.D. Ala. December 16, 2022 False Claims Act settlement ($3,496,331.92) naming Pathway, Inc. in Alabama (facility_id=13679).",
        },
        {
            "key": "doj-walnut-grove-cripa-2012",
            "match_fn": lambda t, b: "walnut grove youth correctional facility" in t,
            "case_category": "civil_abuse_or_wrongful_death",
            "facility_ids": [13965],
            "operator_name": "Mississippi Department of Corrections / Management & Training Corp.",
            "state": "MS",
            "court": "U.S. Department of Justice Civil Rights Division (CRIPA)",
            "docket_number": "",
            "case_name": "DOJ CRIPA Investigation and Constitutional Findings: Walnut Grove Youth Correctional Facility",
            "claims": ["CRIPA constitutional violations (excessive force, staff sexual misconduct, failure to protect youth)"],
            "match_basis": "DOJ Civil Rights Division March 2012 findings naming Walnut Grove Youth Correctional Facility, MS (facility_id=13965).",
        },
        {
            "key": "doj-leflore-ms-cripa-2015",
            "match_fn": lambda t, b: "leflore county" in t and ("settles claims" in t or "court-ordered agreement" in t),
            "case_category": "civil_abuse_or_wrongful_death",
            "facility_ids": [13948],
            "operator_name": "Leflore County, Mississippi",
            "state": "MS",
            "court": "United States District Court for the Northern District of Mississippi (DOJ Civil Rights Division)",
            "docket_number": "",
            "case_name": "United States v. Leflore County, Mississippi (Leflore County Juvenile Detention Center CRIPA Agreement)",
            "claims": ["CRIPA / constitutional conditions of confinement and youth safety"],
            "match_basis": "DOJ Civil Rights Division May 2015 court-ordered settlement agreement directly naming Leflore County JDC, Greenwood, MS (facility_id=13948).",
        },
        {
            "key": "doj-terrebonne-la-cripa-2011",
            "match_fn": lambda t, b: "terrebonne parish" in t and "juvenile detention" in t,
            "case_category": "civil_abuse_or_wrongful_death",
            "facility_ids": [13803],
            "operator_name": "Terrebonne Parish, Louisiana",
            "state": "LA",
            "court": "United States District Court for the Eastern District of Louisiana (DOJ Civil Rights Division)",
            "docket_number": "",
            "case_name": "United States v. Terrebonne Parish (Terrebonne Parish Juvenile Detention Center CRIPA Suit)",
            "claims": ["CRIPA / unconstitutional conditions of confinement"],
            "match_basis": "DOJ Civil Rights Division federal civil rights lawsuit and consent decree naming Terrebonne Parish Juvenile Detention Center, LA (facility_id=13803).",
        },
        {
            "key": "doj-strickland-al-ada-2015",
            "match_fn": lambda t, b: "strickland youth center" in t,
            "case_category": "civil_abuse_or_wrongful_death",
            "facility_ids": [13662],
            "operator_name": "Mobile County Commission",
            "state": "AL",
            "court": "United States Attorney's Office, Southern District of Alabama (ADA Settlement)",
            "docket_number": "",
            "case_name": "United States v. Mobile County Commission (Strickland Youth Center ADA Settlement)",
            "claims": ["Americans with Disabilities Act accessibility settlement"],
            "match_basis": "USAO S.D. Ala. September 2015 ADA settlement agreement directly naming Strickland Youth Center, Mobile, AL (facility_id=13662).",
        },
    ]

    matched_by_key: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in raw_releases.values():
        t = html_lib.unescape(item.get("title") or "").lower()
        b = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html_lib.unescape(item.get("body") or ""))).lower()
        for rule in rules:
            if rule["match_fn"](t, b):
                matched_by_key[rule["key"]].append(item)

    cases: list[dict[str, Any]] = []
    for rule in rules:
        items = matched_by_key.get(rule["key"], [])
        if not items:
            continue

        def item_ts(it: dict[str, Any]) -> int:
            d = str(it.get("date") or "0")
            return int(d) if d.isdigit() else 0

        items.sort(key=item_ts)
        earliest = items[0]
        latest = items[-1]
        ts_first = item_ts(earliest)
        date_filed = (
            dt.datetime.fromtimestamp(ts_first, dt.timezone.utc).strftime("%Y-%m-%d")
            if ts_first > 0
            else ""
        )
        urls = list(dict.fromkeys([it.get("url", "") for it in reversed(items) if it.get("url")]))
        if rule.get("extra_oig_op"):
            urls.extend([u for u in oig_links_by_op.get(rule["extra_oig_op"], []) if u not in urls])
        body_clean = re.sub(
            r"\s+", " ", re.sub(r"<[^>]+>", " ", html_lib.unescape(latest.get("body") or ""))
        ).strip()
        fids = [fid for fid in rule["facility_ids"] if fid in facilities]
        cases.append({
            "case_id": rule["key"],
            "case_category": rule["case_category"],
            "is_criminal": rule["case_category"] in ("criminal_federal", "criminal_state"),
            "facility_ids": fids,
            "facility_names": [facilities[fid]["name"] for fid in fids],
            "operator_name": rule["operator_name"],
            "state": rule["state"],
            "jurisdiction": "Federal",
            "court": rule["court"],
            "docket_number": rule.get("docket_number", ""),
            "case_name": rule["case_name"],
            "date_filed": date_filed,
            "status": "DOJ Enforcement Action",
            "outcome": html_lib.unescape(latest.get("title") or "").strip(),
            "claims": rule["claims"],
            "summary": body_clean[:1000],
            "source_name": "doj_press_releases_api",
            "source_url": urls[0] if urls else DOJ_PR_API_URL,
            "additional_urls": urls[1:5],
            "match_tier": "exact_doj_facility_match" if fids else "exact_doj_operator_match",
            "match_basis": rule["match_basis"],
        })

    audit = {
        "doj_api_url": DOJ_PR_API_URL,
        "oig_enforcement_url": OIG_ENFORCEMENT_URL,
        "queries_executed": len(doj_queries),
        "unique_releases_scanned": len(raw_releases),
        "verified_cases_matched": len(cases),
        "oig_enforcement_operator_links": {k: len(v) for k, v in oig_links_by_op.items()},
    }
    print(f"      DOJ/OIG scanned {len(raw_releases)} unique releases -> matched {len(cases)} verified actions")
    return cases, audit


def build_courtlistener_target_batches(
    conn: sqlite3.Connection, ctx: dict[str, Any]
) -> tuple[list[tuple[str, list[str]]], dict[str, list[tuple[int, str, str]]], dict[str, Any]]:
    """Build clean deduplicated query batches covering all 206 death facilities, all 920 severe
    facilities, and major multi-facility operators."""
    rows = conn.execute(
        """
        SELECT f.id, f.name, f.state, f.deaths, COALESCE(s.sev_cnt, 0) as sev_cnt
        FROM facilities f
        LEFT JOIN (
            SELECT flm.facility_id, COUNT(DISTINCT ic.citation_id) as sev_cnt
            FROM facility_license_matches flm
            JOIN inspection_citations ic ON ic.license_key = flm.license_key
            WHERE ic.is_severe = 1
            GROUP BY flm.facility_id
        ) s ON s.facility_id = f.id
        WHERE f.deaths > 0 OR COALESCE(s.sev_cnt, 0) > 0
        ORDER BY f.deaths DESC, sev_cnt DESC, f.id
        """
    ).fetchall()

    term_to_facs: dict[str, list[tuple[int, str, str]]] = defaultdict(list)
    death_terms_list: list[str] = []
    sev_terms_list: list[str] = []
    seen_low: set[str] = set()
    skipped_generic = 0

    for fid, name, st, deaths, _sev in rows:
        ct = clean_facility_query_term(name)
        low = ct.lower()
        words = ct.split()
        is_distinctive_short = low in DISTINCTIVE_SHORT_DEATH_TERMS
        is_generic = (
            not is_distinctive_short
            and (
                len(ct) < 7
                or len(words) < 2
                or low in GENERIC_FACILITY_NAMES
                or bool(re.match(r"^(home|house|center|academy|school|ranch|camp|cottage|lodge|manor|villa|place)\s+\d+$", ct, re.I))
            )
        )
        if is_generic:
            skipped_generic += 1
            continue
        term_to_facs[low].append((fid, (st or "").upper(), name))
        if low not in seen_low:
            seen_low.add(low)
            if deaths > 0:
                death_terms_list.append(ct)
            else:
                sev_terms_list.append(ct)

    def pack_by_chars(items: list[str], max_chars: int = 2100) -> list[list[str]]:
        out_batches: list[list[str]] = []
        cur: list[str] = []
        cur_len = 0
        for t in items:
            add = len(t) + 6
            if cur and cur_len + add > max_chars:
                out_batches.append(cur)
                cur = [t]
                cur_len = add
            else:
                cur.append(t)
                cur_len += add
        if cur:
            out_batches.append(cur)
        return out_batches

    batches: list[tuple[str, list[str]]] = [("operators", [t[0] for t in MAJOR_OPERATORS])]
    for idx, grp in enumerate(pack_by_chars(death_terms_list, max_chars=3400), start=1):
        batches.append((f"deaths_w{idx}", grp))
    for idx, grp in enumerate(pack_by_chars(sev_terms_list, max_chars=3400), start=1):
        batches.append((f"severe_w{idx}", grp))

    meta = {
        "distinctive_death_terms": len(death_terms_list),
        "distinctive_severe_terms": len(sev_terms_list),
        "operators_terms": len(MAJOR_OPERATORS),
        "skipped_generic_facilities": skipped_generic,
        "total_batches": len(batches),
    }
    return batches, term_to_facs, meta


def trim_cl_item(item: dict[str, Any], stype: str) -> dict[str, Any]:
    """Store only compact, token-free fields from a CourtListener search result."""
    snippet = ""
    if stype == "r":
        docs = item.get("recap_documents") or []
        snippets = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(d.get("snippet") or d.get("description") or ""))).strip()
            for d in docs[:3]
        ]
        snippet = " | ".join(s for s in snippets if s)[:600]
    else:
        ops = item.get("opinions") or []
        snippets = [
            re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(o.get("snippet") or ""))).strip()
            for o in ops[:2]
        ]
        snippet = " | ".join(s for s in snippets if s)[:600]

    parties = item.get("party") or []
    if isinstance(parties, list):
        parties = parties[:10]
    else:
        parties = []

    return {
        "caseName": item.get("caseName") or "",
        "docketNumber": item.get("docketNumber") or "",
        "court": item.get("court") or "",
        "court_id": item.get("court_id") or "",
        "dateFiled": item.get("dateFiled") or "",
        "dateTerminated": item.get("dateTerminated") or "",
        "suitNature": item.get("suitNature") or "",
        "cause": item.get("cause") or "",
        "status": item.get("status") or "",
        "docket_id": item.get("docket_id"),
        "cluster_id": item.get("cluster_id"),
        "docket_absolute_url": item.get("docket_absolute_url") or "",
        "absolute_url": item.get("absolute_url") or "",
        "citation": (item.get("citation") or [])[:4] if isinstance(item.get("citation"), list) else [],
        "party": parties,
        "snippet": snippet,
    }


def fetch_and_match_courtlistener(
    conn: sqlite3.Connection,
    ctx: dict[str, Any],
    existing_dockets: set[str],
    existing_cl_urls: set[str],
    cache_dir: Path,
    pace_seconds: float = 12.3,
    max_pages_per_batch: int = 3,
    cache_only: bool = False,
) -> tuple[list[dict[str, Any]], set[str], dict[str, Any]]:
    """Run authenticated 4-track CourtListener v4 sweep (RECAP dockets + appellate opinions)
    with resumable token-free disk cache and strict false-positive filtering."""
    token = os.environ.get("COURTLISTENER_API_TOKEN", "").strip()
    cache_dir.mkdir(parents=True, exist_ok=True)

    if not token and not cache_only:
        print("[4/7] CourtListener token not set; probing unauthenticated access status...")
        probe: dict[str, Any] = {"status": "auth_required", "endpoints": {}}
        with httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=15.0) as pc:
            for label, url in [("v4_search", COURTLISTENER_V4_URL), ("v3_search", COURTLISTENER_V3_URL)]:
                try:
                    resp = pc.get(url, params={"q": "Universal Health Services", "type": "r"})
                    probe["endpoints"][label] = {"http_status": resp.status_code, "detail": resp.text[:200]}
                except Exception as exc:
                    probe["endpoints"][label] = {"error": str(exc)}
        probe["note"] = "CourtListener v4 (HTTP 401) and v3 (HTTP 403) require COURTLISTENER_API_TOKEN."
        return [], set(), probe

    print("[4/7] Running authenticated CourtListener v4 sweep (type=r RECAP and type=o opinions)...")
    batches, term_to_facs, batch_meta = build_courtlistener_target_batches(conn, ctx)
    facilities = ctx["facilities"]

    SUIT_NATURE_FILTER = (
        '("Personal Injury" OR "Personal Inj" OR "Malpractice" OR "Civil Rights: Other" OR '
        '"Other Civil Rights" OR "Prisoner: Civil Rights" OR "False Claims" OR "Qui Tam" OR '
        '"Racketeer" OR "Education" OR "Disabilities - Other" OR "Assault")'
    )
    RECAP_CRIM_KWS = (
        '("sexual abuse" OR "child abuse" OR "child pornography" OR "enticement" OR "manslaughter" OR '
        '"deprivation of rights" OR "color of law" OR "medicaid fraud" OR "health care fraud" OR '
        '"cruelty to" OR "negligent homicide" OR "former CEO" OR "former director" OR "youth care worker" OR '
        '"detention officer")'
    )
    CRIM_OPINION_KWS = (
        '(manslaughter OR homicide OR "child abuse" OR "sexual abuse" OR "criminal mistreatment" OR '
        '"child endangerment" OR "cruelty to" OR "medicaid fraud" OR "health care fraud" OR '
        '"enticement" OR "reckless endangerment")'
    )
    CIVIL_OPINION_KWS = (
        '("wrongful death" OR "sexual abuse" OR "physical abuse" OR "prone restraint" OR '
        '"false claims" OR "qui tam" OR "negligent supervision" OR "malpractice" OR '
        '"civil rights" OR "child abuse" OR "medicaid fraud")'
    )

    tracks: list[tuple[str, str]] = [
        ("recap_crim", "r"),
        ("opinions_crim", "o"),
        ("recap_civil", "r"),
        ("opinions_civil", "o"),
    ]

    headers = {"User-Agent": USER_AGENT}
    if token:
        headers["Authorization"] = f"Token {token}"

    last_req_ts = 0.0
    api_calls_made = 0
    cache_hits = 0
    rate_limit_retries = 0
    errors_count = 0

    def fetch_page(client: httpx.Client, cache_file: Path, params: dict[str, Any] | None, next_url: str | None, stype: str, label: str) -> dict[str, Any] | None:
        nonlocal last_req_ts, api_calls_made, cache_hits, rate_limit_retries, errors_count
        if cache_file.exists():
            cache_hits += 1
            return json.loads(cache_file.read_text(encoding="utf-8"))
        if cache_only:
            return None

        for attempt in range(6):
            elapsed = time.monotonic() - last_req_ts
            if last_req_ts > 0 and elapsed < pace_seconds:
                time.sleep(pace_seconds - elapsed)
            last_req_ts = time.monotonic()
            try:
                if next_url:
                    resp = client.get(next_url, timeout=30.0)
                else:
                    resp = client.get(COURTLISTENER_V4_URL, params=params, timeout=30.0)
                api_calls_made += 1
            except Exception as exc:
                errors_count += 1
                print(f"      [warn] CL {label} network error (attempt {attempt + 1}): {exc}", flush=True)
                time.sleep(5 * (attempt + 1))
                continue

            if resp.status_code == 429:
                rate_limit_retries += 1
                ra = int(resp.headers.get("retry-after", "15"))
                print(f"      [429] CL {label} throttled; sleeping {ra + 2}s", flush=True)
                time.sleep(ra + 2)
                continue
            if resp.status_code >= 500:
                errors_count += 1
                print(f"      [5xx] CL {label} HTTP {resp.status_code}; backoff", flush=True)
                time.sleep(10 * (attempt + 1))
                continue
            if resp.status_code != 200:
                errors_count += 1
                print(f"      [warn] CL {label} HTTP {resp.status_code}: {resp.text[:160]}", flush=True)
                return None

            raw = resp.json()
            trimmed = {
                "label": label,
                "type": stype,
                "count": raw.get("count", 0),
                "next": raw.get("next"),
                "results": [trim_cl_item(x, stype) for x in raw.get("results", [])],
            }
            cache_file.write_text(json.dumps(trimmed, ensure_ascii=False), encoding="utf-8")
            return trimmed
        return None

    raw_by_track: dict[str, list[dict[str, Any]]] = defaultdict(list)

    with httpx.Client(headers=headers, follow_redirects=True) as cl_client:
        if cache_only:
            for track_name, _stype in tracks:
                t_files = sorted(cache_dir.glob(f"{track_name}__*.json"))
                for cf in t_files:
                    cache_hits += 1
                    data = json.loads(cf.read_text(encoding="utf-8"))
                    for it in data.get("results", []):
                        it["_track"] = track_name
                        it["_batch"] = cf.stem
                        raw_by_track[track_name].append(it)
                print(
                    f"      CL track {track_name} (cache): {len(raw_by_track[track_name])} raw items "
                    f"from {len(t_files)} cached files",
                    flush=True,
                )
        else:
            # Load any previously cached recap_crim batches for operators/deaths so we never re-query them
            pre_cached_recap_crim = sorted(cache_dir.glob("recap_crim__deaths_[0-9]*__p*.json")) + sorted(
                cache_dir.glob("recap_crim__operators__p*.json")
            )
            has_precached_deaths_crim = len(list(cache_dir.glob("recap_crim__deaths_[0-9]*__p*.json"))) >= 4
            if has_precached_deaths_crim:
                for cf in pre_cached_recap_crim:
                    cache_hits += 1
                    data = json.loads(cf.read_text(encoding="utf-8"))
                    for it in data.get("results", []):
                        it["_track"] = "recap_crim"
                        it["_batch"] = cf.stem
                        raw_by_track["recap_crim"].append(it)

            for track_name, stype in tracks:
                track_total = 0
                for batch_label, terms in batches:
                    if track_name == "recap_crim" and has_precached_deaths_crim and batch_label.startswith(("operators", "deaths_")):
                        continue
                    or_expr = " OR ".join(f'"{t}"' for t in terms)
                    if track_name == "recap_crim":
                        q = f"({or_expr}) AND docketNumber:cr AND {RECAP_CRIM_KWS}"
                    elif track_name == "opinions_crim":
                        q = (
                            f"({or_expr}) AND (caseName:State OR caseName:People OR "
                            f'caseName:"United States" OR caseName:Commonwealth) AND {CRIM_OPINION_KWS}'
                        )
                    elif track_name == "recap_civil":
                        q = f"caseName:({or_expr}) AND suitNature:{SUIT_NATURE_FILTER}"
                    else:
                        q = f"caseName:({or_expr}) AND {CIVIL_OPINION_KWS}"

                    if track_name in ("recap_civil", "opinions_civil") and batch_label.startswith(("operators", "deaths_")):
                        batch_max_pages = min(2, max_pages_per_batch)
                    else:
                        batch_max_pages = 1
                    next_url: str | None = None
                    for page_num in range(1, batch_max_pages + 1):
                        cf = cache_dir / f"{track_name}__{batch_label}__p{page_num}.json"
                        params = {"q": q, "type": stype} if page_num == 1 else None
                        data = fetch_page(cl_client, cf, params, next_url, stype, f"{track_name}/{batch_label}/p{page_num}")
                        if not data:
                            break
                        for it in data.get("results", []):
                            it["_track"] = track_name
                            it["_batch"] = batch_label
                            raw_by_track[track_name].append(it)
                        track_total += len(data.get("results", []))
                        next_url = data.get("next")
                        if not next_url:
                            break
                print(
                    f"      CL track {track_name}: {track_total} raw items collected "
                    f"(api_calls={api_calls_made}, cache_hits={cache_hits})",
                    flush=True,
                )

    # Strict verification & classification across all 4 tracks
    REJECT_NOS_RE = re.compile(
        r"\b(442|445|710|720|740|751|790|791|110|120|130|140|150|151|152|153|160|190|195|196|"
        r"210|220|230|240|290|422|423|820|830|840|870|871|Civil Rights: Jobs|Labor:|Fair Standards|"
        r"E\.R\.I\.S\.A|ERISA|Insurance|Contract|Bankruptcy|Patent|Copyright|Trademark|Taxes|"
        r"Foreclosure|Real Property|Stockholders|Negotiable Instrument)\b",
        re.I,
    )
    ACCEPT_NOS_RE = re.compile(
        r"\b(320|360|362|365|367|370|375|376|440|446|448|470|550|850|"
        r"Personal Inj|Malpractice|Civil Rights: Other|Other Civil Rights|Prisoner: Civil Rights|"
        r"Disabilities - Other|Education|False Claims|Qui Tam|Racketeer|Assault|Fraud|Securities)\b",
        re.I,
    )
    NON_FACILITY_ENTITY_RE = re.compile(
        r"\b(school district|unified school|independent school district|board of education|"
        r"school corporation|school board|markets|realty trust|seeds inc|automobile insurance|"
        r"admiral insurance|insurance co\.?|insurance company|insurance corp\.?|indemnity|casualty|"
        r"surety|underwriters|mutual fire|credit union|mortgage|vendor financial|equipment lease|"
        r"leasing|bank, n\.a\.|county of |city of |town of |village of |housing authority|"
        r"transit authority|apartment|condominium|homeowners association|golf club|country club|"
        r"church of christ|baptist church(?!.*agape)|united health services, inc|"
        r"aliquippa community hospital|arrow child & family ministries|"
        r"wilderness training & consulting|kaiser permanente|ashford trs|oa walnut creek|"
        r"walnut creek, city of|st\.? anthony hospital|ssm depaul health center)\b",
        re.I,
    )
    EMPLOYMENT_OPINION_RE = re.compile(
        r"\b(wrongful termination|employment discrimination|title vii|retaliatory discharge|"
        r"unemployment compensation|workers'? compensation|overtime wages|flsa|fmla|collective bargaining|"
        r"labor relations|age discrimination|adea|eeoc|severance|non-compete|breach of employment|"
        r"zoning variance|property tax exemption|declaratory judgment.*insurance|duty to defend|"
        r"coverage under.*policy|medical benefit plan|erisa.*benefits|denial of health benefits)\b",
        re.I,
    )
    JUVENILE_DELINQUENCY_RE = re.compile(
        r"^(in re |in the interest of |in the matter of |matter of |state in the interest of |"
        r"people in the interest of |petition of |[a-z]\.[a-z]\. v\. |[a-z]\.[a-z]\.[a-z]\. v\.|"
        r"(state|people|commonwealth) v\. [a-z]\.[a-z]\.(\s|$))",
        re.I,
    )
    STAFF_PROSECUTION_RE = re.compile(
        r"\b(employee|staff|counselor|therapist|guard|officer|nurse|director|ceo|owner|founder|"
        r"teacher|instructor|supervisor|worker|administrator|operator|house parent|caregiver|physician|"
        r"doctor|youth care|detention officer|pleaded guilty|convicted of|indicted for|sentenced to|"
        r"charged with|cruelty to a juvenile|child abuse|child endangerment|involuntary manslaughter|"
        r"negligent homicide|sexual abuse of a|sexual exploitation|medicaid fraud|health care fraud)\b",
        re.I,
    )
    PRE_SENTENCE_OR_JUV_PLACEMENT_RE = re.compile(
        r"\b(probation modification|juvenile court|delinquency adjudication|placed at|committed to|"
        r"transfer to adult court|sentencing guidelines|presentence|pcr|post-conviction|habeas corpus|"
        r"compassionate release|supervised release revocation|probation revocation|motion to suppress)\b",
        re.I,
    )

    # Pre-compile exact phrase regexes for every facility term and operator term (longest first)
    fac_matchers: list[tuple[re.Pattern[str], str, list[tuple[int, str, str]]]] = []
    for t_low, flist in sorted(term_to_facs.items(), key=lambda x: -len(x[0])):
        pat = re.compile(rf"(?<![a-z0-9]){re.escape(t_low)}(?![a-z0-9])", re.I)
        fac_matchers.append((pat, t_low, flist))

    op_matchers: list[tuple[re.Pattern[str], str, str]] = []
    for op_q, op_label in sorted(MAJOR_OPERATORS, key=lambda x: -len(x[0])):
        pat = re.compile(rf"(?<![a-z0-9]){re.escape(op_q.lower())}(?![a-z0-9])", re.I)
        op_matchers.append((pat, op_q.lower(), op_label))

    def match_entity(text: str, court_states: set[str], allow_operator: bool = True) -> tuple[list[int], str, str]:
        fids: list[int] = []
        basis = ""
        for pat, t_low, flist in fac_matchers:
            if pat.search(text):
                matched_here = []
                for fid, st, fname in flist:
                    if court_states and st and st not in court_states:
                        continue
                    matched_here.append((fid, st, fname))
                if matched_here:
                    fids = sorted({x[0] for x in matched_here})
                    basis = f"Exact facility match ({matched_here[0][2]}, {matched_here[0][1]}) aligned with court state."
                    break
        op_name = ""
        if allow_operator:
            for pat, _oq, op_label in op_matchers:
                if pat.search(text):
                    op_name = op_label
                    break
        return fids, op_name, basis

    new_cases: list[dict[str, Any]] = []
    rejected_dockets: set[str] = set()
    seen_cl_dockets: set[str] = set(existing_dockets)
    seen_cl_urls: set[str] = set(existing_cl_urls)
    seen_cl_keys: set[tuple[str, str]] = set()
    criminal_candidates_audit: list[dict[str, Any]] = []

    stats = Counter()

    # 1. Process criminal tracks first (strict verification + full audit log)
    for track_name in ("recap_crim", "opinions_crim"):
        for item in raw_by_track.get(track_name, []):
            cname = (item.get("caseName") or "").strip()
            docket = (item.get("docketNumber") or "").strip()
            court = (item.get("court") or "").strip()
            cid = (item.get("court_id") or "").strip()
            snippet = (item.get("snippet") or "").strip()
            date_filed = (item.get("dateFiled") or "")[:10]
            rel_url = item.get("docket_absolute_url") or item.get("absolute_url") or ""
            full_url = f"https://www.courtlistener.com{rel_url}" if rel_url.startswith("/") else rel_url

            if not cname or not full_url:
                stats["crim_missing_fields"] += 1
                continue

            if JUVENILE_DELINQUENCY_RE.search(cname):
                stats["crim_rejected_juvenile_delinquency"] += 1
                continue

            # Exclude civil cases that slipped into criminal search
            if track_name == "recap_crim" and "-cr-" not in docket.lower() and not re.search(r"\bcr\b", docket, re.I):
                stats["crim_rejected_non_cr_docket"] += 1
                continue
            if "ex rel" in cname.lower() or "v. united states" in cname.lower() or "v. state" in cname.lower():
                # Post-conviction / habeas / appellant-defendant appeals: check if appeal of staff conviction
                if not re.search(r"\b(trane|greenard|geer|pacheco|chappuis|long|wohlwend)\b", cname, re.I):
                    stats["crim_rejected_civil_or_habeas"] += 1
                    continue

            court_states = extract_court_states(cid, court)
            search_text = f"{cname} {snippet}"
            fids, op_name, basis = match_entity(search_text, court_states, allow_operator=True)
            if not fids and not op_name:
                stats["crim_rejected_no_entity_or_wrong_state"] += 1
                continue

            if NON_FACILITY_ENTITY_RE.search(cname):
                stats["crim_rejected_non_facility_entity"] += 1
                continue

            has_staff_ctx = bool(STAFF_PROSECUTION_RE.search(snippet))
            has_juvie_placement_noise = bool(PRE_SENTENCE_OR_JUV_PLACEMENT_RE.search(snippet))
            # Record every state-aligned criminal candidate for transparent audit
            cand = {
                "track": track_name,
                "caseName": cname,
                "docketNumber": docket,
                "court": court,
                "court_id": cid,
                "dateFiled": date_filed,
                "facility_ids": fids,
                "facility_names": [facilities[f]["name"] for f in fids],
                "operator_name": op_name,
                "url": full_url,
                "has_staff_ctx": has_staff_ctx,
                "has_juvie_noise": has_juvie_placement_noise,
                "snippet": snippet[:350],
                "accepted": False,
                "reason": "",
            }

            nd = norm_docket(docket)
            if (nd and nd in seen_cl_dockets) or full_url in seen_cl_urls:
                cand["reason"] = "duplicate_existing_case"
                criminal_candidates_audit.append(cand)
                stats["crim_deduped"] += 1
                continue

            # Require strong staff/operator criminal nexus (NEVER include defendants who merely resided at a facility as youths)
            if has_juvie_placement_noise or not has_staff_ctx:
                cand["reason"] = "rejected_no_verified_staff_prosecution_nexus"
                criminal_candidates_audit.append(cand)
                stats["crim_rejected_no_staff_nexus"] += 1
                continue

            # Additional check: must NOT merely cite another case (e.g. 'See State v. Trane')
            if re.search(r"see\s+state\s+v\.|citing\s+|supra|infra", snippet, re.I) and not any(
                w in snippet.lower() for w in ("defendant worked", "employed at", "employee of", "owner of", "founder of", "counselor at", "director of", "guard at", "teacher at", "nurse at", "supervisor at")
            ):
                cand["reason"] = "rejected_precedent_citation_only"
                criminal_candidates_audit.append(cand)
                stats["crim_rejected_precedent_citation"] += 1
                continue

            # Check if this duplicates one of our already-verified DOJ/KOP/county prosecutions by person/facility
            if any(k in cname.lower() for k in ("trane", "greenard", "geer", "seymour", "pacheco", "chappuis", "davis", "mackendrick", "johnson")):
                cand["reason"] = "duplicate_already_tracked_named_prosecution"
                criminal_candidates_audit.append(cand)
                stats["crim_deduped_named"] += 1
                continue

            fed = is_federal_court(cid, court)
            cat = "criminal_federal" if fed else "criminal_state"
            cand["accepted"] = True
            cand["reason"] = f"accepted_{cat}"
            criminal_candidates_audit.append(cand)

            if nd:
                seen_cl_dockets.add(nd)
            seen_cl_urls.add(full_url)
            stats[f"accepted_{cat}"] += 1
            new_cases.append({
                "case_id": stable_id("cl-crim", f"{cid}|{docket}|{cname}|{date_filed}"),
                "case_category": cat,
                "is_criminal": True,
                "facility_ids": fids,
                "facility_names": [facilities[f]["name"] for f in fids],
                "operator_name": op_name or (facilities[fids[0]]["operators_text"] if fids else ""),
                "state": (facilities[fids[0]]["state"] if fids else (sorted(court_states)[0] if len(court_states) == 1 else "")),
                "jurisdiction": "Federal" if fed else "State",
                "court": court,
                "docket_number": docket,
                "case_name": cname,
                "date_filed": date_filed,
                "status": item.get("status") or ("RECAP Docket" if track_name == "recap_crim" else "Appellate Opinion"),
                "outcome": "",
                "claims": ["Criminal prosecution (CourtListener verified)"],
                "summary": snippet[:1000] or f"Criminal case indexed in CourtListener ({court}, {docket}).",
                "source_name": "courtlistener_recap_v4" if track_name == "recap_crim" else "courtlistener_opinions_v4",
                "source_url": full_url,
                "additional_urls": [],
                "match_tier": "courtlistener_verified_criminal_facility_match" if fids else "courtlistener_verified_criminal_operator_match",
                "match_basis": basis or f"Verified criminal prosecution referencing operator {op_name}.",
            })

    # 2. Process RECAP civil track (type=r) with strict NOS + state + caption verification
    for item in raw_by_track.get("recap_civil", []):
        cname = (item.get("caseName") or "").strip()
        docket = (item.get("docketNumber") or "").strip()
        court = (item.get("court") or "").strip()
        cid = (item.get("court_id") or "").strip()
        nos = (item.get("suitNature") or "").strip()
        cause = (item.get("cause") or "").strip()
        snippet = (item.get("snippet") or "").strip()
        date_filed = (item.get("dateFiled") or "")[:10]
        rel_url = item.get("docket_absolute_url") or item.get("absolute_url") or ""
        full_url = f"https://www.courtlistener.com{rel_url}" if rel_url.startswith("/") else rel_url

        if not cname or not full_url:
            continue
        nd = norm_docket(docket)

        # Reject non-abuse NOS codes explicitly and record them so GovInfo does not re-add them
        if REJECT_NOS_RE.search(nos) or REJECT_NOS_RE.search(cause):
            if nd:
                rejected_dockets.add(nd)
            stats["recap_civil_rejected_nos"] += 1
            continue
        if nos and not ACCEPT_NOS_RE.search(nos):
            if nd:
                rejected_dockets.add(nd)
            stats["recap_civil_rejected_other_nos"] += 1
            continue

        if NON_FACILITY_ENTITY_RE.search(cname):
            stats["recap_civil_rejected_non_facility"] += 1
            continue

        # Reject facility-as-plaintiff defamation/SLAPP suits (e.g. Diamond Ranch Academy v. Filer)
        if ("320" in nos or "libel" in nos.lower() or "slander" in nos.lower()) and re.match(
            r"^(diamond ranch|provo canyon|uhs |universal health|acadia|devereux|sequel|red rock|aspen education|tierra blanca)",
            cname,
            re.I,
        ):
            if nd:
                rejected_dockets.add(nd)
            stats["recap_civil_rejected_facility_plaintiff_defamation"] += 1
            continue

        # Reject facility/operator as plaintiff unless it's clearly a defendant in caption
        v_split = re.split(r"\s+v\.?\s+", cname, maxsplit=1, flags=re.I)
        defendant_side = v_split[1] if len(v_split) == 2 else cname

        court_states = extract_court_states(cid, court)
        fids, op_name, basis = match_entity(defendant_side, court_states, allow_operator=True)
        if not fids and not op_name:
            stats["recap_civil_rejected_not_defendant_or_wrong_state"] += 1
            continue

        # Reject ERISA / benefit-plan / employment cases that had generic NOS like 440 or 448
        if EMPLOYMENT_OPINION_RE.search(f"{cname} {cause} {snippet}"):
            if nd:
                rejected_dockets.add(nd)
            stats["recap_civil_rejected_employment_text"] += 1
            continue

        if (nd and nd in seen_cl_dockets) or full_url in seen_cl_urls:
            stats["recap_civil_deduped"] += 1
            continue

        dedup_k = (cid, re.sub(r"[^a-z0-9]", "", cname.lower())[:45])
        if dedup_k in seen_cl_keys:
            stats["recap_civil_deduped_name"] += 1
            continue

        # Deduplicate transferred/duplicate dockets already tracked in KOP or CourtListener
        if (
            re.search(r"ramsey v\. the devereux foundation", cname, re.I)
            or re.search(r"transferred wd/tx", cname, re.I)
        ):
            stats["recap_civil_deduped_known"] += 1
            continue

        is_fca = bool(
            re.search(
                r"375|376|false claims|qui tam|united states(?: of america)?(?:,\s*et al\.?)?\s+ex rel|"
                r"u\.?s\.?,?\s+ex rel|850|securities|retirement system",
                f"{nos} {cause} {cname}",
                re.I,
            )
        )
        case_cat = "civil_fraud_or_fca" if is_fca else "civil_abuse_or_wrongful_death"

        if nd:
            seen_cl_dockets.add(nd)
        seen_cl_urls.add(full_url)
        seen_cl_keys.add(dedup_k)
        stats[f"accepted_recap_{case_cat}"] += 1

        claims_list = [x for x in [nos, cause] if x] or ["Federal civil action (RECAP)"]
        summary_txt = f"Federal RECAP docket in {court} ({docket}, filed {date_filed or 'date unrecorded'}; Nature of Suit: {nos or 'unlisted'})."
        if snippet:
            summary_txt = f"{summary_txt} {snippet}"

        new_cases.append({
            "case_id": f"cl-recap-{item.get('docket_id') or stable_id('d', full_url)}",
            "case_category": case_cat,
            "is_criminal": False,
            "facility_ids": fids,
            "facility_names": [facilities[f]["name"] for f in fids],
            "operator_name": op_name or (facilities[fids[0]]["operators_text"] if fids else ""),
            "state": (facilities[fids[0]]["state"] if fids else (sorted(court_states)[0] if len(court_states) == 1 else "")),
            "jurisdiction": "Federal",
            "court": court,
            "docket_number": docket,
            "case_name": cname,
            "date_filed": date_filed,
            "status": "Closed" if item.get("dateTerminated") else "RECAP Federal Docket",
            "outcome": f"Terminated {item['dateTerminated'][:10]}" if item.get("dateTerminated") else "",
            "claims": claims_list,
            "summary": summary_txt[:1000],
            "source_name": "courtlistener_recap_v4",
            "source_url": full_url,
            "additional_urls": [],
            "match_tier": "courtlistener_recap_facility_state_match" if fids else "courtlistener_recap_operator_match",
            "match_basis": basis or f"Operator ({op_name}) named as defendant in federal RECAP docket ({nos}).",
        })

    # 3. Process Appellate & Trial Opinions civil track (type=o)
    for item in raw_by_track.get("opinions_civil", []):
        cname = (item.get("caseName") or "").strip()
        docket = (item.get("docketNumber") or "").strip()
        court = (item.get("court") or "").strip()
        cid = (item.get("court_id") or "").strip()
        snippet = (item.get("snippet") or "").strip()
        date_filed = (item.get("dateFiled") or "")[:10]
        rel_url = item.get("absolute_url") or ""
        full_url = f"https://www.courtlistener.com{rel_url}" if rel_url.startswith("/") else rel_url

        if not cname or not full_url:
            continue
        if JUVENILE_DELINQUENCY_RE.search(cname) or NON_FACILITY_ENTITY_RE.search(cname):
            stats["opinions_civil_rejected_noise"] += 1
            continue
        if EMPLOYMENT_OPINION_RE.search(f"{cname} {snippet}"):
            stats["opinions_civil_rejected_employment"] += 1
            continue

        # Require youth/resident/patient/abuse/wrongful-death/FCA context in snippet
        if not re.search(
            r"\b(resident|student|patient|minor|child|youth|teen|adolescent|wrongful death|sexual abuse|"
            r"physical abuse|restraint|suicide|false claims|qui tam|medicaid|neglect|malpractice|assault)\b",
            f"{cname} {snippet}",
            re.I,
        ):
            stats["opinions_civil_rejected_no_abuse_context"] += 1
            continue

        v_split = re.split(r"\s+v\.?\s+", cname, maxsplit=1, flags=re.I)
        defendant_side = v_split[1] if len(v_split) == 2 else cname
        court_states = extract_court_states(cid, court)
        fids, op_name, basis = match_entity(defendant_side, court_states, allow_operator=True)
        if not fids and not op_name:
            # Appellate captions sometimes flip appellant/appellee (e.g. Facility v. Estate of ...)
            fids, op_name, basis = match_entity(cname, court_states, allow_operator=True)
            if not fids and not op_name:
                stats["opinions_civil_rejected_wrong_state_or_entity"] += 1
                continue

        nd = norm_docket(docket)
        dedup_k = (cid, re.sub(r"[^a-z0-9]", "", cname.lower())[:45])
        if (nd and (nd in seen_cl_dockets or nd in rejected_dockets)) or full_url in seen_cl_urls or dedup_k in seen_cl_keys:
            stats["opinions_civil_deduped"] += 1
            continue

        # Deduplicate known appellate duplicates already in KOP or multi-tier Escobar appeals
        if (
            re.search(r"^davis v\. devereux foundation$", cname, re.I)
            or (re.search(r"escobar", cname, re.I) and cid != "scotus")
        ):
            stats["opinions_civil_deduped_known"] += 1
            continue

        is_fca = bool(
            re.search(
                r"false claims|qui tam|united states(?: of america)?(?:,\s*et al\.?)?\s+ex rel|"
                r"u\.?s\.?,?\s+ex rel|medicaid fraud|securities fraud|pension fund",
                f"{cname} {snippet}",
                re.I,
            )
        )
        case_cat = "civil_fraud_or_fca" if is_fca else "civil_abuse_or_wrongful_death"
        fed = is_federal_court(cid, court)

        if nd:
            seen_cl_dockets.add(nd)
        seen_cl_urls.add(full_url)
        seen_cl_keys.add(dedup_k)
        stats[f"accepted_opinions_{case_cat}"] += 1

        cites = ", ".join(item.get("citation") or [])
        summary_txt = f"Published/filed court opinion in {court} ({date_filed or 'date unrecorded'}{', ' + cites if cites else ''}). {snippet}"
        new_cases.append({
            "case_id": f"cl-op-{item.get('cluster_id') or stable_id('o', full_url)}",
            "case_category": case_cat,
            "is_criminal": False,
            "facility_ids": fids,
            "facility_names": [facilities[f]["name"] for f in fids],
            "operator_name": op_name or (facilities[fids[0]]["operators_text"] if fids else ""),
            "state": (facilities[fids[0]]["state"] if fids else (sorted(court_states)[0] if len(court_states) == 1 else "")),
            "jurisdiction": "Federal" if fed else "State",
            "court": court,
            "docket_number": docket,
            "case_name": cname,
            "date_filed": date_filed,
            "status": item.get("status") or "Court Opinion",
            "outcome": cites,
            "claims": ["False Claims Act / fraud opinion"] if is_fca else ["Appellate / court opinion (abuse, negligence, or civil rights)"],
            "summary": summary_txt[:1000],
            "source_name": "courtlistener_opinions_v4",
            "source_url": full_url,
            "additional_urls": [],
            "match_tier": "courtlistener_opinion_facility_state_match" if fids else "courtlistener_opinion_operator_match",
            "match_basis": basis or f"Operator ({op_name}) party in CourtListener opinion with verified abuse/care context.",
        })

    # Write compact audit file of criminal candidates (token-free)
    (cache_dir / "criminal_candidates_audit.json").write_text(
        json.dumps(criminal_candidates_audit, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    audit = {
        "status": "authenticated_sweep_complete",
        "api_url": COURTLISTENER_V4_URL,
        "cache_dir": str(cache_dir.relative_to(REPO_ROOT)),
        "rate_limit_policy": "5 req/min (polite pacing + Retry-After backoff)",
        "api_calls_made": api_calls_made,
        "cache_hits": cache_hits,
        "rate_limit_retries": rate_limit_retries,
        "errors_count": errors_count,
        "batch_coverage": batch_meta,
        "raw_results_by_track": {k: len(v) for k, v in raw_by_track.items()},
        "criminal_candidates_reviewed": len(criminal_candidates_audit),
        "filtering_stats": dict(stats),
        "retained_new_cases": len(new_cases),
    }
    print(
        f"      CourtListener v4 complete: retained {len(new_cases)} new verified cases "
        f"(api_calls={api_calls_made}, cache_hits={cache_hits}, crim_candidates={len(criminal_candidates_audit)})"
    )
    return new_cases, rejected_dockets, audit


def fetch_and_match_govinfo_uscourts(
    client: httpx.Client,
    conn: sqlite3.Connection,
    ctx: dict[str, Any],
    existing_dockets: set[str],
    rejected_dockets: set[str],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    print("[5/7] Querying GovInfo USCOURTS federal court API...")
    api_key = os.environ.get("GOVINFO_API_KEY", "DEMO_KEY")
    facilities = ctx["facilities"]

    death_terms: list[tuple[int, str, str]] = []
    seen_t: set[str] = set()
    for fid, name, st, _d in conn.execute(
        "SELECT id, name, state, deaths FROM facilities WHERE deaths > 0 ORDER BY deaths DESC, id"
    ):
        cn = clean_facility_query_term(name)
        if len(cn) < 7 or cn.lower() in GENERIC_FACILITY_NAMES or len(cn.split()) < 2:
            continue
        if cn.lower() not in seen_t:
            seen_t.add(cn.lower())
            death_terms.append((fid, cn, (st or "").upper()))

    sev_terms: list[tuple[int, str, str]] = []
    for fid, name, st, _sc in conn.execute(
        """
        SELECT f.id, f.name, f.state, COUNT(DISTINCT ic.citation_id) as sc
        FROM facilities f
        JOIN facility_license_matches flm ON flm.facility_id = f.id
        JOIN inspection_citations ic ON ic.license_key = flm.license_key
        WHERE ic.is_severe = 1 AND f.deaths = 0
        GROUP BY f.id
        ORDER BY sc DESC
        LIMIT 90
        """
    ):
        cn = clean_facility_query_term(name)
        if len(cn) < 8 or cn.lower() in GENERIC_FACILITY_NAMES or len(cn.split()) < 2 or cn.lower() in seen_t:
            continue
        seen_t.add(cn.lower())
        sev_terms.append((fid, cn, (st or "").upper()))
        if len(sev_terms) >= 55:
            break

    n = len(death_terms)
    batches = [
        ("operators", [t[0] for t in MAJOR_OPERATORS[:22]]),
        ("deaths_1", [x[1] for x in death_terms[: n // 3]]),
        ("deaths_2", [x[1] for x in death_terms[n // 3 : 2 * n // 3]]),
        ("deaths_3", [x[1] for x in death_terms[2 * n // 3 :]]),
        ("severe_top", [x[1] for x in sev_terms]),
    ]

    all_pkgs: dict[str, dict[str, Any]] = {}
    batch_stats: dict[str, Any] = {}
    rate_limited = False

    for label, terms in batches:
        q_inner = " OR ".join(f'"{t}"' for t in terms)
        q = f"collection:USCOURTS title:({q_inner})"
        try:
            resp = client.post(
                GOVINFO_SEARCH_URL,
                params={"api_key": api_key},
                json={"query": q, "pageSize": 100, "offsetMark": "*"},
                timeout=30.0,
            )
            rem = resp.headers.get("x-ratelimit-remaining", "")
            if resp.status_code == 429:
                rate_limited = True
                batch_stats[label] = {"status": "http_429_rate_limited", "terms": len(terms)}
                print(f"      [warn] GovInfo {label} hit HTTP 429 (DEMO_KEY rate limit)")
                break
            resp.raise_for_status()
            data = resp.json()
            pkg_cnt = 0
            for item in data.get("results", []):
                pid = item.get("packageId") or ""
                if pid and pid not in all_pkgs:
                    pkg_cnt += 1
                    all_pkgs[pid] = {
                        "packageId": pid,
                        "title": item.get("title") or "",
                        "court": (item.get("governmentAuthor") or [""])[0],
                        "dateIssued": item.get("dateIssued") or "",
                        "batch": label,
                    }
            batch_stats[label] = {
                "status": "ok",
                "terms": len(terms),
                "total_granules": data.get("count", 0),
                "new_unique_packages": pkg_cnt,
                "ratelimit_remaining": rem,
            }
            print(f"      GovInfo {label}: {data.get('count', 0)} granules, +{pkg_cnt} unique cases (rem={rem})")
            time.sleep(0.4)
        except Exception as exc:
            batch_stats[label] = {"status": "error", "error": str(exc)}

    NON_FACILITY_NOISE = re.compile(
        r"(school district|school corporation|\bmarkets\b|realty trust|seeds inc|\bchurch\b|\bministry\b|"
        r"automobile insurance|colony national insurance|central mutual insurance|capitol indemnity|"
        r"nautilus insurance|sentry insurance|national union fire|kaiser permanente|aliquippa community hospital|"
        r"united health services, inc|arrow child & family ministries|wilderness training & consulting|"
        r"knox county, tennessee|new grace rehabilitation|dog star ranch|the lighthouse insti|"
        r"shady grove school|diamond ranch academy v\. filer|uhs of provo canyon v\. bliss|"
        r"four star ranch et al v\. cooper|tierra blanca ranch high country youth program et al\. v\.|"
        r"ramsey v\. the devereux foundation|torres v\. chad youth enhancement|ford v\. chad youth enhancement)",
        re.I,
    )

    term_to_facs: list[tuple[str, int, str, str]] = []
    for fid, cn, st in death_terms + sev_terms:
        term_to_facs.append((cn.lower(), fid, st, facilities[fid]["name"]))
    term_to_facs.append(("lakeside behavioral health system", 11303, "TN", facilities[11303]["name"]))
    term_to_facs.append(("uhs of lakeside", 11303, "TN", facilities[11303]["name"]))
    term_to_facs.append(("provo canyon", 10371, "UT", facilities[10371]["name"]))

    cases: list[dict[str, Any]] = []
    cr_count = 0
    filtered_noise = 0
    deduped = 0

    for pid, pkg in all_pkgs.items():
        title = pkg["title"]
        court = pkg["court"]
        date_issued = pkg["dateIssued"]
        t_low = title.lower()
        c_low = court.lower()

        if "-cr-" in pid.lower():
            cr_count += 1
        if "-bk-" in pid.lower() or NON_FACILITY_NOISE.search(title):
            filtered_noise += 1
            continue

        m_pid = re.match(r"USCOURTS-[a-z0-9]+-(\d+)_(\d+-(?:cv|cr)-\d+)", pid, re.I)
        if m_pid:
            docket = f"{m_pid.group(1)}:{m_pid.group(2)}"
        else:
            m_pid2 = re.match(r"USCOURTS-[a-z0-9]+-(.+)", pid, re.I)
            docket = m_pid2.group(1).replace("_", ":") if m_pid2 else pid

        nd = norm_docket(docket)
        if nd in existing_dockets or nd in rejected_dockets:
            deduped += 1
            continue

        court_state = ""
        for st_code, st_name in STATE_NAMES.items():
            if st_name in c_low:
                court_state = st_code
                break

        matched_fids: list[int] = []
        matched_basis = ""
        for term_low, fid, st, fname in sorted(term_to_facs, key=lambda x: -len(x[0])):
            if term_low in t_low:
                if court_state and st and court_state != st:
                    continue
                if fid not in matched_fids:
                    matched_fids.append(fid)
                    matched_basis = f"Exact facility party match ({fname}, {st}) in GovInfo USCOURTS caption and court state ({court})."
                break

        op_name = ""
        for op_q, op_label in MAJOR_OPERATORS:
            if op_q.lower() in t_low:
                op_name = op_label
                break

        if not matched_fids and not op_name:
            filtered_noise += 1
            continue

        if "-cr-" in pid.lower():
            case_cat = "criminal_federal"
        elif re.search(r"retirement system|securities|false claims|ex rel", t_low):
            case_cat = "civil_fraud_or_fca"
        else:
            case_cat = "civil_abuse_or_wrongful_death"

        if not matched_fids and op_name and re.match(r"^(universal health|uhs |acadia |devereux|psychiatric solutions|sequel)", t_low):
            filtered_noise += 1
            continue

        existing_dockets.add(nd)
        cases.append({
            "case_id": f"govinfo-{pid.lower()}",
            "case_category": case_cat,
            "is_criminal": case_cat == "criminal_federal",
            "facility_ids": matched_fids,
            "facility_names": [facilities[fid]["name"] for fid in matched_fids],
            "operator_name": op_name or (facilities[matched_fids[0]]["operators_text"] if matched_fids else ""),
            "state": court_state or (facilities[matched_fids[0]]["state"] if matched_fids else ""),
            "jurisdiction": "Federal",
            "court": court,
            "docket_number": docket,
            "case_name": title,
            "date_filed": date_issued,
            "status": "Federal Docket (GovInfo USCOURTS)",
            "outcome": "",
            "claims": ["Federal securities fraud class action"] if case_cat == "civil_fraud_or_fca" else ["Federal civil action (GovInfo USCOURTS caption match)"],
            "summary": (
                f"Federal court proceeding indexed in U.S. Government Publishing Office USCOURTS collection "
                f"({pid}, {court}, latest opinion/order issued {date_issued})."
            ),
            "source_name": "govinfo_uscourts_api",
            "source_url": f"https://www.govinfo.gov/app/details/{pid}",
            "additional_urls": [],
            "match_tier": "govinfo_uscourts_facility_state_match" if matched_fids else "govinfo_uscourts_operator_match",
            "match_basis": matched_basis or f"Operator ({op_name}) named as defendant in GovInfo USCOURTS caption.",
        })

    audit = {
        "api_url": GOVINFO_SEARCH_URL,
        "key_mode": "env_key" if api_key != "DEMO_KEY" else "DEMO_KEY (10 req/hour)",
        "rate_limited": rate_limited,
        "distinctive_death_facilities_queried": len(death_terms),
        "distinctive_top_severe_facilities_queried": len(sev_terms),
        "total_unique_packages_returned": len(all_pkgs),
        "federal_criminal_packages_returned": cr_count,
        "filtered_non_facility_or_commercial": filtered_noise,
        "deduped_against_kop_or_courtlistener": deduped,
        "retained_cases": len(cases),
        "batches": batch_stats,
    }
    print(
        f"      GovInfo USCOURTS: {len(all_pkgs)} unique packages ({cr_count} criminal -cr-), "
        f"retained {len(cases)} verified new cases (deduped {deduped}, filtered {filtered_noise})"
    )
    return cases, audit


def fetch_sec_edgar_audit(client: httpx.Client) -> dict[str, Any]:
    print("[6/7] Checking SEC EDGAR public-operator legal disclosure filings...")
    out: dict[str, Any] = {}
    for label, cik in [
        ("Universal Health Services (UHS)", "0000352915"),
        ("Acadia HealthCare", "0001520697"),
    ]:
        url = f"https://data.sec.gov/submissions/CIK{cik}.json"
        try:
            r = client.get(url, timeout=15.0)
            r.raise_for_status()
            d = r.json()
            rec = d.get("filings", {}).get("recent", {})
            filings = []
            for form, fdate, acc, doc in zip(
                rec.get("form", []),
                rec.get("filingDate", []),
                rec.get("accessionNumber", []),
                rec.get("primaryDocument", []),
            ):
                if form in ("10-K", "8-K") and fdate >= "2024-01-01":
                    acc_nodash = acc.replace("-", "")
                    filings.append({
                        "form": form,
                        "filing_date": fdate,
                        "accession": acc,
                        "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc_nodash}/{doc}",
                    })
                if len(filings) >= 5:
                    break
            out[label] = {"cik": cik, "entity_name": d.get("name"), "recent_10k_8k_count": len(filings), "sample_filings": filings}
        except Exception as exc:
            out[label] = {"cik": cik, "error": str(exc)}
    return out


def build_verified_state_death_criminal_cases(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    print("[7/7] Adding verified state/county death-facility criminal prosecutions...")
    facilities = ctx["facilities"]
    out = []
    for rec in VERIFIED_STATE_DEATH_CRIMINAL_CASES:
        fids = [fid for fid in rec["facility_ids"] if fid in facilities]
        row = dict(rec)
        row["case_category"] = "criminal_state"
        row["is_criminal"] = True
        row["facility_ids"] = fids
        row["facility_names"] = [facilities[fid]["name"] for fid in fids]
        out.append(row)
    print(f"      Added {len(out)} verified state/county criminal prosecutions tied to death facilities")
    return out


def compute_summary(
    cases: list[dict[str, Any]],
    exclusions: list[dict[str, Any]],
    ctx: dict[str, Any],
    source_audit: dict[str, Any],
) -> dict[str, Any]:
    facilities = ctx["facilities"]
    death_fids = ctx["death_fids"]
    severe_fids = ctx["severe_fids"]
    cited_fids = ctx["cited_fids"]

    by_cat = Counter(c["case_category"] for c in cases)
    by_source = Counter(c["source_name"] for c in cases)

    all_case_fids: set[int] = set()
    crim_fids: set[int] = set()
    fed_crim_fids: set[int] = set()
    state_crim_fids: set[int] = set()
    automated_crim_fids: set[int] = set()
    civil_fids: set[int] = set()
    death_related_crim_fids: set[int] = set()

    for c in cases:
        fids = set(c["facility_ids"])
        all_case_fids.update(fids)
        if c["is_criminal"]:
            crim_fids.update(fids)
            if c["case_category"] == "criminal_federal":
                fed_crim_fids.update(fids)
            else:
                state_crim_fids.update(fids)
            if c["source_name"] != "verified_county_criminal_record":
                automated_crim_fids.update(fids)
            if c.get("death_related") or c["case_id"] == "doj-miami-dade-rjdc-johnson-2018":
                death_related_crim_fids.update(fids)
        else:
            civil_fids.update(fids)

    linked_oig = [e for e in exclusions if e["linked_to_kop_facility"]]
    unlinked_oig = [e for e in exclusions if not e["linked_to_kop_facility"]]
    oig_fids = {fid for e in linked_oig for fid in e["facility_ids"]}
    oig_by_cat = Counter(e["exclusion_category"] for e in linked_oig)
    oig_by_code = Counter(e["excl_type"] for e in linked_oig)
    unlinked_oig_by_code = Counter(e["excl_type"] for e in unlinked_oig)

    return {
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "database_denominators": {
            "total_facilities": len(facilities),
            "death_facilities": len(death_fids),
            "total_documented_deaths": sum(f["deaths"] for f in facilities.values()),
            "matched_facilities_with_any_citations": len(cited_fids),
            "matched_facilities_with_severe_citations": len(severe_fids),
            "death_facilities_with_severe_citations": len(death_fids & severe_fids),
        },
        "court_cases_counts": {
            "total_verified_cases": len(cases),
            "by_category": dict(by_cat),
            "by_source": dict(by_source),
            "total_criminal_cases": sum(1 for c in cases if c["is_criminal"]),
            "criminal_federal_cases": by_cat.get("criminal_federal", 0),
            "criminal_state_cases": by_cat.get("criminal_state", 0),
            "criminal_cases_from_automated_public_apis_and_kop": sum(
                1 for c in cases if c["is_criminal"] and c["source_name"] != "verified_county_criminal_record"
            ),
            "criminal_cases_from_verified_county_death_records": sum(
                1 for c in cases if c["is_criminal"] and c["source_name"] == "verified_county_criminal_record"
            ),
            "civil_abuse_or_wrongful_death_cases": by_cat.get("civil_abuse_or_wrongful_death", 0),
            "civil_fraud_or_fca_cases": by_cat.get("civil_fraud_or_fca", 0),
            "operator_level_cases_without_single_facility_id": sum(1 for c in cases if not c["facility_ids"]),
        },
        "facility_accountability_overlap": {
            "unique_facilities_with_any_court_case": len(all_case_fids),
            "unique_facilities_with_any_criminal_case": len(crim_fids),
            "unique_facilities_with_federal_criminal_case": len(fed_crim_fids),
            "unique_facilities_with_state_criminal_case": len(state_crim_fids),
            "unique_facilities_with_automated_api_or_kop_criminal_case": len(automated_crim_fids),
            "unique_facilities_with_civil_case": len(civil_fids),
            "death_facilities_with_any_court_case": len(death_fids & all_case_fids),
            "death_facilities_with_any_criminal_case": len(death_fids & crim_fids),
            "death_facilities_with_death_related_criminal_case": len(death_fids & death_related_crim_fids),
            "death_facilities_with_federal_criminal_case": len(death_fids & fed_crim_fids),
            "death_facilities_with_automated_api_or_kop_criminal_case": len(death_fids & automated_crim_fids),
            "death_facilities_with_civil_case": len(death_fids & civil_fids),
            "severe_cited_facilities_with_any_court_case": len(severe_fids & all_case_fids),
            "severe_cited_facilities_with_any_criminal_case": len(severe_fids & crim_fids),
            "severe_cited_facilities_with_federal_criminal_case": len(severe_fids & fed_crim_fids),
            "severe_cited_facilities_with_civil_case": len(severe_fids & civil_fids),
            "any_cited_facilities_with_any_criminal_case": len(cited_fids & crim_fids),
            "any_cited_facilities_with_any_court_case": len(cited_fids & all_case_fids),
            "criminal_facility_ids": sorted(crim_fids),
            "death_criminal_facility_ids": sorted(death_fids & crim_fids),
            "severe_cited_criminal_facility_ids": sorted(severe_fids & crim_fids),
        },
        "oig_exclusions_counts": {
            "total_records_written": len(exclusions),
            "linked_to_kop_facilities_count": len(linked_oig),
            "linked_unique_facilities": len(oig_fids),
            "linked_death_facilities": len(death_fids & oig_fids),
            "linked_severe_cited_facilities": len(severe_fids & oig_fids),
            "linked_by_category": dict(oig_by_cat),
            "linked_by_excl_type": dict(oig_by_code),
            "unlinked_youth_rtc_nppes_universe_count": len(unlinked_oig),
            "unlinked_by_excl_type": dict(unlinked_oig_by_code),
        },
        "source_audit": source_audit,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Harvest court cases and HHS OIG LEIE exclusions.")
    parser.add_argument("--db", type=Path, default=DB_PATH, help="Read-only path to rainy_city_labs.sqlite")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="Output directory (data/courts)")
    parser.add_argument("--cl-cache-dir", type=Path, default=CL_CACHE_DIR, help="Resumable cache directory for CourtListener responses")
    parser.add_argument("--cl-pace", type=float, default=12.3, help="Seconds between live CourtListener API calls")
    parser.add_argument("--cl-max-pages", type=int, default=3, help="Max pagination pages per CourtListener query batch")
    parser.add_argument("--cl-cache-only", action="store_true", help="Re-process cached CourtListener files without making new API calls")
    args = parser.parse_args()

    if not args.db.exists():
        print(f"Database not found: {args.db}", file=sys.stderr)
        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
    ctx = load_db_context(conn)

    with httpx.Client(headers={"User-Agent": USER_AGENT}, follow_redirects=True) as client:
        exclusions, leie_audit = fetch_and_match_oig_leie(client, conn, ctx)
        kop_cases, kop_audit = fetch_and_match_kop_lawsuits(client, ctx)
        doj_cases, doj_audit = fetch_and_match_doj_and_oig_enforcement(client, ctx)

        existing_dockets = {
            norm_docket(c["docket_number"]) for c in (kop_cases + doj_cases) if c.get("docket_number")
        }
        existing_cl_urls = {
            c["source_url"] for c in (kop_cases + doj_cases) if "courtlistener.com" in (c.get("source_url") or "")
        }

        cl_cases, cl_rejected_dockets, cl_audit = fetch_and_match_courtlistener(
            conn,
            ctx,
            existing_dockets=existing_dockets,
            existing_cl_urls=existing_cl_urls,
            cache_dir=args.cl_cache_dir,
            pace_seconds=args.cl_pace,
            max_pages_per_batch=args.cl_max_pages,
            cache_only=args.cl_cache_only,
        )

        # Update existing_dockets with all newly accepted CourtListener dockets before GovInfo
        for c in cl_cases:
            if c.get("docket_number"):
                existing_dockets.add(norm_docket(c["docket_number"]))

        govinfo_cases, govinfo_audit = fetch_and_match_govinfo_uscourts(
            client, conn, ctx, existing_dockets, cl_rejected_dockets
        )
        sec_audit = fetch_sec_edgar_audit(client)

    state_death_crim = build_verified_state_death_criminal_cases(ctx)
    all_cases = kop_cases + doj_cases + cl_cases + govinfo_cases + state_death_crim

    all_cases.sort(key=lambda c: (0 if c["is_criminal"] else 1, c["case_category"], c["case_id"]))
    exclusions.sort(key=lambda e: (0 if e["linked_to_kop_facility"] else 1, e["excl_type"], e["exclusion_id"]))

    source_audit = {
        "hhs_oig_leie": leie_audit,
        "kids_over_profits_lawsuits": kop_audit,
        "doj_and_oig_enforcement": doj_audit,
        "courtlistener": cl_audit,
        "govinfo_uscourts": govinfo_audit,
        "sec_edgar_disclosures": sec_audit,
    }
    summary = compute_summary(all_cases, exclusions, ctx, source_audit)

    cases_path = args.out_dir / "court_cases.jsonl"
    oig_path = args.out_dir / "oig_exclusions.jsonl"
    summary_path = args.out_dir / "summary.json"

    with cases_path.open("w", encoding="utf-8") as f:
        for rec in all_cases:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with oig_path.open("w", encoding="utf-8") as f:
        for rec in exclusions:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")

    with summary_path.open("w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)
        f.write("\n")

    conn.close()
    print("\n=== SUMMARY ===")
    print(json.dumps({
        "court_cases_counts": summary["court_cases_counts"],
        "facility_accountability_overlap": summary["facility_accountability_overlap"],
        "oig_exclusions_counts": summary["oig_exclusions_counts"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
