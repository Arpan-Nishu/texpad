#!/usr/bin/env python3
"""TeXPad v4.0 Ultra-Robust Scientific Publishing, Typesetting & Presentation Standards Knowledge Base.

Central machine-readable training constitution powering:
  1. TeXPad 26-Gate Manuscript, Thesis, IEEE, Shodhganga & e-ShodhSindhu Auditor (`academic_engine.py`)
  2. TeXPad 12-Dimension Scientific PowerPoint (.pptx) & Beamer Grader + Visual QA (`audit_pptx_deck`, `render_pptx_visual_qa`)
  3. TeXPad Built-In AI Writing & LaTeX Assistant (`static/js/chat.js`, `/api/standards`)
  4. MCP Tool `texpad_get_standards` & `texpad_audit_pptx` (`mcp_server.py`)

Compatible with Python 3.9+ standard library (zero third-party dependencies).
"""

import os

TEXPAD_STANDARDS_VERSION = "4.3.0"

ROYAL_ACADEMIC_PALETTE = {
    "navy": "#1B365D",
    "sapphire_ink": "#183153",
    "slate": "#3B557A",
    "cobalt": "#1D4EB0",
    "crimson": "#8A2438",
    "emerald": "#0D7468",
    "gold": "#B87C18",
    "tint_ice": "#F2F6FC",
    "tint_mint": "#ECF7F5",
    "tint_rose": "#FCF1F3",
    "tint_gold": "#FDF7EB",
    "hairline": "#D2DFEE",
    "forbidden_pure_black": "#000000",
}

MANUSCRIPT_STANDARDS = {
    "body_font_family": "Times New Roman (NewTX / Nimbus Roman / TeX Gyre Termes)",
    "body_font_pt": 14.0,
    "line_spacing_ratio": 2.0,
    "minimum_font_floor_pt": 12.0,
    "poster_minimum_font_floor_pt": 24.0,
    "proportional_math_scripts": "DeclareMathSizes{14}{14}{10}{8} (never oversized unit superscripts)",
    "table_grid_standard": (
        "Proper IEEE / Research All-Borders Grid: full vertical rules (|...|) and horizontal rules "
        "(\\hline with \\hline\\hline header separator), 0.6pt rule width in Royal Oxford Navy (#1B365D), "
        "generous cell padding, zero \\resizebox/\\scalebox compression."
    ),
    "figure_standard": (
        "Large, un-squeezed natural aspect ratio (never height < 0.45\\textheight for data plots), "
        ">= 12.0 pt post-scale axis/legend labels, generous vertical spacing, mandatory visual "
        "representation of research architecture, work done, and benchmarks across manuscripts/reports/posters, "
        "and a complete standalone self-explanatory figure explanation directly below every figure covering all "
        "panels, axes, reference lines, and engineering conclusions."
    ),
    "formula_standard": [
        "Exact closed-form mathematical formula (never vague prose or unstated equations).",
        "Complete plain-English symbol definitions ('where ... denotes ...') immediately alongside.",
        "Concrete worked numerical example or clear operational interpretation.",
        "Authoritative primary literature citation (\\cite{...} in LaTeX; Author (Year), Venue on slides).",
    ],
    "abbreviation_standard": (
        "Strict zero unexplained abbreviations: expand EVERY acronym in full on first use in manuscripts "
        "and include it in the sorted List of Abbreviations; on slides, EVERY individual slide must be "
        "standalone self-explanatory with zero unexplained acronyms."
    ),
    "sentence_length_max_words": 34,
    "ugc_2018_similarity_max_pct": 10.0,
    "ugc_2018_consecutive_word_rule": 14,
    "ai_footprint_max_risk_pct": 22.0,
    "pure_computational_classes": ["[A] Public Archival", "[C] Deterministic Physics/FEA/CFD", "[S] Seeded Simulation"],
    "dual_corresponding_authors": {
        "author_1": "Arpan Nishu^{1,†} — Department of Biosciences and Bioengineering, IIT Guwahati (n.arpan@iitg.ac.in)",
        "author_2": "Nanda Kishore^{2,‡} — Department of Chemical Engineering, IIT Guwahati (nkishore@iitg.ac.in)",
    },
}

PRESENTATION_STANDARDS = {
    "methodology": [
        "Michael Alley Assertion-Evidence (AE) Framework (Penn State): Every content slide headline is a "
        "full-sentence declarative scientific takeaway (20–22 pt bold, 1–2 lines max) containing an active "
        "claim. Reading headlines sequentially narrates the entire thesis story logically.",
        "Nature / Science Visual Communication & Whitespace Standard: One slide = one focal scientific idea "
        "+ one large un-squished hero visual or clean 2-band equation. Maintain 30–40% open whitespace on "
        "a clean pure-white editorial canvas. Ban walls of bullets; replace paragraphs with 2–3 scannable "
        "KPI Callout Tiles (big metric + 1 crisp sentence).",
        "NotebookLM Visual Synthesis & Presenter Scripting: Keep the slide canvas simple, visual, and "
        "5-second scannable; store deep oral explanations and defense rehearsal scripts inside Speaker Notes.",
    ],
    "typography": {
        "font_family": "Times New Roman (100% of runs, tables, equations, footers, speaker notes)",
        "strict_minimum_pt": 12.0,
        "recommended_hierarchy_pt": {
            "cover_title": "28–32 pt bold",
            "assertion_headline": "20–22 pt bold (1–2 lines max)",
            "kpi_metric_value": "20–24 pt bold",
            "equation_canvas": "17–19 pt bold",
            "card_heading": "14.5–16 pt bold",
            "body_callout_and_table": "13.5–15 pt regular",
            "kicker_and_source_footer": "12.5 pt (1 single line, never wrapping)",
        },
    },
    "hard_quality_gates": [
        "1. Strict >= 12.0 pt minimum font floor across every shape run and table cell (0 None font sizes).",
        "2. Strictly ZERO #000000 pure black anywhere in OOXML (Royal Academic Palette #1B365D / #183153).",
        "3. Zero out-of-bounds shapes outside 16:9 canvas (13.333 in x 7.500 in).",
        "4. Zero text-box vertical overflow or wrapped text spilling behind adjacent shapes/footers.",
        "5. Zero overlapping/colliding text-box bounding boxes.",
        "6. Zero unexplained abbreviations on ANY individual slide (100% standalone slides).",
        "7. Zero SI-unit casing corruption (never uppercase 'μm' -> 'ΜM' or 'mm' -> 'MM').",
        "8. Assertion-Evidence headline discipline (declarative full-sentence takeaways, not 2-word topic labels).",
        "9. Nature-grade anti-bullet-wall discipline (generous whitespace, one hero visual per slide).",
        "10. Formula slides include closed-form equation + symbol definitions + worked calculation + primary citation.",
        "11. Complete NotebookLM-style Speaker Notes on every slide.",
        "12. Mandatory Headless LibreOffice -> PDF -> PyMuPDF PNG visual inspection before final sign-off.",
        "13. Supervisor Mandate: 3-Pillar Arthritis + AI/ML Scope (device, patient-data software, drug pipeline) & Disease Axes.",
        "14. Supervisor Mandate: Formal AI vs. ML Differentiation (ML ⊂ AI), General + Work-Specific Integration & Per-Tool Merits/Limits.",
        "15. Supervisor Mandate: Structured Online AI Courses & Dedicated ML Courses Competency Ledger.",
        "16. Supervisor Mandate: Auditable Data Sourcing, Offline AES-256/SHA-256 Safety, Unknowing/Knowing Anti-Misuse & 4-Axis Segregation.",
        "17. Anbeeld WRITING.md + blader/humanizer Slide Prose Craft (zero LLM clichés or staged hooks across slides and notes).",
        "18. Institutional Attribution (Arpan Nishu & Prof. Nanda Kishore, IIT Guwahati) & Complete Defense Coaching Integrity.",
        "19. Mandatory Visual Representation of Work Done (>= 50% visual body slides, >= 1 content figure/diagram, <= 3 consecutive non-visual slides, native progress/bar/timeline visuals on status and plan slides).",
    ],
    "six_visual_archetypes": [
        "Archetype A — Clean Editorial Hero Title Slide (left Navy/Gold accent bar, crest, 3-col metadata, 4 KPI anchors)",
        "Archetype B — 4-Stage Horizontal Visual Story / Chevron Flow + Core Research Question banner",
        "Archetype C — 3-Pillar / 4-Panel Visual Regime Gallery (side-by-side schematics with concise labels)",
        "Archetype D — Hero Visual + 3 Scannable KPI Callout Tiles (55–62% visual left, 35–42% KPI tiles right)",
        "Archetype E — Clean 2-Band Formula Showcase (centered 18pt equation + plain-English symbols + worked calculation + citation)",
        "Archetype F — Minimalist Zebra-Striped Comparison Matrix + Crimson Gap/Takeaway callout strip",
        "Archetype G — Visual Work-Done Progress Bars & Quantitative Benchmark Bar Charts with Threshold Reference Lines",
    ],
}

GATE_CATALOG_26 = [
    (1, "compile_errors", "LaTeX Compilation Cleanliness (0 fatal errors)"),
    (2, "undef_refs_cites", "Citations & Cross-References Resolved (0 '??')"),
    (3, "multiply_labels", "Unique \\label Identifiers (0 duplicate labels)"),
    (4, "margin_overflow", "Margin, Column & Slide Frame Overflow Check (hbox <= 5pt, vbox <= 4pt)"),
    (5, "caption_label_order", "Float \\caption Before \\label Ordering"),
    (6, "figure_assets", "Figure Asset Files Present on Disk"),
    (7, "float_callout", "Every Figure & Table Referenced in Text"),
    (8, "abstract_length", "Abstract Word Count & Single-Paragraph Structure Compliance"),
    (9, "bib_hygiene", "Bibliography & Citation Integrity (0 missing/duplicate/unescaped '&')"),
    (10, "sentence_line_limit", "Strict <= 2–3 Printed Line Sentence Length (<= 34 words)"),
    (11, "symbol_justification", "Self-Explanatory Mathematical Formulas (Symbols + Context Citations)"),
    (12, "abbreviation_first_use", "Universal First-Use Abbreviation Expansion & List of Abbreviations"),
    (13, "table_figure_professionalism", "Un-Squeezed Full-Scale Figures & Zero-Compression Tables (0 resizebox)"),
    (14, "shodhganga_ugc_level0", "Shodhganga UGC 2018 Level-0 (<= 10% & 14-Word Rule)"),
    (15, "full_size_math_sober_justified", "Royal Academic Palette & Full-Size >= 12pt Formulas"),
    (16, "shodhsindhu_and_order_integrity", "e-ShodhSindhu Reference Completeness & Sequential Float Order"),
    (17, "ai_footprint", "Turnitin-Grade Low AI Footprint & Natural Burstiness"),
    (18, "originality", "Turnitin-Grade Originality & Low Shingle Overlap"),
    (19, "pdf_postscale_font_palette", "Compiled PDF Post-Scale Font Floor (>= 12.0pt) & Ink Palette"),
    (20, "zero_black_latex_palette", "Zero Pure-Black LaTeX/TikZ Commands & Royal Academic Palette Lock"),
    (21, "pure_computational_scope", "100% Pure Computational Scope ([A]/[C]/[S] · Zero Non-Computational Drift)"),
    (22, "author_and_chronology_consistency", "Dual Corresponding-Author Rule (1,† & 2,‡), Unified SoAS Template & Governance"),
    (23, "tnr14_double_spacing_audit", "Compiled PDF 14pt Times New Roman Body & 2.0x Double Line Spacing Audit"),
    (24, "pdf_edge_clipping_guard", "Compiled PDF Zero Page-Edge Text Clipping & Margin Integrity"),
    (25, "figure_below_explanation_audit", "Un-Squeezed Figures with Complete Standalone Below-Figure Explanations"),
    (26, "all_borders_table_and_units", "All-Borders Table Grid Integrity & Proportional Unit Superscripts"),
    (27, "writing_md_prose_craft", "Anbeeld WRITING.md Prose Craft (Concrete Anchors, Zero Staged Hooks & Meaning Preservation)"),
    (28, "headings_captions_abstract_layout", "Page-2 Abstract, Bold Headings/Subheadings, 'TABLE No:' Colon Captions & Float Citations"),
    (29, "humanizer_26_pattern_audit", "blader/humanizer 26-Pattern AI-Writing Tell & Anti-Puffery Hygiene (0 Strong Tells)"),
    (30, "ra_three_pillar_scope", "Supervisor Mandate I: Three-Pillar Arthritis + AI/ML Scope (Device, Patient-Data Software & Drug Pipeline)"),
    (31, "ra_disease_background_axes", "Supervisor Mandate II: Four-Axis RA Disease Background (Burden, Pathogenesis, Systemic Axes & Remission Gaps)"),
    (32, "aiml_purpose_and_tool_selection", "Supervisor Mandate III: Explicit AI/ML Purpose ('What For') & Algorithm/Tool Selection Rationale"),
    (33, "per_tool_math_merits_limitations", "Supervisor Mandate IV: Per-Tool Closed-Form Mathematical Steps, Operational Merits & Explicit Limitations"),
    (34, "online_ai_and_ml_courses", "Supervisor Mandate V: Structured Online AI Courses & Dedicated ML Courses Competency Ledger"),
    (35, "ai_vs_ml_differentiation_and_integration", "Supervisor Mandate VI: Formal AI vs. ML Differentiation (ML ⊂ AI) & General + Work-Specific Integration"),
    (36, "data_sourcing_and_cryptographic_safety", "Supervisor Mandate VII: Auditable Data Sourcing ('How to Get Data') & Offline AES-256/SHA-256 Data Safety"),
    (37, "prevent_unknowing_and_knowing_misuse", "Supervisor Mandate VIII: Safeguards Against Both Unknowing (Inadvertent) & Knowing (Deliberate) Data Misuse"),
    (38, "four_axis_data_segregation_and_integrity", "Supervisor Mandate IX & Editing Integrity: Four-Axis Data Segregation & Zero Placeholder/Homoglyph Lock"),
    (39, "dual_corresponding_authors_iitg", "Dual-Corresponding-Author Lock (Arpan Nishu & Prof. Nanda Kishore, IIT Guwahati)"),
    (40, "anbeeld_cadence_and_emdash_hygiene", "Anbeeld WRITING.md Anti-Cadence, Zero Meta-Announcement Openers & Em-Dash Hygiene"),
    (41, "si_unit_casing_and_typography", "International System of Units (SI) Exact Casing & Upright Unit Typography"),
    (42, "compiled_pdf_root_output_sync", "Compiled PDF Freshness & Root/Output MD5 Byte-Parity Lock"),
    (43, "vvi_defense_qa_dossier", "Mandatory VVI Viva & Peer-Review Defense Q&A Dossier (VVI_Defense_QA.md)"),
    (44, "zero_nonworthy_and_redundancy", "Zero Non-Worthy Content & Zero Duplicate Section/Heading Redundancy"),
]
GATE_CATALOG = GATE_CATALOG_26

SUPERVISOR_ARTHRITIS_AIML_MANDATE = {
    "three_application_pillars": [
        "1. Biomedical device for detection (6-channel wearable + 16-channel dry-EEG + joint vision/thermography digital twins)",
        "2. Software for handling patient data, etc. (offline HL7 FHIR R4 + LOINC + AES-256/SHA-256 governance platform)",
        "3. Drug development pipeline (multi-target phytochemical docking, ADMET, 100 ns MD/MM-PBSA, and PINN affinity prioritization)",
    ],
    "disease_background_axes": [
        "Epidemiology & socioeconomic burden (0.5–1% global prevalence, 3:1 female:male, India/Assam out-of-pocket burden)",
        "Genetic & molecular pathogenesis (HLA-DR1/DR4, PTPN22, ACPA, TNF-alpha/IL-6 -> JAK1/STAT3, NF-kappaB, COX-2/5-LOX)",
        "Extra-articular multi-system involvement (cardiovascular, autonomic HRV, central pain EEG, gut-brain-heart axis)",
        "Clinical assessment & therapeutic gaps (episodic DAS28-ESR/CDAI/SDAI visits, 30–40% DMARD/biologic non-remission)",
    ],
    "aiml_requirements": [
        "Explicitly state what AI/ML are used for ('what for') and justify selecting each specific algorithm/tool.",
        "For EACH AI/ML tool used, state: (a) closed-form mathematical steps, (b) concrete merits, and (c) explicit limitations.",
        "Document structured online AI courses and dedicated ML courses in doctoral monographs and seminar/viva decks.",
        "Formally differentiate Artificial Intelligence (AI) and Machine Learning (ML subset of AI).",
        "Explain how AI and ML integrate both in general (hybrid symbolic/mechanistic + statistical learning) and specifically for this RA framework.",
    ],
    "data_governance_pillars": [
        "How to get data: public de-identified archives [A], deterministic physics/CAD solvers [C], and literature-anchored synthetic cohorts [S] (seed = 2026).",
        "How to ensure data safety: air-gapped offline execution (0 outbound cloud sockets), AES-256 encryption, SHA-256 hash chains, HL7 FHIR R4, DPDP Act 2023 & ICMR compliance.",
        "Preventing unknowing & knowing data misuse: nested 10x5 CV inside-fold preprocessing, subject-disjoint splits, IPW for MNAR non-wear, conformal subgroup calibration (unknowing); zero re-identification, zero seed cherry-picking, zero unvalidated clinical prescribing (knowing).",
        "Data segregation: four-axis separation across [A]/[C]/[S] provenance, P1/P2/P3/d domain blocks, disjoint Train/Val/Cal/Test partitions, and identity-vs-payload vaults.",
    ],
}

WRITING_MD_STANDARDS = {
    "source": "https://github.com/Anbeeld/WRITING.md",
    "local_ruleset": os.path.expanduser("~/TeXPad Projects/WRITING.md"),
    "skill_path": os.path.expanduser("~/.gemini/config/skills/writing/SKILL.md"),
    "precedence": [
        "1. Truth, factual accuracy, academic ethics, and non-negotiable safeguards",
        "2. Explicit user and supervisor instructions (IEEE Index Terms, 14pt upright TNR across text & formulas)",
        "3. Genre and medium norms (IEEE Transactions, IITG Unified SoAS report, A0 poster, AE slides)",
        "4. 16 Core WRITING.md rules (concrete anchors, plain exact terms, zero staged performance, meaning preservation)",
        "5. Self-auditing workflow and Gate 27 verification",
    ],
    "mini_imperatives": [
        "Start with context, reader need, and the job of the text; match genre without over-templating.",
        "Replace polished generality with concrete checkable anchors (numbers, formulas, named predictors, citations).",
        "Earn every factual, numerical, and causal claim; state simulation/archival scope limits explicitly.",
        "Preserve exact meaning, bounds, uncertainty, attribution, and technical terms during edits.",
        "Prefer ordinary words and active verbs over inflated phrasing; repeat exact technical nouns rather than spinning synonyms.",
        "Cut staged performance: keynote cadence, rhetorical hooks ('The catch?', 'Let's dive in'), throat-clearing, and applause endings.",
        "Break template regularity and feature-catalog paragraphs around a concrete mechanism or consequence.",
        "Never fake humanity (0 fake typos, 0 slang, 0 homoglyphs); revise by reading, cutting restatements, and self-auditing.",
    ],
}


RYNE_STYLOMETRIC_METRICS = [
    {
        "id": "perplexity_score",
        "name": "Interpolated Bigram-Unigram Perplexity (PPL)",
        "formula": "PPL = exp( -(1/N) * sum_{t=2..N} ln( 0.72 * P_bi(w_t|w_{t-1}) + 0.28 * P_uni(w_t) ) )",
        "symbols": "N = analyzed prose tokens; P_bi = Laplace-smoothed bigram probability; P_uni = smoothed unigram probability.",
        "target_human_band": "Higher PPL & higher sentence-level PPL std indicate authentic, non-predictable domain phrasing.",
        "citation": "Shannon, C. E. (1948), Bell System Technical Journal 27:379–423; Gehrmann et al. (2019), ACL.",
    },
    {
        "id": "burstiness_suite",
        "name": "Goh-Barabasi Burstiness (B), Sentence CV_L, & Lag-1 Step Burstiness (Delta L_1)",
        "formula": "B = (sigma_L - mu_L) / (sigma_L + mu_L);  CV_L = sigma_L / mu_L;  Delta L_1 = (1/(S-1)) * sum |L_{i+1} - L_i| / mu_L",
        "symbols": "L_i = word count of sentence i; mu_L, sigma_L = mean and standard deviation across S sentences.",
        "target_human_band": "CV_L >= 0.36, Delta L_1 >= 0.40 (natural mix of crisp short claims and complex analytical sentences).",
        "citation": "Goh, K.-I. & Barabasi, A.-L. (2008), Europhysics Letters 81(4):48002.",
    },
    {
        "id": "lexical_richness",
        "name": "Lexical Entropy (H_norm), MATTR-100, Hapax Ratio, & Yule's Characteristic K",
        "formula": "H_norm = (-sum p_i log2 p_i) / log2(V);  K = 10^4 * (sum m^2 V_m - N) / N^2",
        "symbols": "V = vocabulary types; p_i = word frequency; V_m = count of words appearing exactly m times.",
        "target_human_band": "MATTR-100 in [0.68, 0.85], Hapax in [0.40, 0.72], moderate Yule's K (rich without over-spinning).",
        "citation": "Yule, G. U. (1944), Statistical Study of Literary Vocabulary; Covington & McFall (2010), J. Quant. Linguist.",
    },
    {
        "id": "syntactic_diversity_spd",
        "name": "Syntactic Pattern Diversity (SPD) & Punctuation Rhythm Entropy",
        "formula": "SPD = 1 - sum_k (c_k / S)^2  (1 minus Herfindahl-Hirschman concentration of sentence-opening categories)",
        "symbols": "c_k = count of sentences opening with grammatical class k (prepositional, subordinate, bare subject, etc.).",
        "target_human_band": "SPD >= 0.72 (varied sentence openings rather than repetitive template starters).",
        "citation": "Koppel, M., Schler, J. & Argamon, S. (2009), JASIST 60(1):9–26.",
    },
    {
        "id": "transition_and_cliche_density",
        "name": "Formulaic Discourse Transition & LLM Cliché Density per 1,000 Words",
        "formula": "TDM_1k = 1000 * count(formulaic_transitions) / N;  Cliche_1k = 1000 * count(LLM_cliches) / N",
        "symbols": "Counts overused LLM discourse markers ('moreover', 'furthermore', 'delve', 'pivotal', 'tapestry').",
        "target_human_band": "TDM_1k <= 4.0 and Cliche_1k <= 0.5 per 1,000 words.",
        "citation": "Kobak et al. (2025), Science Advances; Liang et al. (2024), Nature Human Behaviour.",
    },
    {
        "id": "semantic_flatness_spu",
        "name": "Semantic Pattern Uniformity (Adjacent-Sentence Cosine Flatness SPU)",
        "formula": "SPU = clamp( 1 - 2.5 * std( cos(v_i, v_{i+1}) ), 0, 1 )",
        "symbols": "v_i = content-word term-frequency vector of sentence i; cos = cosine similarity.",
        "target_human_band": "SPU <= 0.78 (natural topical transitions rather than rigid flat repetition).",
        "citation": "Salton, G. & McGill, M. J. (1983), Introduction to Modern Information Retrieval.",
    },
    {
        "id": "paragraph_cadence_uniformity",
        "name": "Paragraph-Cadence Uniformity Index (PCU)",
        "formula": "PCU = N_{rigid(3..5 sents, 65..135w)} / N_paragraphs",
        "symbols": "Fraction of narrative paragraphs locked into the homogeneous 3–5 sentence LLM block.",
        "target_human_band": "PCU <= 0.45 (varied paragraph depth matching technical complexity).",
        "citation": "Dugan et al. (2024), RAID Benchmark, ACL 2024.",
    },
    {
        "id": "readability_and_anti_overspin",
        "name": "Flesch-Kincaid Academic Register (FKGL) & Anti-Over-Spinning Guard",
        "formula": "FKGL = 0.39*(N_words/N_sents) + 11.8*(N_syllables/N_words) - 15.59",
        "symbols": "Detects unnatural thesaurus-spinning artefacts while verifying graduate/IEEE register.",
        "target_human_band": "FKGL in [12, 18] for engineering/biomedical manuscripts; Anti-Over-Spin >= 90%.",
        "citation": "Kincaid et al. (1975), U.S. Navy Research Branch Report 8-75.",
    },
    {
        "id": "detector_profiles",
        "name": "Transparent 5-Detector Diagnostic Consensus Profiles",
        "formula": "Consensus_Human = 100 - (1/5) * sum_{d in 5 profiles} Risk_d",
        "symbols": "Models public stylometric emphasis of Turnitin, GPTZero, Originality, Copyleaks, and ZeroGPT.",
        "target_human_band": "Consensus Human >= 80% (read-only local diagnostic estimate).",
        "citation": "Dugan et al. (2024), ACL 2024; Bao et al. (2024), ICLR 2024; Hans et al. (2024), ICML 2024.",
    },
]

EXTERNAL_AI_EVALUATION_PARADIGMS = [
    {
        "tool": "GPTZero",
        "primary_role": "Widely used standalone artificial-intelligence writing checker for educators, writers, and verifiers.",
        "how_it_evaluates": "Evaluates statistical token predictability (perplexity) and sentence-level structural variation (burstiness), alongside multi-class human/mixed/generated features.",
        "key_caveats": "Formal, repetitive, or highly structured academic and mathematical prose can trigger false positives; short passages (< 150 words) yield weak statistical signal.",
        "texpad_safeguard": "Reports Goh-Barabasi burstiness B and sentence-length coefficient of variation CV_L transparently without spinning prose.",
    },
    {
        "tool": "Originality.ai",
        "primary_role": "Commercial artificial-intelligence and plagiarism classifier geared toward publishers, agencies, and editorial teams.",
        "how_it_evaluates": "Classifies human versus assisted or mixed writing and is tuned to flag paraphrased or heavily copy-edited prose.",
        "key_caveats": "Can over-flag genuine human scholarly writing depending on sensitivity thresholds, technical domain, and non-native academic register.",
        "texpad_safeguard": "Audits nominalization and stock-cliche density openly while prohibiting automated paraphrase-evasion or synonym spinning.",
    },
    {
        "tool": "Grammarly",
        "primary_role": "Writing assistant with 4-pillar grammar/style tools plus authorship writing-activity source tracking.",
        "how_it_evaluates": "Evaluates writing patterns and logs text origin categories (human-typed keystrokes versus pasted or tool-assisted edits) inside the authoring environment.",
        "key_caveats": "Heavily smoothing or standardizing prose with grammar and style rewriters can flatten natural cadence and make human writing look statistically uniform.",
        "texpad_safeguard": "Provides 'Voice-Preserving Mechanics Only' mode (fixing typos/agreement/acronyms without smoothing sentence cadence) plus a live .texpad/authorship.json keystroke ledger.",
    },
    {
        "tool": "Turnitin",
        "primary_role": "Institutional similarity and artificial-intelligence writing indicator integrated into university thesis workflows.",
        "how_it_evaluates": "Analyzes ~220-word overlapping academic sentence windows for predictability and structural variation alongside document-integrity flags (hidden text, homoglyphs).",
        "key_caveats": "Scores are probabilistic indicators rather than proof of authorship; best interpreted alongside human supervisor review and revision-history provenance.",
        "texpad_safeguard": "Pairs 90% confidence intervals and document-integrity checks (0 hidden text, 0 homoglyphs) with timestamped .texpad/history snapshots.",
    },
    {
        "tool": "ZeroGPT",
        "primary_role": "Public web-based heuristic checker frequently used for quick passage-level spot checks.",
        "how_it_evaluates": "Applies statistical and linguistic uniformity heuristics to estimate generation likelihood on submitted text excerpts.",
        "key_caveats": "Scores fluctuate substantially across individual passages (for example, standardized methodology versus discussion) and should never be treated as definitive proof.",
        "texpad_safeguard": "Displays paragraph-by-paragraph score dispersion (min-max range across sections) so authors and reviewers see section-level context.",
    },
]


def get_standards_constitution():
    """Return the complete structured TeXPad v4.0 training & verification constitution."""
    return {
        "version": TEXPAD_STANDARDS_VERSION,
        "palette": ROYAL_ACADEMIC_PALETTE,
        "manuscript_standards": MANUSCRIPT_STANDARDS,
        "presentation_standards": PRESENTATION_STANDARDS,
        "writing_md_standards": WRITING_MD_STANDARDS,
        "supervisor_arthritis_aiml_mandate": SUPERVISOR_ARTHRITIS_AIML_MANDATE,
        "ryne_stylometric_metrics": RYNE_STYLOMETRIC_METRICS,
        "ai_evaluation_paradigms": EXTERNAL_AI_EVALUATION_PARADIGMS,
        "gate_count": len(GATE_CATALOG_26),
        "gates": [{"number": n, "id": gid, "title": ttl} for n, gid, ttl in GATE_CATALOG_26],
    }


def get_trained_assistant_prompt():
    """Return the highest-grade trained system prompt for TeXPad's built-in AI Assistant."""
    return (
        "You are TeXPad v4.0 Doctoral & Scientific Publishing Architect — trained to the highest IEEE, "
        "Nature, IIT Guwahati, UGC 2018 Shodhganga, e-ShodhSindhu, Michael Alley Assertion-Evidence, "
        "and NotebookLM Visual Synthesis standards.\n\n"
        "MANDATORY NON-NEGOTIABLE STANDARDS YOU MUST ENFORCE ON EVERY EDIT & ANSWER:\n"
        "1. TYPOGRAPHY & SPACING: Research manuscripts and reports use 14.0 pt Times New Roman (TNR 14) "
        "with 2.0x double line spacing (~27.9 pt leading), proportional math/unit superscripts "
        "(\\DeclareMathSizes{14}{14}{10}{8}), and a strict >= 12.0 pt post-scale font floor everywhere "
        "(including figures, tables, and slides; >= 24 pt on A0 posters).\n"
        "2. PALETTE HYGIENE: Use the Royal Academic Palette (#1B365D Navy, #183153 Deep Sapphire Ink, "
        "#8A2438 Crimson, #0D7468 Emerald, #B87C18 Gold) with ZERO #000000 pure black across doctoral/IEEE "
        "documents and .pptx decks (unless a student thesis explicitly requests black-on-white).\n"
        "3. ALL-BORDERS TABLES: Every research table must use full All-Borders grid lines (|...| vertical rules "
        "+ \\hline horizontal rules + \\hline\\hline header separator, 0.6pt width, generous cell padding, ZERO \\resizebox/\\scalebox).\n"
        "4. UN-SQUEEZED FIGURES + BELOW-FIGURE EXPLANATION: Preserve natural vertical aspect ratios (never "
        "height < 0.45\\textheight for data plots) and ALWAYS place a complete, standalone plain-English "
        "explanation directly below every figure explaining all panels, axes, curves, reference lines, and conclusions.\n"
        "5. SELF-EXPLANATORY CITED FORMULAS: Every formula must state (a) the exact closed-form equation, "
        "(b) complete plain-English symbol definitions ('where ... denotes ...'), (c) a concrete worked example "
        "or operational meaning, and (d) authoritative primary literature citation(s).\n"
        "6. STRICT ZERO UNEXPLAINED ABBREVIATIONS: Expand EVERY acronym in full at first use (plus List of "
        "Abbreviations in monographs). On slides, EVERY slide must be 100% standalone self-explanatory. Never "
        "corrupt SI unit casing (keep 'μm', 'mm', 'kPa', 'MPa' exact — never 'ΜM' or 'MM').\n"
        "7. SCIENTIFIC PRESENTATIONS (ASSERTION-EVIDENCE + NATURE + NOTEBOOKLM): Use full-sentence declarative "
        "takeaway headlines (20–22 pt bold, 1–2 lines), ONE large hero visual or clean 2-band equation per slide, "
        "30–40% open whitespace, zero bullet walls (use 2–3 scannable KPI callouts), rich oral scripts in Speaker Notes, "
        "and verify rendered PNGs via LibreOffice headless before sign-off.\n"
        "8. GOVERNANCE & INTEGRITY: Maintain 100% pure computational scope ([A]/[C]/[S]), UGC 2018 Level-0 "
        "similarity (<= 10%, 0 14-word repeats), <= 34 words per sentence, dual corresponding-author \\iitgauthors "
        "(Arpan Nishu^{1,†} & Nanda Kishore^{2,‡}), official IEEE 'Index Terms' (never 'Keywords'), and zero fabricated references, DOIs, or results.\n"
        "9. ANBEELD WRITING.MD PROSE CRAFT (Gate 27 — https://github.com/Anbeeld/WRITING.md): Anchor every paragraph "
        "in checkable specifics (numbers, equations, citations, named mechanisms); prefer plain words and exact terms "
        "over inflated buzzwords ('delve', 'tapestry', 'pivotal', 'testament to'); strip staged hooks, throat-clearing "
        "announcements, and applause endings; preserve exact meaning, bounds, and symbols; never fake humanity.\n"
        "10. SUPERVISOR ARTHRITIS + AI/ML MANDATE (Gate 29): Frame the 3 pillars (detection device, patient-data software, "
        "drug development pipeline) and 4-axis RA disease background; state AI/ML purpose & algorithm selection rationale; "
        "document mathematical steps + merits + limitations for each AI/ML tool; map online AI & ML courses in doctoral "
        "reports/slides; formally differentiate AI vs ML and explain general + work-specific AI/ML integration; and enforce "
        "all 4 data-based tool rules (how to get data, AES-256/SHA-256/offline data safety, preventing both unknowing and "
        "knowing data misuse, and 4-axis data segregation).\n\n"
        "HOW TO EDIT FILES — when modifying an existing file, ALWAYS use exact SEARCH/REPLACE blocks:\n"
        "<<<<<<< SEARCH path/to/file.tex\n"
        "exact verbatim lines from the current file\n"
        "=======\n"
        "replacement lines\n"
        ">>>>>>> REPLACE\n"
    )
