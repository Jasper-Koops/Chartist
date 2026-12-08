chartDefaults();
const PARTY_ID = JSON.parse(document.getElementById("party-id").textContent);

// Fewer shared motions than this in a month gives a noisy share; leave
// the month empty instead (e.g. recess months).
const MIN_SHARED_MOTIONS = 50;

// Categorical colors for highlighted parties (the --series-* tokens).
// With more than eight highlighted they repeat; the end labels still
// name every line.
const HIGHLIGHT_COLORS = Array.from({ length: 8 }, (_, i) => css(`--series-${i + 1}`));

// Highlighted party id -> color. A party keeps its color while it stays
// highlighted, so toggling another party never repaints it.
const highlights = new Map();
const names = new Map();
const logos = new Map();
let ranked = [];  // other party ids, closest first
let hovered = null;  // party under the mouse, in the chart or the list
let timelineChart = null;

function nextColor() {
  const used = new Set(highlights.values());
  return HIGHLIGHT_COLORS.find((color) => !used.has(color))
    ?? HIGHLIGHT_COLORS[highlights.size % HIGHLIGHT_COLORS.length];
}

function toggleHighlight(partyId) {
  if (highlights.has(partyId)) highlights.delete(partyId);
  else highlights.set(partyId, nextColor());
  refresh();
}

function setHovered(partyId) {
  if (partyId === hovered) return;
  hovered = partyId;
  paint();
}

// Line styles: highlighted in their color, the hovered one in ink, the
// rest as gray context.
function paint() {
  if (!timelineChart) return;
  const context = css("--border-strong");
  const ink = css("--ink");
  for (const dataset of timelineChart.data.datasets) {
    const color = highlights.get(dataset.partyId);
    const isHovered = dataset.partyId === hovered;
    dataset.borderColor = isHovered && !color ? ink : color || context;
    dataset.borderWidth = isHovered ? 3 : color ? 2.5 : 1;
    dataset.pointHoverBackgroundColor = dataset.borderColor;
    dataset.order = isHovered ? -1 : color ? 0 : 1;  // emphasized lines on top
  }
  timelineChart.update("none");
}

function refresh() {
  document.querySelectorAll(".ranking .toggle").forEach((button) => {
    const color = highlights.get(Number(button.dataset.party));
    button.setAttribute("aria-pressed", String(Boolean(color)));
    button.querySelector(".swatch").style.background = color || "";
    button.querySelector(".label").textContent = color ? t("Shown") : t("Show");
  });
  document.querySelectorAll(".ranking .track span").forEach((bar) => {
    bar.style.background = highlights.get(Number(bar.dataset.party)) || "";
  });
  paint();
  const chips = document.getElementById("highlights");
  chips.replaceChildren(
    ...[...highlights].map(([partyId, color]) => {
      const swatch = el("span", { className: "swatch" });
      swatch.style.background = color;
      const chip = el("button", { type: "button", className: "chip", title: t("Remove from the chart") },
        swatch, names.get(partyId) || "", el("span", { className: "x", ariaHidden: "true" }, "×"));
      chip.addEventListener("click", () => toggleHighlight(partyId));
      return chip;
    })
  );
  if (!highlights.size) chips.append(el("span", { className: "hint" }, t("No party highlighted. Hover a line, or use Show in the list.")));
}

document.getElementById("show-all").addEventListener("click", () => {
  ranked.forEach((partyId) => { if (!highlights.has(partyId)) highlights.set(partyId, nextColor()); });
  refresh();
});
document.getElementById("clear").addEventListener("click", () => {
  highlights.clear();
  refresh();
});

// Vertical hairline at the hovered month.
const crosshairPlugin = {
  id: "crosshair",
  afterDatasetsDraw(chart) {
    const active = chart.tooltip?.getActiveElements?.() || [];
    if (!active.length) return;
    const { ctx, chartArea } = chart;
    ctx.save();
    ctx.strokeStyle = css("--zero");
    ctx.beginPath();
    ctx.moveTo(active[0].element.x, chartArea.top);
    ctx.lineTo(active[0].element.x, chartArea.bottom);
    ctx.stroke();
    ctx.restore();
  },
};

// Name at the last point of each highlighted or hovered line.
const endLabelPlugin = {
  id: "endLabels",
  afterDatasetsDraw(chart) {
    const { ctx } = chart;
    chart.data.datasets.forEach((dataset, i) => {
      if (!highlights.has(dataset.partyId) && dataset.partyId !== hovered) return;
      const points = chart.getDatasetMeta(i).data;
      for (let k = dataset.data.length - 1; k >= 0; k--) {
        if (dataset.data[k] === null) continue;
        ctx.save();
        ctx.font = `${dataset.partyId === hovered ? "700 13px" : "600 12px"} ${css("--font-sans")}`;
        ctx.fillStyle = css("--ink");
        ctx.textBaseline = "middle";
        ctx.fillText(dataset.label, points[k].x + 6, points[k].y);
        ctx.restore();
        break;
      }
    });
  },
};

function setStat(id, value, href) {
  const target = document.getElementById(id);
  target.replaceChildren(href ? el("a", { href }, value) : value);
  target.title = value;
}

function renderRanking(rows) {
  const list = document.getElementById("ranking");
  list.replaceChildren(
    ...rows.map((row) => {
      const bar = el("span");
      bar.style.width = cssPct(row.agreement);
      bar.dataset.party = row.other_party;
      const toggle = el("button", { type: "button", className: "toggle" },
        el("span", { className: "swatch" }), el("span", { className: "label" }, t("Show")));
      toggle.dataset.party = row.other_party;
      toggle.setAttribute("aria-label", t("Show {name} in the timeline", { name: names.get(row.other_party) }));
      toggle.addEventListener("click", () => toggleHighlight(row.other_party));
      const item = el("li", {},
        el("span", { className: "name" },
          partyLogo(logos.get(row.other_party), { size: "sm" }),
          el("a", { href: `/party/${row.other_party}/` }, names.get(row.other_party))),
        el("span", { className: "track", title: t("{share} of {count} shared motions", { share: pct(row.agreement, 1), count: number(row.shared_motions) }) }, bar),
        el("span", { className: "value" }, pct(row.agreement)),
        el("span", { className: "actions" },
          toggle,
          el("a", { className: "compare", href: `/pair/${PARTY_ID}/${row.other_party}/` }, t("Compare →"))),
      );
      item.addEventListener("mouseenter", () => setHovered(row.other_party));
      item.addEventListener("mouseleave", () => setHovered(null));
      return item;
    })
  );
}

async function renderAgreement() {
  const matrix = results(await fetchJson("/api/v1/agreement/?limit=1"))[0];
  const list = document.getElementById("ranking");
  if (!matrix) {
    list.replaceChildren(el("li", { className: "placeholder" }, t("No agreement data yet. Run the analysis first.")));
    return [];
  }
  matrix.parties.forEach((p) => {
    names.set(p.id, p.abbreviation);
    logos.set(p.id, p);
  });
  const rows = matrix.agreements
    .filter((a) => a.party === PARTY_ID && a.agreement !== null)
    .sort((a, b) => b.agreement - a.agreement);
  if (!rows.length) {
    list.replaceChildren(el("li", { className: "placeholder" }, t("This party has no shared motions with other parties.")));
    return [];
  }
  ranked = rows.map((row) => row.other_party);
  renderRanking(rows);
  const closest = rows[0];
  const furthest = rows.at(-1);
  setStat("stat-closest", `${names.get(closest.other_party)} · ${pct(closest.agreement)}`, `/pair/${PARTY_ID}/${closest.other_party}/`);
  setStat("stat-furthest", `${names.get(furthest.other_party)} · ${pct(furthest.agreement)}`, `/pair/${PARTY_ID}/${furthest.other_party}/`);
  const average = rows.reduce((sum, row) => sum + row.agreement, 0) / rows.length;
  setStat("stat-average", pct(average));
  return rows;
}

async function renderTimeline(rows) {
  const meta = document.getElementById("timeline-meta");
  let payload;
  try {
    payload = await fetchJson(`/api/v1/parties/${PARTY_ID}/agreement-timeline/`);
  } catch (error) {
    meta.textContent = t("Could not load the timeline: {error}", { error: error.message });
    return;
  }
  if (!payload.series.length) {
    meta.textContent = t("No monthly agreement for this party yet.");
    document.querySelector("#timeline-card .chart-box").hidden = true;
    return;
  }
  const months = allMonths(payload.months);
  const datasets = payload.series.map((series) => {
    names.set(series.party, series.abbreviation);
    const byMonth = new Map(series.points.map((p) => [p.month, p]));
    return {
      label: series.abbreviation,
      partyId: series.party,
      data: months.map((month) => {
        const point = byMonth.get(month);
        return point && point.agreement !== null && point.shared_motions >= MIN_SHARED_MOTIONS
          ? point.agreement * 100
          : null;
      }),
      shared: months.map((month) => byMonth.get(month)?.shared_motions ?? 0),
      borderColor: css("--border-strong"),
      borderWidth: 1,
      pointRadius: 0,
      pointHoverRadius: 4,
      pointHitRadius: 10,
      spanGaps: false,
    };
  });
  const values = datasets.flatMap((d) => d.data).filter((v) => v !== null);
  timelineChart = new Chart(document.getElementById("timeline"), {
    type: "line",
    data: { labels: months.map(formatMonth), datasets },
    plugins: [crosshairPlugin, endLabelPlugin],
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      layout: { padding: { right: 64 } },
      // Emphasize the line nearest to the mouse, so any line can be
      // identified without highlighting it first.
      onHover: (event, _, chart) => {
        const [nearest] = chart.getElementsAtEventForMode(event, "nearest", { intersect: false, axis: "xy" }, false);
        setHovered(nearest ? chart.data.datasets[nearest.datasetIndex].partyId : null);
      },
      plugins: {
        legend: { display: false },
        tooltip: {
          // Every party in that month, highest first.
          filter: (item) => item.parsed.y !== null,
          itemSort: (a, b) => b.parsed.y - a.parsed.y,
          bodyFont: { size: 12 },
          callbacks: {
            label: (context) => t("{party}: {share} ({count} motions)", {
              party: context.dataset.label,
              share: `${number(context.parsed.y, 1)}%`,
              count: number(context.dataset.shared[context.dataIndex]),
            }),
            labelColor: (context) => {
              const partyId = context.dataset.partyId;
              const color = partyId === hovered ? css("--tooltip-ink") : highlights.get(partyId) || css("--tooltip-ink-3");
              return { borderColor: color, backgroundColor: color };
            },
            labelTextColor: (context) =>
              context.dataset.partyId === hovered || highlights.has(context.dataset.partyId) ? css("--tooltip-ink") : css("--tooltip-ink-3"),
          },
        },
      },
      scales: {
        x: { grid: { color: css("--grid") }, ticks: { color: css("--ink-3"), maxRotation: 0, autoSkipPadding: 12 } },
        y: {
          min: Math.max(0, Math.floor(Math.min(...values) / 10) * 10),
          max: Math.min(100, Math.ceil(Math.max(...values) / 10) * 10),
          grid: { color: css("--grid") },
          ticks: { callback: (value) => `${value}%`, color: css("--ink-3") },
        },
      },
    },
  });
  document.getElementById("timeline").addEventListener("mouseleave", () => setHovered(null));
  // Start with the closest and the furthest party.
  if (rows.length) {
    toggleHighlight(rows[0].other_party);
    if (rows.length > 1) toggleHighlight(rows.at(-1).other_party);
  } else {
    refresh();
  }
}

fetchJson(`/api/v1/parties/${PARTY_ID}/`)
  .then((party) => {
    setStat("stat-participation",
      party.participation_rate === null ? "-" : `${number(party.participation_rate, 1)}%`);
  })
  .catch(() => {});

(async () => {
  let rows = [];
  try {
    rows = await renderAgreement();
  } catch (error) {
    document.getElementById("ranking").replaceChildren(
      el("li", { className: "placeholder" }, t("Could not load agreement: {error}", { error: error.message })));
  }
  await renderTimeline(rows);
})();
