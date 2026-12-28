// The widgets on /methodology/. Their texts are here in both languages,
// next to the drawings they explain, not in the translation files.
const say = (nl, en) => (LANG === "nl" ? nl : en);
const PARTY = say("Partij", "Party");
const MOTION = say("Motie", "Motion");
const NAMES = ["A", "B", "C"];

// A number with a real minus sign, and never "-0".
const show = (value, digits = 1) => {
  const factor = 10 ** digits;
  const rounded = Math.round(value * factor) / factor + 0;
  return number(rounded, Number.isInteger(rounded) ? 0 : digits).replace("-", "−");
};
const voteWord = (vote) => (vote === 1 ? say("voor", "for") : vote === -1 ? say("tegen", "against") : say("niet gestemd", "did not vote"));
// Clicking a square goes round: for, against, did not vote.
const NEXT = { 1: -1, "-1": 0, 0: 1 };
function showSquare(square, vote, label) {
  square.className = `vote${vote === 1 ? "" : vote === -1 ? " no" : " missing"}`;
  square.textContent = vote === 1 ? "✓" : vote === -1 ? "✕" : "–";
  square.ariaLabel = `${label}: ${voteWord(vote)}`;
}

function svgEl(tag, attributes = {}, ...children) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  Object.entries(attributes).forEach(([key, value]) => node.setAttribute(key, value));
  node.append(...children);
  return node;
}
const svgText = (x, y, className, text) => svgEl("text", { x, y, class: className }, text);
const svgLine = (x1, y1, x2, y2, className) => svgEl("line", { x1, y1, x2, y2, class: className });
const svgDot = (x, y, className = "dot", r = 7) => svgEl("circle", { cx: x, cy: y, r, class: className });
const drawing = (width, height) => svgEl("svg", { viewBox: `0 0 ${width} ${height}`, role: "img" });
const redraw = (svg, label, nodes) => {
  svg.setAttribute("aria-label", label);
  svg.replaceChildren(...nodes);
  // A long label near the edge would be cut off: move it inside.
  svg.querySelectorAll("text").forEach((text) => {
    const { x, width } = text.getBBox();
    const shift = Math.max(0, 3 - x) + Math.min(0, svg.viewBox.baseVal.width - 3 - x - width);
    if (shift) text.setAttribute("x", Number(text.getAttribute("x")) + shift);
  });
};
// For drawings where points can be anywhere: give each label the first
// height at which it touches no other. `labels` are [text node, y] pairs.
function spreadLabels(svg, labels) {
  const taken = [];
  labels.forEach(([text, y]) => {
    const box = text.getBBox();
    const free = [-16, 26, -34, 44, -52, 62, -70, 80].map((offset) => y + offset).find((candidate) =>
      candidate > 14 && candidate < svg.viewBox.baseVal.height - 4 && !taken.some((other) =>
        box.x < other.right + 6 && other.x < box.x + box.width + 6 && Math.abs(candidate - other.y) < 18));
    text.setAttribute("y", free ?? y - 16);
    taken.push({ x: box.x, right: box.x + box.width, y: free ?? y - 16 });
  });
}

const widget = (id, hint, ...children) =>
  document.getElementById(id).replaceChildren(el("p", { className: "widget-hint" }, hint), ...children);
const readout = () => el("p", { className: "readout", ariaLive: "polite" });
const button = (text, onclick) => el("button", { type: "button", className: "btn small", onclick }, text);

// ---------- A roll-call vote ----------
{
  const votes = [1, 1, 1, -1, -1];
  const verdict = el("p", { className: "verdict", ariaLive: "polite" });
  const members = votes.map((_, index) => el("button", {
    type: "button", onclick: () => { votes[index] = NEXT[votes[index]]; update(); },
  }));
  const update = () => {
    members.forEach((member, index) => showSquare(member, votes[index], `${say("Kamerlid", "Member")} ${index + 1}`));
    const [inFavour, against] = [1, -1].map((side) => votes.filter((vote) => vote === side).length);
    const [state, outcome] = inFavour + against === 0 ? ["tied", say("de partij stemt niet mee", "the party does not take part")]
      : inFavour === against ? ["tied", say("de partij is verdeeld", "the party is split")]
        : inFavour > against ? ["", say("de partij stemt voor", "the party votes for")]
          : ["no", say("de partij stemt tegen", "the party votes against")];
    verdict.className = `verdict ${state}`.trim();
    verdict.textContent = `${inFavour} ${voteWord(1)}, ${against} ${voteWord(-1)}: ${outcome}`;
  };
  widget("w-members", say("Klik op een Kamerlid om de stem te veranderen: voor, tegen of niet gestemd.", "Click a member to change their vote: for, against or did not vote."),
    el("div", { className: "members" }, ...members), verdict);
  update();
}

// ---------- From votes to an axis: one set of votes for three widgets ----------
{
  // Votes on four motions; the axis (steps 2 and 3) uses the first two.
  const START = [[1, 1, 1, -1], [1, -1, -1, 1], [-1, -1, 1, 1]];
  const votes = START.map((row) => [...row]);
  let angle = 0; // of the axis the reader turns, in degrees; 0 is motion 1
  const updates = [];
  const updateAll = () => updates.forEach((update) => update());
  const radians = (degrees) => (degrees * Math.PI) / 180;

  // The spread along an axis at this angle, as a share of all spread.
  const variance = (values) => {
    const mean = values.reduce((sum, value) => sum + value, 0) / values.length;
    return values.reduce((sum, value) => sum + (value - mean) ** 2, 0);
  };
  const scores = (degrees) => votes.map(([one, two]) => one * Math.cos(radians(degrees)) + two * Math.sin(radians(degrees)));
  const totalSpread = () => variance(votes.map((row) => row[0])) + variance(votes.map((row) => row[1]));
  const shareAt = (degrees) => variance(scores(degrees)) / totalSpread();

  // The first principal component of two motions, in closed form.
  function bestAngle() {
    const means = [0, 1].map((motion) => votes.reduce((sum, row) => sum + row[motion], 0) / votes.length);
    const covariance = votes.reduce((sum, [one, two]) => sum + (one - means[0]) * (two - means[1]), 0);
    const difference = variance(votes.map((row) => row[0])) - variance(votes.map((row) => row[1]));
    return (0.5 * Math.atan2(2 * covariance, difference) * 180) / Math.PI;
  }

  // Clickable votes, updated in place so the keyboard focus stays.
  function voteButton(party, motion, { value = true } = {}) {
    const node = el("button", { type: "button", onclick: () => { votes[party][motion] *= -1; updateAll(); } });
    updates.push(() => {
      const vote = votes[party][motion];
      node.className = `vote${vote === 1 ? "" : " no"}`;
      node.textContent = value ? `${voteWord(vote)} (${show(vote)})` : voteWord(vote);
      node.ariaLabel = `${PARTY} ${NAMES[party]}, ${MOTION.toLowerCase()} ${motion + 1}: ${voteWord(vote)}`;
    });
    return node;
  }
  const resetButton = () => button(say("Begin opnieuw", "Start over"), () => {
    START.forEach((row, party) => { votes[party] = [...row]; });
    angle = 0;
    updateAll();
  });

  // Parties with the same votes on the first motions share a point and a label.
  function pointLabels(motions, { short = false } = {}) {
    const points = new Map();
    votes.forEach((row, party) => {
      const key = `${row.slice(0, motions)}`;
      points.set(key, [...(points.get(key) || []), NAMES[party]]);
    });
    return [...points].map(([key, names]) => {
      const at = key.split(",").map(Number);
      const name = short ? names.join(", ") : `${names.length > 1 ? say("Partijen", "Parties") : PARTY} ${listNames(names)}`;
      return { at, text: `${name} (${at.map((value) => show(value)).join(", ")})` };
    });
  }
  const describe = (labels) => labels.map((label) => label.text).join("; ");

  const X = (value) => 170 + value * 80;
  const Y = (value) => 150 - value * 80;
  function planeNodes(extra = []) {
    const labels = pointLabels(2);
    return {
      description: describe(labels),
      nodes: [
        svgLine(66, 150, 274, 150, "rule"), svgLine(170, 46, 170, 254, "rule"),
        svgText(170, 18, "soft mid", `${MOTION} 2`), svgText(170, 36, "soft mid", voteWord(1)), svgText(170, 274, "soft mid", voteWord(-1)),
        svgText(62, 146, "soft end", `${MOTION} 1`), svgText(62, 164, "soft end", voteWord(-1)), svgText(280, 154, "soft", voteWord(1)),
        ...extra,
        ...labels.map(({ at: [one, two] }) => svgDot(X(one), Y(two))),
        ...labels.map(({ at: [one, two], text }) => svgText(X(one), Y(two) + (two > 0 ? -16 : 26), "name mid", text)),
      ],
    };
  }

  // Step 1: votes become points, on a line, in a plane, in a cube and in
  // the flat shadow of a four-dimensional cube.
  let motions = 1;
  let turn = 30; // the cube, in degrees
  let fourthTurn = 0; // the 4D cube, through its fourth direction
  const picture = drawing(340, 284);
  const heads = [0, 1, 2, 3].map((motion) => el("span", {}, `${MOTION} ${motion + 1}`));
  const cells = NAMES.map((_, party) => heads.map((_, motion) => voteButton(party, motion, { value: false })));
  const table = el("div", { className: "votes" }, el("span"), ...heads,
    ...NAMES.flatMap((name, party) => [el("strong", {}, `${PARTY} ${name}`), ...cells[party]]));
  const sizes = [1, 2, 3, 4].map((count) => el("button", { type: "button", onclick: () => { motions = count; updateAll(); } },
    `${count} ${count === 1 ? say("motie", "motion") : say("moties", "motions")}`));
  const turnText = el("span");
  const turnSlider = el("input", { type: "range", min: -180, max: 180, step: 1, oninput: () => {
    if (motions === 4) fourthTurn = Number(turnSlider.value); else turn = Number(turnSlider.value);
    updateAll();
  } });
  const turnLabel = el("label", { className: "slider" }, turnText, turnSlider);
  const explanation = el("p", { className: "readout", ariaLive: "polite" });
  // How easy it is to see, then why.
  const EXPLANATIONS = [
    [say("Makkelijk te zien.", "Easy to see."),
      say("Eén motie past op een lijn met 2 plekken. Je ziet meteen wie hetzelfde stemt.", "One motion fits on a line with 2 places. You see at once who votes the same.")],
    [say("Nog steeds makkelijk te zien.", "Still easy to see."),
      say("Twee moties passen in een plat vlak met 4 plekken. Je scherm is ook plat, dus alle afstanden kloppen.", "Two motions fit in a flat plane with 4 places. Your screen is flat too, so all distances are right.")],
    [say("Al lastiger te zien.", "Harder to see."),
      say("Drie moties vormen een kubus met 8 plekken. Op een plat scherm valt de diepte weg. Je moet de kubus draaien om te zien wie dicht bij elkaar staat.", "Three motions form a cube with 8 places. A flat screen loses the depth. You have to turn the cube to see who is close together.")],
    [say("Vrijwel onmogelijk te zien zonder wiskundige trucs.", "Almost impossible to see without mathematical tricks."),
      say("Vier moties hebben 16 plekken en een vierde richting nodig, en die bestaat in onze ruimte niet. Dit is een trucje: de platte schaduw van een vierdimensionale kubus. Wie echt dicht bij elkaar staat, kun je er niet meer uit aflezen.", "Four motions have 16 places and need a fourth direction, which our space does not have. This is a trick: the flat shadow of a four-dimensional cube. You can no longer tell from it who is really close together.")],
  ];
  widget("w-votes", say("Kies het aantal moties en klik op een stem om die te veranderen.", "Choose the number of motions, and click a vote to change it."),
    el("div", { className: "actions" }, el("div", { className: "segmented" }, ...sizes)),
    el("div", { className: "panels" }, el("div", {}, table, el("div", { className: "actions" }, resetButton())), el("div", {}, picture, turnLabel)),
    explanation);

  // Where a corner of the (hyper)cube lands on the flat drawing.
  function project([one, two, three, four]) {
    let [x, y, z, scale] = [one, two, three, 72];
    if (four !== undefined) {
      // Turn through the fourth direction; what is further away in it is smaller.
      const [cos, sin] = [Math.cos(radians(fourthTurn)), Math.sin(radians(fourthTurn))];
      const far = one * sin + four * cos;
      x = one * cos - four * sin;
      scale = 118 / (3 - far);
    }
    const [cos, sin] = [Math.cos(radians(four === undefined ? turn : 25)), Math.sin(radians(four === undefined ? turn : 25))];
    const depth = z * cos - x * sin;
    const tilt = radians(20);
    return { x: 170 + (x * cos + z * sin) * scale, y: 146 - (y * Math.cos(tilt) - depth * Math.sin(tilt)) * scale };
  }
  function drawCube() {
    const corners = Array.from({ length: 2 ** motions }, (_, index) => Array.from({ length: motions }, (_, motion) => ((index >> motion) & 1 ? 1 : -1)));
    const edges = corners.flatMap((corner) => corner.flatMap((value, motion) => {
      if (value === 1) return [];
      const [from, to] = [project(corner), project(corner.with(motion, 1))];
      return [svgLine(from.x, from.y, to.x, to.y, motion === 3 ? "drop" : "rule")];
    }));
    const labels = pointLabels(motions, { short: true }).map((label) => ({ ...label, ...project(label.at) }));
    const texts = labels.map(({ x, y, text }) => svgText(x, y, "name mid", text));
    // Which edge belongs to which motion; in 4D that would only add clutter.
    const names = motions > 3 ? [] : [0, 1, 2].map((motion) => {
      const [from, to] = [[-1, -1, -1], [-1, -1, -1].with(motion, 1)].map(project);
      return [svgText((from.x + to.x) / 2, 0, "soft mid", `${MOTION} ${motion + 1}`), (from.y + to.y) / 2 + 20];
    });
    redraw(picture, describe(labels), [...edges, ...corners.map(project).map(({ x, y }) => svgDot(x, y, "corner", 3)),
      ...labels.map(({ x, y }) => svgDot(x, y)), ...names.map(([text]) => text), ...texts]);
    spreadLabels(picture, [...texts.map((text, index) => [text, labels[index].y]), ...names]);
  }
  updates.push(() => {
    sizes.forEach((size, index) => { size.ariaPressed = String(index + 1 === motions); });
    heads.forEach((head, motion) => { head.hidden = motion >= motions; });
    cells.forEach((row) => row.forEach((cell, motion) => { cell.hidden = motion >= motions; }));
    table.style.gridTemplateColumns = `auto repeat(${motions}, minmax(0, 1fr))`;
    const [ease, why] = EXPLANATIONS[motions - 1];
    explanation.replaceChildren(el("strong", {}, ease), ` ${why}`);
    turnLabel.hidden = motions < 3;
    // A line needs little height.
    picture.setAttribute("viewBox", motions === 1 ? "0 96 340 120" : "0 0 340 284");
    turnText.textContent = motions === 4 ? say("Draai door de vierde richting", "Turn through the fourth direction") : say("Draai de kubus", "Turn the cube");
    turnSlider.value = motions === 4 ? fourthTurn : turn;
    if (motions > 2) {
      drawCube();
    } else if (motions === 2) {
      const { nodes, description } = planeNodes();
      redraw(picture, description, nodes);
    } else {
      const labels = pointLabels(1);
      redraw(picture, describe(labels), [
        svgLine(66, 150, 274, 150, "rule"), svgText(170, 200, "soft mid", `${MOTION} 1`),
        svgText(62, 154, "soft end", voteWord(-1)), svgText(280, 154, "soft", voteWord(1)),
        ...labels.map(({ at: [one] }) => svgDot(X(one), 150)),
        ...labels.map(({ at: [one], text }) => svgText(X(one), one > 0 ? 132 : 178, "name mid", text)),
      ]);
    }
  });

  // Step 2: turn the axis until it shows the most.
  const turning = drawing(340, 284);
  const flat = drawing(340, 122);
  const slider = el("input", { type: "range", min: -90, max: 90, step: 5, oninput: () => { angle = Number(slider.value); updateAll(); } });
  const bar = el("span");
  const best = el("i", { title: say("Het hoogst haalbare", "The highest possible") });
  const share = el("div", { className: "share", ariaHidden: "true" }, bar, best);
  const verdict = readout();
  const findBest = button(say("Zoek de beste as", "Find the best axis"), () => { angle = Math.round(bestAngle()); updateAll(); });
  widget("w-axis", say("Verdraai de as en zoek de stand die de meeste verschillen laat zien.", "Rotate the axis to find the position that shows the most differences."),
    el("div", { className: "panels" },
      el("div", {}, turning, el("label", { className: "slider" }, say("Stand van de as", "Position of the axis"), slider)),
      el("div", {}, el("p", { className: "panel-title" }, say("Dezelfde as, rechtgelegd", "The same axis, laid flat")), flat, share, verdict,
        el("div", { className: "actions" }, findBest, resetButton()))));
  updates.push(() => {
    slider.value = angle;
    slider.setAttribute("aria-valuetext", `${show(angle)}°`);
    const [dx, dy] = [Math.cos(radians(angle)), Math.sin(radians(angle))];
    const places = scores(angle);
    // Long enough for every place on it, short of the labels at the edges.
    const reach = 1.25 / Math.max(Math.abs(dx), Math.abs(dy));
    const { nodes, description } = planeNodes([
      svgLine(X(-reach * dx), Y(-reach * dy), X(reach * dx), Y(reach * dy), "new-axis"),
      ...votes.map(([one, two], party) => svgLine(X(one), Y(two), X(places[party] * dx), Y(places[party] * dy), "drop")),
      ...places.map((place) => svgDot(X(place * dx), Y(place * dy), "spot", 6)),
    ]);
    redraw(turning, description, nodes);

    // On the flat axis, labels that would touch go one row higher.
    const groups = [];
    places.map((place, party) => ({ place, name: NAMES[party] })).sort((a, b) => a.place - b.place).forEach(({ place, name }) => {
      const last = groups.at(-1);
      if (last && place - last.place < 0.005) last.names.push(name); else groups.push({ place, names: [name] });
    });
    const rows = [];
    const marks = groups.map(({ place, names }) => {
      const x = 170 + place * 88;
      const text = `${names.join(", ")} (${show(place)})`;
      const width = text.length * 8.5;
      let row = rows.findIndex((end) => end < x - width / 2);
      if (row < 0) row = rows.length;
      rows[row] = x + width / 2;
      return { x, text, y: 72 - row * 24 };
    });
    redraw(flat, marks.map((mark) => mark.text).join("; "), [
      svgLine(30, 98, 310, 98, "new-axis"),
      ...marks.filter((mark) => mark.y < 72).map(({ x, y }) => svgLine(x, y + 4, x, 90, "drop")),
      ...marks.map(({ x }) => svgDot(x, 98)),
      ...marks.map(({ x, y, text }) => svgText(x, y + 4, "name mid", text)),
    ]);

    const spread = totalSpread() > 0;
    share.hidden = !spread;
    findBest.disabled = !spread;
    if (!spread) {
      verdict.textContent = say("Alle partijen stemmen hetzelfde. Er zijn dus geen verschillen om te laten zien.", "All parties vote the same, so there are no differences to show.");
      return;
    }
    const [now, top] = [shareAt(angle), shareAt(bestAngle())];
    bar.style.width = cssPct(now);
    best.style.left = cssPct(top);
    verdict.replaceChildren(say("Deze as laat ", "This axis shows "), el("strong", {}, pct(now)), say(" van de verschillen zien.", " of the differences."),
      top - now < 0.0005 ? say(" Beter kan niet: dit is de beste as.", " It cannot get better: this is the best axis.") : "");
  });

  // Step 3: the weights of the best axis.
  const weightCells = [0, 1].map(() => el("span"));
  const note = readout();
  const formulas = [];
  const totals = [];
  const sums = el("div", { className: "votes sums-grid" }, el("span"), ...[0, 1].map((motion) => el("span", {}, `${MOTION} ${motion + 1}`)), el("span", {}, say("Plek", "Place")),
    el("strong", {}, say("Gewicht", "Weight")), ...weightCells, el("span"),
    ...NAMES.flatMap((name, party) => {
      formulas[party] = [0, 1].map(() => el("small"));
      totals[party] = el("span", { className: "total" });
      return [el("strong", {}, `${PARTY} ${name}`), ...[0, 1].map((motion) => el("div", {}, voteButton(party, motion, { value: false }), formulas[party][motion])), totals[party]];
    }));
  widget("w-weights", say("Laat alle partijen bij motie 1 hetzelfde stemmen. Wat gebeurt er met het gewicht?", "Make all parties vote the same on motion 1. What happens to its weight?"),
    sums, note, el("div", { className: "actions" }, resetButton()));
  updates.push(() => {
    const spread = totalSpread() > 0;
    const degrees = bestAngle();
    const weights = spread ? [Math.cos(radians(degrees)), Math.sin(radians(degrees))] : [0, 0];
    weightCells.forEach((cell, motion) => cell.replaceChildren(el("strong", {}, show(weights[motion]))));
    votes.forEach((row, party) => {
      row.slice(0, 2).forEach((vote, motion) => { formulas[party][motion].textContent = `${show(vote)} × ${show(weights[motion])}`; });
      totals[party].textContent = show(row[0] * weights[0] + row[1] * weights[1]);
    });
    const unanimous = [0, 1].filter((motion) => Math.abs(weights[motion]) < 0.005);
    note.textContent = !spread
      ? say("Alle partijen stemmen hetzelfde. Zonder verschillen is er geen as te berekenen.", "All parties vote the same. Without differences, no axis can be calculated.")
      : unanimous.length
        ? say(`Bij motie ${unanimous[0] + 1} stemt iedereen hetzelfde. Die motie laat geen verschil zien en krijgt gewicht 0.`, `Everyone votes the same on motion ${unanimous[0] + 1}. It shows no difference, so its weight is 0.`)
        : say("Beide moties tellen even zwaar mee. Een minteken zegt alleen welke kant van de as bij een stem voor hoort.", "Both motions count equally. A minus sign only shows which side of the axis goes with a vote for.");
  });
  updateAll();
}

// ---------- Mirroring the map ----------
{
  const POINTS = [["D", -5, -4], ["E", -3, -2], ["F", 5, 3]];
  let [flipX, flipY] = [1, 1];
  const map = drawing(340, 250);
  const distances = el("p", { className: "readout" });
  const toggle = (text, flip) => {
    const node = button(text, () => { flip(); node.ariaPressed = String(node.ariaPressed !== "true"); update(); });
    node.ariaPressed = "false";
    return node;
  };
  const update = () => {
    const at = POINTS.map(([name, x, y]) => ({ name, x: x * flipX, y: y * flipY }));
    const place = ({ x, y }) => [170 + x * 22, 125 - y * 22];
    const [d, e, f] = at.map(place);
    redraw(map, at.map(({ name, x, y }) => `${PARTY} ${name} (${show(x)}, ${show(y)})`).join("; "), [
      svgLine(20, 125, 320, 125, "rule"), svgLine(170, 12, 170, 238, "rule"),
      svgLine(...d, ...e, "drop"), svgLine(...e, ...f, "drop"),
      ...[d, e, f].map(([x, y]) => svgDot(x, y)),
      ...at.map((point) => {
        const [x, y] = place(point);
        // E sits between the others: its label goes on the free side.
        const below = (point.y < 0) !== (point.name === "E");
        return svgText(x, y + (below ? 26 : -16), "name mid", `${PARTY} ${point.name} (${show(point.x)}, ${show(point.y)})`);
      }),
    ]);
    const distance = (a, b) => show(Math.hypot(at[a].x - at[b].x, at[a].y - at[b].y));
    distances.replaceChildren(say("Afstand D–E: ", "Distance D–E: "), el("strong", {}, distance(0, 1)), say(" · afstand E–F: ", " · distance E–F: "), el("strong", {}, distance(1, 2)));
  };
  widget("w-mirror", say("Spiegel de kaart. De coördinaten veranderen, de afstanden niet.", "Mirror the map. The coordinates change, the distances do not."),
    map, distances, el("div", { className: "actions" },
      toggle(say("Spiegel links en rechts", "Mirror left and right"), () => { flipX *= -1; }),
      toggle(say("Spiegel boven en onder", "Mirror top and bottom"), () => { flipY *= -1; })));
  update();
}

// ---------- Comparing two parties ----------
{
  const votes = [[1, 1, -1, 1, -1, 0, 1, -1], [1, 1, -1, -1, -1, 1, 0, 0]];
  const result = readout();
  const marks = votes[0].map(() => el("span", { className: "mark", ariaHidden: "true" }));
  const cells = votes.map((row, party) => row.map((_, motion) => el("button", {
    type: "button", onclick: () => { votes[party][motion] = NEXT[votes[party][motion]]; update(); },
  })));
  const update = () => {
    cells.forEach((row, party) => row.forEach((cell, motion) => {
      showSquare(cell, votes[party][motion], `${PARTY} ${NAMES[party]}, ${MOTION.toLowerCase()} ${motion + 1}`);
    }));
    let [counted, equal] = [0, 0];
    marks.forEach((mark, motion) => {
      const [one, two] = [votes[0][motion], votes[1][motion]];
      const [both, same] = [one !== 0 && two !== 0, one !== 0 && one === two];
      counted += both;
      equal += same;
      mark.className = `mark${same ? " equal" : ""}`;
      mark.textContent = same ? "=" : both ? "≠" : "";
    });
    result.replaceChildren(...(counted
      ? [say(`${equal} van de ${counted} hetzelfde = `, `${equal} out of ${counted} the same = `), el("strong", {}, pct(equal / counted))]
      : [say("Er is geen motie waarover beide partijen stemden, dus er valt niets te vergelijken.", "There is no motion both parties voted on, so there is nothing to compare.")]));
  };
  widget("w-compare", say("Klik op een vakje om de stem te veranderen: voor, tegen of niet gestemd.", "Click a square to change the vote: for, against or did not vote."),
    el("div", { className: "compare" }, ...cells.flatMap((row, party) => [el("strong", {}, el("span", {}, `${PARTY} `), NAMES[party]), ...row]), el("span"), ...marks), result);
  update();
}

// ---------- Successors and split-offs ----------
{
  const [EARLIER, OWN] = [300, 200];
  const line = el("div", { className: "timeline" });
  const result = readout();
  const choices = [say("Opvolger", "Successor"), say("Afsplitsing", "Split-off")].map((text, index) =>
    el("button", { type: "button", onclick: () => update(index) }, text));
  const update = (chosen) => {
    choices.forEach((choice, index) => { choice.ariaPressed = String(index === chosen); });
    line.replaceChildren(...(chosen === 0
      ? [el("span", {}, `${say("oude naam", "old name")}: ${EARLIER}`), el("span", {}, `${say("nieuwe naam", "new name")}: ${OWN}`)]
      : [el("span", { className: "missing" }, say("telt niet mee", "not counted")), el("span", {}, `${say("afsplitsing", "split-off")}: ${OWN}`)]));
    result.replaceChildren(say("Stemmen die meetellen: ", "Votes that count: "), el("strong", {}, chosen === 0 ? `${EARLIER} + ${OWN} = ${EARLIER + OWN}` : `${OWN}`));
  };
  widget("w-successor", say("Kies wat voor partij het is.", "Choose what kind of party it is."),
    el("div", { className: "actions" }, el("div", { className: "segmented" }, ...choices)), line, result);
  update(0);
}
