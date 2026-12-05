# TeXPad Studio

Offline LaTeX IDE, document quality engine, presentation builder, and MCP server for scientific manuscripts, doctoral theses, and technical slide decks.

## Core Modules

- **Local Web Studio & Compiler (`server.py`, `templates.py`, `static/`)**: Browser-based LaTeX editor at `http://127.0.0.1:8765` supporting pdfLaTeX, XeLaTeX, and LuaLaTeX via `latexmk`, SyncTeX source-PDF navigation, project snapshots, and optional local Ollama chat (`qwen2.5-coder`).
- **Academic Quality & Style Auditing (`academic_engine.py`, `prose_editor.py`, `grammarly_engine.py`, `strict_ai_detector.py`, `standards_kb.py`)**: Deterministic manuscript checks covering SI-unit casing, zero pure-black typography, font-size floors, float citation traceability, bibliography checks, and anti-cliché prose linting.
- **Native Word Export (`docx_exporter.py`)**: Converts LaTeX manuscripts into `.docx` with native Office Math (`OMML`) equations and styled tables.
- **SlideKit (`slidekit/`)**: JSON-driven 16:9 scientific PowerPoint (`.pptx`) generator enforcing `>= 16 pt` Times New Roman typography, non-black blue-slate palette, automatic abbreviation strips, assertion-evidence headlines, speaker notes, and LibreOffice PDF contact-sheet rendering.
- **Research Orchestration & Reliability (`paper_orchestra.py`, `toolgrad.py`, `graph_engineering.py`, `gravitas_engine.py`, `swarm_engine.py`)**: Structured manuscript drafting, SHA-256 verified tool chains, directed acyclic graph (DAG) validation, and append-only post-mutation evidence ledgers.
- **MCP Integration (`mcp_server.py`, `deploy/mcp_config.json`)**: Exposes compilation, prose auditing, PPTX grading, Word count, and workflow tools over the Model Context Protocol.

## Prerequisites

- **Python**: 3.10 or newer
- **TeX distribution**: TeX Live / MacTeX (`pdflatex`, `xelatex`, `lualatex`, `latexmk`, `biber`)
- **Python packages**: see [requirements.txt](requirements.txt)
- **Optional**: [Ollama](https://ollama.com) for offline LaTeX assistance; LibreOffice (`soffice`) for SlideKit PDF contact-sheet rendering

## Quickstart

```bash
git clone https://github.com/arpannishu/texpad.git
cd texpad
python3 -m pip install -r requirements.txt
cp config.example.json config.json
python3 server.py
```

By default, projects live in `~/TeXPad Projects` and the studio opens at `http://127.0.0.1:8765`.
You can also start it with `Start TeXPad.command` (macOS) or `Start TeXPad.bat` (Windows).

### Building a SlideKit Presentation

```bash
python3 slidekit/slidekit.py build slidekit/examples/weekly_example.json --audit --render
```

## Running Tests

```bash
python3 tests/test_graph_and_gravitas.py
python3 tests/test_toolgrad.py
python3 tests/test_paper_orchestra.py
python3 tests/run_all_checks.py --quick
```

## Repository Layout

- `server.py` — HTTP API server and static UI host
- `academic_engine.py` — 40+ manuscript gates and 18-dimension PPTX audit
- `docx_exporter.py` — LaTeX-to-OMML `.docx` exporter
- `slidekit/` — JSON-to-PPTX builder, schema (`SPEC_SCHEMA.md`), and worked example
- `paper_orchestra.py`, `toolgrad.py`, `graph_engineering.py`, `gravitas_engine.py` — orchestration and verification modules
- `mcp_server.py` — MCP stdio bridge
- `deploy/` — host launcher script, launchd plist template, and sample MCP configuration
- `detector_bench/` — calibration benchmarks and evaluation scripts
- `tests/` — offline regression suites

## License

MIT License — see [LICENSE](LICENSE).
