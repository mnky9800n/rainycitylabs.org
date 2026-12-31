# Nonprofit Executives, Federal Authorized Officials, and Student Deaths

This report answers two questions using read-only queries against `data/rainy_city_labs.sqlite` (built `2026-12-31T02:08:38Z`) paired with public records and verified news reporting.

1. Who are the named executives running the nonprofit operators absorbing billions in revenue, how much are they paid, and how many documented student deaths, sexual-abuse citations or lawsuits, and severe state citations occurred at facilities linked to their organizations?
2. Who are the CMS NPPES authorized officials who signed federal enrollments for facilities with documented student deaths, and for key officials and nonprofit CEOs tied to deaths or severe harm, did they issue a public response, accept responsibility, keep their jobs, move to another facility, retire, or face termination or criminal charges?

## Core Findings

Across 5,171 tracked facilities, 1,399 facilities match 988 IRS Form 990 nonprofit organizations. Those 988 organizations reported $25,274,571,169 in combined latest ProPublica-indexed annual revenue and $388,558,778 in officer compensation. Removing 10 general, children's, or specialty hospital systems (`NTEE E2*`) that match a single youth behavioral unit leaves 978 non-hospital nonprofits absorbing $16,788,565,881 in latest annual revenue and $348,094,772 in officer compensation. Within those 978 non-hospital nonprofits, 22 individuals received $1,000,000 or more in their latest parsed XML filing, 147 received $500,000 or more, and 780 received $250,000 or more. Facilities matched to IRS Form 990 nonprofits account for 57 documented student deaths across 46 facilities, 9,393 state inspection citations, 4,171 severe citations across 265 organizations, and 69 sexual-abuse-flagged citations across 39 organizations.

Across all 206 facilities with documented student deaths (261 deaths total), 106 facilities (133 deaths) match at least one CMS NPPES organizational NPI. Those 106 matched death facilities are linked to 128 unique authorized officials after merging punctuation and middle-initial variants, fixing two CMS spelling errors, and separating one common-name collision (`John Turner` in Tennessee vs Arizona). Of those 106 matched death facilities, 71 remain Open (67.0%), 34 are Closed, and 1 has Unknown status. Eighty-four of the 128 authorized officials are tied to at least one death facility that remains Open.

Among 22 key executives and authorized officials verified against public records in Part 3, zero faced criminal charges for a student death. Most kept their executive roles, retired on their own schedules, or moved into other behavioral health programs. When corporate leaders did lose jobs or face legal jeopardy, it came from financial or fraud disputes (such as Sovereign Health CEO Tonmoy Sharma's federal healthcare fraud indictment and ViaQuest founder Rich Johnson's removal in a Delaware Chancery embezzlement suit) or from contract and license collapses after prolonged external scrutiny (such as Southwest Key founder Juan Sanchez stepping down in 2019 and Trails Carolina closing after North Carolina revoked its license in May 2024).

## Part 1 Nonprofit Executives, Compensation, and Facility Harm

### Aggregate Financial Scale and Filing Structure

The database stores two complementary IRS Form 990 revenue layers. The `irs990_orgs` summary table stores `latest_totrevenue` from the latest ProPublica-indexed PDF filing, while `irs990_filings` and `irs990_people` also include newer IRS XML e-file returns where available. Both are reported below where revenue shifted materially between periods (for example, Southwest Key Programs fell from $921,510,747 in FY ending August 2024 to $496,116,551 in FY ending August 2025 after federal shelter placements halted, while Youth Villages grew from $483,465,306 in FY ending June 2025 to $548,174,615 in FY ending June 2026).

| Nonprofit Cohort in SQLite | Organizations | Combined Latest Revenue (`irs990_orgs`) | Officer Compensation Line | Notes |
| --- | ---: | ---: | ---: | --- |
| All matched IRS Form 990 organizations | 988 | $25,274,571,169 | $388,558,778 | Includes 10 large hospital systems (`NTEE E2*`) matched to 1-4 youth behavioral units |
| Non-hospital nonprofits (excluding `NTEE E2*`) | 978 | $16,788,565,881 | $348,094,772 | Includes Sea Mar Community Health Centers ($561.9M) and dedicated youth/behavioral nonprofits |
| Dedicated youth, behavioral, and human-services nonprofits (excluding `E2*` and `E32*`) | 976 | $16,226,706,325 | $342,932,617 | Core nonprofit youth residential, foster care, and behavioral health sector |

Across all 1,399 facilities linked to IRS Form 990 organizations, 444 facilities hold state inspection records totaling 9,393 distinct citations, 4,171 distinct severe citations, and 69 distinct citations flagged `flag_sexual = 1`.

### Major Dedicated Youth-Care and Behavioral Nonprofits

Table 1.1 profiles 33 major dedicated youth-care and behavioral nonprofits by revenue, executive pay, matched facilities, deaths, state citations, and court cases. Where `court_cases` contains additional operator-level filings not tied to a single `facility_id` (such as Southwest Key's federal criminal prosecution of a shelter worker or Devereux Foundation's 14 operator-level civil and False Claims Act cases), those operator-level counts are noted alongside facility-linked counts.

| Nonprofit Organization | EIN | State | Latest Revenue (`irs990_orgs` / Newer XML) | Top Compensated Executive (Year, Pay) | Matched Facilities | Deaths | Severe Citations | Sexual Citations | Linked Court Cases (+ Operator-Level) |
| --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| Southwest Key Programs Inc | `74-2481167` | TX | $921,510,747 (2024) / XML 202508 $496,116,551 | Anselmo Villarreal, President & CEO (2024, $1,166,741) | 1 | 0 | 0 | 0 | 0 (+1 fed crim, +1 DOJ civil sex-abuse suit) |
| Devereux Foundation | `23-1390618` | PA | $494,170,417 (2024) / XML 202506 $507,919,260 | Carl E. Clark, Chair, President & CEO (2024, $871,262) | 46 | 3 | 23 | 2 | 1 (+14 operator-level: 13 civil, 1 $7.75M FCA) |
| Youth Villages Inc | `58-1716970` | TN | $483,465,306 (2025) / XML 202606 $548,174,615 | Patrick W. Lawler, CEO (2025, $1,761,449) | 8 | 1 | 0 | 0 | 3 civil |
| Samaritan Daytop Village Inc | `11-2635374` | NY | $338,879,486 (2024) / XML 202506 $351,963,158 | Mitchell Netburn, President & CEO (2024, $668,295) | 1 | 0 | 0 | 0 | 0 |
| Sheppard Pratt Health System Inc | `52-0591684` | MD | $319,635,353 (2024) | Harsh Trivedi MD MBA, President & CEO (2023, $1,587,024) | 2 | 0 | 0 | 0 | 0 |
| Bancroft A New Jersey Nonprofit Corp | `21-0672770` | NJ | $266,495,785 (2024) / XML 202506 $286,765,384 | Toni Pergolin, President & CEO (2024, $760,044) | 2 | 0 | 0 | 0 | 0 |
| Justice Resource Institute Inc | `04-2526357` | MA | $266,455,588 (2024) / XML 202506 $279,083,645 | Andrew Pond, CEO until 9/24 (2024, $807,346); Mia DeMarco, CEO ($695,521) | 19 | 0 | 0 | 0 | 1 civil |
| Pine Rest Christian Mental Health Services | `38-1368360` | MI | $230,823,787 (2024) / XML 202506 $284,262,245 | Mark C. Eastburg PhD, President & CEO (2024, $694,133) | 1 | 0 | 9 | 0 | 0 |
| Citrus Health Network Inc | `59-1865751` | FL | $230,561,637 (2024) / XML 202506 $243,002,602 | Mario E. Jardon, President & CEO (2024, $790,155) | 1 | 0 | 44 | 0 | 0 |
| Hazelden Betty Ford Foundation | `41-0682405` | MN | $228,065,016 (2024) / XML 202512 $252,133,957 | Dr. Joseph Lee, President & CEO (2025, $728,268) | 1 | 0 | 0 | 0 | 0 |
| Jewish Board of Family & Childrens Services | `13-5564937` | NY | $219,550,587 (2024) / XML 202506 $234,518,457 | Ellen Josem, Chief Legal Officer (2024, $577,583); Jeffrey Brenner, CEO ($502,611) | 1 | 0 | 0 | 0 | 1 civil (+3 Hawthorne Cedar Knolls civil sex-abuse suits) |
| Rising Ground Inc | `13-1860451` | NY | $207,753,642 (2024) / XML 202506 $218,053,221 | Alan E. Mucatel, CEO (2024, $457,339) | 1 | 0 | 0 | 0 | 0 |
| Eckerd Youth Alternatives Inc | `59-2551416` | FL | $194,732,718 (2024) / XML 202506 $212,502,625 | L. David Dennis, President & CEO thru 6/30/25 (2024, $891,562) | 26 | 1 | 2 | 0 | 0 |
| Seneca Family of Agencies | `94-2971761` | CA | $193,096,945 (2024) | Janet Briggs, Former CFO (2023, $375,593); Leticia Sturtevant, President ($334,294) | 4 | 0 | 1 | 0 | 0 |
| Tarzana Treatment Centers Inc | `94-2219349` | CA | $181,548,768 (2024) | Albert Senella, President/CEO (2023, $1,842,868) | 1 | 0 | 0 | 0 | 0 |
| The Center for Discovery Inc | `14-1395426` | NY | $171,035,671 (2024) / XML 202512 $171,818,211 | Dr. Theresa Hamlin, President & CEO (2025, $716,858) | 1 | 0 | 0 | 0 | 0 |
| ACH Child and Family Services | `75-0818140` | TX | $161,228,576 (2024) / XML 202512 $93,147,939 | Wayne Carson, CEO (2025, $593,234) | 1 | 1 | 0 | 0 | 1 civil |
| Melmark Inc | `23-6399542` | PA | $156,773,861 (2024) | Rita M. Gardner, President/CEO (2023, $791,625) | 1 | 0 | 4 | 0 | 0 |
| Hillside Childrens Center | `16-0743039` | NY | $142,623,022 (2024) / XML 202506 $144,254,396 | John Lynch, Medical Director (2024, $480,877); Maria Cristalli, President & CEO ($452,899) | 3 | 0 | 0 | 0 | 1 civil |
| Judge Rotenberg Educational Center Inc | `04-2489805` | MA | $118,594,179 (2024) / XML 202506 $133,117,240 | Glenda Crookes, President & Exec Director (2024, $606,895) | 1 | 0 | 0 | 0 | 2 civil |
| Comprehensive Healthcare | `91-1043304` | WA | $106,868,795 (2025) / XML 202606 $106,182,022 | Jodi Daly, CEO (2025, $754,857) | 1 | 1 | 8 | 2 | 0 |
| Nexus Family Healing | `41-1419064` | MN | $99,124,546 (2024) / XML 202512 $107,137,759 | Dr. Michelle Murray, CEO & President (2025, $707,599) | 3 | 0 | 14 | 0 | 0 |
| Damar Services Inc | `35-1168048` | IN | $96,700,831 (2024) / XML 202506 $109,192,652 | Dr. James Dalton, President & CEO (2024, $707,612) | 6 | 0 | 0 | 0 | 0 |
| OhioGuidestone | `34-0720558` | OH | $91,423,557 (2024) | Brant M. Russell, President & CEO (2023, $376,393) | 1 | 1 | 0 | 0 | 0 |
| Olive Crest | `95-2877102` | CA | $89,892,878 (2024) / XML 202506 $110,150,557 | Donald Verleur II, CEO/President (2024, $426,868) | 5 | 0 | 42 | 0 | 0 |
| Trillium Family Services Inc | `93-0386966` | OR | $71,015,740 (2024) | Cindy Smith, Chief Medical Officer (2023, $441,771); Kim Scott, Past CEO ($409,066) | 3 | 1 | 0 | 0 | 1 state crim (death-tied) |
| KidsPeace National Centers Inc | `23-2654908` | PA | $66,517,708 (2024) | Michael Slack, President & CEO (2024, $480,649) | 1 | 0 | 48 | 4 | 0 |
| The Allendale Association | `36-2177140` | IL | $30,223,651 (2024) / XML 202506 $31,597,718 | Jason Keeler, President & CEO (2024, $221,364) | 1 | 1 | 0 | 0 | 2 (1 state crim death-tied, 1 civil) |
| Yellowstone Boys & Girls Ranch | `81-0262019` | MT | $28,891,804 (2024) / XML 202506 $77,339,868 | Michael Chavers, CEO (2024, $308,037) | 1 | 3 | 0 | 0 | 1 civil |
| All Church Home for Children Foundation (ACH) | `38-3757541` | TX | $22,270,651 (2024) / XML 202512 $16,484,043 | Wayne Carson, CEO (2025, $593,234) | 2 | 0 | 48 | 3 | 0 |
| Heritage Schools Inc | `87-0514958` | UT | $21,541,718 (2024) / XML 202506 $21,934,188 | Jamis Leeper, Medical Director (2024, $243,055); Kevin Downs, CEO ($237,264) | 1 | 1 | 1 | 0 | 0 |
| Utah Youth Village | `87-0301014` | UT | $17,411,451 (2024) | Shanna Draper, President (2023, $183,711) | 2 | 1 | 0 | 0 | 1 civil |
| Cinnamon Hills Youth Crisis Center | `87-0573781` | UT | $8,620,984 (2024) / XML 202512 $9,355,515 | Buff Williams, President (2025, $878,667; 2024 peak $1,000,956) | 1 | 0 | 13 | 0 | 0 |

Two related-entity pairs merit reading together. First, `ACH Child and Family Services` (`75-0818140`) and `All Church Home for Children Foundation` (`38-3757541`) share CEO Wayne Carson ($593,234 in 2025); the operating EIN matches the facility with 1 documented death and 1 federal civil case (`Butler v. ACH Child and Family Services`), while the foundation EIN matches `ACH Child and Family Services Robert and Jane Ferguson RTC`, which holds 48 severe Texas citations including 3 sexual-abuse-flagged training citations. Second, `Devereux Foundation` (`23-1390618`) and `Devereux Cleo Wallace` (`84-0406820`) both link to the closed `Devereux Cleo Wallace Center` in Colorado (2 documented deaths), where Devereux CFO Robert C. Dunne ($518,940 in 2024) served as Chair, Treasurer, and Trustee.

### All 46 Nonprofit EINs Linked to Documented Student Deaths

Across the full 988-organization 990 table, 46 EINs match at least one facility with a documented student death. Because `Devereux Cleo Wallace Center` (2 deaths) matches both `23-1390618` and `84-0406820`, the column sum across the 46 EINs is 59 while the distinct count across the 46 matched death facilities is 57 deaths.

| Nonprofit Organization | EIN | State | Latest Revenue (Tax Yr) | Top Reported Executive (Year, Pay) | Matched Facilities | Deaths | Severe Citations | Sexual Citations | Linked Court Cases | Death Facility (Status, Deaths) |
| --- | --- | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |
| Canyon State Academy Inc | `86-0123500` | AZ | $4,195,964 (2024) | GLENN IWATA (2024, $0) | 1 | 4 | 0 | 0 | 0 | Canyon State Academy (AZ, Open, 4d) |
| Devereux Foundation | `23-1390618` | PA | $494,170,417 (2024) | Carl E Clark (2024, $871,262) | 46 | 3 | 23 | 2 | 1 | Devereux Cleo Wallace Center (CO, Closed, 2d); Devereux (MA, Open, 1d) |
| Yellowstone Boys & Girls Ranch | `81-0262019` | MT | $28,891,804 (2024) | MICHAEL CHAVERS (2024, $308,037) | 1 | 3 | 0 | 0 | 1 | Yellowstone Boys and Girls Ranch (MT, Open, 3d) |
| Red Rock Canyon School Non-profit Organization | `20-1790679` | UT | $0 (2017) | SHERMAN HABIBIAN (2017, $0) | 1 | 3 | 0 | 0 | 6 | Red Rock Canyon School (UT, Closed, 3d) |
| Tulsa Boys Home | `73-0579242` | OK | $7,832,916 (2024) | GREGORY T CONWAY (2025, $264,177) | 5 | 2 | 1 | 0 | 0 | Tulsa Boys Home (OK, Open, 2d) |
| Azleway Inc | `75-1903742` | TX | $3,907,556 (2024) | CHESTER AMIDON (2024, $96,510) | 3 | 2 | 49 | 1 | 0 | Azleway Boys Ranch (TX, Open, 2d) |
| Brookhaven Youth Ranch Incorporated | `75-2095456` | TX | $2,111,477 (2023) | DAN FRANCIS (2024, $0) | 1 | 2 | 0 | 0 | 0 | Brookhaven Youth Ranch (TX, Closed, 2d) |
| Devereux Cleo Wallace | `84-0406820` | CO | $23,843 (2024) | Robert C Dunne (2024, $518,940) | 1 | 2 | 0 | 0 | 0 | Devereux Cleo Wallace Center (CO, Closed, 2d) |
| Youth Villages Inc | `58-1716970` | TN | $483,465,306 (2025) | PATRICK W LAWLER (2025, $1,761,449) | 8 | 1 | 0 | 0 | 3 | Youth Villages (TN, Open, 1d) |
| Eckerd Youth Alternatives Inc | `59-2551416` | FL | $194,732,718 (2024) | L DAVID DENNIS (2024, $891,562) | 26 | 1 | 2 | 0 | 0 | Camp E-Kel-Etu (FL, Closed, 1d) |
| Ach Child And Family Services | `75-0818140` | TX | $161,228,576 (2024) | WAYNE CARSON (2025, $593,234) | 1 | 1 | 0 | 0 | 1 | ACH Child and Family Services (TX, Open, 1d) |
| Comprehensive Healthcare | `91-1043304` | WA | $106,868,795 (2025) | JODI DALY (2025, $754,857) | 1 | 1 | 8 | 2 | 0 | Two Rivers Landing (WA, Open, 1d) |
| Ohioguidestone | `34-0720558` | OH | $91,423,557 (2024) | Brant M Russell (2023, $376,393) | 1 | 1 | 0 | 0 | 0 | Ohio GuideStone (OH, Open, 1d) |
| Trillium Family Services Inc | `93-0386966` | OR | $71,015,740 (2024) | CINDY SMITH (2023, $441,771) | 3 | 1 | 0 | 0 | 1 (1 crim) | Children’s Farm Home (OR, Open, 1d) |
| Naperville Psychiatric Ventures | `36-3965251` | IL | $63,917,095 (2024) | GERALD P GALLAGHER (2025, $4,951,350) | 1 | 1 | 0 | 0 | 0 | Linden Oaks (IL, Open, 1d) |
| The Allendale Association | `36-2177140` | IL | $30,223,651 (2024) | JASON KEELER (2024, $221,364) | 1 | 1 | 0 | 0 | 2 (1 crim) | Allendale Association (IL, Open, 1d) |
| Heritage Schools Inc | `87-0514958` | UT | $21,541,718 (2024) | JAMIS LEEPER (2024, $243,055) | 1 | 1 | 1 | 0 | 0 | Heritage Schools, Inc. (UT, Open, 1d) |
| Utah Youth Village | `87-0301014` | UT | $17,411,451 (2024) | SHANNA DRAPER (2023, $183,711) | 2 | 1 | 0 | 0 | 1 | Alpine Academy (UT, Open, 1d) |
| Sundown M Ranch Corporation | `91-0823103` | WA | $16,955,377 (2024) | Gregory J Rehmann (2025, $346,272) | 1 | 1 | 2 | 0 | 0 | Sundown M Ranch (WA, Open, 1d) |
| Youth Home Inc | `71-0399069` | AR | $16,345,041 (2025) | ANGELA SHY (2024, $315,064) | 2 | 1 | 0 | 0 | 0 | Youth Home, Inc. (AR, Open, 1d) |
| Rose-mary The Johanna Grasselli Rehabilitation & Education Center | `34-1267579` | OH | $15,644,712 (2024) | GINA KERMAN (2025, $213,160) | 1 | 1 | 0 | 0 | 0 | Rose-Mary Center (OH, Open, 1d) |
| Summit Childrens Residence Center Inc | `13-2792101` | NY | $14,994,227 (2024) | BRUCE GOLDSMITH (2023, $151,000) | 1 | 1 | 0 | 0 | 1 | Summit School at Nyack (NY, Open, 1d) |
| Childrens Home Of Northern Kentucky Inc | `23-7068704` | KY | $12,952,752 (2024) | Rick Wurth (2023, $395,775) | 2 | 1 | 0 | 0 | 0 | Children’s Home of Northern Kentucky (KY, Open, 1d) |
| Hyde School | `01-6021559` | ME | $11,812,775 (2024) | Laura Gauld (2024, $377,134) | 1 | 1 | 0 | 0 | 4 | Hyde School (ME, Open, 1d) |
| Starr Commonwealth | `38-1359593` | MI | $11,573,061 (2024) | ELIZABETH CAREY (2024, $359,579) | 1 | 1 | 0 | 0 | 1 | Starr Commonwealth (MI, Open, 1d) |
| Tennyson Center For Children At Colorado Christian Home | `61-1458290` | CO | $11,332,311 (2024) | MELINDA WATROUS (2024, $225,011) | 1 | 1 | 0 | 0 | 0 | Tennyson Center for Children (CO, Open, 1d) |
| Frederic L Chamberlain Center Inc | `04-2593666` | MA | $10,924,849 (2024) | WILLIAM DOHERTY (2023, $339,002) | 1 | 1 | 0 | 0 | 1 (1 crim) | Chamberlain International School (MA, Open, 1d) |
| Missouri Military Academy | `43-0415670` | MO | $8,644,835 (2024) | BG RICHARD V GERACI (2023, $328,017) | 1 | 1 | 0 | 0 | 0 | Missouri Military Academy (MO, Unknown, 1d) |
| Children And Youth Services Inc | `87-0265761` | UT | $5,867,546 (2023) | Kari Ann Sewell (2025, $0) | 1 | 1 | 0 | 0 | 2 | West Ridge Academy (UT, Closed, 1d) |
| Massanutten Academy | `54-0537403` | VA | $5,479,827 (2025) | LESTER LAYMAN (2024, $140,854) | 1 | 1 | 0 | 0 | 0 | Massanutten Military Academy (VA, Open, 1d) |
| Teton Youth & Family Services Inc | `83-0235044` | WY | $5,383,814 (2024) | SARAH CAVALLARO (2023, $219,052) | 2 | 1 | 1 | 1 | 0 | Van Vleck House (WY, Open, 1d) |
| Valley View School Inc | `04-2859592` | MA | $3,739,436 (2024) | THOMAS NOWAK PHD (2024, $130,901) | 1 | 1 | 0 | 0 | 0 | Valley View School (MA, Open, 1d) |
| Morning Star Boys Ranch | `91-0664709` | WA | $2,598,382 (2024) | AUDREA MARSHALL (2025, $163,488) | 1 | 1 | 0 | 0 | 0 | Morning Star Boys Ranch (WA, Open, 1d) |
| Broken Shackle Ranch Inc | `58-1684656` | GA | $2,586,061 (2024) | DAVID COBB (2024, $53,291) | 1 | 1 | 0 | 0 | 1 | Broken Shackle Ranch (GA, Open, 1d) |
| Gator Wilderness Camp School Inc | `65-0704638` | FL | $2,046,581 (2025) | GREGORY KANAGY (2025, $103,323) | 1 | 1 | 0 | 0 | 0 | Gator Wilderness Camp School (FL, Open, 1d) |
| Salem Childrens Home | `37-0673604` | IL | $1,839,689 (2024) | ANDREW HELD (2025, $80,153) | 1 | 1 | 0 | 0 | 0 | Salem4youth (IL, Open, 1d) |
| Childrens Village Inc | `63-6061834` | AL | $786,593 (2024) | ABDUL KALLON (2025, $0) | 1 | 1 | 0 | 0 | 0 | Children’s Village (AL, Open, 1d) |
| Ssm Depaul Health Center Foundation | `43-1776109` | MO | $683,251 (2016) | Ardaman Nanda MD (2016, $1,368,402) | 1 | 1 | 0 | 0 | 0 | SSM DePaul Health Center (MO, Open, 1d) |
| Blissful Living Group Home Inc | `47-1505067` | CA | $627,207 (2019) | None parsed | 1 | 1 | 5 | 0 | 0 | Blissful Living Group Home (CA, Open, 1d) |
| Lakeside For Children | `38-1360532` | MI | $156,053 (2023) | SAM LEALOFI (2023, $0) | 1 | 1 | 0 | 0 | 2 (1 crim) | Lakeside Academy (MI, Closed, 1d) |
| Sorensons Ranch School Foundation Inc | `87-0581271` | UT | $7,270 (2024) | JILL SORENSON (2025, $0) | 1 | 1 | 3 | 0 | 0 | Sorenson’s Ranch School (UT, Open, 1d) |
| Silver Oak Academy | `27-0407260` | MD | $0 (2024) | Bill Derr (2025, $0) | 2 | 1 | 0 | 0 | 1 (1 crim) | Bowling Brook Preparatory School (MD, Closed, 1d) |
| Father Flanagans Boys Home | `35-2274901` | NE | $0 (No ProPublica filing) | None parsed | 1 | 1 | 0 | 0 | 0 | Boys Town RTC (NE, Open, 1d) |
| Benedictine Sisters Of Virginia | `54-0563007` | VA | $0 (No ProPublica filing) | None parsed | 1 | 1 | 0 | 0 | 0 | Linton Hall Military School (VA, Open, 1d) |
| Amikids Inc | `59-3392379` | SC | $0 (No ProPublica filing) | None parsed | 1 | 1 | 0 | 0 | 0 | AMIkids Sand Hills (SC, Open, 1d) |
| Daystar Residential Inc | `76-0336160` | TX | $0 (2019) | CAL SALLS (2019, $0) | 1 | 1 | 0 | 0 | 0 | Daystar Residential, Inc. (TX, Closed, 1d) |

### Nonprofit Sexual-Abuse Citations and Litigation

Thirty-nine matched nonprofits hold 69 citations tagged `flag_sexual = 1`. Inspecting the underlying citation text shows two distinct categories that must be separated. Some citations document substantive sexual misconduct, assaults, or failures to report disclosed abuse, while others record expired annual staff training on sexual-abuse recognition.

| Nonprofit Organization | EIN | State | Latest Revenue | Sexual Citations | Severe Citations | Matched Facility and Concrete Finding Type |
| --- | --- | --- | ---: | ---: | ---: | --- |
| Gogos Home for Youth | `47-2654897` | NC | $0 (no filing) | 7 | 22 | Bonnie's Home for Youth (North Carolina inspection records) |
| KidsPeace National Centers Inc | `23-2654908` | PA | $66,517,708 | 4 | 48 | KidsPeace PRTF (2017-02-13 delayed ChildLine report of peer sexual contact; 2018-02-27 missing safety plan for at-risk sexual behavior) |
| Adelphoi Village Inc | `25-1441744` | PA | $56,293,743 | 4 | 7 | Adelphoi Alliance House and Williams Home (2015-08-05 staff vulgar journal entries referencing sexual allegations, Severe Finding) |
| Gulf Coast Trades Center | `74-1694949` | TX | $5,504,927 | 4 | 64 | Gulf Coast Trades Center (2023-01-24 and 2023-07-12 High-severity citations finding staff inappropriate sexual contact and relationship with youth) |
| Hegira Health Inc | `38-2172765` | MI | $39,725,607 | 3 | 3 | The Treehouse (Hegira Health PRTF) |
| Wedgwood Christian Services | `38-1918221` | MI | $30,160,190 | 3 | 16 | Wedgwood Christian Services East and Main campuses |
| All Church Home for Children Foundation | `38-3757541` | TX | $22,270,651 | 3 | 48 | ACH Ferguson RTC (2025-02-07 and 2025-03-19 expired annual training on preventing and recognizing sexual abuse, Medium severity) |
| Devereux Foundation | `23-1390618` | PA | $494,170,417 | 2 | 23 | Devereux Florida (2015-04-30 `H0417` internal sexual misconduct investigation rule and 2016-12-27 `H0418` sexual abuse police-notification rule) |
| Comprehensive Healthcare | `91-1043304` | WA | $106,868,795 | 2 | 8 | Two Rivers Landing (2020-09-03 Severe Finding `WAC 246-337-075(2)(a)` citing death, sexual abuse, and police involvement) |
| Bradley Center | `25-0967464` | PA | $21,329,746 | 2 | 8 | The Bradley Center PRTF |
| GHA Autism Supports | `56-1218105` | NC | $17,057,658 | 2 | 2 | Marie G. Smith Group Home |
| Bethesda Childrens Home Lutheran Social | `25-0989246` | PA | $14,776,300 | 2 | 10 | Bethesda Children's Home - Yeany PRTF |
| Childrens Home of Lubbock | `75-1037480` | TX | $6,858,342 | 2 | 37 | The Children's Home of Lubbock |
| Northwest Youth Discovery Inc | `46-4559070` | OR | $2,334,703 | 2 | 46 | Northwest Youth Discovery |
| White River Academy Foundation Inc | `88-3373654` | UT | $791,842 | 2 | 7 | White River Academy |
| Boys Haven of America Inc | `74-1272403` | TX | $473,026 | 2 | 56 | Boys Haven of America |

State inspection databases do not capture the largest nonprofit sexual-abuse cases, which appear in federal and state courts. Three large nonprofits show major sexual-abuse litigation in `court_cases` and public DOJ records:

- **Southwest Key Programs (`74-2481167`)** In September 2018, federal prosecutors indicted youth care worker Levian D. Pacheco at Southwest Key's Casa Kokopelli shelter in Arizona; he was sentenced in January 2019 to 19 years in federal prison on 10 counts of sexual abuse of unaccompanied minors ([USAO D. Ariz.](https://www.justice.gov/usao-az/pr/youth-care-worker-sentenced-19-years-prison-sexually-abusing-unaccompanied-minors)). In July 2024, the Department of Justice sued Southwest Key under the Fair Housing Act alleging a pattern of sexual abuse and harassment of children ages 5 to 17 from 2015 through 2023 ([DOJ OPA, July 2024](https://www.justice.gov/archives/opa/pr/justice-department-sues-southwest-key-sexual-abuse-and-harassment-children-shelters)).
- **Devereux Foundation (`23-1390618`)** Fifteen court cases in `court_cases` target Devereux, including repeated Pennsylvania and New Jersey civil sexual-abuse lawsuits (`Doe 8 v. The Devereux Foundation`, `Raekwon Thomas v. The Devereux Foundation`, `Jane Doe v. The Devereux Foundation`) and a December 22, 2026 Department of Justice False Claims Act settlement of $7.75 million covering Pennsylvania psychiatric residential treatment facilities ([USAO E.D. Pa.](https://www.justice.gov/usao-edpa/pr/devereux-foundation-pay-775-million-resolve-allegations-related-psychiatric)).
- **Jewish Board of Family and Children's Services (`13-5564937`)** Four civil sexual-abuse lawsuits in `court_cases` cover Hawthorne Cedar Knolls and Linden Hill RTC in Westchester County, New York, including `P.O. v. Jewish Board`, `S.T. v. Jewish Board`, `D.S.P. v. Westchester County`, and a March 2025 filing by seven former residents.

### Governance and Compensation Outliers

IRS Form 990 Schedule J and Schedule L disclosures highlight extreme compensation ratios and related-party transactions inside smaller and mid-sized nonprofits.

- **Cinnamon Hills Youth Crisis Center (`87-0573781`, St. George, UT)** On $8,620,984 in 2024 revenue ($9,355,515 in XML 2025), President Buff Williams received $1,000,956 in 2024 and $878,667 in 2025, representing 9.4% to 11.6% of total organizational revenue. Schedule L in 2025 also discloses a $1,675,000 working-capital loan involving Ethos Management LLC (partially owned by the board chairman) and $466,452 in 2025 real-estate rent ($798,281 in 2024) paid to Turtle Management LC, owned more than 35% by board member Darla Williams.
- **Tarzana Treatment Centers (`94-2219349`, CA) and Youth Villages (`58-1716970`, TN)** Tarzana CEO Albert Senella received $1,842,868 in 2023 on $181.5 million in revenue, and CFO Silvia Cadena received $967,097. Youth Villages CEO Patrick W. Lawler received $1,761,449 in 2025 on $483.5 million in ProPublica-indexed revenue ($548.2 million in FY2026 XML).
- **Southwest Key Programs (`74-2481167`, TX)** Schedule L discloses ongoing payroll to relatives of senior executives between 2022 and 2024, including $8,229 in 2024 ($75,647 in 2023, $57,992 in 2022) to a second cousin of Chief HR Officer Jose Arroyo-Davila, and $61,981 and $45,099 in 2022 to two sisters-in-law of an Associate VP of Immigrant Children's Services.
- **Judge Rotenberg Educational Center (`04-2489805`, MA)** On $118,594,179 in FY2024 revenue ($133,117,240 in FY2025 XML), almost entirely from program service fees ($133.0 million), President and Executive Director Glenda Crookes received $606,895 in 2024.

## Part 2 CMS NPPES Authorized Officials Linked to Documented Student Deaths

Every healthcare organization that bills Medicaid, Medicare, or commercial insurers under a Type 2 National Provider Identifier (NPI) must list an Authorized Official on its CMS NPPES enrollment. Under CMS rules, the Authorized Official is the individual with legal authority to bind the organization and attest to the accuracy of its federal enrollment.

### Coverage, Deduplication, and Matching Caveats

Of the 206 facilities in `facilities` with documented student deaths (261 deaths), 106 facilities (133 deaths) match at least one organizational NPI in `facility_nppes_matches`. The remaining 100 death facilities (128 deaths, comprising 43 Open, 50 Closed, and 7 Unknown) have no CMS NPPES match, primarily because they closed before the 2006-2007 NPI rollout, operated as county or state juvenile detention centers without organizational NPIs, or ran as private-pay boarding and wilderness programs outside insurance billing.

Across those 106 NPPES-matched death facilities, 71 are Open, 34 are Closed, and 1 (`Sovereign Health`, CA) has Unknown status in the map dataset. Raw authorized-official strings yield 134 distinct uppercase names. Normalizing punctuation and middle initials merges six variants (`Rusty E. Alexander`/`Rusty E Alexander`, `Brian Farley`/`Brian P. Farley`/`Brian Phillip Farley`, `Ronald D. Hunter`/`Ronald D Hunter`, `Patrick W. Lawler`/`Patrick Lawler`, `Frederick D. Surgeon`/`Frederick Surgeon`, and `Mary C, Covington`/`Mary Covington`). Fixing two CMS typographical errors merges `John Huffine`/`John Huffing` at Evoke Cascades and `Joyce 0dongo`/`Joyce Odongo` at Basami House. Separating one confirmed common-name collision distinguishes `John Turner` (Administrator, Oak Plains Academy, Ashland City, TN, phone 931-362-4723) from an unrelated `John Turner` (CEO, Generations Group Home, Sierra Vista, AZ, phone 520-456-5212). This yields **128 unique authorized officials**, of whom 116 appear on a primary (`is_best_match_for_facility = 1`) match for a death facility and 12 appear only on secondary matches.

Four factual caveats govern how these matches must be read:

1. **Historical deaths preceding corporate acquisition or NPI enumeration** Several multi-facility officials signed enrollments years after an earlier death at the same site. For example, Rite of Passage (`Rusty E. Alexander`) enumerated its NPI at Arkansas Juvenile Assessment and Treatment Center in February 2024, whereas the two documented deaths there occurred in 1998 and 2005 under a prior operator. At Yellowstone Boys and Girls Ranch, the three documented deaths occurred in 1984 and 1992, before Mike Chavers became CEO in 2016. At Southwood Psychiatric Hospital (Acadia), the 1992 suicide predated Acadia Healthcare's 2005 founding.
2. **Campus reuse by a later operator** Nathan Hofeling (`Havenwood Academy`, UT) also appears as a secondary match (`is_best_match_for_facility = 0`) on closed `West Ridge Academy` because his entity `Havenwood II` (NPI `1366314429`) enumerated at the former West Jordan campus in September 2025, nearly six years after the November 2019 suicide of Kirsta Simons at West Ridge Academy.
3. **Overlapping map entries sharing one NPI** Two Utah operators hold two map entries sharing the same NPI and referring to the same underlying fatality (`Maple Lake Academy, LLC` and `Maple Lake Academy, LLC - Girls' Home` under Margo L. Vane for the January 2022 death of Sofia Soto; `Youth Care of Utah` and `Pine Ridge Academy` under Trina Packard for the June 2007 death of Brendan Blum).
4. **Death-note duplication at Summit Quest Academy** `facilities.deaths` records 3 deaths at Summit Quest Academy (PA, Rich Johnson), while `death_notes_json` lists 2005 James White plus two spelling variants of 2006 Giovanni "Joey" Alteriz. Both the exact database count (3) and this note structure are recorded transparently.

### Top Authorized Officials Linked to Student Deaths

Table 2.1 highlights the highest-impact authorized officials (all officials linked to 3 or more deaths, multi-facility death officials, and large chain officials with 6 or more matched facilities).

| Authorized Official | Organization / Chain | Title(s) | Death Facilities (Open / Closed) | Documented Deaths | All Matched Facilities (Open / Closed / Unk) | Severe Citations (All Matched) | Sexual Citations (All Matched) |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Steve Filton | Universal Health Services (UHS) | CFO, Sr. VP | 7 (4 open, 3 closed) | 9 | 75 (56 / 13 / 6) | 451 | 4 |
| Rusty E. Alexander | Rite of Passage, Inc. | Business Managing Director | 2 (2 open, 0 closed) | 6 | 15 (13 / 2 / 0) | 48 | 0 |
| Bryce Zundel | Diamond Ranch Academy | Chief Financial Officer | 1 (0 open, 1 closed) | 4 | 3 (0 / 3 / 0) | 0 | 0 |
| Kathy M. McMahon | Grove School (CT) | Business Manager | 1 (1 open, 0 closed) | 4 | 1 (1 / 0 / 0) | 0 | 0 |
| Brian Phillip Farley | Acadia Healthcare | EVP, General Counsel & Secretary | 3 (2 open, 1 closed) | 3 | 25 (21 / 4 / 0) | 419 | 45 |
| Brian Pace | Red Rock Canyon / CARE (past) | Executive Director | 1 (0 open, 1 closed) | 3 | 3 (2 / 1 / 0) | 11 | 0 |
| Mandy Moses | Sequel Youth & Family Services | Chief Program Officer / EVP | 1 (0 open, 1 closed) | 3 | 2 (0 / 2 / 0) | 0 | 0 |
| Rich Johnson | ViaQuest Behavioral Health (Summit Quest) | Owner / President | 1 (0 open, 1 closed) | 3 | 1 (0 / 1 / 0) | 0 | 0 |
| Mike Chavers | Yellowstone Boys and Girls Ranch | CEO | 1 (1 open, 0 closed) | 3 | 1 (1 / 0 / 0) | 0 | 0 |
| Ronald D. Hunter | Youth Opportunity Investments, LLC | CEO | 2 (2 open, 0 closed) | 2 | 26 (23 / 0 / 3) | 41 | 4 |
| Sharnell Spencer | Embark Behavioral Health (Solacium / Change Academy) | Credentialing Manager | 2 (2 open, 0 closed) | 2 | 23 (20 / 3 / 0) | 29 | 0 |
| Nathan Hofeling | Havenwood Academy (see campus-reuse caveat) | Owner / Director | 2 (1 open, 1 closed) | 2 | 4 (3 / 1 / 0) | 1 | 0 |
| Margo L. Vane | Maple Lake Academy (see shared-NPI caveat) | Office Manager | 2 (1 open, 1 closed) | 2 | 3 (2 / 1 / 0) | 1 | 0 |
| Trina Packard | Youth Care of Utah / Pine Ridge (see shared-NPI caveat) | Executive Director | 2 (1 open, 1 closed) | 2 | 3 (2 / 1 / 0) | 0 | 0 |
| Carroll Morgan Salls | Daystar Residential / HHH Community Services (Shiloh) | Executive / Facility Director | 2 (1 open, 1 closed) | 2 | 2 (1 / 1 / 0) | 39 | 0 |
| Luke Hatch | Turn-About Ranch / KW Legacy Ranch | Executive Director | 2 (2 open, 0 closed) | 2 | 2 (2 / 0 / 0) | 0 | 0 |
| Gregory T. Conway | Tulsa Boys Home | Executive Director | 1 (1 open, 0 closed) | 2 | 5 (5 / 0 / 0) | 1 | 0 |
| Steven Booker | Azleway Boys Ranch | CFO | 1 (1 open, 0 closed) | 2 | 3 (3 / 0 / 0) | 49 | 1 |
| Graham Shannonhouse | Trails Carolina LLC | Executive Director | 1 (0 open, 1 closed) | 2 | 1 (0 / 1 / 0) | 0 | 0 |
| Keith Thompson | Newport Healthcare | Chief Legal & Development Officer | 1 (1 open, 0 closed) | 1 | 41 (38 / 3 / 0) | 62 | 0 |
| David Dennis | Eckerd Youth Alternatives (Eckerd Connects) | CFO (later President & CEO) | 1 (0 open, 1 closed) | 1 | 18 (4 / 13 / 1) | 0 | 0 |
| Patrick W. Lawler | Youth Villages, Inc. | CEO | 1 (1 open, 0 closed) | 1 | 9 (9 / 0 / 0) | 0 | 0 |
| Angie Evans | Evoke Cascades | Business Office | 1 (0 open, 1 closed) | 1 | 6 (4 / 2 / 0) | 1 | 0 |
| Mia L. Richardson | AMIkids Sand Hills | Medicaid Project Administrator | 1 (1 open, 0 closed) | 1 | 6 (6 / 0 / 0) | 0 | 0 |

### Complete Roster of All 128 Authorized Officials Across All 106 Matched Death Facilities

Table 2.2 lists every unique CMS NPPES authorized official linked to any of the 106 NPPES-matched death facilities in `data/rainy_city_labs.sqlite`, ordered by linked deaths, death facilities, and total matched facilities.

| # | Authorized Official | Title(s) | All Matched Facilities (Open/Closed) | Death Facilities (Status, Deaths, NPI) | Severe Citations (All Matched) |
| ---: | --- | --- | ---: | --- | ---: |
| 1 | STEVE FILTON | CFO  SR VP, CFO SR VP | 75 (56 open, 13 closed, 6 unk) | Northwest Academy (ID, Closed, 1d, NPI 1780759068); Provo Canyon School (UT, Closed, 1d, NPI 1609843523, 1922249242); Laurel Ridge Treatment Center RTC (TX, Open, 3d, NPI 1043280951, 1922913250); National Deaf Academy (FL, Closed, 1d, NPI 1306858196); Lakeside Behavioral Health System (TN, Open, 1d, NPI 1083687651); Laurel Heights Hospital Residential Treatment (GA, Open, 1d, NPI 1306913736); North Spring Behavioral Healthcare Inc (VA, Open, 1d, NPI 1942750088) | 451 |
| 2 | RUSTY E. ALEXANDER | Business Managing Director, Director | 15 (13 open, 2 closed) | Canyon State Academy (AZ, Open, 4d, NPI 1346766953, 1427307768); Arkansas Juvenile Assessment and Treatment Center (AR, Open, 2d, NPI 1679330203) | 48 |
| 3 | BRYCE ZUNDEL | ChiefFinancial Officer | 3 (0 open, 3 closed) | Diamond Ranch Academy (UT, Closed, 4d, NPI 1699949354) | 0 |
| 4 | KATHY M MCMAHON | BUSINESS MANAGER | 1 (1 open, 0 closed) | Grove School (CT, Open, 4d, NPI 1801086830) | 0 |
| 5 | BRIAN PHILLIP FARLEY | EVP & General Counsel, VP & SECRETARY | 25 (21 open, 4 closed) | HMIH Cedar Crest, LLC (TX, Open, 1d, NPI 1497316277, 1689692402, secondary match); Southwood Psychiatric Hospital Residential Treatment Program (PA, Open, 1d, NPI 1043399124, 1376537480); Timberline Knolls RTC (IL, Closed, 1d, NPI 1124375944) | 419 |
| 6 | BRIAN PACE | EXECUTIVE DIRECTOR, Executive Director | 3 (2 open, 1 closed) | Red Rock Canyon School (UT, Closed, 3d, NPI 1093960072, 1720266570) | 11 |
| 7 | MANDY MOSES | Chief Program Officer/EVP | 2 (0 open, 2 closed) | Red Rock Canyon School (UT, Closed, 3d, NPI 1437604329) | 0 |
| 8 | ALICIA SANTOS PIERCE | Chief Administrative Officer | 1 (0 open, 1 closed) | Summit Quest Academy (PA, Closed, 3d, NPI 1861967994, secondary match) | 0 |
| 9 | JAYME ROLL | Admin | 1 (1 open, 0 closed) | Yellowstone Boys and Girls Ranch (MT, Open, 3d, NPI 1306232673) | 0 |
| 10 | MIKE CHAVERS | CEO | 1 (1 open, 0 closed) | Yellowstone Boys and Girls Ranch (MT, Open, 3d, NPI 1104990373, 1265556757) | 0 |
| 11 | PETER SETH SCHORR | President, CEO | 1 (0 open, 1 closed) | Summit Quest Academy (PA, Closed, 3d, NPI 1205124807, secondary match) | 0 |
| 12 | RICH JOHNSON | Owner President | 1 (0 open, 1 closed) | Summit Quest Academy (PA, Closed, 3d, NPI 1720159064) | 0 |
| 13 | RONALD D. HUNTER | CEO | 26 (23 open, 0 closed, 3 unk) | Rockdale Regional Juvenile Justice Center (TX, Open, 1d, NPI 1487187704); Broward Youth Treatment Center (FL, Open, 1d, NPI 1487187704) | 41 |
| 14 | SHARNELL SPENCER | Credentialing Manager | 23 (20 open, 3 closed) | Sunrise RTC (UT, Open, 1d, NPI 1023865656, 1124160338 (+2)); Embark at Flathead Valley (MT, Open, 1d, NPI 1528714557) | 29 |
| 15 | NATHAN HOFELING | Director, Owner | 4 (3 open, 1 closed) | Havenwood Academy (UT, Open, 1d, NPI 1528116746, 1881133742); West Ridge Academy (UT, Closed, 1d, NPI 1366314429, secondary match) | 1 |
| 16 | MARGO L VANE | Office Manager | 3 (2 open, 1 closed) | Maple Lake Academy, LLC - Girls’ Home (UT, Closed, 1d, NPI 1932467495); Maple Lake Academy, LLC (UT, Open, 1d, NPI 1932467495) | 1 |
| 17 | TRINA PACKARD | Executive Director | 3 (2 open, 1 closed) | Youth Care of Utah (UT, Open, 1d, NPI 1083767297); Pine Ridge Academy (UT, Closed, 1d, NPI 1083767297) | 0 |
| 18 | CARROLL MORGAN SALLS | Executive Director, Facility Director | 2 (1 open, 1 closed) | Daystar Residential, Inc. (TX, Closed, 1d, NPI 1336361633); Shiloh Treatment Center (TX, Open, 1d, NPI 1336361633, 1467674788, secondary match) | 39 |
| 19 | LUKE HATCH | Executive Director | 2 (2 open, 0 closed) | Turn-About Ranch (UT, Open, 1d, NPI 1952616591); KW Legacy Ranch (NV, Open, 1d, NPI 1063827749) | 0 |
| 20 | GREGORY T. CONWAY | Executive Director | 5 (5 open, 0 closed) | Tulsa Boys Home (OK, Open, 2d, NPI 1851420384) | 1 |
| 21 | STEVEN BOOKER | CFO | 3 (3 open, 0 closed) | Azleway Boys Ranch (TX, Open, 2d, NPI 1356537377) | 49 |
| 22 | MICHAEL D'ANGELO | Executive Clinical Director | 2 (0 open, 1 closed, 1 unk) | Trails Carolina (NC, Closed, 2d, NPI 1093105074, secondary match) | 0 |
| 23 | BILL GHOLSON | Executive Director | 1 (0 open, 1 closed) | Brookhaven Youth Ranch (TX, Closed, 2d, NPI 1740321686) | 0 |
| 24 | BONNIE WRIGHT | Quality Improvement Director | 1 (0 open, 1 closed) | Devereux Cleo Wallace Center (CO, Closed, 2d, NPI 1053061150, 1184723660) | 0 |
| 25 | DAVID DUGO | State Director | 1 (0 open, 1 closed) | Carlton Palms Educational Center (FL, Closed, 2d, NPI 1982781076) | 0 |
| 26 | GRAHAM SHANNONHOUSE | Executive Director | 1 (0 open, 1 closed) | Trails Carolina (NC, Closed, 2d, NPI 1831501675) | 0 |
| 27 | JOHN TURNER | Administrator | 1 (1 open, 0 closed) | Chad Youth Enhancement Center - Oak Plains Academy (TN, Open, 2d, NPI 1891713624) | 0 |
| 28 | JUSTIN R ROBINSON | Executive Director | 1 (0 open, 1 closed) | Daniels Academy (UT, Closed, 2d, NPI 1144515503) | 0 |
| 29 | ROBERT COOLEY | President CEO | 1 (0 open, 1 closed) | Catherine Freer Wilderness Program (OR, Closed, 2d, NPI 1275688350) | 0 |
| 30 | SHANE WHITING | Executive Director | 1 (0 open, 1 closed) | Daniels Academy (UT, Closed, 2d, NPI 1851705669) | 0 |
| 31 | KEITH THOMPSON | Chief Legal & Development Officer, Chie... | 41 (38 open, 3 closed) | Newport Academy - Port Townsend (WA, Open, 1d, NPI 1598323925) | 62 |
| 32 | DAVID DENNIS | CFO | 18 (4 open, 13 closed, 1 unk) | Camp E-Kel-Etu (FL, Closed, 1d, NPI 1275602302) | 0 |
| 33 | PATRICK W. LAWLER | CEO, Chief Executive Officer | 9 (9 open, 0 closed) | Youth Villages (TN, Open, 1d, NPI 1053966747, 1306875695 (+3)) | 0 |
| 34 | ANGIE EVANS | BO, Business Office | 6 (4 open, 2 closed) | Evoke Cascades (OR, Closed, 1d, NPI 1134333503) | 1 |
| 35 | MIA L RICHARDSON | Medicaid Project Administrator | 6 (6 open, 0 closed) | AMIkids Sand Hills (SC, Open, 1d, NPI 1821138678) | 0 |
| 36 | BETTE MOORE | Regional Director of Operations | 4 (4 open, 0 closed) | Brighter Path Tuskegee (AL, Open, 1d, NPI 1194054528, 1316278336) | 0 |
| 37 | JAMES C HILL | Chief Executive Officer, President | 4 (3 open, 1 closed) | Lake Academy (FL, Closed, 1d, NPI 1528327335, 1740550359) | 5 |
| 38 | RICHARD DIMICK | President | 4 (4 open, 0 closed) | Waterfall Canyon Academy (UT, Open, 1d, NPI 1407088917) | 2 |
| 39 | WENDY KAY BRADSHER | Adm. Manager/Owner, Administrator Manager | 4 (3 open, 1 closed) | Falcon Crest Residential Care 2 (NC, Open, 1d, NPI 1104944081) | 0 |
| 40 | FREDERICK D. SURGEON | CEO | 3 (2 open, 1 closed) | Cornerstone Treatment Facility (NC, Open, 1d, NPI 1285969279, 1336307099) | 21 |
| 41 | RON GIRSKIS | Business Operation Specialist, Business... | 3 (0 open, 1 closed, 2 unk) | Sovereign Health (CA, Unknown, 1d, NPI 1407095912) | 0 |
| 42 | SHERI ANN CORONA | Director CBO | 3 (2 open, 1 closed) | Provo Canyon School (UT, Closed, 1d, NPI 1770896680, secondary match) | 18 |
| 43 | BONNIE BROWN | Insurance Specialist, Office Manager | 2 (0 open, 2 closed) | Aspen Achievement Academy (UT, Closed, 1d, NPI 1043344310) | 0 |
| 44 | BRANDEE JOHNSON | Business Office Manager | 2 (2 open, 0 closed) | Elevations RTC (UT, Open, 1d, NPI 1356473011) | 6 |
| 45 | CAMILLE R EDMONDS | Regional Operations Director | 2 (0 open, 2 closed) | Asheville Academy for Girls (NC, Closed, 1d, NPI 1750713285, secondary match) | 0 |
| 46 | DARIN BALKEN | EXECUTIVE DIRECTOR | 2 (2 open, 0 closed) | Prairie Lakes Youth Programs (MN, Open, 1d, NPI 1699958777) | 0 |
| 47 | DARYN REINER | Executive Director | 2 (2 open, 0 closed) | Uinta Academy (UT, Open, 1d, NPI 1851205157) | 0 |
| 48 | DAVID NAPIER | Chief Executive Officer | 2 (2 open, 0 closed) | Youth Home, Inc. (AR, Open, 1d, NPI 1942266879) | 0 |
| 49 | ELIZABETH A ELLIOTT | School Nurse | 2 (0 open, 2 closed) | Bowling Brook Preparatory School (MD, Closed, 1d, NPI 1760625420) | 0 |
| 50 | GILBERT D HALLOWS | Executive Director | 2 (0 open, 2 closed) | Aspen Achievement Academy (UT, Closed, 1d, NPI 1215269949, secondary match) | 0 |
| 51 | JANA RANDALL | Billing Coordinator | 2 (2 open, 0 closed) | Elevations RTC (UT, Open, 1d, NPI 1740690452) | 6 |
| 52 | JOHN A MCKINNON | President | 2 (2 open, 0 closed) | Embark at Flathead Valley (MT, Open, 1d, NPI 1184806432) | 1 |
| 53 | JULIE RAIA | Chief Strategy  Officer, Chief Strategy... | 2 (2 open, 0 closed) | Children’s Home of Northern Kentucky (KY, Open, 1d, NPI 1326754722, 1386979615 (+3)) | 0 |
| 54 | KATHY REX | Executive Director | 2 (1 open, 1 closed) | SUWS Idaho (ID, Closed, 1d, NPI 1619119864) | 0 |
| 55 | MARY C, COVINGTON | Insurance Biller, Insurance Consultant | 2 (1 open, 1 closed) | Lone Star Expeditions (TX, Closed, 1d, NPI 1174759385) | 0 |
| 56 | RITA ARGIROS | Executive Program Director | 2 (0 open, 2 closed) | Family Foundation School (NY, Closed, 1d, NPI 1336575703) | 0 |
| 57 | RUSSEL PRYOR | Executive Director | 2 (2 open, 0 closed) | Uinta Academy (UT, Open, 1d, NPI 1518460369) | 0 |
| 58 | SHARON K SPERRY-CLEGG | Compliance Director | 2 (1 open, 1 closed) | Makana Leadership Academy (UT, Closed, 1d, NPI 1467077750) | 0 |
| 59 | SUZY VENZKE | Billing Manager, Sr. Billing Manager | 2 (2 open, 0 closed) | Children’s Farm Home (OR, Open, 1d, NPI 1922209121, 1992873004) | 0 |
| 60 | TONMOY SHARMA | CEO | 2 (0 open, 0 closed, 2 unk) | Sovereign Health (CA, Unknown, 1d, NPI 1124394549) | 0 |
| 61 | ANDY COOPER | Diector, Community Counseling | 1 (1 open, 0 closed) | Ohio GuideStone (OH, Open, 1d, NPI 1831438035) | 0 |
| 62 | BEN CARNEY | CEO | 1 (1 open, 0 closed) | Ohio GuideStone (OH, Open, 1d, NPI 1194156455, secondary match) | 0 |
| 63 | BRIDGETTE RENBARGER | CFO | 1 (1 open, 0 closed) | Boys Town RTC (NE, Open, 1d, NPI 1073609798) | 0 |
| 64 | BRUCE GOLDSMITH | Director | 1 (1 open, 0 closed) | Summit School at Nyack (NY, Open, 1d, NPI 1043766595, 1558536649) | 0 |
| 65 | CAROL SCHNEIDER | President CEO | 1 (0 open, 1 closed) | Timberline Knolls RTC (IL, Closed, 1d, NPI 1205894904) | 0 |
| 66 | CHRISTOPHER ANTHONY SCHRANTZ | Chief Financial Officer | 1 (1 open, 0 closed) | Allendale Association (IL, Open, 1d, NPI 1013215649, 1053619528 (+5)) | 0 |
| 67 | CINDY KNIGHT | Director | 1 (1 open, 0 closed) | Van Vleck House (WY, Open, 1d, NPI 1720288491) | 0 |
| 68 | CLINTON DORNY | CEO | 1 (1 open, 0 closed) | Discovery Ranch (UT, Open, 1d, NPI 1639328263) | 3 |
| 69 | CONSTANCE D. MASON | Senior Residential Counselor | 1 (1 open, 0 closed) | Youth Villages (TN, Open, 1d, NPI 1407998883) | 0 |
| 70 | CRAIG BIBB | Manager | 1 (1 open, 0 closed) | Five Oaks Achievement Center (TX, Open, 1d, NPI 1750420253) | 0 |
| 71 | DAVID GILLIES | Billing Consultant | 1 (0 open, 1 closed) | Wilderness Quest (UT, Closed, 1d, NPI 1477886059, secondary match) | 0 |
| 72 | DIANE E. BEDELL | Executive Director/DON | 1 (0 open, 1 closed) | Rose Rock Academy (OK, Closed, 1d, NPI 1306964077) | 0 |
| 73 | DON NITZ | Board Administrator | 1 (0 open, 1 closed) | Lakeside Academy (MI, Closed, 1d, NPI 1750618419) | 0 |
| 74 | ELIZABETH A CAREY | President & CEO | 1 (1 open, 0 closed) | Starr Commonwealth (MI, Open, 1d, NPI 1588706915) | 0 |
| 75 | ERIC BJORKLUND | President | 1 (1 open, 0 closed) | Alpine Academy (UT, Open, 1d, NPI 1831229731) | 0 |
| 76 | ERICA BAUER | CATSII | 1 (1 open, 0 closed) | Children’s Farm Home (OR, Open, 1d, NPI 1457539462) | 0 |
| 77 | FAY CADWALLADER | Community Services Director | 1 (1 open, 0 closed) | Morning Star Boys Ranch (WA, Open, 1d, NPI 1174897920) | 0 |
| 78 | FELICIA ALEXANDER | CEO/Administrator | 1 (1 open, 0 closed) | Blissful Living Group Home (CA, Open, 1d, NPI 1427723295) | 5 |
| 79 | GERI WILCOX | Finance Manager | 1 (0 open, 1 closed) | Academy at Swift River (MA, Closed, 1d, NPI 1285980797) | 0 |
| 80 | GINA KERMAN | Executive Director | 1 (1 open, 0 closed) | Rose-Mary Center (OH, Open, 1d, NPI 1700238391) | 0 |
| 81 | GLEN R ZAUGG | Chief Operation Officer | 1 (1 open, 0 closed) | Heritage Schools, Inc. (UT, Open, 1d, NPI 1578699468) | 1 |
| 82 | HOLLY HOPKINS | Podiatric Residency Manager | 1 (1 open, 0 closed) | SSM DePaul Health Center (MO, Open, 1d, NPI 1407740061) | 0 |
| 83 | HUGH ERIC BAUMGARTNER | CEO | 1 (1 open, 0 closed) | New Hope Carolinas PRTF (SC, Open, 1d, NPI 1831114735) | 0 |
| 84 | JACQUELINE MARIE BROCK | Clinical Therapist | 1 (1 open, 0 closed) | HMIH Cedar Crest, LLC (TX, Open, 1d, NPI 1194112672) | 124 |
| 85 | JARED BALMER | Director | 1 (1 open, 0 closed) | Viewpoint Center (UT, Open, 1d, NPI 1972635332) | 0 |
| 86 | JASON DRAKE | CEO/Executive Director | 1 (1 open, 0 closed) | Krause Children’s Center RTC (TX, Open, 1d, NPI 1801942057) | 0 |
| 87 | JAY MOORE | Vice President of Academic Affairs | 1 (1 open, 0 closed) | SSM DePaul Health Center (MO, Open, 1d, NPI 1093155905) | 0 |
| 88 | JEFFREY WARD | Director | 1 (1 open, 0 closed) | Divine Guidance Integrative Services (NC, Open, 1d, NPI 1043365646, 1326254582 (+2)) | 0 |
| 89 | JENNIFER WHIPPLE | Executive Director | 1 (0 open, 1 closed) | Wilderness Quest (UT, Closed, 1d, NPI 1598070047) | 0 |
| 90 | JEREMY COTTLE | CEO | 1 (0 open, 1 closed) | Provo Canyon School (UT, Closed, 1d, NPI 1073829057, secondary match) | 18 |
| 91 | JODI DALY | President/CEO | 1 (1 open, 0 closed) | Two Rivers Landing (WA, Open, 1d, NPI 1689812968) | 8 |
| 92 | JOHN HUFFINE | Clinical Director | 1 (0 open, 1 closed) | Evoke Cascades (OR, Closed, 1d, NPI 1144677345, 1588012363) | 0 |
| 93 | JOSHUA LENNON SWEENEY | CATS1 | 1 (1 open, 0 closed) | Children’s Farm Home (OR, Open, 1d, NPI 1316123326) | 0 |
| 94 | JOYCE 0DONGO | Administrator, member | 1 (1 open, 0 closed) | Basami House, LLC (AZ, Open, 1d, NPI 1609423417, 1710394614) | 0 |
| 95 | JUSTIN DAY | Co-Founder/Executive Director | 1 (1 open, 0 closed) | Vive Adolescent Care (UT, Open, 1d, NPI 1144868100) | 5 |
| 96 | KATHLEEN SHEA | Chief Financial Officer | 1 (0 open, 1 closed) | AdvoServ (DE, Closed, 1d, NPI 1437558194) | 0 |
| 97 | KENNETH ALLEN | Executive Director | 1 (0 open, 1 closed) | West Ridge Academy (UT, Closed, 1d, NPI 1871621920) | 0 |
| 98 | KORY KALE | CFO | 1 (1 open, 0 closed) | The Lighthouse (NC, Open, 1d, NPI 1558542407) | 1 |
| 99 | LINDA M NICHOLS | QA Director | 1 (1 open, 0 closed) | New Alternatives, Inc. (CA, Open, 1d, NPI 1265927677) | 13 |
| 100 | LUIS A VALDES | Administrator | 1 (1 open, 0 closed) | Shiloh Treatment Center (TX, Open, 1d, NPI 1992877948) | 39 |
| 101 | LYNAE MICHELLE EDMONDS | Treatment Team Leader | 1 (1 open, 0 closed) | Children’s Farm Home (OR, Open, 1d, NPI 1811108780) | 0 |
| 102 | MANDY JACKSON | BILLING SUPERVISOR | 1 (1 open, 0 closed) | Ohio GuideStone (OH, Open, 1d, NPI 1346501814, secondary match) | 0 |
| 103 | MARC SMITH | Lead Team Treatment Leader | 1 (1 open, 0 closed) | Children’s Farm Home (OR, Open, 1d, NPI 1942401781) | 0 |
| 104 | MARGIE ZIEMSKI | Credentialing Specialist | 1 (1 open, 0 closed) | Ohio GuideStone (OH, Open, 1d, NPI 1174680557, 1295096758) | 0 |
| 105 | MARK LOES | Director of Operations | 1 (1 open, 0 closed) | Sundown M Ranch (WA, Open, 1d, NPI 1154474104) | 2 |
| 106 | MARY LOU MASTRO | President, LOH | 1 (1 open, 0 closed) | Linden Oaks (IL, Open, 1d, NPI 1871628362) | 0 |
| 107 | MATTHEW D HOLT | Juvenile Services Administrator | 1 (1 open, 0 closed) | Adair County Bruce Normile Juvenile Justice Center (MO, Open, 1d, NPI 1831424951) | 0 |
| 108 | MAX AH QUIN | Clinical Director | 1 (0 open, 1 closed) | Provo Canyon School (UT, Closed, 1d, NPI 1255974085) | 18 |
| 109 | MELISSA NEGRETE | Office Manager | 1 (1 open, 0 closed) | La Europa Academy (UT, Open, 1d, NPI 1518099126) | 2 |
| 110 | MELISSA S CONNORS | Program Director | 1 (1 open, 0 closed) | Chamberlain International School (MA, Open, 1d, NPI 1881086254) | 0 |
| 111 | MICHELLE LYNNE CURRY | Court Services Administrator | 1 (1 open, 0 closed) | Adair County Bruce Normile Juvenile Justice Center (MO, Open, 1d, NPI 1679205520) | 0 |
| 112 | MICKEY MANNING | CEO | 1 (0 open, 1 closed) | Reflections Academy (MT, Closed, 1d, NPI 1912456856) | 0 |
| 113 | MINDY WATROUS | CEO | 1 (1 open, 0 closed) | Tennyson Center for Children (CO, Open, 1d, NPI 1356471718) | 0 |
| 114 | NICHOLAS ERNST | CEO, Clinical Director | 1 (1 open, 0 closed) | Summit Achievement (ME, Open, 1d, NPI 1497917371) | 0 |
| 115 | PAULA THOMAS-GEREKE | Community Therapist | 1 (1 open, 0 closed) | Ohio GuideStone (OH, Open, 1d, NPI 1942617030, secondary match) | 0 |
| 116 | ROBERT JEFFREY SIMPSON | Executive Director | 1 (1 open, 0 closed) | Uinta Academy (UT, Open, 1d, NPI 1457585754) | 0 |
| 117 | SCEALITA DRENNON | Behavior Specialist | 1 (1 open, 0 closed) | Youth Home, Inc. (AR, Open, 1d, NPI 1326232240, secondary match) | 0 |
| 118 | SHANE R PETERSEN | Chief Executive Officer | 1 (0 open, 1 closed) | Lifeline for Youth (UT, Closed, 1d, NPI 1780884742) | 0 |
| 119 | SHAUN WALDER | VP, Hospital PFS | 1 (1 open, 0 closed) | Linden Oaks (IL, Open, 1d, NPI 1619910460) | 0 |
| 120 | SISTER GLENNA VIRGINIA SMITH, OSB | Director | 1 (1 open, 0 closed) | Linton Hall Military School (VA, Open, 1d, NPI 1336388081) | 0 |
| 121 | SONYA RENEE WILLIAMS | Executive Director | 1 (1 open, 0 closed) | Children’s Village (AL, Open, 1d, NPI 1255444584) | 0 |
| 122 | STONE SORENSON | Program Director | 1 (1 open, 0 closed) | Sorenson’s Ranch School (UT, Open, 1d, NPI 1013991256) | 3 |
| 123 | SUSAN HARDY | Executive Director | 1 (0 open, 1 closed) | Asheville Academy for Girls (NC, Closed, 1d, NPI 1134422462) | 0 |
| 124 | TAMARA LISA WILLIAMS | Director of Nursing | 1 (0 open, 1 closed) | Timberline Knolls RTC (IL, Closed, 1d, NPI 1730271990) | 0 |
| 125 | THOMAS JEFFREY MAXWELL | Director | 1 (1 open, 0 closed) | Laurelwood Group Home (NC, Open, 1d, NPI 1215062666) | 6 |
| 126 | TIFFANY ALISHA CARTER | RN Administrator | 1 (1 open, 0 closed) | Sunflower Living LLC (AZ, Open, 1d, NPI 1720722630) | 6 |
| 127 | WALKER COOK VAVE | Skills Trainer | 1 (1 open, 0 closed) | Children’s Farm Home (OR, Open, 1d, NPI 1760827182) | 0 |
| 128 | ZACHARY CHAMPION | Billing Manager | 1 (0 open, 1 closed) | West Ridge Academy (UT, Closed, 1d, NPI 1376772285) | 0 |

## Part 3 Public Responses, Responsibility, and Career Outcomes for Key Executives and Officials

This section examines 22 prominent corporate executives, nonprofit CEOs, and CMS NPPES authorized officials linked to documented student deaths, sexual-abuse findings, or high-profile safety controversies. Every public response and employment outcome below is verified against dated public records. Where public sources do not document a statement or employment consequence, that absence is stated directly.

### Accountability Summary Across 22 Profiled Leaders

| Leader | Organization | Linked Deaths (DB) | Accepted Personal or Legal Liability | Criminal Charges for Student Death | Documented Employment Outcome |
| --- | --- | ---: | --- | --- | --- |
| Steve Filton | Universal Health Services | 9 (7 facs) | No; denied allegations, downplayed reports | None | Still CFO & EVP (2026) |
| Brian P. Farley | Acadia Healthcare | 3 (3 facs) | No; company settled $19.85M FCA without admitting liability | None | Still EVP, General Counsel & Secretary |
| Rusty E. Alexander | Rite of Passage | 6 (2 facs) | No public statement documented | None | No employment action documented in available sources |
| Ronald D. Hunter | Youth Opportunity Investments | 2 (2 facs) | No public statement documented | None | Listed as CEO in public corporate profiles; no employment action documented |
| Sharnell Spencer | Embark Behavioral Health | 2 (2 facs) | No public statement documented | None | No employment action documented in available sources |
| Keith Thompson | Newport Healthcare | 1 (1 fac) | No public statement documented | None | Chief Legal Officer (formerly Acadia Deputy GC) |
| Bryce Zundel | Diamond Ranch Academy | 4 (1 fac) | No personal public statement documented | None | Facility license revoked 2023; Zundel died October 2026 |
| Graham Shannonhouse | Trails Carolina | 2 (1 fac) | No; program disputed revocation, cited progress | None (DA declined charges Nov 2024) | Facility closed May 2024; named in federal civil suits |
| Brian Pace | Red Rock Canyon School | 3 (1 fac) | No public statement documented | None | Moved across multiple Utah programs; Lava Heights and Falcon Ridge remain Open |
| Mandy Moses | Sequel Youth & Family Services | 3 (1 fac) | No public statement documented | None | Promoted to COO before Sequel wound down around 2021 |
| Rich Johnson | ViaQuest (Summit Quest Academy) | 3 (1 fac) | No public statement on death documented | None | Stayed ViaQuest CEO 20 years until July 2026 exit amid Chancery embezzlement suit |
| Carroll "Cal" Salls | Daystar Residential / Shiloh | 2 (2 facs) | No; Shiloh operator claimed reviews found allegations without merit | None | Daystar license stripped 2011; left administration; died March 2023 |
| Kathy M. McMahon | Grove School (CT) | 4 (1 fac) | No public statement documented | None | No employment action documented; Grove School remains Open |
| Trina Packard | Youth Care of Utah | 2 (2 facs, shared NPI) | No; described prosecution of staff as "unjustified and unwarranted" | None | Kept CEO/ED role; served as NATSAP Utah President |
| Luke Hatch | Turn-About Ranch / KW Legacy Ranch | 2 (2 facs) | No public statement documented | None | Left Turn-About ~2010; co-founded and leads KW Legacy Ranch (Open) |
| Tonmoy Sharma | Sovereign Health Group | 1 (1 fac) | No public statement on death documented | None for death (indicted for $149M fraud) | Arrested at LAX on 8-count federal healthcare fraud indictment |
| Patrick W. Lawler | Youth Villages | 1 (1 fac) | No; defended staff protocols; May 2025 joint settlement | None | Still CEO ($1,761,449 comp in 2025) |
| L. David Dennis | Eckerd Connects | 1 (1 fac) | No public statement on 2000 death documented | None | Retired on own terms June 30, 2025 after 18 years as CEO |
| Carl E. Clark | Devereux Foundation | 3 (2 facs) | Acknowledged abuse trauma; $7.75M FCA settled without admitting liability | None | Still President & CEO ($871,262 comp in 2024) |
| Anselmo Villarreal / Juan Sanchez | Southwest Key Programs | 0 (DOJ sex-abuse suit) | No admission of liability; DOJ dismissed civil suit March 2025 | None for executives (worker got 19 yrs) | Sanchez resigned April 2019; Villarreal remains President & CEO |
| Michael "Mike" Chavers | Yellowstone Boys & Girls Ranch | 3 (1 fac, historical) | Issued transparency update on a separate staff misconduct case | None | Still CEO ($308,037 comp in 2024) |
| Glenda Crookes / Buff Williams | Judge Rotenberg Center / Cinnamon Hills | 0 (severe harm / NAA) | Crookes defends shock devices; Williams contested assault suit | None | Both remain in office ($606,895 and $878,667 comp) |

### Individual Verified Profiles

#### 1. Steve Filton (Universal Health Services, CFO and Executive Vice President)
- **Database record** Authorized official on 75 matched facilities (56 Open, 13 Closed, 6 Unknown), including 7 death facilities totaling 9 documented deaths (`Laurel Ridge Treatment Center RTC` TX 3 deaths, `Northwest Academy` ID, `Provo Canyon School` UT, `National Deaf Academy` FL, `Lakeside Behavioral Health System` TN, `Laurel Heights Hospital` GA, and `North Spring Behavioral Healthcare` VA), plus 451 severe citations and 4 sexual-abuse-flagged citations across his matched facilities. Several earlier deaths (1997-2006 at Laurel Ridge) preceded UHS's 2010 acquisition of Psychiatric Solutions, while deaths at Northwest Academy (2009), National Deaf Academy (2011-2012), Laurel Heights (2016), and North Spring (2018) occurred during Filton's tenure as UHS CFO.
- **Public response and responsibility** UHS and Filton did not accept responsibility for systemic abuse. Following BuzzFeed News investigations into UHS behavioral facilities, Filton told investors the reporting was "largely anecdotal" and said clinicians "tended to discount that reporting" ([Axios, Dec 2017](https://www.axios.com/2017/12/15/universal-health-services-dismisses-impact-of-buzzfeed-reports-1513301875)). In July 2020, UHS agreed to pay $122 million to settle federal False Claims Act allegations without admitting liability ([DOJ OPA, July 2020](https://www.justice.gov/archives/opa/pr/universal-health-services-inc-and-related-entities-pay-122-million-settle-false-claims-act)). After the June 2024 U.S. Senate Finance Committee report *Warehouses of Neglect* ([Senate Finance Committee, June 2024](https://www.finance.senate.gov/wp-content/uploads/media/doc/rtf_report_warehouses_of_neglect.pdf)), UHS issued a corporate response describing the report as "incomplete and misleading" ([UHS Statement, June 2024](https://uhs.com/wp-content/uploads/2024/12/UHS-Response-to-SFC-Report_FNL_061324.pdf)), and Filton told analysts UHS saw "virtually no impact from the Senate hearing and report" on referral volumes ([Behavioral Health Business, Sept 2024](https://bhbusiness.com/2024/09/03/senate-finance-chair-pressures-biden-administration-on-oversight-of-residential-treatment-facilities/)).
- **Employment outcome** Kept his job and was promoted to Executive Vice President and CFO. UHS promoted his recognition on Becker's 2026 hospital CFO list ([UHS News, 2026](https://uhs.com/news/steve-filton-named-to-beckers-hospital-and-health-system-cfos-to-know-2026/)).

#### 2. Brian Phillip Farley (Acadia Healthcare, EVP, General Counsel, and Secretary)
- **Database record** Authorized official on 25 matched facilities (21 Open, 4 Closed), including 3 death facilities totaling 3 deaths (`HMIH Cedar Crest, LLC` TX, Open, 2023 inspection citing client death; `Timberline Knolls RTC` IL, Closed Feb 2025, 2018 suicide; and `Southwood Psychiatric Hospital` PA, Open, 1992 suicide predating Acadia), plus 419 severe citations and 45 sexual-abuse-flagged citations across his matched facilities (24 at `Little Creek Behavioral Health` AR, 16 at `Yellow Rock Behavioral Health` AR, and 5 at `HMIH Cedar Crest` TX).
- **Public response and responsibility** Farley joined Acadia in July 2023 and oversees legal affairs ([Acadia Executive Team](https://www.acadiahealthcare.com/about/staff/senior-executive-team/)). On September 26, 2024, Acadia paid $19.85 million ($16.66 million federal, $3.19 million to four states) to resolve False Claims Act allegations without admitting liability ([DOJ OPA, Sept 2024](https://www.justice.gov/archives/opa/pr/acadia-healthcare-company-inc-pay-1985m-settle-allegations-relating-medically-unnecessary)). When Acadia closed Timberline Knolls on February 13, 2025 amid lawsuits and media investigations, the company disputed reporting as inaccurate and stated that "the landscape for the specialized programs and services offered by the facility had changed since Acadia acquired the facility 13 years ago" ([Becker's Behavioral Health, 2025](https://www.beckersbehavioralhealth.com/behavioral-health-news/dangerous-conditions-persisted-at-shuttered-acadia-facility-new-york-times/)). No personal public statement by Farley accepting responsibility is documented in available sources.
- **Employment outcome** Remains Executive Vice President, General Counsel, and Corporate Secretary at Acadia Healthcare ([Acadia Executive Team](https://www.acadiahealthcare.com/about/staff/senior-executive-team/)).

#### 3. Rusty E. Alexander (Rite of Passage, Business Managing Director)
- **Database record** Authorized official on 15 matched facilities (13 Open, 2 Closed), including 2 Open death facilities totaling 6 documented deaths (`Canyon State Academy` AZ, 4 deaths in 1994, 1998, 2020, and 2022; and `Arkansas Juvenile Assessment and Treatment Center` AR, 2 deaths in 1998 and 2005 prior to Rite of Passage's February 2024 NPI enumeration), plus 48 severe citations across matched facilities.
- **Public response and responsibility** No public statement or employment action documented in available sources. Rite of Passage featured Alexander in a March 2021 corporate spotlight as Business Managing Director based in Minden, Nevada and a leader of its COVID task force ([Rite of Passage Spotlight, March 2021](https://riteofpassage.com/wp-content/uploads/2021/03/Spotlight-on...-HWH-RustyAlexander.pdf)).
- **Employment outcome** No termination, resignation, or disciplinary action documented in available sources; CMS records show his NPI enrollments for Rite of Passage updated through March 2024.

#### 4. Ronald D. Hunter (Youth Opportunity Investments, CEO)
- **Database record** Authorized official on 26 matched facilities (23 Open, 0 Closed, 3 Unknown), including 2 Open death facilities totaling 2 deaths (`Rockdale Regional Juvenile Justice Center` TX, August 2017 suicide of 15-year-old Nacaya Matthews; and `Broward Youth Treatment Center` FL, 2016 death of a 17-year-old male), plus 41 severe citations and 4 sexual-abuse-flagged citations. Nacaya Matthews's parents filed a wrongful-death lawsuit following her 2017 death ([KWHI, Aug 2019](https://kwhi.com/2019/08/24/parents-suing-after-teenage-daughter-found-dead-in-milam-co-juvenile-facility/)).
- **Public response and responsibility** No public statement or employment action documented in available sources.
- **Employment outcome** Listed as CEO of Youth Opportunity Investments across corporate registries and active CMS NPPES enrollments updated through September 2023; no employment action documented in available sources.

#### 5. Sharnell Spencer (Embark Behavioral Health, Credentialing Manager)
- **Database record** Authorized official on 23 matched facilities (20 Open, 3 Closed) operating under Embark Behavioral Health entities (`Solacium Holdings`, `Solacium Sunrise`, `Change Academy at Lake of the Ozarks`, `InnerChange`), including 2 Open death facilities (`Sunrise RTC` UT, 2010 staff-driven vehicle rollover crash; and `Embark at Flathead Valley` MT, 2017 suicide of 16-year-old Ben Jackson), plus 29 severe citations.
- **Public response and responsibility** No public statement or employment action documented in available sources. Note that Spencer is a corporate credentialing manager who signs NPI enrollments administratively on behalf of Embark entities.
- **Employment outcome** No employment action documented in available sources; CMS records show her NPI updates continuing through May 2025.

#### 6. Keith Thompson (Newport Healthcare, Chief Legal and Development Officer)
- **Database record** Authorized official on 41 matched facilities (38 Open, 3 Closed), including 1 Open death facility (`Newport Academy - Port Townsend` WA, linked to a 2018 death at Gray Wolf Ranch prior to Newport's May 2019 NPI enumeration), plus 62 severe citations.
- **Public response and responsibility** No public statement or employment action documented in available sources.
- **Employment outcome** Serves as Chief Legal Officer at Newport Healthcare after previously serving as Deputy General Counsel at Acadia Healthcare, illustrating executive movement between major for-profit youth behavioral chains ([Your General Counsel](https://www.yourgeneralcounsel.com/keith-thompson-newport-healthcare/)).

#### 7. Bryce Zundel (Diamond Ranch Academy, Chief Financial Officer)
- **Database record** Authorized official on 3 matched Utah facilities, all Closed (`Diamond Ranch Academy`, `Olympus Academy`, and `Three Points Center`), including 4 documented deaths at Diamond Ranch Academy (2009 James Richard Shirey, two 2013 suicides, and December 20, 2022 medical-neglect death of 17-year-old Taylor Goodridge from untreated peritonitis). Three civil lawsuits are linked to Diamond Ranch Academy in `court_cases`.
- **Public response and responsibility** Following Taylor Goodridge's death, Utah regulators denied Diamond Ranch Academy's license renewal in 2023 and forced it to close ([Salt Lake Tribune, March 2024](https://www.sltrib.com/news/2024/03/12/after-girls-death-utah-closed/)). No personal public statement by Bryce Zundel accepting responsibility is documented in available sources.
- **Employment outcome** Diamond Ranch Academy closed permanently after losing its state license; Bryce Zundel passed away in October 2026 ([Larkin Mortuary Obituary, Oct 2026](https://www.larkinmortuary.com/obituary/view/bryce-zundel/)).

#### 8. Graham Shannonhouse (Trails Carolina, Founder and Executive Director)
- **Database record** Authorized official on `Trails Carolina` (NC, Closed), linked to 2 documented deaths (November 2014 death of 17-year-old Alec Lansing and February 2024 asphyxiation death of 12-year-old Clark Harman inside a sleeping bivy) and 3 linked civil court cases.
- **Public response and responsibility** North Carolina regulators revoked Trails Carolina's license on May 17, 2024. Before revocation, Trails Carolina leadership publicly contested the state's shutdown move and highlighted alleged program progress ([Kids Over Profits profile](https://kidsoverprofits.org/wp-content/themes/child/seeds/graham-shannonhouse.html)). In November 2024, District Attorney Andrew Murray declined to file criminal charges in Clark Harman's death, stating the evidence did not meet North Carolina's statutory threshold for criminal recklessness or intent ([WFAE, Nov 2024](https://www.wfae.org/crime-justice/2024-11-07/no-charges-in-death-of-12-year-old-at-wilderness-camp)). No personal acceptance of liability by Shannonhouse is documented in available sources.
- **Employment outcome** Trails Carolina remains permanently closed; Shannonhouse and parent network Family Help & Wellness remain named defendants in federal civil lawsuits, with no criminal charges filed ([WFAE, Nov 2024](https://www.wfae.org/crime-justice/2024-11-07/no-charges-in-death-of-12-year-old-at-wilderness-camp)).

#### 9. Brian Pace (Red Rock Canyon School, Falcon Ridge Ranch, and Lava Heights Academy)
- **Database record** Authorized official on 3 matched Utah facilities (2 Open, 1 Closed): `Red Rock Canyon School` (Closed, 3 documented deaths in 2002, 2003, and 2007, 6 linked civil lawsuits), `Falcon Ridge Ranch` (Open), and `Lava Heights Academy` (Open), plus 11 severe citations across those facilities.
- **Public response and responsibility** Red Rock Canyon School and its sister CARE programs faced state sanctions and investigative scrutiny over unreported staff misconduct and abuse allegations ([ProPublica, 2015](https://www.propublica.org/article/yet-another-scandal-rocks-utah-home-for-vulnerable-children)). No personal public statement by Brian Pace accepting responsibility is documented in available sources.
- **Employment outcome** CARE transferred Red Rock Canyon School and affiliated programs to Sequel Youth and Family Services around 2016; Falcon Ridge Ranch and Lava Heights Academy remain Open. No criminal charges or licensing ban against Pace are documented in available sources.

#### 10. Mandy Moses (Sequel Youth and Family Services, Chief Program Officer and COO)
- **Database record** Authorized official on 2 closed Sequel facilities (`Red Rock Canyon School` UT, 3 deaths; and `Sequel Pomegranate Health Systems` OH), with her Red Rock Canyon NPI enumerated in August 2016 and updated through November 2018.
- **Public response and responsibility** Sequel's residential chain faced national investigative scrutiny and multiple state closures over abuse, understaffing, and unsafe restraints ([Reveal, 2021](https://revealnews.org/podcast/the-bad-place-2021/)). No personal public statement by Mandy Moses accepting responsibility is documented in available sources.
- **Employment outcome** Moses rose from Chief Program Officer to Chief Operating Officer at Sequel before Sequel wound down and divested facilities around 2021 ([Reveal, 2021](https://revealnews.org/podcast/the-bad-place-2021/)). No criminal charges or regulatory sanctions against Moses are documented in available sources.

#### 11. Rich Johnson (ViaQuest Behavioral Health / Summit Quest Academy, Founder and CEO)
- **Database record** Primary authorized official on `Summit Quest Academy` (PA, Closed, `ViaQuest Behavioral Health, LLC`), linked to 3 recorded deaths in `facilities.deaths` (2005 James White and the February 2006 face-down restraint death of 16-year-old Giovanni "Joey" Alteriz, listed under two spelling variants in `death_notes_json`) and 1 civil case.
- **Public response and responsibility** No public statement by Rich Johnson regarding Summit Quest Academy or Joey Alteriz's death is documented in available sources.
- **Employment outcome** Johnson remained CEO of ViaQuest for 20 years after the 2006 Summit Quest restraint death. He departed only in July 2026, when ViaQuest and its majority investor Council Capital sued him and former CFO Michael Bell in Delaware Chancery Court alleging embezzlement, which Johnson denied as a business dispute ([CFO Dive, July 2026](https://www.cfodive.com/news/ex-viaquest-ceo-says-embezzlement-suit-business-dispute/825339/)). Emily Stickley succeeded him as CEO ([ViaQuest Announcement, July 2026](https://viaquestinc.com/viaquest-announces-executive-leadership-team-appointments/)).

#### 12. Carroll Morgan "Cal" Salls (Daystar Residential and Shiloh Treatment Center)
- **Database record** Authorized official on `Daystar Residential, Inc.` (TX, Closed, 2002 and 2010 restraint deaths ruled homicides; listed in `facilities.deaths` as 1) and secondary authorized official on `Shiloh Treatment Center` (TX, Open, 2001 restraint death, 39 severe citations). Also listed as Executive Director on Daystar Residential's 2019 Form 990.
- **Public response and responsibility** Texas suspended foster placements at Daystar in June 2010 after resident fights and abuse reports ([Texas Tribune, June 2010](https://www.texastribune.org/2010/06/15/state-halts-daystar-admissions-reports-new-abuse/)) and stripped Daystar's license in 2011. Affiliated Shiloh Treatment Center remained open under controlling owner Clay Dean Hill and later received federal unaccompanied-minor placements; Shiloh publicly claimed government reviews found abuse allegations "without merit" ([Reveal, 2018](https://revealnews.org/article/lawmaker-on-center-for-immigrant-kids-we-cannot-allow-this-house-of-horrors-to-continue-to-operate/)). No personal public apology or acceptance of responsibility by Cal Salls is documented in available sources.
- **Employment outcome** Daystar closed in 2011; Salls left residential administration and passed away in March 2023 ([Dignity Memorial Obituary, March 2023](https://www.dignitymemorial.com/obituaries/austin-tx/carroll-salls-11209262)). No criminal charges against Salls are documented in available sources.

#### 13. Kathy M. McMahon (Grove School, Business Manager)
- **Database record** Authorized official on `Grove School` (Madison, CT, Open), linked to 4 documented deaths (two students in a 1979 fire, 2005 suicide of Brendon Ogonowski, and May 20, 2021 suicide of 15-year-old Mia Fontana) and 1 federal wrongful-death lawsuit filed in November 2022 against Grove School, principals Richard and Peter Chorney, and clinicians alleging chronic nighttime understaffing ([Grenier Law Group, Nov 2022](https://grenierlawgroup.com/uncategorized/wrongful-death-lawsuit-filed-against-connecticut-boarding-school-for-death-of-15-year-old-girl/)).
- **Public response and responsibility** No public statement or employment action documented in available sources.
- **Employment outcome** Grove School remains Open; no employment action against McMahon or school leadership is documented in available sources.

#### 14. Trina Packard (Youth Care of Utah / Pine Ridge Academy, Executive Director and CEO)
- **Database record** Authorized official on 3 Utah facilities sharing NPI `1083767297` (`Youth Care of Utah`, Open; `Youth Care of Utah - Brighton House`, Open; and `Pine Ridge Academy`, Closed), tied to the June 2007 untreated medical death of 14-year-old Brendan Blum (small bowel infarction). Two frontline counselors were charged with third-degree felony child abuse or neglect, and Blum's parents brought a wrongful-death suit settled out of court.
- **Public response and responsibility** When Utah prosecutors charged the two counselors in October 2007, Packard publicly defended her staff and stated she was confident criminal prosecution was "unjustified and unwarranted" ([KSL, Oct 2007](https://www.ksl.com/article/news/utah/youth-center-workers-charged-in-childs-death/1958489)).
- **Employment outcome** Kept her executive position at Youth Care of Utah (which remains Open under Acadia Healthcare) and later served in industry leadership as President of NATSAP's Utah chapter. No regulatory sanction or criminal charge against Packard is documented in available sources.

#### 15. Luke Hatch (Turn-About Ranch and KW Legacy Ranch, Executive Director)
- **Database record** Authorized official on 2 Open facilities (`Turn-About Ranch` UT, 1 documented death: December 2016 killing of 61-year-old staff member James Woolsey during a resident escape; and `KW Legacy Ranch` NV, 1 documented death from unconfirmed 2013 survivor reports).
- **Public response and responsibility** Hatch departed Turn-About Ranch around 2010, six years before the 2016 killing of James Woolsey, to co-found KW Legacy Ranch in Nevada ([KW Legacy Ranch](https://kwlegacyranch.com/kw-legacy-ranch-strategic-plan/)). No public statement by Hatch regarding either facility's death reports is documented in available sources.
- **Employment outcome** Continues to lead KW Legacy Ranch as Executive and Clinical Director; both Turn-About Ranch and KW Legacy Ranch remain Open.

#### 16. Tonmoy Sharma (Sovereign Health Group, Founder and CEO)
- **Database record** Authorized official on 2 facilities (`Sovereign Health` CA, status Unknown, 1 documented death linked to a 2024 news report of an $11 million family settlement).
- **Public response and responsibility** No public statement by Sharma accepting responsibility for the patient death is documented in available sources.
- **Employment outcome** Sovereign Health ceased operations after federal scrutiny. Federal authorities arrested Sharma at Los Angeles International Airport on an eight-count federal indictment charging wire fraud, conspiracy, and illegal kickbacks in a $149 million private-insurer billing scheme involving $21 million in patient-broker kickbacks ([USAO C.D. Cal.](https://www.justice.gov/usao-cdca/pr/sovereign-health-group-founder-and-ex-ceo-arrested-indictment-alleging-long-running)). The prosecution targeted healthcare billing fraud, not a patient death.

#### 17. Patrick W. Lawler (Youth Villages, Founder and CEO)
- **Database record** Form 990 CEO of `Youth Villages Inc` (`58-1716970`, $483,465,306 ProPublica revenue in 2025, $548,174,615 XML FY2026, $1,761,449 CEO pay in 2025) and CMS NPPES authorized official on 9 Open facilities, including `Youth Villages` (TN, 1 documented death: November 16, 2023 restraint death of 17-year-old Alegend Jones) and 3 linked civil cases.
- **Public response and responsibility** After the medical examiner cited "complications of restraint" and a Shelby County grand jury indicted four staff members, Youth Villages consistently defended its employees as following therapeutic protocols; prosecutors later dropped the criminal charges ([Tennessee Bar Association, 2025](https://www.tba.org/?pg=LawBlog&blAction=showEntry&blogEntry=124903)). In May 2025, Youth Villages, Jones's estate, and civil rights counsel Ben Crump issued a joint settlement statement describing the death as a "devastating tragedy," stating all parties agreed staff followed therapeutic protocols, and committing Youth Villages to an independent expert safety review ([Youth Villages Joint Statement, May 2025](https://youthvillages.org/joint-statement-from-youth-villages-the-family-and-estate-of-alegend-jones-and-the-law-offices-of-ben-crump/)).
- **Employment outcome** Kept his job as CEO of Youth Villages, earning $1,761,449 in 2025 with all 9 matched facilities remaining Open.

#### 18. L. David Dennis (Eckerd Youth Alternatives / Eckerd Connects, President and CEO through June 2025)
- **Database record** Form 990 President and CEO of `Eckerd Youth Alternatives Inc` (`59-2551416`, $194,732,718 FY2024 revenue, $212,502,625 FY2025 XML, $891,562 compensation in 2024) matching 26 facilities, and CMS NPPES authorized official (under his earlier CFO title) on 18 facilities including closed `Camp E-Kel-Etu` (FL, 1 documented death: 2000 restraint death of a 12-year-old boy).
- **Public response and responsibility** No personal public statement by Dennis regarding the 2000 Camp E-Kel-Etu restraint death is documented in available sources (Dennis became CEO in 2007 after serving as CFO).
- **Employment outcome** Retired on his own schedule on June 30, 2025 after 18 years as CEO ([Tampa Bay Times, Dec 2024](https://www.tampabay.com/news/business/2024/12/18/eckerd-connects-ceo-retires-after-18-years-charge-nonprofit/)) and was succeeded by Michael D. Smith ([Eckerd Connects](https://eckerd.org/about/our-legacy/)).

#### 19. Carl E. Clark (Devereux Foundation, Chair, President, and CEO)
- **Database record** Form 990 Chair, President, and CEO of `Devereux Foundation` (`23-1390618`, $494,170,417 FY2024 revenue, $507,919,260 FY2025 XML, $871,262 compensation in 2024) matching 46 facilities, 3 documented deaths (2 at closed `Devereux Cleo Wallace Center` CO and 1 at open `Devereux` MA), 23 severe citations, 2 sexual-abuse-flagged Florida citations, and 15 total court cases in `court_cases` (1 facility-linked, 14 operator-level).
- **Public response and responsibility** Following *Philadelphia Inquirer* investigations into staff sexual abuse across Devereux facilities in 2020, Clark acknowledged the harm publicly, stating that "most of the kids we care for have been traumatized in their life outside of Devereux and the worst possible thing is to have that occur while they're in a therapeutic environment" ([Roe v. Devereux Plaintiff Brief quoting Inquirer](https://www.courthousenews.com/wp-content/uploads/2023/01/roe-vs.-the-devereux-foundation-plaintiff-initial-brief.pdf)). Devereux retained former U.S. Attorney General Loretta Lynch to lead an external safety audit ([WHYY, Sept 2020](https://whyy.org/articles/former-obama-ag-loretta-lynch-to-lead-audit-into-child-sexual-abuse-at-devereux/)). On December 22, 2026, Devereux agreed to pay $7.75 million to settle federal False Claims Act allegations over Pennsylvania psychiatric residential treatment facilities without admitting liability ([USAO E.D. Pa., Dec 2026](https://www.justice.gov/usao-edpa/pr/devereux-foundation-pay-775-million-resolve-allegations-related-psychiatric)).
- **Employment outcome** Remains Chair, President, and CEO of Devereux Foundation.

#### 20. Anselmo Villarreal and Juan Sanchez (Southwest Key Programs)
- **Database record** `Southwest Key Programs Inc` (`74-2481167`, $921,510,747 FY2024 revenue, dropping to $496,116,551 in FY2025 XML) paid CEO Anselmo Villarreal $1,166,741 in 2024 ($1,203,545 peak in 2022). Zero student deaths are recorded in `facilities`, while `court_cases` holds the 2018 federal criminal conviction of Casa Kokopelli youth care worker Levian Pacheco (19 years prison for sexual abuse of unaccompanied minors).
- **Public response and responsibility** Founder Juan Sanchez stepped down in March-April 2019 amid congressional scrutiny of executive pay and shelter operations ([Texas Tribune, March 2019](https://www.texastribune.org/2019/03/11/juan-sanchez-stepping-down-ceo-southwest-key-programs/)). Board member Anselmo Villarreal became President and CEO in February 2021 ([Southwest Key Leadership](https://southwestkey.org/anselmo-villarreal-2/)). In July 2024, DOJ sued Southwest Key alleging pervasive sexual abuse of children ages 5 to 17 across 2015-2023 ([DOJ OPA, July 2024](https://www.justice.gov/archives/opa/pr/justice-department-sues-southwest-key-sexual-abuse-and-harassment-children-shelters)). In March 2025, after HHS halted child placements and relocated children out of Southwest Key shelters, DOJ and Southwest Key filed a joint stipulation dismissing the civil lawsuit without a finding of liability ([DOJ OPA, March 2025](https://www.justice.gov/opa/pr/hhs-doj-move-end-sexual-abuse-and-harassment-unaccompanied-alien-children-shelters-operated)).
- **Employment outcome** Sanchez resigned in 2019; Villarreal remains President and CEO, though federal revenue contracted by nearly half in FY2025 following the HHS placement halt. No executive faced criminal charges.

#### 21. Michael "Mike" Chavers (Yellowstone Boys and Girls Ranch, CEO)
- **Database record** Form 990 CEO of `Yellowstone Boys & Girls Ranch` (`81-0262019`, $28,891,804 FY2024 revenue, $77,339,868 FY2025 XML, $308,037 compensation in 2024) and CMS NPPES authorized official on the Open Montana facility, linked to 3 historical student deaths (1984, 1984, and 1992, all before Chavers became CEO in August 2016) and 1 federal civil abuse lawsuit (`Dell'Isola v. Yellowstone Boys and Girls Ranch`, 2022).
- **Public response and responsibility** Chavers has issued public leadership statements emphasizing law-enforcement cooperation in a separate misconduct case involving a former employee ([YBGR CEO Update](https://www.ybgr.org/update-from-ceo-mike-chavers-regarding-former-employee-john-whiteside/)). No public statement by Chavers regarding the 1984-1992 deaths or accepting liability in `Dell'Isola` is documented in available sources.
- **Employment outcome** Remains CEO of Yellowstone Boys and Girls Ranch.

#### 22. Glenda Crookes (Judge Rotenberg Educational Center) and Buff Williams (Cinnamon Hills Youth Crisis Center)
- **Database record** Glenda Crookes leads `Judge Rotenberg Educational Center Inc` (`04-2489805`, MA, $118,594,179 FY2024 / $133,117,240 FY2025 XML, $606,895 comp in 2024, 2 linked civil court cases). Buff Williams leads `Cinnamon Hills Youth Crisis Center` (`87-0573781`, UT, $8,620,984 FY2024 / $9,355,515 FY2025 XML, $1,000,956 comp in 2024 and $878,667 in 2025, 13 severe Utah citations, $1.675M Schedule L loan and $466K-$798K related-party rent). Neither facility has a documented student death in `facilities.deaths`, though both represent major regulatory and governance flashpoints.
- **Public response and responsibility** Crookes and JRC leadership consistently defend electric-shock aversive devices as a court-supervised "treatment of last resort" while litigating against FDA oversight; on February 25, 2025, Chief Judge Beryl Howell granted summary judgment to the FDA in JRC's long-running FOIA lawsuit ([DOJ OIP, Feb 2025](https://www.justice.gov/oip/judge-rotenberg-educ-ctr-inc-v-fda-no-17-2092-2025-wl-604977-ddc-feb-25-2025-howell-j)). At Cinnamon Hills, Utah placed the center on conditional license status via a July 2022 Notice of Agency Action requiring retraining on behavior management and incident reporting ([Utah Office of Licensing NAA, July 2022](https://youthtoday.org/wp-content/uploads/sites/13/2023/04/5_Cinnamon-Hills-NAA-072122.pdf)), and a federal court in `Joseph v. Cinnamon Hills` allowed individual assault and battery claims against Buff Williams to survive summary judgment ([Justia D. Utah](https://law.justia.com/cases/federal/district-courts/utah/utdce/2:2012cv00790/85666/27/)). No public apology or admission of wrongdoing by Williams is documented in available sources.
- **Employment outcome** Both Crookes and Williams remain in their executive posts.

### Additional Nonprofit Leadership Transitions Noted in Part 1

For completeness on large nonprofits appearing in Table 1.1: Justice Resource Institute CEO Andrew Pond retired in 2024 after nearly 40 years and was succeeded by COO Mia DeMarco ([JRI Transition Announcement, Jan 2024](https://jri.org/news/jris-board-trustees-announces-ceo-transition/)). At Maple Lake Academy (UT, Office Manager Margo L. Vane), a Utah judge initially allowed the girls' program to stay open under a sealed court proceeding in September 2024 following the January 2022 death of 14-year-old Sofia Soto ([Salt Lake Tribune, June 2023](https://www.sltrib.com/news/2023/06/09/girl-died-maple-lake-academy-after/)), before the program announced the closure of its girls' unit in October 2024; no public statement or employment action involving Vane is documented in available sources. At ACH Child and Family Services (CEO Wayne Carson) and Comprehensive Healthcare (CEO Jodi Daly), both CEOs remain in office and no public statements on the linked facility deaths or employment actions are documented in available sources.

## Methodology and Data Boundaries

1. **Database snapshot** All facility, death, IRS Form 990, CMS NPPES, state inspection, and court counts come from read-only SQL queries against `data/rainy_city_labs.sqlite` (`built_at_utc = 2026-12-31T02:08:38.094287+00:00`, 5,171 facilities, 206 death facilities / 261 deaths, 988 IRS 990 organizations, 36,260 parsed 990 people rows, 4,523 facility-NPPES matches, 84,650 state citations, and 313 court cases).
2. **Distinct citation counting** Every citation count aggregates `DISTINCT citation_id` across `facility_license_matches` joined to `inspection_citations` so facilities holding multiple licenses are never double-counted.
3. **Executive compensation** Compensation figures take the maximum of `total_comp` and `sched_j_total_comp` per person in the latest XML-parsed tax year for each EIN, deduplicated by person name. Where an EIN had no XML-parsed people rows or only uncompensated board officers, that is shown explicitly as `$0` or `None parsed`.
4. **Zero-fabrication verification** Every public statement, settlement term, regulatory revocation, and employment outcome in Part 3 was verified against resolved primary or news URLs. Where available public sources did not record a statement or employment consequence, the report states that gap plainly.
