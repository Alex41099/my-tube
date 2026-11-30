(() => {
  const listEl = document.getElementById("list");
  const filtersEl = document.getElementById("filters");
  const metaEl = document.getElementById("meta");
  const statusEl = document.getElementById("status");
  const overlay = document.getElementById("player-overlay");
  const frame = document.getElementById("player-frame");
  const closeBtn = document.getElementById("player-close");

  const state = {
    feed: null,
    activeTags: new Set(),
  };

  const EMBED = (id) => `https://www.youtube-nocookie.com/embed/${encodeURIComponent(id)}?rel=0&modestbranding=1&playsinline=1&hl=ru&cc_lang_pref=ru`;

  function fmtDate(iso) {
    try {
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return "";
      return d.toLocaleDateString("ru-RU", { year: "numeric", month: "short", day: "numeric" });
    } catch { return ""; }
  }

  function renderFilters() {
    filtersEl.innerHTML = "";
    const tagMap = state.feed?.tags || {};
    const keys = Object.keys(tagMap);
    if (keys.length === 0) return;
    for (const key of keys) {
      const btn = document.createElement("button");
      btn.className = "tag";
      btn.type = "button";
      btn.textContent = tagMap[key] || key;
      btn.dataset.tag = key;
      btn.setAttribute("aria-pressed", String(state.activeTags.has(key)));
      btn.addEventListener("click", () => {
        if (state.activeTags.has(key)) state.activeTags.delete(key);
        else state.activeTags.add(key);
        btn.setAttribute("aria-pressed", String(state.activeTags.has(key)));
        renderList();
      });
      filtersEl.appendChild(btn);
    }
  }

  function renderList() {
    listEl.innerHTML = "";
    const videos = state.feed?.videos || [];
    const filtered = videos.filter((v) => {
      if (state.activeTags.size === 0) return true;
      return (v.tags || []).some((t) => state.activeTags.has(t));
    });

    if (filtered.length === 0) {
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = videos.length === 0
        ? "Пока нет роликов. Добавь каналы в channels.yaml и дождись сборки."
        : "По выбранным тегам ничего не найдено.";
      listEl.appendChild(empty);
      return;
    }

    for (const v of filtered) {
      const card = document.createElement("article");
      card.className = v.is_short ? "card card--short" : "card";
      card.addEventListener("click", () => openPlayer(v.video_id, !!v.is_short));

      const img = document.createElement("img");
      img.className = "thumb";
      img.loading = "lazy";
      img.alt = "";
      img.src = v.thumbnail;

      const body = document.createElement("div");
      body.className = "body";

      const title = document.createElement("h2");
      title.className = "title";
      title.textContent = v.title;

      const sub = document.createElement("div");
      sub.className = "sub";
      const ch = document.createElement("span");
      ch.textContent = v.channel_name || "";
      const date = document.createElement("span");
      date.textContent = fmtDate(v.published);
      sub.append(ch, date);

      body.append(title, sub);
      card.append(img, body);
      listEl.appendChild(card);
    }
  }

  function openPlayer(videoId, isShort) {
    frame.innerHTML = "";
    const iframe = document.createElement("iframe");
    iframe.src = EMBED(videoId);
    iframe.allow = "accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture";
    iframe.allowFullscreen = true;
    frame.appendChild(iframe);
    overlay.classList.toggle("player-overlay--short", !!isShort);
    overlay.hidden = false;
    document.body.style.overflow = "hidden";
  }

  function closePlayer() {
    overlay.hidden = true;
    frame.innerHTML = "";
    document.body.style.overflow = "";
  }

  closeBtn.addEventListener("click", closePlayer);
  overlay.addEventListener("click", (e) => { if (e.target === overlay) closePlayer(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closePlayer(); });

  function setStatus(text) { statusEl.textContent = text; }

  async function load() {
    try {
      const resp = await fetch("feed.json", { cache: "no-store" });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      state.feed = await resp.json();
    } catch (e) {
      listEl.innerHTML = "";
      const empty = document.createElement("div");
      empty.className = "empty";
      empty.textContent = "Не удалось загрузить feed.json. Запусти сборку.";
      listEl.appendChild(empty);
      setStatus("");
      return;
    }

    metaEl.textContent = state.feed.generated_at
      ? `обновлено: ${fmtDate(state.feed.generated_at)}`
      : "";
    setStatus(`${state.feed.videos?.length || 0} видео`);
    renderFilters();
    renderList();
  }

  load();
})();
