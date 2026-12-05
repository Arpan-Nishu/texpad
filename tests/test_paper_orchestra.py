#!/usr/bin/env python3
"""End-to-End Verification Suite for Google PaperOrchestra x TeXPad v4.0.

Covers:
  (a) Full 5-agent orchestrate_paper pipeline on isolated scratch project
      (cleaned up completely in finally:), asserting outline.json, verified
      orchestra_refs.bib, PaperBanana PDF/PNG plots (>=12 pt, 0 pure black),
      compiled PDF with >0 pages, and monotonic final_score >= baseline_score.
  (b) Synthetic regression rollback test using candidate_override_fn confirming
      AgentReview monotonic controller REVERTS score-lowering / banned edits and
      preserves exact original .tex bytes on disk.
  (c) Non-destructive read-only evaluate_paperwriting_bench on
      'SoAS Master Report (Overleaf)' and 'IITG OES Capstone Charters (CP00015 & CP00019)'
      with file mtime/SHA-1 mutation guard.
  (d) Standalone MCP stdio JSON-RPC tools/list and tools/call verification
      via subprocess for all 3 PaperOrchestra tools.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys

TEXPAD_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TEXPAD_DIR not in sys.path:
    sys.path.insert(0, TEXPAD_DIR)

import fitz  # noqa: E402
import paper_orchestra  # noqa: E402
import server  # noqa: E402

SCRATCH_PROJECT = "_PaperOrchestra_E2E_SmokeTest"


def _sha1(fp: str) -> str:
    h = hashlib.sha1()
    with open(fp, "rb") as fh:
        while True:
            blk = fh.read(65536)
            if not blk:
                break
            h.update(blk)
    return h.hexdigest()


def _cleanup_scratch() -> None:
    pdir = paper_orchestra._project_dir(SCRATCH_PROJECT)
    if os.path.isdir(pdir):
        shutil.rmtree(pdir, ignore_errors=True)
    if os.path.isfile(paper_orchestra.RUNS_INDEX_PATH):
        try:
            runs = json.loads(open(paper_orchestra.RUNS_INDEX_PATH, "r", encoding="utf-8").read())
            filtered = [r for r in runs if r.get("project") != SCRATCH_PROJECT]
            with open(paper_orchestra.RUNS_INDEX_PATH, "w", encoding="utf-8") as fh:
                json.dump(filtered, fh, indent=2)
        except Exception:
            pass


def test_a_and_b_scratch_e2e_and_rollback() -> None:
    print("[Test A] Running full 5-stage PaperOrchestra E2E on scratch project...")
    server._bind_orchestra()
    _cleanup_scratch()
    try:
        res = paper_orchestra.orchestrate_paper(
            project=SCRATCH_PROJECT,
            title="Self-Verifying Multi-Agent Synthesis for Rheumatoid Arthritis Evidence",
            idea_summary=(
                "We propose a deterministic multi-agent evidence pipeline separating document retrieval, "
                "structured extraction, independent sentence-level verification, and table synthesis. "
                "The verification controller rejects unsupported claims and preserves full auditability."
            ),
            experiment_logs=(
                "Method,F1_Score,Recall\n"
                "Single-Pass Baseline,76.4,74.2\n"
                "Dual Extractor-Checker,89.5,87.1\n"
                "Four-Agent Self-Verifier,96.8,95.4\n"
            ),
            venue="IEEEtran",
            target_filename="orchestra_smoke.tex",
            backend="deterministic_offline",
            allow_web=False,
            max_refine_rounds=2,
            create_project=True,
            export_docx=False,
        )
        assert res.get("ok"), f"orchestrate_paper failed: {res}"
        pdir = paper_orchestra._project_dir(SCRATCH_PROJECT)
        rdir = res["run_dir"]
        outline_fp = os.path.join(rdir, "outline.json")
        bib_fp = os.path.join(pdir, "orchestra_refs.bib")
        tex_fp = os.path.join(pdir, "orchestra_smoke.tex")
        pdf_fp = os.path.join(pdir, "orchestra_smoke.pdf")

        assert os.path.isfile(outline_fp), "Missing outline.json"
        outline_data = json.load(open(outline_fp, "r", encoding="utf-8"))
        assert len(outline_data.get("sections") or []) >= 4, "Too few outline sections"

        assert os.path.isfile(bib_fp), "Missing orchestra_refs.bib"
        assert (res.get("literature") or {}).get("verified_count", 0) >= 1, "Zero verified citations"

        vis = (res.get("visuals") or {}).get("visuals") or []
        assert len(vis) >= 1, "Expected at least one PaperBanana plot"
        for v in vis:
            assert v.get("rendered"), f"Figure not rendered: {v}"
            assert os.path.isfile(os.path.join(pdir, v["rel_pdf"])), f"Missing PDF {v['rel_pdf']}"
            assert os.path.isfile(os.path.join(pdir, v["rel_png"])), f"Missing PNG {v['rel_png']}"
            assert float(v.get("critic_min_pt", 0.0)) >= 12.0, f"Sub-12pt plot text in {v}"
            assert int(v.get("critic_black_spans", 1)) == 0, f"Pure-black span in {v}"

        assert os.path.isfile(tex_fp), "Missing compiled source .tex"
        assert os.path.isfile(pdf_fp), "Missing root compiled .pdf"
        doc = fitz.open(pdf_fp)
        page_count = doc.page_count
        assert page_count >= 2, f"Expected >=2 PDF pages, got {page_count}"
        doc.close()

        vvi_fp = os.path.join(pdir, "VVI_Defense_QA.md")
        assert os.path.isfile(vvi_fp) and os.path.getsize(vvi_fp) >= 5000, "Missing or undersized VVI_Defense_QA.md"
        gate_rep = server.build_project_gate_report(SCRATCH_PROJECT)
        assert gate_rep.get("passCount") == 44 and gate_rep.get("warnCount") == 0 and gate_rep.get("failCount") == 0, (
            f"Expected 44/44 TeXPad gates (0 warn/0 fail), got: {gate_rep}"
        )

        ref = res.get("refinement") or {}
        assert ref.get("final_score", 0.0) >= ref.get("baseline_score", 999.0), (
            f"Non-monotonic score: baseline={ref.get('baseline_score')} final={ref.get('final_score')}"
        )
        gate_sum = ((ref.get("final_bench") or {}).get("gate_summary") or {})
        assert gate_sum.get("passed") == 44 and gate_sum.get("failing_ids") == [], (
            f"Expected gate_summary passed=44 & failing_ids=[], got: {gate_sum}"
        )
        print(
            f"  PASS [Test A]: pages={page_count}, refs={res['literature']['verified_count']}, "
            f"figs={len(vis)}, gates={gate_rep.get('passCount')}/{gate_rep.get('gateCount')}, "
            f"score={ref['baseline_score']} -> {ref['final_score']} "
            f"({ref['final_bench']['simulated_decision']})"
        )

        # Test (b): Synthetic regression injection MUST trigger REVERT and preserve exact disk bytes
        print("[Test B] Verifying AgentReview monotonic rollback on synthetic regression...")
        before_bytes = open(tex_fp, "rb").read()

        def _inject_regression(cur_tex: str, rnd: int) -> str:
            bad_block = (
                "\n% Injected synthetic regression\n"
                "TODO: We should delve into this seamless tapestry paradigm shift later.\n"
                "\\begin{equation} E = m c^2 \\end{equation}\n"
            )
            return cur_tex.replace("\\end{document}", bad_block + "\n\\end{document}")

        rb = paper_orchestra.run_refinement_loop(
            project=SCRATCH_PROJECT,
            target_rel="orchestra_smoke.tex",
            max_rounds=1,
            backend="deterministic_offline",
            dry_run=False,
            candidate_override_fn=_inject_regression,
        )
        assert rb.get("ok"), f"Rollback test run failed: {rb}"
        hist = rb.get("history") or []
        assert len(hist) >= 2, f"Expected baseline + round 1 in history: {hist}"
        assert hist[1].get("action") == "reverted", f"Expected 'reverted', got {hist[1]}"
        after_bytes = open(tex_fp, "rb").read()
        assert after_bytes == before_bytes, "Disk .tex mutated despite monotonic revert!"
        print(
            f"  PASS [Test B]: round_1 action={hist[1]['action']} "
            f"(candidate={hist[1]['composite_score']} < baseline={rb['baseline_score']}), "
            f"disk bytes identical ({len(after_bytes)} B)"
        )
    finally:
        _cleanup_scratch()
        assert not os.path.exists(paper_orchestra._project_dir(SCRATCH_PROJECT)), "Scratch project cleanup incomplete"


def test_c_readonly_benchmarks() -> None:
    print("[Test C] Running read-only PaperWritingBench checks on live reports...")
    server._bind_orchestra()
    targets = [
        ("SoAS Master Report (Overleaf)", "main_soas.tex"),
        ("IITG OES Capstone Charters (CP00015 & CP00019)", ""),
    ]
    for proj, explicit_rel in targets:
        trel = explicit_rel or server.resolve_target_for_file(proj)
        tex_fp = os.path.join(server.proj_dir(proj), trel)
        pre_hash = _sha1(tex_fp)
        pre_mtime = os.path.getmtime(tex_fp)

        bench = paper_orchestra.evaluate_paperwriting_bench(project=proj, target_rel=trel)
        assert bench.get("ok"), f"Benchmark failed for {proj}: {bench}"
        dims = bench.get("dimensions") or {}
        assert len(dims) == 6, f"Expected 6 dimensions, got {len(dims)}"
        for dk, dv in dims.items():
            assert 0.0 <= float(dv) <= 100.0, f"Dimension {dk}={dv} out of bounds"
        assert 1.0 <= float(bench.get("reviewer_score_10", 0.0)) <= 10.0
        assert bench.get("simulated_decision"), "Missing simulated decision"

        assert _sha1(tex_fp) == pre_hash, f"Read-only benchmark modified {tex_fp}!"
        assert os.path.getmtime(tex_fp) == pre_mtime, f"Read-only benchmark updated mtime on {tex_fp}!"
        print(
            f"  PASS [Test C]: {proj} ({trel}) -> composite={bench['composite_score']}/100, "
            f"iclr={bench['reviewer_score_10']}/10, decision={bench['simulated_decision']} (0 mutations)"
        )


def test_d_mcp_stdio_jsonrpc() -> None:
    print("[Test D] Testing standalone MCP stdio JSON-RPC subprocess...")
    mcp_path = os.path.join(TEXPAD_DIR, "mcp_server.py")
    reqs = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "texpad_orchestra_bench",
                "arguments": {"project": "SoAS Master Report (Overleaf)"},
            },
        },
    ]
    stdin_payload = "".join(json.dumps(r) + "\n" for r in reqs).encode("utf-8")
    proc = subprocess.run(
        [sys.executable, mcp_path],
        input=stdin_payload,
        capture_output=True,
        timeout=90,
    )
    assert proc.returncode == 0, f"mcp_server exited with {proc.returncode}: {proc.stderr.decode()}"
    lines = [ln for ln in proc.stdout.decode("utf-8").splitlines() if ln.strip()]
    resps = {obj.get("id"): obj for obj in (json.loads(ln) for ln in lines)}

    tools = [t["name"] for t in resps[2]["result"]["tools"]]
    for expected in ("texpad_orchestra_run", "texpad_orchestra_bench", "texpad_orchestra_refine"):
        assert expected in tools, f"Missing MCP tool {expected} in tools/list"

    call_res = resps[3]["result"]
    assert not call_res.get("isError"), f"MCP texpad_orchestra_bench error: {call_res}"
    parsed = json.loads(call_res["content"][0]["text"])
    assert parsed.get("ok") and parsed.get("composite_score", 0.0) > 0.0
    print(
        f"  PASS [Test D]: tools/list count={len(tools)} (all 3 orchestra tools present), "
        f"tools/call composite={parsed['composite_score']}/100"
    )


def main() -> int:
    test_a_and_b_scratch_e2e_and_rollback()
    test_c_readonly_benchmarks()
    test_d_mcp_stdio_jsonrpc()
    print("ALL PAPERORCHESTRA E2E TESTS PASSED (4/4 groups).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
