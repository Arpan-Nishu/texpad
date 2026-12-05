/* Graph Engineering (arXiv:2608.21156) & Gravitas Invariant Runtime (udaysharmadev/Gravitas) UI for TeXPad v4.0 */
(() => {
  "use strict";

  const q = (root, sel) => root.querySelector(sel);

  const GraphGravitasUI = {
    _bound: false,

    init() {
      if (this._bound) return;
      this._bound = true;
      ["#btnHomeGraphEng", "#btnTopGraphEng", "#btnToolGraphEng"].forEach(sel => {
        const el = document.querySelector(sel);
        if (el) el.addEventListener("click", () => this.open("graph"));
      });
      ["#btnHomeGravitas", "#btnTopGravitas", "#btnToolGravitas"].forEach(sel => {
        const el = document.querySelector(sel);
        if (el) el.addEventListener("click", () => this.open("gravitas"));
      });
    },

    async open(initialTab = "graph") {
      const body = document.createElement("div");
      body.className = "orch-wrap";
      body.innerHTML = `
        <div class="orch-banner">
          <div class="orch-banner-title">🕸 Graph Engineering (arXiv:2608.21156 · arXiv:2609.05774) &amp; ⚖️ Gravitas 6-Invariant Evidence Runtime</div>
          <div class="orch-banner-sub">
            4-Tier System Intelligence DAG Compiler + Ontology P2⊥P1 Firewall + Gravitas Post-Mutation SHA-256 Completion Stop Gate.
          </div>
        </div>

        <div class="orch-tabs" id="ggTabs">
          <button type="button" class="orch-tab ${initialTab === "graph" ? "active" : ""}" data-ggtab="graph">1. 🕸 Graph Engineering DAG &amp; Ontology</button>
          <button type="button" class="orch-tab ${initialTab === "evolve" ? "active" : ""}" data-ggtab="evolve">2. ⚡ Inference-Time Graph Evolution</button>
          <button type="button" class="orch-tab ${initialTab === "gravitas" ? "active" : ""}" data-ggtab="gravitas">3. ⚖️ Gravitas 6-Invariant Stop Gate</button>
        </div>

        <div class="orch-pane" id="ggPaneGraph" ${initialTab === "graph" ? "" : "hidden"}>
          <div style="display:flex;gap:8px;align-items:center">
            <select id="ggPreset" class="input" style="max-width:340px">
              <option value="ra_system">RA Five-Topic System-Intelligence Graph (12 Nodes · 14 Typed Edges)</option>
              <option value="texpad_studio">TeXPad Manuscript &amp; 44-Gate Studio Graph (6 Nodes · 6 Typed Edges)</option>
            </select>
            <button type="button" class="btn primary" id="btnCompileGraph">▶ Compile &amp; Audit System Graph</button>
          </div>
          <div id="ggGraphOut" class="orch-box" style="margin-top:10px;max-height:380px;overflow:auto">
            Click <b>Compile &amp; Audit System Graph</b> to run Kahn topological layering, typed schema verification, and P2⊥P1 firewall audit.
          </div>
        </div>

        <div class="orch-pane" id="ggPaneEvolve" ${initialTab === "evolve" ? "" : "hidden"}>
          <div class="orch-grid-2">
            <div>
              <label class="orch-lbl">Wrist Peak Temperature T_peak (°C, Cap ≤ 41.5 °C)</label>
              <input id="ggTpeak" type="number" step="0.1" class="input" value="40.6" />
            </div>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
              <div>
                <label class="orch-lbl">Wrist Motion ENMO (mg, Cap &lt; 35)</label>
                <input id="ggEnmo" type="number" step="1" class="input" value="18.0" />
              </div>
              <div>
                <label class="orch-lbl">Saaty AHP CR (Cap &lt; 0.10)</label>
                <input id="ggAhpCr" type="number" step="0.01" class="input" value="0.049" />
              </div>
            </div>
          </div>
          <div style="margin-top:8px;display:flex;justify-content:flex-end">
            <button type="button" class="btn primary" id="btnEvolveGraph">⚡ Run Inference-Time Graph Router</button>
          </div>
          <div id="ggEvolveOut" class="orch-box" style="margin-top:10px;max-height:360px;overflow:auto">
            Test dynamic inference-time branch pruning (e.g., set T_peak = 42.1 °C to watch symbolic AI gate prune thermal escalation).
          </div>
        </div>

        <div class="orch-pane" id="ggPaneGravitas" ${initialTab === "gravitas" ? "" : "hidden"}>
          <div style="display:flex;gap:8px;flex-wrap:wrap">
            <button type="button" class="btn primary" id="btnRunGravitasAll">✓ Run Validators &amp; Evaluate Stop Gate</button>
            <button type="button" class="btn" id="btnRefreshGravitas">⟳ Inspect Ledger &amp; 6 Invariants</button>
          </div>
          <div id="ggGravitasOut" class="orch-box" style="margin-top:10px;max-height:380px;overflow:auto">
            Loading Gravitas hash-chained ledger…
          </div>
        </div>
      `;

      q(body, "#ggTabs").addEventListener("click", e => {
        const b = e.target.closest("[data-ggtab]");
        if (!b) return;
        body.querySelectorAll(".orch-tab").forEach(t => t.classList.toggle("active", t === b));
        const tab = b.dataset.ggtab;
        q(body, "#ggPaneGraph").hidden = tab !== "graph";
        q(body, "#ggPaneEvolve").hidden = tab !== "evolve";
        q(body, "#ggPaneGravitas").hidden = tab !== "gravitas";
      });

      q(body, "#btnCompileGraph").addEventListener("click", async () => {
        const out = q(body, "#ggGraphOut");
        out.innerHTML = "Compiling DAG & auditing ontology contracts…";
        try {
          const res = await api("graph-eng/build", { body: { preset: q(body, "#ggPreset").value } });
          out.innerHTML = `
            <div><b>Graph:</b> ${esc(res.graph_name)} · <b>DAG Valid:</b> ${res.is_dag ? "YES" : "NO"} · <b>Ontology Valid:</b> ${res.ontology_valid ? "YES" : "NO"} · <b>P2⊥P1 Firewall:</b> ${res.p2_p1_firewall_intact ? "INTACT" : "BREACH"}</div>
            <div style="margin-top:4px"><b>Nodes:</b> ${res.node_count} · <b>Edges:</b> ${res.edge_count} · <b>Critical Path:</b> ${res.critical_path_length} stages · <b>Parallel Speedup:</b> ${res.parallel_speedup_ratio}×</div>
            <div style="margin-top:8px"><b>Parallel Topological Execution Stages:</b></div>
            <ol style="margin:4px 0 8px;padding-left:20px;font-size:12.5px">
              ${(res.parallel_stages || []).map(s => `<li>Stage ${s.stage}: <code>${esc((s.nodes || []).join(", "))}</code></li>`).join("")}
            </ol>
            <pre style="font-size:11.5px;background:#f4f8fd;padding:8px;border-radius:6px">${esc(res.mermaid || "")}</pre>
          `;
        } catch (err) {
          out.innerHTML = `<span class="orch-err">${esc(err.message || String(err))}</span>`;
        }
      });

      q(body, "#btnEvolveGraph").addEventListener("click", async () => {
        const out = q(body, "#ggEvolveOut");
        try {
          const res = await api("graph-eng/evolve", {
            body: {
              telemetry: {
                t_peak_c: Number(q(body, "#ggTpeak").value || 40.6),
                enmo_mg: Number(q(body, "#ggEnmo").value || 18.0),
                ahp_cr: Number(q(body, "#ggAhpCr").value || 0.049),
              },
            },
          });
          out.innerHTML = `
            <div><b>Active Edges:</b> ${res.active_edge_count} · <b>Pruned Edges:</b> ${(res.pruned_edges || []).length} · <b>DAG Valid:</b> ${res.audit?.is_dag ? "YES" : "NO"}</div>
            <ul style="margin-top:6px;padding-left:18px;font-size:12.5px">
              ${(res.rewire_notes || []).map(n => `<li>${esc(n)}</li>`).join("")}
              ${(res.pruned_edges || []).map(p => `<li><b>Pruned ${esc(p.edge)}:</b> ${esc(p.reason)}</li>`).join("")}
            </ul>
          `;
        } catch (err) {
          out.innerHTML = `<span class="orch-err">${esc(err.message || String(err))}</span>`;
        }
      });

      const loadGravitas = async (runVals = false) => {
        const out = q(body, "#ggGravitasOut");
        try {
          if (runVals) {
            await api("gravitas/validate", { body: { validator_id: "toolgrad_unit" } });
            await api("gravitas/validate", { body: { validator_id: "graph_eng_dag" } });
          }
          const st = await api("gravitas/status");
          const gate = st.stop_gate || {};
          out.innerHTML = `
            <div><b>Stop Gate Verdict:</b> <code>${esc(gate.verdict || "")}</code> · <b>Hash Chain Intact:</b> ${gate.chain_check?.intact ? "YES" : "NO"} (${Number(gate.chain_check?.checked_entries || 0)} entries)</div>
            <div style="margin-top:8px"><b>Six Non-Negotiable Gravitas Invariants:</b></div>
            <ul style="margin:4px 0 8px;padding-left:18px;font-size:12.5px">
              ${(st.invariants || []).map(inv => `<li><b>${esc(inv.id)} (${esc(inv.name)}):</b> ${esc(inv.rule)}</li>`).join("")}
            </ul>
            <div><b>Fresh Post-Mutation Validators:</b> ${esc((gate.fresh_verified || []).map(v => v.validator_id).join(", ") || "None yet")}</div>
            <div style="margin-top:4px;font-size:12px;color:#4A5D75"><b>Explicit Scope Disclosure (INV-6):</b> ${esc((gate.unverified_disclosures || [])[0] || "")}</div>
          `;
        } catch (err) {
          out.innerHTML = `<span class="orch-err">${esc(err.message || String(err))}</span>`;
        }
      };

      q(body, "#btnRunGravitasAll").addEventListener("click", () => loadGravitas(true));
      q(body, "#btnRefreshGravitas").addEventListener("click", () => loadGravitas(false));
      loadGravitas(false);

      modal({
        title: "🕸 Graph Engineering & ⚖️ Gravitas Invariant Runtime Studio",
        body,
        wide: true,
      });
    },
  };

  window.GraphGravitasUI = GraphGravitasUI;
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => GraphGravitasUI.init());
  } else {
    GraphGravitasUI.init();
  }
})();
