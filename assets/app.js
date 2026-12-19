/* ==========================================================================
   Forsa Jobs — dashboard logic
   Plain JS, no framework, no build step: GitHub Pages serves it as is.
   ========================================================================== */

const PAGE_SIZE = 24;
const STORE_SAVED_SEARCHES = "forsa.savedSearches.v1";
const STORE_SAVED_JOBS = "forsa.savedJobs.v1";

/* The profile used for the in-browser TF-IDF "closest to my profile" ranking.
   It mirrors the freelance profile the demo is built for. */
const PROFILE_TERMS = [
  "python", "javascript", "typescript", "sql", "react", "node", "api", "rest",
  "automation", "n8n", "supabase", "postgres", "telegram", "dashboard", "data",
  "backend", "frontend", "scraping", "ai", "llm", "docker", "aws", "freelance",
];

const FLAGS = {
  "Worldwide": "🌍", "Germany": "🇩🇪", "France": "🇫🇷", "Switzerland": "🇨🇭",
  "Netherlands": "🇳🇱", "United Kingdom": "🇬🇧", "United States": "🇺🇸",
  "Canada": "🇨🇦", "Egypt": "🇪🇬", "United Arab Emirates": "🇦🇪",
  "Saudi Arabia": "🇸🇦", "Qatar": "🇶🇦", "Kuwait": "🇰🇼", "Jordan": "🇯🇴",
  "Morocco": "🇲🇦", "Tunisia": "🇹🇳", "Algeria": "🇩🇿", "India": "🇮🇳",
  "Pakistan": "🇵🇰", "Philippines": "🇵🇭", "Spain": "🇪🇸", "Portugal": "🇵🇹",
  "Poland": "🇵🇱", "Czechia": "🇨🇿", "Romania": "🇷🇴", "Hungary": "🇭🇺",
  "Ukraine": "🇺🇦", "Greece": "🇬🇷", "Italy": "🇮🇹", "Belgium": "🇧🇪",
  "Austria": "🇦🇹", "Sweden": "🇸🇪", "Denmark": "🇩🇰", "Norway": "🇳🇴",
  "Finland": "🇫🇮", "Ireland": "🇮🇪", "Israel": "🇮🇱", "Turkey": "🇹🇷",
  "Australia": "🇦🇺", "New Zealand": "🇳🇿", "Singapore": "🇸🇬", "Japan": "🇯🇵",
  "South Korea": "🇰🇷", "Brazil": "🇧🇷", "Argentina": "🇦🇷", "Mexico": "🇲🇽",
  "Colombia": "🇨🇴", "Chile": "🇨🇱", "South Africa": "🇿🇦", "Nigeria": "🇳🇬",
  "Kenya": "🇰🇪",
};

const SENIORITY_AR = { intern: "تدريب", junior: "مبتدئ", mid: "متوسط", senior: "خبير", lead: "قيادي" };
const REMOTE_AR = { remote: "عن بُعد", onsite: "من المكتب", hybrid: "هجين" };
const EMPLOYMENT_AR = {
  "full-time": "دوام كامل", "part-time": "دوام جزئي", contract: "عقد",
  freelance: "فريلانس", internship: "تدريب",
};

const state = {
  jobs: [],
  meta: null,
  filtered: [],
  shown: PAGE_SIZE,
  q: "", category: "", country: "", remote: "", seniority: "", source: "", since: "", sort: "new",
  matchScores: new Map(),
  savedJobs: new Set(loadJSON(STORE_SAVED_JOBS, [])),
  savedSearches: loadJSON(STORE_SAVED_SEARCHES, []),
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

/* ------------------------------------------------------------------ utils */
function loadJSON(key, fallback) {
  try { return JSON.parse(localStorage.getItem(key)) ?? fallback; } catch { return fallback; }
}
function saveJSON(key, value) {
  try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* private mode */ }
}
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}
function hashCode(text) {
  let h = 0;
  for (let i = 0; i < String(text).length; i++) h = (h * 31 + String(text).charCodeAt(i)) | 0;
  return Math.abs(h);
}
function companyGradient(name) {
  const palettes = [
    ["#34e0a1", "#7ff3c9"], ["#7c6cff", "#b7a9ff"], ["#38bdf8", "#8ee6ff"],
    ["#ffb547", "#ffd28a"], ["#ff6b8a", "#ffb3c2"], ["#a3e635", "#d9f99d"],
  ];
  const p = palettes[hashCode(name) % palettes.length];
  return `linear-gradient(140deg, ${p[0]}, ${p[1]})`;
}
function initials(name) {
  const words = String(name || "?").replace(/[^\p{L}\p{N} ]/gu, " ").trim().split(/\s+/);
  return (words[0]?.[0] || "?").concat(words[1]?.[0] || "").toUpperCase();
}
function relativeTime(iso) {
  if (!iso) return "تاريخ غير معروف";
  const then = new Date(iso).getTime();
  if (Number.isNaN(then)) return "تاريخ غير معروف";
  const mins = Math.max(0, Math.round((Date.now() - then) / 60000));
  if (mins < 60) return mins < 2 ? "الآن" : `منذ ${mins} دقيقة`;
  const hours = Math.round(mins / 60);
  if (hours < 24) return hours === 1 ? "منذ ساعة" : hours === 2 ? "منذ ساعتين" : `منذ ${hours} ساعات`;
  const days = Math.round(hours / 24);
  if (days === 1) return "منذ يوم";
  if (days === 2) return "منذ يومين";
  if (days < 30) return `منذ ${days} أيام`;
  const months = Math.round(days / 30);
  return months <= 1 ? "منذ شهر" : `منذ ${months} أشهر`;
}
function toast(message) {
  const stack = $("#toasts");
  if (!stack) return;
  const el = document.createElement("div");
  el.className = "toast";
  el.innerHTML = `<span aria-hidden="true">✓</span><span>${esc(message)}</span>`;
  stack.appendChild(el);
  setTimeout(() => {
    el.style.transition = "opacity .3s, transform .3s";
    el.style.opacity = "0";
    el.style.transform = "translateY(8px)";
    setTimeout(() => el.remove(), 320);
  }, 2600);
}

/* ---------------------------------------------------------- TF-IDF match */
function computeMatchScores(jobs) {
  const df = new Map();
  const tokenized = jobs.map((job) => {
    const text = `${job.title} ${job.company} ${(job.skills || []).join(" ")} ${job.category} ${(job.description || "").slice(0, 320)}`.toLowerCase();
    const tokens = new Set(text.match(/[a-z0-9+#./-]{2,}/g) || []);
    return tokens;
  });
  for (const tokens of tokenized) {
    for (const term of PROFILE_TERMS) if (tokens.has(term)) df.set(term, (df.get(term) || 0) + 1);
  }
  const N = jobs.length || 1;
  const idf = new Map(PROFILE_TERMS.map((t) => [t, Math.log((N + 1) / ((df.get(t) || 0) + 1)) + 1]));
  const raw = jobs.map((job, index) => {
    const tokens = tokenized[index];
    let score = 0;
    for (const term of PROFILE_TERMS) if (tokens.has(term)) score += idf.get(term);
    return score;
  });
  // Scale against the 95th percentile so a strong match reads as a high number
  // instead of every job sitting near zero.
  const sorted = [...raw].sort((a, b) => a - b);
  const p95 = sorted[Math.floor(sorted.length * 0.95)] || 1;
  const scores = new Map();
  jobs.forEach((job, index) => {
    scores.set(job.id, Math.max(2, Math.min(99, Math.round((raw[index] / p95) * 100))));
  });
  return scores;
}

/* --------------------------------------------------------------- filtering */
function jobMatches(job, s) {
  if (s.q) {
    const hay = `${job.title} ${job.company} ${(job.skills || []).join(" ")} ${job.category_ar} ${job.location} ${job.description}`.toLowerCase();
    const terms = s.q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!terms.every((t) => hay.includes(t))) return false;
  }
  if (s.category && job.category !== s.category) return false;
  if (s.country && job.country !== s.country) return false;
  if (s.remote && job.remote !== s.remote) return false;
  if (s.seniority && job.seniority !== s.seniority) return false;
  if (s.source && job.source_key !== s.source) return false;
  if (s.since) {
    const cutoff = Date.now() - Number(s.since) * 86400000;
    if (!job.posted_at || new Date(job.posted_at).getTime() < cutoff) return false;
  }
  return true;
}

function applyFilters({ keepShown = false } = {}) {
  state.filtered = state.jobs.filter((job) => jobMatches(job, state));
  if (state.sort === "match") {
    state.filtered.sort((a, b) => (state.matchScores.get(b.id) || 0) - (state.matchScores.get(a.id) || 0));
  } else if (state.sort === "company") {
    state.filtered.sort((a, b) => a.company.localeCompare(b.company, "en"));
  } else {
    state.filtered.sort((a, b) => String(b.posted_at || "").localeCompare(String(a.posted_at || "")));
  }
  if (!keepShown) state.shown = PAGE_SIZE;
  render();
  syncURL();
}

/* ------------------------------------------------------------------ render */
function render() {
  const grid = $("#jobGrid");
  const count = $("#resultsCount");
  if (!grid) return;
  const visible = state.filtered.slice(0, state.shown);

  count.innerHTML = state.jobs.length
    ? `<b class="num">${state.filtered.length.toLocaleString("en")}</b> وظيفة مطابقة من <span class="num">${state.jobs.length.toLocaleString("en")}</span>`
    : "جارٍ التحميل…";

  grid.innerHTML = visible.map((job) => cardHTML(job)).join("") || `
    <div class="empty">
      <h3>مفيش نتائج بالفلاتر دي</h3>
      <p>جرّب كلمة أعم، أو امسح فلتر الدولة، أو احفظ البحث ونبعتلك أول ما تنزل وظيفة مناسبة.</p>
      <button class="btn btn-ghost" style="margin-top:14px" onclick="window.__forsa.reset()">مسح الفلاتر</button>
    </div>`;

  $("#loadMore").hidden = state.filtered.length <= state.shown;
  renderSavedBar();
  renderActiveChips();
}

function cardHTML(job) {
  const saved = state.savedJobs.has(job.id);
  const match = state.matchScores.get(job.id) || 0;
  const skills = (job.skills || []).slice(0, 3);
  return `
  <article class="job-card" tabindex="0" data-id="${esc(job.id)}" style="animation-delay:${Math.min(400, (hashCode(job.id) % 24) * 18)}ms">
    <div class="card-top">
      <div class="logo-badge" style="background:${companyGradient(job.company)}">
        ${job.company_logo ? `<img src="${esc(job.company_logo)}" alt="" loading="lazy" onerror="this.remove()" />` : esc(initials(job.company))}
      </div>
      <div style="min-width:0">
        <h3 class="card-title">${esc(job.title)}</h3>
        <div class="card-company">${esc(job.company)} · ${FLAGS[job.country] || "📍"} ${esc(job.country)}</div>
      </div>
      <button class="save-btn ${saved ? "on" : ""}" data-save="${esc(job.id)}" aria-label="حفظ الوظيفة" title="حفظ">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="${saved ? "currentColor" : "none"}" stroke="currentColor" stroke-width="2"><path d="M19 21l-7-4-7 4V5a2 2 0 012-2h10a2 2 0 012 2z"/></svg>
      </button>
    </div>
    <p class="card-desc">${esc((job.description || "").slice(0, 150))}${(job.description || "").length > 150 ? "…" : ""}</p>
    <div class="card-tags">
      <span class="tag-pill cat">${esc(job.category_ar)}</span>
      ${job.salary ? `<span class="tag-pill money">${esc(job.salary)}</span>` : ""}
      ${skills.map((s) => `<span class="tag-pill">${esc(s)}</span>`).join("")}
    </div>
    <div class="card-foot">
      <span class="match" title="تشابه TF-IDF مع ملفك">
        <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4"><path d="M12 2l2.4 5.6L20 10l-5.6 2.4L12 18l-2.4-5.6L4 10l5.6-2.4z"/></svg>
        ${match}%
      </span>
      <span class="dot"></span>
      <span>${relativeTime(job.posted_at)}</span>
      <span class="dot"></span>
      <span>${REMOTE_AR[job.remote] || job.remote}</span>
      <span class="source-badge">${esc(job.source)}</span>
    </div>
  </article>`;
}

function renderActiveChips() {
  const chips = $("#chips");
  if (!chips || !state.meta) return;
  const total = state.jobs.length;
  const cats = Object.entries(state.meta.categories);
  chips.innerHTML = [
    `<button class="chip ${!state.category ? "active" : ""}" data-cat="">الكل <span class="count">${total}</span></button>`,
    ...cats.map(([key, info]) => `
      <button class="chip ${state.category === key ? "active" : ""}" data-cat="${key}">
        ${esc(info.label_ar)} <span class="count">${info.count}</span>
      </button>`),
  ].join("");
}

function renderSavedBar() {
  const bar = $("#savedBar");
  if (!bar) return;
  if (!state.savedSearches.length) { bar.hidden = true; return; }
  bar.hidden = false;
  bar.innerHTML = `<span class="tiny muted">أبحاثك المحفوظة:</span>` + state.savedSearches.map((s, i) => `
    <span class="saved-chip">
      <button style="all:unset; cursor:pointer" data-apply-search="${i}" title="تطبيق البحث">${esc(s.name)}</button>
      <button data-del-search="${i}" aria-label="حذف البحث">×</button>
    </span>`).join("");
}

/* ------------------------------------------------------------------ drawer */
function openDrawer(jobId, { push = true } = {}) {
  const job = state.jobs.find((j) => j.id === jobId);
  if (!job) return;
  const drawer = $("#drawer");
  $("#drawerHead").innerHTML = `
    <div class="logo-badge" style="width:52px;height:52px;border-radius:15px;background:${companyGradient(job.company)}">
      ${job.company_logo ? `<img src="${esc(job.company_logo)}" alt="" onerror="this.remove()" />` : esc(initials(job.company))}
    </div>
    <div style="min-width:0">
      <h3 style="font-size:18px; line-height:1.35">${esc(job.title)}</h3>
      <div class="tiny muted" style="margin-top:4px">${esc(job.company)} · ${esc(job.source)} · ${relativeTime(job.posted_at)}</div>
    </div>
    <button class="drawer-close" id="drawerClose" aria-label="إغلاق">×</button>`;

  const similar = state.jobs
    .filter((j) => j.id !== job.id && (j.category === job.category || j.company === job.company))
    .slice(0, 4);

  $("#drawerBody").innerHTML = `
    <div class="meta-grid">
      <div class="meta-cell"><span>الدولة</span><b>${FLAGS[job.country] || "📍"} ${esc(job.country)}</b></div>
      <div class="meta-cell"><span>نوع العمل</span><b>${REMOTE_AR[job.remote] || esc(job.remote)}</b></div>
      <div class="meta-cell"><span>المستوى</span><b>${SENIORITY_AR[job.seniority] || esc(job.seniority)}</b></div>
      <div class="meta-cell"><span>نوع التعاقد</span><b>${EMPLOYMENT_AR[job.employment_type] || esc(job.employment_type)}</b></div>
      <div class="meta-cell"><span>الراتب</span><b>${job.salary ? esc(job.salary) : "غير معلن"}</b></div>
      <div class="meta-cell"><span>المصدر</span><b>${esc(job.source)}</b></div>
    </div>
    <h4>المهارات المرصودة</h4>
    <div class="card-tags">${(job.skills || []).length
      ? job.skills.map((s) => `<span class="tag-pill">${esc(s)}</span>`).join("")
      : `<span class="tiny muted">لم نرصد مهارات صريحة في الوصف.</span>`}</div>
    <h4>الوصف</h4>
    <p>${esc(job.description || "الوصف غير متاح من المصدر.")}</p>
    <h4>وظائف مشابهة</h4>
    <div style="display:grid; gap:8px">
      ${similar.map((s) => `
        <button data-open="${esc(s.id)}" style="all:unset; cursor:pointer; display:flex; gap:10px; align-items:center; padding:10px; border:1px solid var(--line); border-radius:12px; background:rgba(255,255,255,.02)">
          <span class="logo-badge" style="width:30px;height:30px;border-radius:9px;font-size:12px;background:${companyGradient(s.company)}">${esc(initials(s.company))}</span>
          <span style="min-width:0">
            <b style="display:block; font-size:12.5px; white-space:nowrap; overflow:hidden; text-overflow:ellipsis">${esc(s.title)}</b>
            <small class="muted" style="font-size:11px">${esc(s.company)} · ${esc(s.country)}</small>
          </span>
        </button>`).join("") || `<span class="tiny muted">مفيش وظائف مشابهة حالياً.</span>`}
    </div>`;

  const saved = state.savedJobs.has(job.id);
  $("#drawerFoot").innerHTML = `
    <a class="btn btn-primary" style="flex:1" href="${esc(job.url)}" target="_blank" rel="noopener">قدّم من المصدر الأصلي ↗</a>
    <button class="btn btn-ghost" data-save="${esc(job.id)}">${saved ? "محفوظة ✓" : "احفظ"}</button>`;

  drawer.classList.add("open");
  drawer.setAttribute("aria-hidden", "false");
  $("#drawerBackdrop").classList.add("open");
  document.body.style.overflow = "hidden";
  $("#drawerClose").onclick = () => closeDrawer();
  $$("[data-open]", $("#drawerBody")).forEach((btn) => {
    btn.onclick = () => openDrawer(btn.dataset.open, { push: false });
  });
  $$("[data-save]", $("#drawerFoot")).forEach((btn) => { btn.onclick = () => toggleSave(job.id); });
  if (push) syncURL(job.id);
}

function closeDrawer() {
  $("#drawer").classList.remove("open");
  $("#drawer").setAttribute("aria-hidden", "true");
  $("#drawerBackdrop").classList.remove("open");
  document.body.style.overflow = "";
  syncURL();
}

/* ------------------------------------------------------------------ saved */
function toggleSave(jobId) {
  if (state.savedJobs.has(jobId)) {
    state.savedJobs.delete(jobId);
    toast("اتشالت من المحفوظات");
  } else {
    state.savedJobs.add(jobId);
    toast("اتحفظت في قائمتك");
  }
  saveJSON(STORE_SAVED_JOBS, [...state.savedJobs]);
  render();
  if ($("#drawer").classList.contains("open")) {
    const job = state.jobs.find((j) => j.id === jobId);
    if (job) {
      const saved = state.savedJobs.has(jobId);
      const btn = $("[data-save]", $("#drawerFoot"));
      if (btn) btn.textContent = saved ? "محفوظة ✓" : "احفظ";
    }
  }
}

function saveCurrentSearch() {
  const parts = [];
  if (state.q) parts.push(`"${state.q}"`);
  if (state.category) parts.push(state.meta?.categories?.[state.category]?.label_ar || state.category);
  if (state.country) parts.push(state.country);
  if (state.remote) parts.push(REMOTE_AR[state.remote]);
  if (state.seniority) parts.push(SENIORITY_AR[state.seniority]);
  if (state.since) parts.push(`آخر ${state.since} يوم`);
  const name = parts.join(" · ") || "كل الوظائف";
  state.savedSearches.unshift({ name, filters: { ...state, jobs: undefined, filtered: undefined, matchScores: undefined, savedJobs: undefined, savedSearches: undefined, shown: PAGE_SIZE } });
  state.savedSearches = state.savedSearches.slice(0, 8);
  saveJSON(STORE_SAVED_SEARCHES, state.savedSearches);
  renderSavedBar();
  toast(`اتحفظ البحث: ${name} — n8n هيبعتلك تنبيه على تيليجرام`);
}

function applySavedSearch(index) {
  const saved = state.savedSearches[index];
  if (!saved) return;
  Object.assign(state, saved.filters);
  syncControls();
  applyFilters();
  toast(`طبّقنا البحث: ${saved.name}`);
}

/* --------------------------------------------------------------------- URL */
function syncURL(jobId) {
  const params = new URLSearchParams();
  for (const key of ["q", "category", "country", "remote", "seniority", "source", "since", "sort"]) {
    if (state[key] && !(key === "sort" && state[key] === "new")) params.set(key, state[key]);
  }
  if (jobId) params.set("job", jobId);
  const url = `${location.pathname}${params.toString() ? `?${params}` : ""}${location.hash && !jobId ? location.hash : ""}`;
  history.replaceState(null, "", url);
}

function readURL() {
  const params = new URLSearchParams(location.search);
  for (const key of ["q", "category", "country", "remote", "seniority", "source", "since"]) {
    if (params.get(key)) state[key] = params.get(key);
  }
  if (params.get("sort")) state.sort = params.get("sort");
  return params.get("job");
}

/* ----------------------------------------------------------------- controls */
function syncControls() {
  $("#q").value = state.q;
  $("#fCategory").value = state.category;
  $("#fCountry").value = state.country;
  $("#fRemote").value = state.remote;
  $("#fSeniority").value = state.seniority;
  $("#fSource").value = state.source;
  $("#fSince").value = state.since;
  $("#fSort").value = state.sort;
}

function buildSelects() {
  const meta = state.meta;
  const countries = Object.entries(meta.countries || {});
  $("#fCountry").innerHTML = `<option value="">كل الدول</option>` +
    countries.map(([name, count]) => `<option value="${esc(name)}">${FLAGS[name] || "📍"} ${esc(name)} (${count})</option>`).join("");

  $("#fCategory").innerHTML = `<option value="">كل التصنيفات</option>` +
    Object.entries(meta.categories).map(([key, info]) => `<option value="${key}">${esc(info.label_ar)} (${info.count})</option>`).join("");

  $("#fSource").innerHTML = `<option value="">كل المصادر</option>` +
    (meta.sources || []).map((s) => `<option value="${esc(s.source.toLowerCase())}">${esc(s.source)} (${s.jobs})</option>`).join("");
}

function wireControls() {
  const bind = (sel, key, event = "change") => {
    const el = $(sel);
    if (!el) return;
    el.addEventListener(event, () => {
      state[key] = event === "input" ? el.value.trim() : el.value;
      applyFilters();
    });
  };
  bind("#q", "q", "input");
  bind("#fCategory", "category");
  bind("#fCountry", "country");
  bind("#fRemote", "remote");
  bind("#fSeniority", "seniority");
  bind("#fSource", "source");
  bind("#fSince", "since");
  bind("#fSort", "sort");

  $("#chips")?.addEventListener("click", (e) => {
    const chip = e.target.closest("[data-cat]");
    if (!chip) return;
    state.category = chip.dataset.cat;
    $("#fCategory").value = state.category;
    applyFilters();
  });

  $("#jobGrid")?.addEventListener("click", (e) => {
    const saveBtn = e.target.closest("[data-save]");
    if (saveBtn) { e.stopPropagation(); toggleSave(saveBtn.dataset.save); return; }
    const card = e.target.closest(".job-card");
    if (card) openDrawer(card.dataset.id);
  });

  $("#jobGrid")?.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    const card = e.target.closest(".job-card");
    if (card) { e.preventDefault(); openDrawer(card.dataset.id); }
  });

  $("#jobGrid")?.addEventListener("mousemove", (e) => {
    const card = e.target.closest(".job-card");
    if (!card) return;
    const rect = card.getBoundingClientRect();
    card.style.setProperty("--mx", `${e.clientX - rect.left}px`);
    card.style.setProperty("--my", `${e.clientY - rect.top}px`);
  });

  $("#loadMore")?.addEventListener("click", () => { state.shown += PAGE_SIZE; render(); });
  $("#saveSearch")?.addEventListener("click", saveCurrentSearch);
  $("#resetFilters")?.addEventListener("click", () => window.__forsa.reset());

  $("#savedBar")?.addEventListener("click", (e) => {
    const apply = e.target.closest("[data-apply-search]");
    if (apply) { applySavedSearch(Number(apply.dataset.applySearch)); return; }
    const del = e.target.closest("[data-del-search]");
    if (del) {
      state.savedSearches.splice(Number(del.dataset.delSearch), 1);
      saveJSON(STORE_SAVED_SEARCHES, state.savedSearches);
      renderSavedBar();
      toast("اتشال البحث المحفوظ");
    }
  });

  $("#drawerBackdrop")?.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") closeDrawer();
    if (e.key === "/" && document.activeElement.tagName !== "INPUT") {
      e.preventDefault();
      $("#q")?.focus();
    }
  });

  $("#menuToggle")?.addEventListener("click", () => $("#nav").classList.toggle("open"));
}

window.__forsa = {
  reset() {
    Object.assign(state, { q: "", category: "", country: "", remote: "", seniority: "", source: "", since: "", sort: "new" });
    syncControls();
    applyFilters();
  },
};

/* ------------------------------------------------------------------ visuals */
function animateStats() {
  const targets = {
    jobs: state.jobs.length,
    sources: (state.meta?.sources || []).length,
    countries: Object.keys(state.meta?.countries || {}).length,
    companies: new Set(state.jobs.map((j) => j.company)).size,
  };
  $$("[data-count]").forEach((el) => {
    const target = targets[el.dataset.count] || 0;
    const start = performance.now();
    const step = (now) => {
      const p = Math.min(1, (now - start) / 650);
      const eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(target * eased).toLocaleString("en");
      if (p < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    setTimeout(() => { el.textContent = target.toLocaleString("en"); }, 1400);
  });
}

function renderFeed() {
  const rows = $("#feedRows");
  if (!rows) return;
  const newest = state.jobs.slice(0, 12);
  let cursor = 0;
  const paint = () => {
    const slice = [0, 1, 2].map((i) => newest[(cursor + i) % Math.max(1, newest.length)]).filter(Boolean);
    rows.innerHTML = slice.map((job) => `
      <div class="feed-row">
        <span class="av" style="background:${companyGradient(job.company)}">${esc(initials(job.company))}</span>
        <span class="txt"><b>${esc(job.title)}</b><small>${esc(job.company)} · ${relativeTime(job.posted_at)}</small></span>
        <span class="tag">${esc(job.category_ar)}</span>
      </div>`).join("");
    cursor = (cursor + 1) % Math.max(1, newest.length);
  };
  paint();
  setInterval(paint, 4200);
}

function initReveal() {
  document.documentElement.classList.add("js");
  const io = new IntersectionObserver((entries) => {
    entries.forEach((entry) => { if (entry.isIntersecting) entry.target.classList.add("in"); });
  }, { threshold: 0.05, rootMargin: "0px 0px -40px 0px" });
  $$(".reveal").forEach((el) => io.observe(el));
  setTimeout(() => $$(".reveal").forEach((el) => el.classList.add("in")), 1800);
}

/* --------------------------------------------------------------------- boot */
async function boot() {
  wireControls();
  initReveal();
  const skeletons = Array.from({ length: 6 }, () => `<div class="skeleton"></div>`).join("");
  $("#jobGrid").innerHTML = skeletons;

  try {
    const [jobsRes, metaRes] = await Promise.all([
      fetch("data/jobs.json", { cache: "no-store" }),
      fetch("data/meta.json", { cache: "no-store" }),
    ]);
    state.jobs = await jobsRes.json();
    state.meta = await metaRes.json();
  } catch (err) {
    $("#jobGrid").innerHTML = `<div class="empty"><h3>تعذّر تحميل البيانات</h3><p>الملف data/jobs.json غير متاح.</p></div>`;
    console.error(err);
    return;
  }

  state.matchScores = computeMatchScores(state.jobs);
  buildSelects();
  readURL();
  syncControls();
  animateStats();
  renderFeed();
  applyFilters();

  const stamp = state.meta?.generated_at ? new Date(state.meta.generated_at) : null;
  if (stamp) {
    $("#dataStamp").textContent = `آخر استخراج: ${stamp.toLocaleString("ar-EG", { dateStyle: "medium", timeStyle: "short" })}`;
  }

  const jobParam = new URLSearchParams(location.search).get("job");
  if (jobParam) openDrawer(jobParam, { push: false });
}

document.addEventListener("DOMContentLoaded", boot);

/* WIDEDEBUG (temporary) */
if (location.search.includes("debug")) {
  setTimeout(() => {
    const w = document.documentElement.clientWidth;
    const bad = [...document.querySelectorAll("body *")]
      .map((el) => ({ el, r: el.getBoundingClientRect() }))
      .filter(({ r }) => r.width > w + 2 || r.right > w + 2 || r.left < -2)
      .slice(0, 12)
      .map(({ el, r }) => `${el.tagName}.${String(el.className).slice(0, 28)}:w${Math.round(r.width)}:r${Math.round(r.right)}`);
    document.title = `W=${w} SW=${document.documentElement.scrollWidth} BODY=${document.body.scrollWidth} :: ${bad.join(" | ")}`;
  }, 1500);
}
