(() => {
  const list = document.getElementById("stories");
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmt = (iso) => new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
  fetch("data/stories.json", { cache: "no-cache" })
    .then((r) => (r.ok ? r.json() : []))
    .then((stories) => {
      if (!stories.length) {
        list.innerHTML = '<li class="empty">No stories yet. Yours could be the first to help someone.</li>';
        return;
      }
      list.innerHTML = stories
        .map((s) => `<li class="post story">
          <div class="meta">${s.type ? `<span class="tag">${esc(s.type)}</span>` : ""}<time datetime="${esc(s.date)}">${fmt(s.date)}</time><span>${esc(s.name)}</span></div>
          ${s.title ? `<h2>${esc(s.title)}</h2>` : ""}
          ${s.story.split(/\n+/).map((p) => `<p>${esc(p)}</p>`).join("")}
        </li>`)
        .join("");
    })
    .catch(() => { list.innerHTML = '<li class="empty">Stories could not be loaded. Please refresh the page.</li>'; });
})();
