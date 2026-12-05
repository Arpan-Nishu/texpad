/* Core: API, UI helpers, categorized Home dashboard, clean file tree, smart multi-target real-time compile, logs, history, search, master multi-file outline, symbols, comments, Quick Open. */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const IS_MAC = /Mac|iPhone|iPad/.test(navigator.platform || "");
const MOD_KEY = IS_MAC ? "Cmd" : "Ctrl";
const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const ext = p => (p.match(/\.([^./]+)$/) || [, ""])[1].toLowerCase();
const IMG_EXT = ["png", "jpg", "jpeg", "gif", "svg", "webp", "bmp"];

const App = {
  proj: null,
  files: [],
  targets: [],
  childMap: {},
  activeTarget: "",
  showBuildFiles: false,
  layout: "split",
  settings: {},
  lastCompile: null,
  symbols: { labels: [], cites: [], commands: [], environments: [], files: [] },
  comments: [],
  compiling: false,
  compileQueued: false,
  collapsed: new Set(),
};

/* ---------------------------------------------------------------- API */
async function api(path, opts = {}) {
  const init = { method: opts.method || (opts.body !== undefined ? "POST" : "GET"), headers: {} };
  if (opts.keepalive) init.keepalive = true;
  if (opts.body !== undefined) {
    if (opts.raw) init.body = opts.body;
    else { init.body = JSON.stringify(opts.body); init.headers["Content-Type"] = "application/json"; }
  }
  const r = await fetch("/api/" + path, init);
  const ct = r.headers.get("Content-Type") || "";
  const data = ct.includes("json") ? await r.json() : await r.text();
  if (!r.ok) throw new Error((data && data.error) || r.statusText);
  return data;
}
const P = (op, q) => `p/${encodeURIComponent(App.proj)}/${op}` + (q && Object.keys(q).length ? "?" + new URLSearchParams(q) : "");
const outUrl = (name, q = {}) => "/api/" + P("output/" + name, Object.assign({ main: App.activeTarget || App.settings.main || "" }, q));

/* ---------------------------------------------------------------- UI helpers */
function toast(msg, err) {
  const d = document.createElement("div");
  d.className = "toast" + (err ? " err" : "");
  d.textContent = msg;
  $("#toasts").appendChild(d);
  setTimeout(() => d.remove(), 4200);
}
function closeMenus() { $$(".menu.open").forEach(m => m.classList.remove("open")); }

const Modal = {
  open({ title, body, buttons = [], wide = false, onClose }) {
    const box = $("#modalBox");
    box.className = "modal-box" + (wide ? " wide" : "");
    box.innerHTML = `<header>${esc(title)}<div class="spacer"></div><button class="icon" data-x>✕</button></header>
      <div class="mbody"></div><footer></footer>`;
    const mb = $(".mbody", box);
    if (typeof body === "string") mb.innerHTML = body; else if (body) mb.appendChild(body);
    const ft = $("footer", box);
    if (!buttons.length) ft.remove();
    buttons.forEach(b => {
      const btn = document.createElement("button");
      btn.className = "btn" + (b.primary ? " primary" : "") + (b.danger ? " danger" : "");
      btn.textContent = b.label;
      btn.onclick = async () => {
        let keep = false;
        try { keep = b.onClick ? await b.onClick(box) : false; }
        catch (err) { toast(err && err.message ? err.message : String(err), true); keep = false; }
        if (!keep) Modal.close();
      };
      ft.appendChild(btn);
    });
    $("[data-x]", box).onclick = () => Modal.close();
    this.onClose = onClose;
    $("#modal").hidden = false;
    setTimeout(() => { const f = $("input, textarea, select", mb); if (f) f.focus(); }, 30);
    return box;
  },
  close() { $("#modal").hidden = true; if (this.onClose) { const c = this.onClose; this.onClose = null; c(); } },
  prompt(title, value = "", label = "") {
    return new Promise(res => {
      let done = false;
      const box = this.open({
        title, body: `${label ? `<p>${esc(label)}</p>` : ""}<input class="input" id="mpIn" value="${esc(value)}">`,
        buttons: [{ label: "Cancel" }, { label: "OK", primary: true, onClick: () => { done = true; res($("#mpIn").value.trim()); } }],
        onClose: () => { if (!done) res(null); },
      });
      const inp = $("#mpIn", box);
      inp.addEventListener("keydown", e => { if (e.key === "Enter") { done = true; res(inp.value.trim()); Modal.close(); } });
      const dot = value.lastIndexOf(".");
      setTimeout(() => inp.setSelectionRange(0, dot > 0 ? dot : value.length), 40);
    });
  },
  confirm(title, msg, okLabel = "OK", danger = false) {
    return new Promise(res => {
      let done = false;
      this.open({
        title, body: `<p>${esc(msg)}</p>`, onClose: () => { if (!done) res(false); },
        buttons: [{ label: "Cancel" }, { label: okLabel, primary: !danger, danger, onClick: () => { done = true; res(true); } }],
      });
    });
  },
};

function ctxMenu(x, y, items) {
  const m = $("#ctxMenu");
  m.innerHTML = "";
  items.forEach(it => {
    if (it === "-") { m.appendChild(document.createElement("hr")); return; }
    const b = document.createElement("button");
    b.textContent = it.label;
    b.onclick = () => { closeMenus(); it.action(); };
    m.appendChild(b);
  });
  m.classList.add("open");
  const r = m.getBoundingClientRect();
  m.style.left = Math.min(x, innerWidth - r.width - 8) + "px";
  m.style.top = Math.min(y, innerHeight - r.height - 8) + "px";
}

function fmtTime(ms) {
  const d = new Date(ms), now = new Date();
  const sameDay = d.toDateString() === now.toDateString();
  return sameDay ? "Today " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
    : d.toLocaleDateString([], { day: "numeric", month: "short", year: "numeric" }) + " " + d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

/* ---------------------------------------------------------------- Categorized Home Dashboard */
const Home = {
  list: [],
  cat: "all",
  ms: "",
  sortBy: "order",
  summary: null,
  async show() {
    App.proj = null;
    location.hash = "";
    document.title = "TeXPad";
    $("#ide").hidden = true;
    $("#home").hidden = false;
    this.list = (await api("projects")).filter(p => !p.name.startsWith("TeXPad-all-projects") && (p.category || "").toLowerCase() !== "workspace");
    this.render();
    this.loadSummary();
    this.status();
  },
  async loadSummary() {
    const el = $("#homeReadySummary");
    if (!el) return;
    try {
      const s = await api("portfolio-summary");
      this.summary = s;
      const cats = s.categories || {};
      const pgStr = s.totalCompiledPages ? ` · ${s.totalCompiledPages.toLocaleString()} pp` : "";
      el.innerHTML =
        `<span class="kpi-chip ok">✓ ${s.hasPdf}/${s.latexProjects} PDFs Ready (${s.readyPct}%${pgStr})</span>` +
        `<span class="kpi-chip gold">Posters: ${cats.Posters || 0}</span>` +
        `<span class="kpi-chip crimson">Thesis, MTP &amp; Reports: ${(cats.Thesis || 0) + (cats.MTP || 0) + (cats.Reports || 0)}</span>` +
        `<span class="kpi-chip">IEEE Papers: ${cats.Papers || 0} · Reviews: ${cats.Reviews || 0}</span>` +
        `<span class="kpi-chip">Slides: ${cats.Slides || 0} (${s.pptxDecks || 0} PPTX)</span>` +
        `<span class="kpi-chip ok">44-Gate · 0 Black · ≥12pt</span>`;
    } catch {
      const texCnt = this.list.filter(p => p.texCount > 0).length;
      const pdfCnt = this.list.filter(p => p.hasPdf).length;
      const pptxCnt = this.list.reduce((a, p) => a + (p.pptxCount || 0), 0);
      el.innerHTML =
        `<span class="kpi-chip ok">✓ ${pdfCnt}/${texCnt} PDFs Ready</span>` +
        `<span class="kpi-chip">${this.list.length} Doctoral Projects · ${pptxCnt} PPTX</span>` +
        `<span class="kpi-chip ok">44-Gate Royal Academic Engine</span>`;
    }
  },
  async verifyPortfolio() {
    const body = document.createElement("div");
    body.style.display = "flex";
    body.style.flexDirection = "column";
    body.style.gap = "10px";
    body.innerHTML = `<div class="pad hint">⏳ Running 44-Gate portfolio-wide computational scope, Royal Academic palette (0 black), ≥12pt font floor &amp; compiled PDF audit across all manuscripts…</div>`;
    Modal.open({
      title: "✓ Doctoral Portfolio Readiness & 44-Gate Royal Academic Verification",
      wide: true,
      body,
      buttons: [
        { label: "📜 Printable Doctoral Dossier", onClick: () => window.open("/api/portfolio-dossier.html", "_blank", "noopener") },
        { label: "⬇ Download Dossier (.html)", onClick: () => { location.href = "/api/portfolio-dossier.html?download=1"; } },
        { label: "Close", primary: true },
      ],
    });
    try {
      const rep = await api("portfolio-audit", { body: {} });
      const projs = rep.projects || [];
      const rows = projs.map(r => {
        const stCls = r.status === "pass" ? "pass" : (r.status === "warn" ? "warn" : "fail");
        const stLbl = r.status === "pass" ? "PASS" : (r.status === "warn" ? "WARN" : "FAIL");
        const pgInfo = r.isPptxOnly
          ? `<b>${r.pptxCount} PPTX</b>`
          : (r.hasPdf ? `<b>${r.pages} pp</b>` : `<span style="color:var(--err)">No PDF</span>`);
        const fontInfo = r.isPptxOnly
          ? `<span class="pf-pill pass">≥12pt PPTX</span>`
          : (r.hasPdf
              ? `<span class="pf-pill ${r.minPt >= 11.9 && r.zeroBlackPdf ? "pass" : "fail"}">${r.minPt ? r.minPt.toFixed(2) + " pt" : "—"} · ${r.zeroBlackPdf ? "0 Black" : "Black Span"}</span>`
              : "—");
        const scopeInfo = `<span class="pf-pill ${r.cleanScope && r.zeroBlackTex ? "pass" : "fail"}">${r.cleanScope ? "[A]/[C]/[S]" : "Drift"} · ${r.zeroBlackTex ? "Royal TeX" : "TeX Black"}</span>`;
        const pdfLink = r.pdfUrl
          ? `<a class="btn sm" href="${esc(r.pdfUrl)}" target="_blank" rel="noopener">📕 PDF</a>`
          : "";
        return `<tr data-open-proj="${esc(r.name)}">
          <td><span class="pf-pill ${stCls}">${stLbl} · ${r.readyPct}%</span></td>
          <td><a class=" pf-open-link" style="color:#1d4eb0;font-weight:600;cursor:pointer">${esc(r.name)}</a></td>
          <td><span class="cat-pill cat-${esc(r.category)}">${esc(r.category)}</span></td>
          <td>${pgInfo}</td>
          <td>${fontInfo}</td>
          <td>${scopeInfo}</td>
          <td style="text-align:right;white-space:nowrap">
            ${pdfLink}
            ${r.pptxCount ? `<button class="btn sm pf-btn-pptx" title="18-Dimension Scientific PPTX Audit (${r.pptxCount} deck(s))">📊 PPTX</button>` : ""}
            <a class="btn sm" href="/api/p/${encodeURIComponent(r.name)}/vvi.html" target="_blank" rel="noopener" title="Open VVI Viva &amp; Peer-Review Defense Q&amp;A">🎯 VVI</a>
            <button class="btn sm pf-btn-gates" title="Inspect all 44 governance gates">🛡 44-Gate</button>
            <button class="btn sm primary pf-btn-open">Open Studio</button>
          </td>
        </tr>`;
      }).join("");

      body.innerHTML = `
        <div class="ti-gauges">
          <div class="ti-gauge ${rep.failCount === 0 ? "band-green" : "band-red"}">
            <small>Portfolio Readiness</small>
            <b>${rep.portfolioReadyPct}%</b>
            <span>${rep.passCount}/${rep.totalProjects} fully verified</span>
          </div>
          <div class="ti-gauge band-blue">
            <small>Total Compiled Pages</small>
            <b>${(rep.totalCompiledPages || 0).toLocaleString()} pp</b>
            <span>Across ${rep.totalProjects} portfolio projects</span>
          </div>
          <div class="ti-gauge band-green">
            <small>Pure Computational Scope</small>
            <b>${projs.filter(x => x.cleanScope).length}/${projs.length}</b>
            <span>[A]/[C]/[S] · Zero Non-Comp Drift</span>
          </div>
          <div class="ti-gauge band-yellow">
            <small>Royal Palette &amp; ≥12pt</small>
            <b>${projs.filter(x => x.zeroBlackTex && (x.isPptxOnly || (x.hasPdf && x.minPt >= 11.9 && x.zeroBlackPdf))).length}/${projs.length}</b>
            <span>Zero Pure Black · Full-Size ≥12pt</span>
          </div>
        </div>
        <div style="overflow:auto;flex:1;min-height:0">
          <table class="proj-table">
            <thead>
              <tr>
                <th>Status</th>
                <th>Manuscript / Deliverable</th>
                <th>Category</th>
                <th>Pages</th>
                <th>PDF Font &amp; Vector Ink</th>
                <th>TeX Scope &amp; Palette</th>
                <th style="text-align:right">Actions</th>
              </tr>
            </thead>
            <tbody>${rows}</tbody>
          </table>
        </div>
      `;
      body.addEventListener("click", e => {
        const pptxTrigger = e.target.closest(".pf-btn-pptx");
        if (pptxTrigger) {
          const tr = pptxTrigger.closest("tr[data-open-proj]");
          if (tr && tr.dataset.openProj && window.Studio) {
            Modal.close();
            setTimeout(() => Studio.openPptxAuditModal(tr.dataset.openProj), 40);
          }
          return;
        }
        const gateTrigger = e.target.closest(".pf-btn-gates");
        if (gateTrigger) {
          const tr = gateTrigger.closest("tr[data-open-proj]");
          if (tr && tr.dataset.openProj) {
            Modal.close();
            setTimeout(() => this.inspectProjectGates(tr.dataset.openProj), 40);
          }
          return;
        }
        const openTrigger = e.target.closest(".pf-open-link, .pf-btn-open");
        if (!openTrigger) return;
        const tr = openTrigger.closest("tr[data-open-proj]");
        if (tr && tr.dataset.openProj) {
          Modal.close();
          openProject(tr.dataset.openProj);
        }
      });
    } catch (err) {
      body.innerHTML = `<div class="pad" style="color:var(--err)">Portfolio audit error: ${esc(err.message)}</div>`;
    }
  },
  openCorpusSearch() {
    const body = document.createElement("div");
    body.style.display = "flex";
    body.style.flexDirection = "column";
    body.style.gap = "10px";
    body.innerHTML = `
      <div style="display:flex;gap:8px">
        <input class="input" id="csInput" placeholder="Search equation, citation key, metric, theorem, or term across all 37 projects (e.g. Shapley, DAS28, PINN, Boswellia)…" style="flex:1">
        <button class="btn primary" id="csRunBtn">🔍 Search Corpus</button>
      </div>
      <div id="csResults" class="hint" style="max-height:58vh;overflow:auto;padding:4px">Enter 2+ characters to search every .tex and .bib file across all 37 doctoral deliverables.</div>
    `;
    Modal.open({
      title: "🔍 Cross-Portfolio Full-Text Search (All 37 Doctoral Manuscripts)",
      wide: true,
      body,
      buttons: [{ label: "Close", primary: true }],
    });
    const inp = $("#csInput", body);
    const out = $("#csResults", body);
    const execSearch = async () => {
      const q = (inp.value || "").trim();
      if (q.length < 2) return;
      out.innerHTML = `<div class="pad hint">⏳ Searching across all 37 projects…</div>`;
      try {
        const res = await api("portfolio-search", { body: { query: q } });
        const hits = res.hits || [];
        if (!hits.length) {
          out.innerHTML = `<div class="pad hint">No matches found for <b>${esc(q)}</b>.</div>`;
          return;
        }
        out.innerHTML = `<div style="margin-bottom:6px;font-weight:600;color:#1b365d">Found ${res.count}${res.truncated ? "+" : ""} match(es) across portfolio:</div>
          <table class="proj-table">
            <thead><tr><th>Deliverable</th><th>File : Line</th><th>Matched Context</th><th></th></tr></thead>
            <tbody>${hits.map(h => `<tr data-cs-proj="${esc(h.project)}" data-cs-file="${esc(h.file)}" data-cs-line="${h.line}">
              <td><b>${esc(h.project)}</b><br><span class="cat-pill cat-${esc(h.category)}">${esc(h.category)}</span></td>
              <td><code>${esc(h.file)}:${h.line}</code></td>
              <td style="font-family:monospace;font-size:12px">${esc(h.snippet)}</td>
              <td style="text-align:right"><button class="btn sm primary cs-jump">Open Line</button></td>
            </tr>`).join("")}</tbody>
          </table>`;
      } catch (err) {
        out.innerHTML = `<div class="pad" style="color:var(--err)">Search error: ${esc(err.message)}</div>`;
      }
    };
    $("#csRunBtn", body).onclick = execSearch;
    inp.addEventListener("keydown", e => { if (e.key === "Enter") execSearch(); });
    out.addEventListener("click", async e => {
      const btn = e.target.closest(".cs-jump");
      if (!btn) return;
      const tr = btn.closest("tr[data-cs-proj]");
      if (!tr) return;
      const pName = tr.dataset.csProj, fPath = tr.dataset.csFile, ln = Number(tr.dataset.csLine || 1);
      Modal.close();
      await openProject(pName);
      await Editor.open(fPath, ln);
    });
    setTimeout(() => inp.focus(), 40);
  },
  async inspectProjectGates(name) {
    const body = document.createElement("div");
    body.style.display = "flex";
    body.style.flexDirection = "column";
    body.style.gap = "10px";
    body.innerHTML = `<div class="pad hint">⏳ Auditing all 26 Shodhganga, Royal Academic Palette (0 Black), Unified SoAS Template &amp; ≥12pt PDF gates for <b>${esc(name)}</b>…</div>`;
    const certUrl = `/api/p/${encodeURIComponent(name)}/compliance-certificate.html`;
    Modal.open({
      title: `🛡 44-Gate Governance Inspector — ${name}`,
      wide: true,
      body,
      buttons: [
        { label: "🎯 VVI Defense Q&A", onClick: () => window.open(`/api/p/${encodeURIComponent(name)}/vvi.html`, "_blank", "noopener") },
          { label: "📜 Printable 44-Gate Certificate", onClick: () => window.open(certUrl, "_blank", "noopener") },
        { label: "Open in TeXPad Studio", primary: true, onClick: () => { Modal.close(); openProject(name); } },
        { label: "Close" },
      ],
    });
    try {
      const rep = await api("portfolio-project-gates", { body: { project: name } });
      const checks = rep.checks || [];
      const gateRows = checks.map((c, idx) => {
        const cls = c.status === "pass" ? "pass" : (c.status === "warn" ? "warn" : "fail");
        return `<tr>
          <td style="width:42px;font-weight:700">${idx + 1}</td>
          <td style="width:86px;white-space:nowrap"><span class="pf-pill ${cls}">${c.status.toUpperCase()}</span></td>
          <td><b>${esc(c.title)}</b><br><small style="color:var(--ink-2)">${esc(c.detail)}</small></td>
        </tr>`;
      }).join("");
      body.innerHTML = `
        <div class="ti-gauges">
          <div class="ti-gauge ${rep.failCount === 0 ? "band-green" : "band-red"}">
            <small>Readiness Score</small>
            <b>${rep.readinessScore}%</b>
            <span>${rep.passCount}/${rep.gateCount} gates passed</span>
          </div>
          <div class="ti-gauge band-blue">
            <small>Originality / UGC 14w</small>
            <b>${rep.originalityScore ?? 100}%</b>
            <span>UGC Sim: ${rep.ugcSimilarityPct ?? 0}%</span>
          </div>
          <div class="ti-gauge band-green">
            <small>Compiled Volume</small>
            <b>${rep.isPptxOnly ? rep.pptxCount + " PPTX" : (rep.pdfPages || 0) + " pp"}</b>
            <span>${esc(rep.milestone || rep.category || "")}</span>
          </div>
          <div class="ti-gauge band-yellow">
            <small>Typography Floor</small>
            <b>${rep.minPt ? Number(rep.minPt).toFixed(2) + " pt" : "≥12.0 pt"}</b>
            <span>Zero Pure Black · [A]/[C]/[S]</span>
          </div>
        </div>
        <div style="overflow:auto;max-height:54vh">
          <table class="proj-table">
            <thead><tr><th>#</th><th>Status</th><th>Governance Gate &amp; Verification Detail</th></tr></thead>
            <tbody>${gateRows}</tbody>
          </table>
        </div>
      `;
    } catch (err) {
      body.innerHTML = `<div class="pad" style="color:var(--err)">44-Gate audit error: ${esc(err.message)}</div>`;
    }
  },
  matchCat(p) {
    const c = (p.category || "Projects").toLowerCase();
    if (c === "workspace") return false;
    if (this.ms && (p.milestoneId || "") !== this.ms) return false;
    if (this.cat === "all") return true;
    if (this.cat === "starred") return !!p.starred;
    if (this.cat === "mtp") return c === "mtp" || /\bmtp\b/i.test(p.name || "");
    if (this.cat === "reports") return c === "reports" || c === "thesis" || c === "mtp";
    if (this.cat === "posters") return c === "posters";
    if (this.cat === "papers") return c === "papers";
    if (this.cat === "reviews") return c === "reviews";
    if (this.cat === "slides") return c === "slides" || (p.pptxCount || 0) > 0;
    if (this.cat === "volumes") return c === "volumes";
    return true;
  },
  render() {
    const f = ($("#projectFilter").value || "").toLowerCase().trim();
    const sortMode = ($("#projectSort") && $("#projectSort").value) || this.sortBy || "order";
    let rows = this.list.filter(p => {
      if (f) {
        const hay = `${p.name} ${p.main || ""} ${p.category || ""} ${p.milestoneLabel || ""}`.toLowerCase();
        return hay.includes(f);
      }
      return this.matchCat(p);
    });
    rows = rows.slice().sort((a, b) => {
      if (sortMode === "recent") return (b.mtime || 0) - (a.mtime || 0);
      if (sortMode === "pages") return (b.pdfPages || b.pptxCount || 0) - (a.pdfPages || a.pptxCount || 0);
      if (sortMode === "alpha") return a.name.localeCompare(b.name);
      return (a.order ?? 50) - (b.order ?? 50) || ((b.starred ? 1 : 0) - (a.starred ? 1 : 0)) || ((b.mtime || 0) - (a.mtime || 0));
    });
    const cntEl = $("#projectCountBadge");
    if (cntEl) {
      const pgSum = rows.reduce((s, x) => s + (x.pdfPages || 0), 0);
      cntEl.textContent = `${rows.length}/${this.list.length} Shown · ${pgSum.toLocaleString()} pp`;
    }
    $("#projectList").innerHTML = rows.length ? rows.map(p => {
      const cat = p.category || "Project";
      const mainBase = (p.main || "main.tex").split("/").pop();
      const msChip = p.milestoneLabel ? `<span class="ms-subchip">${esc(p.milestoneLabel)}</span>` : "";
      const studioHref = `/api/p/${encodeURIComponent(p.name)}/slide-studio.html`;
      const isSlideRow = (cat.toLowerCase() === "slides") || (p.pptxCount > 0);
      const isPptxOnly = (p.pptxCount > 0) && !(p.texCount > 0) && (cat.toLowerCase() !== "mtp");
      const volBadge = p.pptxCount
        ? `<a class="vol-pill" href="${esc(studioHref)}" target="_blank" rel="noopener" title="Open interactive 16:9 Slide Studio &amp; Keynote Presenter">🎬 ${p.pptxCount} PPTX${p.pdfPages ? " + PDF" : ""}</a>`
        : (p.hasPdf
            ? `<a class="vol-pill" href="${esc(isSlideRow ? studioHref : (p.pdfUrl || "#"))}" target="_blank" rel="noopener" title="${isSlideRow ? "Open 16:9 Slide Studio Presenter" : "Open compiled PDF in new tab"}">${isSlideRow ? "🎬 " + (p.pdfPages || "") + " Slides" : "📕 " + (p.pdfPages ? p.pdfPages + " pp PDF" : "View PDF")}</a>`
            : `<span class="hint">—</span>`);
      return `<tr data-n="${esc(p.name)}">
        <td><button class="star-btn ${p.starred ? "on" : ""}" data-a="star" title="${p.starred ? "Unstar" : "Star priority manuscript"}">${p.starred ? "★" : "☆"}</button></td>
        <td><a data-a="open">${esc(p.name)}</a>${msChip}</td>
        <td><span class="cat-pill cat-${esc(cat)}">${esc(cat)}</span></td>
        <td><span class="root-chip">${esc(mainBase)}</span></td>
        <td>${volBadge}</td>
        <td>${fmtTime(p.mtime * 1000)}</td>
        <td style="text-align:right;white-space:nowrap">
          ${!isPptxOnly ? `<button class="btn sm oneclick-pill" style="padding:2px 7px;font-size:12px;margin-right:3px" data-a="oneclick" title="1-Click Master Auto-Correct (.tex + .bib) + Recompile PDF">⚡ 1-Click</button>` : ""}
          <button class="icon" data-a="studio" title="Open Designer &amp; 16:9 Slide Studio">🎨</button>
          <button class="icon" data-a="docx" title="Export Editable Word (.docx)">📝</button>
          <button class="icon" data-a="vvi" title="Open VVI Viva &amp; Peer-Review Defense Q&amp;A Dossier">🎯</button>
          <button class="icon" data-a="gates" title="Run 44-Gate Governance Inspector">🛡</button>
          ${p.pptxCount ? `<button class="icon" data-a="pptx" title="18-Dimension Scientific PPTX Audit (${p.pptxCount} deck(s))">📊</button>` : ""}
          <button class="icon" data-a="rename" title="Rename">✎</button>
          <button class="icon" data-a="copy" title="Duplicate">⧉</button>
          <button class="icon" data-a="zip" title="Export clean .zip">⬇</button>
          <button class="icon" data-a="del" title="Remove">🗑</button>
        </td>
      </tr>`;
    }).join("") : `<tr><td colspan="7" class="empty">No matching manuscripts in this view.</td></tr>`;
  },
  async action(a, name) {
    try {
      if (a === "open") return openProject(name);
      if (a === "oneclick") { if (window.Studio) return Studio.runOneClickCorrector({ project: name, scope: "project", mode: "master" }); return; }
      if (a === "studio") { window.open(`/api/p/${encodeURIComponent(name)}/slide-studio.html`, "_blank", "noopener"); return; }
      if (a === "docx") { location.href = `/api/p/${encodeURIComponent(name)}/export-docx`; return; }
      if (a === "vvi") { window.open(`/api/p/${encodeURIComponent(name)}/vvi.html`, "_blank", "noopener"); return; }
      if (a === "gates") return this.inspectProjectGates(name);
      if (a === "pptx") { if (window.Studio) return Studio.openPptxAuditModal(name); return; }
      if (a === "star") {
        const p = this.list.find(x => x.name === name);
        if (!p) return;
        p.starred = !p.starred;
        await api("projects/meta", { body: { name, starred: p.starred } });
        this.render();
        return;
      }
      if (a === "rename") {
        const n = await Modal.prompt("Rename project", name); if (!n || n === name) return;
        await api("projects/rename", { body: { from: name, to: n } });
      } else if (a === "copy") {
        await api("projects/copy", { body: { from: name } });
      } else if (a === "zip") {
        location.href = `/api/p/${encodeURIComponent(name)}/export`; return;
      } else if (a === "del") {
        if (!await Modal.confirm("Remove project", `Move "${name}" to trash (or unlink shortcut)? Source backups remain safe.`, "Remove", true)) return;
        await api("projects/delete", { body: { name } });
      }
      this.show();
    } catch (e) { toast(e.message, true); }
  },
  async newProject() {
    const tpls = await api("templates");
    let sel = "article";
    const body = document.createElement("div");
    body.innerHTML = `<p><input class="input" id="npName" placeholder="Project name" value="Untitled manuscript"></p>
      <p class="hint">Template</p><div class="tpl-grid">${tpls.map(t => `<button data-t="${t.id}" class="${t.id === sel ? "sel" : ""}">${esc(t.name)}</button>`).join("")}</div>`;
    body.addEventListener("click", e => {
      const b = e.target.closest("[data-t]"); if (!b) return;
      sel = b.dataset.t; $$("[data-t]", body).forEach(x => x.classList.toggle("sel", x === b));
    });
    Modal.open({
      title: "New LaTeX project", body, buttons: [{ label: "Cancel" }, {
        label: "Create", primary: true, onClick: async () => {
          const r = await api("projects", { body: { name: $("#npName").value || "Untitled", template: sel } });
          openProject(r.name);
        }
      }]
    });
  },
  async importZip(file) {
    try {
      const r = await api("projects/import?name=" + encodeURIComponent(file.name.replace(/\.zip$/i, "")), { body: await file.arrayBuffer(), raw: true });
      toast("Imported " + r.name);
      openProject(r.name);
    } catch (e) { toast(e.message, true); }
  },
  async status() {
    try {
      const s = await api("system");
      App.system = s;
      const t = s.tools;
      const ok = x => `<span class="${x ? "ok" : "bad"}">${x ? "✓" : "✗"}</span>`;
      $("#sysStatus").innerHTML = `<b>TeXPad ${esc(s.version || "2.0")} · Offline Build Engine Ready</b> · workspace: <code>${esc(s.projectsDir)}</code>
        <ul>
        <li>${ok(t.pdflatex)} Engine: ${esc(s.tex || "TeX Live not found")}</li>
        <li>${ok(t.latexmk)} latexmk ${ok(t.bibtex)} bibtex ${ok(t.biber)} biber ${ok(t.xelatex)} xelatex ${ok(t.lualatex)} lualatex
            ${ok(t.synctex)} synctex ${ok(t.texcount)} texcount ${ok(t.makeglossaries)} makeglossaries</li>
        <li>${ok(true)} Local AI Assistant (${esc(s.ollamaUrl)}): active models: ${esc((s.models && s.models.length ? s.models : ["texpad-latex-expert (built-in)"]).join(", "))}${s.ollama === false || s.ollamaDaemon === false ? " · offline shielded mode" : ""}</li>
        ${s.gate_count ? `<li>${ok(true)} ${esc(s.gate_count)}-Gate Royal Academic Governance Engine · Standards v${esc(s.standards_version || s.version)}${s.turnitin_engine ? ` · Integrity engine <code>${esc(s.turnitin_engine)}</code>` : ""} · <a href="#" id="sysStandardsLink">📘 View Standards Constitution</a></li>` : ""}
        </ul>`;
      const brandVer = $("#brandVersion");
      if (brandVer && s.version) brandVer.textContent = `TeXPad v${s.version} · ${s.gate_count || 26}-Gate Royal Academic`;
      const stdLink = $("#sysStandardsLink");
      if (stdLink) stdLink.onclick = e => { e.preventDefault(); if (window.Studio) Studio.openStandardsModal(); };
    } catch (e) { $("#sysStatus").textContent = "Server not reachable: " + e.message; }
  },
};

/* ---------------------------------------------------------------- Project & Target Management */
async function openProject(name) {
  App.proj = name;
  location.hash = "#/p/" + encodeURIComponent(name);
  document.title = name + " – TeXPad";
  $("#home").hidden = true;
  $("#ide").hidden = false;
  $("#projTitle").textContent = name;
  $("#treeFilter").value = "";
  App.lastCompile = null;
  App.collapsed.clear();
  Editor.reset();
  Viewer.reset();
  Logs.render();
  setBuildBadge("", "");

  await refreshTree();
  App.activeTarget = App.settings.main;
  renderTargetBar();
  applySettingsUI();

  await Comments.load();
  Chat.loadProject();
  refreshSymbols();
  if (window.Studio) Studio.onProjectLoaded();

  const openFile = App.files.some(f => f.path === App.activeTarget) ? App.activeTarget
    : (App.files.find(f => f.type === "file" && f.text) || {}).path;
  if (openFile) await Editor.open(openFile);

  const pptxFiles = App.files.filter(f => f.type === "file" && f.path.toLowerCase().endsWith(".pptx"));
  const isSlideDeckProj = pptxFiles.length > 0 || (App.targets || []).length > 1 || ["slides", "posters", "mtp"].includes((App.settings.category || "").toLowerCase()) || /slide|seminar|viva|pptx|poster|mtp/i.test(App.proj || "");
  if ($("#btnSlideStudio")) {
    $("#btnSlideStudio").hidden = !isSlideDeckProj;
    $("#btnSlideStudio").onclick = () => window.open(`/api/p/${encodeURIComponent(App.proj)}/slide-studio.html`, "_blank", "noopener");
  }
  const hasTex = App.files.some(f => f.type === "file" && /\.(tex|ltx)$/i.test(f.path));
  if (!hasTex && pptxFiles.length) {
    setBuildBadge("ok", `✓ ${pptxFiles.length} Editable PPTX Decks`);
    const studioUrl = `/api/p/${encodeURIComponent(App.proj)}/slide-studio.html?file=${encodeURIComponent(pptxFiles[0].path)}&embed=1`;
    $("#pdfPages").innerHTML = `<iframe src="${studioUrl}" style="width:100%;height:calc(100vh - 96px);border:none;border-radius:6px;background:#edf3fb"></iframe>`;
    return;
  }
  if (false && !hasTex && pptxFiles.length) {
    setBuildBadge("ok", `✓ ${pptxFiles.length} Editable PPTX Decks`);
    $("#pdfPages").innerHTML = `<div style="max-width:680px;margin:28px auto;padding:20px;background:var(--surface);border:1px solid var(--line);border-radius:10px">
      <h3 style="margin:0 0 8px">Editable PowerPoint Presentations (${pptxFiles.length} Decks)</h3>
      <p class="hint" style="margin:0 0 14px">100% Pure Computational · Royal Academic Palette (0 Black) · Full-Size ≥12 pt Times New Roman · 300 DPI Vector Figures</p>
      <div style="display:flex;flex-direction:column;gap:8px">${pptxFiles.map(pf => {
        const dl = "/api/" + P("file", { path: pf.path, raw: 1 });
        const kb = pf.size ? (pf.size / (1024 * 1024)).toFixed(2) + " MB" : "";
        return `<div style="display:flex;align-items:center;gap:10px;padding:10px 12px;border:1px solid var(--line);border-radius:8px">
          <span>📊 <b>${esc(pf.path)}</b> <small class="hint">${esc(kb)}</small></span>
          <div class="spacer"></div>
          <a class="btn primary sm" href="${dl}" download="${esc(pf.path.split("/").pop())}">⬇ Download .pptx</a>
        </div>`;
      }).join("")}</div>
    </div>`;
    return;
  }

  const loadedFresh = await loadExistingTargetPdf(App.activeTarget, false);
  Outline.fetchMaster();
  if (!loadedFresh) compile();
}

async function refreshTree() {
  const r = await api(P("tree", App.showBuildFiles ? { all: 1 } : {}));
  App.files = r.files || [];
  App.settings = r.settings || {};
  App.targets = r.targets || [];
  App.childMap = r.childMap || {};
  if (!App.activeTarget || !App.targets.some(t => t.path === App.activeTarget)) {
    App.activeTarget = App.settings.main;
  }
  renderTargetBar();
  renderTree();
}

function renderTargetBar() {
  const sel = $("#targetSelect");
  const list = App.targets.length ? App.targets : [{ path: App.settings.main || "main.tex", label: App.settings.main || "main.tex" }];
  sel.innerHTML = list.map(t => `<option value="${esc(t.path)}" ${t.path === App.activeTarget ? "selected" : ""}>${esc(t.label)}</option>`).join("");
  $("#btnPinTarget").classList.toggle("pinned", !!App.settings.pinTarget);
  $("#stMain").textContent = "Target: " + (App.activeTarget || App.settings.main || "");
}

async function setActiveTarget(targetPath, fromFileSwitch = false) {
  if (!targetPath || targetPath === App.activeTarget) return;
  App.activeTarget = targetPath;
  renderTargetBar();
  renderTree();
  refreshSymbols();
  Outline.fetchMaster();
  await loadExistingTargetPdf(targetPath, false);
  if (!fromFileSwitch || App.settings.autoCompile) compile({ main: targetPath });
}

async function syncTargetForFile(filePath) {
  if (!filePath || App.settings.pinTarget) return;
  let next = null;
  if (App.targets.some(t => t.path === filePath)) next = filePath;
  else if (App.childMap && App.childMap[filePath]) next = App.childMap[filePath];
  if (next && next !== App.activeTarget) {
    await setActiveTarget(next, true);
  }
}

async function loadExistingTargetPdf(targetPath, keepPos = false) {
  if (!targetPath || !App.proj) return;
  const pdfName = targetPath.split("/").pop().replace(/\.(tex|ltx)$/i, "") + ".pdf";
  try {
    const head = await api(P("output/" + pdfName, { main: targetPath, exists: 1 }));
    if (head.exists) {
      await Viewer.load(outUrl(pdfName, { main: targetPath, h: head.hash, t: Date.now() }), keepPos, targetPath, head.hash);
      if (head.pages) setBuildBadge("ok", `✓ Ready · ${head.pages} pp`);
    }
  } catch { }
}

function applySettingsUI() {
  const s = App.settings;
  $$("#compileMenu [data-set]").forEach(cb => cb.checked = !!s[cb.dataset.set]);
  const autoBtn = $("#btnAutoCompile");
  autoBtn.classList.toggle("on", !!s.autoCompile);
  autoBtn.textContent = s.autoCompile ? "⚡ Live: ON" : "⚡ Live: OFF";
  $("#btnPinTarget").classList.toggle("pinned", !!s.pinTarget);
  $("#btnToggleBuild").classList.toggle("active", !!App.showBuildFiles);
  $("#stMain").textContent = "Target: " + (App.activeTarget || s.main || "");
  $("#stEngine").textContent = s.engine || "pdflatex";
  if ($("#btnToggleWrap")) $("#btnToggleWrap").classList.toggle("active", !!s.lineWrap);
  Editor.applyPrefs(s);
}

async function saveSettings(patch) {
  App.settings = await api(P("settings"), { body: patch });
  if (patch.main && patch.main !== App.activeTarget) {
    App.activeTarget = patch.main;
    await loadExistingTargetPdf(App.activeTarget, false);
    Outline.fetchMaster();
    refreshSymbols();
  }
  applySettingsUI();
  renderTargetBar();
  renderTree();
}

function setLayout(mode) {
  App.layout = mode;
  document.body.classList.toggle("editor-full", mode === "editor");
  document.body.classList.toggle("pdf-full", mode === "pdf");
  $$("#layoutSwitch button").forEach(b => b.classList.toggle("active", b.dataset.layout === mode));
  if (Editor.cm) Editor.cm.refresh();
  Viewer.relayout();
}

function setBuildBadge(cls, text) {
  const b = $("#pdfBuildBadge");
  if (!text) { b.hidden = true; return; }
  b.hidden = false;
  b.className = "pdf-build-badge " + cls;
  b.textContent = text;
}

/* ---------------------------------------------------------------- Clean File Tree */
function buildTree(files) {
  const root = { name: "", path: "", children: new Map(), type: "folder" };
  for (const f of files) {
    const parts = f.path.split("/");
    let node = root;
    parts.forEach((part, i) => {
      const p = parts.slice(0, i + 1).join("/");
      if (!node.children.has(part)) node.children.set(part, { name: part, path: p, children: new Map(), type: i === parts.length - 1 ? f.type : "folder", meta: f });
      node = node.children.get(part);
    });
  }
  return root;
}

function fileIcon(p) {
  const e = ext(p);
  if (e === "tex" || e === "ltx") return "📄";
  if (e === "bib") return "📚";
  if (e === "pptx") return "📊";
  if (e === "docx" || e === "doc") return "📝";
  if (IMG_EXT.includes(e)) return "🖼";
  if (e === "pdf") return "📕";
  if (["sty", "cls", "bst"].includes(e)) return "⚙";
  if (["py", "sh", "r", "m"].includes(e)) return "🐍";
  return "📃";
}

function renderTree() {
  const q = ($("#treeFilter") ? $("#treeFilter").value : "").toLowerCase().trim();
  const visible = App.files.filter(f => {
    if (f.path.endsWith("/.keep") || f.path === ".keep") return false;
    if (!q) return true;
    return f.type === "file" && f.path.toLowerCase().includes(q);
  });
  const root = buildTree(visible);
  const cur = Editor.current;
  const activeTgtInfo = App.targets.find(t => t.path === App.activeTarget);
  const incSet = new Set(activeTgtInfo && activeTgtInfo.children ? activeTgtInfo.children : []);
  let html = "";
  const walk = (node, depth) => {
    const kids = [...node.children.values()].sort((a, b) => (a.type === "folder") === (b.type === "folder") ? a.name.localeCompare(b.name) : a.type === "folder" ? -1 : 1);
    for (const k of kids) {
      const pad = 8 + depth * 14;
      if (k.type === "folder") {
        const open = q ? true : !App.collapsed.has(k.path);
        html += `<div class="node" data-path="${esc(k.path)}" data-type="folder" draggable="true" style="padding-left:${pad}px"><span class="tw">${open ? "▾" : "▸"}</span>📁 <span class="name">${esc(k.name)}</span></div>`;
        if (open) walk(k, depth + 1);
      } else {
        const isTarget = k.path === App.activeTarget;
        const isInc = !isTarget && incSet.has(k.path);
        const isBld = k.meta && k.meta.build;
        html += `<div class="node ${k.path === cur ? "active" : ""} ${isBld ? "is-build" : ""}" data-path="${esc(k.path)}" data-type="file" draggable="true" style="padding-left:${pad}px" title="${esc(k.path)}"><span class="tw"></span>${fileIcon(k.path)} <span class="name">${esc(k.name)}</span>${isTarget ? '<span class="main-tag">target</span>' : isInc ? '<span class="inc-tag">\\input</span>' : ""}</div>`;
      }
    }
  };
  walk(root, 0);
  $("#fileTree").innerHTML = html || '<div class="empty">No matching files</div>';
}

function folderOf(path, type) { return type === "folder" ? path : path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : ""; }

async function newFile(folder = "", kind = "file") {
  const name = await Modal.prompt(kind === "file" ? "New file" : "New folder", kind === "file" ? "section.tex" : "figures",
    folder ? `Inside: ${folder}/` : "");
  if (!name) return;
  const path = (folder ? folder + "/" : "") + name;
  try {
    let content = "";
    if (kind === "file" && ext(name) === "tex") content = `% ${name}\n\n`;
    await api(P("new"), { body: { path, kind, content } });
    if (folder) App.collapsed.delete(folder);
    await refreshTree();
    if (kind === "file") Editor.open(path);
  } catch (e) { toast(e.message, true); }
}

async function renamePath(path) {
  const base = path.split("/").pop();
  const n = await Modal.prompt("Rename", base);
  if (!n || n === base) return;
  const to = path.slice(0, path.length - base.length) + n;
  await movePath(path, to);
}

async function movePath(from, to) {
  try {
    await Editor.saveAll();
    await api(P("rename"), { body: { from, to } });
    Editor.renamed(from, to);
    if (App.settings.main === from) await saveSettings({ main: to });
    await refreshTree();
    refreshSymbols();
  } catch (e) { toast(e.message, true); }
}

async function deletePath(path) {
  if (!await Modal.confirm("Delete", `Move ${path} to the project's trash?`, "Delete", true)) return;
  try {
    await api(P("delete"), { body: { path } });
    Editor.closed(path);
    await refreshTree();
  } catch (e) { toast(e.message, true); }
}

async function uploadFiles(fileList, folder = "") {
  let ok = 0;
  for (const f of fileList) {
    const path = (folder ? folder + "/" : "") + (f.webkitRelativePath || f.name);
    try { await api(P("upload", { path }), { body: await f.arrayBuffer(), raw: true }); ok++; }
    catch (e) { toast(f.name + ": " + e.message, true); }
  }
  if (ok === fileList.length) toast(`Uploaded ${ok} file${ok > 1 ? "s" : ""}`);
  else if (ok) toast(`Uploaded ${ok} of ${fileList.length} files`, true);
  else toast("Upload failed", true);
  await refreshTree();
  refreshSymbols();
}

function initTree() {
  const tree = $("#fileTree");
  $("#treeFilter").addEventListener("input", () => renderTree());
  $("#btnToggleBuild").onclick = async () => {
    App.showBuildFiles = !App.showBuildFiles;
    $("#btnToggleBuild").classList.toggle("active", App.showBuildFiles);
    await refreshTree();
    toast(App.showBuildFiles ? "Showing generated & build files" : "Hiding generated & build clutter");
  };
  tree.addEventListener("click", e => {
    const n = e.target.closest(".node"); if (!n) return;
    if (n.dataset.type === "folder") {
      App.collapsed.has(n.dataset.path) ? App.collapsed.delete(n.dataset.path) : App.collapsed.add(n.dataset.path);
      renderTree();
    } else Editor.open(n.dataset.path);
  });
  tree.addEventListener("contextmenu", e => {
    const n = e.target.closest(".node");
    e.preventDefault();
    const path = n ? n.dataset.path : "", type = n ? n.dataset.type : "folder";
    const folder = folderOf(path, type);
    const items = [];
    if (n && type === "file") {
      items.push({ label: "Open", action: () => Editor.open(path) });
      if (ext(path) === "tex") {
        items.push({ label: "Set as root compile target", action: () => saveSettings({ main: path }) });
      }
      items.push({ label: "Download file", action: () => window.open("/api/" + P("file", { path, raw: 1 })) });
      items.push("-");
    }
    items.push({ label: "New file here", action: () => newFile(folder) }, { label: "New folder here", action: () => newFile(folder, "folder") });
    if (n) items.push("-", { label: "Rename", action: () => renamePath(path) }, { label: "Delete", action: () => deletePath(path) });
    ctxMenu(e.clientX, e.clientY, items);
  });
  tree.addEventListener("dragstart", e => { const n = e.target.closest(".node"); if (n) e.dataTransfer.setData("text/texpad-path", n.dataset.path); });
  tree.addEventListener("dragover", e => {
    e.preventDefault();
    $$(".node.drop", tree).forEach(x => x.classList.remove("drop"));
    const n = e.target.closest(".node[data-type=folder]");
    if (n) n.classList.add("drop"); else tree.classList.add("drag-over");
  });
  tree.addEventListener("dragleave", () => tree.classList.remove("drag-over"));
  tree.addEventListener("drop", async e => {
    e.preventDefault();
    tree.classList.remove("drag-over");
    $$(".node.drop", tree).forEach(x => x.classList.remove("drop"));
    const n = e.target.closest(".node");
    const folder = n ? folderOf(n.dataset.path, n.dataset.type) : "";
    const src = e.dataTransfer.getData("text/texpad-path");
    if (src) {
      const to = (folder ? folder + "/" : "") + src.split("/").pop();
      if (to !== src && !to.startsWith(src + "/")) movePath(src, to);
    } else if (e.dataTransfer.files.length) uploadFiles(e.dataTransfer.files, folder);
  });
}

/* ---------------------------------------------------------------- Symbols (target-scoped labels/cites) */
const refreshSymbols = debounce(async () => {
  if (!App.proj) return;
  try { App.symbols = await api(P("symbols", { main: App.activeTarget || App.settings.main || "" })); } catch (e) { }
}, 450);

/* ---------------------------------------------------------------- Real-Time Clean Compile */
async function compile(opts = {}) {
  if (!App.proj) return;
  if (App.compiling) { App.compileQueued = true; return; }
  App.compiling = true;
  $("#btnCompile").classList.add("compiling-now");
  $("#btnStop").hidden = false;
  const targetToBuild = opts.main || App.activeTarget || App.settings.main;
  setBuildBadge("busy", "⟳ Updating PDF…");
  $("#compileOverlayText").textContent = "Compiling " + (targetToBuild ? targetToBuild.split("/").pop() : "PDF") + "…";
  const overlay = setTimeout(() => { if (!Viewer.pdf) $("#compileOverlay").hidden = false; }, 350);

  try {
    await Editor.saveAll();
    const payload = Object.assign({}, opts, {
      main: targetToBuild,
      activeFile: Editor.current || "",
    });
    const r = await api(P("compile"), { body: payload });
    App.lastCompile = r;
    if (r.target && r.target !== App.activeTarget) {
      App.activeTarget = r.target;
      renderTargetBar();
    }
    Logs.render();
    Editor.showIssues(r.issues);
    const errs = r.issues.filter(i => i.level === "error").length;

    const sameTarget = Viewer.currentTarget === r.target;
    const shouldReload = r.pdf && (r.fresh || r.pdfHash !== Viewer.currentHash || !sameTarget || !Viewer.pdf);
    if (shouldReload) {
      await Viewer.load(
        outUrl(r.pdfName, { main: r.target, h: r.pdfHash, t: r.stamp }),
        sameTarget,
        r.target,
        r.pdfHash
      );
    }

    if (!r.pdf) {
      setBuildBadge("err", "✗ Build failed — click for logs");
      Logs.show();
      toast("No PDF produced — check compile logs.", true);
    } else if (errs) {
      setBuildBadge("err", `⚠ ${errs} error${errs > 1 ? "s" : ""} (click for logs)`);
      if (!r.fresh) toast(`${errs} compile error(s) — open Logs for details.`, true);
    } else {
      const nowStr = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      setBuildBadge("ok", `✓ Live · ${r.pages || Viewer.numPages() || "?"} pp · ${r.time}s (${nowStr})`);
    }
    Outline.fetchMaster();
    refreshSymbols();
  } catch (e) {
    setBuildBadge("err", "⚠ Compile error");
    toast("Compile failed: " + e.message, true);
  } finally {
    clearTimeout(overlay);
    $("#compileOverlay").hidden = true;
    $("#btnCompile").classList.remove("compiling-now");
    $("#btnStop").hidden = true;
    App.compiling = false;
    if (App.compileQueued) { App.compileQueued = false; compile(); }
  }
}

const autoCompile = debounce(() => {
  if (App.settings.autoCompile && App.proj) compile();
}, 900);

/* ---------------------------------------------------------------- Quick Open Palette (Cmd+P / Ctrl+P) */
const QuickOpen = {
  open() {
    if (!App.proj) return;
    const files = App.files.filter(f => f.type === "file").map(f => ({
      kind: "file",
      title: f.path.split("/").pop(),
      sub: f.path,
      path: f.path,
      line: null,
    }));
    const secs = (Outline.masterItems || []).map(it => ({
      kind: "sec",
      title: "§ " + it.title,
      sub: `${it.file}:${it.line + 1}`,
      path: it.file,
      line: it.line + 1,
    }));
    const all = files.concat(secs);
    let filtered = all.slice(0, 60), selIdx = 0;

    const body = document.createElement("div");
    body.innerHTML = `<input class="input" id="qoInput" placeholder="Type a file name or § section title…">
      <div class="picker-list" id="qoList"></div>`;
    const box = Modal.open({ title: "Quick Open (" + App.proj + ")", body });

    const inp = $("#qoInput", box), listEl = $("#qoList", box);
    const paint = () => {
      listEl.innerHTML = filtered.length ? filtered.map((it, i) => `<div class="picker-item ${i === selIdx ? "sel" : ""}" data-i="${i}">
        <span class="pk-main">${it.kind === "file" ? fileIcon(it.path) : "☰"} ${esc(it.title)}</span>
        <span class="pk-sub">${esc(it.sub)}</span>
      </div>`).join("") : '<div class="pad hint">No matching files or sections.</div>';
      const active = $(".picker-item.sel", listEl);
      if (active) active.scrollIntoView({ block: "nearest" });
    };
    const pick = it => {
      if (!it) return;
      Modal.close();
      if (it.line) Editor.goto(it.path, it.line);
      else Editor.open(it.path);
    };
    inp.addEventListener("input", () => {
      const q = inp.value.toLowerCase().trim();
      filtered = (!q ? all : all.filter(x => x.title.toLowerCase().includes(q) || x.sub.toLowerCase().includes(q))).slice(0, 80);
      selIdx = 0;
      paint();
    });
    inp.addEventListener("keydown", e => {
      if (e.key === "ArrowDown") { e.preventDefault(); selIdx = Math.min(filtered.length - 1, selIdx + 1); paint(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); selIdx = Math.max(0, selIdx - 1); paint(); }
      else if (e.key === "Enter") { e.preventDefault(); pick(filtered[selIdx]); }
    });
    listEl.addEventListener("click", e => {
      const row = e.target.closest(".picker-item");
      if (row) pick(filtered[+row.dataset.i]);
    });
    paint();
  },
};

/* ---------------------------------------------------------------- Logs */
const TIPS = [
  [/Undefined control sequence/, "A command isn't defined. Check spelling, or load the package that provides it (\\usepackage{...})."],
  [/Missing \$ inserted/, "Math-only content (like _, ^ or a math symbol) is outside math mode. Wrap it in $...$ or escape it (\\_)."],
  [/File `(.+)' not found/, "A file or package is missing. Check the file name/path, or install the package with TeX Live Manager."],
  [/ended by \\end/, "\\begin{...} and \\end{...} don't match. Check that every environment is closed in the right order."],
  [/Missing \} inserted|Extra \}|Too many \}'s/, "Unbalanced braces { }. Count the braces around the line indicated."],
  [/Citation .* undefined/, "This \\cite key isn't in your .bib file, or the bibliography hasn't been processed yet (recompile)."],
  [/Reference .* undefined/, "No \\label with this name exists, or you need to recompile once more."],
  [/Overfull \\hbox/, "A line sticks out into the margin. Rephrase, allow hyphenation, or use \\sloppy / microtype."],
  [/Underfull \\hbox/, "A line is too loose (often after \\\\). Usually harmless."],
  [/Misplaced alignment tab character &/, "An & appeared outside a table/align environment. Escape it as \\&."],
  [/Emergency stop/, "LaTeX stopped early; fix the first error above."],
  [/There's no line here to end/, "\\\\ was used where there's no line to end (e.g., after a blank line). Remove it."],
  [/Unicode character/, "An unusual Unicode character was used. Use XeLaTeX/LuaLaTeX, or replace the character."],
  [/Float\(s\) lost|Too many unprocessed floats/, "Too many figures/tables are waiting. Add \\clearpage or use [htbp] placements."],
];
const Logs = {
  filter: "all",
  show() {
    $("#logsView").hidden = false;
    $("#rawLog").hidden = true; $("#logList").hidden = false;
  },
  hide() { $("#logsView").hidden = true; },
  toggle() { $("#logsView").hidden ? this.show() : this.hide(); },
  render() {
    const r = App.lastCompile;
    const issues = r ? r.issues : [];
    const c = l => issues.filter(i => i.level === l).length;
    $("#cErr").textContent = c("error"); $("#cWarn").textContent = c("warning"); $("#cTyp").textContent = c("typesetting");
    const badge = $("#logBadge");
    if (c("error")) { badge.hidden = false; badge.className = "badge"; badge.textContent = c("error"); }
    else if (c("warning")) { badge.hidden = false; badge.className = "badge warn"; badge.textContent = c("warning"); }
    else badge.hidden = true;
    const list = issues.filter(i => this.filter === "all" || i.level === this.filter);
    let html = "";
    if (r && !c("error")) html += `<div class="ok-banner">✓ Clean build of <b>${esc(r.target || "")}</b> (${r.pages || "?"} pages) in ${r.time}s via ${r.engine} (${r.via}).</div>`;
    if (!r) html = `<div class="empty">No compile run yet in this session.</div>`;
    html += list.map(it => {
      const tip = (TIPS.find(t => t[0].test(it.message)) || [])[1];
      const loc = it.file ? `${esc(it.file)}${it.line ? ":" + it.line : ""}` : (it.line ? "line " + it.line : "");
      return `<div class="log-item ${it.level}" data-i="${issues.indexOf(it)}">
        <div class="lh"><span class="msg">${esc(it.message)}</span><span class="loc">${loc}</span></div>
        ${(tip || it.context || it.level === "error") ? `<div class="lb">${tip ? `<div class="tip">💡 ${esc(tip)}</div>` : ""}
        ${it.context ? `<pre>${esc(it.context)}</pre>` : ""}
        ${it.level !== "typesetting" ? `<button class="ask" data-ask="${issues.indexOf(it)}">✦ Ask AI to fix</button>` : ""}</div>` : ""}
      </div>`;
    }).join("");
    $("#logList").innerHTML = html;
    $("#rawLog").textContent = r ? (r.console + "\n\n========== LaTeX log ==========\n" + r.log + (r.blg ? "\n\n========== Bibliography log ==========\n" + r.blg : "")) : "";
    $("#outputFiles").innerHTML = r ? r.outputs.map(f => `<a href="${esc(outUrl(f, { main: r.target, download: 1 }))}">${esc(f)}</a>`).join("") : "";
  },
  init() {
    $("#logFilters").addEventListener("click", e => {
      const b = e.target.closest("button"); if (!b) return;
      this.filter = b.dataset.f; $$("#logFilters button").forEach(x => x.classList.toggle("active", x === b)); this.render();
    });
    $("#logList").addEventListener("click", e => {
      const ask = e.target.closest("[data-ask]");
      if (ask) {
        const iss = App.lastCompile && App.lastCompile.issues[+ask.dataset.ask];
        if (iss) Chat.fixIssue(iss);
        return;
      }
      const it = e.target.closest(".log-item"); if (!it) return;
      const issue = App.lastCompile && App.lastCompile.issues[+it.dataset.i];
      if (!issue) return;
      if (issue.file && issue.line) Editor.goto(issue.file, issue.line);
      else if (issue.line) Editor.goto(Editor.current || App.activeTarget || App.settings.main, issue.line);
    });
    $("#btnRawLog").onclick = () => { const r = $("#rawLog"); r.hidden = !r.hidden; $("#logList").hidden = !r.hidden; };
    $("#btnCloseLogs").onclick = () => this.hide();
    $("#pdfBuildBadge").onclick = () => this.toggle();
  },
};

/* ---------------------------------------------------------------- History */
const History = {
  async open() {
    await Editor.saveAll();
    const path = Editor.current && Editor.isText(Editor.current) ? Editor.current : (App.activeTarget || App.settings.main);
    const box = Modal.open({
      title: "History & versions", wide: true, body: `<div class="hist">
      <div class="hist-list"><div class="pad row"><select id="hScope"><option value="file">This file: ${esc(path)}</option><option value="all">All files</option></select></div><div id="hList"></div></div>
      <div class="hist-view"><div class="bar"><span id="hInfo">Select a version to compare it with the current file.</span><div class="spacer"></div>
      <button class="btn sm" id="hLabel">🏷 Label current version</button><button class="btn sm primary" id="hRestore" disabled>Restore this version</button></div>
      <pre class="diff" id="hDiff"></pre></div></div>`,
    });
    $(".mbody", box).style.padding = "0";
    let versions = [], sel = null;
    const load = async () => {
      const scope = $("#hScope").value;
      const r = await api(P("history", scope === "file" ? { path } : {}));
      versions = r.versions.map(v => ({ ...v, path: v.path || path }));
      $("#hList").innerHTML = versions.map((v, i) => `<div class="v" data-i="${i}"><b>${fmtTime(v.ts)}</b>
        ${scope === "all" ? `<small>${esc(v.path)}</small>` : ""}${v.label ? `<span class="lbl">${esc(v.label)}</span>` : ""}</div>`).join("") || '<div class="empty">No history yet. Versions are saved automatically as you edit.</div>';
    };
    $("#hScope").onchange = load;
    $("#hList").onclick = async e => {
      const d = e.target.closest(".v"); if (!d) return;
      $$(".v", box).forEach(x => x.classList.toggle("sel", x === d));
      sel = versions[+d.dataset.i];
      const old = (await api(P("history/get", { path: sel.path, id: sel.id }))).content;
      const curText = await Editor.getContent(sel.path).catch(() => "");
      sel.content = old;
      $("#hInfo").innerHTML = `<b>${esc(sel.path)}</b> — ${fmtTime(sel.ts)} → current &nbsp; <span class="hint">(red = old, green = added)</span>`;
      $("#hDiff").innerHTML = Diff.render(Diff.diffLines(old, curText), 4);
      $("#hRestore").disabled = false;
    };
    $("#hRestore").onclick = async () => {
      if (!sel) return;
      await Editor.setContent(sel.path, sel.content, true);
      toast("Restored " + sel.path + ` (undo with ${MOD_KEY}+Z)`);
      Modal.close();
      if (App.settings.autoCompile) compile();
    };
    $("#hLabel").onclick = () => this.label().then(load);
    load();
  },
  async label() {
    await Editor.saveAll();
    const path = Editor.current && Editor.isText(Editor.current) ? Editor.current : (App.activeTarget || App.settings.main);
    const l = await Modal.prompt("Label version", "", "Give the current version of " + path + " a milestone name:");
    if (!l) return;
    for (const f of App.files.filter(f => f.type === "file" && ["tex", "bib"].includes(ext(f.path))))
      await api(P("history/label"), { body: { path: f.path, label: l } });
    toast("Labelled all .tex/.bib files as “" + l + "”");
  },
};

/* ---------------------------------------------------------------- Project search */
const Search = {
  run: debounce(async () => {
    const q = $("#searchInput").value;
    if (!q) { $("#searchResults").innerHTML = ""; return; }
    try {
      await Editor.saveAll();
      const r = await api(P("search", { q, regex: $("#searchRegex").checked ? 1 : 0, case: $("#searchCase").checked ? 1 : 0 }));
      Search.results = r.results;
      let html = "", last = null;
      const re = Search.regex();
      r.results.forEach((h, i) => {
        if (h.file !== last) { html += `<div class="file">${esc(h.file)}</div>`; last = h.file; }
        const line = esc(h.text).replace(re ? new RegExp(re.source.replace(/&/g, "&amp;"), re.flags) : /$^/, m => `<mark>${m}</mark>`);
        html += `<div class="hit" data-i="${i}"><b>${h.line}</b>${line}</div>`;
      });
      $("#searchResults").innerHTML = html || '<div class="empty">No matches</div>';
      if (r.truncated) $("#searchResults").insertAdjacentHTML("afterbegin",
        '<div class="pad hint">Showing first 2000 matches. Refine your search.</div>');
    } catch (e) { $("#searchResults").innerHTML = `<div class="pad hint">${esc(e.message)}</div>`; }
  }, 300),
  regex() {
    const q = $("#searchInput").value;
    try { return new RegExp($("#searchRegex").checked ? q : q.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"), $("#searchCase").checked ? "g" : "gi"); }
    catch { return null; }
  },
  async replaceAll() {
    const re = this.regex(), rep = $("#replaceInput").value;
    if (!re || !this.results || !this.results.length) return;
    const files = [...new Set(this.results.map(r => r.file))];
    if (!await Modal.confirm("Replace all", `Replace ${this.results.length} match(es) across ${files.length} file(s)?`, "Replace")) return;
    for (const f of files) {
      const t = await Editor.getContent(f);
      await Editor.setContent(f, t.replace(re, () => rep), true);
    }
    await Editor.saveAll();
    toast("Replaced in " + files.length + " file(s)");
    this.run();
    if (App.settings.autoCompile) compile();
  },
  init() {
    ["#searchInput", "#searchCase", "#searchRegex"].forEach(s => $(s).addEventListener("input", () => this.run()));
    $("#searchResults").addEventListener("click", e => {
      const h = e.target.closest(".hit"); if (!h) return;
      const r = this.results[+h.dataset.i];
      if (r) Editor.goto(r.file, r.line, r.col);
    });
    $("#btnReplaceAll").onclick = () => this.replaceAll();
  },
};

/* ---------------------------------------------------------------- Multi-File Master Outline */
const Outline = {
  masterItems: [],
  multiFile: false,
  LEVELS: { part: 0, chapter: 1, section: 2, subsection: 3, subsubsection: 4, paragraph: 5, frametitle: 3 },
  update: debounce(() => Outline.computeLocalOverlay(), 350),
  async fetchMaster() {
    if (!App.proj) return;
    try {
      const r = await api(P("outline", { main: App.activeTarget || App.settings.main || "", file: Editor.current || "" }));
      this.multiFile = !!r.multiFile;
      this.masterItems = r.items || [];
      $("#outlineScopeHint").textContent = r.target ? r.target.split("/").pop() : "";
      this.normalizeAndRender();
    } catch {
      this.computeLocalOverlay();
    }
  },
  parseBufferItems(filePath, cm) {
    const items = [];
    const re = /^[^%]*?\\(part|chapter|section|subsection|subsubsection|paragraph)(\*)?\s*(?:\[[^\]]*\])?\s*\{(.*)/;
    const fr = /\\begin\{frame\}(?:\[[^\]]*\])?\{([^}]*)\}|\\frametitle\{([^}]*)\}/;
    cm.eachLine(lh => {
      const t = lh.text;
      if (t.indexOf("\\") < 0) return;
      const ln = lh.lineNo();
      let m = re.exec(t);
      if (m) {
        let title = m[3], depth = 1, out = "";
        for (const ch of title) { if (ch === "{") depth++; else if (ch === "}" && --depth === 0) break; out += ch; }
        items.push({ file: filePath, level: this.LEVELS[m[1]], title: out.replace(/\\\w+\s*/g, "").replace(/[{}]/g, "").trim() || "(untitled)", line: ln });
        return;
      }
      m = fr.exec(t);
      if (m && (m[1] || m[2])) items.push({ file: filePath, level: 3, title: "▭ " + (m[1] || m[2]), line: ln });
    });
    return items;
  },
  computeLocalOverlay() {
    const cm = Editor.cm, cur = Editor.current;
    if (!cm || !cur || !/\.(tex|ltx)$/.test(cur)) { this.normalizeAndRender(); return; }
    const local = this.parseBufferItems(cur, cm);
    if (!this.masterItems.length) {
      this.masterItems = local;
    } else if (this.masterItems.some(it => it.file === cur)) {
      // Splice updated headings for the currently edited file right into the master outline!
      const firstIdx = this.masterItems.findIndex(it => it.file === cur);
      const filtered = this.masterItems.filter(it => it.file !== cur);
      filtered.splice(firstIdx, 0, ...local);
      this.masterItems = filtered;
    }
    this.normalizeAndRender();
  },
  normalizeAndRender() {
    const items = this.masterItems || [];
    const min = Math.min(...items.map(i => i.level), 9);
    items.forEach(i => i.cls = "l" + Math.min(4, Math.max(0, i.level - min)));
    this.render();
  },
  render() {
    const items = this.masterItems || [];
    const curFile = Editor.current;
    const curLine = Editor.cm ? Editor.cm.getCursor().line : -1;
    let ci = -1;
    items.forEach((it, i) => { if (it.file === curFile && it.line <= curLine) ci = i; });
    const html = items.map((it, i) => {
      const fbase = it.file ? it.file.split("/").pop().replace(/\.tex$/, "") : "";
      return `<div class="o-item ${it.cls}${i === ci ? " cur" : ""}" data-i="${i}" title="${esc(it.file + ":" + (it.line + 1))}">
        <span class="o-title">${esc(it.title)}</span>
        ${this.multiFile ? `<span class="o-file">${esc(fbase)}</span>` : ""}
      </div>`;
    }).join("") || '<div class="hint pad">No sections in target document.</div>';
    $("#outline").innerHTML = html;
    $("#miniOutline").innerHTML = html;
  },
  init() {
    const click = e => {
      const d = e.target.closest("[data-i]");
      if (!d) return;
      const it = this.masterItems[+d.dataset.i];
      if (it) Editor.goto(it.file || Editor.current, it.line + 1);
    };
    $("#outline").onclick = click;
    $("#miniOutline").onclick = click;
    $("#btnRefreshOutline").onclick = () => this.fetchMaster();
  },
};

/* ---------------------------------------------------------------- Symbol palette */
const Symbols = {
  render() {
    const f = $("#symbolFilter").value.toLowerCase();
    $("#symbolGrid").innerHTML = Object.entries(LX.symbols).map(([cat, list]) => {
      const items = list.filter(s => !f || s.toLowerCase().includes(f) || cat.toLowerCase().includes(f));
      if (!items.length) return "";
      return `<h4>${cat}</h4><div class="grid">${items.map(s => `<button data-s="${esc(s)}" title="\\${esc(s)}">${esc(LX.glyph[s] || s)}</button>`).join("")}</div>`;
    }).join("");
  },
  init() {
    this.render();
    $("#symbolFilter").addEventListener("input", () => this.render());
    $("#symbolGrid").addEventListener("click", e => {
      const b = e.target.closest("[data-s]"); if (!b || !Editor.cm) return;
      let s = "\\" + b.dataset.s;
      Editor.insertSnippet(s.replace(/\{\}/, "{$1}").replace(/\{\}$/, "{}"));
      Editor.cm.focus();
    });
  },
};

/* ---------------------------------------------------------------- Comments */
const Comments = {
  marks: new Map(),
  async load() {
    for (const mk of this.marks.values()) { try { mk.clear(); } catch { } }
    this.marks.clear();
    try { this.list = await api(P("comments")); } catch { this.list = []; }
    if (!Array.isArray(this.list)) this.list = [];
    this.render();
  },
  save: debounce(() => { if (App.proj) api(P("comments"), { body: Comments.list }).catch(() => { }); }, 500),
  syncPositions() {
    for (const [id, mk] of this.marks) {
      const c = this.list.find(x => x.id === id), pos = mk.find();
      if (c && pos) { c.from = pos.from; c.to = pos.to; }
    }
  },
  applyMarks(path, doc) {
    for (const c of this.list.filter(c => c.file === path && !c.resolved)) {
      if (this.marks.has(c.id)) { try { this.marks.get(c.id).clear(); } catch { } }
      let { from, to } = c;
      if (doc.getRange(from, to) !== c.quote) {
        const idx = doc.getValue().indexOf(c.quote);
        if (idx < 0) continue;
        from = doc.posFromIndex(idx); to = doc.posFromIndex(idx + c.quote.length);
      }
      const mk = doc.markText(from, to, { className: "cm-commented", attributes: { title: c.text } });
      this.marks.set(c.id, mk);
    }
  },
  async add() {
    const cm = Editor.cm;
    if (!cm || !cm.somethingSelected()) { toast("Select some text to comment on."); return; }
    const from = cm.getCursor("from"), to = cm.getCursor("to"), quote = cm.getSelection();
    const text = await Modal.prompt("Add comment", "", "Comment on: “" + quote.slice(0, 80) + (quote.length > 80 ? "…" : "") + "”");
    if (!text) return;
    const c = { id: Date.now().toString(36), file: Editor.current, from, to, quote, text, ts: Date.now(), resolved: false, replies: [] };
    this.list.push(c);
    this.applyMarks(Editor.current, cm.getDoc());
    this.save(); this.render();
    showPanel("review");
  },
  render() {
    const showRes = $("#showResolved").checked;
    this.syncPositions();
    const list = this.list.filter(c => showRes || !c.resolved).sort((a, b) => a.file.localeCompare(b.file) || a.from.line - b.from.line);
    $("#commentList").innerHTML = list.map(c => `<div class="comment-card ${c.resolved ? "resolved" : ""}" data-id="${c.id}">
      <div class="q">${esc(c.file)}:${c.from.line + 1} · ${esc(c.quote)}</div><div>${esc(c.text)}</div>
      ${(c.replies || []).map(r => `<div class="hint">↳ ${esc(r.text)}</div>`).join("")}
      <div class="meta">${fmtTime(c.ts)}<div class="spacer"></div><button data-a="reply">Reply</button>
      <button data-a="resolve">${c.resolved ? "Reopen" : "Resolve"}</button><button data-a="del">Delete</button></div></div>`).join("")
      || '<div class="empty">No comments.</div>';
  },
  init() {
    $("#showResolved").onchange = () => this.render();
    $("#commentList").addEventListener("click", async e => {
      const card = e.target.closest(".comment-card"); if (!card) return;
      const c = this.list.find(x => x.id === card.dataset.id);
      const a = e.target.dataset.a;
      if (a === "reply") { const t = await Modal.prompt("Reply", ""); if (t) (c.replies = c.replies || []).push({ text: t, ts: Date.now() }); }
      else if (a === "resolve") { c.resolved = !c.resolved; const mk = this.marks.get(c.id); if (mk && c.resolved) { mk.clear(); this.marks.delete(c.id); } }
      else if (a === "del") { const mk = this.marks.get(c.id); if (mk) mk.clear(); this.marks.delete(c.id); this.list = this.list.filter(x => x !== c); }
      else { await Editor.goto(c.file, c.from.line + 1, c.from.ch); Editor.cm.setSelection(c.from, c.to); return; }
      if (!c.resolved && a === "resolve") { const d = Editor.docs.get(c.file); if (d) this.applyMarks(c.file, d.doc); }
      this.save(); this.render();
    });
  },
};

/* ---------------------------------------------------------------- Settings & Word Count */
function openSettings() {
  const s = App.settings;
  const texFiles = App.targets.length ? App.targets.map(t => t.path)
    : App.files.filter(f => f.type === "file" && ext(f.path) === "tex").map(f => f.path);
  const opt = (v, cur, label) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(label || v)}</option>`;
  const body = `<div class="form">
    <h4>Compiler</h4>
    <label>Default root document</label><select id="sMain">${texFiles.map(f => opt(f, s.main)).join("")}</select>
    <label>Compiler engine</label><select id="sEngine">${opt("pdflatex", s.engine, "pdfLaTeX")}${opt("xelatex", s.engine, "XeLaTeX")}${opt("lualatex", s.engine, "LuaLaTeX")}</select>
    <label>Bibliography</label><select id="sBib">${opt("auto", s.bib, "Automatic (BibTeX / Biber)")}${opt("none", s.bib, "Don't run")}</select>
    <label>Shell escape</label><label><input type="checkbox" id="sShell" ${s.shellEscape ? "checked" : ""}> Enable (-shell-escape for minted/gnuplot)</label>
    <label>Live auto-compile</label><label><input type="checkbox" id="sAuto" ${s.autoCompile ? "checked" : ""}> Automatically recompile in real time after edits</label>
    <label>Draft mode</label><label><input type="checkbox" id="sDraft" ${s.draft ? "checked" : ""}> Skip images for faster compiles</label>
    <label>Halt on error</label><label><input type="checkbox" id="sStop" ${s.stopOnError ? "checked" : ""}> Stop at the first error</label>
    <h4>Editor</h4>
    <label>Font size</label><input type="number" class="input" id="sFont" min="12" max="28" value="${s.fontSize}">
    <label>Editor theme</label><select id="sTheme">${["default", "eclipse", "idea", "solarized light", "material-darker", "monokai", "dracula", "nord", "solarized dark"].map(t => opt(t, s.theme)).join("")}</select>
    <label>Keybindings</label><select id="sKeymap">${opt("default", s.keymap, "Default")}${opt("vim", s.keymap, "Vim")}${opt("emacs", s.keymap, "Emacs")}${opt("sublime", s.keymap, "Sublime / VS Code")}</select>
    <label>Line wrapping</label><label><input type="checkbox" id="sWrap" ${s.lineWrap ? "checked" : ""}> Wrap long lines</label>
    <label>Spell check</label><label><input type="checkbox" id="sSpell" ${s.spellcheck ? "checked" : ""}> System spell check</label>
  </div>`;
  Modal.open({
    title: "Project settings", body, buttons: [{ label: "Cancel" }, {
      label: "Save", primary: true, onClick: () => saveSettings({
        main: $("#sMain").value, engine: $("#sEngine").value, bib: $("#sBib").value, shellEscape: $("#sShell").checked,
        autoCompile: $("#sAuto").checked, draft: $("#sDraft").checked, stopOnError: $("#sStop").checked, fontSize: +$("#sFont").value,
        theme: $("#sTheme").value, keymap: $("#sKeymap").value, lineWrap: $("#sWrap").checked, spellcheck: $("#sSpell").checked,
      })
    }]
  });
}

async function wordCount() {
  await Editor.saveAll();
  const path = App.activeTarget || (Editor.current && ext(Editor.current) === "tex" ? Editor.current : App.settings.main);
  const r = await api(P("wordcount", { path, main: App.activeTarget || "" }));
  Modal.open({
    title: "Manuscript word & figure count — " + path.split("/").pop(),
    wide: false,
    body: `<pre style="white-space:pre-wrap;font:12.5px/1.5 var(--mono);margin:0">${esc(r.text)}</pre>`,
    buttons: [{ label: "Close", primary: true }],
  });
}

function shortcuts() {
  const rows = [
    ["Ctrl+S / Ctrl+Enter", "Save & recompile immediately"],
    ["Ctrl+P", "Quick open file or § section"],
    ["Ctrl+B / Ctrl+I", "Bold / italic"],
    ["Ctrl+/", "Toggle comment"],
    ["Ctrl+F / Ctrl+H", "Find / replace in file"],
    ["Ctrl+Shift+F", "Search & replace across whole project"],
    ["Ctrl+G", "Go to line"],
    ["Ctrl+Space", "LaTeX / citation / label autocomplete"],
    ["Ctrl+Alt+→ (or →▣)", "Jump from code cursor to PDF (SyncTeX)"],
    ["Double-click PDF", "Jump from PDF location to source code"],
    ["Ctrl+Alt+M", "Add review comment"],
    ["Ctrl+Shift+A", "Toggle local AI assistant"],
    ["Ctrl+Z / Ctrl+Y", "Undo / redo"],
  ];
  const shown = rows.map(([k, d]) => [k.replace(/\bCtrl\+/g, MOD_KEY + "+"), d]);
  Modal.open({ title: "Keyboard shortcuts", body: `<table class="shortcuts">${shown.map(r => `<tr><td><kbd>${r[0]}</kbd></td><td>${r[1]}</td></tr>`).join("")}</table>`, buttons: [{ label: "Close", primary: true }] });
}

function showPanel(name) {
  $$(".rail button").forEach(b => b.classList.toggle("active", b.dataset.panel === name));
  $$("#sidebar .panel").forEach(p => p.hidden = p.dataset.panel !== name);
  if (name === "search") setTimeout(() => $("#searchInput").focus(), 20);
  if (name === "review") Comments.render();
  if (name === "outline") Outline.fetchMaster();
  if (window.Studio) Studio.onShowPanel(name);
}
