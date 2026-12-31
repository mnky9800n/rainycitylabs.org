# Rainy City Labs Data Pipeline

Reproducible public-record collection and linkage scripts for Rainy City Labs. The pipeline joins US youth residential facility records from Kids Over Profits (`facilities.json`, 5,171 mapped US records) with CMS NPPES (NPI-2 organization providers), IRS Form 990 filings and XML schedules, and state licensing and inspection records across 29 US states into a unified SQLite dossier database (`data/rainy_city_labs.sqlite`).

Raw harvested outputs, API caches, and the generated SQLite database live under `data/` and are excluded from version control via `.gitignore`. All scripts are designed to run on small hosts without storing multi-gigabyte bulk archives.

## Repository Layout

- `scripts/fetch_nppes.py` harvests CMS NPPES REST API v2.1 NPI-2 records across youth residential treatment taxonomies and targeted organization/address lookups, outputting `data/nppes/*`.
- `scripts/fetch_990.py` links facilities and NPPES legal names to IRS Exempt Organizations BMF and ProPublica Nonprofit Explorer v2, then parses up to three recent IRS Form 990 XML returns per matched EIN (Part VII, Schedule J, Schedule R, Schedule L, Part VIII, Part IX), outputting `data/irs990/*`.
- `scripts/fetch_inspections_ca_tx.py` harvests California (CHHS Open Data, CDSS AB 388 workbooks, DHCS, CDPH) and Texas (HHSC Socrata Open Data API) state licenses, deficiency citations, and enforcement actions into `data/inspections/ca/` and `data/inspections/tx/`.
- `scripts/fetch_inspections_ut_other.py` harvests Utah and 26 additional US states from open public endpoints (Kids Over Profits Open Data CC BY-SA 4.0, NC DHHS DHSR MHLCS sanctions, NY OMH/OCFS Socrata directories) into `data/inspections/ut/` and `data/inspections/other/`, logging sealed or CAPTCHA-gated portals without bypassing them.
- `scripts/fetch_court_cases.py` harvests HHS OIG LEIE exclusions, DOJ Press Releases API, GovInfo USCOURTS, Kids Over Profits lawsuit records, and verified state/county death-facility criminal prosecutions into `data/courts/` and generates `reports/court_accountability_report.md`.
- `scripts/build_dossier_db.py` loads `facilities.json`, `data/nppes/*`, `data/irs990/*`, `data/inspections/*`, and `data/courts/*` into `data/rainy_city_labs.sqlite` with foreign-key enforcement and generates `reports/coverage_report.md` directly from SQLite queries.
- `scripts/export_map_dossiers.py` exports compact static JSON enrichment summaries and 100 sharded facility dossiers from `data/rainy_city_labs.sqlite` for the interactive map at `rainycitylabs.org`.
- `scripts/package_public_release.py` packages the sanitized public dataset release under `dist/release-v2026-12-31/` (public SQLite omitting `facilities` and all phone columns, compressed CSV and JSONL table bundles, `DATA_LICENSE_CC_BY_4.0.txt`, `DATA_DICTIONARY.md`, `release_manifest.json`, and `SHA256SUMS.txt`).
- `reports/coverage_report.md` holds the latest SQL-verified coverage, citation, court/OIG, and portal availability report.
- `reports/court_accountability_report.md` documents criminal prosecution, civil lawsuit, and HHS OIG exclusion rates across severe-harm and student-death facilities.
- `records_requests/` holds ready-to-file state public records request letters for Utah (GRAMA), Texas (TPIA), California (CPRA), North Carolina (NC Public Records Law), and Florida (Chapter 119).

## Running the Pipeline

Install dependencies with `uv` (Python 3.11+):

```bash
uv sync
```

Run the stages in order:

```bash
uv run python scripts/fetch_nppes.py
uv run python scripts/fetch_990.py
uv run python scripts/fetch_inspections_ca_tx.py
uv run python scripts/fetch_inspections_ut_other.py
uv run python scripts/fetch_court_cases.py
uv run python scripts/build_dossier_db.py
uv run python scripts/export_map_dossiers.py
uv run python scripts/package_public_release.py
```

Each harvester caches API responses under `data/` for resumable runs.

## SQLite Schema Overview

The database `data/rainy_city_labs.sqlite` contains sixteen core tables plus a `build_metadata` table and a `v_facility_dossier` summary view.

| Table | Primary Key | Description |
| --- | --- | --- |
| `facilities` | `id` | Kids Over Profits mapped US youth residential facilities, status, operators, aliases, and documented student deaths |
| `nppes_records` | `npi` | CMS NPPES NPI-2 organizations, taxonomies, practice/mailing addresses, authorized officials, and state/Medicaid identifiers |
| `facility_nppes_matches` | `(facility_id, npi)` | Scored facility-to-NPI links with confidence tier (`exact_address_state`, `exact_name_city`, `exact_name_state`, `fuzzy_high`, `operator_state`) |
| `irs990_orgs` | `ein` | Matched nonprofit organizations with latest revenue, expenses, assets, NTEE code, and ProPublica links |
| `facility_990_matches` | `(facility_id, ein)` | Scored facility-to-EIN links with confidence tier and match source (`facility_name`, `nppes_legal_name`, `operator`, `aka`) |
| `irs990_filings` | `id` | Historical Form 990 filings enriched with XML Part VIII/IX government grants, fees, and employee counts |
| `irs990_people` | `id` | Parsed Form 990 Part VII and Schedule J officers, directors, trustees, key employees, and highest-paid staff |
| `irs990_schedule_r` | `id` | Parsed Schedule R disregarded LLCs, related tax-exempt organizations, partnerships, corporations/trusts, and Part V intercompany transactions |
| `irs990_schedule_l` | `id` | Parsed Schedule L excess benefit disclosures, insider loans, grants, and business transactions |
| `state_licenses` | `license_key` | State-licensed youth residential programs harvested across 29 US states |
| `facility_license_matches` | `(facility_id, license_key)` | Scored facility-to-state-license links with confidence tier and match basis |
| `inspection_citations` | `citation_id` | Verbatim state deficiency citations, AB 388 summaries, enforcement sanctions, and normalized harm/enforcement flags |
| `court_cases` | `case_id` | Verified federal and state criminal cases and civil abuse, wrongful death, and False Claims Act lawsuits |
| `facility_court_matches` | `(facility_id, case_id)` | Foreign-key links between facilities and court cases |
| `oig_exclusions` | `exclusion_id` | Verified HHS OIG LEIE exclusions for matched authorized officials and youth-RTC NPIs |
| `facility_oig_matches` | `(facility_id, exclusion_id)` | Foreign-key links between facilities and OIG exclusions |

## Example Queries

Count matched facilities and linked student deaths across federal and state registries:

```sql
SELECT
  COUNT(*) AS facilities,
  SUM(CASE WHEN nppes_match_count > 0 OR irs990_match_count > 0 OR license_match_count > 0 THEN 1 ELSE 0 END) AS linked_facilities,
  SUM(deaths) AS total_deaths,
  SUM(CASE WHEN nppes_match_count > 0 OR irs990_match_count > 0 OR license_match_count > 0 THEN deaths ELSE 0 END) AS linked_deaths
FROM v_facility_dossier;
```

Rank matched facilities by severe state inspection citations:

```sql
SELECT facility_name, state, status, deaths, citation_count, severe_citation_count, primary_ein_formatted
FROM v_facility_dossier
WHERE severe_citation_count > 0
ORDER BY severe_citation_count DESC, citation_count DESC
LIMIT 20;
```

## Public Dataset Release

Prebuilt public data releases are published via GitHub Releases (`https://github.com/mnky9800n/rainycitylabs.org/releases/tag/v2026-12-31`). Each release ships `rainy_city_labs_public.sqlite.gz`, four per-domain CSV and JSONL bundles (`nppes_bundle.tar.gz`, `irs990_bundle.tar.gz`, `inspections_29states_bundle.tar.gz`, `courts_and_oig_bundle.tar.gz`), `DATA_LICENSE_CC_BY_4.0.txt`, `DATA_DICTIONARY.md`, `release_manifest.json`, and `SHA256SUMS.txt`.

Public releases exclude the upstream Kids Over Profits `facilities.json` table and Unsilenced Facility Deaths data, and strip all telephone and fax columns. Linkage tables carry integer `facility_id` keys so researchers can join directly to upstream `facilities.json` from Kids Over Profits Open Data (`https://kidsoverprofits.org/open-data/`, CC BY-SA 4.0).

## License

Code, documentation, public records templates, and reports in this repository are released under the MIT + NO CLAUDE License (`MITNC-1.0`, `LicenseRef-MITNC-1.0`). See `LICENSE` for full terms. Source facility records and open inspection archives from Kids Over Profits carry CC BY-SA 4.0, and federal and state registry records from CMS NPPES, IRS Form 990, and state open-data portals are public US government records.
