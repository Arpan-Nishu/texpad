"""Gravitas Reliability & Evidence-Gated Invariant Runtime (udaysharmadev/Gravitas) for TeXPad v4.0.

Implements the Six Non-Negotiable Invariants, Scoped Write Constraints, Anti-Exact-Retry Guard,
and Tamper-Evident Hash-Chained Completion Evidence Ledger inspired by Gravitas
(https://github.com/udaysharmadev/Gravitas):
  1. Ground before mutating: Observe target file state before editing (`grounded_files` registry).
  2. Stay in declared scope: Block mutations outside `allowed_write_scope`.
  3. Completion needs post-write evidence: Require fresh validator exit_code == 0 with
     timestamp t_validator > t_last_mutation (stale runs and prose claims cannot pass).
  4. Never exact-retry a failure: Reject identical `(validator_id, args_sha256)` retries after failure.
  5. Satisfy the contract: Conjunctive gate across all declared contract criteria.
  6. Say what you cannot verify: Record explicit `unverified_boundaries` disclosures alongside verdicts.
"""
from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from typing import Any, Dict, List, Optional, Sequence

APP_DIR = os.path.dirname(os.path.abspath(__file__))
LEDGER_PATH = os.path.join(APP_DIR, ".gravitas_ledger.json")
_LEDGER_LOCK = threading.Lock()

PRIMARY_REFERENCE = {
    "name": "Gravitas: Constraint, Invariant, and Evidence-Backed Reliability Runtime for AI Agents",
    "author": "Uday Sharma",
    "year": 2026,
    "repo": "https://github.com/udaysharmadev/Gravitas",
}

SIX_INVARIANTS: List[Dict[str, str]] = [
    {"id": "INV-1", "name": "Ground before mutating", "rule": "Read and observe target files, callers, and tests before any write."},
    {"id": "INV-2", "name": "Stay in declared scope", "rule": "Permit mutations strictly within declared allowed_write_scope paths."},
    {"id": "INV-3", "name": "Completion needs post-write evidence", "rule": "Require fresh validator exit_code == 0 strictly after latest file mutation (t_val > t_mut)."},
    {"id": "INV-4", "name": "Never exact-retry a failure", "rule": "Block repeating an identical failed (validator, args_hash) call without changing state or inputs."},
    {"id": "INV-5", "name": "Satisfy the contract", "rule": "Require every declared criterion in the task contract to pass conjunctively."},
    {"id": "INV-6", "name": "Say what you cannot verify", "rule": "Surface explicit unverified scope boundaries (e.g., Semester 5 prospective-only status)."},
]


def _canon_sha256(payload: Any) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _default_ledger() -> Dict[str, Any]:
    genesis = _canon_sha256({"genesis": "gravitas_texpad_v4", "seed": 2026})
    return {
        "genesis_hash": genesis,
        "head_hash": genesis,
        "allowed_write_scope": [
            os.path.expanduser("~/TeXPad Projects"),
            os.path.expanduser("~/.local/share/texpad"),
            os.path.expanduser("~/.gemini/antigravity/scratch"),
            os.path.expanduser("~/.gemini/config/skills"),
        ],
        "grounded_files": [],
        "required_validators": ["toolgrad_unit", "graph_eng_dag"],
        "unverified_disclosures": [
            "Semester 5 SoAS scope: zero empirical clinical trials, wet-lab synthesis, or physical bench fabrication claimed prior to Semesters 6-7."
        ],
        "failed_signatures": [],
        "entries": [],
    }


def _load_ledger(ledger_path: Optional[str] = None) -> Dict[str, Any]:
    p = ledger_path or LEDGER_PATH
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and "entries" in data:
                return data
        except Exception:
            pass
    return _default_ledger()


def _save_ledger(state: Dict[str, Any], ledger_path: Optional[str] = None) -> None:
    p = ledger_path or LEDGER_PATH
    with open(p, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=2)


def _append_entry(state: Dict[str, Any], kind: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    prev_hash = state.get("head_hash") or state.get("genesis_hash") or ("0" * 64)
    ts = round(time.time(), 6)
    seq = len(state.get("entries") or []) + 1
    body = {"seq": seq, "ts": ts, "kind": kind, "prev_hash": prev_hash, "payload": payload}
    digest = _canon_sha256(body)
    body["entry_hash"] = digest
    state.setdefault("entries", []).append(body)
    state["head_hash"] = digest
    return body


def verify_hash_chain(state: Optional[Dict[str, Any]] = None, ledger_path: Optional[str] = None) -> Dict[str, Any]:
    """Verify tamper-evident integrity of every entry in the Gravitas ledger."""
    st = state if state is not None else _load_ledger(ledger_path)
    expected_prev = st.get("genesis_hash") or ""
    entries = st.get("entries") or []

    for idx, ent in enumerate(entries):
        if ent.get("prev_hash") != expected_prev:
            return {"intact": False, "checked_entries": idx, "broken_at_seq": ent.get("seq", idx + 1), "reason": "prev_hash mismatch"}
        check_copy = {k: ent[k] for k in ("seq", "ts", "kind", "prev_hash", "payload") if k in ent}
        recomputed = _canon_sha256(check_copy)
        if recomputed != ent.get("entry_hash"):
            return {"intact": False, "checked_entries": idx, "broken_at_seq": ent.get("seq", idx + 1), "reason": "entry_hash tampered"}
        expected_prev = recomputed

    head_ok = (st.get("head_hash") == expected_prev)
    return {
        "intact": head_ok,
        "checked_entries": len(entries),
        "head_hash": st.get("head_hash", ""),
        "reason": "OK" if head_ok else "head_hash mismatch",
    }


def configure_contract(
    allowed_write_scope: Optional[Sequence[str]] = None,
    required_validators: Optional[Sequence[str]] = None,
    unverified_disclosures: Optional[Sequence[str]] = None,
    reset: bool = False,
    ledger_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Initialize or update the active Gravitas task contract."""
    with _LEDGER_LOCK:
        st = _default_ledger() if reset else _load_ledger(ledger_path)
        if allowed_write_scope is not None:
            st["allowed_write_scope"] = [os.path.abspath(os.path.expanduser(p)) for p in allowed_write_scope]
        if required_validators is not None:
            st["required_validators"] = [str(v) for v in required_validators if str(v).strip()]
        if unverified_disclosures is not None:
            st["unverified_disclosures"] = [str(u) for u in unverified_disclosures if str(u).strip()]
        rec = _append_entry(st, "contract_update", {
            "allowed_write_scope": st["allowed_write_scope"],
            "required_validators": st["required_validators"],
            "disclosure_count": len(st["unverified_disclosures"]),
        })
        _save_ledger(st, ledger_path)
        return {"ok": True, "contract": rec["payload"], "entry_hash": rec["entry_hash"]}


def record_grounding(file_paths: Sequence[str], ledger_path: Optional[str] = None) -> Dict[str, Any]:
    """Invariant 1: Record observed files before mutation."""
    with _LEDGER_LOCK:
        st = _load_ledger(ledger_path)
        grounded = set(st.get("grounded_files") or [])
        added: List[str] = []
        for fp in file_paths or []:
            abs_p = os.path.abspath(os.path.expanduser(fp))
            grounded.add(abs_p)
            added.append(abs_p)
        st["grounded_files"] = sorted(grounded)
        rec = _append_entry(st, "grounding", {"files": added})
        _save_ledger(st, ledger_path)
        return {"ok": True, "grounded_count": len(st["grounded_files"]), "entry_hash": rec["entry_hash"]}


def record_mutation(file_path: str, require_grounded: bool = True, ledger_path: Optional[str] = None) -> Dict[str, Any]:
    """Invariants 1 & 2: Check write scope and grounding before logging a file mutation."""
    abs_p = os.path.abspath(os.path.expanduser(file_path))
    with _LEDGER_LOCK:
        st = _load_ledger(ledger_path)
        scopes = [os.path.abspath(os.path.expanduser(s)) for s in (st.get("allowed_write_scope") or [])]
        in_scope = any(abs_p == s or abs_p.startswith(s.rstrip(os.sep) + os.sep) for s in scopes)
        if not in_scope:
            rec = _append_entry(st, "scope_violation", {"path": abs_p})
            _save_ledger(st, ledger_path)
            return {
                "ok": False,
                "invariant_violated": "INV-2 (Stay in declared scope)",
                "path": abs_p,
                "entry_hash": rec["entry_hash"],
            }

        grounded = set(st.get("grounded_files") or [])
        if require_grounded and os.path.exists(abs_p) and abs_p not in grounded:
            rec = _append_entry(st, "grounding_violation", {"path": abs_p})
            _save_ledger(st, ledger_path)
            return {
                "ok": False,
                "invariant_violated": "INV-1 (Ground before mutating)",
                "path": abs_p,
                "entry_hash": rec["entry_hash"],
            }

        # Clear failed retry locks once a legitimate file mutation alters workspace state (Invariant 4)
        st["failed_signatures"] = []
        rec = _append_entry(st, "mutation", {"path": abs_p})
        _save_ledger(st, ledger_path)
        return {"ok": True, "path": abs_p, "ts": rec["ts"], "entry_hash": rec["entry_hash"]}


def run_validator(
    validator_id: str,
    args: Optional[Dict[str, Any]] = None,
    ledger_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Invariants 3 & 4: Execute a built-in Gravitas validator and log hash-chained evidence."""
    args = dict(args or {})
    sig = _canon_sha256({"validator": validator_id, "args": args})

    with _LEDGER_LOCK:
        st = _load_ledger(ledger_path)
        if sig in set(st.get("failed_signatures") or []):
            return {
                "ok": False,
                "exit_code": 2,
                "invariant_violated": "INV-4 (Never exact-retry a failure)",
                "validator_id": validator_id,
                "detail": "Identical failed validator signature blocked; mutate diagnosis, code, or parameters first.",
            }

    # Execute native deterministic validator
    exit_code = 1
    detail = ""
    try:
        if validator_id == "toolgrad_unit":
            import toolgrad
            res = toolgrad.build_toolgrad_chain(
                catalog=str(args.get("catalog", "ra_clinical_software")),
                horizon=int(args.get("horizon", 5)),
                seed=int(args.get("seed", 2026)),
            )
            exit_code = 0 if (res.get("ok") and res.get("pass_rate") == 1.0) else 1
            detail = "ToolGrad verified horizon=%d, pass_rate=%.2f, sha256=%s" % (
                res.get("verified_horizon", 0), res.get("pass_rate", 0.0), str(res.get("chain_sha256", ""))[:16]
            )
        elif validator_id == "graph_eng_dag":
            import graph_engineering
            res = graph_engineering.build_and_audit_graph(str(args.get("preset", "ra_system")))
            exit_code = 0 if (res.get("ok") and res.get("is_dag") and res.get("p2_p1_firewall_intact")) else 1
            detail = "Graph '%s': %d nodes, %d edges, DAG=%s, P2|_P1=%s" % (
                res.get("graph_name", ""), res.get("node_count", 0), res.get("edge_count", 0),
                res.get("is_dag"), res.get("p2_p1_firewall_intact"),
            )
        elif validator_id == "soas_sentence_limit":
            tex_dir = args.get("project_dir") or os.path.expanduser("~/TeXPad Projects/SoAS Master Report (Overleaf)")
            over_count = 0
            checked_files = 0
            if os.path.isdir(tex_dir):
                import academic_engine
                for fn in sorted(os.listdir(tex_dir)):
                    if fn.endswith(".tex") and not fn.startswith("bib_"):
                        checked_files += 1
                        with open(os.path.join(tex_dir, fn), encoding="utf-8") as f:
                            txt = f.read()
                        rep = academic_engine.audit_sentence_length_and_symbols(txt, max_words=int(args.get("max_words", 34)))
                        over_count += len(rep.get("long_sentences") or [])
            exit_code = 0 if (checked_files > 0 and over_count == 0) else 1
            detail = "Checked %d .tex files: %d sentence(s) above limit." % (checked_files, over_count)
        elif validator_id == "pytest_script":
            script = str(args.get("script") or "")
            if script and os.path.isfile(script):
                proc = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=60)
                exit_code = int(proc.returncode)
                detail = (proc.stdout + proc.stderr).strip()[-300:]
            else:
                exit_code = 1
                detail = "Missing test script path."
        else:
            exit_code = 1
            detail = "Unknown validator_id '%s'." % validator_id
    except Exception as exc:
        exit_code = 1
        detail = "Validator exception: %s" % exc

    with _LEDGER_LOCK:
        st = _load_ledger(ledger_path)
        if exit_code != 0:
            fails = set(st.get("failed_signatures") or [])
            fails.add(sig)
            st["failed_signatures"] = sorted(fails)
        rec = _append_entry(st, "validator_evidence", {
            "validator_id": validator_id,
            "args_sig": sig,
            "exit_code": exit_code,
            "detail": detail,
        })
        _save_ledger(st, ledger_path)
        return {
            "ok": exit_code == 0,
            "validator_id": validator_id,
            "exit_code": exit_code,
            "ts": rec["ts"],
            "detail": detail,
            "entry_hash": rec["entry_hash"],
        }


def evaluate_stop_gate(ledger_path: Optional[str] = None) -> Dict[str, Any]:
    """Invariants 3, 5 & 6: Verify intact hash chain AND fresh post-mutation PASS for every required validator."""
    st = _load_ledger(ledger_path)
    chain_check = verify_hash_chain(state=st)
    if not chain_check["intact"]:
        return {
            "ok": False,
            "verdict": "BLOCKED_TAMPERED_LEDGER",
            "chain_check": chain_check,
            "missing_or_stale_validators": st.get("required_validators") or [],
        }

    entries = st.get("entries") or []
    last_mut_ts = max((float(e["ts"]) for e in entries if e.get("kind") == "mutation"), default=0.0)
    scope_breaches = [e for e in entries if e.get("kind") in ("scope_violation", "grounding_violation")]

    latest_pass_ts: Dict[str, float] = {}
    for e in entries:
        if e.get("kind") == "validator_evidence":
            pl = e.get("payload") or {}
            if int(pl.get("exit_code", 1)) == 0:
                vid = str(pl.get("validator_id") or "")
                latest_pass_ts[vid] = max(latest_pass_ts.get(vid, 0.0), float(e["ts"]))

    req_vals = st.get("required_validators") or []
    stale_or_missing: List[str] = []
    fresh_verified: List[Dict[str, Any]] = []
    for vid in req_vals:
        v_ts = latest_pass_ts.get(vid, 0.0)
        if v_ts <= last_mut_ts:
            stale_or_missing.append(vid)
        else:
            fresh_verified.append({"validator_id": vid, "ts": v_ts, "post_mutation_delta_s": round(v_ts - last_mut_ts, 4)})

    disclosures = st.get("unverified_disclosures") or []
    ok = (len(stale_or_missing) == 0) and (len(scope_breaches) == 0) and (len(disclosures) > 0)
    return {
        "ok": ok,
        "verdict": "PASS_COMPLETION_EVIDENCE_LOCKED" if ok else "BLOCKED_INCOMPLETE_EVIDENCE",
        "reference": PRIMARY_REFERENCE,
        "invariants_enforced": SIX_INVARIANTS,
        "chain_check": chain_check,
        "last_mutation_ts": last_mut_ts,
        "scope_or_grounding_breaches": len(scope_breaches),
        "required_validators": req_vals,
        "fresh_verified": fresh_verified,
        "missing_or_stale_validators": stale_or_missing,
        "unverified_disclosures": disclosures,
    }


def get_status(ledger_path: Optional[str] = None) -> Dict[str, Any]:
    st = _load_ledger(ledger_path)
    gate = evaluate_stop_gate(ledger_path)
    return {
        "ok": True,
        "module": "gravitas_engine",
        "version": "1.0.0",
        "reference": PRIMARY_REFERENCE,
        "invariants": SIX_INVARIANTS,
        "entry_count": len(st.get("entries") or []),
        "grounded_file_count": len(st.get("grounded_files") or []),
        "stop_gate": gate,
    }
