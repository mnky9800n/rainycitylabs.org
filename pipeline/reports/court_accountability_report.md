# Court Accountability and Federal Exclusion Audit

This report tests how often documented abuse, neglect, and student deaths inside US youth residential facilities lead to criminal prosecution, civil litigation, or federal healthcare exclusion. Every figure comes directly from read-only queries against `data/rainy_city_labs.sqlite` (5,171 facilities, 206 death facilities with 261 documented student deaths, 84,650 state inspection citations including 27,828 severe citations, 9,570 severe citations linked to 920 severely cited facilities out of 1,168 citation-matched facilities) joined against `data/courts/court_cases.jsonl`, `data/courts/oig_exclusions.jsonl`, and `data/courts/summary.json`, incorporating an authenticated CourtListener REST API v4 sweep across PACER/RECAP federal dockets (`type=r`) and federal and state appellate opinions (`type=o`).

## Core Answer

Across 5,171 facilities, 26 unique facilities (0.50%) have any verified criminal prosecution in accessible federal, RECAP, appellate, Department of Justice, Kids Over Profits, or documented county death records (28 criminal cases total, including 1 operator-level federal prosecution at an unlinked Southwest Key branch). Federal prosecutors filed 10 criminal cases touching 9 unique facilities, and state or county prosecutors filed 18 criminal cases touching 18 unique facilities (Miami-Dade Regional Juvenile Detention Center appears in both federal and state counts for two separate student deaths).

Across the 920 matched facilities holding 9,570 linked severe-harm citations (out of 27,828 statewide severe citations across 29 states), only 1 facility (0.11%) has a verified criminal case in these records (Highland Detention at Shuman Center in Pittsburgh, Pennsylvania, where a former youth care worker received probation in 2015 for a federal misdemeanor under 18 U.S.C. 242). The authenticated CourtListener RECAP and appellate opinion sweep uncovered 19 additional severely cited facilities facing civil abuse, medical malpractice, or False Claims Act lawsuits (bringing civil litigation among severely cited facilities from 10 to 29, including 124-citation death facility HMIH Cedar Crest, LLC in Texas), while turning up zero additional criminal prosecutions across all 920 severely cited facilities. Among the 25 most severely cited facilities in the database (holding 58 to 252 severe citations each, totaling 2,217 severe citations), 1 has a civil appellate case (`HMIH Cedar Crest, LLC`), 0 have a criminal case, and 0 have a federal exclusion.

Across the 206 facilities with documented student deaths (261 deaths), 4 facilities (1.94%) show a criminal prosecution inside automated federal APIs (RECAP, DOJ, appellate opinions) and the Kids Over Profits lawsuits database, and only 1 of those 4 (Miami-Dade Regional Juvenile Detention Center, federal docket `1:18-cr-20337`) involved a federal criminal prosecution directly for a student's death. Adding 15 verified county and state criminal prosecutions documented in `facilities.death_notes_json` and public county/appellate records (including the Louisiana Second Circuit opinion `State v. Kelton Greenard` for Hope Youth Ranch) brings the total to 18 of 206 death facilities (8.74%), of which 14 facilities (6.80%, covering 15 of 261 deaths) faced criminal charges directly tied to a student death. Even within those 14 death-related prosecutions, charges were dismissed or ended in acquittal at 4 facilities, and several remaining cases ended in misdemeanor pleas, probation, diversion, or reversed homicide convictions on appeal.

Federal Medicare and Medicaid exclusion under the HHS OIG List of Excluded Individuals and Entities (LEIE, 84,316 active rows as of December 10, 2026) shows zero exclusions for patient abuse or neglect. Zero of the 3,704 matched facility NPIs, zero of the 5,171 facility business names, and zero of the 2,088 matched NPPES authorized officials carry a mandatory `1128(a)(2)` patient abuse or neglect exclusion. Two matched authorized officials carry `1128(a)(1)` healthcare fraud exclusions (Duan Edward Hanks, former director of Added Incentive at the address of Prairie Harbor RTC in Wallis, Texas, and Hung Vu Do, MD, Chief Physician and Surgeon at Ventura Youth Correctional Facility in Camarillo, California), and both remain un-reinstated.

## Accountability Summary by Category

| Metric | Facilities | Share of Segment | Verified Cases or Exclusions |
| --- | ---: | ---: | ---: |
| All database facilities | 5,171 | 100.00% | 360 court cases, 2 linked OIG exclusions |
| Facilities with any verified court case | 168 | 3.25% | 360 (258 facility-linked, 102 operator-level) |
| Facilities with any verified criminal case | 26 | 0.50% | 28 (10 federal, 18 state/county) |
| Facilities with criminal case in automated APIs and KOP only | 12 | 0.23% | 13 (10 federal, 3 state) |
| Facilities with civil abuse or wrongful death case | 146 | 2.82% | 302 civil abuse, wrongful death, malpractice, or CRIPA cases |
| Facilities with civil fraud or FCA case | 6 | 0.12% | 30 (6 facility-linked, 24 operator-level) |
| Facilities with linked HHS OIG LEIE exclusion (any code) | 2 | 0.04% | 2 (`1128a1` fraud convictions of authorized officials) |
| Facilities with HHS OIG `1128(a)(2)` patient abuse exclusion | 0 | 0.00% | 0 across 5,171 facilities and 22,982 youth-RTC NPIs |

### Severe Citations and Death Facilities Overlap

| High-Risk Cohort | Cohort Size | Any Court Case | Civil Cases | Any Criminal Case | Federal Criminal | Death-Related Criminal | Linked OIG LEIE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Facilities with documented student deaths | 206 | 60 (29.13%) | 50 (24.27%) | 18 (8.74%) | 3 (1.46%) | 14 (6.80%) | 0 (0.00%) |
| Matched facilities with severe citations | 920 | 30 (3.26%) | 29 (3.15%) | 1 (0.11%) | 1 (0.11%) | 0 (0.00%) | 0 (0.00%) |
| Matched facilities with any citation | 1,168 | 35 (3.00%) | 34 (2.91%) | 1 (0.09%) | 1 (0.09%) | 0 (0.00%) | 0 (0.00%) |
| Top 25 most severely cited facilities (58 to 252 severe) | 25 | 1 (4.00%) | 1 (4.00%) | 0 (0.00%) | 0 (0.00%) | 0 (0.00%) | 0 (0.00%) |

Note that facilities can hold both civil and criminal cases, so civil and criminal columns overlap (8 death facilities hold both a criminal filing and at least one civil lawsuit).

### Impact of Authenticated CourtListener v4 RECAP and Opinion Sweep

| Metric | Pre-CourtListener Baseline | Post-CourtListener Authenticated Sweep | Change |
| --- | ---: | ---: | ---: |
| Total verified court cases | 313 | 360 | +47 net (+92 CourtListener v4 cases; replaced 44 caption-only GovInfo cases and removed 3 employment/lease records) |
| Unique facilities with any court case | 147 | 168 | +21 facilities |
| Severe-cited facilities with civil lawsuit | 10 | 29 | +19 facilities |
| Severe-cited facilities with criminal case | 1 | 1 | +0 (confirmed zero additional criminal cases in RECAP/appellate search) |
| Death facilities with civil lawsuit | 43 | 50 | +7 facilities |
| Death facilities with criminal case | 18 | 18 | +0 (confirmed exact docket `1:18-cr-20337` and LA 2nd Cir. opinion for Hope Youth Ranch) |
| Verified civil FCA and fraud cases | 9 | 30 | +21 federal qui tam FCA and appellate fraud actions |

## Criminal Prosecutions vs Civil Suits vs Regulatory Exclusions

Public records across federal dockets, appellate opinions, DOJ announcements, and OIG exclusions confirm a sharp structural divide across three legal mechanisms.

1. **Criminal prosecutions (28 verified cases across 26 facilities, plus 1 unlinked Southwest Key branch).** Criminal charges are rare and overwhelmingly target frontline direct-care workers, guards, nurses, or single-campus founders. Corporate parent executives at national chains almost never face criminal indictment for abuse or deaths inside their facilities. Across 10 federal criminal cases, 7 occurred at publicly run juvenile detention centers (under 18 U.S.C. 242 color-of-law jurisdiction or contraband bribery statutes), 1 involved a federally contracted unaccompanied-minor shelter (Southwest Key), and only 2 targeted private youth residential facilities (Paul Geer at Family Foundation School for interstate sex crimes and Randall MacKendrick, former CEO of UHS-owned Fox Run Center, arrested in October 2026 on federal child pornography and enticement charges).
2. **Civil lawsuits and False Claims Act settlements (332 verified cases, comprising 302 abuse/wrongful death/malpractice/CRIPA cases and 30 fraud/FCA cases).** Private families and survivors bring nearly all abuse accountability through civil tort, wrongful death, medical malpractice, civil rights, and civil RICO lawsuits (50 of 206 death facilities have civil suits, compared with 14 death-related criminal prosecutions). Notable cases surfaced by the authenticated CourtListener sweep include `Loebach v. Diamond Ranch Academy` (`2:16-cv-00252`, D. Utah, medical malpractice following the 2013 suicide of M. Loebach), `Mann v. Trails Carolina, LLC` (`1:23-cv-00020`, W.D.N.C.), `HMIH Cedar Crest, LLC v. Buentello` (`03-20-00377-CV`, Tex. App. 2022, involving the third most severely cited facility in the database), `Texas Laurel Ridge Hospital d/b/a Laurel Ridge Treatment Center v. Jane Doe` (`04-24-00645-CV`, Tex. App. 2025, 3 documented deaths), and `The National Deaf Academy, LLC v. Townes` (`SC16-1587`, Fla. 2018). When the federal government enforces against large private operators, it relies overwhelmingly on civil False Claims Act (FCA) litigation and settlements over Medicaid billing, including 16 FCA cases involving Universal Health Services (spanning the landmark 2016 US Supreme Court decision `Universal Health Services, Inc. v. United States ex rel. Escobar`, 11 federal qui tam RECAP dockets, and the $122 million DOJ settlement in 2020), 4 FCA/fraud actions against Acadia Healthcare ($19.85 million DOJ settlement in 2024 plus 3 qui tam/appellate actions), the $7.75 million Devereux Foundation PRTF settlement in December 2026, and facility-level qui tam FCA dockets against `Millcreek Community Hospital PRTF` (`1:19-cv-00059`, W.D. Pa.), `Hallmark Youthcare - Richmond` (`3:19-cv-00009`, E.D. Va.), `Harborcreek Youth Services` (`1:20-cv-00070`, W.D. Pa.), and `Intermountain Centers for Human Development` (`4:26-cv-00233`, D. Ariz.).
3. **Federal HHS OIG LEIE exclusions (2 linked authorized officials, 0 facilities, 0 patient abuse exclusions).** Mandatory exclusion under 42 U.S.C. 1320a-7(a)(2) bars providers convicted of patient abuse or neglect from federal healthcare programs. In the December 2026 LEIE snapshot (84,316 rows, including 8,134 `1128(a)(2)` exclusions nationwide), zero youth residential facilities, zero matched NPIs, and zero matched authorized officials appear under `1128(a)(2)`. Both verified official exclusions stem from `1128(a)(1)` healthcare fraud convictions. Across the broader 22,982-record youth-RTC NPPES taxonomy universe (unlinked to the 5,171 KOP map facilities), 10 NPIs appear on LEIE (9 under `1128(a)(1)` fraud and 1 under `1128(b)(8)` control by a sanctioned individual, with zero under `1128(a)(2)`).

## Verified Federal Criminal Prosecutions

| Facility (ID) | State | Deaths | Filed | Case Name | Core Allegation and Outcome | Source |
| --- | --- | ---: | --- | --- | --- | --- |
| Fox Run Center for Children and Adolescents (13227) | OH | 0 | 2026-10-26 | United States v. Randall J. MacKendrick | Former CEO of UHS-operated Belmont County child/adolescent RTC arrested on federal child pornography and minor coercion/enticement charges. | [USAO S.D. Ohio](https://www.justice.gov/usao-sdoh/pr/federal-agents-arrest-former-ceo-child-adolescent-residential-treatment-center-federal) |
| Crossroads Juvenile Center (12049) | NY | 1 | 2024-06-26 | United States v. Da'Vante Bolton et al. | Five NYC ACS Youth Development Specialists charged with Travel Act bribery for smuggling weapons and drugs; four pleaded guilty Oct 2024 (unrelated to 2026 death). | [USAO E.D.N.Y.](https://www.justice.gov/usao-edny/pr/four-employees-juvenile-detention-center-plead-guilty-taking-bribes) |
| Family Foundation School (12050) | NY | 1 | 2024-04-03 | United States v. Paul Geer (`3:24-cr-00170`) | Choir teacher convicted of 6 federal counts of enticing and transporting minors for sexual abuse; sentenced Sept 2025 to 27 years in federal prison. | [CourtListener](https://www.courtlistener.com/docket/68408985/united-states-v-geer/) |
| Horizon Juvenile Center (12068) | NY | 0 | 2023-07-26 | United States v. Daquan Seymour and Rashawn Walker (`1:23-cr-00373`) | Two supervisors charged over beating a 16-year-old resident and filing a false report; Seymour pleaded guilty Nov 2024. | [USAO S.D.N.Y.](https://www.justice.gov/usao-sdny/pr/bronx-juvenile-detention-center-supervisor-pleads-guilty-connection-beating-16-year) |
| Green Hill School (12948) | WA | 0 | 2021-03-04 | United States v. Former Green Hill School Guard | Former guard indicted and pleaded guilty July 2021 to federal extortion under color of official right for taking bribes to smuggle contraband. | [USAO W.D. Wash.](https://www.justice.gov/usao-wdwa/pr/former-juvenile-facility-guard-pleads-guilty-scheme-smuggle-contraband-residence-young) |
| Southwest Key Casa Kokopelli (operator-level) | AZ | 0 | 2018-09-10 | United States v. Levian D. Pacheco | Youth care worker convicted by federal jury on 10 counts of sexual abuse/abusive sexual contact with wards; sentenced Jan 2019 to 19 years prison. | [USAO D. Ariz.](https://www.justice.gov/usao-az/pr/youth-care-worker-sentenced-19-years-prison-sexually-abusing-unaccompanied-minors) |
| Miami Dade Regional Juvenile Detention Center (11199) | FL | 2 | 2018-04-30 | United States v. Antwan Lenard Johnson (`1:18-cr-20337`) | Detention officer federally indicted for 18 U.S.C. 242 civil rights offenses resulting in the 2015 beating death of 17-year-old Elord Revolte. | [USAO S.D. Fla.](https://www.justice.gov/usao-sdfl/pr/miami-dade-juvenile-detention-officer-charged-civil-rights-offenses-role-inmate-s) |
| Leflore County Juvenile Justice Center (13948) | MS | 0 | 2018-03-07 | United States v. Edward Gibson and Dianne Williams | Officer and supervisor pleaded guilty May 2018 to federal civil rights assault and cover-up involving juvenile detainees. | [DOJ OPA](https://www.justice.gov/archives/opa/pr/former-mississippi-detention-officers-plead-guilty-juvenile-assault-and-cover) |
| White River Juvenile Detention Center (11556) | AR | 0 | 2017-04-26 | United States v. Peggy Kendrick et al. | Five detention officers and supervisors indicted for conspiracy to assault juvenile detainees and obstruction; Captain Kendrick and two officers sentenced to federal prison in 2019. | [DOJ OPA](https://www.justice.gov/archives/opa/pr/former-captain-arkansas-juvenile-detention-center-sentenced-prison-conspiracy-assault) |
| Highland Detention at Shuman Center (11619) | PA | 0 | 2015-05-21 | United States v. Shuman Center Youth Care Worker | Former youth care worker sentenced to 1 year probation on federal misdemeanor deprivation of civil rights under color of law (only matched facility with severe inspection citations). | [USAO W.D. Pa.](https://www.justice.gov/usao-wdpa/pr/shuman-center-youth-care-worker-sentenced-probation-federal-misdemeanor) |

## Verified State and County Criminal Prosecutions

| Facility (ID) | State | Deaths | Filed | Case Name | Death Tied | Outcome | Source |
| --- | --- | ---: | --- | --- | --- | --- | --- |
| Dalton Regional Youth Detention Center (100237) | GA | 1 | 2023 | State v. Five Former Dalton RYDC Employees | Yes | Five staff indicted for cruelty to children after 2022 death of Alexis Sluder; dismissed in 2026. | [KOP Record](https://kidsoverprofits.org/facility/dalton-regional-youth-detention-center-ga/) |
| Guiding Hands School (9962) | CA | 1 | 2022-07 | People v. Wohlwend, Keller, and Meyers (`22CR0972`) | Yes | May 2025 guilty pleas: teacher to felony involuntary manslaughter, director and principal to misdemeanor child abuse (2018 restraint death of Max Benson). | [KOP Record](https://kidsoverprofits.org/facility/guiding-hands-school-ca/) |
| Agape Baptist Academy (11361) | MO | 1 | 2021-09 | State v. Agape Staff and Dr. David Smock | No | Five staff charged with third-degree assault; physician indicted for felony child sexual abuse; school closed 2023. | [KOP Record](https://kidsoverprofits.org/facility/agape-baptist-academy-mo/) |
| Kurn Hattin Homes for Children (12138) | VT/NH | 0 | 2021-01 | State v. Mark W. Davis (`213-2021-CR-00030`) | No | Indicted in Cheshire County, NH on four counts of possession of child sexual abuse images (5 docket filings merged into 1 case). | [Court Filing](https://www.scribd.com/embeds/536768764/content?start_page=1&view_mode=scroll&access_key=key-thluEoHsy2oFshnIOWlk) |
| Lakeside Academy (100098) | MI | 1 | 2020-06 | People v. Mosley, Solis, and McLogan | Yes | Three Sequel staff charged with involuntary manslaughter and child abuse in 2020 restraint death of Cornelius Fredericks; pleas resulted in probation and jail terms. | [KOP Record](https://kidsoverprofits.org/facility/lakeside-academy-mi/) |
| Northwest Academy (9691) | ID/NV | 1 | 2019-08 | State of Nevada v. Patricia and Marcel Chappuis (`19CR00069B`) | No | Owners charged with 45 felony counts of child abuse/neglect in Nye County, NV; plea deal avoided prison. | [Court Complaint PDF](https://kidsoverprofits.org/wp-content/uploads/PATRICIA-CHAPPUIS-19CR00069B.pdf) |
| Children's Farm Home (12342) | OR | 1 | 2017 | State of Oregon v. Children's Farm Home Staff | Yes | Staffer indicted after 2016 teen suicide; entered no-contest plea and diversion for second-degree criminal mistreatment. | [KOP Record](https://kidsoverprofits.org/facility/childrens-farm-home-or/) |
| Midwest Academy (13398) | IA | 0 | 2016 | State of Iowa v. Benjamin G. Trane (`21-1211`) | No | Operator convicted of assault with intent to commit sexual abuse, sexual exploitation by a counselor, and child endangerment (Iowa Supreme Court affirmed). | [Iowa Courts](https://www.iowacourts.gov/iowa-courts/supreme-court/supreme-court-opinions/case/21-1211) |
| Allendale Association (13451) | IL | 1 | 2016-05 | People v. James Davis | Yes | Staffer charged with involuntary manslaughter in 2016 restraint death of Shaquan Allen; manslaughter dropped under 2017 obstruction guilty plea. | [KOP Record](https://kidsoverprofits.org/facility/allendale-association-il/) |
| Youth Care of Utah (10345) | UT | 1 | 2007-10 | State v. Deborah Cole and Jorge Ramirez | Yes | Two counselors charged with third-degree felony child abuse/neglect after 2007 untreated medical death of 14-year-old Brendan Blum. | [KOP Record](https://kidsoverprofits.org/facility/youth-care-of-utah-ut/) |
| Bowling Brook Preparatory School (13723) | MD | 1 | 2007-06 | State v. Five Former Counselors | Yes | Five counselors charged with reckless endangerment after 2007 restraint death of Isaiah Simmons III; all charges dropped March 2012. | [KOP Record](https://kidsoverprofits.org/facility/bowling-brook-preparatory-school-md/) |
| Hope Youth Ranch (13772) | LA | 1 | 2006-02 | State v. Combs, Henderson, and Greenard (`44,772-KA`) | Yes | Eight staff indicted after 2005 heatstroke death of 12-year-old Alex Harris; 3 convicted in 2008, negligent homicide reversed in 2009 while cruelty convictions stood. | [CourtListener Opinion](https://www.courtlistener.com/opinion/1553875/state-v-kelton-greenard/) |
| Appalachian Wilderness Camp (12501) | GA | 1 | 2005-10 | State v. Chapman, Binford, Desing et al. | Yes | Six counselors indicted for felony murder, cruelty to children, and involuntary manslaughter in 2005 restraint death of Travis Parker; judge dismissed all charges June 2007. | [KOP Record](https://kidsoverprofits.org/facility/appalachian-wilderness-camp-ga/) |
| Miami Dade Regional Juvenile Detention Center (11199) | FL | 2 | 2004-01 | State v. Loperfido and Demeritte | Yes | Two nurses indicted for aggravated manslaughter and third-degree murder in 2003 ruptured-appendix death of Omar Paisley; Demeritte pleaded guilty 2009 to misdemeanor culpable negligence. | [KOP Record](https://kidsoverprofits.org/facility/miami-dade-regional-juvenile-detention-center-fl/) |
| Skyline Journey (10519) | UT | 1 | 2002-10 | State v. Mark Wardle and Leigh Hale | Yes | Supervisor and counselor charged with child-abuse homicide after 2002 hyperthermia death of 14-year-old Ian August. | [KOP Record](https://kidsoverprofits.org/facility/skyline-journey-ut/) |
| America's Buffalo Soldiers Boot Camp (12174) | AZ | 1 | 2001-08 | State v. Charles Long | Yes | Founder convicted Jan 2005 of reckless manslaughter and aggravated assault in 2001 heatstroke death of Anthony Haynes; sentenced to 6 years prison. | [KOP Record](https://kidsoverprofits.org/facility/americas-buffalo-soldiers-boot-camp-az/) |
| Chamberlain International School (11982) | MA | 1 | 1999 | Commonwealth v. Staff Member | Yes | Staffer convicted of vehicular homicide in fatal speeding crash involving a 16-year-old student. | [KOP Record](https://kidsoverprofits.org/facility/chamberlain-international-school-ma/) |
| Challenger Foundation (10416) | UT | 1 | 1990-08 | State v. Stephen Cartisano | Yes | Founder tried for negligent homicide and child abuse in 1990 heatstroke death of Kristen Chase; acquitted in 1992. | [KOP Record](https://kidsoverprofits.org/facility/challenger-foundation-ut/) |

## Verified HHS OIG LEIE Exclusions

Strict matching against all 84,316 active LEIE rows (checking exact NPIs, 30-character truncated business names with state, and CMS NPPES NPI-1 crosswalk verification for every individual name-and-state candidate) eliminated 17 common-name collisions (such as conflicting middle names or unrelated nurse/pharmacist records) and confirmed 2 facility-linked exclusions plus 10 unlinked youth-RTC taxonomy exclusions in the broader NPPES universe.

### Facility-Linked Authorized Official Exclusions

| Facility (ID) | State | Excluded Official | LEIE NPI-1 | Matched Facility NPI-2 | Code | Excluded Date | Verification Basis |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Prairie Harbor RTC (10860) | TX | Duan Edward Hanks (LCDC Counselor) | `1649415118` | `1386822542` (`ADDED INCENTIVE`) | `1128a1` | 2013-05-20 | Exact LEIE NPI-1 `1649415118` (Wallis/Fulshear, TX) matches NPPES Authorized Official/director of `ADDED INCENTIVE` at `7146 Highway 60, Wallis, TX`. Successor `PRAIRIE HARBOR, LLC` (`1235565797`) enumerated at the exact same address 4 months later (`2013-09-16`). Never reinstated. |
| Ventura Youth Correctional Facility (10290) | CA | Hung Vu Do, MD (General Practice) | `1659673382` | `1811226756` (`C Y A-VENTURA SCHOOL`) | `1128a1` | 1985-06-21 | CMS NPI-1 `1659673382` (`HUNG VU DO, MD`, CA license `A38460`, General Practice) is registered at exact facility street address `3100 Wright Rd, Camarillo, CA` matching Chief Physician and Surgeon of `C Y A-VENTURA SCHOOL`. Matches LEIE `1128a1` exclusion (1985 Medi-Cal fraud guilty plea and 16-month prison sentence). Never reinstated. |

### Unlinked Youth-RTC Taxonomy NPI Exclusions in Broader NPPES Universe

Across the 22,982 `nppes_records` table (which includes non-KOP youth residential treatment taxonomy NPIs nationwide), 10 unlinked organizational NPIs appear on LEIE: 9 excluded under `1128(a)(1)` healthcare fraud (8 in Nevada and Arizona between 2013 and 2026: `Brighter Life, LLC`, `Cactus Wren Community Services`, `Footsteps Toward Solutions`, `Go With The Flow Behavioral Health`, `Nevada First Choice, LLC`, `Paradigm Shift Health Services`, `Rainbow Child and Family Services`, `Southwestern Health Solutions`, and `Square One Behavioral Health`) and 1 under `1128(b)(8)` (`Bay Medical Care, PC`, PA/NY, 2015). Zero appear under `1128(a)(2)`.

## Major Multi-Facility Operators

| Operator | Map Facilities | Documented Deaths | Verified Court Cases | Criminal Cases | Civil FCA / Fraud | Civil Abuse / Tort | Linked OIG LEIE |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Acadia HealthCare | 13 | 2 | 29 | 0 | 4 ($19.85M + 3 qui tam/appellate) | 25 | 0 |
| Universal Health Services (UHS) | 79 | 13 | 27 | 1 (Fox Run CEO) | 16 (Escobar + $122M + 11 qui tam) | 10 | 0 |
| Teen Challenge | 37 | 1 | 21 | 0 | 0 | 21 | 0 |
| Devereux Advanced Behavioral Health | 46 | 3 | 19 | 0 | 1 ($7.75M PA PRTF) | 18 | 0 |
| Sequel TSI | 43 | 8 | 16 | 1 (Lakeside MI) | 0 | 15 | 0 |
| Aspen Education Group | 39 | 12 | 3 | 0 | 0 | 3 | 0 |
| Wolverine Human Services | 5 | 0 | 3 | 0 | 0 | 3 | 0 |
| Southwest Key Programs | 25 | 0 | 2 | 1 (Casa Kokopelli) | 1 (qui tam FCA) | 0 | 0 |
| TrueCore Behavioral Solutions | 12 | 1 | 1 | 0 | 1 (qui tam FCA) | 0 | 0 |

SEC EDGAR submissions (`CIK 0000352915` for Universal Health Services, Inc. and `CIK 0001520697` for Acadia Healthcare Company, Inc.) confirm ongoing Form 10-K and 8-K legal proceeding disclosures through late 2026 for both publicly traded chains.

## Sources Audited and Access Boundaries

Every endpoint was queried through sanctioned public or authenticated APIs and downloads with zero bypass of authentication gates, CAPTCHAs, or rate limits.

| Source | Access Status | Coverage and Yield |
| --- | --- | --- |
| CourtListener REST API v4 (`type=r` RECAP dockets and `type=o` appellate opinions) | Authenticated via `COURTLISTENER_API_TOKEN` (polite 5 req/min pacing, Retry-After backoff, resumable token-free cache under `data/courts/cache/courtlistener/`, 1.0 MB) | 52 cached search pages across all 206 death facilities, all 920 severely cited facilities, and 28 operators (867 raw results across 4 tracks); 92 newly verified cases retained (74 RECAP federal dockets with Nature of Suit verification + 18 federal/state appellate opinions), zero additional criminal prosecutions beyond already-tracked cases, exact federal docket `1:18-cr-20337` and LA 2nd Cir. opinion confirmed. |
| HHS OIG LEIE (`UPDATED.csv`) | Open HTTP 200 (15.6 MB, streamed in memory and not retained on disk) | 84,316 active rows; 2 verified linked authorized officials (`1128a1`), 10 unlinked youth-RTC NPIs, 0 `1128a2` exclusions, 17 common-name collisions rejected. |
| Kids Over Profits Public Lawsuits (`kidsoverprofits.org/lawsuits/`) | Open HTTP 200 | 287 editor-verified cards parsed; 235 retained (1 federal criminal, 3 state criminal after merging 5 duplicate NH filings, 2 FCA, 229 civil abuse/tort); 20 commercial/insurance/zoning/lease suits and 12 broken/unrelated cards excluded. |
| DOJ Press Releases API (`justice.gov/api/v1/press_releases.json`) | Open HTTP 200 (`parameters[title]` filter) | 52 unique releases scanned across 9 operator and youth-facility queries; 18 verified cases (9 federal criminal, 5 civil FCA, 4 civil CRIPA/ADA). |
| HHS OIG Enforcement Actions (`oig.hhs.gov/fraud/enforcement/`) | Open HTTP 200 (`?text=` filter) | Cross-linked official OIG settlement notices for UHS, Acadia Healthcare, and Devereux. |
| GovInfo USCOURTS API (`api.govinfo.gov/search`) | Open with `DEMO_KEY` (10 req/hour rolling window) | Prior unauthenticated sweep confirmed 0 federal criminal (`-cr-`) packages across 192 distinctive death facilities, 55 top severely cited facilities, and 22 operators; superseded on federal civil dockets by NOS-verified CourtListener RECAP v4 records. |
| SEC EDGAR Submissions API (`data.sec.gov/submissions/`) | Open HTTP 200 (declared research User-Agent) | Verified recent 2024 to 2026 Form 10-K/8-K filings for UHS (`0000352915`) and Acadia (`0001520697`). |

## County Trial Court Data Boundary

The numbers in this report establish a verified floor across authenticated PACER/RECAP federal dockets, federal and state appellate opinions, DOJ announcements, HHS OIG exclusions, and documented advocacy court archives. They do not represent a complete census of every local criminal complaint ever filed in the United States.

Physical abuse, sexual assault, child endangerment, and negligent homicide inside youth residential facilities are state crimes prosecuted by county district attorneys in roughly 3,143 separate county trial court systems. Most county courts do not provide free bulk downloads or unified search APIs, and many seal or restrict filings involving juvenile victims. Even with an authenticated CourtListener v4 API token, RECAP indexes federal district and appellate dockets, and CourtListener's state-court coverage focuses on appellate opinions instead of county trial-court criminal dockets.

Within that boundary, two conclusions remain firm after the full authenticated RECAP and appellate sweep. First, federal criminal prosecution and federal OIG patient-abuse exclusion are virtually absent across this entire sector (10 federal criminal cases across 5,171 facilities, only 1 linked to a severely cited facility, only 1 directly prosecuting a student death, and 0 `1128(a)(2)` OIG exclusions), whereas federal civil False Claims Act litigation over Medicaid billing is frequent (30 verified FCA/fraud actions, including 16 involving UHS alone). Second, even for the 206 facilities where a child died and media, survivors, and investigators documented the aftermath closely, fewer than 1 in 14 (14 of 206, or 6.80%) resulted in any documented death-related criminal prosecution, and at least 4 of those 14 ended in dismissal or acquittal.
