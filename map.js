// SPDX-License-Identifier: LicenseRef-MITNC-1.0
// Copyright (c) 2026 Rainy City Labs (John M. Aiken)

(() => {
  "use strict";

  const DATA_URL = "https://johnspace.xyz/troubled-teens-map/data/facilities.json";
  const ENRICHMENT_SUMMARY_URL = "data/enrichment_summary.json";
  const DOSSIER_SHARD_BASE = "data/dossiers/";
  const US_CENTER = [38.2, -97.5];
  const US_ZOOM = 4;
  const US_BOUNDS = [
    [24.2, -125.2],
    [49.5, -66.5],
  ];

  const STATUS_COLORS = {
    Open: "#EC2D55",
    Closed: "#64748B",
    Other: "#EAB308",
  };

  const PRECISION_NOTES = {
    zip: "Mapped to ZIP code area",
    city: "Mapped to city center",
    county: "Mapped to county center",
    state: "Approximate state location only",
  };

  const HARM_FLAG_LABELS = {
    death: "Death",
    suicide: "Suicide / self-harm",
    sexual: "Sexual",
    abuse: "Abuse",
    restraint: "Restraint",
    seclusion: "Seclusion",
    isolation: "Isolation",
    neglect: "Neglect",
    injury: "Injury",
    medical: "Medical",
    runaway: "Runaway / elopement",
    supervision: "Supervision",
    law_enforcement_arrest: "Police / arrest",
    revocation_suspension: "Revocation / suspension",
    staff_exclusion: "Staff exclusion",
    background_check: "Background check",
  };

  const SKULL_SVG =
    '<svg viewBox="0 0 24 24" aria-hidden="true">' +
    '<path d="M12 2.5C6.8 2.5 3.5 6 3.5 10.7c0 2.6 1.2 4.8 3.2 6.1v2.7c0 .8.6 1.5 1.5 1.5h7.6c.9 0 1.5-.7 1.5-1.5v-2.7c2-1.3 3.2-3.5 3.2-6.1C20.5 6 17.2 2.5 12 2.5z" fill="#FFFFFF"/>' +
    '<circle cx="8.9" cy="11.2" r="2.05" fill="#000000"/>' +
    '<circle cx="15.1" cy="11.2" r="2.05" fill="#000000"/>' +
    '<path d="M12 13.6l-1.15 2.2h2.3L12 13.6z" fill="#000000"/>' +
    '<path d="M9.4 18.2v2.8M12 18.2v2.8M14.6 18.2v2.8" stroke="#000000" stroke-width="1.4" stroke-linecap="round"/>' +
    "</svg>";

  const STATE_LABELS = {
    AL: "Alabama", AK: "Alaska", AZ: "Arizona", AR: "Arkansas", CA: "California",
    CO: "Colorado", CT: "Connecticut", DE: "Delaware", DC: "District of Columbia",
    FL: "Florida", GA: "Georgia", HI: "Hawaii", ID: "Idaho", IL: "Illinois",
    IN: "Indiana", IA: "Iowa", KS: "Kansas", KY: "Kentucky", LA: "Louisiana",
    ME: "Maine", MD: "Maryland", MA: "Massachusetts", MI: "Michigan", MN: "Minnesota",
    MS: "Mississippi", MO: "Missouri", MT: "Montana", NE: "Nebraska", NV: "Nevada",
    NH: "New Hampshire", NJ: "New Jersey", NM: "New Mexico", NY: "New York",
    NC: "North Carolina", ND: "North Dakota", OH: "Ohio", OK: "Oklahoma",
    OR: "Oregon", PA: "Pennsylvania", PR: "Puerto Rico", RI: "Rhode Island",
    SC: "South Carolina", SD: "South Dakota", TN: "Tennessee", TX: "Texas",
    UT: "Utah", VT: "Vermont", VA: "Virginia", VI: "US Virgin Islands",
    WA: "Washington", WV: "West Virginia", WI: "Wisconsin", WY: "Wyoming",
  };

  const mapEl = document.getElementById("facility-map");
  if (!mapEl || typeof L === "undefined") return;

  const isTouchDevice =
    window.matchMedia("(pointer: coarse)").matches ||
    "ontouchstart" in window ||
    navigator.maxTouchPoints > 0;

  function isMobileLayout() {
    return window.innerWidth <= 760;
  }

  const map = L.map(mapEl, {
    center: US_CENTER,
    zoom: US_ZOOM,
    minZoom: 2,
    maxZoom: 16,
    zoomSnap: 0.25,
    zoomDelta: 0.5,
    preferCanvas: true,
    scrollWheelZoom: false,
    zoomControl: false,
    tapTolerance: 20,
  });

  L.control.zoom({ position: "bottomright" }).addTo(map);

  L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Base/MapServer/tile/{z}/{y}/{x}",
    {
      attribution: "Tiles &copy; Esri, HERE, Garmin, OpenStreetMap contributors",
      maxZoom: 16,
    }
  ).addTo(map);

  L.tileLayer(
    "https://server.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Dark_Gray_Reference/MapServer/tile/{z}/{y}/{x}",
    {
      maxZoom: 16,
      zIndex: 2,
    }
  ).addTo(map);

  const canvasRenderer = L.canvas({
    padding: 0.5,
    tolerance: isTouchDevice ? 14 : 4,
  });
  const markerLayer = L.layerGroup().addTo(map);
  const selectionLayer = L.layerGroup().addTo(map);

  const dom = {
    section: document.getElementById("map"),
    summary: document.getElementById("map-summary"),
    search: document.getElementById("map-search"),
    stateSelect: document.getElementById("map-state"),
    deathsOnly: document.getElementById("map-deaths-only"),
    severeOnly: document.getElementById("map-severe-only"),
    resetBtn: document.getElementById("map-reset"),
    fitUsBtn: document.getElementById("map-fit-us"),
    filtersToggle: document.getElementById("map-filters-toggle"),
    filtersBadge: document.getElementById("map-filters-badge"),
    filterDrawer: document.getElementById("map-filter-drawer"),
    expandBtn: document.getElementById("map-expand"),
    expandLabel: document.getElementById("map-expand-label"),
    gestureHint: document.getElementById("map-gesture-hint"),
    sheet: document.getElementById("map-sheet"),
    sheetBody: document.getElementById("map-sheet-body"),
    errorBanner: document.getElementById("map-error"),
    countOpen: document.getElementById("count-open"),
    countClosed: document.getElementById("count-closed"),
    countOther: document.getElementById("count-other"),
    countDeaths: document.getElementById("count-deaths"),
    countSevere: document.getElementById("count-severe"),
    statusCheckboxes: Array.from(document.querySelectorAll(".map-status-input")),
  };

  let allFacilities = [];
  let enrichmentSummary = {};
  const dossierCache = new Map();
  const dossierInFlight = new Map();
  let visibleCircleMarkers = [];
  let visibleSkullMarkers = [];
  let isExpanded = false;
  let activeFacility = null;
  let activeRenderToken = 0;
  let gestureHintTimer = null;

  function fitUsView(animate = false) {
    if (isMobileLayout()) {
      map.fitBounds(US_BOUNDS, { padding: [10, 10], animate });
    } else {
      map.setView(US_CENTER, US_ZOOM, { animate });
    }
  }

  fitUsView(false);

  // Protect vertical page scrolling on touch devices while embedded
  function syncTouchDragging() {
    if (!isTouchDevice) return;
    if (isExpanded) {
      mapEl.classList.remove("map-scroll-safe");
      map.dragging.enable();
    } else {
      mapEl.classList.add("map-scroll-safe");
      map.dragging.disable();
    }
  }

  syncTouchDragging();

  if (isTouchDevice) {
    let singleTouchStart = null;

    mapEl.addEventListener(
      "touchstart",
      (e) => {
        if (isExpanded) return;
        if (e.touches.length >= 2) {
          singleTouchStart = null;
          map.dragging.enable();
        } else if (e.touches.length === 1) {
          map.dragging.disable();
          singleTouchStart = {
            x: e.touches[0].clientX,
            y: e.touches[0].clientY,
          };
        }
      },
      { passive: true }
    );

    mapEl.addEventListener(
      "touchmove",
      (e) => {
        if (isExpanded || !singleTouchStart || e.touches.length !== 1) return;
        const dx = Math.abs(e.touches[0].clientX - singleTouchStart.x);
        const dy = Math.abs(e.touches[0].clientY - singleTouchStart.y);
        if (dx > 20 && dx > dy * 1.15) {
          showGestureHint();
          singleTouchStart = null;
        }
      },
      { passive: true }
    );

    const endTouch = (e) => {
      if (isExpanded) return;
      if (e.touches.length < 2) {
        map.dragging.disable();
      }
      if (e.touches.length === 0) {
        singleTouchStart = null;
      }
    };

    mapEl.addEventListener("touchend", endTouch, { passive: true });
    mapEl.addEventListener("touchcancel", endTouch, { passive: true });
  }

  function showGestureHint() {
    if (!dom.gestureHint) return;
    dom.gestureHint.hidden = false;
    clearTimeout(gestureHintTimer);
    gestureHintTimer = setTimeout(() => {
      dom.gestureHint.hidden = true;
    }, 2200);
  }

  function statusBucket(status) {
    if (status === "Open") return "Open";
    if (status === "Closed") return "Closed";
    return "Other";
  }

  function markerRadiusForZoom(zoom) {
    if (zoom <= 3.25) return 2.8;
    if (zoom <= 4.25) return 3.4;
    if (zoom <= 6) return 4.5;
    if (zoom <= 8) return 5.5;
    if (zoom <= 11) return 6.5;
    return 7.6;
  }

  function skullSizeForZoom(zoom) {
    if (zoom <= 3.25) return 15;
    if (zoom <= 4.25) return 17;
    if (zoom <= 6) return 20;
    if (zoom <= 8) return 23;
    return 26;
  }

  function createSkullIcon(bucket, size) {
    const cls =
      bucket === "Open"
        ? "skull-open"
        : bucket === "Closed"
          ? "skull-closed"
          : "skull-other";
    return L.divIcon({
      className: "skull-marker-wrap",
      html: `<div class="skull-badge ${cls}">${SKULL_SVG}</div>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
      popupAnchor: [0, -size / 2],
    });
  }

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function safeUrl(url) {
    if (!url || typeof url !== "string") return "";
    const trimmed = url.trim();
    if (/^https?:\/\//i.test(trimmed)) return trimmed;
    return "";
  }

  function formatUsd(amount) {
    if (typeof amount !== "number" || !Number.isFinite(amount)) return "";
    return "$" + Math.round(amount).toLocaleString();
  }

  function formatUsdCompact(amount) {
    if (typeof amount !== "number" || !Number.isFinite(amount)) return "";
    const abs = Math.abs(amount);
    const sign = amount < 0 ? "-" : "";
    if (abs >= 1e9) return `${sign}$${(abs / 1e9).toFixed(1)}B`;
    if (abs >= 1e6) return `${sign}$${(abs / 1e6).toFixed(1)}M`;
    if (abs >= 1e3) return `${sign}$${Math.round(abs / 1e3)}K`;
    return `${sign}$${Math.round(abs)}`;
  }

  function formatHarmLabel(flag) {
    return HARM_FLAG_LABELS[flag] || flag.replace(/_/g, " ");
  }

  function formatYears(f) {
    if (f.y1 && f.y2) return `${f.y1} to ${f.y2}`;
    if (f.y1) return f.s === "Open" ? `${f.y1} to present` : `Opened ${f.y1}`;
    if (f.y2) return `Closed ${f.y2}`;
    return "";
  }

  function buildSummaryStripHtml(enr) {
    if (!enr) return "";
    const chips = [];
    if (enr.severe > 0) {
      chips.push(
        `<span class="dossier-chip dossier-chip-severe">${enr.severe.toLocaleString()} severe / ${enr.citations.toLocaleString()} citations</span>`
      );
    } else if (enr.citations > 0) {
      chips.push(
        `<span class="dossier-chip">${enr.citations.toLocaleString()} citations</span>`
      );
    }
    if (enr.criminal_cases > 0) {
      chips.push(
        `<span class="dossier-chip dossier-chip-criminal">${enr.criminal_cases.toLocaleString()} criminal ${enr.criminal_cases === 1 ? "case" : "cases"}</span>`
      );
    }
    const civilCount = Math.max(0, (enr.court_cases || 0) - (enr.criminal_cases || 0));
    if (civilCount > 0) {
      chips.push(
        `<span class="dossier-chip">${civilCount.toLocaleString()} civil ${civilCount === 1 ? "case" : "cases"}</span>`
      );
    }
    if (enr.oig_exclusions > 0) {
      chips.push(
        `<span class="dossier-chip dossier-chip-severe">${enr.oig_exclusions.toLocaleString()} OIG ${enr.oig_exclusions === 1 ? "exclusion" : "exclusions"}</span>`
      );
    }
    if (enr.npi_count > 0) {
      chips.push(
        `<span class="dossier-chip dossier-chip-cyan">${enr.npi_count.toLocaleString()} ${enr.npi_count === 1 ? "NPI" : "NPIs"}</span>`
      );
    }
    if (typeof enr.revenue === "number" && enr.revenue > 0) {
      const yr = enr.revenue_year ? ` (${enr.revenue_year})` : "";
      chips.push(
        `<span class="dossier-chip dossier-chip-cyan">990 ${escapeHtml(formatUsdCompact(enr.revenue))}${escapeHtml(yr)}</span>`
      );
    }
    if (!chips.length) return "";
    return `<div class="dossier-summary-strip">${chips.join("")}</div>`;
  }

  function buildFacilityBodyHtml(f) {
    const rows = [];
    if (f.t) rows.push(["Type", f.t]);
    if (f.a) rows.push(["Location", f.a]);
    else if (f.st) rows.push(["State", STATE_LABELS[f.st] || f.st]);

    const years = formatYears(f);
    if (years) rows.push(["Years", years]);
    if (f.op && f.op.length) rows.push(["Operator", f.op.join(", ")]);
    if (f.fn && f.fn.length) rows.push(["Funding", f.fn.join(", ")]);

    const akaHtml =
      f.aka && f.aka.length
        ? `<p class="popup-aka">Also known as ${escapeHtml(f.aka.join(", "))}</p>`
        : "";

    const rowsHtml = rows
      .map(([k, v]) => `<dt>${escapeHtml(k)}</dt><dd>${escapeHtml(v)}</dd>`)
      .join("");

    const precNote = PRECISION_NOTES[f.p]
      ? `<p class="popup-precision">${escapeHtml(PRECISION_NOTES[f.p])}</p>`
      : "";

    let deathsHtml = "";
    if (f.d) {
      const heading =
        f.d > 1
          ? `${f.d} documented student deaths`
          : "Documented student death";
      const srcLine =
        f.ds && f.ds.length
          ? `<p class="popup-deaths-sources">Sources ${escapeHtml(f.ds.join(", "))}</p>`
          : "";
      const notesList =
        f.dn && f.dn.length
          ? `<ul class="popup-deaths-list">${f.dn
              .map((note) => `<li>${escapeHtml(note)}</li>`)
              .join("")}</ul>`
          : "";
      deathsHtml = `
        <div class="popup-deaths">
          <p class="popup-deaths-head">
            <span class="skull-swatch" aria-hidden="true">${SKULL_SVG}</span>
            <span>${escapeHtml(heading)}</span>
          </p>
          ${srcLine}
          ${notesList}
        </div>
      `;
    }

    const links = [];
    links.push(
      `<a class="popup-link" href="/?facility=${encodeURIComponent(f.id)}#map" data-copy-facility="${escapeHtml(f.id)}">Copy map link</a>`
    );
    if (safeUrl(f.u)) {
      links.push(
        `<a class="popup-link" href="${escapeHtml(safeUrl(f.u))}" target="_blank" rel="noopener">Kids Over Profits record</a>`
      );
    }
    if (f.ds && f.ds.includes("Unsilenced")) {
      links.push(
        `<a class="popup-link" href="https://www.unsilenced.org/facility-deaths/" target="_blank" rel="noopener">Unsilenced memorial</a>`
      );
    }
    const linksHtml = links.length ? `<div class="popup-links">${links.join("")}</div>` : "";

    const summaryStrip = buildSummaryStripHtml(f._enr);
    const initialDossierHtml = f._enr
      ? '<p class="dossier-status">Loading public records dossier...</p>'
      : '<p class="dossier-status">No linked state inspection, federal filing, or court records matched for this facility yet.</p>';

    return `${akaHtml}<dl class="popup-meta">${rowsHtml}</dl>${summaryStrip}${deathsHtml}${precNote}${linksHtml}<div class="dossier-mount">${initialDossierHtml}</div>`;
  }

  function renderCitationCardsHtml(citations) {
    if (!citations.length) {
      return '<p class="dossier-status">No citations match the current filter.</p>';
    }
    return citations
      .map((c) => {
        const sevCls = c.is_severe ? " citation-card-severe" : "";
        const dateStr = c.date ? escapeHtml(c.date) : "Undated";
        const codeStr = c.code ? `<span class="citation-code">${escapeHtml(c.code)}</span>` : "";
        const sevText = c.severity || c.enforcement_action || (c.is_severe ? "Severe" : "");
        const sevBadge = sevText
          ? `<span class="citation-sev-badge${c.is_severe ? "" : " citation-sev-badge-other"}">${escapeHtml(sevText)}</span>`
          : "";
        const agencyParts = [];
        if (c.agency) agencyParts.push(c.agency);
        if (c.license_number) agencyParts.push(`License ${c.license_number}`);
        const agencyHtml = agencyParts.length
          ? `<p class="citation-agency">${escapeHtml(agencyParts.join(" | "))}</p>`
          : "";
        const titleHtml = c.title
          ? `<p class="citation-title">${escapeHtml(c.title)}</p>`
          : "";
        const flagsHtml =
          c.flags && c.flags.length
            ? `<div class="citation-flags">${c.flags
                .map((fl) => `<span class="citation-flag">${escapeHtml(formatHarmLabel(fl))}</span>`)
                .join("")}</div>`
            : "";
        const textHtml = c.text
          ? `<p class="citation-text">${escapeHtml(c.text)}</p>`
          : "";
        const penaltyHtml =
          typeof c.penalty === "number" && c.penalty > 0
            ? `<span class="citation-penalty">Fine ${escapeHtml(formatUsd(c.penalty))}</span>`
            : "";
        const url = safeUrl(c.source_url);
        const linkHtml = url
          ? `<a class="dossier-sublink" href="${escapeHtml(url)}" target="_blank" rel="noopener">Official source record</a>`
          : "";
        const footHtml =
          penaltyHtml || linkHtml
            ? `<div class="citation-foot">${penaltyHtml}${linkHtml}</div>`
            : "";
        return `<article class="citation-card${sevCls}"><div class="citation-meta"><span class="citation-date">${dateStr}</span>${codeStr}${sevBadge}</div>${agencyHtml}${titleHtml}${flagsHtml}${textHtml}${footHtml}</article>`;
      })
      .join("");
  }

  function courtBadgeInfo(c) {
    const cls = String(c.classification || "").toLowerCase();
    if (c.is_criminal || cls.startsWith("criminal")) {
      if (cls.includes("federal")) return ["Criminal (Federal)", "court-badge-criminal", "court-card-criminal"];
      if (cls.includes("state")) return ["Criminal (State)", "court-badge-criminal", "court-card-criminal"];
      return ["Criminal", "court-badge-criminal", "court-card-criminal"];
    }
    if (cls.includes("fraud") || cls.includes("fca")) {
      return ["Civil (Fraud / FCA)", "court-badge-civil", "court-card-civil"];
    }
    if (cls.includes("abuse") || cls.includes("death")) {
      return ["Civil (Abuse / Death)", "court-badge-civil", "court-card-civil"];
    }
    return ["Civil", "court-badge-civil", "court-card-civil"];
  }

  function buildCourtSectionHtml(dossier) {
    const cases = dossier.court_cases || [];
    const excls = dossier.oig_exclusions || [];
    if (!cases.length && !excls.length) return "";

    const total = cases.length + excls.length;
    const cards = [];

    for (const c of cases) {
      const [badgeLabel, badgeCls, cardCls] = courtBadgeInfo(c);
      const metaParts = [];
      if (c.court) metaParts.push(c.court);
      if (c.docket_number) metaParts.push(`Docket ${c.docket_number}`);
      if (c.date_filed) metaParts.push(c.date_filed);
      if (c.status) metaParts.push(c.status);
      const url = safeUrl(c.source_url);
      cards.push(`
        <article class="court-card ${cardCls}">
          <div class="court-head">
            <span class="court-badge ${badgeCls}">${escapeHtml(badgeLabel)}</span>
          </div>
          ${c.case_name ? `<p class="court-title">${escapeHtml(c.case_name)}</p>` : ""}
          ${metaParts.length ? `<p class="court-meta">${escapeHtml(metaParts.join(" | "))}</p>` : ""}
          ${c.summary ? `<p class="court-summary">${escapeHtml(c.summary)}</p>` : ""}
          ${url ? `<a class="dossier-sublink" href="${escapeHtml(url)}" target="_blank" rel="noopener">Official court record</a>` : ""}
        </article>
      `);
    }

    for (const o of excls) {
      const isAbuse =
        String(o.classification || "").includes("abuse") ||
        String(o.excl_type || "").toLowerCase().replace(/[^a-z0-9]/g, "") === "1128a2";
      const badgeCls = isAbuse ? "court-badge-oig-abuse" : "court-badge-oig";
      const badgeLabel = isAbuse ? "OIG Exclusion (Patient abuse)" : "OIG Exclusion";
      const displayName = [o.entity_name, o.person_name].filter(Boolean).join(" / ");
      const metaParts = [];
      if (o.excl_type_label || o.excl_type) metaParts.push(o.excl_type_label || o.excl_type);
      if (o.excl_date) metaParts.push(`Excluded ${o.excl_date}`);
      if (o.state) metaParts.push(o.state);
      const url = safeUrl(o.source_url);
      cards.push(`
        <article class="court-card court-card-oig">
          <div class="court-head">
            <span class="court-badge ${badgeCls}">${escapeHtml(badgeLabel)}</span>
          </div>
          ${displayName ? `<p class="court-title">${escapeHtml(displayName)}</p>` : ""}
          ${metaParts.length ? `<p class="court-meta">${escapeHtml(metaParts.join(" | "))}</p>` : ""}
          ${o.summary ? `<p class="court-summary">${escapeHtml(o.summary)}</p>` : ""}
          ${url ? `<a class="dossier-sublink" href="${escapeHtml(url)}" target="_blank" rel="noopener">HHS OIG LEIE record</a>` : ""}
        </article>
      `);
    }

    return `
      <section class="dossier-section">
        <div class="dossier-section-head">
          <h4 class="dossier-section-title">Court cases and OIG exclusions</h4>
          <span class="dossier-section-count">${total.toLocaleString()} ${total === 1 ? "record" : "records"}</span>
        </div>
        <div class="court-list">${cards.join("")}</div>
      </section>
    `;
  }

  function buildOwnershipSectionHtml(dossier) {
    const npis = dossier.nppes || [];
    const orgs = dossier.irs990 || [];
    if (!npis.length && !orgs.length) return "";

    const blocks = [];

    if (npis.length) {
      const npiCards = npis
        .map((n) => {
          const officialBits = [];
          if (n.official_name) officialBits.push(`<strong>${escapeHtml(n.official_name)}</strong>`);
          if (n.official_credential) officialBits.push(escapeHtml(n.official_credential));
          if (n.official_title) officialBits.push(escapeHtml(n.official_title));
          const officialHtml = officialBits.length
            ? `<p class="ownership-official">Authorized Official ${officialBits.join(", ")}</p>`
            : "";
          const metaParts = [`NPI ${n.npi}`];
          if (n.parent_org) metaParts.push(`Parent ${n.parent_org}`);
          if (n.taxonomy) metaParts.push(n.taxonomy);
          const url = safeUrl(n.source_url);
          return `
            <article class="ownership-card">
              <p class="ownership-name">${escapeHtml(n.legal_name || `NPI ${n.npi}`)}</p>
              <p class="ownership-meta">${escapeHtml(metaParts.join(" | "))}</p>
              ${officialHtml}
              ${url ? `<a class="dossier-sublink" href="${escapeHtml(url)}" target="_blank" rel="noopener">CMS NPI Registry</a>` : ""}
            </article>
          `;
        })
        .join("");
      blocks.push(
        `<p class="ownership-subhead">CMS NPPES provider registrations (${npis.length})</p><div class="ownership-list">${npiCards}</div>`
      );
    }

    if (orgs.length) {
      const orgCards = orgs
        .map((o) => {
          const metaParts = [`EIN ${o.ein}`];
          if (o.tax_year) metaParts.push(`Tax year ${o.tax_year}`);
          if (typeof o.revenue === "number") metaParts.push(`Revenue ${formatUsd(o.revenue)}`);
          if (typeof o.expenses === "number") metaParts.push(`Expenses ${formatUsd(o.expenses)}`);
          if (typeof o.assets === "number") metaParts.push(`Assets ${formatUsd(o.assets)}`);
          const officersHtml =
            o.officers && o.officers.length
              ? `<ul class="ownership-officers">${o.officers
                  .map((p) => {
                    const bits = [p.name];
                    if (p.title) bits.push(p.title);
                    if (typeof p.comp === "number" && p.comp > 0) bits.push(formatUsd(p.comp));
                    return `<li>${escapeHtml(bits.join(" | "))}</li>`;
                  })
                  .join("")}</ul>`
              : "";
          const url = safeUrl(o.propublica_url);
          return `
            <article class="ownership-card">
              <p class="ownership-name">${escapeHtml(o.org_name || `EIN ${o.ein}`)}</p>
              <p class="ownership-meta">${escapeHtml(metaParts.join(" | "))}</p>
              ${officersHtml}
              ${url ? `<a class="dossier-sublink" href="${escapeHtml(url)}" target="_blank" rel="noopener">ProPublica IRS Form 990</a>` : ""}
            </article>
          `;
        })
        .join("");
      blocks.push(
        `<p class="ownership-subhead">IRS Form 990 nonprofit filings (${orgs.length})</p><div class="ownership-list">${orgCards}</div>`
      );
    }

    return `
      <section class="dossier-section">
        <div class="dossier-section-head">
          <h4 class="dossier-section-title">Ownership and federal filings</h4>
          <span class="dossier-section-count">${npis.length} NPI / ${orgs.length} 990</span>
        </div>
        ${blocks.join("")}
      </section>
    `;
  }

  function buildCitationsSectionHtml(dossier) {
    const cits = dossier.citations || [];
    const lics = dossier.licenses || [];
    if (!cits.length && !lics.length) return "";

    if (!cits.length) {
      const licCards = lics
        .map((l) => {
          const metaParts = [];
          if (l.agency) metaParts.push(l.agency);
          if (l.license_number) metaParts.push(`License ${l.license_number}`);
          if (l.license_status) metaParts.push(l.license_status);
          if (l.capacity) metaParts.push(`Capacity ${l.capacity}`);
          const url = safeUrl(l.source_url);
          return `
            <article class="ownership-card">
              <p class="ownership-name">${escapeHtml(l.facility_name || l.license_number || "State license")}</p>
              ${metaParts.length ? `<p class="ownership-meta">${escapeHtml(metaParts.join(" | "))}</p>` : ""}
              ${l.administrator ? `<p class="ownership-official">Administrator <strong>${escapeHtml(l.administrator)}</strong></p>` : ""}
              ${l.adverse_action ? `<p class="citation-text">${escapeHtml(l.adverse_action)}</p>` : ""}
              ${url ? `<a class="dossier-sublink" href="${escapeHtml(url)}" target="_blank" rel="noopener">State licensing portal</a>` : ""}
            </article>
          `;
        })
        .join("");
      return `
        <section class="dossier-section">
          <div class="dossier-section-head">
            <h4 class="dossier-section-title">State licensing records</h4>
            <span class="dossier-section-count">${lics.length} matched (0 citations)</span>
          </div>
          <div class="ownership-list">${licCards}</div>
        </section>
      `;
    }

    const severeCount = dossier.summary ? dossier.summary.severe : cits.filter((c) => c.is_severe).length;
    const defaultMode = severeCount > 0 ? "severe" : "all";
    const flagsObj = (dossier.summary && dossier.summary.flags) || {};
    const flagEntries = Object.entries(flagsObj).sort((a, b) => b[1] - a[1]);

    const harmPillsHtml = flagEntries.length
      ? `<div class="harm-pills" role="group" aria-label="Filter citations by harm category">${flagEntries
          .map(
            ([flag, cnt]) =>
              `<button type="button" class="harm-pill" data-harm-flag="${escapeHtml(flag)}"><span>${escapeHtml(formatHarmLabel(flag))}</span><span class="harm-pill-count">${cnt.toLocaleString()}</span></button>`
          )
          .join("")}</div>`
      : "";

    const initialList = defaultMode === "severe" ? cits.filter((c) => c.is_severe) : cits;

    return `
      <section class="dossier-section" data-citations-section>
        <div class="dossier-section-head">
          <h4 class="dossier-section-title">State abuse and inspection citations</h4>
          <span class="dossier-section-count">${severeCount.toLocaleString()} severe / ${cits.length.toLocaleString()} total</span>
        </div>
        ${harmPillsHtml}
        <div class="citation-controls">
          <div class="citation-toggle" role="group" aria-label="Citation filter">
            <button type="button" class="citation-toggle-btn${defaultMode === "severe" ? " is-active" : ""}" data-cit-mode="severe">Severe / abuse (${severeCount.toLocaleString()})</button>
            <button type="button" class="citation-toggle-btn${defaultMode === "all" ? " is-active" : ""}" data-cit-mode="all">All citations (${cits.length.toLocaleString()})</button>
          </div>
          <button type="button" class="citation-clear-btn" data-cit-clear hidden>Clear tag</button>
        </div>
        <div class="citation-list" data-cit-list>${renderCitationCardsHtml(initialList)}</div>
      </section>
    `;
  }

  function wireDossierInteractions(mountEl, dossier) {
    const section = mountEl.querySelector("[data-citations-section]");
    if (!section) return;

    const allCitations = dossier.citations || [];
    const severeCount = dossier.summary ? dossier.summary.severe : allCitations.filter((c) => c.is_severe).length;
    let mode = severeCount > 0 ? "severe" : "all";
    let activeFlag = null;

    const listEl = section.querySelector("[data-cit-list]");
    const clearBtn = section.querySelector("[data-cit-clear]");
    const modeBtns = Array.from(section.querySelectorAll("[data-cit-mode]"));
    const flagBtns = Array.from(section.querySelectorAll("[data-harm-flag]"));

    function refreshList() {
      let filtered = allCitations;
      if (mode === "severe") {
        filtered = filtered.filter((c) => c.is_severe);
      }
      if (activeFlag) {
        filtered = filtered.filter((c) => c.flags && c.flags.includes(activeFlag));
      }
      if (listEl) {
        listEl.innerHTML = renderCitationCardsHtml(filtered);
        listEl.scrollTop = 0;
      }
      for (const btn of modeBtns) {
        btn.classList.toggle("is-active", btn.getAttribute("data-cit-mode") === mode);
      }
      for (const btn of flagBtns) {
        btn.classList.toggle("is-active", btn.getAttribute("data-harm-flag") === activeFlag);
      }
      if (clearBtn) {
        clearBtn.hidden = !activeFlag;
      }
    }

    for (const btn of modeBtns) {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        mode = btn.getAttribute("data-cit-mode") || "all";
        refreshList();
      });
    }

    for (const btn of flagBtns) {
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        const nextFlag = btn.getAttribute("data-harm-flag");
        activeFlag = activeFlag === nextFlag ? null : nextFlag;
        if (activeFlag) {
          mode = "all";
        }
        refreshList();
      });
    }

    if (clearBtn) {
      clearBtn.addEventListener("click", (e) => {
        e.stopPropagation();
        activeFlag = null;
        refreshList();
      });
    }
  }

  async function fetchFacilityDossier(facilityId) {
    const shardKey = String(facilityId % 100).padStart(2, "0");
    if (dossierCache.has(shardKey)) {
      return dossierCache.get(shardKey)[String(facilityId)] || null;
    }
    if (!dossierInFlight.has(shardKey)) {
      const promise = fetch(`${DOSSIER_SHARD_BASE}${shardKey}.json`)
        .then((resp) => {
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          return resp.json();
        })
        .then((shardData) => {
          dossierCache.set(shardKey, shardData);
          dossierInFlight.delete(shardKey);
          return shardData;
        })
        .catch((err) => {
          dossierInFlight.delete(shardKey);
          throw err;
        });
      dossierInFlight.set(shardKey, promise);
    }
    const shardData = await dossierInFlight.get(shardKey);
    return shardData[String(facilityId)] || null;
  }

  async function hydrateDossier(item, rootEl, token, popupRef) {
    if (!item._enr || !rootEl) return;
    const mountEl = rootEl.querySelector(".dossier-mount");
    if (!mountEl) return;

    try {
      const dossier = await fetchFacilityDossier(item.id);
      if (token !== activeRenderToken || !mountEl.isConnected) return;

      if (!dossier) {
        mountEl.innerHTML =
          '<p class="dossier-status">No linked state inspection, federal filing, or court records matched for this facility yet.</p>';
        return;
      }

      const sectionsHtml = [
        buildCitationsSectionHtml(dossier),
        buildCourtSectionHtml(dossier),
        buildOwnershipSectionHtml(dossier),
      ]
        .filter(Boolean)
        .join("");

      mountEl.innerHTML =
        sectionsHtml ||
        '<p class="dossier-status">No linked public records found in this dossier shard.</p>';

      wireDossierInteractions(mountEl, dossier);

      if (popupRef) {
        popupRef.update();
      }
    } catch (err) {
      if (token !== activeRenderToken || !mountEl.isConnected) return;
      mountEl.innerHTML = `<p class="dossier-status">Could not load public records dossier (${escapeHtml(err.message)}).</p>`;
    }
  }

  function badgeClassFor(status) {
    const bucket = statusBucket(status);
    if (bucket === "Open") return "popup-badge-open";
    if (bucket === "Closed") return "popup-badge-closed";
    return "popup-badge-other";
  }

  function buildPopupHtml(f) {
    return `
      <div class="popup-head">
        <h3 class="popup-title">${escapeHtml(f.n)}</h3>
        <span class="popup-badge ${badgeClassFor(f.s)}">${escapeHtml(f.s)}</span>
      </div>
      ${buildFacilityBodyHtml(f)}
    `;
  }

  function buildSheetHtml(f) {
    return `
      <div class="sheet-head">
        <div class="sheet-head-main">
          <h3 id="map-sheet-title" class="popup-title">${escapeHtml(f.n)}</h3>
        </div>
        <div class="sheet-head-actions">
          <span class="popup-badge ${badgeClassFor(f.s)}">${escapeHtml(f.s)}</span>
          <button type="button" class="sheet-close" aria-label="Close facility details">&times;</button>
        </div>
      </div>
      ${buildFacilityBodyHtml(f)}
    `;
  }

  function closeSheet() {
    if (!dom.sheet || dom.sheet.hidden) return;
    dom.sheet.hidden = true;
    dom.sheetBody.innerHTML = "";
    selectionLayer.clearLayers();
    activeFacility = null;
  }

  function openSheet(item, token) {
    if (!dom.sheet || !dom.sheetBody) return;
    activeFacility = item;
    dom.sheetBody.innerHTML = buildSheetHtml(item);
    dom.sheet.hidden = false;
    dom.sheetBody.scrollTop = 0;

    selectionLayer.clearLayers();
    L.circleMarker([item.lat, item.lng], {
      radius: item.d ? 14 : 10,
      color: "#7EE8FA",
      weight: 2.5,
      fillColor: "#38BDF8",
      fillOpacity: 0.18,
      interactive: false,
    }).addTo(selectionLayer);

    // Keep the selected marker visible above the bottom sheet on mobile
    window.requestAnimationFrame(() => {
      const sheetRect = dom.sheet.getBoundingClientRect();
      const mapRect = mapEl.getBoundingClientRect();
      const overlap = Math.max(0, mapRect.bottom - sheetRect.top);
      if (overlap > 0) {
        const visibleBottomY = mapRect.height - overlap - 28;
        const pt = map.latLngToContainerPoint([item.lat, item.lng]);
        if (pt.y > visibleBottomY) {
          map.panBy([0, pt.y - Math.max(48, visibleBottomY * 0.65)], { animate: true });
        }
      }
    });

    const closeBtn = dom.sheetBody.querySelector(".sheet-close");
    if (closeBtn) {
      closeBtn.addEventListener("click", closeSheet);
      closeBtn.focus({ preventScroll: true });
    }

    wireCopyLink(dom.sheetBody, item);
    hydrateDossier(item, dom.sheetBody, token, null);
  }

  function wireCopyLink(rootEl, item) {
    const link = rootEl.querySelector("[data-copy-facility]");
    if (!link) return;
    link.addEventListener("click", (e) => {
      e.preventDefault();
      e.stopPropagation();
      const shareUrl = `${window.location.origin}/?facility=${encodeURIComponent(item.id)}#map`;
      if (window.history && window.history.replaceState) {
        window.history.replaceState(null, "", `/?facility=${encodeURIComponent(item.id)}#map`);
      }
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(shareUrl).then(() => {
          link.textContent = "Link copied";
          setTimeout(() => {
            link.textContent = "Copy map link";
          }, 1800);
        }).catch(() => {
          link.textContent = "URL updated";
        });
      } else {
        link.textContent = "URL updated";
      }
    });
  }

  function getDeepLinkFacilityId() {
    const params = new URLSearchParams(window.location.search);
    const fromQuery = params.get("facility");
    if (fromQuery && /^\d+$/.test(fromQuery.trim())) {
      return Number(fromQuery.trim());
    }
    const hash = window.location.hash || "";
    const match = hash.match(/facility=(\d+)/i);
    if (match) {
      return Number(match[1]);
    }
    return null;
  }

  function focusDeepLinkedFacility() {
    const targetId = getDeepLinkFacilityId();
    if (!targetId) return;
    const item = allFacilities.find((f) => Number(f.id) === targetId);
    if (!item) return;

    // Reset filters if the requested facility would otherwise be hidden
    let needsRerender = false;
    if (dom.search.value) {
      dom.search.value = "";
      needsRerender = true;
    }
    if (dom.stateSelect.value && dom.stateSelect.value !== item.st) {
      dom.stateSelect.value = "";
      needsRerender = true;
    }
    if (dom.deathsOnly.checked && !item.d) {
      dom.deathsOnly.checked = false;
      needsRerender = true;
    }
    if (dom.severeOnly && dom.severeOnly.checked && !hasSevereCitations(item)) {
      dom.severeOnly.checked = false;
      needsRerender = true;
    }
    const bucket = statusBucket(item.s);
    for (const cb of dom.statusCheckboxes) {
      if (cb.value === bucket && !cb.checked) {
        cb.checked = true;
        needsRerender = true;
      }
    }
    if (needsRerender) {
      render(false);
    }

    if (dom.section && typeof dom.section.scrollIntoView === "function") {
      dom.section.scrollIntoView({ behavior: "auto", block: "start" });
    }
    map.setView([item.lat, item.lng], 12, { animate: false });
    window.requestAnimationFrame(() => {
      map.invalidateSize();
      openFacility(item);
    });
  }

  function openFacility(item) {
    activeRenderToken += 1;
    const token = activeRenderToken;

    if (isMobileLayout()) {
      map.closePopup();
      openSheet(item, token);
    } else {
      closeSheet();
      const popup = L.popup({ maxWidth: 425, autoPanPadding: [24, 24] })
        .setLatLng([item.lat, item.lng])
        .setContent(buildPopupHtml(item))
        .openOn(map);
      const popupEl = popup.getElement();
      if (popupEl) {
        L.DomEvent.disableScrollPropagation(popupEl);
        L.DomEvent.disableClickPropagation(popupEl);
        wireCopyLink(popupEl, item);
        hydrateDossier(item, popupEl, token, popup);
      }
    }
  }

  map.on("click", () => {
    closeSheet();
  });

  function setExpanded(nextExpanded) {
    if (!dom.section || !dom.expandBtn) return;
    isExpanded = nextExpanded;
    dom.section.classList.toggle("map-expanded", isExpanded);
    document.body.classList.toggle("map-is-expanded", isExpanded);
    dom.expandBtn.setAttribute("aria-expanded", String(isExpanded));
    dom.expandBtn.setAttribute(
      "aria-label",
      isExpanded ? "Exit full-screen map" : "Expand map to full screen"
    );
    if (dom.expandLabel) {
      dom.expandLabel.textContent = isExpanded ? "Close" : "Expand";
    }
    if (dom.gestureHint) dom.gestureHint.hidden = true;
    syncTouchDragging();
    window.requestAnimationFrame(() => {
      map.invalidateSize();
    });
  }

  if (dom.expandBtn) {
    dom.expandBtn.addEventListener("click", () => {
      setExpanded(!isExpanded);
    });
  }

  if (dom.filtersToggle && dom.filterDrawer) {
    dom.filtersToggle.addEventListener("click", () => {
      const nextOpen = !dom.filterDrawer.classList.contains("is-open");
      dom.filterDrawer.classList.toggle("is-open", nextOpen);
      dom.filtersToggle.setAttribute("aria-expanded", String(nextOpen));
    });
  }

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    if (dom.sheet && !dom.sheet.hidden) {
      closeSheet();
    } else if (isExpanded) {
      setExpanded(false);
    }
  });

  function populateStates(facilities) {
    const counts = new Map();
    for (const f of facilities) {
      if (f.st) counts.set(f.st, (counts.get(f.st) || 0) + 1);
    }
    const sorted = Array.from(counts.entries()).sort((a, b) =>
      (STATE_LABELS[a[0]] || a[0]).localeCompare(STATE_LABELS[b[0]] || b[0])
    );
    for (const [code, count] of sorted) {
      const opt = document.createElement("option");
      opt.value = code;
      opt.textContent = `${STATE_LABELS[code] || code} (${count.toLocaleString()})`;
      dom.stateSelect.appendChild(opt);
    }
  }

  function getFilters() {
    const statuses = new Set(
      dom.statusCheckboxes.filter((cb) => cb.checked).map((cb) => cb.value)
    );
    return {
      query: dom.search.value.trim().toLowerCase(),
      statuses,
      state: dom.stateSelect.value,
      deathsOnly: dom.deathsOnly.checked,
      severeOnly: Boolean(dom.severeOnly && dom.severeOnly.checked),
    };
  }

  function countActiveFilters(f) {
    let n = 0;
    if (f.query !== "") n += 1;
    if (f.state !== "") n += 1;
    if (f.statuses.size < 3) n += 1;
    if (f.deathsOnly) n += 1;
    if (f.severeOnly) n += 1;
    return n;
  }

  function hasSevereCitations(item) {
    return Boolean(item._enr && item._enr.severe > 0);
  }

  function render(fitToResults = false) {
    const filters = getFilters();
    markerLayer.clearLayers();
    selectionLayer.clearLayers();
    visibleCircleMarkers = [];
    visibleSkullMarkers = [];

    const bucketTotals = { Open: 0, Closed: 0, Other: 0 };
    let deathTotal = 0;
    let severeTotal = 0;
    const zoom = map.getZoom();
    const radius = markerRadiusForZoom(zoom);
    const skullSize = skullSizeForZoom(zoom);
    const bounds = [];

    const drawOrder = { Closed: 0, Other: 1, Open: 2 };
    const matched = [];

    for (const item of allFacilities) {
      if (filters.state && item.st !== filters.state) continue;
      if (filters.query && !item._search.includes(filters.query)) continue;
      if (filters.deathsOnly && !item.d) continue;
      if (filters.severeOnly && !hasSevereCitations(item)) continue;

      const bucket = statusBucket(item.s);
      bucketTotals[bucket] += 1;
      if (filters.statuses.has(bucket)) {
        if (item.d) deathTotal += 1;
        if (hasSevereCitations(item)) severeTotal += 1;
        matched.push(item);
      }
    }

    matched.sort((a, b) => drawOrder[statusBucket(a.s)] - drawOrder[statusBucket(b.s)]);

    for (const item of matched) {
      const bucket = statusBucket(item.s);
      if (item.d) {
        const marker = L.marker([item.lat, item.lng], {
          icon: createSkullIcon(bucket, skullSize),
          zIndexOffset: 500 + (item.d > 1 ? 50 : 0),
          title: `${item.n} (documented student death)`,
        });
        marker.on("click", (e) => {
          L.DomEvent.stopPropagation(e);
          openFacility(item);
        });
        marker.addTo(markerLayer);
        visibleSkullMarkers.push({ marker, bucket });
      } else {
        const color = STATUS_COLORS[bucket];
        const marker = L.circleMarker([item.lat, item.lng], {
          renderer: canvasRenderer,
          radius,
          fillColor: color,
          color: "#000000",
          weight: radius >= 5 ? 0.9 : 0.6,
          opacity: 0.75,
          fillOpacity: item.p === "state" ? 0.45 : 0.85,
        });
        marker.on("click", (e) => {
          L.DomEvent.stopPropagation(e);
          openFacility(item);
        });
        marker.addTo(markerLayer);
        visibleCircleMarkers.push(marker);
      }
      bounds.push([item.lat, item.lng]);
    }

    dom.countOpen.textContent = bucketTotals.Open.toLocaleString();
    dom.countClosed.textContent = bucketTotals.Closed.toLocaleString();
    dom.countOther.textContent = bucketTotals.Other.toLocaleString();
    dom.countDeaths.textContent = deathTotal.toLocaleString();
    if (dom.countSevere) {
      dom.countSevere.textContent = severeTotal.toLocaleString();
    }

    const totalMapped = allFacilities.length;
    dom.summary.textContent =
      matched.length === totalMapped
        ? `Showing all ${totalMapped.toLocaleString()} mapped US facilities (${deathTotal.toLocaleString()} with student deaths, ${severeTotal.toLocaleString()} with severe citations)`
        : `Showing ${matched.length.toLocaleString()} of ${totalMapped.toLocaleString()} mapped US facilities`;

    const activeCount = countActiveFilters(filters);
    dom.resetBtn.hidden = activeCount === 0;
    if (dom.filtersBadge) {
      dom.filtersBadge.hidden = activeCount === 0;
      dom.filtersBadge.textContent = String(activeCount);
    }

    if (activeFacility && !matched.includes(activeFacility)) {
      closeSheet();
    }

    if (fitToResults && bounds.length > 0) {
      if (bounds.length === 1) {
        map.setView(bounds[0], 11);
      } else {
        map.fitBounds(bounds, { padding: [36, 36], maxZoom: 10 });
      }
    }
  }

  let searchTimer = null;
  dom.search.addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => render(false), 160);
  });

  for (const cb of dom.statusCheckboxes) {
    cb.addEventListener("change", () => render(false));
  }

  dom.stateSelect.addEventListener("change", () => {
    render(dom.stateSelect.value !== "");
  });

  dom.deathsOnly.addEventListener("change", () => render(false));

  if (dom.severeOnly) {
    dom.severeOnly.addEventListener("change", () => render(false));
  }

  dom.resetBtn.addEventListener("click", () => {
    dom.search.value = "";
    dom.stateSelect.value = "";
    dom.deathsOnly.checked = false;
    if (dom.severeOnly) dom.severeOnly.checked = false;
    for (const cb of dom.statusCheckboxes) cb.checked = true;
    closeSheet();
    render(false);
    fitUsView(false);
  });

  dom.fitUsBtn.addEventListener("click", () => {
    fitUsView(true);
  });

  map.on("zoomend", () => {
    const zoom = map.getZoom();
    const r = markerRadiusForZoom(zoom);
    const w = r >= 5 ? 0.9 : 0.6;
    for (const marker of visibleCircleMarkers) {
      marker.setStyle({ radius: r, weight: w });
    }
    const sz = skullSizeForZoom(zoom);
    for (const entry of visibleSkullMarkers) {
      entry.marker.setIcon(createSkullIcon(entry.bucket, sz));
    }
  });

  let lastMobileState = isMobileLayout();
  window.addEventListener("resize", () => {
    const nowMobile = isMobileLayout();
    if (nowMobile !== lastMobileState) {
      lastMobileState = nowMobile;
      closeSheet();
      map.closePopup();
      if (!countActiveFilters(getFilters())) {
        fitUsView(false);
      }
    }
    map.invalidateSize();
  });

  async function init() {
    try {
      const [facResult, enrResult] = await Promise.allSettled([
        fetch(DATA_URL).then((resp) => {
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          return resp.json();
        }),
        fetch(ENRICHMENT_SUMMARY_URL).then((resp) => {
          if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
          return resp.json();
        }),
      ]);

      if (facResult.status !== "fulfilled") {
        throw facResult.reason || new Error("Failed to load facilities");
      }

      const payload = facResult.value;
      enrichmentSummary = enrResult.status === "fulfilled" && enrResult.value ? enrResult.value : {};

      allFacilities = (payload.facilities || []).map((item) => ({
        ...item,
        _enr: enrichmentSummary[String(item.id)] || null,
        _search: [
          item.n,
          item.c || "",
          item.st || "",
          STATE_LABELS[item.st] || "",
          item.a || "",
          item.t || "",
          ...(item.op || []),
          ...(item.aka || []),
        ]
          .join(" ")
          .toLowerCase(),
      }));

      populateStates(allFacilities);
      render(false);
      focusDeepLinkedFacility();
      window.addEventListener("hashchange", focusDeepLinkedFacility);
    } catch (err) {
      dom.errorBanner.textContent =
        `Could not load live facility records (${err.message}). Open the standalone map at johnspace.xyz/troubled-teens-map/.`;
      dom.errorBanner.hidden = false;
      dom.summary.textContent = "Unable to load live facility data";
    }
  }

  init();
})();
