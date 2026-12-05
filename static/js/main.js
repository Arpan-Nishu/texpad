/* Startup: wires menus, category filters, target switcher, live auto-compile pill, layout modes, resizers, theme, shortcuts and routing. */
(function () {
  window.addEventListener("unhandledrejection", e => {
    e.preventDefault();
    const m = e.reason && (e.reason.message || String(e.reason)) || "unknown error";
    if (typeof toast === "function") toast("Action failed: " + m, true);
    console.error("unhandled rejection:", e.reason);
  });

  // ---------- theme
  const setTheme = t => {
    document.documentElement.dataset.theme = t;
    localStorage.setItem("texpad.theme", t);
    if (Editor.cm && App.settings) Editor.applyPrefs(App.settings);
  };
  const toggleTheme = () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");
  document.documentElement.dataset.theme = localStorage.getItem("texpad.theme") ||
    (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");

  Editor.init();
  Viewer.init();
  Chat.init();
  if (window.Studio) Studio.init();
  initTree();
  Logs.init();
  Search.init();
  Outline.init();
  Symbols.init();
  Comments.init();

  // ---------- home
  const _origHomeRender = Home.render.bind(Home);
  Home.render = function () {
    _origHomeRender();
    $$("#projectList tr[data-n]").forEach(tr => {
      const pName = tr.dataset.n;
      const p = (Home.list || []).find(x => x.name === pName);
      const docxBtn = $("[data-a=\"docx\"]", tr);
      if (!docxBtn || !p) return;
      const isPptxOnly = (p.pptxCount > 0) && !(p.texCount > 0) && (p.category || "").toLowerCase() !== "mtp";
      if (isPptxOnly) {
        docxBtn.style.display = "none";
      } else {
        docxBtn.className = "btn sm";
        docxBtn.style.padding = "2px 7px";
        docxBtn.style.fontSize = "12px";
        docxBtn.style.marginRight = "3px";
        docxBtn.textContent = "📝 Word";
        docxBtn.title = "1-Click Download Formatted Royal Academic Word (.docx)";
      }
    });
  };
  $("#homeTheme").onclick = toggleTheme;
  $("#btnNewProject").onclick = () => Home.newProject();
  if ($("#btnVerifyPortfolio")) $("#btnVerifyPortfolio").onclick = () => Home.verifyPortfolio();
  if ($("#btnCorpusSearch")) $("#btnCorpusSearch").onclick = () => Home.openCorpusSearch();
  if ($("#btnToggleRoadmap") && $("#roadmapGrid")) {
    const setRmCollapsed = col => {
      $("#roadmapGrid").hidden = col;
      $("#btnToggleRoadmap").textContent = col ? "▸ Show Roadmap" : "▾ Hide Roadmap";
      localStorage.setItem("texpad.roadmapCollapsed", col ? "1" : "0");
    };
    if (localStorage.getItem("texpad.roadmapCollapsed") === "1") setRmCollapsed(true);
    $("#btnToggleRoadmap").onclick = () => setRmCollapsed(!$("#roadmapGrid").hidden);
    $("#roadmapGrid").addEventListener("click", e => {
      const step = e.target.closest("[data-ms-jump]");
      if (!step) return;
      const msId = step.dataset.msJump || "";
      if (Home.ms === msId) {
        Home.ms = "";
        $$("#roadmapGrid .roadmap-step").forEach(el => el.classList.remove("active-ms"));
      } else {
        Home.ms = msId;
        Home.cat = "all";
        $$("#homeCatTabs button").forEach(b => b.classList.toggle("active", b.dataset.cat === "all"));
        $$("#roadmapGrid .roadmap-step").forEach(el => el.classList.toggle("active-ms", el === step));
      }
      Home.render();
    });
  }
  $("#zipInput").onchange = e => { if (e.target.files[0]) Home.importZip(e.target.files[0]); e.target.value = ""; };
  $("#projectFilter").oninput = () => Home.render();
  if ($("#projectSort")) $("#projectSort").onchange = () => { Home.sortBy = $("#projectSort").value; Home.render(); };
  $("#homeCatTabs").addEventListener("click", e => {
    const b = e.target.closest("[data-cat]"); if (!b) return;
    Home.cat = b.dataset.cat;
    $$("#homeCatTabs button").forEach(x => x.classList.toggle("active", x === b));
    Home.render();
  });
  $("#projectList").addEventListener("click", e => {
    const a = e.target.closest("[data-a]"); if (!a) return;
    Home.action(a.dataset.a, a.closest("tr").dataset.n);
  });

  // ---------- topbar
  $("#btnHome").onclick = async () => { await Editor.saveAll().catch(() => { }); Home.show(); };
  $("#btnTheme").onclick = toggleTheme;
  $("#btnQuickOpen").onclick = () => QuickOpen.open();
  $("#btnAutoCompile").onclick = async () => {
    const next = !App.settings.autoCompile;
    await saveSettings({ autoCompile: next });
    toast(next ? "⚡ Live auto-compile enabled — edits update PDF automatically" : "Live auto-compile paused — press Cmd+S or Recompile to build");
    if (next) compile();
  };
  $("#targetSelect").onchange = async e => {
    const val = e.target.value;
    await setActiveTarget(val, false);
    if (App.files.some(f => f.path === val)) Editor.open(val);
    compile({ main: val });
  };
  $("#btnPinTarget").onclick = async () => {
    const next = !App.settings.pinTarget;
    await saveSettings({ pinTarget: next });
    toast(next ? `Pinned compile target to ${App.activeTarget.split("/").pop()}` : "Unpinned compile target (auto-follows active paper)");
  };
  $("#layoutSwitch").addEventListener("click", e => {
    const b = e.target.closest("[data-layout]");
    if (b) setLayout(b.dataset.layout);
  });

  $("#btnCompile").onclick = () => compile();
  $("#btnStop").onclick = () => api(P("stop"), { body: {} });
  $("#btnLogs").onclick = () => Logs.toggle();
  $("#btnChat").onclick = () => Chat.toggle();
  $("#btnDownload").onclick = () => {
    const r = App.lastCompile;
    const tgt = (r && r.target) || App.activeTarget || App.settings.main;
    const name = (r && r.pdfName) || tgt.split("/").pop().replace(/\.(tex|ltx)$/i, "") + ".pdf";
    location.href = outUrl(name, { main: tgt, download: 1 });
  };
  if ($("#btnDownloadDocx")) {
    $("#btnDownloadDocx").onclick = async () => {
      await Editor.saveAll().catch(() => {});
      const tgt = window.Studio ? Studio.resolveDocxTarget() : (App.activeTarget || App.settings.main || "");
      toast("Generating Royal Academic Word (.docx)…");
      location.href = "/api/" + P("export-docx", tgt ? { main: tgt } : {});
    };
  }
  $("#projTitle").onclick = async () => {
    const n = await Modal.prompt("Rename project", App.proj); if (!n || n === App.proj) return;
    await Editor.saveAll();
    const r = await api("projects/rename", { body: { from: App.proj, to: n } });
    App.proj = r.name; $("#projTitle").textContent = r.name; location.hash = "#/p/" + encodeURIComponent(r.name);
  };

  const menuBtn = (btn, menu) => $(btn).addEventListener("click", e => {
    e.stopPropagation(); const open = $(menu).classList.contains("open"); closeMenus(); if (!open) $(menu).classList.add("open");
  });
  menuBtn("#btnCompileMenu", "#compileMenu");
  if ($("#btnTopOneClickMenu") && $("#oneClickMenu")) {
    menuBtn("#btnTopOneClickMenu", "#oneClickMenu");
    $("#oneClickMenu").addEventListener("click", e => {
      e.stopPropagation();
      const btn = e.target.closest("[data-oc]");
      if (!btn || !window.Studio) return;
      closeMenus();
      const oc = btn.dataset.oc;
      if (oc === "master-file") Studio.runOneClickCorrector({ mode: "master", scope: "auto" });
      else if (oc === "voice-file") Studio.runOneClickCorrector({ mode: "voice_preserving", scope: "auto" });
      else if (oc === "master-project") Studio.runOneClickCorrector({ mode: "master", scope: "project" });
      else if (oc === "voice-project") Studio.runOneClickCorrector({ mode: "voice_preserving", scope: "project" });
    });
  }
  menuBtn("#btnMore", "#moreMenu");
  $("#compileMenu").addEventListener("click", e => e.stopPropagation());
  $("#compileMenu").addEventListener("change", e => { const s = e.target.dataset.set; if (s) saveSettings({ [s]: e.target.checked }); });
  $("#compileMenu").addEventListener("click", async e => {
    const btn = e.target.closest("[data-act]"); if (!btn) return;
    const a = btn.dataset.act;
    closeMenus();
    if (a === "force") compile({ force: true });
    if (a === "clear") {
      await api(P("clear"), { body: { main: App.activeTarget || "" } });
      toast("Cleared cached build files — recompiling cleanly…");
      compile({ force: true });
    }
  });
  $("#moreMenu").addEventListener("click", async e => {
    const btn = e.target.closest("[data-act]"); if (!btn) return;
    const a = btn.dataset.act;
    closeMenus();
    if (a === "quickopen") QuickOpen.open();
    if (a === "export_docx") {
      await Editor.saveAll().catch(() => {});
      const tgt = window.Studio ? Studio.resolveDocxTarget() : (App.activeTarget || App.settings.main || "");
      toast("Generating Royal Academic Word (.docx)…");
      location.href = "/api/" + P("export-docx", tgt ? { main: tgt } : {});
    }
    if (a === "slidestudio") window.open(`/api/p/${encodeURIComponent(App.proj)}/slide-studio.html`, "_blank", "noopener");
    if (a === "vvi") window.open(`/api/p/${encodeURIComponent(App.proj)}/vvi.html`, "_blank", "noopener");
    if (a === "grammarly" && window.Studio) Studio.openGrammarlyModal();
    if (a === "swarm" && window.Studio) Studio.openSwarmModal(App.proj || "");
    if (a === "orchestra" && window.PaperOrchestraUI) PaperOrchestraUI.open(App.proj || "");
    if (a === "toolgrad" && window.ToolGradUI) ToolGradUI.open(App.proj || "");
    if (a === "grapheng" && window.GraphGravitasUI) GraphGravitasUI.open("graph");
    if (a === "pptxaudit" && window.Studio) Studio.openPptxAuditModal();
    if (a === "standards" && window.Studio) Studio.openStandardsModal();
    if (a === "shodhganga" && window.Studio) Studio.openShodhgangaModal();
    if (a === "shodhganga_pack" && window.Studio) Studio.runShodhgangaPackager();
    if (a === "glossary" && window.Studio) Studio.openGlossaryModal();
    if (a === "turnitinstudio" && window.Studio) Studio.openTurnitinStudioModal();
    if (a === "originality") { showPanel("originality"); if (window.Studio) Studio.runAudit(); }
    if (a === "bibdoctor" && window.Studio) Studio.openBibDoctorModal();
    if (a === "csv2table" && window.Studio) Studio.openCsvModal();
    if (a === "pythonlab") showPanel("python");
    if (a === "history") History.open();
    if (a === "label") History.label();
    if (a === "wordcount") wordCount();
    if (a === "export") { await Editor.saveAll(); location.href = "/api/" + P("export"); }
    if (a === "copy") { await Editor.saveAll(); const r = await api("projects/copy", { body: { from: App.proj } }); toast("Created " + r.name); openProject(r.name); }
    if (a === "settings") openSettings();
    if (a === "shortcuts") shortcuts();
  });

  // ---------- statusbar quick editor controls
  if ($("#stWords")) $("#stWords").onclick = () => wordCount();
  if ($("#btnFontDec")) $("#btnFontDec").onclick = () => saveSettings({ fontSize: Math.max(12, (App.settings.fontSize || 14) - 1) });
  if ($("#btnFontInc")) $("#btnFontInc").onclick = () => saveSettings({ fontSize: Math.min(28, (App.settings.fontSize || 14) + 1) });
  if ($("#btnToggleWrap")) $("#btnToggleWrap").onclick = () => saveSettings({ lineWrap: !App.settings.lineWrap });
  document.addEventListener("click", e => { if (!e.target.closest(".menu")) closeMenus(); });

  // ---------- sidebar
  $(".rail").addEventListener("click", e => { const b = e.target.closest("[data-panel]"); if (b) showPanel(b.dataset.panel); });
  $("#btnNewFile").onclick = () => newFile(Editor.current && Editor.current.includes("/") ? Editor.current.slice(0, Editor.current.lastIndexOf("/")) : "");
  $("#btnNewFolder").onclick = () => newFile("", "folder");
  $("#uploadInput").onchange = e => { if (e.target.files.length) uploadFiles([...e.target.files]); e.target.value = ""; };

  // ---------- resizable panes
  $$(".gutter").forEach(g => g.addEventListener("mousedown", e => {
    e.preventDefault();
    const kind = g.dataset.resize;
    const startX = e.clientX;
    const side = $("#sidebar"), ed = $("#editorPane"), pdf = $("#pdfPane"), chat = $("#chatPane");
    const w0 = { side: side.offsetWidth, ed: ed.offsetWidth, pdf: pdf.offsetWidth, chat: chat.offsetWidth };
    g.classList.add("drag");
    document.body.style.cursor = "col-resize";
    $$("iframe, #pdfScroll").forEach(x => x.style.pointerEvents = "none");
    const move = ev => {
      const dx = ev.clientX - startX;
      if (kind === "sidebar") side.style.width = Math.max(160, Math.min(600, w0.side + dx)) + "px";
      if (kind === "pdf") {
        const total = w0.ed + w0.pdf, a = Math.max(200, Math.min(total - 200, w0.ed + dx));
        ed.style.flex = `0 0 ${a}px`; pdf.style.flex = "1 1 0";
      }
      if (kind === "chat") chat.style.width = Math.max(280, Math.min(900, w0.chat - dx)) + "px";
    };
    const up = () => {
      document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up);
      g.classList.remove("drag"); document.body.style.cursor = "";
      $$("iframe, #pdfScroll").forEach(x => x.style.pointerEvents = "");
      Editor.cm.refresh(); Viewer.relayout();
      localStorage.setItem("texpad.layout", JSON.stringify({ side: side.style.width, ed: ed.style.flex, chat: chat.style.width }));
    };
    document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
  }));
  try {
    const l = JSON.parse(localStorage.getItem("texpad.layout") || "{}");
    if (l.side) $("#sidebar").style.width = l.side;
    if (l.ed) { $("#editorPane").style.flex = l.ed; $("#pdfPane").style.flex = "1 1 0"; }
    if (l.chat) $("#chatPane").style.width = l.chat;
  } catch { }

  // ---------- global shortcuts
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !$("#modal").hidden) { Modal.close(); return; }
    if ($("#ide").hidden) return;
    const k = e.key.toLowerCase(), mod = e.ctrlKey || e.metaKey;
    if (mod && k === "p" && !e.shiftKey) { e.preventDefault(); QuickOpen.open(); }
    else if (mod && (k === "enter" || k === "s") && !e.shiftKey) { e.preventDefault(); compile(); }
    else if (mod && e.shiftKey && k === "f") { e.preventDefault(); showPanel("search"); }
    else if (mod && e.shiftKey && k === "a") { e.preventDefault(); Chat.toggle(); }
    else if (mod && e.shiftKey && k === "k") { e.preventDefault(); if (window.Studio) Studio.runOneClickCorrector({ mode: "master", scope: "auto" }); }
  }, true);

  // ---------- safety: save on leave, auto-sync external disk changes on focus
  window.addEventListener("beforeunload", e => {
    const dirty = [...Editor.docs.values()].some(d => !d.doc.isClean(d.gen));
    if (dirty) {
      Editor.saveAll({ keepalive: true }).catch(() => { });
      e.preventDefault(); e.returnValue = "";
    }
  });
  window.addEventListener("focus", debounce(async () => {
    if (!App.proj) return;
    try {
      const r = await api(P("tree", App.showBuildFiles ? { all: 1 } : {}));
      App.files = r.files || [];
      App.targets = r.targets || [];
      App.childMap = r.childMap || {};
      if (r.settings) { App.settings = r.settings; applySettingsUI(); }
      renderTree();
      let changedExternally = false;
      for (const [p, d] of Editor.docs) {
        const f = App.files.find(f => f.path === p);
        if (f && d.doc.isClean(d.gen) && Math.abs(f.mtime - d.mtime) > 0.01) {
          const c = await api(P("file", { path: p }));
          if (c.content !== d.doc.getValue()) {
            await Editor.setContent(p, c.content, false);
            d.gen = d.doc.changeGeneration();
            d.saved = c.content;
            changedExternally = true;
            toast(p.split("/").pop() + " updated on disk — reloaded.");
          }
          d.mtime = c.mtime;
        }
      }
      Editor.renderTabs();
      if (changedExternally && App.settings.autoCompile) compile();
    } catch { }
  }, 300));

  // ---------- routing
  const route = () => {
    const m = /^#\/p\/(.+)$/.exec(location.hash);
    if (m) {
      const name = decodeURIComponent(m[1]);
      if (name !== App.proj) openProject(name).catch(e => { toast(e.message, true); Home.show(); });
    } else if (App.proj !== null || $("#home").hidden) Home.show();
  };
  window.addEventListener("hashchange", route);
  if (/^#\/p\//.test(location.hash)) route(); else Home.show();
})();
