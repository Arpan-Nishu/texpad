/* Editor: CodeMirror instance, documents & tabs, instant save, autocomplete, citation/ref pickers, folding, formatting, issue markers. */
const Editor = {
  cm: null, docs: new Map(), tabs: [], current: null, issues: [], issueMarks: [],
  _authBuf: { path: "", typed_chars: 0, pasted_chars: 0, tool_chars: 0, deleted_chars: 0, active_seconds: 0, new_session: true },
  _lastKeyTs: 0,

  init() {
    this.cm = CodeMirror($("#editorHost"), {
      value: "", mode: "stex", lineNumbers: true, lineWrapping: true, styleActiveLine: true, matchBrackets: true,
      autoCloseBrackets: { pairs: "()[]{}$$", explode: "[]{}" }, foldGutter: true, scrollPastEnd: true,
      gutters: ["issues", "CodeMirror-linenumbers", "CodeMirror-foldgutter"], indentUnit: 2, tabSize: 2,
      inputStyle: "contenteditable", spellcheck: true, highlightSelectionMatches: { minChars: 3, showToken: false, annotateScrollbar: true },
      foldOptions: { rangeFinder: CodeMirror.fold.combine(latexFold, CodeMirror.fold.brace), widget: "…" },
      extraKeys: {
        "Ctrl-Z": "undo", "Cmd-Z": "undo",
        "Ctrl-Y": "redo", "Cmd-Y": "redo", "Ctrl-Shift-Z": "redo", "Cmd-Shift-Z": "redo",
        "Ctrl-Space": cm => cm.showHint({ hint: latexHint, completeSingle: false }),
        "Ctrl-/": "toggleComment", "Cmd-/": "toggleComment",
        "Ctrl-B": () => this.format("bold"), "Cmd-B": () => this.format("bold"),
        "Ctrl-I": () => this.format("italic"), "Cmd-I": () => this.format("italic"),
        "Ctrl-H": "replace", "Cmd-Alt-F": "replace", "Ctrl-G": "jumpToLine", "Cmd-G": "jumpToLine",
        "Ctrl-P": () => QuickOpen.open(), "Cmd-P": () => QuickOpen.open(),
        "Ctrl-Enter": () => compile(), "Cmd-Enter": () => compile(),
        "Ctrl-S": () => compile(), "Cmd-S": () => compile(),
        "Ctrl-Alt-M": () => Comments.add(), "Cmd-Alt-M": () => Comments.add(),
        "Ctrl-Alt-Right": () => Viewer.syncFromCode(), "Cmd-Alt-Right": () => Viewer.syncFromCode(),
        "Ctrl-Shift-L": () => Chat.askAboutSelection(), "Cmd-Shift-L": () => Chat.askAboutSelection(),
        "Tab": cm => cm.somethingSelected() ? cm.indentSelection("add") : cm.replaceSelection("  "),
        "Shift-Tab": cm => cm.indentSelection("subtract"),
        "Ctrl-Q": cm => cm.foldCode(cm.getCursor()),
      },
    });
    this.cm.on("changes", (cm, chs) => this.onChange(chs));
    this.cm.on("cursorActivity", debounce(() => this.onCursor(), 80));
    this.cm.on("inputRead", (cm, ch) => this.maybeHint(ch));
    this.cm.on("keydown", (cm, e) => { if (e.key === "}") setTimeout(() => this.autoEnd(cm), 0); });
    this.cm.getWrapperElement().addEventListener("contextmenu", e => {
      if (e.shiftKey) return;
      e.preventDefault();
      const cm = this.cm, sel = cm.somethingSelected(), hist = cm.historySize();
      ctxMenu(e.clientX, e.clientY, [
        { label: `↶ Undo (${hist.undo})`, action: () => { if (hist.undo) cm.undo(); } },
        { label: `↷ Redo (${hist.redo})`, action: () => { if (hist.redo) cm.redo(); } },
        "-",
        { label: `⚡ 1-Click Master Auto-Correct (${MOD_KEY}+Shift+K)`, action: () => window.Studio && Studio.runOneClickCorrector({ mode: "master", scope: "auto" }) },
        { label: "🪶 1-Click Mechanics Only (Preserve Author Voice)", action: () => window.Studio && Studio.runOneClickCorrector({ mode: "voice_preserving", scope: "auto" }) },
        "-",
        { label: "✨ Grammarly-Pro 4-Pillar & Authorship Studio…", action: () => window.Studio && Studio.openGrammarlyModal() },
        { label: "🪶 Voice-Preserving Mechanics Only (No Over-Smoothing)…", action: () => window.Studio && Studio.openPolishModal("voice_preserving") },
        { label: "✨ Full Scholarly Style & Grammar Editor…", action: () => window.Studio && Studio.openPolishModal("full_edit") },
        { label: "Jump to location in PDF (SyncTeX)", action: () => Viewer.syncFromCode() },
        "-",
        ...(sel ? [
          { label: "✦ Ask AI about selection", action: () => Chat.askAboutSelection() },
          { label: "✦ Improve writing of selection", action: () => Chat.quick("improve") },
          { label: "💬 Add review comment", action: () => Comments.add() },
          "-",
        ] : []),
        { label: "Insert citation…", action: () => this.citeDialog() },
        { label: "Insert cross-reference…", action: () => this.refDialog() },
        "-",
        { label: `Toggle comment (${MOD_KEY}+/)`, action: () => cm.toggleComment() },
        { label: "Fold all environments", action: () => { for (let l = cm.firstLine(); l <= cm.lastLine(); l++) cm.foldCode(CodeMirror.Pos(l, 0), null, "fold"); } },
        { label: "Unfold all", action: () => cm.execCommand("unfoldAll") },
      ]);
    });
    this.cm.on("gutterClick", (cm, line, gutter) => {
      if (gutter !== "issues") return;
      const it = this.issues.find(i => i.file === this.current && i.line === line + 1);
      if (it) Logs.show();
    });
    $("#tabs").addEventListener("click", e => {
      const t = e.target.closest(".tab"); if (!t) return;
      if (e.target.closest(".x")) this.closeTab(t.dataset.p); else this.open(t.dataset.p);
    });
    $("#tabs").addEventListener("auxclick", e => { const t = e.target.closest(".tab"); if (t && e.button === 1) this.closeTab(t.dataset.p); });
    $("#formatbar").addEventListener("click", e => { const b = e.target.closest("[data-fmt]"); if (b) { this.format(b.dataset.fmt); } });
    this.cm.getWrapperElement().addEventListener("paste", async e => {
      const item = [...(e.clipboardData || {}).items || []].find(i => i.type.startsWith("image/"));
      if (!item) return;
      e.preventDefault();
      const f = item.getAsFile();
      const name = await Modal.prompt("Save pasted image", "figures/image-" + Date.now().toString(36) + ".png");
      if (!name) return;
      try {
        await api(P("upload", { path: name }), { body: await f.arrayBuffer(), raw: true });
      } catch (err) { toast("Image upload failed: " + err.message, true); return; }
      await refreshTree();
      this.insertSnippet(`\\begin{figure}[htbp]\n  \\centering\n  \\includegraphics[width=0.8\\linewidth]{${name}}\n  \\caption{$1}\n  \\label{fig:}\n\\end{figure}\n`);
    });
  },

  updateEmpty() {
    const empty = !this.current;
    $("#emptyEditor").hidden = !empty;
    if (empty) { $("#editorHost").hidden = true; $("#formatbar").hidden = true; }
  },

  reset() {
    this.docs.clear(); this.tabs = []; this.current = null; this.issues = [];
    if (this.cm) this.cm.swapDoc(CodeMirror.Doc("", "stex"));
    this.renderTabs();
    this.updateEmpty();
  },

  applyPrefs(s) {
    const cm = this.cm;
    cm.setOption("lineWrapping", !!s.lineWrap);
    cm.setOption("keyMap", s.keymap && s.keymap !== "default" ? s.keymap : "default");
    cm.setOption("spellcheck", !!s.spellcheck);
    const dark = document.documentElement.dataset.theme === "dark";
    let theme = s.theme || "default";
    if (theme === "default" && dark) theme = "material-darker";
    cm.setOption("theme", theme);
    cm.getWrapperElement().style.fontSize = Math.max(12, +(s.fontSize || 14)) + "px";
    cm.refresh();
  },

  isText(path) { const f = App.files.find(f => f.path === path); return f ? f.text : true; },
  modeFor(path) { return ["tex", "sty", "cls", "bib", "bbl", "ltx", "dtx", "bst", "tikz", "rnw"].includes(ext(path)) ? "stex" : "text/plain"; },

  async loadDoc(path) {
    if (this.docs.has(path)) return this.docs.get(path);
    const r = await api(P("file", { path }));
    const d = { doc: CodeMirror.Doc(r.content, this.modeFor(path)), saved: r.content, mtime: r.mtime, gen: 0 };
    d.gen = d.doc.changeGeneration();
    this.docs.set(path, d);
    Comments.applyMarks(path, d.doc);
    return d;
  },

  async open(path, line) {
    let f = App.files.find(f => f.path === path);
    if (!f) {
      await refreshTree();
      f = App.files.find(f => f.path === path);
    }
    if (!f) { toast("File not found: " + path, true); return; }
    if (!f.text) {
      if (IMG_EXT.includes(ext(path))) {
        const ae = document.activeElement;
        if (ae && ae.blur) ae.blur();
        this.cm.swapDoc(CodeMirror.Doc("", "stex"));
        $("#editorHost").hidden = true; $("#formatbar").hidden = true; $("#imageView").hidden = false;
        $("#imageView").innerHTML = `<img src="/api/${P("file", { path, raw: 1, t: f.mtime })}" alt="${esc(path)}">`;
        this.current = path; this.addTab(path); renderTree(); $("#stFile").textContent = path;
        this.updateEmpty();
        return;
      }
      if (ext(path) === "pptx") {
        const studioUrl = `/api/p/${encodeURIComponent(App.proj)}/slide-studio.html?file=${encodeURIComponent(path)}&embed=1`;
        $("#pdfPages").innerHTML = `<iframe src="${studioUrl}" style="width:100%;height:calc(100vh - 96px);border:none;border-radius:6px;background:#edf3fb"></iframe>`;
        toast("Opened " + path.split("/").pop() + " in 16:9 Slide Studio Designer");
        return;
      }
      if (ext(path) === "docx" || ext(path) === "doc") {
        const dl = "/api/" + P("file", { path, raw: 1 });
        const regenUrl = "/api/" + P("export-docx", { main: App.activeTarget || App.settings.main || "" });
        const kb = f.size ? (f.size / 1024).toFixed(1) + " KB" : "";
        $("#pdfPages").innerHTML = `<div style="max-width:640px;margin:36px auto;padding:24px;background:var(--surface);border:1px solid var(--line);border-left:5px solid #1b365d;border-radius:10px;box-shadow:0 8px 24px rgba(27,54,93,0.08)">
          <h3 style="margin:0 0 8px;color:#1b365d">📝 Editable Microsoft Word Manuscript (${esc(path.split("/").pop())})</h3>
          <p class="hint" style="margin:0 0 16px">12 pt Times New Roman · Royal Academic Palette (Zero #000000 Black) · Embedded 220-DPI Figures &amp; Styled Tables ${kb ? "· " + esc(kb) : ""}</p>
          <div style="display:flex;gap:10px;flex-wrap:wrap">
            <a class="btn primary" href="${dl}" download="${esc(path.split("/").pop())}">⬇ Download ${esc(path.split("/").pop())}</a>
            <a class="btn" href="${regenUrl}">⟳ Rebuild Word (.docx) from Active LaTeX Target</a>
          </div>
        </div>`;
        toast("Selected Word manuscript: " + path.split("/").pop());
        return;
      }
      if (ext(path) === "pdf") {
        Viewer.load("/api/" + P("file", { path, raw: 1, t: Date.now() }), false, path, String(f.mtime));
        toast("Previewing " + path.split("/").pop() + " in PDF pane");
        return;
      }
      window.open("/api/" + P("file", { path, raw: 1 }), "_blank");
      return;
    }
    $("#editorHost").hidden = false; $("#formatbar").hidden = false; $("#imageView").hidden = true;
    try {
      const d = await this.loadDoc(path);
      if (this.current !== path || this.cm.getDoc() !== d.doc) {
        this.cm.swapDoc(d.doc);
        this.current = path;
      }
      this.addTab(path);
      this.updateEmpty();
      await syncTargetForFile(path);
      renderTree();
      this.markIssues();
      Outline.computeLocalOverlay();
      $("#stFile").textContent = path;
      this.updateHistoryButtons();
      this.updateLiveWordCount();
      if (line) this.goto(path, line);
      this.cm.focus();
      this.cm.refresh();
    } catch (e) { toast(e.message, true); }
  },

  addTab(path) { if (!this.tabs.includes(path)) this.tabs.push(path); this.renderTabs(); },
  renderTabs() {
    $("#tabs").innerHTML = this.tabs.map(p => {
      const d = this.docs.get(p), dirty = d && !d.doc.isClean(d.gen);
      return `<div class="tab ${p === this.current ? "active" : ""} ${dirty ? "dirty" : ""}" data-p="${esc(p)}" title="${esc(p)}">${fileIcon(p)} ${esc(p.split("/").pop())}<button class="x"><span>×</span></button></div>`;
    }).join("");
  },
  async closeTab(path) {
    await this.save(path);
    this.tabs = this.tabs.filter(p => p !== path);
    if (this.current === path) {
      const next = this.tabs[this.tabs.length - 1];
      if (next) this.open(next); else { this.current = null; this.cm.swapDoc(CodeMirror.Doc("")); renderTree(); this.updateEmpty(); }
    }
    this.renderTabs();
  },
  renamed(from, to) {
    for (const [p, d] of [...this.docs]) {
      if (p === from || p.startsWith(from + "/")) {
        const np = to + p.slice(from.length);
        this.docs.delete(p); this.docs.set(np, d);
        this.tabs = this.tabs.map(t => t === p ? np : t);
        if (this.current === p) this.current = np;
        Comments.list.forEach(c => { if (c.file === p) c.file = np; });
      }
    }
    Comments.save(); this.renderTabs();
  },
  closed(path) {
    for (const p of [...this.docs.keys()]) if (p === path || p.startsWith(path + "/")) this.docs.delete(p);
    this.tabs = this.tabs.filter(p => !(p === path || p.startsWith(path + "/")));
    if (this.current && (this.current === path || this.current.startsWith(path + "/"))) {
      this.current = null;
      if (this.tabs.length) this.open(this.tabs[0]); else { this.cm.swapDoc(CodeMirror.Doc("")); this.updateEmpty(); }
    }
    this.renderTabs();
  },

  onChange(chs) {
    if (App.proj && this.current && Array.isArray(chs)) {
      const now = Date.now();
      if (this._lastKeyTs && (now - this._lastKeyTs) < 25000) {
        this._authBuf.active_seconds += (now - this._lastKeyTs) / 1000.0;
      } else if (this._lastKeyTs === 0 || (now - this._lastKeyTs) > 300000) {
        this._authBuf.new_session = true;
        this._authBuf.active_seconds += 1.5;
      }
      this._lastKeyTs = now;
      this._authBuf.path = this.current;
      for (const ch of chs) {
        const org = String(ch.origin || "");
        if (org === "setValue" && (!ch.removed || (ch.removed.length === 1 && !ch.removed[0]))) continue;
        const insLen = Array.isArray(ch.text) ? ch.text.join("\n").length : 0;
        const remLen = Array.isArray(ch.removed) ? ch.removed.join("\n").length : 0;
        if (org === "paste" || org === "drop") {
          this._authBuf.pasted_chars += insLen;
        } else if (org === "+ai" || org === "setValue") {
          this._authBuf.tool_chars += insLen;
        } else if (org === "+delete" || org === "cut") {
          this._authBuf.deleted_chars += remLen;
          if (insLen > 0) this._authBuf.typed_chars += insLen;
        } else if (org.startsWith("+") || org.startsWith("*")) {
          this._authBuf.typed_chars += insLen;
          if (remLen > 0) this._authBuf.deleted_chars += remLen;
        }
      }
      this.scheduleAuthorshipFlush();
    }
    const d = this.docs.get(this.current);
    if (d) {
      const st = $("#saveState");
      st.textContent = "● Editing…";
      st.classList.add("saving");
      this.scheduleSave();
    }
    this.renderTabs();
    this.updateHistoryButtons();
    this.updateLiveWordCountDebounced();
    Outline.update();
    autoCompile();
    if (this.issueMarks.length) this.clearIssueMarks(true);
  },
  async flushAuthorshipActivity(keepalive = false) {
    if (!App.proj) return;
    const b = this._authBuf;
    if (!b.typed_chars && !b.pasted_chars && !b.tool_chars && !b.deleted_chars) return;
    const payload = {
      path: b.path || this.current || "",
      typed_chars: b.typed_chars,
      pasted_chars: b.pasted_chars,
      tool_chars: b.tool_chars,
      deleted_chars: b.deleted_chars,
      active_seconds: Math.round(b.active_seconds * 10) / 10,
      new_session: !!b.new_session,
    };
    this._authBuf = { path: this.current || "", typed_chars: 0, pasted_chars: 0, tool_chars: 0, deleted_chars: 0, active_seconds: 0, new_session: false };
    try {
      await api(P("authorship-log"), { body: payload, keepalive });
    } catch { }
  },
  scheduleAuthorshipFlush: debounce(function () { Editor.flushAuthorshipActivity(false); }, 4500),
  updateHistoryButtons() {
    const uBtn = $("#btnUndo"), rBtn = $("#btnRedo");
    if (!uBtn || !rBtn || !this.cm) return;
    const h = this.current ? this.cm.historySize() : { undo: 0, redo: 0 };
    uBtn.disabled = h.undo === 0;
    rBtn.disabled = h.redo === 0;
    uBtn.title = `Undo${h.undo ? " (" + h.undo + ")" : ""} — ${MOD_KEY}+Z`;
    rBtn.title = `Redo${h.redo ? " (" + h.redo + ")" : ""} — ${MOD_KEY}+Shift+Z / Ctrl+Y`;
  },
  updateLiveWordCount() {
    const el = $("#stWords");
    if (!el) return;
    if (!this.current || !this.isText(this.current)) { el.textContent = ""; return; }
    const raw = this.cm.getValue();
    const clean = raw.replace(/(?<!\\)%[^\n]*/g, " ")
      .replace(/\$[^$]*\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)/g, " ")
      .replace(/\\(?:cite\w*|ref|eqref|label|includegraphics|usepackage|documentclass|input|include)(?:\[[^\]]*\])?\{[^}]*\}/g, " ")
      .replace(/\\[A-Za-z@]+\*?/g, " ");
    const m = clean.match(/[A-Za-z0-9]+(?:[-'][A-Za-z0-9]+)*/g);
    const fileWords = m ? m.length : 0;
    const tgt = (App.targets || []).find(t => t.path === App.activeTarget);
    if (tgt && Array.isArray(tgt.children) && tgt.children.length > 0 && typeof tgt.words === "number" && tgt.words > fileWords) {
      if (this.current === tgt.path) {
        el.textContent = `${tgt.words.toLocaleString()} words (manuscript) · ${fileWords.toLocaleString()} in root`;
      } else {
        el.textContent = `${fileWords.toLocaleString()} words (${tgt.words.toLocaleString()} in manuscript)`;
      }
    } else {
      el.textContent = `${fileWords.toLocaleString()} words`;
    }
  },
  updateLiveWordCountDebounced: debounce(function () { Editor.updateLiveWordCount(); }, 350),
  scheduleSave: debounce(function () { Editor.saveAll(); }, 500),

  async save(path, opts = {}) {
    const d = this.docs.get(path);
    if (!d || d.doc.isClean(d.gen)) return;
    const content = d.doc.getValue(), gen = d.doc.changeGeneration();
    try {
      const r = await api(P("save"), { body: { path, content }, keepalive: !!opts.keepalive });
      d.saved = content; d.gen = gen; d.mtime = r.mtime;
    } catch (e) { toast("Save failed (" + path + "): " + e.message, true); throw e; }
  },
  async saveAll(opts = {}) {
    if (opts.keepalive) {
      await Promise.all([...this.docs.keys()].map(p => this.save(p, opts).catch(() => { })));
    } else {
      for (const p of this.docs.keys()) await this.save(p);
    }
    Comments.syncPositions(); Comments.save();
    await this.flushAuthorshipActivity(!!opts.keepalive);
    this.renderTabs();
    const st = $("#saveState");
    st.textContent = "✓ Saved";
    st.classList.remove("saving");
    refreshSymbols();
  },

  async getContent(path) { return (await this.loadDoc(path)).doc.getValue(); },
  async setContent(path, content, save) {
    if (!App.files.some(f => f.path === path)) {
      await api(P("new"), { body: { path, content } });
      await refreshTree();
    }
    const d = await this.loadDoc(path);
    const doc = d.doc;
    if (doc.getValue() === content) return;
    const old = doc.getValue();
    let a = 0; while (a < old.length && a < content.length && old[a] === content[a]) a++;
    let b = 0; while (b < old.length - a && b < content.length - a && old[old.length - 1 - b] === content[content.length - 1 - b]) b++;
    doc.replaceRange(content.slice(a, content.length - b), doc.posFromIndex(a), doc.posFromIndex(old.length - b), "+ai");
    if (path === this.current) { this.cm.setCursor(doc.posFromIndex(a)); this.cm.scrollIntoView(null, 120); }
    if (save) await this.save(path);
    this.renderTabs();
  },

  async goto(path, line, ch = 0) {
    if (path && path !== this.current) await this.open(path);
    if (!this.current || !this.isText(this.current)) return;
    const cm = this.cm;
    const l = Math.max(0, Math.min(cm.lineCount() - 1, line - 1));
    cm.setCursor({ line: l, ch });
    const top = cm.charCoords({ line: l, ch: 0 }, "local").top;
    cm.scrollTo(null, top - cm.getScrollerElement().clientHeight / 3);
    const h = cm.addLineClass(l, "background", "sync-flash");
    setTimeout(() => cm.removeLineClass(h, "background", "sync-flash"), 1600);
    cm.focus();
  },

  onCursor() {
    const c = this.cm.getCursor();
    $("#stCursor").textContent = `Ln ${c.line + 1}, Col ${c.ch + 1}` + (this.cm.somethingSelected() ? ` (${this.cm.getSelection().length} sel)` : "");
    Outline.render();
    Chat.updateCtx();
  },

  /* ------------ issue markers */
  showIssues(issues) { this.issues = issues; this.markIssues(); },
  clearIssueMarks(onlyLines) {
    this.issueMarks.forEach(([doc, h, cls]) => doc.removeLineClass(h, "background", cls));
    this.issueMarks = [];
    if (!onlyLines) this.cm.clearGutter("issues");
  },
  markIssues() {
    this.clearIssueMarks();
    if (!this.current) return;
    const doc = this.cm.getDoc();
    const tgt = App.activeTarget || App.settings.main;
    const mine = this.issues.filter(i => i.line && (i.file === this.current || (!i.file && this.current === tgt)));
    for (const it of mine.reverse()) {
      const l = it.line - 1;
      if (l >= doc.lineCount()) continue;
      const m = document.createElement("span");
      m.className = "issue-marker " + it.level;
      m.textContent = it.level === "error" ? "●" : it.level === "warning" ? "▲" : "◆";
      m.title = it.message;
      this.cm.setGutterMarker(l, "issues", m);
      if (it.level !== "typesetting") {
        const cls = "line-" + it.level;
        this.issueMarks.push([doc, doc.addLineClass(l, "background", cls), cls]);
      }
    }
  },

  /* ------------ snippets, pickers & formatting */
  insertSnippet(snip, from, to) {
    const cm = this.cm;
    from = from || cm.getCursor("from"); to = to || cm.getCursor("to");
    const sel = cm.getRange(from, to);
    let text = snip, idx = snip.indexOf("$1");
    if (idx >= 0) text = snip.slice(0, idx) + sel + snip.slice(idx + 2);
    const indent = (cm.getLine(from.line).match(/^\s*/) || [""])[0];
    text = text.replace(/\n/g, "\n" + indent);
    cm.replaceRange(text, from, to, "+snippet");
    const start = cm.indexFromPos(from);
    if (idx >= 0) {
      const before = snip.slice(0, idx).replace(/\n/g, "\n" + indent);
      const a = cm.posFromIndex(start + before.length);
      cm.setSelection(a, cm.posFromIndex(start + before.length + sel.length));
    }
  },
  wrap(pre, post) {
    const cm = this.cm;
    if (cm.somethingSelected()) cm.replaceSelection(pre + cm.getSelection() + post, "around");
    else { const c = cm.getCursor(); cm.replaceRange(pre + post, c); cm.setCursor({ line: c.line, ch: c.ch + pre.length }); }
  },
  format(kind) {
    const cm = this.cm;
    if (!this.current) return;
    switch (kind) {
      case "undo": cm.undo(); this.updateHistoryButtons(); cm.focus(); return;
      case "redo": cm.redo(); this.updateHistoryButtons(); cm.focus(); return;
      case "bold": this.toggleWrap("\\textbf{", "}"); cm.focus(); return;
      case "italic": this.toggleWrap("\\textit{", "}"); cm.focus(); return;
      case "underline": this.toggleWrap("\\underline{", "}"); cm.focus(); return;
      case "mono": this.toggleWrap("\\texttt{", "}"); cm.focus(); return;
      case "math": this.wrap("$", "$"); cm.focus(); return;
      case "section": this.insertSnippet("\\section{$1}"); cm.focus(); return;
      case "heading": {
        const hb = $("#btnHeadingMenu");
        const r = hb ? hb.getBoundingClientRect() : { left: 260, bottom: 80 };
        ctxMenu(r.left, r.bottom + 4, [
          { label: "\\chapter{…} — Chapter", action: () => { this.insertSnippet("\\chapter{$1}"); cm.focus(); } },
          { label: "\\section{…} — Section", action: () => { this.insertSnippet("\\section{$1}"); cm.focus(); } },
          { label: "\\subsection{…} — Subsection", action: () => { this.insertSnippet("\\subsection{$1}"); cm.focus(); } },
          { label: "\\subsubsection{…} — Subsubsection", action: () => { this.insertSnippet("\\subsubsection{$1}"); cm.focus(); } },
          { label: "\\paragraph{…} — Paragraph", action: () => { this.insertSnippet("\\paragraph{$1}"); cm.focus(); } },
        ]);
        return;
      }
      case "itemize": this.listify("itemize"); cm.focus(); return;
      case "enumerate": this.listify("enumerate"); cm.focus(); return;
      case "equation": this.insertSnippet(LX.envBodies.equation + "\n"); cm.focus(); return;
      case "align": this.insertSnippet("\\begin{align}\n  $1 &=  \\\\\n  &= \n\\end{align}\n"); cm.focus(); return;
      case "figure": return this.figureDialog();
      case "table": return this.tableDialog();
      case "csvtable": if (window.Studio) Studio.openCsvModal(); return;
      case "cite": return this.citeDialog();
      case "ref": return this.refDialog();
      case "footnote": this.insertSnippet("\\footnote{$1}"); cm.focus(); return;
      case "link": this.insertSnippet("\\href{$1}{}"); cm.focus(); return;
      case "comment": cm.toggleComment(); cm.focus(); return;
      case "oneclick": if (window.Studio) Studio.runOneClickCorrector({ mode: "master", scope: "auto" }); return;
      case "polish": if (window.Studio) Studio.openPolishModal(); return;
      case "autoformat": if (window.Studio) Studio.autoFormatActive(); return;
      case "foldtoggle": cm.foldCode(cm.getCursor()); cm.focus(); return;
      case "synctopdf": return Viewer.syncFromCode();
      case "find": cm.execCommand("find"); return;
      case "replace": cm.execCommand("replace"); return;
      case "goto": cm.execCommand("jumpToLine"); return;
    }
  },
  citeDialog() {
    const cites = App.symbols.cites || [];
    if (!cites.length) {
      this.insertSnippet("\\cite{$1}");
      this.cm.focus();
      setTimeout(() => this.cm.showHint({ hint: latexHint, completeSingle: false }), 20);
      return;
    }
    let filtered = cites.slice(0, 80), selIdx = 0;
    const body = document.createElement("div");
    body.innerHTML = `<input class="input" id="pkIn" placeholder="Search bibliography by key, author, year, or title…">
      <div class="picker-list" id="pkList"></div>`;
    const box = Modal.open({ title: `Insert Citation (${cites.length} entries)`, body });
    const inp = $("#pkIn", box), listEl = $("#pkList", box);
    const paint = () => {
      listEl.innerHTML = filtered.length ? filtered.map((c, i) => `<div class="picker-item ${i === selIdx ? "sel" : ""}" data-i="${i}">
        <span class="pk-main">${esc(c.key)}</span>
        <span class="pk-sub">${esc((c.author ? c.author.split(" and ")[0] + (c.year ? " (" + c.year + ") — " : " — ") : "") + (c.title || c.file))}</span>
      </div>`).join("") : '<div class="pad hint">No matching references.</div>';
    };
    const choose = c => {
      if (!c) return;
      Modal.close();
      this.insertSnippet(`\\cite{${c.key}}`);
      this.cm.focus();
    };
    inp.addEventListener("input", () => {
      const q = inp.value.toLowerCase().trim();
      filtered = (!q ? cites : cites.filter(c => (c.key + " " + c.author + " " + c.year + " " + c.title).toLowerCase().includes(q))).slice(0, 80);
      selIdx = 0; paint();
    });
    inp.addEventListener("keydown", e => {
      if (e.key === "ArrowDown") { e.preventDefault(); selIdx = Math.min(filtered.length - 1, selIdx + 1); paint(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); selIdx = Math.max(0, selIdx - 1); paint(); }
      else if (e.key === "Enter") { e.preventDefault(); choose(filtered[selIdx]); }
    });
    listEl.addEventListener("click", e => { const r = e.target.closest(".picker-item"); if (r) choose(filtered[+r.dataset.i]); });
    paint();
  },
  refDialog() {
    const labels = App.symbols.labels || [];
    if (!labels.length) {
      this.insertSnippet("\\ref{$1}");
      this.cm.focus();
      return;
    }
    let filtered = labels.slice(0, 80), selIdx = 0;
    const body = document.createElement("div");
    body.innerHTML = `<input class="input" id="pkIn" placeholder="Search \\label{...} (fig:, tab:, sec:, eq:, ch:)…">
      <div class="picker-list" id="pkList"></div>`;
    const box = Modal.open({ title: `Insert Cross-Reference (${labels.length} labels)`, body });
    const inp = $("#pkIn", box), listEl = $("#pkList", box);
    const paint = () => {
      listEl.innerHTML = filtered.length ? filtered.map((l, i) => `<div class="picker-item ${i === selIdx ? "sel" : ""}" data-i="${i}">
        <span class="pk-main">${esc(l.label)}</span>
        <span class="pk-sub">${esc(l.file + ":" + l.line)}</span>
      </div>`).join("") : '<div class="pad hint">No matching labels.</div>';
    };
    const choose = l => {
      if (!l) return;
      Modal.close();
      const cmd = l.label.startsWith("eq:") ? "\\eqref" : "\\ref";
      this.insertSnippet(`${cmd}{${l.label}}`);
      this.cm.focus();
    };
    inp.addEventListener("input", () => {
      const q = inp.value.toLowerCase().trim();
      filtered = (!q ? labels : labels.filter(l => (l.label + " " + l.file).toLowerCase().includes(q))).slice(0, 80);
      selIdx = 0; paint();
    });
    inp.addEventListener("keydown", e => {
      if (e.key === "ArrowDown") { e.preventDefault(); selIdx = Math.min(filtered.length - 1, selIdx + 1); paint(); }
      else if (e.key === "ArrowUp") { e.preventDefault(); selIdx = Math.max(0, selIdx - 1); paint(); }
      else if (e.key === "Enter") { e.preventDefault(); choose(filtered[selIdx]); }
    });
    listEl.addEventListener("click", e => { const r = e.target.closest(".picker-item"); if (r) choose(filtered[+r.dataset.i]); });
    paint();
  },
  toggleWrap(pre, post) {
    const cm = this.cm, s = cm.getSelection();
    if (s.startsWith(pre) && s.endsWith(post)) return cm.replaceSelection(s.slice(pre.length, -post.length), "around");
    const from = cm.getCursor("from"), to = cm.getCursor("to");
    const before = cm.getRange({ line: from.line, ch: Math.max(0, from.ch - pre.length) }, from);
    const after = cm.getRange(to, { line: to.line, ch: to.ch + post.length });
    if (before === pre && after === post) {
      cm.replaceRange("", to, { line: to.line, ch: to.ch + post.length });
      cm.replaceRange("", { line: from.line, ch: from.ch - pre.length }, from);
      return;
    }
    this.wrap(pre, post);
  },
  listify(env) {
    const cm = this.cm;
    if (cm.somethingSelected()) {
      const lines = cm.getSelection().split("\n").filter(l => l.trim()).map(l => "  \\item " + l.trim());
      cm.replaceSelection(`\\begin{${env}}\n${lines.join("\n")}\n\\end{${env}}`);
    } else this.insertSnippet(LX.envBodies[env]);
  },
  figureDialog() {
    const imgs = App.files.filter(f => IMG_EXT.includes(ext(f.path)) || ext(f.path) === "pdf" || ext(f.path) === "eps");
    const body = `<div class="form"><label>Image file</label><select id="fgFile"><option value="">(type below or upload first)</option>${imgs.map(f => `<option>${esc(f.path)}</option>`).join("")}</select>
      <label>…or path</label><input class="input" id="fgPath" placeholder="figures/plot.png">
      <label>Caption</label><input class="input" id="fgCap" value="">
      <label>Label</label><input class="input" id="fgLab" value="fig:">
      <label>Width</label><select id="fgW"><option value="0.8\\linewidth">80% of line</option><option value="\\linewidth">Full line</option><option value="0.5\\linewidth">Half line</option></select></div>`;
    Modal.open({
      title: "Insert figure", body, buttons: [{ label: "Cancel" }, {
        label: "Insert", primary: true, onClick: () => {
          const p = $("#fgPath").value || $("#fgFile").value || "$1";
          this.insertSnippet(`\\begin{figure}[htbp]\n  \\centering\n  \\includegraphics[width=${$("#fgW").value}]{${p}}\n  \\caption{${$("#fgCap").value}}\n  \\label{${$("#fgLab").value}}\n\\end{figure}\n`);
          this.cm.focus();
        }
      }]
    });
  },
  tableDialog() {
    const body = `<div class="form"><label>Rows</label><input type="number" class="input" id="tbR" value="3" min="1" max="60">
      <label>Columns</label><input type="number" class="input" id="tbC" value="3" min="1" max="20">
      <label>Style</label><select id="tbS"><option value="booktabs">booktabs (publication)</option><option value="grid">Grid lines</option></select>
      <label>Caption</label><input class="input" id="tbCap"></div>`;
    Modal.open({
      title: "Insert table", body, buttons: [{ label: "Cancel" }, {
        label: "Insert", primary: true, onClick: () => {
          const r = +$("#tbR").value, c = +$("#tbC").value, bk = $("#tbS").value === "booktabs";
          const row = i => "    " + Array.from({ length: c }, (_, j) => i === 0 ? `Head ${j + 1}` : " ").join(" & ") + " \\\\";
          const lines = [];
          lines.push(bk ? "    \\toprule" : "    \\hline");
          for (let i = 0; i < r; i++) { lines.push(row(i)); if (i === 0) lines.push(bk ? "    \\midrule" : "    \\hline"); else if (!bk) lines.push("    \\hline"); }
          if (bk) lines.push("    \\bottomrule");
          const spec = bk ? "l" + "c".repeat(c - 1) : "|" + "c|".repeat(c);
          this.insertSnippet(`\\begin{table}[htbp]\n  \\centering\n  \\caption{${$("#tbCap").value}$1}\n  \\label{tab:}\n  \\begin{tabular}{${spec}}\n${lines.join("\n")}\n  \\end{tabular}\n\\end{table}\n`);
          this.cm.focus();
        }
      }]
    });
  },

  autoEnd(cm) {
    if (cm.somethingSelected()) return;
    const pos = cm.getCursor(), line = cm.getLine(pos.line);
    const m = /\\begin\{([^{}\s]+)\}$/.exec(line.slice(0, pos.ch));
    if (!m || line.slice(pos.ch).trim()) return;
    const env = m[1], e = env.replace(/[*]/g, "\\*");
    const after = cm.getRange(pos, CodeMirror.Pos(cm.lastLine()));
    const count = re => (after.match(re) || []).length;
    if (count(new RegExp("\\\\end\\{" + e + "\\}", "g")) > count(new RegExp("\\\\begin\\{" + e + "\\}", "g"))) return;
    const indent = (line.match(/^\s*/) || [""])[0];
    cm.replaceRange("\n" + indent + "  \n" + indent + "\\end{" + env + "}", pos, pos, "+autoend");
    cm.setCursor({ line: pos.line + 1, ch: indent.length + 2 });
  },

  maybeHint(ch) {
    if (!ch || this.cm.state.completionActive) return;
    const c = this.cm.getCursor(), before = this.cm.getLine(c.line).slice(0, c.ch);
    if (/\\[A-Za-z]{1,}$/.test(before) || /\\(\w*cite\w*|\w*ref|cref|Cref|begin|end|input|include|includegraphics|usepackage|bibliography|addbibresource|documentclass|subfile)\*?(\[[^\]]*\])*\{[^}]*$/.test(before)) {
      this.cm.showHint({ hint: latexHint, completeSingle: false, closeCharacters: /[\s()\[\]{};>,]/ });
    }
  },
};

/* ---------------------------------------------------------------- autocomplete */
function hintRow(text, desc) {
  return (el) => { el.innerHTML = `<div class="hint-row"><span>${esc(text)}</span><span class="d">${esc(desc || "")}</span></div>`; };
}
function rank(list, q, key = x => x) {
  const ql = q.toLowerCase();
  return list.filter(x => key(x).toLowerCase().includes(ql))
    .sort((a, b) => (key(b).startsWith(q) - key(a).startsWith(q)) || (key(b).toLowerCase().startsWith(ql) - key(a).toLowerCase().startsWith(ql)) || key(a).length - key(b).length)
    .slice(0, 80);
}
function latexHint(cm) {
  const r = latexHintInner(cm);
  const c0 = cm.getCursor(), b0 = cm.getLine(c0.line).slice(0, c0.ch);
  const isArg = !/\\[A-Za-z]*\*?$/.test(b0) && !/\\(begin|end)\{[^}]*$/.test(b0);
  if (r && r.list && r.list.length && isArg) {
    CodeMirror.on(r, "pick", () => {
      const c = cm.getCursor();
      if (cm.getLine(c.line)[c.ch] === "}") cm.setCursor({ line: c.line, ch: c.ch + 1 });
    });
  }
  return r;
}
function latexHintInner(cm) {
  const cur = cm.getCursor(), line = cm.getLine(cur.line), before = line.slice(0, cur.ch);
  const S = App.symbols;
  const argStart = q => CodeMirror.Pos(cur.line, cur.ch - q.length);
  const argEnd = () => { let e = cur.ch; while (e < line.length && !/[},]/.test(line[e])) e++; return CodeMirror.Pos(cur.line, e); };
  let m;
  if ((m = /\\(?:\w*cite\w*|nocite)\*?(?:\[[^\]]*\])*\{([^}]*)$/.exec(before))) {
    const q = m[1].split(",").pop().trimStart();
    const list = rank(S.cites, q, c => c.key + " " + c.title + " " + c.author).map(c => ({
      text: c.key,
      render: hintRow(c.key, `${(c.author || "").split(" and ")[0]}${c.year ? " (" + c.year + ")" : ""} — ${c.title}`),
    }));
    if (!S.cites.length) list.push({ text: q, render: hintRow("(no .bib entries found)", "add a .bib file to the project") });
    return { list, from: argStart(q), to: argEnd() };
  }
  if ((m = /\\(?:\w*ref|cref|Cref|autoref|nameref|labelcref)\*?\{([^}]*)$/.exec(before))) {
    const q = m[1].split(",").pop();
    return { list: rank(S.labels, q, l => l.label).map(l => ({ text: l.label, render: hintRow(l.label, `${l.file}:${l.line}`) })), from: argStart(q), to: argEnd() };
  }
  if ((m = /\\(begin|end)\{([^}]*)$/.exec(before))) {
    const q = m[2], envs = [...new Set(LX.environments.concat(S.environments))];
    const isBegin = m[1] === "begin";
    return {
      list: rank(envs, q).map(env => ({
        text: env, render: hintRow(env, isBegin ? "environment" : ""),
        hint: (cm2) => {
          if (!isBegin) { cm2.replaceRange(env + "}", CodeMirror.Pos(cur.line, cur.ch - q.length), argEnd().ch < line.length && line[argEnd().ch] === "}" ? CodeMirror.Pos(cur.line, argEnd().ch + 1) : argEnd()); return; }
          const from = CodeMirror.Pos(cur.line, before.lastIndexOf("\\begin{"));
          let to = argEnd(); if (line[to.ch] === "}") to = CodeMirror.Pos(cur.line, to.ch + 1);
          Editor.insertSnippet(LX.envBodies[env] || `\\begin{${env}}\n  $1\n\\end{${env}}`, from, to);
        },
      })), from: argStart(q), to: argEnd(),
    };
  }
  if ((m = /\\includegraphics(?:\[[^\]]*\])?\{([^}]*)$/.exec(before))) {
    const files = S.files.filter(f => IMG_EXT.concat(["pdf", "eps"]).includes(ext(f)));
    return { list: rank(files, m[1]).map(f => ({ text: f, render: hintRow(f, "image") })), from: argStart(m[1]), to: argEnd() };
  }
  if ((m = /\\(input|include|subfile)\{([^}]*)$/.exec(before))) {
    const files = S.files.filter(f => ext(f) === "tex").map(f => m[1] === "include" ? f.replace(/\.tex$/, "") : f);
    return { list: rank(files, m[2]).map(f => ({ text: f, render: hintRow(f, "file") })), from: argStart(m[2]), to: argEnd() };
  }
  if ((m = /\\(bibliography|addbibresource)\{([^}]*)$/.exec(before))) {
    const files = S.files.filter(f => ext(f) === "bib").map(f => m[1] === "bibliography" ? f.replace(/\.bib$/, "") : f);
    const q = m[2].split(",").pop();
    return { list: rank(files, q).map(f => ({ text: f, render: hintRow(f, "bibliography") })), from: argStart(q), to: argEnd() };
  }
  if ((m = /\\(?:usepackage|RequirePackage)(?:\[[^\]]*\])?\{([^}]*)$/.exec(before))) {
    const q = m[1].split(",").pop().trimStart();
    return { list: rank(LX.packages, q).map(p => ({ text: p, render: hintRow(p, "package") })), from: argStart(q), to: argEnd() };
  }
  if ((m = /\\documentclass(?:\[[^\]]*\])?\{([^}]*)$/.exec(before))) {
    const cls = ["article", "report", "book", "beamer", "letter", "memoir", "scrartcl", "scrreprt", "scrbook", "IEEEtran", "elsarticle", "revtex4-2", "amsart", "standalone", "tikzposter", "moderncv", "llncs", "svjour3"];
    return { list: rank(cls, m[1]).map(c => ({ text: c, render: hintRow(c, "class") })), from: argStart(m[1]), to: argEnd() };
  }
  if ((m = /\\([A-Za-z]*\*?)$/.exec(before))) {
    const q = m[1];
    const entries = Object.entries(LX.commands).map(([k, v]) => ({ k, v, d: "" }))
      .concat(S.commands.map(c => ({ k: c.name, v: c.name + "{$1}".repeat(c.args ? 1 : 0) + "{}".repeat(Math.max(0, c.args - 1)), d: "project macro" })));
    const seen = new Set();
    const list = rank(entries.filter(e => !seen.has(e.k) && seen.add(e.k)), q, e => e.k).map(e => ({
      text: "\\" + e.k, render: hintRow("\\" + e.v.replace("$1", "").replace(/\{\}$/, "{…}"), e.d),
      hint: () => Editor.insertSnippet("\\" + e.v, CodeMirror.Pos(cur.line, cur.ch - q.length - 1), cur),
    }));
    return { list, from: CodeMirror.Pos(cur.line, cur.ch - q.length - 1), to: cur };
  }
  return null;
}

/* ---------------------------------------------------------------- folding */
function latexFold(cm, start) {
  const line = cm.getLine(start.line);
  let m = /\\begin\{([^}]+)\}/.exec(line);
  if (m && !/\\end\{/.test(line.slice(m.index))) {
    const env = m[1];
    let depth = 0;
    for (let l = start.line; l <= Math.min(cm.lastLine(), start.line + 5000); l++) {
      const t = cm.getLine(l);
      const re = /\\(begin|end)\{([^}]+)\}/g; let x;
      while ((x = re.exec(t))) {
        if (x[2] !== env) continue;
        if (x[1] === "begin") depth++; else if (--depth === 0) {
          if (l === start.line) return;
          return { from: CodeMirror.Pos(start.line, line.length), to: CodeMirror.Pos(l, x.index) };
        }
      }
    }
    return;
  }
  const order = ["part", "chapter", "section", "subsection", "subsubsection", "paragraph"];
  m = /^\s*\\(part|chapter|section|subsection|subsubsection|paragraph)\*?[\[{]/.exec(line);
  if (m) {
    const lvl = order.indexOf(m[1]);
    let end = cm.lastLine();
    for (let l = start.line + 1; l <= cm.lastLine(); l++) {
      const t = cm.getLine(l);
      const mm = /^\s*\\(part|chapter|section|subsection|subsubsection|paragraph)\*?[\[{]/.exec(t);
      if ((mm && order.indexOf(mm[1]) <= lvl) || /^\s*\\(end\{document\}|bibliography\{|printbibliography|appendix)/.test(t)) { end = l - 1; break; }
    }
    while (end > start.line && !cm.getLine(end).trim()) end--;
    if (end > start.line) return { from: CodeMirror.Pos(start.line, line.length), to: CodeMirror.Pos(end, cm.getLine(end).length) };
  }
}
