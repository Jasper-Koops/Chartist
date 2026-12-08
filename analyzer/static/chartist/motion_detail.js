const MOTION_ID = JSON.parse(document.getElementById("motion-id").textContent);

// Back to the motion list with the search still applied.
if (document.referrer) {
  const from = new URL(document.referrer);
  if (from.origin === location.origin && from.pathname === "/motions/") {
    document.getElementById("back-to-list").href = from.pathname + from.search;
  }
}

const GROUPS = [
  { vote: "For", title: gettext_noop("For"), color: "--for" },
  { vote: "Against", title: gettext_noop("Against"), color: "--against" },
  { vote: "Split", title: gettext_noop("Evenly split"), color: "--border-strong" },
  { vote: "Abstain", title: gettext_noop("Did not vote"), color: "--border-strong" },
];

// A sub-point starts with its list marker, e.g. "– " or "1. ".
const LIST_ITEM = /^(–|-|•|\d+[.)]|[a-z][.)])\s+/;
// The fixed formula around every motion, and the proposal date line:
// shown, but quieter than what the motion says.
const FORMULA = /^(voorgesteld\b|de kamer,?$|gehoord de beraadslaging|en gaat over tot de orde van de dag|gaat over tot de orde van de dag)/i;

// The text is shown as stored: the full text as published (texts
// fetched before that only hold the motion's core).
function renderText(motion) {
  const text = document.getElementById("text");
  const lines = motion.text || [];
  if (!lines.length) {
    text.replaceChildren(el("p", { className: "hint" }, t("No text available for this motion. See the documents for the official version.")));
    return;
  }
  text.replaceChildren(...lines.map((line) => {
    const item = line.match(LIST_ITEM);
    if (item) {
      return el("p", { className: "item" },
        el("span", { className: "marker", ariaHidden: "true" }, item[1]),
        el("span", {}, line.slice(item[0].length)));
    }
    return el("p", { className: FORMULA.test(line.trim()) ? "formula" : "" }, line);
  }));
}

// The API's document labels; shown translated.
gettext_noop("Official publication"); gettext_noop("PDF");

function renderDocuments(motion) {
  const box = document.getElementById("documents");
  box.replaceChildren(...motion.documents.map((doc) =>
    el("a", { className: "btn block", href: doc.url, target: "_blank", rel: "noopener" }, `${t(doc.label)} ↗`)
  ));
  if (!motion.documents.length) box.replaceChildren(el("span", { className: "hint" }, t("No documents linked.")));
}

function renderVotes(motion) {
  const meta = document.getElementById("votes-meta");
  if (!motion.votes.length) {
    meta.textContent = t("No votes recorded yet; they are sometimes published after the result.");
    return;
  }
  meta.textContent =
    t("Votes as recorded per party. The result is decided by seats, not by the number of parties.");
  const split = document.getElementById("split");
  const groups = document.getElementById("vote-groups");
  for (const group of GROUPS) {
    const votes = motion.votes.filter((v) => v.vote === group.vote);
    if (!votes.length) continue;
    const bar = el("span", { title: t("{title}: {count} parties", { title: t(group.title), count: votes.length }) });
    bar.style.width = cssPct(votes.length / motion.votes.length);
    bar.style.background = css(group.color);
    split.append(bar);
    groups.append(el("div", { className: "vote-group" },
      el("h3", {}, el("span", {}, group.vote === "Abstain" ? t(group.title) : voteBadge(group.vote)),
        el("span", { className: "hint tabular" }, tn(votes.length, "{count} party", "{count} parties"))),
      el("div", { className: "party-tags" }, ...votes.map((v) =>
        el("a", { className: "party-tag", href: `/party/${v.party}/`, title: v.name },
          partyLogo(v, { size: "sm", fallback: false }), v.abbreviation)
      )),
    ));
  }
  split.hidden = false;
}

// Each axis: the motion's weight (its loading), how that compares with
// all motions, and which end of the axis supports it. Parties at the
// high end tend to vote for motions with a positive weight.
function renderAxes(motion) {
  const box = document.getElementById("axes");
  if (!motion.axes?.length) {
    box.replaceChildren(el("span", { className: "hint" }, t("Not part of the newest analysis.")));
    return;
  }
  box.replaceChildren(...motion.axes.map((axis) => {
    const meter = el("span", { className: "meter" }, el("span"));
    meter.firstChild.style.width = cssPct(axis.stronger_than ?? 0);
    const [forIt, againstIt] = axis.loading >= 0 ? [axis.high_end, axis.low_end] : [axis.low_end, axis.high_end];
    return el("a", { className: "motion-axis", href: `/component/${axis.number}/`, title: t("What drives PC{number}", { number: axis.number }) },
      el("span", { className: "head" },
        el("strong", {}, `PC${axis.number}`),
        el("span", { className: "share" }, pct(axis.explained_variance, 1)),
        el("span", { className: "weight" }, `${t("Weight")} `, el("b", {}, number(axis.loading, 3))),
        roundArrow("arrow")),
      el("span", { className: "strength" }, meter,
        axis.stronger_than === null ? "" : t("Stronger than {share} of motions", { share: pct(axis.stronger_than) })),
      // About the axis, not this vote: the actual votes come from all
      // axes together.
      el("p", { className: "sides" }, (axis.stronger_than ?? 0) < 1 / 3
        ? t("Hardly part of this pattern.")
        : t("On this axis, a vote for it goes with {for}; against it, with {against}.", {
          for: listNames(forIt), against: listNames(againstIt),
        })),
    );
  }));
}

(async () => {
  try {
    const motion = await fetchJson(`/api/v1/items/${MOTION_ID}/`);
    renderText(motion);
    renderDocuments(motion);
    renderVotes(motion);
    renderAxes(motion);
  } catch (error) {
    document.getElementById("text").replaceChildren(
      el("p", { className: "hint" }, t("Could not load the motion: {error}", { error: error.message })));
  }
})();
