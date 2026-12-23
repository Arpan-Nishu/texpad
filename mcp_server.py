#!/usr/bin/env python3
"""TeXPad 2.0 Model Context Protocol (MCP) Server over Stdio.

Zero-dependency Python 3.9+ MCP server exposing TeXPad manuscript management,
smart target discovery, multi-file reading/writing, live isolated compilation,
recursive word counting, and full-text search to Antigravity and other MCP hosts.
"""
import json
import os
import shutil
import sys
import urllib.error
import urllib.parse
import urllib.request

APP_DIR = os.path.dirname(os.path.abspath(__file__))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import server as texpad_core  # noqa: E402

SERVER_URL = "http://127.0.0.1:%d" % int(texpad_core.CFG.get("port", 8765))
PROTOCOL_VERSION = "2024-11-05"


def _api_call(method, path, payload=None, timeout=300):
    url = SERVER_URL + path
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


TOOLS_SPEC = [
    {
        "name": "texpad_list_projects",
        "description": (
            "List all LaTeX manuscript projects in TeXPad with category ('Papers', 'Reports', 'Thesis', "
            "'Slides', 'Reviews', 'Volumes'), starred status, main .tex root, and PDF readiness."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "category": {
                    "type": "string",
                    "description": "Optional category filter (e.g. 'Papers', 'Reports', 'Thesis', 'Posters', 'Slides', 'Reviews', 'Volumes', 'starred').",
                }
            },
        },
    },
    {
        "name": "texpad_get_targets",
        "description": (
            "Discover all compilable root .tex targets, sub-file -> root dependency mappings, "
            "and optionally the multi-file section outline for a TeXPad project."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name as returned by texpad_list_projects."},
                "include_outline": {"type": "boolean", "description": "Include recursive master section outline."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_read_file",
        "description": "Read a LaTeX/BibTeX/text file inside a TeXPad project, with optional 1-based line range.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "path": {"type": "string", "description": "Relative file path inside the project (e.g. 'A1_ieee.tex')."},
                "start_line": {"type": "integer", "description": "Optional 1-based start line."},
                "end_line": {"type": "integer", "description": "Optional 1-based inclusive end line."},
            },
            "required": ["project", "path"],
        },
    },
    {
        "name": "texpad_write_file",
        "description": "Write or update a text/LaTeX/BibTeX source file inside a TeXPad project (with automatic version snapshot).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "path": {"type": "string", "description": "Relative file path inside the project."},
                "content": {"type": "string", "description": "Complete UTF-8 file contents to write."},
            },
            "required": ["project", "path", "content"],
        },
    },
    {
        "name": "texpad_compile",
        "description": (
            "Compile a TeXPad project (or specific root target / active sub-file) in an isolated per-target "
            "build directory and return structured errors, warnings, page count, elapsed time, and live editor URL."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "target": {"type": "string", "description": "Optional explicit root .tex path."},
                "active_file": {"type": "string", "description": "Optional currently edited sub-file (auto-resolves to parent root .tex)."},
                "clean": {"type": "boolean", "description": "Clean cached build artifacts and force full rebuild (-g)."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_wordcount",
        "description": "Run recursive multi-file LaTeX word, header, math, figure, table, and citation count for a project target.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "target": {"type": "string", "description": "Optional root .tex target."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_search",
        "description": "Search across .tex/.bib/.sty/.md files in a specific TeXPad project or across all clean manuscript projects.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Search string or regular expression."},
                "project": {"type": "string", "description": "Optional project name (omit to search all manuscripts)."},
                "regex": {"type": "boolean", "description": "Treat query as regular expression."},
                "case_sensitive": {"type": "boolean", "description": "Case-sensitive matching."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "texpad_audit_manuscript",
        "description": "Run TeXPad v4.0 Originality (cross-manuscript 6-gram overlap + self-repetition), AI-prose burstiness/cliché footprint, and 26-gate submission, Shodhganga, TNR-14/2.0x spacing, edge-clipping, All-Borders table, below-figure explanation & Royal Academic palette pre-flight audit.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "path": {"type": "string", "description": "Optional .tex file path (defaults to main target)."},
                "scope": {"type": "string", "enum": ["file", "target"], "description": "Audit single file or merged multi-file target."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_polish_prose",
        "description": "Author-in-the-loop scholarly style and grammar editor for LaTeX manuscripts. Checks grammar (agreement, articles, verb forms, confusables, comma splices, fragments, punctuation, capitalisation), concision (filler, hedging, nominalisations), clarity (unclear This/These, parallelism, >34-word sentence splitting, optional local-Ollama suggestions), stock-word clean-up, acronym first-use expansion, British/US spelling consistency, en-dash ranges, and LaTeX typography. Returns structured suggestions with rationale plus unified diff and strict token-shield verification (0 altered math, citations, refs, labels, commands, braces, or numbers). Only writes when apply=true.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "path": {"type": "string", "description": "Relative .tex file path inside project."},
                "mode": {
                    "type": "string",
                    "enum": [
                        "full_edit", "grammar", "clarity", "concision", "cliche_cleanup",
                        "sentence_length", "consistency", "typography",
                        "full", "de_ai", "de_plag", "turnitin_grade", "concise_lines",
                        "shodhganga_one_step",
                    ],
                    "description": "Scholarly editing mode (full_edit, grammar, clarity, concision, cliche_cleanup, sentence_length, consistency, typography; legacy mode strings accepted as aliases; plus shodhganga_one_step).",
                },
                "spelling": {"type": "string", "enum": ["auto", "us", "british", "oxford"], "description": "Spelling variety consistency target (default: auto-detect dominant variety)."},
                "accept_ids": {"type": "array", "items": {"type": "string"}, "description": "Optional list of specific suggestion IDs (e.g. ['S0001']) to apply selectively."},
                "apply": {"type": "boolean", "description": "Write edited .tex to disk (after automatic snapshot) only if strict integrity check passes."},
            },
            "required": ["project", "path"],
        },
    },
    {
        "name": "texpad_bib_doctor",
        "description": "Audit and optionally auto-repair BibTeX files (escape '&', protect biomedical/IEEE title acronyms like {DAS28}/{IEEE}, detect missing citations and duplicate DOIs/keys).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "fix": {"type": "boolean", "description": "Auto-fix unescaped '&' and unprotected acronyms in .bib files."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_portfolio_audit",
        "description": "Run a fast portfolio-wide 26-Gate readiness, page-count, Royal Academic palette (0 black), >=12pt font-floor, and milestone summary audit across all doctoral projects.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "texpad_run_python",
        "description": "Execute a Python script or inline Python analytics/figure snippet inside a TeXPad project directory.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "script": {"type": "string", "description": "Optional relative .py script path inside the project."},
                "code": {"type": "string", "description": "Optional inline Python code snippet if script is omitted."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_audit_pptx",
        "description": (
            "Run TeXPad v4.0 12-Dimension World-Class Scientific Presentation Grader on one or all .pptx decks "
            "in a project: >=12pt font floor, 0 pure-black OOXML, canvas bounds, text-box overflow estimation, "
            "text collisions, per-slide standalone unexplained acronyms, SI-unit casing guard, Michael Alley "
            "Assertion-Evidence headline score, Nature anti-bullet-wall simplicity, cited formulas, NotebookLM "
            "speaker notes, and optional headless LibreOffice PNG visual QA rendering."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Project name."},
                "path": {"type": "string", "description": "Optional relative .pptx path inside project (omit to audit all .pptx files)."},
                "visual_qa": {"type": "boolean", "description": "Render slides via headless LibreOffice -> PDF -> PNG and measure true pixel whitespace & bottom-edge clipping."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_get_standards",
        "description": "Return TeXPad v4.0 complete gold-standard scientific publishing, LaTeX typesetting, 26-gate catalog, Ryne-grade stylometric metric formulas, IEEE/Shodhganga governance, and Michael Alley Assertion-Evidence + Nature + NotebookLM PPTX training constitution.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "texpad_ryne_metrics",
        "description": (
            "Compute the complete 10-Metric Ryne-AI-Grade Stylometric & 5-Detector Diagnostic Suite "
            "(Interpolated Perplexity, Goh-Barabasi Burstiness B, CV_L, Lag-1 Step Burstiness, Lexical Entropy, "
            "MATTR-100, Hapax Ratio, Yule's K, Syntactic Pattern Diversity, Punctuation Entropy, Discourse/Cliché "
            "Density, Semantic Flatness, Paragraph Cadence Uniformity, FKGL, Anti-Over-Spinning Guard, and "
            "Turnitin/GPTZero/Originality/Copyleaks/ZeroGPT-style profiles) for a project or raw text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Optional TeXPad project name."},
                "path": {"type": "string", "description": "Optional relative .tex file inside project."},
                "text": {"type": "string", "description": "Optional raw text or LaTeX snippet (if project is omitted)."},
            },
        },
    },
    {
        "name": "texpad_turnitin_integrity",
        "description": (
            "Run Turnitin Core API (moodle-plagiarism_turnitinsim) compatible Document Integrity Flags "
            "(Hidden/Zero-Width/White-Text Trap, Replaced Characters/Homoglyphs, Official 5-Band Similarity Color, "
            "and Intrinsic Cross-Section Authorship Consistency) + institutional TCA connector status."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Optional TeXPad project name."},
                "path": {"type": "string", "description": "Optional relative .tex file inside project."},
                "text": {"type": "string", "description": "Optional raw text/LaTeX snippet."},
            },
        },
    },
    {
        "name": "texpad_grammarly_audit",
        "description": (
            "Run TeXPad Grammarly-Pro 4-Pillar Writing Inspector (Correctness, Clarity, Engagement, Delivery & Academic Tone), "
            "Token-Shielded Corrector, and Read-Only Paragraph-Level AI/Authorship Provenance Detector on a project or raw text."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Optional TeXPad project name."},
                "path": {"type": "string", "description": "Optional relative .tex file inside project."},
                "text": {"type": "string", "description": "Optional raw text or LaTeX snippet."},
                "goals": {"type": "object", "description": "Optional goals dict ({audience, formality, domain})."},
            },
        },
    },
    {
        "name": "texpad_orchestra_run",
        "description": (
            "Run Google Cloud AI Research PaperOrchestra (arXiv:2604.05018) 5-agent scientific drafting pipeline "
            "(Outline -> Literature Review || PaperBanana Plotting -> 14pt Royal Academic Section Writer -> "
            "AgentReview Monotonic Accept/Revert Refiner) on a TeXPad project."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "TeXPad project name."},
                "idea_summary": {"type": "string", "description": "Research idea, hypothesis, and methodology notes."},
                "experiment_logs": {"type": "string", "description": "Verifiable CSV/JSON/text experiment metrics (0 fabrication)."},
                "venue": {"type": "string", "enum": ["IEEEtran", "ICLR", "CVPR", "NeurIPS", "Nature", "IITG_PhD_Thesis", "IITG_SoAS", "IITG_OES_Capstone"], "description": "Target venue template profile (default IEEEtran)."},
                "title": {"type": "string", "description": "Optional manuscript title."},
                "target_filename": {"type": "string", "description": "Output LaTeX filename (default orchestra_manuscript.tex)."},
                "backend": {"type": "string", "enum": ["auto", "deterministic_offline", "gemini", "ollama", "openai"], "description": "LLM / offline backend selection."},
                "allow_web": {"type": "boolean", "description": "Query Semantic Scholar Graph API alongside local portfolio .bib (default false)."},
                "max_refine_rounds": {"type": "integer", "description": "Stage-5 monotonic refinement rounds 1..5 (default 2)."},
                "create_project": {"type": "boolean", "description": "Create TeXPad project directory if absent (default false)."},
                "export_docx": {"type": "boolean", "description": "Also export Royal Academic Word (.docx) (default false)."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_orchestra_bench",
        "description": (
            "Evaluate a TeXPad project or raw LaTeX/prose text on the 6-dimension PaperWritingBench scorecard "
            "(Technical Clarity, Literature Grounding, Visual Coherence, Narrative Flow, Template Compliance, Originality) "
            "plus structured AgentReview strengths, weaknesses, and actionable revisions."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "Optional TeXPad project name."},
                "path": {"type": "string", "description": "Optional relative .tex target inside project."},
                "text": {"type": "string", "description": "Optional inline LaTeX or prose snippet."},
            },
        },
    },
    {
        "name": "texpad_orchestra_refine",
        "description": (
            "Run PaperOrchestra Stage-5 AgentReview monotonic accept/revert iterative refinement on an existing TeXPad manuscript, "
            "reverting automatically whenever compilation fails or PaperWritingBench composite score drops."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "project": {"type": "string", "description": "TeXPad project name."},
                "path": {"type": "string", "description": "Optional relative .tex target inside project."},
                "max_rounds": {"type": "integer", "description": "Refinement iterations 1..5 (default 2)."},
                "backend": {"type": "string", "enum": ["auto", "deterministic_offline", "gemini", "ollama", "openai"], "description": "Refinement backend."},
                "dry_run": {"type": "boolean", "description": "Evaluate candidates in memory without modifying .tex files on disk (default false)."},
            },
            "required": ["project"],
        },
    },
    {
        "name": "texpad_toolgrad_chain",
        "description": (
            "Build a verified multi-step Answer-First ToolGrad workflow chain (Zhou et al., Findings of ACL 2026, arXiv:2508.04086) "
            "using API Proposer, deterministic Execution Reports, Textual-Gradient step selection, and grounded query synthesis."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "string", "enum": ["ra_clinical_software", "texpad_manuscript_studio"], "description": "Offline tool catalog (default ra_clinical_software)."},
                "horizon": {"type": "integer", "description": "Target multi-step tool chain horizon 1..10 (default 5)."},
                "beam_k": {"type": "integer", "description": "Candidate proposals evaluated per step 1..6 (default 3)."},
                "seed": {"type": "integer", "description": "Deterministic master seed (default 2026)."},
                "backend": {"type": "string", "enum": ["deterministic_offline", "ollama"], "description": "Query phrasing backend (default deterministic_offline)."},
                "inject_fault_probe": {"type": "boolean", "description": "Include boundary stress probe per step to verify execution-report rejection (default true)."},
            },
        },
    },
    {
        "name": "texpad_toolgrad_dataset",
        "description": (
            "Synthesize an Answer-First SHA-256 verified multi-trajectory ToolGrad tool-use dataset (JSONL) "
            "across the offline RA clinical/biophysical/botanical pipeline or TeXPad manuscript audit tools."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "string", "enum": ["ra_clinical_software", "texpad_manuscript_studio"], "description": "Tool pool catalog."},
                "n_samples": {"type": "integer", "description": "Number of verified trajectories to generate 1..100 (default 8)."},
                "min_horizon": {"type": "integer", "description": "Minimum chain length (default 3)."},
                "max_horizon": {"type": "integer", "description": "Maximum chain length (default 6)."},
                "seed": {"type": "integer", "description": "Deterministic random seed (default 2026)."},
                "project": {"type": "string", "description": "Optional TeXPad project name to export JSONL file into."},
                "output_rel": {"type": "string", "description": "Optional relative JSONL output path (default toolgrad_verified_dataset.jsonl)."},
            },
        },
    },
    {
        "name": "texpad_toolgrad_audit",
        "description": "Audit a multi-tool workflow sequence via ToolGrad deterministic execution reports and textual-gradient diagnostics.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "catalog": {"type": "string", "enum": ["ra_clinical_software", "texpad_manuscript_studio"], "description": "Tool pool catalog."},
                "steps": {"type": "array", "items": {"type": "object"}, "description": "Ordered list of {tool, params} workflow steps to audit."},
            },
            "required": ["steps"],
        },
    },
    {
        "name": "texpad_graph_build",
        "description": "Compile and ontology-audit a System-Intelligence DAG (Graph Engineering, arXiv:2608.21156) with Kahn parallel layering and P2|_P1 firewall checks.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["ra_system", "texpad_studio"], "description": "System graph preset (default ra_system)."},
                "custom_graph": {"type": "object", "description": "Optional custom {name, nodes, edges} specification."},
            },
        },
    },
    {
        "name": "texpad_graph_evolve",
        "description": "Run Inference-Time Graph Engineering (arXiv:2609.05774) dynamic branch pruning/rewiring under live safety/motion telemetry.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "preset": {"type": "string", "enum": ["ra_system", "texpad_studio"], "description": "System graph preset."},
                "telemetry": {"type": "object", "description": "Telemetry dict ({t_peak_c, enmo_mg, ahp_cr})."},
            },
        },
    },
    {
        "name": "texpad_gravitas_validate",
        "description": "Run a Gravitas (udaysharmadev/Gravitas) validator ('toolgrad_unit', 'graph_eng_dag', 'soas_sentence_limit') and append SHA-256 completion evidence.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "validator_id": {"type": "string", "enum": ["toolgrad_unit", "graph_eng_dag", "soas_sentence_limit"], "description": "Validator identifier."},
                "args": {"type": "object", "description": "Optional validator arguments."},
            },
            "required": ["validator_id"],
        },
    },
    {
        "name": "texpad_gravitas_stop_gate",
        "description": "Evaluate the Gravitas 6-Invariant Stop Gate: verifies intact SHA-256 ledger and fresh post-mutation validator PASS (t_val > t_mut).",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "texpad_doclatex_templates",
        "description": "List all built-in deterministic DocLaTeX journal templates (IEEE Transactions, IEEE Access, Springer Nature, Elsevier, Wiley, MDPI, IJITCS, Nature, ACM, IITG) with zero-AI privacy guarantee.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "texpad_doclatex_preflight",
        "description": "Run DocLaTeX's 6 automatic pre-flight checks (figures, highlights/comments, structure/tagging, table captions, page-edge overflow, OMML math/citations) on a .docx manuscript without sending anything to AI.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docx_path": {"type": "string", "description": "Absolute path to the source .docx manuscript."},
                "template_id": {"type": "string", "description": "Target template ID (default 'ieee_trans')."},
            },
            "required": ["docx_path"],
        },
    },
    {
        "name": "texpad_doclatex_convert",
        "description": "Deterministically convert a Word (.docx) manuscript into a target academic journal LaTeX template (.tex, extracted PNG figures, compiled PDF, and portal-ready .zip with SHA256SUMS) with zero AI rewriting.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "docx_path": {"type": "string", "description": "Absolute path to the source .docx file."},
                "template_id": {"type": "string", "description": "Journal template ID (e.g., ieee_trans, ieee_access, springer_sn_jnl, elsevier_elsarticle, wiley, mdpi, ijitcs, nature_portfolio, acm_sigconf, iitg_thesis_soas)."},
                "project_name": {"type": "string", "description": "Optional TeXPad project folder name."},
                "custom_template_zip": {"type": "string", "description": "Optional path to a custom publisher .zip template (.cls/.bst/.sty)."},
                "tag_overrides": {"type": "object", "description": "Optional dict mapping block index -> role override (title, abstract, section, subsection, table_caption, reference_item)."},
                "compile_pdf": {"type": "boolean", "description": "Compile PDF via pdflatex (default true)."},
                "apply_fixes": {"type": "boolean", "description": "Apply one-click layout overflow/table fixes (default true)."},
            },
            "required": ["docx_path"],
        },
    },
    {
        "name": "texpad_doclatex_retarget",
        "description": "Switch an existing LaTeX (.tex) manuscript directly into a new journal template (e.g., IEEE -> Springer Nature / Elsevier / Wiley / MDPI / custom .zip) deterministically with zero AI alteration.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "tex_path": {"type": "string", "description": "Absolute path to the existing .tex manuscript."},
                "template_id": {"type": "string", "description": "Target journal template ID."},
                "project_name": {"type": "string", "description": "Optional TeXPad project folder name."},
                "custom_template_zip": {"type": "string", "description": "Optional path to a custom publisher .zip template."},
                "compile_pdf": {"type": "boolean", "description": "Compile PDF via pdflatex (default true)."},
            },
            "required": ["tex_path", "template_id"],
        },
    },
]


def _handle_tool(name, args):
    texpad_core._ensure_fresh_modules()
    args = args or {}
    if name == "texpad_portfolio_audit":
        return {
            "summary": texpad_core.build_portfolio_summary(),
            "audit": texpad_core.run_portfolio_audit(),
        }

    if name == "texpad_list_projects":
        projs = texpad_core.list_projects()
        cat = (args.get("category") or "").strip().lower()
        if cat:
            if cat == "starred":
                projs = [p for p in projs if p.get("starred")]
            else:
                projs = [p for p in projs if cat in (p.get("category") or "").lower() or (p.get("category") or "").lower() in cat]
        else:
            projs = [p for p in projs if (p.get("category") or "").lower() != "workspace"]
        return {"projects": projs, "server_url": SERVER_URL}

    if name == "texpad_get_targets":
        proj = args["project"]
        s = texpad_core.get_settings(proj)
        info = texpad_core.discover_targets(proj)
        info["defaultMain"] = s.get("main")
        if args.get("include_outline"):
            target = s.get("main") or (info["targets"][0]["path"] if info.get("targets") else "")
            if target:
                info["outline"] = texpad_core.project_outline(proj, explicit_main=target)
        return info

    if name == "texpad_read_file":
        proj = args["project"]
        rel = args["path"]
        fp = texpad_core.resolve(proj, rel, True)
        lines = texpad_core.read_text(fp).splitlines(True)
        total = len(lines)
        s_line = max(1, int(args.get("start_line") or 1))
        e_line = min(total, int(args.get("end_line") or total)) if total else 0
        content = "".join(lines[s_line - 1 : e_line]) if total else ""
        return {
            "project": proj,
            "path": rel,
            "total_lines": total,
            "start_line": s_line,
            "end_line": e_line,
            "content": content,
        }

    if name == "texpad_write_file":
        proj = args["project"]
        rel = args["path"]
        content = args["content"]
        fp = texpad_core.resolve(proj, rel, False)
        texpad_core.write_text(fp, content)
        try:
            texpad_core.snapshot(proj, rel.replace("\\", "/"), content, "MCP edit")
        except Exception:
            pass
        return {"ok": True, "project": proj, "path": rel, "bytes": len(content.encode("utf-8"))}

    if name == "texpad_compile":
        proj = args["project"]
        target = args.get("target") or ""
        active_file = args.get("active_file") or ""
        clean = bool(args.get("clean", False))
        q_proj = urllib.parse.quote(proj, safe="")
        payload = {"main": target, "activeFile": active_file, "force": clean}
        try:
            if clean:
                _api_call("POST", "/api/p/%s/clear" % q_proj, payload={"main": target}, timeout=30)
            res = _api_call("POST", "/api/p/%s/compile" % q_proj, payload=payload, timeout=300)
        except Exception:
            if clean:
                if target:
                    shutil.rmtree(texpad_core.out_dir(proj, target, create=False), ignore_errors=True)
                else:
                    shutil.rmtree(os.path.join(texpad_core.proj_dir(proj), ".texpad", "output"), ignore_errors=True)
            res = texpad_core.compile_project(proj, payload)
        if "log" in res and len(res["log"]) > 4000:
            res["log_tail"] = res["log"][-4000:]
            del res["log"]
        res["live_editor_url"] = "%s/#/p/%s" % (SERVER_URL, q_proj)
        return res

    if name == "texpad_wordcount":
        proj = args["project"]
        target = args.get("target") or texpad_core.get_settings(proj).get("main")
        return texpad_core.word_count(proj, target)

    if name == "texpad_search":
        query = args["query"]
        proj = args.get("project")
        regex = bool(args.get("regex", False))
        cs = bool(args.get("case_sensitive", False))
        if proj:
            return {"project": proj, "matches": texpad_core.search_project(proj, query, regex, cs)}
        results = {}
        for p in texpad_core.list_projects():
            if (p.get("category") or "").lower() == "workspace":
                continue
            m = texpad_core.search_project(p["name"], query, regex, cs)
            if m.get("matches"):
                results[p["name"]] = m["matches"]
        return {"results": results}

    if name == "texpad_audit_manuscript":
        import academic_engine
        proj = args["project"]
        scope = args.get("scope") or "target"
        req_path = args.get("path") or ""
        target_main = texpad_core.resolve_target_for_file(proj, rel_file=req_path)
        run_dir, tex_files_abs, merged_tex = texpad_core.collect_target_bundle(proj, target_main)
        prose_tex = texpad_core.read_text(texpad_core.resolve(proj, req_path, True)) if (scope == "file" and req_path) else merged_tex
        orig_rep = academic_engine.audit_originality(proj, req_path or target_main, prose_tex, texpad_core.PROJECTS, texpad_core.list_projects, texpad_core.get_settings)
        ai_rep = academic_engine.audit_ai_footprint(prose_tex)
        od = texpad_core.out_dir(proj, target_main, create=False)
        pf_rep = academic_engine.preflight_audit(proj, target_main, run_dir, od, tex_files_abs, merged_tex, orig_rep, ai_rep, texpad_core.PROJECTS, texpad_core.list_projects)
        return {"project": proj, "target": target_main, "originality": orig_rep, "ai": ai_rep, "preflight": pf_rep}

    if name == "texpad_polish_prose":
        import academic_engine
        proj = args["project"]
        rel = args["path"]
        mode = args.get("mode") or "full_edit"
        if mode == "shodhganga_one_step":
            target_main = texpad_core.resolve_target_for_file(proj, rel_file=rel)
            run_dir, tex_files_abs, _ = texpad_core.collect_target_bundle(proj, target_main)
            return academic_engine.shodhganga_shodhsindhu_one_step_corrector(
                proj_name=proj,
                target_rel=target_main,
                run_dir=run_dir,
                tex_files_abs=tex_files_abs,
                apply_files=bool(args.get("apply", False)),
                snapshot_fn=texpad_core.snapshot,
                projects_root=texpad_core.PROJECTS,
                list_projects_fn=texpad_core.list_projects,
            )
        fp = texpad_core.resolve(proj, rel, True)
        raw = texpad_core.read_text(fp)
        res = academic_engine.polish_academic_prose(
            raw,
            mode=mode,
            spelling=args.get("spelling") or "auto",
            accept_ids=args.get("accept_ids"),
        )
        if args.get("apply") and res.get("changed") and res["integrity"]["ok"]:
            texpad_core.snapshot(proj, rel.replace("\\", "/"), raw, "Before MCP Scholarly Edit (%s)" % res.get("mode", mode), force=True)
            texpad_core.write_text(fp, res["polished_tex"])
            res["saved"] = True
        return res

    if name == "texpad_bib_doctor":
        import academic_engine
        proj = args["project"]
        target_main = texpad_core.resolve_target_for_file(proj)
        run_dir, tex_files_abs, _ = texpad_core.collect_target_bundle(proj, target_main)
        return academic_engine.bib_doctor(run_dir, tex_files_abs, fix=bool(args.get("fix", False)))

    if name == "texpad_run_python":
        import academic_engine
        proj = args["project"]
        p_abs = os.path.realpath(texpad_core.proj_dir(proj))
        return academic_engine.run_python_task(p_abs, script_rel=args.get("script") or "", code_snippet=args.get("code") or "")

    if name == "texpad_audit_pptx":
        import academic_engine
        proj = args["project"]
        req_p = args.get("path") or ""
        do_vqa = bool(args.get("visual_qa", False))
        if req_p:
            px_abs = texpad_core.resolve(proj, req_p, True)
            rep = academic_engine.audit_pptx_deck(px_abs)
            vqa = academic_engine.render_pptx_visual_qa(px_abs) if do_vqa else None
            return {"ok": True, "project": proj, "path": req_p, "audit": rep, "visual_qa": vqa}
        d_abs = texpad_core.proj_dir(proj)
        reps = []
        for rw, dw, fw in os.walk(d_abs):
            dw[:] = [x for x in dw if x not in texpad_core.HIDDEN and not x.startswith(".")]
            for fn in sorted(fw):
                if fn.lower().endswith(".pptx") and not fn.startswith("~$"):
                    fp = os.path.join(rw, fn)
                    item = {"path": os.path.relpath(fp, d_abs), "audit": academic_engine.audit_pptx_deck(fp)}
                    if do_vqa:
                        item["visual_qa"] = academic_engine.render_pptx_visual_qa(fp)
                    reps.append(item)
        return {"ok": True, "project": proj, "deck_count": len(reps), "decks": reps}

    if name == "texpad_get_standards":
        import standards_kb
        out_std = standards_kb.get_standards_constitution()
        out_std["assistant_prompt"] = standards_kb.get_trained_assistant_prompt()
        return out_std

    if name == "texpad_ryne_metrics":
        import strict_ai_detector
        import standards_kb
        raw_text = args.get("text") or ""
        proj = args.get("project") or ""
        req_path = args.get("path") or ""
        if proj and not raw_text:
            target_main = texpad_core.resolve_target_for_file(proj, rel_file=req_path)
            _, _, merged_tex = texpad_core.collect_target_bundle(proj, target_main)
            raw_text = texpad_core.read_text(texpad_core.resolve(proj, req_path, True)) if (req_path and req_path.lower().endswith(".tex")) else merged_tex
        return {
            "ok": True,
            "project": proj,
            "target": req_path or (proj and target_main) or "inline_text",
            "ryne_metrics": strict_ai_detector.compute_ryne_style_metrics(raw_text),
            "formulas": standards_kb.RYNE_STYLOMETRIC_METRICS,
        }

    if name == "texpad_turnitin_integrity":
        import academic_engine
        import turnitin_tca
        raw_text = args.get("text") or ""
        proj = args.get("project") or ""
        req_path = args.get("path") or ""
        sim_v = 0.0
        target_lbl = "inline_text"
        if proj and not raw_text:
            target_main = texpad_core.resolve_target_for_file(proj, rel_file=req_path)
            _, _, merged_tex = texpad_core.collect_target_bundle(proj, target_main)
            raw_text = texpad_core.read_text(texpad_core.resolve(proj, req_path, True)) if (req_path and req_path.lower().endswith(".tex")) else merged_tex
            orig_r = academic_engine.audit_originality(proj, req_path or target_main, raw_text, texpad_core.PROJECTS, texpad_core.list_projects, texpad_core.get_settings)
            sim_v = float(orig_r.get("similarity_index") or 0.0)
            target_lbl = req_path or target_main
        return {
            "ok": True,
            "project": proj,
            "target": target_lbl,
            "turnitin_integrity": turnitin_tca.audit_turnitin_integrity_flags(raw_text, similarity_pct=sim_v),
        }

    if name == "texpad_grammarly_audit":
        import grammarly_engine
        raw_text = args.get("text") or ""
        proj = args.get("project") or ""
        req_path = args.get("path") or ""
        goals = args.get("goals")
        hist_meta = None
        target_lbl = "inline_text"
        if proj:
            target_main = texpad_core.resolve_target_for_file(proj, rel_file=req_path)
            if not raw_text:
                if req_path and req_path.lower().endswith(".tex"):
                    raw_text = texpad_core.read_text(texpad_core.resolve(proj, req_path, True))
                    target_lbl = req_path
                else:
                    _, _, raw_text = texpad_core.collect_target_bundle(proj, target_main)
                    target_lbl = target_main
            hist_meta = texpad_core.build_file_history_meta(proj, req_path or target_main)
        rep = grammarly_engine.analyze_document(raw_text, goals=goals, history_meta=hist_meta)
        rep["project"] = proj
        rep["target"] = target_lbl
        return rep

    if name == "texpad_orchestra_run":
        texpad_core._bind_orchestra()
        return texpad_core.paper_orchestra.orchestrate_paper(
            project=(args.get("project") or "").strip(),
            idea_summary=args.get("idea_summary") or "",
            experiment_logs=args.get("experiment_logs") or "",
            venue=(args.get("venue") or "IEEEtran").strip(),
            title=args.get("title") or "",
            target_filename=(args.get("target_filename") or "orchestra_manuscript.tex").strip(),
            backend=(args.get("backend") or "auto").strip(),
            allow_web=bool(args.get("allow_web", False)),
            max_refine_rounds=int(args.get("max_refine_rounds") or 2),
            create_project=bool(args.get("create_project", False)),
            export_docx=bool(args.get("export_docx", False)),
        )

    if name == "texpad_orchestra_bench":
        texpad_core._bind_orchestra()
        return texpad_core.paper_orchestra.evaluate_paperwriting_bench(
            project=(args.get("project") or "").strip(),
            target_rel=(args.get("path") or "").strip(),
            raw_text=args.get("text") or "",
        )

    if name == "texpad_orchestra_refine":
        texpad_core._bind_orchestra()
        return texpad_core.paper_orchestra.run_refinement_loop(
            project=(args.get("project") or "").strip(),
            target_rel=(args.get("path") or "").strip(),
            max_rounds=int(args.get("max_rounds") or 2),
            backend=(args.get("backend") or "auto").strip(),
            dry_run=bool(args.get("dry_run", False)),
        )

    if name == "texpad_toolgrad_chain":
        texpad_core._bind_toolgrad()
        return texpad_core.toolgrad.build_toolgrad_chain(
            catalog=(args.get("catalog") or "ra_clinical_software").strip(),
            horizon=int(args.get("horizon") or 5),
            beam_k=int(args.get("beam_k") or 3),
            seed=int(args.get("seed") or 2026),
            backend=(args.get("backend") or "deterministic_offline").strip(),
            inject_fault_probe=bool(args.get("inject_fault_probe", True)),
        )

    if name == "texpad_toolgrad_dataset":
        texpad_core._bind_toolgrad()
        return texpad_core.toolgrad.generate_toolgrad_dataset(
            catalog=(args.get("catalog") or "ra_clinical_software").strip(),
            n_samples=int(args.get("n_samples") or 8),
            min_horizon=int(args.get("min_horizon") or 3),
            max_horizon=int(args.get("max_horizon") or 6),
            seed=int(args.get("seed") or 2026),
            project=(args.get("project") or "").strip(),
            output_rel=(args.get("output_rel") or "toolgrad_verified_dataset.jsonl").strip(),
        )

    if name == "texpad_toolgrad_audit":
        texpad_core._bind_toolgrad()
        return texpad_core.toolgrad.audit_workflow_chain(
            steps=args.get("steps") or [],
            catalog=(args.get("catalog") or "ra_clinical_software").strip(),
        )

    if name == "texpad_graph_build":
        return texpad_core.graph_engineering.build_and_audit_graph(
            preset=(args.get("preset") or "ra_system").strip(),
            custom_graph=args.get("custom_graph") if isinstance(args.get("custom_graph"), dict) else None,
        )

    if name == "texpad_graph_evolve":
        return texpad_core.graph_engineering.evolve_graph_inference_time(
            preset=(args.get("preset") or "ra_system").strip(),
            telemetry=args.get("telemetry") if isinstance(args.get("telemetry"), dict) else {},
        )

    if name == "texpad_gravitas_validate":
        return texpad_core.gravitas_engine.run_validator(
            validator_id=(args.get("validator_id") or "toolgrad_unit").strip(),
            args=args.get("args") if isinstance(args.get("args"), dict) else {},
        )

    if name == "texpad_gravitas_stop_gate":
        return texpad_core.gravitas_engine.evaluate_stop_gate()

    if name == "texpad_doclatex_templates":
        return texpad_core.doclatex_engine.list_templates()

    if name == "texpad_doclatex_preflight":
        return texpad_core.doclatex_engine.preflight_docx(
            docx_path=(args.get("docx_path") or "").strip(),
            template_id=(args.get("template_id") or "ieee_trans").strip(),
        )

    if name == "texpad_doclatex_convert":
        return texpad_core.doclatex_engine.convert_docx_to_latex(
            docx_path=(args.get("docx_path") or "").strip(),
            template_id=(args.get("template_id") or "ieee_trans").strip(),
            project_name=args.get("project_name") or None,
            tag_overrides=args.get("tag_overrides") if isinstance(args.get("tag_overrides"), dict) else None,
            custom_template_zip=args.get("custom_template_zip") or None,
            compile_pdf=bool(args.get("compile_pdf", True)),
            apply_fixes=bool(args.get("apply_fixes", True)),
        )

    if name == "texpad_doclatex_retarget":
        return texpad_core.doclatex_engine.retarget_latex_to_template(
            tex_path=(args.get("tex_path") or "").strip(),
            template_id=(args.get("template_id") or "springer_sn_jnl").strip(),
            project_name=args.get("project_name") or None,
            custom_template_zip=args.get("custom_template_zip") or None,
            compile_pdf=bool(args.get("compile_pdf", True)),
        )

    raise ValueError("Unknown tool: %s" % name)


def _dispatch(msg):
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if method == "initialize":
        req_ver = params.get("protocolVersion") or PROTOCOL_VERSION
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "result": {
                "protocolVersion": req_ver,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "texpad-mcp", "version": "2.0.0"},
            },
        }

    if method in ("notifications/initialized", "initialized"):
        return None

    if method == "ping":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {}}

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": msg_id, "result": {"tools": TOOLS_SPEC}}

    if method == "tools/call":
        t_name = params.get("name")
        t_args = params.get("arguments") or {}
        try:
            out = _handle_tool(t_name, t_args)
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, indent=2, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": msg_id,
                "result": {
                    "content": [{"type": "text", "text": "Error: %s" % exc}],
                    "isError": True,
                },
            }

    if msg_id is not None:
        return {
            "jsonrpc": "2.0",
            "id": msg_id,
            "error": {"code": -32601, "message": "Method not found: %s" % method},
        }
    return None


def main():
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer

    while True:
        first_line = stdin.readline()
        if not first_line:
            break
        stripped = first_line.strip()
        if not stripped:
            continue

        use_headers = False
        if stripped.lower().startswith(b"content-length:"):
            use_headers = True
            length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stdin.readline()
                if not hdr or hdr in (b"\r\n", b"\n"):
                    break
            body = stdin.read(length)
        else:
            body = stripped

        try:
            msg = json.loads(body.decode("utf-8"))
        except Exception:
            continue

        resp = _dispatch(msg)
        if resp is not None:
            payload = json.dumps(resp, ensure_ascii=False).encode("utf-8")
            if use_headers:
                stdout.write(("Content-Length: %d\r\n\r\n" % len(payload)).encode("ascii") + payload)
            else:
                stdout.write(payload + b"\n")
            stdout.flush()


if __name__ == "__main__":
    main()
