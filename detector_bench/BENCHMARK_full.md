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
| doc | grouped_5fold_raw_lr | 0.997 | 1.6% | 1.4% | 97.6% | 96.8% | 0.021 | 0.017 |
| doc | grouped_5fold_platt_crossfit | 0.997 | 2.8% | 2.8% | 97.6% | 96.8% | 0.017 | 0.021 |
| para | grouped_5fold_raw_lr | 0.982 | 6.4% | 5.3% | 95.9% | 72.5% | 0.039 | 0.048 |
| para | grouped_5fold_platt_crossfit | 0.981 | 6.7% | 5.7% | 95.9% | 71.0% | 0.028 | 0.049 |

Leave-one-generator-out (doc): {"aigen-1": {"roc_auc": 0.9989, "fpr_human@0.5": 0.0204, "tpr_ai@0.5": 0.9773}, "aigen-2": {"roc_auc": 0.9922, "fpr_human@0.5": 0.028, "tpr_ai@0.5": 0.9767}, "aigen-3": {"roc_auc": 0.9884, "fpr_human@0.5": 0.0347, "tpr_ai@0.5": 0.9167}}

TPR by AI genre (doc): {"docs": 0.842, "latex": 1.0, "review": 1.0, "thesis": 1.0}; FPR by human source: {"cpython_stdlib": 0.027, "scipy_stack": 0.024, "sklearn_descr": 0.0, "texlive_doc": 0.5}

Top weights (doc, + = AI-leaning): mattr50 +2.21, modal_rate -2.09, adj_cosine -2.09, this_these_opener -1.96, avg_word_len +1.78, negation_rate -1.55, mean_sent_len +1.39, func_the +1.30, colon_semicolon_rate +1.29, contraction_rate -1.21, func_it -1.13, paren_rate -0.89, opener_entropy +0.88, func_and +0.81

Leave-one-generator-out (para): {"aigen-1": {"roc_auc": 0.975, "fpr_human@0.5": 0.0856, "tpr_ai@0.5": 0.9091}, "aigen-2": {"roc_auc": 0.9821, "fpr_human@0.5": 0.0664, "tpr_ai@0.5": 0.8857}, "aigen-3": {"roc_auc": 0.9643, "fpr_human@0.5": 0.0714, "tpr_ai@0.5": 0.8596}}

TPR by AI genre (para): {"docs": 0.767, "latex": 0.97, "review": 1.0, "thesis": 1.0}; FPR by human source: {"cpython_stdlib": 0.052, "scipy_stack": 0.07, "sklearn_descr": 0.333, "texlive_doc": 0.667}

Top weights (para, + = AI-leaning): mattr50 +1.28, avg_word_len +1.12, modal_rate -1.05, adj_cosine -0.92, this_these_opener -0.85, func_and +0.83, negation_rate -0.81, contraction_rate -0.80, mean_sent_len +0.71, func_it -0.66, opener_entropy +0.61, yules_k -0.55, colon_semicolon_rate +0.46, func_the +0.38

Paragraph flag threshold 0.600 -> OOF FPR 4.8%, TPR 94.3%.

Within-genre AUC (doc, human documentation vs machine-written documentation only): 0.982

Held-out human sources never seen in training (doc): {"n": 134, "mean_prob": 0.0818, "fpr@0.5": 0.0373, "fpr@flag_threshold": 0.0373, "flag_threshold": 0.5, "fpr_by_source@0.5": {"bsd_man_pages": 0.033, "koma_script_guide": 0.017, "nltk_doctests": 0.133}}

Within-genre AUC (para, human documentation vs machine-written documentation only): 0.927

Held-out human sources never seen in training (para): {"n": 210, "mean_prob": 0.1175, "fpr@0.5": 0.081, "fpr@flag_threshold": 0.0714, "flag_threshold": 0.6, "fpr_by_source@0.5": {"bsd_man_pages": 0.074, "koma_script_guide": 0.089, "nltk_doctests": 0.077}}

Held-out human, legacy detector false-positive rates: {"n": 166, "legacy_ai_risk_fpr@0.45": 0.0241, "legacy_ai_risk_fpr@0.22": 0.0361, "legacy_para_weighted_fpr@0.55": 0.0904, "legacy_consensus_fpr@0.5": 0.0}

Feature set: full (32 features: sent_len_cv, lag1_step, len_band_frac, mean_sent_len, opener_entropy, opener_class_hhi, discourse_rate, llm_vocab_rate, cliche_rate, mattr50, yules_k, punct_entropy, comma_rate, paren_rate, colon_semicolon_rate, emdash_rate, tricolon_rate, participial_tail_rate, para_len_cv, avg_word_len, long_word_frac, adj_cosine, func_the, func_of, func_and, func_which, func_it, this_these_opener, pron12_rate, modal_rate, negation_rate, contraction_rate)

Metrics: ROC-AUC = Mann-Whitney U/(n1 n0) (Hanley & McNeil, 1982); ECE = sum_b (n_b/N)|acc_b - conf_b| over 10 bins (Naeini et al., 2015; Guo et al., 2017); Brier = mean (p - y)^2 (Brier, 1950). Class-balanced ECE weights both classes equally (the model assumes a 50% prior).

**Caveats:** small self-generated benchmark; human side is documentation-heavy; machine side is one model family writing on request. Not proof of misconduct; cannot reproduce proprietary detector scores.
