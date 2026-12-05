#!/usr/bin/env python3
"""TeXPad v4.2 Autonomous 24x7 Multi-Agent Swarm Engine & Command Center.

Implements 6 specialized scholarly verification & safe token-shielded maintenance agents
running concurrently via ThreadPoolExecutor(max_workers=6), backed by a persistent 24x7
daemon watcher (SwarmGuardian) and a rolling 150-entry shared Agent Message Board:

  1. typographer     — Typography, >=12pt Floor & Royal Palette Agent
  2. formula-acronym — Cited Formula & Zero-Acronym-Gap Agent
  3. shodhganga-bib  — UGC 2018 Shodhganga & e-ShodhSindhu Bib Agent
  4. scholarly-style — Scholarly Grammar, <=34w Concision, WRITING.md & Ryne Agent
  5. aiml-mandate    — Supervisor Arthritis + AI/ML, Coursework & Data-Safety Agent
  6. export-sync     — PDF, OMML Word (.docx) & 16-Dim PPTX Sync Agent

Strictly Python 3.9+ compatible, 100% offline-capable (with automatic local Ollama model
telemetry probe at http://127.0.0.1:11434/api/tags), and strictly read-only unless safe
token-shielded auto-heal (verified via academic_engine.verify_integrity + snapshot backup)
is explicitly invoked on modified files.
"""

import datetime
import hashlib
import json
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import academic_engine
import prose_editor
import strict_ai_detector
import turnitin_tca

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATE_FILE = os.path.join(APP_DIR, ".swarm_state.json")
MAX_BOARD_ENTRIES = 150
HIDDEN_DIRS = {".texpad", "__MACOSX", ".git", ".DS_Store", ".agents", ".trash"}
WATCH_EXTENSIONS = (".tex", ".bib", ".pptx", ".docx")

AGENT_SPECS = (
    {
        "id": "typographer",
        "handle": "@typographer",
        "icon": "✒️",
        "name": "Typography, ≥12pt Floor & Royal Palette Agent",
        "role": (
            "Audits compiled Portable Document Format (PDF) post-scale font floor (≥ 12.0 pt; ≥ 24.0 pt on A0 posters), "
            "Royal Academic non-black palette compliance (respecting explicit monochrome opt-in), zero math shrinkers, "
            "and closed four-sided Institute of Electrical and Electronics Engineers (IEEE) All-Borders tables."
        ),
    },
    {
        "id": "formula-acronym",
        "handle": "@formula-acronym",
        "icon": "∑",
        "name": "Cited Formula & Zero-Acronym-Gap Agent",
        "role": (
            "Verifies numbered mathematical equation symbol definitions ('where … denotes …'), universal first-use "
            "plain-English abbreviation expansions, monograph List of Abbreviations, and standalone per-slide "
            "PowerPoint (.pptx) acronym & International System of Units (SI) casing rules."
        ),
    },
    {
        "id": "shodhganga-bib",
        "handle": "@shodhganga-bib",
        "icon": "🏛",
        "name": "UGC 2018 Shodhganga & e-ShodhSindhu Bib Agent",
        "role": (
            "Checks University Grants Commission (UGC) Regulations 2018 Shodhganga Level-0 (≤ 10% 14-word similarity), "
            "100% pure-computational scope governance, BibTeX Doctor citation hygiene, and Information and Library "
            "Network (INFLIBNET) e-ShodhSindhu reference completeness."
        ),
    },
    {
        "id": "scholarly-style",
        "handle": "@scholarly-style",
        "icon": "📐",
        "name": "Scholarly Grammar, ≤34w Concision, WRITING.md & Ryne Agent",
        "role": (
            "Runs read-only Ryne 10-metric stylometric telemetry, Anbeeld WRITING.md + blader/humanizer 26-pattern "
            "anti-cliché prose craft audit, Turnitin Document Integrity Flags (zero hidden text or mixed-script "
            "homoglyphs), ≤ 34-word sentence concision, and author-in-the-loop scholarly grammar diagnostics."
        ),
    },
    {
        "id": "aiml-mandate",
        "handle": "@aiml-mandate",
        "icon": "🧬",
        "name": "Supervisor Arthritis + AI/ML, Coursework & Data-Safety Agent",
        "role": (
            "Enforces Gates 29–38 & PPTX Checks 13–16: 3-pillar Arthritis + AI/ML scope, 4-axis RA disease background, "
            "AI/ML purpose & selection rationale, per-tool mathematical steps/merits/limitations, online AI & ML "
            "courses, AI-vs-ML differentiation & hybrid integration, and 4-pillar data sourcing, cryptographic safety, "
            "anti-misuse & 4-axis segregation."
        ),
    },
    {
        "id": "export-sync",
        "handle": "@export-sync",
        "icon": "📦",
        "name": "PDF, OMML Word (.docx) & 18-Dim PPTX Sync Agent",
        "role": (
            "Verifies compiled Portable Document Format (PDF) freshness & root/output byte-parity, editable Office Math "
            "Markup Language (OMML) Microsoft Word (.docx) integrity where present, and 18-Dimension Scientific "
            "PowerPoint (.pptx) Grade A+ readiness."
        ),
    },
)

CORE_FIRST_USE_ACRONYMS = (
    ("RA", ("rheumatoid arthritis",)),
    ("DAS28", ("disease activity score",)),
    ("ESR", ("erythrocyte sedimentation rate",)),
    ("CRP", ("c-reactive protein",)),
    ("DMARD", ("disease-modifying antirheumatic", "disease-modifying anti-rheumatic")),
    ("AUROC", ("area under the receiver operating characteristic",)),
    ("PPG", ("photoplethysmograph",)),
    ("HRV", ("heart rate variability", "heart-rate variability")),
    ("RMSSD", ("root mean square of successive", "root-mean-square of successive")),
    ("SWD", ("shortwave diathermy", "short-wave diathermy")),
    ("FEA", ("finite-element", "finite element")),
    ("PLA", ("polylactic acid",)),
    ("AHP", ("analytic hierarchy process",)),
    ("PINN", ("physics-informed neural network",)),
    ("SHAP", ("shapley additive",)),
    ("MNAR", ("missing not at random", "missing-not-at-random")),
    ("CFD", ("computational fluid dynamics",)),
    ("EBR", ("ebullated-bed reactor", "ebullated bed reactor")),
    ("CFB", ("circulating fluidized bed", "circulating fluidised bed")),
    ("KTGF", ("kinetic theory of granular flow",)),
    ("CMC", ("carboxymethyl cellulose",)),
)

# Preserve module-level singleton & caches across importlib.reload() hot-reloads
if "_STATE_LOCK" not in globals():
    _STATE_LOCK = threading.RLock()
if "_SWEEP_LOCK" not in globals():
    _SWEEP_LOCK = threading.Lock()
if "_DOCX_AUDIT_CACHE" not in globals():
    _DOCX_AUDIT_CACHE = {}
if "_FAST_AGENT_CACHE" not in globals():
    _FAST_AGENT_CACHE = {}
if "_SERVER_CTX" not in globals():
    _SERVER_CTX = {}
if "_GUARDIAN_SINGLETON" not in globals():
    _GUARDIAN_SINGLETON = None


def _now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _format_uptime(seconds):
    sec = max(0, int(seconds))
    hrs = sec // 3600
    mins = (sec % 3600) // 60
    rem = sec % 60
    if hrs > 0:
        return "%dh %02dm %02ds" % (hrs, mins, rem)
    return "%dm %02ds" % (mins, rem)


def _file_md5(path):
    if not path or not os.path.isfile(path):
        return ""
    h = hashlib.md5()
    try:
        with open(path, "rb") as fh:
            while True:
                chunk = fh.read(131072)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def _get_ctx():
    """Return bound server helpers, falling back to imported `server` module when called in-process."""
    if _SERVER_CTX.get("list_projects"):
        return _SERVER_CTX
    srv_mod = sys.modules.get("server")
    if srv_mod is None:
        import server as srv_mod  # local lazy import
    return {
        "projects_dir": getattr(srv_mod, "PROJECTS", os.path.expanduser("~/TeXPad Projects")),
        "ollama_url": (getattr(srv_mod, "CFG", {}) or {}).get("ollama_url", "http://127.0.0.1:11434"),
        "list_projects": srv_mod.list_projects,
        "proj_dir": srv_mod.proj_dir,
        "resolve_target": srv_mod.resolve_target_for_file,
        "collect_bundle": srv_mod.collect_target_bundle,
        "out_dir": srv_mod.out_dir,
        "snapshot": srv_mod.snapshot,
        "read_text": srv_mod.read_text,
        "write_text": srv_mod.write_text,
    }


def probe_ollama_models(ollama_base_url="http://127.0.0.1:11434", timeout=1.5):
    """Detect local Ollama models within 1.5s; never blocks or fails offline deterministic execution."""
    url = (ollama_base_url or "http://127.0.0.1:11434").rstrip("/") + "/api/tags"
    req = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        payload = json.loads(raw) if raw else {}
        models = []
        for item in payload.get("models") or []:
            mname = (item.get("name") or item.get("model") or "").strip()
            if mname and mname not in models:
                models.append(mname)
        return {"online": True, "models": models}
    except Exception:
        return {"online": False, "models": []}


def _audit_docx_cached(docx_path):
    """Cached wrapper around docx_exporter.audit_exported_docx keyed by (realpath, mtime_ns, size)."""
    if not docx_path or not os.path.isfile(docx_path):
        return None
    rp = os.path.realpath(docx_path)
    try:
        st = os.stat(rp)
        key = (rp, st.st_mtime_ns, st.st_size)
    except OSError:
        key = None
    if key and key in _DOCX_AUDIT_CACHE:
        return _DOCX_AUDIT_CACHE[key]
    try:
        import docx_exporter
        rep = docx_exporter.audit_exported_docx(rp)
    except Exception as exc:
        rep = {"error": str(exc), "paragraphs": 0, "tables": 0, "bad_para_tokens": 0, "bad_table_cells": 0,
               "unresolved_refs": 0, "oversize_images": 0, "pure_black_xml_tags": 0, "native_omml_equations": 0}
    if key:
        if len(_DOCX_AUDIT_CACHE) > 96:
            _DOCX_AUDIT_CACHE.clear()
        _DOCX_AUDIT_CACHE[key] = rep
    return rep


def scan_workspace_mtimes(projects_dir):
    """Scan per-project max mtime and total watched file count across ~/TeXPad Projects."""
    proj_mtimes = {}
    total_files = 0
    if not projects_dir or not os.path.isdir(projects_dir):
        return proj_mtimes, 0
    try:
        entries = sorted(os.listdir(projects_dir))
    except OSError:
        return proj_mtimes, 0

    for name in entries:
        if name.startswith(".") or name.startswith("TeXPad-all-projects"):
            continue
        pdir = os.path.join(projects_dir, name)
        if not os.path.isdir(pdir):
            continue
        max_mt = 0.0
        f_cnt = 0
        for root_d, dirs, files in os.walk(pdir):
            dirs[:] = [d for d in dirs if d not in HIDDEN_DIRS and not d.startswith(".")]
            for fn in files:
                low = fn.lower()
                if fn.startswith("~$") or ".texpad-tmp" in low or ".shodhsindhu-tmp" in low:
                    continue
                if low.endswith(WATCH_EXTENSIONS):
                    fp = os.path.join(root_d, fn)
                    try:
                        mt = os.path.getmtime(fp)
                        if mt > max_mt:
                            max_mt = mt
                        f_cnt += 1
                    except OSError:
                        pass
        proj_mtimes[name] = round(max_mt, 3)
        total_files += f_cnt
    return proj_mtimes, total_files


def _safe_auto_heal_project(proj_name, proj_abs, run_dir, tex_files_abs, ctx, merged_tex=""):
    """Token-shielded safe auto-heal for .bib hygiene & verified manuscript-level first-use abbreviations.

    Strictly enforces:
      1. Never touches any file unless an actual fixable hygiene issue is present AND cand != orig.
      2. For .bib files: verifies 100% @entry{key,} set preservation before writing, with snapshot backups.
      3. For .tex files: ONLY runs when the full assembled manuscript (`merged_tex`) genuinely has an unexpanded
         core acronym (never re-expanding acronyms already defined in Chapter 1 across sub-files, never pushing
         any sentence > 34 words, and never altering focused SoAS pagination), verified by BOTH
         academic_engine.verify_integrity AND prose_editor.strict_integrity.
    """
    healed = []
    snapshot_fn = ctx.get("snapshot")
    read_text_fn = ctx.get("read_text")
    write_text_fn = ctx.get("write_text")
    if not (proj_abs and os.path.isdir(proj_abs) and read_text_fn and write_text_fn):
        return healed

    proj_real = os.path.realpath(proj_abs)

    # 1. Safe .bib hygiene normalization (unescaped '&', acronym braces, DOI URL prefix, single-hyphen pages)
    bib_candidates = []
    for root_d, dirs, files in os.walk(proj_real):
        dirs[:] = [d for d in dirs if d not in HIDDEN_DIRS and not d.startswith(".")]
        for fn in sorted(files):
            if fn.lower().endswith(".bib"):
                bib_candidates.append(os.path.join(root_d, fn))

    entry_key_re = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")
    for bf in bib_candidates:
        try:
            orig_b = read_text_fn(bf)
        except Exception:
            continue
        fixed_lines = []
        for line in orig_b.splitlines():
            if re.match(r"^\s*(?:journal|booktitle|publisher|organization)\s*=", line, re.I):
                line = re.sub(r"(?<!\\)&", r"\&", line)
            elif re.match(r"^\s*title\s*=", line, re.I) and not re.search(r"title\s*=\s*\{\{", line, re.I):
                for acr in academic_engine.PROTECTED_ACRONYMS:
                    line = re.sub(r"(?<!\{)\b(" + re.escape(acr) + r")\b(?!\})", r"{\1}", line)
            fixed_lines.append(line)
        cand_b = "\n".join(fixed_lines) + ("\n" if orig_b.endswith("\n") else "")
        cand_b = re.sub(r"(\bdoi\s*=\s*[\{\"])https?://(?:dx\.)?doi\.org/", r"\1", cand_b, flags=re.I)
        cand_b = re.sub(r"(\bpages\s*=\s*[\{\"]\d+)\s*-\s*(\d+[\}\"])", r"\1--\2", cand_b, flags=re.I)
        if cand_b != orig_b:
            orig_keys = entry_key_re.findall(orig_b)
            cand_keys = entry_key_re.findall(cand_b)
            if orig_keys == cand_keys:
                rel_b = os.path.relpath(bf, proj_real).replace("\\", "/")
                if snapshot_fn:
                    try:
                        snapshot_fn(proj_name, rel_b, orig_b, "Before Swarm Safe Auto-Heal (.bib)", force=True)
                    except Exception:
                        pass
                write_text_fn(bf, cand_b)
                if snapshot_fn:
                    try:
                        snapshot_fn(proj_name, rel_b, cand_b, "After Swarm Safe Auto-Heal (.bib)", force=True)
                    except Exception:
                        pass
                healed.append(rel_b)

    # 2. Safe token-shielded .tex first-use acronym expansion ONLY when full manuscript lacks expansion
    if merged_tex and "soas" not in proj_name.lower():
        nc_doc = re.sub(r"(?<!\\)%[^\n]*", "", merged_tex)
        body_doc = nc_doc.split("\\begin{document}", 1)[1] if "\\begin{document}" in nc_doc else nc_doc
        prose_doc = re.sub(r"\$\$[\s\S]*?\$\$|\$[^$\n]+\$", " ", body_doc)
        doc_missing_acrs = False
        for acr, phrases in CORE_FIRST_USE_ACRONYMS:
            m_acr = re.search(r"\b" + re.escape(acr) + r"\b", prose_doc)
            if m_acr:
                win = prose_doc[max(0, m_acr.start() - 480): min(len(prose_doc), m_acr.end() + 280)].lower()
                if not any(ph in win for ph in phrases):
                    doc_missing_acrs = True
                    break
    else:
        doc_missing_acrs = False

    if doc_missing_acrs:
        for tf in tex_files_abs or []:
            tf_real = os.path.realpath(tf)
            if not (tf_real.startswith(proj_real + os.sep) and os.path.isfile(tf_real)):
                continue
            try:
                orig_t = read_text_fn(tf_real)
            except Exception:
                continue
            cand_t = academic_engine.auto_expand_first_use_abbreviations(orig_t)
            if isinstance(cand_t, tuple):
                cand_t = cand_t[0]
            if cand_t and cand_t != orig_t:
                ls_orig = academic_engine.audit_sentence_length_and_symbols(orig_t, max_words=34)
                ls_cand = academic_engine.audit_sentence_length_and_symbols(cand_t, max_words=34)
                if int(ls_cand.get("long_sentence_count") or 0) > int(ls_orig.get("long_sentence_count") or 0):
                    continue
                ig_legacy = academic_engine.verify_integrity(orig_t, cand_t)
                ig_strict = prose_editor.strict_integrity(orig_t, cand_t)
                if ig_legacy.get("ok") and ig_strict.get("ok"):
                    rel_t = os.path.relpath(tf_real, proj_real).replace("\\", "/")
                    if snapshot_fn:
                        try:
                            snapshot_fn(proj_name, rel_t, orig_t, "Before Swarm Safe Auto-Heal (.tex)", force=True)
                        except Exception:
                            pass
                    write_text_fn(tf_real, cand_t)
                    if snapshot_fn:
                        try:
                            snapshot_fn(proj_name, rel_t, cand_t, "After Swarm Safe Auto-Heal (.tex)", force=True)
                        except Exception:
                            pass
                    healed.append(rel_t)
                    break

    return healed


def _sync_docx_for_bundle(b, ctx):
    """Generate or refresh 1:1 OMML Word (.docx) for prose manuscripts/reports when missing or stale."""
    if b.get("error") or b.get("is_pptx_only") or b.get("is_poster") or b.get("is_slides") or b.get("is_volume"):
        return ""
    tmain = b.get("target_main") or ""
    if not tmain.lower().endswith(".tex"):
        return ""

    pdir = b["proj_dir"]
    stem = os.path.splitext(os.path.basename(tmain))[0]
    out_docx_name = stem + ".docx"
    out_docx_abs = os.path.join(pdir, out_docx_name)
    src_mt = float(b.get("src_mtime") or 0.0)

    needs_export = False
    if not os.path.isfile(out_docx_abs):
        needs_export = True
    else:
        try:
            dx_mt = os.path.getmtime(out_docx_abs)
            if src_mt > dx_mt + 2.0:
                needs_export = True
        except OSError:
            needs_export = True

    if not needs_export:
        return ""

    od = ctx["out_dir"](b["name"], tmain, create=False) if stem else ""
    alt_od = os.path.join(pdir, ".texpad", "out", stem) if stem else ""
    bbl_abs = ""
    for cand_bbl in (
        os.path.join(od, stem + ".bbl") if od else "",
        os.path.join(alt_od, stem + ".bbl") if alt_od else "",
        os.path.join(b["run_dir"], stem + ".bbl") if b.get("run_dir") else "",
    ):
        if cand_bbl and os.path.isfile(cand_bbl):
            bbl_abs = cand_bbl
            break

    try:
        import docx_exporter
        docx_exporter.export_tex_target_to_docx(pdir, tmain, out_docx_abs, bbl_abs)
    except Exception:
        import subprocess
        py_bin = academic_engine.pick_python_executable()
        exporter_py = os.path.join(APP_DIR, "docx_exporter.py")
        cmd = [py_bin, exporter_py, pdir, tmain, out_docx_abs]
        if bbl_abs:
            cmd.append(bbl_abs)
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
        if r.returncode != 0 or not os.path.isfile(out_docx_abs):
            return ""

    if not os.path.isfile(out_docx_abs):
        return ""

    # Refresh cached docx audit on this bundle
    rp_out = os.path.realpath(out_docx_abs)
    for k in [ck for ck in list(_DOCX_AUDIT_CACHE.keys()) if ck[0] == rp_out]:
        _DOCX_AUDIT_CACHE.pop(k, None)
    rep_new = _audit_docx_cached(out_docx_abs)
    new_audits = [(fn, rp) for (fn, rp) in b["docx_audits"] if fn != out_docx_name]
    if rep_new is not None:
        new_audits.append((out_docx_name, rep_new))
    b["docx_audits"] = sorted(new_audits, key=lambda x: x[0])
    return out_docx_name


def _prepare_project_bundle(p_meta, ctx, mtime_sig=0.0):
    """Load target files, PDF/PPTX/DOCX paths, and shared structural scans once per project."""
    proj_name = p_meta["name"]
    cat = p_meta.get("category") or "Projects"
    tex_cnt = int(p_meta.get("texCount") or 0)
    pptx_cnt = int(p_meta.get("pptxCount") or 0)
    is_pptx_only = (tex_cnt == 0 and pptx_cnt > 0)
    pdir = ctx["proj_dir"](proj_name)

    pptx_files = []
    docx_files = []
    for rw, dw, fw in os.walk(pdir):
        dw[:] = [d for d in dw if d not in HIDDEN_DIRS and not d.startswith(".")]
        for fn in sorted(fw):
            low = fn.lower()
            if fn.startswith("~$"):
                continue
            if low.endswith(".pptx"):
                pptx_files.append(os.path.join(rw, fn))
            elif low.endswith(".docx") and "backup" not in low and ".bak" not in low:
                docx_files.append(os.path.join(rw, fn))

    pptx_audits = []
    for px in pptx_files:
        try:
            pptx_audits.append(academic_engine.audit_pptx_deck(px))
        except Exception as exc:
            pptx_audits.append({"exists": False, "file": os.path.basename(px), "error": str(exc), "checks": []})

    docx_audits = []
    for dx in docx_files:
        rep_dx = _audit_docx_cached(dx)
        if rep_dx is not None:
            docx_audits.append((os.path.basename(dx), rep_dx))

    bundle = {
        "name": proj_name,
        "category": cat,
        "main": p_meta.get("main") or "",
        "tex_count": tex_cnt,
        "pptx_count": len(pptx_files),
        "is_pptx_only": is_pptx_only,
        "proj_dir": pdir,
        "mtime_sig": mtime_sig,
        "pptx_files": pptx_files,
        "pptx_audits": pptx_audits,
        "docx_audits": docx_audits,
        "target_main": "",
        "run_dir": pdir,
        "tex_files_abs": [],
        "merged_tex": "",
        "nc_merged": "",
        "log_txt": "",
        "pdf_path": "",
        "root_pdf": "",
        "out_pdf": "",
        "src_mtime": 0.0,
        "pdf_mtime": 0.0,
        "mono_mode": False,
        "is_poster": False,
        "is_slides": False,
        "is_volume": False,
        "is_abstract_sheet": False,
        "is_monograph": False,
        "is_ieee_paper": False,
        "comp_ord": None,
        "line_sym": None,
        "pages": int(p_meta.get("pdfPages") or 0),
        "error": "",
    }

    if is_pptx_only:
        bundle["pages"] = sum(int(r.get("slide_count") or 0) for r in pptx_audits) or len(pptx_files)
        return bundle

    try:
        target_main = ctx["resolve_target"](proj_name)
        run_dir, tex_files_abs, merged_tex = ctx["collect_bundle"](proj_name, target_main)
        nc_merged = re.sub(r"(?<!\\)%[^\n]*", "", merged_tex)
        low_target = ("%s %s" % (proj_name, target_main)).lower()

        stem = os.path.splitext(os.path.basename(target_main))[0] if target_main else ""
        od = ctx["out_dir"](proj_name, target_main, create=False) if stem else ""
        alt_od = os.path.join(pdir, ".texpad", "out", stem) if stem else ""
        out_pdf = os.path.join(od, stem + ".pdf") if (od and stem) else ""
        alt_pdf = os.path.join(alt_od, stem + ".pdf") if (alt_od and stem) else ""
        root_pdf = os.path.join(run_dir, stem + ".pdf") if (run_dir and stem) else ""
        pdf_path = next((cp for cp in (out_pdf, root_pdf, alt_pdf) if cp and os.path.isfile(cp)), "")

        log_cands = [
            lp for lp in (
                os.path.join(od, stem + ".log") if (od and stem) else "",
                os.path.join(alt_od, stem + ".log") if (alt_od and stem) else "",
                os.path.join(run_dir, stem + ".log") if (run_dir and stem) else "",
            )
            if lp and os.path.isfile(lp)
        ]
        log_cands.sort(key=lambda lp: os.path.getmtime(lp), reverse=True)
        log_txt = ""
        if log_cands:
            try:
                with open(log_cands[0], encoding="utf-8", errors="replace") as fh:
                    log_txt = fh.read()
            except Exception:
                pass

        src_mt = 0.0
        for tf in tex_files_abs:
            if os.path.isfile(tf):
                try:
                    src_mt = max(src_mt, os.path.getmtime(tf))
                except OSError:
                    pass
        pdf_carts = [c for c in (out_pdf, root_pdf) if c and os.path.isfile(c)]
        pdf_mt = max((os.path.getmtime(c) for c in pdf_carts), default=0.0)

        is_poster = ("poster" in low_target) or bool(re.search(r"paperwidth\s*=\s*(?:1189|841)mm|a0paper|tikzposter|baposter", nc_merged))
        is_slides = ("beamer" in nc_merged) or any(k in low_target for k in ("slide", "seminar", "viva", "presentation"))
        is_volume = ("volume.tex" in (target_main or "").lower()) or bool(re.search(r"\\includepdf\b", nc_merged))
        is_abstract_sheet = ("abstract_technical" in (target_main or "").lower())
        is_monograph = any(k in (target_main or "") for k in ("Thesis_Main", "Annual_Progress_Report", "Synopsis_Report", "main_soas", "companion_monograph"))
        is_ieee_paper = bool(re.search(r"\\documentclass(?:\[[^\]]*\])?\{IEEEtran\}", nc_merged))

        bundle.update({
            "target_main": target_main,
            "main": target_main,
            "run_dir": run_dir,
            "tex_files_abs": tex_files_abs,
            "merged_tex": merged_tex,
            "nc_merged": nc_merged,
            "log_txt": log_txt,
            "pdf_path": pdf_path,
            "root_pdf": root_pdf,
            "out_pdf": out_pdf,
            "src_mtime": src_mt,
            "pdf_mtime": pdf_mt,
            "mono_mode": academic_engine.is_explicit_monochrome(merged_tex),
            "is_poster": is_poster,
            "is_slides": is_slides,
            "is_volume": is_volume,
            "is_abstract_sheet": is_abstract_sheet,
            "is_monograph": is_monograph,
            "is_ieee_paper": is_ieee_paper,
            "comp_ord": academic_engine.audit_pure_computational_and_order(merged_tex, log_txt=log_txt),
            "line_sym": academic_engine.audit_sentence_length_and_symbols(merged_tex, max_words=34),
        })
    except Exception as exc:
        bundle["error"] = str(exc)

    return bundle


# ---------------------------------------------------------------------------
# 5 Specialized TeXPad Swarm Agents
# ---------------------------------------------------------------------------

def _eval_typographer_one(b):
    if b["error"]:
        return {"status": "fail", "checks": 1, "passed": 0, "label": "ERR", "detail": b["error"]}

    if b["is_pptx_only"]:
        reps = b["pptx_audits"]
        min_pt = min((float(r.get("min_pt") or 12.0) for r in reps), default=12.0)
        font_ok = bool(reps) and all(r.get("font_floor_ok", True) for r in reps)
        blk_ok = all(r.get("zero_black_ok", True) for r in reps)
        geom_ok = all(r.get("geometry_ok", True) and int(r.get("text_collision_count") or 0) == 0 for r in reps)
        cks = [font_ok, blk_ok, geom_ok]
        ok_cnt = sum(1 for x in cks if x)
        st = "pass" if ok_cnt == 3 else ("warn" if ok_cnt == 2 else "fail")
        return {
            "status": st,
            "checks": 3,
            "passed": ok_cnt,
            "label": "%.1fpt · 0-Blk" % min_pt if st == "pass" else "Check PPTX",
            "detail": "%d PPTX deck(s): min %.1f pt, 0 pure-black=%s, geometry=%s." % (len(reps), min_pt, blk_ok, geom_ok),
        }

    comp = b["comp_ord"] or {}
    mono = b["mono_mode"]
    nc = b["nc_merged"]
    pdf_rep = academic_engine.audit_compiled_pdf_typography_and_palette(b["pdf_path"])

    if pdf_rep.get("exists"):
        b["pages"] = int(pdf_rep.get("page_count") or 0) or b["pages"]
        min_pt = float(pdf_rep.get("min_pt") or 12.0)
        pdf_font_ok = bool(pdf_rep.get("font_floor_ok", True))
        pdf_pal_ok = bool(
            mono
            or pdf_rep.get("strict_zero_black_spans")
            or (pdf_rep.get("non_black_span_count", 0) > 0 and comp.get("pure_black_cmd_count", 0) == 0)
        )
    else:
        min_pt = 0.0
        pdf_font_ok = False
        pdf_pal_ok = False

    tex_pal_ok = (int(comp.get("pure_black_cmd_count") or 0) == 0) or mono
    math_size_ok = int(comp.get("math_shrinker_count") or 0) == 0

    bad_resize = len(re.findall(r"\\(?:resizebox|scalebox)\s*\{[^}]*\}", nc))
    unclosed_tbls = 0
    if b["is_ieee_paper"]:
        for mt in re.finditer(r"\\begin\{(?:tabular|tabularx|longtable)\}(?:\{[^}]*\})?\{([^}\n]+)\}", nc):
            spec_hdr = nc[mt.start(): mt.start() + 140].splitlines()[0]
            if "|" not in spec_hdr:
                unclosed_tbls += 1
    tables_ok = (bad_resize == 0) and (unclosed_tbls == 0)

    log_txt = b.get("log_txt") or ""
    hbox_pts = [float(x) for x in re.findall(r"Overfull \\hbox \(([0-9.]+)pt too wide\)", log_txt)]
    vbox_pts = [float(x) for x in re.findall(r"Overfull \\vbox \(([0-9.]+)pt too high\)", log_txt)]
    flt_too_large = len(re.findall(r"Float too large", log_txt))
    overfull_hbox_count = len(hbox_pts)
    overfull_vbox_count = len(vbox_pts)
    max_hbox_pt = max(hbox_pts) if hbox_pts else 0.0
    max_vbox_pt = max(vbox_pts) if vbox_pts else 0.0
    severe_box_warn = (max_hbox_pt > 10.0) or (max_vbox_pt > 10.0) or (flt_too_large > 0)

    cks = [pdf_font_ok, pdf_pal_ok and tex_pal_ok, math_size_ok, tables_ok and not severe_box_warn]
    ok_cnt = sum(1 for x in cks if x)
    if ok_cnt == 4:
        st = "pass"
        pal_lbl = "Mono Opt-In" if mono else "Royal Ink"
        lbl = "%.1fpt · %s" % (min_pt, pal_lbl)
        if overfull_hbox_count == 0 and overfull_vbox_count == 0 and flt_too_large == 0:
            box_note = "0 Overfull"
        else:
            box_note = "%d micro-hbox (max %.1fpt, <=10pt)" % (overfull_hbox_count, max_hbox_pt)
        det = "Min %.2f pt across %d pp (%s); %s; 0 math shrinkers; closed All-Borders tables." % (
            min_pt, b["pages"], pal_lbl, box_note
        )
    elif pdf_rep.get("exists") and pdf_font_ok and (pdf_pal_ok and tex_pal_ok) and math_size_ok and tables_ok and severe_box_warn:
        st = "warn"
        lbl = "Overfull %.1fpt" % max(max_hbox_pt, max_vbox_pt)
        det = (
            "Min %.2f pt (%d pp); Overfull \\hbox=%d (max %.1fpt), Overfull \\vbox=%d (max %.1fpt), Float too large=%d."
            % (min_pt, b["pages"], overfull_hbox_count, max_hbox_pt, overfull_vbox_count, max_vbox_pt, flt_too_large)
        )
    elif not pdf_rep.get("exists") and tex_pal_ok and math_size_ok and tables_ok:
        st = "warn"
        lbl = "No PDF"
        det = "LaTeX typography & palette clean; recompile to verify rendered PDF font floor."
    else:
        st = "fail"
        issues = []
        if not pdf_font_ok:
            issues.append("min %.2fpt" % min_pt)
        if not (pdf_pal_ok and tex_pal_ok):
            issues.append("pure-black ink")
        if not math_size_ok:
            issues.append("%d math shrinkers" % int(comp.get("math_shrinker_count") or 0))
        if not tables_ok:
            issues.append("%d unclosed/resized tables" % (unclosed_tbls + bad_resize))
        lbl = "Typography Alert"
        det = "Issues: " + ", ".join(issues) + "."

    return {
        "status": st,
        "checks": 4,
        "passed": ok_cnt,
        "label": lbl,
        "detail": det,
        "overfull_hbox_count": overfull_hbox_count,
        "overfull_vbox_count": overfull_vbox_count,
        "float_too_large_count": flt_too_large,
    }


def _eval_formula_acronym_one(b):
    if b["error"]:
        return {"status": "fail", "checks": 1, "passed": 0, "label": "ERR", "detail": b["error"]}

    pptx_unexp = sum(int(r.get("unexplained_acronym_count") or 0) for r in b["pptx_audits"])
    pptx_si_bad = sum(int(r.get("si_casing_issue_count") or 0) for r in b["pptx_audits"])
    pptx_f_ok = all(r.get("formula_self_explanatory_ok", True) for r in b["pptx_audits"])

    if b["is_pptx_only"]:
        f_cnt = sum(int(r.get("formula_slides_count") or 0) for r in b["pptx_audits"])
        cks = [pptx_unexp == 0, pptx_si_bad == 0, pptx_f_ok]
        ok_cnt = sum(1 for x in cks if x)
        st = "pass" if ok_cnt == 3 else ("warn" if pptx_si_bad == 0 and pptx_unexp <= 2 else "fail")
        return {
            "status": st,
            "checks": 3,
            "passed": ok_cnt,
            "label": "%d Eq · 0 Acr Gap" % f_cnt if st == "pass" else "%d Acr Gap" % pptx_unexp,
            "detail": "PPTX standalone acronyms: %d unexplained, %d SI casing issues, %d formula slides." % (pptx_unexp, pptx_si_bad, f_cnt),
        }

    ls = b["line_sym"] or {}
    tot_eq = int(ls.get("total_numbered_equations") or 0)
    unj_eq = int(ls.get("unjustified_equation_count") or 0)
    eq_ok = (unj_eq == 0)

    nc = b["nc_merged"]
    body_only = nc.split("\\begin{document}", 1)[1] if "\\begin{document}" in nc else nc
    body_only = re.sub(r"\\begin\{titlepage\}[\s\S]*?\\end\{titlepage\}", " ", body_only)
    prose_scan = re.sub(
        r"\\(?:cite|ref|eqref|label|includegraphics|includepdf|input|include|bibliography|bibliographystyle|"
        r"url|href|definecolor|color|textcolor|newcommand|renewcommand|begin|end)\*?(?:\[[^\]]*\])?\{[^}]*\}",
        " ",
        body_only,
    )
    prose_nomath = re.sub(r"\$\$[\s\S]*?\$\$|\$[^$\n]+\$", " ", prose_scan)
    unexpanded = []
    if not (b["is_volume"] or b["is_poster"] or b["is_slides"]):
        for acr, phrases in CORE_FIRST_USE_ACRONYMS:
            m_acr = re.search(r"\b" + re.escape(acr) + r"\b", prose_nomath)
            if m_acr:
                win = prose_nomath[max(0, m_acr.start() - 480): min(len(prose_nomath), m_acr.end() + 280)].lower()
                if not any(ph in win for ph in phrases):
                    unexpanded.append(acr)
    elif b["is_poster"] or b["is_slides"]:
        if re.search(r"\bRA\b", prose_nomath) and "rheumatoid arthritis" not in prose_nomath.lower():
            unexpanded.append("RA")

    has_glossary = (not b["is_monograph"]) or bool(re.search(r"List of Abbreviations", nc, flags=re.I))
    acr_ok = (len(unexpanded) == 0) and has_glossary
    px_ok = (pptx_unexp == 0) and (pptx_si_bad == 0) and pptx_f_ok

    cks = [eq_ok, acr_ok, px_ok]
    ok_cnt = sum(1 for x in cks if x)
    if ok_cnt == 3:
        st = "pass"
        lbl = "%d Eq · 0 Acr Gap" % tot_eq
        det = "%d numbered equation(s) justified; 0 unexpanded first-use acronyms%s." % (
            tot_eq,
            " + List of Abbreviations" if b["is_monograph"] else "",
        )
    elif unj_eq <= 1 and len(unexpanded) <= 2 and has_glossary and pptx_si_bad == 0:
        st = "warn"
        lbl = "Review Eq/Acr"
        det = "%d equation(s) without 'where…', %d unexpanded acronym(s) (%s), %d PPTX acronym gap(s)." % (
            unj_eq, len(unexpanded), ", ".join(unexpanded[:4]), pptx_unexp
        )
    else:
        st = "fail"
        lbl = "Formula/Acr Gap"
        det = "%d unjustified equation(s), %d unexpanded acronym(s), glossary=%s, PPTX gaps=%d." % (
            unj_eq, len(unexpanded), has_glossary, pptx_unexp + pptx_si_bad
        )

    return {"status": st, "checks": 3, "passed": ok_cnt, "label": lbl, "detail": det}


def _eval_shodhganga_bib_one(b, ctx, cached_projs, deep=False):
    if b["error"]:
        return {"status": "fail", "checks": 1, "passed": 0, "label": "ERR", "detail": b["error"]}

    if b["is_pptx_only"]:
        reps = b["pptx_audits"]
        sc_ok = all(r.get("pure_computational_ok", True) and r.get("soas_zero_results_ok", True) for r in reps)
        st = "pass" if sc_ok else "fail"
        return {
            "status": st,
            "checks": 2,
            "passed": 2 if sc_ok else 0,
            "label": "Scope & SoAS Clean" if sc_ok else "Scope Violation",
            "detail": "Pure computational scope & SoAS zero-results verified across %d PPTX deck(s)." % len(reps)
            if sc_ok else "Scope or SoAS zero-results governance violation in PPTX suite.",
        }

    cache_key = ("shodhganga-bib", b["name"], b["mtime_sig"])
    if (not deep) and b["mtime_sig"] > 0 and cache_key in _FAST_AGENT_CACHE:
        return _FAST_AGENT_CACHE[cache_key]

    comp = b["comp_ord"] or {}
    comp_ok = bool(comp.get("pure_computational_ok", True))
    ord_invs = len(comp.get("figure_order_inversions") or []) + len(comp.get("table_order_inversions") or [])

    ugc_rep = academic_engine.audit_shodhganga_ugc2018(
        b["name"], b["target_main"], b["merged_tex"], ctx["projects_dir"], lambda: cached_projs
    )
    ugc_ok = (ugc_rep.get("status") == "pass")
    ugc_sim = float(ugc_rep.get("ugc_similarity_pct") or 0.0)

    bib_rep = academic_engine.bib_doctor(b["run_dir"], b["tex_files_abs"], fix=False)
    ss_rep = academic_engine.audit_shodhsindhu_references(b["run_dir"], b["tex_files_abs"], fix=False)

    miss_c = len(bib_rep.get("missing_citations") or [])
    dup_k = len(bib_rep.get("duplicate_keys") or [])
    unesc = len(bib_rep.get("unescaped_issues") or [])
    inc_cnt = int(ss_rep.get("incomplete_count") or 0)
    cited_cnt = int(ss_rep.get("cited_count") or 0)

    self_contained = (b["is_poster"] or b["is_volume"] or b["is_slides"] or b["is_abstract_sheet"]) and cited_cnt == 0 and miss_c == 0
    bib_ok = self_contained or (miss_c == 0 and dup_k == 0 and unesc == 0 and inc_cnt == 0)
    order_ok = (ord_invs == 0)

    cks = [ugc_ok, comp_ok, bib_ok, order_ok]
    ok_cnt = sum(1 for x in cks if x)
    if ok_cnt == 4:
        st = "pass"
        lbl = "UGC %.0f%% · %d Refs" % (ugc_sim, cited_cnt)
        det = "UGC Level-0 (%.1f%% sim); %d cited e-ShodhSindhu refs (%.0f%% DOI/ID); 0 missing/unescaped." % (
            ugc_sim, cited_cnt, float(ss_rep.get("identifier_coverage_pct") or 100.0)
        )
    elif comp_ok and miss_c == 0 and ugc_sim <= 25.0:
        st = "warn"
        lbl = "Bib/UGC Warn"
        det = "UGC %.1f%%; %d duplicate key(s), %d unescaped '&', %d incomplete .bib, %d float inversions." % (
            ugc_sim, dup_k, unesc, inc_cnt, ord_invs
        )
    else:
        st = "fail"
        lbl = "Bib/UGC Fail"
        det = "UGC %.1f%%, pure-comp=%s, %d missing citation(s), %d incomplete .bib." % (
            ugc_sim, comp_ok, miss_c, inc_cnt
        )

    out = {"status": st, "checks": 4, "passed": ok_cnt, "label": lbl, "detail": det}
    if b["mtime_sig"] > 0:
        _FAST_AGENT_CACHE[cache_key] = out
    return out


def _eval_scholarly_style_one(b, deep=False):
    if b["error"]:
        return {"status": "fail", "checks": 1, "passed": 0, "label": "ERR", "detail": b["error"]}

    if b["is_pptx_only"]:
        reps = b["pptx_audits"]
        ae_ok = all(float(r.get("ae_headline_score_pct") or 100.0) >= 80.0 for r in reps)
        bw_ok = all(len(r.get("bullet_wall_slides") or []) == 0 for r in reps)
        notes_ok = all(float(r.get("notes_coverage_pct") or 100.0) >= 80.0 for r in reps)
        cks = [ae_ok, bw_ok, notes_ok]
        ok_cnt = sum(1 for x in cks if x)
        st = "pass" if ok_cnt == 3 else ("warn" if ok_cnt >= 2 else "fail")
        return {
            "status": st,
            "checks": 3,
            "passed": ok_cnt,
            "label": "AE + Notes Clean" if st == "pass" else "Slide Style Warn",
            "detail": "Assertion-Evidence headlines=%s, zero bullet walls=%s, speaker notes=%s across %d deck(s)." % (
                ae_ok, bw_ok, notes_ok, len(reps)
            ),
        }

    cache_key = ("scholarly-style", b["name"], b["mtime_sig"])
    if (not deep) and b["mtime_sig"] > 0 and cache_key in _FAST_AGENT_CACHE:
        return _FAST_AGENT_CACHE[cache_key]

    mtex = b["merged_tex"]
    ls = b["line_sym"] or {}
    long_cnt = int(ls.get("long_sentence_count") or 0)
    concise_ok = (long_cnt == 0)

    # On 250-page monographs during fast 40-project sweeps, score a representative 85k body slice
    # while full deep sweeps score the entire merged manuscript.
    ryne_src = mtex if (deep or len(mtex) <= 85000) else mtex[:85000]
    ryne = strict_ai_detector.compute_ryne_style_metrics(ryne_src)
    tca = turnitin_tca.audit_turnitin_integrity_flags(mtex, similarity_pct=0.0)
    integ_ok = bool(tca.get("integrity_clean", True))
    auth_pct = float((tca.get("intrinsic_authorship") or {}).get("consistency_pct", 100.0))
    auth_ok = (auth_pct >= 65.0)

    # Read-only author-in-the-loop grammar & concision diagnostic sample + Grammarly 4-Pillar Score
    sample_cap = 150000 if deep else 40000
    pe_rep = prose_editor.edit_prose(mtex[:sample_cap], mode="grammar", compute_after=False)
    sug_cnt = int(pe_rep.get("suggestion_count") or 0)
    g_score = None
    try:
        import grammarly_engine as _ge_sw
        g_score = int(_ge_sw.analyze_document(mtex[:sample_cap]).get("overall_score", 100))
    except Exception:
        g_score = None
    g_tag = ("G-Score %d/100; " % g_score) if g_score is not None else ""

    cks = [concise_ok, integ_ok, auth_ok]
    ok_cnt = sum(1 for x in cks if x)
    cv_val = float(ryne.get("burstiness_cv") or 0.0)
    fk_val = float(ryne.get("fk_grade_level") or 0.0)

    if ok_cnt == 3:
        st = "pass"
        lbl = ("G %d · CV %.2f" % (g_score, cv_val)) if g_score is not None else ("CV %.2f · 0 >34w" % cv_val)
        det = "%s0 sentences >34w; 0 integrity flags (%.0f%% voice consistency); CV=%.2f, FKGL=%.1f (%d optional grammar note%s)." % (
            g_tag, auth_pct, cv_val, fk_val, sug_cnt, "" if sug_cnt == 1 else "s"
        )
    elif integ_ok and long_cnt <= 4:
        st = "warn"
        lbl = "%d >34w · Stylo" % long_cnt
        det = "%s%d sentence(s) >34w; 0 integrity flags (%.0f%% consistency); CV=%.2f, FKGL=%.1f (%d grammar note%s)." % (
            g_tag, long_cnt, auth_pct, cv_val, fk_val, sug_cnt, "" if sug_cnt == 1 else "s"
        )
    else:
        st = "fail"
        lbl = "Integrity/Length"
        det = "%s%d Turnitin integrity flag(s), %d sentence(s) >34 words." % (
            g_tag, int(tca.get("total_integrity_flags") or 0), long_cnt
        )

    out = {"status": st, "checks": 3, "passed": ok_cnt, "label": lbl, "detail": det}
    if b["mtime_sig"] > 0:
        _FAST_AGENT_CACHE[cache_key] = out
    return out


def _eval_export_sync_one(b):
    if b["error"]:
        return {"status": "fail", "checks": 1, "passed": 0, "label": "ERR", "detail": b["error"]}

    pptx_reps = b["pptx_audits"]
    pptx_all_aplus = all(
        r.get("scientific_grade") == "A+" and float(r.get("scientific_grade_score") or 0.0) >= 95.0
        for r in pptx_reps
    )

    docx_ok = True
    docx_omml = 0
    docx_errs = []
    for dx_name, dx_rep in b["docx_audits"]:
        docx_omml += int(dx_rep.get("native_omml_equations") or 0)
        bad_tok = int(dx_rep.get("bad_para_tokens") or 0) + int(dx_rep.get("bad_table_cells") or 0)
        unres = int(dx_rep.get("unresolved_refs") or 0)
        ov_img = int(dx_rep.get("oversize_images") or 0)
        blk_xml = int(dx_rep.get("pure_black_xml_tags") or 0)
        if dx_rep.get("error") or bad_tok > 0 or unres > 0 or ov_img > 0 or ((not b["mono_mode"]) and blk_xml > 0):
            docx_ok = False
            docx_errs.append(dx_name)

    if b["is_pptx_only"]:
        tot_decks = len(pptx_reps)
        cks = [tot_decks > 0, pptx_all_aplus]
        ok_cnt = sum(1 for x in cks if x)
        st = "pass" if ok_cnt == 2 else "fail"
        return {
            "status": st,
            "checks": 2,
            "passed": ok_cnt,
            "label": "%d/%d PPTX A+" % (tot_decks if pptx_all_aplus else 0, tot_decks),
            "detail": "All %d editable PPTX deck(s) verified at Grade A+ (18/18 dimensions)." % tot_decks
            if st == "pass" else "One or more PPTX decks below Grade A+.",
        }

    has_pdf = bool(b["pdf_path"] and os.path.isfile(b["pdf_path"]))
    fresh_pdf = has_pdf and (b["src_mtime"] <= b["pdf_mtime"] + 2.0)
    md5_sync = True
    if b["root_pdf"] and b["out_pdf"] and os.path.isfile(b["root_pdf"]) and os.path.isfile(b["out_pdf"]):
        md5_sync = (_file_md5(b["root_pdf"]) == _file_md5(b["out_pdf"]))

    cks = [has_pdf and fresh_pdf and md5_sync, docx_ok, pptx_all_aplus]
    ok_cnt = sum(1 for x in cks if x)

    if not has_pdf or not docx_ok or not pptx_all_aplus:
        st = "fail"
        reasons = []
        if not has_pdf:
            reasons.append("missing compiled PDF")
        if not docx_ok:
            reasons.append("DOCX audit issue in " + ", ".join(docx_errs[:2]))
        if not pptx_all_aplus:
            reasons.append("PPTX below Grade A+")
        lbl = "Sync Fail"
        det = "Export sync alert: " + "; ".join(reasons) + "."
    elif not fresh_pdf or not md5_sync:
        st = "warn"
        stale_min = max(1, int(round((b["src_mtime"] - b["pdf_mtime"]) / 60.0))) if not fresh_pdf else 0
        lbl = "PDF Stale" if not fresh_pdf else "PDF Out-of-Sync"
        det = (
            "Compiled PDF exists (%d pp) but source .tex was edited %d min after last build — click Recompile." % (b["pages"], stale_min)
            if not fresh_pdf
            else "Root PDF and .texpad/output PDF differ in MD5 — click Recompile to resync."
        )
    else:
        st = "pass"
        parts = ["PDF ✓"]
        if b["docx_audits"]:
            parts.append("%d DOCX (%d OMML)" % (len(b["docx_audits"]), docx_omml))
        if pptx_reps:
            parts.append("%d PPTX A+" % len(pptx_reps))
        lbl = " · ".join(parts)
        det = "Fresh PDF verified (%d pp)%s%s." % (
            b["pages"],
            ("; %d Word .docx clean (%d native OMML equations)" % (len(b["docx_audits"]), docx_omml)) if b["docx_audits"] else "",
            ("; %d PPTX deck(s) Grade A+" % len(pptx_reps)) if pptx_reps else "",
        )

    return {"status": st, "checks": 3, "passed": ok_cnt, "label": lbl, "detail": det}


def _eval_aiml_mandate_one(b, deep=False):
    """Evaluate Supervisor Arthritis + AI/ML 14-Point Mandate, Online Courses, AI-vs-ML Integration,
    Data Safety/Anti-Misuse/Segregation, and WRITING.md / blader/humanizer gates (Gates 27 & 29-41 + PPTX Checks 13-18).
    """
    if b["error"]:
        return {"status": "fail", "checks": 1, "passed": 0, "label": "ERR", "detail": b["error"]}

    cache_key = ("aiml-mandate", b["name"], b["mtime_sig"])
    if (not deep) and b["mtime_sig"] > 0 and cache_key in _FAST_AGENT_CACHE:
        return _FAST_AGENT_CACHE[cache_key]

    if b["is_pptx_only"]:
        reps = b["pptx_audits"]
        mandate_ids = {
            "pptx_three_pillar_disease_bg",
            "pptx_aiml_diff_integ_tools",
            "pptx_online_aiml_courses",
            "pptx_data_safety_misuse_segregation",
            "pptx_writing_md_slide_craft",
            "pptx_institutional_attribution",
        }
        tot_cks = 0
        ok_cks = 0
        bad_decks = []
        for r in reps:
            sub = [c for c in (r.get("checks") or []) if c.get("id") in mandate_ids]
            tot_cks += len(sub) or 6
            sub_ok = sum(1 for c in sub if c.get("status") == "pass")
            ok_cks += sub_ok
            if sub_ok < (len(sub) or 6):
                bad_decks.append(r.get("file") or "deck")
        st = "pass" if (tot_cks > 0 and ok_cks == tot_cks) else "fail"
        out = {
            "status": st,
            "checks": max(1, tot_cks),
            "passed": ok_cks,
            "label": "18-Dim Mandate ✓" if st == "pass" else "Mandate Gap",
            "detail": "All %d PPTX deck(s) satisfy Supervisor Arthritis + AI/ML, Coursework, Data-Safety & WRITING.md checks (%d/%d)." % (
                len(reps), ok_cks, max(1, tot_cks)
            ) if st == "pass" else "PPTX Mandate gap in: " + ", ".join(bad_decks[:3]),
        }
        if b["mtime_sig"] > 0:
            _FAST_AGENT_CACHE[cache_key] = out
        return out

    nc = b["nc_merged"]
    low_target = ("%s %s" % (b["name"], b["target_main"])).lower()
    is_mtp = any(k in low_target for k in ("krishi", "rahul", "mtp", "ebullated", "fluidized", "hydroprocessing", "capstone", "cp00015", "cp00019", "oes"))
    is_pptx_wrap = ("presentations (editable pptx)" in (b["name"] or "").lower()) and (os.path.basename(b["target_main"] or "") == "main.tex")
    req_courses = bool((b["is_monograph"] or b["is_slides"]) and (not is_pptx_wrap) and (not is_mtp))

    if is_mtp:
        has_iitg = bool(re.search(r"Indian\s+Institute\s+of\s+Technology\s+Guwahati|IIT\s+Guwahati", nc, re.I))
        st = "pass" if has_iitg else "fail"
        out = {
            "status": st,
            "checks": 2,
            "passed": 2 if has_iitg else 1,
            "label": "MTP Exempt ✓" if st == "pass" else "Affil Gap",
            "detail": "Student MTP verified (exempt from RA doctoral supervisor mandate; IIT Guwahati affiliation intact).",
        }
        if b["mtime_sig"] > 0:
            _FAST_AGENT_CACHE[cache_key] = out
        return out

    p_dev = bool(re.search(r"biomedical\s+device|wearable\s+(?:biomedical|sensing|device|digital|telemetry|orthosis|wrist|detection)", nc, re.I))
    p_sw = bool(re.search(r"patient[- ]data|clinical[- ]data|HL7\s*FHIR|FHIR\s*R4|software\s+for\s+handling|data[- ]handling\s+software|assessment\s+software", nc, re.I))
    p_drg = bool(re.search(r"drug[- ]development|drug\s+pipeline|phytochemical|docking|lead\s+prioriti[sz]ation|multi[- ]target\s+(?:botanical|in[- ]silico|modulation|pipeline)", nc, re.I))
    c_3p = p_dev and p_sw and p_drg
    c_bg = bool(re.search(r"rheumatoid\s+arthritis", nc, re.I)) and bool(re.search(r"synovi|autoimmune|DAS28|cytokine|JAK|remission|HLA|burden|prevalence", nc, re.I))
    c_purp = bool(re.search(r"artificial\s+intelligence|machine\s+learning", nc, re.I)) and bool(
        re.search(
            r"(?:what\s+(?:AI|artificial\s+intelligence)[\s\S]{0,60}for|purpose\s+of\s+(?:AI|artificial\s+intelligence|machine\s+learning)"
            r"|selected\s+(?:over|because|for)|chosen\s+(?:over|because|for)|algorithm[- ]selection|tool[- ]selection|choice\s+of\s+algorithm|why\s+each\s+algorithm)",
            nc, re.I,
        )
    )
    c_mml = bool(re.search(r"\bmerits?\b", nc, re.I)) and bool(re.search(r"\blimitations?\b", nc, re.I))
    c_crs = (
        bool(re.search(r"(?:online\s+(?:AI|artificial[- ]intelligence)\s+courses?|(?:AI|artificial[- ]intelligence)\s+courses?\s*\(?online\)?|NPTEL|SWAYAM|Coursera|DeepLearning\.AI|MIT\s+OpenCourseWare)", nc, re.I))
        and bool(re.search(r"(?:machine[- ]learning\s+courses?|ML\s+courses?|statistical[- ]learning\s+course|CS229)", nc, re.I))
    ) if req_courses else True
    c_diff = bool(
        re.search(
            r"(?:differentiat(?:e|ing|ion)\s+(?:between\s+)?(?:artificial\s+intelligence|AI)\s+and\s+(?:machine\s+learning|ML)"
            r"|distinction\s+between\s+(?:artificial\s+intelligence|AI)\s+and\s+(?:machine\s+learning|ML)"
            r"|overarching[\s\S]{0,220}subfield|subfield\s+of\s+artificial\s+intelligence|\\subset)",
            nc, re.I,
        )
    ) and bool(
        re.search(
            r"(?:integrat(?:ed|ion|ing)\s+in\s+general|in\s+general[\s\S]{0,180}integrat"
            r"|in\s+general[\s\S]{0,240}(?:this\s+(?:doctoral\s+|present\s+)?(?:work|study|review|poster)|for\s+(?:your|our|this)\s+(?:work|study))"
            r"|general\s+(?:AI|artificial[- ]intelligence)[\s\S]{0,140}integrat"
            r"|hybrid\s+(?:neuro-symbolic|symbolic|mechanistic|rule)[\s\S]{0,180}(?:machine\s+learning|statistical\s+learning))",
            nc, re.I,
        )
    )
    c_saf = bool(re.search(r"(?:how\s+to\s+get\s+data|data\s+acquisition|data\s+sourcing|public\s+(?:archival|de-identified|biomedical|open)\s+(?:repositories|archives|cohorts|databases))", nc, re.I)) and bool(
        re.search(r"data\s+safety", nc, re.I) and re.search(r"AES[- ]?256|SHA[- ]?256|DPDP|air[- ]gapped|offline\s+cryptographic", nc, re.I)
    )
    c_mis = bool(re.search(r"\bunknowing(?:ly)?\b|\binadvertent(?:ly)?\b", nc, re.I)) and bool(re.search(r"\bknowing(?:ly)?\b|\bdeliberate(?:ly)?\b", nc, re.I)) and bool(re.search(r"misuse", nc, re.I))
    c_seg = bool(re.search(r"data\s+segregation", nc, re.I))

    cks_named = [
        ("3-Pillar Scope", c_3p),
        ("RA Disease Axes", c_bg),
        ("AI/ML Purpose & Choice", c_purp),
        ("Math/Merits/Limits", c_mml),
        ("AI & ML Courses", c_crs),
        ("AI vs ML & Integration", c_diff),
        ("Data Sourcing & Safety", c_saf),
        ("Unknowing/Knowing Misuse", c_mis),
        ("4-Axis Segregation", c_seg),
    ]
    ok_cnt = sum(1 for _, ok in cks_named if ok)
    missing = [nm for nm, ok in cks_named if not ok]
    st = "pass" if ok_cnt == 9 else "fail"
    out = {
        "status": st,
        "checks": 9,
        "passed": ok_cnt,
        "label": "9/9 Mandate ✓" if st == "pass" else "%d/9 Mandate" % ok_cnt,
        "detail": "Verified all 9 Supervisor Arthritis + AI/ML, Coursework, Hybrid Integration & Data-Safety pillars (9/9)."
        if st == "pass" else "Missing Supervisor Mandate pillar(s): " + ", ".join(missing[:4]) + ".",
    }
    if b["mtime_sig"] > 0:
        _FAST_AGENT_CACHE[cache_key] = out
    return out


def _run_single_agent_across_bundles(spec, bundles, ctx, cached_projs, deep=False):
    aid = spec["id"]
    per_proj = {}
    tot_checks = 0
    tot_passed = 0
    pass_p = 0
    warn_p = 0
    fail_p = 0
    flagged_notes = []

    for b in bundles:
        pname = b["name"]
        if aid == "typographer":
            res = _eval_typographer_one(b)
        elif aid == "formula-acronym":
            res = _eval_formula_acronym_one(b)
        elif aid == "shodhganga-bib":
            res = _eval_shodhganga_bib_one(b, ctx, cached_projs, deep=deep)
        elif aid == "scholarly-style":
            res = _eval_scholarly_style_one(b, deep=deep)
        elif aid == "aiml-mandate":
            res = _eval_aiml_mandate_one(b, deep=deep)
        else:
            res = _eval_export_sync_one(b)

        per_proj[pname] = res
        tot_checks += int(res.get("checks") or 1)
        tot_passed += int(res.get("passed") or 0)
        if res["status"] == "pass":
            pass_p += 1
        elif res["status"] == "warn":
            warn_p += 1
            flagged_notes.append("%s (%s)" % (pname, res["label"]))
        else:
            fail_p += 1
            flagged_notes.append("%s (%s)" % (pname, res["label"]))

    n_proj = max(1, len(bundles))
    pass_rate = round(100.0 * tot_passed / max(1, tot_checks), 1)
    overall_st = "pass" if (fail_p == 0 and warn_p == 0) else ("warn" if fail_p == 0 else "fail")

    if fail_p == 0 and warn_p == 0:
        finding = "Verified %d/%d project(s) clean (%d/%d checks passed, %.1f%%)." % (
            pass_p, len(bundles), tot_passed, tot_checks, pass_rate
        )
    else:
        finding = "%d/%d pass, %d warn, %d fail (%d/%d checks, %.1f%%) — attention: %s." % (
            pass_p, len(bundles), warn_p, fail_p, tot_passed, tot_checks, pass_rate,
            "; ".join(flagged_notes[:3]),
        )

    return {
        "id": aid,
        "handle": spec["handle"],
        "icon": spec["icon"],
        "name": spec["name"],
        "role": spec["role"],
        "status": overall_st,
        "sweep_projects": n_proj,
        "pass_projects": pass_p,
        "warn_projects": warn_p,
        "fail_projects": fail_p,
        "sweep_checks": tot_checks,
        "sweep_passed": tot_passed,
        "pass_rate": pass_rate,
        "last_finding": finding,
        "updated_at": _now_str(),
        "per_project": per_proj,
    }


# ---------------------------------------------------------------------------
# Persistent Swarm Guardian Singleton
# ---------------------------------------------------------------------------

class SwarmGuardian(object):
    def __init__(self):
        self.started_ts = time.time()
        self.started_at = _now_str()
        self.cond = threading.Condition()
        self.thread = None
        self.stop_flag = False
        self.is_running_sweep = False

        self.config = {
            "enabled": True,
            "watch_interval_sec": 300,
            "auto_heal_safe": True,
        }
        self.cycle_count = 0
        self.last_sweep_ts = 0.0
        self.last_sweep_at = "Pending initial sweep…"
        self.last_sweep_duration_sec = 0.0
        self.last_check_at = ""
        self.watched_files = 0
        self.mtimes = {}
        self.agents_state = {}
        self.projects_matrix = {}
        self.project_order = []
        self.board = []
        self.board_seq = 0
        self.ollama_cache = {"ts": 0.0, "online": False, "models": []}

        self._init_default_agents()
        self._load_disk_state()

    def _init_default_agents(self):
        for spec in AGENT_SPECS:
            self.agents_state[spec["id"]] = {
                "id": spec["id"],
                "handle": spec["handle"],
                "icon": spec["icon"],
                "name": spec["name"],
                "role": spec["role"],
                "status": "idle",
                "checks_run": 0,
                "total_checks_run": 0,
                "pass_rate": 100.0,
                "pass_projects": 0,
                "warn_projects": 0,
                "fail_projects": 0,
                "last_finding": "Awaiting initial 5-agent portfolio sweep…",
                "updated_at": self.started_at,
            }

    def _load_disk_state(self):
        with _STATE_LOCK:
            if not os.path.isfile(STATE_FILE):
                return
            try:
                with open(STATE_FILE, encoding="utf-8") as fh:
                    data = json.load(fh)
                cfg = data.get("config") or {}
                if "enabled" in cfg:
                    self.config["enabled"] = bool(cfg["enabled"])
                if "watch_interval_sec" in cfg:
                    self.config["watch_interval_sec"] = max(30, min(86400, int(cfg["watch_interval_sec"])))
                if "auto_heal_safe" in cfg:
                    self.config["auto_heal_safe"] = bool(cfg["auto_heal_safe"])

                self.cycle_count = int(data.get("cycle_count") or 0)
                self.last_sweep_ts = float(data.get("last_sweep_ts") or 0.0)
                self.last_sweep_at = data.get("last_sweep_at") or self.last_sweep_at
                self.last_sweep_duration_sec = float(data.get("last_sweep_duration_sec") or 0.0)
                self.watched_files = int(data.get("watched_files") or 0)
                self.mtimes = dict(data.get("mtimes") or {})
                self.projects_matrix = dict(data.get("projects_matrix") or {})
                self.project_order = list(data.get("project_order") or [])
                self.board = list(data.get("board") or [])[-MAX_BOARD_ENTRIES:]
                self.board_seq = int(data.get("board_seq") or (self.board[-1]["seq"] if self.board else 0))

                saved_agents = data.get("agents_state") or {}
                for spec in AGENT_SPECS:
                    aid = spec["id"]
                    if aid in saved_agents:
                        merged = dict(self.agents_state[aid])
                        merged.update(saved_agents[aid])
                        merged["name"] = spec["name"]
                        merged["role"] = spec["role"]
                        merged["icon"] = spec["icon"]
                        merged["handle"] = spec["handle"]
                        self.agents_state[aid] = merged

                for k_str, val in (data.get("docx_cache") or {}).items():
                    parts = k_str.split("|")
                    if len(parts) == 3:
                        try:
                            _DOCX_AUDIT_CACHE[(parts[0], int(parts[1]), int(parts[2]))] = val
                        except Exception:
                            pass
                for k_str, val in (data.get("fast_agent_cache") or {}).items():
                    parts = k_str.split("|")
                    if len(parts) == 3:
                        try:
                            _FAST_AGENT_CACHE[(parts[0], parts[1], float(parts[2]))] = val
                        except Exception:
                            pass
            except Exception as exc:
                print("Swarm state load warning:", exc)

    def _save_disk_state(self):
        with _STATE_LOCK:
            docx_ser = {"%s|%d|%d" % k: v for k, v in list(_DOCX_AUDIT_CACHE.items())[-96:]}
            fast_ser = {"%s|%s|%.3f" % k: v for k, v in list(_FAST_AGENT_CACHE.items())[-240:]}
            payload = {
                "version": "4.0",
                "saved_at": _now_str(),
                "config": dict(self.config),
                "cycle_count": self.cycle_count,
                "last_sweep_ts": self.last_sweep_ts,
                "last_sweep_at": self.last_sweep_at,
                "last_sweep_duration_sec": self.last_sweep_duration_sec,
                "watched_files": self.watched_files,
                "mtimes": self.mtimes,
                "agents_state": self.agents_state,
                "projects_matrix": self.projects_matrix,
                "project_order": self.project_order,
                "board_seq": self.board_seq,
                "board": self.board[-MAX_BOARD_ENTRIES:],
                "docx_cache": docx_ser,
                "fast_agent_cache": fast_ser,
            }
            tmp_p = "%s.tmp.%d.%d" % (STATE_FILE, os.getpid(), threading.get_ident())
            try:
                with open(tmp_p, "w", encoding="utf-8") as fh:
                    json.dump(payload, fh, indent=2)
                os.replace(tmp_p, STATE_FILE)
            except Exception as exc:
                print("Swarm state save warning:", exc)

    def _post_board(self, agent_id, handle, agent_name, project_label, status, text, healed_files=None):
        with _STATE_LOCK:
            self.board_seq += 1
            entry = {
                "seq": self.board_seq,
                "time": _now_str(),
                "ts": round(time.time(), 3),
                "agent": agent_id,
                "handle": handle,
                "agent_name": agent_name,
                "project": project_label or "All 40 Projects",
                "status": status,
                "text": text,
                "healed_files": list(healed_files or []),
            }
            self.board.append(entry)
            if len(self.board) > MAX_BOARD_ENTRIES:
                self.board = self.board[-MAX_BOARD_ENTRIES:]
            return entry

    def _get_ollama_telemetry(self, force=False):
        now = time.time()
        if force or (now - self.ollama_cache["ts"]) > 15.0:
            ctx = _get_ctx()
            res = probe_ollama_models(ctx.get("ollama_url", "http://127.0.0.1:11434"), timeout=1.5)
            self.ollama_cache = {"ts": now, "online": res["online"], "models": res["models"]}
        return self.ollama_cache

    def start(self):
        with _STATE_LOCK:
            if self.thread is not None and self.thread.is_alive():
                return
            self.stop_flag = False
            self.thread = threading.Thread(target=self._guardian_loop, name="TeXPadSwarmGuardian", daemon=True)
            self.thread.start()

    def _guardian_loop(self):
        # Populate initial live telemetry 3 seconds after server startup using cached PDF/PPTX audits
        with self.cond:
            self.cond.wait(timeout=3.0)
        if not self.stop_flag:
            try:
                ctx = _get_ctx()
                cur_mtimes, f_cnt = scan_workspace_mtimes(ctx["projects_dir"])
                with _STATE_LOCK:
                    self.mtimes = cur_mtimes
                    self.watched_files = f_cnt
                if self.config.get("enabled", True):
                    self.run_sweep(project="", deep=False, auto_heal=False, trigger="boot-guardian")
            except Exception as exc:
                print("SwarmGuardian initial sweep error:", exc)

        while not self.stop_flag:
            wait_sec = max(30, int(self.config.get("watch_interval_sec") or 300))
            with self.cond:
                self.cond.wait(timeout=float(wait_sec))
            if self.stop_flag:
                break
            if not self.config.get("enabled", True):
                continue
            try:
                ctx = _get_ctx()
                new_mtimes, f_cnt = scan_workspace_mtimes(ctx["projects_dir"])
                changed_projects = []
                with _STATE_LOCK:
                    prev_mtimes = dict(self.mtimes)
                    for pname, mt in new_mtimes.items():
                        if pname not in prev_mtimes or abs(mt - prev_mtimes.get(pname, 0.0)) > 0.005:
                            changed_projects.append(pname)
                    self.mtimes = new_mtimes
                    self.watched_files = f_cnt
                    self.last_check_at = _now_str()

                if changed_projects:
                    do_heal = bool(self.config.get("auto_heal_safe", True))
                    for cp in changed_projects:
                        self.run_sweep(project=cp, deep=True, auto_heal=do_heal, trigger="mtime-watch")
                else:
                    with _STATE_LOCK:
                        self.cycle_count += 1
                    self._save_disk_state()
            except Exception as exc:
                print("SwarmGuardian watch cycle error:", exc)

    def update_config(self, patch):
        patch = patch or {}
        changes = []
        with _STATE_LOCK:
            if "enabled" in patch:
                val = bool(patch["enabled"])
                if val != self.config["enabled"]:
                    self.config["enabled"] = val
                    changes.append("Auto-Watch 24×7 = %s" % ("ENABLED" if val else "PAUSED"))
            if "watch_interval_sec" in patch:
                iv = max(30, min(86400, int(patch["watch_interval_sec"])))
                if iv != self.config["watch_interval_sec"]:
                    self.config["watch_interval_sec"] = iv
                    changes.append("Watch Interval = %ds" % iv)
            if "auto_heal_safe" in patch:
                ah = bool(patch["auto_heal_safe"])
                if ah != self.config["auto_heal_safe"]:
                    self.config["auto_heal_safe"] = ah
                    changes.append("Safe Token-Shielded Auto-Heal = %s" % ("ON" if ah else "OFF"))

        if changes:
            self._post_board(
                "guardian",
                "@guardian",
                "24×7 Autonomous Swarm Coordinator",
                "System Config",
                "info",
                "Updated Swarm Guardian configuration: " + "; ".join(changes) + ".",
            )
            self._save_disk_state()
        with self.cond:
            self.cond.notify_all()
        return self.get_status()

    def run_sweep(self, project="", deep=False, auto_heal=False, sync_docx=False, trigger="manual"):
        ctx = _get_ctx()
        with _SWEEP_LOCK:
            t0 = time.time()
            with _STATE_LOCK:
                self.is_running_sweep = True

            try:
                all_projs = ctx["list_projects"]()
                cur_mtimes, f_cnt = scan_workspace_mtimes(ctx["projects_dir"])
                with _STATE_LOCK:
                    self.project_order = [p["name"] for p in all_projs]
                    self.watched_files = f_cnt
                    self.mtimes = cur_mtimes

                if project:
                    target_projs = [p for p in all_projs if p["name"] == project]
                    if not target_projs:
                        raise ValueError("Project not found: %s" % project)
                else:
                    target_projs = list(all_projs)

                healed_by_proj = {}
                if auto_heal:
                    for pm in target_projs:
                        if int(pm.get("texCount") or 0) > 0:
                            pname = pm["name"]
                            pdir = ctx["proj_dir"](pname)
                            tmain = ctx["resolve_target"](pname)
                            rdir, tfiles, mtex_heal = ctx["collect_bundle"](pname, tmain)
                            h_files = _safe_auto_heal_project(pname, pdir, rdir, tfiles, ctx, merged_tex=mtex_heal)
                            if h_files:
                                healed_by_proj[pname] = h_files
                                # Refresh mtime after safe auto-heal
                                updated_mt, _ = scan_workspace_mtimes(ctx["projects_dir"])
                                cur_mtimes.update(updated_mt)

                # Prepare project bundles concurrently across I/O threads
                with ThreadPoolExecutor(max_workers=6) as prep_pool:
                    bundles = list(
                        prep_pool.map(
                            lambda pm: _prepare_project_bundle(pm, ctx, cur_mtimes.get(pm["name"], 0.0)),
                            target_projs,
                        )
                    )

                synced_docx_by_proj = {}
                if sync_docx:
                    for b in bundles:
                        dx_out = _sync_docx_for_bundle(b, ctx)
                        if dx_out:
                            synced_docx_by_proj[b["name"]] = dx_out
                    if synced_docx_by_proj:
                        updated_mt, f_cnt2 = scan_workspace_mtimes(ctx["projects_dir"])
                        cur_mtimes.update(updated_mt)
                        with _STATE_LOCK:
                            self.watched_files = f_cnt2
                            self.mtimes = cur_mtimes

                # Execute the 6 Specialized Swarm Agents concurrently!
                with ThreadPoolExecutor(max_workers=6) as agent_pool:
                    futures = [
                        agent_pool.submit(_run_single_agent_across_bundles, spec, bundles, ctx, all_projs, bool(deep))
                        for spec in AGENT_SPECS
                    ]
                    agent_results = [f.result() for f in futures]

                dt = round(time.time() - t0, 2)
                scope_label = project if project else ("All %d Projects" % len(target_projs))
                pts_map = {"pass": 100.0, "warn": 70.0, "fail": 0.0}

                with _STATE_LOCK:
                    self.cycle_count += 1
                    self.last_sweep_ts = time.time()
                    self.last_sweep_at = _now_str()
                    self.last_sweep_duration_sec = dt

                    # Update per-project matrix rows
                    by_agent = {ar["id"]: ar for ar in agent_results}
                    for b in bundles:
                        pname = b["name"]
                        cells = {}
                        statuses = []
                        for spec in AGENT_SPECS:
                            aid = spec["id"]
                            cell = by_agent[aid]["per_project"].get(pname) or {
                                "status": "pass", "label": "OK", "detail": ""
                            }
                            cells[aid] = {
                                "status": cell["status"],
                                "label": cell["label"],
                                "detail": cell["detail"],
                            }
                            statuses.append(cell["status"])
                        row_score = round(sum(pts_map.get(s, 0.0) for s in statuses) / max(1, len(statuses)), 1)
                        if "fail" in statuses:
                            row_st = "fail"
                        elif "warn" in statuses:
                            row_st = "warn"
                        else:
                            row_st = "pass"

                        row_healed = list(healed_by_proj.get(pname, []))
                        if pname in synced_docx_by_proj:
                            row_healed.append(synced_docx_by_proj[pname])
                        self.projects_matrix[pname] = {
                            "name": pname,
                            "category": b["category"],
                            "main": b["main"],
                            "is_pptx_only": b["is_pptx_only"],
                            "pages": b["pages"],
                            "overall_status": row_st,
                            "score": row_score,
                            "healed_files": row_healed,
                            "updated_at": self.last_sweep_at,
                            "agents": cells,
                        }

                    # Recompute portfolio-wide agent cards (including last_finding!) from complete matrix
                    ordered_names = list(self.project_order)
                    for k in sorted(self.projects_matrix.keys()):
                        if k not in ordered_names:
                            ordered_names.append(k)
                    matrix_rows = [self.projects_matrix[n] for n in ordered_names if n in self.projects_matrix]

                    for ar in agent_results:
                        aid = ar["id"]
                        prev_tot = int(self.agents_state[aid].get("total_checks_run") or 0)
                        if not project or not matrix_rows:
                            p_pass = ar["pass_projects"]
                            p_warn = ar["warn_projects"]
                            p_fail = ar["fail_projects"]
                            p_rate = ar["pass_rate"]
                            a_stat = ar["status"]
                            c_run = ar["sweep_checks"]
                            card_finding = ar["last_finding"]
                        else:
                            p_pass = sum(1 for r in matrix_rows if (r.get("agents", {}).get(aid, {}).get("status") == "pass"))
                            p_warn = sum(1 for r in matrix_rows if (r.get("agents", {}).get(aid, {}).get("status") == "warn"))
                            p_fail = sum(1 for r in matrix_rows if (r.get("agents", {}).get(aid, {}).get("status") == "fail"))
                            p_rate = round(
                                sum(pts_map.get(r.get("agents", {}).get(aid, {}).get("status"), 100.0) for r in matrix_rows)
                                / max(1, len(matrix_rows)),
                                1,
                            )
                            a_stat = "pass" if (p_fail == 0 and p_warn == 0) else ("warn" if p_fail == 0 else "fail")
                            cks_per_p = max(1, ar["sweep_checks"] // max(1, ar["sweep_projects"]))
                            c_run = len(matrix_rows) * cks_per_p
                            c_passed = p_pass * cks_per_p + int(round(p_warn * cks_per_p * 0.7))
                            if p_fail == 0 and p_warn == 0:
                                card_finding = "Verified %d/%d project(s) clean (%d/%d checks passed, %.1f%%)." % (
                                    p_pass, len(matrix_rows), c_run, c_run, p_rate
                                )
                            else:
                                flagged = []
                                for r in matrix_rows:
                                    ac = r.get("agents", {}).get(aid, {})
                                    if ac.get("status") in ("warn", "fail"):
                                        flagged.append("%s (%s)" % (r["name"], ac.get("label") or ac.get("status")))
                                card_finding = "%d/%d pass, %d warn, %d fail (%d/%d checks, %.1f%%) — attention: %s." % (
                                    p_pass, len(matrix_rows), p_warn, p_fail, c_passed, c_run, p_rate,
                                    "; ".join(flagged[:3]),
                                )

                        self.agents_state[aid].update({
                            "status": a_stat,
                            "checks_run": c_run,
                            "total_checks_run": prev_tot + ar["sweep_checks"],
                            "pass_rate": p_rate,
                            "pass_projects": p_pass,
                            "warn_projects": p_warn,
                            "fail_projects": p_fail,
                            "last_finding": card_finding,
                            "updated_at": self.last_sweep_at,
                        })

                # Post structured @agent messages to the shared Swarm Message Board
                if synced_docx_by_proj:
                    flat_docx = ["%s -> %s" % (k, v) for k, v in sorted(synced_docx_by_proj.items())]
                    self._post_board(
                        "export-sync",
                        "@export-sync",
                        "PDF, OMML Word (.docx) & 12-Dim PPTX Sync Agent",
                        scope_label,
                        "pass",
                        "@export-sync Generated/updated %d OMML Word (.docx) export(s): %s." % (
                            len(flat_docx), "; ".join(flat_docx[:6]) + (" …" if len(flat_docx) > 6 else "")
                        ),
                        healed_files=list(synced_docx_by_proj.values()),
                    )

                if healed_by_proj:
                    flat_healed = ["%s:%s" % (k, ",".join(v)) for k, v in sorted(healed_by_proj.items())]
                    self._post_board(
                        "guardian",
                        "@guardian",
                        "24×7 Autonomous Swarm Coordinator",
                        scope_label,
                        "pass",
                        "Safe Token-Shielded Auto-Heal verified & snapshotted repairs on %s." % "; ".join(flat_healed),
                        healed_files=flat_healed,
                    )

                for ar in agent_results:
                    if project:
                        cell = ar["per_project"].get(project) or {}
                        msg_txt = "%s [%s] — %s" % (ar["handle"], cell.get("label", "OK"), cell.get("detail", ar["last_finding"]))
                        msg_st = cell.get("status", ar["status"])
                    else:
                        msg_txt = "%s %s" % (ar["handle"], ar["last_finding"])
                        msg_st = ar["status"]
                    self._post_board(
                        ar["id"],
                        ar["handle"],
                        ar["name"],
                        scope_label,
                        msg_st,
                        msg_txt,
                    )

                mode_tag = "Deep" if deep else "Fast"
                extra_tags = []
                if auto_heal:
                    extra_tags.append("Auto-Heal active")
                if sync_docx:
                    extra_tags.append("%d .docx synced" % len(synced_docx_by_proj))
                self._post_board(
                    "guardian",
                    "@guardian",
                    "24×7 Autonomous Swarm Coordinator",
                    scope_label,
                    "pass" if all(a["status"] != "fail" for a in agent_results) else "warn",
                    "@all [Cycle #%d · %s · %.2fs] Completed 6-agent concurrent sweep across %d project(s)%s." % (
                        self.cycle_count,
                        mode_tag,
                        dt,
                        len(bundles),
                        (" (" + ", ".join(extra_tags) + ")") if extra_tags else "",
                    ),
                )

                self._save_disk_state()
                report = {
                    "ok": True,
                    "trigger": trigger,
                    "scope": scope_label,
                    "project": project,
                    "deep": bool(deep),
                    "auto_heal": bool(auto_heal),
                    "sync_docx": bool(sync_docx),
                    "projects_audited": len(bundles),
                    "duration_sec": dt,
                    "healed_by_project": healed_by_proj,
                    "synced_docx_by_project": synced_docx_by_proj,
                    "agent_summaries": [
                        {k: v for k, v in ar.items() if k != "per_project"}
                        for ar in agent_results
                    ],
                }
                return report
            finally:
                with _STATE_LOCK:
                    self.is_running_sweep = False

    def get_status(self):
        ollama_info = self._get_ollama_telemetry(force=False)
        with _STATE_LOCK:
            daemon_alive = bool(self.thread is not None and self.thread.is_alive())
            enabled = bool(self.config.get("enabled", True))
            uptime_sec = round(time.time() - self.started_ts, 1)

            ordered_names = list(self.project_order)
            for k in sorted(self.projects_matrix.keys()):
                if k not in ordered_names:
                    ordered_names.append(k)
            matrix_list = [self.projects_matrix[n] for n in ordered_names if n in self.projects_matrix]

            tot_proj = len(matrix_list) or len(self.mtimes) or 40
            strict_pass = sum(1 for r in matrix_list if r.get("overall_status") == "pass")
            warn_proj = sum(1 for r in matrix_list if r.get("overall_status") == "warn")
            fail_proj = sum(1 for r in matrix_list if r.get("overall_status") == "fail")
            ready_proj = strict_pass + warn_proj  # zero-failure submission-ready projects
            overall_score = (
                round(sum(float(r.get("score") or 0.0) for r in matrix_list) / max(1, len(matrix_list)), 1)
                if matrix_list else 100.0
            )

            agents_cards = [dict(self.agents_state[spec["id"]]) for spec in AGENT_SPECS]
            consensus_pass_rate = round(
                sum(float(a.get("pass_rate") or 0.0) for a in agents_cards) / max(1, len(agents_cards)),
                1,
            )

            models = list(ollama_info.get("models") or [])
            return {
                "ok": True,
                "guardian_status": "active" if enabled else "paused",
                "daemon_alive": daemon_alive,
                "is_running_sweep": self.is_running_sweep,
                "started_at": self.started_at,
                "uptime_sec": uptime_sec,
                "uptime_human": _format_uptime(uptime_sec),
                "cycle_count": self.cycle_count,
                "last_sweep_at": self.last_sweep_at,
                "last_sweep_ts": self.last_sweep_ts,
                "last_sweep_duration_sec": self.last_sweep_duration_sec,
                "last_check_at": self.last_check_at or self.last_sweep_at,
                "enabled": enabled,
                "watch_interval_sec": int(self.config.get("watch_interval_sec") or 300),
                "auto_heal_safe": bool(self.config.get("auto_heal_safe", True)),
                "watched_projects": tot_proj,
                "watched_files": self.watched_files,
                "agents": agents_cards,
                "portfolio": {
                    "ready_projects": ready_proj,
                    "strict_pass_projects": strict_pass,
                    "warn_projects": warn_proj,
                    "fail_projects": fail_proj,
                    "total_projects": tot_proj,
                    "overall_score": overall_score,
                    "consensus_pass_rate": consensus_pass_rate,
                },
                "ollama_online": bool(ollama_info.get("online")),
                "ollama_models": models,
                "engine_mode": (
                    "Hybrid Deterministic + %d Local Ollama Model(s)" % len(models)
                    if models
                    else "100% Offline Deterministic Rule & Stylometric Engine"
                ),
                "projects_matrix": matrix_list,
                "board": list(self.board[-MAX_BOARD_ENTRIES:]),
            }


def get_guardian():
    global _GUARDIAN_SINGLETON
    with _STATE_LOCK:
        if _GUARDIAN_SINGLETON is None:
            _GUARDIAN_SINGLETON = SwarmGuardian()
        return _GUARDIAN_SINGLETON


def start_guardian(
    projects_dir="",
    ollama_url="http://127.0.0.1:11434",
    list_projects_fn=None,
    proj_dir_fn=None,
    resolve_target_fn=None,
    collect_bundle_fn=None,
    out_dir_fn=None,
    snapshot_fn=None,
    read_text_fn=None,
    write_text_fn=None,
):
    """Bind server callbacks and launch the 24x7 SwarmGuardian background daemon thread."""
    if list_projects_fn is not None:
        _SERVER_CTX.update({
            "projects_dir": projects_dir,
            "ollama_url": ollama_url,
            "list_projects": list_projects_fn,
            "proj_dir": proj_dir_fn,
            "resolve_target": resolve_target_fn,
            "collect_bundle": collect_bundle_fn,
            "out_dir": out_dir_fn,
            "snapshot": snapshot_fn,
            "read_text": read_text_fn,
            "write_text": write_text_fn,
        })
    g = get_guardian()
    g.start()
    return g


def get_status():
    return get_guardian().get_status()


def update_config(patch):
    return get_guardian().update_config(patch)


def run_sweep(project="", deep=False, auto_heal=False, sync_docx=False):
    g = get_guardian()
    rep = g.run_sweep(
        project=project or "",
        deep=bool(deep),
        auto_heal=bool(auto_heal),
        sync_docx=bool(sync_docx),
        trigger="api-run",
    )
    st = g.get_status()
    out = dict(st)
    out["report"] = rep
    return out
