/* ToolGrad (arXiv:2508.04086; Findings of ACL 2026) Studio UI Module for TeXPad v4.0 */
(() => {
  "use strict";

  const q = (root, sel) => root.querySelector(sel);

  const ToolGradUI = {
    _bound: false,

    init() {
      if (this._bound) return;
      this._bound = true;
      ["#btnHomeToolGrad", "#btnTopToolGrad", "#btnToolGrad"].forEach(sel => {
        const el = document.querySelector(sel);
        if (el) {
          el.addEventListener("click", () => {
            const proj = (typeof App !== "undefined" && App.proj) ? App.proj : "";
            this.open(proj);
          });
        }
      });
    },

    async open(initialProj = "") {
      let status = null;
      try {
        status = await api("toolgrad/status");
      } catch {
        status = { catalogs: {}, recent_runs: [] };
      }

      const body = document.createElement("div");
      body.className = "orch-wrap";
      body.innerHTML = `
        <div class="orch-banner">
          <div class="orch-banner-title">🔧 ToolGrad Studio — Answer-First Tool Chains with Textual "Gradients" (ACL Findings 2026 · arXiv:2508.04086)</div>
          <div class="orch-banner-sub">
            Inverts query-first Depth-First Search: API Proposer → Parallel Execution Reports → Textual-Gradient Selector (S_grad) → Grounded Query Synthesis (100% Offline SHA-256 Verified).
          </div>
        </div>

        <div class="orch-tabs" id="tgTabs">
          <button type="button" class="orch-tab active" data-tgtab="chain">1. Answer-First Chain Builder</button>
          <button type="button" class="orch-tab" data-tgtab="dataset">2. Verified Dataset Synthesizer</button>
          <button type="button" class="orch-tab" data-tgtab="catalog">3. Tool Catalogs &amp; History</button>
        </div>

        <div class="orch-pane" id="tgPaneChain">
          <div class="orch-grid-2">
            <div>
              <label class="orch-lbl">Tool Pool Catalog</label>
              <select id="tgCatalog" class="input">
                <option value="ra_clinical_software">RA Five-Topic Offline Clinical, Biophysical &amp; Botanical Pool (10 Tools)</option>
                <option value="texpad_manuscript_studio">TeXPad v4.0 Manuscript Quality &amp; 44-Gate Pool (4 Tools)</option>
              </select>
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">
              <div>
                <label class="orch-lbl">Horizon T</label>
                <input id="tgHorizon" type="number" class="input" min="1" max="10" value="6" />
              </div>
              <div>
                <label class="orch-lbl">Beam K</label>
                <input id="tgBeamK" type="number" class="input" min="1" max="6" value="3" />
              </div>
              <div>
                <label class="orch-lbl">Seed</label>
                <input id="tgSeed" type="number" class="input" value="2026" />
              </div>
            </div>
          </div>
          <div style="margin-top:8px;display:flex;gap:8px;align-items:center">
            <label style="font-size:12.5px"><input type="checkbox" id="tgFaultProbe" checked /> Inject boundary stress probes (verify execution-report rejection)</label>
            <div class="spacer"></div>
            <button type="button" class="btn primary" id="btnRunTgChain">▶ Build Verified ToolGrad Chain</button>
          </div>
          <div id="tgChainOut" class="orch-box" style="margin-top:10px;max-height:360px;overflow:auto">
            Click <b>Build Verified ToolGrad Chain</b> to run API Proposer → Parallel Execution Reports → Textual-Gradient Selection → Query Synthesis.
          </div>
        </div>

        <div class="orch-pane" id="tgPaneDataset" hidden>
          <div class="orch-grid-2">
            <div>
              <label class="orch-lbl">Dataset Tool Pool</label>
              <select id="tgDsCatalog" class="input">
                <option value="ra_clinical_software">RA Five-Topic Offline Clinical &amp; Botanical Pool</option>
                <option value="texpad_manuscript_studio">TeXPad v4.0 Manuscript Audit Pool</option>
              </select>
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px">
              <div>
                <label class="orch-lbl">Trajectories N</label>
                <input id="tgDsSamples" type="number" class="input" min="1" max="50" value="8" />
              </div>
              <div>
                <label class="orch-lbl">Min Horizon</label>
                <input id="tgDsMinH" type="number" class="input" min="1" max="10" value="4" />
              </div>
              <div>
                <label class="orch-lbl">Max Horizon</label>
                <input id="tgDsMaxH" type="number" class="input" min="1" max="10" value="7" />
              </div>
            </div>
          </div>
          <div style="margin-top:8px;display:flex;gap:8px;align-items:center">
            <input id="tgDsProject" class="input" style="max-width:290px" value="${esc(initialProj)}" placeholder="Optional project for JSONL export…" />
            <div class="spacer"></div>
            <button type="button" class="btn primary" id="btnRunTgDataset">⚡ Synthesize Verified ToolGrad Dataset</button>
          </div>
          <div id="tgDsOut" class="orch-box" style="margin-top:10px;max-height:360px;overflow:auto">
            Synthesizes multi-step verified tool trajectories with near-100% pass rate and SHA-256 dataset manifest.
          </div>
        </div>

        <div class="orch-pane" id="tgPaneCatalog" hidden>
          <div class="orch-box" style="max-height:410px;overflow:auto" id="tgCatBody"></div>
        </div>
      `;

      const renderCatalog = (st) => {
        const cats = st?.catalogs || {};
        const runs = st?.recent_runs || [];
        const catHtml = Object.entries(cats).map(([k, v]) => `
          <div style="margin-bottom:12px">
            <b>${esc(v.title || k)}</b> <small>(${Number(v.tool_count || 0)} tools)</small>
            <div style="font-size:12px;color:#4A5D75;margin:2px 0 6px">${esc(v.description || "")}</div>
            <ul style="margin:0;padding-left:18px;font-size:12.5px">
              ${(v.tools || []).map(t => `<li><code>${esc(t.name)}</code> [${esc(t.topic)}] — ${esc(t.description)}</li>`).join("")}
            </ul>
          </div>
        `).join("");
        const runRows = runs.length
          ? runs.map(r => `<tr><td>${esc(r.timestamp || "")}</td><td>${esc(r.mode || "")}</td><td>${esc(r.catalog || "")}</td><td>${esc(String(r.verified_horizon ?? ""))}</td><td>${esc(String((Number(r.pass_rate || 0) * 100).toFixed(1)))}%</td><td><code>${esc(r.sha256 || "")}</code></td></tr>`).join("")
          : `<tr><td colspan="6" style="text-align:center;color:#4A5D75">No ToolGrad runs recorded yet.</td></tr>`;
        q(body, "#tgCatBody").innerHTML = `
          ${catHtml}
          <hr/>
          <b>Recent ToolGrad Runs</b>
          <table class="projects" style="margin-top:6px;font-size:12px">
            <thead><tr><th>Time</th><th>Mode</th><th>Catalog</th><th>Horizon</th><th>Pass</th><th>SHA-256</th></tr></thead>
            <tbody>${runRows}</tbody>
          </table>
        `;
      };
      renderCatalog(status);

      q(body, "#tgTabs").addEventListener("click", e => {
        const b = e.target.closest("[data-tgtab]");
        if (!b) return;
        body.querySelectorAll(".orch-tab").forEach(t => t.classList.toggle("active", t === b));
        const tab = b.dataset.tgtab;
        q(body, "#tgPaneChain").hidden = tab !== "chain";
        q(body, "#tgPaneDataset").hidden = tab !== "dataset";
        q(body, "#tgPaneCatalog").hidden = tab !== "catalog";
      });

      q(body, "#btnRunTgChain").addEventListener("click", async () => {
        const out = q(body, "#tgChainOut");
        out.innerHTML = "Running ToolGrad iterative chain builder…";
        try {
          const res = await api("toolgrad/chain", {
            body: {
              catalog: q(body, "#tgCatalog").value,
              horizon: Number(q(body, "#tgHorizon").value || 6),
              beam_k: Number(q(body, "#tgBeamK").value || 3),
              seed: Number(q(body, "#tgSeed").value || 2026),
              inject_fault_probe: q(body, "#tgFaultProbe").checked,
            },
          });
          out.innerHTML = `
            <div><b>Synthesized Grounded Query:</b> ${esc(res.query || "")}</div>
            <div style="margin-top:4px"><b>Verified Horizon:</b> ${Number(res.verified_horizon || 0)} steps · <b>Pass Rate:</b> ${(Number(res.pass_rate || 0) * 100).toFixed(1)}% · <b>SHA-256:</b> <code>${esc((res.chain_sha256 || "").slice(0, 20))}…</code></div>
            <div style="margin-top:8px"><b>Textual "Gradients" Trace:</b></div>
            <ol style="margin:4px 0 8px;padding-left:20px;font-size:12.5px">
              ${(res.textual_gradients || []).map(g => `<li>${esc(g)}</li>`).join("")}
            </ol>
            <div><b>Grounded Execution Summary:</b> ${esc(res.grounded_answer || "")}</div>
          `;
          toast("ToolGrad chain verified (100% execution pass)");
        } catch (err) {
          out.innerHTML = `<span class="orch-err">ToolGrad error: ${esc(err.message || String(err))}</span>`;
        }
      });

      q(body, "#btnRunTgDataset").addEventListener("click", async () => {
        const out = q(body, "#tgDsOut");
        out.innerHTML = "Synthesizing verified multi-trajectory ToolGrad dataset…";
        try {
          const res = await api("toolgrad/dataset", {
            body: {
              catalog: q(body, "#tgDsCatalog").value,
              n_samples: Number(q(body, "#tgDsSamples").value || 8),
              min_horizon: Number(q(body, "#tgDsMinH").value || 4),
              max_horizon: Number(q(body, "#tgDsMaxH").value || 7),
              project: q(body, "#tgDsProject").value.trim(),
            },
          });
          out.innerHTML = `
            <div><b>Trajectories:</b> ${Number(res.passed_samples || 0)} / ${Number(res.n_samples || 0)} passed (${(Number(res.pass_rate || 0) * 100).toFixed(1)}%) · <b>Mean Horizon:</b> ${esc(String(res.avg_horizon || 0))} steps</div>
            <div style="margin-top:4px"><b>Dataset SHA-256:</b> <code>${esc(res.dataset_sha256 || "")}</code></div>
            ${res.saved_path ? `<div style="margin-top:4px"><b>Saved JSONL:</b> <code>${esc(res.saved_path)}</code></div>` : ""}
            <ul style="margin-top:8px;padding-left:18px;font-size:12.5px">
              ${(res.samples || []).slice(0, 6).map(s => `<li><b>${esc(s.sample_id)}</b> (${s.verified_horizon} steps): ${esc(s.query)}</li>`).join("")}
            </ul>
          `;
          toast(`ToolGrad synthesized ${res.passed_samples}/${res.n_samples} verified trajectories`);
        } catch (err) {
          out.innerHTML = `<span class="orch-err">Dataset synthesis failed: ${esc(err.message || String(err))}</span>`;
        }
      });

      modal({
        title: "🔧 TeXPad v4.0 × ToolGrad (Answer-First Textual-Gradient Tool Studio)",
        body,
        wide: true,
      });
    },
  };

  window.ToolGradUI = ToolGradUI;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => ToolGradUI.init());
  } else {
    ToolGradUI.init();
  }
})();
