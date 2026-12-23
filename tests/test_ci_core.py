#!/usr/bin/env python3
"""Self-contained CI unit tests for TeXPad core modules (no TeX Live or local workspace required)."""
import os
import sys
import unittest

TEXPAD_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TEXPAD_DIR not in sys.path:
    sys.path.insert(0, TEXPAD_DIR)

import academic_engine
import doclatex_engine
import mcp_server
import paper_orchestra
import standards_kb


class TestTeXPadCICore(unittest.TestCase):
    def test_standards_kb_loaded(self):
        kb = standards_kb.get_standards_constitution()
        self.assertIsInstance(kb, dict)
        self.assertTrue(standards_kb.TEXPAD_STANDARDS_VERSION)
        self.assertGreaterEqual(len(standards_kb.GATE_CATALOG), 26)

    def test_doclatex_templates_catalog(self):
        res = doclatex_engine.list_templates()
        self.assertIsInstance(res, (dict, list))
        templates = res.get("templates", res) if isinstance(res, dict) else res
        self.assertGreaterEqual(len(templates), 5)

    def test_mcp_tools_spec_integrity(self):
        names = [t["name"] for t in mcp_server.TOOLS_SPEC]
        self.assertGreaterEqual(len(names), 25)
        for req in (
            "texpad_list_projects",
            "texpad_audit_manuscript",
            "texpad_audit_pptx",
            "texpad_orchestra_run",
            "texpad_doclatex_templates",
            "texpad_doclatex_preflight",
        ):
            self.assertIn(req, names)

    def test_paper_orchestra_status_and_outline(self):
        st = paper_orchestra.get_status()
        self.assertIsInstance(st, dict)
        self.assertTrue(callable(paper_orchestra.run_outline_agent))

    def test_academic_engine_audit_helpers(self):
        self.assertTrue(callable(academic_engine.audit_pptx_deck))
        res = mcp_server._handle_tool("texpad_get_standards", {})
        self.assertIsInstance(res, dict)
        self.assertFalse(res.get("error"))


if __name__ == "__main__":
    unittest.main()
