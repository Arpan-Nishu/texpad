# Contributing to TeXPad Studio

Thank you for your interest in contributing to TeXPad Studio.

## Workflow

1. Fork the repository and create a feature branch from `main`.
2. Keep changes focused and run the offline test suite before opening a pull request:
   ```bash
   python3 -m compileall -q .
   python3 tests/test_graph_and_gravitas.py
   python3 tests/test_toolgrad.py
   python3 tests/test_paper_orchestra.py
   ```
3. Do not commit local runtime state (`config.json`, `.gravitas_ledger.json`, `.swarm_state.json`, `.texpad/`, or compiled build artifacts).
4. Ensure any new paths or user preferences resolve dynamically via `os.path.expanduser("~")` or `config.json` rather than hardcoded local machine paths.

## Reporting Bugs

Include your OS, Python version, TeX distribution version, and exact error trace or failing test name.
