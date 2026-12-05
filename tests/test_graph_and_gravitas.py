#!/usr/bin/env python3
"""Unit tests for Graph Engineering (arXiv:2608.21156) and Gravitas (udaysharmadev/Gravitas) engines."""
import os
import sys
import tempfile
import unittest

APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if APP_DIR not in sys.path:
    sys.path.insert(0, APP_DIR)

import graph_engineering  # noqa: E402
import gravitas_engine  # noqa: E402


class TestGraphEngineeringAndGravitas(unittest.TestCase):
    def test_ra_system_graph_dag_and_firewall(self):
        rep = graph_engineering.build_and_audit_graph("ra_system")
        self.assertTrue(rep["ok"])
        self.assertTrue(rep["is_dag"])
        self.assertTrue(rep["ontology_valid"])
        self.assertTrue(rep["p2_p1_firewall_intact"])
        self.assertEqual(rep["node_count"], 12)
        self.assertGreater(rep["parallel_speedup_ratio"], 1.5)

    def test_firewall_catches_p2_into_p1_leakage(self):
        bad = graph_engineering.default_ra_system_graph()
        bad["edges"].append({"src": "N03_Access_AHP", "dst": "N09_Phenotype_41D", "relation": "illegal_leak", "expected_in": "ACCESS_P2_MAP"})
        rep = graph_engineering.build_and_audit_graph(custom_graph=bad)
        self.assertFalse(rep["ok"])
        self.assertFalse(rep["p2_p1_firewall_intact"])

    def test_inference_time_graph_pruning_on_overheat(self):
        safe_ev = graph_engineering.evolve_graph_inference_time("ra_system", {"t_peak_c": 40.5, "enmo_mg": 18.0, "ahp_cr": 0.049})
        self.assertEqual(len(safe_ev["pruned_edges"]), 0)
        hot_ev = graph_engineering.evolve_graph_inference_time("ra_system", {"t_peak_c": 42.1, "enmo_mg": 44.0, "ahp_cr": 0.049})
        self.assertEqual(len(hot_ev["pruned_edges"]), 2)
        self.assertTrue(hot_ev["ok"])

    def test_gravitas_six_invariants_and_post_mutation_evidence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ledger_file = os.path.join(tmpdir, "ledger.json")
            target_file = os.path.join(tmpdir, "sample.tex")
            with open(target_file, "w", encoding="utf-8") as f:
                f.write("hello\n")

            gravitas_engine.configure_contract(
                allowed_write_scope=[tmpdir],
                required_validators=["toolgrad_unit", "graph_eng_dag"],
                reset=True,
                ledger_path=ledger_file,
            )
            # INV-1: mutating existing ungrounded file is blocked
            ung = gravitas_engine.record_mutation(target_file, require_grounded=True, ledger_path=ledger_file)
            self.assertFalse(ung["ok"])

            # Reset cleanly, ground first, then mutate
            gravitas_engine.configure_contract(
                allowed_write_scope=[tmpdir],
                required_validators=["toolgrad_unit", "graph_eng_dag"],
                reset=True,
                ledger_path=ledger_file,
            )
            gravitas_engine.record_grounding([target_file], ledger_path=ledger_file)
            mut = gravitas_engine.record_mutation(target_file, ledger_path=ledger_file)
            self.assertTrue(mut["ok"])

            # INV-3: Before post-write validators run, Stop Gate blocks completion
            gate_before = gravitas_engine.evaluate_stop_gate(ledger_path=ledger_file)
            self.assertFalse(gate_before["ok"])

            # Run fresh validators after mutation -> Stop Gate passes!
            v1 = gravitas_engine.run_validator("toolgrad_unit", ledger_path=ledger_file)
            v2 = gravitas_engine.run_validator("graph_eng_dag", ledger_path=ledger_file)
            self.assertTrue(v1["ok"] and v2["ok"])

            gate_after = gravitas_engine.evaluate_stop_gate(ledger_path=ledger_file)
            self.assertTrue(gate_after["ok"])
            self.assertEqual(gate_after["verdict"], "PASS_COMPLETION_EVIDENCE_LOCKED")

            # INV-4: Exact retry of a failing validator is blocked
            fail1 = gravitas_engine.run_validator("unknown_validator", ledger_path=ledger_file)
            self.assertFalse(fail1["ok"])
            fail2 = gravitas_engine.run_validator("unknown_validator", ledger_path=ledger_file)
            self.assertEqual(fail2["exit_code"], 2)
            self.assertIn("INV-4", fail2.get("invariant_violated", ""))


if __name__ == "__main__":
    unittest.main()
