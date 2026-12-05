/* TeXPad v4.0 Academic & Turnitin Studio (44-Gate Royal Academic Engine):
 * - Unlimited Turnitin-Grade AI & Plagiarism Detector + Automated Corrector (zero word/match/diff caps)
 * - Ryne-Grade 10-Metric Stylometric Panel + 5-Detector Consensus & Turnitin Document-Integrity Flags
 * - 18-Dimension Scientific PPTX Audit & TeXPad v4.0 Standards Constitution viewer
 * - Strict <=2-3 Printed Line (<=34-word) Continuity & Equation Symbol Justification Gatekeeper
 * - Safe Token-Shielded Auto De-AI, Academic Paraphraser & Sentence Splitter
 * - Live Python Manuscript Lab, BibTeX Doctor, CSV->booktabs Converter & LaTeX Formatter. */

const Studio = {
  lastAudit: null,
  activeTab: "ai",

  PRESETS: {
    __preset_stats__: `import os, re, glob

tex_files = sorted([p for p in glob.glob("**/*.tex", recursive=True) if ".texpad" not in p])
total_words = 0
macros = []
for p in tex_files:
    txt = open(p, encoding="utf-8", errors="ignore").read()
    nc = re.sub(r"(?<!\\\\)%.*", "", txt)
    for m in re.finditer(r"\\\\(?:newcommand|def)\\\\([A-Za-z@]+)\\s*\\{([^{}\\n]{1,60})\\}", nc):
        macros.append((p, m.group(1), m.group(2)))
    clean = re.sub(r"\\\\[A-Za-z@]+\\*?(?:\\{[^}]*\\})?|[{}~$]", " ", nc)
    words = len(re.findall(r"[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*", clean))
    total_words += words
    print(f"{p:42s} | {words:6d} words | {len(txt.splitlines()):5d} lines")

print("-" * 68)
print(f"Total across {len(tex_files)} .tex files: {total_words:,} words")
if macros:
    print(f"\\nDetected {len(macros)} empirical/custom macros (first 25):")
    for fp, k, v in macros[:25]:
        print(f"  \\\\{k:26s} = {v}   ({os.path.basename(fp)})")
`,
    __preset_floats__: `import glob, re

tex_files = sorted([p for p in glob.glob("**/*.tex", recursive=True) if ".texpad" not in p])
for kind, pat in [
    ("FIGURES", r"\\\\begin\\{figure\\*?\\}([\\s\\S]*?)\\\\end\\{figure\\*?\\}"),
    ("TABLES", r"\\\\begin\\{(?:table|longtable)\\*?\\}([\\s\\S]*?)\\\\end\\{(?:table|longtable)\\*?\\}"),
    ("EQUATIONS", r"\\\\begin\\{(?:equation|align)\\*?\\}([\\s\\S]*?)\\\\end\\{(?:equation|align)\\*?\\}"),
]:
    items = []
    for p in tex_files:
        nc = re.sub(r"(?<!\\\\)%.*", "", open(p, encoding="utf-8", errors="ignore").read())
        for m in re.finditer(pat, nc):
            blk = m.group(1)
            lbl = re.search(r"\\\\label\\{([^}]+)\\}", blk)
            cap = re.search(r"\\\\caption(?:\\[[^\\]]*\\])?\\{([^\\n]{1,90})", blk)
            items.append((p, lbl.group(1) if lbl else "(unlabeled)", cap.group(1).strip() if cap else ""))
    print(f"=== {kind} ({len(items)}) ===")
    for p, l, c in items[:50]:
        print(f"  [{p}] {l:28s} {c}")
    print()
`,
    __preset_cites__: `import glob, re, collections

tex_files = sorted([p for p in glob.glob("**/*.tex", recursive=True) if ".texpad" not in p])
bib_files = sorted([p for p in glob.glob("**/*.bib", recursive=True) if ".texpad" not in p])
counts = collections.Counter()
for p in tex_files:
    nc = re.sub(r"(?<!\\\\)%.*", "", open(p, encoding="utf-8", errors="ignore").read())
    for m in re.finditer(r"\\\\(?:cite\\w*|parencite|textcite)\\*?(?:\\[[^\\]]*\\])*\\{([^}]*)\\}", nc):
        for k in m.group(1).split(","):
            if k.strip():
                counts[k.strip()] += 1

years = collections.Counter()
for b in bib_files:
    bt = open(b, encoding="utf-8", errors="ignore").read()
    for m in re.finditer(r"\\byear\\s*=\\s*[\\{\\\"]?(\\d{4})[\\}\\\"]?", bt, re.I):
        years[m.group(1)] += 1

print(f"Unique cited keys: {len(counts)} | Total in-text citations: {sum(counts.values())}")
print("\\nTop 20 most-cited keys:")
for k, n in counts.most_common(20):
    print(f"  {k:32s} : {n}x")
if years:
    print("\\nPublication year distribution in .bib:")
    for y in sorted(years.keys(), reverse=True)[:15]:
        print(f"  {y}: {'#' * min(35, years[y])} ({years[y]})")
`,
  },

  resolveDocxTarget() {
    const cur = (typeof Editor !== "undefined" && Editor.current) || "";
    if (cur && Array.isArray(App.targets) && App.targets.some(t => t.path === cur)) {
      return cur;
    }
    if (cur && App.childMap && App.childMap[cur]) {
      return App.childMap[cur];
    }
    return App.activeTarget || (App.settings && App.settings.main) || "";
  },

  async extractUploadedDocFile(file) {
    if (!file) return "";
    const low = (file.name || "").toLowerCase();
    if (low.endsWith(".pdf")) {
      toast(`Extracting full text from ${file.name}…`);
      const buf = await file.arrayBuffer();
      const r = await fetch("/api/integrity/extract_pdf", { method: "POST", body: buf });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || "Could not extract text from Portable Document Format (.pdf) file");
      return j.text || "";
    }
    if (low.endsWith(".docx")) {
      toast(`Extracting structured text, equations & tables from ${file.name}…`);
      const buf = await file.arrayBuffer();
      const r = await fetch("/api/integrity/extract_docx", { method: "POST", body: buf });
      const j = await r.json();
      if (!j.ok) throw new Error(j.error || "Could not extract text from Microsoft Word (.docx) file");
      toast(`Loaded ${file.name} (${(j.words || 0).toLocaleString()} words · ${j.paragraphs || 0} paragraphs · ${j.tables || 0} tables)`);
      return j.text || "";
    }
    return await file.text();
  },

  async downloadTextAsDocx(rawText, docTitle, soberColors) {
    const txt = (rawText || "").trim();
    if (!txt) {
      toast("Add, load, or paste manuscript text first before downloading Word (.docx).", true);
      return;
    }
    const cleanTitle = String(docTitle || "Academic_Document")
      .split("/").pop()
      .replace(/\.(tex|ltx|pdf|docx|txt|md)$/i, "")
      .replace(/[^A-Za-z0-9._-]+/g, "_")
      .replace(/^_+|_+$/g, "") || "Academic_Document";
    toast(`Generating formatted Royal Academic Word (${cleanTitle}.docx)…`);
    try {
      const r = await fetch("/api/export-text-docx", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          text: txt,
          title: cleanTitle,
          sober_colors: !!soberColors,
        }),
      });
      if (!r.ok) {
        let msg = `HTTP ${r.status}`;
        try {
          const j = await r.json();
          if (j && j.error) msg = j.error;
        } catch { }
        throw new Error(msg);
      }
      const blob = await r.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = cleanTitle + ".docx";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 4000);
      toast(`Downloaded ${cleanTitle}.docx`);
    } catch (err) {
      toast("Word (.docx) export failed: " + (err.message || String(err)), true);
    }
  },

  init() {
    const runBtn = $("#btnRunAudit");
    if (runBtn) runBtn.onclick = () => this.runAudit();
    const scopeSel = $("#auditScope");
    if (scopeSel) scopeSel.onchange = () => this.runAudit();
    ["#chkExQuotes", "#chkExCompanion"].forEach(s => {
      const el = $(s);
      if (el) el.onchange = () => this.runAudit();
    });
    const polBtn = $("#btnPolishPreview");
    if (polBtn) polBtn.onclick = () => this.openPolishModal($("#polishMode").value);

    // Unlimited Turnitin Studio & Shodhganga 1-Step Studio launchers
    ["#btnHomeTurnitin", "#btnTopTurnitin", "#btnSidebarTurnitin"].forEach(s => {
      const el = $(s);
      if (el) el.onclick = () => this.openTurnitinStudioModal();
    });
    ["#btnHomeGrammarly", "#btnTopGrammarly", "#btnOpenGrammarlyStudio"].forEach(s => {
      const el = $(s);
      if (el) el.onclick = () => this.openGrammarlyModal();
    });
    ["#btnHomeSwarm", "#btnTopSwarm", "#btnToolSwarm"].forEach(s => {
      const el = $(s);
      if (el) el.onclick = () => this.openSwarmModal(App.proj || "");
    });
    ["#btnHomeShodhganga", "#btnTopShodhganga", "#btnSidebarShodhganga", "#btnToolShodhgangaOneStep"].forEach(s => {
      const el = $(s);
      if (el) el.onclick = () => this.openShodhgangaModal();
    });
    const btnSgPack = $("#btnToolShodhgangaPack");
    if (btnSgPack) btnSgPack.onclick = () => this.runShodhgangaPackager();
    const btnExpDocx = $("#btnToolExportDocx");
    if (btnExpDocx) btnExpDocx.onclick = async () => {
      await Editor.saveAll().catch(() => {});
      const tgt = this.resolveDocxTarget();
      toast("Generating Royal Academic Word (.docx)…");
      location.href = "/api/" + P("export-docx", tgt ? { main: tgt } : {});
    };
    const btnSsAudit = $("#btnToolShodhsindhu");
    if (btnSsAudit) btnSsAudit.onclick = () => this.openShodhsindhuModal();
    const btnGloss = $("#btnToolGlossary");
    if (btnGloss) btnGloss.onclick = () => this.openGlossaryModal();

    const tabs = $("#auditTabs");
    if (tabs) {
      tabs.addEventListener("click", e => {
        const b = e.target.closest("[data-atab]");
        if (!b) return;
        this.activeTab = b.dataset.atab;
        $$("#auditTabs button").forEach(x => x.classList.toggle("active", x === b));
        this.renderAuditTab();
      });
    }

    const body = $("#auditTabBody");
    if (body) {
      body.addEventListener("click", e => {
        const jump = e.target.closest("[data-jump-line]");
        if (jump) {
          const line = +jump.dataset.jumpLine || 1;
          const file = jump.dataset.jumpFile || (this.lastAudit && this.lastAudit.path) || Editor.current || App.activeTarget;
          if (file) Editor.goto(file, line);
        }
      });
    }

    // Python Processing Lab & Power Tools
    const pySel = $("#pyScriptSelect");
    if (pySel) pySel.onchange = () => this.onPySelectChange();
    const btnRefPy = $("#btnRefreshPy");
    if (btnRefPy) btnRefPy.onclick = () => { this.refreshPythonScripts(); toast("Refreshed project Python scripts"); };
    const btnRunPy = $("#btnRunPython");
    if (btnRunPy) btnRunPy.onclick = () => this.runPython();
    const btnOpenPy = $("#btnOpenPyScript");
    if (btnOpenPy) btnOpenPy.onclick = () => {
      const v = $("#pyScriptSelect").value;
      if (v && !v.startsWith("__")) Editor.open(v);
    };
    const btnBib = $("#btnToolBibDoctor");
    if (btnBib) btnBib.onclick = () => this.openBibDoctorModal();
    const btnCsv = $("#btnToolCsvTable");
    if (btnCsv) btnCsv.onclick = () => this.openCsvModal();
    const btnFmt = $("#btnToolFormatTex");
    if (btnFmt) btnFmt.onclick = () => this.autoFormatActive();
    const btnPf = $("#btnToolPreflightModal");
    if (btnPf) btnPf.onclick = () => this.openPreflightModal();

    // TeXPad v4.0: 18-Dimension PPTX Audit & Standards Constitution launchers
    ["#btnToolPptxAudit", "#btnTopPptxAudit", "#btnMenuPptxAudit"].forEach(s => {
      const el = $(s);
      if (el) el.addEventListener("click", () => this.openPptxAuditModal());
    });
    ["#btnToolStandards", "#btnHomeStandards", "#btnMenuStandards"].forEach(s => {
      const el = $(s);
      if (el) el.addEventListener("click", () => this.openStandardsModal());
    });
    const btnOneClick = $("#btnTopOneClick");
    if (btnOneClick) btnOneClick.addEventListener("click", () => this.runOneClickCorrector({ mode: "master", scope: "auto" }));
    const btnToolOneClick = $("#btnToolOneClick");
    if (btnToolOneClick) btnToolOneClick.addEventListener("click", () => this.runOneClickCorrector({ mode: "master", scope: "auto" }));
    this.getStandards().catch(() => {});
  },

  async runOneClickCorrector(opts = {}) {
    const mode = opts.mode || "master";
    const explicitProj = opts.project || App.proj || "";
    if (!explicitProj) {
      toast("Open a manuscript project first to run 1-Click Auto-Correct.");
      return;
    }
    const btn = $("#btnTopOneClick");
    const origBtnHtml = btn ? btn.innerHTML : "";
    if (btn) {
      btn.disabled = true;
      btn.innerHTML = "⏳ Fixing…";
    }
    try {
      let scope = opts.scope || "auto";
      const hasOpenTex = Boolean(!opts.project && App.proj && Editor.cm && Editor.current && ["tex", "ltx"].includes(ext(Editor.current)));
      const hasSel = Boolean(hasOpenTex && Editor.cm.somethingSelected() && Editor.cm.getSelection().trim());
      if (scope === "auto") {
        scope = hasSel ? "selection" : (hasOpenTex ? "file" : "project");
      }

      if (scope === "selection" && hasSel) {
        const selTxt = Editor.cm.getSelection();
        const res = await api(P("oneclick-correct"), {
          body: { scope: "selection", text: selTxt, path: Editor.current, mode, apply: false },
        });
        if (!res.integrity || !res.integrity.ok) {
          toast("Token Shield blocked edit — protected tokens preserved.", true);
          return;
        }
        if (res.changed) {
          Editor.cm.replaceSelection(res.corrected_tex, "around", "+ai");
          await Editor.saveAll().catch(() => {});
          if (App.settings && App.settings.autoCompile) compile();
          toast(`⚡ 1-Click Fixed selection (${res.before_score} → ${res.after_score}/100 · >34w ${res.long_before} → ${res.long_after}) — press Cmd+Z to undo!`);
        } else {
          toast(`✓ Selection already clean (${res.after_score}/100 · 0 automatic edits needed)!`);
        }
        return;
      }

      if (scope === "file" && hasOpenTex) {
        await Editor.saveAll().catch(() => {});
        const curPath = Editor.current;
        const curTxt = Editor.cm.getValue();
        const res = await api(P("oneclick-correct"), {
          body: { scope: "file", path: curPath, text: curTxt, mode, apply: true },
        });
        if (!res.integrity || !res.integrity.ok) {
          toast("Token Shield blocked edit — protected tokens preserved.", true);
          return;
        }
        if (res.changed) {
          await Editor.setContent(curPath, res.corrected_tex, true);
          compile();
          toast(`⚡ 1-Click Fixed ${curPath.split("/").pop()} (${res.before_score} → ${res.after_score}/100 · >34w ${res.long_before} → ${res.long_after} · ${res.changed_lines} line(s)) — Recompiling PDF! (Cmd+Z to undo)`);
        } else {
          toast(`✓ ${curPath.split("/").pop()} is already 100% clean (${res.after_score}/100 · >34w: ${res.long_after})!`);
        }
        return;
      }

      // Project-wide 1-Click path (.tex + .bib + recompile)
      if (App.proj === explicitProj && Editor.cm) {
        await Editor.saveAll().catch(() => {});
      }
      toast(`⏳ Running 1-Click Master Corrector across ${explicitProj}…`);
      const res = await api(`p/${encodeURIComponent(explicitProj)}/oneclick-correct`, {
        body: { scope: "project", mode, apply: true, recompile: Boolean(opts.project && opts.project !== App.proj) },
      });
      if (App.proj === explicitProj && res.changed) {
        if (Editor.current && (res.modified_files || []).includes(Editor.current)) {
          const fresh = await api(P("file", { path: Editor.current }));
          await Editor.setContent(Editor.current, fresh.content, false);
          const d = Editor.docs.get(Editor.current);
          if (d) { d.saved = fresh.content; d.gen = d.doc.changeGeneration(); d.mtime = fresh.mtime; }
          Editor.renderTabs();
        }
        compile();
      } else if (opts.project && Home && !$("#home").hidden) {
        Home.show();
      }
      if (res.changed) {
        toast(`⚡ 1-Click Fixed ${(res.modified_files || []).length} file(s) in ${explicitProj} (${res.before_score} → ${res.after_score}/100 · >34w ${res.long_before} → ${res.long_after})!`);
      } else {
        toast(`✓ ${explicitProj} is already 100% clean (${res.after_score}/100 · 0 automatic edits needed)!`);
      }
    } catch (e) {
      toast("1-Click Corrector error: " + e.message, true);
    } finally {
      if (btn) {
        btn.disabled = false;
        btn.innerHTML = origBtnHtml || "⚡ 1-Click Fix";
      }
    }
  },

  onShowPanel(name) {
    if (name === "originality" && App.proj && !this.lastAudit) {
      this.runAudit();
    }
    if (name === "python" && App.proj) {
      this.refreshPythonScripts();
    }
  },

  onProjectLoaded() {
    this.lastAudit = null;
    this.lastIntegrity = null;
    this.lastIntegrityError = "";
    const hasPptx = (App.files || []).some(f => f.type === "file" && /\.pptx$/i.test(f.path) && !/(^|\/)~\$/.test(f.path));
    ["#btnToolPptxAudit", "#btnTopPptxAudit", "#btnMenuPptxAudit"].forEach(s => { const el = $(s); if (el) el.hidden = !hasPptx; });
    ["#scOrig", "#scHuman", "#scReady"].forEach(s => { const el = $(s); if (el) { el.textContent = "—"; el.className = ""; } });
    const tb = $("#auditTabBody");
    if (tb) tb.innerHTML = '<div class="pad hint">Click <b>⟳</b> above to scan Originality, AI Clichés, ≤3-Line Continuity &amp; Readiness.</div>';
    const po = $("#pyOutput");
    if (po) { po.hidden = true; po.textContent = ""; }
    this.refreshPythonScripts();
  },

  scoreClass(val, good = 82, warn = 65) {
    if (val >= good) return "sc-ok";
    if (val >= warn) return "sc-warn";
    return "sc-bad";
  },

  turnitinBandClass(simPct) {
    if (simPct <= 0.1) return "band-blue";
    if (simPct < 15) return "band-green";
    if (simPct < 25) return "band-yellow";
    if (simPct < 50) return "band-orange";
    return "band-red";
  },

  // ============================================================================
  // TeXPad v4.0 — RYNE-GRADE 10-METRIC STYLOMETRY + 5-DETECTOR CONSENSUS,
  // TURNITIN DOCUMENT-INTEGRITY FLAGS, 12-DIMENSION PPTX AUDIT & STANDARDS VIEWER
  // ============================================================================
  lastIntegrity: null,
  integrityLoading: false,
  _standardsCache: null,

  async getStandards() {
    if (this._standardsCache) return this._standardsCache;
    this._standardsCache = await api("standards");
    return this._standardsCache;
  },

  fmt(v, digits = 2) {
    if (v === null || v === undefined || v === "" || Number.isNaN(Number(v))) return "—";
    return Number(v).toLocaleString(undefined, { maximumFractionDigits: digits });
  },

  pct(v) {
    const n = Number(v);
    if (!Number.isFinite(n)) return 0;
    return Math.max(0, Math.min(100, n));
  },

  sampleText(s) {
    if (s == null) return "";
    if (typeof s !== "object") return String(s);
    return Object.entries(s).map(([k, v]) => `${k}: ${typeof v === "object" ? JSON.stringify(v) : v}`).join(" · ");
  },

  ryneFormulaIndex(formulas) {
    const idx = {};
    (formulas || []).forEach(f => { if (f && f.id) idx[f.id] = f; });
    return idx;
  },

  renderRyneCard(rm, opts = {}) {
    const hdr = `<div class="tp4-card-hd">
        <span class="tp4-card-ico">📈</span>
        <div><b>Ryne-Grade 10-Metric Stylometric &amp; 5-Detector Consensus</b>
        <small>Transparent local computational-linguistics profile · TeXPad v4.0</small></div>
        <span class="spacer"></span>
        ${rm && rm.analyzed_words ? `<span class="tp4-chip">${this.fmt(rm.analyzed_words, 0)} words · ${this.fmt(rm.analyzed_sentences, 0)} sentences · ${this.fmt(rm.analyzed_paragraphs, 0)} paragraphs</span>` : ""}
      </div>`;
    if (!rm || rm.consensus_human_pct == null) {
      return `<div class="tp4-card${opts.compact ? " compact" : ""}">${hdr}<div class="pad hint">${opts.loading ? "⏳ Computing Ryne-Grade stylometric metrics…" : "Ryne-Grade metrics are unavailable for this text (at least a few prose paragraphs are needed)."}</div></div>`;
    }
    const F = this.ryneFormulaIndex(opts.formulas || (this._standardsCache && this._standardsCache.ryne_stylometric_metrics));
    const n = k => Number(rm[k]);
    const st = (ok, warn) => (ok ? "ok" : (warn ? "warn" : "bad"));
    const mattr = n("mattr_100"), hapax = n("hapax_ratio"), fk = n("fk_grade_level");
    const tiles = [
      { abbr: "PPL", name: "Perplexity", val: this.fmt(rm.perplexity_score, 1), sub: `Sentence-level σ ${this.fmt(rm.sentence_perplexity_std, 1)} · higher = less predictable`, cls: "info", f: "perplexity_score" },
      { abbr: "B / CV_L", name: "Goh–Barabási Burstiness / Coefficient of Variation of sentence Length", val: `${this.fmt(rm.burstiness_goh_barabasi, 3)} / ${this.fmt(rm.burstiness_cv, 3)}`, sub: `Target CV_L ≥ 0.36 · Lag-1 step ΔL₁ ${this.fmt(rm.lag1_step_burstiness, 3)}`, cls: st(n("burstiness_cv") >= 0.36, n("burstiness_cv") >= 0.28), f: "burstiness_suite" },
      { abbr: "K", name: "Yule's Characteristic K (lexical richness)", val: this.fmt(rm.yules_k, 1), sub: `Moving-Average Type-Token Ratio (MATTR-100) ${this.fmt(mattr, 3)} · Hapax ${this.fmt(hapax, 3)}`, cls: st(mattr >= 0.68 && mattr <= 0.85 && hapax >= 0.40 && hapax <= 0.72, mattr >= 0.6), f: "lexical_richness" },
      { abbr: "SPD", name: "Syntactic Pattern Diversity", val: this.fmt(rm.syntactic_diversity_spd, 3), sub: "Target ≥ 0.72 (varied sentence openers)", cls: st(n("syntactic_diversity_spd") >= 0.72, n("syntactic_diversity_spd") >= 0.6), f: "syntactic_diversity_spd" },
      { abbr: "TDM / 1k", name: "Formulaic Transition Density per 1,000 words", val: this.fmt(rm.transition_density_per_1k, 2), sub: "Target ≤ 4.0 per 1,000 words", cls: st(n("transition_density_per_1k") <= 4, n("transition_density_per_1k") <= 6), f: "transition_and_cliche_density" },
      { abbr: "Cliché / 1k", name: "Large-Language-Model Cliché Density per 1,000 words", val: this.fmt(rm.cliche_density_per_1k, 2), sub: "Target ≤ 0.5 per 1,000 words", cls: st(n("cliche_density_per_1k") <= 0.5, n("cliche_density_per_1k") <= 1.5), f: "transition_and_cliche_density" },
      { abbr: "SPU", name: "Semantic Pattern Uniformity (adjacent-sentence flatness)", val: this.fmt(rm.semantic_flatness_spu, 3), sub: "Target ≤ 0.78 (natural topical transitions)", cls: st(n("semantic_flatness_spu") <= 0.78, n("semantic_flatness_spu") <= 0.85), f: "semantic_flatness_spu" },
      { abbr: "PCU", name: "Paragraph-Cadence Uniformity", val: this.fmt(rm.paragraph_cadence_uniformity, 3), sub: "Target ≤ 0.45 (varied paragraph depth)", cls: st(n("paragraph_cadence_uniformity") <= 0.45, n("paragraph_cadence_uniformity") <= 0.6), f: "paragraph_cadence_uniformity" },
      { abbr: "FKGL", name: "Flesch–Kincaid Grade Level", val: this.fmt(fk, 2), sub: "Target 12–18 (engineering / biomedical register)", cls: st(fk >= 12 && fk <= 18, fk >= 10 && fk <= 20), f: "readability_and_anti_overspin" },
      { abbr: "Anti-Over-Spin", name: "Anti-Over-Spinning Guard (thesaurus-paraphrase detector)", val: `${this.fmt(rm.anti_overspin_score, 1)}%`, sub: "Target ≥ 90%", cls: st(n("anti_overspin_score") >= 90, n("anti_overspin_score") >= 75), f: "readability_and_anti_overspin" },
    ];
    const tileHtml = tiles.map(t => {
      const fm = F[t.f];
      const tip = fm ? `${fm.name}\n${fm.formula}\nwhere ${fm.symbols}\nHuman target: ${fm.target_human_band}\nSource: ${fm.citation}` : t.name;
      return `<div class="tp4-kpi ${t.cls}" title="${esc(tip)}">
        <span class="tp4-kpi-abbr">${esc(t.abbr)}</span>
        <b>${esc(t.val)}</b>
        <span class="tp4-kpi-name">${esc(t.name)}</span>
        <span class="tp4-kpi-sub">${esc(t.sub)}</span>
      </div>`;
    }).join("");

    const DET = [
      ["turnitin_style", "Turnitin-style"],
      ["gptzero_style", "GPTZero-style"],
      ["originality_style", "Originality-style"],
      ["copyleaks_style", "Copyleaks-style"],
      ["zerogpt_style", "ZeroGPT-style"],
    ];
    const dp = rm.detector_profiles || {};
    const bandCls = h => (h >= 80 ? "ok" : (h >= 65 ? "warn" : "bad"));
    const bars = DET.map(([id, label]) => {
      const d = dp[id] || {};
      const h = Number(d.human_pct != null ? d.human_pct : 100 - Number(d.ai_risk_pct || 0));
      const c = bandCls(h);
      return `<div class="tp4-det">
        <div class="tp4-det-top"><b>${label}</b><span class="spacer"></span><span class="tp4-det-val ${c}">Human ${this.fmt(h, 1)}% · AI ${this.fmt(d.ai_risk_pct, 1)}%</span></div>
        <div class="tp4-bar" role="progressbar" aria-valuenow="${this.pct(h)}" aria-valuemin="0" aria-valuemax="100"><i class="${c}" style="width:${this.pct(h)}%"></i><s title="80% human-consensus target"></s></div>
        ${d.focus ? `<div class="tp4-det-focus">${esc(d.focus)}</div>` : ""}
      </div>`;
    }).join("");

    const cons = Number(rm.consensus_human_pct);
    const consCls = bandCls(cons);
    const consFm = F.detector_profiles;
    const formulaList = Object.values(F);
    const formulaRef = formulaList.length ? `<details class="tp4-formulas">
        <summary>Σ Closed-form formulas, symbol definitions &amp; primary citations (${formulaList.length} metric families)</summary>
        <div class="tp4-table-wrap"><table class="tp4-table">
          <thead><tr><th>Metric</th><th>Closed-form formula</th><th>Where … denotes …</th><th>Human target band</th><th>Primary citation</th></tr></thead>
          <tbody>${formulaList.map(f => `<tr><td><b>${esc(f.name)}</b></td><td><code>${esc(f.formula)}</code></td><td>${esc(f.symbols)}</td><td>${esc(f.target_human_band)}</td><td>${esc(f.citation)}</td></tr>`).join("")}</tbody>
        </table></div>
      </details>` : "";

    return `<div class="tp4-card${opts.compact ? " compact" : ""}">
      ${hdr}
      <div class="tp4-ryne-body">
        <div class="tp4-kpi-grid">${tileHtml}</div>
        <div class="tp4-consensus">
          <div class="tp4-cons-hero">
            <div class="tp4-ring ${consCls}" style="--p:${this.pct(cons)}"><span><b>${this.fmt(cons, 1)}%</b><small>Consensus Human</small></span></div>
            <div class="tp4-cons-text">
              <b>Calibrated Local Stylometric Estimate</b>
              <span>${rm.status === "insufficient_text"
                ? "Insufficient prose (&lt;150 masked words) for a calibrated estimate"
                : `Machine-style estimate ${this.fmt(rm.consensus_ai_risk_pct, 1)}%` +
                  (rm.ci_low != null && rm.ci_high != null ? ` [90% CI ${this.fmt(100 * rm.ci_low, 0)}–${this.fmt(100 * rm.ci_high, 0)}%]` : "") +
                  ` · Local model only (not proprietary Turnitin/GPTZero)`}</span>
              ${consFm ? `<code title="${esc(consFm.citation)}">${esc(consFm.formula)}</code>` : ""}
            </div>
          </div>
          <div class="tp4-det-list">${bars}</div>
        </div>
      </div>
      ${formulaRef}
      ${rm.disclaimer ? `<div class="tp4-disclaimer">ℹ ${esc(rm.disclaimer)}</div>` : ""}
    </div>`;
  },

  renderIntegrityCard(ti, opts = {}) {
    const hdrRight = ti
      ? (ti.integrity_clean
          ? `<span class="tp4-chip ok">✓ Integrity Clean · 0 flags</span>`
          : `<span class="tp4-chip bad">⚠ ${ti.total_integrity_flags || 0} integrity flag(s)</span>`)
      : "";
    const hdr = `<div class="tp4-card-hd">
        <span class="tp4-card-ico">🛡</span>
        <div><b>Turnitin Document Integrity Flags</b>
        <small>Official 5-band similarity colour · hidden-text · replaced-character · authorship consistency</small></div>
        <span class="spacer"></span>${hdrRight}
      </div>`;
    if (!ti) {
      return `<div class="tp4-card${opts.compact ? " compact" : ""}">${hdr}<div class="pad hint">${opts.error ? `<span style="color:var(--err)">Integrity flags unavailable: ${esc(opts.error)}</span>` : "⏳ Computing Turnitin document-integrity flags…"}</div></div>`;
    }
    const band = ti.similarity_band || {};
    const BANDS = [
      ["Blue", "#1D4EB0", "0%"],
      ["Green", "#0D7468", "1–24%"],
      ["Yellow", "#B87C18", "25–49%"],
      ["Orange", "#C85A17", "50–74%"],
      ["Red", "#8A2438", "75–100%"],
    ];
    const legend = BANDS.map(([nm, hex, rg]) =>
      `<span class="tp4-band-seg${nm === band.band ? " on" : ""}" style="--bc:${hex}"><b>${nm}</b><small>${rg}</small></span>`
    ).join("");
    const ht = ti.hidden_text_flag || {};
    const rc = ti.replaced_characters_flag || {};
    const ia = ti.intrinsic_authorship || {};
    const tca = ti.tca_connector || {};
    const cons = Number(ia.consistency_pct != null ? ia.consistency_pct : 100);
    const consCls = cons >= 86 ? "ok" : (cons >= 70 ? "warn" : "bad");
    const samples = arr => (arr && arr.length)
      ? `<ul class="tp4-samples">${arr.slice(0, 6).map(s => `<li><code>${esc(this.sampleText(s))}</code></li>`).join("")}</ul>`
      : "";
    const flagRow = (trig, title, detail, extra = "") => `<div class="tp4-flag ${trig ? "bad" : "ok"}">
        <span class="tp4-flag-ico">${trig ? "⚠" : "✓"}</span>
        <div class="tp4-flag-main"><b>${title}</b><span>${detail}</span>${extra}</div>
        <span class="tp4-flag-state">${trig ? "FLAGGED" : "CLEAR"}</span>
      </div>`;
    const windows = ia.windows || [];
    const drift = ia.drift_alerts || [];
    const simTxt = opts.similarity != null ? ` · ${this.fmt(opts.similarity, 1)}% similarity` : "";
    return `<div class="tp4-card${opts.compact ? " compact" : ""}">
      ${hdr}
      <div class="tp4-band-row">
        <span class="tp4-band-pill" style="--bc:${esc(band.hex || "#0D7468")}">● ${esc(band.band || "Green")} · ${esc(band.range || "")}${esc(simTxt)}</span>
        <span class="tp4-band-label">${esc(band.label || "")}</span>
      </div>
      <div class="tp4-band-legend" title="Turnitin Similarity Report colour bands">${legend}</div>
      <div class="tp4-flags">
        ${flagRow(ht.triggered, "Hidden / Zero-Width / White-Text Trap", `${this.fmt(ht.invisible_char_count || 0, 0)} zero-width or invisible character(s) · ${this.fmt(ht.white_text_trap_count || 0, 0)} white-text trap(s)`, samples(ht.samples))}
        ${flagRow(rc.triggered, "Replaced Characters / Homoglyph Substitution", `${this.fmt(rc.homoglyph_count || 0, 0)} look-alike Cyrillic / Greek / full-width glyph(s) replacing Latin letters`, samples(rc.samples))}
      </div>
      <div class="tp4-auth">
        <div class="tp4-auth-top"><b>Cross-Section Intrinsic Authorship Consistency</b><span class="spacer"></span><span class="tp4-det-val ${consCls}">${this.fmt(cons, 1)}%</span></div>
        <div class="tp4-bar"><i class="${consCls}" style="width:${this.pct(cons)}%"></i></div>
        <div class="tp4-auth-sub">${this.fmt(ia.window_count || 0, 0)} stylometric window(s) of ~450 words · ${this.fmt(ia.voice_drift_alert_count || 0, 0)} voice-drift alert(s) · type-token ratio (TTR) and function-word ratio compared per window</div>
        ${windows.length ? `<div class="tp4-win-row">${windows.map(w => `<span class="tp4-win${drift.some(d => d.window === w.window) ? " drift" : ""}" title="Window ${w.window}: ${w.words} words · mean sentence ${w.mean_sent_len} words · TTR ${w.ttr} · function-word ratio ${w.func_ratio}">W${w.window} · ${this.fmt(w.mean_sent_len, 1)} w/sent · TTR ${this.fmt(w.ttr, 3)}</span>`).join("")}</div>` : ""}
        ${drift.length ? `<ul class="tp4-samples">${drift.map(d => `<li>⚠ ${esc(d.detail || ("Window " + d.window))}</li>`).join("")}</ul>` : ""}
      </div>
      <div class="tp4-tca ${tca.configured ? "ok" : ""}">
        <b>Turnitin Core API (TCA) connector:</b> ${tca.configured ? "✓ Configured — official submissions enabled" : "Not configured — transparent local TeXPad engine active"}
        ${!tca.configured && (tca.env_vars || []).length ? `<small>Set ${(tca.env_vars || []).map(v => `<code>${esc(v)}</code>`).join(" &amp; ")} to enable${tca.api_spec ? ` (${esc(tca.api_spec)})` : ""}.</small>` : ""}
      </div>
    </div>`;
  },

  async loadProjectIntegrity(scope, curFile) {
    if (!App.proj) return;
    const projAtStart = App.proj;
    this.integrityLoading = true;
    this.lastIntegrityError = "";
    try {
      const q = { main: App.activeTarget || App.settings.main || "" };
      if (scope === "file" && curFile) q.path = curFile;
      const res = await api(P("turnitin-integrity", q));
      if (App.proj !== projAtStart) return;
      this.lastIntegrity = res.turnitin_integrity || null;
    } catch (e) {
      this.lastIntegrity = null;
      this.lastIntegrityError = e.message;
    } finally {
      this.integrityLoading = false;
      if (App.proj === projAtStart && (this.activeTab === "ai" || this.activeTab === "plag")) this.renderAuditTab();
    }
  },

  // ---------------------------------------------------------------- 18-Dimension Scientific PPTX Audit
  async openPptxAuditModal(projName = "") {
    const pName = projName || App.proj;
    if (!pName) return toast("Open or select a project containing .pptx decks first.");
    const body = document.createElement("div");
    body.className = "tp4-pptx";
    body.innerHTML = `<div class="pad hint">⏳ Running 18-Dimension Scientific PPTX Grader (typography floor, zero black, geometry, overflow, collisions, per-slide acronyms, SI casing, Assertion-Evidence, anti-bullet-wall, formulas, speaker notes, scope) on <b>${esc(pName)}</b>…</div>`;
    const studioUrl = `/api/p/${encodeURIComponent(pName)}/slide-studio.html`;
    Modal.open({
      title: `📊 18-Dimension Scientific PPTX Audit — ${pName}`,
      wide: true,
      body,
      buttons: [
        { label: "🎬 Open Slide Studio", onClick: () => { window.open(studioUrl, "_blank", "noopener"); return true; } },
        { label: "📘 TeXPad v4.0 Standards", onClick: () => { setTimeout(() => this.openStandardsModal("pptx"), 50); } },
        { label: "Close", primary: true },
      ],
    });
    let rep;
    try {
      rep = await api(`p/${encodeURIComponent(pName)}/audit-pptx`);
    } catch (e) {
      body.innerHTML = `<div class="pad" style="color:var(--err)">PPTX audit error: ${esc(e.message)}</div>`;
      return;
    }
    const decks = rep.decks || [];
    if (!decks.length) {
      body.innerHTML = `<div class="pad hint">No editable <code>.pptx</code> decks were found in <b>${esc(pName)}</b>. Add a deck to the project folder and re-run this audit.</div>`;
      return;
    }
    let sel = 0;
    const vqaCache = {};
    const gradeCls = g => (/^A/.test(g || "") ? "ok" : (/^B/.test(g || "") ? "warn" : "bad"));
    const kpi = (ok, warn, label, val, sub) => `<div class="tp4-kpi ${ok ? "ok" : (warn ? "warn" : "bad")}">
        <span class="tp4-kpi-abbr">${label}</span><b>${val}</b><span class="tp4-kpi-sub">${sub}</span></div>`;

    const paint = () => {
      const d = decks[sel] || decks[0];
      const a = d.audit || {};
      const acr = a.unexplained_acronyms_by_slide || {};
      const acrSlides = Object.keys(acr).sort((x, y) => (+x) - (+y));
      const weak = a.weak_headlines || [];
      const overflow = a.text_overflow_details || [];
      const coll = a.text_collision_details || [];
      const si = a.si_casing_issues || [];
      const bw = a.bullet_wall_slides || [];
      const checks = a.checks || [];
      const passN = checks.filter(c => c.status === "pass").length;
      const vqa = vqaCache[d.path];
      const list = decks.map((x, i) => {
        const xa = x.audit || {};
        return `<button class="tp4-deck${i === sel ? " active" : ""}" data-deck="${i}">
          <span class="tp4-grade ${gradeCls(xa.scientific_grade)}">${esc(xa.scientific_grade || "—")}</span>
          <span class="tp4-deck-main"><b>${esc(x.path.split("/").pop())}</b><small>${this.fmt(xa.slide_count, 0)} slides · score ${this.fmt(xa.scientific_grade_score, 1)}%</small></span>
        </button>`;
      }).join("");
      body.innerHTML = `
        <div class="tp4-pptx-layout">
          <aside class="tp4-deck-list"><div class="studio-sec-hdr">${decks.length} Deck(s)</div>${list}</aside>
          <section class="tp4-deck-detail">
            <div class="tp4-card">
              <div class="tp4-card-hd">
                <span class="tp4-grade big ${gradeCls(a.scientific_grade)}">${esc(a.scientific_grade || "—")}</span>
                <div><b>${esc(d.path)}</b><small>Scientific grade score ${this.fmt(a.scientific_grade_score, 1)}% · ${passN}/${checks.length} hard gates passed · ${this.fmt(a.slide_count, 0)} slides · ${this.fmt(a.pic_count, 0)} visuals · ${this.fmt(a.table_count, 0)} tables</small></div>
                <span class="spacer"></span>
                <button class="btn sm" id="tp4BtnVqa" title="Headless LibreOffice → PDF → PNG visual inspection (whitespace %, bottom-edge clipping)">🖼 ${vqa ? "Re-run" : "Run"} Visual PNG QA</button>
              </div>
              <div class="tp4-kpi-grid pptx">
                ${kpi(a.font_floor_ok, false, "1 · Typography floor", `${this.fmt(a.min_pt, 1)} pt`, "Minimum run size · target ≥ 12.0 pt")}
                ${kpi(a.zero_black_ok, false, "2 · Zero pure black", this.fmt(a.pure_black_tag_count || 0, 0), "#000000 tags in Office Open XML (OOXML)")}
                ${kpi(a.geometry_ok, false, "3 · 16:9 canvas bounds", this.fmt(a.oob_shape_count || 0, 0), "Out-of-bounds shapes")}
                ${kpi(!a.text_overflow_count, false, "4 · Text overflow", this.fmt(a.text_overflow_count || 0, 0), "Text boxes spilling vertically")}
                ${kpi(!a.text_collision_count, (a.text_collision_count || 0) <= 2, "5 · Text collisions", this.fmt(a.text_collision_count || 0, 0), "Overlapping text-box pairs")}
                ${kpi(!a.unexplained_acronym_count, false, "6 · Per-slide acronyms", this.fmt(a.unexplained_acronym_count || 0, 0), `Unexplained across ${acrSlides.length} slide(s)`)}
                ${kpi(!a.si_casing_issue_count, false, "7 · SI-unit casing", this.fmt(a.si_casing_issue_count || 0, 0), "μm / mm / kPa corruptions")}
                ${kpi(Number(a.ae_headline_score_pct) >= 90, Number(a.ae_headline_score_pct) >= 75, "8 · Assertion–Evidence", `${this.fmt(a.ae_headline_score_pct, 1)}%`, "Declarative takeaway headlines")}
                ${kpi(!bw.length && !a.dense_slide_count, bw.length <= 1, "9 · Anti-bullet-wall", `${this.fmt(a.avg_words_per_slide, 0)} w/slide`, `${bw.length} bullet walls · max ${this.fmt(a.max_words_per_slide, 0)} words`)}
                ${kpi(a.formula_self_explanatory_ok, false, "10 · Cited formulas", a.formula_self_explanatory_ok ? "✓" : "✗", `${this.fmt(a.formula_slides_count || 0, 0)} formula slide(s) with symbols + citation`)}
                ${kpi(Number(a.notes_coverage_pct) >= 90, Number(a.notes_coverage_pct) >= 60, "11 · Speaker notes", `${this.fmt(a.notes_coverage_pct, 1)}%`, "Slides with presenter scripts")}
                ${kpi(a.pure_computational_ok && a.soas_zero_results_ok, false, "12 · Scope governance", a.pure_computational_ok && a.soas_zero_results_ok ? "✓" : "✗", "Pure computational · SoAS zero results")}
              </div>
              ${vqa ? `<div class="tp4-vqa">${vqa.ok
                ? `🖼 <b>Visual PNG QA:</b> ${this.fmt(vqa.slide_count, 0)} slides rendered · average editorial whitespace <b>${this.fmt(vqa.avg_whitespace_pct, 1)}%</b> (target 30–40%) · bottom-edge clipping risk on ${(vqa.bottom_clip_slides || []).length ? `<b style="color:var(--err)">slides ${esc((vqa.bottom_clip_slides || []).join(", "))}</b>` : "<b>0 slides</b>"}`
                : `<span style="color:var(--err)">Visual QA unavailable: ${esc(vqa.error || "unknown error")}</span>`}</div>` : ""}
            </div>

            <div class="studio-sec-hdr">Hard Quality Gates (${passN}/${checks.length} passed)</div>
            <div class="tp4-table-wrap"><table class="tp4-table">
              <thead><tr><th style="width:84px">Status</th><th>Gate</th><th>Verification detail</th></tr></thead>
              <tbody>${checks.map(c => `<tr><td><span class="pf-pill ${c.status === "pass" ? "pass" : (c.status === "warn" ? "warn" : "fail")}">${esc((c.status || "").toUpperCase())}</span></td><td><b>${esc(c.title)}</b></td><td>${esc(c.detail)}</td></tr>`).join("")}</tbody>
            </table></div>

            ${acrSlides.length ? `<details class="tp4-formulas"><summary>⚠ Unexplained abbreviations per slide (${this.fmt(a.unexplained_acronym_count, 0)} across ${acrSlides.length} slides) — expand each on its own slide</summary>
              <div class="tp4-table-wrap"><table class="tp4-table"><thead><tr><th style="width:70px">Slide</th><th>Acronyms needing an on-slide plain-English expansion</th></tr></thead>
              <tbody>${acrSlides.map(s => `<tr><td><b>${esc(s)}</b></td><td>${(acr[s] || []).map(x => `<span class="tp4-acr">${esc(x)}</span>`).join(" ")}</td></tr>`).join("")}</tbody></table></div></details>` : ""}
            ${weak.length ? `<details class="tp4-formulas"><summary>Weak Assertion–Evidence headlines (${weak.length})</summary><ul class="tp4-samples">${weak.map(w => `<li><b>Slide ${esc(w.slide)}</b> (${esc(w.words)} words): “${esc(w.headline)}”</li>`).join("")}</ul></details>` : ""}
            ${overflow.length ? `<details class="tp4-formulas"><summary>Text overflow details (${overflow.length})</summary><ul class="tp4-samples">${overflow.map(o => `<li><code>${esc(this.sampleText(o))}</code></li>`).join("")}</ul></details>` : ""}
            ${coll.length ? `<details class="tp4-formulas"><summary>Text-box collision details (${coll.length})</summary><ul class="tp4-samples">${coll.map(o => `<li><code>${esc(this.sampleText(o))}</code></li>`).join("")}</ul></details>` : ""}
            ${si.length ? `<details class="tp4-formulas"><summary>SI-unit casing issues (${si.length})</summary><ul class="tp4-samples">${si.map(o => `<li><code>${esc(this.sampleText(o))}</code></li>`).join("")}</ul></details>` : ""}
            ${bw.length ? `<details class="tp4-formulas"><summary>Bullet-wall slides (${bw.length})</summary><ul class="tp4-samples">${bw.map(o => `<li><code>${esc(this.sampleText(o))}</code></li>`).join("")}</ul></details>` : ""}
          </section>
        </div>`;
      const vBtn = $("#tp4BtnVqa", body);
      if (vBtn) vBtn.onclick = async () => {
        vBtn.disabled = true;
        vBtn.textContent = "⏳ Rendering slides…";
        try {
          const r = await api(`p/${encodeURIComponent(pName)}/audit-pptx?` + new URLSearchParams({ path: d.path, visual_qa: "1" }));
          vqaCache[d.path] = r.visual_qa || { ok: false, error: "No visual QA telemetry returned" };
          if (r.audit) d.audit = r.audit;
        } catch (e) {
          vqaCache[d.path] = { ok: false, error: e.message };
        }
        paint();
      };
    };
    body.addEventListener("click", e => {
      const b = e.target.closest("[data-deck]");
      if (!b) return;
      sel = +b.dataset.deck || 0;
      paint();
    });
    paint();
  },

  // ---------------------------------------------------------------- TeXPad v4.0 Standards Constitution
  async openStandardsModal(initialTab = "gates") {
    const body = document.createElement("div");
    body.className = "tp4-std";
    body.innerHTML = `<div class="pad hint">⏳ Loading TeXPad v4.0 Standards Constitution…</div>`;
    Modal.open({
      title: "📘 TeXPad v4.0 Standards Constitution — 44 Gates · Ryne Metrics · Assertion-Evidence PPTX · Royal Palette",
      wide: true,
      body,
      buttons: [{ label: "Close", primary: true }],
    });
    let s, sys = {};
    try {
      [s, sys] = await Promise.all([this.getStandards(), api("system").catch(() => ({}))]);
    } catch (e) {
      body.innerHTML = `<div class="pad" style="color:var(--err)">Standards load error: ${esc(e.message)}</div>`;
      return;
    }
    const ms = s.manuscript_standards || {};
    const ps = s.presentation_standards || {};
    const pal = s.palette || {};
    const gates = s.gates || [];
    const ryne = s.ryne_stylometric_metrics || [];
    const paradigms = s.ai_evaluation_paradigms || [];
    const label = k => k.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
    const valHtml = v => Array.isArray(v)
      ? `<ul class="tp4-samples">${v.map(x => `<li>${esc(typeof x === "object" ? this.sampleText(x) : x)}</li>`).join("")}</ul>`
      : (v && typeof v === "object"
          ? `<ul class="tp4-samples">${Object.entries(v).map(([k, x]) => `<li><b>${esc(label(k))}:</b> ${esc(typeof x === "object" ? this.sampleText(x) : x)}</li>`).join("")}</ul>`
          : esc(v));
    const tabs = {
      gates: () => `<div class="tp4-table-wrap"><table class="tp4-table">
          <thead><tr><th style="width:52px">#</th><th>Governance gate</th><th style="width:210px">Identifier</th></tr></thead>
          <tbody>${gates.map(g => `<tr><td><b>${esc(g.number)}</b></td><td>${esc(g.title)}</td><td><code>${esc(g.id)}</code></td></tr>`).join("")}</tbody></table></div>`,
      ryne: () => `<div class="tp4-table-wrap"><table class="tp4-table">
          <thead><tr><th>Metric</th><th>Closed-form formula</th><th>Where … denotes …</th><th>Human target band</th><th>Primary citation</th></tr></thead>
          <tbody>${ryne.map(f => `<tr><td><b>${esc(f.name)}</b></td><td><code>${esc(f.formula)}</code></td><td>${esc(f.symbols)}</td><td>${esc(f.target_human_band)}</td><td>${esc(f.citation)}</td></tr>`).join("")}</tbody></table></div>`,
      paradigms: () => `<div class="tp4-table-wrap"><table class="tp4-table">
          <thead><tr><th>Tool / Paradigm</th><th>Primary Role &amp; Context</th><th>How It Evaluates Text</th><th>Key Caveats / Limitations</th><th>TeXPad Provenance Safeguard</th></tr></thead>
          <tbody>${paradigms.map(p => `<tr><td><b>${esc(p.tool)}</b></td><td>${esc(p.primary_role)}</td><td>${esc(p.how_it_evaluates)}</td><td>${esc(p.key_caveats)}</td><td>${esc(p.texpad_safeguard)}</td></tr>`).join("")}</tbody></table></div>`,
      pptx: () => {
        const ty = ps.typography || {};
        return `<div class="studio-sec-hdr">Methodology</div><ul class="tp4-samples">${(ps.methodology || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>
          <div class="studio-sec-hdr">Typography (${esc(ty.font_family || "")} · strict minimum ${esc(ty.strict_minimum_pt || 12)} pt)</div>
          <div class="tp4-table-wrap"><table class="tp4-table"><thead><tr><th>Element</th><th>Recommended size</th></tr></thead>
          <tbody>${Object.entries(ty.recommended_hierarchy_pt || {}).map(([k, v]) => `<tr><td>${esc(label(k))}</td><td>${esc(v)}</td></tr>`).join("")}</tbody></table></div>
          <div class="studio-sec-hdr">12 Hard Quality Gates</div><ul class="tp4-samples">${(ps.hard_quality_gates || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>
          <div class="studio-sec-hdr">Six Visual Archetypes</div><ul class="tp4-samples">${(ps.six_visual_archetypes || []).map(x => `<li>${esc(x)}</li>`).join("")}</ul>`;
      },
      manuscript: () => `<div class="tp4-table-wrap"><table class="tp4-table"><thead><tr><th style="width:260px">Standard</th><th>Requirement</th></tr></thead>
          <tbody>${Object.entries(ms).map(([k, v]) => `<tr><td><b>${esc(label(k))}</b></td><td>${valHtml(v)}</td></tr>`).join("")}</tbody></table></div>`,
      palette: () => `<div class="tp4-swatches">${Object.entries(pal).map(([k, hex]) => {
          const forbidden = /forbidden|black/i.test(k);
          return `<div class="tp4-swatch${forbidden ? " forbidden" : ""}">${forbidden ? `<i title="Forbidden colour — never rendered">✗</i>` : `<i style="background:${esc(hex)}"></i>`}<b>${esc(label(k))}</b><code>${esc(hex)}</code>${forbidden ? "<small>✗ Forbidden everywhere</small>" : ""}</div>`;
        }).join("")}</div>`,
    };
    const tabLabels = [
      ["gates", `🛡 ${gates.length || s.gate_count || 26} Governance Gates`],
      ["ryne", `📈 Ryne Stylometric Formulas (${ryne.length})`],
      ["paradigms", `🤖 5-Tool AI Paradigms & Caveats (${paradigms.length || 5})`],
      ["pptx", "📊 Assertion-Evidence PPTX Rubric"],
      ["manuscript", "📝 Manuscript Standards"],
      ["palette", "🎨 Royal Academic Palette"],
    ];
    let active = tabs[initialTab] ? initialTab : "gates";
    const paint = () => {
      body.innerHTML = `
        <div class="tp4-std-head">
          <span class="tp4-chip ok">TeXPad v${esc(sys.version || "4.0")} · Standards ${esc(s.version || "")}</span>
          <span class="tp4-chip">${esc(s.gate_count || gates.length)}-Gate Governance Engine</span>
          ${sys.turnitin_engine ? `<span class="tp4-chip">Engine: <code>${esc(sys.turnitin_engine)}</code></span>` : ""}
          <span class="tp4-chip">Body ${esc(ms.body_font_pt || 14)} pt Times New Roman · floor ${esc(ms.minimum_font_floor_pt || 12)} pt · zero #000000</span>
        </div>
        <div class="chips tp4-std-tabs">${tabLabels.map(([k, l]) => `<button data-stab="${k}" class="${k === active ? "active" : ""}">${esc(l)}</button>`).join("")}</div>
        <div class="tp4-std-body">${tabs[active]()}</div>`;
    };
    body.addEventListener("click", e => {
      const b = e.target.closest("[data-stab]");
      if (!b) return;
      active = b.dataset.stab;
      paint();
    });
    paint();
  },

  async runAudit() {
    if (!App.proj) return;
    const tb = $("#auditTabBody");
    if (tb) tb.innerHTML = '<div class="pad hint">⟳ Running unlimited Turnitin-grade Winnowing + AI Stylometric + ≤3-Line &amp; Symbol audit…</div>';
    try {
      await Editor.saveAll();
      const scope = ($("#auditScope") && $("#auditScope").value) || "file";
      const exQ = ($("#chkExQuotes") && $("#chkExQuotes").checked) ? "1" : "0";
      const exC = ($("#chkExCompanion") && $("#chkExCompanion").checked) ? "1" : "0";
      const curFile = (Editor.current && ext(Editor.current) === "tex") ? Editor.current : (App.activeTarget || App.settings.main || "");
      const res = await api(P("audit", {
        scope,
        path: curFile,
        main: App.activeTarget || App.settings.main || "",
        exclude_quotes: exQ,
        exclude_companion: exC,
      }));
      this.lastAudit = res;
      this.lastIntegrity = null;
      this.lastIntegrityError = "";

      const orig = res.originality || {};
      const ai = res.ai || {};
      const pf = res.preflight || {};
      const rmTop = res.ryne_metrics || ai.ryne_metrics || {};

      const oEl = $("#scOrig"), hEl = $("#scHuman"), rEl = $("#scReady");
      if (oEl) {
        oEl.textContent = (orig.originality_score != null ? orig.originality_score : "—") + "%";
        oEl.className = this.scoreClass(orig.originality_score || 0, 84, 68);
        $("#scOrigSub").textContent = `Sim ${orig.similarity_index ?? 0}% (${orig.turnitin_color || "green"})`;
      }
      if (hEl) {
        hEl.textContent = (ai.human_naturalness_score != null ? ai.human_naturalness_score : "—") + "%";
        hEl.className = this.scoreClass(ai.human_naturalness_score || 0, 80, 60);
        $("#scHumanSub").textContent = rmTop.consensus_human_pct != null
          ? `AI ${ai.ai_risk_score ?? 0}% · Consensus ${rmTop.consensus_human_pct}% human`
          : `AI ${ai.ai_risk_score ?? 0}% · CV ${ai.burstiness_cv ?? "—"}`;
      }
      if (rEl) {
        rEl.textContent = (pf.readiness_score != null ? pf.readiness_score : "—") + "%";
        rEl.className = this.scoreClass(pf.readiness_score || 0, 85, 68);
        const checks = pf.checks || [];
        const passed = checks.filter(c => c.status === "pass").length;
        $("#scReadySub").textContent = `${passed}/${checks.length} gates passed`;
      }
      this.renderAuditTab();
      this.loadProjectIntegrity(scope, curFile);
    } catch (e) {
      if (tb) tb.innerHTML = `<div class="pad hint" style="color:var(--err)">Audit failed: ${esc(e.message)}</div>`;
    }
  },

  renderAuditTab() {
    const tb = $("#auditTabBody");
    if (!tb || !this.lastAudit) return;
    const { originality: orig = {}, ai = {}, preflight: pf = {}, path: auditedPath = "" } = this.lastAudit;
    const rmSide = this.lastAudit.ryne_metrics || ai.ryne_metrics || null;
    const integritySide = this.renderIntegrityCard(this.lastIntegrity, {
      compact: true,
      similarity: orig.similarity_index,
      error: !this.integrityLoading && !this.lastIntegrity ? (this.lastIntegrityError || "") : "",
    });

    if (this.activeTab === "ai") {
      const spans = ai.flagged_spans || [];
      const ex = ai.explanations || (ai.strict_forensics && ai.strict_forensics.explanations) || {};
      const flgPct = (ai.strict_ai_estimate_pct != null) ? ai.strict_ai_estimate_pct : ((ai.strict_forensics && ai.strict_forensics.strict_ai_estimate_pct) ?? 0);
      const ciBadge = (ai.calibrated_prob != null && ai.ci_low != null && ai.ci_high != null)
        ? `${this.fmt(100 * ai.calibrated_prob, 1)}% (${this.fmt(100 * ai.ci_low, 0)}–${this.fmt(100 * ai.ci_high, 0)}%)`
        : (ai.ai_estimate_status === "insufficient_text" ? "N/A (<150w)" : `${ai.ai_risk_score ?? 0}%`);
      let html = this.renderRyneCard(rmSide, { compact: true }) + integritySide + `<div class="metric-strip">
        <div><span>Calibrated Est.</span><b>${ciBadge}</b></div>
        <div><span>Flagged Prose</span><b>${this.fmt(flgPct, 1)}%</b></div>
        <div><span>Burstiness CV</span><b>${ai.burstiness_cv ?? "—"}</b></div>
        <div><span>Avg Sent.</span><b>${ai.avg_sentence_words ?? 0}w</b></div>
      </div>`;
      if (ex.summary) {
        const aiList = (ex.ai_leaning || []).map(e => `<li>${esc(e.text)}</li>`).join("");
        const huList = (ex.human_leaning || []).map(e => `<li>${esc(e.text)}</li>`).join("");
        html += `<div class="audit-card" style="cursor:default">
          <div class="ac-top"><span class="ac-tag">Local Diagnostic</span><b>${esc(ex.summary)}</b></div>
          ${aiList ? `<div class="ac-sub"><b>Formulaic / AI-leaning signals:</b><ul style="margin:4px 0 4px 16px">${aiList}</ul></div>` : ""}
          ${huList ? `<div class="ac-sub"><b>Varied / human-leaning signals:</b><ul style="margin:4px 0 4px 16px">${huList}</ul></div>` : ""}
          ${ai.disclaimer ? `<div class="ac-sub" style="opacity:.8">ℹ ${esc(ai.disclaimer)}</div>` : ""}
        </div>`;
      }
      if (!spans.length) {
        html += `<div class="studio-ok">✓ Zero stock cliché phrases detected across ${ai.total_words || 0} words (local calibrated estimate ${ciBadge}; not proprietary Turnitin).</div>`;
      } else {
        html += `<div class="pad hint">Showing all <b>${spans.length}</b> flagged span(s) (unlimited). Click to jump, or click <b>✨ Preview &amp; Apply Safe Fix</b>:</div>`;
        html += spans.map(s => `<div class="audit-card warn" data-jump-line="${s.line}" data-jump-file="${esc(auditedPath)}">
          <div class="ac-top"><span class="ac-tag">${esc(s.category)}</span><b>“${esc(s.phrase)}”</b><span class="spacer"></span><small>L${s.line}</small></div>
          <div class="ac-sub">→ Prefer: <code>${esc(s.suggestion)}</code></div>
        </div>`).join("");
      }
      tb.innerHTML = html;
      return;
    }

    if (this.activeTab === "plag") {
      const matches = orig.corpus_matches || [];
      const ovs = orig.overlapping_sentences || [];
      const reps = orig.internal_repeats || [];
      let html = integritySide + `<div class="metric-strip">
        <div><span>Similarity</span><b>${orig.similarity_index ?? 0}%</b></div>
        <div><span>Winnowing</span><b>${orig.max_cross_project_pct ?? 0}%</b></div>
        <div><span>Self-Repeats</span><b>${reps.length}</b></div>
        <div><span>Sentences</span><b>${orig.total_sentences ?? 0}</b></div>
      </div>`;
      if (matches.length) {
        html += `<div class="studio-sec-hdr">Matched Sources (${matches.length})</div>` + matches.map(m =>
          `<div class="audit-card"><div class="ac-top"><b>${esc(m.project)}</b><span class="spacer"></span><span class="ac-tag">${m.overlap_pct}% · Winnow ${m.winnow_pct ?? 0}% · Cos ${m.paraphrase_cosine_pct ?? 0}%</span></div></div>`
        ).join("");
      }
      if (ovs.length) {
        html += `<div class="studio-sec-hdr">Overlapping Passages (${ovs.length})</div>` + ovs.map(o =>
          `<div class="audit-card warn" data-jump-line="${o.line}" data-jump-file="${esc(auditedPath)}">
            <div class="ac-top"><span class="ac-tag">${esc(o.matched_project)}</span><span class="spacer"></span><small>L${o.line}</small></div>
            <div class="ac-sub">${esc(o.sentence)}</div>
          </div>`
        ).join("");
      }
      if (reps.length) {
        html += `<div class="studio-sec-hdr">Internal Self-Repetition (${reps.length})</div>` + reps.map(r =>
          `<div class="audit-card warn" data-jump-line="${r.second_line || r.first_line}" data-jump-file="${esc(auditedPath)}">
            <div class="ac-top"><span class="ac-tag">Repeated ${orig.min_match_words || 8}-gram</span><span class="spacer"></span><small>L${r.first_line} &amp; L${r.second_line}</small></div>
            <div class="ac-sub">“${esc(r.phrase)}”</div>
          </div>`
        ).join("");
      }
      if (!matches.length && !reps.length && !ovs.length) {
        html += `<div class="studio-ok">✓ High originality (${orig.originality_score ?? 100}%): zero source overlaps or internal self-plagiarism detected.</div>`;
      }
      tb.innerHTML = html;
      return;
    }

    if (this.activeTab === "lines") {
      const longSents = ai.long_sentences || [];
      const unjEqs = ai.unjustified_equations || [];
      let html = `<div class="metric-strip">
        <div><span>Max Sent.</span><b>${ai.max_sentence_words_observed ?? 0}w</b></div>
        <div><span>&gt;3-Line Sents</span><b>${longSents.length}</b></div>
        <div><span>Unjust. Eqs</span><b>${unjEqs.length}</b></div>
        <div><span>Passive</span><b>${ai.passive_voice_pct ?? 0}%</b></div>
      </div>`;
      if (!longSents.length && !unjEqs.length) {
        html += `<div class="studio-ok">✓ Every sentence stays within ≤2–3 printed lines (≤34 words) and every numbered equation defines its symbols in context!</div>`;
      } else {
        if (longSents.length) {
          html += `<div class="studio-sec-hdr">Sentences Exceeding 2–3 Printed Lines (${longSents.length})</div>` + longSents.map(s =>
            `<div class="audit-card warn" data-jump-line="${s.line}" data-jump-file="${esc(auditedPath)}">
              <div class="ac-top"><span class="ac-tag">${s.word_count} words (~${s.est_printed_lines} lines)</span><span class="spacer"></span><small>L${s.line}</small></div>
              <div class="ac-sub">${esc(s.sentence)}</div>
            </div>`
          ).join("");
        }
        if (unjEqs.length) {
          html += `<div class="studio-sec-hdr">Equations Missing Symbol Definitions (${unjEqs.length})</div>` + unjEqs.map(eq =>
            `<div class="audit-card fail" data-jump-line="${eq.line}" data-jump-file="${esc(auditedPath)}">
              <div class="ac-top"><span class="ac-tag">${esc(eq.label)}</span><span class="spacer"></span><small>L${eq.line}</small></div>
              <div class="ac-sub"><code>${esc(eq.snippet)}</code></div>
            </div>`
          ).join("");
        }
      }
      tb.innerHTML = html;
      return;
    }

    if (this.activeTab === "preflight") {
      const checks = pf.checks || [];
      tb.innerHTML = checks.map(c => {
        const ic = c.status === "pass" ? "✓" : (c.status === "warn" ? "⚠" : "✗");
        return `<div class="audit-card ${c.status}">
          <div class="ac-top"><b>${ic} ${esc(c.title)}</b></div>
          <div class="ac-sub">${esc(c.detail)}</div>
        </div>`;
      }).join("") || '<div class="pad hint">No pre-flight checks available yet.</div>';
    }
  },

  async openPreflightModal() {
    await this.runAudit();
    if (!this.lastAudit || !this.lastAudit.preflight) return;
    const pf = this.lastAudit.preflight;
    const checks = pf.checks || [];
    const rows = checks.map(c => {
      const badge = c.status === "pass" ? '<span class="pf-pill pass">PASS</span>' : (c.status === "warn" ? '<span class="pf-pill warn">WARN</span>' : '<span class="pf-pill fail">FAIL</span>');
      return `<tr><td style="white-space:nowrap">${badge}</td><td><b>${esc(c.title)}</b><br><small style="color:var(--ink-2)">${esc(c.detail)}</small></td></tr>`;
    }).join("");
    Modal.open({
      title: `${pf.gate_count || checks.length || 26}-Gate Submission, Shodhganga & Royal Academic Gatekeeper (TeXPad v4.0) — ${pf.readiness_score}%`,
      wide: true,
      body: `<div style="margin-bottom:10px" class="hint">Target: <code>${esc(this.lastAudit.target)}</code> · Originality: <b>${this.lastAudit.originality.originality_score}%</b> · UGC 2018 (14w): <b>${pf.shodhganga ? pf.shodhganga.ugc_similarity_pct + "%" : "—"}</b> · AI Indicator: <b>${this.lastAudit.ai.ai_risk_score}%</b></div>
        <table class="proj-table">${rows}</table>`,
      buttons: [
        { label: "📜 Printable 44-Gate Certificate", onClick: () => { if (App.proj) window.open(`/api/p/${encodeURIComponent(App.proj)}/compliance-certificate.html`, "_blank", "noopener"); } },
        { label: "📘 v4.0 Standards", onClick: () => { setTimeout(() => this.openStandardsModal("gates"), 50); } },
        { label: "🏛 Shodhganga 1-Step Corrector", onClick: () => { setTimeout(() => this.openShodhgangaModal(), 50); } },
        { label: "🛡 Turnitin Studio", onClick: () => { setTimeout(() => this.openTurnitinStudioModal(), 50); } },
        { label: "🩺 BibTeX Doctor", onClick: () => { setTimeout(() => this.openBibDoctorModal(), 50); } },
        { label: "Close", primary: true },
      ],
    });
  },

  normalizeEditMode(m) {
    const map = {
      turnitin_grade: "full_edit", full: "full_edit", full_polish: "full_edit",
      mechanics_only: "voice_preserving", preserve_voice: "voice_preserving",
      de_ai: "cliche_cleanup", de_plag: "clarity", concise_lines: "sentence_length",
    };
    const k = String(m || "full_edit").trim().toLowerCase();
    return map[k] || k;
  },

  scholarlyModeOptionsHtml(selected) {
    const sel = this.normalizeEditMode(selected);
    const modes = [
      ["voice_preserving", "🪶 Voice-Preserving Mechanics Only (Typos, Agreement, Acronyms · Zero Over-Smoothing)"],
      ["full_edit", "Full Scholarly Edit (Grammar + Clarity + Concision + Consistency)"],
      ["grammar", "Grammar &amp; Mechanics (Agreement, Articles, Splices, Confusables)"],
      ["clarity", "Clarity (Structure, ≤34w Split, Unclear References, Optional LLM)"],
      ["concision", "Concision (Filler, Hedging, Nominalisations)"],
      ["cliche_cleanup", "Stock-Phrase / Cliché Clean-Up"],
      ["sentence_length", "Split Sentences &gt; 34 Words"],
      ["consistency", "Consistency (British/US Spelling, Ranges, Acronyms)"],
      ["typography", "LaTeX Micro-Typography Only"],
    ];
    return modes.map(([v, lbl]) => `<option value="${v}" ${sel === v ? "selected" : ""}>${lbl}</option>`).join("");
  },

  renderScholarlyShieldHtml(ig) {
    const ok = Boolean(ig && ig.ok);
    const tot = ig?.protected_tokens_total ?? 0;
    const chg = ig?.protected_tokens_changed ?? 0;
    if (ok) {
      return `🔒 <b>Strict Token Shield Verified:</b> ${chg}/${tot} protected tokens altered · Citations (${ig.citations_after ?? 0}) ✓ · Refs (${ig.refs_after ?? 0}) ✓ · Math ✓ · Numbers (${ig.numbers_after ?? 0}) ✓ · Braces ✓`;
    }
    return `⚠ <b>Integrity Shield Blocked:</b> ${esc((ig?.issues || ["Token mismatch"]).join("; "))}`;
  },

  renderScholarlyReadabilityHtml(res) {
    const rb = res?.readability?.before || res?.before || {};
    const ra = res?.readability?.after || res?.after || {};
    const nSug = res?.suggestion_count ?? (res?.suggestions || []).length;
    const nAuto = res?.auto_applicable_count ?? 0;
    return (
      `Suggestions: <b>${nSug}</b> (${nAuto} safe auto-edit${nAuto === 1 ? "" : "s"}) &nbsp;·&nbsp; ` +
      `FKGL: <b>${rb.fkgl ?? "—"} → ${ra.fkgl ?? "—"}</b> &nbsp;·&nbsp; ` +
      `Mean Sent: <b>${rb.mean_sentence_length ?? "—"} → ${ra.mean_sentence_length ?? "—"}w</b> &nbsp;·&nbsp; ` +
      `&gt;34w Sents: <b>${rb.long_sentence_count ?? 0} → ${ra.long_sentence_count ?? 0}</b>`
    );
  },

  renderScholarlySuggestions(container, res, opts = {}) {
    const sugs = (res?.suggestions || []).filter(s => !(opts.dismissed && opts.dismissed.has(s.id)));
    const catFilter = opts.catFilter || "all";
    const filtered = catFilter === "all" ? sugs : sugs.filter(s => s.category === catFilter);
    const counts = {};
    sugs.forEach(s => { counts[s.category] = (counts[s.category] || 0) + 1; });
    const sevColor = { error: "#8A2438", warning: "#B87C18", info: "#1B365D" };

    const chips = [
      `<button class="btn sm ${catFilter === "all" ? "primary" : ""}" data-cat="all">All (${sugs.length})</button>`,
      ...Object.entries(counts).sort((a, b) => b[1] - a[1]).map(([c, n]) => {
        const lbl = res?.categories?.[c]?.label || c;
        return `<button class="btn sm ${catFilter === c ? "primary" : ""}" data-cat="${esc(c)}">${esc(lbl)} (${n})</button>`;
      }),
    ].join(" ");

    if (!sugs.length) {
      container.innerHTML = `<div class="studio-ok" style="padding:12px">✓ Zero grammar or scholarly style suggestions under this mode — prose is clean and concise!</div>`;
      return;
    }

    const cards = filtered.map(s => {
      const col = sevColor[s.severity] || "#1B365D";
      const hasSug = s.suggestion !== null && s.suggestion !== undefined;
      const snipOrig = (s.original || "").length > 180 ? s.original.slice(0, 180) + "…" : (s.original || "");
      const snipRepl = hasSug ? ((s.suggestion || "").length > 180 ? s.suggestion.slice(0, 180) + "…" : s.suggestion) : "";
      const accepted = opts.accepted && opts.accepted.has(s.id);
      return `
        <div class="sug-card" data-sid="${esc(s.id)}" style="border:1px solid var(--line);border-left:4px solid ${col};border-radius:6px;padding:8px 10px;margin-bottom:8px;background:var(--surface)">
          <div class="row" style="gap:6px;flex-wrap:wrap;margin-bottom:4px">
            <span style="font-size:11px;font-weight:700;color:#fff;background:${col};padding:1px 7px;border-radius:10px">${esc(s.category_label || s.category)}</span>
            <span style="font-size:11px;color:var(--muted)">Line ${s.line} · ${esc(s.severity)}${s.auto ? " · safe auto" : " · author review"}</span>
            <div class="spacer"></div>
            ${hasSug && !accepted ? `<button class="btn sm primary" data-act="accept" data-sid="${esc(s.id)}">✓ Accept</button>` : ""}
            ${accepted ? `<span style="font-size:11.5px;font-weight:600;color:#0D7468">✓ Accepted</span>` : ""}
            <button class="btn sm" data-act="dismiss" data-sid="${esc(s.id)}" title="Dismiss suggestion">✕</button>
          </div>
          <div style="font-family:var(--mono,monospace);font-size:12px;margin:4px 0;white-space:pre-wrap;word-break:break-word">
            <span style="background:rgba(138,36,56,0.12);color:#8A2438;padding:1px 4px;border-radius:3px;${hasSug ? "text-decoration:line-through" : ""}">${esc(snipOrig)}</span>
            ${hasSug ? ` <span style="color:var(--muted)">→</span> <span style="background:rgba(13,116,104,0.14);color:#0D7468;padding:1px 4px;border-radius:3px;font-weight:600">${esc(snipRepl || "(remove)")}</span>` : ""}
          </div>
          <div style="font-size:12px;color:var(--ink,#183153)">${esc(s.reason || "")}${s.hint ? ` <span style="color:var(--muted)">(e.g. ${esc(s.hint)})</span>` : ""}</div>
        </div>
      `;
    }).join("");

    container.innerHTML = `
      <div class="row" style="gap:5px;flex-wrap:wrap;margin-bottom:8px">${chips}</div>
      <div>${cards}</div>
    `;

    $$("[data-cat]", container).forEach(b => {
      b.onclick = () => {
        if (opts.onFilter) opts.onFilter(b.dataset.cat);
      };
    });
    $$('[data-act="accept"]', container).forEach(b => {
      b.onclick = () => { if (opts.onAccept) opts.onAccept(b.dataset.sid); };
    });
    $$('[data-act="dismiss"]', container).forEach(b => {
      b.onclick = () => { if (opts.onDismiss) opts.onDismiss(b.dataset.sid); };
    });
  },

  async openPolishModal(initialMode = "full_edit") {
    if (!App.proj || !Editor.cm || !Editor.current) {
      toast("Open a .tex file first, or use the Studio modal for standalone documents.");
      return;
    }
    await Editor.saveAll();
    const cm = Editor.cm;
    const hasSel = cm.somethingSelected();
    let workingText = hasSel ? cm.getSelection() : cm.getValue();
    const origText = workingText;
    const targetPath = Editor.current;
    const normMode = this.normalizeEditMode(initialMode);

    const ollamaModels = (window.Chat && Array.isArray(Chat.models)) ? Chat.models : [];
    const ollamaOpts = `<option value="">Local Rules Only (No LLM)</option>` +
      ollamaModels.map(m => `<option value="${esc(m)}">Ollama Clarity: ${esc(m)}</option>`).join("");

    const body = document.createElement("div");
    body.style.display = "flex";
    body.style.flexDirection = "column";
    body.style.height = "100%";
    body.style.gap = "8px";
    body.innerHTML = `
      <div class="row" style="gap:8px;flex-wrap:wrap">
        <label class="sm"><b>Scope:</b> ${hasSel ? "Selected passage" : esc(targetPath)}</label>
        <select id="mdPolMode" class="input" style="width:auto;max-width:340px">
          ${this.scholarlyModeOptionsHtml(normMode)}
        </select>
        <select id="mdPolSpell" class="input" style="width:auto" title="Spelling consistency target">
          <option value="auto">Spelling: Auto</option>
          <option value="us">Spelling: US</option>
          <option value="british">Spelling: British</option>
          <option value="oxford">Spelling: Oxford (-ize)</option>
        </select>
        <select id="mdPolLlm" class="input" style="width:auto;max-width:200px" title="Optional local Ollama paragraph clarity rewrites (suggestions only)">
          ${ollamaOpts}
        </select>
        <button class="btn sm" id="mdPolRerun">⟳ Re-analyze</button>
        <div class="spacer"></div>
        <div class="chips" id="mdPolTabs">
          <button data-pt="cards" class="active">Suggestions</button>
          <button data-pt="diff">Unified Diff</button>
          <button data-pt="ryne">📈 Ryne &amp; Integrity</button>
        </div>
      </div>
      <div id="mdPolStats" class="hint">Analyzing scholarly grammar &amp; style…</div>
      <div id="mdPolShield" class="shield-banner">🔒 Verifying strict token shield…</div>
      <div id="mdPolBody" style="flex:1;overflow:auto;min-height:240px"></div>
    `;

    let latestRes = null;
    let activeTab = "cards";
    let catFilter = "all";
    const dismissed = new Set();
    const accepted = new Set();

    const applyToEditor = async (newText, msg) => {
      if (hasSel) cm.replaceSelection(newText, "around");
      else await Editor.setContent(targetPath, newText, true);
      await Editor.saveAll();
      toast(msg);
      if (App.settings.autoCompile) compile();
      if (!$('section.panel[data-panel="originality"]').hidden) this.runAudit();
    };

    const box = Modal.open({
      title: "✨ Scholarly Style &amp; Grammar Editor (Author-in-the-Loop)",
      wide: true,
      body,
      buttons: [
        { label: "Close" },
        {
          label: `✓ Apply Accepted Changes to Editor`,
          onClick: async () => {
            if (workingText === origText) {
              toast("No individual suggestions accepted yet — click ✓ Accept on any card or Apply All Safe Edits.");
              return true;
            }
            await applyToEditor(workingText, `Applied ${accepted.size} accepted suggestion(s) — press ${MOD_KEY}+Z to undo.`);
            return false;
          },
        },
        {
          label: `✓ Apply All Safe Edits (${MOD_KEY}+Z Undo)`,
          primary: true,
          onClick: async () => {
            if (!latestRes || !latestRes.changed) {
              if (workingText !== origText) {
                await applyToEditor(workingText, `Applied ${accepted.size} accepted suggestion(s) — press ${MOD_KEY}+Z to undo.`);
                return false;
              }
              toast("No automatic safe edits needed — review any author-only flags above.");
              return false;
            }
            if (!latestRes.integrity || !latestRes.integrity.ok) {
              toast("Strict token shield blocked apply due to integrity mismatch.", true);
              return true;
            }
            await applyToEditor(
              latestRes.polished_tex,
              `Applied ${(latestRes.applied_ids || []).length} safe edit(s) across ${latestRes.changed_lines} line(s) — press ${MOD_KEY}+Z to undo.`
            );
            return false;
          },
        },
      ],
    });

    const renderBody = () => {
      const pane = $("#mdPolBody", box);
      if (!latestRes) return;
      if (activeTab === "ryne") {
        pane.innerHTML =
          this.renderRyneCard(latestRes.ryne_metrics || latestRes.after_ryne, { formulas: latestRes.formulas }) +
          this.renderIntegrityCard(latestRes.turnitin_integrity, { similarity: 0 });
        return;
      }
      if (activeTab === "diff") {
        const diffTarget = workingText !== origText ? workingText : latestRes.polished_tex;
        if (diffTarget === origText) {
          pane.innerHTML = `<div class="pad hint">No automatic edits pending in diff. Review individual cards in the <b>Suggestions</b> tab.</div>`;
        } else {
          pane.innerHTML = `<pre class="diff" style="border:1px solid var(--line);border-radius:6px;padding:6px 0;background:var(--surface)">${Diff.render(Diff.diffLines(origText, diffTarget), 3)}</pre>`;
        }
        return;
      }
      this.renderScholarlySuggestions(pane, latestRes, {
        catFilter,
        dismissed,
        accepted,
        onFilter: c => { catFilter = c; renderBody(); },
        onDismiss: sid => { dismissed.add(sid); renderBody(); },
        onAccept: async sid => {
          try {
            const single = await api(P("polish"), {
              body: {
                path: targetPath,
                text: workingText,
                mode: $("#mdPolMode", box).value,
                spelling: $("#mdPolSpell", box).value,
                accept_ids: [sid],
                apply: false,
              },
            });
            if (!single.integrity || !single.integrity.ok) {
              return toast("Integrity shield rejected that edit.", true);
            }
            if (single.changed) {
              workingText = single.polished_tex;
              accepted.add(sid);
              toast(`Accepted ${sid} — re-checking remaining suggestions…`);
              await runPreview();
            }
          } catch (e) {
            toast("Accept failed: " + e.message, true);
          }
        },
      });
    };

    const runPreview = async () => {
      const mode = $("#mdPolMode", box).value;
      const spelling = $("#mdPolSpell", box).value;
      const model = $("#mdPolLlm", box).value;
      $("#mdPolBody", box).innerHTML = `<div class="pad hint">Running token-shielded scholarly grammar &amp; style analysis…</div>`;
      try {
        const res = await api(P("polish"), {
          body: { path: targetPath, text: workingText, mode, spelling, model, apply: false },
        });
        latestRes = res;
        const ig = res.integrity || {};
        const shieldEl = $("#mdPolShield", box);
        shieldEl.className = "shield-banner " + (ig.ok ? "ok" : "err");
        shieldEl.innerHTML = this.renderScholarlyShieldHtml(ig);
        $("#mdPolStats", box).innerHTML = this.renderScholarlyReadabilityHtml(res);
        renderBody();
      } catch (e) {
        $("#mdPolBody", box).innerHTML = `<div class="pad" style="color:var(--err)">Error: ${esc(e.message)}</div>`;
      }
    };

    $$("#mdPolTabs button", box).forEach(b => {
      b.onclick = () => {
        activeTab = b.dataset.pt;
        $$("#mdPolTabs button", box).forEach(x => x.classList.toggle("active", x === b));
        renderBody();
      };
    });
    $("#mdPolMode", box).onchange = () => { catFilter = "all"; runPreview(); };
    $("#mdPolSpell", box).onchange = () => { catFilter = "all"; runPreview(); };
    $("#mdPolLlm", box).onchange = () => { catFilter = "all"; runPreview(); };
    $("#mdPolRerun", box).onclick = runPreview;
    runPreview();
  },

  // ============================================================================
  // UNLIMITED STANDALONE & IDE TURNITIN-GRADE AI + PLAGIARISM STUDIO MODAL
  // ============================================================================
  async openTurnitinStudioModal(seedText = "") {
    let initialText = seedText || "";
    let sourceLabel = "Pasted / Uploaded Document";
    const canApplyEditor = Boolean(App.proj && Editor.cm && Editor.current && ext(Editor.current) === "tex");

    if (!initialText && canApplyEditor) {
      await Editor.saveAll().catch(() => {});
      initialText = Editor.cm.somethingSelected() ? Editor.cm.getSelection() : Editor.cm.getValue();
      sourceLabel = `${App.proj} / ${Editor.current}`;
    }

    let projectList = [];
    try {
      projectList = await api("projects");
    } catch { }

    const body = document.createElement("div");
    body.className = "ti-studio";
    body.innerHTML = `
      <div class="ti-bar">
        <select id="tiProjLoader" class="input" style="width:auto;max-width:250px" title="Load any manuscript from workspace (zero word limit)">
          <option value="">📂 Load Workspace Manuscript…</option>
          ${projectList.map(p => `<option value="${esc(p.name)}">${esc(p.name)} (${esc(p.main || "main.tex")})</option>`).join("")}
        </select>
        ${canApplyEditor ? `<button class="btn sm" id="tiBtnLoadEditor">✎ Reload Active Editor</button>` : ""}
        <label class="btn sm" title="Upload .pdf, .docx, .tex, .txt, .md or .bib (unlimited pages/words)">
          ⇪ Upload .pdf / .docx / .tex / .txt
          <input type="file" id="tiFileUpload" accept=".pdf,.docx,.tex,.txt,.md,.bib,.ltx" hidden>
        </label>
        <div class="spacer"></div>
        <label class="sm"><input type="checkbox" id="tiExQuotes"> Excl. Quotes</label>
        <label class="sm"><input type="checkbox" id="tiExBib" checked> Excl. Bib</label>
        <label class="sm" title="Exclude companion PhD portfolio manuscripts when checking external similarity"><input type="checkbox" id="tiExComp"> Excl. Self-Corpus</label>
        <label class="sm">Min Words:
          <select id="tiMinWords" class="sm-select">
            <option value="5">5</option>
            <option value="7" selected>7</option>
            <option value="9">9</option>
            <option value="10">10</option>
          </select>
        </label>
        <button class="btn primary sm" id="tiBtnScan">🔍 Scan Unlimited</button>
      </div>

      <div class="ti-gauges">
        <div class="ti-gauge band-green" id="tiGaugeSim">
          <small>Similarity Index (Turnitin)</small>
          <b id="tiValSim">—</b>
          <span id="tiSubSim">Winnowing + Shingle + Cosine</span>
        </div>
        <div class="ti-gauge band-green" id="tiGaugeAi">
          <small>AI Writing Indicator</small>
          <b id="tiValAi">—</b>
          <span id="tiSubAi">Per-sentence stylometric map</span>
        </div>
        <div class="ti-gauge band-blue" id="tiGaugeStyle">
          <small>Burstiness &amp; Lexical Richness</small>
          <b id="tiValBurst">—</b>
          <span id="tiSubBurst">MATTR · Hapax · Surprisal</span>
        </div>
        <div class="ti-gauge band-green" id="tiGaugeLines">
          <small>≤3-Line &amp; Equation Σ Gate</small>
          <b id="tiValLines">—</b>
          <span id="tiSubLines">Strict ≤34w/sent &amp; symbol defs</span>
        </div>
      </div>

      <div class="ti-split">
        <div class="ti-col">
          <div class="row">
            <b style="font-size:12.5px">Input Manuscript / Document (No Limit)</b>
            <div class="spacer"></div>
            <span class="hint" id="tiWordCounter">0 words</span>
          </div>
          <textarea id="tiInput" class="input" placeholder="Paste unlimited LaTeX or plain text here, load any project above, or upload a .pdf / .docx / .tex document…"></textarea>
          <div class="row" style="flex-wrap:wrap;gap:6px">
            <select id="tiFixMode" class="input" style="flex:1;min-width:190px;font-size:12.5px">
              <option value="voice_preserving">🪶 Voice-Preserving Mechanics Only (Typos &amp; Acronyms · Zero Over-Smoothing)</option>
              <option value="full_edit">✨ Full Scholarly Edit (Grammar + Clarity + Concision + Consistency)</option>
              <option value="grammar">✍ Grammar &amp; Mechanics (Agreement, Articles, Splices, Confusables)</option>
              <option value="clarity">🔎 Clarity (Structure, ≤34w Split, Unclear References)</option>
              <option value="concision">✂ Concision (Filler, Hedging, Nominalisations)</option>
              <option value="cliche_cleanup">🧹 Stock-Phrase / Cliché Clean-Up</option>
              <option value="sentence_length">📏 Split Sentences &gt; 34 Words</option>
              <option value="consistency">⚖ Consistency (British/US Spelling, Ranges, Acronyms)</option>
              <option value="typography">📐 LaTeX Micro-Typography Only</option>
            </select>
            <button class="btn primary sm" id="tiBtnCorrect">✨ Review Suggestions</button>
          </div>
        </div>

        <div class="ti-col">
          <div class="row" style="flex-wrap:wrap;gap:6px">
            <div class="chips" id="tiViewTabs">
              <button data-tv="ryne" class="active" title="Ryne-Grade 10-metric stylometry, 5-detector consensus &amp; Turnitin document-integrity flags">📈 Ryne &amp; Integrity</button>
              <button data-tv="heatmap">Sentence Heatmap</button>
              <button data-tv="sources">Sources &amp; Overlap</button>
              <button data-tv="flags">AI &amp; &gt;3-Line Flags</button>
              <button data-tv="corrector">Corrector &amp; Diff</button>
            </div>
            <div class="spacer"></div>
            <button class="btn sm" id="tiBtnDocx" title="Export active or corrected manuscript directly to a formatted Royal Academic Word (.docx) document">📝 Download Word (.docx)</button>
            <button class="btn sm" id="tiBtnCert" title="Export Printable Watermark-Free Turnitin-Style Integrity Certificate">🖨 Export Certificate</button>
          </div>
          <div id="tiViewBody" class="ti-view">
            <div class="pad hint">Paste or load any document on the left and click <b>🔍 Scan Unlimited</b>.</div>
          </div>
        </div>
      </div>
    `;

    const inputEl = $("#tiInput", body);
    inputEl.value = initialText;

    let scanRes = null;
    let corrRes = null;
    let flagsRes = null;
    let flagsErr = "";
    let scanSeq = 0;
    let activeView = "ryne";

    const updateWordCount = () => {
      const txt = inputEl.value || "";
      const wc = (txt.match(/[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*/g) || []).length;
      $("#tiWordCounter", body).textContent = `${wc.toLocaleString()} words · ${txt.length.toLocaleString()} chars`;
    };
    inputEl.addEventListener("input", updateWordCount);
    updateWordCount();

    const renderView = () => {
      const vb = $("#tiViewBody", body);
      if (activeView === "corrector") {
        if (!corrRes) {
          vb.innerHTML = `<div class="pad hint">Select an editing mode on the bottom-left and click <b>✨ Review Suggestions</b> to inspect Grammarly-style grammar, clarity, and concision suggestions with strict token shielding.</div>`;
          return;
        }
        const ig = corrRes.integrity || {};
        vb.innerHTML = `
          <div class="shield-banner ${ig.ok ? "ok" : "err"}" style="margin-bottom:8px">
            ${this.renderScholarlyShieldHtml(ig)}
          </div>
          <div class="row" style="margin-bottom:8px;flex-wrap:wrap;gap:6px">
            <span class="hint">${this.renderScholarlyReadabilityHtml(corrRes)}</span>
            <div class="spacer"></div>
            <button class="btn sm primary" id="tiUseCorrected">✓ Apply All Safe Edits to Input</button>
            ${canApplyEditor ? `<button class="btn sm" id="tiApplyToIde">✎ Apply to Active Editor</button>` : ""}
            <button class="btn sm" id="tiCopyCorrected">📋 Copy</button>
            <button class="btn sm" id="tiDlCorrected">⬇ .tex</button>
            <button class="btn sm" id="tiDlCorrectedDocx" title="Download corrected manuscript as formatted Royal Academic Word (.docx)">📝 Download Word (.docx)</button>
          </div>
          <div id="tiSugCards" style="margin-bottom:10px"></div>
          ${corrRes.changed
            ? `<details style="margin-top:6px"><summary class="hint" style="cursor:pointer"><b>Unified Diff (${corrRes.changed_lines} modified line${corrRes.changed_lines === 1 ? "" : "s"})</b></summary><pre class="diff" style="background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:6px 0;margin-top:6px">${Diff.render(Diff.diffLines(inputEl.value, corrRes.polished_tex), 3)}</pre></details>`
            : ""}
          ${(corrRes.ryne_metrics || corrRes.after_ryne)
            ? `<details style="margin-top:8px" open><summary class="hint" style="cursor:pointer"><b>📈 Post-Edit Ryne 10-Metric Stylometry &amp; Document Integrity</b></summary><div style="margin-top:6px">${this.renderRyneCard(corrRes.ryne_metrics || corrRes.after_ryne, { compact: true, formulas: corrRes.formulas })}${corrRes.turnitin_integrity ? this.renderIntegrityCard(corrRes.turnitin_integrity, { compact: true }) : ""}</div></details>`
            : ""}
        `;
        const sugHost = $("#tiSugCards", vb);
        let tiCatFilter = "all";
        const tiDismissed = new Set();
        const renderTiCards = () => {
          this.renderScholarlySuggestions(sugHost, corrRes, {
            catFilter: tiCatFilter,
            dismissed: tiDismissed,
            onFilter: c => { tiCatFilter = c; renderTiCards(); },
            onDismiss: sid => { tiDismissed.add(sid); renderTiCards(); },
            onAccept: async sid => {
              try {
                const one = await api("integrity/correct", {
                  body: { text: inputEl.value, mode: $("#tiFixMode", body).value, accept_ids: [sid] },
                });
                if (!one.integrity || !one.integrity.ok) return toast("Integrity shield blocked that edit.", true);
                if (one.changed) {
                  inputEl.value = one.polished_tex;
                  updateWordCount();
                  toast(`Accepted ${sid} — re-analyzing…`);
                  runCorrector();
                }
              } catch (err) {
                toast("Accept failed: " + err.message, true);
              }
            },
          });
        };
        renderTiCards();
        const btnUse = $("#tiUseCorrected", vb);
        if (btnUse) btnUse.onclick = () => {
          if (!corrRes.changed) return toast("No safe auto-edits pending — accept individual cards above.");
          inputEl.value = corrRes.polished_tex;
          updateWordCount();
          runScan();
          toast("Applied safe scholarly edits and refreshed Ryne & Similarity scan!");
        };
        const btnIde = $("#tiApplyToIde", vb);
        if (btnIde) btnIde.onclick = async () => {
          if (!corrRes.integrity || !corrRes.integrity.ok) return toast("Blocked by strict token shield", true);
          if (Editor.cm.somethingSelected()) Editor.cm.replaceSelection(corrRes.polished_tex, "around");
          else await Editor.setContent(Editor.current, corrRes.polished_tex, true);
          await Editor.saveAll();
          toast(`Applied scholarly edits to ${Editor.current}`);
          if (App.settings.autoCompile) compile();
        };
        const btnCopy = $("#tiCopyCorrected", vb);
        if (btnCopy) btnCopy.onclick = () => {
          navigator.clipboard.writeText(corrRes.polished_tex);
          toast("Copied edited manuscript to clipboard");
        };
        const btnDl = $("#tiDlCorrected", vb);
        if (btnDl) btnDl.onclick = () => {
          const blob = new Blob([corrRes.polished_tex], { type: "text/plain;charset=utf-8" });
          const a = document.createElement("a");
          a.href = URL.createObjectURL(blob);
          a.download = "scholarly_edited_manuscript.tex";
          a.click();
        };
        const btnDlDocx = $("#tiDlCorrectedDocx", vb);
        if (btnDlDocx) btnDlDocx.onclick = () => {
          this.downloadTextAsDocx(corrRes.polished_tex || inputEl.value, sourceLabel || "Turnitin_Edited_Manuscript", false);
        };
        return;
      }

      if (!scanRes) {
        vb.innerHTML = `<div class="pad hint">Click <b>🔍 Scan Unlimited</b> to generate the Turnitin similarity &amp; AI sentence report.</div>`;
        return;
      }

      const orig = scanRes.originality || {};
      const ai = scanRes.ai || {};

      if (activeView === "ryne") {
        const rm = scanRes.ryne_metrics || ai.ryne_metrics || null;
        vb.innerHTML = this.renderRyneCard(rm) +
          this.renderIntegrityCard(flagsRes, { similarity: orig.similarity_index, error: flagsErr });
        return;
      }

      if (activeView === "heatmap") {
        const hm = ai.sentence_heatmap || [];
        const ovLines = new Set((orig.overlapping_sentences || []).map(o => o.line));
        let html = `<div class="ti-legend" style="margin-bottom:8px">
          <span><i class="ti-swatch" style="background:#f43f5e66"></i>High AI (≥60%)</span>
          <span><i class="ti-swatch" style="background:#f59e0b66"></i>Moderate AI (32–59%)</span>
          <span><i class="ti-swatch" style="background:#8b5cf666"></i>Source Overlap</span>
          <span><i class="ti-swatch" style="border:1px dotted var(--info)"></i>&gt;3 Printed Lines (&gt;34w)</span>
          <span class="spacer"></span>
          <small>${hm.length.toLocaleString()} sentences mapped (0 truncated)</small>
        </div><div style="background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:10px;line-height:1.7">`;
        html += hm.map(s => {
          const cls = [
            "ti-sent",
            s.band === "high" ? "ai-high" : (s.band === "med" ? "ai-med" : ""),
            ovLines.has(s.line) ? "ov-hit" : "",
            s.words > 34 ? "long-hit" : "",
          ].filter(Boolean).join(" ");
          const tip = `L${s.line} · ${s.words}w · AI ${s.ai_prob}%` + (s.reasons && s.reasons.length ? ` (${s.reasons.join(", ")})` : "") + (ovLines.has(s.line) ? " · [Overlap]" : "");
          return `<span class="${cls}" title="${esc(tip)}">${esc(s.text)}</span> `;
        }).join("");
        html += `</div>`;
        vb.innerHTML = html;
        return;
      }

      if (activeView === "sources") {
        const matches = orig.corpus_matches || [];
        const ovs = orig.overlapping_sentences || [];
        const reps = orig.internal_repeats || [];
        let html = "";
        if (!matches.length && !ovs.length && !reps.length) {
          html += `<div class="studio-ok">✓ 0% External Overlap &amp; 0 Internal Self-Repeats across ${orig.total_words || 0} words!</div>`;
        }
        if (matches.length) {
          html += `<div class="studio-sec-hdr">Matched Corpus Sources (${matches.length})</div>` + matches.map((m, i) =>
            `<div class="audit-card"><div class="ac-top"><b>#${i + 1} ${esc(m.project)}</b> <small>(${esc(m.category || "")})</small><span class="spacer"></span><span class="ac-tag">${m.overlap_pct}% Shingle · ${m.winnow_pct ?? 0}% Winnow · ${m.paraphrase_cosine_pct ?? 0}% Cosine</span></div></div>`
          ).join("");
        }
        if (ovs.length) {
          html += `<div class="studio-sec-hdr">All Matched Sentences (${ovs.length})</div>` + ovs.map(o =>
            `<div class="audit-card warn"><div class="ac-top"><span class="ac-tag">${esc(o.matched_project)}</span><span class="spacer"></span><small>Line ${o.line}</small></div><div class="ac-sub">${esc(o.sentence)}</div></div>`
          ).join("");
        }
        if (reps.length) {
          html += `<div class="studio-sec-hdr">Internal Self-Repetitions (${reps.length})</div>` + reps.map(r =>
            `<div class="audit-card warn"><div class="ac-top"><span class="ac-tag">Repeated Phrase</span><span class="spacer"></span><small>Lines ${r.first_line} &amp; ${r.second_line}</small></div><div class="ac-sub">“${esc(r.phrase)}”</div></div>`
          ).join("");
        }
        vb.innerHTML = html;
        return;
      }

      if (activeView === "flags") {
        const spans = ai.flagged_spans || [];
        const longS = ai.long_sentences || [];
        const unj = ai.unjustified_equations || [];
        let html = "";
        if (!spans.length && !longS.length && !unj.length) {
          html = `<div class="studio-ok">✓ Zero AI clichés, zero &gt;3-line sentences, and zero unjustified equations!</div>`;
        } else {
          if (spans.length) {
            html += `<div class="studio-sec-hdr">AI Clichés, Inflated Verbs &amp; Circular Glosses (${spans.length})</div>` + spans.map(s =>
              `<div class="audit-card warn"><div class="ac-top"><span class="ac-tag">${esc(s.category)}</span><b>“${esc(s.phrase)}”</b><span class="spacer"></span><small>Line ${s.line}</small></div><div class="ac-sub">→ Prefer: <code>${esc(s.suggestion)}</code></div></div>`
            ).join("");
          }
          if (longS.length) {
            html += `<div class="studio-sec-hdr">Sentences Above 2–3 Printed Lines (&gt;34 Words) (${longS.length})</div>` + longS.map(s =>
              `<div class="audit-card warn"><div class="ac-top"><span class="ac-tag">${s.word_count} words (~${s.est_printed_lines} printed lines)</span><span class="spacer"></span><small>Line ${s.line}</small></div><div class="ac-sub">${esc(s.sentence)}</div></div>`
            ).join("");
          }
          if (unj.length) {
            html += `<div class="studio-sec-hdr">Numbered Equations Needing Immediate Symbol Definitions (${unj.length})</div>` + unj.map(e =>
              `<div class="audit-card fail"><div class="ac-top"><span class="ac-tag">${esc(e.label)}</span><span class="spacer"></span><small>Line ${e.line}</small></div><div class="ac-sub"><code>${esc(e.snippet)}</code></div></div>`
            ).join("");
          }
        }
        vb.innerHTML = html;
      }
    };

    const runScan = async () => {
      const txt = inputEl.value || "";
      if (!txt.trim()) return toast("Paste or load a manuscript first.");
      $("#tiViewBody", body).innerHTML = `<div class="pad hint">⏳ Scanning ${txt.length.toLocaleString()} characters across 4-layer Winnowing + TF-IDF Cosine + Multi-Signal AI Stylometry (no word limits)…</div>`;
      try {
        const res = await api("integrity/scan", {
          body: {
            text: txt,
            exclude_quotes: $("#tiExQuotes", body).checked,
            exclude_bib: $("#tiExBib", body).checked,
            exclude_companion: $("#tiExComp", body).checked,
            min_match_words: +$("#tiMinWords", body).value || 7,
          },
        });
        scanRes = res;
        flagsRes = null;
        flagsErr = "";
        const mySeq = ++scanSeq;
        const orig = res.originality || {};
        const ai = res.ai || {};

        // Turnitin document-integrity flags (5-band colour, hidden text, homoglyphs, authorship) — non-blocking
        api("integrity/turnitin-flags", { body: { text: txt, similarity_pct: orig.similarity_index ?? 0 } })
          .then(fr => { if (mySeq === scanSeq) flagsRes = fr.turnitin_integrity || null; })
          .catch(err => { if (mySeq === scanSeq) flagsErr = err.message; })
          .finally(() => { if (mySeq === scanSeq && activeView === "ryne") renderView(); });
        // Fallback: compute Ryne metrics separately if the scan response did not include them
        if (!(res.ryne_metrics && res.ryne_metrics.consensus_human_pct != null) && !(ai.ryne_metrics && ai.ryne_metrics.consensus_human_pct != null)) {
          api("integrity/ryne-metrics", { body: { text: txt } })
            .then(rr => { if (mySeq === scanSeq && scanRes) { scanRes.ryne_metrics = rr.ryne_metrics || {}; if (activeView === "ryne") renderView(); } })
            .catch(() => {});
        }

        const simPct = orig.similarity_index ?? 0;
        const gSim = $("#tiGaugeSim", body);
        gSim.className = "ti-gauge " + this.turnitinBandClass(simPct);
        $("#tiValSim", body).textContent = `${simPct}%`;
        $("#tiSubSim", body).textContent = `${orig.originality_score ?? 100}% Original · ${(orig.corpus_matches || []).length} source(s)`;

        const aiPct = ai.ai_risk_score ?? 0;
        const gAi = $("#tiGaugeAi", body);
        gAi.className = "ti-gauge " + (aiPct < 15 ? "band-green" : (aiPct < 35 ? "band-yellow" : "band-red"));
        $("#tiValAi", body).textContent = `${aiPct}%`;
        $("#tiSubAi", body).textContent = `${ai.risk_label || ""} · ${ai.flagged_count || 0} span(s)`;

        $("#tiValBurst", body).textContent = `CV ${ai.burstiness_cv ?? "—"}`;
        $("#tiSubBurst", body).textContent = `MATTR ${ai.lexical_mattr ?? "—"} · Hapax ${ai.hapax_ratio ?? "—"}`;

        const lsCnt = ai.long_sentence_count || 0;
        const eqCnt = ai.unjustified_equation_count || 0;
        const gLn = $("#tiGaugeLines", body);
        gLn.className = "ti-gauge " + ((lsCnt === 0 && eqCnt === 0) ? "band-green" : (lsCnt <= 3 && eqCnt === 0 ? "band-yellow" : "band-orange"));
        $("#tiValLines", body).textContent = `${lsCnt} long · ${eqCnt} eq`;
        $("#tiSubLines", body).textContent = `Max ${ai.max_sentence_words_observed ?? 0}w/sent · Avg ${ai.avg_sentence_words ?? 0}w`;

        if (activeView === "corrector") activeView = "ryne";
        $$("#tiViewTabs button", body).forEach(b => b.classList.toggle("active", b.dataset.tv === activeView));
        renderView();
      } catch (e) {
        $("#tiViewBody", body).innerHTML = `<div class="pad" style="color:var(--err)">Scan error: ${esc(e.message)}</div>`;
      }
    };

    const runCorrector = async () => {
      const txt = inputEl.value || "";
      if (!txt.trim()) return toast("Paste or load text first.");
      activeView = "corrector";
      $$("#tiViewTabs button", body).forEach(b => b.classList.toggle("active", b.dataset.tv === "corrector"));
      $("#tiViewBody", body).innerHTML = `<div class="pad hint">⏳ Running token-shielded scholarly grammar &amp; style editor…</div>`;
      try {
        corrRes = await api("integrity/correct", {
          body: { text: txt, mode: $("#tiFixMode", body).value },
        });
        renderView();
      } catch (e) {
        $("#tiViewBody", body).innerHTML = `<div class="pad" style="color:var(--err)">Corrector error: ${esc(e.message)}</div>`;
      }
    };

    $("#tiBtnScan", body).onclick = runScan;
    $("#tiBtnCorrect", body).onclick = runCorrector;

    $("#tiViewTabs", body).addEventListener("click", e => {
      const b = e.target.closest("[data-tv]");
      if (!b) return;
      activeView = b.dataset.tv;
      $$("#tiViewTabs button", body).forEach(x => x.classList.toggle("active", x === b));
      renderView();
    });

    $("#tiProjLoader", body).onchange = async e => {
      const pName = e.target.value;
      if (!pName) return;
      try {
        toast(`Loading full manuscript from ${pName}…`);
        const mRes = await api(`p/${encodeURIComponent(pName)}/merged-tex`).catch(() => null);
        if (mRes && mRes.ok && mRes.content) {
          sourceLabel = `${pName} (${mRes.target || "merged"})`;
          inputEl.value = mRes.content;
        } else {
          const aRes = await api(`p/${encodeURIComponent(pName)}/tree`);
          const texFiles = (aRes.files || []).filter(f => f.type === "file" && f.path.endsWith(".tex"));
          const chunks = [];
          for (const fp of texFiles.map(f => f.path)) {
            const fc = await api(`p/${encodeURIComponent(pName)}/file?path=${encodeURIComponent(fp)}`).catch(() => null);
            if (fc && fc.content) chunks.push(`% === FILE: ${fp} ===\n` + fc.content);
          }
          sourceLabel = pName;
          inputEl.value = chunks.join("\n\n");
        }
        updateWordCount();
        runScan();
      } catch (err) {
        toast("Failed to load project: " + err.message, true);
      }
    };

    const btnLoadEd = $("#tiBtnLoadEditor", body);
    if (btnLoadEd) btnLoadEd.onclick = () => {
      inputEl.value = Editor.cm.somethingSelected() ? Editor.cm.getSelection() : Editor.cm.getValue();
      sourceLabel = `${App.proj} / ${Editor.current}`;
      updateWordCount();
      runScan();
    };

    $("#tiFileUpload", body).onchange = async e => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      sourceLabel = f.name;
      try {
        inputEl.value = await this.extractUploadedDocFile(f);
        e.target.value = "";
        updateWordCount();
        runScan();
      } catch (err) {
        e.target.value = "";
        toast(err.message || "Could not extract text from uploaded file", true);
      }
    };

    $("#tiBtnDocx", body).onclick = () => {
      const txt = (corrRes && corrRes.polished_tex) || inputEl.value || "";
      this.downloadTextAsDocx(txt, sourceLabel || "Turnitin_Studio_Document", false);
    };

    $("#tiBtnCert", body).onclick = () => {
      if (!scanRes) return toast("Run a scan first to export the Integrity Certificate.");
      const orig = scanRes.originality || {};
      const ai = scanRes.ai || {};
      const now = new Date().toLocaleString();
      const certHtml = `<!doctype html><html><head><meta charset="utf-8"><title>Academic Originality & AI Integrity Certificate</title>
      <style>
        body{font-family:"Times New Roman",Georgia,serif;max-width:920px;margin:28px auto;padding:0 24px;color:#183153;font-size:12.5pt;line-height:1.6}
        .hdr{border-bottom:3px solid #1b365d;padding-bottom:12px;margin-bottom:18px;display:flex;justify-content:space-between;align-items:flex-end}
        .hdr h1{margin:0;font-size:22px;color:#1b365d}
        .cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:16px 0}
        .card{border:1px solid #cbd7e8;border-radius:8px;padding:12px;background:#f4f7fc}
        .card small{display:block;font-size:12px;text-transform:uppercase;color:#2b4c7e;font-family:system-ui,sans-serif;font-weight:600}
        .card b{font-size:24px;color:#1b365d;font-family:system-ui,sans-serif}
        table{width:100%;border-collapse:collapse;margin:12px 0;font-size:13px;font-family:system-ui,sans-serif}
        th,td{border:1px solid #cbd7e8;padding:7px 10px;text-align:left}
        th{background:#edf2f9;color:#1b365d}
        @media print{.noprint{display:none}}
      </style></head><body>
      <div class="noprint" style="margin-bottom:14px;text-align:right"><button onclick="window.print()" style="padding:7px 14px;cursor:pointer;font-weight:bold">🖨 Print / Save as Watermark-Free PDF</button></div>
      <div class="hdr"><div><h1>Academic Originality &amp; AI Integrity Verification Report</h1><small>Document: ${esc(sourceLabel)} · Generated: ${esc(now)}</small></div><div style="text-align:right;font-family:system-ui,sans-serif;font-size:12px"><b>TeXPad Unlimited Engine v4</b><br>Zero-Watermark Institutional Report</div></div>
      <div class="cards">
        <div class="card"><small>Similarity Index</small><b>${orig.similarity_index ?? 0}%</b><div>${orig.originality_score ?? 100}% Original</div></div>
        <div class="card"><small>AI Writing Indicator</small><b>${ai.ai_risk_score ?? 0}%</b><div>${esc(ai.risk_label || "")}</div></div>
        <div class="card"><small>Stylometric Cadence</small><b>CV ${ai.burstiness_cv ?? "—"}</b><div>MATTR ${ai.lexical_mattr ?? "—"} · ${ai.total_words ?? 0} words</div></div>
        <div class="card"><small>≤3-Line &amp; Σ Discipline</small><b>${ai.long_sentence_count ?? 0} / ${ai.unjustified_equation_count ?? 0}</b><div>&gt;34w sents / Unjust. eqs</div></div>
      </div>
      <h3>1. Matched Corpus Sources (${(orig.corpus_matches || []).length})</h3>
      ${(orig.corpus_matches || []).length
        ? `<table><thead><tr><th>#</th><th>Source Manuscript</th><th>Shingle Overlap</th><th>Winnowing</th><th>Paraphrase Cosine</th></tr></thead><tbody>` +
          orig.corpus_matches.map((m, i) => `<tr><td>${i + 1}</td><td>${esc(m.project)}</td><td>${m.overlap_pct}%</td><td>${m.winnow_pct ?? 0}%</td><td>${m.paraphrase_cosine_pct ?? 0}%</td></tr>`).join("") +
          `</tbody></table>`
        : `<p>No external or cross-corpus shingle overlaps detected above threshold.</p>`}
      <h3>2. Stylometric &amp; Line-Length Audit Summary</h3>
      <table><tbody>
        <tr><th>Total Prose Words Analyzed</th><td>${(ai.total_words || 0).toLocaleString()} words across ${(ai.total_sentences || 0).toLocaleString()} sentences (unlimited full-document scan)</td></tr>
        <tr><th>Sentence Length &amp; Continuity</th><td>Mean ${ai.avg_sentence_words ?? 0} words/sentence · Max observed ${ai.max_sentence_words_observed ?? 0} words · Sentences &gt;34 words: ${ai.long_sentence_count ?? 0}</td></tr>
        <tr><th>AI Phrase &amp; Gloss Detections</th><td>${ai.flagged_count ?? 0} flagged cliché/filler span(s) · Passive voice ${ai.passive_voice_pct ?? 0}% · Hapax ratio ${ai.hapax_ratio ?? "—"}</td></tr>
        ${(() => {
          const rmC = scanRes.ryne_metrics || ai.ryne_metrics || {};
          if (rmC.consensus_human_pct == null) return "";
          return `<tr><th>Ryne-Grade 5-Detector Consensus</th><td>Consensus human ${rmC.consensus_human_pct}% (target ≥ 80%) · Perplexity ${rmC.perplexity_score ?? "—"} · Coefficient of variation of sentence length ${rmC.burstiness_cv ?? "—"} · Yule's K ${rmC.yules_k ?? "—"} · Flesch–Kincaid grade ${rmC.fk_grade_level ?? "—"}</td></tr>`;
        })()}
        ${flagsRes ? `<tr><th>Turnitin Document Integrity</th><td>${esc((flagsRes.similarity_band || {}).band || "")} band (${esc((flagsRes.similarity_band || {}).range || "")}) · Hidden/zero-width/white-text: ${(flagsRes.hidden_text_flag || {}).triggered ? "FLAGGED" : "clear"} · Replaced characters: ${(flagsRes.replaced_characters_flag || {}).triggered ? "FLAGGED" : "clear"} · Authorship consistency ${(flagsRes.intrinsic_authorship || {}).consistency_pct ?? 100}%</td></tr>` : ""}
      </tbody></table>
      </body></html>`;
      const w = window.open("", "_blank");
      if (w) {
        w.document.open();
        w.document.write(certHtml);
        w.document.close();
      } else {
        const blob = new Blob([certHtml], { type: "text/html;charset=utf-8" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = "Originality_AI_Integrity_Certificate.html";
        a.click();
      }
    };

    Modal.open({
      title: "🛡 Turnitin-Grade Unlimited AI & Plagiarism Detector + Auto-Corrector Studio",
      wide: true,
      body,
      buttons: [{ label: "Close", primary: true }],
    });

    if (initialText.trim()) runScan();
  },

  refreshPythonScripts() {
    const sel = $("#pyScriptSelect");
    if (!sel) return;
    const prev = sel.value;
    const pyFiles = (App.files || []).filter(f => f.type === "file" && ext(f.path) === "py").map(f => f.path);
    let html = "";
    if (pyFiles.length) {
      html += `<optgroup label="Project Python Scripts (${pyFiles.length})">` +
        pyFiles.map(p => `<option value="${esc(p)}">🐍 ${esc(p)}</option>`).join("") +
        `</optgroup>`;
    }
    html += `<optgroup label="Built-in Manuscript Analytics">
      <option value="__preset_stats__">📊 Manuscript Word &amp; Macro Summary</option>
      <option value="__preset_floats__">📐 Extract Figures, Tables &amp; Equations Index</option>
      <option value="__preset_cites__">📚 Citation Frequency &amp; Year Distribution</option>
      <option value="__custom__">⌨ Custom Inline Python Scratchpad…</option>
    </optgroup>`;
    sel.innerHTML = html;
    if ([...sel.options].some(o => o.value === prev)) sel.value = prev;
    else if (pyFiles.length) sel.value = pyFiles[0];
    this.onPySelectChange();
  },

  onPySelectChange() {
    const sel = $("#pyScriptSelect");
    if (!sel) return;
    const v = sel.value;
    const area = $("#pyScratchCode");
    const openBtn = $("#btnOpenPyScript");
    if (area) area.hidden = v !== "__custom__";
    if (openBtn) openBtn.hidden = v.startsWith("__");
  },

  async runPython() {
    if (!App.proj) return;
    const sel = $("#pyScriptSelect").value;
    const out = $("#pyOutput");
    const btn = $("#btnRunPython");
    out.hidden = false;
    out.textContent = "⏳ Running Python in project workspace…";
    btn.disabled = true;
    try {
      await Editor.saveAll();
      let payload = {};
      if (sel === "__custom__") {
        payload = { code: $("#pyScratchCode").value || "print('Hello from TeXPad Python Lab!')" };
      } else if (this.PRESETS[sel]) {
        payload = { code: this.PRESETS[sel] };
      } else {
        payload = { script: sel };
      }
      const res = await api(P("python/run"), { body: payload });
      let txt = `Exit ${res.returncode} · ${res.elapsed}s · ${res.python.split("/").pop()}\n` + "─".repeat(48) + "\n";
      if (res.stdout) txt += res.stdout;
      if (res.stderr) txt += (res.stdout ? "\n" : "") + "[stderr]\n" + res.stderr;
      if (res.modified_files && res.modified_files.length) {
        txt += `\n\n✓ Updated ${res.modified_files.length} file(s): ${res.modified_files.join(", ")}`;
        await refreshTree();
        for (const mf of res.modified_files) {
          if (Editor.docs.has(mf)) {
            const c = await api(P("file", { path: mf }));
            await Editor.setContent(mf, c.content, false);
          }
        }
        if (App.settings.autoCompile) compile();
      }
      out.textContent = txt;
      out.classList.toggle("err", !res.ok);
    } catch (e) {
      out.textContent = "Python execution error: " + e.message;
      out.classList.add("err");
    } finally {
      btn.disabled = false;
    }
  },

  async openBibDoctorModal() {
    if (!App.proj) return;
    await Editor.saveAll();
    const renderRep = rep => {
      const miss = rep.missing_citations || [];
      const dups = rep.duplicate_keys || [];
      const unesc = rep.unescaped_issues || [];
      const acrs = rep.unprotected_acronyms || [];
      const unused = rep.unused_entries || [];
      return `
        <div class="metric-strip" style="margin-bottom:10px">
          <div><span>Cited Keys</span><b>${rep.cited_count}</b></div>
          <div><span>.bib Entries</span><b>${rep.bib_entry_count}</b></div>
          <div><span>Missing Keys</span><b style="color:${miss.length ? "var(--err)" : "var(--accent)"}">${miss.length}</b></div>
          <div><span>Fixable .bib</span><b>${unesc.length + acrs.length}</b></div>
        </div>
        ${rep.fixed_files && rep.fixed_files.length ? `<div class="studio-ok" style="margin-bottom:8px">✓ Auto-repaired and saved: <b>${esc(rep.fixed_files.join(", "))}</b></div>` : ""}
        ${miss.length ? `<h4>✗ Undefined Citations in .tex (${miss.length})</h4><ul>${miss.map(m => `<li><code>${esc(m.key)}</code> — ${esc(m.file)}:${m.line}</li>`).join("")}</ul>` : `<div class="studio-ok" style="margin-bottom:8px">✓ Every in-text <code>\\cite{}</code> resolves cleanly!</div>`}
        ${dups.length ? `<h4>⚠ Duplicate BibTeX Keys (${dups.length})</h4><ul>${dups.map(d => `<li><code>${esc(d.key)}</code> in ${esc(d.file)}</li>`).join("")}</ul>` : ""}
        ${unesc.length ? `<h4>⚠ Unescaped '&amp;' in Journal/Publisher (${unesc.length})</h4><ul>${unesc.map(u => `<li>${esc(u.file)}:${u.line} — ${esc(u.issue)}</li>`).join("")}</ul>` : ""}
        ${acrs.length ? `<h4>ℹ Unprotected Biomedical/IEEE Acronyms in Titles (${acrs.length})</h4><p class="hint">BibTeX lowercases unprotected acronyms like <code>${acrs.slice(0, 8).map(a => esc(a.acronym)).join(", ")}</code> unless wrapped in <code>{...}</code>. Click <b>Auto-Fix .bib Files</b> below to protect them automatically.</p>` : ""}
        ${unused.length ? `<details style="margin-top:8px"><summary class="hint">Unused .bib entries (${rep.unused_count})</summary><p style="font:12px var(--mono)">${unused.map(esc).join(", ")}</p></details>` : ""}
      `;
    };

    const rep = await api(P("bibdoctor"), { body: { fix: false, main: App.activeTarget || "" } });
    const body = document.createElement("div");
    body.innerHTML = renderRep(rep);
    Modal.open({
      title: "🩺 BibTeX & Citation Doctor",
      wide: false,
      body,
      buttons: [
        {
          label: "🩺 Auto-Fix .bib Files (Escape & + Protect Acronyms)",
          primary: (rep.unescaped_issues.length + rep.unprotected_acronyms.length) > 0,
          onClick: async () => {
            const fixed = await api(P("bibdoctor"), { body: { fix: true, main: App.activeTarget || "" } });
            body.innerHTML = renderRep(fixed);
            for (const fn of (fixed.fixed_files || [])) {
              const match = (App.files || []).find(f => f.path.endsWith(fn));
              if (match && Editor.docs.has(match.path)) {
                const c = await api(P("file", { path: match.path }));
                await Editor.setContent(match.path, c.content, false);
              }
            }
            toast(fixed.fixed_files && fixed.fixed_files.length ? `Repaired ${fixed.fixed_files.join(", ")}` : "No .bib modifications needed.");
            if (App.settings.autoCompile && fixed.fixed_files && fixed.fixed_files.length) compile();
            return true;
          },
        },
        { label: "Close", primary: (rep.unescaped_issues.length + rep.unprotected_acronyms.length) === 0 },
      ],
    });
  },

  openCsvModal() {
    const sample = `Method,R2,RMSE,MAE,ECE\nElasticNet,0.871,0.528,0.419,0.041\nRandom Forest,0.899,0.467,0.371,0.032\nGradient Boosting,0.946,0.341,0.268,0.024`;
    const body = document.createElement("div");
    body.innerHTML = `
      <div class="form" style="margin-bottom:10px">
        <label>Caption</label><input class="input" id="csvCap" value="Quantitative comparison across candidate models.">
        <label>Label</label><input class="input" id="csvLab" value="tab:results">
        <label>Highlight Best Numeric</label>
        <select id="csvBest" class="input">
          <option value="auto" selected>Smart Auto (maximize R²/AUC/F1 · minimize RMSE/MAE/ECE/Error)</option>
          <option value="none">Do not bold automatically</option>
          <option value="max">Bold column maximum (e.g. R², AUROC, Accuracy)</option>
          <option value="min">Bold column minimum (e.g. RMSE, MAE, Error)</option>
        </select>
      </div>
      <label class="hint">Paste CSV, Excel/TSV tab-separated cells, or Markdown pipe table:</label>
      <textarea id="csvInput" class="input py-code" rows="6" style="margin:6px 0">${esc(sample)}</textarea>
      <label class="hint">Generated Publication-Grade IEEE All-Borders LaTeX:</label>
      <pre id="csvPreview" class="py-out" style="max-height:200px"></pre>
    `;
    let currentLatex = "";
    const update = debounce(async () => {
      try {
        const r = await api(P("tools/csv2table"), {
          body: {
            csv: $("#csvInput", body).value,
            caption: $("#csvCap", body).value,
            label: $("#csvLab", body).value,
            boldBest: $("#csvBest", body).value,
          },
        });
        currentLatex = r.latex || "";
        $("#csvPreview", body).textContent = currentLatex;
      } catch (e) {
        $("#csvPreview", body).textContent = e.message;
      }
    }, 180);

    ["#csvInput", "#csvCap", "#csvLab", "#csvBest"].forEach(s => $(s, body).addEventListener("input", update));
    Modal.open({
      title: "▦ CSV / Excel / Markdown → IEEE All-Borders Table",
      wide: true,
      body,
      buttons: [
        { label: "Cancel" },
        {
          label: "Insert at Cursor",
          primary: true,
          onClick: () => {
            if (currentLatex && Editor.cm) {
              Editor.cm.replaceSelection(currentLatex + "\n");
              Editor.cm.focus();
              toast("Inserted IEEE All-Borders table into editor");
            }
          },
        },
      ],
    });
    update();
  },

  async autoFormatActive() {
    if (!App.proj || !Editor.cm || !Editor.current) return;
    if (!["tex", "ltx", "sty", "cls", "bib"].includes(ext(Editor.current))) {
      toast("Open a .tex or .bib file to auto-format.");
      return;
    }
    const cur = Editor.cm.getValue();
    const r = await api(P("format"), { body: { path: Editor.current, text: cur, apply: false } });
    if (!r.changed) {
      toast("Indentation and environment spacing are already clean.");
      return;
    }
    await Editor.setContent(Editor.current, r.content, true);
    await Editor.saveAll();
    toast(`Formatted ${Editor.current.split("/").pop()} (undo with ${MOD_KEY}+Z)`);
  },

  headingMenu(anchorEl) {
    const rect = anchorEl ? anchorEl.getBoundingClientRect() : { left: 260, bottom: 90 };
    const insertH = cmd => {
      if (!Editor.cm) return;
      const sel = Editor.cm.getSelection();
      if (sel) Editor.cm.replaceSelection(`\\${cmd}{${sel}}`);
      else Editor.insertSnippet(`\\${cmd}{$1}\n`);
      Editor.cm.focus();
    };
    ctxMenu(rect.left, rect.bottom + 2, [
      { label: "\\chapter{…} — Chapter", action: () => insertH("chapter") },
      { label: "\\section{…} — Section", action: () => insertH("section") },
      { label: "\\subsection{…} — Subsection", action: () => insertH("subsection") },
      { label: "\\subsubsection{…} — Subsubsection", action: () => insertH("subsubsection") },
      { label: "\\paragraph{…} — Paragraph", action: () => insertH("paragraph") },
    ]);
  },

  // ============================================================================
  // SHODHGANGA (UGC 2018 LEVEL-0), RYNE STYLOMETRY, INTEGRITY & e-SHODHSINDHU 1-STEP STUDIO
  // ============================================================================
  async openShodhgangaModal() {
    let projects = [];
    try {
      projects = (await api("projects")).filter(p => (p.category || "").toLowerCase() !== "workspace" && p.texCount > 0);
    } catch { }
    let selectedProj = App.proj && projects.some(p => p.name === App.proj)
      ? App.proj
      : (projects[0] ? projects[0].name : "__standalone__");

    const body = document.createElement("div");
    body.className = "ti-studio";
    body.innerHTML = `
      <div class="ti-bar">
        <label class="sm"><b>Manuscript:</b></label>
        <select id="sgProjSel" class="input" style="width:auto;max-width:320px">
          ${projects.map(p => `<option value="${esc(p.name)}" ${p.name === selectedProj ? "selected" : ""}>${esc(p.name)} (${esc(p.main || "main.tex")})</option>`).join("")}
          <option value="__standalone__" ${selectedProj === "__standalone__" ? "selected" : ""}>📋 Paste / Upload Standalone Text or .pdf…</option>
        </select>
        <select id="sgScopeSel" class="input" style="width:auto">
          <option value="target">Full Multi-File Manuscript + .bib</option>
          ${App.proj && Editor.current && ext(Editor.current) === "tex" ? `<option value="file">Active File Only (${esc(Editor.current)})</option>` : ""}
        </select>
        <label class="sm"><input type="checkbox" id="sgSoberChk" checked> Royal Palette (0 Black) &amp; ≥12pt</label>
        <div class="spacer"></div>
        <button class="btn sm" id="sgBtnPreview">🔍 Audit &amp; Preview 1-Step</button>
        <button class="btn primary sm" id="sgBtnApply">⚡ Execute 1-Step &amp; Save</button>
        <button class="btn sm" id="sgBtnDocx" title="Export 1:1 Editable Royal Academic Word (.docx) with native Office Math Markup Language (OMML) equations">📝 Download Word (.docx)</button>
        <button class="btn sm" id="sgBtnPack" title="Build INFLIBNET Shodhganga ETD Chapter Package (.zip)">📦 ETD (.zip)</button>
      </div>

      <div id="sgStandaloneWrap" hidden style="display:none;flex-direction:column;gap:6px;margin-bottom:8px">
        <div class="row" style="gap:8px;flex-wrap:wrap">
          <b class="sm">Standalone LaTeX / Word (.docx) / Extracted PDF / Plain Text Input:</b>
          <label class="btn sm">⇪ Upload .pdf / .docx / .tex / .txt<input type="file" id="sgFileUpload" accept=".pdf,.docx,.tex,.txt,.md" hidden></label>
          <div class="spacer"></div>
          <button class="btn sm" id="sgCopyPolished" hidden>📋 Copy Corrected Output</button>
        </div>
        <textarea id="sgStandaloneInput" class="input" rows="5" placeholder="Paste LaTeX or academic prose here, or upload a .pdf / .docx / .tex file above, then click 🔍 Audit & Preview 1-Step…"></textarea>
      </div>

      <div class="ti-gauges">
        <div class="ti-gauge band-green" id="sgG1">
          <small>Shodhganga UGC 2018 (14-Word Rule)</small>
          <b id="sgV1">—</b>
          <span id="sgS1">Level 0 (≤10%) Statutory Check</span>
        </div>
        <div class="ti-gauge band-blue" id="sgG2">
          <small>Ryne 10-Metric Stylometry</small>
          <b id="sgV2">—</b>
          <span id="sgS2">CV_L · MATTR-100 · Yule's K · FKGL</span>
        </div>
        <div class="ti-gauge band-green" id="sgG3">
          <small>Document Integrity &amp; ≥12 pt Gate</small>
          <b id="sgV3">—</b>
          <span id="sgS3">0 Hidden/Homoglyph Flags · ≤3-Line Prose</span>
        </div>
        <div class="ti-gauge band-green" id="sgG4">
          <small>e-ShodhSindhu &amp; Scope Shield</small>
          <b id="sgV4">—</b>
          <span id="sgS4">Peer-Reviewed DOI / Pure Computational</span>
        </div>
      </div>

      <div class="row" style="margin-bottom:6px;flex-wrap:wrap;gap:6px">
        <div class="chips" id="sgViewTabs">
          <button data-sgtab="summary" class="active">⚡ 1-Step Summary &amp; Diff</button>
          <button data-sgtab="ryne">📈 Ryne 10-Metric Stylometry</button>
          <button data-sgtab="integrity">🛡 Document Integrity &amp; TCA</button>
          <button data-sgtab="consortium">📚 e-ShodhSindhu, ETD &amp; Exports</button>
        </div>
        <div class="spacer"></div>
        <button class="btn sm" id="sgBtnCert" title="Open Printable 44-Gate Institutional Compliance Certificate">📜 44-Gate Certificate</button>
      </div>

      <div id="sgBody" class="ti-view" style="min-height:320px">
        <div class="pad hint">Running Shodhganga (UGC Regulations 2018) + Ryne 10-Metric Stylometry + Document Integrity + e-ShodhSindhu + ≥12pt Formula audit…</div>
      </div>
    `;

    let lastSgRes = null;
    let lastSgProj = selectedProj;
    let sgTab = "summary";

    const syncStandaloneUi = () => {
      const isSa = $("#sgProjSel", body).value === "__standalone__";
      const wrap = $("#sgStandaloneWrap", body);
      wrap.hidden = !isSa;
      wrap.style.display = isSa ? "flex" : "none";
      $("#sgScopeSel", body).disabled = isSa;
      $("#sgBtnPack", body).disabled = isSa;
      $("#sgBtnDocx", body).disabled = false;
      $("#sgBtnCert", body).disabled = isSa;
      $("#sgBtnApply", body).textContent = isSa ? "✓ Replace Input With 1-Step Output" : "⚡ Execute 1-Step & Save";
    };

    const renderSgTab = () => {
      const vb = $("#sgBody", body);
      if (!lastSgRes) {
        vb.innerHTML = `<div class="pad hint">Select a manuscript (or paste standalone text) and click <b>🔍 Audit &amp; Preview 1-Step</b>.</div>`;
        return;
      }
      const res = lastSgRes;
      const bf = res.before || {};
      const af = res.after || {};
      const ss = res.shodhsindhu || {};
      const ig = res.integrity || { ok: true };
      const rm = res.ryne_metrics || res.after_ryne || null;
      const brm = res.before_ryne || {};
      const ti = res.turnitin_integrity || null;

      if (sgTab === "ryne") {
        const deltaRow = (label, bVal, aVal, target) => `<tr><td><b>${label}</b></td><td>${bVal}</td><td><b>${aVal}</b></td><td><small>${target}</small></td></tr>`;
        const deltaTbl = (rm && rm.analyzed_words) ? `
          <div class="studio-sec-hdr">Before → After 1-Step Stylometric &amp; Readability Telemetry (${this.fmt(rm.analyzed_words, 0)} prose words · ${this.fmt(rm.analyzed_sentences, 0)} sentences)</div>
          <div class="tp4-table-wrap" style="margin-bottom:10px"><table class="tp4-table">
            <thead><tr><th>Metric</th><th>Before 1-Step</th><th>After 1-Step</th><th>Reference Band</th></tr></thead>
            <tbody>
              ${deltaRow("Sentence-Length CV (CV_L)", this.fmt(brm.burstiness_cv, 3), this.fmt(rm.burstiness_cv, 3), "≥ 0.36 natural dispersion")}
              ${deltaRow("Lexical Richness (MATTR-100 / Yule's K)", `${this.fmt(brm.mattr_100, 3)} / ${this.fmt(brm.yules_k, 1)}`, `${this.fmt(rm.mattr_100, 3)} / ${this.fmt(rm.yules_k, 1)}`, "MATTR 0.68–0.85")}
              ${deltaRow("Flesch–Kincaid Grade Level (FKGL)", this.fmt(brm.fk_grade_level, 2), this.fmt(rm.fk_grade_level, 2), "12.0–18.0 doctoral/IEEE")}
              ${deltaRow("Transition / Cliché Density (per 1k w)", `${this.fmt(brm.transition_density_per_1k, 2)} / ${this.fmt(brm.cliche_density_per_1k, 2)}`, `${this.fmt(rm.transition_density_per_1k, 2)} / ${this.fmt(rm.cliche_density_per_1k, 2)}`, "≤ 4.0 / ≤ 0.5 per 1k")}
              ${deltaRow("Sentences > 34 Words (> 3 Printed Lines)", this.fmt(bf.long_sentence_count ?? 0, 0), this.fmt(af.long_sentence_count ?? 0, 0), "0 sentences > 34 words")}
            </tbody>
          </table></div>` : "";
        vb.innerHTML = deltaTbl + this.renderRyneCard(rm, { formulas: res.formulas });
        return;
      }

      if (sgTab === "integrity") {
        vb.innerHTML = this.renderIntegrityCard(ti, { similarity: af.ugc_similarity_pct });
        return;
      }

      if (sgTab === "consortium") {
        const consRows = (ss.consortium_breakdown || []).map(c =>
          `<tr><td>${esc(c.collection)}</td><td><b>${c.count}</b></td></tr>`
        ).join("");
        const inc = ss.incomplete_entries || [];
        vb.innerHTML = `
          <div class="tp4-card">
            <div class="tp4-card-hd">
              <span class="tp4-card-ico">📚</span>
              <div><b>INFLIBNET e-ShodhSindhu Reference Verification &amp; Institutional Exports</b>
              <small>${ss.cited_count ?? 0} cited references · ${ss.identifier_coverage_pct ?? 100}% DOI/Archival ID coverage · ${(ss.consortium_breakdown || []).length} publisher collections</small></div>
            </div>
            ${consRows
              ? `<div class="tp4-table-wrap"><table class="tp4-table"><thead><tr><th>e-ShodhSindhu Publisher / Archival Collection</th><th style="width:120px">Cited Papers</th></tr></thead><tbody>${consRows}</tbody></table></div>`
              : `<div class="pad hint">No external BibTeX references scanned in standalone buffer mode (select a workspace project above for full .bib consortium verification).</div>`}
            ${inc.length ? `<div class="pad"><b>⚠ Entries needing metadata check (${inc.length}):</b> <code>${inc.slice(0, 10).map(x => esc(x.key)).join(", ")}</code></div>` : ""}
          </div>`;
        return;
      }

      // Default tab: 'summary'
      vb.innerHTML = `
        <div class="shield-banner ${ig.ok !== false ? "ok" : "err"}" style="margin-bottom:10px">
          🔒 <b>7-Pass Institutional Token Shield Verified:</b> (1) UGC 2018 14-Word Overlap Guard · (2) Pure Computational Scope Shield · (3) Scholarly Grammar, Clarity &amp; Stock-Phrase Cleanup · (4) Continuity ≤3-Line Sentence Splitter · (5) Royal Academic Palette (0 Black) &amp; ≥12 pt Math Enforcer · (6) First-Use Full Abbreviation Expander · (7) e-ShodhSindhu .bib Normalizer — <b>Citations (${ig.citations_after ?? 0}) ✓ · Cross-Refs (${ig.refs_after ?? 0}) ✓ · Math ✓ · Empirical Numbers (${ig.numbers_after ?? 0}) ✓</b>
        </div>
        ${res.applied && res.modified_files && res.modified_files.length
          ? `<div class="studio-ok" style="margin-bottom:10px">✓ Applied &amp; snapshotted across <b>${res.modified_files.length}</b> file(s): <code>${esc(res.modified_files.join(", "))}</code></div>`
          : ""}
        <div class="tp4-table-wrap" style="margin-bottom:10px"><table class="tp4-table">
          <thead><tr><th>Compliance &amp; Stylometric Dimension</th><th>Before 1-Step</th><th>After 1-Step</th><th>Status</th></tr></thead>
          <tbody>
            <tr><td><b>UGC 2018 Shodhganga Similarity (14-Word Rule)</b></td><td>${bf.ugc_similarity_pct ?? 0}%</td><td><b>${af.ugc_similarity_pct ?? 0}%</b> (${esc(af.ugc_tier || "Level 0")})</td><td><span class="pf-pill ${(af.ugc_similarity_pct ?? 0) <= 10 ? "pass" : "warn"}">${(af.ugc_similarity_pct ?? 0) <= 10 ? "PASS" : "CHECK"}</span></td></tr>
            <tr><td><b>Ryne Stylometry (Words · CV<sub>L</sub> · MATTR-100 · FKGL)</b></td><td>${this.fmt(bf.analyzed_words ?? 0, 0)}w · CV ${this.fmt(bf.burstiness_cv, 3)} · FKGL ${this.fmt(bf.fk_grade_level, 1)}</td><td><b>${this.fmt(af.analyzed_words ?? 0, 0)}w · CV ${this.fmt(af.burstiness_cv, 3)} · MATTR ${this.fmt(af.mattr_100, 3)} · FKGL ${this.fmt(af.fk_grade_level, 1)}</b></td><td><span class="pf-pill pass">ACTIVE</span></td></tr>
            <tr><td><b>Document Integrity (Hidden Text · Homoglyphs · Authorship)</b></td><td>—</td><td><b>${ti ? (ti.integrity_clean ? "0 flags · Clean" : `${ti.total_integrity_flags} flag(s)`) + ` · ${(ti.intrinsic_authorship || {}).consistency_pct ?? 100}% consistent` : "Verified"}</b></td><td><span class="pf-pill ${!ti || ti.integrity_clean ? "pass" : "warn"}">${!ti || ti.integrity_clean ? "PASS" : "FLAG"}</span></td></tr>
            <tr><td><b>≥12 pt Math Floor &amp; ≤3-Line Sentence Discipline</b></td><td>${(bf.math_shrinkers ?? 0) + (bf.fancy_styling ?? 0)} shrink · ${bf.long_sentence_count ?? 0} &gt;3L</td><td><b>${(af.math_shrinkers ?? 0) + (af.fancy_styling ?? 0)} shrink · ${af.long_sentence_count ?? 0} &gt;3L · ${af.flagged_cliche_count ?? 0} clichés</b></td><td><span class="pf-pill ${((af.math_shrinkers ?? 0) + (af.fancy_styling ?? 0) + (af.long_sentence_count ?? 0)) === 0 ? "pass" : "warn"}">${((af.math_shrinkers ?? 0) + (af.fancy_styling ?? 0) + (af.long_sentence_count ?? 0)) === 0 ? "PASS" : "IMPROVED"}</span></td></tr>
            <tr><td><b>Pure Computational Scope &amp; e-ShodhSindhu DOIs</b></td><td>${bf.computational_violations ?? 0} scope alerts</td><td><b>${af.computational_violations ?? 0} scope alerts · ${ss.cited_count ?? 0} refs (${ss.identifier_coverage_pct ?? 100}% IDs)</b></td><td><span class="pf-pill ${(af.computational_violations ?? 0) === 0 ? "pass" : "fail"}">${(af.computational_violations ?? 0) === 0 ? "PASS" : "FAIL"}</span></td></tr>
          </tbody>
        </table></div>
        ${res.diff
          ? `<div class="hint" style="margin-bottom:6px">Unified 1-Step Diff (${res.changed_lines || 0} refined lines across ${esc(lastSgProj === "__standalone__" ? "Standalone Document" : lastSgProj)}):</div><pre class="diff" style="background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:8px">${esc(res.diff)}</pre>`
          : `<div class="studio-ok">✓ <b>100% Shodhganga Level-0, Ryne Stylometry, Document Integrity &amp; e-ShodhSindhu Verified:</b> Zero ≥14-word external overlaps, zero &lt;12pt math shrinkers, zero hidden/homoglyph traps, and clean .bib entries! Switch to <b>📈 Ryne 10-Metric Stylometry</b> or <b>🛡 Document Integrity &amp; TCA</b> above to inspect full diagnostic telemetry.</div>`}
      `;
    };

    const paintGauges = (res) => {
      const bf = res.before || {};
      const af = res.after || {};
      const ss = res.shodhsindhu || {};
      const rm = res.ryne_metrics || res.after_ryne || {};
      const ti = res.turnitin_integrity || {};

      const ugcAfter = af.ugc_similarity_pct ?? 0;
      $("#sgG1", body).className = "ti-gauge " + (ugcAfter <= 10 ? "band-green" : (ugcAfter <= 40 ? "band-yellow" : "band-red"));
      $("#sgV1", body).textContent = `${bf.ugc_similarity_pct ?? 0}% → ${ugcAfter}%`;
      $("#sgS1", body).textContent = af.ugc_tier || "Level 0 (≤10%)";

      const cv = rm.burstiness_cv ?? af.burstiness_cv ?? 0;
      const fk = rm.fk_grade_level ?? af.fk_grade_level ?? 0;
      $("#sgG2", body).className = "ti-gauge " + (cv >= 0.32 ? "band-green" : "band-blue");
      $("#sgV2", body).textContent = `CV ${this.fmt(cv, 2)} · FKGL ${this.fmt(fk, 1)}`;
      $("#sgS2", body).textContent = `${this.fmt(rm.analyzed_words || af.analyzed_words || 0, 0)} words · MATTR ${this.fmt(rm.mattr_100 ?? af.mattr_100, 3)}`;

      const shAfter = (af.math_shrinkers ?? 0) + (af.fancy_styling ?? 0);
      const tiFlags = ti.total_integrity_flags ?? 0;
      $("#sgG3", body).className = "ti-gauge " + (shAfter === 0 && (af.long_sentence_count ?? 0) === 0 && tiFlags === 0 ? "band-green" : "band-yellow");
      $("#sgV3", body).textContent = `${tiFlags} flags · ${af.long_sentence_count ?? 0} >3L`;
      $("#sgS3", body).textContent = `${shAfter} math shrinkers · ${(ti.intrinsic_authorship || {}).consistency_pct ?? 100}% authorship`;

      const compAfter = af.computational_violations ?? 0;
      $("#sgG4", body).className = "ti-gauge " + (compAfter === 0 ? "band-green" : "band-red");
      $("#sgV4", body).textContent = ss.cited_count != null ? `${ss.cited_count} refs (${ss.identifier_coverage_pct ?? 100}%)` : `${compAfter} violations`;
      $("#sgS4", body).textContent = compAfter === 0 ? "100% Pure Computational · e-ShodhSindhu Clean" : `${compAfter} scope alert(s)`;
    };

    const runStep = async (doApply) => {
      const pName = $("#sgProjSel", body).value;
      if (!pName) return;
      syncStandaloneUi();
      const sober = $("#sgSoberChk", body).checked;

      if (pName === "__standalone__") {
        const saEl = $("#sgStandaloneInput", body);
        const rawTxt = saEl.value || "";
        if (!rawTxt.trim()) {
          $("#sgBody", body).innerHTML = `<div class="pad hint">Paste LaTeX/prose or upload a <code>.pdf</code> / <code>.tex</code> file above, then click <b>🔍 Audit &amp; Preview 1-Step</b>.</div>`;
          return;
        }
        if (doApply && lastSgRes && lastSgRes.polished_tex) {
          saEl.value = lastSgRes.polished_tex;
          toast("Replaced standalone input with 1-Step corrected text!");
        }
        $("#sgBody", body).innerHTML = `<div class="pad hint">⏳ Computing 1-Step Shodhganga + Ryne 10-Metric Stylometry + Document Integrity on standalone document…</div>`;
        try {
          const res = await api("integrity/shodhganga_one_step", { body: { text: saEl.value, sober_colors: sober } });
          lastSgRes = res;
          lastSgProj = "__standalone__";
          $("#sgCopyPolished", body).hidden = !res.polished_tex;
          paintGauges(res);
          renderSgTab();
        } catch (e) {
          $("#sgBody", body).innerHTML = `<div class="pad" style="color:var(--err)">Error: ${esc(e.message)}</div>`;
        }
        return;
      }

      const scope = $("#sgScopeSel", body).value;
      $("#sgBody", body).innerHTML = `<div class="pad hint">⏳ ${doApply ? "Applying" : "Computing preview for"} 1-Step Shodhganga + Ryne Stylometry + Document Integrity + e-ShodhSindhu on <b>${esc(pName)}</b>…</div>`;
      try {
        if (App.proj === pName) await Editor.saveAll().catch(() => {});
        const payload = {
          scope,
          apply: doApply,
          sober_colors: sober,
          path: (App.proj === pName && scope === "file") ? (Editor.current || "") : "",
          main: (App.proj === pName) ? (App.activeTarget || "") : "",
        };
        const res = await api(`p/${encodeURIComponent(pName)}/shodhganga/onestep`, { body: payload });
        lastSgRes = res;
        lastSgProj = pName;
        paintGauges(res);
        renderSgTab();
        if (doApply && res.changed) {
          toast(`Shodhganga 1-Step Corrector applied (${res.changed_lines} line(s) updated)`);
          if (App.proj === pName) {
            await refreshTree();
            if (Editor.current) {
              const fc = await api(P("file", { path: Editor.current })).catch(() => null);
              if (fc && fc.content !== undefined) await Editor.setContent(Editor.current, fc.content, false);
            }
            if (App.settings.autoCompile) compile();
          }
        }
      } catch (e) {
        $("#sgBody", body).innerHTML = `<div class="pad" style="color:var(--err)">Error: ${esc(e.message)}</div>`;
      }
    };

    $("#sgViewTabs", body).addEventListener("click", e => {
      const b = e.target.closest("[data-sgtab]");
      if (!b) return;
      sgTab = b.dataset.sgtab;
      $$("#sgViewTabs button", body).forEach(x => x.classList.toggle("active", x === b));
      renderSgTab();
    });
    $("#sgBtnPreview", body).onclick = () => runStep(false);
    $("#sgBtnApply", body).onclick = () => runStep(true);
    $("#sgProjSel", body).onchange = () => { lastSgRes = null; syncStandaloneUi(); runStep(false); };
    $("#sgBtnPack", body).onclick = async () => {
      const pName = $("#sgProjSel", body).value;
      if (pName && pName !== "__standalone__") await this.runShodhgangaPackager(pName);
    };
    let sgUploadLabel = "Shodhganga_1Step_Document";
    $("#sgBtnDocx", body).onclick = async () => {
      const pName = $("#sgProjSel", body).value;
      if (!pName) return;
      if (pName === "__standalone__") {
        const saTxt = (lastSgRes && lastSgRes.polished_tex) || ($("#sgStandaloneInput", body).value || "");
        await this.downloadTextAsDocx(saTxt, sgUploadLabel, $("#sgSoberChk", body).checked);
        return;
      }
      if (App.proj === pName) await Editor.saveAll().catch(() => {});
      const tgt = (App.proj === pName) ? this.resolveDocxTarget() : "";
      toast(`Generating Royal Academic Word (.docx) for ${pName}…`);
      location.href = `/api/p/${encodeURIComponent(pName)}/export-docx${tgt ? "?main=" + encodeURIComponent(tgt) : ""}`;
    };
    $("#sgBtnCert", body).onclick = () => {
      const pName = $("#sgProjSel", body).value;
      if (pName && pName !== "__standalone__") {
        window.open(`/api/p/${encodeURIComponent(pName)}/compliance-certificate.html`, "_blank", "noopener");
      }
    };
    $("#sgCopyPolished", body).onclick = () => {
      if (lastSgRes && lastSgRes.polished_tex) {
        navigator.clipboard.writeText(lastSgRes.polished_tex);
        toast("Copied 1-Step corrected output to clipboard");
      }
    };
    $("#sgFileUpload", body).onchange = async e => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      const saEl = $("#sgStandaloneInput", body);
      try {
        sgUploadLabel = f.name;
        saEl.value = await this.extractUploadedDocFile(f);
        e.target.value = "";
        runStep(false);
      } catch (err) {
        e.target.value = "";
        toast(err.message || "Could not extract text from uploaded file", true);
      }
    };

    Modal.open({
      title: "🏛 Shodhganga (UGC 2018), Ryne Stylometry, Document Integrity & e-ShodhSindhu 1-Step Studio",
      wide: true,
      body,
      buttons: [{ label: "Close", primary: true }],
    });
    syncStandaloneUi();
    this.getStandards().catch(() => {});
    if (selectedProj && selectedProj !== "__standalone__") runStep(false);
  },

  async runShodhgangaPackager(explicitProj = "") {
    const pName = explicitProj || App.proj;
    if (!pName) return toast("Select or open a manuscript project first.");
    toast(`Building Shodhganga ETD chapter-split package for ${pName}…`);
    try {
      const res = await api(`p/${encodeURIComponent(pName)}/shodhganga/pack`, { body: {} });
      const mf = res.manifest || {};
      const dlUrl = `/api/p/${encodeURIComponent(pName)}/shodhganga/pack?download=1`;
      const rows = (mf.files || []).map(f =>
        `<tr><td><code>${esc(f.file)}</code></td><td>pp. ${f.start_page}–${f.end_page}</td><td><b>${f.pages} pp</b></td></tr>`
      ).join("");
      Modal.open({
        title: `📦 INFLIBNET Shodhganga ETD Submission Package — ${pName}`,
        wide: false,
        body: `<div class="studio-ok" style="margin-bottom:10px">✓ Generated <b>${(mf.files || []).length}</b> Shodhganga ETD PDF files + <code>dublin_core.xml</code> + <code>UGC_2018_Shodhganga_Certificate.html</code> (${mf.zip_size_kb || 0} KB)</div>
          <p class="hint">UGC 2018 Similarity: <b>${mf.ugc_similarity_pct ?? 0}%</b> (${esc(mf.ugc_tier || "")}) · e-ShodhSindhu Cited Refs: <b>${mf.shodhsindhu_cited_count ?? 0}</b></p>
          <table class="proj-table"><thead><tr><th>Shodhganga Standard File</th><th>Page Span</th><th>Pages</th></tr></thead><tbody>${rows}</tbody></table>`,
        buttons: [
          { label: "Close" },
          { label: "⬇ Download Shodhganga_ETD.zip", primary: true, onClick: () => { location.href = dlUrl; } },
        ],
      });
    } catch (e) {
      toast("Shodhganga packager error: " + e.message, true);
    }
  },

  async openShodhsindhuModal() {
    if (!App.proj) return toast("Open a manuscript first.");
    await Editor.saveAll().catch(() => {});
    const rep = await api(P("shodhsindhu/audit"), { body: { fix: false, main: App.activeTarget || "" } });
    const rows = (rep.consortium_breakdown || []).map(c =>
      `<tr><td><b>${esc(c.collection)}</b></td><td>${c.count}</td></tr>`
    ).join("");
    const inc = rep.incomplete_entries || [];
    Modal.open({
      title: `📚 INFLIBNET e-ShodhSindhu Consortium Reference Verification — ${App.proj}`,
      wide: false,
      body: `<div class="metric-strip" style="margin-bottom:10px">
          <div><span>Cited Refs</span><b>${rep.cited_count}</b></div>
          <div><span>.bib Pool</span><b>${rep.bib_entry_count}</b></div>
          <div><span>DOI / ID Cov.</span><b>${rep.identifier_coverage_pct}%</b></div>
          <div><span>Incomplete</span><b>${rep.incomplete_count}</b></div>
        </div>
        <table class="proj-table"><thead><tr><th>e-ShodhSindhu Publisher / Indexing Family</th><th>Count</th></tr></thead><tbody>${rows}</tbody></table>
        ${inc.length ? `<h4 style="margin-top:10px">⚠ Entries Missing Core Fields (${inc.length})</h4><ul>${inc.map(x => `<li><code>${esc(x.key)}</code> (${esc(x.file)}): missing ${esc(x.missing.join(", "))}</li>`).join("")}</ul>` : `<div class="studio-ok" style="margin-top:10px">✓ All cited references include complete author/editor, title, venue, and publication year metadata.</div>`}`,
      buttons: [
        {
          label: "⚡ Normalize DOIs, Page Ranges & Acronyms",
          primary: true,
          onClick: async () => {
            const fixed = await api(P("shodhsindhu/audit"), { body: { fix: true, main: App.activeTarget || "" } });
            toast(fixed.normalized_files && fixed.normalized_files.length ? `Normalized ${fixed.normalized_files.join(", ")}` : "All .bib entries already normalized!");
          },
        },
        { label: "Close" },
      ],
    });
  },

  async openGlossaryModal() {
    if (!App.proj) return toast("Open a manuscript first.");
    await Editor.saveAll().catch(() => {});
    const r = await api(P("tools/glossary", { main: App.activeTarget || "" }));
    Modal.open({
      title: `🔤 Sorted 12-pt List of Abbreviations (${r.count || 0} Acronyms Detected)`,
      wide: true,
      body: `<p class="hint">Alphabetically ordered (A–Z) pure-computational &amp; biomedical abbreviation table extracted from <code>${esc(App.activeTarget || App.proj)}</code>:</p>
        <pre class="py-out" style="max-height:360px">${esc(r.latex || "")}</pre>`,
      buttons: [
        {
          label: "📋 Copy LaTeX",
          onClick: () => { navigator.clipboard.writeText(r.latex || ""); toast("Copied List of Abbreviations LaTeX"); return true; },
        },
        {
          label: "Insert at Cursor",
          primary: true,
          onClick: () => {
            if (Editor.cm && r.latex) {
              Editor.cm.replaceSelection(r.latex + "\n");
              Editor.cm.focus();
              toast("Inserted List of Abbreviations at cursor");
            }
          },
        },
        { label: "Close" },
      ],
    });
  },

  async openSwarmModal(initialProj = "") {
    let projs = [];
    try {
      projs = (await api("projects")).filter(
        p => !p.name.startsWith("TeXPad-all-projects") && (p.category || "").toLowerCase() !== "workspace"
      );
    } catch {
      projs = Home.list || [];
    }

    const startScope = initialProj && projs.some(p => p.name === initialProj) ? initialProj : "";
    const projOptions = projs.map(p =>
      `<option value="${esc(p.name)}" ${p.name === startScope ? "selected" : ""}>[${esc(p.category || "Doc")}] ${esc(p.name)}</option>`
    ).join("");

    const body = document.createElement("div");
    body.style.display = "flex";
    body.style.flexDirection = "column";
    body.style.gap = "10px";
    body.innerHTML = `
      <div class="swarm-ctrl-bar">
        <span class="swarm-live-badge" id="swLiveBadge" title="24×7 Background Guardian Thread Status">
          <span class="swarm-pulse-dot"></span>
          <span id="swLiveTxt">● 24×7 ACTIVE</span>
          <span id="swCycleTag" style="opacity:.9">· Cycle #0</span>
        </span>
        <select id="swScopeSel" class="input" style="width:auto;min-width:255px;max-width:340px;font-weight:600" title="Target scope for on-demand 6-Agent Swarm Sweep">
          <option value="" ${!startScope ? "selected" : ""}>🌐 All 40 Doctoral &amp; MTP Projects</option>
          ${projOptions}
        </select>
        <label class="swarm-chk" title="Enable or pause continuous 24×7 background file-change guardian">
          <input type="checkbox" id="swChkEnabled" checked> Auto-Watch 24×7
        </label>
        <label class="swarm-chk" title="Automatically run verify_integrity token-shielded .bib &amp; first-use acronym repair with snapshot backup when changed files are detected">
          <input type="checkbox" id="swChkAutoHeal" checked> Safe Token-Shielded Auto-Heal
        </label>
        <select id="swIntervalSel" class="input" style="width:auto;font-weight:600" title="24×7 Background Guardian file-watch interval">
          <option value="60">Interval: 1 min</option>
          <option value="300" selected>Interval: 5 min</option>
          <option value="900">Interval: 15 min</option>
          <option value="1800">Interval: 30 min</option>
        </select>
        <div class="spacer"></div>
        <button class="btn sm" id="swBtnRefresh" title="Refresh live Swarm Guardian status &amp; shared message board">⟳ Refresh Live Board</button>
        <button class="btn sm" id="swBtnAutoHeal" title="Run 6-Agent Sweep + token-shielded BibTeX &amp; first-use abbreviation Safe Auto-Heal with snapshot backup">🛡 Run Sweep + Safe Auto-Heal</button>
        <button class="btn sm" id="swBtnSyncDocx" title="Generate or update editable Office Math Markup Language (OMML) Word (.docx) files for any missing or stale prose manuscripts">📝 Sync All .docx</button>
        <button class="btn primary" id="swBtnRunSweep" title="Execute all 5 specialized TeXPad Swarm Agents concurrently now">🚀 Run 6-Agent Swarm Sweep Now</button>
      </div>

      <div class="ti-gauges" id="swGauges">
        <div class="ti-gauge band-green" id="swG1">
          <small>24×7 Guardian Status &amp; Cycles</small>
          <b id="swV1">—</b>
          <span id="swS1">Initialising daemon telemetry…</span>
        </div>
        <div class="ti-gauge band-green" id="swG2">
          <small>Portfolio Swarm Readiness</small>
          <b id="swV2">—</b>
          <span id="swS2">40 Doctoral &amp; Master of Technology (MTP) Projects</span>
        </div>
        <div class="ti-gauge band-green" id="swG3">
          <small>6-Agent Consensus Pass Rate</small>
          <b id="swV3">—</b>
          <span id="swS3">Typography · Formula · Shodhganga · Style · Sync</span>
        </div>
        <div class="ti-gauge band-blue" id="swG4">
          <small>Active Watchers &amp; Local Models</small>
          <b id="swV4">—</b>
          <span id="swS4">Offline Deterministic + Local Ollama Probe</span>
        </div>
      </div>

      <div class="row" style="flex-wrap:wrap;gap:8px">
        <div class="chips" id="swTabs">
          <button data-swtab="roster" class="active">🐝 6-Agent Roster &amp; Telemetry</button>
          <button data-swtab="board">💬 Live Swarm Message Board</button>
          <button data-swtab="matrix">📊 40-Project Swarm Matrix</button>
        </div>
        <div class="spacer"></div>
        <input id="swMatrixFilter" class="input sm" style="width:220px" placeholder="Filter projects or @agent…" hidden>
        <span class="hint" id="swAutoPollHint">🔄 Live auto-refresh: every 5s</span>
      </div>

      <div id="swTabBody" class="ti-view" style="min-height:360px">
        <div class="pad hint">⏳ Loading live 24×7 Multi-Agent Swarm telemetry…</div>
      </div>
    `;

    let swState = null;
    let activeSwTab = "roster";
    let boardAgentFilter = "all";
    let pollTimer = null;
    let sweepBusy = false;

    const pillHtml = (st, lbl = "") => {
      const s = (st || "info").toLowerCase();
      const cls = (s === "pass" || s === "warn" || s === "fail") ? s : "info";
      const txt = lbl || (s === "pass" ? "PASS" : (s === "warn" ? "WARN" : (s === "fail" ? "FAIL" : s.toUpperCase())));
      return `<span class="swarm-status-pill ${cls}">${esc(txt)}</span>`;
    };

    const paintSwarmUi = () => {
      if (!swState) return;
      const pf = swState.portfolio || {};
      const enabled = !!swState.enabled;

      const badge = $("#swLiveBadge", body);
      badge.className = "swarm-live-badge" + (enabled ? "" : " paused");
      $("#swLiveTxt", body).textContent = swState.is_running_sweep
        ? "⚡ SWEEP RUNNING"
        : (enabled ? "● 24×7 ACTIVE" : "⏸ PAUSED");
      $("#swCycleTag", body).textContent = `· Cycle #${swState.cycle_count ?? 0}`;

      $("#swChkEnabled", body).checked = enabled;
      $("#swChkAutoHeal", body).checked = !!swState.auto_heal_safe;
      const ivSel = $("#swIntervalSel", body);
      const ivStr = String(swState.watch_interval_sec || 300);
      if (![...ivSel.options].some(o => o.value === ivStr)) {
        const opt = document.createElement("option");
        opt.value = ivStr;
        opt.textContent = `Interval: ${ivStr}s`;
        ivSel.appendChild(opt);
      }
      ivSel.value = ivStr;

      // 4 Summary Gauges
      $("#swG1", body).className = "ti-gauge " + (enabled ? "band-green" : "band-yellow");
      $("#swV1", body).textContent = `${enabled ? "ACTIVE" : "PAUSED"} · #${swState.cycle_count ?? 0}`;
      $("#swS1", body).textContent = `Uptime ${swState.uptime_human || "0m"} · Last: ${swState.last_sweep_at || "—"}`;

      const failCnt = pf.fail_projects ?? 0;
      const readyCnt = pf.ready_projects ?? 0;
      const totCnt = pf.total_projects ?? 40;
      $("#swG2", body).className = "ti-gauge " + (failCnt === 0 ? "band-green" : "band-red");
      $("#swV2", body).textContent = `${readyCnt}/${totCnt} Ready (${this.fmt(pf.overall_score ?? 100, 1)}%)`;
      $("#swS2", body).textContent = `${pf.strict_pass_projects ?? 0} strict pass · ${pf.warn_projects ?? 0} warn · ${failCnt} fail`;

      const consRate = pf.consensus_pass_rate ?? 100;
      $("#swG3", body).className = "ti-gauge " + (consRate >= 95 ? "band-green" : (consRate >= 80 ? "band-yellow" : "band-red"));
      $("#swV3", body).textContent = `${this.fmt(consRate, 1)}% Consensus`;
      $("#swS3", body).textContent = `5 Concurrent Agents · Last sweep ${this.fmt(swState.last_sweep_duration_sec ?? 0, 2)}s`;

      const models = swState.ollama_models || [];
      $("#swG4", body).className = "ti-gauge band-blue";
      $("#swV4", body).textContent = `${swState.watched_files ?? 0} Files · ${models.length} Local LLM${models.length === 1 ? "" : "s"}`;
      $("#swS4", body).textContent = models.length
        ? `Ollama online: ${models.slice(0, 2).join(", ")}`
        : "100% Offline Deterministic Rule & Stylometric Engine";

      $("#swMatrixFilter", body).hidden = (activeSwTab === "roster");
      renderSwTab();
    };

    const renderSwTab = () => {
      const tb = $("#swTabBody", body);
      if (!swState) return;
      const qFilter = ($("#swMatrixFilter", body).value || "").trim().toLowerCase();

      if (activeSwTab === "roster") {
        const cards = (swState.agents || []).map(a => {
          const stCls = (a.status === "pass" || a.status === "warn" || a.status === "fail") ? `st-${a.status}` : "";
          return `
            <div class="swarm-agent-card ${stCls}">
              <div class="swarm-agent-hd">
                <span class="swarm-agent-ico">${esc(a.icon || "🐝")}</span>
                <div class="swarm-agent-meta">
                  <b>${esc(a.name)}</b>
                  <span class="swarm-agent-handle">${esc(a.handle || "@" + a.id)}</span>
                </div>
                ${pillHtml(a.status, `${this.fmt(a.pass_rate ?? 100, 1)}%`)}
              </div>
              <div class="swarm-agent-role">${esc(a.role || "")}</div>
              <div class="swarm-agent-finding">${esc(a.last_finding || "Ready")}</div>
              <div class="swarm-agent-kpis">
                <span><b>Checks Executed:</b> ${(a.total_checks_run || a.checks_run || 0).toLocaleString()}</span>
                <span>·</span>
                <span><b>Pass:</b> ${a.pass_projects ?? 0}</span>
                <span><b>Warn:</b> ${a.warn_projects ?? 0}</span>
                <span><b>Fail:</b> ${a.fail_projects ?? 0}</span>
                <div class="spacer"></div>
                <button class="btn sm" data-sw-jump-board="${esc(a.id)}">View Posts →</button>
              </div>
            </div>
          `;
        }).join("");

        tb.innerHTML = `
          <div class="shield-banner ok" style="margin-bottom:10px">
            🛡 <b>Legitimate Scholarly Verification &amp; Token-Shielded Integrity Only:</b> Zero synonym-spinning or detector-evasion features. All 6 agents enforce Royal Academic typography (≥ 12.0 pt Times New Roman, zero pure-black ink), cited self-explanatory equations, first-use plain-English acronym expansions, University Grants Commission (UGC) 2018 Shodhganga Level-0 &amp; e-ShodhSindhu citation hygiene, read-only Ryne stylometry, and Portable Document Format (PDF) / Office Math Markup Language (OMML) Word (.docx) / 18-Dimension PowerPoint (.pptx) sync.
          </div>
          <div class="swarm-roster-grid">${cards}</div>
        `;
        return;
      }

      if (activeSwTab === "board") {
        const allPosts = swState.board || [];
        const agentHandles = [
          { id: "all", label: `All Posts (${allPosts.length})` },
          { id: "guardian", label: "@guardian" },
          ...(swState.agents || []).map(a => ({ id: a.id, label: a.handle || ("@" + a.id) })),
        ];
        const filterChips = agentHandles.map(h =>
          `<button data-sw-bf="${esc(h.id)}" class="${boardAgentFilter === h.id ? "active" : ""}">${esc(h.label)}</button>`
        ).join("");

        const filtered = allPosts.filter(p => {
          if (boardAgentFilter !== "all" && p.agent !== boardAgentFilter) return false;
          if (qFilter) {
            const blob = `${p.handle} ${p.agent_name} ${p.project} ${p.text}`.toLowerCase();
            if (!blob.includes(qFilter)) return false;
          }
          return true;
        });

        const feedHtml = filtered.length
          ? filtered.map(p => {
              const stCls = (p.status === "pass" || p.status === "warn" || p.status === "fail") ? `st-${p.status}` : "";
              return `
                <div class="swarm-post ${stCls}">
                  <div class="swarm-post-top">
                    <span class="swarm-seq">#${p.seq}</span>
                    <span class="swarm-agent-handle">${esc(p.handle || "@" + p.agent)}</span>
                    <b style="color:var(--ink)">${esc(p.agent_name || p.agent)}</b>
                    <span class="swarm-proj-badge">${esc(p.project || "Portfolio")}</span>
                    ${pillHtml(p.status)}
                    <div class="spacer"></div>
                    <span class="hint">${esc(p.time || "")}</span>
                  </div>
                  <div class="swarm-post-body">${esc(p.text || "")}</div>
                </div>
              `;
            }).join("")
          : `<div class="pad hint">No board messages match the current filter. Click <b>🚀 Run 6-Agent Swarm Sweep Now</b> above to post fresh telemetry.</div>`;

        tb.innerHTML = `
          <div class="row" style="margin-bottom:8px;flex-wrap:wrap;gap:6px">
            <div class="chips" id="swBoardAgentChips">${filterChips}</div>
            <div class="spacer"></div>
            <span class="hint">Chronological shared agent feed (rolling ${allPosts.length}/150 messages · auto-refreshes every 5s)</span>
          </div>
          <div class="swarm-board-feed" id="swBoardFeed">${feedHtml}</div>
        `;
        const feedEl = $("#swBoardFeed", tb);
        if (feedEl) feedEl.scrollTop = feedEl.scrollHeight;
        return;
      }

      // Tab 3: 📊 40-Project Swarm Matrix
      const rows = (swState.projects_matrix || []).filter(r => {
        if (!qFilter) return true;
        return `${r.name} ${r.category} ${r.main} ${r.overall_status}`.toLowerCase().includes(qFilter);
      });

      const cellFor = (r, aid) => {
        const c = (r.agents && r.agents[aid]) || { status: "info", label: "—", detail: "" };
        return `<td title="${esc(c.detail || "")}">${pillHtml(c.status, c.label || c.status.toUpperCase())}</td>`;
      };

      const trs = rows.map((r, idx) => `
        <tr>
          <td style="text-align:center;font-weight:700">${idx + 1}</td>
          <td>
            <b>${esc(r.name)}</b>
            <div class="hint">${esc(r.category || "Doc")} · <code>${esc(r.main || "")}</code> · ${r.pages || 0} ${r.is_pptx_only ? "slides" : "pp"}</div>
          </td>
          <td style="text-align:center">${pillHtml(r.overall_status, `${this.fmt(r.score ?? 100, 0)}%`)}</td>
          ${cellFor(r, "typographer")}
          ${cellFor(r, "formula-acronym")}
          ${cellFor(r, "shodhganga-bib")}
          ${cellFor(r, "scholarly-style")}
          ${cellFor(r, "aiml-mandate")}
          ${cellFor(r, "export-sync")}
          <td style="white-space:nowrap;text-align:right">
            <button class="btn sm primary" data-sw-deep="${esc(r.name)}" title="Run deep 6-agent verification sweep on ${esc(r.name)}">Run Deep Swarm</button>
            <button class="btn sm" data-sw-open="${esc(r.name)}" title="Open project in TeXPad Studio">Open</button>
          </td>
        </tr>
      `).join("");

      tb.innerHTML = `
        <div class="swarm-matrix-wrap">
          <table class="tp4-table">
            <thead>
              <tr>
                <th style="width:38px">#</th>
                <th>Doctoral / Master of Technology (MTP) Project (${rows.length})</th>
                <th style="width:78px">Score</th>
                <th>@typographer</th>
                <th>@formula-acronym</th>
                <th>@shodhganga-bib</th>
                <th>@scholarly-style</th>
                <th>@aiml-mandate</th>
                <th>@export-sync</th>
                <th style="text-align:right">Actions</th>
              </tr>
            </thead>
            <tbody>${trs || `<tr><td colspan="10" class="pad hint">No matching projects.</td></tr>`}</tbody>
          </table>
        </div>
      `;
    };

    const loadStatus = async (silent = false) => {
      if (sweepBusy && silent) return;
      try {
        swState = await api("swarm/status");
        paintSwarmUi();
      } catch (e) {
        if (!silent) toast("Swarm status error: " + e.message, true);
      }
    };

    const triggerSweep = async ({ projectOverride = null, deep = false, autoHeal = false, syncDocx = false } = {}) => {
      if (sweepBusy) return toast("A 6-Agent Swarm sweep is already running…");
      sweepBusy = true;
      const targetProj = projectOverride !== null ? projectOverride : ($("#swScopeSel", body).value || "");
      const btnRun = $("#swBtnRunSweep", body);
      const origTxt = btnRun.textContent;
      btnRun.disabled = true;
      btnRun.textContent = syncDocx ? "⏳ Syncing .docx & Sweeping…" : "⏳ Running 6-Agent Sweep…";
      $("#swLiveTxt", body).textContent = "⚡ SWEEP RUNNING";
      try {
        if (App.proj && (!targetProj || targetProj === App.proj)) {
          await Editor.saveAll().catch(() => {});
        }
        const res = await api("swarm/run", {
          body: { project: targetProj, deep: !!deep, auto_heal: !!autoHeal, sync_docx: !!syncDocx },
        });
        swState = res;
        paintSwarmUi();
        const rep = res.report || {};
        const healedCnt = Object.keys(rep.healed_by_project || {}).length;
        const docxCnt = Object.keys(rep.synced_docx_by_project || {}).length;
        toast(
          `🐝 6-Agent ${deep ? "Deep " : ""}Swarm Sweep verified ${rep.projects_audited || 0} project(s) in ${rep.duration_sec ?? 0}s` +
          (healedCnt ? ` (${healedCnt} safely auto-healed)` : "") +
          (docxCnt ? ` (${docxCnt} .docx synced)` : "")
        );
      } catch (e) {
        toast("Swarm sweep failed: " + e.message, true);
      } finally {
        sweepBusy = false;
        btnRun.disabled = false;
        btnRun.textContent = origTxt;
        paintSwarmUi();
      }
    };

    const pushConfig = async (patch) => {
      try {
        swState = await api("swarm/config", { body: patch });
        paintSwarmUi();
      } catch (e) {
        toast("Failed to update Swarm configuration: " + e.message, true);
      }
    };

    $("#swTabs", body).addEventListener("click", e => {
      const b = e.target.closest("[data-swtab]");
      if (!b) return;
      activeSwTab = b.dataset.swtab;
      $$("#swTabs button", body).forEach(x => x.classList.toggle("active", x === b));
      paintSwarmUi();
    });

    $("#swMatrixFilter", body).addEventListener("input", () => renderSwTab());
    $("#swChkEnabled", body).onchange = e => pushConfig({ enabled: e.target.checked });
    $("#swChkAutoHeal", body).onchange = e => pushConfig({ auto_heal_safe: e.target.checked });
    $("#swIntervalSel", body).onchange = e => pushConfig({ watch_interval_sec: parseInt(e.target.value, 10) || 300 });
    $("#swBtnRefresh", body).onclick = () => { loadStatus(false); toast("Refreshed live Swarm telemetry & message board"); };
    $("#swBtnRunSweep", body).onclick = () => {
      const selProj = $("#swScopeSel", body).value || "";
      triggerSweep({ projectOverride: selProj, deep: Boolean(selProj), autoHeal: false });
    };
    $("#swBtnAutoHeal", body).onclick = () => {
      const selProj = $("#swScopeSel", body).value || "";
      triggerSweep({ projectOverride: selProj, deep: true, autoHeal: true, syncDocx: false });
    };
    $("#swBtnSyncDocx", body).onclick = () => {
      const selProj = $("#swScopeSel", body).value || "";
      triggerSweep({ projectOverride: selProj, deep: true, autoHeal: false, syncDocx: true });
    };

    $("#swTabBody", body).addEventListener("click", e => {
      const bf = e.target.closest("[data-sw-bf]");
      if (bf) {
        boardAgentFilter = bf.dataset.swBf || "all";
        renderSwTab();
        return;
      }
      const jb = e.target.closest("[data-sw-jump-board]");
      if (jb) {
        boardAgentFilter = jb.dataset.swJumpBoard || "all";
        activeSwTab = "board";
        $$("#swTabs button", body).forEach(x => x.classList.toggle("active", x.dataset.swtab === "board"));
        paintSwarmUi();
        return;
      }
      const deepBtn = e.target.closest("[data-sw-deep]");
      if (deepBtn) {
        const pn = deepBtn.dataset.swDeep;
        $("#swScopeSel", body).value = pn;
        triggerSweep({ projectOverride: pn, deep: true, autoHeal: false });
        return;
      }
      const openBtn = e.target.closest("[data-sw-open]");
      if (openBtn) {
        const pn = openBtn.dataset.swOpen;
        Modal.close();
        location.hash = "#/p/" + encodeURIComponent(pn);
      }
    });

    const stopPolling = () => {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    };

    Modal.open({
      title: "🐝 TeXPad v4.0 Autonomous 24×7 Multi-Agent Swarm Guardian & Shared Message Board",
      wide: true,
      body,
      onClose: stopPolling,
      buttons: [{ label: "Close", primary: true }],
    });

    await loadStatus(false);
    pollTimer = setInterval(() => {
      if ($("#modal").hidden || !document.body.contains(body)) {
        stopPolling();
        return;
      }
      loadStatus(true);
    }, 5000);
  },

  async openGrammarlyModal(initialText = "") {
    let projs = [];
    try {
      projs = (await api("projects")).filter(
        p => !p.name.startsWith("TeXPad-all-projects") && (p.category || "").toLowerCase() !== "workspace" && (p.texCount || 0) > 0
      );
    } catch {
      projs = (Home.list || []).filter(p => (p.texCount || 0) > 0);
    }

    let seedText = initialText || "";
    let sourceMeta = { project: App.proj || "", path: Editor.current || "", mode: "buffer" };
    if (!seedText && Editor.cm) {
      const sel = Editor.cm.getSelection();
      if (sel && sel.trim().length > 0) {
        seedText = sel;
        sourceMeta = { project: App.proj || "", path: Editor.current || "", mode: "selection" };
      } else {
        seedText = Editor.cm.getValue() || "";
        sourceMeta = { project: App.proj || "", path: Editor.current || "", mode: "editor" };
      }
    }

    const projOpts = projs.map(p =>
      `<option value="${esc(p.name)}" ${p.name === App.proj ? "selected" : ""}>[${esc(p.category || "Doc")}] ${esc(p.name)}</option>`
    ).join("");

    const body = document.createElement("div");
    body.style.display = "flex";
    body.style.flexDirection = "column";
    body.style.gap = "9px";
    body.innerHTML = `
      <div class="swarm-ctrl-bar">
        <button class="btn sm" id="gmBtnLoadEditor" title="Load active CodeMirror selection or open file">📄 Load Active Editor / Selection</button>
        <select id="gmProjSel" class="input" style="width:auto;min-width:225px;max-width:300px;font-weight:600" title="Load merged LaTeX manuscript from any of the 40 workspace projects">
          <option value="">📂 Load Any Workspace Project…</option>
          ${projOpts}
        </select>
        <label class="btn sm" title="Upload a LaTeX (.tex), Microsoft Word (.docx), Portable Document Format (.pdf), or plain-text (.txt) file">
          ⇪ Upload .tex / .docx / .pdf / .txt
          <input type="file" id="gmFileUpload" accept=".tex,.docx,.txt,.md,.pdf" hidden>
        </label>
        <div class="spacer"></div>
        <label class="hint" style="font-weight:600">Audience:
          <select id="gmGoalAudience" class="sm-select">
            <option value="academic" selected>Academic &amp; Peer-Review</option>
            <option value="executive">Executive &amp; Policy</option>
            <option value="general">General Scientific</option>
          </select>
        </label>
        <label class="hint" style="font-weight:600">Formality:
          <select id="gmGoalFormality" class="sm-select">
            <option value="formal" selected>Formal Scholarly</option>
            <option value="neutral">Neutral Technical</option>
          </select>
        </label>
        <label class="hint" style="font-weight:600">Domain:
          <select id="gmGoalDomain" class="sm-select">
            <option value="scientific" selected>Scientific &amp; Computational</option>
            <option value="biomedical">Biomedical &amp; Archival</option>
            <option value="engineering">Engineering &amp; Systems</option>
          </select>
        </label>
      </div>

      <div class="gm-gauges-6">
        <div class="gm-gauge p-overall">
          <small>Overall Writing Score (0–100)</small>
          <b id="gmVOverall">—</b>
          <span id="gmSOverall">Weighted 4-pillar composite</span>
        </div>
        <div class="gm-gauge p-corr">
          <small>🔴 Correctness</small>
          <b id="gmVCorr">—</b>
          <span id="gmSCorr">Grammar, agreement &amp; hyphens</span>
        </div>
        <div class="gm-gauge p-clar">
          <small>🔵 Clarity</small>
          <b id="gmVClar">—</b>
          <span id="gmSClar">Concision, pleonasms &amp; ≤34w</span>
        </div>
        <div class="gm-gauge p-eng">
          <small>🟢 Engagement</small>
          <b id="gmVEng">—</b>
          <span id="gmSEng">Lexical variety &amp; echoes</span>
        </div>
        <div class="gm-gauge p-deliv">
          <small>🟣 Delivery &amp; Tone</small>
          <b id="gmVDeliv">—</b>
          <span id="gmSDeliv">Formal scholarly register</span>
        </div>
        <div class="gm-gauge p-ai">
          <small>🤖 AI &amp; Authorship Origin</small>
          <b id="gmVAi">—</b>
          <span id="gmSAi">Human % · Assisted % · AI-Patterned %</span>
        </div>
      </div>

      <div class="gm-toolbar">
        <button class="btn primary sm" id="gmBtnScan">🔍 Scan Writing &amp; AI Origin</button>
        <button class="btn sm" id="gmBtnFixVoice" style="border-color:#0d7468;color:#0d7468;font-weight:700" title="Fixes objective typos, agreement, punctuation, LaTeX ties, and first-use acronyms WITHOUT smoothing sentence cadence or flattening natural burstiness">🪶 Fix Mechanics Only (Preserve Voice)</button>
        <button class="btn primary sm" id="gmBtnFixAll" title="Applies all 4 pillars including concision &amp; clause restructuring">✨ Fix All 4 Pillars (Token-Shielded)</button>
        <button class="btn sm" data-gm-fix-pil="correctness">🔴 Fix Correctness</button>
        <button class="btn sm" data-gm-fix-pil="clarity">🔵 Fix Clarity</button>
        <button class="btn sm" data-gm-fix-pil="engagement">🟢 Fix Engagement</button>
        <button class="btn sm" data-gm-fix-pil="delivery">🟣 Fix Delivery</button>
        <div class="spacer"></div>
        <button class="btn sm" id="gmBtnApplyEditor" title="Write refined buffer back to the active CodeMirror selection or document">📝 Apply to Active Editor</button>
        <button class="btn sm" id="gmBtnDownloadDocx" title="Export the active buffer directly to a formatted Royal Academic Word (.docx) document">📝 Download Word (.docx)</button>
        <button class="btn sm" id="gmBtnPrintReport" title="Open printable Royal Academic Grammarly &amp; Authorship Provenance report">🖨 Printable Grammarly &amp; Authorship Report</button>
      </div>

      <div class="row" style="flex-wrap:wrap;gap:6px">
        <div class="chips" id="gmFilterTabs">
          <button data-gmtab="all" class="active">All Suggestions <b id="gmCntAll">0</b></button>
          <button data-gmtab="correctness">🔴 Correctness <b id="gmCntCorr">0</b></button>
          <button data-gmtab="clarity">🔵 Clarity <b id="gmCntClar">0</b></button>
          <button data-gmtab="engagement">🟢 Engagement <b id="gmCntEng">0</b></button>
          <button data-gmtab="delivery">🟣 Delivery &amp; Tone <b id="gmCntDeliv">0</b></button>
          <button data-gmtab="detector">🤖 AI Detector &amp; Paragraph Heatmap</button>
        </div>
        <div class="spacer"></div>
        <span class="hint" id="gmMetaStrip">🔒 Dual Token Shield active: <code>\\cite</code>, <code>\\ref</code>, <code>$math$</code>, LaTeX commands &amp; numbers 100% protected.</span>
      </div>

      <div class="gm-workspace">
        <div class="gm-editor-col">
          <div class="row">
            <b style="font-size:12.5px;color:var(--ink-2)" id="gmSrcLabel">Active Inspection Buffer</b>
            <div class="spacer"></div>
            <span class="hint" id="gmWordStats">0 words · 0 sentences</span>
          </div>
          <textarea id="gmInputArea" class="gm-textarea" spellcheck="false" placeholder="Paste LaTeX or scholarly prose here, load the active editor file, or select any of the 40 doctoral projects above…"></textarea>
        </div>
        <div class="gm-panel-col" id="gmCardsPane">
          <div class="pad hint">Select a project or paste LaTeX/prose on the left, then click <b>🔍 Scan Writing &amp; AI Origin</b>.</div>
        </div>
      </div>
    `;

    const ta = $("#gmInputArea", body);
    ta.value = seedText;

    let lastGmRes = null;
    let activeGmTab = "all";
    const dismissedIds = new Set();

    const getGoals = () => ({
      audience: $("#gmGoalAudience", body).value || "academic",
      formality: $("#gmGoalFormality", body).value || "formal",
      domain: $("#gmGoalDomain", body).value || "scientific",
    });

    const updateSrcLabel = () => {
      const lbl = sourceMeta.project
        ? `${sourceMeta.project}${sourceMeta.path ? " / " + sourceMeta.path : ""} (${sourceMeta.mode})`
        : "Standalone Scholarly Buffer";
      $("#gmSrcLabel", body).textContent = lbl;
    };
    updateSrcLabel();

    const paintGmGauges = () => {
      if (!lastGmRes) return;
      const r = lastGmRes;
      const pls = r.pillars || {};
      const pc = pls.correctness || {};
      const pcl = pls.clarity || {};
      const pe = pls.engagement || {};
      const pd = pls.delivery || {};
      const aid = r.ai_detector || {};

      $("#gmVOverall", body).textContent = `${r.overall_score ?? 100} / 100`;
      $("#gmSOverall", body).textContent = r.grade_label || "Publication-Ready";

      $("#gmVCorr", body).textContent = `${pc.score ?? 100}%`;
      $("#gmSCorr", body).textContent = `${pc.count ?? 0} issue(s) · ${pc.auto_fixable ?? 0} auto-fix`;

      $("#gmVClar", body).textContent = `${pcl.score ?? 100}%`;
      $("#gmSClar", body).textContent = `${pcl.count ?? 0} issue(s) · ${pcl.auto_fixable ?? 0} auto-fix`;

      $("#gmVEng", body).textContent = `${pe.score ?? 100}%`;
      $("#gmSEng", body).textContent = `${pe.count ?? 0} note(s) · ${pe.auto_fixable ?? 0} auto-fix`;

      $("#gmVDeliv", body).textContent = `${pd.score ?? 100}%`;
      $("#gmSDeliv", body).textContent = `${pd.count ?? 0} note(s) · ${pd.auto_fixable ?? 0} auto-fix`;

      const hPct = this.fmt(aid.human_crafted_pct ?? 100, 0);
      const aPct = this.fmt(aid.ai_assisted_pct ?? 0, 0);
      const pPct = this.fmt(aid.ai_patterned_pct ?? 0, 0);
      $("#gmVAi", body).textContent = `${hPct}% Human`;
      $("#gmSAi", body).textContent = `${hPct}% Human · ${aPct}% Assisted · ${pPct}% AI-Patterned`;

      const activeCards = (r.cards || []).filter(c => !dismissedIds.has(c.id));
      $("#gmCntAll", body).textContent = activeCards.length;
      $("#gmCntCorr", body).textContent = activeCards.filter(c => c.pillar === "correctness").length;
      $("#gmCntClar", body).textContent = activeCards.filter(c => c.pillar === "clarity").length;
      $("#gmCntEng", body).textContent = activeCards.filter(c => c.pillar === "engagement").length;
      $("#gmCntDeliv", body).textContent = activeCards.filter(c => c.pillar === "delivery").length;

      const rd = r.readability || {};
      const fk = rd.fkgl ?? rd.fk_grade_level ?? 0;
      $("#gmWordStats", body).textContent =
        `${(r.word_count || 0).toLocaleString()} words · ${r.sentence_count || 0} sentences · Read ${this.fmt(r.reading_time_min || 0, 1)} min · Flesch–Kincaid Grade Level (FKGL) ${this.fmt(fk, 1)}`;
    };

    const renderGmPane = () => {
      const pane = $("#gmCardsPane", body);
      if (!lastGmRes) {
        pane.innerHTML = `<div class="pad hint">Click <b>🔍 Scan Writing &amp; AI Origin</b> above to evaluate all 4 pillars and paragraph-level authorship origin.</div>`;
        return;
      }

      if (activeGmTab === "detector") {
        const aid = lastGmRes.ai_detector || {};
        const sf = lastGmRes.score_formula || {};
        const prov = aid.authorship_provenance || {};
        const act = prov.activity || {};
        const lenses = Array.isArray(aid.evaluation_lenses) ? aid.evaluation_lenses : [];
        const rm = aid.ryne_metrics || {};
        const hPct = Math.max(0, Math.min(100, Number(aid.human_crafted_pct ?? 100)));
        const asPct = Math.max(0, Math.min(100, Number(aid.ai_assisted_pct ?? 0)));
        const ptPct = Math.max(0, Math.min(100, Number(aid.ai_patterned_pct ?? 0)));
        const ci = Array.isArray(aid.ci_90) && aid.ci_90.length === 2
          ? `[${this.fmt(aid.ci_90[0], 1)}%, ${this.fmt(aid.ci_90[1], 1)}%]`
          : "—";

        const actHtml = act.recorded
          ? `<div style="margin-top:4px;font-size:12px;color:#0D7468"><b>⌨ Live Keystroke &amp; Source Ledger:</b> Human-Typed <b>${this.fmt(act.typed_pct ?? 0, 1)}%</b> (${(act.typed_chars || 0).toLocaleString()} chars) · Pasted <b>${this.fmt(act.pasted_pct ?? 0, 1)}%</b> (${(act.pasted_chars || 0).toLocaleString()} chars) · Tool-Assisted <b>${this.fmt(act.tool_pct ?? 0, 1)}%</b> (${(act.tool_chars || 0).toLocaleString()} chars) · Active Authoring: <b>${this.fmt(act.active_minutes ?? 0, 1)} min</b> (${act.sessions || 1} session${(act.sessions || 1) === 1 ? "" : "s"})</div>`
          : `<div style="margin-top:4px;font-size:12px;color:var(--muted)"><b>⌨ Live Keystroke &amp; Source Ledger:</b> Ready — typing, pasting, and tool edits in the CodeMirror editor are logged automatically to <code>.texpad/authorship.json</code>.</div>`;

        const lensesHtml = lenses.length ? `
          <div class="studio-sec-hdr" style="margin-top:8px">5-Paradigm External Evaluation Lenses &amp; Institutional Caveats Matrix</div>
          <div class="tp4-table-wrap" style="margin-bottom:8px">
            <table class="tp4-table">
              <thead>
                <tr>
                  <th style="width:118px">Evaluator</th>
                  <th>Primary Role &amp; How It Evaluates Text</th>
                  <th>Live Document Telemetry</th>
                  <th>Key Institutional Caveats / Limitations</th>
                </tr>
              </thead>
              <tbody>
                ${lenses.map(l => `
                  <tr>
                    <td><b>${esc(l.tool || "")}</b></td>
                    <td><div><b>${esc(l.primary_role || "")}</b></div><div style="margin-top:2px;color:var(--ink-2)">${esc(l.how_it_evaluates || "")}</div></td>
                    <td style="font-size:12px;line-height:1.45">${esc(l.live_telemetry || "")}</td>
                    <td>${esc(l.key_caveats || "")}</td>
                  </tr>
                `).join("")}
              </tbody>
            </table>
          </div>
        ` : "";

        const paraCards = (aid.paragraphs || []).map(p => {
          const cls = p.classification || "human_crafted";
          const pillSt = cls === "human_crafted" ? "pass" : (cls === "ai_assisted" ? "warn" : "fail");
          const sigs = (p.signals || []).map(s => `<span class="gm-sig-chip">${esc(s)}</span>`).join("");
          return `
            <div class="gm-heat-card cls-${esc(cls)}">
              <div class="gm-card-top">
                <b>Lines ${p.start_line || 1}–${p.end_line || p.start_line || 1}</b>
                <span class="hint">(${p.word_count || 0} words)</span>
                <span class="swarm-status-pill ${pillSt}">${esc(p.classification_label || cls)} · ${this.fmt(p.ai_probability_pct ?? 0, 1)}%</span>
              </div>
              <div style="font-size:12.5px;color:var(--ink)">${esc(p.preview || "")}</div>
              ${sigs ? `<div>${sigs}</div>` : ""}
            </div>
          `;
        }).join("");

        pane.innerHTML = `
          <div class="tp4-card" style="margin-bottom:4px">
            <div class="tp4-card-hd">
              <span class="tp4-card-ico">🤖</span>
              <div>
                <b>Read-Only Stylometric &amp; Authorship Origin Breakdown — ${esc(aid.verdict_label || "Evaluated")}</b>
                <small>${esc(aid.disclaimer || "Read-only stylometric diagnostic aligned with Committee on Publication Ethics (COPE) & Turnitin guidance; never used as standalone proof.")}</small>
              </div>
            </div>
            <div class="gm-origin-bar" style="margin-bottom:6px">
              <div class="gm-origin-seg human" style="width:${hPct}%" title="Human-Crafted Prose: ${this.fmt(hPct, 1)}%"></div>
              <div class="gm-origin-seg assisted" style="width:${asPct}%" title="AI-Assisted / Formulaic Academic Prose: ${this.fmt(asPct, 1)}%"></div>
              <div class="gm-origin-seg patterned" style="width:${ptPct}%" title="High AI-Patterned Cadence: ${this.fmt(ptPct, 1)}%"></div>
            </div>
            <div class="row" style="flex-wrap:wrap;gap:8px;font-size:12.5px;margin-bottom:8px">
              <span class="swarm-status-pill pass">Human-Crafted: ${this.fmt(hPct, 1)}%</span>
              <span class="swarm-status-pill warn">Assisted / Formulaic: ${this.fmt(asPct, 1)}%</span>
              <span class="swarm-status-pill fail">AI-Patterned: ${this.fmt(ptPct, 1)}%</span>
              <span class="tp4-chip">Calibrated Estimate: ${this.fmt(aid.calibrated_ai_pct ?? 0, 1)}% (90% Confidence Interval ${esc(ci)})</span>
            </div>
            <div class="tp4-auth">
              <div class="tp4-auth-top">
                <b>📜 TeXPad Revision-History &amp; Authorship Provenance:</b>
                <span>${esc(prov.provenance_label || "Local Buffer")}</span>
              </div>
              <div class="tp4-auth-sub">
                Recorded Snapshots: <b>${prov.snapshot_count ?? 0}</b> · Editing Span: <b>${this.fmt(prov.timespan_minutes ?? 0, 1)} min</b> · Cross-Section Voice Consistency: <b>${this.fmt(prov.voice_consistency_pct ?? 100, 1)}%</b> · Sentence-Length Coefficient of Variation: <b>${this.fmt(rm.burstiness_cv ?? 0, 3)}</b> · Moving-Average Type–Token Ratio (MATTR-100): <b>${this.fmt(rm.mattr_100 ?? 0, 3)}</b>
              </div>
              ${actHtml}
            </div>
            ${lensesHtml}
            <details class="tp4-formulas" open>
              <summary>∑ Closed-Form Scoring &amp; Stylometric Equations, Symbol Definitions, Worked Example &amp; Primary Literature Citations</summary>
              <div style="font-size:12.5px;line-height:1.5;color:var(--ink)">
                <div><b>1. Closed-Form Equation:</b> <code>${esc(sf.equation || "S_overall = round(0.35 * S_corr + 0.30 * S_clar + 0.18 * S_eng + 0.17 * S_deliv), where S_p = max(0, round(100 * exp(-lambda_p * D_p)))")}</code>; Goh–Barabási Burstiness <code>B = (sigma_L - mu_L) / (sigma_L + mu_L)</code>; Calibrated Windowed Logistic Probability <code>p = 1 / (1 + exp(-(b_0 + sum_j w_j z_j)))</code>.</div>
                <div style="margin-top:4px"><b>2. Plain-English Symbol Definitions:</b> ${esc(sf.definitions || "where S_corr, S_clar, S_eng, and S_deliv denote the 0–100 pillar scores for Correctness, Clarity, Engagement, and Delivery; D_p denotes severity-weighted issue density per 100 prose words W; mu_L and sigma_L denote the mean and standard deviation of sentence lengths in words; and z_j, w_j, b_0 denote standardized stylometric features, Platt-calibrated logistic weights, and model intercept.")}</div>
                <div style="margin-top:4px"><b>3. Concrete Worked Operational Example:</b> ${esc(sf.worked_example || "For W = 500 prose words with 1 correctness error (S_corr = 96), 0 clarity issues (S_clar = 100), 1 engagement note (S_eng = 98), and 0 delivery issues (S_deliv = 100), S_overall = round(0.35*96 + 0.30*100 + 0.18*98 + 0.17*100) = 98.")}</div>
                <div style="margin-top:4px"><b>4. Primary Literature Citations:</b> ${esc(sf.citation || "Kincaid et al. (1975), Naval Technical Training Command Report 8-75; Goh & Barabási (2008), Europhysics Letters 81(4), 48002; Covington & McFall (2010), Journal of Quantitative Linguistics 17(2), 94–100; Williams & Bizup (2017), Style: Lessons in Clarity and Grace (12th ed., Pearson); Cox (1958), Journal of the Royal Statistical Society B 20(2), 215–242.")}</div>
              </div>
            </details>
          </div>
          <div class="studio-sec-hdr">Paragraph-by-Paragraph Origin Heatmap (${(aid.paragraphs || []).length} Prose Paragraphs Analyzed)</div>
          ${paraCards || `<div class="pad hint">At least one prose paragraph of ≥ 20 words is required to render the paragraph heatmap.</div>`}
        `;
        return;
      }

      const cards = (lastGmRes.cards || []).filter(c => {
        if (dismissedIds.has(c.id)) return false;
        if (activeGmTab !== "all" && c.pillar !== activeGmTab) return false;
        return true;
      });

      if (!cards.length) {
        pane.innerHTML = `<div class="studio-ok">✓ <b>Zero open issues in this pillar view!</b> Switch to <b>🤖 AI Detector &amp; Paragraph Heatmap</b> above to inspect paragraph-by-paragraph stylometric &amp; revision-history provenance.</div>`;
        return;
      }

      const pIcon = { correctness: "🔴 Correctness", clarity: "🔵 Clarity", engagement: "🟢 Engagement", delivery: "🟣 Delivery & Tone" };
      pane.innerHTML = cards.slice(0, 160).map(c => {
        const hasFix = Boolean(c.after && String(c.after).trim().length > 0 && c.after !== c.before);
        return `
          <div class="gm-card pil-${esc(c.pillar || "clarity")}">
            <div class="gm-card-top">
              <span class="swarm-seq">L${c.line || 1}</span>
              <span class="tp4-chip">${esc(pIcon[c.pillar] || c.pillar)}</span>
              <b style="color:var(--ink)">${esc(c.category_label || c.category || "Suggestion")}</b>
              <div class="spacer"></div>
              ${hasFix ? `<button class="btn primary sm" data-gm-accept="${esc(c.id)}">✓ Accept</button>` : `<span class="tp4-chip">Advisory</span>`}
              <button class="btn sm" data-gm-dismiss="${esc(c.id)}">Dismiss</button>
            </div>
            <div class="gm-diff-row">
              <span class="gm-del">${esc(c.before || "")}</span>
              ${hasFix ? `<span>→</span><span class="gm-ins">${esc(c.after)}</span>` : ""}
            </div>
            <div class="gm-reason">${esc(c.reason || "")}</div>
          </div>
        `;
      }).join("");
    };

    const runScan = async () => {
      const txt = ta.value || "";
      if (!txt.trim()) {
        $("#gmCardsPane", body).innerHTML = `<div class="pad hint">Paste LaTeX/prose or load a manuscript above first.</div>`;
        return;
      }
      $("#gmCardsPane", body).innerHTML = `<div class="pad hint">⏳ Running 4-Pillar Grammarly-Pro Inspector + Read-Only Paragraph AI/Authorship Origin Detector…</div>`;
      try {
        if (Editor && Editor.flushAuthorshipActivity) {
          await Editor.flushAuthorshipActivity(false).catch(() => {});
        }
        lastGmRes = await api("grammarly/check", {
          body: {
            text: txt,
            project: sourceMeta.project || "",
            path: sourceMeta.path || "",
            goals: getGoals(),
          },
        });
        paintGmGauges();
        renderGmPane();
      } catch (e) {
        $("#gmCardsPane", body).innerHTML = `<div class="pad" style="color:var(--err)">Grammarly scan error: ${esc(e.message)}</div>`;
      }
    };

    const runFix = async (pillar = "all", cardIds = null) => {
      const txt = ta.value || "";
      if (!txt.trim()) return toast("Buffer is empty.");
      try {
        const res = await api("grammarly/correct", {
          body: { text: txt, pillar, card_ids: cardIds, goals: getGoals() },
        });
        if (res.changed && res.integrity && res.integrity.ok) {
          ta.value = res.corrected_tex;
          const cg = res.cadence_guard || {};
          const modeTag = pillar === "voice_preserving" ? "Voice-Preserving Mechanics" : `${pillar}`;
          if (cg.oversmoothed_warning && cg.advisory) {
            $("#gmMetaStrip", body).textContent = `⚠ ${cg.advisory}`;
            toast(`✨ Applied ${res.applied_count || 1} edit(s) (${modeTag}) — Note: sentence cadence narrowed (${cg.before_cv_l} → ${cg.after_cv_l}).`);
          } else {
            $("#gmMetaStrip", body).innerHTML = `🔒 Dual Token Shield verified · ${esc(cg.advisory || "Natural sentence cadence preserved.")}`;
            toast(`✨ Applied ${res.applied_count || 1} token-shielded edit(s) [${modeTag}] (${res.before_score ?? "—"} → ${res.after_score ?? "—"} / 100)`);
          }
          await runScan();
        } else {
          toast(pillar === "voice_preserving"
            ? "✓ Zero objective mechanical/acronym errors found — author voice 100% untouched!"
            : "No automatic replacements needed (remaining items are author-judgement advisories).");
        }
      } catch (e) {
        toast("Correction failed: " + e.message, true);
      }
    };

    const openPrintableReport = () => {
      if (!lastGmRes) return toast("Run a scan first to generate the printable report.");
      const r = lastGmRes;
      const pls = r.pillars || {};
      const aid = r.ai_detector || {};
      const sf = r.score_formula || {};
      const prov = aid.authorship_provenance || {};
      const act = prov.activity || {};
      const lenses = Array.isArray(aid.evaluation_lenses) ? aid.evaluation_lenses : [];
      const lensRows = lenses.map(l =>
        `<tr><td><b>${esc(l.tool || "")}</b></td><td><b>${esc(l.primary_role || "")}</b><br>${esc(l.how_it_evaluates || "")}</td><td>${esc(l.live_telemetry || "")}</td><td>${esc(l.key_caveats || "")}</td></tr>`
      ).join("");
      const paraRows = (aid.paragraphs || []).map((p, i) =>
        `<tr><td>${i + 1}</td><td>L${p.start_line}–L${p.end_line}</td><td>${p.word_count}</td><td><b>${esc(p.classification_label || p.classification)}</b> (${this.fmt(p.ai_probability_pct ?? 0, 1)}%)</td><td>${esc((p.signals || []).join("; "))}</td><td>${esc(p.preview || "")}</td></tr>`
      ).join("");
      const actSummary = act.recorded
        ? `Human-Typed: ${this.fmt(act.typed_pct ?? 0, 1)}% (${act.typed_chars || 0} chars) · Pasted: ${this.fmt(act.pasted_pct ?? 0, 1)}% (${act.pasted_chars || 0} chars) · Tool-Assisted: ${this.fmt(act.tool_pct ?? 0, 1)}% (${act.tool_chars || 0} chars) · Active Time: ${this.fmt(act.active_minutes ?? 0, 1)} min`
        : "No interactive keystroke delta recorded in current session; see revision snapshots.";
      const win = window.open("", "_blank");
      if (!win) return toast("Pop-up blocked — allow pop-ups to print report.", true);
      win.document.write(`<!doctype html><html><head><meta charset="utf-8"><title>TeXPad Grammarly &amp; Authorship Report</title>
        <style>
          body { font: 14pt/1.85 "Times New Roman", Times, serif; color: #183153; background: #ffffff; max-width: 960px; margin: 28px auto; padding: 0 20px; }
          h1, h2, h3 { color: #1B365D; margin: 16px 0 8px; }
          h1 { font-size: 20pt; border-bottom: 2px solid #1B365D; padding-bottom: 6px; }
          h2 { font-size: 15pt; }
          table { width: 100%; border-collapse: collapse; margin: 12px 0; font-size: 12pt; line-height: 1.45; }
          th, td { border: 1px solid #1B365D; padding: 6px 8px; text-align: left; vertical-align: top; color: #183153; }
          thead th { background: #ECF7F5; color: #1B365D; border-bottom: 3px double #1B365D; }
          .box { border: 1px solid #1B365D; padding: 10px 14px; margin: 12px 0; background: #F2F6FC; font-size: 12pt; line-height: 1.55; }
        </style></head><body>
        <h1>TeXPad v4.2 Grammarly-Pro 4-Pillar Writing &amp; Authorship Provenance Certificate</h1>
        <p><b>Document Scope:</b> ${esc($("#gmSrcLabel", body).textContent)} &nbsp;|&nbsp; <b>Words:</b> ${r.word_count || 0} &nbsp;|&nbsp; <b>Overall Score:</b> <b>${r.overall_score ?? 100} / 100</b> (${esc(r.grade_label || "")})</p>
        <table>
          <thead><tr><th>Writing &amp; Origin Dimension</th><th>Score / Telemetry</th><th>Summary</th></tr></thead>
          <tbody>
            <tr><td><b>Correctness</b></td><td>${(pls.correctness || {}).score ?? 100} / 100</td><td>${esc((pls.correctness || {}).summary || "")}</td></tr>
            <tr><td><b>Clarity</b></td><td>${(pls.clarity || {}).score ?? 100} / 100</td><td>${esc((pls.clarity || {}).summary || "")}</td></tr>
            <tr><td><b>Engagement</b></td><td>${(pls.engagement || {}).score ?? 100} / 100</td><td>${esc((pls.engagement || {}).summary || "")}</td></tr>
            <tr><td><b>Delivery &amp; Academic Tone</b></td><td>${(pls.delivery || {}).score ?? 100} / 100</td><td>${esc((pls.delivery || {}).summary || "")}</td></tr>
            <tr><td><b>Read-Only Authorship &amp; AI Origin</b></td><td>${this.fmt(aid.human_crafted_pct ?? 100, 1)}% Human · ${this.fmt(aid.ai_assisted_pct ?? 0, 1)}% Assisted · ${this.fmt(aid.ai_patterned_pct ?? 0, 1)}% AI-Patterned</td><td>Snapshots: ${prov.snapshot_count ?? 0} · Voice Consistency: ${this.fmt(prov.voice_consistency_pct ?? 100, 1)}% (${esc(prov.provenance_label || "")})</td></tr>
            <tr><td><b>Live Keystroke &amp; Source Ledger</b></td><td>${act.recorded ? `${this.fmt(act.typed_pct ?? 0, 1)}% Human-Typed` : "Snapshot-Backed"}</td><td>${esc(actSummary)}</td></tr>
          </tbody>
        </table>
        ${lensRows ? `
        <h2>5-Paradigm External Evaluation Lenses &amp; Institutional Caveats</h2>
        <table>
          <thead><tr><th>Evaluator</th><th>Primary Role &amp; Evaluation Method</th><th>Live Document Telemetry</th><th>Key Caveats / Limitations</th></tr></thead>
          <tbody>${lensRows}</tbody>
        </table>` : ""}
        <div class="box">
          <b>Closed-Form Mathematical Formulation &amp; Primary Citations:</b><br>
          <b>Formula:</b> ${esc(sf.equation || "")}<br>
          <b>Symbol Definitions:</b> ${esc(sf.definitions || "")}<br>
          <b>Worked Example:</b> ${esc(sf.worked_example || "")}<br>
          <b>References:</b> ${esc(sf.citation || "")}
        </div>
        <h2>Paragraph-by-Paragraph Stylometric Heatmap</h2>
        <table>
          <thead><tr><th>#</th><th>Lines</th><th>Words</th><th>Classification</th><th>Observable Linguistic Signals</th><th>Excerpt</th></tr></thead>
          <tbody>${paraRows || "<tr><td colspan='6'>No multi-sentence prose paragraphs analyzed.</td></tr>"}</tbody>
        </table>
        <script>window.onload = function(){ setTimeout(function(){ window.print(); }, 250); };<\/script>
        </body></html>`);
      win.document.close();
    };

    $("#gmBtnLoadEditor", body).onclick = () => {
      if (!Editor.cm) return toast("Open a project file in the editor first, or choose a workspace project from the dropdown.");
      const sel = Editor.cm.getSelection();
      if (sel && sel.trim()) {
        ta.value = sel;
        sourceMeta = { project: App.proj || "", path: Editor.current || "", mode: "selection" };
      } else {
        ta.value = Editor.cm.getValue() || "";
        sourceMeta = { project: App.proj || "", path: Editor.current || "", mode: "editor" };
      }
      dismissedIds.clear();
      updateSrcLabel();
      runScan();
    };

    $("#gmProjSel", body).onchange = async e => {
      const pName = e.target.value;
      if (!pName) return;
      toast(`Loading merged manuscript from ${pName}…`);
      try {
        const res = await api(`p/${encodeURIComponent(pName)}/merged-tex`);
        ta.value = res.content || "";
        sourceMeta = { project: pName, path: res.target || "", mode: "merged-project" };
        dismissedIds.clear();
        updateSrcLabel();
        runScan();
      } catch (err) {
        toast("Could not load project: " + err.message, true);
      }
    };

    $("#gmFileUpload", body).onchange = async e => {
      const f = e.target.files && e.target.files[0];
      if (!f) return;
      try {
        ta.value = await this.extractUploadedDocFile(f);
        sourceMeta = { project: "", path: f.name, mode: "upload" };
        dismissedIds.clear();
        e.target.value = "";
        updateSrcLabel();
        runScan();
      } catch (err) {
        e.target.value = "";
        toast(err.message || "Could not extract text from uploaded file", true);
      }
    };

    ["#gmGoalAudience", "#gmGoalFormality", "#gmGoalDomain"].forEach(sel => {
      $(sel, body).onchange = () => { if ((ta.value || "").trim()) runScan(); };
    });

    $("#gmBtnScan", body).onclick = () => runScan();
    $("#gmBtnFixVoice", body).onclick = () => runFix("voice_preserving", null);
    $("#gmBtnFixAll", body).onclick = () => runFix("all", null);
    $$("[data-gm-fix-pil]", body).forEach(b => {
      b.onclick = () => runFix(b.dataset.gmFixPil, null);
    });

    $("#gmBtnApplyEditor", body).onclick = async () => {
      if (!Editor.cm || !App.proj) {
        return toast("Open a manuscript file in the IDE editor first to apply changes directly.");
      }
      if (sourceMeta.project && sourceMeta.project !== App.proj) {
        return toast(`Buffer belongs to "${sourceMeta.project}" (currently open: "${App.proj}"). Open that project first.`, true);
      }
      if (sourceMeta.mode === "merged-project") {
        return toast("Buffer holds a multi-file merged bundle — load a single editor file ('📄 Load Active Editor') to write back safely.", true);
      }
      if (sourceMeta.mode === "selection") {
        Editor.cm.replaceSelection(ta.value, "around", "+ai");
      } else {
        await Editor.setContent(Editor.current, ta.value, true);
      }
      await Editor.saveAll().catch(() => {});
      toast("Applied refined text to active editor & logged authorship snapshot!");
    };

    $("#gmBtnDownloadDocx", body).onclick = () => {
      const docLbl = (sourceMeta && (sourceMeta.path || sourceMeta.project)) || "Grammarly_Refined_Document";
      this.downloadTextAsDocx(ta.value, docLbl, false);
    };

    $("#gmBtnPrintReport", body).onclick = () => openPrintableReport();

    $("#gmFilterTabs", body).addEventListener("click", e => {
      const b = e.target.closest("[data-gmtab]");
      if (!b) return;
      activeGmTab = b.dataset.gmtab;
      $$("#gmFilterTabs button", body).forEach(x => x.classList.toggle("active", x === b));
      renderGmPane();
    });

    $("#gmCardsPane", body).addEventListener("click", e => {
      const acc = e.target.closest("[data-gm-accept]");
      if (acc) {
        runFix("all", [acc.dataset.gmAccept]);
        return;
      }
      const dis = e.target.closest("[data-gm-dismiss]");
      if (dis) {
        dismissedIds.add(dis.dataset.gmDismiss);
        paintGmGauges();
        renderGmPane();
      }
    });

    Modal.open({
      title: "✨ TeXPad v4.2 Grammarly-Pro 4-Pillar Writing Inspector, Voice-Preserving Corrector & Authorship Studio",
      wide: true,
      body,
      buttons: [{ label: "Close", primary: true }],
    });

    if ((ta.value || "").trim()) {
      runScan();
    } else if (projs.length) {
      const defProj = App.proj || projs[0].name;
      $("#gmProjSel", body).value = defProj;
      try {
        const res = await api(`p/${encodeURIComponent(defProj)}/merged-tex`);
        ta.value = res.content || "";
        sourceMeta = { project: defProj, path: res.target || "", mode: "merged-project" };
        updateSrcLabel();
        runScan();
      } catch { }
    }
  },
};

window.Studio = Studio;
