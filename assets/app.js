// Home page: search, category filters and sorting over data/feed.json.
// The cards themselves are built once by scripts/build_site.py, so this file
// only decides which cards to show. Buttons on the cards live in actions.js.
(() => {
  const PAGE = 20;
  const $ = (id) => document.getElementById(id);
  const els = { search: $("search"), sort: $("sort"), chips: $("chips"), feed: $("feed"), count: $("count"), more: $("more") };

  let data = { categories: [], posts: [] };
  let shown = PAGE;
  const params = new URLSearchParams(location.hash.slice(1) || location.search);
  const state = { q: params.get("q") || "", cat: params.get("cat") || "All", sort: params.get("sort") || "newest" };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const terms = () => state.q.toLowerCase().split(/\s+/).filter(Boolean);

  function filtered() {
    const t = terms();
    const list = data.posts.filter((p) => (state.cat === "All" || p.category === state.cat) && t.every((w) => p.hay.includes(w)));
    list.sort((a, b) => (state.sort === "oldest" ? a.published.localeCompare(b.published) : b.published.localeCompare(a.published)));
    return list;
  }

  function highlight(root) {
    const t = terms();
    if (!t.length) return;
    const src = `(${t.map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`;
    const re = new RegExp(src, "gi");
    const has = new RegExp(src, "i");
    root.querySelectorAll(".title-link, .summary, details li").forEach((el) => {
      const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
      const nodes = [];
      while (walker.nextNode()) nodes.push(walker.currentNode);
      for (const node of nodes) {
        if (!has.test(node.nodeValue)) continue;
        const span = document.createElement("span");
        span.innerHTML = esc(node.nodeValue).replace(re, "<mark>$1</mark>");
        node.replaceWith(...span.childNodes);
      }
    });
    root.querySelectorAll("details").forEach((d) => { d.open = true; });
  }

  function renderChips() {
    const cats = [{ name: "All", count: data.posts.length }, ...data.categories.filter((c) => c.count)];
    els.chips.innerHTML = cats
      .map((c) => `<button class="chip" type="button" data-cat="${esc(c.name)}" aria-pressed="${c.name === state.cat}">${esc(c.name)}<span class="n">${c.count}</span></button>`)
      .join("");
  }

  function renderFeed() {
    const list = filtered();
    els.count.textContent = data.posts.length
      ? `${list.length} alert${list.length === 1 ? "" : "s"}${state.cat !== "All" ? ` in ${state.cat}` : ""}${state.q ? ` matching "${state.q}"` : ""}`
      : "";
    if (!list.length) {
      els.feed.innerHTML = `<li class="empty">${data.posts.length ? "No alerts match. Try a different word or category." : "No alerts yet. Check back soon."}</li>`;
      els.more.hidden = true;
      return;
    }
    els.feed.innerHTML = list.slice(0, shown).map((p) => p.html).join("");
    els.more.hidden = list.length <= shown;
    highlight(els.feed);
    window.ScamActions.decorate(els.feed);
  }

  function sync() {
    const h = new URLSearchParams();
    if (state.q) h.set("q", state.q);
    if (state.cat !== "All") h.set("cat", state.cat);
    if (state.sort !== "newest") h.set("sort", state.sort);
    history.replaceState(null, "", h.toString() ? `#${h}` : location.pathname);
    renderChips();
    renderFeed();
  }

  let timer;
  els.search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = els.search.value.trim(); shown = PAGE; sync(); }, 150);
  });
  els.sort.addEventListener("change", () => { state.sort = els.sort.value; shown = PAGE; sync(); });
  els.chips.addEventListener("click", (ev) => {
    const btn = ev.target.closest(".chip");
    if (!btn) return;
    state.cat = btn.dataset.cat;
    shown = PAGE;
    sync();
  });
  els.more.addEventListener("click", () => { shown += PAGE; renderFeed(); });

  els.search.value = state.q;
  els.sort.value = state.sort;

  fetch("data/feed.json", { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : Promise.reject()))
    .then((d) => {
      data = d;
      // Old shared links looked like #post=<id>; send them to the alert's own page.
      const old = params.get("post");
      const hit = old && data.posts.find((p) => p.id === old);
      if (hit) { location.replace(hit.path); return; }
      sync();
    })
    .catch(() => { /* the cards built into the page still work */ });
})();
