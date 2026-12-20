// Buttons on every alert card and alert page: "I got this too", "Protect your
// family" sharing, and comments. Used by the home page, scam-type pages and
// alert pages. Everything it needs is read from the card's own HTML.
window.ScamActions = (() => {
  const CFG = window.SCAMWATCH_CONFIG || {};
  const COUNTER = "https://abacus.jasoncameron.dev";
  const ns = CFG.counterNamespace;
  const counts = {};
  const queue = [];
  let busy = false;

  const commentsOn = () => Boolean(CFG.giscus && CFG.giscus.repoId && CFG.giscus.categoryId);
  const store = {
    get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
    set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode */ } },
  };

  function info(card) {
    const link = card.querySelector(".title-link");
    const heading = card.querySelector("h1, h2");
    return {
      id: card.dataset.id,
      title: (heading ? heading.textContent : document.title).trim(),
      summary: (card.querySelector(".summary") || {}).textContent?.trim() || "",
      url: link ? link.href : location.href.split("#")[0],
    };
  }

  // ---------- "I got this too" ----------
  function showCount(card, n) {
    const el = card.querySelector(".got-n");
    if (el && n > 0) el.textContent = `· ${n} ${n === 1 ? "person" : "people"}`;
  }

  async function pump() {
    if (busy) return;
    busy = true;
    while (queue.length) {
      const card = queue.shift();
      const id = card.dataset.id;
      if (counts[id] === undefined) {
        try {
          const r = await fetch(`${COUNTER}/get/${ns}/got-${id}`);
          counts[id] = r.ok ? (await r.json()).value : 0;
        } catch {
          counts[id] = 0;
        }
        await new Promise((res) => setTimeout(res, 400)); // stay under the service's rate limit
      }
      showCount(card, counts[id]);
    }
    busy = false;
  }

  const io = "IntersectionObserver" in window
    ? new IntersectionObserver((entries) => {
        for (const en of entries) {
          if (!en.isIntersecting) continue;
          io.unobserve(en.target);
          queue.push(en.target);
        }
        pump();
      })
    : null;

  async function gotThis(card, btn) {
    const id = card.dataset.id;
    btn.disabled = true;
    store.set(`got:${id}`, "1");
    btn.setAttribute("aria-pressed", "true");
    btn.querySelector(".got-label").textContent = "You got this too";
    try {
      const r = await fetch(`${COUNTER}/hit/${ns}/got-${id}`);
      if (r.ok) counts[id] = (await r.json()).value;
    } catch {
      counts[id] = (counts[id] || 0) + 1;
    }
    showCount(card, counts[id]);
    const note = document.createElement("p");
    note.className = "got-note";
    note.innerHTML = `You're not alone. If you lost money or shared personal details, <a href="${document.body.dataset.root || ""}help.html">here's what to do next</a>.`;
    card.querySelector(".actions").after(note);
  }

  // ---------- "Protect your family" sharing ----------
  async function share(card) {
    const p = info(card);
    const text = `Heads up, this scam is going around: ${p.title}. ${p.summary}`.slice(0, 400);
    if (navigator.share) {
      try {
        await navigator.share({ title: p.title, text, url: p.url });
        return;
      } catch (err) {
        if (err.name === "AbortError") return;
      }
    }
    const menu = card.querySelector(".share-menu");
    if (!menu.hidden) { menu.hidden = true; return; }
    const enc = encodeURIComponent;
    const msg = `${text}\n\n${p.url}`;
    menu.innerHTML = `
      <p>Send this alert to someone you care about:</p>
      <a href="sms:?&body=${enc(msg)}">Text message</a>
      <a href="mailto:?subject=${enc("Scam alert: " + p.title)}&body=${enc(msg + "\n\nStay safe!")}">Email</a>
      <a href="https://wa.me/?text=${enc(msg)}" target="_blank" rel="noopener">WhatsApp</a>
      <a href="https://www.facebook.com/sharer/sharer.php?u=${enc(p.url)}" target="_blank" rel="noopener">Facebook</a>
      <a href="https://www.reddit.com/submit?url=${enc(p.url)}&title=${enc(p.title)}" target="_blank" rel="noopener">Reddit</a>
      <button type="button" class="copy">Copy link</button>`;
    menu.hidden = false;
    menu.querySelector(".copy").addEventListener("click", async (ev) => {
      try { await navigator.clipboard.writeText(p.url); ev.target.textContent = "Copied!"; } catch { prompt("Copy this link:", p.url); }
    });
  }

  // ---------- comments (giscus) ----------
  function toggleComments(card, forceOpen) {
    const box = card.querySelector(".comments");
    const btn = card.querySelector('[data-act="comments"]');
    const open = forceOpen || box.hidden;
    document.querySelectorAll(".comments").forEach((c) => { if (c !== box) { c.hidden = true; c.innerHTML = ""; } });
    document.querySelectorAll('[data-act="comments"]').forEach((b) => b.setAttribute("aria-expanded", "false"));
    if (!open) { box.hidden = true; box.innerHTML = ""; return; }
    const p = info(card);
    const g = CFG.giscus;
    const s = document.createElement("script");
    s.src = "https://giscus.app/client.js";
    Object.entries({
      "data-repo": g.repo, "data-repo-id": g.repoId, "data-category": g.category, "data-category-id": g.categoryId,
      "data-mapping": "specific", "data-term": `${p.title} [${p.id}]`, "data-strict": "1",
      "data-reactions-enabled": "1", "data-emit-metadata": "0", "data-input-position": "top",
      "data-theme": "preferred_color_scheme", "data-lang": "en", "data-loading": "lazy",
    }).forEach(([k, v]) => s.setAttribute(k, v));
    s.crossOrigin = "anonymous";
    s.async = true;
    box.innerHTML = "";
    box.appendChild(s);
    box.hidden = false;
    if (btn) btn.setAttribute("aria-expanded", "true");
  }

  // ---------- set up cards ----------
  function decorate(scope = document) {
    scope.querySelectorAll(".post[data-id]").forEach((card) => {
      const id = card.dataset.id;
      const time = card.querySelector(".meta time");
      if (time && !card.querySelector(".new") && Date.now() - new Date(time.dateTime).getTime() < 48 * 3600 * 1000) {
        time.insertAdjacentHTML("beforebegin", '<span class="new">New</span>');
      }
      const got = card.querySelector('[data-act="got"]');
      if (got) {
        if (!ns) got.hidden = true;
        else if (store.get(`got:${id}`)) {
          got.disabled = true;
          got.setAttribute("aria-pressed", "true");
          got.querySelector(".got-label").textContent = "You got this too";
        }
      }
      const cm = card.querySelector('[data-act="comments"]');
      if (cm) cm.hidden = !commentsOn();
      if (ns && io) {
        if (counts[id] !== undefined) showCount(card, counts[id]);
        else io.observe(card);
      }
    });
  }

  document.addEventListener("click", (ev) => {
    const btn = ev.target.closest("[data-act]");
    const card = btn && btn.closest(".post[data-id]");
    if (!card) return;
    if (btn.dataset.act === "got" && ns) gotThis(card, btn);
    if (btn.dataset.act === "share") share(card);
    if (btn.dataset.act === "comments") toggleComments(card);
  });

  decorate();
  return { decorate, toggleComments, commentsOn };
})();
