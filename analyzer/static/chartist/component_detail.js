const NUMBER = JSON.parse(document.getElementById("component-number").textContent);
const LIMIT = 25;

function renderComponentLinks(components) {
  document.getElementById("components").replaceChildren(
    ...components.map((c) => {
      const link = el("a", { href: `/component/${c.number}/` }, `PC${c.number} · ${pct(c.explained_variance, 1)}`);
      if (c.number === NUMBER) link.setAttribute("aria-current", "page");
      return link;
    })
  );
}

// Bars from a zero line: high scores to the right, low to the left.
function renderParties(parties) {
  const top = Math.max(...parties.map((p) => Math.abs(p.score))) || 1;
  document.getElementById("parties").replaceChildren(
    ...parties.map((p) => {
      const bar = el("span");
      const width = (Math.abs(p.score) / top) * 50;
      bar.style.width = `${width}%`;
      bar.style.left = p.score >= 0 ? "50%" : `${50 - width}%`;
      bar.style.background = css(p.score >= 0 ? "--data-hi" : "--data-lo");
      return el("li", {},
        el("span", { className: "name" }, partyLogo(p, { size: "sm" }), el("a", { href: `/party/${p.id}/` }, p.abbreviation)),
        el("span", { className: "track" }, bar),
        el("span", { className: "value" }, number(p.score, 1)),
      );
    })
  );
}

// The scores as a line with the party logos on it; hovering a logo gives
// the score. Low scores on the left, as in the bars below.
let lineParties = null;
function renderLine() {
  if (!lineParties?.length) return;
  partyLine(document.getElementById("party-line"),
    lineParties.map((p) => ({ id: p.id, abbreviation: p.abbreviation, logo_url: p.logo_url, value: p.score })));
  document.getElementById("line-lo").textContent = lineParties.at(-1).abbreviation;
  document.getElementById("line-hi").textContent = lineParties[0].abbreviation;
}
// The logos are placed in pixels: place them again when the width changes.
let lineWidth = 0;
new ResizeObserver(([entry]) => {
  const width = Math.round(entry.contentRect.width);
  if (width === lineWidth) return;
  lineWidth = width;
  renderLine();
}).observe(document.getElementById("parties-line"));

function renderMotions(listId, motions) {
  const list = document.getElementById(listId);
  list.replaceChildren(...motions.map((motion) =>
    el("li", {}, el("a", { className: "row-link", href: `/motion/${motion.id}/` },
      el("div", { className: "title" }, motion.title),
      el("div", { className: "row-meta" },
        el("span", {}, formatDate(motion.vote_date)),
        statusBadge(motion.status),
        el("span", { className: "tabular weight", title: t("How strongly this motion follows the pattern") },
          `${t("Weight")} `, el("strong", {}, number(motion.loading, 3))),
      ),
    ))
  ));
  if (!motions.length) list.replaceChildren(el("li", { className: "empty-state" }, t("No motions.")));
}

(async () => {
  const meta = document.getElementById("meta");
  try {
    const analysis = results(await fetchJson("/api/v1/analysis/?ordering=-created_at&limit=1"))[0];
    if (!analysis) {
      meta.textContent = t("No analysis yet. Run the analysis first.");
      return;
    }
    const components = [...analysis.components].sort((a, b) => a.number - b.number);
    renderComponentLinks(components);
    const component = components.find((c) => c.number === NUMBER);
    if (!component) {
      meta.textContent = t("The newest analysis has no PC{number}.", { number: NUMBER });
      return;
    }
    const data = await fetchJson(`/api/v1/pca-components/${component.id}/breakdown/?limit=${LIMIT}`);
    document.getElementById("lead").textContent = t(
      "PC{number} captures {share} of the differences in voting behaviour. Below are the motions that divide the two ends most clearly.",
      { number: NUMBER, share: pct(data.explained_variance, 1) });
    meta.textContent = t("Score per party in the analysis of {when}. Parties close together vote alike on these motions.",
      { when: formatDateTime(data.created_at) });
    renderParties(data.parties);
    lineParties = data.parties;
    renderLine();

    // Name the sides after the parties at each end.
    const high = data.parties.slice(0, 3).map((p) => p.abbreviation);
    const low = data.parties.slice(-3).reverse().map((p) => p.abbreviation);
    document.getElementById("positive-meta").textContent =
      t("Mostly supported by {for}; opposed by {against}.", { for: listNames(high), against: listNames(low) });
    document.getElementById("negative-meta").textContent =
      t("Mostly supported by {for}; opposed by {against}.", { for: listNames(low), against: listNames(high) });
    renderMotions("positive", data.positive);
    renderMotions("negative", data.negative);
    document.getElementById("ties").textContent = t(
      "The {limit} motions on each side that divide the parties most clearly. Ties are sorted newest first.", { limit: LIMIT });
  } catch (error) {
    meta.textContent = t("Could not load the axis: {error}", { error: error.message });
  }
})();
