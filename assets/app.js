(() => {
  const PAGE = 20;
  const CATEGORIES = [
    "Phishing (email & text)",
    "Phone & robocalls",
    "Impersonation",
    "Investment & crypto",
    "Shopping & delivery",
    "Jobs & money-making",
    "Romance & social",
    "Identity theft & data breaches",
    "Other",
  ];

  const $ = (id) => document.getElementById(id);
  const els = { search: $("search"), sort: $("sort"), chips: $("chips"), feed: $("feed"), count: $("count"), more: $("more"), updated: $("updated") };

  let posts = [];
  let shown = PAGE;
  const params = new URLSearchParams(location.hash.slice(1));
  const state = { q: params.get("q") || "", cat: params.get("cat") || "All", sort: params.get("sort") || "newest" };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const terms = () => state.q.toLowerCase().split(/\s+/).filter(Boolean);
  const highlight = (text) => {
    let out = esc(text);
    for (const t of terms()) {
      const re = new RegExp(`(${t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})`, "gi");
      out = out.replace(re, "<mark>$1</mark>");
    }
    return out;
  };
  const fmtDate = (iso) => new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  const isNew = (iso) => Date.now() - new Date(iso).getTime() < 48 * 3600 * 1000;

  function haystack(p) {
    return [p.title, p.summary, p.category, p.source, ...(p.red_flags || []), ...(p.what_to_do || [])].join(" ").toLowerCase();
  }

  function filtered() {
    const t = terms();
    const list = posts.filter((p) => (state.cat === "All" || p.category === state.cat) && t.every((w) => p._hay.includes(w)));
    list.sort((a, b) => (state.sort === "oldest" ? a.published.localeCompare(b.published) : b.published.localeCompare(a.published)));
    return list;
  }

  function renderChips() {
    const counts = { All: posts.length };
    for (const p of posts) counts[p.category] = (counts[p.category] || 0) + 1;
    const cats = ["All", ...CATEGORIES.filter((c) => counts[c])];
    els.chips.innerHTML = cats
      .map((c) => `<button class="chip" type="button" data-cat="${esc(c)}" aria-pressed="${c === state.cat}">${esc(c)}<span class="n">${counts[c] || 0}</span></button>`)
      .join("");
  }

  function list(title, items) {
    if (!items || !items.length) return "";
    return `<div><h3>${title}</h3><ul>${items.map((i) => `<li>${highlight(i)}</li>`).join("")}</ul></div>`;
  }

  function renderFeed() {
    const list_ = filtered();
    els.count.textContent = posts.length
      ? `${list_.length} alert${list_.length === 1 ? "" : "s"}${state.cat !== "All" ? ` in ${state.cat}` : ""}${state.q ? ` matching "${state.q}"` : ""}`
      : "";
    if (!list_.length) {
      els.feed.innerHTML = `<li class="empty">${posts.length ? "No alerts match. Try a different word or category." : "No alerts yet. Check back soon."}</li>`;
      els.more.hidden = true;
      return;
    }
    els.feed.innerHTML = list_
      .slice(0, shown)
      .map((p) => {
        const extra = list("Red flags", p.red_flags) + list("What to do", p.what_to_do);
        return `<li class="post">
          <div class="meta">
            <span class="tag">${esc(p.category)}</span>
            ${isNew(p.published) ? '<span class="new">New</span>' : ""}
            <time datetime="${esc(p.published)}">${fmtDate(p.published)}</time>
            <span>${esc(p.source)}</span>
          </div>
          <h2>${highlight(p.title)}</h2>
          <p class="summary">${highlight(p.summary)}</p>
          ${extra ? `<details${state.q ? " open" : ""}><summary>How to spot it and what to do</summary><div class="cols">${extra}</div></details>` : ""}
          <a class="source-link" href="${esc(p.source_url)}" target="_blank" rel="noopener">Read the original alert from ${esc(p.source)} &rarr;</a>
        </li>`;
      })
      .join("");
    els.more.hidden = list_.length <= shown;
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
  els.chips.addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn) return;
    state.cat = btn.dataset.cat;
    shown = PAGE;
    sync();
  });
  els.more.addEventListener("click", () => { shown += PAGE; renderFeed(); });

  els.search.value = state.q;
  els.sort.value = state.sort;

  Promise.all([
    fetch("data/posts.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : [])),
    fetch("data/status.json", { cache: "no-cache" }).then((r) => (r.ok ? r.json() : null)).catch(() => null),
  ])
    .then(([data, status]) => {
      posts = data.map((p) => ({ ...p, _hay: haystack(p) }));
      if (status && status.last_run) {
        els.updated.textContent = `Last checked ${new Date(status.last_run).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" })}`;
      }
      sync();
    })
    .catch(() => {
      els.feed.innerHTML = '<li class="empty">Alerts could not be loaded. Please refresh the page.</li>';
    });
})();
