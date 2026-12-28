const PAGE_SIZE = 50;
const params = new URLSearchParams(location.search);
const search = document.getElementById("motion-search");
const statusButtons = [...document.querySelectorAll("#status-filter button")];
const list = document.getElementById("motions");
const count = document.getElementById("count");
const moreBox = document.getElementById("more-box");
let status = params.get("status") || "";
const sortSelect = document.getElementById("sort");
sortSelect.value = /^-?pc[1-3]$/.test(params.get("sort") || "") ? params.get("sort") : "";
search.value = params.get("search") || "";
let offset = 0;
let request = 0;  // ignore responses of superseded searches

function setStatus(value) {
  status = value;
  statusButtons.forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.status === value)));
}

// Keep the filters in the URL, so a search can be shared and survives
// going back from a motion.
function syncUrl() {
  const url = new URL(location.href);
  for (const [key, value] of [["search", search.value.trim()], ["status", status], ["sort", sortSelect.value]]) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  history.replaceState(null, "", url);
}

function axisChips(axes) {
  return el("span", { className: "axis-chips" }, ...axes.map((axis) => {
    const mini = el("span", { className: "mini" }, el("span"));
    mini.firstChild.style.width = cssPct(axis.stronger_than ?? 0);
    return el("span", {
      className: `axis-chip${sortSelect.value.replace("-", "") === `pc${axis.number}` ? " sorted" : ""}`,
      title: t("PC{number}: weight {weight}, stronger than {share} of motions", {
        number: axis.number, weight: number(axis.loading, 3), share: pct(axis.stronger_than ?? 0),
      }),
    }, `PC${axis.number}`, el("b", {}, number(axis.loading, 3)), mini);
  }));
}

async function load(reset) {
  if (reset) {
    offset = 0;
    list.replaceChildren();
    syncUrl();
  }
  const current = ++request;
  const query = new URLSearchParams({ limit: PAGE_SIZE, offset, axes: 1 });
  if (search.value.trim()) query.set("search", search.value.trim());
  if (status) query.set("status", status);
  if (sortSelect.value) query.set("sort", sortSelect.value);
  try {
    const data = await fetchJson(`/api/v1/items/?${query}`);
    if (current !== request) return;
    const words = search.value.trim();
    count.textContent = words
      ? tn(data.count, "{count} motion matching “{query}”", "{count} motions matching “{query}”", { query: words })
      : tn(data.count, "{count} motion", "{count} motions");
    for (const motion of data.results) {
      list.append(el("li", {}, el("a", { className: "row-link", href: `/motion/${motion.id}/` },
        el("div", { className: "title" }, motion.title),
        el("div", { className: "row-meta" },
          el("span", {}, formatDate(motion.vote_date)),
          statusBadge(motion.status),
          axisChips(motion.axes || [])),
      )));
    }
    if (!data.count) list.append(el("li", { className: "empty-state" }, t("No motions found. Try a different search term.")));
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
  debounce = setTimeout(() => load(true), 300);
});
statusButtons.forEach((button) =>
  button.addEventListener("click", () => {
    setStatus(button.dataset.status);
    load(true);
  })
);
sortSelect.addEventListener("change", () => load(true));
document.getElementById("more").addEventListener("click", () => load(false));
setStatus(status);
load(true);
