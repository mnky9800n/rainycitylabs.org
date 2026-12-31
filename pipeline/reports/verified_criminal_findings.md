# Verified Criminal Findings Across US Youth Residential Facilities

This report documents every verified criminal prosecution linked to US youth residential treatment centers, therapeutic boarding schools, wilderness programs, and juvenile detention facilities in `data/rainy_city_labs.sqlite` (built `2026-12-31T06:08:11Z`) and `data/courts/court_cases.jsonl`. All counts reflect the final database state after the authenticated CourtListener REST API v4 sweep covering PACER/RECAP federal dockets (`type=r`) and federal and state appellate opinions (`type=o`) across all 206 facilities with documented student deaths, all 920 matched facilities with severe state inspection citations, and 28 major operators.

Across 5,171 facilities in the database, 28 verified criminal prosecutions touch 26 unique facilities (0.50%), plus 1 operator-level federal prosecution at an unlinked Southwest Key branch in Mesa, Arizona. Federal prosecutors brought 10 criminal cases touching 9 unique facilities (0.17%), and state or county prosecutors brought 18 criminal cases touching 18 unique facilities (0.35%). Miami Dade Regional Juvenile Detention Center (`facility_id` 11199) appears in both counts because separate state (2004) and federal (2018) prosecutions followed two different student deaths at that facility.

## Analytical Summary

Criminal prosecution across the US youth residential sector is rare, heavily skewed toward frontline workers and local campus operators, and almost absent among facilities flagged by state inspectors for severe harm. Three database-wide comparisons establish the scale.

First, against the full universe of 5,171 facilities, only 26 facilities (0.50%) carry any verified criminal case. Of those 26 facilities, 14 remain listed as Open (53.85%) and 12 are Closed (46.15%). Within the automated public APIs and Kids Over Profits lawsuits database alone (excluding the 15 verified county death prosecutions extracted from `facilities.death_notes_json` and public county/appellate records), only 12 facilities (0.23%, covering 13 criminal cases) appear. The authenticated CourtListener v4 sweep returned zero new criminal prosecutions across all 206 death facilities, all 920 severely cited facilities, and all 28 operators, while confirming federal docket numbers `1:18-cr-20337` (Miami-Dade RJDC) and `1:23-cr-00373` (Horizon Juvenile Center) and attaching the official Louisiana Second Circuit appellate opinion for Hope Youth Ranch (`State v. Kelton Greenard`).

Second, against the 920 matched facilities holding 9,570 severe state inspection citations (out of 1,168 citation-matched facilities and 27,828 severe citations statewide across 29 states), only 1 facility (0.11%) has a verified criminal case. That single facility is Highland Detention at Shuman Center (`facility_id` 11619) in Pittsburgh, Pennsylvania, where a former county youth care worker received one year of probation in 2015 for a federal misdemeanor under 18 U.S.C. 242; the two severe state citations linked to that address occurred a decade later (June 2025 and January 2026) under a subsequent operator (Adelphoi Western Region). None of the 25 most severely cited facilities in the database (holding 58 to 252 severe citations each, totaling 2,217 severe citations) has a verified criminal prosecution.

Third, against the 206 facilities with documented student deaths (261 total documented deaths), 18 facilities (8.74%, accounting for 19 documented deaths) have any verified criminal case. Four of those 18 facilities involve prosecutions unrelated to the documented death (Crossroads Juvenile Center contraband bribery, Family Foundation School interstate sexual abuse, Agape Baptist Academy assault and sexual abuse charges, and the Nye County Nevada child-abuse complaint linked to the Northwest Academy Idaho slug). The remaining 14 facilities (6.80% of death facilities) faced criminal charges directly tied to a student death. In SQLite `court_cases`, `death_related = 1` is set on 14 state criminal cases touching those 14 unique facilities; the federal 18 U.S.C. 242 resulting-in-death indictment at Miami-Dade RJDC (`doj-miami-dade-rjdc-johnson-2018`, `1:18-cr-20337`) carries `death_related = 0` in the table even though the federal charge explicitly prosecutes the 2015 beating death of 17-year-old Elord Revolte. Counting both the 14 state cases and that federal resulting-in-death indictment gives 15 death-related criminal prosecutions across 14 unique facilities (6.80% of 206 death facilities, covering 15 of 261 documented student deaths, or 5.75%). Six of those 14 death-related facilities remain Open and 8 are Closed.

Zero of the 26 criminally linked facilities (and zero of all 5,171 facilities) carry an HHS OIG List of Excluded Individuals and Entities (LEIE) mandatory patient abuse or neglect exclusion under 42 U.S.C. 1320a-7(a)(2). Nine of the 26 criminally linked facilities (including 8 of the 18 death facilities) also have at least one verified civil abuse, wrongful death, or CRIPA lawsuit in `court_cases`.

### Criminal Prosecutions Against Database Cohorts

| Cohort | Cohort Size | Facilities With Any Criminal Case | Share of Cohort | Federal Criminal Facilities | State or County Criminal Facilities | Death-Related Criminal Facilities |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All database facilities | 5,171 | 26 | 0.50% | 9 (0.17%) | 18 (0.35%) | 14 (0.27%) |
| Facilities with documented student deaths (261 deaths) | 206 | 18 | 8.74% | 3 (1.46%) | 16 (7.77%) | 14 (6.80%) |
| Matched facilities with severe citations (9,570 severe) | 920 | 1 | 0.11% | 1 (0.11%) | 0 (0.00%) | 0 (0.00%) |
| Matched facilities with any state citation | 1,168 | 1 | 0.09% | 1 (0.09%) | 0 (0.00%) | 0 (0.00%) |
| Top 25 most severely cited facilities (58 to 252 severe) | 25 | 0 | 0.00% | 0 (0.00%) | 0 (0.00%) | 0 (0.00%) |
| Automated public APIs and KOP lawsuits only (all facilities) | 5,171 | 12 | 0.23% | 9 (0.17%) | 3 (0.06%) | 1 (0.02%) |

Miami Dade Regional Juvenile Detention Center (`facility_id` 11199) is counted in both the federal and state columns because it has one federal death-related criminal case (2018) and one state death-related criminal case (2004). One additional federal criminal case (`United States v. Levian D. Pacheco`, Southwest Key Casa Kokopelli in Mesa, Arizona) is an operator-level record with no single linked `facility_id` in `facilities`, bringing total criminal cases to 28 across 26 linked facilities plus 1 unlinked branch.

### Breakdown by Highest Defendant Role

Every case is categorized below by the highest-ranking defendant charged in the verified database record. National corporate parent officers and board members at multi-facility chains (Universal Health Services, Acadia Healthcare, Sequel TSI, Devereux Foundation, Southwest Key Programs, Aspen Education Group, and WWASPS) face zero criminal prosecutions across all 28 records.

| Highest Charged Defendant Role | Total Cases | Share of 28 Cases | Federal Cases | State or County Cases | Representative Cases |
| --- | ---: | ---: | ---: | ---: | --- |
| National corporate parent executive or officer | 0 | 0.00% | 0 | 0 | None |
| Single-facility CEO, founder, or campus owner | 5 | 17.86% | 1 | 4 | Randall MacKendrick (Fox Run CEO), Benjamin Trane (Midwest Academy), Patricia and Marcel Chappuis (Northwest Academy NV), Charles Long (Buffalo Soldiers), Stephen Cartisano (Challenger) |
| Facility director, captain, principal, or supervisor | 6 | 21.43% | 3 | 3 | Peggy Kendrick (White River captain/administrator), Daquan Seymour and Rashawn Walker (Horizon supervisors), Dianne Williams (Leflore supervisor), Dalton RYDC director, Cindy Keller and Staranne Meyers (Guiding Hands), Mark Wardle (Skyline Journey) |
| Frontline worker, guard, counselor, teacher, nurse, physician, or non-executive individual | 17 | 60.71% | 6 | 11 | Youth care workers, guards, counselors, nurses, choir teacher Paul Geer, facility physician Dr. David Smock, and Mark W. Davis (role not stated in database record) |
| Total | 28 | 100.00% | 10 | 18 | 26 linked facilities plus 1 unlinked Southwest Key branch |

Sixty percent of all verified prosecutions (17 of 28) target only frontline staff, clinicians, or non-executive individuals. Another 6 cases (21.43%) reach a shift supervisor, detention captain, principal, or single-campus director. Only 5 cases (17.86%) name a facility-level CEO, founder, or owner, and 4 of those 5 ran standalone single-campus private programs (Midwest Academy, Northwest Academy NV, America's Buffalo Soldiers Boot Camp, and Challenger Foundation). The lone chain-affiliated facility CEO is Randall J. MacKendrick, former CEO of UHS-owned Fox Run Center for Children and Adolescents, who was arrested in October 2026 on federal child pornography and minor enticement charges involving personal contact with minors.

### Breakdown by Primary Charge Category

| Primary Charge Category | Total Cases | Share of 28 Cases | Federal Cases | State or County Cases |
| --- | ---: | ---: | ---: | ---: |
| Death-related homicide, manslaughter, cruelty/neglect in a death, or 18 U.S.C. 242 resulting in death | 15 | 53.57% | 1 | 14 |
| Sexual abuse, sexual exploitation, minor enticement, or child sexual abuse material | 6 | 21.43% | 3 | 3 |
| Non-fatal physical assault, 18 U.S.C. 242 excessive force/cover-up, or institutional child abuse/neglect | 5 | 17.86% | 4 | 1 |
| Contraband smuggling, Travel Act bribery, or extortion under color of official right | 2 | 7.14% | 2 | 0 |
| Total | 28 | 100.00% | 10 | 18 |

Seven of the 10 federal criminal prosecutions occurred at publicly run juvenile detention centers, where federal prosecutors hold color-of-law jurisdiction under 18 U.S.C. 242 or federal bribery and extortion jurisdiction (Crossroads, Horizon, Green Hill, Miami-Dade RJDC, Leflore County, White River, and Shuman Center). One federal prosecution involved a federally contracted unaccompanied-minor shelter (Southwest Key Casa Kokopelli, where detainees were held in official federal custody). Only 2 of the 10 federal prosecutions reached private youth residential facilities (Family Foundation School via interstate travel for sexual abuse, and the former CEO of Fox Run Center via federal child pornography and coercion statutes).

### Breakdown by Verified Legal Outcome

Outcome counts below reflect strictly what is verified in `court_cases` (`status`, `outcome`, and `summary`) without extrapolating beyond the database records.

| Verified Outcome Category | Total Cases | Share of 28 Cases | Federal Cases | State or County Cases |
| --- | ---: | ---: | ---: | ---: |
| Verified prison sentence (multi-year incarceration or prison plea) | 6 | 21.43% | 3 | 3 |
| Conviction or plea resulting in probation, jail/probation, fine, diversion, or homicide reversal on appeal | 7 | 25.00% | 1 | 6 |
| Guilty plea or conviction with sentence pending or unrecorded in database | 5 | 17.86% | 4 | 1 |
| All charges dismissed or jury acquittal | 4 | 14.29% | 0 | 4 |
| Arrest or indictment recorded with case pending or final disposition unrecorded in database | 6 | 21.43% | 2 | 4 |
| Total | 28 | 100.00% | 10 | 18 |

Among the 15 death-related criminal prosecutions (14 unique facilities), 4 ended in complete dismissal or acquittal (Dalton RYDC, Bowling Brook Preparatory School, Appalachian Wilderness Camp, and Challenger Foundation), 1 ended with negligent homicide reversed on appeal while cruelty convictions stood (Hope Youth Ranch), 2 resulted in verified multi-year or prison-term dispositions (Charles Long's 6-year prison sentence at Buffalo Soldiers Boot Camp and James Davis's obstruction-of-justice prison plea at Allendale Association after involuntary manslaughter was dropped), 4 ended in misdemeanor pleas, probation, diversion, or mixed felony/misdemeanor pleas (Guiding Hands School, Lakeside Academy, Children's Farm Home, and Miami-Dade 2004), 1 produced a vehicular homicide conviction without recorded sentence length (Chamberlain International School), and 3 record charging documents without a final disposition in SQLite (Miami-Dade 2018 federal indictment, Youth Care of Utah, and Skyline Journey).

### Linked Corporate, NPPES, Nonprofit Form 990, and State Inspection Records

Joining the 26 criminally linked facilities across the full SQLite schema yields 10 facilities with CMS NPPES organizational matches (`facility_nppes_matches`), 5 facilities with IRS Form 990 nonprofit matches (`facility_990_matches`), 2 facilities with state license matches (`facility_license_matches`, only 1 of which has any state citations), and 0 facilities with HHS OIG LEIE exclusions (`facility_oig_matches`). Three linkage caveats are stated explicitly in both the overview and the individual profiles below so no corporate entity or official is misattributed to the wrong time period or campus.

1. **Northwest Academy (`facility_id` 9691, Bonners Ferry, ID vs Amargosa Valley, NV).** Kids Over Profits attached `kop-lawsuit-49` (`State of Nevada v. Patricia Chappuis, et al.`, `19CR00069B`) to the `northwest-academy-id` facility slug. In `facilities`, `9691` is the Bonners Ferry, Idaho campus operated by CEDU and Universal Health Services (`UHS OF KOOTENAU RIVER INC`, NPI `1780759068`, authorized official `STEVE FILTON`, CFO SR VP). The Nevada criminal complaint explicitly prosecutes Patricia and Marcel Chappuis for operating a different facility named Northwest Academy at `1492 South Highway 373, Amargosa Valley, Nevada` in 2018 and 2019, unrelated to UHS or Steve Filton.
2. **Bowling Brook Preparatory School (`facility_id` 13723, Keymar, MD).** Bowling Brook closed in 2007 after the fatal restraint of Isaiah Simmons III. Subsequent operators reused the same street address (`999 Crouse Mill Rd, Keymar, MD 21757`), so SQLite links `13723` by address to `RITE OF PASSAGE INC` (NPI `1760625420`, authorized official `ELIZABETH A ELLIOTT`, School Nurse) and by campus succession to `Silver Oak Academy` (EIN `27-0407260`). Those successor entities did not operate Bowling Brook at the time of the 2007 death or prosecution.
3. **Highland Detention at Shuman Center (`facility_id` 11619, Pittsburgh, PA).** The 2015 federal misdemeanor conviction of McArthur Mosley (`doj-shuman-pa-2015`) involved an April 14, 2014 excessive-force incident when Allegheny County operated Shuman Juvenile Detention Center. The two severe Pennsylvania DHS citations linked to `11619` (`PA:kop:11550`, license `456110`, `Adelphoi Western Region: Highland Pod F`) were issued on June 18, 2025 and January 20, 2026 after Adelphoi reopened detention pods at `7150 Highland Dr`.

## Federal Criminal Prosecutions (10 Cases)

| # | Facility (ID) | State | Status | Date Filed | Docket | Case Name | Defendants and Roles | Primary Charge | Verified Outcome | Source |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Fox Run Center for Children and Adolescents (13227) | OH | Open | 2026-10-26 | Not listed | United States v. Randall J. MacKendrick | Randall J. MacKendrick (former facility CEO) | Attempted minor coercion/enticement; child pornography possession | Arrested and federal charges unsealed Oct 2026; pending | [USAO S.D. Ohio](https://www.justice.gov/usao-sdoh/pr/federal-agents-arrest-former-ceo-child-adolescent-residential-treatment-center-federal) |
| 2 | Crossroads Juvenile Center (12049) | NY | Open | 2024-06-26 | Not listed | United States v. Da'Vante Bolton et al. | 5 NYC ACS Youth Development Specialists | Travel Act bribery conspiracy (contraband smuggling) | 4 pleaded guilty Sept to Oct 2024; sentencing pending in record | [USAO E.D.N.Y.](https://www.justice.gov/usao-edny/pr/four-employees-juvenile-detention-center-plead-guilty-taking-bribes) |
| 3 | Family Foundation School (12050) | NY | Closed | 2024-04-03 | `3:24-cr-00170` | United States v. Paul Geer | Paul Geer (choir teacher) | Interstate minor coercion/enticement and transportation for sexual abuse (6 counts) | Convicted on 4 of 6 counts Mar 2025; sentenced Sept 2025 to 327 months (27 yrs 3 mos) federal prison | [CourtListener](https://www.courtlistener.com/docket/68408985/united-states-v-geer/) |
| 4 | Horizon Juvenile Center (12068) | NY | Open | 2023-07-26 | `1:23-cr-00373` | United States v. Daquan Seymour and Rashawn Walker | 2 facility supervisors | 18 U.S.C. 242 deprivation of rights (beating 16-year-old) and false report | Seymour pleaded guilty Nov 2024; sentencing unrecorded in database | [USAO S.D.N.Y.](https://www.justice.gov/usao-sdny/pr/bronx-juvenile-detention-center-supervisor-pleads-guilty-connection-beating-16-year) |
| 5 | Green Hill School (12948) | WA | Open | 2021-03-04 | Not listed | United States v. Former Green Hill School Guard (Julio W. Hayes) | Julio W. Hayes (former guard) | Extortion under color of official right (contraband bribes) | Pleaded guilty July 2021; sentencing scheduled Oct 2021 in record | [USAO W.D. Wash.](https://www.justice.gov/usao-wdwa/pr/former-juvenile-facility-guard-pleads-guilty-scheme-smuggle-contraband-residence-young) |
| 6 | Southwest Key Casa Kokopelli (unlinked branch) | AZ | Unlinked | 2018-09-10 | Not listed | United States v. Levian D. Pacheco | Levian D. Pacheco (youth care worker) | Sexual abuse of a ward (3 counts); abusive sexual contact (7 counts) | Jury conviction on 10 counts; sentenced Jan 2019 to 19 years federal prison and lifetime supervised release | [USAO D. Ariz.](https://www.justice.gov/usao-az/pr/youth-care-worker-sentenced-19-years-prison-sexually-abusing-unaccompanied-minors) |
| 7 | Miami Dade Regional Juvenile Detention Center (11199) | FL | Open | 2018-04-30 | `1:18-cr-20337` | United States v. Antwan Lenard Johnson | Antwan Lenard Johnson (juvenile detention officer) | 18 U.S.C. 242 deprivation of rights resulting in death (2015 beating of Elord Revolte) | Federal indictment announced Apr 2018; final disposition unrecorded in database | [USAO S.D. Fla.](https://www.justice.gov/usao-sdfl/pr/miami-dade-juvenile-detention-officer-charged-civil-rights-offenses-role-inmate-s) |
| 8 | Leflore County Juvenile Justice Center (13948) | MS | Open | 2018-03-07 | Not listed | United States v. Edward Gibson and Dianne Williams | Edward Gibson (officer); Dianne Williams (supervisor) | 18 U.S.C. 242 assault of shackled juvenile and false-report cover-up | Both pleaded guilty Apr to May 2018; sentencing unrecorded in database | [DOJ OPA](https://www.justice.gov/archives/opa/pr/former-mississippi-detention-officers-plead-guilty-juvenile-assault-and-cover) |
| 9 | White River Juvenile Detention Center (11556) | AR | Open | 2017-04-26 | Not listed | United States v. Peggy Kendrick et al. | Peggy Kendrick (captain/administrator) and 4 detention officers | Conspiracy to assault juvenile detainees, 18 U.S.C. 242 assault, obstruction | Kendrick sentenced to 84 months federal prison and 3 yrs supervised release; two officers also sentenced to prison in 2019 | [DOJ OPA](https://www.justice.gov/archives/opa/pr/former-captain-arkansas-juvenile-detention-center-sentenced-prison-conspiracy-assault) |
| 10 | Highland Detention at Shuman Center (11619) | PA | Open | 2015-05-21 | Not listed | United States v. Shuman Center Youth Care Worker (McArthur Mosley) | McArthur Mosley (former youth care worker) | 18 U.S.C. 242 federal misdemeanor excessive force | Guilty plea; sentenced May 2015 to 1 year probation | [USAO W.D. Pa.](https://www.justice.gov/usao-wdpa/pr/shuman-center-youth-care-worker-sentenced-probation-federal-misdemeanor) |

### 1. Fox Run Center for Children and Adolescents (OH)

- **Facility and status.** Fox Run Center for Children and Adolescents (`facility_id` 13227), St Clairsville, OH. Status Open.
- **Operator, NPPES, and Form 990 links.** Listed operators in `facilities` are Universal Health Services (UHS) and Psychiatric Solutions, Inc. (past). No row is linked in `facility_nppes_matches` (an unlinked NPPES record exists in `nppes_records` for `BHC FOX RUN HOSPITAL INC`, NPI `1992760334`, `67670 TRACO DR, SAINT CLAIRSVILLE, OH`, authorized official `STEVE FILTON`, SRVP CFO). No IRS Form 990 nonprofit link (for-profit operator).
- **Case identifiers.** `United States v. Randall J. MacKendrick (Former CEO, Fox Run Center for Children and Adolescents)` (`case_id` `doj-fox-run-mackendrick-2026`). Court US District Court for the Southern District of Ohio. Docket number not listed in database record. Date filed `2026-10-26`.
- **Defendants and roles.** Randall J. MacKendrick, 59, former facility CEO of Fox Run Center for Children and Adolescents (single-facility executive; not a corporate parent officer of UHS).
- **Charges.** Attempted coercion and enticement of a minor; possession of child pornography. The DOJ release notes prior local arrests in August 2026 (attempting to meet someone he believed was a teenage girl) and September 2026 (violating bond by contacting a minor female who was a former patient at the treatment center), and states that the FBI learned in October 2026 he is a suspect in a May kidnapping and rape of a 14-year-old female in Perry County.
- **Verified outcome.** Arrested by federal agents; made initial appearance in federal court in Columbus on October 26, 2026 when federal charges were unsealed. Final disposition not yet recorded in database.
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official source.** [USAO S.D. Ohio Press Release (2026-10-26)](https://www.justice.gov/usao-sdoh/pr/federal-agents-arrest-former-ceo-child-adolescent-residential-treatment-center-federal)

### 2. Crossroads Juvenile Center (NY)

- **Facility and status.** Crossroads Juvenile Center (`facility_id` 12049), 17 Bristol St, Brooklyn, NY 11212. Status Open.
- **Operator, NPPES, and Form 990 links.** Publicly run by New York City Administration for Children's Services (ACS). No NPPES match and no Form 990 match.
- **Case identifiers.** `United States v. Da'Vante Bolton, Roger Francis, Christopher Craig, Nigel King, and Octavia Napier (Crossroads Juvenile Center)` (`case_id` `doj-crossroads-brooklyn-contraband-2024`). Court US District Court for the Eastern District of New York. Docket number not listed in database record. Date filed `2024-06-26`.
- **Defendants and roles.** Five frontline NYC ACS Youth Development Specialists (Da'Vante Bolton, Roger Francis, Christopher Craig, Nigel King, and Octavia Napier).
- **Charges.** Travel Act bribery conspiracy for accepting illegal payments to smuggle weapons, drugs, and other contraband into Crossroads Juvenile Center.
- **Verified outcome.** Four employees pleaded guilty before US District Judge Orelia E. Merchant (Octavia Napier on September 3, 2024; Christopher Craig on September 10, 2024; Nigel King on September 26, 2024; Da'Vante Bolton in October 2024). Sentencing had not occurred at the time of the DOJ plea release (Bolton faced up to 10 years maximum; Napier, Craig, and King each faced up to 5 years maximum; Roger Francis's disposition is not stated in the plea release).
- **Deaths, severe citations, and civil cases.** 1 documented student death (a 15-year-old boy found dead inside Crossroads in 2026; this 2024 contraband bribery prosecution is unrelated to the 2026 death); 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official sources.** [USAO E.D.N.Y. Plea Release](https://www.justice.gov/usao-edny/pr/four-employees-juvenile-detention-center-plead-guilty-taking-bribes) and [USAO E.D.N.Y. Charging Release](https://www.justice.gov/usao-edny/pr/five-employees-juvenile-detention-center-charged-smuggling-contraband-exchange-bribes)

### 3. Family Foundation School (NY)

- **Facility and status.** Family Foundation School (`facility_id` 12050), 431 Chapel Hill Rd, Hancock, NY (therapeutic boarding school, opened 1984, closed 2013 in `facilities`; DOJ/KOP case summary notes Geer taught until closure in 2014). Status Closed.
- **Operator, NPPES, and Form 990 links.** Matched in `facility_nppes_matches` to `EDUCATION PLUS CORP` (NPI `1336575703`, authorized official `RITA ARGIROS`, Executive Program Director). No IRS Form 990 link.
- **Case identifiers.** `United States v. Paul Geer` (`case_id` `kop-lawsuit-117`). Court US District Court for the Northern District of New York. Docket number `3:24-cr-00170`. Date filed `2024-04-03`.
- **Defendants and roles.** Paul Geer, former choir teacher (frontline teaching staff, employed 1991 to 2014). School owner Emmanuel "Mike" Argiros testified as a trial witness and was not criminally charged in this docket.
- **Charges.** Six federal counts involving three students on trips to Maine, Pennsylvania, and Toronto in 1994, 2000, and 2001 (3 counts of coercion and enticement of a minor to travel across state lines for unlawful sexual activity; 3 counts of transportation of a minor across state lines with intent to engage in criminal sexual activity). Trial evidence also described physical torture of students at the school.
- **Verified outcome.** Convicted by a federal jury in Albany on March 3, 2025 on 4 of 6 counts (two coercion/enticement counts and two transportation counts covering two students; the jury hung on the two counts involving the third student). Sentenced September 4, 2025 to 327 months (27 years and 3 months) in federal prison, 3 years of supervised release, and sex offender registration.
- **Deaths, severe citations, and civil cases.** 1 documented student death (2004 suicide; prosecution is unrelated to that death); 0 linked state licenses or severe citations; 36 verified federal civil abuse lawsuits against Education Plus Corporation in `court_cases` (filed June to November 2026).
- **Official sources.** [CourtListener Docket 3:24-cr-00170](https://www.courtlistener.com/docket/68408985/united-states-v-geer/) and [WBNG Trial Coverage](https://www.wbng.com/2024/04/09/former-teacher-accused-sex-crimes-faces-alleged-victims/)

### 4. Horizon Juvenile Center (NY)

- **Facility and status.** Horizon Juvenile Center (`facility_id` 12068), 560 Brook Ave, Bronx, NY 10455. Status Open.
- **Operator, NPPES, and Form 990 links.** Publicly run by New York City Administration for Children's Services (ACS). No NPPES match and no Form 990 match.
- **Case identifiers.** `United States v. Daquan Seymour and Rashawn Walker (Horizon Juvenile Center)` (`case_id` `doj-horizon-bronx-seymour-2023`). Court US District Court for the Southern District of New York. Docket number `1:23-cr-00373` (confirmed by CourtListener RECAP). Date filed `2023-07-26`.
- **Defendants and roles.** Daquan Seymour and Rashawn Walker, supervisors at Horizon Juvenile Center (facility-level supervisory staff).
- **Charges.** Deprivation of civil rights under color of law (18 U.S.C. 242) and preparing a false incident report / obstruction in connection with the April 25, 2022 beating of a 16-year-old resident. In his plea, Seymour also agreed not to dispute that he falsified an incident report after an earlier attempted assault of a 17-year-old resident on December 29, 2021.
- **Verified outcome.** Daquan Seymour was arrested July 26, 2023 and pleaded guilty in November 2024 to depriving a minor resident of constitutional rights under color of law and admitted preparing a false report. Sentencing and co-defendant Rashawn Walker's final disposition are not recorded in the database.
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official sources.** [USAO S.D.N.Y. Plea Release](https://www.justice.gov/usao-sdny/pr/bronx-juvenile-detention-center-supervisor-pleads-guilty-connection-beating-16-year) and [USAO S.D.N.Y. Charging Release](https://www.justice.gov/usao-sdny/pr/two-supervisors-charged-federal-crimes-connection-beating-16-year-old-resident-bronx)

### 5. Green Hill School (WA)

- **Facility and status.** Green Hill School (`facility_id` 12948), 375 S.W. 11th St, Chehalis, WA 98532. Status Open.
- **Operator, NPPES, and Form 990 links.** Publicly operated by Washington Department of Children, Youth, and Families (DCYF). Matched in `facility_nppes_matches` to `GREEN HILL SCHOOL` (NPI `1063306678`, authorized official `SETH A BAFFOE`, Health Services Administrator). No Form 990 link (state agency).
- **Case identifiers.** `United States v. Former Green Hill School Guard (Extortion / Contraband Bribery)` (`case_id` `doj-green-hill-wa-2021`). Court US District Court for the Western District of Washington (Tacoma). Docket number not listed in database record. Date filed `2021-03-04`.
- **Defendants and roles.** Julio W. Hayes, 40, former facility guard hired in November 2018 and terminated in February 2020 (frontline guard).
- **Charges.** Extortion under color of official right for accepting bribes from detained youths or their relatives and friends starting in May 2019 in exchange for smuggling marijuana, iPhones, and vape contraband into the secure facility.
- **Verified outcome.** Indicted in March 2021 and pleaded guilty in July 2021 before US District Judge Robert J. Bryan, with sentencing scheduled for October 1, 2021 (final sentence length not recorded in database).
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official sources.** [USAO W.D. Wash. Plea Release](https://www.justice.gov/usao-wdwa/pr/former-juvenile-facility-guard-pleads-guilty-scheme-smuggle-contraband-residence-young) and [USAO W.D. Wash. Indictment Release](https://www.justice.gov/usao-wdwa/pr/former-staffer-juvenile-detention-facility-indicted-accepting-bribes-smuggling)

### 6. Southwest Key Casa Kokopelli (AZ, Operator-Level Match)

- **Facility and status.** Casa Kokopelli Southwest Key Facility, Mesa, AZ. Operator-level match (`facility_ids_json` is empty because this specific branch is not in `facilities`; Southwest Key Programs has 25 other branches mapped in `facilities`).
- **Operator, NPPES, and Form 990 links.** Operated by Southwest Key Programs, Inc. (nonprofit `EIN 74-2481167` in `irs990_orgs`, Austin, TX; 2024 latest revenue `$921,510,747`, officer compensation `$9,384,327`, President and CEO Anselmo Villarreal `$1,166,741` in 2024).
- **Case identifiers.** `United States v. Levian D. Pacheco (Southwest Key Casa Kokopelli Facility)` (`case_id` `doj-southwest-key-pacheco-2018`). Court US District Court for the District of Arizona. Docket number not listed in database record. Date filed `2018-09-10`.
- **Defendants and roles.** Levian D. Pacheco, 25, youth care worker responsible for supervising unaccompanied minor boys held in federal custody (frontline direct-care worker).
- **Charges.** Three counts of sexual abuse of a ward and seven counts of abusive sexual contact with a ward for sexually abusing multiple teenage boys between August 2016 and July 2017.
- **Verified outcome.** Convicted by a federal jury on all 10 counts in September 2018. Sentenced January 14, 2019 by US District Judge Steven P. Logan to 19 years in federal prison (with consecutive terms) followed by lifetime supervised release.
- **Deaths, severe citations, and civil cases.** No single linked facility row for Casa Kokopelli; across Southwest Key Programs at the operator level, `court_cases` also contains 1 civil qui tam False Claims Act case.
- **Official sources.** [USAO D. Ariz. Sentencing Release (2019-01-14)](https://www.justice.gov/usao-az/pr/youth-care-worker-sentenced-19-years-prison-sexually-abusing-unaccompanied-minors) and [USAO D. Ariz. Conviction Release](https://www.justice.gov/usao-az/pr/youth-care-worker-convicted-sexually-abusing-unaccompanied-minors-southwest-key-facility)

### 7. Miami Dade Regional Juvenile Detention Center (FL, Federal Death Case)

- **Facility and status.** Miami Dade Regional Juvenile Detention Center (`facility_id` 11199), 3300 NW 27th Ave, Miami, FL 33142. Status Open.
- **Operator, NPPES, and Form 990 links.** Publicly operated by Florida Department of Juvenile Justice (DJJ). Linked in `facility_license_matches` to two Florida DJJ records (`FL:kop:4308`, Active, administrator Major Shannon Grant, and `FL:kop:14470`), both holding 0 citations. No NPPES match and no Form 990 match.
- **Case identifiers.** `United States v. Antwan Lenard Johnson (Miami-Dade Regional Juvenile Detention Center)` (`case_id` `doj-miami-dade-rjdc-johnson-2018`). Court US District Court for the Southern District of Florida. Docket number `1:18-cr-20337` (confirmed by CourtListener RECAP). Date filed `2018-04-30`.
- **Defendants and roles.** Antwan Lenard Johnson, juvenile detention officer (frontline detention officer).
- **Charges.** Deprivation of rights under color of law resulting in death (18 U.S.C. 242) arising from the August 2015 beating death of 17-year-old detainee Elord Revolte (referred to as E.R. in the indictment). Facility death notes describe a bounty scheme in which detainees were rewarded for assaulting others. Note that SQLite stores `death_related = 0` on this row even though the federal charge explicitly prosecutes a detainee's death.
- **Verified outcome.** Federal indictment announced April 30, 2018 by DOJ Civil Rights Division and USAO S.D. Fla. Final trial or plea disposition is not recorded in `data/rainy_city_labs.sqlite`.
- **Deaths, severe citations, and civil cases.** 2 documented student deaths (2003 Omar Paisley, age 17, medical; 2015 Elord Revolte, age 17, beating); 0 severe state citations on linked DJJ license records; 1 separate state criminal prosecution at the same facility (`state-crim-miami-dade-rjdc-fl-2004`, Profile 22 below); 0 civil court cases in `court_cases` (death notes cite a $1.45M civil settlement in the 2003 death).
- **Official sources.** [USAO S.D. Fla. Indictment Release (2018-04-30)](https://www.justice.gov/usao-sdfl/pr/miami-dade-juvenile-detention-officer-charged-civil-rights-offenses-role-inmate-s) and [DOJ OPA Release](https://www.justice.gov/archives/opa/pr/miami-dade-juvenile-detention-officer-charged-civil-rights-offenses-role-inmate-s-beating-and)

### 8. Leflore County Juvenile Justice Center (MS)

- **Facility and status.** Leflore County Juvenile Justice Center (`facility_id` 13948), Greenwood, MS 38935. Status Open.
- **Operator, NPPES, and Form 990 links.** Publicly operated by Leflore County, Mississippi. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `United States v. Edward Gibson and Dianne Williams (Leflore County Juvenile Detention Center)` (`case_id` `doj-leflore-ms-crim-2018`). Court US District Court for the Northern District of Mississippi. Docket number not listed in database record. Date filed `2018-03-07`.
- **Defendants and roles.** Edward Gibson, 28, detention officer (frontline guard), and Dianne Williams, 60, detention supervisor (facility-level supervisor).
- **Charges.** Deprivation of civil rights under color of law (18 U.S.C. 242) for Gibson's June 16, 2016 assault of a teenage detainee in handcuffs and leg shackles (throwing an electric fan at the youth's chest and punching him repeatedly until pulled off by two other officers), and obstruction / writing a false report against supervisor Williams to cover up the assault.
- **Verified outcome.** Both indictments were unsealed March 7, 2018. Williams pleaded guilty on April 17, 2018 and Gibson pleaded guilty in May 2018. Sentencing details are not recorded in the database.
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 0 linked state licenses or severe citations; 1 federal civil CRIPA consent agreement (`doj-leflore-ms-cripa-2015`, filed May 13, 2015).
- **Official sources.** [DOJ OPA Plea Release (2018-05)](https://www.justice.gov/archives/opa/pr/former-mississippi-detention-officers-plead-guilty-juvenile-assault-and-cover) and [DOJ OPA Indictment Release](https://www.justice.gov/archives/opa/pr/mississippi-juvenile-detention-officers-indicted-multiple-assaults-and-cover)

### 9. White River Juvenile Detention Center (AR)

- **Facility and status.** White River Juvenile Detention Center (`facility_id` 11556), 105 County Yard Rd, Batesville, AR 72501. Status Open.
- **Operator, NPPES, and Form 990 links.** Public regional detention center (`White River Regional Juvenile Detention Center`). No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `United States v. Peggy Kendrick, Dennis Fuller, Jason Benton, Will Ray, and Thomas Farris (White River JDC)` (`case_id` `doj-white-river-ar-2017`). Court US District Court for the Eastern District of Arkansas. Docket number not listed in database record. Date filed `2017-04-26`.
- **Defendants and roles.** Peggy Kendrick, 45, former Captain and facility administrator in charge of daily operations (facility-level administrator), plus four detention officers (Dennis Fuller, Jason Benton, Will Ray, and Thomas Farris).
- **Charges.** Conspiracy to assault juvenile detainees under color of law, deprivation of civil rights (18 U.S.C. 242) including assaulting a 16-year-old detainee, and obstruction of justice by falsifying incident reports.
- **Verified outcome.** Indicted in 2017; Captain Peggy Kendrick was sentenced in 2019 to 84 months (7 years) in federal prison and 3 years of supervised release, and two former detention officers were also sentenced to federal prison in 2019 (exact prison terms for the co-defendant officers are not printed in the truncated summary).
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official sources.** [DOJ OPA Captain Kendrick Sentencing Release](https://www.justice.gov/archives/opa/pr/former-captain-arkansas-juvenile-detention-center-sentenced-prison-conspiracy-assault), [DOJ OPA Two Officers Sentencing Release](https://www.justice.gov/archives/opa/pr/two-former-arkansas-juvenile-detention-officers-sentenced-prison-assaulting-juvenile), and [USAO E.D. Ark. Indictment Release](https://www.justice.gov/usao-edar/pr/three-former-arkansas-juvenile-detention-officers-indicted-conspiracy-assault-juvenile)

### 10. Highland Detention at Shuman Center (PA)

- **Facility and status.** Highland Detention at Shuman Center (`facility_id` 11619), 7150 Highland Dr, Pittsburgh, PA 15206. Status Open.
- **Operator, NPPES, and Form 990 links.** Operated at the time of the 2014 offense as Allegheny County's Shuman Juvenile Detention Center. No NPPES match and no Form 990 match. Linked in `facility_license_matches` by street address to Pennsylvania DHS license `456110` (`PA:kop:11550`, `Adelphoi Western Region: Highland Pod F`, Licensed), which represents later operations at the reopened site.
- **Case identifiers.** `United States v. Shuman Center Youth Care Worker (18 U.S.C. 242)` (`case_id` `doj-shuman-pa-2015`). Court US District Court for the Western District of Pennsylvania. Docket number not listed in database record. Date filed `2015-05-21`.
- **Defendants and roles.** McArthur Mosley, 28, former youth care worker (frontline direct-care worker).
- **Charges.** Federal misdemeanor deprivation of civil rights under color of law (18 U.S.C. 242) for using excessive force amounting to punishment against a juvenile detainee on April 14, 2014.
- **Verified outcome.** Pleaded guilty earlier in 2015; sentenced May 20, 2015 (announced May 21, 2015) by US Magistrate Judge Lisa Pupo Lenihan to 1 year of probation.
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 2 severe state citations (the only criminally linked facility in the entire database with any severe state inspection citations, though both severe citations occurred a decade after the 2014 incident under Adelphoi: code `3800.274` on June 18, 2025 for missing hourly supervisory restraint observation during handcuff use, and code `3800.51` on January 20, 2026 for an invalid volunteer child abuse clearance on file for a hired staff member); 0 linked civil court cases.
- **Official source.** [USAO W.D. Pa. Sentencing Release (2015-05-21)](https://www.justice.gov/usao-wdpa/pr/shuman-center-youth-care-worker-sentenced-probation-federal-misdemeanor)

## State and County Criminal Prosecutions (18 Cases)

All 18 state and county criminal prosecutions in `court_cases` are tabulated and profiled below. Fifteen come from `verified_county_criminal_record` (cross-checked against `facilities.death_notes_json`, county court records, and appellate opinions) and three come from `kids_over_profits_lawsuits` (including the Cheshire County, NH prosecution merging five KOP docket cards and the Iowa Supreme Court criminal record). Several county records store placeholder `YYYY-01-01` or `YYYY-MM-01` filing dates in SQLite when only the charging year or month is recorded; exact SQLite `date_filed` strings are preserved below.

| # | Facility (ID) | State | Status | Date Filed (SQLite) | Docket | Case Name | Death Tied | Verified Outcome | Source |
| ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 11 | Dalton Regional Youth Detention Center (100237) | GA | Open | 2023-01-01 | Not listed | State of Georgia v. Five Former Dalton RYDC Employees | Yes | Five indicted for cruelty to children; all charges dismissed in 2026 | [KOP Record](https://kidsoverprofits.org/facility/dalton-regional-youth-detention-center-ga/) |
| 12 | Guiding Hands School (9962) | CA | Closed | 2022-07-01 | `22CR0972` | People of California v. Wohlwend, Keller, and Meyers | Yes | May 2025 guilty pleas (teacher felony involuntary manslaughter; executive director and principal misdemeanor child abuse) | [KOP Record](https://kidsoverprofits.org/facility/guiding-hands-school-ca/) |
| 13 | Agape Baptist Academy (11361) | MO | Closed | 2021-09-01 | Not listed | State of Missouri v. Agape Staff and Dr. David Smock | No | 5 staff assault charges dismissed or resolved; physician indicted for felony child sexual abuse; school closed 2023 | [KOP Record](https://kidsoverprofits.org/facility/agape-baptist-academy-mo/) |
| 14 | Lakeside Academy (100098) | MI | Closed | 2020-06-24 | Not listed | People of Michigan v. Mosley, Solis, and McLogan | Yes | 3 Sequel staff charged with involuntary manslaughter and child abuse; pleas resulted in probation and jail terms | [KOP Record](https://kidsoverprofits.org/facility/lakeside-academy-mi/) |
| 15 | Northwest Academy (9691, ID slug / NV campus) | ID/NV | Closed | 2019-08-06 | `19CR00069B` | State of Nevada v. Patricia Chappuis, et al. | No | July 2021 plea deal dropped 45 felony counts each; misdemeanor/gross misdemeanor pleas, $2,000 fine each, no jail or probation | [Court Complaint PDF](https://kidsoverprofits.org/wp-content/uploads/PATRICIA-CHAPPUIS-19CR00069B.pdf) |
| 16 | Children's Farm Home (12342) | OR | Open | 2017-01-01 | Not listed | State of Oregon v. Children's Farm Home Staff Member | Yes | Indicted 2017; no-contest plea to second-degree criminal mistreatment with diversion/probation | [KOP Record](https://kidsoverprofits.org/facility/childrens-farm-home-or/) |
| 17 | Allendale Association (13451) | IL | Open | 2016-05-01 | Not listed | People of Illinois v. James Davis | Yes | Involuntary manslaughter dropped under 2017 guilty plea to obstruction of justice in exchange for prison time | [KOP Record](https://kidsoverprofits.org/facility/allendale-association-il/) |
| 18 | Youth Care of Utah (10345) | UT | Open | 2007-10-01 | Not listed | State of Utah v. Deborah Cole and Jorge Ramirez | Yes | 2 counselors charged with third-degree felony abuse/neglect; final disposition unrecorded in database | [KOP Record](https://kidsoverprofits.org/facility/youth-care-of-utah-ut/) |
| 19 | Bowling Brook Preparatory School (13723) | MD | Closed | 2007-06-01 | Not listed | State of Maryland v. Five Former Counselors | Yes | 5 counselors charged with reckless endangerment; prosecutors dropped all charges March 2012 | [KOP Record](https://kidsoverprofits.org/facility/bowling-brook-preparatory-school-md/) |
| 20 | Hope Youth Ranch (13772) | LA | Closed | 2006-02-01 | `44,772-KA` | State of Louisiana v. Combs, Henderson, and Greenard | Yes | 8 indicted, 3 convicted in 2008; LA 2nd Cir. reversed negligent homicide Nov 2009 while upholding cruelty convictions | [CourtListener Opinion](https://www.courtlistener.com/opinion/1553875/state-v-kelton-greenard/) |
| 21 | Appalachian Wilderness Camp (12501) | GA | Closed | 2005-10-01 | Not listed | State of Georgia v. Chapman, Binford, Desing et al. | Yes | 6 counselors indicted for felony murder, cruelty, involuntary manslaughter; judge dismissed all charges June 2007 | [KOP Record](https://kidsoverprofits.org/facility/appalachian-wilderness-camp-ga/) |
| 22 | Miami Dade Regional Juvenile Detention Center (11199) | FL | Open | 2004-01-01 | Not listed | State of Florida v. Loperfido and Demeritte | Yes | 2 nurses indicted for aggravated manslaughter and third-degree murder; Demeritte pleaded guilty 2009 to misdemeanor culpable negligence, probation, surrendered license | [KOP Record](https://kidsoverprofits.org/facility/miami-dade-regional-juvenile-detention-center-fl/) |
| 23 | Skyline Journey (10519) | UT | Closed | 2002-10-01 | Not listed | State of Utah v. Mark Wardle and Leigh Hale | Yes | Supervisor and lead counselor charged with child-abuse homicide; final disposition unrecorded in database | [KOP Record](https://kidsoverprofits.org/facility/skyline-journey-ut/) |
| 24 | America's Buffalo Soldiers Boot Camp (12174) | AZ | Closed | 2001-08-01 | Not listed | State of Arizona v. Charles Long | Yes | Founder convicted Jan 2005 of reckless manslaughter and aggravated assault; 6 years state prison (released Feb 2010) | [KOP Record](https://kidsoverprofits.org/facility/americas-buffalo-soldiers-boot-camp-az/) |
| 25 | Chamberlain International School (11982) | MA | Open | 1999-01-01 | Not listed | Commonwealth of Massachusetts v. Staff Member | Yes | Staff member convicted of vehicular homicide in fatal speeding crash | [KOP Record](https://kidsoverprofits.org/facility/chamberlain-international-school-ma/) |
| 26 | Challenger Foundation (10416) | UT | Closed | 1990-08-01 | Not listed | State of Utah v. Stephen Cartisano | Yes | Founder acquitted by jury in 1992 of negligent homicide and child abuse; Utah barred him from running youth programs | [KOP Record](https://kidsoverprofits.org/facility/challenger-foundation-ut/) |
| 27 | Kurn Hattin Homes for Children (12138) | VT/NH | Open | Not listed | `213-2021-CR-00030` | State v. Davis (Mark W. Davis) | No | Indicted in Cheshire County, NH on 4 counts possession of child sexual abuse images; status unknown in database | [Court Filing](https://www.scribd.com/embeds/536768764/content?start_page=1&view_mode=scroll&access_key=key-thluEoHsy2oFshnIOWlk) |
| 28 | Midwest Academy (13398) | IA | Closed | Not listed | Not listed (appellate `21-1211`, `23-1928`) | State of Iowa v. Benjamin G. Trane | No | Convicted Dec 2017 of assault with intent to commit sexual abuse, counselor sexual exploitation, child endangerment; 9 years prison, affirmed by Iowa Supreme Court | [Iowa Courts](https://www.iowacourts.gov/iowa-courts/supreme-court/supreme-court-opinions/case/21-1211) |

### 11. Dalton Regional Youth Detention Center (GA)

- **Facility and status.** Dalton Regional Youth Detention Center (`facility_id` 100237), Dalton, GA (juvenile detention facility). Status Open.
- **Operator, NPPES, and Form 990 links.** Publicly operated by Georgia Department of Juvenile Justice. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `State of Georgia v. Five Former Dalton RYDC Employees` (`case_id` `state-crim-dalton-rydc-ga-2023`). Court Superior Court of Whitfield County, Georgia. Docket number not listed in database record. Date filed `2023-01-01` (2023 indictment year).
- **Defendants and roles.** Five former employees spanning frontline and facility management (guards, a nurse, and the facility director).
- **Charges.** Cruelty to children following the August 2022 death of 16-year-old Alexis Sluder at Elbert Shaw / Dalton RYDC.
- **Verified outcome.** Dismissed in 2026.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Alexis Sluder, 2022); 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/dalton-regional-youth-detention-center-ga/)

### 12. Guiding Hands School (CA)

- **Facility and status.** Guiding Hands School (`facility_id` 9962), El Dorado Hills, CA. Status Closed.
- **Operator, NPPES, and Form 990 links.** Operated by Guiding Hands School, Inc. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `People of the State of California v. Kimberly Wohlwend, Cindy Keller, and Staranne Meyers (Guiding Hands School)` (`case_id` `state-crim-guiding-hands-ca-2022`). Court Superior Court of California, County of El Dorado. Docket number `22CR0972`. Date filed `2022-07-01` (July 2022 grand jury indictment).
- **Defendants and roles.** Kimberly Wohlwend (teacher, frontline staff), Cindy Keller (executive director, facility director), and Staranne Meyers (principal, facility supervisor).
- **Charges.** Involuntary manslaughter and child abuse / failure to seek medical care following the November 30, 2018 prone-restraint death of 13-year-old student Max Benson.
- **Verified outcome.** May 2025 guilty pleas. Teacher Kimberly Wohlwend pleaded guilty to felony involuntary manslaughter; executive director Cindy Keller and principal Staranne Meyers pleaded guilty to misdemeanor child abuse.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Max Benson, 2018, restraint); 0 linked state licenses or severe citations; 2 verified federal civil lawsuits (`Langley v. Guiding Hands School`, `2:19-cv-02265`, and `Marques v. Guiding Hands School, Inc.`, `2:22-cv-00150`).
- **Official sources.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/guiding-hands-school-ca/) and [Davis Vanguard Grand Jury Report](https://www.davisvanguard.org/2022/07/el-dorado-grand-jury-indicts-guiding-hands-school-staff-in-death-of-13-year-old-student/)

### 13. Agape Baptist Academy (MO)

- **Facility and status.** Agape Baptist Academy (`facility_id` 11361), 12998 E 1400 Rd, Stockton, MO 65785 (Christian boarding school, opened 1990, closed 2023). Status Closed.
- **Operator, NPPES, and Form 990 links.** Operated by Agape Baptist Church, Inc. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `State of Missouri v. Agape Boarding School Staff and Dr. David Smock` (`case_id` `state-crim-agape-mo-2021`). Court Circuit Court of Cedar County, Missouri. Docket number not listed in database record. Date filed `2021-09-01` (September 2021 filings).
- **Defendants and roles.** Five frontline staff members and long-time facility physician Dr. David Smock (frontline staff and clinician).
- **Charges.** Third-degree assault (low-level felony assault) against five staff members, and felony child sexual abuse indictments against physician Dr. David Smock following state abuse investigations. Unrelated to the facility's documented wrongful-death suit.
- **Verified outcome.** Five staff assault charges were later dismissed or resolved; Dr. David Smock faced felony child sexual abuse indictments (final disposition not recorded in database); the school permanently closed in 2023.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Jason Britt, documented via wrongful-death suit `The Estate of Jason Britt and Kathleen Britt v. Agape Baptist Church, Inc. d/b/a Agape Boarding School`, `6:23-cv-03316-MDH`); 0 linked state licenses or severe citations; 1 verified federal civil lawsuit (the Britt wrongful-death action).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/agape-baptist-academy-mo/)

### 14. Lakeside Academy (MI)

- **Facility and status.** Lakeside Academy (`facility_id` 100098), 3921 Oakland Dr, Kalamazoo, MI 49008 (opened 1907, closed 2020). Status Closed.
- **Operator, NPPES, and Form 990 links.** Corporate operator listed in `facilities` is Sequel TSI. Linked in `facility_nppes_matches` to `LAKESIDE FOR CHILDREN` (NPI `1750618419`, authorized official `DON NITZ`, Board Administrator) and in `facility_990_matches` to `Lakeside For Children` (EIN `38-1360532`, 2023 revenue `$156,053`, officer compensation `$0`, CEO Sam Lealofi). No state license match.
- **Case identifiers.** `People of the State of Michigan v. Michael Mosley, Zachary Solis, and Heather McLogan (Lakeside Academy)` (`case_id` `state-crim-lakeside-academy-mi-2020`). Court 9th Circuit Court, Kalamazoo County, Michigan. Docket number not listed in database record. Date filed `2020-06-24`.
- **Defendants and roles.** Direct-care staff members Michael Mosley and Zachary Solis, and nurse Heather McLogan (all frontline staff/clinicians; no Sequel TSI corporate executives charged).
- **Charges.** Involuntary manslaughter and second-degree child abuse following the April 29, 2020 fatal floor restraint of 16-year-old Cornelius Fredericks after he threw a sandwich in the cafeteria.
- **Verified outcome.** Convicted / sentenced via pleas resulting in probation and jail terms (death notes cite 2023 reporting of probation sentences).
- **Deaths, severe citations, and civil cases.** 1 documented student death (Cornelius Fredericks, age 16, 2020 restraint); 0 linked state licenses or severe citations; 1 verified federal wrongful-death lawsuit (`Tenia Goshay, Personal Representative of the Estate of Cornelius Frederick v. Lakeside for Children d/b/a Lakeside Academy, et al.`, `1:21-cv-00848-RJJ-RSK`).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/lakeside-academy-mi/)

### 15. Northwest Academy (ID Slug Linked to NV Campus Prosecution)

- **Facility and status.** Linked in `facility_court_matches` to `Northwest Academy` (`facility_id` 9691), 378 Emerson Lane, Bonners Ferry, ID 83805 (therapeutic boarding school, opened 1994, closed 2018; Status Closed). **Linkage caveat:** the criminal complaint actually prosecutes the owners of a separate facility named Northwest Academy at `1492 South Highway 373, Amargosa Valley, Nevada`.
- **Operator, NPPES, and Form 990 links.** Facility `9691` in Idaho lists operators CEDU and Universal Health Services (UHS) and joins in `facility_nppes_matches` to `UHS OF KOOTENAU RIVER INC` (NPI `1780759068`, authorized official `STEVE FILTON`, CFO SR VP). Neither UHS nor Steve Filton is a defendant in the Nevada criminal case, which concerns Patricia and Marcel Chappuis's Amargosa Valley, Nevada campus. No Form 990 link and no state license match.
- **Case identifiers.** `State of Nevada v. Patricia Chappuis, et al.` (`case_id` `kop-lawsuit-49`). Court Justice Court of Beatty Township, Nye County, Nevada. Docket number `19CR00069B`. Date filed `2019-08-06`.
- **Defendants and roles.** Patricia Lynn Chappuis and Marcel Claude Chappuis, married owners and operators of Northwest Academy in Amargosa Valley, Nevada (single-campus owners).
- **Charges.** Forty-five Category B felony counts of child abuse or neglect under NRS 200.508(1)(b)(1) (one count per enrolled child, roughly ages 11 to 17) alleging failure between February 2018 and February 2019 to provide safe drinking water and failure to screen and supervise staff to protect children from physical and verbal abuse. Unrelated to the 2009 death documented at Idaho `facility_id` 9691.
- **Verified outcome.** Resolved by July 19, 2021 plea agreement. Marcel Chappuis pleaded no contest to two misdemeanor counts of disturbing the peace ($2,000 fine); Patricia Chappuis waived preliminary hearing and agreed to plead guilty to one gross misdemeanor count in Tonopah district court ($2,000 fine). Prosecutors agreed not to seek jail time or probation, and all 45 felony counts against each defendant were dropped.
- **Deaths, severe citations, and civil cases.** 1 documented student death attached to Idaho `facility_id` 9691 (2009 Luis Ferreiro, age 18; unrelated to this Nevada prosecution); 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official sources.** [Nye County Criminal Complaint PDF (19CR00069B)](https://kidsoverprofits.org/wp-content/uploads/PATRICIA-CHAPPUIS-19CR00069B.pdf), [Pahrump Valley Times](https://pvtimes.com/news/plea-deal-allows-married-owners-of-northwest-academy-to-avoid-prison-102238/), and [Las Vegas Review-Journal](https://www.reviewjournal.com/crime/courts/2-years-later-plea-deal-decimates-northwest-academy-child-abuse-case-2402553/)

### 16. Children's Farm Home (OR)

- **Facility and status.** Children's Farm Home (`facility_id` 12342), 4455 NE Hwy 20, Corvallis, OR 97330 (Psychiatric Residential Treatment Facility, opened 1923). Status Open.
- **Operator, NPPES, and Form 990 links.** Operated by Trillium Family Services, Inc. Linked in `facility_990_matches` to `Trillium Family Services Inc` (EIN `93-0386966`, 2024 latest revenue `$71,015,740`, officer compensation `$1,658,729`; 2023 CEO Jamie Vandergon `$391,544`, Chief Medical Officer Cindy Smith `$441,771`). Linked in `facility_nppes_matches` to 7 NPIs at the Corvallis address (`1316123326`, `1457539462`, `1760827182`, `1811108780`, `1922209121`, `1942401781`, `1992873004`, authorized officials Suzy Venzke, Marc Smith, Joshua Lennon Sweeney, Erica Bauer, Walker Cook Vave, and Lynae Michelle Edmonds). No state license match.
- **Case identifiers.** `State of Oregon v. Children's Farm Home Staff Member` (`case_id` `state-crim-childrens-farm-home-or-2017`). Court Circuit Court of the State of Oregon, Benton County. Docket number not listed in database record. Date filed `2017-01-01` (2017 indictment year).
- **Defendants and roles.** Unnamed frontline staff member (worker responsible for suicide safety checks).
- **Charges.** Second-degree criminal mistreatment after required suicide safety checks lapsed prior to the August 15, 2016 hanging death of a 15-year-old resident known to be suicidal.
- **Verified outcome.** Indicted in 2017; entered a no-contest plea to second-degree criminal mistreatment and received a diversion/probation disposition.
- **Deaths, severe citations, and civil cases.** 1 documented student death in `facilities.deaths` (death notes describe the August 2016 suicide and also cite a May 2011 suicide from a community wiki); 0 linked state licenses or severe citations; 1 historical federal civil lawsuit (`Doe v. Childrens Farm Home`, `6:93-cv-06335`, filed 1993).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/childrens-farm-home-or/)

### 17. Allendale Association (IL)

- **Facility and status.** Allendale Association (`facility_id` 13451), 600 West Grand Ave, Lake Villa, IL 60046 (opened 1897). Status Open.
- **Operator, NPPES, and Form 990 links.** Operated by The Allendale Association. Linked in `facility_990_matches` to `The Allendale Association` (EIN `36-2177140`, 2024 latest revenue `$30,223,651`, officer compensation `$645,211`, President and CEO Jason Keeler `$221,364`). Linked in `facility_nppes_matches` to 7 NPIs (`1548744972` best address match plus 6 additional organizational NPIs, all listing authorized official `CHRISTOPHER ANTHONY SCHRANTZ`, Chief Financial Officer). No state license match.
- **Case identifiers.** `People of the State of Illinois v. James Davis (Allendale Association)` (`case_id` `state-crim-allendale-il-2016`). Court Circuit Court of the Nineteenth Judicial Circuit, Lake County, Illinois. Docket number not listed in database record. Date filed `2016-05-01` (May 2016 charges).
- **Defendants and roles.** Employee James Davis (frontline staff; death notes also mention a second charged employee named Serak).
- **Charges.** Involuntary manslaughter and obstruction of justice following the March 2016 restraint asphyxiation death of 16-year-old resident Shaquan Allen.
- **Verified outcome.** In 2017, James Davis pleaded guilty to obstruction of justice in exchange for prison time, and the involuntary manslaughter charge was dropped.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Shaquan Allen, age 16, 2016 restraint); 0 linked state licenses or severe citations; 1 federal civil lawsuit (`Morgan v. Allendale Association/Bradley Counseling Center`, `1:09-cv-02025`, filed 2009).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/allendale-association-il/)

### 18. Youth Care of Utah (UT)

- **Facility and status.** Youth Care of Utah (`facility_id` 10345), 12595 Minuteman Drive, Draper, UT 84020 (Residential Treatment Center, opened 1989). Status Open.
- **Operator, NPPES, and Form 990 links.** Listed operators in `facilities` are Acadia HealthCare (current) and Aspen Education Group (past, owner at the time of the 2007 death). Linked in `facility_nppes_matches` to `YOUTH CARE OF UTAH, INC.` (NPI `1083767297`, authorized official `TRINA PACKARD`, Executive Director). No Form 990 link (for-profit operator) and no state license match.
- **Case identifiers.** `State of Utah v. Deborah Cole and Jorge Ramirez (Youth Care of Utah)` (`case_id` `state-crim-youth-care-ut-2007`). Court Third District Court, Salt Lake County, Utah. Docket number not listed in database record. Date filed `2007-10-01` (October 2007 charges).
- **Defendants and roles.** Counselors Deborah Cole and Jorge Ramirez (frontline staff).
- **Charges.** Third-degree felony abuse or neglect of a disabled child following the June 2007 death of 14-year-old Brendan Blum from an untreated twisted bowel.
- **Verified outcome.** Charges filed in October 2007; facility placed on state licensing probation. Final court disposition for Cole and Ramirez is not recorded in `data/rainy_city_labs.sqlite`.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Brendan Blum, age 14, 2007 medical); 0 linked state licenses or severe citations; 1 earlier federal civil opinion (`S.U. Ex Rel. Feldman v. Youth Care of Utah, Inc.`, `2:04-cv-00933`, filed 2004).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/youth-care-of-utah-ut/)

### 19. Bowling Brook Preparatory School (MD)

- **Facility and status.** Bowling Brook Preparatory School (`facility_id` 13723), 999 Crouse Mill Rd, Keymar, MD 21757 (closed 2007). Status Closed.
- **Operator, NPPES, and Form 990 links.** Operated as Bowling Brook Preparatory School until its 2007 closure. **Campus-reuse caveat:** SQLite links `13723` by street address to successor operator `RITE OF PASSAGE INC` (NPI `1760625420`, authorized official `ELIZABETH A ELLIOTT`, School Nurse) and by campus succession to `Silver Oak Academy` (EIN `27-0407260`, 2024 revenue `$0`). Those successor entities did not operate Bowling Brook in January 2007. No state license match.
- **Case identifiers.** `State of Maryland v. Five Former Bowling Brook Preparatory School Counselors` (`case_id` `state-crim-bowling-brook-md-2007`). Court Circuit Court for Carroll County, Maryland. Docket number not listed in database record. Date filed `2007-06-01` (June 2007 charges).
- **Defendants and roles.** Five former counselors (frontline staff).
- **Charges.** Reckless endangerment for waiting more than 40 minutes to contact 911 after 17-year-old Isaiah Simmons III died on January 23, 2007 following a multi-hour prone restraint.
- **Verified outcome.** Prosecutors dropped all charges in March 2012.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Isaiah Simmons III, age 17, 2007 restraint); 0 linked state licenses or severe citations; 0 linked civil court cases in `court_cases` (death notes reference a 2008 wrongful-death suit).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/bowling-brook-preparatory-school-md/)

### 20. Hope Youth Ranch (LA)

- **Facility and status.** Hope Youth Ranch (`facility_id` 13772), Minden, LA. Status Closed.
- **Operator, NPPES, and Form 990 links.** Operated by Hope Youth Ranch. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `State of Louisiana v. Anthony Combs, Arthur Henderson III, and Kelton Greenard (Hope Youth Ranch)` (`case_id` `state-crim-hope-youth-ranch-la-2006`). Court 26th Judicial District Court, Webster Parish, Louisiana and Louisiana Second Circuit Court of Appeal. Appellate docket number `44,772-KA` (confirmed via CourtListener opinions sweep). Date filed `2006-02-01` (February 2006 indictment).
- **Defendants and roles.** Eight Hope Youth Ranch workers indicted by a Webster Parish grand jury, including Anthony Combs, Arthur Henderson III, and Kelton Greenard (frontline staff).
- **Charges.** Negligent homicide and cruelty to a juvenile following the September 2005 heatstroke and dehydration death of 12-year-old Alex Harris during forced punishment runs.
- **Verified outcome.** Three employees were convicted in 2008 of negligent homicide and cruelty to a juvenile. In November 2009, the Louisiana Second Circuit (`State v. Kelton Greenard`, `44,772-KA`) reversed the negligent homicide convictions while upholding the cruelty to a juvenile convictions.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Alex Harris, 2005 heatstroke/dehydration); 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official sources.** [CourtListener LA 2nd Cir. Opinion (State v. Kelton Greenard)](https://www.courtlistener.com/opinion/1553875/state-v-kelton-greenard/) and [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/hope-youth-ranch-la/)

### 21. Appalachian Wilderness Camp (GA)

- **Facility and status.** Appalachian Wilderness Camp (`facility_id` 12501), Cleveland, GA. Status Closed.
- **Operator, NPPES, and Form 990 links.** Listed in `court_cases` under Georgia Department of Juvenile Justice / Appalachian Wilderness Camp. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `State of Georgia v. Ryan Chapman, Paul Binford, Mathew Desing, Torbin Vining, Johnny Farris, and Phillip Elliott` (`case_id` `state-crim-appalachian-wilderness-ga-2005`). Court Superior Court of White County, Georgia. Docket number not listed in database record. Date filed `2005-10-01` (October 2005 grand jury indictment).
- **Defendants and roles.** Six camp counselors: Ryan Chapman, Paul Binford, Mathew Desing, Torbin Vining, Johnny Farris, and Phillip Elliott (frontline staff).
- **Charges.** Felony murder, second-degree cruelty to children, and involuntary manslaughter after 13-year-old Travis Parker died on April 20, 2005 during a 90-minute prone physical restraint while his asthma inhaler was withheld.
- **Verified outcome.** A White County judge dismissed all charges in June 2007.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Travis Parker, age 13, 2005 restraint); 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/appalachian-wilderness-camp-ga/)

### 22. Miami Dade Regional Juvenile Detention Center (FL, State Death Case)

- **Facility and status.** Miami Dade Regional Juvenile Detention Center (`facility_id` 11199), 3300 NW 27th Ave, Miami, FL 33142. Status Open.
- **Operator, NPPES, and Form 990 links.** Publicly operated by Florida Department of Juvenile Justice (DJJ). Linked in `facility_license_matches` to two Florida DJJ records (`FL:kop:4308`, Active, Major Shannon Grant, and `FL:kop:14470`), both with 0 citations. No NPPES match and no Form 990 match.
- **Case identifiers.** `State of Florida v. Gaile Tucker Loperfido and Dianne Marie Demeritte (Miami-Dade RJDC)` (`case_id` `state-crim-miami-dade-rjdc-fl-2004`). Court Circuit Court of the Eleventh Judicial Circuit, Miami-Dade County, Florida. Docket number not listed in database record. Date filed `2004-01-01` (January 2004 indictment).
- **Defendants and roles.** Contract nurses Gaile Tucker Loperfido and Dianne Marie Demeritte (frontline clinical staff).
- **Charges.** Aggravated manslaughter, third-degree murder, and culpable negligence following the June 2003 death of 17-year-old Omar Paisley from a ruptured appendix.
- **Verified outcome.** Nurse Dianne Marie Demeritte pleaded guilty in 2009 to misdemeanor culpable negligence, received probation, and surrendered her nursing license. Co-defendant Gaile Tucker Loperfido's final outcome is not recorded in `data/rainy_city_labs.sqlite`.
- **Deaths, severe citations, and civil cases.** 2 documented student deaths (2003 Omar Paisley and 2015 Elord Revolte); 0 severe state citations; also carries a separate 2018 federal criminal indictment (`doj-miami-dade-rjdc-johnson-2018`, Profile 7 above); 0 civil court cases in `court_cases` (death notes cite a $1.45M settlement).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/miami-dade-regional-juvenile-detention-center-fl/)

### 23. Skyline Journey (UT)

- **Facility and status.** Skyline Journey (`facility_id` 10519), Nephi, UT (opened 2001, closed 2003). Status Closed.
- **Operator, NPPES, and Form 990 links.** Operated as Skyline Journey. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `State of Utah v. Mark Wardle and Leigh Hale (Skyline Journey)` (`case_id` `state-crim-skyline-journey-ut-2002`). Court Fourth District Court, Millard County, Utah. Docket number not listed in database record. Date filed `2002-10-01` (October 2002 charges).
- **Defendants and roles.** Program manager / supervisor Mark Wardle (facility-level supervisor) and lead counselor Leigh Hale (frontline lead staff).
- **Charges.** Child-abuse homicide following the July 13, 2002 hyperthermia death of 14-year-old Ian August during a Utah wilderness hike.
- **Verified outcome.** Charges filed in October 2002; final court disposition is not recorded in `data/rainy_city_labs.sqlite`. The program closed in 2003.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Ian August, age 14, 2002 heat stroke); 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/skyline-journey-ut/)

### 24. America's Buffalo Soldiers Boot Camp (AZ)

- **Facility and status.** America's Buffalo Soldiers Boot Camp (`facility_id` 12174), Phoenix, AZ. Status Closed.
- **Operator, NPPES, and Form 990 links.** Operated by America's Buffalo Soldiers Re-Enactors Association. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `State of Arizona v. Charles Long (America's Buffalo Soldiers Boot Camp)` (`case_id` `state-crim-buffalo-soldiers-az-2001`). Court Superior Court of Arizona, Maricopa County. Docket number not listed in database record. Date filed `2001-08-01` (August 2001 charges).
- **Defendants and roles.** Charles Long, founder and camp director (single-campus founder/director).
- **Charges.** Second-degree murder (charged), reckless manslaughter (convicted), and aggravated assault (convicted) following the July 2001 heatstroke, dehydration, and near-drowning death of 14-year-old Anthony Haynes.
- **Verified outcome.** Convicted by a Maricopa County jury in January 2005 of reckless manslaughter and aggravated assault; sentenced to 6 years in state prison (released February 2010).
- **Deaths, severe citations, and civil cases.** 1 documented student death (Anthony Haynes, age 14, 2001 heatstroke/dehydration); 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/americas-buffalo-soldiers-boot-camp-az/)

### 25. Chamberlain International School (MA)

- **Facility and status.** Chamberlain International School (`facility_id` 11982), 1 Pleasant St, Middleborough, MA 02346 (Therapeutic Boarding/Day School, opened 1976). Status Open.
- **Operator, NPPES, and Form 990 links.** Linked in `facility_nppes_matches` to `FREDERIC L CHAMBERLAIN CENTER INC` (NPI `1881086254`, authorized official `MELISSA S CONNORS`, Program Director) and in `facility_990_matches` to `Frederic L Chamberlain Center Inc` (EIN `04-2593666`, 2024 latest revenue `$10,924,849`; 2023 President William Doherty `$339,002`). No state license match.
- **Case identifiers.** `Commonwealth of Massachusetts v. Chamberlain International School Staff Member` (`case_id` `state-crim-chamberlain-ma-1999`). Court Massachusetts Trial Court (Plymouth County). Docket number not listed in database record. Date filed `1999-01-01` (around 1999).
- **Defendants and roles.** Unnamed staff member driving the vehicle (frontline staff).
- **Charges.** Vehicular homicide following a fatal speeding crash that killed a 16-year-old student around 1999.
- **Verified outcome.** Convicted of vehicular homicide (sentence length not recorded in `data/rainy_city_labs.sqlite`).
- **Deaths, severe citations, and civil cases.** 1 documented student death (16-year-old student, around 1999); 0 linked state licenses or severe citations; 1 federal civil rights lawsuit (`Disability Law Center, Inc. v. F.L. Chamberlain International School`, `1:15-cv-11888`, filed 2015).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/chamberlain-international-school-ma/)

### 26. Challenger Foundation (UT)

- **Facility and status.** Challenger Foundation (`facility_id` 10416), Kane County / Escalante, UT (opened 1988, closed 1990). Status Closed.
- **Operator, NPPES, and Form 990 links.** Operated by Challenger Foundation. No NPPES match, no Form 990 match, and no state license match.
- **Case identifiers.** `State of Utah v. Stephen Cartisano (Challenger Foundation)` (`case_id` `state-crim-challenger-ut-1990`). Court Sixth District Court, Kane County, Utah. Docket number not listed in database record. Date filed `1990-08-01` (August 1990 charges).
- **Defendants and roles.** Founder/owner Stephen Cartisano (single-campus founder) and a field director.
- **Charges.** Negligent homicide and child abuse after 16-year-old Kristen Chase died of exertional heatstroke on June 27, 1990 during a desert hike.
- **Verified outcome.** Acquitted by a jury in 1992 of negligent homicide and child abuse; Utah permanently barred Stephen Cartisano from operating youth programs.
- **Deaths, severe citations, and civil cases.** 1 documented student death (Kristen Chase, age 16, 1990 heatstroke); 0 linked state licenses or severe citations; 0 linked civil court cases in `court_cases` (death notes cite a 1995 civil settlement).
- **Official source.** [Kids Over Profits Facility Record](https://kidsoverprofits.org/facility/challenger-foundation-ut/)

### 27. Kurn Hattin Homes for Children (VT Facility, NH Prosecution)

- **Facility and status.** Kurn Hattin Homes for Children (`facility_id` 12138), Westminster, VT (opened 1894). Status Open.
- **Operator, NPPES, and Form 990 links.** No NPPES match, no Form 990 match, and no state license match in SQLite.
- **Case identifiers.** `State v. Davis` (`case_id` `kop-lawsuit-163`, merging five KOP docket cards for Cheshire County indictment and arraignment filings). Court Superior Court in Keene, Cheshire County, New Hampshire. Docket number `213-2021-CR-00030` (2021 docket year; `date_filed` field is blank in SQLite).
- **Defendants and roles.** Mark W. Davis (job title is not specified in `data/rainy_city_labs.sqlite`; no executive or corporate officer role is stated).
- **Charges.** Four counts of possession of child sexual abuse images (classified under `sexual_abuse` in `claims_json`).
- **Verified outcome.** Status is `unknown` and `outcome` is blank in `data/rainy_city_labs.sqlite` beyond the Cheshire County indictment and arraignment filings.
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official source.** [Cheshire County Court Filing (Scribd Embed via KOP)](https://www.scribd.com/embeds/536768764/content?start_page=1&view_mode=scroll&access_key=key-thluEoHsy2oFshnIOWlk)

### 28. Midwest Academy (IA)

- **Facility and status.** Midwest Academy (`facility_id` 13398), 2416 340th St., Keokuk, IA 52632 (Specialty Boarding School, opened 2003, closed 2016). Status Closed.
- **Operator, NPPES, and Form 990 links.** Listed in `facilities` as affiliated with World Wide Association of Specialty Programs and Schools (WWASPS). Linked in `facility_nppes_matches` to `MIDWEST ACADEMY, LLC` (NPI `1811354400`, authorized official listed literally in CMS NPPES as `TO BE DETERMINED`, title `unknown`). No Form 990 link (for-profit LLC) and no state license match.
- **Case identifiers.** `State of Iowa v. Benjamin G. Trane` (`case_id` `kop-lawsuit-50`). Court Iowa District Court for Lee (South) County and Iowa Supreme Court. Trial docket number not listed in SQLite (`date_filed` blank; charges followed 2016 searches); Iowa Supreme Court opinion citations `934 N.W.2d 447 (Iowa 2019)`, `No. 21-1211` (January 6, 2023), and `No. 23-1928` (January 31, 2025).
- **Defendants and roles.** Benjamin G. Trane, founder and owner/operator of Midwest Academy (single-campus founder/owner).
- **Charges.** Sexual abuse in the third degree (convicted of the lesser offense of assault with intent to commit sexual abuse), sexual exploitation by a counselor or therapist (pattern, practice, or scheme), and child endangerment after a female student reported sexual abuse and two male students reported physical abuse in 2015, followed by January and February 2016 law enforcement searches.
- **Verified outcome.** Convicted by a jury in Keokuk on December 22, 2017 on all three counts. Sentenced May 10, 2018 to 9 years in state prison, 10 years of supervised release, and sex offender registration. Convictions were affirmed by the Iowa Supreme Court in 2019 and on January 6, 2023 (`No. 21-1211`); Trane reported to Lee County jail in March 2023 to begin his sentence. On January 31, 2025 (`No. 23-1928`), the Iowa Supreme Court reversed a postconviction grant of a new trial on the child endangerment count.
- **Deaths, severe citations, and civil cases.** 0 documented student deaths; 0 linked state licenses or severe citations; 0 linked civil court cases.
- **Official sources.** [Iowa Supreme Court Opinion No. 21-1211](https://www.iowacourts.gov/iowa-courts/supreme-court/supreme-court-opinions/case/21-1211) and [Iowa Supreme Court Opinion (FindLaw)](https://caselaw.findlaw.com/court/ia-supreme-court/116888726.html)

## County Trial Court Data Boundary

The 28 cases documented above represent a verified floor across public federal PACER/RECAP dockets, federal and state appellate opinions, Department of Justice press releases, HHS OIG exclusions, Kids Over Profits litigation records, and verified county death prosecutions. They are not a complete census of every local criminal complaint ever filed in the United States against staff at a youth residential facility.

Most physical abuse, sexual assault, child endangerment, and negligent homicide offenses inside private youth residential facilities are state crimes prosecuted by local district attorneys across roughly 3,143 county trial court systems. County trial courts do not publish a unified national search API or bulk criminal docket feed, and many restrict or seal records involving minor victims. An authenticated CourtListener REST API v4 token provides structured coverage of federal RECAP dockets and federal and state appellate opinions, and does not index unappealed county trial-court criminal dockets nationwide.

Within that data boundary, two empirical facts hold after the complete authenticated sweep. First, federal criminal prosecution and federal healthcare abuse exclusion are nearly nonexistent across this sector (10 federal criminal cases across 5,171 facilities, 7 of them at public juvenile detention centers, only 1 linked to a facility with severe state inspection citations, only 1 prosecuting a student death, and 0 `1128(a)(2)` HHS OIG patient-abuse exclusions). Second, even among the 206 facilities where a child died and media, state investigators, and families tracked the aftermath closely, only 14 facilities (6.80%) saw any documented death-related criminal prosecution, 4 of those 14 ended in dismissal or acquittal, and zero prosecutions reached a corporate parent executive at any national youth residential chain.
