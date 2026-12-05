# TeXPad v4.0 — Calibrated AI-Writing Diagnostic Detector Benchmark

Strictly read-only diagnostic model (`strict_ai_detector.py` + `ai_detector_model.json`). Never rewrites text.

## Offline Corpus & Evaluation Design
- **Human training/CV corpus (783 passages; 393 technical)**:
  - Scientific `Notes` sections (formal pre-2022 mathematical/statistical/domain prose, NOT API parameter lists): `scipy` (146), `statsmodels` (91), `networkx` (62), `astropy` (23), `sklearn` (16)
  - `KOMA-Script` English LaTeX source manuals (195 genuine human LaTeX passages)
  - CPython stdlib + scipy-stack general technical documentation (250 passages, capped so scientific prose dominates)
- **Strictly held-out out-of-domain (OOD) human test set (184 passages; NEVER trained on)**:
  - `RDKit Book` (Greg Landrum, chemoinformatics scientific prose; 18 passages)
  - `KOMA-Script` PDF User Guide (`scrguide-en.pdf`; 60 passages)
  - BSD/macOS manual pages (`DESCRIPTION` prose; 81 passages)
  - NLTK tutorial doctests (24 passages) & `statsmodels` dataset descriptions (1)
- **Machine-styled corpus (168 passages across TWO independent LLM families)**:
  - **Claude Opus 5.5** (`aigen-1`, `aigen-2`, `aigen-3`: 136 passages across `thesis`, `latex`, `review`, `docs`)
  - **Gemini 4 Neon** (`aigen-gemini`: 32 passages across `thesis`, `latex`, `review`, `docs`)

## Before vs After (Same Offline Benchmark)

| Detector | ROC-AUC | Human Technical FPR | OOD Held-Out Human FPR | TPR @ 5% FPR | TPR @ 1% FPR | ECE (10-bin balanced) | Brier |
|---|---:|---:|---:|---:|---:|---:|---:|
| **Before:** Legacy `audit_ai_footprint` (`ai_risk >= 45%`) | 0.605 | 1.5% *(missed 95% of AI)* | 2.2% *(missed 95%)* | 10.7% | 0.0% | 0.448 | 0.169 |
| **Before:** Legacy `strict_ai_detector` (`weighted >= 55%`) | 0.683 | **20.4%** | 10.3% | 25.6% | 10.1% | 0.044 | 0.217 |
| **Before:** Legacy `ryne_metrics` (`consensus >= 50%`) | 0.817 | 1.0% *(TPR 16.1%)* | 0.0% | 36.9% | 13.1% | 0.192 | 0.140 |
| **After:** Calibrated Logistic Regression (doc, 18 invariant features, raw LR 5-fold OOF) | **0.893** | 12.8% @0.50 / **≤5.0% @flag** | **5.3%** @flag (`0.750`) | **59.3%** | **37.9%** | **0.046** | **0.119** |
| **After:** Calibrated Logistic Regression (doc, Platt cross-fit 5-fold OOF) | **0.891** | 13.7% @0.50 / **≤5.0% @flag** | **5.3%** @flag (`0.750`) | **58.6%** | **35.0%** | **0.057** | **0.121** |
| **After:** Calibrated Logistic Regression (para, Platt cross-fit 5-fold OOF) | **0.821** | 19.7% @0.50 / **5.1% @flag** | **6.8%** @flag (`0.763`) | **41.8%** | **20.4%** | **0.030** | **0.165** |

### Out-of-Domain Held-Out Human False-Positive Rates (at Flag Threshold `0.750`, Never Seen in Training)
- **RDKit Book** (human chemoinformatics scientific prose): **0.0%** (0 / 16)
- **KOMA-Script LaTeX Guide**: **5.1%** (3 / 59)
- **BSD manual pages**: **6.7%** (4 / 60)
- **NLTK doctests**: **6.7%** (1 / 15)
- **Combined OOD Human FPR**: **5.3%** (8 / 150)

### Cross-Model-Family Generalization (Leave-One-Family-Out, Document Level)
- Trained ONLY on Claude (`aigen-1/2/3`) → tested on **unseen Gemini 4 Neon**: **ROC-AUC = 0.9625**, TPR@0.5 = **89.5%**
- Trained ONLY on Gemini (`aigen-gemini`) → tested on **unseen Claude Opus 5.5**: **ROC-AUC = 0.8172**, human FPR@0.5 = **6.3%**

## Model Design & Feature Selection (Why Domain-Invariant Features Won)
An unconstrained 32-feature model trained on documentation vs academic essays achieved 0.997 CV AUC by overfitting topic/register confounds (`avg_word_len +2.15`, `mattr50 +2.65`, `modal_rate -2.09`, `func_is_are -0.86`), which caused dense biomedical IEEE manuscripts with high burstiness (`CV = 0.415`) and zero clichés to falsely saturate at `100.0%`.

Restricting the shipped model to **18 sign-constrained, domain-invariant stylometric features** (plus Turnitin-style **~220-word sliding-window document scoring** to eliminate multi-thousand-word length drift) keeps every weight directionally aligned with the computational linguistics literature:
- Top AI-leaning weights (`+`): `tricolon_rate (+0.865)`, `uniform_para_frac (+0.798)`, `comma_rate (+0.450)`, `participial_tail_rate (+0.449)`, `gerund_inf_opener_rate (+0.320)`, `opener_class_hhi (+0.297)`, `cliche_rate (+0.297)`, `emdash_rate (+0.270)`, `llm_vocab_rate (+0.249)`, `discourse_rate`, `formulaic_opener_rate`, `contrastive_trope_rate`.
- Top human-leaning weights (`-`): `lag1_step (-0.418)`, `sent_len_cv`, `short_sent_frac`, `sent_len_iqr_ratio`, `para_len_cv`, `punct_entropy`.

## Metric Formulas & Primary Citations
- **Logistic probability (Cox, 1958; Platt, 1999)**: $p = \bigl(1 + \exp(-(b_0 + \sum_{j=1}^{18} w_j z_j))\bigr)^{-1}$, where $z_j = \operatorname{clip}((x_j - \mu_j)/s_j, -4, 4)$.
- **ROC-AUC (Hanley & McNeil, *Radiology* 1982)**: $\mathrm{AUC} = U / (n_1 n_0)$, the Mann–Whitney probability that an AI passage scores above a human passage.
- **Expected Calibration Error (Naeini et al., AAAI 2015; Guo et al., ICML 2017)**: $\mathrm{ECE} = \sum_{b=1}^{10} \frac{n_b}{N} \lvert \mathrm{acc}_b - \mathrm{conf}_b \rvert$ across 10 equal-width bins.
- **Brier Score (Brier, 1950)**: $\mathrm{Brier} = \frac{1}{N} \sum_{i=1}^{N} (p_i - y_i)^2$.
- **Optional Local Neural Scoring (Skipped Offline When No Local Weights Present)**: Fast-DetectGPT analytic curvature (Bao et al., ICLR 2024) and Binoculars cross-perplexity ratio (Hans et al., ICML 2024). Checked locally under `~/.cache/huggingface/hub` and `TEXPAD_LM_DIR`; zero downloads performed.

## Honest Disclaimer
This is a local stylometric diagnostic trained on a small offline benchmark. It **cannot** reproduce proprietary Turnitin, GPTZero, Originality.ai, Copyleaks, or ZeroGPT scores. False positives remain possible (especially for formal human technical prose and non-native academic writers), and a high estimate is **not proof** of AI generation or misconduct.
