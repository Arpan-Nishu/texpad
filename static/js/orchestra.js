/* Google PaperOrchestra (arXiv:2604.05018) Studio UI Module for TeXPad v4.0 */
(() => {
  "use strict";

  const q = (root, sel) => root.querySelector(sel);

  function fmtNum(v, d = 1) {
    const n = Number(v);
    return Number.isFinite(n) ? n.toFixed(d) : "—";
  }

  function decisionBadge(dec) {
    const d = String(dec || "");
    const cls = d.includes("Strong Accept") || d === "Accept"
      ? "orch-badge-ok"
      : (d.includes("Weak Accept") || d.includes("Borderline") ? "orch-badge-warn" : "orch-badge-fail");
    return `<span class="orch-badge ${cls}">${esc(d || "Pending")}</span>`;
  }

  const PaperOrchestraUI = {
    _bound: false,

    init() {
      if (this._bound) return;
      this._bound = true;
      ["#btnHomeOrchestra", "#btnTopOrchestra", "#btnToolOrchestra"].forEach(sel => {
        const el = document.querySelector(sel);
        if (el) {
          el.addEventListener("click", () => {
            const proj = (typeof App !== "undefined" && App.proj) ? App.proj : "";
            this.open(proj);
          });
        }
      });
    },

    async _loadProjects() {
      let projs = [];
      try {
        projs = (await api("projects")).filter(
          p => !String(p.name || "").startsWith("TeXPad-all-projects") &&
               String(p.category || "").toLowerCase() !== "workspace"
        );
      } catch {
        projs = (typeof Home !== "undefined" && Array.isArray(Home.list)) ? Home.list : [];
      }
      return projs;
    },

    async open(initialProj = "") {
      const projs = await this._loadProjects();
      const activeProj = initialProj && projs.some(p => p.name === initialProj)
        ? initialProj
        : ((typeof App !== "undefined" && App.proj && projs.some(p => p.name === App.proj)) ? App.proj : (projs[0]?.name || ""));

      const projOpts = projs.map(p =>
        `<option value="${esc(p.name)}" ${p.name === activeProj ? "selected" : ""}>[${esc(p.category || "Doc")}] ${esc(p.name)}</option>`
      ).join("");

      const body = document.createElement("div");
      body.className = "orch-wrap";
      body.innerHTML = `
        <div class="orch-banner">
          <div class="orch-banner-title">Google PaperOrchestra (arXiv:2604.05018) + PaperBanana + AgentReview</div>
          <div class="orch-banner-sub">
            5-Agent Orchestration (Outline → Verified Literature ‖ PaperBanana Plots → 14 pt Royal Academic LaTeX → Monotonic Accept/Revert Loop) with Zero Fabricated Data.
          </div>
        </div>

        <div class="orch-tabs" id="orchTabs">
          <button type="button" class="orch-tab active" data-otab="pipeline">1. 5-Agent Pipeline</button>
          <button type="button" class="orch-tab" data-otab="bench">2. PaperWritingBench &amp; Refiner</button>
          <button type="button" class="orch-tab" data-otab="history">3. Run History &amp; Backends</button>
        </div>

        <div class="orch-pane" id="orchPanePipeline">
          <div class="orch-stepper" id="orchStepper">
            <span class="orch-step" data-ostage="1">1. Outline JSON</span>
            <span class="orch-step" data-ostage="2">2. Grounded Lit</span>
            <span class="orch-step" data-ostage="3">3. PaperBanana</span>
            <span class="orch-step" data-ostage="4">4. 14 pt Royal LaTeX</span>
            <span class="orch-step" data-ostage="5">5. AgentReview + 44-Gate</span>
          </div>
          <div class="orch-grid-2">
            <div>
              <label class="orch-lbl">Target TeXPad Project (or New Project Name)</label>
              <input id="orchRunProject" class="input" list="orchProjDatalist" value="${esc(activeProj)}" placeholder="Enter or pick project name…" />
              <datalist id="orchProjDatalist">
                ${projs.map(p => `<option value="${esc(p.name)}"></option>`).join("")}
              </datalist>
            </div>
            <div>
              <label class="orch-lbl">Target Venue Template Profile</label>
              <select id="orchRunVenue" class="input">
                <option value="IEEEtran">IEEE Transactions (IEEEtran · Dual-Corresponding Authors)</option>
                <option value="ICLR">ICLR Conference Profile</option>
                <option value="CVPR">CVPR Conference Profile</option>
                <option value="NeurIPS">NeurIPS Conference Profile</option>
                <option value="Nature">Nature Portfolio Profile</option>
                <option value="IITG_PhD_Thesis">IITG PhD Thesis / Synopsis Monograph Profile</option>
                <option value="IITG_SoAS">IITG SoAS Seminar Report Profile</option>
                <option value="IITG_OES_Capstone">IITG OES Capstone Charter Profile</option>
              </select>
            </div>
            <div>
              <label class="orch-lbl">Manuscript Title (optional; inferred if empty)</label>
              <input id="orchRunTitle" class="input" placeholder="e.g., Agentic Verification for Rheumatoid Arthritis Evidence Synthesis" />
            </div>
            <div class="orch-grid-2" style="gap:8px">
              <div>
                <label class="orch-lbl">Output .tex Filename</label>
                <input id="orchRunFilename" class="input" value="orchestra_manuscript.tex" />
              </div>
              <div>
                <label class="orch-lbl">Reasoning Backend</label>
                <select id="orchRunBackend" class="input">
                  <option value="auto" selected>Auto (Live LLM or Offline)</option>
                  <option value="deterministic_offline">Deterministic Offline (Zero Key)</option>
                  <option value="gemini">Google Gemini API</option>
                  <option value="ollama">Local Ollama</option>
                  <option value="openai">OpenAI API</option>
                </select>
              </div>
            </div>
          </div>

          <div class="orch-grid-2" style="margin-top:8px">
            <div>
              <label class="orch-lbl">Research Idea Summary &amp; Hypotheses</label>
              <textarea id="orchRunIdea" class="input orch-ta" rows="4" placeholder="State the scientific problem, testable hypothesis, methodological pipeline, and evaluation criteria…"></textarea>
            </div>
            <div>
              <label class="orch-lbl">Verified Experimental Logs (CSV / Key=Value / JSON · Zero Fabrication)</label>
              <textarea id="orchRunLogs" class="input orch-ta" rows="4" placeholder="Method,F1_Score,Recall\nBaseline RAG,78.4,74.0\nMulti-Agent Verifier,94.2,91.8"></textarea>
            </div>
          </div>

          <div class="orch-ctrl-row">
            <label class="orch-chk"><input type="checkbox" id="orchChkCreate" /> Create project if absent</label>
            <label class="orch-chk"><input type="checkbox" id="orchChkWeb" /> Query Semantic Scholar API</label>
            <label class="orch-chk"><input type="checkbox" id="orchChkDocx" /> Export Royal .docx</label>
            <label class="orch-chk">Refine Rounds:
              <select id="orchRunRounds" class="input" style="width:64px;padding:3px 6px">
                <option value="1">1</option>
                <option value="2" selected>2</option>
                <option value="3">3</option>
                <option value="4">4</option>
              </select>
            </label>
            <div class="spacer"></div>
            <button type="button" class="btn primary" id="orchBtnRunPipeline">🎼 Execute 5-Agent Pipeline</button>
          </div>

          <div id="orchRunOut" class="orch-result-box">
            Configure target project, research notes, and logged metrics, then execute the 5-agent PaperOrchestra workflow.
          </div>
        </div>

        <div class="orch-pane" id="orchPaneBench" hidden>
          <div class="orch-grid-3">
            <div>
              <label class="orch-lbl">TeXPad Project</label>
              <select id="orchBenchProj" class="input">
                <option value="">(Use Inline Snippet Below)</option>
                ${projOpts}
              </select>
            </div>
            <div>
              <label class="orch-lbl">Optional Relative .tex Target</label>
              <input id="orchBenchPath" class="input" placeholder="Auto-detect main .tex if empty" />
            </div>
            <div class="orch-grid-2" style="gap:8px">
              <div>
                <label class="orch-lbl">Refine Backend</label>
                <select id="orchRefBackend" class="input">
                  <option value="auto" selected>Auto</option>
                  <option value="deterministic_offline">Deterministic Offline</option>
                  <option value="gemini">Gemini</option>
                  <option value="ollama">Ollama</option>
                  <option value="openai">OpenAI</option>
                </select>
              </div>
              <div>
                <label class="orch-lbl">Rounds</label>
                <select id="orchRefRounds" class="input">
                  <option value="1">1</option>
                  <option value="2" selected>2</option>
                  <option value="3">3</option>
                  <option value="4">4</option>
                </select>
              </div>
            </div>
          </div>

          <div style="margin-top:8px">
            <label class="orch-lbl">Optional Raw LaTeX / Prose Snippet (used when project is blank)</label>
            <textarea id="orchBenchRaw" class="input orch-ta" rows="3" placeholder="Paste LaTeX or prose excerpt for standalone PaperWritingBench evaluation…"></textarea>
          </div>

          <div class="orch-ctrl-row">
            <label class="orch-chk"><input type="checkbox" id="orchRefDryRun" checked /> Dry-Run (evaluate candidates in memory without modifying .tex files)</label>
            <div class="spacer"></div>
            <button type="button" class="btn" id="orchBtnEvalBench">📊 Evaluate PaperWritingBench</button>
            <button type="button" class="btn primary" id="orchBtnRunRefine">🔁 Run AgentReview Monotonic Refine</button>
          </div>

          <div id="orchBenchOut" class="orch-result-box">
            Run PaperWritingBench to inspect all 6 evaluation dimensions, simulated ICLR 1–10 score, and monotonic refinement trace.
          </div>
        </div>

        <div class="orch-pane" id="orchPaneHistory" hidden>
          <div class="orch-ctrl-row" style="margin-top:0">
            <span class="orch-lbl" style="margin:0">Detected LLM &amp; Visualization Runtimes + Logged Runs</span>
            <div class="spacer"></div>
            <button type="button" class="btn sm" id="orchBtnRefreshStatus">⟳ Refresh Status</button>
          </div>
          <div id="orchStatusOut" class="orch-result-box">Loading runtime status…</div>
        </div>
      `;

      const paneMap = {
        pipeline: q(body, "#orchPanePipeline"),
        bench: q(body, "#orchPaneBench"),
        history: q(body, "#orchPaneHistory"),
      };

      const renderStatus = async () => {
        const box = q(body, "#orchStatusOut");
        box.innerHTML = "Loading PaperOrchestra runtime and recent run index…";
        try {
          const st = await api("orchestra/status");
          const rt = st.runtime || {};
          const venuesHtml = Object.entries(st.venues || {}).map(([k, v]) =>
            `<li><b>${esc(k)}</b>: ${esc(v.name || "")} (${(v.sections || []).length} sections)</li>`
          ).join("");
          const runs = st.recent_runs || [];
          const runsRows = runs.length
            ? runs.map(r => `
                <tr>
                  <td><code>${esc(r.run_id || "")}</code></td>
                  <td>${esc(r.project || "")}</td>
                  <td>${esc(r.venue || "")}</td>
                  <td>${r.verified_citations ?? 0}</td>
                  <td>${r.figures_rendered ?? 0}</td>
                  <td>${fmtNum(r.baseline_score)} → <b>${fmtNum(r.final_score)}</b></td>
                  <td>${decisionBadge(r.decision)}</td>
                </tr>
              `).join("")
            : `<tr><td colspan="7" style="text-align:center;color:#4A5D75">No persisted PaperOrchestra runs recorded yet.</td></tr>`;

          box.innerHTML = `
            <div class="orch-card-grid">
              <div class="orch-mini-card">
                <small>Active Default Backend</small>
                <b>${esc(rt.active_default || "deterministic_offline")}</b>
                <span>Ollama: ${(rt.ollama_models || []).length ? esc(rt.ollama_models.join(", ")) : "none running"}</span>
              </div>
              <div class="orch-mini-card">
                <small>API Key Providers</small>
                <b>Gemini: ${rt.gemini_configured ? "Ready" : "Offline"} · OpenAI: ${rt.openai_configured ? "Ready" : "Offline"}</b>
                <span>Matplotlib: ${esc(rt.matplotlib_python || "Unavailable")}</span>
              </div>
              <div class="orch-mini-card">
                <small>Evaluation Suite</small>
                <b>PaperWritingBench (6-Dim)</b>
                <span>Monotonic AgentReview Accept / Revert Controller</span>
              </div>
            </div>
            <div style="margin-top:10px">
              <b>Venue Profiles:</b>
              <ul class="orch-list">${venuesHtml}</ul>
            </div>
            <div style="margin-top:10px;overflow:auto">
              <table class="orch-tbl">
                <thead>
                  <tr><th>Run ID</th><th>Project</th><th>Venue</th><th>Refs</th><th>Figs</th><th>Score</th><th>Decision</th></tr>
                </thead>
                <tbody>${runsRows}</tbody>
              </table>
            </div>
          `;
        } catch (err) {
          box.innerHTML = `<span class="orch-err">Failed to load PaperOrchestra status: ${esc(err.message || String(err))}</span>`;
        }
      };

      q(body, "#orchTabs").addEventListener("click", ev => {
        const btn = ev.target.closest("[data-otab]");
        if (!btn) return;
        const tab = btn.dataset.otab;
        body.querySelectorAll("#orchTabs .orch-tab").forEach(b => b.classList.toggle("active", b === btn));
        Object.entries(paneMap).forEach(([k, el]) => {
          el.hidden = k !== tab;
        });
        if (tab === "history") renderStatus();
      });

      q(body, "#orchBtnRefreshStatus").addEventListener("click", renderStatus);

      const setStepper = (mode, activeIdx = 0) => {
        body.querySelectorAll("#orchStepper .orch-step").forEach(el => {
          const st = Number(el.dataset.ostage || 0);
          el.classList.remove("active", "done", "err");
          if (mode === "all_done") {
            el.classList.add("done");
          } else if (mode === "error") {
            if (st < activeIdx) el.classList.add("done");
            else if (st === activeIdx) el.classList.add("err");
          } else if (mode === "running") {
            if (st < activeIdx) el.classList.add("done");
            else if (st === activeIdx) el.classList.add("active");
          }
        });
      };

      const renderBenchCard = (res, titleLabel = "PaperWritingBench Scorecard") => {
        const dims = res.dimensions || {};
        const dimRows = Object.entries(dims).map(([k, v]) => `
          <div class="orch-dim-row">
            <span class="orch-dim-name">${esc(k.replace(/_/g, " "))}</span>
            <div class="orch-bar-bg"><div class="orch-bar-fill" style="width:${Math.max(0, Math.min(100, Number(v) || 0))}%"></div></div>
            <b class="orch-dim-val">${fmtNum(v, 1)}</b>
          </div>
        `).join("");
        const gs = res.gate_summary || {};
        const gTot = Number(gs.total || 0);
        const gPass = Number(gs.passed || 0);
        const gatePillHtml = gTot > 0
          ? `<span class="orch-gate-pill ${gPass === gTot ? "orch-gate-ok" : "orch-gate-warn"}">TeXPad Gates: <b>${gPass}/${gTot}</b></span>`
          : "";
        const rev = res.agent_review || {};
        const listHtml = (arr, emptyMsg) => (arr && arr.length)
          ? `<ul class="orch-list">${arr.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`
          : `<div class="orch-muted">${esc(emptyMsg)}</div>`;

        return `
          <div class="orch-score-head">
            <div>
              <b>${esc(titleLabel)}</b> · <span class="orch-muted">${esc(res.project || "Inline Text")} (${esc(res.target || "inline")})</span>
            </div>
            <div class="orch-score-pills">
              <span class="orch-pill-num">Composite: <b>${fmtNum(res.composite_score, 2)}/100</b></span>
              <span class="orch-pill-num">ICLR Scale: <b>${fmtNum(res.reviewer_score_10, 2)}/10</b></span>
              ${gatePillHtml}
              ${decisionBadge(res.simulated_decision)}
            </div>
          </div>
          <div class="orch-dims">${dimRows}</div>
          <div class="orch-grid-3" style="margin-top:10px">
            <div class="orch-mini-card"><b>Strengths</b>${listHtml(rev.strengths, "None listed.")}</div>
            <div class="orch-mini-card"><b>Weaknesses</b>${listHtml(rev.weaknesses, "Zero weaknesses flagged.")}</div>
            <div class="orch-mini-card"><b>Actionable Revisions</b>${listHtml(rev.actionable_revisions, "No revisions required.")}</div>
          </div>
        `;
      };

      q(body, "#orchBtnRunPipeline").addEventListener("click", async () => {
        const btn = q(body, "#orchBtnRunPipeline");
        const out = q(body, "#orchRunOut");
        const proj = q(body, "#orchRunProject").value.trim();
        if (!proj) {
          toast("Enter or select a target project name.", true);
          return;
        }
        btn.disabled = true;
        let pulseStage = 1;
        setStepper("running", pulseStage);
        const pulseTimer = setInterval(() => {
          pulseStage = Math.min(5, pulseStage + 1);
          setStepper("running", pulseStage);
        }, 1600);
        out.innerHTML = "Executing Stages 1→2‖3→4→5 (Outline, Grounded Literature, PaperBanana Plots, 14 pt LaTeX, AgentReview Loop)…";
        try {
          const res = await api("orchestra/run", {
            body: {
              project: proj,
              venue: q(body, "#orchRunVenue").value,
              title: q(body, "#orchRunTitle").value.trim(),
              target_filename: q(body, "#orchRunFilename").value.trim() || "orchestra_manuscript.tex",
              backend: q(body, "#orchRunBackend").value,
              idea_summary: q(body, "#orchRunIdea").value.trim(),
              experiment_logs: q(body, "#orchRunLogs").value.trim(),
              create_project: q(body, "#orchChkCreate").checked,
              allow_web: q(body, "#orchChkWeb").checked,
              export_docx: q(body, "#orchChkDocx").checked,
              max_refine_rounds: Number(q(body, "#orchRunRounds").value) || 2,
            },
          });
          clearInterval(pulseTimer);
          if (!res.ok) {
            setStepper("error", pulseStage);
            out.innerHTML = `<span class="orch-err">${esc(res.error || "Pipeline failed.")}</span>`;
            return;
          }
          setStepper("all_done");
          const lit = res.literature || {};
          const vis = (res.visuals && res.visuals.visuals) || [];
          const ref = res.refinement || {};
          const visHtml = vis.map(v => {
            const imgUrl = (v.rendered && v.rel_png)
              ? `/api/p/${encodeURIComponent(proj)}/file?path=${encodeURIComponent(v.rel_png)}&raw=1`
              : "";
            return `
              <div class="orch-fig-card">
                ${imgUrl ? `<img class="orch-fig-thumb" src="${imgUrl}" alt="${esc(v.caption || v.figure_id)}" loading="lazy" />` : ""}
                <div style="font-size:12px">
                  <code>${esc(v.rel_pdf || v.figure_id)}</code><br/>
                  Rendered: <b>${v.rendered ? "Yes" : "No"}</b> · Min Font: <b>${fmtNum(v.critic_min_pt, 1)} pt</b> · Black Spans: <b>${v.critic_black_spans ?? 0}</b>
                </div>
              </div>
            `;
          }).join("");
          out.innerHTML = `
            <div class="orch-card-grid">
              <div class="orch-mini-card"><small>Run &amp; Output</small><b>${esc(res.target_tex)}</b><span>Run ID: ${esc(res.run_id)}</span></div>
              <div class="orch-mini-card"><small>Verified Citations</small><b>${lit.verified_count ?? 0} refs</b><span>Bibliography: orchestra_refs.bib</span></div>
              <div class="orch-mini-card"><small>AgentReview Trajectory</small><b>${fmtNum(ref.baseline_score, 2)} → ${fmtNum(ref.final_score, 2)}</b><span>${decisionBadge(ref.final_bench?.simulated_decision)}</span></div>
            </div>
            <div class="orch-ctrl-row" style="margin-top:8px">
              <button type="button" class="btn primary" id="orchBtnOpenEditor">📂 Open Draft in TeXPad Editor</button>
              ${res.docx_path ? `<span class="orch-muted">Word (.docx): <code>${esc(res.docx_path)}</code></span>` : ""}
            </div>
            <div style="margin-top:10px">
              <b>PaperBanana Visual Critic Previews:</b>
              <div class="orch-fig-grid">${visHtml || '<div class="orch-muted">No plots generated.</div>'}</div>
            </div>
            ${ref.final_bench ? `<div style="margin-top:10px">${renderBenchCard(ref.final_bench, "Final PaperWritingBench Evaluation")}</div>` : ""}
          `;
          const openEdBtn = q(out, "#orchBtnOpenEditor");
          if (openEdBtn) {
            openEdBtn.addEventListener("click", () => {
              if (typeof Modal !== "undefined" && Modal.close) Modal.close();
              const targetHash = "#/p/" + encodeURIComponent(proj);
              if (location.hash !== targetHash) {
                location.hash = targetHash;
                setTimeout(() => {
                  if (typeof Editor !== "undefined" && Editor.open && res.target_tex) {
                    Editor.open(res.target_tex).catch(() => {});
                  }
                }, 450);
              } else if (typeof Editor !== "undefined" && Editor.open && res.target_tex) {
                Editor.open(res.target_tex).catch(() => {});
              }
            });
          }
          toast(`PaperOrchestra completed for ${proj}`);
        } catch (err) {
          clearInterval(pulseTimer);
          setStepper("error", pulseStage);
          out.innerHTML = `<span class="orch-err">Pipeline error: ${esc(err.message || String(err))}</span>`;
        } finally {
          btn.disabled = false;
        }
      });

      q(body, "#orchBtnEvalBench").addEventListener("click", async () => {
        const out = q(body, "#orchBenchOut");
        out.innerHTML = "Running PaperWritingBench 6-dimension evaluation…";
        try {
          const res = await api("orchestra/bench", {
            body: {
              project: q(body, "#orchBenchProj").value,
              target_rel: q(body, "#orchBenchPath").value.trim(),
              raw_text: q(body, "#orchBenchRaw").value,
            },
          });
          out.innerHTML = res.ok
            ? renderBenchCard(res, "PaperWritingBench Diagnostic Scorecard")
            : `<span class="orch-err">${esc(res.error || "Evaluation failed.")}</span>`;
        } catch (err) {
          out.innerHTML = `<span class="orch-err">Benchmark error: ${esc(err.message || String(err))}</span>`;
        }
      });

      q(body, "#orchBtnRunRefine").addEventListener("click", async () => {
        const proj = q(body, "#orchBenchProj").value;
        const out = q(body, "#orchBenchOut");
        if (!proj) {
          toast("Select a TeXPad project for monotonic AgentReview refinement.", true);
          return;
        }
        out.innerHTML = "Running Stage-5 AgentReview monotonic accept/revert loop…";
        try {
          const res = await api("orchestra/refine", {
            body: {
              project: proj,
              target_rel: q(body, "#orchBenchPath").value.trim(),
              max_rounds: Number(q(body, "#orchRefRounds").value) || 2,
              backend: q(body, "#orchRefBackend").value,
              dry_run: q(body, "#orchRefDryRun").checked,
            },
          });
          if (!res.ok) {
            out.innerHTML = `<span class="orch-err">${esc(res.error || "Refinement failed.")}</span>`;
            return;
          }
          const rows = (res.history || []).map(h => `
            <tr>
              <td>Round ${h.round}</td>
              <td><b>${esc(h.action || "")}</b></td>
              <td>${esc(h.strategy || "—")}</td>
              <td>${h.compile_ok ? "Yes" : "No"}</td>
              <td>${fmtNum(h.composite_score, 2)}</td>
              <td>${h.delta !== undefined ? (h.delta >= 0 ? "+" : "") + fmtNum(h.delta, 2) : "—"}</td>
              <td>${decisionBadge(h.decision || "")}</td>
            </tr>
          `).join("");
          out.innerHTML = `
            <div style="margin-bottom:8px">
              <b>Monotonic Refinement (${res.dry_run ? "Dry-Run" : "Live Disk"}):</b>
              ${fmtNum(res.baseline_score, 2)} → <b>${fmtNum(res.final_score, 2)}</b>
              · Run ID: <code>${esc(res.run_id || "")}</code>
            </div>
            <table class="orch-tbl">
              <thead><tr><th>Round</th><th>Action</th><th>Strategy</th><th>Compile</th><th>Score</th><th>Delta</th><th>Decision</th></tr></thead>
              <tbody>${rows}</tbody>
            </table>
            ${res.final_bench ? `<div style="margin-top:10px">${renderBenchCard(res.final_bench, "Post-Refinement PaperWritingBench Scorecard")}</div>` : ""}
          `;
        } catch (err) {
          out.innerHTML = `<span class="orch-err">Refinement error: ${esc(err.message || String(err))}</span>`;
        }
      });

      Modal.open({
        title: "🎼 TeXPad v4.0 × Google PaperOrchestra (5-Agent Manuscript Studio)",
        wide: true,
        body,
        buttons: [{ label: "Close", primary: true }],
      });
    },
  };

  window.PaperOrchestraUI = PaperOrchestraUI;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => PaperOrchestraUI.init());
  } else {
    PaperOrchestraUI.init();
  }
})();
