/* PDF viewer built on PDF.js: flicker-free real-time hot reload, lazy rendering, zoom, text selection, links, find, target-aware SyncTeX both ways. */
pdfjsLib.GlobalWorkerOptions.workerSrc = "vendor/pdfjs/pdf.worker.min.js";

const Viewer = {
  pdf: null, pages: [], zoom: "fit-width", scale: 1, rotation: 0, observer: null, url: null,
  currentTarget: "", currentHash: "",
  textCache: new Map(), loadSeq: 0,
  find: { q: "", page: 0, idx: -1 },

  numPages() { return this.pdf ? this.pdf.numPages : 0; },

  init() {
    const sc = $("#pdfScroll");
    this.observer = new IntersectionObserver(ents => ents.forEach(e => { if (e.isIntersecting) this.renderPage(+e.target.dataset.n); }),
      { root: sc, rootMargin: "800px 0px" });
    sc.addEventListener("scroll", debounce(() => this.trackPage(), 60));
    sc.addEventListener("wheel", e => {
      if (!e.ctrlKey && !e.metaKey) return;
      e.preventDefault();
      this.setZoom(Math.max(0.25, Math.min(5, this.scale * (e.deltaY < 0 ? 1.1 : 1 / 1.1))));
    }, { passive: false });
    sc.addEventListener("dblclick", e => this.inverseSync(e));
    $("#zoomSelect").onchange = e => this.setZoom(e.target.value);
    $("#btnZoomIn").onclick = () => this.setZoom(Math.min(5, this.scale * 1.2));
    $("#btnZoomOut").onclick = () => this.setZoom(Math.max(0.25, this.scale / 1.2));
    $("#btnPrevPage").onclick = () => this.gotoPage(this.curPage - 1);
    $("#btnNextPage").onclick = () => this.gotoPage(this.curPage + 1);
    $("#pageInput").addEventListener("keydown", e => { if (e.key === "Enter") this.gotoPage(+e.target.value); });
    $("#btnSyncToPdf").onclick = () => this.syncFromCode();
    $("#btnSyncToCode").onclick = () => this.syncToCodeFromView();
    $("#btnPdfFull").onclick = () => setLayout(App.layout === "pdf" ? "split" : "pdf");
    if ($("#btnPdfRotate")) {
      $("#btnPdfRotate").onclick = () => {
        this.rotation = (this.rotation + 90) % 360;
        $("#btnPdfRotate").classList.toggle("active", this.rotation !== 0);
        if (this.url) this.load(this.url, true, this.currentTarget, this.currentHash);
      };
    }
    if ($("#btnPdfInvert")) {
      const savedInv = localStorage.getItem("texpad.pdfInvert") === "1";
      if (savedInv) { sc.classList.add("pdf-invert"); $("#btnPdfInvert").classList.add("active"); }
      $("#btnPdfInvert").onclick = () => {
        const on = sc.classList.toggle("pdf-invert");
        $("#btnPdfInvert").classList.toggle("active", on);
        localStorage.setItem("texpad.pdfInvert", on ? "1" : "0");
      };
    }
    $("#pdfFind").addEventListener("keydown", e => { if (e.key === "Enter") this.findNext(e.target.value, e.shiftKey); if (e.key === "Escape") this.clearFind(); });
    new ResizeObserver(debounce(() => { if (String(this.zoom).startsWith("fit")) this.relayout(); }, 120)).observe(sc);
    window.addEventListener("keydown", e => {
      if (!this.pdf) return;
      const ae = document.activeElement;
      if (ae && (/INPUT|TEXTAREA|SELECT/.test(ae.tagName) || ae.isContentEditable)) return;
      if (!sc.matches(":hover")) return;
      if (e.key === "PageDown" || e.key === "ArrowRight") { this.gotoPage(this.curPage + 1); e.preventDefault(); }
      if (e.key === "PageUp" || e.key === "ArrowLeft") { this.gotoPage(this.curPage - 1); e.preventDefault(); }
    });
  },

  reset() {
    if (this.pdf) this.pdf.destroy();
    this.pdf = null; this.pages = []; this.textCache.clear(); this.url = null;
    this.currentTarget = ""; this.currentHash = "";
    $("#pdfPages").innerHTML = '<div class="empty">Compiling live PDF preview…</div>';
    $("#pageCount").textContent = "/ 0";
  },

  async load(url, keepPos = true, target = "", hash = "") {
    const seq = ++this.loadSeq;
    const sc = $("#pdfScroll");
    const pos = keepPos && this.pages.length ? this.position() : null;
    let pdf;
    try {
      pdf = await pdfjsLib.getDocument({ url, isEvalSupported: false, disableAutoFetch: false }).promise;
    } catch (e) {
      if (seq === this.loadSeq) toast("Could not open PDF: " + e.message, true);
      return;
    }
    if (seq !== this.loadSeq) { pdf.destroy(); return; }
    let sizes = [];
    try {
      const pg1 = await pdf.getPage(1);
      const vp1 = pg1.getViewport({ scale: 1, rotation: (pg1.rotate + this.rotation) % 360 });
      sizes = Array.from({ length: pdf.numPages }, () => vp1);
    } catch (e) {
      if (seq === this.loadSeq) toast("Could not read PDF pages: " + (e && e.message || e), true);
      pdf.destroy();
      return;
    }
    if (seq !== this.loadSeq) { pdf.destroy(); return; }
    const old = this.pdf;
    this.pdf = pdf; this.url = url; this.textCache.clear();
    if (target) this.currentTarget = target;
    if (hash) this.currentHash = hash;
    this.sizes = sizes;
    this.computeScale();
    const wrap = $("#pdfPages");
    this.observer.disconnect();
    const frag = document.createDocumentFragment();
    this.pages = sizes.map((vp, i) => {
      const d = document.createElement("div");
      d.className = "pdf-page"; d.dataset.n = i + 1;
      d.style.width = vp.width * this.scale + "px"; d.style.height = vp.height * this.scale + "px";
      frag.appendChild(d);
      return { div: d, rendered: 0, task: null };
    });
    const targetPage = pos ? Math.min(pos.page, pdf.numPages) : 1;
    await Promise.all([targetPage - 1, targetPage, targetPage + 1].filter(n => n >= 1 && n <= pdf.numPages).map(n => this.renderPage(n)));
    if (seq !== this.loadSeq) return;
    wrap.innerHTML = ""; wrap.appendChild(frag);
    this.pages.forEach(p => this.observer.observe(p.div));
    if (pos) this.restore(pos); else sc.scrollTop = 0;
    if (old) old.destroy();
    $("#pageCount").textContent = "/ " + pdf.numPages;
    this.trackPage();
  },

  computeScale() {
    if (!this.sizes || !this.sizes.length) return;
    const sc = $("#pdfScroll"), w = Math.max(200, sc.clientWidth - 30), h = Math.max(200, sc.clientHeight - 24);
    const vp = this.sizes[0];
    if (this.zoom === "fit-width") this.scale = Math.max(0.2, w / vp.width);
    else if (this.zoom === "fit-page") this.scale = Math.max(0.2, Math.min(w / vp.width, h / vp.height));
    else this.scale = +this.zoom;
  },

  setZoom(z) {
    this.zoom = z;
    const sel = $("#zoomSelect");
    if (typeof z === "number") {
      let o = [...sel.options].find(o => o.dataset.custom);
      if (!o) { o = new Option("", ""); o.dataset.custom = 1; sel.add(o); }
      o.value = z; o.textContent = Math.round(z * 100) + "%"; sel.value = String(z);
    } else sel.value = z;
    this.relayout();
  },

  relayout() {
    if (!this.pdf) return;
    const pos = this.position();
    this.computeScale();
    this.pages.forEach((p, i) => {
      const vp = this.sizes[i];
      p.div.style.width = vp.width * this.scale + "px"; p.div.style.height = vp.height * this.scale + "px";
      if (p.rendered && p.rendered !== this.scale) p.stale = true;
    });
    this.restore(pos);
    const sc = $("#pdfScroll"), top = sc.scrollTop - 800, bot = sc.scrollTop + sc.clientHeight + 800;
    this.pages.forEach((p, i) => { if (p.div.offsetTop < bot && p.div.offsetTop + p.div.offsetHeight > top) this.renderPage(i + 1); });
  },

  async renderPage(n) {
    const p = this.pages[n - 1];
    if (!p || !this.pdf || (p.rendered === this.scale && !p.stale)) return;
    if (p.task) { try { p.task.cancel(); } catch { } }
    const scale = this.scale, pdf = this.pdf;
    p.rendered = scale; p.stale = false;
    const page = await pdf.getPage(n);
    if (pdf !== this.pdf) return;
    const vp1n = page.getViewport({ scale: 1, rotation: (page.rotate + this.rotation) % 360 });
    if (this.sizes && this.sizes[n - 1] && (Math.abs(this.sizes[n - 1].width - vp1n.width) > 1 || Math.abs(this.sizes[n - 1].height - vp1n.height) > 1)) {
      this.sizes[n - 1] = vp1n;
      p.div.style.width = vp1n.width * scale + "px";
      p.div.style.height = vp1n.height * scale + "px";
    }
    const vp = page.getViewport({ scale, rotation: (page.rotate + this.rotation) % 360 });
    const dpr = window.devicePixelRatio || 1;
    const canvas = document.createElement("canvas");
    canvas.width = Math.floor(vp.width * dpr); canvas.height = Math.floor(vp.height * dpr);
    canvas.style.width = "100%"; canvas.style.height = "100%";
    const ctx = canvas.getContext("2d");
    p.task = page.render({ canvasContext: ctx, viewport: vp, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : null });
    try { await p.task.promise; } catch (e) { if (e && e.name === "RenderingCancelledException") return; }
    if (p.rendered !== scale) return;
    const div = p.div;
    div.innerHTML = "";
    div.style.setProperty("--scale-factor", scale);
    div.appendChild(canvas);
    const tl = document.createElement("div");
    tl.className = "textLayer";
    div.appendChild(tl);
    try {
      const tc = await this.getText(n, page);
      pdfjsLib.renderTextLayer({ textContentSource: tc, container: tl, viewport: vp, textDivs: [] });
      if (this.find.q) setTimeout(() => this.highlight(n), 50);
    } catch { }
    try {
      const anns = await page.getAnnotations();
      const al = document.createElement("div"); al.className = "annotationLayer";
      for (const a of anns) {
        if (a.subtype !== "Link") continue;
        const r = vp.convertToViewportRectangle(a.rect);
        const x = Math.min(r[0], r[2]), y = Math.min(r[1], r[3]);
        const el = document.createElement("a");
        Object.assign(el.style, { left: x + "px", top: y + "px", width: Math.abs(r[2] - r[0]) + "px", height: Math.abs(r[3] - r[1]) + "px" });
        if (a.url && /^(https?:|mailto:)/i.test(a.url)) { el.href = a.url; el.target = "_blank"; el.rel = "noopener"; el.title = a.url; }
        else if (a.dest) { el.href = "#"; el.onclick = ev => { ev.preventDefault(); this.gotoDest(a.dest); }; }
        else continue;
        al.appendChild(el);
      }
      div.appendChild(al);
    } catch { }
  },

  async getText(n, page) {
    if (this.textCache.has(n)) return this.textCache.get(n);
    page = page || await this.pdf.getPage(n);
    const tc = await page.getTextContent();
    this.textCache.set(n, tc);
    return tc;
  },

  async gotoDest(dest) {
    try {
      const d = typeof dest === "string" ? await this.pdf.getDestination(dest) : dest;
      if (!d) return;
      const idx = typeof d[0] === "object" ? await this.pdf.getPageIndex(d[0]) : d[0];
      const y = d[1] && d[1].name === "XYZ" && d[3] != null ? this.sizes[idx].height - d[3] : 0;
      this.scrollToPoint(idx + 1, y);
    } catch (e) { console.warn(e); }
  },

  scrollToPoint(n, yPt, xPt) {
    const p = this.pages[n - 1]; if (!p) return;
    const sc = $("#pdfScroll");
    sc.scrollTop = p.div.offsetTop + yPt * this.scale - sc.clientHeight / 3;
    if (xPt != null) sc.scrollLeft = Math.max(0, p.div.offsetLeft + xPt * this.scale - sc.clientWidth / 2);
  },

  gotoPage(n) {
    if (!this.pdf) return;
    n = Math.max(1, Math.min(this.pdf.numPages, n || 1));
    $("#pdfScroll").scrollTop = this.pages[n - 1].div.offsetTop - 10;
  },

  trackPage() {
    if (!this.pages.length) return;
    const sc = $("#pdfScroll"), mid = sc.scrollTop + sc.clientHeight / 3;
    let cur = 1;
    for (let i = 0; i < this.pages.length; i++) { if (this.pages[i].div.offsetTop <= mid) cur = i + 1; else break; }
    this.curPage = cur;
    if (document.activeElement !== $("#pageInput")) $("#pageInput").value = cur;
  },

  position() {
    this.trackPage();
    const p = this.pages[(this.curPage || 1) - 1], sc = $("#pdfScroll");
    if (!p) return { page: 1, frac: 0 };
    return { page: this.curPage || 1, frac: (sc.scrollTop - p.div.offsetTop) / (p.div.offsetHeight || 1), left: sc.scrollLeft };
  },
  restore(pos) {
    const p = this.pages[pos.page - 1]; if (!p) return;
    const sc = $("#pdfScroll");
    sc.scrollTop = p.div.offsetTop + pos.frac * p.div.offsetHeight;
    if (pos.left != null) sc.scrollLeft = pos.left;
  },

  /* ---------- Target-aware SyncTeX */
  async syncFromCode() {
    if (!this.pdf) { toast("Compile first."); return; }
    if (!Editor.current || !/\.(tex|ltx)$/.test(Editor.current)) { toast("Open a .tex file first."); return; }
    if (App.layout === "editor") setLayout("split");
    await Editor.saveAll();
    const c = Editor.cm.getCursor();
    try {
      const r = await api(P("synctex/forward", {
        file: Editor.current,
        line: c.line + 1,
        col: c.ch,
        main: App.activeTarget || App.settings.main || "",
      }));
      if (!r.results.length) { toast("No SyncTeX match yet — press Recompile once to sync."); return; }
      const b = r.results[0];
      const top = b.v - b.H;
      this.scrollToPoint(b.page, top, b.h);
      setTimeout(() => {
        const pg = this.pages[b.page - 1]; if (!pg) return;
        const box = document.createElement("div");
        box.className = "sync-box";
        Object.assign(box.style, { left: (b.h - 2) * this.scale + "px", top: (top - 2) * this.scale + "px", width: (b.W + 4) * this.scale + "px", height: (b.H + 6) * this.scale + "px" });
        pg.div.appendChild(box);
        setTimeout(() => box.remove(), 2600);
      }, 120);
    } catch (e) { toast(e.message, true); }
  },

  async inverseSync(e) {
    const pageDiv = e.target.closest(".pdf-page"); if (!pageDiv) return;
    const rect = pageDiv.getBoundingClientRect();
    const x = (e.clientX - rect.left) / this.scale, y = (e.clientY - rect.top) / this.scale;
    window.getSelection().removeAllRanges();
    await this.syncTo(+pageDiv.dataset.n, x, y);
  },
  async syncToCodeFromView() {
    if (!this.pdf) return;
    const pos = this.position(), p = this.pages[pos.page - 1];
    if (!p || !this.sizes || !this.sizes[pos.page - 1]) return;
    const sc = $("#pdfScroll");
    const y = (sc.scrollTop + sc.clientHeight / 3 - p.div.offsetTop) / this.scale;
    await this.syncTo(pos.page, this.sizes[pos.page - 1].width / 3, Math.max(0, y));
  },
  async syncTo(page, x, y) {
    try {
      const r = await api(P("synctex/inverse", {
        page,
        x: x.toFixed(2),
        y: y.toFixed(2),
        main: App.activeTarget || App.settings.main || "",
      }));
      if (!r.file || !r.line) { toast("Couldn't map this PDF spot back to a .tex line."); return; }
      if (App.layout === "pdf") setLayout("split");
      Editor.goto(r.file, r.line);
    } catch (e) { toast(e.message, true); }
  },

  /* ---------- find in PDF */
  clearFind() {
    this.find = { q: "", page: 0, idx: -1 };
    $$(".textLayer .hl").forEach(s => s.classList.remove("hl", "cur"));
  },
  async findNext(q, back) {
    if (!this.pdf || !q) return this.clearFind();
    q = q.toLowerCase();
    if (q !== this.find.q) { this.clearFind(); this.find.q = q; this.find.page = (this.curPage || 1) - (back ? -1 : 1); }
    const N = this.pdf.numPages;
    for (let k = 1; k <= N; k++) {
      const n = (((this.find.page - 1 + (back ? -k : k)) % N) + N) % N + 1;
      let tc;
      try { tc = await this.getText(n); } catch { continue; }
      const text = tc.items.map(i => i.str).join(" ").toLowerCase();
      if (text.includes(q)) {
        this.find.page = n;
        this.gotoPage(n);
        await this.renderPage(n);
        setTimeout(() => this.highlight(n, true), 120);
        return;
      }
    }
    toast("Not found in PDF: " + q);
  },
  highlight(n, scroll) {
    const p = this.pages[n - 1]; if (!p) return;
    let first = null;
    $$(".textLayer span", p.div).forEach(s => {
      const hit = this.find.q && s.textContent.toLowerCase().includes(this.find.q);
      s.classList.toggle("hl", !!hit);
      if (hit && !first) first = s;
    });
    if (scroll && first) {
      first.classList.add("cur");
      const sc = $("#pdfScroll");
      sc.scrollTop = p.div.offsetTop + first.offsetTop - sc.clientHeight / 3;
    }
  },
};
