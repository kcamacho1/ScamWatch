(() => {
  const PAGE = 20;
  const CFG = window.SCAMWATCH_CONFIG || {};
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
  const els = { search: $("search"), sort: $("sort"), chips: $("chips"), feed: $("feed"), count: $("count"), more: $("more"), updated: $("updated"), single: $("single") };

  let posts = [];
  let shown = PAGE;
  const params = new URLSearchParams(location.hash.slice(1));
  const state = { q: params.get("q") || "", cat: params.get("cat") || "All", sort: params.get("sort") || "newest", post: params.get("post") || "" };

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
  const postUrl = (p) => `${location.origin}${location.pathname}#post=${p.id}`;

  function haystack(p) {
    return [p.title, p.summary, p.category, p.source, ...(p.red_flags || []), ...(p.what_to_do || [])].join(" ").toLowerCase();
  }

  function filtered() {
    if (state.post) return posts.filter((p) => p.id === state.post);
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

  const commentsOn = () => Boolean(CFG.giscus && CFG.giscus.repoId && CFG.giscus.categoryId);

  function postHtml(p) {
    const extra = list("Red flags", p.red_flags) + list("What to do", p.what_to_do);
    const got = localStorage.getItem(`got:${p.id}`);
    return `<li class="post" data-id="${esc(p.id)}">
      <div class="meta">
        <span class="tag">${esc(p.category)}</span>
        ${isNew(p.published) ? '<span class="new">New</span>' : ""}
        <time datetime="${esc(p.published)}">${fmtDate(p.published)}</time>
        <span>${esc(p.source)}</span>
      </div>
      <h2><a href="#post=${esc(p.id)}" class="title-link">${highlight(p.title)}</a></h2>
      <p class="summary">${highlight(p.summary)}</p>
      ${extra ? `<details${state.q || state.post ? " open" : ""}><summary>How to spot it and what to do</summary><div class="cols">${extra}</div></details>` : ""}
      <a class="source-link" href="${esc(p.source_url)}" target="_blank" rel="noopener">Read the original alert from ${esc(p.source)} &rarr;</a>
      <div class="actions">
        <button type="button" class="act got" data-act="got" aria-pressed="${got ? "true" : "false"}" ${got ? "disabled" : ""}>
          <span aria-hidden="true">✋</span> ${got ? "You got this too" : "I got this too"} <span class="got-n" aria-live="polite"></span>
        </button>
        <button type="button" class="act" data-act="share"><span aria-hidden="true">👪</span> Protect your family</button>
        ${commentsOn() ? '<button type="button" class="act" data-act="comments" aria-expanded="false"><span aria-hidden="true">💬</span> Comments</button>' : ""}
        <a class="act help-link" href="help.html">Were you scammed? Get help</a>
      </div>
      <div class="share-menu" hidden></div>
      <div class="comments" hidden></div>
    </li>`;
  }

  function renderFeed() {
    const list_ = filtered();
    els.single.hidden = !state.post;
    if (state.post) {
      els.count.textContent = "";
    } else {
      els.count.textContent = posts.length
        ? `${list_.length} alert${list_.length === 1 ? "" : "s"}${state.cat !== "All" ? ` in ${state.cat}` : ""}${state.q ? ` matching "${state.q}"` : ""}`
        : "";
    }
    if (!list_.length) {
      els.feed.innerHTML = `<li class="empty">${posts.length ? (state.post ? "That alert is no longer listed." : "No alerts match. Try a different word or category.") : "No alerts yet. Check back soon."}</li>`;
      els.more.hidden = true;
      return;
    }
    els.feed.innerHTML = list_.slice(0, shown).map(postHtml).join("");
    els.more.hidden = Boolean(state.post) || list_.length <= shown;
    observeCounts();
    if (state.post && commentsOn()) {
      const li = els.feed.querySelector(".post");
      if (li) toggleComments(li, true);
    }
  }

  function sync() {
    const h = new URLSearchParams();
    if (state.post) h.set("post", state.post);
    else {
      if (state.q) h.set("q", state.q);
      if (state.cat !== "All") h.set("cat", state.cat);
      if (state.sort !== "newest") h.set("sort", state.sort);
    }
    history.replaceState(null, "", h.toString() ? `#${h}` : location.pathname);
    renderChips();
    renderFeed();
  }

  // ---------- "I got this too" counter ----------
  const COUNTER = "https://abacus.jasoncameron.dev";
  const ns = CFG.counterNamespace;
  const counts = {};
  const queue = [];
  let busy = false;

  function showCount(li, n) {
    const el = li.querySelector(".got-n");
    if (el && n > 0) el.textContent = `· ${n} ${n === 1 ? "person" : "people"}`;
  }

  async function pump() {
    if (busy) return;
    busy = true;
    while (queue.length) {
      const li = queue.shift();
      const id = li.dataset.id;
      if (counts[id] === undefined) {
        try {
          const r = await fetch(`${COUNTER}/get/${ns}/got-${id}`);
          counts[id] = r.ok ? (await r.json()).value : 0;
        } catch {
          counts[id] = 0;
        }
        await new Promise((res) => setTimeout(res, 400)); // stay well under the service's rate limit
      }
      showCount(li, counts[id]);
    }
    busy = false;
  }

  const io = "IntersectionObserver" in window
    ? new IntersectionObserver((entries) => {
        for (const e of entries) {
          if (!e.isIntersecting) continue;
          io.unobserve(e.target);
          queue.push(e.target);
        }
        pump();
      })
    : null;

  function observeCounts() {
    if (!ns || !io) return;
    els.feed.querySelectorAll(".post").forEach((li) => {
      if (counts[li.dataset.id] !== undefined) showCount(li, counts[li.dataset.id]);
      else io.observe(li);
    });
  }

  async function gotThis(li, btn) {
    const id = li.dataset.id;
    btn.disabled = true;
    localStorage.setItem(`got:${id}`, "1");
    btn.setAttribute("aria-pressed", "true");
    btn.firstElementChild.nextSibling.textContent = " You got this too ";
    try {
      const r = await fetch(`${COUNTER}/hit/${ns}/got-${id}`);
      if (r.ok) counts[id] = (await r.json()).value;
    } catch {
      counts[id] = (counts[id] || 0) + 1;
    }
    showCount(li, counts[id]);
    const note = document.createElement("p");
    note.className = "got-note";
    note.innerHTML = 'You\'re not alone. If you lost money or shared personal details, <a href="help.html">here\'s what to do next</a>.';
    li.querySelector(".actions").after(note);
  }

  // ---------- "Protect your family" sharing ----------
  function shareText(p) {
    return `Heads up, this scam is going around: ${p.title}. ${p.summary}`.slice(0, 400);
  }

  async function share(li, p) {
    const url = postUrl(p);
    const text = shareText(p);
    if (navigator.share) {
      try {
        await navigator.share({ title: p.title, text, url });
        return;
      } catch (e) {
        if (e.name === "AbortError") return;
      }
    }
    const menu = li.querySelector(".share-menu");
    if (!menu.hidden) { menu.hidden = true; return; }
    const enc = encodeURIComponent;
    const msg = `${text}\n\n${url}`;
    menu.innerHTML = `
      <p>Send this alert to someone you care about:</p>
      <a href="sms:?&body=${enc(msg)}">Text message</a>
      <a href="mailto:?subject=${enc("Scam alert: " + p.title)}&body=${enc(msg + "\n\nStay safe!")}">Email</a>
      <a href="https://wa.me/?text=${enc(msg)}" target="_blank" rel="noopener">WhatsApp</a>
      <a href="https://www.facebook.com/sharer/sharer.php?u=${enc(url)}" target="_blank" rel="noopener">Facebook</a>
      <button type="button" class="copy">Copy link</button>`;
    menu.hidden = false;
    menu.querySelector(".copy").addEventListener("click", async (e) => {
      try { await navigator.clipboard.writeText(url); e.target.textContent = "Copied!"; } catch { prompt("Copy this link:", url); }
    });
  }

  // ---------- Giscus comments ----------
  function toggleComments(li, forceOpen) {
    const box = li.querySelector(".comments");
    const btn = li.querySelector('[data-act="comments"]');
    const open = forceOpen || box.hidden;
    document.querySelectorAll(".comments").forEach((c) => {
      if (c !== box) { c.hidden = true; c.innerHTML = ""; }
    });
    document.querySelectorAll('[data-act="comments"]').forEach((b) => b.setAttribute("aria-expanded", "false"));
    if (!open) { box.hidden = true; box.innerHTML = ""; return; }
    const p = posts.find((x) => x.id === li.dataset.id);
    const g = CFG.giscus;
    const s = document.createElement("script");
    s.src = "https://giscus.app/client.js";
    Object.entries({
      "data-repo": g.repo,
      "data-repo-id": g.repoId,
      "data-category": g.category,
      "data-category-id": g.categoryId,
      "data-mapping": "specific",
      "data-term": `${p.title} [${p.id}]`,
      "data-strict": "1",
      "data-reactions-enabled": "1",
      "data-emit-metadata": "0",
      "data-input-position": "top",
      "data-theme": "preferred_color_scheme",
      "data-lang": "en",
      "data-loading": "lazy",
    }).forEach(([k, v]) => s.setAttribute(k, v));
    s.crossOrigin = "anonymous";
    s.async = true;
    box.innerHTML = "";
    box.appendChild(s);
    box.hidden = false;
    if (btn) btn.setAttribute("aria-expanded", "true");
  }

  // ---------- events ----------
  let timer;
  els.search.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => { state.q = els.search.value.trim(); state.post = ""; shown = PAGE; sync(); }, 150);
  });
  els.sort.addEventListener("change", () => { state.sort = els.sort.value; shown = PAGE; sync(); });
  els.chips.addEventListener("click", (e) => {
    const btn = e.target.closest(".chip");
    if (!btn) return;
    state.cat = btn.dataset.cat;
    state.post = "";
    shown = PAGE;
    sync();
  });
  els.more.addEventListener("click", () => { shown += PAGE; renderFeed(); });
  els.single.querySelector("a").addEventListener("click", (e) => {
    e.preventDefault();
    state.post = "";
    sync();
  });
  els.feed.addEventListener("click", (e) => {
    const li = e.target.closest(".post");
    if (!li) return;
    if (e.target.closest(".title-link")) {
      e.preventDefault();
      state.post = li.dataset.id;
      sync();
      window.scrollTo({ top: 0 });
      return;
    }
    const btn = e.target.closest("[data-act]");
    if (!btn) return;
    const p = posts.find((x) => x.id === li.dataset.id);
    if (btn.dataset.act === "got" && ns) gotThis(li, btn);
    if (btn.dataset.act === "share") share(li, p);
    if (btn.dataset.act === "comments") toggleComments(li);
  });
  window.addEventListener("hashchange", () => {
    const h = new URLSearchParams(location.hash.slice(1));
    if (h.get("post") && h.get("post") !== state.post) { state.post = h.get("post"); sync(); }
  });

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
