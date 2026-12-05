/* AI assistant: chats with a local Ollama model, sees your file/selection/errors, and applies edits you approve. */
const SYSTEM_PROMPT = `You are TeXPad v4.0 Doctoral & Scientific Publishing Architect — trained to the highest IEEE, Nature, IIT Guwahati, UGC 2018 Shodhganga, e-ShodhSindhu, Michael Alley Assertion-Evidence, and NotebookLM Visual Synthesis standards.
You can see the user's current file, selection, and compile errors when provided.

MANDATORY NON-NEGOTIABLE STANDARDS YOU ENFORCE ON EVERY EDIT & ANSWER:
1. TYPOGRAPHY & SPACING: Research manuscripts and reports use 14.0 pt Times New Roman (TNR 14) with 2.0x double line spacing (~27.9 pt leading), proportional math/unit superscripts (\\DeclareMathSizes{14}{14}{10}{8}), and a strict >= 12.0 pt post-scale font floor everywhere (including embedded figures, tables, and slides; >= 24 pt on A0 posters).
2. PALETTE HYGIENE: Use the Royal Academic Palette (#1B365D Navy, #183153 Deep Sapphire Ink, #8A2438 Crimson, #0D7468 Emerald, #B87C18 Gold) with ZERO #000000 pure black across doctoral/IEEE documents and .pptx decks (unless a student thesis explicitly requests black-on-white).
3. ALL-BORDERS TABLES: Every research table must use full All-Borders grid lines (|...| vertical rules + \\hline horizontal rules + \\hline\\hline header separator, 0.6pt rule width, generous cell padding, ZERO \\resizebox/\\scalebox compression).
4. UN-SQUEEZED FIGURES + BELOW-FIGURE EXPLANATION: Preserve natural vertical aspect ratios (never height < 0.45\\textheight for data plots) and ALWAYS place a complete, standalone plain-English explanation directly below every figure explaining all panels, axes, curves, reference lines, and engineering conclusions.
5. SELF-EXPLANATORY CITED FORMULAS: Every mathematical formula must state (a) the exact closed-form equation, (b) complete plain-English symbol definitions ('where ... denotes ...'), (c) a concrete worked example or operational meaning, and (d) authoritative primary literature citation(s).
6. STRICT ZERO UNEXPLAINED ABBREVIATIONS: Expand EVERY acronym in full at first use (and in List of Abbreviations for monographs). On slides, EVERY slide must be 100% standalone self-explanatory. Never corrupt SI unit casing (preserve 'μm', 'mm', 'kPa', 'MPa' — never 'ΜM' or 'MM').
7. SCIENTIFIC PRESENTATIONS (ASSERTION-EVIDENCE + NATURE + NOTEBOOKLM): Use full-sentence declarative takeaway headlines (20–22 pt bold, 1–2 lines), ONE large hero visual or clean 2-band equation per slide, 30–40% open whitespace, zero bullet walls (use 2–3 scannable KPI tiles), rich oral scripts in Speaker Notes, and verify rendered PNGs via headless LibreOffice before sign-off.
8. GOVERNANCE & INTEGRITY: Maintain 100% pure computational scope ([A]/[C]/[S]), UGC 2018 Level-0 similarity (<= 10%, 0 14-word repeats), <= 34 words per sentence, dual corresponding-author \\iitgauthors (Arpan Nishu^{1,†} & Nanda Kishore^{2,‡}), and NEVER fabricate references, DOIs, data, or results.

HOW TO EDIT FILES — when you change existing text in a project file, ALWAYS use one or more SEARCH/REPLACE blocks exactly like this:

<<<<<<< SEARCH path/to/file.tex
exact lines copied from the current file
=======
the new lines
>>>>>>> REPLACE

Rules for SEARCH/REPLACE blocks:
- The SEARCH part must match the file EXACTLY (same spaces, same line breaks). Copy it verbatim.
- Include just enough lines to be unique; keep blocks small. Use several blocks for several changes.
- To create a new file, write the new path after SEARCH and leave the SEARCH part empty.
- Do not put line numbers in blocks.
For brand-new snippets that the user will insert themselves, use a fenced \`\`\`latex code block instead.
Be concise and practical; explain root causes in 1–2 sentences before the fix; preserve labels, citations, and author meaning unless asked to change them.`;

const Chat = {
  messages: [], busy: false, ctrl: null, models: [], exclude: { file: false, sel: false, err: false },

  init() {
    $("#btnChatSend").onclick = () => this.send();
    $("#btnChatStop").onclick = () => this.ctrl && this.ctrl.abort();
    $("#btnChatClear").onclick = () => { this.messages = []; this.persist(); this.renderAll(); };
    $("#btnChatClose").onclick = () => this.toggle(false);
    $("#btnChatSettings").onclick = () => $("#chatSettings").hidden = !$("#chatSettings").hidden;
    $("#chatText").addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); this.send(); }
    });
    $("#chatText").addEventListener("input", debounce(() => this.updateCtx(), 150));
    $("#chatQuick").addEventListener("click", e => { const b = e.target.closest("[data-q]"); if (b) this.quick(b.dataset.q); });
    $("#modelSelect").onchange = e => localStorage.setItem("texpad.model", e.target.value);
    $("#chatCtx").addEventListener("click", e => { const b = e.target.closest("[data-ex]"); if (b) { this.exclude[b.dataset.ex] = true; this.updateCtx(); } });
    $("#chatMessages").addEventListener("click", e => this.onBlockClick(e));
    // persist assistant option toggles
    ["optTemp", "optCtx", "optCtxFile", "optCtxErr", "optAutoFix"].forEach(id => {
      const el = $("#" + id), k = "texpad." + id, v = localStorage.getItem(k);
      if (v !== null) { if (el.type === "checkbox") el.checked = v === "1"; else el.value = v; }
      el.addEventListener("change", () => localStorage.setItem(k, el.type === "checkbox" ? (el.checked ? "1" : "0") : el.value));
    });
  },

  toggle(force) {
    const show = force !== undefined ? force : $("#chatPane").hidden;
    $("#chatPane").hidden = !show; $("#chatGutter").hidden = !show;
    if (show) { this.refreshModels(); this.updateCtx(); setTimeout(() => $("#chatText").focus(), 30); }
    Viewer.relayout(); Editor.cm.refresh();
  },

  async refreshModels() {
    try {
      const r = await api("ollama/models");
      const dot = $("#ollamaDot");
      dot.className = "dot " + (r.ok ? "on" : "off");
      dot.title = r.ok ? "Ollama is running" : "Ollama not reachable: " + (r.error || "");
      this.ollamaOk = r.ok;
      const names = (r.models || []).map(m => m.name);
      const pref = ["qwen2.5-coder", "qwen3", "qwen2.5", "llama3.1", "llama3.2", "gemma3", "mistral", "phi4", "deepseek"];
      names.sort((a, b) => (pref.findIndex(p => a.startsWith(p)) + 1 || 99) - (pref.findIndex(p => b.startsWith(p)) + 1 || 99));
      const saved = localStorage.getItem("texpad.model");
      $("#modelSelect").innerHTML = names.map(n => `<option ${n === saved ? "selected" : ""}>${esc(n)}</option>`).join("") || "<option value=''>no models</option>";
      this.models = names;
      if (!this.messages.length) this.renderAll();
    } catch (e) { $("#ollamaDot").className = "dot off"; }
  },

  async loadProject() {
    try { const m = await api(P("chat")); this.messages = Array.isArray(m) ? m : []; } catch { this.messages = []; }
    this.renderAll();
  },
  persist() { if (App.proj) api(P("chat"), { body: this.messages.slice(-80) }).catch(() => { }); },

  /* ---------- context */
  selectionInfo() {
    const cm = Editor.cm;
    if (!cm || !Editor.current || !cm.somethingSelected()) return null;
    const a = cm.getCursor("from"), b = cm.getCursor("to");
    return { text: cm.getSelection(), from: a.line + 1, to: b.line + 1 };
  },
  mentions(text) {
    const out = [];
    for (const m of text.matchAll(/@([\w./\-]+)/g)) {
      const name = m[1].replace(/[.,;:]$/, "");
      const f = App.files.find(f => f.type === "file" && f.text && (f.path === name || f.path.endsWith("/" + name) || f.path.split("/").pop() === name));
      if (f && !out.includes(f.path)) out.push(f.path);
    }
    return out;
  },
  errors() { return App.lastCompile ? App.lastCompile.issues.filter(i => i.level === "error") : []; },
  updateCtx() {
    if ($("#chatPane").hidden) return;
    const chips = [];
    if (Editor.current && Editor.isText(Editor.current) && $("#optCtxFile").checked && !this.exclude.file) chips.push(["file", "📄 " + Editor.current]);
    const sel = this.selectionInfo();
    if (sel && !this.exclude.sel) chips.push(["sel", `✂ selection (lines ${sel.from}–${sel.to})`]);
    const errs = this.errors();
    if (errs.length && $("#optCtxErr").checked && !this.exclude.err) chips.push(["err", `⚠ ${errs.length} compile error${errs.length > 1 ? "s" : ""}`]);
    this.mentions($("#chatText").value).forEach(p => chips.push([null, "@ " + p]));
    $("#chatCtx").innerHTML = chips.map(([k, t]) => `<span>${esc(t)}${k ? `<button data-ex="${k}" title="Don't send">×</button>` : ""}</span>`).join("");
    $("#chatHint").textContent = this.ollamaOk === false ? "Ollama is not running" : ($("#modelSelect").value || "");
  },

  async buildContext(userText, extra = {}) {
    const parts = [];
    const maxChars = Math.max(6000, (+$("#optCtx").value || 16384) * 2);
    parts.push(`[Project "${App.proj}" — main document: ${App.settings.main}; compiler: ${App.settings.engine}]`);
    parts.push(`[Project files: ${App.files.filter(f => f.type === "file").map(f => f.path).slice(0, 120).join(", ")}]`);
    const attached = [];
    if (Editor.current && Editor.isText(Editor.current) && ($("#optCtxFile").checked || extra.forceFile) && !this.exclude.file) {
      const text = Editor.cm.getValue(), cur = Editor.cm.getCursor().line + 1;
      let body = text, note = "";
      if (text.length > maxChars * 0.6) {
        const idx = Editor.cm.indexFromPos(Editor.cm.getCursor()), half = Math.floor(maxChars * 0.3);
        const s = Math.max(0, idx - half), e = Math.min(text.length, idx + half);
        body = text.slice(s, e); note = ` (excerpt around the cursor, characters ${s}–${e} of ${text.length})`;
      }
      parts.push(`[Current file: ${Editor.current}${note}; cursor on line ${cur}]\n\`\`\`latex\n${body}\n\`\`\``);
      attached.push(Editor.current);
    }
    const sel = this.selectionInfo();
    if (sel && !this.exclude.sel) parts.push(`[Selected text in ${Editor.current}, lines ${sel.from}–${sel.to}]\n\`\`\`latex\n${sel.text}\n\`\`\``);
    const errs = this.errors();
    if (errs.length && ($("#optCtxErr").checked || extra.forceErr) && !this.exclude.err) {
      const lines = [];
      for (const e of errs.slice(0, 12)) {
        let snippet = "";
        if (e.file && e.line) {
          try {
            const t = (await Editor.getContent(e.file)).split("\n");
            const a = Math.max(0, e.line - 4), b = Math.min(t.length, e.line + 3);
            snippet = "\n" + t.slice(a, b).map((l, i) => `${a + i + 1 === e.line ? ">>" : "  "} ${l}`).join("\n");
            if (!attached.includes(e.file) && (extra.attachErrFiles)) attached.push(e.file);
          } catch { }
        }
        lines.push(`- ${e.file || "?"}${e.line ? ":" + e.line : ""}: ${e.message}${e.context ? "\n  log: " + e.context.split("\n").slice(0, 3).join(" | ") : ""}${snippet}`);
      }
      parts.push(`[Compile errors from the last build]\n${lines.join("\n")}\n(Lines marked >> are where LaTeX reported the error. Line markers are NOT part of the file.)`);
    }
    const mentioned = this.mentions(userText).concat(extra.files || []).concat(extra.attachErrFiles ? attached.filter(p => p !== Editor.current) : []);
    for (const p of [...new Set(mentioned)]) {
      if (p === Editor.current && attached.includes(p) && !extra.files) continue;
      try {
        let t = await Editor.getContent(p);
        if (t.length > maxChars * 0.4) t = t.slice(0, maxChars * 0.4) + "\n% … (truncated)";
        parts.push(`[Attached file: ${p}]\n\`\`\`latex\n${t}\n\`\`\``);
      } catch { }
    }
    return parts.join("\n\n");
  },

  /* ---------- sending */
  async send(text, extra = {}) {
    text = (text !== undefined ? text : $("#chatText").value).trim();
    if (!text || this.busy) return;
    if ($("#chatPane").hidden) this.toggle(true);
    const model = $("#modelSelect").value;
    if (!model) {
      await this.refreshModels();
      if (!$("#modelSelect").value) { this.renderAll(); toast("No local AI model available — see the setup steps in the chat panel.", true); return; }
    }
    $("#chatText").value = "";
    await Editor.saveAll().catch(() => { });
    let ctx;
    try { ctx = await this.buildContext(text, extra); }
    catch (e) { toast("Could not prepare the message: " + (e && e.message || e), true); return; }
    const note = [Editor.current && !this.exclude.file && $("#optCtxFile").checked ? Editor.current : null,
      this.selectionInfo() && !this.exclude.sel ? "selection" : null,
      this.errors().length && !this.exclude.err && $("#optCtxErr").checked ? this.errors().length + " errors" : null,
      ...this.mentions(text)].filter(Boolean).join(", ");
    this.messages.push({ role: "user", content: text, note });
    this.exclude = { file: false, sel: false, err: false };
    const reply = { role: "assistant", content: "", think: "" };
    this.messages.push(reply);
    this.renderAll();
    const el = $("#chatMessages").lastElementChild;
    const history = this.messages.slice(0, -2).slice(-10).map(m => ({ role: m.role, content: m.content }));
    const payload = {
      model: $("#modelSelect").value,
      messages: [{ role: "system", content: SYSTEM_PROMPT }, ...history, { role: "user", content: ctx + "\n\n[User request]\n" + text }],
      options: { temperature: +$("#optTemp").value || 0.2, num_ctx: +$("#optCtx").value || 16384 },
      keep_alive: "30m",
    };
    this.busy = true; this.ctrl = new AbortController();
    $("#btnChatStop").hidden = false; $("#btnChatSend").disabled = true;
    let raf = 0;
    const paint = () => { raf = 0; this.renderAssistant(el, reply, false); const box = $("#chatMessages"); if (box.scrollHeight - box.scrollTop - box.clientHeight < 160) box.scrollTop = box.scrollHeight; };
    try {
      const r = await fetch("/api/ollama/chat", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload), signal: this.ctrl.signal });
      if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || r.statusText); }
      const reader = r.body.getReader(), dec = new TextDecoder();
      let buf = "";
      for (; ;) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += dec.decode(value, { stream: true });
        let nl;
        while ((nl = buf.indexOf("\n")) >= 0) {
          const line = buf.slice(0, nl).trim(); buf = buf.slice(nl + 1);
          if (!line) continue;
          let j; try { j = JSON.parse(line); } catch { continue; }
          if (j.error) throw new Error(j.error);
          if (j.message) { reply.content += j.message.content || ""; reply.think += j.message.thinking || ""; }
          if (j.done && j.eval_count) reply.stats = `${j.eval_count} tokens · ${(j.eval_count / (j.eval_duration / 1e9)).toFixed(1)} tok/s`;
          if (!raf) raf = requestAnimationFrame(paint);
        }
      }
    } catch (e) {
      if (e.name === "AbortError") reply.content += "\n\n*(stopped)*";
      else reply.error = e.message;
    } finally {
      this.busy = false; this.ctrl = null;
      $("#btnChatStop").hidden = true; $("#btnChatSend").disabled = false;
      this.renderAssistant(el, reply, true);
      $("#chatMessages").scrollTop = $("#chatMessages").scrollHeight;
      this.persist();
      this.updateCtx();
      if (!reply.error && $("#optAutoFix").checked && el._edits && el._edits.length) this.applyEdits(el._edits, false, extra.recompile);
    }
  },

  quick(kind) {
    const sel = this.selectionInfo();
    const need = () => { toast("Select some text in the editor first."); return false; };
    const prefill = t => { if ($("#chatPane").hidden) this.toggle(true); const ta = $("#chatText"); ta.value = t; ta.focus(); ta.setSelectionRange(t.length, t.length); this.updateCtx(); };
    switch (kind) {
      case "fix": {
        if (!this.errors().length) { toast(App.lastCompile ? "No compile errors to fix 🎉" : "Compile first."); return; }
        return this.send("Fix the compile errors. Briefly explain each cause, then give SEARCH/REPLACE blocks that fix them.", { forceErr: true, forceFile: true, attachErrFiles: true, recompile: true });
      }
      case "explain": return sel ? this.send("Explain what the selected LaTeX does, in plain language.") : need();
      case "improve": return sel ? this.send("Improve the clarity, grammar and academic style of the selected text without changing its meaning, citations, labels, math or LaTeX commands. Give one SEARCH/REPLACE block whose SEARCH part is exactly the selected text.") : need();
      case "table": return prefill("Make a publication-quality booktabs table (with caption and label) from this data:\n");
      case "equation": return prefill("Write the LaTeX (amsmath) for this equation: ");
      case "bibtex": return prefill("Convert this reference into a BibTeX entry with a sensible key (do not invent missing fields):\n");
      case "convert": return prefill("Convert this text (from Word/Markdown/plain text) into clean LaTeX, keeping the structure:\n");
      case "figure": return prefill("Write LaTeX for a figure: ");
    }
  },
  fixIssue(issue) {
    if (!issue) return;
    this.send(`Fix this ${issue.level}: "${issue.message}"${issue.file ? ` in ${issue.file}${issue.line ? " line " + issue.line : ""}` : ""}. Explain briefly, then give SEARCH/REPLACE blocks.`,
      { forceErr: true, forceFile: true, attachErrFiles: true, files: issue.file && issue.file !== Editor.current ? [issue.file] : [], recompile: true });
  },
  askAboutSelection() {
    if ($("#chatPane").hidden) this.toggle(true);
    const ta = $("#chatText");
    if (!ta.value) ta.value = "About the selected text: ";
    ta.focus(); ta.setSelectionRange(ta.value.length, ta.value.length);
    this.updateCtx();
  },

  /* ---------- rendering */
  renderAll() {
    const box = $("#chatMessages");
    box.innerHTML = "";
    if (!this.messages.length) {
      const ok = this.ollamaOk, has = this.models.length;
      box.innerHTML = `<div class="welcome"><h3>✦ Your offline LaTeX assistant</h3>
        ${ok === false ? `<p><b>Ollama isn't running.</b> To enable the assistant (one-time setup, needs internet once):</p>
          <ol><li>Install Ollama from <code>ollama.com</code></li><li>Open a terminal and run<br><code>ollama pull qwen2.5-coder:7b</code></li><li>Reopen this panel.</li></ol>
          <p class="hint">After that, everything runs on your computer with no internet.</p>`
          : ok && !has ? `<p>Ollama is running but has no models. Run <code>ollama pull qwen2.5-coder:7b</code> (≈4.7 GB, good for LaTeX) or <code>ollama pull qwen2.5-coder:3b</code> for slower PCs.</p>` : ""}
        <p>I can see your current file, your selection and your compile errors. Try:</p>
        <ul><li>“Fix the compile errors” (or click 🩹)</li><li>“Add a table of patient characteristics after the Methods section”</li>
        <li>“Convert this paragraph to two columns”</li><li>Select text → “Make this more concise”</li><li>Type <code>@references.bib</code> to include another file</li></ul>
        <p class="hint">Edits come back as change blocks you can preview, apply, and undo with ${MOD_KEY}+Z.</p></div>`;
      return;
    }
    for (const m of this.messages) {
      const d = document.createElement("div");
      if (m.role === "user") {
        d.className = "msg user";
        d.innerHTML = esc(m.content) + (m.note ? `<div class="att">📎 ${esc(m.note)}</div>` : "");
      } else this.renderAssistant(d, m, true);
      box.appendChild(d);
    }
    box.scrollTop = box.scrollHeight;
  },

  renderAssistant(el, m, final) {
    el.className = "msg assistant" + (final ? "" : " typing");
    let text = m.content || "";
    let think = m.think || "";
    // <think> … </think> from reasoning models
    text = text.replace(/<think>([\s\S]*?)(<\/think>|$)/, (_, t) => { think += t; return ""; });
    const edits = [], codes = [];
    // complete edit blocks
    text = text.replace(/<{5,9} ?SEARCH[ \t]*([^\n]*)\n([\s\S]*?)\n?={5,9}[ \t]*\n([\s\S]*?)\n?>{5,9} ?REPLACE[^\n]*/g, (_, file, s, r) => {
      edits.push({ file: (file || "").trim().replace(/^[`"']|[`"']$/g, "") || Editor.current, search: s, replace: r });
      return `\u0000E${edits.length - 1}\u0000`;
    });
    // unfinished edit block while streaming
    text = text.replace(/<{5,9} ?SEARCH[\s\S]*$/, () => final ? "" : "\u0000P\u0000");
    // fenced code
    text = text.replace(/```([\w+-]*)[^\n]*\n([\s\S]*?)(```|$)/g, (all, lang, body, close) => {
      if (/^\s*(\u0000E\d+\u0000\s*)+$/.test(body)) return body.trim();
      if (!close && final) body = body.replace(/\s+$/, "");
      codes.push({ lang, code: body.replace(/\n$/, "") });
      return `\u0000C${codes.length - 1}\u0000`;
    });
    let html = mdLite(text);
    html = html.replace(/\u0000E(\d+)\u0000/g, (_, i) => {
      const e = edits[+i];
      return `<div class="editblock" data-e="${i}"><div class="cb-head">✎ Edit <b>${esc(e.file)}</b>
        <div class="spacer"></div>${final ? `<button class="sec" data-act="preview">Preview</button><button data-act="apply">Apply</button>` : ""}</div>
        <pre class="diff">${Diff.render(Diff.diffLines(e.search, e.replace), 2)}</pre></div>`;
    });
    html = html.replace(/\u0000C(\d+)\u0000/g, (_, i) => {
      const c = codes[+i];
      return `<div class="codeblock" data-c="${i}"><div class="cb-head">${esc(c.lang || "code")}<div class="spacer"></div>
        ${final ? `<button data-act="insert">Insert at cursor</button><button data-act="replsel">Replace selection</button><button data-act="replfile">Replace file…</button><button data-act="newfile">New file…</button><button data-act="copy">Copy</button>` : ""}</div><pre>${esc(c.code)}</pre></div>`;
    });
    html = html.replace(/\u0000P\u0000/g, `<div class="editblock"><div class="cb-head">✎ Writing an edit…</div></div>`);
    if (think.trim()) html = `<details class="hint"><summary>Reasoning</summary><div style="white-space:pre-wrap">${esc(think.trim())}</div></details>` + html;
    if (edits.length > 1 && final) html += `<div class="editblock"><div class="cb-head">${edits.length} edits<div class="spacer"></div><button class="sec" data-act="previewall">Preview all</button><button data-act="applyall">Apply all</button><button data-act="applyall-compile">Apply all &amp; recompile</button></div></div>`;
    else if (edits.length === 1 && final) html += `<div class="row" style="margin-top:4px"><button class="btn sm" data-act="applyall-compile">Apply &amp; recompile</button></div>`;
    if (m.error) html += `<div class="msg error">⚠ ${esc(m.error)}</div>`;
    if (m.stats && final) html += `<div class="hint" style="margin-top:4px">${esc(m.stats)}</div>`;
    el.innerHTML = html || (final ? "<i class='hint'>(empty reply)</i>" : "");
    el._edits = edits; el._codes = codes;
  },

  async onBlockClick(e) {
    const b = e.target.closest("[data-act]"); if (!b) return;
    const msg = b.closest(".msg"); if (!msg) return;
    const act = b.dataset.act;
    if (["apply", "preview"].includes(act)) {
      const slot = b.closest("[data-e]");
      const ed = msg._edits && slot && msg._edits[+slot.dataset.e];
      if (!ed) return;
      const ok = await this.applyEdits([ed], act === "preview");
      if (ok) b.closest(".cb-head").innerHTML += ` <span class="applied">✓ applied</span>`;
      return;
    }
    if (act.startsWith("applyall") || act === "previewall") {
      if (!msg._edits || !msg._edits.length) return;
      await this.applyEdits(msg._edits, act === "previewall", act === "applyall-compile");
      return;
    }
    const slot = b.closest("[data-c]");
    const c = msg._codes && slot && msg._codes[+slot.dataset.c];
    if (!c) return;
    const cm = Editor.cm;
    if (act === "copy") {
      navigator.clipboard.writeText(c.code)
        .then(() => toast("Copied"))
        .catch(() => toast("Copy failed — your browser blocked clipboard access.", true));
      return;
    }
    if (act === "newfile") {
      const name = await Modal.prompt("Save as new file", c.lang === "bibtex" || /^@\w+\{/.test(c.code) ? "references.bib" : "new-file.tex");
      if (!name) return;
      if (App.files.some(f => f.path === name)) {
        if (!await Modal.confirm("File exists", `${name} exists. Append to the end of it?`, "Append")) return;
        const t = await Editor.getContent(name);
        await Editor.setContent(name, t.replace(/\s*$/, "\n\n") + c.code + "\n", true);
      } else { await api(P("new"), { body: { path: name, content: c.code + "\n" } }); await refreshTree(); }
      Editor.open(name); refreshSymbols(); return;
    }
    if (!Editor.current || !Editor.isText(Editor.current)) { toast("Open a text file first."); return; }
    if (act === "insert") { cm.replaceRange(c.code, cm.getCursor("to")); cm.focus(); toast(`Inserted (${MOD_KEY}+Z to undo)`); }
    if (act === "replsel") {
      if (!cm.somethingSelected()) { toast("Select the text to replace in the editor first."); return; }
      cm.replaceSelection(c.code, "around"); cm.focus(); toast(`Replaced selection (${MOD_KEY}+Z to undo)`);
    }
    if (act === "replfile") {
      const old = cm.getValue();
      this.previewModal([{ file: Editor.current, old, neu: c.code.endsWith("\n") ? c.code : c.code + "\n" }], false);
    }
  },

  /* ---------- applying SEARCH/REPLACE edits */
  locate(text, search) {
    if (search === "") return null;
    let i = text.indexOf(search);
    if (i >= 0) return [i, i + search.length];
    // tolerate whitespace differences line-by-line
    const tl = text.split("\n"), sl = search.split("\n").filter((l, k, arr) => !(k === arr.length - 1 && l.trim() === ""));
    const norm = s => s.trim().replace(/\s+/g, " ");
    const sn = sl.map(norm);
    for (let a = 0; a + sn.length <= tl.length; a++) {
      let ok = true;
      for (let k = 0; k < sn.length && ok; k++) ok = norm(tl[a + k]) === sn[k];
      if (ok) {
        const start = tl.slice(0, a).join("\n").length + (a ? 1 : 0);
        const end = start + tl.slice(a, a + sn.length).join("\n").length;
        return [start, end];
      }
    }
    // ignore blank lines entirely
    const sNon = sn.filter(Boolean);
    if (!sNon.length) return null;
    for (let a = 0; a < tl.length; a++) {
      if (norm(tl[a]) !== sNon[0]) continue;
      let k = 0, b = a;
      while (b < tl.length && k < sNon.length) { const t = norm(tl[b]); if (t === sNon[k]) k++; else if (t) break; b++; }
      if (k === sNon.length) {
        const start = tl.slice(0, a).join("\n").length + (a ? 1 : 0);
        return [start, start + tl.slice(a, b).join("\n").length];
      }
    }
    return null;
  },

  async computeEdits(edits) {
    const byFile = new Map(), failed = [];
    for (const ed of edits) {
      const file = ed.file || Editor.current;
      if (!byFile.has(file)) {
        const exists = App.files.some(f => f.path === file);
        byFile.set(file, { file, old: exists ? await Editor.getContent(file) : "", neu: null, exists });
      }
      const f = byFile.get(file);
      let cur = f.neu !== null ? f.neu : f.old;
      if (ed.search.trim() === "") {
        cur = f.exists || cur ? cur.replace(/\s*$/, "\n") + ed.replace + "\n" : ed.replace + "\n";
      } else {
        const loc = this.locate(cur, ed.search);
        if (!loc) { failed.push(ed); continue; }
        cur = cur.slice(0, loc[0]) + ed.replace + cur.slice(loc[1]);
      }
      f.neu = cur;
    }
    return { changes: [...byFile.values()].filter(f => f.neu !== null && f.neu !== f.old), failed };
  },

  async applyEdits(edits, preview, recompile) {
    const { changes, failed } = await this.computeEdits(edits);
    if (failed.length) toast(`${failed.length} edit(s) couldn't be matched to the current text — the file may have changed. Ask the assistant to retry.`, true);
    if (!changes.length) return false;
    if (preview) { this.previewModal(changes, recompile); return false; }
    await this.commit(changes, recompile);
    return true;
  },
  async commit(changes, recompile) {
    for (const c of changes) await Editor.setContent(c.file, c.neu, true);
    if (changes[0] && changes[0].file !== Editor.current) await Editor.open(changes[0].file);
    toast(`Applied changes to ${changes.map(c => c.file).join(", ")} — ${MOD_KEY}+Z to undo`);
    refreshSymbols();
    if (recompile) compile();
  },
  previewModal(changes, recompile) {
    const body = changes.map(c => `<h4 style="margin:6px 0">${esc(c.file)}${c.exists === false ? " (new file)" : ""}</h4><pre class="diff" style="border:1px solid var(--line);border-radius:6px;max-height:none">${Diff.render(Diff.diffLines(c.old, c.neu), 3)}</pre>`).join("");
    Modal.open({
      title: "Review changes", wide: true, body,
      buttons: [{ label: "Cancel" }, { label: "Apply", primary: !recompile, onClick: () => this.commit(changes, false) },
        { label: "Apply & recompile", primary: !!recompile, onClick: () => this.commit(changes, true) }],
    });
  },
};

/* minimal, safe markdown → HTML for assistant replies (code is handled separately) */
function mdLite(src) {
  const lines = src.split("\n");
  let html = "", list = null, para = [];
  const inline = s => esc(s)
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<b>$1</b>")
    .replace(/(^|[^*\w])\*([^*\n]+)\*(?!\w)/g, "$1<i>$2</i>")
    .replace(/\u0000/g, "\u0000");
  const flushP = () => { if (para.length) { html += "<p>" + para.map(inline).join("<br>") + "</p>"; para = []; } };
  const flushL = () => { if (list) { html += `<${list.t}>${list.items.map(i => "<li>" + inline(i) + "</li>").join("")}</${list.t}>`; list = null; } };
  for (const raw of lines) {
    const line = raw.replace(/\s+$/, "");
    if (/^\u0000[ECP]\d*\u0000$/.test(line.trim())) { flushP(); flushL(); html += line.trim(); continue; }
    let m;
    if ((m = /^#{1,6}\s+(.*)/.exec(line))) { flushP(); flushL(); html += `<h4>${inline(m[1])}</h4>`; continue; }
    if ((m = /^\s*[-*•]\s+(.*)/.exec(line))) { flushP(); if (!list || list.t !== "ul") { flushL(); list = { t: "ul", items: [] }; } list.items.push(m[1]); continue; }
    if ((m = /^\s*\d+[.)]\s+(.*)/.exec(line))) { flushP(); if (!list || list.t !== "ol") { flushL(); list = { t: "ol", items: [] }; } list.items.push(m[1]); continue; }
    if (!line.trim()) { flushP(); flushL(); continue; }
    if (list && /^\s{2,}/.test(raw)) { list.items[list.items.length - 1] += " " + line.trim(); continue; }
    flushL(); para.push(line);
  }
  flushP(); flushL();
  // placeholders may sit inside paragraphs
  return html.replace(/<p>(\u0000[ECP]\d*\u0000)<\/p>/g, "$1");
}
