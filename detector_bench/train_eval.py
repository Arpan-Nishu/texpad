#!/usr/bin/env python3
"""
Offline Benchmark & Calibrated Trainer for the TeXPad v4.0 AI-Writing Diagnostic Detector.

Run with /opt/anaconda3/bin/python3 (numpy + scikit-learn). The shipped detector
(strict_ai_detector.py + ai_detector_model.json) runs in pure Python 3.9 stdlib.

Corpus:
  * Human (training/CV):
      - Scientific Notes sections (scipy, statsmodels, networkx, sklearn, astropy)
      - KOMA-Script English LaTeX source manuals
      - CPython stdlib & scipy-stack documentation (capped to preserve academic balance)
  * Human (strictly HELD-OUT, never trained on -- pure OOD false-positive test):
      - RDKit Book (Greg Landrum, chemoinformatics scientific prose)
      - KOMA-Script PDF User Guide (scrguide-en.pdf)
      - BSD/macOS manual pages (DESCRIPTION prose)
      - NLTK tutorial doctests
      - statsmodels dataset DESCRLONG descriptions
  * Machine-styled (two distinct LLM families):
      - aigen-1, aigen-2, aigen-3 (Claude Opus 5.5 across thesis, latex, review, docs)
      - aigen-gemini (Gemini 4 Neon across thesis, latex, review, docs)

Evaluation Metrics (Closed-Form Definitions & Citations):
  * ROC-AUC = Mann-Whitney U / (n_1 n_0) (Hanley & McNeil, Radiology 1982).
  * ECE = sum_{b=1}^{10} (n_b / N) |acc_b - conf_b| over 10 equal-width bins
    (Naeini et al., AAAI 2015; Guo et al., ICML 2017).
  * Brier = (1 / N) sum_{i=1}^N (p_i - y_i)^2 (Brier, Monthly Weather Review 1950).
  * FPR@t = fraction of human passages with predicted probability >= t.
"""
import glob
import importlib.util
import json
import math
import os
import re
import sys
import time

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

SCRATCH = os.path.dirname(os.path.abspath(__file__))
TEXPAD = os.path.dirname(SCRATCH)
BENCH = os.path.join(TEXPAD, "detector_bench")

# Import OUR upgraded strict_ai_detector from scratch/
sys.path.insert(0, SCRATCH)
import strict_ai_detector as sad  # noqa: E402

RNG = np.random.RandomState(20261122)

# Domain-robust stylometric feature set:
# Excludes topic/jargon word-length confounds (avg_word_len, long_word_frac) and
# API-docstring register confounds (modal_rate, negation_rate, contraction_rate,
# pron12_rate, func_it, this_these_opener, adj_cosine, paren_rate) AND excludes
# length-biased / corpus-inverted opener_entropy.
# Keeps genuine literature-backed stylometric + closed-class function-word + lexical richness features:
MODEL_FEATS = [
    # Sentence-length burstiness & rhythm (Goh & Barabasi 2008)
    "sent_len_cv",
    "sent_len_iqr_ratio",
    "lag1_step",
    # Paragraph cadence (Dugan et al. ACL 2024 RAID)
    "uniform_para_frac",
    "para_len_cv",
    # Syntactic openers (Koppel et al. 2009)
    "opener_class_hhi",
    "formulaic_opener_rate",
    # Discourse, post-2023 excess vocabulary & rhetorical templates (Kobak et al. Sci Adv 2025)
    "discourse_rate",
    "llm_vocab_rate",
    "cliche_rate",
    "contrastive_trope_rate",
    "tricolon_rate",
    "participial_tail_rate",
    # Punctuation rhythm
    "punct_entropy",
    "comma_rate",
    "emdash_rate",
    # Lexical diversity (Covington & McFall 2010; Yule 1944)
    "mattr50",
    "yules_k",
    # Closed-class function-word profile (Mosteller & Wallace 1964)
    "func_the",
    "func_of",
    "func_and",
    "func_in",
    "func_to",
    "func_is_are",
    "func_that",
    "func_which",
    "func_as",
    "func_by",
]

# Strictly structural + lexical-marker subset (18 domain-invariant features; zero topic/jargon shift)
STRICT_INVARIANT_FEATS = [
    "sent_len_cv",
    "sent_len_iqr_ratio",
    "lag1_step",
    "short_sent_frac",
    "uniform_para_frac",
    "para_len_cv",
    "opener_class_hhi",
    "formulaic_opener_rate",
    "gerund_inf_opener_rate",
    "discourse_rate",
    "llm_vocab_rate",
    "cliche_rate",
    "contrastive_trope_rate",
    "tricolon_rate",
    "participial_tail_rate",
    "punct_entropy",
    "comma_rate",
    "emdash_rate",
]

# Expected literature direction for structural features (prevents corpus-artifact sign flips)
EXPECTED_SIGN = {
    "sent_len_cv": -1,
    "sent_len_iqr_ratio": -1,
    "lag1_step": -1,
    "short_sent_frac": -1,
    "uniform_para_frac": +1,
    "para_len_cv": -1,
    "opener_class_hhi": +1,
    "formulaic_opener_rate": +1,
    "gerund_inf_opener_rate": +1,
    "discourse_rate": +1,
    "llm_vocab_rate": +1,
    "cliche_rate": +1,
    "contrastive_trope_rate": +1,
    "tricolon_rate": +1,
    "participial_tail_rate": +1,
    "punct_entropy": -1,
    "comma_rate": +1,
    "emdash_rate": +1,
}


def load_corpora():
    # 1. Human scientific/academic prose + LaTeX source manuals
    h_acad_all = [json.loads(l) for l in open(os.path.join(SCRATCH, "human_academic.jsonl"), encoding="utf-8")]
    # Hold out rdkit_book completely for OOD scientific prose FPR test!
    h_rdkit_ho = [x for x in h_acad_all if x["source"] == "rdkit_book"]
    h_acad = [x for x in h_acad_all if x["source"] != "rdkit_book"]

    # 2. Human stdlib + scipy general docs (capped at 250 so scientific prose dominates)
    h_docs_all = [json.loads(l) for l in open(os.path.join(BENCH, "corpus", "human.jsonl"), encoding="utf-8")]
    h_docs = h_docs_all[:250]
    for x in h_docs:
        x.setdefault("genre", "docs")

    # 3. Strictly held-out human sources (never trained on)
    h_ho_file = os.path.join(SCRATCH, "human_heldout.jsonl")
    h_ho = [json.loads(l) for l in open(h_ho_file, encoding="utf-8")] if os.path.exists(h_ho_file) else []
    h_ho = h_rdkit_ho + h_ho

    human_train = h_acad + h_docs
    for x in human_train + h_ho:
        x["label"] = 0
        x["generator"] = "human"
        x["family"] = "human"

    # 4. Machine-styled passages (Claude Opus 5.5 + Gemini 4 Neon)
    ai = []
    ai_files = sorted(glob.glob(os.path.join(BENCH, "corpus", "aigen-*.txt")))
    gem_file = os.path.join(SCRATCH, "aigen-gemini.txt")
    if os.path.exists(gem_file):
        ai_files.append(gem_file)
    for f in ai_files:
        gen = os.path.basename(f)[:-4]
        fam = "gemini" if "gemini" in gen else "claude"
        raw = open(f, encoding="utf-8").read()
        for k, block in enumerate(re.split(r"^=====\s*$", raw, flags=re.M)):
            lines = block.strip().splitlines()
            if not lines:
                continue
            meta = lines[0] if lines[0].startswith("#topic") else ""
            body = "\n".join(lines[1:] if meta else lines).strip()
            g = re.search(r"genre:\s*(\w+)", meta)
            if len(body.split()) < 80:
                continue
            ai.append({
                "id": "%s_%02d" % (gen, k), "group": "%s:%d" % (gen, k),
                "source": gen, "generator": gen, "family": fam,
                "genre": g.group(1) if g else "thesis",
                "text": body, "label": 1,
                "technical": bool(re.search(r"\$|\\cite|\d", body)),
            })
    return human_train, h_ho, ai


def load_legacy():
    spec = importlib.util.spec_from_file_location("legacy_sad", os.path.join(BENCH, "legacy", "legacy_strict_ai_detector.py"))
    lsad = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(lsad)
    saved = sys.modules.get("strict_ai_detector")
    sys.modules["strict_ai_detector"] = lsad
    spec2 = importlib.util.spec_from_file_location("legacy_ae", os.path.join(BENCH, "legacy", "legacy_academic_engine.py"))
    lae = importlib.util.module_from_spec(spec2)
    try:
        spec2.loader.exec_module(lae)
    finally:
        if saved is not None:
            sys.modules["strict_ai_detector"] = saved
    return lsad, lae


def score_legacy(items, lsad, lae):
    for it in items:
        r = lsad.run_strict_readonly_forensics(it["text"])
        it["legacy_para_weighted"] = float(r.get("weighted_mean_ai_prob_pct", 0.0)) / 100.0
        it["legacy_consensus"] = float((r.get("ryne_metrics") or {}).get("consensus_ai_risk_pct", 0.0)) / 100.0
        sys.modules["strict_ai_detector"] = lsad
        try:
            a = lae.audit_ai_footprint(it["text"])
            it["legacy_ai_risk"] = float(a.get("ai_risk_score", 0.0)) / 100.0
        except Exception:
            it["legacy_ai_risk"] = 0.0
        finally:
            sys.modules["strict_ai_detector"] = sad


def para_chunks(text, rng, lo=50, hi=150):
    sents = [s for p in sad.mask_text(text) for s in sad.split_sentences(p)]
    chunks, cur, n = [], [], 0
    target = rng.randint(lo + 10, hi)
    for s in sents:
        w = len(sad._real_words(sad._tokens(s)))
        cur.append(s)
        n += w
        if n >= target:
            if n <= hi + 40:
                chunks.append(" ".join(cur))
            cur, n = [], 0
            target = rng.randint(lo + 10, hi)
    return chunks


def build_matrix(items, feat_names, level):
    rows, meta = [], []
    rng = np.random.RandomState(11)
    for it in items:
        if level == "doc":
            f, st = sad.passage_features(sad.mask_text(it["text"]))
            if f is None or st["n_words"] < sad.MIN_DOC_WORDS:
                continue
            rows.append([np.nan if f.get(k) is None else float(f[k]) for k in feat_names])
            meta.append(it)
        else:
            for c in para_chunks(it["text"], rng):
                f, st = sad.passage_features([c])
                if f is None or st["n_words"] < sad.MIN_PARA_WORDS:
                    continue
                rows.append([np.nan if f.get(k) is None else float(f[k]) for k in feat_names])
                meta.append(it)
    return np.array(rows, dtype=float), meta


def ece(p, y, w=None, bins=10):
    p, y = np.asarray(p, float), np.asarray(y, float)
    w = np.ones_like(p) if w is None else np.asarray(w, float)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    tot, e = w.sum(), 0.0
    for b in range(bins):
        m = idx == b
        if w[m].sum() > 0:
            e += (w[m].sum() / tot) * abs(np.average(y[m], weights=w[m]) - np.average(p[m], weights=w[m]))
    return float(e)


def balanced_w(y):
    y = np.asarray(y)
    n1, n0 = (y == 1).sum(), (y == 0).sum()
    return np.where(y == 1, 0.5 / max(1, n1), 0.5 / max(1, n0))


def summarize(p, y, tech_mask=None, thr=0.5):
    p, y = np.asarray(p, float), np.asarray(y, int)
    hum = y == 0
    out = {
        "roc_auc": round(float(roc_auc_score(y, p)), 4),
        "ece_natural": round(ece(p, y), 4),
        "ece_class_balanced": round(ece(p, y, balanced_w(y)), 4),
        "brier": round(float(np.mean((p - y) ** 2)), 4),
        "threshold": thr,
        "fpr_all_human": round(float(np.mean(p[hum] >= thr)), 4),
        "tpr_ai": round(float(np.mean(p[~hum] >= thr)), 4),
    }
    if tech_mask is not None:
        tm = hum & np.asarray(tech_mask, bool)
        out["fpr_technical_human"] = round(float(np.mean(p[tm] >= thr)), 4) if tm.any() else None
        out["n_technical_human"] = int(tm.sum())
    for q in (0.01, 0.05):
        t = float(np.quantile(p[hum], 1 - q))
        out["tpr_at_fpr_%d%%" % int(q * 100)] = round(float(np.mean(p[~hum] > t)), 4)
    return out


class Std:
    def __init__(self, z_clip=4.0):
        self.z_clip = z_clip

    def fit(self, X):
        allnan = np.all(np.isnan(X), axis=0)
        self.mu = np.where(allnan, 0.0, np.nanmean(np.where(allnan, 0.0, X), axis=0))
        Xf = np.where(np.isnan(X), self.mu, X)
        self.sd = Xf.std(axis=0)
        self.sd[self.sd < 1e-9] = 1.0
        return self

    def transform(self, X):
        Xf = np.where(np.isnan(X), self.mu, X)
        return np.clip((Xf - self.mu) / self.sd, -self.z_clip, self.z_clip)


def fit_lr(X, y, C, feat_names=None, enforce_signs=False):
    """L2 logistic regression with optional sign-constraint projection for structural features."""
    s = Std().fit(X)
    Xs = s.transform(X)
    if not enforce_signs or feat_names is None:
        m = LogisticRegression(C=C, class_weight="balanced", max_iter=5000).fit(Xs, y)
        return s, m.coef_[0].copy(), float(m.intercept_[0])
    # Fit sign-constrained L2 logistic regression via L-BFGS-B so no structural weight inverts!
    from scipy.optimize import minimize
    w_bal = balanced_w(y) * len(y)
    lam = 1.0 / (2.0 * C)
    bounds = []
    for fn in feat_names:
        es = EXPECTED_SIGN.get(fn)
        if es == +1:
            bounds.append((0.0, None))
        elif es == -1:
            bounds.append((None, 0.0))
        else:
            bounds.append((None, None))
    bounds.append((None, None))  # intercept

    def loss_grad(theta):
        w, b = theta[:-1], theta[-1]
        z = np.clip(Xs @ w + b, -30, 30)
        p = 1.0 / (1.0 + np.exp(-z))
        # Weighted log-loss + L2 penalty
        ll = -np.sum(w_bal * (y * np.log(np.maximum(p, 1e-12)) + (1 - y) * np.log(np.maximum(1 - p, 1e-12))))
        reg = lam * np.sum(w * w)
        diff = w_bal * (p - y)
        gw = Xs.T @ diff + 2.0 * lam * w
        gb = np.sum(diff)
        return float(ll + reg), np.append(gw, gb)

    res = minimize(loss_grad, np.zeros(Xs.shape[1] + 1), jac=True, method="L-BFGS-B", bounds=bounds)
    return s, res.x[:-1].copy(), float(res.x[-1])


def grouped_folds(meta, k=5, seed=0):
    groups = sorted(set(it["group"] for it in meta))
    r = np.random.RandomState(seed)
    r.shuffle(groups)
    gid = {g: i % k for i, g in enumerate(groups)}
    return np.array([gid[it["group"]] for it in meta])


def cv_oof(X, y, folds, C, feat_names, enforce_signs):
    oof = np.zeros(len(y))
    for f in sorted(set(folds)):
        tr, te = folds != f, folds == f
        s, w, b = fit_lr(X[tr], y[tr], C, feat_names, enforce_signs)
        oof[te] = s.transform(X[te]) @ w + b
    return oof


def platt_crossfit(logits, y, folds):
    out = np.zeros(len(y))
    for f in sorted(set(folds)):
        tr, te = folds != f, folds == f
        pl = LogisticRegression(C=1e4, class_weight="balanced").fit(logits[tr, None], y[tr])
        out[te] = pl.predict_proba(logits[te, None])[:, 1]
    return out


def sig(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -40, 40)))


def evaluate_and_build(feat_names, tag, enforce_signs=True, ship_path=None):
    t0 = time.time()
    human_tr, human_ho, ai = load_corpora()
    items = human_tr + ai
    print(f"[{tag}] corpus: human_train={len(human_tr)} human_heldout={len(human_ho)} ai={len(ai)} (families={sorted(set(x['family'] for x in ai))})")

    lsad, lae = load_legacy()
    score_legacy(items, lsad, lae)
    score_legacy(human_ho, lsad, lae)

    y_all = np.array([it["label"] for it in items])
    tech_all = np.array([bool(it.get("technical")) for it in items])
    report = {
        "tag": tag,
        "features": feat_names,
        "enforce_signs": enforce_signs,
        "corpus": {
            "human_train": len(human_tr),
            "human_heldout": len(human_ho),
            "ai_total": len(ai),
            "human_sources": sorted(set(h["source"] for h in human_tr)),
            "human_heldout_sources": sorted(set(h["source"] for h in human_ho)),
            "ai_generators": sorted(set(a["generator"] for a in ai)),
            "ai_families": sorted(set(a["family"] for a in ai)),
            "human_technical": int(sum(1 for h in human_tr if h.get("technical"))),
        },
        "before": {},
        "heldout_human_before": {
            "n": len(human_ho),
            "legacy_ai_risk_fpr@0.45": round(float(np.mean([h["legacy_ai_risk"] >= 0.45 for h in human_ho])), 4),
            "legacy_ai_risk_fpr@0.22": round(float(np.mean([h["legacy_ai_risk"] >= 0.22 for h in human_ho])), 4),
            "legacy_para_weighted_fpr@0.55": round(float(np.mean([h["legacy_para_weighted"] >= 0.55 for h in human_ho])), 4),
            "legacy_consensus_fpr@0.50": round(float(np.mean([h["legacy_consensus"] >= 0.50 for h in human_ho])), 4),
        },
        "after": {},
    }
    for key, thr, desc in (
        ("legacy_ai_risk", 0.45, "Legacy audit_ai_footprint ai_risk_score (Gate 17 fail >= 45%)"),
        ("legacy_ai_risk", 0.22, "Legacy audit_ai_footprint ai_risk_score (Gate 17 warn >= 22%)"),
        ("legacy_para_weighted", 0.55, "Legacy strict_ai_detector weighted_mean_ai_prob_pct (>= 55%)"),
        ("legacy_consensus", 0.50, "Legacy ryne_metrics consensus_ai_risk_pct (>= 50%)"),
    ):
        p = np.array([it[key] for it in items])
        report["before"]["%s@%.2f" % (key, thr)] = dict(summarize(p, y_all, tech_all, thr), description=desc)

    out_model = {
        "version": "texpad-lr-2026.11-" + tag,
        "created": time.strftime("%Y-%m-%d"),
        "feature_set": tag,
        "features_all": feat_names,
        "models": {},
        "human_reference": {},
    }

    for level in ("doc", "para"):
        X, meta = build_matrix(items, feat_names, level)
        y = np.array([it["label"] for it in meta])
        tech = np.array([bool(it.get("technical")) for it in meta])
        folds = grouped_folds(meta)
        best = None
        for C in (0.01, 0.03, 0.1, 0.3, 1.0):
            oof = cv_oof(X, y, folds, C, feat_names, enforce_signs)
            auc = roc_auc_score(y, oof)
            if best is None or auc > best[0] + 1e-4:
                best = (auc, C, oof)
        auc, C, oof = best
        p_raw = sig(oof)
        p_cal = platt_crossfit(oof, y, folds)
        res = {
            "n": int(len(y)), "n_ai": int(y.sum()), "C": C,
            "grouped_5fold_raw_lr": summarize(p_raw, y, tech),
            "grouped_5fold_platt_crossfit": summarize(p_cal, y, tech),
        }

        # Leave-one-generator-out
        logo = {}
        gens = sorted(set(it["generator"] for it in meta if it["label"] == 1))
        hfold = grouped_folds(meta, k=len(gens), seed=1)
        for gi, g in enumerate(gens):
            te = np.array([(it["generator"] == g) or (it["label"] == 0 and hfold[j] == gi) for j, it in enumerate(meta)])
            tr = np.array([(it["generator"] != g) and not (it["label"] == 0 and hfold[j] == gi) for j, it in enumerate(meta)])
            s, w, b = fit_lr(X[tr], y[tr], C, feat_names, enforce_signs)
            pp = sig(s.transform(X[te]) @ w + b)
            logo[g] = {
                "roc_auc": round(float(roc_auc_score(y[te], pp)), 4),
                "fpr_human@0.5": round(float(np.mean(pp[y[te] == 0] >= 0.5)), 4),
                "tpr_ai@0.5": round(float(np.mean(pp[y[te] == 1] >= 0.5)), 4),
            }
        res["leave_one_generator_out"] = logo

        # Leave-one-model-family-out (Claude vs Gemini!)
        fams = sorted(set(it["family"] for it in meta if it["label"] == 1))
        if len(fams) >= 2:
            lofo = {}
            ffold = grouped_folds(meta, k=len(fams), seed=2)
            for fi, fam in enumerate(fams):
                te = np.array([(it["family"] == fam) or (it["label"] == 0 and ffold[j] == fi) for j, it in enumerate(meta)])
                tr = np.array([(it["family"] != fam) and not (it["label"] == 0 and ffold[j] == fi) for j, it in enumerate(meta)])
                s, w, b = fit_lr(X[tr], y[tr], C, feat_names, enforce_signs)
                pp = sig(s.transform(X[te]) @ w + b)
                lofo[fam] = {
                    "roc_auc": round(float(roc_auc_score(y[te], pp)), 4),
                    "fpr_human@0.5": round(float(np.mean(pp[y[te] == 0] >= 0.5)), 4),
                    "tpr_ai@0.5": round(float(np.mean(pp[y[te] == 1] >= 0.5)), 4),
                }
            res["leave_one_family_out"] = lofo

        res["tpr_by_ai_genre@0.5"] = {
            g: round(float(np.mean(p_cal[(y == 1) & np.array([it.get("genre") == g for it in meta])] >= 0.5)), 3)
            for g in sorted(set(it.get("genre") for it in meta if it["label"] == 1))
        }
        res["fpr_by_human_source@0.5"] = {
            s_: round(float(np.mean(p_cal[(y == 0) & np.array([it["source"] == s_ for it in meta])] >= 0.5)), 3)
            for s_ in sorted(set(it["source"] for it in meta if it["label"] == 0))
        }

        # Strict low-FPR flagging threshold (<= 5% OOF human FPR)
        hum = p_cal[y == 0]
        thr_5 = float(max(0.65, np.quantile(hum, 0.95)))
        if level == "para":
            out_model["flag_threshold_para"] = round(thr_5, 3)
            res["flag_threshold"] = round(thr_5, 3)
            res["flag_threshold_fpr"] = round(float(np.mean(hum >= thr_5)), 4)
            res["flag_threshold_tpr"] = round(float(np.mean(p_cal[y == 1] >= thr_5)), 4)
        else:
            out_model["flag_threshold_doc"] = round(thr_5, 3)

        # Final fit + Platt calibration folded cleanly into weights
        s, w, b = fit_lr(X, y, C, feat_names, enforce_signs)
        pl = LogisticRegression(C=1e4, class_weight="balanced").fit(oof[:, None], y)
        a_pl, b_pl = float(pl.coef_[0][0]), float(pl.intercept_[0])
        coef = (w * a_pl).tolist()
        intercept = float(b * a_pl + b_pl)

        boots = []
        for _ in range(50):
            i1 = RNG.choice(np.where(y == 1)[0], (y == 1).sum(), replace=True)
            i0 = RNG.choice(np.where(y == 0)[0], (y == 0).sum(), replace=True)
            ii = np.concatenate([i1, i0])
            _, wb, bb = fit_lr(X[ii], y[ii], C, feat_names, enforce_signs)
            boots.append({"coef": [round(float(c) * a_pl, 5) for c in wb], "intercept": round(float(bb * a_pl + b_pl), 5)})

        out_model["models"][level] = {
            "features": feat_names,
            "mean": [round(float(v), 6) for v in s.mu],
            "std": [round(float(v), 6) for v in s.sd],
            "z_clip": 4.0,
            "coef": [round(c, 5) for c in coef],
            "intercept": round(intercept, 5),
            "C": C,
            "platt": {"a": round(a_pl, 5), "b": round(b_pl, 5)},
            "bootstrap": boots,
            "trained_on": {"n": int(len(y)), "n_ai": int(y.sum())},
        }
        Xh = X[y == 0]
        out_model["human_reference"][level] = {
            n: [round(float(np.nanquantile(Xh[:, j], 0.1)), 3), round(float(np.nanquantile(Xh[:, j], 0.9)), 3)]
            for j, n in enumerate(feat_names) if not np.all(np.isnan(Xh[:, j]))
        }
        res["top_weights"] = sorted([(n, round(c, 3)) for n, c in zip(feat_names, coef)], key=lambda x: -abs(x[1]))

        # Held-out human evaluation (NEVER seen in training!)
        if human_ho:
            Xo, mo = build_matrix(human_ho, feat_names, level)
            po = sig(s.transform(Xo) @ np.array(coef) + intercept)
            ft = out_model.get("flag_threshold_para" if level == "para" else "flag_threshold_doc", 0.65)
            res["heldout_human"] = {
                "n": int(len(po)),
                "mean_prob": round(float(po.mean()), 4),
                "fpr@0.50": round(float(np.mean(po >= 0.50)), 4),
                "fpr@0.65": round(float(np.mean(po >= 0.65)), 4),
                "fpr@flag_threshold": round(float(np.mean(po >= ft)), 4),
                "flag_threshold": ft,
                "fpr_by_source@0.50": {
                    s_: round(float(np.mean(po[np.array([it["source"] == s_ for it in mo])] >= 0.50)), 3)
                    for s_ in sorted(set(it["source"] for it in mo))
                },
                "fpr_by_source@flag": {
                    s_: round(float(np.mean(po[np.array([it["source"] == s_ for it in mo])] >= ft)), 3)
                    for s_ in sorted(set(it["source"] for it in mo))
                },
            }
        report["after"][level] = res

    d = report["after"]["doc"]
    out_model["benchmark"] = {
        "description": (
            "Offline benchmark: %d human scientific/technical passages (scipy, statsmodels, networkx, sklearn, astropy "
            "scientific Notes; KOMA-Script LaTeX manuals; CPython stdlib) vs %d machine-styled passages from %d LLM "
            "families (%s), plus %d strictly held-out OOD human passages (RDKit Book, KOMA PDF guide, BSD man pages, NLTK doctests)."
            % (len(human_tr), len(ai), len(report["corpus"]["ai_families"]), ", ".join(report["corpus"]["ai_families"]), len(human_ho))
        ),
        "doc_roc_auc": d["grouped_5fold_platt_crossfit"]["roc_auc"],
        "doc_fpr_human@0.5": d["grouped_5fold_platt_crossfit"]["fpr_all_human"],
        "doc_fpr_technical_human@0.5": d["grouped_5fold_platt_crossfit"].get("fpr_technical_human"),
        "doc_tpr_ai@0.5": d["grouped_5fold_platt_crossfit"]["tpr_ai"],
        "doc_ece_class_balanced": d["grouped_5fold_platt_crossfit"]["ece_class_balanced"],
        "doc_brier": d["grouped_5fold_platt_crossfit"]["brier"],
        "leave_one_generator_out_auc": {k: v["roc_auc"] for k, v in d["leave_one_generator_out"].items()},
        "leave_one_family_out_auc": {k: v["roc_auc"] for k, v in d.get("leave_one_family_out", {}).items()},
        "heldout_human_doc_fpr@0.5": (d.get("heldout_human") or {}).get("fpr@0.50"),
        "heldout_human_doc_fpr@flag": (d.get("heldout_human") or {}).get("fpr@flag_threshold"),
        "legacy_ai_risk_auc": report["before"]["legacy_ai_risk@0.45"]["roc_auc"],
        "legacy_para_weighted_auc": report["before"]["legacy_para_weighted@0.55"]["roc_auc"],
        "legacy_ai_risk_ece": report["before"]["legacy_ai_risk@0.45"]["ece_class_balanced"],
        "caveat": (
            "Offline self-generated benchmark across two LLM families vs pre-2022 scientific/technical human prose. "
            "Real-world accuracy will vary on lightly edited, paraphrased, mixed human/AI prose, and non-native academic writing. "
            "Not proof of misconduct; cannot reproduce proprietary Turnitin/GPTZero scores."
        ),
    }

    if ship_path:
        with open(ship_path, "w", encoding="utf-8") as fh:
            json.dump(out_model, fh, indent=1)
    rep_path = os.path.join(SCRATCH, "benchmark_report_%s.json" % tag)
    with open(rep_path, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=1)
    print(f"[{tag}] DONE in {time.time()-t0:.1f}s -> doc AUC={d['grouped_5fold_platt_crossfit']['roc_auc']:.4f} "
          f"ECE={d['grouped_5fold_platt_crossfit']['ece_class_balanced']:.4f} "
          f"FPR_tech={d['grouped_5fold_platt_crossfit']['fpr_technical_human']:.3f} "
          f"OOD_human_FPR@0.5={(d.get('heldout_human') or {}).get('fpr@0.50')} "
          f"OOD_human_FPR@flag={(d.get('heldout_human') or {}).get('fpr@flag_threshold')}")
    if d.get("leave_one_family_out"):
        print(f"  [{tag}] LOFO doc:", d["leave_one_family_out"])
    print(f"  [{tag}] OOD held-out doc:", d.get("heldout_human"))
    print(f"  [{tag}] top doc weights:", d["top_weights"][:10])
    return report, out_model


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "compare"
    if mode == "compare":
        evaluate_and_build(STRICT_INVARIANT_FEATS, "strict_invariant", enforce_signs=True)
        evaluate_and_build(MODEL_FEATS, "balanced_stylometric", enforce_signs=True)
    elif mode == "ship_balanced":
        evaluate_and_build(MODEL_FEATS, "balanced_stylometric", enforce_signs=True,
                           ship_path=os.path.join(SCRATCH, "ai_detector_model.json"))
    elif mode == "ship_invariant":
        evaluate_and_build(STRICT_INVARIANT_FEATS, "strict_invariant", enforce_signs=True,
                           ship_path=os.path.join(SCRATCH, "ai_detector_model.json"))
