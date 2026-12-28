// SPDX-License-Identifier: LicenseRef-MITNC-1.0
// Copyright (c) 2026 Rainy City Labs (John M. Aiken)

(() => {
  "use strict";

  const DATA_URL = "https://johnspace.xyz/troubled-teens-map/data/facilities.json";
  const US_CENTER = [38.2, -97.5];
  const US_ZOOM = 4;

  const STATUS_COLORS = {
    Open: "#38BDF8",
    Closed: "#64748B",
    Other: "#EAB308",
  };

  const PRECISION_NOTES = {
    zip: "Mapped to ZIP code area",
    city: "Mapped to city center",
    county: "Mapped to county center",
    state: "Approximate state location only",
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

  const map = L.map(mapEl, {
    center: US_CENTER,
    zoom: US_ZOOM,
    minZoom: 3,
    maxZoom: 16,
    preferCanvas: true,
    scrollWheelZoom: false,
    zoomControl: false,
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

  const canvasRenderer = L.canvas({ padding: 0.5 });
  const markerLayer = L.layerGroup().addTo(map);

  const dom = {
    summary: document.getElementById("map-summary"),
    search: document.getElementById("map-search"),
    stateSelect: document.getElementById("map-state"),
    deathsOnly: document.getElementById("map-deaths-only"),
    resetBtn: document.getElementById("map-reset"),
    fitUsBtn: document.getElementById("map-fit-us"),
    errorBanner: document.getElementById("map-error"),
    countOpen: document.getElementById("count-open"),
    countClosed: document.getElementById("count-closed"),
    countOther: document.getElementById("count-other"),
    countDeaths: document.getElementById("count-deaths"),
    statusCheckboxes: Array.from(document.querySelectorAll(".map-status-input")),
    statMapped: document.getElementById("stat-mapped"),
    statOpen: document.getElementById("stat-open"),
    statDeaths: document.getElementById("stat-deaths"),
    statUpdated: document.getElementById("stat-updated"),
  };

  let allFacilities = [];
  let visibleCircleMarkers = [];
  let visibleSkullMarkers = [];

  function statusBucket(status) {
    if (status === "Open") return "Open";
    if (status === "Closed") return "Closed";
    return "Other";
  }

  function markerRadiusForZoom(zoom) {
    if (zoom <= 4) return 3.4;
    if (zoom <= 6) return 4.5;
    if (zoom <= 8) return 5.5;
    if (zoom <= 11) return 6.5;
    return 7.6;
  }

  function skullSizeForZoom(zoom) {
    if (zoom <= 4) return 17;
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

  function formatYears(f) {
    if (f.y1 && f.y2) return `${f.y1} to ${f.y2}`;
    if (f.y1) return f.s === "Open" ? `${f.y1} to present` : `Opened ${f.y1}`;
    if (f.y2) return `Closed ${f.y2}`;
    return "";
  }

  function buildPopupHtml(f) {
    const bucket = statusBucket(f.s);
    const badgeClass =
      bucket === "Open"
        ? "popup-badge-open"
        : bucket === "Closed"
          ? "popup-badge-closed"
          : "popup-badge-other";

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
          ? `<p class="popup-deaths-sources">Sources: ${escapeHtml(f.ds.join(", "))}</p>`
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
    if (f.u) {
      links.push(
        `<a class="popup-link" href="${escapeHtml(f.u)}" target="_blank" rel="noopener">Kids Over Profits record</a>`
      );
    }
    if (f.ds && f.ds.includes("Unsilenced")) {
      links.push(
        `<a class="popup-link" href="https://www.unsilenced.org/facility-deaths/" target="_blank" rel="noopener">Unsilenced memorial</a>`
      );
    }
    const linksHtml = links.length ? `<div class="popup-links">${links.join("")}</div>` : "";

    return `
      <div class="popup-head">
        <h3 class="popup-title">${escapeHtml(f.n)}</h3>
        <span class="popup-badge ${badgeClass}">${escapeHtml(f.s)}</span>
      </div>
      ${akaHtml}
      <dl class="popup-meta">${rowsHtml}</dl>
      ${deathsHtml}
      ${precNote}
      ${linksHtml}
    `;
  }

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
    };
  }

  function isFiltered(f) {
    return f.query !== "" || f.statuses.size < 3 || f.state !== "" || f.deathsOnly;
  }

  function render(fitToResults = false) {
    const filters = getFilters();
    markerLayer.clearLayers();
    visibleCircleMarkers = [];
    visibleSkullMarkers = [];

    const bucketTotals = { Open: 0, Closed: 0, Other: 0 };
    let deathTotal = 0;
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

      const bucket = statusBucket(item.s);
      bucketTotals[bucket] += 1;
      if (filters.statuses.has(bucket)) {
        if (item.d) deathTotal += 1;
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
        marker.bindPopup(() => buildPopupHtml(item), { maxWidth: 310 });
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
        marker.bindPopup(() => buildPopupHtml(item), { maxWidth: 310 });
        marker.addTo(markerLayer);
        visibleCircleMarkers.push(marker);
      }
      bounds.push([item.lat, item.lng]);
    }

    dom.countOpen.textContent = bucketTotals.Open.toLocaleString();
    dom.countClosed.textContent = bucketTotals.Closed.toLocaleString();
    dom.countOther.textContent = bucketTotals.Other.toLocaleString();
    dom.countDeaths.textContent = deathTotal.toLocaleString();

    const totalMapped = allFacilities.length;
    dom.summary.textContent =
      matched.length === totalMapped
        ? `Showing all ${totalMapped.toLocaleString()} mapped US facilities (${deathTotal.toLocaleString()} with documented student deaths)`
        : `Showing ${matched.length.toLocaleString()} of ${totalMapped.toLocaleString()} mapped US facilities`;

    dom.resetBtn.hidden = !isFiltered(filters);

    if (fitToResults && bounds.length > 0) {
      if (bounds.length === 1) {
        map.setView(bounds[0], 11);
      } else {
        map.fitBounds(bounds, { padding: [44, 44], maxZoom: 10 });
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

  dom.resetBtn.addEventListener("click", () => {
    dom.search.value = "";
    dom.stateSelect.value = "";
    dom.deathsOnly.checked = false;
    for (const cb of dom.statusCheckboxes) cb.checked = true;
    render(false);
    map.setView(US_CENTER, US_ZOOM);
  });

  dom.fitUsBtn.addEventListener("click", () => {
    map.setView(US_CENTER, US_ZOOM);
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

  async function init() {
    try {
      const resp = await fetch(DATA_URL);
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const payload = await resp.json();
      const meta = payload.meta || null;

      allFacilities = (payload.facilities || []).map((item) => ({
        ...item,
        _search: [
          item.n,
          item.c || "",
          item.st || "",
          item.a || "",
          item.t || "",
          ...(item.op || []),
          ...(item.aka || []),
        ]
          .join(" ")
          .toLowerCase(),
      }));

      if (meta) {
        if (dom.statMapped && meta.mapped) dom.statMapped.textContent = meta.mapped.toLocaleString();
        if (dom.statOpen && meta.status_counts && meta.status_counts.Open) {
          dom.statOpen.textContent = meta.status_counts.Open.toLocaleString();
        }
        if (dom.statDeaths && meta.mapped_with_deaths) {
          dom.statDeaths.textContent = meta.mapped_with_deaths.toLocaleString();
        }
        if (dom.statUpdated && meta.generated_at) {
          dom.statUpdated.textContent = meta.generated_at.slice(0, 10);
        }
      }

      populateStates(allFacilities);
      render(false);
    } catch (err) {
      dom.errorBanner.textContent =
        `Could not load live facility records (${err.message}). Open the standalone map at johnspace.xyz/troubled-teens-map/.`;
      dom.errorBanner.hidden = false;
      dom.summary.textContent = "Unable to load live facility data";
    }
  }

  init();
})();
