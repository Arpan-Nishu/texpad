#!/usr/bin/env python3
"""
TeXPad v4.0 -- Read-Only, Calibrated, Explainable AI-Writing DIAGNOSTIC Detector.

Strictly READ-ONLY: this module never rewrites, paraphrases, or alters text.
It measures masked stylometric signals (plus optional offline neural LM curvature
and Binoculars cross-perplexity when local weights are already on disk) and reports
calibrated probabilities with uncertainty bands and plain-English explanations so
authors and supervisors can see WHY a passage reads formulaic.

Mathematical Pipeline & Primary References
------------------------------------------
1. Technical Masking (``mask_text``):
   LaTeX comments, preamble, display/inline mathematics, citations, cross-references,
   labels, metadata commands (\\author, \\title, \\color, \\IEEEkeywords), numbers
   with SI units, code identifiers, URLs, tables, figures, listings, and
   bibliographies are masked (XMATH, XREF, NUM, XCODE, XURL, XCITE) or removed so
   technical jargon, equations, and numerical results are not penalized.

2. Domain-Robust Stylometric Features (``passage_features``):
   - Sentence-length dispersion: coefficient of variation CV_L = sigma_L / mu_L
     and Goh-Barabasi burstiness B = (sigma_L - mu_L) / (sigma_L + mu_L)
     (Goh & Barabasi, EPL 2008), lag-1 step Delta_L1 = mean(|L_{i+1}-L_i|)/mu_L,
     interquartile dispersion IQR/median, and modal 5-token band concentration.
   - Syntactic opener profile: normalized opener entropy H_open / log2(S),
     Herfindahl-Hirschman opener-class concentration HHI = sum_c p_c^2
     (Koppel et al., JASIST 2009), and formulaic-opener fraction.
   - Discourse, excess-vocabulary, and structural LLM markers: formulaic discourse
     transitions, post-2023 excess scientific vocabulary (Kobak et al., Science
     Advances 2025), multi-word stock phrases, contrastive tropes, syntactic
     tricolons ("A, B, and C"), and trailing participial clauses.
   - Lexical diversity & punctuation cadence: Moving-Average Type-Token Ratio
     MATTR-50 (Covington & McFall, 2010), Yule's Characteristic K = 10^4 (M2 - N)/N^2
     (Yule, 1944), normalized punctuation entropy H_punct / log2(6), comma/em-dash
     rates, paragraph-length CV, and uniform-paragraph cadence PCU
     (Dugan et al., ACL 2024 RAID).
   - Closed-class function-word profile (Mosteller & Wallace, 1964; Koppel et al.,
     2009) and optional subword cl100k BPE entropy when tiktoken is installed.

3. Calibrated Windowed Logistic Regression (Cox, 1958; Platt, 1999):
   Learned offline over standardized features z_j = clip((x_j - mu_j) / s_j, -4, 4)
   and shipped in ``ai_detector_model.json``:
       p = 1 / (1 + exp(-(b_0 + sum_j w_j z_j)))
   where z_j is standardized feature j, w_j its Platt-calibrated L2-regularized
   weight, and b_0 the intercept. Long documents (> 320 words) are partitioned
   into ~220-word consecutive-paragraph windows matching the training length scale
   (preventing sample-size drift on multi-thousand-word manuscripts). Uncertainty
   bands [ci_low, ci_high] are 5th-95th percentiles over bootstrap-refitted models
   (Efron & Tibshirani, 1993) crossed with sentence/window resamples. Passages with
   fewer than 150 masked prose words return ``status = "insufficient_text"``.

4. Optional Offline Local Causal LM Scoring (Never Downloads):
   If PyTorch + transformers and a LOCAL causal LM snapshot exist under
   ~/.cache/huggingface/hub or TEXPAD_LM_DIR:
   - True token perplexity PPL = exp(-(1/T) sum_t log p(x_t | x_<t))
     (Jelinek et al., 1977).
   - Fast-DetectGPT analytic conditional probability curvature
     d = (sum_t log p(x_t) - sum_t mu_t) / sqrt(sum_t var_t) (Bao et al., ICLR 2024).
   - Binoculars cross-perplexity ratio B(s) = log PPL_obs(s) / log X-PPL_{obs,perf}(s)
     when an observer + performer model pair is locally configured (Hans et al., ICML 2024).
   - Optional local Ollama probe when explicitly enabled and responding on 127.0.0.1:11434.

Honest Limitations:
   This is a local diagnostic estimate trained on a small offline benchmark.
   It CANNOT reproduce proprietary Turnitin, GPTZero, Originality.ai, Copyleaks,
   or ZeroGPT scores. False positives are possible (especially for formal or
   formulaic human technical prose and non-native writers), and a high score is
   NOT proof of AI generation or academic misconduct.

Compatible with Python 3.9+ standard library (numpy / tiktoken / torch optional).
"""

import hashlib
import json
import math
import os
import random
import re
import urllib.request
from collections import Counter

_HERE = os.path.dirname(os.path.abspath(__file__))
MODEL_PATH = os.path.join(_HERE, "ai_detector_model.json")
MIN_DOC_WORDS = 150
MIN_PARA_WORDS = 50
WINDOW_TARGET_WORDS = 220
WINDOW_MAX_WORDS = 320

DISCLAIMER = (
    "Local stylometric diagnostic estimate only (TeXPad calibrated logistic-regression detector "
    "evaluated on an offline benchmark). It CANNOT reproduce proprietary Turnitin, GPTZero, "
    "Originality.ai, Copyleaks, or ZeroGPT scores; false positives are possible, especially "
    "for formal human technical prose and non-native writers; a high score is NOT proof of "
    "artificial-intelligence use or academic misconduct. Strictly read-only: no text is rewritten."
)

try:  # optional descriptive signal; core shipped model does not require tiktoken
    import tiktoken  # noqa: F401
    _ENC = tiktoken.get_encoding("cl100k_base")
except Exception:
    _ENC = None

# ---------------------------------------------------------------------------
# Lexicons & Structural Patterns
# ---------------------------------------------------------------------------
_DISCOURSE_MARKERS = re.compile(
    r"\b(?:moreover|furthermore|consequently|additionally|notably|crucially|importantly|undoubtedly|"
    r"interestingly|ultimately|essentially|fundamentally|conversely|nonetheless|nevertheless|thereby|whereby|"
    r"in\s+addition|in\s+conclusion|in\s+summary|to\s+summarize|overall|as\s+a\s+result|"
    r"on\s+the\s+other\s+hand|by\s+contrast|in\s+essence|taken\s+together|collectively)\b",
    re.I,
)

# Post-2023 excess scientific vocabulary (Kobak et al., Science Advances 2025).
_LLM_VOCAB = re.compile(
    r"\b(?:delv(?:e|es|ed|ing)|intricate|intricacies|underscor(?:e|es|ed|ing)|showcas(?:e|es|ed|ing)|pivotal|realm|"
    r"meticulous(?:ly)?|comprehensive(?:ly)?|crucial(?:ly)?|enhanc(?:e|es|ed|ing|ement)|invaluable|valuable|"
    r"leverag(?:e|es|ed|ing)|robust(?:ness)?|seamless(?:ly)?|multifaceted|landscape|foster(?:s|ed|ing)?|holistic|nuanced|"
    r"streamlin(?:e|es|ed|ing)|tapestry|commendable|noteworthy|paramount|profound(?:ly)?|elucidat(?:e|es|ed|ing)|"
    r"facilitat(?:e|es|ed|ing)|interplay|unwavering|groundbreaking|transformative|cutting-edge|versatil(?:e|ity)|"
    r"empower(?:s|ed|ing)?|navigat(?:e|es|ing)|encompass(?:es|ed|ing)?|garner(?:s|ed)?|bolster(?:s|ed|ing)?|"
    r"harness(?:es|ed|ing)?|unlock(?:s|ed|ing)?|insightful|insights?|vital|innovative|significantly|"
    r"notably|ensur(?:e|es|ed|ing)|key\s+role|nuances?|evolving|paving|synerg(?:y|ies|istic))\b",
    re.I,
)

_LLM_CLICHE_PAT = re.compile(
    r"\b(?:delves?\s+into|delving\s+into|rich\s+tapestry|tapestry\s+of|testament\s+to|"
    r"plays?\s+an?\s+(?:pivotal|crucial|vital|key|significant|critical|important)\s+role|"
    r"(?:pivotal|crucial|vital)\s+role|underscores?\s+the\s+(?:importance|need|potential|significance)|"
    r"in\s+the\s+realm\s+of|ever-(?:evolving|changing|growing|increasing)|navigat(?:e|ing)\s+the\s+complexities|"
    r"it\s+is\s+(?:important|worth|essential|crucial)\s+(?:to\s+)?not(?:e|ing)|holistic\s+approach|multifaceted\s+nature|"
    r"seamless(?:ly)?\s+integrat\w+|robust\s+framework|comprehensive\s+(?:overview|understanding|analysis|framework|evaluation)|"
    r"fostering\s+innovation|harness(?:ing)?\s+the\s+power|in\s+today'?s\s+(?:world|rapidly|fast)|"
    r"a\s+wide\s+(?:range|array|variety)\s+of|serves?\s+as\s+a\s+(?:foundation|cornerstone|testament|valuable)|"
    r"paving\s+the\s+way|sheds?\s+light\s+on|a\s+deeper\s+understanding|valuable\s+insights?|"
    r"offers?\s+a\s+(?:promising|valuable|powerful|robust|comprehensive)|by\s+(?:leveraging|harnessing)|"
    r"(?:this|the\s+present)\s+(?:study|paper|report|work|section|chapter)\s+(?:aims|seeks|addresses\s+this\s+gap)|"
    r"stands?\s+as\s+a|a\s+crucial\s+step|lays?\s+the\s+(?:groundwork|foundation)|"
    r"remains?\s+one\s+of\s+the\s+(?:central|key|major|primary)\s+challenges|"
    r"bridges?\s+the\s+gap|address(?:es|ing)\s+this\s+gap|highlights?\s+the\s+(?:importance|need|potential)|"
    r"demonstrat(?:es|ing)\s+the\s+(?:potential|effectiveness|efficacy)\s+of|"
    r"in\s+recent\s+years|over\s+the\s+(?:past|last)\s+(?:few\s+)?decades)\b",
    re.I,
)

_CONTRASTIVE_PAT = re.compile(
    r"\b(?:not\s+(?:merely|only|just)\s+[^.]{3,55},?\s+but\s+(?:also|rather)?|"
    r"lies?\s+not\s+in\s+[^,]{3,45},\s+but\s+in|rather\s+than\s+(?:merely|simply)|"
    r"stands?\s+in\s+stark\s+contrast)\b",
    re.I,
)

_TRICOLON = re.compile(r"\b\w+(?:\s+\w+){0,3},\s+\w+(?:\s+\w+){0,3},?\s+and\s+\w+")
_PART_TAIL = re.compile(
    r",\s+(?:thereby\s+|thus\s+)?(?:enabling|ensuring|highlighting|underscoring|providing|offering|allowing|making|"
    r"leading|resulting|facilitating|demonstrating|showcasing|paving|fostering|reflecting|contributing|"
    r"emphasizing|emphasising|reducing|improving|enhancing|supporting|revealing|indicating|creating)\b",
    re.I,
)
_GERUND_INF_OPENER = re.compile(
    r"^(?:by\s+[a-z]{4,}ing\b|to\s+[a-z]{3,}\b|"
    r"[a-z]{5,}ing\s+(?:the|a|an|this|these|such|its|their|both|all|[a-z]{4,})\b)",
    re.I,
)

_SUBORD_OPENERS = {"although", "though", "while", "whereas", "because", "since", "unless", "when", "whenever", "if", "once", "until", "after", "before"}
_PREP_OPENERS = {"in", "on", "at", "for", "from", "by", "with", "within", "across", "during", "through", "under", "over", "between", "among", "upon", "despite", "beyond", "without"}
_TRANS_OPENERS = {"however", "moreover", "furthermore", "additionally", "consequently", "therefore", "thus", "hence", "meanwhile", "conversely", "nevertheless", "nonetheless", "specifically", "notably", "importantly", "crucially", "similarly", "finally", "second", "third", "first", "overall", "ultimately"}
_FORMULAIC_OPENERS = {"moreover", "furthermore", "additionally", "consequently", "notably", "importantly", "crucially", "overall", "ultimately", "conversely", "nonetheless", "nevertheless", "essentially", "fundamentally", "interestingly", "undoubtedly"}
_DET_OPENERS = {"the", "this", "these", "that", "those", "a", "an", "each", "every", "such", "both", "all", "several", "many", "most", "some"}
_MODALS = {"can", "could", "may", "might", "must", "shall", "should", "will", "would"}
_NEGATIONS = {"not", "no", "never", "none", "nor", "cannot", "neither"}
_PRON12 = {"i", "me", "my", "we", "us", "our", "you", "your"}
_STOP = {"the", "of", "and", "in", "to", "a", "for", "is", "are", "with", "that", "as", "by", "on", "from", "at", "be",
         "an", "or", "this", "was", "were", "it", "its", "which", "can", "these", "such", "has", "have", "been", "not"}

_PLACEHOLDERS = {"XMATH", "XREF", "NUM", "XCODE", "XURL", "XCITE"}
_TOKEN_RE = re.compile(r"\b(?:XMATH|XREF|NUM|XCODE|XURL|XCITE)\b|[A-Za-z]+(?:['\u2019][A-Za-z]+)?(?:-[A-Za-z]+)*")
_PH_RUN = re.compile(r"\b(?:XMATH|XREF|NUM|XCODE|XURL|XCITE)\b(?:[\s,;\u2013\-/=+*x\u00d7]*\b(?:XMATH|XREF|NUM|XCODE|XURL|XCITE)\b)+")

# ---------------------------------------------------------------------------
# 1. Technical Masking (LaTeX, Math, Citations, Numbers, Code, Tables, Figures)
# ---------------------------------------------------------------------------
_MATH_ENVS = r"equation|align|alignat|gather|multline|eqnarray|displaymath|math|flalign|IEEEeqnarray|subequations"
_DROP_ENVS = (
    r"figure|table|tabular|tabularx|tabulary|longtable|lstlisting|verbatim|Verbatim|minted|thebibliography|"
    r"tikzpicture|pgfpicture|algorithm|algorithmic|algorithm2e|wrapfigure|sidewaystable|sidewaysfigure|"
    r"filecontents|comment|forest|IEEEkeywords|keywords|titlepage"
)
_STRIP_BRACED_CMDS = (
    "author", "title", "date", "thanks", "IEEEcompsocthanksitem", "markboth", "affil", "address", "email",
    "color", "pagecolor", "hypersetup", "caption", "label", "index", "footnote", "vspace", "hspace",
    "includegraphics", "bibliographystyle", "bibliography", "addcontentsline", "input", "include",
    "setlength", "addbibresource", "graphicspath", "newcommand", "renewcommand", "providecommand",
    "part", "chapter", "section", "subsection", "subsubsection", "paragraph", "subparagraph", "IEEEkeywords",
)
_UNITS = (
    r"%|percent|\u00b0C|\u00b0|K|mm|cm|m|km|nm|\u00b5m|\u03bcm|um|mg|g|kg|\u00b5g|\u03bcg|ml|mL|L|s|ms|min|h|hr|"
    r"Hz|kHz|MHz|GHz|Pa|kPa|MPa|GPa|N|J|kJ|W|kW|MW|V|mV|kV|A|mA|mol|mmol|mM|\u00b5M|\u03bcM|dB|rpm|bar|atm|ppm|"
    r"px|pt|bp|kb|Mb|Gb|GB|MB|kDa|Da"
)


def _is_latex(t):
    return bool(re.search(r"\\(?:begin|section|subsection|chapter|cite\w*|textbf|emph|documentclass|ref|label|eqref|IEEEPARstart)\b|\$[^$\n]{1,120}\$", t))


def _strip_braced_cmds(text, cmds):
    """Remove \\cmd[opt]{...} with balanced brace parsing (handles nested braces)."""
    pat = re.compile(r"\\(?:" + "|".join(cmds) + r")\*?(?:\[[^\]]*\])?\{")
    out = []
    i = 0
    n = len(text)
    while i < n:
        m = pat.search(text, i)
        if not m:
            out.append(text[i:])
            break
        out.append(text[i:m.start()])
        j = m.end()
        depth = 1
        while j < n and depth > 0:
            ch = text[j]
            if ch == "{" and (j == 0 or text[j - 1] != "\\"):
                depth += 1
            elif ch == "}" and (j == 0 or text[j - 1] != "\\"):
                depth -= 1
            j += 1
        out.append("\n\n")
        i = j
    return "".join(out)


def mask_text(raw):
    """Return a list of masked prose paragraphs (strings). Never modifies the input."""
    t = (raw or "").replace("\r\n", "\n").replace("\r", "\n")
    if _is_latex(t):
        t = re.sub(r"(?<!\\)%[^\n]*", "", t)
        if "\\begin{document}" in t:
            t = t.split("\\begin{document}", 1)[1]
        if "\\end{document}" in t:
            t = t.split("\\end{document}", 1)[0]
        # Rejoin IEEE drop-cap initial: \IEEEPARstart{R}{heumatoid} -> Rheumatoid
        t = re.sub(r"\\IEEEPARstart\{([^{}]*)\}\{([^{}]*)\}", r"\1\2", t)
        for _ in range(3):
            t = re.sub(r"\\begin\{((?:%s)\*?)\}[\s\S]*?\\end\{\1\}" % _DROP_ENVS, "\n\n", t)
        for _ in range(2):
            t = re.sub(r"\\begin\{((?:%s)\*?)\}[\s\S]*?\\end\{\1\}" % _MATH_ENVS, " XMATH ", t)
        t = re.sub(r"\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]", " XMATH ", t)
        t = re.sub(r"\\\([\s\S]*?\\\)|(?<!\\)\$[^$]{1,400}?(?<!\\)\$", " XMATH ", t)
        t = re.sub(r"\\(?:citet|textcite|citeauthor|Citet|Textcite)\*?(?:\[[^\]]*\]){0,2}\{[^}]*\}", " XCITE ", t)
        t = re.sub(r"~?\\(?:cite\w*|parencite|autocite|footcite|supercite|nocite)\*?(?:\[[^\]]*\]){0,2}\{[^}]*\}", "", t)
        t = re.sub(r"~?\\(?:ref|eqref|autoref|cref|Cref|pageref|vref|nameref)\*?(?:\[[^\]]*\])?\{[^}]*\}", " XREF ", t)
        # Unwrap color/link text wrappers before stripping metadata commands
        t = re.sub(r"\\href\{[^}]*\}\{([^{}]*)\}", r"\1", t)
        t = re.sub(r"\\url\{[^}]*\}", " XURL ", t)
        t = re.sub(r"\\(?:textcolor|colorbox)\{[^}]*\}\{([^{}]*)\}", r"\1", t)
        t = re.sub(r"\\(?:SI|qty|SIrange)\{[^}]*\}(?:\{[^}]*\})*|\\num\{[^}]*\}", " NUM ", t)
        t = re.sub(r"\\texttt\{[^{}]*\}", " XCODE ", t)
        for _ in range(2):
            t = re.sub(r"\\(?:textbf|textit|emph|underline|textsc|textrm|textsf|mbox|text|uline|enquote|textup|textmd)\{([^{}]*)\}", r"\1", t)
        # Balanced-brace strip for metadata/titles/colors/headings/labels
        t = _strip_braced_cmds(t, _STRIP_BRACED_CMDS)
        t = re.sub(r"\\item\b(?:\[[^\]]*\])?", "\n\n", t)
        t = re.sub(r"\\(?:begin|end)\{(?:itemize|enumerate|description|abstract|center|quote|quotation)\}", "\n\n", t)
        t = t.replace("---", " \u2014 ").replace("--", "\u2013").replace("``", "\"").replace("''", "\"")
        t = re.sub(r"\\\\", " ", t)
        t = re.sub(r"\\(?:begin|end)\{[^}]*\}(?:\[[^\]]*\])?", " ", t)
        t = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", " ", t)
        t = re.sub(r"\\.", " ", t)
        t = re.sub(r"[{}~]", " ", t)

    # Plain-text / reStructuredText / Markdown masks (also applied after LaTeX).
    t = re.sub(r"^\s*```[\s\S]*?^\s*```", "\n\n", t, flags=re.M)
    t = re.sub(r"^\s*#{1,6}\s.*$", "\n\n", t, flags=re.M)
    t = re.sub(r"\[(?:math|equation|formula)\]", " XMATH ", t, flags=re.I)
    t = re.sub(r"https?://\S+|www\.\S+", " XURL ", t)
    t = re.sub(r":[a-z]+:`[^`]*`", " XCODE ", t)
    t = re.sub(r"``[^`]+``|`[^`\n]+`", " XCODE ", t)
    t = re.sub(r"\b[A-Za-z_]\w*\([^()\s]{0,30}\)", " XCODE ", t)
    t = re.sub(r"\b[A-Za-z_]\w+(?:\.[A-Za-z_]\w+)+\b", " XCODE ", t)
    t = re.sub(r"\b\w*_\w+\b", " XCODE ", t)
    t = re.sub(r"\b[a-z]+[A-Z]\w*\b", " XCODE ", t)
    t = re.sub(r"\[\d+(?:\s*[,\u2013-]\s*\d+)*\]_?", "", t)
    t = re.sub(r"\((?=[^()]{0,140}\b(?:1[89]|20)\d{2}[a-z]?\b)(?=[^()]*[A-Z][a-z])[^()]{0,140}\)", "", t)
    t = re.sub(r"(?<![\w.])[-+\u2212\u00b1]?\d+(?:[.,]\d+)*(?:\s?(?:%s))?(?![\w])" % _UNITS, " NUM ", t)
    t = re.sub(r"\b[A-Za-z]?\d[\w-]*\b", " NUM ", t)
    # Protect common academic abbreviations so they do not split sentences
    t = re.sub(r"\be\.\s?g\.", "eg", t, flags=re.I)
    t = re.sub(r"\bi\.\s?e\.", "ie", t, flags=re.I)
    t = re.sub(r"\bet\s+al\.", "et al", t)
    t = re.sub(r"\b(Fig|Figs|Eq|Eqs|Sec|Ch|Dr|Prof|vs|cf|No|Vol|pp|approx|resp|Ref|Refs|Tab|etc|Mr|Mrs|Ms|St|Jr|viz|ca)\.", r"\1", t)

    paras = []
    for blk in re.split(r"\n\s*\n", t):
        clean = re.sub(r"\s+", " ", blk).strip()
        clean = _PH_RUN.sub(lambda m: m.group(0).split()[0].strip(",;"), clean)
        clean = re.sub(r"\s+([,.;:!?])", r"\1", clean)
        clean = re.sub(r"\(\s*[,;]?\s*\)", "", clean).strip()
        real = [w for w in _TOKEN_RE.findall(clean) if w not in _PLACEHOLDERS]
        # Skip short fragments, affiliation lines, or pure semicolon/comma keyword lists without sentence structure
        if len(real) < 8:
            continue
        if len(real) < 35 and not re.search(r"[.!?]", clean):
            continue
        if clean.startswith(":") and clean.count(";") >= 3:
            continue
        if "corresponding author" in clean.lower() and ("mail" in clean.lower() or "@" in clean):
            continue
        paras.append(clean)
    return paras


def split_sentences(para):
    raw = re.split(r"(?<=[.!?])[\"'\u201d\u2019)\]]*\s+(?=[\"'\u201c\u2018(\[]?[A-Z])", para)
    out = []
    for s in raw:
        s = s.strip()
        if len([w for w in _TOKEN_RE.findall(s) if w not in _PLACEHOLDERS]) >= 3:
            out.append(s)
        elif out and s:
            out[-1] = out[-1] + " " + s
    return out


def _tokens(s):
    return _TOKEN_RE.findall(s)


def _real_words(toks):
    return [w.lower() for w in toks if w not in _PLACEHOLDERS]


def _classify_opener(sent):
    toks = _tokens(sent)
    if not toks:
        return "other"
    if toks[0] in _PLACEHOLDERS:
        return "placeholder"
    w0 = toks[0].lower()
    if w0 in _TRANS_OPENERS:
        return "transition"
    if w0 in _SUBORD_OPENERS:
        return "subordinate"
    if w0 in _PREP_OPENERS:
        return "prepositional"
    if w0.endswith("ing") and len(w0) >= 5:
        return "participial"
    if w0 in _DET_OPENERS:
        return "determiner_np"
    if w0 in ("we", "our", "it", "they", "there", "here", "i", "you"):
        return "pronoun_existential"
    return "bare_subject"


def _cosine(c1, c2):
    if not c1 or not c2:
        return 0.0
    common = set(c1) & set(c2)
    if not common:
        return 0.0
    dot = sum(c1[k] * c2[k] for k in common)
    return dot / max(1e-9, math.sqrt(sum(v * v for v in c1.values())) * math.sqrt(sum(v * v for v in c2.values())))


def _entropy(counter):
    total = float(sum(counter.values()))
    if total <= 0:
        return 0.0
    return -sum((c / total) * math.log2(c / total) for c in counter.values() if c > 0)


def _quantile(vals, q):
    if not vals:
        return 0.0
    sv = sorted(vals)
    pos = q * (len(sv) - 1)
    lo = int(math.floor(pos))
    hi = min(len(sv) - 1, lo + 1)
    frac = pos - lo
    return sv[lo] * (1.0 - frac) + sv[hi] * frac


# ---------------------------------------------------------------------------
# 2. Stylometric Features
# ---------------------------------------------------------------------------
FEATURE_NAMES = [
    # Burstiness & sentence-length rhythm
    "sent_len_cv", "sent_len_iqr_ratio", "lag1_step", "short_sent_frac", "len_band_frac", "mean_sent_len",
    # Opener profile
    "opener_entropy", "opener_class_hhi", "formulaic_opener_rate", "gerund_inf_opener_rate",
    # Discourse, excess LLM vocabulary & rhetorical templates
    "discourse_rate", "llm_vocab_rate", "cliche_rate", "contrastive_trope_rate",
    "tricolon_rate", "participial_tail_rate",
    # Lexical diversity
    "mattr50", "yules_k",
    # Punctuation & paragraph cadence
    "punct_entropy", "comma_rate", "paren_rate", "colon_semicolon_rate", "emdash_rate",
    "para_len_cv", "uniform_para_frac",
    # Function-word profile (closed-class words)
    "func_the", "func_of", "func_and", "func_in", "func_to", "func_is_are",
    "func_that", "func_which", "func_as", "func_by", "func_it",
    # Descriptive / register-sensitive (not required in domain-robust model)
    "avg_word_len", "long_word_frac", "adj_cosine", "this_these_opener",
    "pron12_rate", "modal_rate", "negation_rate", "contraction_rate",
    "placeholder_rate", "cl100k_bpe_entropy",
]

# Always excluded from modeling (masking density / optional dependency)
MODEL_EXCLUDE = {"placeholder_rate", "cl100k_bpe_entropy"}


def passage_features(paragraphs):
    """Compute the feature dict + raw statistics for a list of masked paragraphs."""
    sents_by_para = [split_sentences(p) for p in paragraphs]
    sents = [s for ps in sents_by_para for s in ps]
    toks = [_tokens(s) for s in sents]
    lens = [len(t) for t in toks]
    words = [w for t in toks for w in _real_words(t)]
    n_w, n_s, n_tok = len(words), len(sents), sum(lens)
    st = {
        "n_words": n_w, "n_sentences": n_s,
        "n_paragraphs": len([p for p in sents_by_para if p]),
        "sent_lens": lens,
    }
    if n_w == 0 or n_s == 0:
        return None, st
    f = {}
    text = " ".join(sents)
    per100 = 100.0 / max(1, n_w)

    # Sentence-length dispersion & rhythm
    mu = sum(lens) / float(n_s)
    sd = math.sqrt(sum((x - mu) ** 2 for x in lens) / float(n_s))
    ok3 = n_s >= 3
    f["sent_len_cv"] = sd / max(1.0, mu) if ok3 else None
    if ok3:
        q25, q50, q75 = _quantile(lens, 0.25), _quantile(lens, 0.50), _quantile(lens, 0.75)
        f["sent_len_iqr_ratio"] = (q75 - q25) / max(1.0, q50)
        f["lag1_step"] = sum(abs(lens[i + 1] - lens[i]) for i in range(n_s - 1)) / float((n_s - 1) * max(1.0, mu))
    else:
        f["sent_len_iqr_ratio"] = None
        f["lag1_step"] = None
    best, best_lo = 0, 0
    for lo in range(min(lens), max(lens) + 1):
        c = sum(1 for x in lens if lo <= x <= lo + 4)
        if c > best:
            best, best_lo = c, lo
    f["len_band_frac"] = best / float(n_s) if ok3 else None
    st["len_band"] = (best_lo, best_lo + 4, best)
    f["short_sent_frac"] = sum(1 for x in lens if x <= 11) / float(n_s) if ok3 else None
    st["short_sent_count"] = sum(1 for x in lens if x <= 11)
    f["mean_sent_len"] = mu

    # Opener diversity
    first = [(_real_words(t) or ["_"])[0] for t in toks]
    oc = Counter(first)
    f["opener_entropy"] = _entropy(oc) / math.log2(n_s) if ok3 else None
    st["top_opener"] = oc.most_common(1)[0] if oc else ("", 0)
    cls = Counter(_classify_opener(s) for s in sents)
    f["opener_class_hhi"] = sum((c / float(n_s)) ** 2 for c in cls.values()) if ok3 else None
    st["opener_classes"] = dict(cls)
    f["formulaic_opener_rate"] = sum(1 for w in first if w in _FORMULAIC_OPENERS) / float(n_s)
    f["gerund_inf_opener_rate"] = sum(1 for s in sents if _GERUND_INF_OPENER.match(s)) / float(n_s)

    # Discourse, Kobak-2025 excess vocabulary, stock phrases, tropes, tricolons, participial tails
    disc = [m.group(0).lower() for m in _DISCOURSE_MARKERS.finditer(text)]
    voc = [m.group(0).lower() for m in _LLM_VOCAB.finditer(text)]
    cli = [m.group(0) for m in _LLM_CLICHE_PAT.finditer(text)]
    contr = [m.group(0) for m in _CONTRASTIVE_PAT.finditer(text)]
    tri = len(_TRICOLON.findall(text))
    part = [m.group(0) for m in _PART_TAIL.finditer(text)]
    f["discourse_rate"] = len(disc) * per100
    f["llm_vocab_rate"] = len(voc) * per100
    f["cliche_rate"] = len(cli) * per100
    f["contrastive_trope_rate"] = len(contr) * per100
    f["tricolon_rate"] = tri / float(n_s)
    f["participial_tail_rate"] = len(part) / float(n_s)
    st.update({
        "discourse_hits": disc, "vocab_hits": voc, "cliche_hits": cli,
        "contrastive_hits": contr, "tricolons": tri, "participial_tails": part,
    })

    # Lexical diversity: MATTR-50 and Yule's K
    win = 50
    if n_w >= win:
        vals = [len(set(words[i:i + win])) / float(win) for i in range(0, n_w - win + 1, 5)]
        f["mattr50"] = sum(vals) / len(vals)
    else:
        f["mattr50"] = len(set(words)) / float(n_w)
    uni = Counter(words)
    spec = Counter(uni.values())
    m2 = sum(m * m * v for m, v in spec.items())
    f["yules_k"] = 10000.0 * max(0.0, m2 - n_w) / float(max(1, n_w * n_w))

    # Punctuation & paragraph cadence
    pc = Counter(re.findall(r"[,;:()\u2014\u2013]", text))
    f["punct_entropy"] = _entropy(pc) / math.log2(6.0) if sum(pc.values()) >= 2 else 0.0
    f["comma_rate"] = pc.get(",", 0) * per100
    f["paren_rate"] = pc.get("(", 0) * per100
    f["colon_semicolon_rate"] = (pc.get(":", 0) + pc.get(";", 0)) * per100
    f["emdash_rate"] = (pc.get("\u2014", 0) + len(re.findall(r"\s\u2013\s", text))) * per100

    pw = []
    uni_p = 0
    for ps in sents_by_para:
        if not ps:
            continue
        w_cnt = len(_real_words(_tokens(" ".join(ps))))
        pw.append(w_cnt)
        if 3 <= len(ps) <= 5 and 60 <= w_cnt <= 140:
            uni_p += 1
    if len(pw) >= 2:
        pm = sum(pw) / float(len(pw))
        f["para_len_cv"] = math.sqrt(sum((x - pm) ** 2 for x in pw) / len(pw)) / max(1.0, pm)
        f["uniform_para_frac"] = uni_p / float(len(pw))
    else:
        f["para_len_cv"] = None
        f["uniform_para_frac"] = None

    # Closed-class function-word profile
    f["func_the"] = uni.get("the", 0) * per100
    f["func_of"] = uni.get("of", 0) * per100
    f["func_and"] = uni.get("and", 0) * per100
    f["func_in"] = uni.get("in", 0) * per100
    f["func_to"] = uni.get("to", 0) * per100
    f["func_is_are"] = (uni.get("is", 0) + uni.get("are", 0)) * per100
    f["func_that"] = uni.get("that", 0) * per100
    f["func_which"] = uni.get("which", 0) * per100
    f["func_as"] = uni.get("as", 0) * per100
    f["func_by"] = uni.get("by", 0) * per100
    f["func_it"] = uni.get("it", 0) * per100

    # Descriptive / register features
    f["avg_word_len"] = sum(len(w) for w in words) / float(n_w)
    f["long_word_frac"] = sum(1 for w in words if len(w) >= 10) / float(n_w)
    vecs = [Counter(w for w in _real_words(t) if len(w) >= 3 and w not in _STOP) for t in toks]
    adj = [_cosine(vecs[i], vecs[i + 1]) for i in range(n_s - 1)]
    f["adj_cosine"] = sum(adj) / len(adj) if adj else None
    f["this_these_opener"] = sum(1 for w in first if w in ("this", "these")) / float(n_s)
    f["pron12_rate"] = sum(uni.get(w, 0) for w in _PRON12) * per100
    f["modal_rate"] = sum(uni.get(w, 0) for w in _MODALS) * per100
    f["negation_rate"] = sum(uni.get(w, 0) for w in _NEGATIONS) * per100
    f["contraction_rate"] = sum(1 for w in words if ("'" in w or "\u2019" in w)) * per100
    f["placeholder_rate"] = (n_tok - n_w) / float(max(1, n_tok))

    # Optional cl100k BPE token entropy (descriptive only when tiktoken is available)
    if _ENC is not None and n_w >= 25:
        try:
            btoks = _ENC.encode(text)
            if len(btoks) >= 20:
                bc = Counter(btoks)
                f["cl100k_bpe_entropy"] = _entropy(bc) / max(1.0, math.log2(len(btoks)))
            else:
                f["cl100k_bpe_entropy"] = None
        except Exception:
            f["cl100k_bpe_entropy"] = None
    else:
        f["cl100k_bpe_entropy"] = None

    st["mean_len"], st["sd_len"] = mu, sd
    return f, st


# ---------------------------------------------------------------------------
# 3. Calibrated Windowed Logistic-Regression Model (Weights Shipped as JSON)
# ---------------------------------------------------------------------------
_MODEL_CACHE = {"mtime": None, "model": None}


def load_model():
    try:
        mt = os.path.getmtime(MODEL_PATH)
    except OSError:
        return None
    if _MODEL_CACHE["mtime"] != mt:
        try:
            with open(MODEL_PATH, encoding="utf-8") as fh:
                _MODEL_CACHE["model"] = json.load(fh)
            _MODEL_CACHE["mtime"] = mt
        except Exception:
            _MODEL_CACHE["model"] = None
    return _MODEL_CACHE["model"]


def _sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-min(z, 50.0)))
    e = math.exp(max(z, -50.0))
    return e / (1.0 + e)


def _zvec(feats, sub):
    clip_z = float(sub.get("z_clip", 4.0))
    zs = []
    for j, name in enumerate(sub["features"]):
        v = feats.get(name)
        if v is None:
            zs.append(0.0)
        else:
            z = (v - sub["mean"][j]) / (sub["std"][j] or 1.0)
            zs.append(max(-clip_z, min(clip_z, z)))
    return zs


def _logit(zs, coef, b0):
    return b0 + sum(c * z for c, z in zip(coef, zs))


def _resample_features(paragraphs, rng):
    sents = [s for p in paragraphs for s in split_sentences(p)]
    if len(sents) < 3:
        return None
    pick = [sents[rng.randrange(len(sents))] for _ in range(len(sents))]
    if len(paragraphs) >= 2:
        h = len(pick) // 2
        return passage_features([" ".join(pick[:h]), " ".join(pick[h:])])[0]
    return passage_features([" ".join(pick)])[0]


def _make_doc_windows(paragraphs, target_w=WINDOW_TARGET_WORDS, max_w=WINDOW_MAX_WORDS):
    """Partition long documents into ~220-word consecutive-paragraph blocks (matching training scale)."""
    total_w = sum(len(_real_words(_tokens(p))) for p in paragraphs)
    if total_w <= max_w:
        return [paragraphs]
    windows = []
    cur = []
    cur_w = 0
    for p in paragraphs:
        pw = len(_real_words(_tokens(p)))
        if cur and cur_w + pw > max_w and cur_w >= MIN_DOC_WORDS:
            windows.append(cur)
            cur, cur_w = [p], pw
        else:
            cur.append(p)
            cur_w += pw
            if cur_w >= target_w:
                windows.append(cur)
                cur, cur_w = [], 0
    if cur:
        if windows and cur_w < MIN_DOC_WORDS:
            windows[-1].extend(cur)
        else:
            windows.append(cur)
    return windows


def score_paragraphs(paragraphs, level="doc", with_ci=True, n_resample=24):
    """Score one passage (list of masked paragraphs) with the ``level`` model ("doc" or "para")."""
    model = load_model()
    feats, st = passage_features(paragraphs)
    out = {"words": st["n_words"], "sentences": st["n_sentences"], "features": feats, "stats": st}
    min_w = MIN_DOC_WORDS if level == "doc" else MIN_PARA_WORDS
    if feats is None or st["n_words"] < min_w:
        out.update({"status": "insufficient_text", "calibrated_prob": None, "ci_low": None, "ci_high": None, "min_words": min_w})
        return out
    if not model or level not in model.get("models", {}):
        out.update({"status": "no_model", "calibrated_prob": None, "ci_low": None, "ci_high": None})
        return out
    sub = model["models"][level]
    zs = _zvec(feats, sub)
    lg = _logit(zs, sub["coef"], sub["intercept"])
    p = _sigmoid(lg)
    contribs = sorted(((sub["coef"][j] * zs[j], name, zs[j]) for j, name in enumerate(sub["features"])), key=lambda x: -abs(x[0]))
    out.update({"status": "ok", "logit": lg, "calibrated_prob": p, "contributions": contribs})
    if with_ci:
        boots = sub.get("bootstrap", [])
        seed = int(hashlib.md5(" ".join(paragraphs)[:4000].encode("utf-8", "ignore")).hexdigest()[:8], 16)
        rng = random.Random(seed)
        probs = [_sigmoid(_logit(zs, b["coef"], b["intercept"])) for b in boots]
        for r in range(n_resample):
            fr = _resample_features(paragraphs, rng)
            if fr is None:
                break
            b = boots[r % len(boots)] if boots else {"coef": sub["coef"], "intercept": sub["intercept"]}
            probs.append(_sigmoid(_logit(_zvec(fr, sub), b["coef"], b["intercept"])))
        if probs:
            probs.sort()
            lo = probs[int(0.05 * (len(probs) - 1))]
            hi = probs[int(math.ceil(0.95 * (len(probs) - 1)))]
            out["ci_low"], out["ci_high"] = min(lo, p), max(hi, p)
        else:
            out["ci_low"], out["ci_high"] = p, p
    return out


def score_document(paragraphs):
    """Score a full document with Turnitin-style length-matched windowing for long manuscripts."""
    feats_all, st_all = passage_features(paragraphs)
    if feats_all is None or st_all["n_words"] < MIN_DOC_WORDS:
        return {
            "status": "insufficient_text", "words": st_all["n_words"], "sentences": st_all["n_sentences"],
            "features": feats_all, "stats": st_all, "calibrated_prob": None, "ci_low": None, "ci_high": None,
            "min_words": MIN_DOC_WORDS, "windows": [],
        }
    windows = _make_doc_windows(paragraphs)
    if len(windows) <= 1:
        r = score_paragraphs(paragraphs, level="doc", with_ci=True, n_resample=24)
        r["windows"] = []
        return r

    model = load_model()
    if not model or "doc" not in model.get("models", {}):
        return {
            "status": "no_model", "words": st_all["n_words"], "sentences": st_all["n_sentences"],
            "features": feats_all, "stats": st_all, "calibrated_prob": None, "ci_low": None, "ci_high": None,
            "windows": [],
        }

    sub = model["models"]["doc"]
    boots = sub.get("bootstrap", [])
    win_results = []
    tot_w = 0
    weighted_p = 0.0
    contrib_sum = Counter()
    z_sum = Counter()
    win_zs = []
    win_n_resample = 3 if len(windows) <= 12 else 0
    for idx, wparas in enumerate(windows, 1):
        wr = score_paragraphs(wparas, level="doc", with_ci=True, n_resample=win_n_resample)
        if wr.get("status") != "ok":
            continue
        ww = wr["words"]
        tot_w += ww
        weighted_p += wr["calibrated_prob"] * ww
        for c, name, z in wr["contributions"]:
            contrib_sum[name] += c * ww
            z_sum[name] += z * ww
        win_zs.append((ww, _zvec(wr["features"], sub)))
        win_results.append({
            "window_index": idx,
            "words": ww,
            "sentences": wr["sentences"],
            "calibrated_prob": round(wr["calibrated_prob"], 4),
            "ci_low": round(wr["ci_low"], 4),
            "ci_high": round(wr["ci_high"], 4),
            "preview": wparas[0][:120] + ("..." if len(wparas[0]) > 120 else ""),
        })

    if not win_results or tot_w <= 0:
        return score_paragraphs(paragraphs, level="doc", with_ci=True, n_resample=24)

    p_doc = weighted_p / float(tot_w)
    # Cross window bootstrap with parameter bootstrap for honest document-level 90% uncertainty band
    seed = int(hashlib.md5(" ".join(paragraphs)[:4000].encode("utf-8", "ignore")).hexdigest()[:8], 16)
    rng = random.Random(seed)
    boot_ps = []
    n_win = len(win_zs)
    for b_idx in range(max(40, len(boots))):
        b = boots[b_idx % len(boots)] if boots else {"coef": sub["coef"], "intercept": sub["intercept"]}
        # Resample windows with replacement
        num, den = 0.0, 0
        for _ in range(n_win):
            ww, wz = win_zs[rng.randrange(n_win)]
            num += _sigmoid(_logit(wz, b["coef"], b["intercept"])) * ww
            den += ww
        if den > 0:
            boot_ps.append(num / float(den))
    boot_ps.sort()
    ci_lo = min(p_doc, boot_ps[int(0.05 * (len(boot_ps) - 1))]) if boot_ps else p_doc
    ci_hi = max(p_doc, boot_ps[int(math.ceil(0.95 * (len(boot_ps) - 1)))]) if boot_ps else p_doc

    contribs = sorted(
        ((contrib_sum[n] / float(tot_w), n, z_sum[n] / float(tot_w)) for n in sub["features"]),
        key=lambda x: -abs(x[0]),
    )
    return {
        "status": "ok",
        "words": st_all["n_words"],
        "sentences": st_all["n_sentences"],
        "features": feats_all,
        "stats": st_all,
        "logit": math.log(max(1e-6, p_doc) / max(1e-6, 1.0 - p_doc)),
        "calibrated_prob": p_doc,
        "ci_low": ci_lo,
        "ci_high": ci_hi,
        "contributions": contribs,
        "windows": win_results,
    }


# ---------------------------------------------------------------------------
# Plain-English Explanations
# ---------------------------------------------------------------------------
def _ref(model, level, name):
    try:
        return model["human_reference"][level][name]
    except Exception:
        return None


def _fmt_band(r, nd=2):
    if not r:
        return ""
    return " (human benchmark typically %.*f\u2013%.*f)" % (nd, r[0], nd, r[1])


_LABELS = {
    "comma_rate": "commas", "paren_rate": "parentheses", "colon_semicolon_rate": "colons/semicolons",
    "func_the": "uses of 'the'", "func_of": "uses of 'of'", "func_and": "uses of 'and'",
    "func_in": "uses of 'in'", "func_to": "uses of 'to'", "func_is_are": "uses of 'is/are'",
    "func_that": "uses of 'that'", "func_which": "uses of 'which'", "func_as": "uses of 'as'",
    "func_by": "uses of 'by'", "func_it": "uses of 'it'",
    "pron12_rate": "first/second-person pronouns (I, we, you)",
    "modal_rate": "modal verbs (can, may, would...)", "negation_rate": "negations (not, no, never)",
    "contraction_rate": "contractions (it's, don't)", "emdash_rate": "em-dashes",
}


def _describe(name, f, st, model, level):
    v = f.get(name)
    r = _ref(model, level, name)
    n_s, n_w = st["n_sentences"], st["n_words"]
    if name in ("sent_len_cv", "sent_len_iqr_ratio", "lag1_step", "len_band_frac"):
        lo, hi, c = st.get("len_band", (0, 0, 0))
        return ("%d of %d sentences are %d\u2013%d words long; sentence-length coefficient of variation is %.2f "
                "and adjacent step ratio is %.2f%s"
                % (c, n_s, lo, hi, f.get("sent_len_cv") or 0.0, f.get("lag1_step") or 0.0,
                   _fmt_band(_ref(model, level, "sent_len_cv"))))
    if name == "mean_sent_len":
        return "average sentence length is %.1f words%s" % (v or 0.0, _fmt_band(r, 1))
    if name in ("opener_entropy", "opener_class_hhi", "this_these_opener"):
        w, c = st.get("top_opener", ("", 0))
        cls = st.get("opener_classes", {})
        tc = max(cls.items(), key=lambda kv: kv[1]) if cls else ("", 0)
        return ("sentence openers: '%s' starts %d of %d sentences; most common opener type is '%s' (%d of %d)"
                % (w, c, n_s, tc[0].replace("_", " "), tc[1], n_s))
    if name == "short_sent_frac":
        return ("%d of %d sentences are short (<= 11 words; %.0f%%)%s"
                % (st.get("short_sent_count", 0), n_s, 100.0 * (v or 0.0), _fmt_band(r)))
    if name == "formulaic_opener_rate":
        cnt = int(round((v or 0.0) * n_s))
        return "%d of %d sentences open with a formulaic connective (e.g. Moreover, Furthermore, Notably)" % (cnt, n_s)
    if name == "gerund_inf_opener_rate":
        cnt = int(round((v or 0.0) * n_s))
        return "%d of %d sentences open with a 'By V-ing / To V / V-ing' framing clause" % (cnt, n_s)
    if name == "discourse_rate":
        hits = Counter(st.get("discourse_hits", []))
        ex = ", ".join("'%s'%s" % (k, (" \u00d7%d" % c) if c > 1 else "") for k, c in hits.most_common(4))
        return "%d formulaic discourse connectives in %d words%s" % (sum(hits.values()), n_w, (" (" + ex + ")") if ex else "")
    if name == "llm_vocab_rate":
        hits = Counter(st.get("vocab_hits", []))
        ex = ", ".join("'%s'" % k for k, _ in hits.most_common(5))
        return ("%d of %d words match post-2023 excess scientific vocabulary (Kobak et al., 2025)%s"
                % (sum(hits.values()), n_w, (": " + ex) if ex else ""))
    if name == "cliche_rate":
        hits = st.get("cliche_hits", [])
        return "%d stock academic/LLM template phrases%s" % (len(hits), (": " + "; ".join("'%s'" % h for h in hits[:3])) if hits else "")
    if name == "contrastive_trope_rate":
        hits = st.get("contrastive_hits", [])
        return "%d contrastive rhetorical frames ('not merely X, but Y')%s" % (len(hits), (": " + "; ".join("'%s'" % h for h in hits[:2])) if hits else "")
    if name == "tricolon_rate":
        return "%d three-item 'A, B, and C' parallel lists across %d sentences" % (st.get("tricolons", 0), n_s)
    if name == "participial_tail_rate":
        p = st.get("participial_tails", [])
        return "%d trailing participle clauses%s" % (len(p), (" (e.g. '%s ...')" % p[0].strip(", ")) if p else "")
    if name == "mattr50":
        return "vocabulary variety (moving-average type-token ratio, 50-word window) is %.2f%s" % (v or 0.0, _fmt_band(r))
    if name == "yules_k":
        return "word-repetition index Yule's K = %.0f%s" % (v or 0.0, _fmt_band(r, 0))
    if name == "punct_entropy":
        return "punctuation variety (normalized entropy across , ; : ( ) dashes) is %.2f%s" % (v or 0.0, _fmt_band(r))
    if name == "para_len_cv":
        return "paragraph-length variation (CV) is %.2f across %d paragraphs%s" % (v or 0.0, st.get("n_paragraphs", 0), _fmt_band(r))
    if name == "uniform_para_frac":
        return "%.0f%% of paragraphs fall inside the rigid 3\u20135 sentence, 60\u2013140 word cadence box%s" % (100.0 * (v or 0.0), _fmt_band(r))
    if name == "adj_cosine":
        return "word overlap between adjacent sentences (cosine) is %.2f%s" % (v or 0.0, _fmt_band(r))
    if name in _LABELS:
        return "%.1f %s per 100 words%s" % (v or 0.0, _LABELS[name], _fmt_band(r, 1))
    if name in ("avg_word_len", "long_word_frac"):
        return "average word length %.1f letters; %.0f%% of words have 10+ letters" % (f.get("avg_word_len", 0), 100 * f.get("long_word_frac", 0))
    return "%s = %.3f" % (name, v or 0.0)


def explain(result, level="doc", top_k=4):
    """Turn model contributions into plain-English reasons (AI-leaning and human-leaning)."""
    if not result or result.get("status") != "ok":
        if result and result.get("status") == "insufficient_text":
            return {
                "ai_leaning": [], "human_leaning": [], "band": "insufficient_text",
                "summary": ("Insufficient text: %d prose words remain after masking mathematics, citations, "
                            "numbers, and code; at least %d are needed for a calibrated estimate."
                            % (result.get("words", 0), result.get("min_words", MIN_DOC_WORDS))),
            }
        return {"ai_leaning": [], "human_leaning": [], "band": "unavailable", "summary": "No estimate available (model JSON missing)."}
    model = load_model() or {}
    f, st = result["features"], result["stats"]
    ai, hu, seen = [], [], set()
    for c, name, z in result.get("contributions", []):
        if abs(c) < 0.06:
            continue
        key = _describe(name, f, st, model, level)
        if key in seen:
            continue
        seen.add(key)
        item = {"feature": name, "contribution_logit": round(c, 3), "z": round(z, 2), "text": key[0].upper() + key[1:] + "."}
        if c > 0 and len(ai) < top_k:
            ai.append(item)
        elif c < 0 and len(hu) < top_k:
            hu.append(item)
    p = result["calibrated_prob"]
    band = "low" if p < 0.35 else ("uncertain" if p < 0.65 else "elevated")
    summary = ("Calibrated machine-style estimate %.0f%% (90%% uncertainty band %.0f\u2013%.0f%%; %s). "
               % (100 * p, 100 * result.get("ci_low", p), 100 * result.get("ci_high", p), band))
    if ai:
        summary += "Top AI-leaning signal: " + ai[0]["text"]
    if hu:
        summary += " Top human-leaning signal: " + hu[0]["text"]
    return {"ai_leaning": ai, "human_leaning": hu, "summary": summary.strip(), "band": band}


# ---------------------------------------------------------------------------
# Per-Sentence Windows & Plain-English Sentence Explanations
# ---------------------------------------------------------------------------
def sentence_markers(sent):
    """Plain-English local stylometric observations for one sentence."""
    reasons = []
    toks = _tokens(sent)
    rw = _real_words(toks)
    if rw and rw[0] in _FORMULAIC_OPENERS:
        reasons.append("Opens with formulaic connective '%s'" % toks[0])
    voc = sorted(set(m.group(0).lower() for m in _LLM_VOCAB.finditer(sent)))
    if voc:
        reasons.append("Post-2023 excess vocabulary (Kobak et al., 2025): " + ", ".join("'%s'" % v for v in voc[:4]))
    cli = [m.group(0) for m in _LLM_CLICHE_PAT.finditer(sent)]
    if cli:
        reasons.append("Stock template phrase: " + "; ".join("'%s'" % c for c in cli[:2]))
    ct = [m.group(0) for m in _CONTRASTIVE_PAT.finditer(sent)]
    if ct:
        reasons.append("Contrastive rhetorical frame: '%s'" % ct[0][:50])
    pt = _PART_TAIL.search(sent)
    if pt:
        reasons.append("Trailing participle clause '%s ...'" % pt.group(0).strip(", "))
    if _TRICOLON.search(sent):
        reasons.append("Three-item 'A, B, and C' parallel list")
    return reasons


def score_sentence_sequence(sentences, window=1):
    """Score each sentence with the paragraph model on a +/-``window`` sentence context."""
    masked = []
    for s in sentences:
        mp = mask_text(s)
        masked.append(" ".join(mp) if mp else re.sub(r"\s+", " ", s or "").strip())
    model = load_model()
    out = []
    n = len(masked)
    for i, s in enumerate(masked):
        reasons = sentence_markers(s) if s else []
        if not model:
            out.append({"prob": None, "status": "no_model", "reasons": reasons})
            continue
        res, w = None, window
        while w <= 4:
            lo, hi = max(0, i - w), min(n, i + w + 1)
            res = score_paragraphs([" ".join(x for x in masked[lo:hi] if x)], level="para", with_ci=False)
            if res.get("status") == "ok" or (lo == 0 and hi == n):
                break
            w += 1
        lo, hi = max(0, i - 1), min(n, i + 2)
        lens = [len(_tokens(x)) for x in masked[lo:hi] if x]
        if len(lens) >= 3 and max(lens) - min(lens) <= 3:
            reasons.append("Uniform local rhythm: neighbouring sentences are %s words long" % "/".join(str(x) for x in lens))
        out.append({"prob": res.get("calibrated_prob") if res else None, "status": res.get("status") if res else "empty", "reasons": reasons})
    return out


# ---------------------------------------------------------------------------
# 4. Optional Offline Local Causal LM (Fast-DetectGPT + Binoculars + Ollama)
# ---------------------------------------------------------------------------
_LM_CACHE = {}


def _find_local_lms(model_dir=""):
    """Return list of local causal LM directories already on disk (never downloads)."""
    cands = []
    for env_k in ("TEXPAD_LM_DIR", "TEXPAD_LM_PERFORMER_DIR"):
        if os.environ.get(env_k):
            cands.append(os.environ[env_k])
    if model_dir:
        cands.insert(0, model_dir)
    hub = os.path.expanduser("~/.cache/huggingface/hub")
    for name in (
        "models--gpt2", "models--distilgpt2", "models--distilbert--distilgpt2",
        "models--openai-community--gpt2", "models--EleutherAI--pythia-160m",
        "models--EleutherAI--pythia-70m", "models--facebook--opt-125m",
        "models--tiiuae--falcon-7b", "models--tiiuae--falcon-7b-instruct",
    ):
        snap = os.path.join(hub, name, "snapshots")
        if os.path.isdir(snap):
            for d in sorted(os.listdir(snap)):
                cands.append(os.path.join(snap, d))
    found = []
    seen = set()
    for c in cands:
        if c and c not in seen and os.path.isfile(os.path.join(c, "config.json")):
            seen.add(c)
            found.append(c)
    return found


def _probe_ollama_local(timeout=0.35):
    """Non-blocking probe for already-pulled local Ollama models (never downloads)."""
    try:
        req = urllib.request.Request("http://127.0.0.1:11434/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", "ignore"))
            models = [m.get("name") for m in (data.get("models") or []) if m.get("name")]
            return models
    except Exception:
        return []


def optional_lm_metrics(text, model_dir="", max_tokens=768, check_ollama=False):
    """True token perplexity + Fast-DetectGPT curvature + optional Binoculars ratio (LOCAL ONLY).

    Formulas:
      - Perplexity (Jelinek et al., 1977): PPL = exp(-(1/T) sum_t log p(x_t | x_<t))
      - Fast-DetectGPT curvature (Bao et al., ICLR 2024):
            d = (sum_t log p(x_t) - sum_t mu_t) / sqrt(sum_t var_t),
        where mu_t = sum_v p_t(v) log p_t(v) and var_t = sum_v p_t(v) (log p_t(v))^2 - mu_t^2.
      - Binoculars cross-perplexity ratio (Hans et al., ICML 2024), when two compatible local
        causal LMs (observer, performer) are present:
            B(s) = log PPL_obs(s) / log X-PPL_{obs,perf}(s),
        where log X-PPL_{obs,perf}(s) = -(1/T) sum_t sum_v p_perf(v | x_<t) log p_obs(v | x_<t).
    Never downloads weights or queries external APIs.
    """
    paths = _find_local_lms(model_dir)
    if not paths:
        ollama_models = _probe_ollama_local() if check_ollama else []
        return {
            "available": False,
            "ollama_models_detected": ollama_models,
            "reason": (
                "No local causal language model weights found (checked ~/.cache/huggingface/hub and TEXPAD_LM_DIR; "
                "zero downloads performed). Stylometric calibrated logistic regression is used."
            ),
        }
    try:
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
    except Exception:
        return {
            "available": False,
            "reason": "PyTorch/transformers not installed in the active Python runtime; true token perplexity skipped gracefully.",
        }
    try:
        def _load(p):
            if p not in _LM_CACHE:
                tok = AutoTokenizer.from_pretrained(p, local_files_only=True)
                mdl = AutoModelForCausalLM.from_pretrained(p, local_files_only=True)
                mdl.eval()
                _LM_CACHE[p] = (tok, mdl)
            return _LM_CACHE[p]

        obs_path = paths[0]
        tok, mdl = _load(obs_path)
        ids = tok(text, return_tensors="pt").input_ids[:, :max_tokens]
        if ids.shape[1] < 32:
            return {"available": True, "status": "insufficient_text", "model_path": obs_path}
        with torch.no_grad():
            logits = mdl(ids).logits[:, :-1, :].float()
        tgt = ids[:, 1:]
        logp = torch.log_softmax(logits, dim=-1)
        ll = logp.gather(-1, tgt.unsqueeze(-1)).squeeze(-1)
        p = logp.exp()
        mu = (p * logp).sum(-1)
        var = (p * logp * logp).sum(-1) - mu * mu
        curv = float((ll.sum() - mu.sum()) / torch.sqrt(var.sum().clamp_min(1e-6)))
        log_ppl = float(-ll.mean())
        out = {
            "available": True,
            "status": "ok",
            "model_path": obs_path,
            "tokens": int(tgt.shape[1]),
            "token_perplexity": round(math.exp(min(20.0, log_ppl)), 2),
            "fast_detectgpt_curvature": round(curv, 3),
            "note": "Higher Fast-DetectGPT curvature and lower perplexity lean machine-generated (Bao et al., ICLR 2024).",
        }
        # Optional Binoculars score if a second compatible-vocab causal LM is locally available
        if len(paths) >= 2:
            try:
                _, mdl2 = _load(paths[1])
                with torch.no_grad():
                    logits2 = mdl2(ids).logits[:, :-1, :].float()
                if logits2.shape[-1] == logits.shape[-1]:
                    p_perf = torch.softmax(logits2, dim=-1)
                    log_xppl = float(-(p_perf * logp).sum(-1).mean())
                    out["binoculars_score"] = round(log_ppl / max(1e-6, log_xppl), 4)
                    out["binoculars_performer_path"] = paths[1]
                    out["binoculars_note"] = "Lower Binoculars score (< ~0.90) leans machine-generated (Hans et al., ICML 2024)."
            except Exception:
                pass
        return out
    except Exception as e:
        return {"available": False, "reason": "Local causal LM scoring failed cleanly: %s" % e}


# ---------------------------------------------------------------------------
# 5. Descriptive 10-Metric Panel (Backward-Compatible for Studio UI & Gate 17)
# ---------------------------------------------------------------------------
def _clean_prose_paragraphs(raw_text):
    """Backward-compatible helper: masked prose paragraphs with >= 24 real words."""
    return [p for p in mask_text(raw_text) if len(_real_words(_tokens(p))) >= 24]


def _split_sentences(para):
    return split_sentences(para)


def _count_syllables(word):
    w = re.sub(r"[^a-z]", "", word.lower())
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:es|ed|e)$", "", w)
    return max(1, len(re.findall(r"[aeiouy]+", w)))


def _benchmark_summary():
    m = load_model() or {}
    return m.get("benchmark") or {}


_FAMILIES = {
    "turnitin_style": (
        ("para_len_cv", "uniform_para_frac", "discourse_rate", "tricolon_rate", "cliche_rate", "participial_tail_rate", "contrastive_trope_rate"),
        "Paragraph cadence, discourse connectives, tricolons, stock phrases, and participial tails",
    ),
    "gptzero_style": (
        ("sent_len_cv", "sent_len_iqr_ratio", "lag1_step", "short_sent_frac", "len_band_frac", "mean_sent_len"),
        "Sentence-length burstiness (dispersion CV, IQR ratio, lag-1 step, short-sentence punchiness)",
    ),
    "originality_style": (
        ("llm_vocab_rate", "cliche_rate", "contrastive_trope_rate", "tricolon_rate", "participial_tail_rate"),
        "Post-2023 excess academic vocabulary (Kobak et al., 2025), stock phrases, and rhetorical templates",
    ),
    "copyleaks_style": (
        ("opener_entropy", "opener_class_hhi", "formulaic_opener_rate", "gerund_inf_opener_rate", "punct_entropy", "comma_rate", "emdash_rate", "paren_rate", "colon_semicolon_rate"),
        "Syntactic opener diversity, formulaic/gerund openers, and punctuation rhythm",
    ),
    "zerogpt_style": (
        ("mattr50", "yules_k", "func_the", "func_of", "func_and", "func_in", "func_to", "func_is_are", "func_that", "func_which", "func_as", "func_by"),
        "Lexical diversity (MATTR, Yule's K) and closed-class function-word profile",
    ),
}


def compute_ryne_style_metrics(raw_text, _doc_result=None):
    """Descriptive 10-metric stylometric panel + calibrated model consensus (legacy keys preserved)."""
    paras = mask_text(raw_text)
    if not paras:
        clean_all = re.sub(r"\s+", " ", raw_text or "").strip()
        paras = [clean_all] if clean_all else []
    sents = [s for p in paras for s in split_sentences(p)]
    swl = [_real_words(_tokens(s)) for s in sents]
    swl = [sw for sw in swl if len(sw) >= 3]
    s_lens = [len(sw) for sw in swl]
    all_words = [w for sw in swl for w in sw]
    n_words, n_sents = len(all_words), len(s_lens)
    res = {
        "analyzed_words": n_words, "analyzed_sentences": n_sents, "analyzed_paragraphs": len(paras),
        "perplexity_score": 0.0, "sentence_perplexity_std": 0.0, "burstiness_goh_barabasi": 0.0, "burstiness_cv": 0.0,
        "lag1_step_burstiness": 0.0, "lexical_entropy_norm": 0.0, "mattr_100": 0.0, "hapax_ratio": 0.0, "yules_k": 0.0,
        "syntactic_diversity_spd": 0.0, "punctuation_entropy": 0.0, "transition_density_per_1k": 0.0,
        "cliche_density_per_1k": 0.0, "semantic_flatness_spu": 0.0, "paragraph_cadence_uniformity": 0.0,
        "tricolon_per_1k": 0.0, "participial_tail_per_1k": 0.0, "fk_grade_level": 0.0, "anti_overspin_score": 100.0,
        "consensus_human_pct": 100.0, "consensus_ai_risk_pct": 0.0, "detector_profiles": {},
        "calibrated_prob": None, "ci_low": None, "ci_high": None, "status": "insufficient_text",
        "disclaimer": DISCLAIMER,
    }
    if n_words < 20 or n_sents < 2:
        return res

    uni = Counter(all_words)
    bi = Counter(zip(all_words[:-1], all_words[1:]))
    V = len(uni)
    a = 0.25
    sent_ppls, tot_nll, tot_tok = [], 0.0, 0
    for sw in swl:
        s_nll = 0.0
        for i in range(1, len(sw)):
            pu = (uni[sw[i]] + a) / float(n_words + a * V)
            pb = (bi[(sw[i - 1], sw[i])] + a) / float(uni[sw[i - 1]] + a * V)
            nll = -math.log(max(1e-9, 0.72 * pb + 0.28 * pu))
            s_nll += nll
            tot_nll += nll
            tot_tok += 1
        sent_ppls.append(math.exp(min(10.0, s_nll / float(len(sw) - 1))))
    doc_ppl = round(math.exp(min(10.0, tot_nll / max(1, tot_tok))), 2)
    pm = sum(sent_ppls) / len(sent_ppls)
    ppl_std = round(math.sqrt(sum((x - pm) ** 2 for x in sent_ppls) / len(sent_ppls)), 2)
    mu = sum(s_lens) / float(n_sents)
    sg = math.sqrt(sum((x - mu) ** 2 for x in s_lens) / float(n_sents))
    cv = round(sg / max(1.0, mu), 3)
    gb = round((sg - mu) / max(1e-6, sg + mu), 3)
    lag1 = round(sum(abs(s_lens[i + 1] - s_lens[i]) for i in range(n_sents - 1)) / float(max(1, n_sents - 1) * max(1.0, mu)), 3)
    lex_ent = round(_entropy(uni) / max(1e-6, math.log2(max(2, V))), 3)
    win = 100 if n_words >= 100 else max(20, n_words // 2)
    if n_words >= win:
        mv = [len(set(all_words[i:i + win])) / float(win) for i in range(0, n_words - win + 1, 10)]
        mattr = round(sum(mv) / len(mv), 3)
    else:
        mattr = round(V / float(n_words), 3)
    hapax = round(sum(1 for c in uni.values() if c == 1) / float(max(1, V)), 3)
    spec = Counter(uni.values())
    m2 = sum(m * m * v for m, v in spec.items())
    yk = round(10000.0 * max(0.0, m2 - n_words) / float(max(1, n_words * n_words)), 2)
    oc = Counter(_classify_opener(s) for s in sents)
    spd = round(1.0 - sum((c / float(len(sents))) ** 2 for c in oc.values()), 3)
    full = " ".join(paras)
    pc = Counter(re.findall(r"[,;:()\u2014\u2013]", full))
    p_ent = round(_entropy(pc) / math.log2(6.0), 3) if len(pc) >= 2 else 0.0
    s1k = 1000.0 / float(max(100, n_words))
    vecs = [Counter(w for w in sw if len(w) >= 3 and w not in _STOP) for sw in swl]
    adj = [_cosine(vecs[i], vecs[i + 1]) for i in range(len(vecs) - 1)]
    if adj:
        cm = sum(adj) / len(adj)
        spu = round(max(0.0, min(1.0, 1.0 - 2.5 * math.sqrt(sum((x - cm) ** 2 for x in adj) / len(adj)))), 3)
    else:
        spu = 0.5
    uni_p = 0
    for p in paras:
        ps = split_sentences(p)
        pw = len(_real_words(_tokens(p)))
        if 3 <= len(ps) <= 5 and 60 <= pw <= 140:
            uni_p += 1
    pcu = round(uni_p / float(max(1, len(paras))), 3)
    syl = sum(_count_syllables(w) for w in all_words)
    fk = round(0.39 * (n_words / float(n_sents)) + 11.8 * (syl / float(n_words)) - 15.59, 2)
    pen = (18.0 if (hapax > 0.78 and mattr > 0.88) else 0.0) + (12.0 if cv > 0.85 else 0.0) + (10.0 if (fk > 22.0 or fk < 8.0) else 0.0)

    doc = _doc_result if _doc_result is not None else score_document(paras)
    profiles = {}
    if doc.get("status") == "ok":
        contrib = {name: c for c, name, _ in doc["contributions"]}
        model = load_model() or {}
        b0 = float((model.get("models", {}).get("doc") or {}).get("intercept", 0.0))
        # Split intercept equally across active families so family profiles stay anchored to the model prior
        b0_share = b0 / float(len(_FAMILIES))
        for fam, (names, focus) in _FAMILIES.items():
            fam_logit = b0_share + sum(contrib.get(n, 0.0) for n in names)
            pr = round(100.0 * _sigmoid(fam_logit), 1)
            profiles[fam] = {
                "ai_risk_pct": pr, "human_pct": round(100.0 - pr, 1),
                "focus": focus + " \u2014 signal-family breakdown of TeXPad's local logistic model (NOT the vendor's score).",
            }
        cons_ai, status = round(100.0 * doc["calibrated_prob"], 1), "ok"
    else:
        for fam, (names, focus) in _FAMILIES.items():
            profiles[fam] = {"ai_risk_pct": 0.0, "human_pct": 100.0, "focus": focus + " (insufficient text for an estimate)."}
        cons_ai, status = 0.0, doc.get("status", "insufficient_text")
    res.update({
        "perplexity_score": doc_ppl, "sentence_perplexity_std": ppl_std, "burstiness_goh_barabasi": gb,
        "burstiness_cv": cv, "lag1_step_burstiness": lag1, "lexical_entropy_norm": lex_ent, "mattr_100": mattr,
        "hapax_ratio": hapax, "yules_k": yk, "syntactic_diversity_spd": spd, "punctuation_entropy": p_ent,
        "transition_density_per_1k": round(len(_DISCOURSE_MARKERS.findall(full)) * s1k, 2),
        "cliche_density_per_1k": round(len(_LLM_CLICHE_PAT.findall(full)) * s1k, 2),
        "semantic_flatness_spu": spu, "paragraph_cadence_uniformity": pcu,
        "tricolon_per_1k": round(len(_TRICOLON.findall(full)) * s1k, 2),
        "participial_tail_per_1k": round(len(_PART_TAIL.findall(full)) * s1k, 2),
        "fk_grade_level": fk, "anti_overspin_score": round(max(0.0, 100.0 - pen), 1),
        "consensus_human_pct": round(100.0 - cons_ai, 1), "consensus_ai_risk_pct": cons_ai,
        "detector_profiles": profiles,
        "calibrated_prob": round(doc["calibrated_prob"], 4) if doc.get("calibrated_prob") is not None else None,
        "ci_low": round(doc["ci_low"], 4) if doc.get("ci_low") is not None else None,
        "ci_high": round(doc["ci_high"], 4) if doc.get("ci_high") is not None else None,
        "status": status,
        "perplexity_note": "Self-referential bigram/unigram proxy on the passage itself (descriptive only, not used by the calibrated model).",
    })
    return res


def _round_feats(f):
    return {k: (round(v, 4) if isinstance(v, float) else v) for k, v in (f or {}).items()}


def run_strict_readonly_forensics(raw_text, neural_model_dir="", with_lm=True):
    """Read-only document + paragraph AI-writing diagnostic with calibrated probabilities.

    Never modifies input text. Preserves all legacy keys (strict_ai_estimate_pct,
    weighted_mean_ai_prob_pct, paragraphs, ryne_metrics, ...) and adds calibrated_prob,
    ci_low, ci_high, explanations, benchmark, windows, lm_metrics, and disclaimer.
    """
    model = load_model() or {}
    paras_all = mask_text(raw_text)
    paras = [p for p in paras_all if len(_real_words(_tokens(p))) >= 24]
    doc = score_document(paras_all)
    ryne = compute_ryne_style_metrics(raw_text, _doc_result=doc)
    flag_thr = float(model.get("flag_threshold_para", 0.72))
    para_reports, flagged_words, total_words, prob_words, scored_words = [], 0, 0, 0.0, 0
    para_n_resample = 10 if len(paras) <= 30 else 0
    for idx, p in enumerate(paras, 1):
        r = score_paragraphs([p], level="para", n_resample=para_n_resample)
        st = r["stats"]
        lens = st.get("sent_lens", [])
        n_s = len(lens)
        mu = sum(lens) / max(1, n_s)
        sd = math.sqrt(sum((x - mu) ** 2 for x in lens) / max(1, n_s)) if lens else 0.0
        adj = (sum(abs(lens[i + 1] - lens[i]) for i in range(n_s - 1)) / float((n_s - 1) * max(1.0, mu))) if n_s >= 2 else 0.0
        words = st["n_words"]
        total_words += words
        prob = r.get("calibrated_prob")
        ok = prob is not None
        flagged = bool(ok and prob >= flag_thr and (r.get("ci_low") or 0.0) >= 0.50)
        if ok:
            scored_words += words
            prob_words += prob * words
        if flagged:
            flagged_words += words
        para_reports.append({
            "paragraph_index": idx,
            "sentences": n_s,
            "words": words,
            "cv": round(sd / max(1.0, mu), 3),
            "adj_step_ratio": round(adj, 3),
            "tricolons": st.get("tricolons", 0),
            "participial_tails": len(st.get("participial_tails", [])),
            "ai_likelihood_pct": round(100.0 * prob, 1) if ok else 0.0,
            "calibrated_prob": round(prob, 4) if ok else None,
            "ci_low": round(r["ci_low"], 4) if ok else None,
            "ci_high": round(r["ci_high"], 4) if ok else None,
            "status": r.get("status"),
            "flagged": flagged,
            "explanations": explain(r, level="para", top_k=3),
            "preview": p[:140] + ("..." if len(p) > 140 else ""),
        })
    doc_ok = doc.get("status") == "ok"
    expl = explain(doc, level="doc", top_k=5)
    lm = optional_lm_metrics(" ".join(paras_all), model_dir=neural_model_dir) if with_lm else {"available": False, "reason": "disabled"}
    if doc_ok:
        weighted = round(100.0 * prob_words / scored_words, 1) if scored_words else round(100.0 * doc["calibrated_prob"], 1)
    else:
        weighted = 0.0
    return {
        "mode": "calibrated_windowed_logistic_readonly",
        "model_version": model.get("version", "none"),
        "status": doc.get("status"),
        "strict_ai_estimate_pct": round(100.0 * flagged_words / max(1, total_words), 1),
        "flagged_paragraph_pct": round(100.0 * sum(1 for r in para_reports if r["flagged"]) / max(1, len(para_reports)), 1),
        "weighted_mean_ai_prob_pct": weighted,
        "paragraph_count": len(para_reports),
        "prose_words_analyzed": doc.get("words", 0),
        "calibrated_prob": round(doc["calibrated_prob"], 4) if doc_ok else None,
        "ci_low": round(doc["ci_low"], 4) if doc_ok else None,
        "ci_high": round(doc["ci_high"], 4) if doc_ok else None,
        "risk_band": expl.get("band", "insufficient_text"),
        "explanations": expl,
        "features": _round_feats(doc.get("features")),
        "windows": doc.get("windows", []),
        "flag_rule": "Paragraph flagged when calibrated probability >= %.2f AND 90%% lower confidence bound >= 0.50." % flag_thr,
        "masking": "Mathematics, citations, cross-references, labels, metadata/titles/colors, numbers with units, code, URLs, tables, figures, listings, and bibliography are masked before scoring.",
        "lm_metrics": lm,
        "benchmark": _benchmark_summary(),
        "ryne_metrics": ryne,
        "disclaimer": DISCLAIMER,
        "paragraphs": para_reports,
    }


def extract_docx_text(docx_path):
    import docx
    d = docx.Document(docx_path)
    return "\n\n".join(p.text.strip() for p in d.paragraphs if len(p.text.strip().split()) >= 20)
