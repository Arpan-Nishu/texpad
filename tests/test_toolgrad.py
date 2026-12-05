#!/usr/bin/env python3
"""Unit tests for ToolGrad (arXiv:2508.04086; Findings of ACL 2026) module in TeXPad v4.0."""
import os
import sys
import tempfile
import unittest

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import toolgrad  # noqa: E402


class TestToolGradEngine(unittest.TestCase):
    def test_status_and_catalogs(self):
        st = toolgrad.get_status()
        self.assertTrue(st["ok"])
        self.assertIn("ra_clinical_software", st["catalogs"])
        self.assertIn("texpad_manuscript_studio", st["catalogs"])
        self.assertEqual(st["citation"]["arxiv"], "arXiv:2508.04086")

    def test_answer_first_chain_determinism_and_fault_rejection(self):
        r1 = toolgrad.build_toolgrad_chain(catalog="ra_clinical_software", horizon=6, beam_k=3, seed=2026, inject_fault_probe=True)
        r2 = toolgrad.build_toolgrad_chain(catalog="ra_clinical_software", horizon=6, beam_k=3, seed=2026, inject_fault_probe=True)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["verified_horizon"], 6)
        self.assertEqual(r1["pass_rate"], 1.0)
        self.assertEqual(r1["chain_sha256"], r2["chain_sha256"])
        self.assertEqual(r1["query"], r2["query"])
        # Verify fault probes were proposed, executed, and rejected (effective_score == 0)
        any_rejected_probe = any(
            any(c.get("is_fault_probe") and not c.get("ok") for c in st["candidates"])
            for st in r1["step_traces"]
        )
        self.assertTrue(any_rejected_probe)

    def test_dataset_synthesis_and_jsonl_export(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            proj_dir = os.path.join(tmpdir, "Scratch_ToolGrad_Proj")
            os.makedirs(proj_dir, exist_ok=True)
            toolgrad.bind_texpad_runtime(projects_dir=tmpdir)
            ds = toolgrad.generate_toolgrad_dataset(
                catalog="ra_clinical_software",
                n_samples=5,
                min_horizon=4,
                max_horizon=6,
                seed=2026,
                project="Scratch_ToolGrad_Proj",
                output_rel="toolgrad_ra_5.jsonl",
            )
            self.assertTrue(ds["ok"])
            self.assertEqual(ds["pass_rate"], 1.0)
            self.assertEqual(len(ds["samples"]), 5)
            self.assertTrue(os.path.isfile(ds["saved_path"]))

    def test_workflow_auditor_catches_missing_prereq_and_thermal_violation(self):
        bad_audit = toolgrad.audit_workflow_chain([
            {"tool": "pennes_splint_safety", "params": {"t_peak_c": 42.4}},
        ])
        self.assertFalse(bad_audit["ok"])
        self.assertEqual(bad_audit["passed_steps"], 0)

        good_audit = toolgrad.audit_workflow_chain([
            {"tool": "fhir_r4_validate"},
            {"tool": "pennes_splint_safety", "params": {"t_peak_c": 40.5}},
            {"tool": "sha256_chain_append"},
        ])
        self.assertTrue(good_audit["ok"])
        self.assertEqual(good_audit["pass_rate"], 1.0)


if __name__ == "__main__":
    unittest.main()
