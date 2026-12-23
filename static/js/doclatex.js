/* DocLaTeX Studio for TeXPad v4.x (100% Local Offline · Zero AI Rewriting) */
(function () {
  function openDocLaTeXModal() {
    const modal = document.getElementById("modal");
    const box = document.getElementById("modalBox");
    if (!modal || !box) return;

    box.innerHTML = `
      <div style="max-width:820px;width:92vw;padding:18px;font-family:system-ui,-apple-system,sans-serif;">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #1B365D;padding-bottom:8px;margin-bottom:12px;">
          <div>
            <h2 style="margin:0;color:#1B365D;font-size:18px;">📄 DocLaTeX Studio — Deterministic Word &amp; LaTeX Journal Formatter</h2>
            <div style="font-size:12px;color:#0D7468;font-weight:600;">100% Offline Privacy · Zero AI Rewriting · 6 Pre-Flight Checks · 11 Built-In Templates + Custom .zip</div>
          </div>
          <button class="btn" id="dlCloseBtn">✕ Close</button>
        </div>

        <div style="display:flex;gap:8px;margin-bottom:12px;">
          <button class="btn primary" id="dlTabDocx">Word (.docx) → Journal LaTeX</button>
          <button class="btn" id="dlTabRetarget">Switch Journal Template (.tex → New Venue)</button>
        </div>

        <div id="dlFormDocx">
          <label style="display:block;font-size:12px;font-weight:600;color:#183153;margin-bottom:4px;">Source Word Manuscript Path (.docx)</label>
          <input id="dlDocxPath" type="text" placeholder="/Users/arpannishu/TeXPad Projects/.../manuscript.docx" style="width:100%;padding:8px;border:1px solid #cbd5e1;border-radius:6px;margin-bottom:10px;box-sizing:border-box;" />
        </div>

        <div id="dlFormRetarget" style="display:none;">
          <label style="display:block;font-size:12px;font-weight:600;color:#183153;margin-bottom:4px;">Existing LaTeX Source Path (.tex)</label>
          <input id="dlTexPath" type="text" placeholder="/Users/arpannishu/TeXPad Projects/.../paper.tex" style="width:100%;padding:8px;border:1px solid #cbd5e1;border-radius:6px;margin-bottom:10px;box-sizing:border-box;" />
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:10px;margin-bottom:10px;">
          <div>
            <label style="display:block;font-size:12px;font-weight:600;color:#183153;margin-bottom:4px;">Target Journal Template</label>
            <select id="dlTemplate" style="width:100%;padding:8px;border:1px solid #cbd5e1;border-radius:6px;">
              <option value="ieee_trans">IEEE Transactions / JBHI / TBME (Single-Col Review)</option>
              <option value="ieee_trans_2col">IEEE Transactions Final 2-Column</option>
              <option value="ieee_access">IEEE Access (2-Column Open Access)</option>
              <option value="springer_sn_jnl">Springer Nature / BMC</option>
              <option value="elsevier_elsarticle">Elsevier (CBM / Artificial Intelligence in Medicine)</option>
              <option value="ijitcs">IJITCS (Int. J. Info. Tech. &amp; Computer Science)</option>
              <option value="wiley">Wiley Journal</option>
              <option value="mdpi">MDPI (Sensors / Biosensors / Diagnostics)</option>
              <option value="nature_portfolio">Nature Portfolio / npj Digital Medicine</option>
              <option value="acm_sigconf">ACM Conference / Transactions</option>
              <option value="iitg_thesis_soas">IIT Guwahati Doctoral Report (SoAS / APR / Thesis)</option>
            </select>
          </div>
          <div>
            <label style="display:block;font-size:12px;font-weight:600;color:#183153;margin-bottom:4px;">Custom Publisher Template .zip (Optional)</label>
            <input id="dlCustomZip" type="text" placeholder="Optional path to publisher .zip (.cls/.bst/.sty)" style="width:100%;padding:8px;border:1px solid #cbd5e1;border-radius:6px;box-sizing:border-box;" />
          </div>
        </div>

        <div style="display:flex;gap:8px;align-items:center;margin-bottom:12px;">
          <button class="btn" id="dlBtnPreflight">🔍 Run 6 Pre-Flight Checks</button>
          <button class="btn primary" id="dlBtnConvert">⚡ Convert, Compile PDF &amp; Build .zip</button>
          <label style="font-size:12px;color:#183153;margin-left:auto;">
            <input type="checkbox" id="dlAutoFix" checked /> Apply 1-Click Overflow &amp; Table Fixes
          </label>
        </div>

        <div id="dlOutput" style="background:#f8fafc;border:1px solid #cbd5e1;border-radius:8px;padding:12px;max-height:320px;overflow:auto;font-size:12.5px;color:#183153;">
          Ready. Paste a local <code>.docx</code> or <code>.tex</code> path above — zero data leaves your Mac and zero AI alters your text.
        </div>
      </div>
    `;
    modal.hidden = false;

    let mode = "docx";
    const out = document.getElementById("dlOutput");
    document.getElementById("dlCloseBtn").onclick = () => { modal.hidden = true; };
    document.getElementById("dlTabDocx").onclick = () => {
      mode = "docx";
      document.getElementById("dlFormDocx").style.display = "block";
      document.getElementById("dlFormRetarget").style.display = "none";
      document.getElementById("dlBtnPreflight").style.display = "inline-block";
      document.getElementById("dlTabDocx").classList.add("primary");
      document.getElementById("dlTabRetarget").classList.remove("primary");
    };
    document.getElementById("dlTabRetarget").onclick = () => {
      mode = "retarget";
      document.getElementById("dlFormDocx").style.display = "none";
      document.getElementById("dlFormRetarget").style.display = "block";
      document.getElementById("dlBtnPreflight").style.display = "none";
      document.getElementById("dlTabRetarget").classList.add("primary");
      document.getElementById("dlTabDocx").classList.remove("primary");
    };

    document.getElementById("dlBtnPreflight").onclick = async () => {
      const docx_path = document.getElementById("dlDocxPath").value.trim();
      const template_id = document.getElementById("dlTemplate").value;
      if (!docx_path) { out.innerHTML = "<b style='color:#8A2438'>Enter a .docx path first.</b>"; return; }
      out.innerHTML = "Running 6 deterministic pre-flight checks…";
      try {
        const res = await fetch("/api/doclatex/preflight", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ docx_path, template_id })
        });
        const d = await res.json();
        if (!d.ok) throw new Error(d.error || "Pre-flight failed");
        const rows = d.checks.map(c => `
          <div style="padding:5px 0;border-bottom:1px solid #e2e8f0;">
            <span style="font-weight:700;color:${c.status === 'pass' ? '#0D7468' : '#B87C18'}">[${c.status.toUpperCase()}]</span>
            <b>${c.title}:</b> ${c.detail}
            ${c.one_click_fix ? `<span style="background:#eef2ff;color:#1B365D;padding:1px 6px;border-radius:4px;font-size:11px;margin-left:6px;">Auto-fix ready</span>` : ""}
          </div>`).join("");
        out.innerHTML = `
          <div style="font-weight:700;color:#1B365D;margin-bottom:6px;">Pre-Flight Summary: ${d.passed_checks}/${d.total_checks} PASS · Zero AI Used</div>
          ${rows}
        `;
      } catch (err) {
        out.innerHTML = `<b style="color:#8A2438">Error:</b> ${err.message}`;
      }
    };

    document.getElementById("dlBtnConvert").onclick = async () => {
      const template_id = document.getElementById("dlTemplate").value;
      const custom_template_zip = document.getElementById("dlCustomZip").value.trim() || null;
      const apply_fixes = document.getElementById("dlAutoFix").checked;
      out.innerHTML = "Converting deterministically, compiling PDF via pdflatex, and building portal .zip…";
      try {
        const endpoint = mode === "docx" ? "/api/doclatex/convert" : "/api/doclatex/retarget";
        const payload = mode === "docx"
          ? { docx_path: document.getElementById("dlDocxPath").value.trim(), template_id, custom_template_zip, compile_pdf: true, apply_fixes }
          : { tex_path: document.getElementById("dlTexPath").value.trim(), template_id, custom_template_zip, compile_pdf: true };
        const res = await fetch(endpoint, {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload)
        });
        const d = await res.json();
        if (!d.ok) throw new Error(d.error || "Conversion failed");
        out.innerHTML = `
          <div style="color:#0D7468;font-weight:700;margin-bottom:6px;">✅ Done (Zero AI · 100% Local Privacy)</div>
          <div><b>TeXPad Project:</b> ${d.project_name}</div>
          <div><b>LaTeX Source:</b> <code>${d.tex_path}</code></div>
          <div><b>Compiled PDF:</b> ${d.compiled_pdf_ok ? `<code>${d.pdf_path}</code>` : `<span style="color:#8A2438">Check compile log</span>`}</div>
          <div><b>Portal .zip Package:</b> <code>${d.zip_path}</code></div>
        `;
      } catch (err) {
        out.innerHTML = `<b style="color:#8A2438">Error:</b> ${err.message}`;
      }
    };
  }

  function bindDocLaTeXButtons() {
    ["btnHomeDocLaTeX", "btnTopDocLaTeX", "btnToolDocLaTeX"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.addEventListener("click", openDocLaTeXModal);
    });
    document.querySelectorAll('[data-act="doclatex"]').forEach(el => {
      el.addEventListener("click", openDocLaTeXModal);
    });
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", bindDocLaTeXButtons);
  } else {
    bindDocLaTeXButtons();
  }
  window.openDocLaTeXModal = openDocLaTeXModal;
})();
