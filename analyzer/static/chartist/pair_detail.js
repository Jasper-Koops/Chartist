chartDefaults();
const PARTY_ID = JSON.parse(document.getElementById("party-id").textContent);
const OTHER_ID = JSON.parse(document.getElementById("other-party-id").textContent);
const BASE = `/api/v1/parties/${PARTY_ID}/compare/${OTHER_ID}/`;
const MIN_SHARED_MOTIONS = 50;
const PAGE_SIZE = 50;
let names = { a: "", b: "" };

function renderSummary(data) {
  const a = data.party.abbreviation;
  const b = data.other_party.abbreviation;
  names = { a, b };
  const summary = document.getElementById("summary");
  if (data.same_lineage) {
    summary.textContent = t("{b} and {a} are the same party under a different name, so they are not compared. The motions below show their own recorded votes.", { a, b });
    document.getElementById("stats").hidden = true;
    document.getElementById("charts").hidden = true;
    return;
  }
  if (!data.shared_motions) {
    summary.textContent = t("{a} and {b} have not both voted on any motion.", { a, b });
    return;
  }
  summary.textContent = t("{a} and {b} voted the same on {share} of the {count} motions they both voted on.",
    { a, b, share: pct(data.agreement, 1), count: number(data.shared_motions) });
  document.getElementById("stat-agreement").textContent = pct(data.agreement);
  document.getElementById("stat-shared").textContent = number(data.shared_motions);
  document.getElementById("stat-for-against").textContent = number(data.party_for_other_against);
  document.getElementById("stat-against-for").textContent = number(data.party_against_other_for);

  const parts = [
    { label: t("Voted the same"), value: data.agreed, color: css("--accent") },
    { label: t("{a} for, {b} against", { a, b }), value: data.party_for_other_against, color: css("--series-2") },
    { label: t("{a} against, {b} for", { a, b }), value: data.party_against_other_for, color: css("--series-3") },
  ];
  const split = document.getElementById("split");
  const legend = document.getElementById("split-legend");
  for (const part of parts) {
    const share = part.value / data.shared_motions;
    const bar = el("span", { title: `${part.label}: ${number(part.value)} (${pct(share, 1)})` });
    bar.style.width = cssPct(share);
    bar.style.background = part.color;
    split.append(bar);
    const swatch = el("span", { className: "swatch" });
    swatch.style.background = part.color;
    legend.append(el("span", {}, swatch, `${part.label} `, el("strong", { className: "tabular" }, pct(share))));
  }
}

function renderTimeline(data) {
  const meta = document.getElementById("timeline-meta");
  const box = document.querySelector(".chart-box");
  const byMonth = new Map(data.timeline.map((p) => [p.month, p]));
  const months = allMonths(data.timeline.map((p) => p.month));
  const values = months.map((month) => {
    const point = byMonth.get(month);
    return point && point.agreement !== null && point.shared_motions >= MIN_SHARED_MOTIONS
      ? point.agreement * 100
      : null;
  });
  const present = values.filter((v) => v !== null);
  if (!present.length) {
    meta.textContent = t("No month with enough shared motions yet.");
    box.hidden = true;
    return;
  }
  const accent = css("--accent");
  new Chart(document.getElementById("timeline"), {
    type: "line",
    data: {
      labels: months.map(formatMonth),
      datasets: [{
        data: values,
        shared: months.map((month) => byMonth.get(month)?.shared_motions ?? 0),
        borderColor: accent,
        backgroundColor: accent,
        borderWidth: 2.5,
        pointRadius: 3,
        pointHitRadius: 12,
        spanGaps: false,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: false,
      interaction: { mode: "index", intersect: false },
      plugins: {
        legend: { display: false },
        tooltip: {
          displayColors: false,
          callbacks: {
            label: (context) => t("{share} of {count} shared motions", {
              share: `${number(context.parsed.y, 1)}%`, count: number(context.dataset.shared[context.dataIndex]),
            }),
          },
        },
      },
      scales: {
        x: { grid: { color: css("--grid") }, ticks: { maxRotation: 0, autoSkipPadding: 12 } },
        y: {
          min: Math.max(0, Math.floor(Math.min(...present) / 10) * 10 - 10),
          max: Math.min(100, Math.ceil(Math.max(...present) / 10) * 10 + 10),
          grid: { color: css("--grid") },
          ticks: { callback: (value) => `${value}%` },
        },
      },
    },
  });
}

// ---------- Motion list; the filters live in the URL ----------
const params = new URLSearchParams(location.search);
const search = document.getElementById("motion-search");
const relationButtons = [...document.querySelectorAll("#relation button")];
const list = document.getElementById("motions");
const count = document.getElementById("count");
const moreBox = document.getElementById("more-box");
let relation = params.get("relation") || "differed";
search.value = params.get("search") || "";
let offset = 0;
let request = 0;

function setRelation(value) {
  relation = value;
  relationButtons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.relation === value)));
}

function syncUrl() {
  const url = new URL(location.href);
  url.searchParams.set("relation", relation);
  if (search.value.trim()) url.searchParams.set("search", search.value.trim());
  else url.searchParams.delete("search");
  history.replaceState(null, "", url);
}

// "PRO [For] as GroenLinks-PvdA" for a vote cast by a predecessor.
function voteNode(name, vote, inheritedFrom) {
  const node = el("span", { className: "vote" }, name, voteBadge(vote));
  if (inheritedFrom) {
    node.append(el("span", {}, `${t("as")} `,
      el("a", { href: `/party/${inheritedFrom.id}/`, title: t("Vote cast by the predecessor party") }, inheritedFrom.abbreviation)));
  }
  return node;
}

async function loadMotions(reset) {
  if (reset) {
    offset = 0;
    list.replaceChildren();
    syncUrl();
  }
  const current = ++request;
  const query = new URLSearchParams({ relation, limit: PAGE_SIZE, offset });
  if (search.value.trim()) query.set("search", search.value.trim());
  try {
    const data = await fetchJson(`${BASE}motions/?${query}`);
    if (current !== request) return;
    count.textContent = tn(data.count, "{count} motion", "{count} motions");
    for (const motion of data.results) {
      list.append(el("li", {}, el("div", { className: "row-link" },
        el("a", { className: "title", href: `/motion/${motion.id}/` }, motion.title),
        el("div", { className: "row-meta" },
          el("span", {}, formatDate(motion.vote_date)),
          statusBadge(motion.status),
          voteNode(names.a, motion.party_vote, motion.party_vote_inherited_from),
          voteNode(names.b, motion.other_party_vote, motion.other_party_vote_inherited_from),
        ),
      )));
    }
    if (!data.count) list.append(el("li", { className: "empty-state" }, t("No motions match.")));
    offset += data.results.length;
    moreBox.hidden = !data.next;
    document.getElementById("shown").textContent =
      t("Showing {shown} of {count}", { shown: number(offset), count: number(data.count) });
  } catch (error) {
    if (current === request) count.textContent = t("Could not load motions: {error}", { error: error.message });
  }
}

let debounce;
search.addEventListener("input", () => {
  clearTimeout(debounce);
  debounce = setTimeout(() => loadMotions(true), 300);
});
relationButtons.forEach((button) =>
  button.addEventListener("click", () => {
    setRelation(button.dataset.relation);
    loadMotions(true);
  })
);
document.getElementById("more").addEventListener("click", () => loadMotions(false));

(async () => {
  try {
    const data = await fetchJson(BASE);
    names = { a: data.party.abbreviation, b: data.other_party.abbreviation };
    renderSummary(data);
    if (!data.same_lineage) renderTimeline(data);
    if (data.same_lineage && !params.get("relation")) relation = "all";
  } catch (error) {
    document.getElementById("summary").textContent = t("Could not load the comparison: {error}", { error: error.message });
  }
  setRelation(relation);
  loadMotions(true);
})();
