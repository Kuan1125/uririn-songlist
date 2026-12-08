/* 直播歌單：左邊播放器、右邊清單、底部播放列 */
{
  /* ---------- 小工具 ---------- */
  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtTime = (sec) => {
    sec = Math.max(0, sec | 0);
    const h = Math.floor(sec / 3600), m = Math.floor((sec % 3600) / 60), s = sec % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(s).padStart(2, "0");
  };
  const parseTime = (t) => {
    const parts = String(t).trim().replace(/：/g, ":").split(":").map((x) => x.trim());
    if (!parts.length || parts.some((x) => !/^\d+$/.test(x)) || parts.length > 3) return NaN;
    return parts.reduce((a, x) => a * 60 + +x, 0);
  };
  const ytId = (url) => {
    try {
      const u = new URL(url);
      if (u.hostname.includes("youtu.be")) return u.pathname.slice(1);
      if (u.searchParams.get("v")) return u.searchParams.get("v");
      const m = u.pathname.match(/\/(?:live|embed|shorts)\/([\w-]{11})/);
      return m ? m[1] : "";
    } catch { return ""; }
  };

  // 搜尋用：全形半形、大小寫、繁簡、片假名平假名都當成一樣
  const ZH = new Map();
  if (typeof ZH_T === "string") for (let i = 0; i < ZH_T.length; i++) ZH.set(ZH_T[i], ZH_S[i]);
  const norm = (s) => {
    let out = "";
    for (const ch of String(s ?? "").normalize("NFKC").toLowerCase()) {
      const c = ch.codePointAt(0);
      out += c >= 0x30a1 && c <= 0x30f6 ? String.fromCodePoint(c - 0x60) : ZH.get(ch) || ch;
    }
    return out.replace(/\s+/g, "");
  };
  const matchQ = (q, ...parts) => !q || norm(parts.join(" ")).includes(q);

  const PAGE = 120;
  const TABS = { songs: "歌曲", clips: "精華片段", covers: "翻唱・原創", streams: "直播紀錄", stats: "統計" };
  let CFG = {}, STREAMS = {}, SONGS = [], CLIPS = [], COVERS = [], LANGS = [], HIDDEN = new Set(), SAMPLE = false;
  const byKey = new Map();
  const st = { tab: "songs", q: "", lang: "", sort: "new", ctag: "", kind: "", year: "", month: "", tag: "", ch: "", fav: "", limit: PAGE };
  const openStreams = new Set();
  let queue = [], qi = -1, current = null;
  const opt = { auto: true, shuffle: false };
  let EDITABLE = false;
  let COLLABS = { pending: [], queue: [] }, collabOpen = true, collabMsg = "", collabBusy = false;
  let editing = null; // { type, key } 目前打開的編輯框
  let editTags = new Set(), editMsg = "", delArmed = false, draft = {};

  const isHidden = (s) => (s?.tags || []).some((t) => HIDDEN.has(t));
  const keyOf = (it) => it.kind + ":" + it.id;
  const store = {
    get(k, d) { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} },
  };
  const FAV = new Set(store.get("sl-fav", []));

  /* ---------- 讀取資料 ---------- */
  async function load() {
    const get = (f, fallback) => fetch(f, { cache: "no-cache" })
      .then((r) => { if (!r.ok) throw new Error(f + " " + r.status); return r.json(); })
      .catch((e) => { if (fallback !== undefined) return fallback; throw e; });
    // 資料在 data/；還沒抓過資料時用 assets/sample/ 的範例
    let base = "data/";
    const sdata = await get("data/streams.json").catch(() => { base = "assets/sample/"; return get("assets/sample/streams.json"); });
    SAMPLE = base === "assets/sample/";
    const [cfg, gdata, hdata, cdata, coll] = await Promise.all([
      get("config.json", {}), get(base + "songs.json", { songs: {} }),
      get(base + "highlights.json", { highlights: [] }), get(base + "covers.json", { covers: [] }),
      SAMPLE ? {} : get("data/collabs.json", {})]);
    COLLABS = { pending: coll.pending || [], queue: coll.queue || [] };
    CFG = cfg;
    STREAMS = sdata.streams || {};
    HIDDEN = new Set(cfg.hiddenSongTags || ["會限"]);
    for (const [lang, list] of Object.entries(gdata.songs || {}))
      for (const s of list) {
        const stream = STREAMS[s.streamId];
        if (stream && isHidden(stream)) continue;
        SONGS.push({ ...s, lang, kind: "song", stream });
      }
    for (const h of hdata.highlights || []) {
      const stream = STREAMS[h.streamId];
      if (!stream || isHidden(stream)) continue;
      CLIPS.push({ ...h, kind: "hl", name: h.text, artist: "", stream });
    }
    for (const c of cdata.covers || []) COVERS.push(coverItem(c));
    reindex();
    EDITABLE = await fetch("api/info", { cache: "no-store" }).then((r) => r.ok && r.json()).then((j) => !!j?.editable).catch(() => false);
  }
  function coverItem(c) {
    return { ...c, kind2: c.kind || "翻唱", kind: "cover", streamId: c.id, timeSeconds: 0,
      stream: { date: c.date, title: c.title, url: c.url, sample: c.sample } };
  }
  function reindex() {
    byKey.clear();
    for (const it of [...SONGS, ...CLIPS, ...COVERS]) byKey.set(keyOf(it), it);
    LANGS = [...new Set(SONGS.map((s) => s.lang))];
  }

  /* ---------- 網址狀態 ---------- */
  const URL_KEYS = ["tab", "q", "lang", "sort", "ctag", "kind", "year", "month", "tag", "ch", "fav"];
  function readURL() {
    const p = new URLSearchParams(location.search);
    for (const k of URL_KEYS) st[k] = p.get(k) || "";
    if (!TABS[st.tab]) st.tab = "songs";
    st.sort ||= "new";
    st.limit = PAGE;
    $("q").value = st.q;
    return p.get("play");
  }
  function writeURL() {
    const p = new URLSearchParams();
    const keep = { songs: ["q", "lang", "sort", "fav"], clips: ["q", "ctag", "fav"], covers: ["q", "kind", "fav"],
      streams: ["q", "year", "month", "tag", "ch"], stats: [] }[st.tab];
    if (st.tab !== "songs") p.set("tab", st.tab);
    for (const k of keep) if (st[k] && !(k === "sort" && st[k] === "new")) p.set(k, st[k]);
    const qs = p.toString();
    history.replaceState(null, "", qs ? "?" + qs : location.pathname);
  }
  const shareURL = (it) => location.origin + location.pathname + "?play=" + encodeURIComponent(keyOf(it));

  /* ---------- 清單資料 ---------- */
  const favOK = (it) => !st.fav || FAV.has(keyOf(it));
  const dKey = (s) => (s.stream?.date || "") + (s.streamId || "");
  function songList() {
    const q = norm(st.q.trim());
    const list = SONGS.filter((s) => favOK(s) && (!st.lang || s.lang === st.lang) && matchQ(q, s.name, s.artist, s.stream?.title, ...(s.tags || [])));
    if (st.sort === "name") list.sort((a, b) => a.name.localeCompare(b.name, "zh-Hant") || dKey(b).localeCompare(dKey(a)));
    else if (st.sort === "old") list.sort((a, b) => dKey(a).localeCompare(dKey(b)) || a.timeSeconds - b.timeSeconds);
    else list.sort((a, b) => dKey(b).localeCompare(dKey(a)) || a.timeSeconds - b.timeSeconds);
    return list;
  }
  function clipList() {
    const q = norm(st.q.trim());
    return CLIPS.filter((c) => favOK(c) && (!st.ctag || (c.stream.tags || []).includes(st.ctag)) && matchQ(q, c.text, c.stream.title))
      .sort((a, b) => dKey(b).localeCompare(dKey(a)) || a.timeSeconds - b.timeSeconds);
  }
  function coverList() {
    const q = norm(st.q.trim());
    return COVERS.filter((c) => favOK(c) && (!st.kind || c.kind2 === st.kind) && matchQ(q, c.name, c.title, c.artist))
      .sort((a, b) => (b.date || "0").localeCompare(a.date || "0"));
  }
  function streamList() {
    const q = norm(st.q.trim());
    return Object.values(STREAMS).sort((a, b) => (b.date + b.id).localeCompare(a.date + a.id))
      .filter((s) => (!st.year || String(s.year) === st.year) && (!st.month || s.date.slice(5, 7) === st.month) &&
        (!st.tag || (s.tags || []).includes(st.tag)) && (!st.ch || s.channel === st.ch) &&
        (!q || matchQ(q, s.title, ...(s.guests || []), ...(s.tags || [])) || (!isHidden(s) && timeline(s.id).some((x) => matchQ(q, x.name, x.artist)))));
  }
  const timeline = (streamId) => [...SONGS, ...CLIPS].filter((x) => x.streamId === streamId).sort((a, b) => a.timeSeconds - b.timeSeconds);
  const currentItems = () => ({ songs: songList, clips: clipList, covers: coverList, streams: streamList, stats: () => [] }[st.tab]());

  /* ---------- 畫面：篩選列 ---------- */
  const chip = (group, label, val, on, n) =>
    `<button class="chip" data-f="${group}" data-v="${esc(val)}" aria-pressed="${on}">${esc(label)}${n != null ? `<span class="n">${n}</span>` : ""}</button>`;
  const favChip = () => chip("fav", "♥ 收藏", st.fav ? "" : "1", !!st.fav);
  function renderFilters() {
    let html = "";
    if (st.tab === "songs") {
      const counts = {};
      for (const s of SONGS) counts[s.lang] = (counts[s.lang] || 0) + 1;
      html = `<div class="chips">${chip("lang", "全部", "", !st.lang, SONGS.length)}${LANGS.map((l) => chip("lang", l, l, st.lang === l, counts[l])).join("")}${favChip()}
        <select id="sortSel" aria-label="排序"><option value="new">最新直播</option><option value="old">最舊直播</option><option value="name">依歌名</option></select></div>`;
    } else if (st.tab === "clips") {
      const tags = [...new Set(CLIPS.flatMap((c) => c.stream.tags || []))];
      html = `<div class="chips">${chip("ctag", "全部類型", "", !st.ctag)}${tags.map((t) => chip("ctag", t, t, st.ctag === t)).join("")}${favChip()}</div>`;
    } else if (st.tab === "covers") {
      const kinds = [...new Set(COVERS.map((c) => c.kind2))];
      html = `<div class="chips">${kinds.length > 1 ? chip("kind", "全部", "", !st.kind) + kinds.map((k) => chip("kind", k, k, st.kind === k)).join("") : ""}${favChip()}</div>`;
    } else if (st.tab === "streams") {
      const all = Object.values(STREAMS);
      const years = [...new Set(all.map((s) => String(s.year)))].sort().reverse();
      const months = st.year ? [...new Set(all.filter((s) => String(s.year) === st.year).map((s) => s.date.slice(5, 7)))].sort() : [];
      const tags = [...new Set(all.flatMap((s) => s.tags || []))];
      const chans = [...new Set(all.map((s) => s.channel).filter(Boolean))];
      html = `<div class="chips">${chip("year", "全部年份", "", !st.year)}${years.map((y) => chip("year", y, y, st.year === y)).join("")}</div>` +
        (months.length ? `<div class="chips">${chip("month", "全部月份", "", !st.month)}${months.map((m) => chip("month", +m + " 月", m, st.month === m)).join("")}</div>` : "") +
        (tags.length ? `<div class="chips">${chip("tag", "全部類型", "", !st.tag)}${tags.map((t) => chip("tag", t, t, st.tag === t)).join("")}</div>` : "") +
        (chans.length > 1 ? `<div class="chips">${chip("ch", "全部頻道", "", !st.ch)}${chans.map((c) => chip("ch", c, c, st.ch === c)).join("")}</div>` : "");
    }
    $("filters").innerHTML = html;
    if ($("sortSel")) $("sortSel").value = st.sort;
  }

  /* ---------- 畫面：每一列 ---------- */
  const isOn = (it) => current && keyOf(current) === keyOf(it);
  const ytLink = (it) => `https://www.youtube.com/watch?v=${encodeURIComponent(ytId(it.stream?.url || it.url))}${it.timeSeconds ? "&t=" + (it.timeSeconds | 0) + "s" : ""}`;
  const tools = (it) => {
    const k = esc(keyOf(it)), fav = FAV.has(keyOf(it));
    return `<button class="icon${fav ? " faved" : ""}" data-fav="${k}" aria-pressed="${fav}" aria-label="${fav ? "取消收藏" : "收藏"}" title="收藏">${fav ? "♥" : "♡"}</button>
      <button class="icon" data-share="${k}" aria-label="複製分享連結" title="複製分享連結">🔗</button>
      ${EDITABLE ? `<button class="icon" data-edit="${it.kind}" data-key="${k}" aria-label="編輯" title="編輯">✎</button>` : ""}`;
  };
  function rowHTML(it) {
    const on = isOn(it);
    const title = it.kind === "song"
      ? `${esc(it.name)}<small>${esc(it.artist)}${it.artist ? " • " : ""}${fmtTime(it.timeSeconds)}</small>`
      : `${esc(it.name)}<small>${fmtTime(it.timeSeconds)}</small>`;
    const sub = (it.kind === "song" ? `<span class="lang">${esc(it.lang)}</span>` : "") + `${esc(it.stream?.date || "")}　${esc(it.stream?.title || "")}`;
    return `<div class="item${on ? " on" : ""}" data-k="${esc(keyOf(it))}">
      <span class="ic" aria-hidden="true">${on ? "♪" : "▶"}</span>
      <div class="t">${title}</div>
      <div class="sub">${sub}</div>
      <div class="acts"><a class="act yt" href="${esc(ytLink(it))}" target="_blank" rel="noopener">在 YouTube 播放</a><button class="act site" data-play="${esc(keyOf(it))}">站內播放</button><span class="tools">${tools(it)}</span></div>
    </div>${editing?.key === keyOf(it) ? editorHTML() : ""}`;
  }
  function coverRowHTML(c) {
    const on = isOn(c), vid = ytId(c.url);
    return `<div class="crow${on ? " on" : ""}" data-play="${esc(keyOf(c))}" role="button" tabindex="0">
      <div class="cthumb">${vid && !c.sample ? `<img loading="lazy" alt="" src="https://i.ytimg.com/vi/${encodeURIComponent(vid)}/mqdefault.jpg" onerror="this.remove()">` : ""}
        <span class="cplay" aria-hidden="true">${on ? "♪" : "▶"}</span></div>
      <div class="cinfo"><b>${esc(c.name)}</b><span>${[c.kind2, c.collab ? c.channel : "", c.artist, c.date].filter(Boolean).map(esc).join("・")}</span></div>
      <span class="cdur">${c.duration ? fmtTime(c.duration) : ""}</span>
      <span class="tools">${tools(c)}</span>
    </div>${editing?.key === keyOf(c) ? editorHTML() : ""}`;
  }
  function streamHTML(s) {
    const tl = isHidden(s) ? [] : timeline(s.id), open = openStreams.has(s.id) || (st.q && tl.length);
    const nSongs = tl.filter((x) => x.kind === "song").length, nClips = tl.length - nSongs;
    const label = [nSongs && `歌單 ${nSongs} 首`, nClips && `片段 ${nClips} 個`].filter(Boolean).join("・");
    const multi = new Set(Object.values(STREAMS).map((x) => x.channel)).size > 1;
    return `<div class="stream">
      <div class="d">${esc(s.date)}${s.channel && multi ? "　· " + esc(s.channel) : ""}${s.host ? "（" + esc(s.host) + "）" : ""}</div>
      <h3><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a></h3>
      <div class="badges">${(s.tags || []).map((t) => `<span class="badge">${esc(t)}</span>`).join("")}
        ${s.guests?.length ? `<span class="sub">來賓：${esc(s.guests.join("、"))}</span>` : ""}
        ${tl.length ? `<button class="toggle" data-open="${esc(s.id)}" aria-expanded="${!!open}">${label} ${open ? "▲" : "▼"}</button>` : ""}
        ${EDITABLE && editing?.key !== "stream:" + s.id ? `<button class="toggle edit" data-edit="stream" data-key="stream:${esc(s.id)}">✎ 編輯</button>` : ""}</div>
      ${editing?.key === "stream:" + s.id ? editorHTML() : ""}
      ${isHidden(s) ? `<p class="lock">🔒 會員限定直播，內容不公開。</p>` : ""}
      ${open ? `<ol class="tl">${tl.map((x) => `<li class="${isOn(x) ? "on" : ""}" data-play="${esc(keyOf(x))}" data-stream="${esc(s.id)}"><time>${fmtTime(x.timeSeconds)}</time><span class="${x.kind === "song" ? "sg" : "hl"}">${esc(x.name)}${x.artist ? ` <span class="sub">${esc(x.artist)}</span>` : ""}</span></li>`).join("")}</ol>` : ""}
    </div>`;
  }

  /* ---------- 畫面：統計 ---------- */
  function statsHTML() {
    const groups = new Map();
    for (const s of SONGS) {
      const k = s.lang + "|" + (s.catalogId || norm(s.name));
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(s);
    }
    const ranked = [...groups.values()].map((list) => {
      list.sort((a, b) => dKey(b).localeCompare(dKey(a)));
      return { latest: list[0], n: list.length, first: list[list.length - 1].stream?.date || "", last: list[0].stream?.date || "" };
    }).sort((a, b) => b.n - a.n || b.last.localeCompare(a.last));
    const top = ranked.slice(0, 30), max = top[0]?.n || 1;
    const years = {};
    for (const s of Object.values(STREAMS)) (years[s.year] ||= { streams: 0, songs: 0 }).streams++;
    for (const s of SONGS) if (s.stream) (years[s.stream.year] ||= { streams: 0, songs: 0 }).songs++;
    const langs = {};
    for (const s of SONGS) langs[s.lang] = (langs[s.lang] || 0) + 1;
    const yMax = Math.max(1, ...Object.values(years).map((y) => y.songs)), lMax = Math.max(1, ...Object.values(langs));
    const cards = [["直播", Object.keys(STREAMS).length, "場"], ["演唱", SONGS.length, "次"], ["不同的歌", groups.size, "首"],
      ["精華片段", CLIPS.length, "個"], ["翻唱・原創", COVERS.length, "首"]];
    return `<div class="sgrid">${cards.map(([k, v, u]) => `<div class="scard"><b>${v.toLocaleString()}</b><span>${k}（${u}）</span></div>`).join("")}</div>
      <h3 class="sh">最常唱的歌</h3>
      ${top.length ? `<ol class="rank">${top.map((r, i) => `<li data-rank="${i}">
        <span class="rn">${i + 1}</span>
        <div class="rmain"><button class="rname" data-play="${esc(keyOf(r.latest))}" data-rankplay="1">${esc(r.latest.name)}</button><span class="sub">${esc(r.latest.artist)}</span>
          <div class="rbar"><i style="width:${(r.n / max) * 100}%"></i></div>
          <span class="sub">第一次 ${esc(r.first)}・最近 ${esc(r.last)}</span></div>
        <button class="rcount" data-searchsong="${esc(r.latest.name)}" title="看全部">${r.n} 次 ›</button>
      </li>`).join("")}</ol>` : `<p class="empty">還沒有歌曲資料。</p>`}
      <h3 class="sh">每年唱了幾首</h3>
      <div class="bars">${Object.keys(years).sort().reverse().map((y) => `<div class="brow"><span>${esc(y)}</span><div class="rbar"><i style="width:${(years[y].songs / yMax) * 100}%"></i></div><span class="bn">${years[y].songs} 首・${years[y].streams} 場</span></div>`).join("")}</div>
      <h3 class="sh">語言</h3>
      <div class="bars">${Object.entries(langs).sort((a, b) => b[1] - a[1]).map(([l, n]) => `<div class="brow"><span>${esc(l)}</span><div class="rbar"><i style="width:${(n / lMax) * 100}%"></i></div><span class="bn">${n} 次</span></div>`).join("")}</div>`;
  }
  let rankQueue = [];

  /* ---------- 編輯框 ---------- */
  function editorHTML() {
    const { type, key } = editing;
    const it = type === "stream" ? STREAMS[key.slice(7)] : byKey.get(key);
    if (!it) return "";
    const f = (k, label, v, extra = "") => `<label class="ef"><span>${label}</span><input data-field="${k}" value="${esc(k in draft ? draft[k] : v)}" ${extra}></label>`;
    let fields = "";
    if (type === "song") {
      fields = f("name", "歌名", it.name) + f("artist", "歌手", it.artist) +
        f("lang", "語言", it.lang, 'list="langList"') + f("time", "時間", fmtTime(it.timeSeconds), 'inputmode="numeric"') +
        `<datalist id="langList">${[...new Set([...LANGS, "中文", "日文", "英文", "韓文", "台語", "粵語"])].map((l) => `<option value="${esc(l)}">`).join("")}</datalist>`;
    } else if (type === "hl") {
      fields = f("text", "說明", it.text) + f("time", "時間", fmtTime(it.timeSeconds), 'inputmode="numeric"');
    } else if (type === "cover") {
      fields = f("name", "曲名", it.name) + f("artist", "原唱", it.artist || "") +
        `<label class="ef"><span>類型</span><select data-field="kind">${["翻唱", "原創", "合唱"].map((k) => `<option${k === (draft.kind || it.kind2) ? " selected" : ""}>${k}</option>`).join("")}</select></label>` +
        f("date", "日期", it.date || "", 'placeholder="2026-01-31"');
    } else {
      const tags = [...new Set([...Object.keys(CFG.streamTags || {}), ...Object.values(STREAMS).flatMap((x) => x.tags || []), ...editTags])];
      fields = f("date", "日期", it.date, 'placeholder="2026-01-31"') + f("guests", "來賓", (it.guests || []).join("、"), 'placeholder="用、分開"') +
        `<div class="ef wide"><span>標籤</span><div class="chips">${tags.map((t) => `<button class="chip" data-etag="${esc(t)}" aria-pressed="${editTags.has(t)}">${esc(t)}</button>`).join("")}</div></div>
        <label class="ef"><span>新標籤</span><input id="etagNew" maxlength="20" placeholder="輸入後按 Enter"></label>`;
    }
    return `<div class="editor" data-editor="1">
      <div class="efields">${fields}</div>
      <div class="erow"><button class="btn" data-esave="1">儲存</button>
        <button class="btn danger" data-edel="1">${delArmed ? "再按一次確定刪除" : type === "stream" ? "刪除這場直播" : "刪除"}</button>
        <button class="btn ghost" data-ecancel="1">取消</button><span class="emsg" role="status">${esc(editMsg)}</span></div>
      <p class="ehint">存檔後會寫進 data/ 裡的資料，之後更新不會被改掉${type === "stream" ? "。改了「" + esc([...HIDDEN].join("、")) + "」要重新整理頁面才會生效。影片變成私人或被刪掉的話，可以按「刪除這場直播」，歌單和精華片段會一起刪掉，之後更新也不會再加回來" : ""}。</p>
    </div>`;
  }
  function openEditor(type, key) {
    editing = { type, key }; editMsg = ""; delArmed = false; draft = {};
    if (type === "stream") editTags = new Set(STREAMS[key.slice(7)]?.tags || []);
    render();
    setTimeout(() => document.querySelector(".editor input")?.focus(), 0);
  }
  async function api(path, body) {
    const r = await fetch("api/" + path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || "HTTP " + r.status);
    return j;
  }
  function readFields() {
    const v = {};
    for (const el of document.querySelectorAll(".editor [data-field]")) v[el.dataset.field] = el.value.trim();
    return v;
  }
  // 編輯框要重畫之前（點標籤、加標籤、按刪除），先記住已經打的字
  const keepDraft = () => { if (editing) draft = { ...draft, ...readFields() }; };
  async function saveEditor(del) {
    const { type, key } = editing;
    if (del && !delArmed) { keepDraft(); delArmed = true; render(); return; }
    const v = del ? {} : readFields();
    if (!del && "time" in v && Number.isNaN(parseTime(v.time))) { editMsg = "時間格式要像 1:02:03 或 12:34"; render(); return; }
    keepDraft(); editMsg = "儲存中…"; render();
    try {
      if (type === "stream" && del) {
        const id = key.slice(7);
        await api("stream", { id, delete: true });
        delete STREAMS[id];
        SONGS = SONGS.filter((x) => x.streamId !== id); CLIPS = CLIPS.filter((x) => x.streamId !== id);
        toast("已刪除這場直播");
      } else if (type === "stream") {
        const s = STREAMS[key.slice(7)];
        const guests = v.guests ? v.guests.split(/[、,，]/).map((x) => x.trim()).filter(Boolean) : [];
        const j = await api("stream", { id: s.id, tags: [...editTags], date: v.date, guests });
        Object.assign(s, { tags: j.stream.tags, date: j.stream.date, year: j.stream.year, guests: j.stream.guests });
      } else {
        const it = byKey.get(key), id = it.id;
        const path = { song: "song", hl: "clip", cover: "cover" }[type];
        if (del) {
          await api(path, { id, delete: true });
          SONGS = SONGS.filter((x) => x !== it); CLIPS = CLIPS.filter((x) => x !== it); COVERS = COVERS.filter((x) => x !== it);
          toast("已刪除");
        } else if (type === "song") {
          const j = await api("song", { id, name: v.name, artist: v.artist, lang: v.lang, timeSeconds: parseTime(v.time) });
          Object.assign(it, { name: j.song.name, artist: j.song.artist, timeSeconds: j.song.timeSeconds, catalogId: j.song.catalogId, lang: j.lang });
        } else if (type === "hl") {
          const j = await api("clip", { id, text: v.text, timeSeconds: parseTime(v.time) });
          Object.assign(it, { text: j.clip.text, name: j.clip.text, timeSeconds: j.clip.timeSeconds });
        } else {
          const j = await api("cover", { id, name: v.name, artist: v.artist, kind: v.kind, date: v.date });
          Object.assign(it, { name: j.cover.name, artist: j.cover.artist, kind2: j.cover.kind, date: j.cover.date });
          it.stream.date = j.cover.date;
        }
      }
      reindex();
      editing = null; editMsg = ""; delArmed = false; draft = {};
      if (!del) toast("已儲存");
    } catch (e) {
      editMsg = "儲存失敗：" + e.message;
    }
    render();
  }

  /* ---------- 合作影片（編輯模式）---------- */
  const fmtDur = (d) => (d ? fmtTime(d) : "");
  function collabPanelHTML() {
    const P = COLLABS.pending, Q = COLLABS.queue;
    const thumb = (id) => `<img loading="lazy" alt="" src="https://i.ytimg.com/vi/${encodeURIComponent(id)}/mqdefault.jpg" onerror="this.remove()">`;
    const pend = P.map((p) => `<li class="cand">
        <a class="cthumb" href="https://www.youtube.com/watch?v=${encodeURIComponent(p.id)}" target="_blank" rel="noopener">${thumb(p.id)}</a>
        <div class="cinfo"><a href="https://www.youtube.com/watch?v=${encodeURIComponent(p.id)}" target="_blank" rel="noopener"><b>${esc(p.title)}</b></a>
          <span>${[p.channel, fmtDur(p.duration), p.suggest === "stream" ? "看起來是直播" : p.suggest === "cover" ? "看起來是翻唱" : ""].filter(Boolean).map(esc).join("・")}</span></div>
        <div class="cbtns"><button class="btn ${p.suggest === "cover" ? "" : "ghost"}" data-cadd="${esc(p.id)}" data-ctype="cover">加入翻唱</button>
          <button class="btn ${p.suggest === "stream" ? "" : "ghost"}" data-cadd="${esc(p.id)}" data-ctype="stream">加入直播</button>
          <button class="btn ghost" data-crej="${esc(p.id)}">不是</button></div></li>`).join("");
    const queued = Q.map((q) => `<li class="qitem"><span class="badge">${q.type === "cover" ? "翻唱" : "直播"}</span>
        <a href="https://www.youtube.com/watch?v=${encodeURIComponent(q.id)}" target="_blank" rel="noopener">${esc(q.note || q.id)}</a></li>`).join("");
    return `<details class="collab" ${collabOpen ? "open" : ""} data-collab="1">
      <summary>🔍 合作影片：待確認 <b>${P.length}</b>・等待抓取 <b>${Q.length}</b></summary>
      <p class="ehint">更新時會搜尋她的名字，把別人頻道上可能有她的影片列在這裡。確認後按「立即抓取」，就會加進翻唱或直播紀錄。</p>
      ${P.length ? `<ol class="cands">${pend}</ol>` : `<p class="ehint">目前沒有待確認的影片。</p>`}
      <form class="erow" id="cUrlForm"><input id="cUrl" placeholder="或貼上 YouTube 影片網址" aria-label="YouTube 影片網址">
        <select id="cType" aria-label="類型"><option value="cover">翻唱</option><option value="stream">直播</option></select>
        <button class="btn ghost" type="submit">加入</button></form>
      ${Q.length ? `<div class="queue"><b>等待抓取</b><ul>${queued}</ul>
        <button class="btn" data-crun="1" ${collabBusy ? "disabled" : ""}>${collabBusy ? "抓取中…請稍等" : `立即抓取（${Q.length} 部）`}</button></div>` : ""}
      ${collabMsg ? `<p class="emsg" role="status">${esc(collabMsg)}</p>` : ""}
    </details>`;
  }
  async function collabAction(body) {
    try {
      const j = await api("collab", body);
      COLLABS = { pending: j.collabs.pending, queue: j.collabs.queue };
      collabMsg = body.action === "reject" ? "" : "已排入「等待抓取」，按「立即抓取」就會加進來。";
    } catch (e) { collabMsg = "失敗：" + e.message; }
    render();
  }
  async function collabRun() {
    collabBusy = true; collabMsg = `正在從 YouTube 抓取 ${COLLABS.queue.length} 部影片，每部大約幾秒…`; render();
    try {
      const j = await api("collab-run", {});
      collabMsg = j.exit === 0 ? "完成！重新載入中…" : "抓取時發生錯誤：" + j.log.split("\n").slice(-3).join(" ");
      if (j.exit === 0) { render(); setTimeout(() => location.reload(), 600); return; }
    } catch (e) { collabMsg = "失敗：" + e.message; }
    collabBusy = false; render();
  }

  /* ---------- 主畫面 ---------- */
  function render() {
    for (const b of document.querySelectorAll(".tabs button")) b.setAttribute("aria-selected", b.dataset.tab === st.tab);
    document.body.classList.toggle("music", st.tab === "covers");
    document.title = (CFG.siteTitle || "直播歌單") + "｜" + TABS[st.tab];
    renderFilters();
    if (st.tab === "stats") {
      $("count").textContent = "";
      $("list").innerHTML = statsHTML();
      writeURL();
      return;
    }
    const items = currentItems(), shown = items.slice(0, st.limit);
    const unit = { songs: "首", clips: "個片段", covers: "首", streams: "場直播" }[st.tab];
    $("count").textContent = `${items.length.toLocaleString()} ${unit}${st.q ? `（搜尋「${st.q}」）` : ""}${st.fav ? "・只看收藏" : ""}`;
    const emptyMsg = st.fav ? "還沒有收藏。點每一列右邊的 ♡ 就能收藏。" : {
      songs: SONGS.length ? "找不到符合的歌曲。" : "還沒有歌曲資料，執行 update-and-open（更新並開啟網站）就會出現。",
      clips: CLIPS.length ? "找不到符合的片段。" : "還沒有精華片段。更新時會從說明欄和留言的時間軸抓取" + (EDITABLE ? "，也可以邊看邊按下面的「＋ 精華」自己加。" : "。"),
      covers: COVERS.length ? "找不到符合的作品。" : "還沒有翻唱或原創作品。更新時會從頻道的「影片」分頁抓標題有 cover、翻唱、原創等字的影片。",
      streams: Object.keys(STREAMS).length ? "這個條件下沒有直播。" : "還沒有直播資料。",
    }[st.tab];
    let body;
    if (!items.length) body = `<p class="empty">${esc(emptyMsg)}</p>`;
    else if (st.tab === "covers") body = `<div class="upnext"><span>播放清單</span><b>翻唱・原創</b></div>${shown.map(coverRowHTML).join("")}`;
    else if (st.tab === "streams") body = shown.map(streamHTML).join("");
    else body = shown.map(rowHTML).join("");
    if (items.length > st.limit) body += `<div class="more-wrap"><button class="btn ghost" id="moreBtn">顯示更多（還有 ${items.length - st.limit}）</button></div>`;
    if (EDITABLE && !SAMPLE && (st.tab === "covers" || st.tab === "streams")) body = collabPanelHTML() + body;
    $("list").innerHTML = body;
    writeURL();
  }

  /* ---------- 播放器 ---------- */
  let yt = null, ytReady = null;
  const ERR = { 2: "影片網址有誤。", 5: "瀏覽器無法播放這部影片。", 100: "影片已刪除或設為私人。", 101: "這部影片不允許在其他網站播放。", 150: "這部影片不允許在其他網站播放。" };
  function loadYT() {
    if (ytReady) return ytReady;
    ytReady = new Promise((res) => {
      window.onYouTubeIframeAPIReady = res;
      const s = document.createElement("script"); s.src = "https://www.youtube.com/iframe_api"; document.head.appendChild(s);
    });
    return ytReady;
  }
  function showMsg(html) {
    $("pMsg").hidden = !html; $("pMsg").innerHTML = html || "";
    if (html && yt?.pauseVideo) yt.pauseVideo();
  }
  function endOf(it) {
    if (!opt.auto) return undefined;
    if (it.kind === "song") {
      const next = SONGS.filter((s) => s.streamId === it.streamId && s.timeSeconds > it.timeSeconds).sort((a, b) => a.timeSeconds - b.timeSeconds)[0];
      return next ? next.timeSeconds : it.timeSeconds + 420;
    }
    if (it.kind === "hl") return it.timeSeconds + (+CFG.clipSeconds || 90);
    return undefined;
  }
  function setPlayIcon(playing) { $("bPlay").textContent = playing ? "⏸" : "▶"; $("bPlay").setAttribute("aria-label", playing ? "暫停" : "播放"); }

  async function play(it, list) {
    if (list) { queue = list; qi = queue.findIndex((x) => keyOf(x) === keyOf(it)); }
    current = it;
    $("npTitle").textContent = it.name + (it.artist ? " / " + it.artist : "");
    $("npSub").textContent = [it.stream?.date, it.kind === "cover" ? it.kind2 : it.stream?.title].filter(Boolean).join("・");
    for (const b of ["bPrev", "bPlay", "bNext"]) $(b).disabled = false;
    $("idle").hidden = true;
    hideClipForm();
    render();
    if (innerWidth <= 900) scrollTo({ top: 0, behavior: "smooth" });
    if (it.sample || it.stream?.sample) {
      showMsg("<b>這是範例資料，沒有真的影片。</b><span>執行 update-and-open（更新並開啟網站）抓到頻道的資料後，就能播放了。</span>");
      setPlayIcon(false);
      return;
    }
    const vid = ytId(it.stream?.url || it.url);
    if (!vid) { showMsg(`<b>這個連結不是 YouTube 影片。</b><a href="${esc(it.url || it.stream?.url)}" target="_blank" rel="noopener">開啟連結 ↗</a>`); return; }
    showMsg("");
    await loadYT();
    const args = { videoId: vid, startSeconds: it.timeSeconds || 0 };
    const end = endOf(it); if (end) args.endSeconds = end;
    if (yt) yt.loadVideoById(args);
    else yt = new YT.Player("ytPlayer", {
      videoId: vid,
      playerVars: { start: it.timeSeconds || 0, ...(end ? { end } : {}), autoplay: 1, playsinline: 1, rel: 0, origin: location.origin },
      events: {
        onStateChange: (e) => {
          if (e.data === 1) setPlayIcon(true);
          else if (e.data === 2) setPlayIcon(false);
          else if (e.data === 0) { setPlayIcon(false); if (opt.auto) step(1); }
        },
        onError: (e) => current && showMsg(`<b>${esc(ERR[e.data] || "影片無法播放。")}</b><a href="${esc(ytLink(current))}" target="_blank" rel="noopener">到 YouTube 觀看 ↗</a>`),
      },
    });
    if (window.gtag) gtag("event", "play_song", { song: it.name, stream: it.streamId });
  }
  function step(dir) {
    if (!queue.length) return;
    if (opt.shuffle && queue.length > 1) {
      let n; do { n = Math.floor(Math.random() * queue.length); } while (n === qi);
      qi = n;
    } else {
      qi += dir;
      if (qi < 0 || qi >= queue.length) { qi = Math.max(0, Math.min(queue.length - 1, qi)); setPlayIcon(false); return; }
    }
    play(queue[qi]);
  }
  function togglePlay() {
    if (!yt?.getPlayerState) return;
    yt.getPlayerState() === 1 ? yt.pauseVideo() : yt.playVideo();
  }
  function randomSong() {
    const pool = st.tab === "songs" && songList().length ? songList() : SONGS;
    if (!pool.length) return toast("還沒有歌曲可以抽");
    const it = pool[Math.floor(Math.random() * pool.length)];
    toast(`抽到：${it.name}`);
    play(it, pool);
  }

  /* ---------- 邊看邊加精華 ---------- */
  function openClipForm() {
    if (!yt?.getCurrentTime || !current) return toast("先播放一場直播，再按「＋ 精華」");
    const vid = yt.getVideoData?.().video_id || ytId(current.stream?.url || current.url);
    const stream = STREAMS[vid];
    if (!stream) return toast("這部影片不在直播紀錄裡（翻唱影片不能加片段）");
    $("clipForm").dataset.stream = vid;
    $("cfTime").value = fmtTime(Math.floor(yt.getCurrentTime()));
    $("cfText").value = "";
    $("cfMsg").textContent = stream.title;
    $("clipForm").hidden = false;
    $("cfText").focus();
  }
  function hideClipForm() { $("clipForm").hidden = true; }
  async function saveClip(e) {
    e.preventDefault();
    const t = parseTime($("cfTime").value), text = $("cfText").value.trim();
    if (Number.isNaN(t)) { $("cfMsg").textContent = "時間格式要像 1:02:03"; return; }
    if (!text) { $("cfMsg").textContent = "寫一句說明，例如「被嚇到尖叫」"; $("cfText").focus(); return; }
    try {
      const j = await api("clip", { add: true, streamId: $("clipForm").dataset.stream, timeSeconds: t, text });
      const stream = STREAMS[j.clip.streamId];
      CLIPS.push({ ...j.clip, kind: "hl", name: j.clip.text, artist: "", stream });
      reindex();
      hideClipForm();
      toast(`已加入精華：${fmtTime(t)} ${text}`);
      render();
    } catch (err) {
      $("cfMsg").textContent = "儲存失敗：" + err.message;
    }
  }

  /* ---------- 收藏、分享、提示 ---------- */
  let toastTimer;
  function toast(msg, html) {
    const el = $("toast");
    html ? (el.innerHTML = html) : (el.textContent = msg);
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.hidden = true; }, html ? 8000 : 2400);
  }
  function toggleFav(key) {
    FAV.has(key) ? FAV.delete(key) : FAV.add(key);
    store.set("sl-fav", [...FAV]);
    toast(FAV.has(key) ? "已加入收藏 ♥" : "已取消收藏");
    render();
  }
  async function share(key) {
    const it = byKey.get(key); if (!it) return;
    const url = shareURL(it);
    try {
      await navigator.clipboard.writeText(url);
      toast(`已複製「${it.name}」的分享連結`);
    } catch {
      toast("", `複製這個連結：<input class="tinput" value="${esc(url)}" readonly onclick="this.select()">`);
      setTimeout(() => document.querySelector("#toast input")?.select(), 0);
    }
  }

  /* ---------- 事件 ---------- */
  function queueFor(el, it) {
    if (el.dataset.stream) return timeline(el.dataset.stream);
    if (el.dataset.rankplay) return rankQueue;
    return st.tab === "streams" ? [it] : currentItems();
  }
  function bind() {
    document.querySelector(".tabs").addEventListener("click", (e) => {
      const b = e.target.closest("button[data-tab]"); if (!b) return;
      st.tab = b.dataset.tab; st.limit = PAGE; editing = null; render(); $("list").scrollTop = 0;
    });
    let t;
    $("q").addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { st.q = $("q").value; st.limit = PAGE; render(); }, 180); });
    $("searchForm").addEventListener("submit", (e) => { e.preventDefault(); st.q = $("q").value; st.limit = PAGE; render(); });
    $("clearQ").addEventListener("click", () => { $("q").value = st.q = ""; render(); });
    $("filters").addEventListener("click", (e) => {
      const c = e.target.closest(".chip"); if (!c) return;
      st[c.dataset.f] = c.dataset.v;
      if (c.dataset.f === "year") st.month = "";
      st.limit = PAGE; render();
    });
    $("filters").addEventListener("change", (e) => { if (e.target.id === "sortSel") { st.sort = e.target.value; render(); } });
    $("list").addEventListener("click", (e) => {
      if (e.target.closest("a")) return;
      const d = e.target.closest("button")?.dataset || {};
      if (e.target.id === "moreBtn") { st.limit += PAGE; render(); return; }
      if (d.fav) return toggleFav(d.fav);
      if (d.share) return share(d.share);
      if (d.edit) return openEditor(d.edit, d.key);
      if (d.etag) { keepDraft(); editTags.has(d.etag) ? editTags.delete(d.etag) : editTags.add(d.etag); render(); return; }
      if (d.esave) return saveEditor(false);
      if (d.edel) return saveEditor(true);
      if (d.ecancel) { editing = null; render(); return; }
      if (d.cadd) return collabAction({ action: "add", id: d.cadd, type: d.ctype });
      if (d.crej) return collabAction({ action: "reject", id: d.crej });
      if (d.crun) return collabRun();
      if (d.searchsong) { st.tab = "songs"; st.q = d.searchsong; st.lang = ""; st.fav = ""; $("q").value = st.q; render(); return; }
      if (e.target.closest(".editor, .collab")) return;
      if (d.open) { openStreams.has(d.open) ? openStreams.delete(d.open) : openStreams.add(d.open); render(); return; }
      const el = e.target.closest("[data-play],[data-k]"); if (!el) return;
      const it = byKey.get(el.dataset.play || el.dataset.k); if (!it) return;
      if (el.dataset.rankplay) rankQueue = [...document.querySelectorAll("[data-rankplay]")].map((b) => byKey.get(b.dataset.play)).filter(Boolean);
      play(it, queueFor(el, it));
    });
    $("list").addEventListener("submit", (e) => {
      if (e.target.id !== "cUrlForm") return;
      e.preventDefault();
      const url = $("cUrl").value.trim();
      if (url) collabAction({ action: "url", url, type: $("cType").value });
    });
    $("list").addEventListener("toggle", (e) => { if (e.target.dataset?.collab) collabOpen = e.target.open; }, true);
    $("list").addEventListener("keydown", (e) => {
      if ((e.key === "Enter" || e.key === " ") && e.target.matches(".crow")) { e.preventDefault(); e.target.click(); return; }
      if (e.target.id === "etagNew" && e.key === "Enter") {
        e.preventDefault();
        const v = e.target.value.trim().slice(0, 20);
        if (v) { keepDraft(); editTags.add(v); render(); $("etagNew")?.focus(); }
        return;
      }
      if (e.key === "Enter" && e.target.closest(".editor") && e.target.matches("input")) { e.preventDefault(); saveEditor(false); }
    });
    $("bPlay").addEventListener("click", togglePlay);
    $("bNext").addEventListener("click", () => step(1));
    $("bPrev").addEventListener("click", () => step(-1));
    $("bRand").addEventListener("click", randomSong);
    $("bClip").addEventListener("click", openClipForm);
    $("clipForm").addEventListener("submit", saveClip);
    $("cfCancel").addEventListener("click", hideClipForm);
    const tog = (id, key) => $(id).addEventListener("click", () => {
      opt[key] = !opt[key]; $(id).setAttribute("aria-pressed", opt[key]);
      store.set("sl-opt", opt);
    });
    tog("bAuto", "auto"); tog("bShuf", "shuffle");
    // 鍵盤快捷鍵
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") { if (!$("clipForm").hidden) hideClipForm(); else if (editing) { editing = null; render(); } return; }
      if (e.ctrlKey || e.metaKey || e.altKey || e.target.closest("input, textarea, select, [contenteditable]")) return;
      const k = e.key.toLowerCase();
      if ((k === " " || k === "enter") && e.target.closest("button, a, [role=button]")) return;
      const actions = {
        " ": togglePlay, k: togglePlay, arrowright: () => step(1), n: () => step(1), arrowleft: () => step(-1), p: () => step(-1),
        "/": () => $("q").focus(), r: randomSong, f: () => current && toggleFav(keyOf(current)), c: () => EDITABLE && openClipForm(),
      };
      if (actions[k]) { e.preventDefault(); actions[k](); }
    });
    addEventListener("popstate", () => { readURL(); render(); });
  }

  function applyConfig() {
    Object.assign(opt, store.get("sl-opt", {}));
    $("bAuto").setAttribute("aria-pressed", opt.auto); $("bShuf").setAttribute("aria-pressed", opt.shuffle);
    if (CFG.accentColor) document.documentElement.style.setProperty("--accent", CFG.accentColor);
    const name = CFG.streamerName || CFG.siteTitle || "直播歌單";
    $("brandName").textContent = name; $("idleName").textContent = name; $("profName").textContent = name;
    const ch = (CFG.channels || [])[0];
    if (ch?.handle) { $("profHandle").textContent = ch.handle; $("profHandle").href = "https://www.youtube.com/" + ch.handle; }
    $("profText").textContent = CFG.profile || CFG.description || "";
    $("links").innerHTML = (CFG.links || []).map((l) => `<a href="${esc(l.url)}" target="_blank" rel="noopener">${esc(l.label)} ▸</a>`).join("");
    const stats = [["直播", Object.keys(STREAMS).length], ["歌曲", SONGS.length], ["片段", CLIPS.length], ["翻唱", COVERS.length]];
    $("stats").innerHTML = stats.map(([k, v]) => `<div><dd>${v.toLocaleString()}</dd><dt>${k}</dt></div>`).join("");
    $("status").hidden = !SAMPLE;
    $("status").textContent = "目前顯示的是範例資料，執行 update-and-open（更新並開啟網站）後就會換成頻道的內容。";
    $("bClip").hidden = !EDITABLE;
    $("editBadge").hidden = !EDITABLE;
  }

  load().then(() => {
    applyConfig();
    const playKey = readURL();
    bind();
    render();
    const it = playKey && byKey.get(playKey);
    if (it) play(it, [it]);
  }).catch((err) => {
    $("list").innerHTML = `<p class="empty">讀取資料失敗：${esc(err.message)}<br>請用 open-site 或 update-and-open 開啟，不能直接雙擊 index.html。</p>`;
  });
}
