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
| doc | grouped_5fold_raw_lr | 0.989 | 4.8% | 4.1% | 92.7% | 79.7% | 0.022 | 0.039 |
| doc | grouped_5fold_platt_crossfit | 0.988 | 6.0% | 5.5% | 93.5% | 80.5% | 0.015 | 0.043 |
| para | grouped_5fold_raw_lr | 0.968 | 7.7% | 5.7% | 89.1% | 66.3% | 0.066 | 0.069 |
| para | grouped_5fold_platt_crossfit | 0.967 | 8.9% | 6.8% | 90.2% | 64.8% | 0.024 | 0.068 |

Leave-one-generator-out (doc): {"aigen-1": {"roc_auc": 0.993, "fpr_human@0.5": 0.034, "tpr_ai@0.5": 0.9318}, "aigen-2": {"roc_auc": 0.9829, "fpr_human@0.5": 0.049, "tpr_ai@0.5": 0.9302}, "aigen-3": {"roc_auc": 0.9799, "fpr_human@0.5": 0.0625, "tpr_ai@0.5": 0.9444}}

TPR by AI genre (doc): {"docs": 0.842, "latex": 0.828, "review": 1.0, "thesis": 1.0}; FPR by human source: {"cpython_stdlib": 0.027, "scipy_stack": 0.085, "sklearn_descr": 0.0, "texlive_doc": 0.0}

Top weights (doc, + = AI-leaning): avg_word_len +2.15, adj_cosine -2.00, mattr50 +1.55, mean_sent_len +1.49, func_the +1.09, func_and +0.93, opener_entropy +0.93, comma_rate +0.73, llm_vocab_rate +0.69, lag1_step -0.62, colon_semicolon_rate +0.54, emdash_rate +0.39, yules_k -0.33, sent_len_cv -0.29

Leave-one-generator-out (para): {"aigen-1": {"roc_auc": 0.9644, "fpr_human@0.5": 0.0766, "tpr_ai@0.5": 0.8636}, "aigen-2": {"roc_auc": 0.9588, "fpr_human@0.5": 0.0885, "tpr_ai@0.5": 0.8429}, "aigen-3": {"roc_auc": 0.9619, "fpr_human@0.5": 0.0759, "tpr_ai@0.5": 0.8947}}

TPR by AI genre (para): {"docs": 0.7, "latex": 0.788, "review": 0.948, "thesis": 1.0}; FPR by human source: {"cpython_stdlib": 0.072, "scipy_stack": 0.099, "sklearn_descr": 0.333, "texlive_doc": 0.0}

Top weights (para, + = AI-leaning): avg_word_len +1.35, mattr50 +1.10, func_and +0.83, mean_sent_len +0.76, adj_cosine -0.74, opener_entropy +0.62, long_word_frac +0.49, yules_k -0.43, opener_class_hhi +0.35, tricolon_rate +0.31, func_the +0.29, colon_semicolon_rate +0.28, discourse_rate +0.26, comma_rate +0.25

Paragraph flag threshold 0.682 -> OOF FPR 5.1%, TPR 83.9%.

Within-genre AUC (doc, human documentation vs machine-written documentation only): 0.966

Held-out human sources never seen in training (doc): {"n": 134, "mean_prob": 0.1194, "fpr@0.5": 0.0821, "fpr@flag_threshold": 0.0821, "flag_threshold": 0.5, "fpr_by_source@0.5": {"bsd_man_pages": 0.05, "koma_script_guide": 0.119, "nltk_doctests": 0.067}}

Within-genre AUC (para, human documentation vs machine-written documentation only): 0.897

Held-out human sources never seen in training (para): {"n": 210, "mean_prob": 0.146, "fpr@0.5": 0.0857, "fpr@flag_threshold": 0.0333, "flag_threshold": 0.682, "fpr_by_source@0.5": {"bsd_man_pages": 0.085, "koma_script_guide": 0.1, "nltk_doctests": 0.038}}

Held-out human, legacy detector false-positive rates: {"n": 166, "legacy_ai_risk_fpr@0.45": 0.0241, "legacy_ai_risk_fpr@0.22": 0.0361, "legacy_para_weighted_fpr@0.55": 0.0904, "legacy_consensus_fpr@0.5": 0.0}

Feature set: robust (25 features: sent_len_cv, lag1_step, len_band_frac, mean_sent_len, opener_entropy, opener_class_hhi, discourse_rate, llm_vocab_rate, cliche_rate, mattr50, yules_k, punct_entropy, comma_rate, colon_semicolon_rate, emdash_rate, tricolon_rate, participial_tail_rate, para_len_cv, avg_word_len, long_word_frac, adj_cosine, func_the, func_of, func_and, func_which)

Metrics: ROC-AUC = Mann-Whitney U/(n1 n0) (Hanley & McNeil, 1982); ECE = sum_b (n_b/N)|acc_b - conf_b| over 10 bins (Naeini et al., 2015; Guo et al., 2017); Brier = mean (p - y)^2 (Brier, 1950). Class-balanced ECE weights both classes equally (the model assumes a 50% prior).

**Caveats:** small self-generated benchmark; human side is documentation-heavy; machine side is one model family writing on request. Not proof of misconduct; cannot reproduce proprietary detector scores.
