# TeXPad AI-writing detector - offline benchmark

Corpus: **605 human** passages (cpython_stdlib, scipy_stack, sklearn_descr, texlive_doc; 252 technical) vs **136 machine-styled** passages (aigen-1, aigen-2, aigen-3).

## Before (legacy hand-tuned scores, no training)

| Score | ROC-AUC | FPR human | FPR technical human | TPR AI | ECE (balanced) | Brier |
|---|---|---|---|---|---|---|
| legacy_ai_risk@0.45 | 0.576 | 0.7% | 0.8% | 2.9% | 0.460 | 0.172 |
| legacy_ai_risk@0.22 | 0.576 | 1.5% | 2.4% | 2.9% | 0.460 | 0.172 |
| legacy_para_weighted@0.55 | 0.672 | 18.0% | 21.4% | 40.4% | 0.048 | 0.220 |
| legacy_consensus@0.50 | 0.815 | 1.0% | 0.8% | 6.6% | 0.199 | 0.142 |

## After (masked features + logistic regression, grouped 5-fold out-of-fold)

| Level | Variant | ROC-AUC | FPR human @0.5 | FPR technical human @0.5 | TPR AI @0.5 | TPR @1% FPR | ECE (balanced) | Brier |
|---|---|---|---|---|---|---|---|---|
| doc | grouped_5fold_raw_lr | 0.898 | 17.3% | 16.6% | 78.0% | 40.6% | 0.038 | 0.122 |
| doc | grouped_5fold_platt_crossfit | 0.890 | 18.7% | 16.6% | 79.7% | 41.5% | 0.034 | 0.130 |
| para | grouped_5fold_raw_lr | 0.854 | 19.9% | 18.9% | 77.2% | 28.5% | 0.051 | 0.149 |
| para | grouped_5fold_platt_crossfit | 0.849 | 21.4% | 19.6% | 77.2% | 28.0% | 0.045 | 0.152 |

Leave-one-generator-out (doc): {"aigen-1": {"roc_auc": 0.9233, "fpr_human@0.5": 0.1973, "tpr_ai@0.5": 0.8409}, "aigen-2": {"roc_auc": 0.8837, "fpr_human@0.5": 0.1259, "tpr_ai@0.5": 0.7209}, "aigen-3": {"roc_auc": 0.8819, "fpr_human@0.5": 0.1528, "tpr_ai@0.5": 0.6944}}

TPR by AI genre (doc): {"docs": 0.368, "latex": 0.724, "review": 0.933, "thesis": 0.933}; FPR by human source: {"cpython_stdlib": 0.175, "scipy_stack": 0.194, "sklearn_descr": 0.0, "texlive_doc": 0.5}

Top weights (doc, + = AI-leaning): opener_entropy +1.24, tricolon_rate +0.95, sent_len_cv -0.63, lag1_step -0.52, emdash_rate +0.49, opener_class_hhi +0.40, len_band_frac -0.38, discourse_rate +0.38, llm_vocab_rate +0.33, cliche_rate +0.32, participial_tail_rate +0.21, punct_entropy -0.15, para_len_cv -0.01

Leave-one-generator-out (para): {"aigen-1": {"roc_auc": 0.866, "fpr_human@0.5": 0.2207, "tpr_ai@0.5": 0.7727}, "aigen-2": {"roc_auc": 0.8612, "fpr_human@0.5": 0.1637, "tpr_ai@0.5": 0.7429}, "aigen-3": {"roc_auc": 0.8242, "fpr_human@0.5": 0.1875, "tpr_ai@0.5": 0.6667}}

TPR by AI genre (para): {"docs": 0.467, "latex": 0.667, "review": 0.914, "thesis": 0.833}; FPR by human source: {"cpython_stdlib": 0.196, "scipy_stack": 0.221, "sklearn_descr": 0.333, "texlive_doc": 0.667}

Top weights (para, + = AI-leaning): opener_entropy +1.17, tricolon_rate +0.84, opener_class_hhi +0.56, emdash_rate +0.50, sent_len_cv -0.37, discourse_rate +0.30, llm_vocab_rate +0.28, participial_tail_rate +0.23, cliche_rate +0.18, punct_entropy -0.17, len_band_frac -0.13, lag1_step -0.10, para_len_cv +0.00

Paragraph flag threshold 0.744 -> OOF FPR 5.1%, TPR 49.2%.

Within-genre AUC (doc, human documentation vs machine-written documentation only): 0.655

Held-out human sources never seen in training (doc): {"n": 134, "mean_prob": 0.3795, "fpr@0.5": 0.3433, "fpr@flag_threshold": 0.3433, "flag_threshold": 0.5, "fpr_by_source@0.5": {"bsd_man_pages": 0.317, "koma_script_guide": 0.373, "nltk_doctests": 0.333}}

Within-genre AUC (para, human documentation vs machine-written documentation only): 0.659

Held-out human sources never seen in training (para): {"n": 210, "mean_prob": 0.3994, "fpr@0.5": 0.3238, "fpr@flag_threshold": 0.1143, "flag_threshold": 0.744, "fpr_by_source@0.5": {"bsd_man_pages": 0.234, "koma_script_guide": 0.411, "nltk_doctests": 0.346}}

Held-out human, legacy detector false-positive rates: {"n": 166, "legacy_ai_risk_fpr@0.45": 0.0241, "legacy_ai_risk_fpr@0.22": 0.0361, "legacy_para_weighted_fpr@0.55": 0.0904, "legacy_consensus_fpr@0.5": 0.0}

Feature set: core (13 features: sent_len_cv, lag1_step, len_band_frac, opener_entropy, opener_class_hhi, discourse_rate, llm_vocab_rate, cliche_rate, punct_entropy, emdash_rate, tricolon_rate, participial_tail_rate, para_len_cv)

Metrics: ROC-AUC = Mann-Whitney U/(n1 n0) (Hanley & McNeil, 1982); ECE = sum_b (n_b/N)|acc_b - conf_b| over 10 bins (Naeini et al., 2015; Guo et al., 2017); Brier = mean (p - y)^2 (Brier, 1950). Class-balanced ECE weights both classes equally (the model assumes a 50% prior).

**Caveats:** small self-generated benchmark; human side is documentation-heavy; machine side is one model family writing on request. Not proof of misconduct; cannot reproduce proprietary detector scores.
