# State Public Records Request Templates

This directory holds ready-to-file public records requests for the five highest-priority states in `data/rainy_city_labs.sqlite` (Utah, Texas, California, North Carolina, and Florida). Public state licensing portals commonly drop older inspection reports after a rolling window (such as 36 months in Utah), omit closed facilities, withhold restraint and critical-incident logs, or omit corporate ownership disclosures submitted during licensing. These requests target those gaps for open youth residential facilities and facilities with documented student deaths.

## Priority states and official channels

Counts below come directly from `data/rainy_city_labs.sqlite` (Kids Over Profits mapped US facilities joined to CMS NPPES and IRS Form 990).

| State | Facilities (Open) | Death Facilities (Deaths) | Agency | Governing Law | Submission Channel | Template |
| --- | ---: | ---: | --- | --- | --- | --- |
| Utah | 278 (177) | 34 (40) | Utah DHHS Division of Licensing and Background Checks | GRAMA (Utah Code Title 63G, Ch. 2) | https://openrecords.utah.gov | `utah_grama.md` |
| Texas | 435 (377) | 20 (25) | Texas HHSC (Residential Child Care Regulation) | TPIA (Tex. Gov't Code Ch. 552) | OpenRecordsRequest@hhs.texas.gov | `texas_tpia.md` |
| California | 703 (612) | 8 (10) | CDSS Community Care Licensing Division | CPRA (Cal. Gov't Code §§ 7920.000 et seq.) | https://www.cdss.ca.gov/public-record-requests | `california_cpra.md` |
| North Carolina | 361 (320) | 9 (10) | NCDHHS (DHSR and DSS) | NC Public Records Law (N.C.G.S. Ch. 132) | public.records@dhhs.nc.gov | `north_carolina_prr.md` |
| Florida | 215 (117) | 14 (18) | FL DCF and FL AHCA | Florida Public Records Act (Fla. Stat. Ch. 119) | dcf.recordscustodian@myflfamilies.com and publicrecordsreq@ahca.myflorida.com | `florida_ch119.md` |

## How to file

1. Replace `[DATE]` with the filing date and confirm your contact information (`johnm.aiken@gmail.com`).
2. File in batches when a schedule lists more than 10 facilities. Submitting 5 to 10 facilities per request keeps agency review time under special-charge thresholds and avoids broad-scope delays. In Utah, wait at least 10 business days between separate GRAMA fee-waiver requests to the same agency because Utah Code § 63G-2-203 limits consecutive fee waivers filed inside a 10-business-day window by non-media requesters.
3. Request electronic records (searchable PDF, CSV, or Excel) delivered by email or portal download to avoid per-page copying and postage costs.
4. Keep a tracking spreadsheet with the submission date, agency reference number, facilities covered, statutory response date, and any fee estimate received.
5. Watch mandatory reply clocks. Under Texas Government Code § 552.2615, if Texas HHSC issues a written cost estimate over $40, you must respond in writing within 10 business days (accepting the estimate, narrowing the scope, or disputing the charge) or the request is withdrawn by operation of law.
6. Where two divisions share jurisdiction (NCDHHS DHSR and DSS in North Carolina, and DCF and AHCA in Florida), submit separate requests matched to the agency that licenses each facility type. The North Carolina and Florida templates separate those targets for you.

## Fee waiver language for public-interest research

Use the following language when submitting through web forms that ask for a standalone fee-waiver justification:

> I request a full waiver of all search, review, and duplication fees. This request is made by John M. Aiken on behalf of Rainy City Labs for noncommercial public-interest research into the safety, regulatory compliance, and corporate ownership of state-licensed youth residential facilities. Responsive records will be incorporated into an open, publicly accessible dataset and analysis intended to inform families, researchers, and policymakers. Release of these records primarily benefits the general public and serves no commercial purpose. If the agency declines a fee waiver, please provide an itemized written cost estimate before incurring any fees above $25 so I may review the estimate or narrow the scope of the request.

Statutory fee rules vary across the five states:

- Utah (Utah Code § 63G-2-203(4)) and Texas (Tex. Gov't Code § 552.267) contain explicit public-interest fee waiver provisions.
- California (Cal. Gov't Code § 7922.530) limits fees to the direct cost of duplication (excluding staff search and redaction time) and permits discretionary waivers, though waivers are not mandatory.
- North Carolina (N.C.G.S. § 132-6.2) restricts charges to the actual cost of reproduction unless a request requires extensive IT or clerical work, and agencies normally release small electronic batches at no charge.
- Florida (Fla. Stat. § 119.07(4)) does not create a statutory right to a public-interest fee waiver and allows agencies to assess a special service charge under § 119.07(4)(d) for extensive clerical or IT time spent locating and redacting records. Narrowing each Florida batch to specific document categories and requesting an advance written estimate is the main way to keep costs low.

## Expected redactions and exemptions

Agencies reviewing youth residential facility files are required by federal and state privacy laws to redact certain fields before disclosure. Expect redactions covering:

- Names, birth dates, and identifying details of minors placed in residential care (protected under state juvenile confidentiality statutes and state child welfare laws such as Fla. Stat. § 39.202 and Tex. Hum. Res. Code Ch. 40 and 42).
- Individual medical, psychiatric, and clinical treatment details protected under HIPAA and state behavioral health privacy laws.
- Identities of individuals who reported suspected child abuse or neglect.
- Open, unsubstantiated, or active law-enforcement and child protective investigation files.
- Personal identifiers of facility staff, including Social Security numbers, home addresses, and background-check criminal history printouts.

The following information is generally public record once minor and reporter identifiers are redacted, and you should ask for a specific statutory citation if an agency withholds it in full:

- Facility names, license numbers, licensed bed capacities, and operating dates.
- Inspection dates, cited state rule or statutory numbers, factual descriptions of substantiated deficiencies, and facility plans of correction.
- Formal enforcement actions, including notices of agency action, conditional licenses, probation orders, civil monetary penalties, admissions freezes, and license revocations.
- Aggregate or de-identified counts and summaries of physical restraints, seclusion episodes, and critical incidents submitted to state licensing regulators.
- Corporate ownership disclosures, controlling legal entity names, registered officers or managing members, and change-of-ownership filings submitted in licensing applications.

## Target selection method

Every facility name, status, documented death count, street address, matched NPI, legal name, and matched EIN in the five state schedules was queried read-only from `data/rainy_city_labs.sqlite`. Each schedule prioritizes currently open facilities and facilities with documented student deaths, alongside major multi-site operators linked through CMS NPPES and IRS Form 990. Juvenile detention centers operated by county probation or state juvenile justice agencies are excluded from human-services licensing templates where another state agency holds jurisdiction.
