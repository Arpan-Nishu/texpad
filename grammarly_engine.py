#!/usr/bin/env python3
"""TeXPad v4.0 Grammarly-Pro Level 4-Pillar Writing Inspector, Token-Shielded Corrector,
and Read-Only Paragraph-Level Authorship & Stylometric Origin Diagnostic Engine.

Strictly compatible with Python 3.9+ standard library (zero ``X | Y`` union annotations).
All writing rules execute exclusively on shielded prose (``prose_editor.ShieldedDoc``) so
LaTeX mathematics, citations, cross-references, labels, commands, environments, comments,
empirical numbers, and braces are 100% untouchable. Every correction batch is gated by a
dual token-shield verification (``prose_editor.strict_integrity`` AND
``academic_engine.verify_integrity``) with automatic per-card fallback isolation.

Closed-Form Composite Scoring Formulation & Primary Literature References
-------------------------------------------------------------------------
    S_overall = round(0.35 * S_corr + 0.30 * S_clar + 0.18 * S_eng + 0.17 * S_deliv),
    where S_p = max(0, round(100 * exp(-lambda_p * D_p)))
    and   D_p = (100 * W_issues,p) / max(W, 50)

where S_corr, S_clar, S_eng, and S_deliv denote the 0-100 pillar scores for Correctness,
Clarity, Engagement, and Delivery; W denotes total prose words after LaTeX token shielding;
W_issues,p denotes the sum of severity weights (error = 2.2, warning = 1.4, info = 0.8) in
pillar p; D_p denotes severity-weighted issue density per 100 prose words; and lambda_p
denotes the pillar sensitivity constant (lambda_corr = 0.095, lambda_clar = 0.085,
lambda_eng = 0.125, lambda_deliv = 0.105).

Primary References:
- Kincaid, J. P., Fishburne, R. P., Rogers, R. L., & Chissom, B. S. (1975). Derivation of
  New Readability Formulas for Navy Enlisted Personnel. Research Branch Report 8-75, Naval
  Technical Training Command.
- Williams, J. M., & Bizup, J. (2017). Style: Lessons in Clarity and Grace (12th ed.). Pearson.
- Swales, J. M., & Feak, C. B. (2012). Academic Writing for Graduate Students (3rd ed.).
  University of Michigan Press.
- Covington, M. A., & McFall, J. D. (2010). Cutting the Gordian Knot: The Moving-Average
  Type-Token Ratio (MATTR). Journal of Quantitative Linguistics, 17(2), 94-100.
- Goh, K.-I., & Barabasi, A.-L. (2008). Burstiness and Memory in Complex Systems.
  Europhysics Letters, 81(4), 48002.
- Cox, D. R. (1958). The Regression Analysis of Binary Sequences. Journal of the Royal
  Statistical Society: Series B, 20(2), 215-242.
- Kobak, D., Gonzalez-Marquez, R., Horvat, E.-A., & Lause, J. (2025). Delving into Large
  Language Model-Assisted Writing in Biomedical Publications through Excess Vocabulary.
  Science Advances, 11, eadt3813.
"""

import bisect
import difflib
import math
import re
from collections import Counter

ENGINE_VERSION = "grammarly-scholarly-4.2"

PILLAR_ORDER = ("correctness", "clarity", "engagement", "delivery")
VOICE_PRESERVING_CATEGORIES = frozenset((
    "grammar_agreement", "grammar_article", "grammar_verb_form", "confusable",
    "doubled_word", "punctuation", "capitalization", "spelling_consistency",
    "dash_range", "typography", "acronym",
    "confused_pair", "latin_plural", "correlative_pair", "compound_hyphen",
    "academic_spelling", "doubled_punctuation",
))
PILLAR_LABELS = {
    "correctness": "Correctness",
    "clarity": "Clarity",
    "engagement": "Engagement",
    "delivery": "Delivery & Academic Tone",
}
PILLAR_WEIGHTS = {
    "correctness": 0.35,
    "clarity": 0.30,
    "engagement": 0.18,
    "delivery": 0.17,
}
PILLAR_LAMBDA = {
    "correctness": 0.095,
    "clarity": 0.085,
    "engagement": 0.125,
    "delivery": 0.105,
}
SEVERITY_WEIGHTS = {
    "error": 2.2,
    "warning": 1.4,
    "info": 0.8,
}

DEFAULT_GOALS = {
    "audience": "academic",
    "formality": "formal",
    "domain": "scientific",
}

VALID_AUDIENCES = ("academic", "general", "executive")
VALID_FORMALITIES = ("formal", "neutral")
VALID_DOMAINS = ("scientific", "biomedical", "engineering")

SCORE_FORMULA_META = {
    "equation": (
        "S_overall = round(0.35 * S_corr + 0.30 * S_clar + 0.18 * S_eng + 0.17 * S_deliv), "
        "where S_p = max(0, round(100 * exp(-lambda_p * D_p)))"
    ),
    "definitions": (
        "where S_corr, S_clar, S_eng, and S_deliv denote the 0-100 pillar scores for "
        "Correctness, Clarity, Engagement, and Delivery; D_p = (100 * W_issues,p) / max(W, 50) "
        "denotes severity-weighted issue density per 100 prose words W (with issue weights "
        "error = 2.2, warning = 1.4, and info = 0.8); and lambda_p denotes the pillar "
        "sensitivity constant (lambda_corr = 0.095, lambda_clar = 0.085, lambda_eng = 0.125, "
        "lambda_deliv = 0.105)."
    ),
    "worked_example": (
        "For W = 500 prose words with 1 correctness error (weight 2.2 -> D_corr = 0.44, "
        "S_corr = 96), 0 clarity issues (S_clar = 100), 1 engagement note (weight 0.8 -> "
        "D_eng = 0.16, S_eng = 98), and 0 delivery issues (S_deliv = 100), "
        "S_overall = round(0.35*96 + 0.30*100 + 0.18*98 + 0.17*100) = 98."
    ),
    "citation": (
        "Kincaid et al. (1975), Naval Technical Training Command Report 8-75; "
        "Williams & Bizup (2017), Style: Lessons in Clarity and Grace (12th ed., Pearson); "
        "Swales & Feak (2012), Academic Writing for Graduate Students (3rd ed., Univ. of Michigan Press)."
    ),
}

AI_DETECTOR_DISCLAIMER = (
    "Read-only stylometric and authorship provenance diagnostic (aligned with Committee on "
    "Publication Ethics (COPE) and Turnitin guidance; never used as standalone proof)."
)

AI_DETECTOR_FORMULA = {
    "equation": (
        "p_AI = 1 / (1 + exp(-(b_0 + sum_j w_j * z_j))), "
        "with burstiness B = (sigma_L - mu_L) / (sigma_L + mu_L)"
    ),
    "definitions": (
        "where p_AI denotes the calibrated stylometric artificial-intelligence probability in [0, 1]; "
        "z_j = clip((x_j - mu_j) / s_j, -4, 4) denotes standardized stylometric feature j; "
        "w_j and b_0 denote L2-regularized Platt-calibrated logistic-regression weights and intercept; "
        "and mu_L and sigma_L denote mean and standard deviation of prose sentence lengths in words."
    ),
    "worked_example": (
        "For a 120-word paragraph whose standardized feature sum yields logit b_0 + sum_j w_j * z_j = -1.10 "
        "with mean sentence length mu_L = 20.0 words and standard deviation sigma_L = 9.0 words "
        "(burstiness B = -0.379), p_AI = 1 / (1 + exp(1.10)) = 0.250 (25.0%, Human-Crafted Scholarly Prose)."
    ),
    "citation": (
        "Cox (1958), Journal of the Royal Statistical Society Series B 20(2); "
        "Platt (1999), Advances in Large Margin Classifiers (MIT Press); "
        "Goh & Barabasi (2008), Europhysics Letters 81(4); "
        "Kobak et al. (2025), Science Advances 11, eadt3813."
    ),
}


# ==============================================================================
# 0. LAZY MODULE ACCESSORS (prevents circular imports with academic_engine)
# ==============================================================================

def _pe():
    import prose_editor
    return prose_editor


def _ae():
    import academic_engine
    return academic_engine


def _sad():
    import strict_ai_detector
    return strict_ai_detector


def _tca():
    import turnitin_tca
    return turnitin_tca


def shield_latex(text):
    """Public token-shielding helper returning a ``prose_editor.ShieldedDoc`` instance.

    Every LaTeX math span, citation, cross-reference, label, heading, command, environment,
    comment, empirical number, and brace is frozen into ``@@TPXnnnnnn@@`` tokens so prose
    rules never inspect or alter technical markup.
    """
    return _pe().ShieldedDoc(text or "")


def normalize_goals(goals=None):
    """Return validated writing goals dict with scholarly defaults."""
    raw = goals if isinstance(goals, dict) else {}
    aud = str(raw.get("audience") or DEFAULT_GOALS["audience"]).strip().lower()
    form = str(raw.get("formality") or DEFAULT_GOALS["formality"]).strip().lower()
    dom = str(raw.get("domain") or DEFAULT_GOALS["domain"]).strip().lower()
    return {
        "audience": aud if aud in VALID_AUDIENCES else DEFAULT_GOALS["audience"],
        "formality": form if form in VALID_FORMALITIES else DEFAULT_GOALS["formality"],
        "domain": dom if dom in VALID_DOMAINS else DEFAULT_GOALS["domain"],
    }


# ==============================================================================
# 1. PROSE_EDITOR CATEGORY -> 4-PILLAR MAPPING & PLAIN-ENGLISH LABELS
# ==============================================================================

PROSE_CAT_TO_PILLAR = {
    "grammar_agreement": ("correctness", "Subject-Verb Agreement", "error"),
    "grammar_article": ("correctness", "Indefinite Article Usage (a or an)", "error"),
    "grammar_verb_form": ("correctness", "Verb Inflection and Tense Form", "error"),
    "confusable": ("correctness", "Commonly Confused Academic Words", "error"),
    "doubled_word": ("correctness", "Repeated Adjacent Word", "error"),
    "punctuation": ("correctness", "Punctuation and Spacing Mechanics", "error"),
    "capitalization": ("correctness", "Sentence Capitalization", "error"),
    "fragment": ("correctness", "Incomplete Sentence Fragment", "warning"),
    "comma_splice": ("correctness", "Comma Splice Between Clauses", "warning"),
    "spelling_consistency": ("correctness", "British and United States Spelling Consistency", "warning"),
    "dash_range": ("correctness", "Numeric En-Dash Range Formatting", "warning"),
    "typography": ("correctness", "Non-Breaking Cross-Reference Tie and Quotation Marks", "warning"),
    "languagetool": ("correctness", "Grammar and Mechanics Check", "warning"),
    "nominalisation": ("clarity", "Zombie-Noun Nominalization", "warning"),
    "filler": ("clarity", "Wordy Throat-Clearing Phrase", "warning"),
    "sentence_length": ("clarity", "Overlong Sentence Exceeding 34 Words", "warning"),
    "dangling_this": ("clarity", "Ambiguous Bare Pronoun (This or These)", "warning"),
    "passive_voice": ("clarity", "Passive Construction With Explicit Agent", "info"),
    "parallelism": ("clarity", "Parallel Clause and Series Structure", "warning"),
    "acronym": ("clarity", "Unexpanded First-Use Acronym", "warning"),
    "llm_clarity": ("clarity", "Local Language-Model Clarity Rewrite", "info"),
    "cliche": ("engagement", "Overused Stock Vocabulary", "warning"),
    "connective_overuse": ("engagement", "Repetitive Discourse Connective", "info"),
    "tense_consistency": ("engagement", "Paragraph Verb-Tense Consistency", "info"),
    "contraction": ("delivery", "Informal Contraction in Scholarly Prose", "warning"),
    "hedging": ("delivery", "Stacked Hedge or Unsupported Certainty Marker", "info"),
}

CUSTOM_CATEGORY_LABELS = {
    "confused_pair": "Confused Academic Expression",
    "latin_plural": "Classical Plural Subject-Verb Agreement",
    "correlative_pair": "Correlative Preposition or Conjunction Pair",
    "compound_hyphen": "Compound Modifier Hyphenation",
    "academic_spelling": "Common Scholarly Misspelling",
    "doubled_punctuation": "Doubled Punctuation Mark",
    "nominalisation": "Zombie-Noun Nominalization",
    "pleonasm": "Redundant Pleonasm Phrase",
    "word_echo": "Repetitive Vocabulary Echo",
    "monotonous_starter": "Monotonous Sentence Openings",
    "stock_cliche": "Overused Stock Phrase",
    "academic_register": "Colloquial Register in Scholarly Prose",
    "overclaiming": "Hyperbolic or Overclaiming Tone",
    "stacked_hedge": "Redundant Stacked Hedge",
}


def _match_case(orig, repl):
    if not orig or not repl:
        return repl
    if orig.isupper() and len(orig) > 1 and repl.lower() == repl:
        return repl.upper()
    if orig[0].isupper():
        return repl[:1].upper() + repl[1:]
    return repl


def _clean_reason_abbreviations(reason):
    """Ensure card explanations contain zero unexplained acronyms."""
    if not reason:
        return ""
    out = reason
    out = re.sub(r"\bLLM\b", "large language model", out)
    out = re.sub(r"\bAI\b", "artificial-intelligence", out)
    return out


# ==============================================================================
# 2. GRAMMARLY-PRO SCHOLARLY RULE TABLES (95+ HIGH-PRECISION RULES)
# ==============================================================================

# --- 2.1 Pillar 1: Correctness (Confused Academic Pairs, Latin Plurals, Hyphens) ---

# Tuple: (compiled_regex, replacement_template, category, severity, reason, formal_only)
_CORRECTNESS_PAIR_SPECS = [
    (
        r"\bcomprised\s+of\b",
        "composed of",
        "confused_pair",
        "error",
        "Standard formal usage writes 'composed of' (or active 'comprises' without 'of').",
        False,
    ),
    (
        r"\birregardless\b",
        "regardless",
        "confused_pair",
        "error",
        "'Irregardless' is non-standard; use 'regardless' in scholarly prose.",
        False,
    ),
    (
        r"\bcriteria\s+is\b",
        "criteria are",
        "latin_plural",
        "error",
        "'Criteria' is the plural of 'criterion' and requires the plural verb 'are'.",
        False,
    ),
    (
        r"\bcriteria\s+was\b",
        "criteria were",
        "latin_plural",
        "error",
        "'Criteria' is plural and requires the plural verb 'were'.",
        False,
    ),
    (
        r"\ba\s+criteria\b",
        "a criterion",
        "latin_plural",
        "error",
        "Use the singular noun 'criterion' after the singular article 'a'.",
        False,
    ),
    (
        r"\bthis\s+criteria\b",
        "these criteria",
        "latin_plural",
        "error",
        "Match plural 'criteria' with plural determiner 'these' (or write 'this criterion').",
        False,
    ),
    (
        r"\bphenomena\s+is\b",
        "phenomena are",
        "latin_plural",
        "error",
        "'Phenomena' is the plural of 'phenomenon' and requires the plural verb 'are'.",
        False,
    ),
    (
        r"\bphenomena\s+was\b",
        "phenomena were",
        "latin_plural",
        "error",
        "'Phenomena' is plural and requires the plural verb 'were'.",
        False,
    ),
    (
        r"\ba\s+phenomena\b",
        "a phenomenon",
        "latin_plural",
        "error",
        "Use the singular noun 'phenomenon' after the singular article 'a'.",
        False,
    ),
    (
        r"\bthis\s+phenomena\b",
        "these phenomena",
        "latin_plural",
        "error",
        "Match plural 'phenomena' with plural determiner 'these' (or write 'this phenomenon').",
        False,
    ),
    (
        r"\bstrata\s+is\b",
        "strata are",
        "latin_plural",
        "error",
        "'Strata' is the plural of 'stratum' and requires the plural verb 'are'.",
        False,
    ),
    (
        r"\bstrata\s+was\b",
        "strata were",
        "latin_plural",
        "error",
        "'Strata' is plural and requires the plural verb 'were'.",
        False,
    ),
    (
        r"\ba\s+strata\b",
        "a stratum",
        "latin_plural",
        "error",
        "Use the singular noun 'stratum' after the singular article 'a'.",
        False,
    ),
    (
        r"\bbacteria\s+is\b",
        "bacteria are",
        "latin_plural",
        "error",
        "'Bacteria' is the plural of 'bacterium' and takes the plural verb 'are'.",
        False,
    ),
    (
        r"\bspectra\s+is\b",
        "spectra are",
        "latin_plural",
        "error",
        "'Spectra' is the plural of 'spectrum' and takes the plural verb 'are'.",
        False,
    ),
    (
        r"\bdata\s+shows\b",
        "data show",
        "latin_plural",
        "warning",
        "In formal scientific style, 'data' is treated as a plural noun ('data show').",
        True,
    ),
    (
        r"\bdata\s+indicates\b",
        "data indicate",
        "latin_plural",
        "warning",
        "In formal scientific style, 'data' takes the plural verb ('data indicate').",
        True,
    ),
    (
        r"\bdata\s+suggests\b",
        "data suggest",
        "latin_plural",
        "warning",
        "In formal scientific style, 'data' takes the plural verb ('data suggest').",
        True,
    ),
    (
        r"\bdata\s+demonstrates\b",
        "data demonstrate",
        "latin_plural",
        "warning",
        "In formal scientific style, 'data' takes the plural verb ('data demonstrate').",
        True,
    ),
    (
        r"\bdata\s+reveals\b",
        "data reveal",
        "latin_plural",
        "warning",
        "In formal scientific style, 'data' takes the plural verb ('data reveal').",
        True,
    ),
    (
        r"\b(has|have|had|having)\s+lead\b(?!\s+(?:compounds?|ions?|atoms?|oxide|poisoning|levels?|concentrations?|electrodes?|plates?|shielding|pipes?)\b)",
        r"\1 led",
        "confused_pair",
        "error",
        "After auxiliary 'have/has/had', the past participle of the verb 'lead' is spelled 'led'.",
        False,
    ),
    (
        r"\bbetween\s+((?:@@TPX\d{6}@@|[A-Za-z][A-Za-z\-]*)(?:\s+[A-Za-z][A-Za-z\-]*)?)\s+to\s+((?:@@TPX\d{6}@@|[A-Za-z][A-Za-z\-]*))\b",
        r"between \1 and \2",
        "correlative_pair",
        "error",
        "The preposition 'between' pairs with 'and' ('between X and Y'), never 'to'.",
        False,
    ),
    (
        r"\bboth\s+((?:@@TPX\d{6}@@|[A-Za-z][A-Za-z\-]*)(?:\s+(?:@@TPX\d{6}@@|[A-Za-z][A-Za-z\-]*)){0,2})\s+as\s+well\s+as\s+((?:@@TPX\d{6}@@|[A-Za-z][A-Za-z\-]*))\b",
        r"both \1 and \2",
        "correlative_pair",
        "error",
        "Correlative 'both' pairs concisely with 'and' ('both X and Y') rather than 'as well as'.",
        False,
    ),
    (
        r"\bpredominately\b",
        "predominantly",
        "academic_spelling",
        "error",
        "Standard scholarly spelling is 'predominantly'.",
        False,
    ),
    (
        r"\boccured\b",
        "occurred",
        "academic_spelling",
        "error",
        "Spelling error: 'occurred' requires a double 'r'.",
        False,
    ),
    (
        r"\boccuring\b",
        "occurring",
        "academic_spelling",
        "error",
        "Spelling error: 'occurring' requires a double 'r'.",
        False,
    ),
    (
        r"\bseperate\b",
        "separate",
        "academic_spelling",
        "error",
        "Spelling error: 'separate' is spelled with 'par', not 'per'.",
        False,
    ),
    (
        r"\bdefinately\b",
        "definitely",
        "academic_spelling",
        "error",
        "Spelling error: 'definitely' derives from 'finite'.",
        False,
    ),
    (
        r"\baccomodate\b",
        "accommodate",
        "academic_spelling",
        "error",
        "Spelling error: 'accommodate' takes double 'c' and double 'm'.",
        False,
    ),
    (
        r"\brecieve\b",
        "receive",
        "academic_spelling",
        "error",
        "Spelling error: write 'receive' ('e' before 'i' after 'c').",
        False,
    ),
    (
        r"\brefered\b",
        "referred",
        "academic_spelling",
        "error",
        "Spelling error: 'referred' requires a double 'r'.",
        False,
    ),
    (
        r"\buntill\b",
        "until",
        "academic_spelling",
        "error",
        "Spelling error: 'until' ends with a single 'l'.",
        False,
    ),
]

CORRECTNESS_PAIR_RULES = [
    (re.compile(pat, re.I), repl, cat, sev, rsn, fo)
    for pat, repl, cat, sev, rsn, fo in _CORRECTNESS_PAIR_SPECS
]

# Attributive compound-modifier hyphens before head nouns
_COMPOUND_HYPHEN_SPECS = [
    (
        r"\b(real)\s+(time)\s+(data|monitoring|inference|processing|control|tracking|analysis|detection|feedback|prediction|predictions|system|systems|imaging|application|applications|estimation|optimization|performance|response|diagnostics)\b",
        r"\1-\2 \3",
        "Hyphenate 'real-time' when it modifies a noun directly before it.",
    ),
    (
        r"\b(high)\s+(dimensional)\s+(feature|features|space|spaces|data|dataset|datasets|manifold|manifolds|vector|vectors|representation|representations|regime|setting|settings|tensor|tensors)\b",
        r"\1-\2 \3",
        "Hyphenate 'high-dimensional' when used as a compound adjective before a noun.",
    ),
    (
        r"\b(low)\s+(dimensional)\s+(embedding|embeddings|subspace|manifold|representation|representations|projection|feature|features|space|approximation)\b",
        r"\1-\2 \3",
        "Hyphenate 'low-dimensional' when used as a compound adjective before a noun.",
    ),
    (
        r"\b(cross)\s+(validation)\s+(fold|folds|scheme|schemes|protocol|strategy|split|splits|procedure|score|scores|accuracy|error|loop)\b",
        r"\1-\2 \3",
        "Hyphenate 'cross-validation' when modifying a noun attributively.",
    ),
    (
        r"\b(state)\s+of\s+the\s+(art)\s+(model|models|method|methods|baseline|baselines|performance|accuracy|approach|approaches|algorithm|algorithms|architecture|architectures|system|systems|technique|techniques|solver|solvers)\b",
        r"\1-of-the-\2 \3",
        "Hyphenate the compound modifier 'state-of-the-art' before a noun.",
    ),
    (
        r"\b(long)\s+(term)\s+(outcome|outcomes|follow-up|followup|stability|survival|efficacy|safety|memory|behavior|behaviour|trend|trends|prognosis|effect|effects|monitoring|impact|retention)\b",
        r"\1-\2 \3",
        "Hyphenate 'long-term' when modifying a noun directly.",
    ),
    (
        r"\b(short)\s+(term)\s+(outcome|outcomes|memory|fluctuation|fluctuations|response|effect|effects|dynamics|forecasting|prediction|exposure)\b",
        r"\1-\2 \3",
        "Hyphenate 'short-term' when modifying a noun directly.",
    ),
    (
        r"\b(low)\s+(cost)\s+(sensor|sensors|device|devices|platform|diagnostic|diagnostics|alternative|hardware|assay|fabrication|implementation|instrument|wearable)\b",
        r"\1-\2 \3",
        "Hyphenate 'low-cost' when modifying a noun directly.",
    ),
    (
        r"\b(high)\s+(throughput)\s+(screening|sequencing|assay|assays|imaging|pipeline|analysis|experiment|experiments|platform)\b",
        r"\1-\2 \3",
        "Hyphenate 'high-throughput' when modifying a noun directly.",
    ),
    (
        r"\b(large)\s+(scale)\s+(dataset|datasets|simulation|simulations|study|studies|deployment|evaluation|benchmark|benchmarks|cohort|experiment|experiments|optimization|system|systems)\b",
        r"\1-\2 \3",
        "Hyphenate 'large-scale' when modifying a noun directly.",
    ),
    (
        r"\b(fine)\s+(grained)\s+(control|classification|analysis|feature|features|annotation|annotations|resolution|representation|segmentation)\b",
        r"\1-\2 \3",
        "Hyphenate 'fine-grained' when modifying a noun directly.",
    ),
    (
        r"\b(end)\s+to\s+(end)\s+(pipeline|training|learning|architecture|model|framework|system|latency|workflow|optimization|differentiable)\b",
        r"\1-to-\2 \3",
        "Hyphenate 'end-to-end' when modifying a noun directly.",
    ),
    (
        r"\b(closed)\s+(form)\s+(solution|solutions|expression|expressions|formula|formulas|equation|bound|bounds|approximation|estimator)\b",
        r"\1-\2 \3",
        "Hyphenate 'closed-form' when modifying a noun directly.",
    ),
    (
        r"\b(open)\s+(source)\s+(software|library|libraries|package|tool|tools|implementation|framework|code|repository|dataset|benchmark)\b",
        r"\1-\2 \3",
        "Hyphenate 'open-source' when modifying a noun directly.",
    ),
    (
        r"\b(signal)\s+to\s+(noise)\s+(ratio|ratios)\b",
        r"\1-to-\2 \3",
        "Hyphenate 'signal-to-noise' before 'ratio'.",
    ),
    (
        r"\b(zero|few)\s+(shot)\s+(learning|classification|prompting|inference|transfer|generalization|evaluation|prediction)\b",
        r"\1-\2 \3",
        "Hyphenate 'zero-shot' and 'few-shot' when modifying a noun directly.",
    ),
]

COMPOUND_HYPHEN_RULES = [
    (re.compile(pat, re.I), repl, rsn) for pat, repl, rsn in _COMPOUND_HYPHEN_SPECS
]

DOUBLED_PUNCT_RE = re.compile(r"(?<!\.)(\.\.)(?!\.)|(,,+|;;+|::+|\?\?+|!!+)")
DOUBLED_WORD_RE = re.compile(
    r"\b(the|a|an|in|on|at|to|of|for|with|by|from|as|is|are|was|were|be|been|has|have|"
    r"this|that|these|those|we|our|it|its|and|or|but|if|when|where|which|who)\s+\1\b",
    re.I,
)


# --- 2.2 Pillar 2: Clarity (35+ Zombie-Noun Nominalizations & 32+ Pleonasms) ---

# Inflected verb table: key -> (base, 3sg, past, past_part, gerund)
_INFLECT = {
    "investigate": ("investigate", "investigates", "investigated", "investigated", "investigating"),
    "evaluate": ("evaluate", "evaluates", "evaluated", "evaluated", "evaluating"),
    "determine": ("determine", "determines", "determined", "determined", "determining"),
    "explain": ("explain", "explains", "explained", "explained", "explaining"),
    "assess": ("assess", "assesses", "assessed", "assessed", "assessing"),
    "impair": ("impair", "impairs", "impaired", "impaired", "impairing"),
    "improve": ("improve", "improves", "improved", "improved", "improving"),
    "assume": ("assume", "assumes", "assumed", "assumed", "assuming"),
    "cause": ("cause", "causes", "caused", "caused", "causing"),
    "consider": ("consider", "considers", "considered", "considered", "considering"),
    "analyze": ("analyze", "analyzes", "analyzed", "analyzed", "analyzing"),
    "examine": ("examine", "examines", "examined", "examined", "examining"),
    "compare": ("compare", "compares", "compared", "compared", "comparing"),
    "simulate": ("simulate", "simulates", "simulated", "simulated", "simulating"),
    "calculate": ("calculate", "calculates", "calculated", "calculated", "calculating"),
    "observe": ("observe", "observes", "observed", "observed", "observing"),
    "recommend": ("recommend", "recommends", "recommended", "recommended", "recommending"),
    "illustrate": ("illustrate", "illustrates", "illustrated", "illustrated", "illustrating"),
    "demonstrate": ("demonstrate", "demonstrates", "demonstrated", "demonstrated", "demonstrating"),
    "summarize": ("summarize", "summarizes", "summarized", "summarized", "summarizing"),
    "confirm": ("confirm", "confirms", "confirmed", "confirmed", "confirming"),
    "verify": ("verify", "verifies", "verified", "verified", "verifying"),
    "predict": ("predict", "predicts", "predicted", "predicted", "predicting"),
    "select": ("select", "selects", "selected", "selected", "selecting"),
    "modify": ("modify", "modifies", "modified", "modified", "modifying"),
    "reduce": ("reduce", "reduces", "reduced", "reduced", "reducing"),
    "indicate": ("indicate", "indicates", "indicated", "indicated", "indicating"),
    "measure": ("measure", "measures", "measured", "measured", "measuring"),
    "validate": ("validate", "validates", "validated", "validated", "validating"),
    "classify": ("classify", "classifies", "classified", "classified", "classifying"),
    "identify": ("identify", "identifies", "identified", "identified", "identifying"),
    "implement": ("implement", "implements", "implemented", "implemented", "implementing"),
    "formulate": ("formulate", "formulates", "formulated", "formulated", "formulating"),
}

_LV_FORM_INDEX = {
    # base -> 0, 3sg -> 1, past/part -> 2, gerund -> 4
    "conduct": 0, "conducts": 1, "conducted": 2, "conducting": 4,
    "perform": 0, "performs": 1, "performed": 2, "performing": 4,
    "carry out": 0, "carries out": 1, "carried out": 2, "carrying out": 4,
    "undertake": 0, "undertakes": 1, "undertook": 2, "undertaken": 3, "undertaking": 4,
    "make": 0, "makes": 1, "made": 2, "making": 4,
    "provide": 0, "provides": 1, "provided": 2, "providing": 4,
    "give": 0, "gives": 1, "gave": 2, "given": 3, "giving": 4,
    "offer": 0, "offers": 1, "offered": 2, "offering": 4,
    "have": 0, "has": 1, "had": 2, "having": 4,
    "exert": 0, "exerts": 1, "exerted": 2, "exerting": 4,
    "take": 0, "takes": 1, "took": 2, "taken": 3, "taking": 4,
    "achieve": 0, "achieves": 1, "achieved": 2, "achieving": 4,
    "serve": 0, "serves": 1, "served": 2, "serving": 4,
}

_LV_ACTION_PAT = (
    r"conduct(?:s|ed|ing)?|perform(?:s|ed|ing)?|carr(?:y|ies|ied|ying)\s+out|"
    r"undertak(?:e|es|ing)|undertook|undertaken"
)
_LV_MAKE_PAT = r"mak(?:e|es|ing)|made"
_LV_PROV_PAT = r"provid(?:e|es|ed|ing)|giv(?:e|es|en|ing)|gave|offer(?:s|ed|ing)?"
_LV_HAVE_PAT = r"hav(?:e|ing)|has|had|exert(?:s|ed|ing)?"
_LV_TAKE_PAT = r"tak(?:e|es|en|ing)|took"
_LV_ACH_PAT = r"achiev(?:e|es|ed|ing)"

# (lead_verb_pat, tail_pat, target_verb_key, suffix_after_verb, reason)
_ZOMBIE_NOMINAL_SPECS = [
    (_LV_ACTION_PAT, r"(?:an?|the)\s+investigation\s+(?:of|into)", "investigate", "",
     "Replace zombie-noun nominalization with the direct action verb 'investigate'."),
    (_LV_ACTION_PAT, r"(?:an?|the)\s+evaluation\s+of", "evaluate", "",
     "Replace nominalization with the direct action verb 'evaluate'."),
    (_LV_MAKE_PAT, r"(?:an?|the)\s+determination\s+of", "determine", "",
     "Replace 'make a determination of' with the concise action verb 'determine'."),
    (_LV_PROV_PAT, r"(?:an?|the)\s+explanation\s+(?:of|for)", "explain", "",
     "Replace 'provide an explanation of' with the direct verb 'explain'."),
    (_LV_ACTION_PAT + "|" + _LV_MAKE_PAT, r"(?:an?|the)\s+assessment\s+of", "assess", "",
     "Replace nominalization with the direct action verb 'assess'."),
    (_LV_HAVE_PAT, r"a\s+(?:detrimental|deleterious|harmful|adverse|negative)\s+(?:effect|impact)\s+(?:on|upon)", "impair", "",
     "Replace wordy light-verb nominalization ('have a detrimental effect on') with 'impair'."),
    (_LV_HAVE_PAT, r"a\s+(?:beneficial|favorable|favourable|positive)\s+(?:effect|impact)\s+(?:on|upon)", "improve", "",
     "Replace wordy light-verb nominalization ('have a beneficial effect on') with 'improve'."),
    (_LV_MAKE_PAT, r"(?:an?|the)\s+assumption\s+that", "assume", " that",
     "Replace 'make an assumption that' with concise 'assume that'."),
    (r"giv(?:e|es|en|ing)|gave", r"rise\s+to", "cause", "",
     "Replace indirect 'give rise to' with the direct causal verb 'cause'."),
    (_LV_TAKE_PAT, r"into\s+(?:account|consideration)(?=\s+(?:the|a|an|this|these|that|those|all|both|each|our|their|its|[A-Za-z]{4,}))", "consider", "",
     "Replace 'take into account/consideration' with the single verb 'consider'."),
    (_LV_ACTION_PAT, r"(?:an?|the)\s+analysis\s+of", "analyze", "",
     "Replace nominalization with the direct action verb 'analyze'."),
    (_LV_ACTION_PAT, r"(?:an?|the)\s+examination\s+of", "examine", "",
     "Replace nominalization with the direct action verb 'examine'."),
    (_LV_ACTION_PAT + "|" + _LV_MAKE_PAT, r"(?:an?|the)\s+comparison\s+(?:of|between)", "compare", "",
     "Replace nominalization with the direct action verb 'compare'."),
    (_LV_ACTION_PAT, r"(?:an?|the)\s+simulation\s+of", "simulate", "",
     "Replace nominalization with the direct action verb 'simulate'."),
    (_LV_ACTION_PAT + "|" + _LV_MAKE_PAT, r"(?:an?|the)\s+calculation\s+of", "calculate", "",
     "Replace nominalization with the direct action verb 'calculate'."),
    (_LV_MAKE_PAT, r"(?:an?|the)\s+observation\s+that", "observe", " that",
     "Replace 'make an observation that' with 'observe that'."),
    (_LV_MAKE_PAT, r"(?:an?|the)\s+recommendation\s+that", "recommend", " that",
     "Replace 'make a recommendation that' with 'recommend that'."),
    (_LV_PROV_PAT, r"(?:an?|the)\s+illustration\s+of", "illustrate", "",
     "Replace 'provide an illustration of' with 'illustrate'."),
    (_LV_PROV_PAT, r"(?:an?|the)\s+demonstration\s+of", "demonstrate", "",
     "Replace 'provide a demonstration of' with 'demonstrate'."),
    (_LV_PROV_PAT, r"(?:an?|the)\s+summary\s+of", "summarize", "",
     "Replace 'provide a summary of' with 'summarize'."),
    (_LV_PROV_PAT, r"(?:(?:an?|the)\s+)?confirmation\s+of", "confirm", "",
     "Replace 'provide confirmation of' with 'confirm'."),
    (_LV_PROV_PAT, r"(?:(?:an?|the)\s+)?verification\s+of", "verify", "",
     "Replace 'provide verification of' with 'verify'."),
    (_LV_MAKE_PAT, r"(?:an?|the)\s+prediction\s+of", "predict", "",
     "Replace 'make a prediction of' with 'predict'."),
    (_LV_MAKE_PAT, r"(?:an?|the)\s+selection\s+of", "select", "",
     "Replace 'make a selection of' with 'select'."),
    (_LV_MAKE_PAT, r"(?:an?|the)\s+modification\s+(?:to|of)", "modify", "",
     "Replace 'make a modification to' with 'modify'."),
    (_LV_ACH_PAT, r"(?:an?|the)\s+improvement\s+(?:in|of)", "improve", "",
     "Replace 'achieve an improvement in' with 'improve'."),
    (_LV_ACH_PAT, r"(?:an?|the)\s+reduction\s+(?:in|of)", "reduce", "",
     "Replace 'achieve a reduction in' with 'reduce'."),
    (r"serv(?:e|es|ed|ing)", r"as\s+an\s+indication\s+of", "indicate", "",
     "Replace 'serve as an indication of' with 'indicate'."),
    (_LV_ACTION_PAT + "|" + _LV_MAKE_PAT, r"(?:an?|the)\s+measurement\s+of", "measure", "",
     "Replace nominalization with the direct action verb 'measure'."),
    (_LV_ACTION_PAT, r"(?:an?|the)\s+validation\s+of", "validate", "",
     "Replace nominalization with the direct action verb 'validate'."),
    (_LV_ACTION_PAT, r"(?:an?|the)\s+classification\s+of", "classify", "",
     "Replace nominalization with the direct action verb 'classify'."),
    (_LV_ACTION_PAT + "|" + _LV_MAKE_PAT, r"(?:an?|the)\s+identification\s+of", "identify", "",
     "Replace nominalization with the direct action verb 'identify'."),
    (_LV_ACTION_PAT, r"(?:an?|the)\s+implementation\s+of", "implement", "",
     "Replace nominalization with the direct action verb 'implement'."),
    (_LV_ACTION_PAT + "|" + _LV_MAKE_PAT, r"(?:an?|the)\s+formulation\s+of", "formulate", "",
     "Replace nominalization with the direct action verb 'formulate'."),
]

ZOMBIE_NOMINAL_RULES = [
    (re.compile(r"\b(?P<lv>" + lv + r")\s+" + tail + r"\b", re.I), target, suf, rsn)
    for lv, tail, target, suf, rsn in _ZOMBIE_NOMINAL_SPECS
]

# 32+ Redundant Pleonasms & Wordy Phrases -> Crisp Scholarly Equivalent
_PLEONASM_SPECS = [
    (r"\bpast\s+history\b", "history", "'History' already refers to the past; drop redundant 'past'."),
    (r"\bpast\s+(experiences?)\b", r"\1", "'Experience' already refers to prior events; 'past' is redundant."),
    (r"\bfuture\s+(plans?)\b", r"\1", "'Plans' inherently concern the future; drop redundant 'future'."),
    (r"\bfuture\s+(prospects?)\b", r"\1", "'Prospects' inherently refer to the future."),
    (r"\bend\s+(results?)\b", r"\1", "'Result' already denotes an outcome; drop redundant 'end'."),
    (r"\bfinal\s+(outcomes?)\b", r"\1", "'Outcome' already denotes the final state; drop 'final'."),
    (r"\bfinal\s+(conclusions?)\b", r"\1", "'Conclusion' is already final; drop redundant 'final'."),
    (r"\b(?:completely|totally|entirely|utterly)\s+(eliminat(?:e|es|ed|ing))\b", r"\1",
     "'Eliminate' means remove completely; the intensifier is redundant."),
    (r"\bin\s+close\s+proximity\s+to\b", "near", "'In close proximity to' is wordy; 'near' says the same concisely."),
    (r"\bclose\s+proximity\b", "proximity", "'Proximity' already means closeness; 'close' is redundant."),
    (r"\bbasic\s+(fundamentals?)\b", r"\1", "'Fundamentals' are inherently basic; drop 'basic'."),
    (r"\bbasic\s+(essentials?)\b", r"\1", "'Essentials' are inherently basic; drop 'basic'."),
    (r"\beach\s+and\s+every\b", "each", "'Each and every' is a redundant doublet; write 'each'."),
    (r"\bfirst\s+and\s+foremost\b", "first", "'First and foremost' is a redundant doublet; write 'first'."),
    (r"\bprior\s+to\b", "before", "Write concise 'before' instead of formalistic 'prior to'."),
    (r"\bsubsequent\s+to\b", "after", "Write concise 'after' instead of 'subsequent to'."),
    (r"\bin\s+the\s+event\s+that\b", "if", "Replace four-word 'in the event that' with 'if'."),
    (r"\bin\s+light\s+of\s+the\s+fact\s+that\b", "because", "Replace six-word causal filler 'in light of the fact that' with 'because'."),
    (r"\b(?:due|owing)\s+to\s+the\s+fact\s+that\b", "because", "Replace wordy 'due/owing to the fact that' with 'because'."),
    (r"\bon\s+account\s+of\s+the\s+fact\s+that\b", "because", "Replace wordy causal phrase with 'because'."),
    (r"\bat\s+the\s+present\s+time\b", "currently", "Replace 'at the present time' with 'currently'."),
    (r"\bat\s+this\s+point\s+in\s+time\b", "currently", "Replace 'at this point in time' with 'currently'."),
    (r"\bfor\s+the\s+purpose\s+of\b", "for", "Replace 'for the purpose of' with 'for'."),
    (r"\bin\s+order\s+to\b", "to", "Replace 'in order to' with direct 'to'."),
    (r"\btrue\s+(facts?)\b", r"\1", "Facts are true by definition; drop redundant 'true'."),
    (r"\bexact\s+same\b", "same", "'Same' already expresses identity; 'exact' is redundant."),
    (r"\bmutual\s+cooperation\b", "cooperation", "'Cooperation' is inherently mutual."),
    (r"\bconsensus\s+of\s+opinion\b", "consensus", "'Consensus' already means collective agreement of opinion."),
    (r"\b(join(?:s|ed|ing)?)\s+together\b", r"\1", "'Join' already means bring together; drop 'together'."),
    (r"\b(merg(?:e|es|ed|ing))\s+together\b", r"\1", "'Merge' already means combine together; drop 'together'."),
    (r"\b(repeat(?:s|ed|ing)?)\s+again\b", r"\1", "'Repeat' already means do again; drop 'again'."),
    (r"\badvance\s+planning\b", "planning", "'Planning' occurs in advance by definition."),
    (r"\bunexpected\s+(surprises?)\b", r"\1", "A surprise is unexpected by definition."),
    (r"\bsum\s+total\b", "total", "'Sum total' is redundant; write 'total'."),
    (r"\bbrief\s+summary\b", "summary", "A summary is concise by definition; drop 'brief'."),
    (r"\boverall\s+quality\s+of\s+life\b", "quality of life", "'Quality of life' is already holistic; drop redundant 'overall'."),
    (r"\bcan\s+effectively\s+([a-z]{3,})\b", r"can \1", "Drop redundant adverb 'effectively' after modal 'can'."),
    (r"\benhances\s+overall\b", "improves", "Replace redundant 'enhances overall' with direct 'improves'."),
    (r"\benhance\s+overall\b", "improve", "Replace redundant 'enhance overall' with direct 'improve'."),
    (r"\benhancing\s+overall\b", "improving", "Replace redundant 'enhancing overall' with direct 'improving'."),
    (r"\benhanced\s+overall\b", "improved", "Replace redundant 'enhanced overall' with direct 'improved'."),
    (r"\bin\s+the\s+(?:realm|sphere|landscape)\s+of\b", "in", "Replace four-word 'in the realm/sphere/landscape of' with direct 'in'."),
    (r"\ba\s+(?:myriad|plethora)\s+of\b", "many", "Replace inflated 'a myriad/plethora of' with 'many'."),
]

PLEONASM_RULES = [
    (re.compile(pat, re.I), repl, rsn) for pat, repl, rsn in _PLEONASM_SPECS
]


# --- 2.3 Pillar 3: Engagement (Word Echo, Monotonous Openers, Stock Clichés) ---

# Domain/structural technical nouns exempted from word-echo alerts so unavoidable
# scientific terms (e.g., "equation", "patient", "protein", "temperature") are never nagged.
ECHO_TECHNICAL_EXEMPT = set(
    "equation equations section sections chapter chapters theorem theorems corollary lemma "
    "figure figures table tables appendix supplementary dataset datasets database databases "
    "patient patients subject subjects cohort cohorts clinical sample samples specimen specimens "
    "protein proteins peptide peptides receptor receptors antibody antibodies antigen antigens "
    "molecule molecules molecular cellular reaction reactions catalyst catalytic kinetics "
    "pressure velocity temperature concentration viscosity Reynolds Nusselt Prandtl Mach "
    "boundary boundaries condition conditions solution solutions numerical analytical "
    "function functions variable variables parameter parameters coefficient coefficients "
    "gradient gradients matrix matrices tensor tensors vector vectors eigenvalue eigenvalues "
    "network networks neural layer layers attention transformer convolution convolutional "
    "training validation testing accuracy precision sensitivity specificity baseline baselines "
    "algorithm algorithms feature features channel channels signal signals frequency frequencies "
    "electrode electrodes voltage current impedance resistance capacitance sensor sensors "
    "between through without against because although whereas however therefore".split()
)

_STOCK_CLICHE_SPECS = [
    (r"\b(?:serves?|stands?)\s+as\s+a\s+cornerstone\s+(?:for|of)\s+bridging\s+the\s+gap\s+between\b", "helps connect", None,
     "Replace stacked metaphor 'serves as a cornerstone for bridging the gap between' with direct 'helps connect'."),
    (r"\b(?:serves|stands|serve|stand)\s+as\s+a\s+cornerstone\s+(?:for|of)\b", None,
     {"serves": "forms the basis for", "stands": "forms the basis for", "serve": "form the basis for", "stand": "form the basis for"},
     "Replace the stock metaphor 'serves/stands as a cornerstone for' with 'forms the basis for'."),
    (r"\bbridg(?:e|es|ed|ing)\s+the\s+gap\s+between\b", None,
     {"bridge": "connect", "bridges": "connects", "bridged": "connected", "bridging": "connecting"},
     "Replace the stock metaphor 'bridge the gap between' with direct 'connect'."),
    (r"\bnavigat(?:e|es|ed|ing)\s+the\s+(?:complex\s+|intricate\s+|evolving\s+)?(?:landscape|field|realm|terrain|challenges|complexities)\s+of\b", None,
     {"navigate": "address", "navigates": "addresses", "navigated": "addressed", "navigating": "addressing"},
     "Replace figurative 'navigate the landscape/complexities of' with direct 'address'."),
    (r"\bmodern\s+healthcare\s+ecosystems\b", "clinical care", None,
     "Replace corporate buzzword 'modern healthcare ecosystems' with 'clinical care'."),
    (r"\bhealthcare\s+ecosystems\b", "healthcare systems", None,
     "Replace buzzword 'healthcare ecosystems' with 'healthcare systems'."),
    (r"\bactionable\s+clinical\s+insights\b", "clinical decisions", None,
     "Replace buzzword 'actionable clinical insights' with concrete 'clinical decisions'."),
    (r"\bactionable\s+insights\b", "practical findings", None,
     "Replace buzzword 'actionable insights' with concrete 'practical findings'."),
    (r"\bnext-generation\b", "modern", None,
     "Replace promotional 'next-generation' with neutral scholarly 'modern'."),
    (r"\b(?:is|are)\s+poised\s+to\b", "can", None,
     "Replace promotional 'is/are poised to' with direct 'can'."),
    (r"\bpav(?:e|es|ed|ing)\s+the\s+way\s+for\b", None,
     {"pave": "enable", "paves": "enables", "paved": "enabled", "paving": "enabling"},
     "Replace the stock metaphor 'pave the way for' with direct 'enable'."),
    (r"\bshed(?:s|ding)?\s+light\s+on\b", None,
     {"shed": "clarify", "sheds": "clarifies", "shedding": "clarifying"},
     "Replace the stock metaphor 'shed light on' with 'clarify'."),
    (r"\bdelv(?:e|es|ed|ing)\s+(?:deeper\s+)?into\b", None,
     {"delve": "examine", "delves": "examines", "delved": "examined", "delving": "examining"},
     "Replace overused 'delve into' with 'examine'."),
    (r"\bplay(?:s|ed|ing)?\s+an?\s+(?:pivotal|crucial|vital|key|critical|significant|central|major|fundamental|indispensable)\s+role\s+in\b", None,
     {"play": "are central to", "plays": "is central to", "played": "was central to", "playing": "being central to"},
     "Replace the stock template 'plays a crucial/pivotal role in' with concise 'is central to'."),
    (r"\ba\s+wide\s+(?:array|range|variety)\s+of\b", "diverse", None,
     "Replace the stock phrase 'a wide array/range/variety of' with 'diverse'."),
    (r"\bby\s+(?:leveraging|harnessing)\b", "using", None,
     "Replace promotional 'by leveraging/harnessing' with direct 'using'."),
]

STOCK_CLICHE_RULES = [
    (re.compile(pat, re.I), fixed_repl, vmap, rsn)
    for pat, fixed_repl, vmap, rsn in _STOCK_CLICHE_SPECS
]


# --- 2.4 Pillar 4: Delivery & Academic Tone (Colloquialisms, Hyperbole, Hedges) ---

_COLLOQUIAL_SPECS = [
    (r"\ba\s+lot\s+of(?=\s+[A-Za-z]{3,}s\b(?<!ss\b)(?<!us\b)(?<!is\b))", "numerous", None,
     "Replace colloquial 'a lot of' before plural nouns with formal scholarly 'numerous'."),
    (r"\ba\s+lot\s+of\b", "substantial", None,
     "Replace colloquial 'a lot of' with formal scholarly 'substantial'."),
    (r"\blots\s+of\b", "numerous", None,
     "Replace colloquial 'lots of' with formal scholarly 'numerous'."),
    (r"(?<!\ba\s)(?<!\ban\s)(?<!\bthe\s)(?<!\bthis\s)(?<!\bthat\s)(?<!\bwhat\s)(?<!\bwhich\s)(?<!\bsame\s)(?<!\bany\s)\bkind\s+of\b(?!\s+(?:model|method|data|system|cell|tissue|fluid|sensor|network|problem|function|material|structure|behavior|behaviour|error|distribution|device)\b)",
     "somewhat", None,
     "Replace informal adverbial 'kind of' with 'somewhat' in scholarly prose."),
    (r"(?<!\ba\s)(?<!\ban\s)(?<!\bthe\s)(?<!\bthis\s)(?<!\bthat\s)(?<!\bwhat\s)(?<!\bwhich\s)(?<!\bsame\s)(?<!\bany\s)\bsort\s+of\b(?!\s+(?:model|method|data|system|cell|tissue|fluid|sensor|network|problem|function|material|structure|behavior|behaviour|error|distribution|device)\b)",
     "somewhat", None,
     "Replace informal adverbial 'sort of' with 'somewhat' in scholarly prose."),
    (r"\b(find|finds|found|finding)\s+out\b", None,
     {"find": "determine", "finds": "determines", "found": "determined", "finding": "determining"},
     "Prefer formal 'determine' over conversational phrasal verb 'find out'."),
    (r"\b(look|looks|looked|looking)\s+into\b", None,
     {"look": "examine", "looks": "examines", "looked": "examined", "looking": "examining"},
     "Prefer formal 'examine' over conversational phrasal verb 'look into'."),
    (r"\b(point|points|pointed|pointing)\s+out\b", None,
     {"point": "note", "points": "notes", "pointed": "noted", "pointing": "noting"},
     "Prefer concise scholarly 'note' over conversational 'point out'."),
    (r"\b(show|shows|showed|shown|showing)\s+up\b", None,
     {"show": "appear", "shows": "appears", "showed": "appeared", "shown": "appeared", "showing": "appearing"},
     "Prefer formal 'appear' over conversational 'show up'."),
    (r"\b(get|gets|got|getting)\s+rid\s+of\b", None,
     {"get": "eliminate", "gets": "eliminates", "got": "eliminated", "getting": "eliminating"},
     "Replace colloquial 'get rid of' with formal 'eliminate'."),
    (r"\b(come|comes|came|coming)\s+up\s+with\b", None,
     {"come": "develop", "comes": "develops", "came": "developed", "coming": "developing"},
     "Prefer formal 'develop' or 'formulate' over conversational 'come up with'."),
    (r"\bkeep\s+track\s+of\b", "monitor", None,
     "Prefer concise scholarly 'monitor' over conversational 'keep track of'."),
    (r"\b(?<!Big\s)big\b(?!\s+(?:data|bang|O|endian)\b)", "substantial", None,
     "Prefer precise 'substantial' or 'large' over informal 'big' in academic writing."),
    (r"\bhuge\b", "substantial", None,
     "Prefer measured scholarly 'substantial' over conversational 'huge'."),
    (r"\bpretty\s+(good|high|low|large|small|clear|strong|fast|slow|accurate|similar|simple)\b", r"fairly \1", None,
     "Replace colloquial qualifier 'pretty' with measured 'fairly'."),
]

COLLOQUIAL_RULES = [
    (re.compile(pat), fixed_repl, vmap, rsn) if "Big" in pat else (re.compile(pat, re.I), fixed_repl, vmap, rsn)
    for pat, fixed_repl, vmap, rsn in _COLLOQUIAL_SPECS
]

_OVERCLAIMING_SPECS = [
    (r"\b(prove|proves|proved|proving)\s+beyond\s+a\s+shadow\s+of\s+a\s+doubt\b", None,
     {"prove": "demonstrate", "proves": "demonstrates", "proved": "demonstrated", "proving": "demonstrating"},
     "Empirical studies demonstrate evidence within uncertainty bounds rather than proving 'beyond a shadow of a doubt'."),
    (r"\bbeyond\s+a\s+shadow\s+of\s+a\s+doubt\b", "conclusively", None,
     "Avoid rhetorical hyperbole ('beyond a shadow of a doubt') in scholarly reporting."),
    (r"\bundeniably\b", "notably", None,
     "Replace rhetorical certainty marker 'undeniably' with measured 'notably'."),
    (r"\birrefutably\b", "consistently", None,
     "Replace absolute claim 'irrefutably' with evidence-grounded 'consistently'."),
    (r"\bunquestionably\b", "notably", None,
     "Replace absolute claim 'unquestionably' with measured 'notably'."),
    (r"\bindisputably\b", "consistently", None,
     "Replace absolute claim 'indisputably' with measured 'consistently'."),
    (r"\bgroundbreaking\b", "novel", None,
     "Replace promotional 'groundbreaking' with objective scholarly 'novel'."),
    (r"\brevolutionary\b", "substantive", None,
     "Replace promotional 'revolutionary' with objective 'substantive'."),
    (r"\bgame-?changing\b", "substantive", None,
     "Replace promotional 'game-changing' with objective 'substantive'."),
    (r"\bmiraculous\b", "remarkable", None,
     "Avoid non-scientific hyperbole ('miraculous'); use 'remarkable' or state the effect size."),
]

OVERCLAIMING_RULES = [
    (re.compile(pat, re.I), fixed_repl, vmap, rsn)
    for pat, fixed_repl, vmap, rsn in _OVERCLAIMING_SPECS
]

_STACKED_HEDGE_SPECS = [
    (r"\bmay\s+possibly\b", "may", "Redundant stacked hedge: 'may' already expresses possibility."),
    (r"\bmight\s+perhaps\b", "might", "Redundant stacked hedge: 'might' already expresses tentativeness."),
    (r"\bmight\s+possibly\b", "might", "Redundant stacked hedge: 'might' already expresses possibility."),
    (r"\bcould\s+potentially\b", "could", "Redundant stacked hedge: 'could' already expresses potential."),
    (r"\bcould\s+possibly\b", "could", "Redundant stacked hedge: 'could' already expresses possibility."),
    (r"\bcan\s+potentially\b", "could", "Replace stacked 'can potentially' with concise modal 'could'."),
    (r"\bmay\s+potentially\b", "may", "Redundant stacked hedge: 'may' already expresses possibility."),
    (r"\bperhaps\s+might\b", "might", "Redundant stacked hedge: keep a single modal 'might'."),
]

STACKED_HEDGE_RULES = [
    (re.compile(pat, re.I), repl, rsn) for pat, repl, rsn in _STACKED_HEDGE_SPECS
]


# ==============================================================================
# 3. CUSTOM GRAMMARLY-PRO RULE EXECUTION ON SHIELDED PROSE
# ==============================================================================

def _valid_frozen_span(doc, fstart, fend, repl_frozen):
    """Verify [fstart, fend) lies strictly outside protected tokens and preserves token order."""
    pe = _pe()
    if fstart < 0 or fend > len(doc.frozen) or fend <= fstart:
        return False
    if doc.inside_token(fstart) or doc.inside_token(fend):
        return False
    orig_slice = doc.frozen[fstart:fend]
    if repl_frozen:
        if pe.TOKEN_RE.findall(orig_slice) != pe.TOKEN_RE.findall(repl_frozen):
            return False
        stripped = pe.TOKEN_RE.sub("", repl_frozen)
        if "@@TPX" in stripped or re.search(r"[\\{}$%]", stripped):
            return False
        if repl_frozen == orig_slice:
            return False
    else:
        # Advisory-only span should still be pure prose (no raw token boundary slicing)
        if pe.TOKEN_RE.search(orig_slice):
            return False
    return True


def _run_custom_grammarly_rules(doc, sentences, goals, sp_variety="us", sp_ize="z"):
    """Run all 95+ Grammarly-Pro scholarly rules strictly on shielded prose sentences."""
    pe = _pe()
    is_formal = (goals.get("formality") == "formal")
    raw_cards = []

    def add_card(pillar, cat, sev, fstart, fend, repl_frozen, reason, auto):
        if not _valid_frozen_span(doc, fstart, fend, repl_frozen):
            return
        ostart = doc.to_orig(fstart)
        oend = doc.to_orig(fend)
        if ostart < 0 or oend > len(doc.tex) or oend <= ostart:
            return
        before = doc.tex[ostart:oend]
        after = doc.unfreeze(repl_frozen) if repl_frozen else ""
        if after and after == before:
            return
        raw_cards.append({
            "pillar": pillar,
            "category": cat,
            "category_label": CUSTOM_CATEGORY_LABELS.get(cat, cat.replace("_", " ").title()),
            "severity": sev,
            "line": doc.line_of(ostart),
            "start": ostart,
            "end": oend,
            "before": before,
            "after": after,
            "reason": reason,
            "auto": bool(auto and bool(after)),
            "source": "grammarly_pro",
        })

    # Sentence-level Correctness, Clarity, Engagement clichés, and Delivery rules
    for s in sentences:
        t = s.text
        off = s.start

        # 1. Correctness: confused pairs & classical plurals
        for rx, repl_t, cat, sev, rsn, formal_only in CORRECTNESS_PAIR_RULES:
            for m in rx.finditer(t):
                if cat != "correlative_pair" and "@@TPX" in m.group(0):
                    continue
                expanded = m.expand(repl_t)
                rep = _match_case(m.group(0), expanded)
                auto_flag = is_formal if formal_only else True
                sev_eff = sev if (not formal_only or is_formal) else "info"
                add_card("correctness", cat, sev_eff, off + m.start(), off + m.end(), rep, rsn, auto_flag)

        # 2. Correctness: attributive compound-modifier hyphens
        for rx, repl_t, rsn in COMPOUND_HYPHEN_RULES:
            for m in rx.finditer(t):
                if "@@TPX" in m.group(0):
                    continue
                # Skip if preceded by an adverb ending in -ly (e.g. "nearly real time") or hyphen
                if m.start() > 0 and t[m.start() - 1] == "-":
                    continue
                expanded = m.expand(repl_t)
                rep = _match_case(m.group(0), expanded)
                add_card("correctness", "compound_hyphen", "warning", off + m.start(), off + m.end(), rep, rsn, True)

        # 3. Correctness: doubled punctuation & doubled words
        for m in DOUBLED_PUNCT_RE.finditer(t):
            g = m.group(0)
            add_card("correctness", "doubled_punctuation", "error", off + m.start(), off + m.end(),
                     g[0], "Remove accidental doubled punctuation '%s'." % g, True)
        for m in DOUBLED_WORD_RE.finditer(t):
            w1 = m.group(1)
            add_card("correctness", "doubled_word", "error", off + m.start(), off + m.end(),
                     w1, "Remove accidental repeated word '%s'." % m.group(0), True)

        # 4. Clarity: 34+ zombie-noun nominalizations
        for rx, target, suf, rsn in ZOMBIE_NOMINAL_RULES:
            for m in rx.finditer(t):
                if "@@TPX" in m.group(0):
                    continue
                lv_raw = re.sub(r"\s+", " ", m.group("lv").lower().strip())
                f_idx = _LV_FORM_INDEX.get(lv_raw, 0)
                forms = _INFLECT[target]
                verb_out = forms[min(f_idx, len(forms) - 1)]
                if sp_ize == "s":
                    verb_out = re.sub(r"iz(e|es|ed|ing)$", r"is\1", verb_out)
                if sp_variety == "british":
                    verb_out = re.sub(r"yz(e|es|ed|ing)$", r"ys\1", verb_out)
                rep = _match_case(m.group(0), verb_out + suf)
                add_card("clarity", "nominalisation", "warning", off + m.start(), off + m.end(), rep, rsn, True)

        # 5. Clarity: 35+ redundant pleonasms
        for rx, repl_t, rsn in PLEONASM_RULES:
            for m in rx.finditer(t):
                if "@@TPX" in m.group(0):
                    continue
                expanded = m.expand(repl_t)
                rep = _match_case(m.group(0), expanded)
                add_card("clarity", "pleonasm", "warning", off + m.start(), off + m.end(), rep, rsn, True)

        # 6. Engagement: stock phrases
        for rx, fixed_repl, vmap, rsn in STOCK_CLICHE_RULES:
            for m in rx.finditer(t):
                if "@@TPX" in m.group(0):
                    continue
                g0 = m.group(0)
                if fixed_repl is not None:
                    expanded = m.expand(fixed_repl) if "\\" in fixed_repl else fixed_repl
                    rep = _match_case(g0, expanded)
                else:
                    first_w = g0.split()[0].lower()
                    mapped = vmap.get(first_w)
                    if not mapped:
                        continue
                    rep = _match_case(g0, mapped)
                add_card("engagement", "stock_cliche", "warning", off + m.start(), off + m.end(), rep, rsn, True)

        # 7. Delivery: colloquial -> scholarly register
        for rx, fixed_repl, vmap, rsn in COLLOQUIAL_RULES:
            for m in rx.finditer(t):
                if "@@TPX" in m.group(0):
                    continue
                g0 = m.group(0)
                if fixed_repl is not None:
                    rep = _match_case(g0, m.expand(fixed_repl))
                else:
                    first_w = m.group(1).lower()
                    mapped = vmap.get(first_w)
                    if not mapped:
                        continue
                    rep = _match_case(g0, mapped)
                add_card("delivery", "academic_register", "warning" if is_formal else "info",
                         off + m.start(), off + m.end(), rep, rsn, is_formal)

        # 8. Delivery: overclaiming / hyperbole
        for rx, fixed_repl, vmap, rsn in OVERCLAIMING_RULES:
            for m in rx.finditer(t):
                if "@@TPX" in m.group(0):
                    continue
                g0 = m.group(0)
                if fixed_repl is not None:
                    expanded = m.expand(fixed_repl) if "\\" in fixed_repl else fixed_repl
                    rep = _match_case(g0, expanded)
                else:
                    first_w = m.group(1).lower()
                    mapped = vmap.get(first_w)
                    if not mapped:
                        continue
                    rep = _match_case(g0, mapped)
                add_card("delivery", "overclaiming", "warning", off + m.start(), off + m.end(), rep, rsn, True)

        # 9. Delivery: stacked weak hedges
        for rx, repl_t, rsn in STACKED_HEDGE_RULES:
            for m in rx.finditer(t):
                if "@@TPX" in m.group(0):
                    continue
                rep = _match_case(m.group(0), repl_t)
                add_card("delivery", "stacked_hedge", "info", off + m.start(), off + m.end(), rep, rsn, True)

    # Paragraph-level Engagement Detectors:
    # (A) Monotonous 3-sentence identical starter detector (auto=False advisory card)
    # (B) Sliding-window word-echo detector: non-technical content words >= 7 chars
    #     repeated >= 3 times within 45 prose words (auto=False advisory card)
    by_para = {}
    for s in sentences:
        by_para.setdefault(s.para, []).append(s)

    word_rx = re.compile(r"[A-Za-z]{2,}(?:-[A-Za-z]+)*")
    for _p_id, p_sents in sorted(by_para.items()):
        # (A) Monotonous 3-sentence identical starter
        starters = []
        for s in p_sents:
            # Find first real prose word not inside @@TPX...@@
            cleaned = pe.TOKEN_RE.sub(" ", s.text)
            mw = word_rx.search(cleaned)
            if not mw:
                starters.append(None)
                continue
            # Locate exact offset in s.text (same char positions because TOKEN_RE is replaced only in cleaned?
            # Wait: TOKEN_RE has length 15 ("@@TPX000000@@"), so replace each token with 15 spaces!)
            masked_same_len = pe.TOKEN_RE.sub(lambda mt: " " * (mt.end() - mt.start()), s.text)
            mw2 = word_rx.search(masked_same_len)
            if mw2:
                starters.append((mw2.group(0).lower(), s.start + mw2.start(), s.start + mw2.end(), mw2.group(0)))
            else:
                starters.append(None)

        flagged_starter_words = set()
        for idx in range(2, len(starters)):
            st0, st1, st2 = starters[idx - 2], starters[idx - 1], starters[idx]
            if st0 and st1 and st2 and st0[0] == st1[0] == st2[0]:
                if st2[0] in flagged_starter_words:
                    continue
                flagged_starter_words.add(st2[0])
                add_card(
                    "engagement",
                    "monotonous_starter",
                    "info",
                    st2[1],
                    st2[2],
                    "",
                    "Three consecutive sentences open with '%s'; vary clause openings to keep scholarly prose engaging." % st2[3],
                    False,
                )

        # (B) Sliding-window word-echo detector (>= 7 chars, >= 3 times in 45-word window)
        para_tokens = []
        for s in p_sents:
            masked_same_len = pe.TOKEN_RE.sub(lambda mt: " " * (mt.end() - mt.start()), s.text)
            for mw in word_rx.finditer(masked_same_len):
                para_tokens.append((mw.group(0).lower(), s.start + mw.start(), s.start + mw.end(), mw.group(0)))

        echoed_in_para = set()
        for i, (w_low, fs, fe, w_orig) in enumerate(para_tokens):
            if len(w_low) < 7 or "-" in w_low:
                continue
            if w_low in ECHO_TECHNICAL_EXEMPT or w_low in echoed_in_para:
                continue
            win_lo = max(0, i - 44)
            matches_in_win = [k for k in range(win_lo, i + 1) if para_tokens[k][0] == w_low]
            if len(matches_in_win) >= 3:
                echoed_in_para.add(w_low)
                span_words = i - matches_in_win[0] + 1
                add_card(
                    "engagement",
                    "word_echo",
                    "info",
                    fs,
                    fe,
                    "",
                    "Word echo: '%s' appears %d times within %d words; consider a precise synonym or pronoun to improve lexical variety." % (
                        w_orig, len(matches_in_win), span_words
                    ),
                    False,
                )

    return raw_cards


def _merge_and_deduplicate_cards(text, custom_cards, prose_suggestions):
    """Merge higher-precision custom Grammarly-Pro cards with non-overlapping prose_editor suggestions."""
    # 1. Deduplicate custom_cards among themselves (prefer replaceable auto=True, longer span)
    custom_sorted = sorted(
        custom_cards,
        key=lambda c: (
            0 if c["after"] else 1,
            0 if c["auto"] else 1,
            -(c["end"] - c["start"]),
            c["start"],
        ),
    )
    accepted = []
    occupied_edit_spans = []
    occupied_advisory_spans = []

    for c in custom_sorted:
        s, e = c["start"], c["end"]
        if text[s:e] != c["before"]:
            continue
        if c["after"]:
            if any(s < b and a < e for a, b in occupied_edit_spans):
                continue
            occupied_edit_spans.append((s, e))
            accepted.append(c)
        else:
            if any(s == a and e == b and cat == c["category"] for a, b, cat in occupied_advisory_spans):
                continue
            occupied_advisory_spans.append((s, e, c["category"]))
            accepted.append(c)

    # 2. Add non-overlapping prose_editor suggestions mapped cleanly to the 4 pillars
    for sg in prose_suggestions:
        cat = sg.get("category", "")
        if cat not in PROSE_CAT_TO_PILLAR:
            continue
        pillar, label, default_sev = PROSE_CAT_TO_PILLAR[cat]
        s = int(sg.get("start", -1))
        e = int(sg.get("end", -1))
        orig = sg.get("original") or ""
        if s < 0 or e <= s or e > len(text) or text[s:e] != orig:
            continue
        repl = sg.get("suggestion")
        # Treat None or empty replacement as advisory-only (after="", auto=False)
        after = repl if (repl is not None and repl != "") else ""
        auto = bool(sg.get("auto") and bool(after))
        if after and after == orig:
            continue

        if after:
            if any(s < b and a < e for a, b in occupied_edit_spans):
                continue
            occupied_edit_spans.append((s, e))
        else:
            # Skip advisory if an edit or identical advisory already covers this exact span
            if any(s < b and a < e for a, b in occupied_edit_spans):
                continue
            if any(s < b and a < e and p_cat == cat for a, b, p_cat in occupied_advisory_spans):
                continue
            occupied_advisory_spans.append((s, e, cat))

        accepted.append({
            "pillar": pillar,
            "category": cat,
            "category_label": label,
            "severity": sg.get("severity") or default_sev,
            "line": int(sg.get("line") or 1),
            "start": s,
            "end": e,
            "before": orig,
            "after": after,
            "reason": _clean_reason_abbreviations(sg.get("reason") or label),
            "auto": auto,
        })

    # Sort deterministically by (line, start, end, pillar, category)
    accepted.sort(key=lambda c: (c["line"], c["start"], c["end"], c["pillar"], c["category"], c["after"]))
    final_cards = []
    for idx, c in enumerate(accepted, 1):
        final_cards.append({
            "id": "g_%04d_L%d_%s" % (idx, c["line"], c["pillar"]),
            "pillar": c["pillar"],
            "category": c["category"],
            "category_label": c["category_label"],
            "severity": c["severity"],
            "line": c["line"],
            "start": c["start"],
            "end": c["end"],
            "before": c["before"],
            "after": c["after"],
            "reason": c["reason"],
            "auto": c["auto"],
        })
    return final_cards


# ==============================================================================
# 4. SCORING, GRADE LABELS & READABILITY METRICS
# ==============================================================================

def _compute_mattr(words, window=50):
    """Moving-Average Type-Token Ratio (Covington & McFall, 2010) over 50-word windows."""
    n = len(words)
    if n == 0:
        return 0.0
    low = [w.lower() for w in words]
    if n <= window:
        return round(len(set(low)) / float(n), 3)
    step = 5 if n <= 5000 else 20
    vals = [len(set(low[i:i + window])) / float(window) for i in range(0, n - window + 1, step)]
    return round(sum(vals) / float(len(vals)), 3)


def _pillar_summary(pillar, count, auto_fixable, score):
    label = PILLAR_LABELS[pillar]
    if count == 0:
        return "%s is spotless (0 issues detected; score %d/100)." % (label, score)
    if auto_fixable > 0:
        return "%d %s %s (%d ready for 1-click token-shielded correction; score %d/100)." % (
            count,
            label.lower(),
            "suggestion" if count == 1 else "suggestions",
            auto_fixable,
            score,
        )
    return "%d advisory %s %s for author review (score %d/100)." % (
        count,
        label.lower(),
        "note" if count == 1 else "notes",
        score,
    )


def _grade_label_for_score(score):
    if score >= 92:
        return "Publication-Ready (A+)"
    if score >= 85:
        return "Strong Scholarly Prose (A)"
    if score >= 75:
        return "Needs Refinement (B)"
    if score >= 62:
        return "Substantial Revision Needed (C)"
    return "Major Copy-Editing Required (D)"


def _compute_pillars_and_overall(cards, word_count):
    eff_words = float(max(word_count, 50))
    pillars = {}
    for p in PILLAR_ORDER:
        p_cards = [c for c in cards if c["pillar"] == p]
        w_sum = sum(SEVERITY_WEIGHTS.get(c["severity"], 1.0) for c in p_cards)
        density = (100.0 * w_sum) / eff_words
        p_score = max(0, min(100, int(round(100.0 * math.exp(-PILLAR_LAMBDA[p] * density)))))
        auto_n = sum(1 for c in p_cards if c["auto"])
        pillars[p] = {
            "score": p_score,
            "label": PILLAR_LABELS[p],
            "count": len(p_cards),
            "auto_fixable": auto_n,
            "summary": _pillar_summary(p, len(p_cards), auto_n, p_score),
        }
    overall = int(round(
        0.35 * pillars["correctness"]["score"]
        + 0.30 * pillars["clarity"]["score"]
        + 0.18 * pillars["engagement"]["score"]
        + 0.17 * pillars["delivery"]["score"]
    ))
    overall = max(0, min(100, overall))
    return pillars, overall


# ==============================================================================
# 5. READ-ONLY AI & AUTHORSHIP PROVENANCE DETECTOR + PARAGRAPH HEATMAP
# ==============================================================================

_PARA_DROP_ENV_RE = re.compile(
    r"\\begin\{((?:figure|table|tabular|tabularx|tabulary|longtable|lstlisting|verbatim|"
    r"Verbatim|minted|thebibliography|tikzpicture|pgfpicture|algorithm|algorithmic|"
    r"algorithm2e|wrapfigure|sidewaystable|sidewaysfigure|filecontents|comment|forest|"
    r"IEEEkeywords|keywords|titlepage|equation|align|alignat|gather|multline|eqnarray)\*?)\}"
    r"[\s\S]*?\\end\{\1\}"
)

_PARA_SPLIT_CMD_RE = re.compile(
    r"\\(?:part|chapter|section|subsection|subsubsection|paragraph|subparagraph)\*?"
    r"(?:\[[^\]]*\])?\{(?:[^{}]|\{[^{}]*\})*\}|"
    r"\\(?:begin|end)\{(?:abstract|itemize|enumerate|description|quote|quotation)\}|"
    r"\\item\b(?:\[[^\]]*\])?"
)

_COPULA_LINK_RE = re.compile(
    r"\b(?:is|are|was|were|serves?\s+as|stands?\s+as|represents?|constitutes?)\b", re.I
)
_NOMINAL_SUFFIX_RE = re.compile(
    r"\b[a-z]{4,}(?:tion|tions|sion|sions|ment|ments|ance|ances|ence|ences|ity|ities)\b", re.I
)


def _extract_prose_paragraphs_with_lines(raw_text, max_paragraphs=120):
    """Extract up to ``max_paragraphs`` prose paragraphs (>= 20 real words) with 1-based line spans."""
    sad = _sad()
    src = (raw_text or "").replace("\r\n", "\n").replace("\r", "\n")
    if not src.strip():
        return []

    line_starts = [0] + [m.end() for m in re.finditer(r"\n", src)]

    def line_of(pos):
        return bisect.bisect_right(line_starts, max(0, min(len(src), pos)))

    # Restrict scan window to \begin{document}...\end{document} while keeping exact char offsets in `src`!
    scan_lo = 0
    scan_hi = len(src)
    m_beg = re.search(r"\\begin\{document\}", src)
    if m_beg:
        scan_lo = m_beg.end()
    m_end = re.search(r"\\end\{document\}", src)
    if m_end and m_end.start() > scan_lo:
        scan_hi = m_end.start()

    body = list(src[scan_lo:scan_hi])

    # Blank out LaTeX comments and non-prose environments with spaces/newlines of identical length
    # so character offsets back into `src` remain 100% exact!
    body_str = "".join(body)

    def _blank_keep_newlines(m):
        seg = m.group(0)
        return "".join("\n" if ch == "\n" else " " for ch in seg)

    body_str = re.sub(r"(?<!\\)%[^\n]*", _blank_keep_newlines, body_str)
    for _ in range(2):
        body_str = _PARA_DROP_ENV_RE.sub(
            lambda m: "\n\n" + "".join("\n" if ch == "\n" else " " for ch in m.group(0))[2:]
            if len(m.group(0)) >= 2 else _blank_keep_newlines(m),
            body_str,
        )
    body_str = _PARA_SPLIT_CMD_RE.sub(
        lambda m: "\n\n" + "".join("\n" if ch == "\n" else " " for ch in m.group(0))[2:]
        if len(m.group(0)) >= 2 else _blank_keep_newlines(m),
        body_str,
    )

    out = []
    pos = 0
    for m_sep in re.finditer(r"\n[ \t]*\n+", body_str + "\n\n"):
        blk = body_str[pos:m_sep.start()]
        blk_lo = scan_lo + pos
        pos = m_sep.end()
        if not blk.strip():
            continue

        # Trim leading/trailing whitespace to get exact prose start_line and end_line
        lstrip_n = len(blk) - len(blk.lstrip())
        rstrip_n = len(blk) - len(blk.rstrip())
        char_lo = blk_lo + lstrip_n
        char_hi = blk_lo + len(blk) - rstrip_n
        if char_hi <= char_lo:
            continue

        raw_slice = src[char_lo:char_hi]
        # Mask technical constructs via strict_ai_detector.mask_text (append '.' if missing punctuation so
        # 20..34-word unpunctuated draft paragraphs are not dropped by mask_text's fragment filter).
        probe = raw_slice if re.search(r"[.!?]", raw_slice) else (raw_slice + ".")
        masked_list = sad.mask_text(probe)
        clean = " ".join(masked_list).strip()
        if not clean:
            continue
        toks = re.findall(r"\b(?:XMATH|XREF|NUM|XCODE|XURL|XCITE)\b|[A-Za-z]+(?:['\u2019][A-Za-z]+)?(?:-[A-Za-z]+)*", clean)
        real_words = [w for w in toks if w not in ("XMATH", "XREF", "NUM", "XCODE", "XURL", "XCITE")]
        if len(real_words) < 20:
            continue

        preview_src = re.sub(r"\s+", " ", clean).strip()
        for ph in ("XMATH", "XREF", "NUM", "XCODE", "XURL", "XCITE"):
            preview_src = re.sub(r"\b" + ph + r"\b", "[technical token]", preview_src)
        preview = preview_src[:160] + ("..." if len(preview_src) > 160 else "")

        out.append({
            "start_line": line_of(char_lo),
            "end_line": line_of(max(char_lo, char_hi - 1)),
            "word_count": len(real_words),
            "clean_text": clean,
            "preview": preview,
        })
        if len(out) >= max_paragraphs:
            break
    return out


def _score_and_explain_paragraph(clean_para, word_count, model):
    """Compute calibrated AI probability % and plain-English observable linguistic signals for one paragraph."""
    sad = _sad()
    prob = None
    feats, st = sad.passage_features([clean_para])

    if word_count >= sad.MIN_PARA_WORDS:
        res = sad.score_paragraphs([clean_para], level="para", with_ci=False, n_resample=0)
        prob = res.get("calibrated_prob")

    if prob is None and feats is not None and model and "para" in model.get("models", {}):
        # Smooth shrinkage estimate for 20..49-word paragraphs where MIN_PARA_WORDS (50) abstains
        sub = model["models"]["para"]
        clip_z = float(sub.get("z_clip", 4.0))
        zs = []
        for j, name in enumerate(sub["features"]):
            v = feats.get(name)
            if v is None:
                zs.append(0.0)
            else:
                z = (v - sub["mean"][j]) / (sub["std"][j] or 1.0)
                zs.append(max(-clip_z, min(clip_z, z)))
        shrink = min(1.0, max(0.35, word_count / 50.0))
        lg = shrink * (sub["intercept"] + sum(c * z for c, z in zip(sub["coef"], zs)))
        prob = 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, lg))))

    if prob is None:
        prob = 0.18

    ai_pct = round(max(0.0, min(100.0, 100.0 * float(prob))), 1)

    if ai_pct >= 68.0:
        cls = "ai_patterned"
        cls_label = "Artificial-Intelligence-Patterned Cadence"
    elif ai_pct >= 38.0:
        cls = "ai_assisted"
        cls_label = "Mixed or Artificial-Intelligence-Assisted Cadence"
    else:
        cls = "human_crafted"
        cls_label = "Human-Crafted Scholarly Prose"

    # Build plain-English observable signals prioritized by classification (strictly 0 unexplained abbreviations)
    ai_signals = []
    human_signals = []
    sents = sad.split_sentences(clean_para)
    lens = st.get("sent_lens", []) if isinstance(st, dict) else []
    n_s = len(lens)
    cv = (feats or {}).get("sent_len_cv")

    # 1. Sentence-length rhythm / cadence
    if n_s >= 3 and cv is not None and cv < 0.22:
        ai_signals.append(
            "Uniform sentence-length cadence (%d sentences tightly clustered between %d and %d words; dispersion ratio %.2f)"
            % (n_s, min(lens), max(lens), cv)
        )
    elif n_s >= 2 and lens and (max(lens) - min(lens) >= 10 or (cv is not None and cv >= 0.34)):
        human_signals.append(
            "Natural bursty human cadence (sentence lengths vary organically from %d to %d words)"
            % (min(lens), max(lens))
        )

    # 2. Formulaic discourse transition cluster
    disc_hits = (st or {}).get("discourse_hits", [])
    if len(disc_hits) >= 2:
        sample_tr = ", ".join("'%s'" % d for d in list(dict.fromkeys(disc_hits))[:3])
        ai_signals.append("Clustered formulaic transition markers (%s)" % sample_tr)

    # 3. Excess post-2023 stock vocabulary / clichés
    vocab_hits = (st or {}).get("vocab_hits", [])
    cliche_hits = (st or {}).get("cliche_hits", [])
    if vocab_hits or cliche_hits:
        items = list(dict.fromkeys(list(cliche_hits[:2]) + list(vocab_hits[:3])))
        ai_signals.append(
            "Stock template vocabulary detected (%s)" % ", ".join("'%s'" % x for x in items[:3])
        )

    # 4. Participial framing / trailing participle clauses
    part_tails = (st or {}).get("participial_tails", [])
    ger_rate = (feats or {}).get("gerund_inf_opener_rate") or 0.0
    if part_tails:
        ai_signals.append("Trailing participial framing clause ('%s ...')" % part_tails[0].strip(", "))
    elif ger_rate > 0 and n_s >= 2 and int(round(ger_rate * n_s)) >= 2:
        ai_signals.append("Repeated participial or infinitive clause openings ('By ...-ing / To ...')")

    # 5. Copula & linking-verb inflation
    cop_count = len(_COPULA_LINK_RE.findall(clean_para))
    if n_s >= 2 and (cop_count / float(max(1, n_s)) >= 1.75 or re.search(r"\b(?:serves?\s+as|stands?\s+as)\b", clean_para, re.I)):
        ai_signals.append("Copula and linking-verb inflation ('is/are/serves as' framing instead of direct verbs)")

    # 6. Abstract nominalization chain
    nom_count = len(_NOMINAL_SUFFIX_RE.findall(clean_para))
    if word_count >= 25 and (nom_count / float(word_count)) >= 0.13:
        ai_signals.append(
            "Dense nominalization chain (%d abstract '-tion/-ment/-ity' nouns across %d words)"
            % (nom_count, word_count)
        )

    # 7. Tricolon or contrastive frame
    if (st or {}).get("tricolons", 0) >= 2:
        ai_signals.append("Repeated three-item 'A, B, and C' parallel tricolon lists")
    if (st or {}).get("contrastive_hits"):
        ai_signals.append("Contrastive rhetorical template ('%s')" % st["contrastive_hits"][0][:48])

    if cls == "human_crafted":
        signals = human_signals + ai_signals[:1]
        if not signals:
            if sents:
                signals.append("Direct scholarly phrasing with varied syntactic clause structure and zero stock transition clusters")
            else:
                signals.append("Measured technical prose without formulaic template markers")
    else:
        signals = ai_signals + human_signals[:1]
        if not ai_signals:
            if cls == "ai_assisted":
                signals.insert(0, "Moderate syntactic regularity and formal academic register across %d words" % word_count)
            else:
                signals.insert(0, "High regularity in clause length, function-word distribution, and transition cadence")

    return {
        "classification": cls,
        "classification_label": cls_label,
        "ai_probability_pct": ai_pct,
        "signals": signals[:4],
    }


def _verdict_label_for_ai(calibrated_ai_pct, status):
    if status != "ok":
        return "Insufficient Prose Length for Document-Level Stylometric Calibration"
    if calibrated_ai_pct < 25.0:
        return "Predominantly Human-Crafted Scholarly Prose"
    if calibrated_ai_pct < 50.0:
        return "Mostly Human-Crafted with Moderate Formulaic Passages"
    if calibrated_ai_pct < 72.0:
        return "Mixed Stylometric Cadence (Review Highlighted Formulaic Paragraphs)"
    return "Elevated Formulaic Artificial-Intelligence-Like Stylometric Cadence"


def _compute_cadence_metrics(text):
    """Compute sentence-length Coefficient of Variation (CV_L) and Goh-Barabasi Burstiness B."""
    pe = _pe()
    doc = pe.ShieldedDoc(text or "")
    sents = pe.segment(doc) if doc.roundtrip_ok else []
    lengths = [len(pe.prose_words(s.text)) for s in sents]
    lengths = [n for n in lengths if n >= 3]
    if len(lengths) < 2:
        return {
            "sentence_count": len(lengths),
            "mean_words": round(float(lengths[0]), 2) if lengths else 0.0,
            "std_words": 0.0,
            "cv_l": 0.0,
            "burstiness_b": 0.0,
        }
    mu = sum(lengths) / float(len(lengths))
    var = sum((x - mu) ** 2 for x in lengths) / float(len(lengths))
    sd = math.sqrt(max(0.0, var))
    cv = (sd / mu) if mu > 0.0 else 0.0
    b_val = ((sd - mu) / (sd + mu)) if (sd + mu) > 0.0 else 0.0
    return {
        "sentence_count": len(lengths),
        "mean_words": round(mu, 2),
        "std_words": round(sd, 2),
        "cv_l": round(cv, 3),
        "burstiness_b": round(b_val, 3),
    }


def _build_five_paradigm_lenses(
    cal_ai,
    ci_lo,
    ci_hi,
    hum_pct,
    ai_ass_pct,
    ai_pat_pct,
    ryne,
    para_items,
    integrity_flags,
    snap_count,
    span_min,
    voice_cons,
    activity_summary,
    total_w,
):
    """Construct transparent 5-paradigm evaluation & caveats matrix across external industry paradigms."""
    cv_l = float(ryne.get("burstiness_cv") or 0.0)
    b_gb = float(ryne.get("burstiness_b") or 0.0)
    mattr_100 = float(ryne.get("mattr_100") or 0.0)
    nom_rate = float(ryne.get("nominalization_pct") or ryne.get("nominalization_rate") or 0.0)
    cliche_cnt = int(ryne.get("cliche_count") or ryne.get("ai_cliche_count") or 0)

    para_scores = [float(p.get("ai_probability_pct") or 0.0) for p in (para_items or [])]
    if para_scores:
        p_min = round(min(para_scores), 1)
        p_max = round(max(para_scores), 1)
        p_spread = round(p_max - p_min, 1)
    else:
        p_min, p_max, p_spread = 0.0, 0.0, 0.0

    act = activity_summary or {}
    typed_c = int(act.get("typed_chars") or 0)
    pasted_c = int(act.get("pasted_chars") or 0)
    tool_c = int(act.get("tool_chars") or 0)
    act_min = float(act.get("active_minutes") or 0.0)
    tot_act = typed_c + pasted_c + tool_c
    if tot_act > 0:
        act_str = (
            "Live Authoring Ledger: %.1f%% human-typed (%d characters), %.1f%% pasted (%d), "
            "%.1f%% grammar-tool edits (%d) across %.1f active minutes and %d snapshots"
            % (
                100.0 * typed_c / float(tot_act), typed_c,
                100.0 * pasted_c / float(tot_act), pasted_c,
                100.0 * tool_c / float(tot_act), tool_c,
                act_min, snap_count,
            )
        )
    else:
        act_str = (
            "Revision History: %d local snapshot%s across %.1f minutes; Sentence-Length Coefficient of Variation CV_L = %.3f"
            % (snap_count, "" if snap_count == 1 else "s", span_min, cv_l)
        )

    return [
        {
            "tool": "GPTZero",
            "primary_role": "Standalone statistical writing verifier for educators, authors, and reviewers.",
            "how_it_evaluates": (
                "Evaluates token predictability (perplexity) and sentence-level variation (burstiness), "
                "alongside multi-class human/mixed/generated paragraph distributions."
            ),
            "live_telemetry": (
                "Sentence-Length Coefficient of Variation CV_L = %.3f · Goh-Barabasi Burstiness B = %.3f · "
                "Moving-Average Type-Token Ratio (MATTR-100) = %.3f · Multi-Class Split: %.1f%% Human / %.1f%% Mixed / %.1f%% Uniform"
                % (cv_l, b_gb, mattr_100, hum_pct, ai_ass_pct, ai_pat_pct)
            ),
            "key_caveats": (
                "Formal, repetitive, or equation-dense academic prose frequently triggers false positives; "
                "short passages (< 150 words; current prose = %d words) yield weak statistical signal."
                % total_w
            ),
        },
        {
            "tool": "Originality.ai",
            "primary_role": "Commercial artificial-intelligence and similarity classifier for publishers and editorial teams.",
            "how_it_evaluates": (
                "Classifies human versus assisted or mixed writing and is explicitly tuned to flag "
                "paraphrased or heavily copy-edited text."
            ),
            "live_telemetry": (
                "Stock Formulaic Cliches = %d · Nominalization Density = %.2f%% · "
                "Cross-Section Intrinsic Voice Consistency = %.1f%%"
                % (cliche_cnt, nom_rate, voice_cons)
            ),
            "key_caveats": (
                "High-sensitivity paraphrase classifiers can over-flag genuine human scholarly writing—"
                "especially non-native academic English or prose standardized during peer review."
            ),
        },
        {
            "tool": "Grammarly",
            "primary_role": "Writing assistant with 4-pillar grammar/style tools plus authorship writing-activity tracking.",
            "how_it_evaluates": (
                "Evaluates writing mechanics and logs text-source provenance (human-typed keystrokes "
                "versus pasted or grammar-tool-assisted edits) inside the authoring workspace."
            ),
            "live_telemetry": act_str,
            "key_caveats": (
                "Heavily smoothing or standardizing prose with full-rewrite grammar tools can make human text "
                "look statistically uniform—prefer 'Fix Mechanics Only (Preserve Voice)' to retain natural cadence."
            ),
        },
        {
            "tool": "Turnitin",
            "primary_role": "Institutional similarity and artificial-intelligence writing indicator in university workflows.",
            "how_it_evaluates": (
                "Analyzes overlapping ~220-word academic sentence windows for predictability and structural "
                "variation alongside document-integrity flags (hidden characters, homoglyphs)."
            ),
            "live_telemetry": (
                "Windowed Indicator = %.1f%% (90%% Confidence Interval [%.1f%%, %.1f%%]) · "
                "Integrity Flags = %d (Hidden Text: %d, Homoglyphs: %d)"
                % (
                    cal_ai, ci_lo, ci_hi,
                    int(integrity_flags.get("total_flags") or 0),
                    int(integrity_flags.get("hidden_text_count") or 0),
                    int(integrity_flags.get("homoglyph_count") or 0),
                )
            ),
            "key_caveats": (
                "Institutional scores are probabilistic indicators rather than proof of authorship; "
                "always interpret alongside human supervisor review, laboratory notebooks, and draft history."
            ),
        },
        {
            "tool": "ZeroGPT",
            "primary_role": "Public web-based heuristic checker often used for quick excerpt spot checks.",
            "how_it_evaluates": (
                "Uses statistical and clause-uniformity heuristics to estimate generation likelihood on "
                "individual submitted passages."
            ),
            "live_telemetry": (
                "Paragraph-Level Dispersion across %d blocks: Min %.1f%% – Max %.1f%% (Range Spread = %.1f percentage points)"
                % (len(para_scores), p_min, p_max, p_spread)
            ),
            "key_caveats": (
                "Spot-check scores vary widely between standardized methodology/notation paragraphs and "
                "analytical discussion sections, and should never be treated as definitive proof."
            ),
        },
    ]


def detect_ai_and_authorship(text, history_meta=None, activity_meta=None):
    """Read-only stylometric & authorship provenance diagnostic with paragraph-by-paragraph heatmap.

    Strictly read-only: never modifies, spins, or obfuscates prose. Combines calibrated
    masked logistic regression (``strict_ai_detector``), 10-metric descriptive stylometry,
    Turnitin Document Integrity checks (``turnitin_tca``), ``.texpad`` revision-history and
    live keystroke provenance, a 5-paradigm transparent evaluation & caveats matrix, and a
    paragraph-level origin heatmap across prose blocks >= 20 words.
    """
    sad = _sad()
    tca = _tca()
    src = text or ""

    # 1. Core calibrated document detector (with_lm=False keeps check instant and non-blocking)
    doc_fn = getattr(sad, "analyze_document", None)
    if callable(doc_fn):
        forensics = doc_fn(src)
    else:
        forensics = sad.run_strict_readonly_forensics(src, with_lm=False)
    ryne = forensics.get("ryne_metrics") or sad.compute_ryne_style_metrics(src)
    tca_res = tca.audit_turnitin_integrity_flags(src)

    # 2. Paragraph-by-paragraph heatmap across prose blocks (>= 20 words, up to 120 paragraphs)
    model = sad.load_model()
    raw_paras = _extract_prose_paragraphs_with_lines(src, max_paragraphs=120)
    para_items = []
    w_Buckets = {"human_crafted": 0, "ai_assisted": 0, "ai_patterned": 0}
    total_w = 0
    weighted_ai_sum = 0.0

    for idx, p in enumerate(raw_paras, 1):
        wc = p["word_count"]
        sc = _score_and_explain_paragraph(p["clean_text"], wc, model)
        cls = sc["classification"]
        w_Buckets[cls] += wc
        total_w += wc
        weighted_ai_sum += sc["ai_probability_pct"] * wc
        para_items.append({
            "paragraph_index": idx,
            "start_line": p["start_line"],
            "end_line": p["end_line"],
            "word_count": wc,
            "classification": cls,
            "classification_label": sc["classification_label"],
            "ai_probability_pct": sc["ai_probability_pct"],
            "signals": sc["signals"],
            "preview": p["preview"],
        })

    # 3. Word-weighted 3-band percentages guaranteed to sum to 100.0
    if total_w > 0:
        ai_pat_pct = round(100.0 * w_Buckets["ai_patterned"] / float(total_w), 1)
        ai_ass_pct = round(100.0 * w_Buckets["ai_assisted"] / float(total_w), 1)
        hum_pct = round(max(0.0, 100.0 - ai_pat_pct - ai_ass_pct), 1)
        status = "ok"
    else:
        hum_pct, ai_ass_pct, ai_pat_pct = 100.0, 0.0, 0.0
        status = forensics.get("status") or "insufficient_text"

    # 4. Document-level calibrated AI % and 90% confidence interval
    if forensics.get("calibrated_prob") is not None:
        cal_ai = round(100.0 * float(forensics["calibrated_prob"]), 1)
        ci_lo = round(100.0 * float(forensics.get("ci_low", forensics["calibrated_prob"])), 1)
        ci_hi = round(100.0 * float(forensics.get("ci_high", forensics["calibrated_prob"])), 1)
        status = "ok"
    elif total_w > 0:
        cal_ai = round(weighted_ai_sum / float(total_w), 1)
        ci_lo = round(max(0.0, cal_ai - 12.0), 1)
        ci_hi = round(min(100.0, cal_ai + 12.0), 1)
    else:
        cal_ai, ci_lo, ci_hi = 0.0, 0.0, 0.0

    # 5. Integrity flags, .texpad revision-history snapshots & live keystroke authorship ledger
    voice_cons = float((tca_res.get("intrinsic_authorship") or {}).get("consistency_pct", 100.0))
    hid_flag = tca_res.get("hidden_text_flag") or {}
    rep_flag = tca_res.get("replaced_characters_flag") or {}
    integrity_flags = {
        "integrity_clean": bool(tca_res.get("integrity_clean", True)),
        "total_flags": int(tca_res.get("total_integrity_flags", 0)),
        "hidden_text": bool(hid_flag.get("triggered", False)),
        "hidden_text_count": int(hid_flag.get("invisible_char_count", 0)) + int(hid_flag.get("white_text_trap_count", 0)),
        "homoglyphs": bool(rep_flag.get("triggered", False)),
        "homoglyph_count": int(rep_flag.get("homoglyph_count", 0)),
        "consistency_pct": voice_cons,
        "voice_drift_alert_count": int((tca_res.get("intrinsic_authorship") or {}).get("voice_drift_alert_count", 0)),
        "samples": (hid_flag.get("samples") or [])[:3] + (rep_flag.get("samples") or [])[:3],
    }

    hm = history_meta if isinstance(history_meta, dict) else {}
    snap_count = max(0, int(hm.get("snapshot_count") or 0))
    first_ts = float(hm.get("first_ts") or 0.0)
    last_ts = float(hm.get("last_ts") or 0.0)
    span_min = round(max(0.0, (last_ts - first_ts) / 60.0), 1) if (snap_count >= 2 and last_ts > first_ts) else 0.0
    labels = list(hm.get("labels") or [])[:20]

    am = activity_meta if isinstance(activity_meta, dict) else {}
    typed_chars = max(0, int(am.get("typed_chars") or 0))
    pasted_chars = max(0, int(am.get("pasted_chars") or 0))
    tool_chars = max(0, int(am.get("tool_chars") or 0))
    deleted_chars = max(0, int(am.get("deleted_chars") or 0))
    active_sec = max(0.0, float(am.get("active_seconds") or 0.0))
    active_min = round(active_sec / 60.0, 1)
    sessions_cnt = max(0, int(am.get("sessions") or 0))
    tot_origin_chars = typed_chars + pasted_chars + tool_chars
    if tot_origin_chars > 0:
        typed_pct = round(100.0 * typed_chars / float(tot_origin_chars), 1)
        pasted_pct = round(100.0 * pasted_chars / float(tot_origin_chars), 1)
        tool_pct = round(max(0.0, 100.0 - typed_pct - pasted_pct), 1)
    else:
        typed_pct, pasted_pct, tool_pct = 0.0, 0.0, 0.0

    activity_summary = {
        "recorded": tot_origin_chars > 0 or active_sec > 0,
        "typed_chars": typed_chars,
        "pasted_chars": pasted_chars,
        "tool_chars": tool_chars,
        "deleted_chars": deleted_chars,
        "typed_pct": typed_pct,
        "pasted_pct": pasted_pct,
        "tool_pct": tool_pct,
        "active_minutes": active_min,
        "sessions": sessions_cnt,
    }

    if tot_origin_chars > 0:
        prov_label = (
            "Verified Authorship Ledger (%.1f%% human-typed · %.1f%% pasted · %.1f%% tool-edited across %.1f active min & %d snapshots; %.1f%% voice consistency)"
            % (typed_pct, pasted_pct, tool_pct, max(active_min, span_min), snap_count, voice_cons)
        )
    elif snap_count >= 5 and span_min >= 10.0:
        prov_label = (
            "Strong Iterative Revision Trail (%d local snapshots across %.1f minutes; %.1f%% intrinsic voice consistency)"
            % (snap_count, span_min, voice_cons)
        )
    elif snap_count >= 1:
        prov_label = (
            "Recorded Local Revision History (%d snapshot%s; %.1f%% intrinsic voice consistency)"
            % (snap_count, "" if snap_count == 1 else "s", voice_cons)
        )
    else:
        prov_label = (
            "Live Buffer Inspection (0 saved revision snapshots attached; %.1f%% intrinsic voice consistency)"
            % voice_cons
        )

    evaluation_lenses = _build_five_paradigm_lenses(
        cal_ai=cal_ai,
        ci_lo=ci_lo,
        ci_hi=ci_hi,
        hum_pct=hum_pct,
        ai_ass_pct=ai_ass_pct,
        ai_pat_pct=ai_pat_pct,
        ryne=ryne,
        para_items=para_items,
        integrity_flags=integrity_flags,
        snap_count=snap_count,
        span_min=span_min,
        voice_cons=voice_cons,
        activity_summary=activity_summary,
        total_w=total_w,
    )

    return {
        "status": status,
        "disclaimer": AI_DETECTOR_DISCLAIMER,
        "human_crafted_pct": hum_pct,
        "ai_assisted_pct": ai_ass_pct,
        "ai_patterned_pct": ai_pat_pct,
        "calibrated_ai_pct": cal_ai,
        "ci_90": [ci_lo, ci_hi],
        "verdict_label": _verdict_label_for_ai(cal_ai, status),
        "score_formula": dict(AI_DETECTOR_FORMULA),
        "formula": dict(AI_DETECTOR_FORMULA),
        "ryne_metrics": ryne,
        "integrity_flags": integrity_flags,
        "evaluation_lenses": evaluation_lenses,
        "authorship_provenance": {
            "snapshot_count": snap_count,
            "timespan_minutes": span_min,
            "voice_consistency_pct": voice_cons,
            "provenance_label": prov_label,
            "labels": labels,
            "activity": activity_summary,
        },
        "paragraphs": para_items,
    }


# ==============================================================================
# 6. PUBLIC API: analyze_document & apply_corrections
# ==============================================================================

def analyze_document(text, goals=None, history_meta=None, include_ai_detector=True, activity_meta=None):
    """Run full 4-pillar Grammarly-Pro scholarly inspection and read-only AI/authorship analysis."""
    pe = _pe()
    src = text if isinstance(text, str) else str(text or "")
    norm_goals = normalize_goals(goals)

    doc = pe.ShieldedDoc(src)
    sentences = pe.segment(doc) if doc.roundtrip_ok else []
    sp_obj, _, _, _ = pe.detect_spelling(doc, sentences, "auto") if sentences else (pe.Spelling(), {}, {}, False)

    # 1. Base prose_editor full_edit analysis (pure offline Python, zero socket timeouts)
    pe_res = pe.edit_prose(
        src,
        mode="full_edit",
        ollama_model="",
        languagetool_url="",
        compute_after=False,
    )
    prose_sugs = pe_res.get("suggestions") or []

    # 2. Grammarly-Pro 95+ custom scholarly rules on shielded prose
    custom_cards = _run_custom_grammarly_rules(
        doc,
        sentences,
        norm_goals,
        sp_variety=sp_obj.variety,
        sp_ize=sp_obj.ize,
    ) if doc.roundtrip_ok else []

    # 3. Merge & deduplicate cards, sorted by (line, start)
    cards = _merge_and_deduplicate_cards(src, custom_cards, prose_sugs)

    # 4. Readability & word/sentence counts
    rb_base = (pe_res.get("readability") or {}).get("before") or pe.readability(doc, sentences)
    all_prose_words = [w for s in sentences for w in pe.prose_words(s.text)]
    word_count = int(rb_base.get("words") or len(all_prose_words))
    sentence_count = int(rb_base.get("sentences") or len(sentences))
    mattr = _compute_mattr(all_prose_words, window=50)

    readability_info = {
        "fkgl": float(rb_base.get("fkgl", 0.0)),
        "flesch_kincaid_grade_level": float(rb_base.get("fkgl", 0.0)),
        "mean_sentence_length": float(rb_base.get("mean_sentence_length", 0.0)),
        "pct_sentences_over_34": float(rb_base.get("pct_sentences_over_34", 0.0)),
        "long_sentence_count": int(rb_base.get("long_sentence_count", 0)),
        "vocabulary_mattr": mattr,
        "words": word_count,
        "sentences": sentence_count,
        "formula": {
            "equation": "Grade_FK = 0.39 * (W / S) + 11.8 * (Y / W) - 15.59",
            "definitions": (
                "where Grade_FK denotes the Flesch-Kincaid Grade Level, W denotes total prose words, "
                "S denotes total sentences, and Y denotes total syllables; vocabulary_mattr denotes "
                "the Moving-Average Type-Token Ratio across 50-word sliding windows."
            ),
            "worked_example": (
                "For W = 300 prose words across S = 15 sentences containing Y = 480 syllables, "
                "Grade_FK = 0.39*(300/15) + 11.8*(480/300) - 15.59 = 11.09."
            ),
            "citation": (
                "Kincaid et al. (1975), Naval Technical Training Command Report 8-75; "
                "Covington & McFall (2010), Journal of Quantitative Linguistics 17(2), 94-100."
            ),
        },
    }

    # 5. Pillar scores & weighted composite score
    pillars, overall_score = _compute_pillars_and_overall(cards, word_count)

    ai_det = (
        detect_ai_and_authorship(src, history_meta=history_meta, activity_meta=activity_meta)
        if include_ai_detector else {}
    )

    return {
        "ok": True,
        "engine_version": ENGINE_VERSION,
        "overall_score": overall_score,
        "grade_label": _grade_label_for_score(overall_score),
        "word_count": word_count,
        "sentence_count": sentence_count,
        "reading_time_min": round(word_count / 220.0, 2),
        "speaking_time_min": round(word_count / 130.0, 2),
        "goals": norm_goals,
        "score_formula": dict(SCORE_FORMULA_META),
        "pillars": pillars,
        "cards": cards,
        "readability": readability_info,
        "ai_detector": ai_det,
    }


def _dual_shield_verify(original_tex, candidate_tex):
    """Run BOTH prose_editor.strict_integrity AND academic_engine.verify_integrity."""
    pe = _pe()
    ae = _ae()
    si = pe.strict_integrity(original_tex, candidate_tex)
    vi = ae.verify_integrity(original_tex, candidate_tex)
    combined_issues = []
    for item in list(si.get("issues") or []) + list(vi.get("issues") or []):
        if item not in combined_issues:
            combined_issues.append(item)
    ok = bool(si.get("ok") and vi.get("ok") and not combined_issues)
    merged = dict(vi)
    merged.update(si)
    merged["strict_integrity_ok"] = bool(si.get("ok"))
    merged["verify_integrity_ok"] = bool(vi.get("ok"))
    merged["issues"] = combined_issues
    merged["ok"] = ok
    return merged


def apply_corrections(text, pillar="all", card_ids=None, goals=None, compute_after=True, _pass_depth=0):
    """Apply token-shielded Grammarly corrections for a pillar, 'voice_preserving', or explicit card_ids.

    Supports ``pillar='voice_preserving'`` (mechanics-only mode that fixes objective typos,
    agreement, articles, punctuation, LaTeX ties, and unexpanded first-use acronyms without
    smoothing sentence cadence or splitting clauses). Also reports ``cadence_guard`` before/after
    sentence-length variation (CV_L) to warn if full style standardization narrows burstiness.
    """
    src = text if isinstance(text, str) else str(text or "")
    norm_pillar = str(pillar or "all").strip().lower()
    if norm_pillar in ("mechanics_only", "preserve_voice"):
        norm_pillar = "voice_preserving"
    if norm_pillar not in ("all", "voice_preserving", "correctness", "clarity", "engagement", "delivery"):
        norm_pillar = "all"

    before_rep = analyze_document(src, goals=goals, include_ai_detector=False)
    cards = before_rep["cards"]
    before_cad = _compute_cadence_metrics(src) if _pass_depth == 0 else None

    want_ids = set(str(cid) for cid in card_ids) if card_ids is not None else None

    # Select applicable non-overlapping cards
    candidates = []
    for c in cards:
        after = c.get("after") or ""
        before = c.get("before") or ""
        if not after or after == before:
            continue
        s, e = c["start"], c["end"]
        if s < 0 or e < s or e > len(src) or src[s:e] != before:
            continue
        if want_ids is not None:
            if c["id"] not in want_ids:
                continue
        else:
            if not c.get("auto"):
                continue
            if norm_pillar == "voice_preserving":
                if c.get("category") not in VOICE_PRESERVING_CATEGORIES:
                    continue
            elif norm_pillar != "all" and c["pillar"] != norm_pillar:
                continue
        candidates.append(c)

    candidates.sort(key=lambda c: (c["start"], c["end"]))
    non_overlapping = []
    last_end = 0
    for c in candidates:
        if c["start"] < last_end:
            continue
        non_overlapping.append(c)
        last_end = c["end"]

    def _build_cadence_guard(after_text):
        if before_cad is None:
            return {}
        after_cad = _compute_cadence_metrics(after_text)
        delta_cv = round(after_cad["cv_l"] - before_cad["cv_l"], 3)
        oversmoothed = bool(
            norm_pillar != "voice_preserving"
            and before_cad["sentence_count"] >= 5
            and delta_cv < -0.06
        )
        return {
            "mode": norm_pillar,
            "before_cv_l": before_cad["cv_l"],
            "after_cv_l": after_cad["cv_l"],
            "delta_cv_l": delta_cv,
            "before_burstiness_b": before_cad["burstiness_b"],
            "after_burstiness_b": after_cad["burstiness_b"],
            "oversmoothed_warning": oversmoothed,
            "advisory": (
                "Notice: Full style standardization reduced sentence-length Coefficient of Variation (CV_L) from %.3f to %.3f; "
                "use 'Fix Mechanics Only (Preserve Voice)' if you prefer to keep your original sentence-length burstiness."
                % (before_cad["cv_l"], after_cad["cv_l"])
                if oversmoothed else
                "Author sentence-length burstiness preserved (Coefficient of Variation CV_L: %.3f -> %.3f)."
                % (before_cad["cv_l"], after_cad["cv_l"])
            ),
            "formula": {
                "equation": "CV_L = sigma_L / mu_L;  B = (sigma_L - mu_L) / (sigma_L + mu_L)",
                "definitions": (
                    "where mu_L and sigma_L denote the mean and standard deviation of prose sentence lengths in words, "
                    "CV_L denotes the dimensionless Coefficient of Variation, and B in [-1, 1] denotes Goh-Barabasi burstiness."
                ),
                "worked_example": (
                    "For mu_L = 20.0 words and sigma_L = 9.0 words, CV_L = 9.0 / 20.0 = 0.450 and B = (9 - 20) / (9 + 20) = -0.379."
                ),
                "citation": "Goh & Barabasi (2008), Europhysics Letters 81(4), 48002.",
            },
        }

    if not non_overlapping:
        integrity = _dual_shield_verify(src, src)
        integrity["rejected_card_ids"] = []
        return {
            "ok": True,
            "pillar": norm_pillar,
            "changed": False,
            "corrected_tex": src,
            "applied_count": 0,
            "applied_ids": [],
            "before_score": before_rep["overall_score"],
            "after_score": before_rep["overall_score"],
            "before_pillars": before_rep["pillars"],
            "after_pillars": before_rep["pillars"],
            "remaining_cards": before_rep["cards"],
            "cadence_guard": _build_cadence_guard(src),
            "integrity": integrity,
            "diff": "",
        }

    # Attempt fast batch application first
    parts = []
    cursor = 0
    applied_ids = []
    for c in non_overlapping:
        parts.append(src[cursor:c["start"]])
        parts.append(c["after"])
        cursor = c["end"]
        applied_ids.append(c["id"])
    parts.append(src[cursor:])
    corrected_tex = "".join(parts)

    integrity = _dual_shield_verify(src, corrected_tex)
    rejected_ids = []

    if not integrity["ok"]:
        # Fallback: apply verified non-overlapping cards one-by-one, skipping any offending card
        running_tex = src
        shift = 0
        applied_ids = []
        for c in non_overlapping:
            adj_s = c["start"] + shift
            adj_e = c["end"] + shift
            if adj_s < 0 or adj_e > len(running_tex) or running_tex[adj_s:adj_e] != c["before"]:
                rejected_ids.append(c["id"])
                continue
            trial_tex = running_tex[:adj_s] + c["after"] + running_tex[adj_e:]
            chk = _dual_shield_verify(src, trial_tex)
            if chk["ok"]:
                running_tex = trial_tex
                shift += len(c["after"]) - len(c["before"])
                applied_ids.append(c["id"])
            else:
                rejected_ids.append(c["id"])
        corrected_tex = running_tex
        integrity = _dual_shield_verify(src, corrected_tex)
        if not integrity["ok"]:
            # Ultimate safety lock: never emit unverified output
            corrected_tex = src
            applied_ids = []
            integrity = _dual_shield_verify(src, src)

    integrity["rejected_card_ids"] = rejected_ids

    # Second fast convergence pass for overlapping structural + lexical rewrites
    if want_ids is None and _pass_depth == 0 and corrected_tex != src:
        pass2 = apply_corrections(
            corrected_tex,
            pillar=norm_pillar,
            card_ids=None,
            goals=goals,
            compute_after=False,
            _pass_depth=1,
        )
        if pass2.get("changed"):
            cand2 = pass2.get("corrected_tex", corrected_tex)
            chk2 = _dual_shield_verify(src, cand2)
            if chk2["ok"]:
                corrected_tex = cand2
                applied_ids.extend(pass2.get("applied_ids") or [])
                chk2["rejected_card_ids"] = rejected_ids + (pass2.get("integrity", {}).get("rejected_card_ids") or [])
                integrity = chk2

    if corrected_tex != src and compute_after:
        after_rep = analyze_document(corrected_tex, goals=goals, include_ai_detector=False)
        diff_lines = list(difflib.unified_diff(
            src.splitlines(),
            corrected_tex.splitlines(),
            fromfile="original.tex",
            tofile="corrected.tex",
            lineterm="",
            n=2,
        ))
    else:
        after_rep = before_rep
        diff_lines = []

    return {
        "ok": True,
        "pillar": norm_pillar,
        "changed": corrected_tex != src,
        "corrected_tex": corrected_tex,
        "applied_count": len(applied_ids),
        "applied_ids": applied_ids,
        "before_score": before_rep["overall_score"],
        "after_score": after_rep["overall_score"],
        "before_pillars": before_rep["pillars"],
        "after_pillars": after_rep["pillars"],
        "remaining_cards": after_rep["cards"],
        "cadence_guard": _build_cadence_guard(corrected_tex),
        "integrity": integrity,
        "diff": "\n".join(diff_lines),
    }


if __name__ == "__main__":
    import json
    import sys

    sample = sys.stdin.read() if not sys.argv[1:] else open(sys.argv[1], "r", encoding="utf-8").read()
    rep = analyze_document(sample)
    print(json.dumps({
        "engine_version": rep["engine_version"],
        "overall_score": rep["overall_score"],
        "grade_label": rep["grade_label"],
        "pillars": rep["pillars"],
        "card_count": len(rep["cards"]),
        "ai_status": rep["ai_detector"].get("status"),
        "calibrated_ai_pct": rep["ai_detector"].get("calibrated_ai_pct"),
    }, indent=2))
