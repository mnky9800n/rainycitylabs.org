# Rainy City Labs Agent Guide

This file tells AI agents, researchers, and developers how to query, verify, cite, and contribute to Rainy City Labs (`https://rainycitylabs.org/`, monorepo `https://github.com/mnky9800n/rainycitylabs.org`).

## How to inspect Rainy City Labs data quickly

Choose the lightest endpoint that answers your question instead of scraping HTML pages.

1. **Single facility lookup (no download needed).**
   - Find the numeric `facility_id` from upstream `https://johnspace.xyz/troubled-teens-map/data/facilities.json` or `https://rainycitylabs.org/data/enrichment_summary.json`.
   - Compute `shard = str(facility_id % 100).zfill(2)` and fetch `https://rainycitylabs.org/data/dossiers/<shard>.json`, then read key `str(facility_id)`.
   - Link users to the live interactive dossier at `https://rainycitylabs.org/?facility=<facility_id>#map`.
2. **Full analytical queries (SQLite or CSV/JSONL).**
   - Fetch `https://rainycitylabs.org/datasets/release_manifest.json` to get the latest Release tag, exact asset URLs, row counts, and SHA-256 checksums.
   - Download `rainy_city_labs_public.sqlite.gz` and `SHA256SUMS.txt` from the GitHub Release, verify the checksum, decompress, and query with `sqlite3`.
   - Per-table CSV and JSONL bundles (`nppes_bundle.tar.gz`, `irs990_bundle.tar.gz`, `inspections_29states_bundle.tar.gz`, `courts_and_oig_bundle.tar.gz`) and `DATA_DICTIONARY.md` are attached to the same Release.
3. **Reading investigative findings.**
   - Read the raw Markdown reports directly under `pipeline/reports/` (also served at `https://rainycitylabs.org/pipeline/reports/<filename>.md` and rendered as HTML under `https://rainycitylabs.org/reports/`).

## Joining Rainy City Labs public SQLite to upstream facilities

Rainy City Labs does not re-host Kids Over Profits (`CC BY-SA 4.0`) or Unsilenced Facility Deaths inside its `CC BY 4.0` release. All linkage tables (`facility_nppes_matches`, `facility_990_matches`, `facility_license_matches`, `facility_court_matches`, `facility_oig_matches`) key on integer `facility_id`.

```python
import gzip
import json
import shutil
import sqlite3
import urllib.request

# 1. Fetch upstream facilities.json (Kids Over Profits + Unsilenced)
with urllib.request.urlopen("https://johnspace.xyz/troubled-teens-map/data/facilities.json") as r:
    facilities = json.load(r)
by_id = {int(row["id"]): row for row in facilities}

# 2. Decompress rainy_city_labs_public.sqlite.gz (after verifying SHA256SUMS.txt)
with gzip.open("rainy_city_labs_public.sqlite.gz", "rb") as src, open("rainy_city_labs_public.sqlite", "wb") as dst:
    shutil.copyfileobj(src, dst)

# 3. Query Rainy City Labs tables and join in memory by facility_id
con = sqlite3.connect("rainy_city_labs_public.sqlite")
rows = con.execute("""
    SELECT flm.facility_id, COUNT(DISTINCT ic.citation_key) AS severe_citations
    FROM facility_license_matches flm
    JOIN inspection_citations ic ON ic.license_key = flm.license_key
    WHERE ic.is_severe = 1
    GROUP BY flm.facility_id
    ORDER BY severe_citations DESC
    LIMIT 10
""").fetchall()

for fid, severe in rows:
    fac = by_id.get(fid, {})
    print(fid, fac.get("name"), fac.get("state"), severe)
```

## Monorepo layout

- `index.html`, `map.js`, `style.css`, `assets/` hold the static site root and Leaflet map with `?facility=<id>` deep-links.
- `data/enrichment_summary.json` and `data/dossiers/00.json`..`99.json` hold pre-built map dossier shards served over GitHub Pages.
- `datasets/` holds the public datasets catalog (`index.html`) and live `release_manifest.json`.
- `reports/` holds rendered HTML reports (`report-1/`, `facilities-over-100-severe-citations/`, `executives-and-authorized-officials-deaths/`, `verified-criminal-findings/`, `top25-landlord-trace/`, `coverage-report/`).
- `records-requests/` holds the rendered HTML page of ready-to-file state open-records letters.
- `pipeline/scripts/` holds Python harvest, SQLite build, map dossier export (`export_map_dossiers.py`), and sanitized public release packaging (`package_public_release.py`) scripts.
- `pipeline/reports/` holds the canonical Markdown source for every investigative report.
- `pipeline/records_requests/` holds the canonical Markdown source for the 6 state open-records request templates.
- `.github/workflows/sync-release.yml` automatically refreshes `data/` and `datasets/release_manifest.json` and triggers GitHub Pages whenever a GitHub Release is published or edited.
- `.nojekyll` tells GitHub Pages to serve static files directly without Jekyll processing.

## Strict accuracy and safety rules for agents

1. **Separate registry presence from wrongdoing.** Matching a facility in `nppes_records`, `irs990_orgs`, or `state_licenses` means it appears in routine billing, tax, or state licensing records. It does not imply a criminal investigation or civil suit. Check `court_cases` (`is_criminal = 1` vs `0`) and `inspection_citations` (`is_severe = 1`) separately.
2. **Verify every number and URL before reporting.** Every citation, court docket, and exclusion record includes a `source_url`. Never invent docket numbers, agency findings, public statements, or employment outcomes. When public records do not document an executive response or job outcome, state that plainly.
3. **Check dates and campus history.** Before tying a documented student death or abuse citation to an NPPES authorized official, nonprofit CEO, or deeded property owner, compare the event date against acquisition dates, filing tax years, and license effective dates.
4. **Understand coverage gaps.** State inspection logs currently cover `29` states; Utah, California, Texas, North Carolina, and Florida still hold unposted or portal-gated files covered by `pipeline/records_requests/`. County-level trial dockets without federal filings or appeals are often absent from online court indexes.
5. **Never bypass gates or scrape protected portals.** Do not solve CAPTCHAs, evade Cloudflare or WAF blocks, or probe private endpoints when extending harvesters. Document gated portals openly and file statutory public-records requests instead.
6. **Repository hygiene and secrets.** Never commit `pipeline/data/`, `pipeline/dist/`, `.env`, or API tokens (`COURTLISTENER_API_TOKEN`, etc.). Raw bulk archives belong on GitHub Releases, not in git history.
7. **Privacy boundaries.** Public dataset releases strip raw phone and fax fields from NPPES and state license tables (`privacy_redactions` in `datasets/release_manifest.json`). Preserve this strip when rebuilding public bundles.

## Updating the site from a new GitHub Release

Publishing or editing a GitHub Release on `mnky9800n/rainycitylabs.org` with `rainy_city_labs_public.sqlite.gz`, `release_manifest.json`, and `SHA256SUMS.txt` automatically runs `.github/workflows/sync-release.yml`. The workflow checks SHA-256 hashes, downloads upstream `facilities.json`, runs `pipeline/scripts/export_map_dossiers.py --public-db ... --facilities-json ... --out-dir data`, updates `datasets/release_manifest.json`, commits any changed files to `main`, and requests a GitHub Pages rebuild.

## Licenses and contact

- **Code** in this repository (`LICENSE`): `LicenseRef-MITNC-1.0`.
- **Rainy City Labs harvested datasets** (GitHub Releases): `CC BY 4.0`.
- **Upstream base datasets** (linked, not re-hosted): Kids Over Profits Open Data (`CC BY-SA 4.0`) and Unsilenced Facility Deaths.
- **Corrections, redactions, and public records:** johnm.aiken@gmail.com.
