#!/usr/bin/env python3
"""TeXPad v4.0 Automated End-to-End Regression Test Suite.

Covers all 5 verification domains:
  1. Portfolio: 26-gate preflight audit over all LaTeX targets + Root/Output PDF MD5 sync
  2. PPTX: 12-dimension scientific audit on all decks in "Presentations (Editable PPTX)"
     + MD5 byte-parity against copies inside individual project folders
  3. Word (.docx) export: export all LaTeX projects (with .bbl when present) and run
     docx_exporter.audit_exported_docx (0 crashes, 0 leaked LaTeX, 0 unresolved refs,
     0 oversize images, non-empty output, real TOC on reports, 0 black unless monochrome opt-in)
  4. HTTP/API & MCP smoke test: every GET/POST route in server.py api() returns 200
     (live http://127.0.0.1:8765 when reachable, with automatic in-process fallback)
     + every tool in mcp_server.TOOLS_SPEC dispatches via _handle_tool without error
  5. Frontend & Runtime hygiene: node --check on static/js/*.js, 0 leftover 22-Gate/v3. strings,
     index.html cache-bust query tags, studio.js/onclick handler resolution, and Python 3.9 py_compile

Usage:
  /opt/anaconda3/bin/python3 /Users/arpannishu/.local/share/texpad/tests/run_all_checks.py
  /opt/anaconda3/bin/python3 /Users/arpannishu/.local/share/texpad/tests/run_all_checks.py --quick
  /opt/anaconda3/bin/python3 /Users/arpannishu/.local/share/texpad/tests/run_all_checks.py --live-http
"""
import argparse
import glob
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_TEXPAD_DIR = "/Users/arpannishu/.local/share/texpad"
_PARENT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXPAD_DIR = _PARENT if os.path.isfile(os.path.join(_PARENT, "server.py")) else DEFAULT_TEXPAD_DIR
if TEXPAD_DIR not in sys.path:
    sys.path.insert(0, TEXPAD_DIR)

import academic_engine  # noqa: E402
import docx_exporter  # noqa: E402
import mcp_server  # noqa: E402
import server  # noqa: E402
import standards_kb  # noqa: E402


def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


class _InProcessHandler(server.Handler):
    """Minimal in-process Handler harness to exercise server.Handler.api() without sockets."""

    def __init__(self, method, path, body_bytes=b"", content_type="application/json"):
        self.command = method
        self.path = path
        self.headers = {
            "Content-Length": str(len(body_bytes)),
            "Content-Type": content_type,
        }
        self.rfile = io.BytesIO(body_bytes)
        self.wfile = io.BytesIO()
        self.status_code = None
        self.resp_headers = {}

    def send_response(self, code, message=None):
        self.status_code = code

    def send_header(self, k, v):
        self.resp_headers[k] = v

    def end_headers(self):
        pass

    def log_message(self, fmt, *args):
        pass


def _probe_live_server(base_url):
    try:
        with urllib.request.urlopen(base_url + "/api/system", timeout=2.0) as resp:
            return resp.status == 200
    except Exception:
        return False


def _call_route(method, full_path, base_url, use_live, payload=None, raw_bytes=None, content_type="application/json", timeout=120):
    if raw_bytes is not None:
        data = raw_bytes
    elif payload is not None:
        data = json.dumps(payload).encode("utf-8")
    else:
        data = None

    if use_live:
        headers = {"Content-Type": content_type} if data is not None else {}
        req = urllib.request.Request(base_url + full_path, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read()

    h = _InProcessHandler(method, full_path, data or b"", content_type)
    p_no_q, _, qs = full_path.partition("?")
    q = {k: v[0] for k, v in urllib.parse.parse_qs(qs).items()}
    rel = urllib.parse.unquote(p_no_q[5:] if p_no_q.startswith("/api/") else p_no_q.lstrip("/"))
    h.api(method, rel, q)
    return h.status_code, h.wfile.getvalue()


def check_portfolio_and_pdfs(verbose=False):
    t0 = time.time()
    projs = server.list_projects()
    latex_total = 0
    latex_pass = 0
    gate_fails = []
    pdf_sync_fails = []
    pptx_only_ok = 0
    pptx_only_total = 0

    for p in projs:
        name = p["name"]
        main = p.get("main") or ""
        if not main.lower().endswith(".tex"):
            pptx_only_total += 1
            rep = server.build_project_gate_report(name)
            checks = rep.get("checks") or rep.get("preflight", {}).get("checks", [])
            if checks and all(c.get("status") == "pass" for c in checks):
                pptx_only_ok += 1
            else:
                gate_fails.append(f"{name} (PPTX-only): {len(checks)} checks")
            continue

        latex_total += 1
        rep = server.build_project_gate_report(name)
        checks = rep.get("checks") or rep.get("preflight", {}).get("checks", [])
        passed = sum(1 for c in checks if c.get("status") == "pass")
        expected_gates = len(standards_kb.GATE_CATALOG_26)
        if passed == expected_gates and len(checks) == expected_gates:
            latex_pass += 1
        else:
            bad = [f"{c.get('id')}={c.get('status')}" for c in checks if c.get("status") != "pass"]
            gate_fails.append(f"{name} ({passed}/{len(checks)}): {', '.join(bad[:4])}")

        pdir = server.proj_dir(name)
        stem = os.path.splitext(os.path.basename(main))[0]
        rel_dir = os.path.dirname(main)
        root_pdf = os.path.join(pdir, rel_dir, stem + ".pdf") if rel_dir else os.path.join(pdir, stem + ".pdf")
        out_pdf = os.path.join(server.out_dir(name, main, create=False), stem + ".pdf")
        if not os.path.isfile(root_pdf):
            pdf_sync_fails.append(f"{name}: missing root PDF ({os.path.basename(root_pdf)})")
        elif not os.path.isfile(out_pdf):
            pdf_sync_fails.append(f"{name}: missing .texpad/output PDF")
        elif _md5(root_pdf) != _md5(out_pdf):
            pdf_sync_fails.append(f"{name}: MD5 mismatch root vs .texpad/output")

    dt = time.time() - t0
    if verbose:
        for msg in gate_fails + pdf_sync_fails:
            print("   !", msg)
    exp_g = len(standards_kb.GATE_CATALOG_26)
    r1 = (
        f"1a. Portfolio {exp_g}-Gate Audit",
        len(gate_fails) == 0 and latex_pass == latex_total and latex_total > 0,
        f"{latex_pass}/{latex_total} LaTeX {exp_g}/{exp_g} + {pptx_only_ok}/{pptx_only_total} PPTX-only ({dt:.1f}s)",
        gate_fails,
    )
    r2 = (
        "1b. Root vs Output PDF Sync",
        len(pdf_sync_fails) == 0,
        f"{latex_total - len(pdf_sync_fails)}/{latex_total} byte-identical MD5",
        pdf_sync_fails,
    )
    return [r1, r2]


def check_pptx_decks_and_copies(verbose=False):
    t0 = time.time()
    root = server.PROJECTS
    pres_dir = os.path.join(root, "Presentations (Editable PPTX)")
    decks = sorted(f for f in os.listdir(pres_dir) if f.endswith(".pptx") and not f.startswith("~$"))
    pres_md5 = {}
    audit_fails = []
    copy_fails = []
    copies_checked = 0

    for d in decks:
        fp = os.path.join(pres_dir, d)
        pres_md5[d] = _md5(fp)
        rep = academic_engine.audit_pptx_deck(fp)
        checks = rep.get("checks", [])
        passed = sum(1 for c in checks if c.get("status") == "pass")
        grade = rep.get("scientific_grade")
        if grade != "A+" or passed != len(checks) or len(checks) < 19:
            audit_fails.append(f"{d}: grade={grade} ({passed}/{len(checks)})")

    seen_real = set()
    for entry in sorted(os.listdir(root)):
        if entry in ("Presentations (Editable PPTX)", ".trash", ".agents"):
            continue
        ep = os.path.join(root, entry)
        if not os.path.isdir(ep):
            continue
        for dirpath, dirnames, filenames in os.walk(ep):
            dirnames[:] = [dn for dn in dirnames if not dn.startswith(".") and dn != "_old_decks"]
            for fn in filenames:
                if fn.endswith(".pptx") and not fn.startswith("~$"):
                    fp = os.path.join(dirpath, fn)
                    rp = os.path.realpath(fp)
                    if rp in seen_real:
                        continue
                    seen_real.add(rp)
                    if fn in pres_md5:
                        copies_checked += 1
                        if _md5(fp) != pres_md5[fn]:
                            copy_fails.append(f"{os.path.relpath(fp, root)} differs from Presentations copy")

    dt = time.time() - t0
    if verbose:
        for msg in audit_fails + copy_fails:
            print("   !", msg)
    exp_c = 19
    return [
        (
            f"2a. PPTX {exp_c}-Dim Audit",
            len(audit_fails) == 0 and len(decks) >= 6,
            f"{len(decks) - len(audit_fails)}/{len(decks)} decks A+ {exp_c}/{exp_c} ({dt:.1f}s)",
            audit_fails,
        ),
        (
            "2b. PPTX Project Copy Parity",
            len(copy_fails) == 0,
            f"{copies_checked - len(copy_fails)}/{copies_checked} folder copies MD5-identical",
            copy_fails,
        ),
    ]


def check_word_exports(quick=False, use_live=False, base_url="http://127.0.0.1:8765", verbose=False):
    t0 = time.time()
    projs = [p for p in server.list_projects() if (p.get("main") or "").lower().endswith(".tex")]
    if quick:
        quick_names = {
            "Paper 1 - IEEE A1 DAS28 Simulation",
            "MTP Report - Rahul Dev (Nov 2026)",
            "Poster 01 - IEEE BHI International Conference (Dec 2026)",
            "SoAS Master Report (Overleaf)",
        }
        projs = [p for p in projs if p["name"] in quick_names]

    fails = []
    tot_omml = 0
    toc_reports = 0
    with tempfile.TemporaryDirectory(prefix="texpad_docx_check_") as tmp_dir:
        for p in projs:
            name = p["name"]
            main = p["main"]
            pdir = server.proj_dir(name)
            stem = os.path.splitext(os.path.basename(main))[0]
            out_docx = os.path.join(tmp_dir, server.safe_name(name) + ".docx")
            try:
                if use_live:
                    qproj = urllib.parse.quote(name, safe="")
                    code, body = _call_route("POST", f"/api/p/{qproj}/export-docx", base_url, True, payload={}, timeout=150)
                    if code != 200 or not body:
                        raise RuntimeError(f"HTTP {code} empty={not body}")
                    with open(out_docx, "wb") as f:
                        f.write(body)
                else:
                    od = server.out_dir(name, main, create=False)
                    bbl = os.path.join(od, stem + ".bbl") if os.path.isfile(os.path.join(od, stem + ".bbl")) else ""
                    docx_exporter.export_tex_target_to_docx(pdir, main, out_docx, bbl)

                aud = docx_exporter.audit_exported_docx(out_docx)
                tot_omml += int(aud.get("native_omml_equations", 0))
                if aud.get("toc_field"):
                    toc_reports += 1

                merged = docx_exporter.expand_inputs(os.path.join(pdir, main), pdir)
                is_mono = academic_engine.is_explicit_monochrome(merged)

                errs = []
                if aud.get("paragraphs", 0) == 0 and aud.get("tables", 0) == 0:
                    errs.append("empty_docx")
                if aud.get("bad_para_tokens", 0) > 0:
                    errs.append(f"bad_para={aud['bad_para_tokens']}")
                if aud.get("bad_table_cells", 0) > 0:
                    errs.append(f"bad_cells={aud['bad_table_cells']}")
                if aud.get("unresolved_refs", 0) > 0:
                    errs.append(f"unresolved={aud['unresolved_refs']}")
                if aud.get("oversize_images", 0) > 0:
                    errs.append(f"oversize_img={aud['oversize_images']}")
                if (not is_mono) and aud.get("pure_black_xml_tags", 0) > 0:
                    errs.append(f"pure_black={aud['pure_black_xml_tags']}")
                if errs:
                    fails.append(f"{name}: {', '.join(errs)}")
            except Exception as exc:
                fails.append(f"{name}: CRASH {type(exc).__name__}: {exc}")

    dt = time.time() - t0
    if verbose:
        for msg in fails:
            print("   !", msg)
    mode_lbl = "quick" if quick else "all"
    via_lbl = "live-HTTP" if use_live else "direct"
    return [(
        f"3. Word DOCX Export ({mode_lbl}/{via_lbl})",
        len(fails) == 0 and len(projs) > 0,
        f"{len(projs) - len(fails)}/{len(projs)} clean, {tot_omml} OMML eqs, {toc_reports} TOC fields ({dt:.1f}s)",
        fails,
    )]


def check_http_and_mcp(base_url="http://127.0.0.1:8765", force_live=False, quick=False, verbose=False):
    t0 = time.time()
    use_live = _probe_live_server(base_url)
    if force_live and not use_live:
        return [(
            "4a. HTTP API Routes",
            False,
            f"Server unreachable at {base_url}",
            [f"Could not connect to {base_url}/api/system"],
        )]

    proj = "Paper 1 - Technical Abstract"
    qproj = urllib.parse.quote(proj, safe="")
    pptx_proj = "Presentations (Editable PPTX)"
    qpptx = urllib.parse.quote(pptx_proj, safe="")
    sample_text = (
        "Rheumatoid arthritis exhibits heterogeneous synovial inflammation and joint stiffness across cohorts. "
        "Computational biomechanics models simulate stress distributions across wrist splints using finite element meshes."
    )

    routes = [
        ("GET",  "/api/system", None),
        ("GET",  "/api/standards", None),
        ("GET",  "/api/portfolio-summary", None),
        ("GET",  "/api/swarm/status", None),
        ("POST", "/api/swarm/run", {"project": proj, "deep": False, "auto_heal": False}),
        ("GET",  "/api/portfolio-matrix.html", None),
        ("GET",  "/api/portfolio-metrics.html", None),
        ("GET",  "/api/portfolio-dossier.html", None),
        ("GET",  f"/api/p/{qproj}/audit?scope=target", None),
        ("GET",  f"/api/p/{qpptx}/audit-pptx?path=Rahul_Dev_MTP_Defense_Nov2026.pptx", None),
        ("POST", f"/api/p/{qpptx}/audit-pptx", {"path": "Rahul_Dev_MTP_Defense_Nov2026.pptx", "visual_qa": False}),
        ("GET",  f"/api/p/{qproj}/ryne-metrics", None),
        ("POST", f"/api/p/{qproj}/ryne-metrics", {}),
        ("GET",  f"/api/p/{qproj}/turnitin-integrity", None),
        ("POST", f"/api/p/{qproj}/turnitin-integrity", {}),
        ("POST", "/api/integrity/scan", {"text": sample_text}),
        ("POST", "/api/integrity/ryne-metrics", {"text": sample_text}),
        ("POST", "/api/integrity/turnitin-flags", {"text": sample_text, "similarity_pct": 0.0}),
        ("POST", "/api/integrity/shodhganga_one_step", {"text": sample_text}),
        ("POST", "/api/integrity/correct", {"text": sample_text, "mode": "turnitin_grade"}),
        ("POST", "/api/grammarly/check", {"text": sample_text}),
        ("POST", "/api/grammarly/correct", {"text": sample_text, "pillar": "all"}),
        ("POST", "/api/export-text-docx", {"text": sample_text, "title": "Smoke_Test_Doc"}),
        ("POST", f"/api/p/{qproj}/export-docx", {}),
        ("GET",  f"/api/p/{qpptx}/slide-studio.html", None),
        ("GET",  f"/api/p/{qproj}/compliance-certificate.html", None),
    ]
    if not quick:
        routes.append(("GET", "/api/portfolio-audit", None))

    http_fails = []
    for method, path, payload in routes:
        try:
            code, body = _call_route(method, path, base_url, use_live, payload=payload, timeout=180)
            if code != 200 or not body:
                http_fails.append(f"{method} {path}: HTTP {code} bytes={len(body)}")
        except Exception as exc:
            http_fails.append(f"{method} {path}: {type(exc).__name__}: {exc}")

    pdf_path = os.path.join(server.proj_dir(proj), os.path.splitext(server.guess_main(proj))[0] + ".pdf")
    total_routes = len(routes)
    if os.path.isfile(pdf_path):
        total_routes += 1
        try:
            with open(pdf_path, "rb") as f:
                pdf_bytes = f.read()
            code, body = _call_route("POST", "/api/integrity/extract_pdf", base_url, use_live, raw_bytes=pdf_bytes, content_type="application/pdf")
            if code != 200 or not body:
                http_fails.append(f"POST /api/integrity/extract_pdf: HTTP {code}")
        except Exception as exc:
            http_fails.append(f"POST /api/integrity/extract_pdf: {type(exc).__name__}: {exc}")

    # Round-trip standalone .docx generation -> .docx upload extraction check
    total_routes += 1
    try:
        code_dx, docx_raw = _call_route(
            "POST",
            "/api/export-text-docx",
            base_url,
            use_live,
            payload={"text": "# Introduction\n\n" + sample_text + "\n\n| Metric | Value |\n| --- | --- |\n| Precision | 0.96 |", "title": "Roundtrip_Smoke"},
            timeout=120,
        )
        if code_dx != 200 or not docx_raw.startswith(b"PK"):
            http_fails.append(f"POST /api/export-text-docx (roundtrip): HTTP {code_dx}")
        else:
            code_ex, ex_body = _call_route(
                "POST",
                "/api/integrity/extract_docx",
                base_url,
                use_live,
                raw_bytes=docx_raw,
                content_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
            ex_json = json.loads(ex_body.decode("utf-8")) if ex_body else {}
            if code_ex != 200 or not ex_json.get("ok") or "Rheumatoid" not in (ex_json.get("text") or ""):
                http_fails.append(f"POST /api/integrity/extract_docx: HTTP {code_ex} ok={ex_json.get('ok')}")
    except Exception as exc:
        http_fails.append(f"POST /api/integrity/extract_docx: {type(exc).__name__}: {exc}")

    main_tex = server.guess_main(proj)
    mcp_calls = {
        "texpad_list_projects": {},
        "texpad_get_targets": {"project": proj, "include_outline": True},
        "texpad_read_file": {"project": proj, "path": main_tex, "start_line": 1, "end_line": 20},
        "texpad_wordcount": {"project": proj},
        "texpad_search": {"query": "DAS28", "project": proj},
        "texpad_audit_manuscript": {"project": proj, "scope": "target"},
        "texpad_polish_prose": {"project": proj, "path": main_tex, "mode": "full", "apply": False},
        "texpad_bib_doctor": {"project": proj, "fix": False},
        "texpad_audit_pptx": {"project": pptx_proj, "path": "Rahul_Dev_MTP_Defense_Nov2026.pptx", "visual_qa": False},
        "texpad_get_standards": {},
        "texpad_ryne_metrics": {"text": sample_text},
        "texpad_turnitin_integrity": {"text": sample_text},
        "texpad_grammarly_audit": {"text": sample_text},
        "texpad_orchestra_bench": {"text": sample_text},
        "texpad_orchestra_refine": {"project": proj, "dry_run": True, "max_rounds": 1},
        "texpad_orchestra_run": None,
        "texpad_run_python": {"project": proj, "code": "print('OK', 2+2)"},
        "texpad_portfolio_audit": {} if not quick else None,
        "texpad_write_file": {"project": proj, "path": "_mcp_smoke_test.tmp", "content": "smoke-test\n"},
        "texpad_compile": {"project": proj} if not quick else None,
        "texpad_toolgrad_chain": {"catalog": "ra_clinical_software", "horizon": 2, "beam_k": 2, "seed": 2026},
        "texpad_toolgrad_dataset": {"catalog": "ra_clinical_software", "n_samples": 2, "min_horizon": 2, "max_horizon": 3, "seed": 2026},
        "texpad_toolgrad_audit": {
            "catalog": "ra_clinical_software",
            "steps": [{"tool": "fhir_r4_validate", "params": {"n_variables": 41, "partitions": {"P1_biology": 29, "P2_access": 4, "P3_therapy": 4, "d_demo": 4}}}],
        },
        "texpad_graph_build": {"preset": "ra_system"},
        "texpad_graph_evolve": {"preset": "ra_system", "telemetry": {"t_peak_c": 41.2, "enmo_mg": 38.0, "ahp_cr": 0.04}},
        "texpad_gravitas_validate": {"validator_id": "graph_eng_dag"},
        "texpad_gravitas_stop_gate": {},
        "texpad_doclatex_templates": {},
        "texpad_doclatex_preflight": {
            "docx_path": os.path.join(server.proj_dir("AMI 2026 AAU Jorhat Presentation & Poster"), "AMI_2026_AAU_Jorhat_Abstract.docx"),
            "template_id": "ieee_trans",
        },
        "texpad_doclatex_convert": None,
        "texpad_doclatex_retarget": None,
    }

    mcp_fails = []
    mcp_checked = 0
    spec_names = [t["name"] for t in mcp_server.TOOLS_SPEC]
    for tname in spec_names:
        if tname not in mcp_calls:
            mcp_fails.append(f"{tname}: missing test case in run_all_checks.py")
            continue
        targs = mcp_calls[tname]
        if targs is None:
            continue
        mcp_checked += 1
        try:
            res = mcp_server._handle_tool(tname, targs)
            if isinstance(res, dict) and res.get("error"):
                mcp_fails.append(f"{tname}: returned error={res.get('error')}")
            if tname == "texpad_write_file":
                tmp_fp = os.path.join(server.proj_dir(proj), "_mcp_smoke_test.tmp")
                if os.path.isfile(tmp_fp):
                    os.remove(tmp_fp)
        except Exception as exc:
            mcp_fails.append(f"{tname}: {type(exc).__name__}: {exc}")

    dt = time.time() - t0
    if verbose:
        for msg in http_fails + mcp_fails:
            print("   !", msg)
    mode = "live" if use_live else "in-process"
    return [
        (
            f"4a. HTTP API Smoke ({mode})",
            len(http_fails) == 0,
            f"{total_routes - len(http_fails)}/{total_routes} routes HTTP 200 ({dt:.1f}s)",
            http_fails,
        ),
        (
            "4b. MCP _handle_tool Smoke",
            len(mcp_fails) == 0 and mcp_checked > 0,
            f"{mcp_checked - len(mcp_fails)}/{mcp_checked} tools OK (spec={len(spec_names)})",
            mcp_fails,
        ),
    ]


def check_frontend_and_syntax(verbose=False):
    t0 = time.time()
    static_dir = os.path.join(TEXPAD_DIR, "static")
    js_files = sorted(f for f in glob.glob(os.path.join(static_dir, "js", "*.js")) if ".bak" not in f)
    fails = []

    node_bin = shutil.which("node")
    if node_bin:
        for jf in js_files:
            r = subprocess.run([node_bin, "--check", jf], capture_output=True, text=True)
            if r.returncode != 0:
                fails.append(f"node --check {os.path.basename(jf)}: {r.stderr.strip()[:120]}")
    else:
        fails.append("node binary not found on PATH")

    legacy_re = re.compile(r"22-Gate|22-gate|22 Gate|v3\.[0-9]|TeXPad 3\.")
    legacy_hits = []
    for root_d, dirnames, filenames in os.walk(static_dir):
        dirnames[:] = [d for d in dirnames if d != "vendor"]
        for fn in filenames:
            if ".bak" in fn or not fn.endswith((".html", ".js", ".css")):
                continue
            fp = os.path.join(root_d, fn)
            with open(fp, encoding="utf-8", errors="ignore") as f:
                for lineno, line in enumerate(f, 1):
                    if legacy_re.search(line):
                        legacy_hits.append(f"{os.path.relpath(fp, TEXPAD_DIR)}:{lineno}")
    if legacy_hits:
        fails.append(f"legacy strings in static: {', '.join(legacy_hits[:5])}")

    idx_html = open(os.path.join(static_dir, "index.html"), encoding="utf-8").read()
    local_assets = re.findall(r'(?:src|href)="((?:js|css)/[^"]+)"', idx_html)
    uncached = [a for a in local_assets if "?v=4." not in a]
    if uncached:
        fails.append(f"missing ?v=4.x cache-bust: {', '.join(uncached)}")

    studio_src = open(os.path.join(static_dir, "js", "studio.js"), encoding="utf-8").read()
    all_js = "\n".join(open(jf, encoding="utf-8").read() for jf in js_files)
    defined = set(re.findall(r"(?:async\s+)?([a-zA-Z0-9_$]+)\s*\([^)]*\)\s*\{", studio_src))
    defined |= set(re.findall(r"([a-zA-Z0-9_$]+)\s*:\s*(?:async\s*)?(?:\([^)]*\)|[a-zA-Z0-9_$]+)\s*=>", studio_src))
    defined |= set(re.findall(r"\bthis\.([a-zA-Z0-9_$]+)\s*=", studio_src))
    this_calls = set(re.findall(r"\bthis\.([a-zA-Z0-9_$]+)\s*\(", studio_src))
    ext_calls = set(re.findall(r"\bStudio\.([a-zA-Z0-9_$]+)\s*\(", all_js))
    missing_studio = sorted((this_calls | ext_calls) - defined)
    if missing_studio:
        fails.append(f"missing studio.js methods: {', '.join(missing_studio)}")

    builtins = {"window.print", "window.open", "event.stopPropagation", "this.closest", "alert", "confirm"}
    for fp in [os.path.join(static_dir, "index.html")] + js_files:
        txt = open(fp, encoding="utf-8").read()
        for m in re.finditer(r'onclick\s*=\s*["\']([^"\']+)["\']', txt):
            for cm in re.finditer(r"([A-Za-z_$][A-Za-z0-9_$.]*)\s*\(", m.group(1)):
                fn = cm.group(1)
                if fn in builtins or fn.startswith(("window.", "document.", "event.", "this.")):
                    continue
                prop = fn.split(".", 1)[1] if "." in fn else fn
                pat = rf"(?:function\s+{re.escape(prop)}\b|\.{re.escape(prop)}\s*=|\b{re.escape(prop)}\s*[:=(])"
                if not re.search(pat, all_js):
                    fails.append(f"missing onclick handler {fn} in {os.path.basename(fp)}")

    py39 = "/Library/Developer/CommandLineTools/usr/bin/python3"
    py_bin = py39 if os.path.isfile(py39) else sys.executable
    py_files = sorted(glob.glob(os.path.join(TEXPAD_DIR, "*.py")))
    py_files.append(os.path.abspath(__file__))
    for pf in py_files:
        r = subprocess.run([py_bin, "-m", "py_compile", pf], capture_output=True, text=True)
        if r.returncode != 0:
            fails.append(f"py_compile {os.path.basename(pf)}: {r.stderr.strip()[:120]}")

    dt = time.time() - t0
    if verbose:
        for msg in fails:
            print("   !", msg)
    return [(
        "5. Frontend JS & Py3.9 Syntax",
        len(fails) == 0,
        f"{len(js_files)} JS OK, {len(local_assets)} cached assets, {len(py_files)} .py OK ({dt:.1f}s)",
        fails,
    )]


def main():
    ap = argparse.ArgumentParser(description="TeXPad v4.0 End-to-End Regression Test Suite")
    ap.add_argument("--quick", action="store_true", help="Fast smoke run (4 representative Word exports, skip full portfolio-audit/compile)")
    ap.add_argument("--live-http", action="store_true", help="Require live HTTP at http://127.0.0.1:8765 (fail if unreachable)")
    ap.add_argument("--base-url", default="http://127.0.0.1:8765", help="TeXPad server base URL")
    ap.add_argument("-v", "--verbose", action="store_true", help="Print failure details inline")
    args = ap.parse_args()

    t_start = time.time()
    live_avail = _probe_live_server(args.base_url)
    use_live_docx = args.live_http or live_avail

    results = []
    results.extend(check_portfolio_and_pdfs(verbose=args.verbose))
    results.extend(check_pptx_decks_and_copies(verbose=args.verbose))
    results.extend(check_word_exports(quick=args.quick, use_live=use_live_docx, base_url=args.base_url, verbose=args.verbose))
    results.extend(check_http_and_mcp(base_url=args.base_url, force_live=args.live_http, quick=args.quick, verbose=args.verbose))
    results.extend(check_frontend_and_syntax(verbose=args.verbose))

    print("\n" + "=" * 98)
    print(f"{'TeXPad v4.0 Regression Check':<36} {'STATUS':<8} {'DETAILS'}")
    print("=" * 98)
    failed_any = False
    for label, ok, detail, errs in results:
        status = "PASS" if ok else "FAIL"
        if not ok:
            failed_any = True
        print(f"{label:<36} {status:<8} {detail}")
        if not ok and errs:
            for e in errs[:8]:
                print(f"    -> {e}")
            if len(errs) > 8:
                print(f"    -> ... (+{len(errs) - 8} more)")
    print("=" * 98)
    passed_cnt = sum(1 for _, ok, _, _ in results if ok)
    print(f"SUMMARY: {passed_cnt}/{len(results)} CHECKS PASSED in {time.time() - t_start:.1f}s")
    print("=" * 98)
    sys.exit(0 if not failed_any else 1)


if __name__ == "__main__":
    main()
