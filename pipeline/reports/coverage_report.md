# Rainy City Labs Public Registry Dossier Coverage Report

This report summarizes the unified SQLite dossier (`data/rainy_city_labs.sqlite`, 135.89 MB) joining 5,171 US youth residential facilities from Kids Over Profits with CMS NPPES (NPI-2) records, IRS Form 990 filings and XML schedules, and public state licensing and inspection records across 29 states. Every figure below comes directly from SQL queries against the built database.

## Executive Summary

Across 5,171 facilities (206 with documented student deaths, totaling 261 deaths), 3,162 facilities (61.15%) link to at least one federal or state registry (2,818 to federal records and 1,350 to state licensing records). CMS NPPES matches 2,446 facilities (47.30%) across 3,704 unique NPIs, IRS Form 990 matches 1,399 facilities (27.05%) across 988 unique nonprofit EINs, and state licensing datasets match 1,350 facilities (26.11%) across 1,958 facility-to-license links. Among facilities with documented student deaths, 121 of 206 (58.74%) link to federal or state records, covering 149 of 261 deaths (57.09%).

Of 988 matched nonprofit EINs, 910 (92.11%) have parsed IRS Form 990 XML returns (2,586 filings parsed across up to three recent tax years per organization), with $25,274,571,169 in combined latest-year revenue, 36,260 personnel rows, 5,978 Schedule R rows, and 956 Schedule L rows. Across 29 states, the database holds 8,855 state licenses and 84,650 inspection citations and enforcement records (27,828 severe), of which 28,634 citations (9,570 severe) link directly to 1,168 facilities in `facilities.json`. Court and federal exclusion tracking adds 360 verified cases (28 criminal, 332 civil) across 168 facilities and 12 HHS OIG LEIE exclusions (2 linked to facility authorized officials, 0 under 1128(a)(2) patient abuse). Only 1 of 920 severe-cited facilities (0.11%) and 18 of 206 death facilities (8.74%) have any criminal case in verified public records (see `reports/court_accountability_report.md` for full case tables and county-court boundaries).

## Database Inventory and Registry Overlap

| Table | Rows | Contents |
| --- | ---: | --- |
| `facilities` | 5,171 | Source US youth residential facilities from Kids Over Profits |
| `nppes_records` | 22,982 | CMS NPPES NPI-2 organizations (youth RTC universe and matched non-RTC NPIs) |
| `facility_nppes_matches` | 4,523 | Scored facility-to-NPI links with confidence tiers |
| `irs990_orgs` | 988 | Matched nonprofit organizations from ProPublica and IRS EO BMF |
| `facility_990_matches` | 1,401 | Scored facility-to-EIN links with confidence tiers |
| `irs990_filings` | 12,035 | Historical Form 990 filings enriched with parsed XML Part VIII and IX totals |
| `irs990_people` | 36,260 | Parsed Form 990 Part VII and Schedule J officers, directors, and key staff |
| `irs990_schedule_r` | 5,978 | Parsed Schedule R related entities and Part V intercompany transactions |
| `irs990_schedule_l` | 956 | Parsed Schedule L insider loans, grants, and business transactions |
| `state_licenses` | 8,855 | Harvested state youth residential licenses across 29 US states |
| `facility_license_matches` | 1,958 | Scored facility-to-state-license links |
| `inspection_citations` | 84,650 | Verbatim state deficiency citations, AB 388 summaries, and enforcement actions |
| `court_cases` | 360 | Verified federal and state criminal prosecutions and civil abuse/FCA lawsuits |
| `facility_court_matches` | 295 | Facility-to-court-case foreign-key links |
| `oig_exclusions` | 12 | Verified HHS OIG LEIE exclusions linked to officials and youth-RTC NPIs |
| `facility_oig_matches` | 2 | Facility-to-OIG-exclusion foreign-key links |

### Facility Linkage Overlap

| Linkage Segment | Facilities | Share of All Facilities | Death Facilities | Documented Deaths |
| --- | ---: | ---: | ---: | ---: |
| Both NPPES and IRS Form 990 | 1,027 | 19.86% | 37 | 48 |
| NPPES only (federal) | 1,419 | 27.44% | 69 | 85 |
| IRS Form 990 only (federal) | 372 | 7.19% | 9 | 9 |
| Any federal registry (NPPES or IRS Form 990) | 2,818 | 54.50% | 115 | 142 |
| State licensing registry (29 states) | 1,350 | 26.11% | 40 | 46 |
| Any federal or state registry | 3,162 | 61.15% | 121 | 149 |
| Unmatched across all registries | 2,009 | 38.85% | 85 | 112 |
| Total input facilities | 5,171 | 100.00% | 206 | 261 |

### Coverage by Facility Status

| Status | Total | NPPES | IRS 990 | State License | Any Match | Any Match Share |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Open | 4,070 | 2,073 | 1,256 | 1,300 | 2,713 | 66.66% |
| Closed | 923 | 347 | 113 | 47 | 399 | 43.23% |
| Unknown | 166 | 25 | 29 | 3 | 48 | 28.92% |
| Suspended | 11 | 1 | 1 | 0 | 2 | 18.18% |
| Transferred | 1 | 0 | 0 | 0 | 0 | 0.00% |

### Top 12 States by Facility Count

| State | Facilities | NPPES | IRS 990 | State License | Any Match | Any Share | Death Facilities | Linked Death Facilities | Total Deaths |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CA | 703 | 450 | 297 | 374 | 530 | 75.39% | 8 | 3 | 10 |
| TX | 435 | 129 | 139 | 113 | 229 | 52.64% | 20 | 11 | 25 |
| NC | 361 | 247 | 41 | 258 | 318 | 88.09% | 9 | 8 | 10 |
| UT | 278 | 171 | 18 | 89 | 184 | 66.19% | 34 | 27 | 40 |
| FL | 215 | 85 | 42 | 66 | 118 | 54.88% | 14 | 9 | 18 |
| AZ | 211 | 151 | 41 | 62 | 162 | 76.78% | 7 | 3 | 24 |
| MI | 155 | 42 | 37 | 62 | 95 | 61.29% | 3 | 2 | 4 |
| VA | 151 | 53 | 29 | 22 | 66 | 43.71% | 4 | 3 | 4 |
| NY | 143 | 45 | 40 | 21 | 70 | 48.95% | 7 | 2 | 7 |
| MO | 134 | 64 | 38 | 0 | 73 | 54.48% | 5 | 3 | 5 |
| TN | 119 | 48 | 24 | 0 | 59 | 49.58% | 7 | 3 | 9 |
| PA | 116 | 62 | 44 | 49 | 83 | 71.55% | 4 | 2 | 6 |

## State Licensing and Inspection Coverage

Public state licensing registries and inspection citation feeds were harvested across 29 states from direct state open-data endpoints (Texas HHSC Socrata API, California CHHS Open Data and CDSS AB 388 workbooks, North Carolina DHHS DHSR MHLCS sanctions, New York OMH/OCFS directories) and Kids Over Profits Open Data (CC BY-SA 4.0) for Utah and 25 additional states. Across all states, 1,350 facilities in `facilities.json` match 1,958 state license records, and 1,168 matched facilities carry at least one inspection citation (28,634 linked citations, including 9,570 severe citations). Among death facilities, 40 match a state license and 36 carry linked inspection citations.

### Per-State Licensing and Inspection Summary

| State | Map Facilities | Licenses Harvested | Matched Facilities | Matched Death Facilities | Total Citations | Severe Citations | Linked Citations | Linked Severe |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| TX | 435 | 674 | 113 | 4 | 15,468 | 10,825 | 4,376 | 3,256 |
| NC | 361 | 835 | 258 | 6 | 11,659 | 2,211 | 6,720 | 1,323 |
| PA | 116 | 544 | 49 | 1 | 11,256 | 756 | 2,104 | 206 |
| CA | 703 | 4,538 | 374 | 2 | 10,791 | 7,203 | 3,363 | 2,201 |
| AR | 96 | 13 | 5 | 0 | 5,418 | 2,065 | 1,937 | 614 |
| OR | 104 | 324 | 6 | 0 | 5,294 | 903 | 429 | 89 |
| VA | 151 | 193 | 22 | 0 | 4,462 | 623 | 1,444 | 281 |
| FL | 215 | 303 | 66 | 5 | 4,295 | 590 | 1,907 | 333 |
| MI | 155 | 111 | 62 | 0 | 3,346 | 934 | 1,784 | 473 |
| OK | 88 | 93 | 50 | 2 | 1,851 | 105 | 1,137 | 74 |
| AZ | 211 | 118 | 62 | 2 | 1,632 | 108 | 931 | 52 |
| MT | 64 | 28 | 7 | 1 | 1,568 | 77 | 312 | 10 |
| GA | 106 | 249 | 26 | 1 | 1,424 | 120 | 243 | 35 |
| WV | 52 | 51 | 12 | 0 | 1,059 | 83 | 249 | 20 |
| OH | 72 | 120 | 9 | 0 | 920 | 94 | 63 | 5 |
| MD | 36 | 20 | 0 | 0 | 804 | 227 | 0 | 0 |
| CT | 28 | 78 | 6 | 0 | 754 | 67 | 208 | 19 |
| UT | 278 | 153 | 89 | 12 | 687 | 272 | 563 | 224 |
| ID | 67 | 41 | 11 | 0 | 520 | 42 | 154 | 12 |
| WA | 73 | 19 | 5 | 2 | 401 | 119 | 126 | 74 |
| NH | 53 | 24 | 14 | 0 | 274 | 92 | 143 | 58 |
| IA | 41 | 29 | 6 | 0 | 266 | 170 | 213 | 136 |
| MN | 114 | 95 | 52 | 0 | 254 | 101 | 165 | 70 |
| WY | 42 | 26 | 5 | 1 | 116 | 34 | 16 | 1 |
| SD | 20 | 25 | 10 | 0 | 64 | 4 | 37 | 4 |
| ME | 30 | 16 | 3 | 1 | 53 | 3 | 10 | 0 |
| HI | 9 | 9 | 0 | 0 | 14 | 0 | 0 | 0 |
| NY | 143 | 108 | 21 | 0 | 0 | 0 | 0 | 0 |
| NV | 80 | 18 | 7 | 0 | 0 | 0 | 0 | 0 |

### Harm and Enforcement Citation Flag Counts

| Category Flag | All Harvested Citations | Linked to Matched Facilities |
| --- | ---: | ---: |
| `abuse` | 8,400 | 2,986 |
| `medical` | 7,154 | 2,516 |
| `runaway` | 6,587 | 2,451 |
| `supervision` | 4,205 | 1,865 |
| `restraint` | 3,868 | 1,836 |
| `injury` | 3,058 | 1,360 |
| `neglect` | 2,249 | 996 |
| `seclusion` | 1,900 | 846 |
| `law_enforcement_arrest` | 2,357 | 836 |
| `suicide` | 2,060 | 660 |
| `sexual` | 813 | 367 |
| `background_check` | 870 | 328 |
| `revocation_suspension` | 1,278 | 283 |
| `staff_exclusion` | 965 | 199 |
| `death` | 328 | 168 |
| `isolation` | 51 | 14 |

### Matched Facilities with the Most Severe Citations

| Facility | State | Status | Deaths | Licenses | Citations | Severe | Abuse | Restraint | Death Flag | Revocation/Susp | Primary NPI | Primary EIN |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- |
| Perimeter Behavioral of Forre... | AR | Open | 0 | 1 | 805 | 252 | 147 | 45 | 0 | 0 | 1225211741 | - |
| Yellow Rock Behavioral Health | AR | Open | 0 | 1 | 567 | 183 | 73 | 16 | 0 | 0 | 1447380423 | - |
| HMIH Cedar Crest, LLC | TX | Open | 1 | 1 | 144 | 124 | 30 | 11 | 0 | 1 | 1194112672 | - |
| Fort Behavioral Health | TX | Open | 0 | 1 | 167 | 123 | 17 | 22 | 0 | 8 | 1003305418 | - |
| Little Creek Behavioral Health | AR | Open | 0 | 1 | 276 | 111 | 81 | 20 | 0 | 0 | 1932746070 | - |
| Meridell Achievement Center | TX | Open | 0 | 1 | 132 | 97 | 22 | 10 | 0 | 1 | 1801863311 | - |
| Settlement Home for Children... | TX | Open | 0 | 2 | 99 | 86 | 5 | 6 | 0 | 0 | - | 74-1200133 |
| The Settlement Club Home GRO | TX | Open | 0 | 2 | 99 | 86 | 5 | 6 | 0 | 0 | - | 74-1200133 |
| Castillo Children’s Center | TX | Open | 0 | 1 | 136 | 84 | 8 | 12 | 0 | 2 | - | - |
| Sinclair Children’s Center RTC | TX | Open | 0 | 1 | 136 | 84 | 8 | 12 | 0 | 2 | - | - |
| The Burke Foundation-Pathfind... | TX | Open | 0 | 2 | 82 | 79 | 11 | 31 | 0 | 0 | 1952558868 | 74-1765646 |
| Safe Haven Youth Ranch | TX | Open | 0 | 1 | 94 | 72 | 13 | 6 | 0 | 3 | 1740161678 | 74-3025434 |
| Camp Worth, LLC | TX | Open | 0 | 1 | 92 | 71 | 8 | 23 | 0 | 9 | - | - |
| SandyPines RTC | FL | Open | 0 | 1 | 189 | 70 | 20 | 57 | 0 | 0 | 1083651061 | - |
| Redicare | TX | Open | 0 | 1 | 117 | 70 | 6 | 2 | 0 | 2 | - | - |
| Guardian Angels I Residential... | TX | Open | 0 | 1 | 79 | 69 | 11 | 4 | 0 | 0 | - | - |
| Wolverine Center | MI | Open | 0 | 1 | 212 | 68 | 45 | 15 | 0 | 0 | - | - |
| Tree of Life RTC | TX | Open | 0 | 1 | 127 | 66 | 7 | 1 | 0 | 0 | - | - |
| Gulf Coast Trades Center | TX | Open | 0 | 1 | 81 | 64 | 12 | 0 | 0 | 9 | - | 74-1694949 |
| Pearl Youth Residence | WA | Closed | 0 | 2 | 87 | 62 | 20 | 0 | 0 | 0 | - | - |
| Roy Maas Youth Alternative -... | TX | Open | 0 | 2 | 65 | 60 | 11 | 9 | 0 | 0 | 1083774046 | 74-1914638 |
| Roy Maas Youth Alternatives M... | TX | Open | 0 | 2 | 65 | 60 | 11 | 9 | 0 | 0 | 1083774046 | 74-1914638 |
| Hope Haven of East Texas | TX | Open | 0 | 1 | 77 | 59 | 4 | 1 | 0 | 1 | - | - |
| Fostering Life Youth Ranch | TX | Open | 0 | 2 | 64 | 59 | 8 | 6 | 0 | 3 | 1386237881 | 82-2372099 |
| Helping Hand Home for Childre... | TX | Open | 0 | 2 | 79 | 58 | 8 | 15 | 0 | 1 | 1902029200 | 74-1144638 |

### Death Facilities Linked to State Licensing Citations

| Facility | State | Status | Deaths | Licenses | Citations | Severe | Abuse | Restraint | Death Flag | Revocation/Susp |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| HMIH Cedar Crest, LLC | TX | Open | 1 | 1 | 144 | 124 | 30 | 11 | 0 | 1 |
| Azleway Boys Ranch | TX | Open | 2 | 1 | 80 | 49 | 3 | 3 | 0 | 1 |
| Shiloh Treatment Center | TX | Open | 1 | 1 | 58 | 39 | 8 | 8 | 0 | 0 |
| Scissor Tail Point | OK | Open | 1 | 1 | 181 | 28 | 10 | 4 | 0 | 0 |
| Provo Canyon School | UT | Closed | 1 | 1 | 24 | 18 | 4 | 2 | 0 | 0 |
| New Alternatives, Inc. | CA | Open | 1 | 1 | 17 | 13 | 8 | 0 | 0 | 0 |
| Cornerstone Treatment Facility | NC | Open | 1 | 2 | 44 | 11 | 2 | 6 | 4 | 1 |
| New Grace | NC | Open | 1 | 2 | 34 | 11 | 2 | 5 | 3 | 0 |
| National Deaf Academy | FL | Closed | 1 | 2 | 36 | 10 | 8 | 3 | 0 | 0 |
| Two Rivers Landing | WA | Open | 1 | 1 | 13 | 8 | 1 | 6 | 0 | 0 |
| Sunflower Living LLC | AZ | Open | 1 | 1 | 53 | 6 | 0 | 0 | 1 | 0 |
| Laurelwood Group Home | NC | Open | 1 | 2 | 24 | 6 | 2 | 1 | 1 | 2 |
| Elevations RTC | UT | Open | 1 | 1 | 11 | 6 | 0 | 0 | 0 | 0 |
| Vive Adolescent Care | UT | Open | 1 | 1 | 14 | 5 | 0 | 0 | 0 | 0 |
| Blissful Living Group Home | CA | Open | 1 | 2 | 13 | 5 | 3 | 0 | 0 | 0 |
| Volusia County Regional Juvenil... | FL | Open | 1 | 1 | 18 | 3 | 0 | 0 | 0 | 0 |
| Discovery Ranch | UT | Open | 1 | 1 | 11 | 3 | 0 | 0 | 0 | 0 |
| Sorenson’s Ranch School | UT | Open | 1 | 1 | 5 | 3 | 0 | 0 | 0 | 0 |
| Sundown M Ranch | WA | Open | 1 | 2 | 5 | 2 | 0 | 0 | 0 | 0 |
| La Europa Academy | UT | Open | 1 | 1 | 4 | 2 | 0 | 0 | 0 | 0 |

### State Portal Availability Audit

No CAPTCHA, WAF, or anti-bot challenge was bypassed during collection. Sealed or gated portals are logged below alongside open endpoints, and ready-to-file public records requests covering Utah, Texas, California, North Carolina, and Florida live in `records_requests/`.

| State | Portal or Dataset | Access Status | Notes |
| --- | --- | --- | --- |
| AZ | Arizona DHS AZCareCheck | `blocked_captcha` | Interactive CAPTCHA / Salesforce Aura SPA gate; not bypassed. |
| CA | CA CDSS AB 388 Facility-Level Administrativ... | `open` | Harvested (11,468 rows) |
| CA | CA CHHS CDPH Healthcare Facility Locations... | `open` | Harvested (40 rows) |
| CA | CA CHHS CDSS 24-Hour Residential Care for C... | `open` | Harvested (3,421 rows) |
| CA | CA CHHS DHCS Certified Residential Mental H... | `open` | Harvested (772 rows) |
| CA | CA CHHS DHCS Medi-Cal Provider Suspended an... | `open` | Open public feed harvested |
| CA | CA CHHS DHCS SUD Recovery Treatment Facilit... | `open` | Harvested (2,264 rows) |
| CA | https://secure.dss.ca.gov/CareFacilitySearch/ | `connection_refused` | TCP connection refused on 162.2.15.20:443. |
| CA | https://www.ccld.dss.ca.gov/carefacilitysea... | `network_timeout_blocked` | TCP connection to 162.2.15.153:443 timed out after 10s from homebase... |
| CA | https://www.dhcs.ca.gov/individuals/Pages/P... | `waf_blocked_incapsula_403` | HTTP 403 Imperva Incapsula WAF challenge (/_Incapsula_Resource). Not... |
| FL | Florida Dept. of Juvenile Justice | `open` | 200 OK un-gated public endpoint. |
| FL | Florida AHCA HealthFinder | `blocked_waf` | HTTP 403 WAF/Access Denied; not bypassed. |
| FL | Florida DCF CARES Public Search | `timeout` | Timeout connecting from host: ConnectTimeout |
| MI | Michigan Child Welfare Public Licensing Search | `tls_cert_error` | Server TLS intermediate certificate chain verification failed. |
| MT | Montana DPHHS Quality Assurance Division | `timeout` | Timeout connecting from host: ConnectTimeout |
| NC | North Carolina DHHS DHSR MHLCS Facility & S... | `open` | 200 OK un-gated public endpoint. |
| NC | North Carolina DHHS Statements of Deficiencies | `open` | 200 OK un-gated public endpoint. |
| NY | New York OCFS Residential Juvenile Justice... | `open` | 200 OK un-gated public endpoint. |
| NY | New York OMH Local Mental Health Programs (... | `open` | 200 OK un-gated public endpoint. |
| OR | Oregon ODHS Child Caring Agencies | `open` | 200 OK un-gated public endpoint. |
| TX | Texas Open Data DFPS CCI 4.2 RCCI Abuse/Neg... | `open` | Open public feed harvested |
| TX | Texas Open Data HHSC CCL Inspections/Invest... | `open` | Harvested (48,531 rows) |
| TX | Texas Open Data HHSC CCL Non-Compliance Cit... | `open` | Harvested (15,442 rows) |
| TX | Texas Open Data HHSC CCL Operations (GRO +... | `open` | Harvested (674 rows) |
| TX | https://childcare.hhs.texas.gov/Public/Chil... | `spa_interactive_only` | React SPA protected by Dynatrace/Cloudflare; official structured Socr... |
| TX | https://www.hhs.texas.gov/providers/health-... | `pdf_only_no_structured_api` | Texas HHSC psychiatric hospital & chemical dependency facility enforc... |
| US | Kids Over Profits Open Data (CC BY-SA 4.0) | `open` | 200 OK un-gated public endpoint. |
| UT | Utah DHHS Division of Licensing and Backgro... | `blocked_cloudflare` | Cloudflare challenge / bot gate (403); not bypassed. |
| UT | Utah DHHS Human Services Licensing | `blocked_cloudflare` | Cloudflare challenge / bot gate (403); not bypassed. |
| UT | Utah DHHS Office of Licensing SPA | `spa_no_public_bulk_api` | 200 OK Vite SPA shell; no documented public bulk JSON/CSV API. |
| UT | Utah Open Data Portal | `open_no_licensing_datasets` | HTTP 400; Utah Open Data portal publishes 0 youth residential licensi... |
| VA | Virginia DSS Children's Residential Facilit... | `open` | 200 OK un-gated public endpoint. |
| WA | Washington DCYF Provider Search | `tls_cert_error` | Server TLS intermediate certificate chain verification failed. |
| WA | Washington DOH Facility Search (HELMS) | `blocked_captcha` | Interactive CAPTCHA / Salesforce Aura SPA gate; not bypassed. |

## Court Cases and HHS OIG Exclusions

The dossier integrates 360 verified court records (28 criminal and 332 civil) spanning 168 unique facilities (26 with any criminal case) plus 12 HHS OIG LEIE exclusions (2 linked to facility authorized officials and 10 in the broader youth-RTC NPI universe, with 0 under 1128(a)(2) patient abuse). Among 920 matched facilities with severe state citations, 1 (0.11%) has a criminal case and 30 (3.26%) have any court case. Among 206 death facilities, 18 (8.74%) have any criminal case (14 tied directly to a student death) and 60 (29.13%) have any court case. Full case-by-case tables, OIG crosswalk verification, and county-court boundary notes appear in `reports/court_accountability_report.md`.

| Case Classification | Cases | Unique Linked Facilities | Linked Death Facilities |
| --- | ---: | ---: | ---: |
| `criminal_state` | 18 | 18 | 16 |
| `criminal_federal` | 10 | 9 | 3 |
| `civil_abuse_or_wrongful_death` | 302 | 146 | 50 |
| `civil_fraud_or_fca` | 30 | 6 | 0 |

## Match Counts by Confidence Tier

### CMS NPPES Matches

| Confidence Tier | Facility-NPI Pairs | Unique Facilities (Best Tier) | Unique NPIs in Tier |
| --- | ---: | ---: | ---: |
| `exact_address_state` | 2,788 | 1,787 | 2,452 |
| `exact_name_city` | 773 | 337 | 758 |
| `exact_name_state` | 554 | 122 | 537 |
| `fuzzy_high` | 341 | 159 | 284 |
| `operator_state` | 67 | 41 | 23 |
| **Total** | **4,523** | **2,446** | **3,704** |

### IRS Form 990 Matches

| Confidence Tier | Facility-EIN Pairs | Unique Facilities (Best Tier) | Unique EINs in Tier |
| --- | ---: | ---: | ---: |
| `exact_name_city` | 747 | 747 | 614 |
| `exact_name_state` | 383 | 383 | 263 |
| `fuzzy_high` | 204 | 204 | 179 |
| `operator_name_match` | 67 | 65 | 5 |
| **Total** | **1,401** | **1,399** | **988** |

### IRS Form 990 Match Sources

Feeding legal organization names harvested from CMS NPPES into the Form 990 linker accounted for 614 of 1,401 facility-to-EIN links (43.83%), capturing facilities operating under DBA names that differ from their filing nonprofit name.

| Match Source | Links | Unique Facilities | Unique EINs |
| --- | ---: | ---: | ---: |
| `facility_name` | 698 | 698 | 653 |
| `nppes_legal_name` | 614 | 614 | 383 |
| `operator` | 67 | 67 | 5 |
| `aka` | 22 | 22 | 22 |

## Facilities with Documented Student Deaths

Of 206 facilities with documented student deaths (261 total deaths), 106 link to CMS NPPES (133 deaths), 46 link to IRS Form 990 (57 deaths), 37 link to both federal registries (48 deaths), and 40 link to state licensing records (46 deaths).

### Highest-Death Facilities Linked to Federal Registries

| Facility | State | Status | Deaths | Primary NPI | NPPES Authorized Official | Form 990 EIN | Latest 990 Revenue | Top Executive Comp |
| --- | --- | --- | ---: | --- | --- | --- | ---: | ---: |
| Canyon State Academy | AZ | Open | 4 | 1346766953 | RUSTY ALEXANDER | 86-0123500 | $4,195,964 | - |
| Diamond Ranch Academy | UT | Closed | 4 | 1699949354 | BRYCE ZUNDEL | - | - | - |
| Grove School | CT | Open | 4 | 1801086830 | KATHY MCMAHON | - | - | - |
| Yellowstone Boys and Girls Ranch | MT | Open | 3 | 1104990373 | MIKE CHAVERS | 81-0262019 | $28,891,804 | MICHAEL CHAVERS ($308,037) |
| Laurel Ridge Treatment Center RTC | TX | Open | 3 | 1043280951 | STEVE FILTON | - | - | - |
| Red Rock Canyon School | UT | Closed | 3 | 1093960072 | BRIAN PACE | 20-1790679 | $0 | - |
| Summit Quest Academy | PA | Closed | 3 | 1720159064 | RICH JOHNSON | - | - | - |
| Tulsa Boys Home | OK | Open | 2 | 1851420384 | GREGORY CONWAY | 73-0579242 | $7,832,916 | GREGORY T CONWAY ($264,177) |
| Azleway Boys Ranch | TX | Open | 2 | 1356537377 | STEVEN BOOKER | 75-1903742 | $3,907,556 | CHESTER AMIDON ($96,510) |
| Brookhaven Youth Ranch | TX | Closed | 2 | 1740321686 | BILL GHOLSON | 75-2095456 | $2,111,477 | LINDA HARRISON GOATES ($123,757) |
| Devereux Cleo Wallace Center | CO | Closed | 2 | 1053061150 | BONNIE WRIGHT | 84-0406820 | $23,843 | Robert C Dunne ($518,940) |
| Arkansas Juvenile Assessment an... | AR | Open | 2 | 1679330203 | RUSTY ALEXANDER | - | - | - |
| Carlton Palms Educational Center | FL | Closed | 2 | 1982781076 | DAVID DUGO | - | - | - |
| Catherine Freer Wilderness Program | OR | Closed | 2 | 1275688350 | ROBERT COOLEY | - | - | - |
| Chad Youth Enhancement Center -... | TN | Open | 2 | 1891713624 | JOHN TURNER | - | - | - |
| Daniels Academy | UT | Closed | 2 | 1144515503 | JUSTIN ROBINSON | - | - | - |
| Trails Carolina | NC | Closed | 2 | 1831501675 | GRAHAM SHANNONHOUSE | - | - | - |
| Devereux | MA | Open | 1 | - | - | 23-1390618 | $494,170,417 | Carl E Clark ($871,262) |
| Youth Villages | TN | Open | 1 | 1053966747 | PATRICK LAWLER | 58-1716970 | $483,465,306 | PATRICK W LAWLER ($1,761,449) |
| Camp E-Kel-Etu | FL | Closed | 1 | 1275602302 | DAVID DENNIS | 59-2551416 | $194,732,718 | L DAVID DENNIS ($891,562) |
| ACH Child and Family Services | TX | Open | 1 | - | - | 75-0818140 | $161,228,576 | WAYNE CARSON ($593,234) |
| Two Rivers Landing | WA | Open | 1 | 1689812968 | JODI DALY | 91-1043304 | $106,868,795 | JODI DALY ($754,857) |
| Ohio GuideStone | OH | Open | 1 | 1174680557 | MARGIE ZIEMSKI | 34-0720558 | $91,423,557 | Brant M Russell ($376,393) |
| Children’s Farm Home | OR | Open | 1 | 1316123326 | JOSHUA SWEENEY | 93-0386966 | $71,015,740 | CINDY SMITH ($441,771) |
| Linden Oaks | IL | Open | 1 | 1619910460 | SHAUN WALDER | 36-3965251 | $63,917,095 | GERALD P GALLAGHER ($4,951,350) |

### Nonprofit Death Facilities Ranked by Latest Form 990 Revenue

Match tiers and sources are listed alongside each facility so readers can inspect how each facility-to-EIN link was established.

| Facility | State | Deaths | EIN | Form 990 Organization | Tax Year | Latest Revenue | Top Executive | Top Comp | 990 Tier and Source |
| --- | --- | ---: | --- | --- | ---: | ---: | --- | ---: | --- |
| Devereux Cleo Wallace Center | CO | 2 | 23-1390618 | Devereux Foundation | 2024 | $494,170,417 | Carl E Clark | $871,262 | `operator_name_match` (operator) |
| Devereux | MA | 1 | 23-1390618 | Devereux Foundation | 2024 | $494,170,417 | Carl E Clark | $871,262 | `operator_name_match` (operator) |
| Youth Villages | TN | 1 | 58-1716970 | Youth Villages Inc | 2025 | $483,465,306 | PATRICK W LAWLER | $1,761,449 | `exact_name_state` (facility_name) |
| Camp E-Kel-Etu | FL | 1 | 59-2551416 | Eckerd Youth Alternatives Inc | 2024 | $194,732,718 | L DAVID DENNIS | $891,562 | `exact_name_state` (nppes_legal_name) |
| ACH Child and Family Serv... | TX | 1 | 75-0818140 | Ach Child And Family Services | 2024 | $161,228,576 | WAYNE CARSON | $593,234 | `exact_name_city` (facility_name) |
| Two Rivers Landing | WA | 1 | 91-1043304 | Comprehensive Healthcare | 2025 | $106,868,795 | JODI DALY | $754,857 | `exact_name_city` (nppes_legal_name) |
| Ohio GuideStone | OH | 1 | 34-0720558 | Ohioguidestone | 2024 | $91,423,557 | Brant M Russell | $376,393 | `exact_name_city` (nppes_legal_name) |
| Children’s Farm Home | OR | 1 | 93-0386966 | Trillium Family Services Inc | 2024 | $71,015,740 | CINDY SMITH | $441,771 | `exact_name_state` (nppes_legal_name) |
| Linden Oaks | IL | 1 | 36-3965251 | Naperville Psychiatric Ventures | 2024 | $63,917,095 | GERALD P GALLAGHER | $4,951,350 | `exact_name_state` (aka) |
| Allendale Association | IL | 1 | 36-2177140 | The Allendale Association | 2024 | $30,223,651 | JASON KEELER | $221,364 | `exact_name_city` (facility_name) |
| Yellowstone Boys and Girl... | MT | 3 | 81-0262019 | Yellowstone Boys & Girls Ranch | 2024 | $28,891,804 | MICHAEL CHAVERS | $308,037 | `exact_name_city` (facility_name) |
| Heritage Schools, Inc. | UT | 1 | 87-0514958 | Heritage Schools Inc | 2024 | $21,541,718 | JAMIS LEEPER | $243,055 | `exact_name_city` (facility_name) |
| Alpine Academy | UT | 1 | 87-0301014 | Utah Youth Village | 2024 | $17,411,451 | SHANNA DRAPER | $182,698 | `exact_name_state` (nppes_legal_name) |
| Sundown M Ranch | WA | 1 | 91-0823103 | Sundown M Ranch Corporation | 2024 | $16,955,377 | Gregory J Rehmann | $346,132 | `exact_name_city` (facility_name) |
| Youth Home, Inc. | AR | 1 | 71-0399069 | Youth Home Inc | 2025 | $16,345,041 | ANGELA SHY | $315,064 | `exact_name_city` (facility_name) |

## Top Nonprofit Operators by Form 990 Revenue

Several top revenue filers are large acute-care hospital systems or regional health networks that operate an adolescent behavioral unit alongside general medical hospitals. Both the overall ranking and a filtered ranking of dedicated youth-care and behavioral health operators appear below.

### Top 15 Matched Nonprofits Overall

| EIN | Organization | State | NTEE | Tax Year | Latest Revenue | Government Grants | Employees | Matched Facilities | Deaths |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 31-0833936 | Childrens Hospital Medical Center | OH | E240 | 2024 | $3,426,543,123 | $187,974,950 | 22,512 | 1 | 0 |
| 46-0224743 | Avera Mckennan | SD | E20 | 2024 | $1,712,450,547 | $17,669,789 | 9,770 | 1 | 0 |
| 54-0715569 | Centra Health Inc | VA | E220 | 2024 | $1,166,348,794 | $0 | 8,045 | 1 | 0 |
| 44-0545297 | St Lukes Hospital Of Kansas City | MO | E21 | 2023 | $1,157,790,152 | - | - | 1 | 0 |
| 74-2481167 | Southwest Key Programs Inc | TX | P840 | 2024 | $921,510,747 | $493,113,101 | 11,352 | 1 | 0 |
| 91-1020139 | Sea Mar Community Health Centers | WA | E32Z | 2024 | $561,858,832 | $41,713,788 | 3,379 | 1 | 0 |
| 23-1390618 | Devereux Foundation | PA | G050 | 2024 | $494,170,417 | $431,445 | 7,223 | 46 | 3 |
| 58-1716970 | Youth Villages Inc | TN | P300 | 2025 | $483,465,306 | $24,847,893 | 6,027 | 8 | 1 |
| 39-1139101 | Rogers Memorial Hospital Incorpor... | WI | E22Z | 2024 | $346,836,448 | - | 3,818 | 4 | 0 |
| 11-2635374 | Samaritan Daytop Village Inc | NY | F220 | 2024 | $338,879,486 | $283,051,610 | 2,474 | 1 | 0 |
| 52-0591684 | Sheppard Pratt Health System Inc | MD | F310 | 2024 | $319,635,353 | $3,445,607 | 3,241 | 2 | 0 |
| 73-1444504 | Integris Rural Health Inc | OK | E200 | 2024 | $307,073,343 | $15,000 | 1,160 | 1 | 0 |
| 21-0672770 | Bancroft A New Jersey Nonprofit C... | NJ | P20 | 2024 | $266,495,785 | $28,920,261 | 4,097 | 2 | 0 |
| 04-2526357 | Justice Resource Institute Inc | MA | I40 | 2024 | $266,455,588 | $217,356,150 | 3,400 | 19 | 0 |
| 43-1081715 | Burrell Inc | MO | - | 2024 | $242,630,658 | $15,356,998 | 2,775 | 1 | 0 |

### Top 15 Dedicated Youth-Care and Behavioral Health Nonprofits

| EIN | Organization | State | NTEE | Tax Year | Latest Revenue | Government Grants | Employees | Matched Facilities | Deaths |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 74-2481167 | Southwest Key Programs Inc | TX | P840 | 2024 | $921,510,747 | $493,113,101 | 11,352 | 1 | 0 |
| 23-1390618 | Devereux Foundation | PA | G050 | 2024 | $494,170,417 | $431,445 | 7,223 | 46 | 3 |
| 58-1716970 | Youth Villages Inc | TN | P300 | 2025 | $483,465,306 | $24,847,893 | 6,027 | 8 | 1 |
| 11-2635374 | Samaritan Daytop Village Inc | NY | F220 | 2024 | $338,879,486 | $283,051,610 | 2,474 | 1 | 0 |
| 52-0591684 | Sheppard Pratt Health System Inc | MD | F310 | 2024 | $319,635,353 | $3,445,607 | 3,241 | 2 | 0 |
| 21-0672770 | Bancroft A New Jersey Nonprofit C... | NJ | P20 | 2024 | $266,495,785 | $28,920,261 | 4,097 | 2 | 0 |
| 04-2526357 | Justice Resource Institute Inc | MA | I40 | 2024 | $266,455,588 | $217,356,150 | 3,400 | 19 | 0 |
| 43-1081715 | Burrell Inc | MO | - | 2024 | $242,630,658 | $15,356,998 | 2,775 | 1 | 0 |
| 38-1368360 | Pine Rest Christian Mental Health... | MI | F310 | 2024 | $230,823,787 | $1,177,555 | 2,712 | 1 | 0 |
| 59-1865751 | Citrus Health Network Inc | FL | - | 2024 | $230,561,637 | $176,968,793 | 1,487 | 1 | 0 |
| 41-0682405 | Hazelden Betty Ford Foundation | MN | F200 | 2024 | $228,065,016 | $541,928 | 1,848 | 1 | 0 |
| 13-5564937 | Jewish Board Of Family & Children... | NY | P400 | 2024 | $219,550,587 | $70,939,135 | 2,379 | 1 | 0 |
| 13-1860451 | Rising Ground Inc | NY | P20 | 2024 | $207,753,642 | $305,362 | 2,942 | 1 | 0 |
| 59-2551416 | Eckerd Youth Alternatives Inc | FL | P30 | 2024 | $194,732,718 | $135,666,024 | 3,270 | 26 | 1 |
| 94-2971761 | Seneca Family Of Agencies | CA | - | 2024 | $193,096,945 | $162,748,944 | 1,818 | 4 | 0 |

## Top Compensated Executives

Compensation rows come from each organization's most recent parsed Form 990 XML filing (Part VII merged with Schedule J without double-counting). In hospital-affiliated subsidiaries, senior system executives are often paid by a related parent entity (`reportable_comp_related`) while reporting $0 directly from the filing subsidiary (`reportable_comp_org`).

### Top 15 Compensated Individuals Overall (Latest XML Filing per EIN)

| Person | Title | Organization | EIN | Tax Year | Org Comp | Related Org Comp | Other Comp | Total Comp |
| --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Chuck V Robb | ASSISTANT SECRETARY | St Lukes Hospital Of Kansas City | 44-0545297 | 2023 | $0 | $7,758,929 | $53,354 | $7,812,283 |
| GERALD P GALLAGHER | SYSTEM PRESIDENT & CEO | Naperville Psychiatric Ventures | 36-3965251 | 2025 | $0 | $2,930,917 | $2,020,433 | $4,951,350 |
| DAVID MORALES MD | DIV. DIR, CARDIOLOGY | Childrens Hospital Medical Ce... | 31-0833936 | 2024 | $2,968,640 | $0 | $401,715 | $3,370,355 |
| STEVE DAVIS MD | PRESIDENT & CEO | Childrens Hospital Medical Ce... | 31-0833936 | 2024 | $2,737,353 | $0 | $77,497 | $2,814,850 |
| Timothy Pehrson | Director & President/CEO | Integris Rural Health Inc | 73-1444504 | 2023 | $0 | $2,426,478 | $240,122 | $2,666,600 |
| SEAN O'GRADY | TRUSTEE | Naperville Psychiatric Ventures | 36-3965251 | 2025 | $0 | $1,489,551 | $762,599 | $2,252,150 |
| Paula Baker MS | President and CEO, Freeman... | Ozark Center | 43-0821959 | 2024 | $0 | $2,074,770 | $40,985 | $2,115,755 |
| Todd Zimprich MD | Neurology | Avera Mckennan | 46-0224743 | 2023 | $2,050,262 | $0 | $52,240 | $2,102,502 |
| DANIEL VON ALLMEN MD | SURGEON-IN-CHIEF (THROUGH 6... | Childrens Hospital Medical Ce... | 31-0833936 | 2024 | $1,878,397 | $0 | $66,998 | $1,945,395 |
| DOUGLAS D WELDAY | SYSTEM TREASURER AND CFO | Naperville Psychiatric Ventures | 36-3965251 | 2025 | $0 | $1,555,519 | $355,477 | $1,910,996 |
| Geoffrey Haft MD | Orthopedics/Surgery | Avera Mckennan | 46-0224743 | 2023 | $1,790,622 | $0 | $57,633 | $1,848,255 |
| ALBERT SENELLA | PRESIDENT/CEO | Tarzana Treatment Centers Inc | 94-2219349 | 2023 | $1,842,868 | $0 | $0 | $1,842,868 |
| Kevin Dinnin | Chairman of the Board | Bcfs Health And Human Services | 74-1260710 | 2024 | $0 | $1,744,771 | $81,657 | $1,826,428 |
| PATRICK W LAWLER | CHIEF EXECUTIVE OFFICER | Youth Villages Inc | 58-1716970 | 2025 | $1,713,241 | $0 | $48,208 | $1,761,449 |
| AUDREY B GRAHAM MD | DIRECTOR MEDICAL | Centra Health Inc | 54-0715569 | 2025 | $1,700,399 | $0 | $56,043 | $1,756,442 |

### Top 15 Executives Paid Directly by Youth-Care and Behavioral Nonprofits

| Person | Title | Organization | State | EIN | Tax Year | Org Comp | Related Org Comp | Other Comp | Total Comp |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| ALBERT SENELLA | PRESIDENT/CEO | Tarzana Treatment Centers Inc | CA | 94-2219349 | 2023 | $1,842,868 | $0 | $0 | $1,842,868 |
| PATRICK W LAWLER | CHIEF EXECUTIVE OFFICER | Youth Villages Inc | TN | 58-1716970 | 2025 | $1,713,241 | $0 | $48,208 | $1,761,449 |
| HARSH TRIVEDI MD MBA | PRESIDENT & CEO | Sheppard Pratt Health System Inc | MD | 52-0591684 | 2023 | $1,534,067 | $0 | $52,957 | $1,587,024 |
| Ryan D Smith | Member | Childrens Home Of Reading | PA | 23-1352080 | 2023 | $19,141 | $1,365,944 | $20,114 | $1,405,199 |
| Charles Cahn III | Head of School | Suffield Academy | CT | 06-0678539 | 2023 | $1,310,375 | $0 | $0 | $1,310,375 |
| DR GARY L JONES SEE SCH J | CHIEF EXECUTIVE OFFICER | Youth For Tomorrow New Life C... | VA | 52-1342268 | 2024 | $970,087 | $0 | $218,606 | $1,188,693 |
| ANSELMO VILLARREAL | PRESIDENT AND CHIEF EXECUTI... | Southwest Key Programs Inc | TX | 74-2481167 | 2024 | $1,124,485 | $0 | $42,256 | $1,166,741 |
| ROY LEITSTEIN 72023-12024 | CHIEF EXECUTIVE OFFICER | Legacy Treatment Services Inc | NJ | 21-0638161 | 2023 | $828,462 | $0 | $155,579 | $984,041 |
| SILVIA CADENA | CHIEF FINANCIAL OFFICER | Tarzana Treatment Centers Inc | CA | 94-2219349 | 2023 | $967,097 | $0 | $0 | $967,097 |
| HUGH A GREGORY | CHIEF FINANCIAL OFFICER | Youth Villages Inc | TN | 58-1716970 | 2025 | $841,320 | $0 | $56,267 | $897,587 |
| L DAVID DENNIS | PRESIDENT & CEO (THRU 6/30/25) | Eckerd Youth Alternatives Inc | FL | 59-2551416 | 2024 | $848,528 | $0 | $43,034 | $891,562 |
| BUFF WILLIAMS | PRESIDENT | Cinnamon Hills Youth Crisis C... | UT | 87-0573781 | 2025 | $855,881 | $0 | $22,786 | $878,667 |
| FELICIA WILKS | HEAD OF SCHOOL | Spence School | NY | 13-1635286 | 2023 | $759,003 | $0 | $112,922 | $871,925 |
| Carl E Clark | Chair, President and CEO | Devereux Foundation | PA | 23-1390618 | 2024 | $773,261 | $0 | $98,001 | $871,262 |
| WILLIAM DEVITA | EXECUTIVE DIRECTOR | Rehabilitation Support Servic... | NY | 14-1609149 | 2025 | $792,979 | $0 | $48,159 | $841,138 |

## Multi-Facility Authorized Officials in NPPES

Across matched NPPES records, 2,088 distinct named authorized officials appear on at least one matched facility. Of those, 434 officials sign NPI records across two or more matched facilities, and 15 appear across ten or more facilities. This field links corporate chains operating under separate LLCs or state DBAs, including Universal Health Services (Steve Filton), Embark Behavioral Health (Keith Thompson), Acadia Healthcare (Brian Farley), Sequel/Vivant-affiliated programs (Sharnell Spencer), and Rite of Passage (Rusty Alexander).

| Authorized Official | Sample Title | Sample Legal Entity | Matched Facilities | Matched NPIs | Total NPIs in DB | States | Death Facilities | Documented Deaths |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| STEVE FILTON | CFO SR VP | ABS LINCS SC INC | 75 | 100 | 128 | 25 | 7 | 9 |
| KEITH THOMPSON | Chief Legal & Development... | CA YA SERVICES LLC | 41 | 42 | 74 | 7 | 1 | 1 |
| RONALD HUNTER | CEO | CSI SOLUTIONS TX , LLC | 26 | 3 | 3 | 4 | 2 | 2 |
| BRIAN FARLEY | EVP & General Counsel | ACADIANA ADDICTION CENTER, LLC | 25 | 36 | 72 | 14 | 3 | 3 |
| SHARNELL SPENCER | Credentialing Manager | CHANGE ACADEMY AT LAKE OF T... | 23 | 35 | 44 | 9 | 2 | 2 |
| DAVID DENNIS | CFO | ECKERD YOUTH ALTERNATIVES,... | 18 | 1 | 2 | 2 | 1 | 1 |
| BRYAN BOWEN | COO | MUIR WOOD LLC | 17 | 17 | 18 | 1 | 0 | 0 |
| ANGIE WIECHERT | Controller | VICTOR TREATMENT CENTERS, INC. | 16 | 17 | 20 | 1 | 0 | 0 |
| RUSTY ALEXANDER | Business Managing Director | RITE OF PASSAGE | 15 | 18 | 19 | 7 | 2 | 6 |
| MARANDA FIGULI | Credentialing Manager | CARE YOUTH CORPORATION | 14 | 17 | 20 | 10 | 0 | 0 |
| EDDY LAI | CFO | EVOLVE GROWTH INITIATIVES LLC | 13 | 13 | 24 | 1 | 0 | 0 |
| MAGDALEN GUSTILO | AVP, Payer Relations & St... | DISCOVERY PRACTICE MANAGEME... | 12 | 16 | 102 | 7 | 0 | 0 |
| PATSY CAMP | EXECUTIVE DIRECTOR | MIRACLE HOUSE INC | 12 | 8 | 8 | 1 | 0 | 0 |
| PAUL DANN | Executive Director | NFI NORTH, INC | 11 | 11 | 12 | 2 | 0 | 0 |
| VALERIE CURLEY | Research Coordinator | QUALITY GROUP HOMES, INC. | 10 | 10 | 10 | 1 | 0 | 0 |
| PATRICK LAWLER | CEO | YOUTH VILLAGES, INC | 9 | 6 | 6 | 2 | 1 | 1 |
| JENNIFER THOMPSON | Executive Administrator | PARADISE OAKS YOUTH SERVICES | 9 | 11 | 12 | 1 | 0 | 0 |
| DRENDA TIGNER | CEO | PRESBYTERIAN HOSPITALITY HOUSE | 8 | 11 | 11 | 1 | 0 | 0 |
| MARY RODENBERG-ROBERTS | Chief Regulatory Officer... | CENTER FOR COMPREHENSIVE SE... | 8 | 13 | 91 | 1 | 0 | 0 |
| NANCEY CARTER | Behav Health Compliance D... | RITE OF PASSAGE ADOLESCENT... | 8 | 8 | 12 | 4 | 0 | 0 |

## Schedule R Related-Entity Clusters and Intercompany Flows

Form 990 Schedule R discloses disregarded LLCs, related tax-exempt organizations, partnerships, related corporations or trusts, and intercompany transactions (`PartV_Transaction`). Across all parsed XML returns, the database holds 5,978 Schedule R rows.

| Schedule R Part | Rows | Distinct Filing EINs |
| --- | ---: | ---: |
| `PartII_TaxExemptOrg` | 2,762 | 269 |
| `PartV_Transaction` | 1,717 | 224 |
| `PartIII_Partnership` | 602 | 46 |
| `PartIV_CorpOrTrust` | 530 | 62 |
| `PartI_DisregardedEntity` | 367 | 63 |

### Largest Related-Entity Networks (Latest XML Filing per EIN)

| EIN | Filing Organization | Tax Year | Distinct Related Entities | Disregarded LLCs | Tax-Exempt Orgs | Partnerships | Corps or Trusts | Matched Facilities |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 84-0405260 | Mount St Vincent Home Inc | 2025 | 83 | 0 | 27 | 44 | 12 | 1 |
| 86-0103282 | Florence Crittenton Services Of A... | 2024 | 80 | 0 | 20 | 50 | 10 | 1 |
| 43-1776109 | Ssm Depaul Health Center Foundation | 2016 | 77 | 0 | 42 | 13 | 22 | 1 |
| 86-0390583 | La Paloma Family Services Inc | 2024 | 49 | 0 | 18 | 14 | 17 | 6 |
| 52-0591538 | Associated Catholic Charities Inc | 2024 | 39 | 0 | 29 | 5 | 5 | 1 |
| 59-1371752 | Baycare Behavioral Health Inc | 2025 | 38 | 0 | 30 | 4 | 4 | 1 |
| 36-3965251 | Naperville Psychiatric Ventures | 2025 | 38 | 0 | 18 | 8 | 12 | 1 |
| 46-0224743 | Avera Mckennan | 2023 | 37 | 4 | 16 | 9 | 8 | 1 |
| 27-0327352 | Granite Pathways | 2024 | 36 | 0 | 35 | 1 | 0 | 1 |
| 44-0545297 | St Lukes Hospital Of Kansas City | 2023 | 33 | 1 | 20 | 8 | 4 | 1 |
| 23-2911839 | Chor Youth & Family Services Inc | 2024 | 32 | 0 | 28 | 1 | 3 | 3 |
| 43-1821599 | Covenant House Missouri | 2023 | 32 | 0 | 30 | 2 | 0 | 1 |
| 61-0461729 | Holly Hill Childrens Home Inc | 2024 | 32 | 0 | 28 | 1 | 3 | 1 |
| 95-2480624 | Trinity Youth Services | 2024 | 32 | 0 | 28 | 1 | 3 | 3 |
| 21-0638161 | Legacy Treatment Services Inc | 2023 | 29 | 1 | 27 | 1 | 0 | 1 |

### Cross-EIN Clusters Within Matched Organizations

Joining `irs990_schedule_r.related_ein` back to `irs990_orgs.ein` identifies 16 connected clusters linking 36 matched nonprofits that file separate Form 990 returns under common control or affiliation.

| Cluster Size | Linked Matched Organizations (EIN, Name, State) |
| ---: | --- |
| 4 | 23-1352080 Childrens Home Of Reading (PA); 23-2911839 Chor Youth & Family Services Inc (PA); 61-0461729 Holly Hill Childrens Home Inc (KY); 95-2480624 Trinity Youth Services (CA) |
| 4 | 23-1390618 Devereux Foundation (PA); 74-2277635 Devereux Cleo Wallace Foundation (PA); 84-0406820 Devereux Cleo Wallace (CO); 87-3801572 Abh Pennsylvania Childrens Services Inc (PA) |
| 2 | 23-7102643 Concho Valley Home For Girls Inc (TX); 75-0954831 West Texas Boys Ranch (TX) |
| 2 | 23-7170997 Adelphoi Usa Inc (PA); 25-1441744 Adelphoi Village Inc (PA) |
| 2 | 35-0883520 Whites Residential And Family Service... (IN); 84-3803269 Compass Rose Academy (IN) |
| 2 | 36-4421249 Childrens Home Association Of Illinois (IL); 37-0801991 Youth Farm Inc (IL) |
| 2 | 38-3757541 All Church Home For Children Foundation (TX); 75-0818140 Ach Child And Family Services (TX) |
| 2 | 39-1311448 Northwest Passage Limited (WI); 99-4857049 Northwest Passage Services Inc (WI) |
| 2 | 43-0697046 Missouri Baptist Childrens Home (MO); 43-1948009 Mbch Children And Family Ministries (MO) |
| 2 | 43-1689138 Cornerstones Of Care (MO); 44-0546277 Spofford (MO) |
| 2 | 73-0738716 Integris Mental Health Inc (OK); 73-1444504 Integris Rural Health Inc (OK) |
| 2 | 74-1323914 Medina Childrens Home (TX); 75-0904045 Boles Childrens Home Inc (TX) |
| 2 | 74-2189925 Miracle Farm Inc (TX); 74-3021647 Texas Baptist Childrens Home Inc (TX) |
| 2 | 93-0579649 Inn Home For Boys (OR); 93-0591772 Parrott Creek Child And Family Services (OR) |
| 2 | 94-2264395 Victor Treatment Centers Inc (CA); 95-1661683 Rosemary Children's Services (CA) |
| 2 | 95-1506150 Haynes Family Of Programs (CA); 95-1660346 David And Margaret Home Inc (CA) |

### Top Schedule R Part V Intercompany Transaction Totals (Latest Filing)

| EIN | Filing Organization | Tax Year | Transaction Rows | Reported Total |
| --- | --- | ---: | ---: | ---: |
| 31-0833936 | Childrens Hospital Medical Center | 2024 | 4 | $261,415,404 |
| 58-1716970 | Youth Villages Inc | 2025 | 3 | $228,057,293 |
| 25-0965460 | Pressley Ridge | 2024 | 12 | $64,292,017 |
| 54-0715569 | Centra Health Inc | 2025 | 11 | $50,275,174 |
| 39-1139101 | Rogers Memorial Hospital Incorporated | 2025 | 7 | $40,341,794 |
| 75-0808768 | Cal Farleys Boys Ranch | 2024 | 5 | $39,408,446 |
| 23-2654908 | Kidspeace National Centers Inc | 2024 | 3 | $36,828,193 |
| 52-0591684 | Sheppard Pratt Health System Inc | 2023 | 22 | $30,127,937 |
| 44-0545297 | St Lukes Hospital Of Kansas City | 2023 | 14 | $29,961,220 |
| 71-0236906 | United Methodist Childrens Home Inc | 2024 | 9 | $23,976,716 |

## Schedule L Insider Transactions and Loans

Form 990 Schedule L reports excess benefit transactions, loans to or from interested persons, grants to interested persons, and business transactions involving officers, directors, or 35%-controlled entities. Parsed XML returns contain 956 Schedule L rows.

| Schedule L Part | Rows | Distinct Filing EINs |
| --- | ---: | ---: |
| `PartIV_BusinessTxn` | 688 | 144 |
| `PartII_Loans` | 262 | 84 |
| `PartIII_Grants` | 6 | 2 |

### Largest Schedule L Disclosures (Latest Filing per EIN)

| EIN | Organization | Tax Year | Part | Counterparty | Relationship | Purpose | Reported Amount |
| --- | --- | ---: | --- | --- | --- | --- | ---: |
| 35-0868123 | Lutheran Child & Family Ser... | 2025 | `PartIV_BusinessTxn` | SEE PART V | SEE PART V | SEE PART V | $18,362,363 |
| 81-0538434 | Summit Ranch Inc | 2021 | `PartII_Loans` | Mark Hostetter | Officer | Line of Credit | $13,405,000 |
| 02-0244216 | Spaulding Academy & Family... | 2024 | `PartIV_BusinessTxn` | FRANKLIN SAVINGS BANK | A TRUSTEE OF THE ORGANIZATION... | FRANKLIN SAVINGS BANK WAS THE P... | $9,000,000 |
| 75-0808768 | Cal Farleys Boys Ranch | 2024 | `PartIV_BusinessTxn` | AS GENERAL CONTRACTORS | 35% CONTROLLED ENTITY OF A PE... | CONSTRUCTION AND REMODELS OF BU... | $5,703,219 |
| 41-0682405 | Hazelden Betty Ford Foundation | 2025 | `PartIV_BusinessTxn` | RECOVERY PARTNERS PC | 100% OWNED BY A KEY EMPLOYEE... | REIMBURSABLE PROFESSIONAL FEES:... | $5,463,400 |
| 27-1672159 | Kvc Hospitals Inc | 2023 | `PartIV_BusinessTxn` | VIASHAL ADMA MD PA | DIRECTOR OF KVC HOSPITALS, IN... | COMPENSATED FOR SERVICES AS MED... | $4,100,626 |
| 56-0547460 | Thompson Child & Family Focus | 2024 | `PartII_Loans` | WILLIAM JONES | PRES/CEO | FUND LIFE INSURANCE PREMIUM PER... | $3,252,289 |
| 04-3810847 | Houston Serenity Place Inc | 2023 | `PartII_Loans` | Serene Place Crocktt | Officer CO | Capital | $2,330,856 |
| 86-1014335 | New Horizon Youth Homes Inc | 2024 | `PartII_Loans` | THOMAS GRANADO | EXECUTIVE DIRECTOR | REAL ESTATE PURCHASE | $2,100,000 |
| 59-1935485 | The Childrens Place At Home... | 2024 | `PartIV_BusinessTxn` | Rex Kirby | Board Member | Contractor for construction for... | $1,951,926 |
| 59-1935485 | The Childrens Place At Home... | 2024 | `PartIV_BusinessTxn` | Bjarne E Borg | Board Member | Contractor for construction for... | $1,951,926 |
| 23-6399542 | Melmark Inc | 2023 | `PartII_Loans` | RITA M GARDNER MPH LABA... | PRESIDENT/CEO | BUY LIFE INSURANCE POLICY | $1,800,000 |

## Linkage Methodology and Data Quality Notes

1. **For-profit vs nonprofit coverage.** Publicly traded and private-equity-backed youth residential chains (Universal Health Services, Acadia Healthcare, Rite of Passage, Embark Behavioral Health, Sequel-affiliated LLCs) hold active CMS NPIs but do not file IRS Form 990. That structural split accounts for most of the 1,419 facilities matched only in NPPES on the federal side.
2. **Practice-location and suite guards.** In `facility_nppes_matches` and `facility_license_matches`, state and city matching runs against physical practice or licensed site addresses, excluding mailing addresses so out-of-state headquarters do not leak across state lines. Explicit suite or unit mismatches and zero-overlap multi-tenant commercial collisions are rejected.
3. **Cross-city fuzzy and LLC guards.** Diff-city `fuzzy_high` matches require at least two distinctive tokens and high full-name similarity (`>= 0.80`), blocking single-token county or generic-phrase collisions. In `facility_990_matches`, cross-city LLC queries cannot match non-LLC nonprofits, and `nppes_legal_name` ingestion skips diff-city fuzzy matches and multi-tenant zero-overlap names. Single-facility investigative profiles should still confirm corporate succession and DBA history against state licensing records.
4. **Historical closures and non-medical programs.** Among the 923 closed facilities, 399 (43.23%) link to at least one federal or state record, compared to 2,713 of 4,070 open facilities (66.66%). Unlicensed boarding schools, wilderness programs that did not bill insurers under NPI-2, and sites closed outside state rolling retention windows account for most unmatched rows. Ready-to-file public records requests in `records_requests/` target those historical gaps.
