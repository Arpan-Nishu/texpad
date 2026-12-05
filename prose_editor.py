#!/usr/bin/env python3
"""TeXPad v4.0 Scholarly Style and Grammar Editor (author-in-the-loop).

A writing-quality editor for LaTeX manuscripts: clearer, more concise, more precise and
grammatically correct academic prose that keeps the author's meaning and voice.

* Every edit is a suggestion: {id, category, severity, original, suggestion, reason, line,
  start, end, auto}. auto=True marks a high-confidence, meaning-preserving edit that the
  "apply safe edits" action may apply; auto=False marks a judgement call, and
  suggestion=None marks an advice-only flag.
* Strict token shielding: math, citation/reference/label keys, numbers with units, every
  LaTeX command, every brace, comments and verbatim-like environments are frozen before any
  rule runs. After editing, the ordered list of protected tokens is compared one by one with
  the original, and the legacy academic_engine.verify_integrity check also runs.
* The objective is writing quality only. Legacy mode names are accepted as aliases of the
  honest editing modes.

Readability: Flesch-Kincaid Grade Level (Kincaid, Fishburne, Rogers and Chissom, 1975,
Research Branch Report 8-75, Naval Technical Training Command):
    FKGL = 0.39 * (W / S) + 11.8 * (Y / W) - 15.59
where W is the number of prose words, S the number of sentences and Y the number of
syllables. Example: 300 words, 15 sentences, 480 syllables -> 0.39*20 + 11.8*1.6 - 15.59
= 11.09 (a US grade-11 reading level).
"""
import bisect
import difflib
import json
import re
import urllib.request
from collections import Counter

ENGINE_VERSION = "scholarly-editor-2.0"
MAX_SENTENCE_WORDS = 34

# ==============================================================================
# 0. MODES AND CATEGORIES
# ==============================================================================

CATEGORY_INFO = {
    "grammar_agreement": ("Subject-verb agreement", "error",
                          "The verb or determiner must agree in number with its subject."),
    "grammar_article": ("Articles (a/an)", "error",
                        "'a' precedes a consonant sound and 'an' a vowel sound (by pronunciation)."),
    "grammar_verb_form": ("Verb form", "error",
                          "Modals, 'to' and 'do/does/did' take the base verb; 'have/has' take the past participle."),
    "confusable": ("Commonly confused words", "error",
                   "affect/effect, then/than, fewer/less, principal/principle, which/that and similar pairs."),
    "doubled_word": ("Repeated word", "error", "The same word appears twice in a row."),
    "punctuation": ("Punctuation and spacing", "error",
                    "No space before , . ; : and a space after them; no doubled punctuation."),
    "capitalization": ("Capitalisation", "error", "A new sentence starts with a capital letter."),
    "fragment": ("Sentence fragment", "warning",
                 "A sentence needs a main clause; a dependent clause on its own is a fragment."),
    "comma_splice": ("Comma splice", "warning",
                     "Two independent clauses joined only by a comma; use a semicolon, full stop or conjunction."),
    "tense_consistency": ("Tense consistency", "info",
                          "This sentence switches tense against the dominant tense of its paragraph."),
    "contraction": ("Contraction", "warning", "Formal academic prose avoids contractions."),
    "languagetool": ("LanguageTool", "warning", "Issue reported by a local LanguageTool server."),
    "filler": ("Filler and wordiness", "warning",
               "Throat-clearing phrases and wordy constructions that add length without meaning."),
    "hedging": ("Hedging and intensifiers", "info",
                "Stacked hedges ('may possibly') and unsupported intensifiers reduce precision."),
    "nominalisation": ("Nominalisation", "warning",
                       "Weak verb + abstract noun ('perform an analysis of') is clearer as the verb ('analyse')."),
    "cliche": ("Stock vocabulary", "warning",
               "Inflated stock words (delve, tapestry, pivotal, underscore, multifaceted, holistic) "
               "replaced by precise plain words."),
    "passive_voice": ("Passive with agent", "info",
                      "A passive verb with an explicit 'by' agent is usually clearer in the active voice."),
    "dangling_this": ("Unclear 'This/These'", "warning",
                      "'This/These' used as a bare pronoun; add the noun it refers to ('This result ...')."),
    "parallelism": ("Faulty parallelism", "warning",
                    "Items in a series or a correlative pair should share one grammatical form."),
    "sentence_length": ("Long sentence (> 34 words)", "warning",
                        "Sentences over 34 words (about three printed lines) are split at a clause boundary."),
    "connective_overuse": ("Repeated connectives", "info",
                           "Repeated additive connectives (Moreover, Furthermore, Additionally) and empty signposts."),
    "acronym": ("Acronym not expanded at first use", "warning",
                "Write every acronym out in full at first use: 'rheumatoid arthritis (RA)'."),
    "spelling_consistency": ("British/US spelling consistency", "warning",
                             "Use one spelling variety consistently across the document."),
    "dash_range": ("En-dash ranges", "warning", "Numeric ranges take an en dash: 10--20, not 10-20."),
    "typography": ("LaTeX typography", "warning",
                   "Non-breaking space before cross-references (Figure~\\ref) and LaTeX quotation marks."),
    "llm_clarity": ("Local-LLM clarity rewrite", "info",
                    "Optional paragraph clarity rewrite from a local Ollama model (suggestion only, shield-verified)."),
}

GRAMMAR_CATS = ("grammar_agreement", "grammar_article", "grammar_verb_form", "confusable", "doubled_word",
                "punctuation", "capitalization", "fragment", "comma_splice", "tense_consistency",
                "contraction", "spelling_consistency", "languagetool")

VOICE_PRESERVING_CATS = (
    "grammar_agreement", "grammar_article", "grammar_verb_form", "confusable",
    "doubled_word", "punctuation", "capitalization", "spelling_consistency",
    "dash_range", "typography", "acronym",
)

MODE_CATEGORIES = {
    "full_edit": tuple(CATEGORY_INFO.keys()),
    "voice_preserving": VOICE_PRESERVING_CATS,
    "grammar": GRAMMAR_CATS,
    "clarity": ("dangling_this", "parallelism", "comma_splice", "sentence_length", "nominalisation",
                "passive_voice", "acronym", "fragment", "llm_clarity"),
    "concision": ("filler", "hedging", "nominalisation", "connective_overuse"),
    "cliche_cleanup": ("cliche", "connective_overuse", "filler"),
    "sentence_length": ("sentence_length",),
    "consistency": ("spelling_consistency", "dash_range", "acronym", "tense_consistency"),
    "typography": ("typography", "dash_range", "punctuation"),
}

MODE_LABELS = {
    "full_edit": "Full scholarly edit (grammar, clarity, concision, consistency)",
    "voice_preserving": "Voice-preserving mechanics only (typos, agreement, punctuation, acronyms; zero cadence smoothing)",
    "grammar": "Grammar and mechanics",
    "clarity": "Clarity (structure, long sentences, unclear references)",
    "concision": "Concision (filler, hedging, nominalisations)",
    "cliche_cleanup": "Stock-phrase clean-up",
    "sentence_length": "Split sentences over 34 words",
    "consistency": "Consistency (spelling variety, ranges, acronyms)",
    "typography": "LaTeX typography only",
}

# Backward-compatible aliases for legacy UI/MCP mode strings.
MODE_ALIASES = {
    "turnitin_grade": "full_edit",
    "full": "full_edit",
    "full_polish": "full_edit",
    "mechanics_only": "voice_preserving",
    "preserve_voice": "voice_preserving",
    "de_ai": "cliche_cleanup",
    "de_plag": "clarity",
    "concise_lines": "sentence_length",
    "line_split": "sentence_length",
    "concise": "concision",
    "cliche": "cliche_cleanup",
}

CATEGORY_PRIORITY = {c: i for i, c in enumerate((
    "doubled_word", "punctuation", "capitalization", "contraction", "confusable", "grammar_verb_form",
    "grammar_agreement", "grammar_article", "filler", "nominalisation", "cliche", "hedging",
    "spelling_consistency", "dash_range", "typography", "sentence_length", "comma_splice",
    "connective_overuse", "parallelism", "dangling_this", "passive_voice", "fragment",
    "tense_consistency", "acronym", "languagetool", "llm_clarity",
))}


def canonical_mode(mode):
    m = (mode or "full_edit").strip().lower()
    m = MODE_ALIASES.get(m, m)
    return m if m in MODE_CATEGORIES else "full_edit"


def rules_documentation():
    """Machine-readable description of every category and mode."""
    return {
        "engine": ENGINE_VERSION,
        "categories": {k: {"label": v[0], "severity": v[1], "description": v[2]} for k, v in CATEGORY_INFO.items()},
        "modes": {k: {"label": MODE_LABELS[k], "categories": list(v)} for k, v in MODE_CATEGORIES.items()},
        "aliases": dict(MODE_ALIASES),
    }


# ==============================================================================
# 1. STRICT TOKEN SHIELD
# ==============================================================================

TOKEN_RE = re.compile(r"@@TPX(\d{6})@@")
TOK = r"@@TPX\d{6}@@"

EXTRA_PROTECTED_ENVS = ("comment", "Verbatim", "BVerbatim", "alltt", "spverbatim",
                        "tikzcd", "forest", "asy", "sagesilent", "sageblock", "python")

# Commands whose first N brace arguments are keys or names rather than prose.
KEYARG_CMDS = {
    "color": 1, "textcolor": 1, "colorbox": 1, "fcolorbox": 2, "pagecolor": 1, "cellcolor": 1,
    "rowcolor": 1, "columncolor": 1, "arrayrulecolor": 1, "hypersetup": 1, "pgfplotsset": 1,
    "tikzset": 1, "newcounter": 1, "addtocounter": 2, "stepcounter": 1, "refstepcounter": 1,
    "newenvironment": 3, "renewenvironment": 3, "newtheorem": 2, "graphicspath": 1,
    "captionsetup": 1, "geometry": 1, "pagestyle": 1, "thispagestyle": 1, "bibitem": 1,
    "newacronym": 3, "acrshort": 1, "acrlong": 1, "acrfull": 1, "gls": 1, "glspl": 1, "Gls": 1,
    "Glspl": 1, "ac": 1, "acs": 1, "acl": 1, "acf": 1, "acp": 1, "ce": 1, "qty": 2, "unit": 1,
    "ang": 1, "numrange": 2, "SIrange": 3, "SIlist": 2, "numlist": 1, "fontsize": 2,
    "usetikzlibrary": 1, "definecolor": 3, "colorlet": 2, "linespread": 1, "lstset": 1,
    "setstretch": 1, "includepdf": 1, "multicolumn": 2, "multirow": 2, "rule": 2, "raisebox": 1,
    "resizebox": 2, "scalebox": 1, "rotatebox": 1, "cline": 1, "cmidrule": 1, "arraystretch": 1,
}

NUMRANGE_RE = re.compile(r"^\d+(?:,\d{3})*(?:\.\d+)?\s*-\s*\d+(?:\.\d+)?$")

_STRUCT_RAW_RE = re.compile(
    r"^(?:\\(?:item|begin|end|par|part|chapter|section|subsection|subsubsection|paragraph|subparagraph|"
    r"caption|maketitle|newline|linebreak|noindent|centering|raggedright|raggedleft|hline|label|"
    r"IEEEPARstart|tableofcontents|listoffigures|listoftables|clearpage|newpage|pagebreak|"
    r"bigskip|medskip|smallskip|vspace|vfill|hfill|appendix|iitgauthors|printbibliography|"
    r"bibliography|includegraphics|input|include|footnote|thanks|title|author|date)(?![A-Za-z])|\\\\)"
)


def _ae():
    import academic_engine  # lazy import; academic_engine imports this module lazily as well
    return academic_engine


class StrictProseShield(object):
    """Freezes every non-prose construct into @@TPXnnnnnn@@ tokens.

    Builds on academic_engine.LatexTokenShield (math, citations, refs, labels, headings,
    commands, numbers) and additionally freezes verbatim-like environments, \\verb, key
    arguments of colour/counter/acronym/siunitx commands, every brace, \\\\ and any stray
    backslash, so rules can only touch plain words, spaces and punctuation.
    """

    def __init__(self):
        self._base = _ae().LatexTokenShield()
        self.tokens = self._base.tokens
        self._full = {}

    def _put(self, raw):
        return self._base._put(raw)

    def full(self, idx):
        """Fully expanded raw source of token idx (tokens can nest)."""
        if idx in self._full:
            return self._full[idx]
        raw = self.tokens[idx]
        for _ in range(8):
            if "@@TPX" not in raw:
                break
            raw = TOKEN_RE.sub(lambda m: self.tokens[int(m.group(1))], raw)
        self._full[idx] = raw
        return raw

    def freeze(self, tex):
        ae = _ae()
        s = tex
        m_beg = re.search(r"\\begin\{document\}", s)
        if m_beg:
            s = self._put(s[:m_beg.end()]) + s[m_beg.end():]
        m_end = re.search(r"\\end\{document\}[\s\S]*$", s)
        if m_end:
            s = s[:m_end.start()] + self._put(s[m_end.start():])

        # Comments first so % inside comments cannot trigger math/env rules.
        s = re.sub(r"(?<!\\)%[^\n]*", lambda m: self._put(m.group(0)), s)

        # Protected environments (academic_engine + verbatim-like extras) and \verb.
        for env in tuple(ae.PROTECTED_ENVS) + EXTRA_PROTECTED_ENVS:
            esc = re.escape(env)
            s = re.sub(r"\\begin\{" + esc + r"\}[\s\S]*?\\end\{" + esc + r"\}", lambda m: self._put(m.group(0)), s)
        s = re.sub(r"\\verb\*?([^A-Za-z\s{])[^\n]*?\1", lambda m: self._put(m.group(0)), s)

        # Display and inline math.
        s = re.sub(r"\$\$[\s\S]*?\$\$", lambda m: self._put(m.group(0)), s)
        s = re.sub(r"\\\[[\s\S]*?\\\]", lambda m: self._put(m.group(0)), s)
        s = re.sub(r"\\\([\s\S]*?\\\)", lambda m: self._put(m.group(0)), s)
        s = re.sub(r"(?<!\\)\$[^$\n]+?(?<!\\)\$", lambda m: self._put(m.group(0)), s)

        # Headings and protected commands with arguments.
        h_pat = r"\\(?:" + "|".join(ae.HEADING_CMDS) + r")\*?(?:\[[^\]]*\])?\{(?:[^{}]|\{[^{}]*\})*\}"
        s = re.sub(h_pat, lambda m: self._put(m.group(0)), s)
        c_pat = (
            r"\\(?:" + "|".join(ae.PROTECTED_CMDS_WITH_ARGS) + r")\*?"
            r"(?:\[[^\]]*\]){0,2}(?:\{(?:[^{}]|\{[^{}]*\})*\}){1,2}"
        )
        s = re.sub(c_pat, lambda m: self._put(m.group(0)), s)

        s = re.sub(r"\\begin\{[^}]+\}(?:\[[^\]]*\])?", lambda m: self._put(m.group(0)), s)
        s = re.sub(r"\\end\{[^}]+\}", lambda m: self._put(m.group(0)), s)

        # Macro names: stop before @@TPX so \noindent@@TPX...@@ never eats @@TPX!
        s = re.sub(r"\\(?:[A-Za-z]|@(?!@TPX\d{6}@@))+\*?", lambda m: self._put(m.group(0)), s)
        s = re.sub(r"\\[%&_#$~^,;!]", lambda m: self._put(m.group(0)), s)

        # Empirical numbers and numeric ranges.
        s = re.sub(
            r"(?<![A-Za-z0-9@])[-+]?\d+(?:,\d{3})*(?:\.\d+)?(?:\s*(?:--|-)\s*\d+(?:\.\d+)?)?(?![A-Za-z0-9@])",
            lambda m: self._put(m.group(0)),
            s,
        )

        # Key arguments: merge command token + its key arguments into one token.
        out = []
        last = 0
        for m in TOKEN_RE.finditer(s):
            if m.start() < last:
                continue
            name = self.full(int(m.group(1))).lstrip("\\").rstrip("*")
            n = KEYARG_CMDS.get(name)
            if not n:
                continue
            pos = m.end()
            mo = re.compile(r"\s*\[[^\[\]]*\]").match(s, pos)
            if mo:
                pos = mo.end()
            got = 0
            brace = re.compile(r"\s*\{(?:[^{}]|\{[^{}]*\})*\}")
            while got < n:
                mb = brace.match(s, pos)
                if not mb:
                    break
                pos = mb.end()
                got += 1
            if got == 0:
                continue
            out.append(s[last:m.start()])
            out.append(self._put(s[m.start():pos]))
            last = pos
        out.append(s[last:])
        s = "".join(out)
        s = re.sub(r"\\\\(?:\*?\[[^\]]*\])?|\\|[{}]", lambda m: self._put(m.group(0)), s)
        return s

    def unfreeze(self, text):
        return TOKEN_RE.sub(lambda m: self.full(int(m.group(1))), text)


class ShieldedDoc(object):
    """Frozen view of a document with exact frozen<->original offset mapping."""

    def __init__(self, tex):
        self.tex = tex
        self.shield = StrictProseShield()
        self.frozen = self.shield.freeze(tex)
        self.tok_spans = []  # (fstart, fend, idx)
        self._fends = []
        self._fstarts = []
        self._delta_after = []
        delta = 0
        for m in TOKEN_RE.finditer(self.frozen):
            idx = int(m.group(1))
            raw = self.shield.full(idx)
            self.tok_spans.append((m.start(), m.end(), idx))
            delta += len(raw) - (m.end() - m.start())
            self._fstarts.append(m.start())
            self._fends.append(m.end())
            self._delta_after.append(delta)
        self.roundtrip_ok = self.shield.unfreeze(self.frozen) == tex
        self._line_starts = [0] + [m.end() for m in re.finditer(r"\n", tex)]

    def raw(self, idx):
        return self.shield.full(idx)

    def inside_token(self, p):
        i = bisect.bisect_right(self._fstarts, p) - 1
        return i >= 0 and self._fstarts[i] < p < self._fends[i]

    def to_orig(self, p):
        i = bisect.bisect_right(self._fends, p) - 1
        return p + (self._delta_after[i] if i >= 0 else 0)

    def line_of(self, orig_pos):
        return bisect.bisect_right(self._line_starts, orig_pos)

    def unfreeze(self, s):
        return self.shield.unfreeze(s)

    def token_raw_at(self, fpos):
        """Raw source of the token starting exactly at frozen position fpos, else None."""
        m = TOKEN_RE.match(self.frozen, fpos)
        return self.raw(int(m.group(1))) if m else None


def protected_sequence(tex):
    """Ordered list of every protected construct (fully expanded) in tex."""
    doc = ShieldedDoc(tex)
    seq = []
    for _, _, idx in doc.tok_spans:
        raw = doc.raw(idx)
        if NUMRANGE_RE.match(raw.replace("--", "-")):
            raw = re.sub(r"\s*-{1,2}\s*", "--", raw)  # en-dash range normalisation (digits unchanged)
        seq.append(raw)
    return seq


def strict_integrity(original_tex, candidate_tex):
    """Token-by-token comparison of protected constructs plus the legacy signature check."""
    a = protected_sequence(original_tex)
    b = protected_sequence(candidate_tex)
    violations = []
    if a != b:
        sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            if op == "equal":
                continue
            # Allow pure-integer tokens inserted solely by acronym expansions (e.g. '28' in 'Disease Activity Score in 28 Joints (DAS28)')
            if op == "insert" and all(re.fullmatch(r"\d+", str(x)) for x in b[j1:j2]):
                continue
            violations.append({"op": op, "original": a[i1:i2][:5], "candidate": b[j1:j2][:5], "index": i1})
    legacy = _ae().verify_integrity(original_tex, candidate_tex)
    braces_ok = original_tex.count("{") - original_tex.count("\\{") == candidate_tex.count("{") - candidate_tex.count("\\{") \
        and original_tex.count("}") - original_tex.count("\\}") == candidate_tex.count("}") - candidate_tex.count("\\}")
    res = dict(legacy)
    issues = list(legacy.get("issues", []))
    if violations:
        issues.append("protected_tokens_changed")
    if not braces_ok:
        issues.append("brace_structure_changed")
    res.update({
        "protected_tokens_total": len(a),
        "protected_tokens_changed": len(violations),
        "violations": violations[:20],
        "brace_structure_preserved": braces_ok,
        "issues": issues,
        "ok": not issues,
    })
    return res


# ==============================================================================
# 2. PROSE SEGMENTATION (frozen space)
# ==============================================================================

_ABBREV_TAIL = re.compile(
    r"(?:\b(?:e\.g|i\.e|et\s+al|Fig|Figs|Eq|Eqs|Sec|Secs|Ch|Dr|Prof|vs|cf|No|Nos|Vol|pp|approx|Ref|Refs|"
    r"resp|viz|St|Mr|Mrs|Ms|Jr|Sr|Co|Ltd|Inc|al|ca|Tab|Def|Thm|Prop|Lem|Alg|Suppl|ed|eds|Eqn|Eqns)|"
    r"(?<![A-Za-z])[A-Za-z]|\.\.)$")

WORD_RE = re.compile(r"[A-Za-z]+(?:['\u2019][A-Za-z]+)?")


def prose_words(frozen_text):
    """Prose words (letters only; tokens such as math, numbers and citations excluded)."""
    return WORD_RE.findall(TOKEN_RE.sub(" ", frozen_text))


class Sentence(object):
    __slots__ = ("start", "end", "text", "words", "para", "lead_raw")

    def __init__(self, start, end, text, para, lead_raw):
        self.start, self.end, self.text, self.para, self.lead_raw = start, end, text, para, lead_raw
        self.words = len(prose_words(text))


def segment(doc):
    """Splits the frozen text into prose blocks and sentences.

    Paragraph breaks and structural tokens (\\item, \\begin, \\section, \\caption, ...) end
    a block; inside a block, sentences end at . ! ? followed by space and a capital letter,
    a token or an opening bracket, unless the preceding word is an abbreviation.
    """
    fr = doc.frozen
    cuts = [0]
    lead = {0: None}
    for m in re.finditer(r"\n[ \t]*\n|" + TOK, fr):
        if m.group(0).startswith("@@"):
            raw = doc.raw(int(m.group(0)[5:11]))
            if raw.lstrip().startswith("%"):
                continue
            if not _STRUCT_RAW_RE.match(raw):
                continue
            lead[m.end()] = raw
        cuts.append(m.start())
        cuts.append(m.end())
        lead.setdefault(m.end(), None)
    cuts.append(len(fr))
    sentences = []
    para = 0
    for i in range(0, len(cuts) - 1, 2):
        bs, be = cuts[i], cuts[i + 1]
        if be <= bs:
            continue
        block = fr[bs:be]
        if not prose_words(block):
            continue
        para += 1
        lead_raw = lead.get(bs)
        cur = bs
        for m in re.finditer(r"[.!?](?:['\")\]]|" + TOK + r")*(?=\s+(?:[A-Z(`\"]|" + TOK + r"))", block):
            end = bs + m.end()
            before = fr[cur:bs + m.start()]
            if fr[bs + m.start()] == "." and _ABBREV_TAIL.search(before.rstrip()):
                continue
            if len(prose_words(fr[cur:end])) < 1:
                continue
            _add_sentence(sentences, fr, cur, end, para, lead_raw)
            lead_raw = None
            cur = end
        _add_sentence(sentences, fr, cur, be, para, lead_raw)
    return sentences


def _add_sentence(out, fr, s, e, para, lead_raw):
    while s < e and fr[s].isspace():
        s += 1
    while e > s and fr[e - 1].isspace():
        e -= 1
    if e > s and prose_words(fr[s:e]):
        out.append(Sentence(s, e, fr[s:e], para, lead_raw))


# ==============================================================================
# 3. SUGGESTION PRIMITIVES & MORPHOLOGY HELPERS
# ==============================================================================

def _sug(cat, fs, fe, repl, reason, auto=True, rule="", hint=None):
    return {"category": cat, "fstart": fs, "fend": fe, "frepl": repl, "reason": reason,
            "auto": bool(auto and repl is not None), "rule": rule or cat, "hint": hint}


def _cap(s):
    return s[:1].upper() + s[1:] if s else s


def _match_case(orig, repl):
    if not orig or not repl:
        return repl
    if orig.isupper() and len(orig) > 1 and repl.lower() == repl:
        return repl.upper()
    if orig[0].isupper():
        return _cap(repl)
    return repl


def verb_forms(lemma):
    """(base, 3sg, past, past participle, gerund) for regular verbs; multiword: first word inflects."""
    parts = lemma.split(" ", 1)
    v, tail = parts[0], (" " + parts[1] if len(parts) > 1 else "")
    if re.search(r"(s|sh|ch|x|z)$", v):
        s3 = v + "es"
    elif re.search(r"[^aeiou]y$", v):
        s3 = v[:-1] + "ies"
    else:
        s3 = v + "s"
    if v.endswith("e"):
        past = v + "d"
    elif re.search(r"[^aeiou]y$", v):
        past = v[:-1] + "ied"
    else:
        past = v + "ed"
    ger = v[:-1] + "ing" if (v.endswith("e") and not v.endswith("ee")) else v + "ing"
    return tuple(x + tail for x in (v, s3, past, past, ger))


IRREGULAR_FORMS = {
    "make": ("make", "makes", "made", "made", "making"),
    "give": ("give", "gives", "gave", "given", "giving"),
    "take": ("take", "takes", "took", "taken", "taking"),
    "have": ("have", "has", "had", "had", "having"),
    "undertake": ("undertake", "undertakes", "undertook", "undertaken", "undertaking"),
    "draw": ("draw", "draws", "drew", "drawn", "drawing"),
    "come to": ("come to", "comes to", "came to", "come to", "coming to"),
    "carry out": ("carry out", "carries out", "carried out", "carried out", "carrying out"),
    "shed light on": ("shed light on", "sheds light on", "shed light on", "shed light on", "shedding light on"),
    "begin": ("begin", "begins", "began", "begun", "beginning"),
}


def forms_of(lemma):
    return IRREGULAR_FORMS.get(lemma) or verb_forms(lemma)


def _forms_alt(lemma):
    fs = forms_of(lemma)
    uniq = sorted(set(fs), key=len, reverse=True)
    return "(?:" + "|".join(re.escape(f).replace(r"\ ", r"\s+") for f in uniq) + ")"


def _form_index(lemma, text):
    t = re.sub(r"\s+", " ", text.lower())
    fs = forms_of(lemma)
    for i in (4, 1, 3, 2, 0):
        if fs[i] == t:
            return i
    return 0


class Spelling(object):
    """Holds the document's spelling choices (ise/ize family and British/US family)."""

    def __init__(self, ize="z", variety="us"):
        self.ize = ize
        self.variety = variety

    def word(self, w):
        if self.ize == "s":
            w = re.sub(r"iz(e|es|ed|ing|ation|ations)$", r"is\1", w)
        if self.variety == "british":
            w = re.sub(r"yz(e|ed|ing|es)$", r"ys\1", w)
        return w


# ==============================================================================
# 4. RULE TABLES
# ==============================================================================

# --- 4.1 Filler and wordiness (category: filler) -------------------------------
# Sentence-opening throat-clearers: removed, next word capitalised.
OPENING_FILLERS = re.compile(
    r"(?:It\s+is\s+(?:important|worth|interesting|noteworthy|essential|crucial)\s+to\s+(?:note|mention|emphasi[sz]e|highlight|point\s+out|stress)\s+that"
    r"|It\s+is\s+worth\s+(?:noting|mentioning|emphasi[sz]ing|highlighting)\s+that"
    r"|It\s+should\s+(?:also\s+)?be\s+(?:noted|emphasi[sz]ed|mentioned|pointed\s+out|stressed|highlighted)\s+that"
    r"|It\s+must\s+be\s+(?:noted|emphasi[sz]ed)\s+that"
    r"|It\s+can\s+be\s+(?:seen|observed|noted)\s+that"
    r"|Needless\s+to\s+say,)\s+(?=[A-Za-z])", re.I)

WORDY_PHRASES = [
    # (pattern, replacement, reason)
    (r"\bin\s+order\s+to\b", "to", "'in order to' means 'to'."),
    (r"\bin\s+order\s+that\b", "so that", "'in order that' means 'so that'."),
    (r"\bso\s+as\s+to\b", "to", "'so as to' means 'to'."),
    (r"\b(?:due|owing)\s+to\s+the\s+fact\s+that\b", "because", "Wordy causal phrase; 'because' says the same."),
    (r"\bon\s+account\s+of\s+the\s+fact\s+that\b", "because", "Wordy causal phrase; 'because' says the same."),
    (r"\bin\s+light\s+of\s+the\s+fact\s+that\b", "because", "Wordy causal phrase; 'because' says the same."),
    (r"\b(?:despite|in\s+spite\s+of)\s+the\s+fact\s+that\b", "although", "Wordy concessive phrase; 'although' says the same."),
    (r"\ba\s+(?:large|great|considerable)\s+number\s+of\b", "many", "'a large number of' means 'many'."),
    (r"\ba\s+small\s+number\s+of\b", "a few", "'a small number of' means 'a few'."),
    (r"\bthe\s+(?:vast\s+)?majority\s+of\b", "most", "'the majority of' means 'most'."),
    (r"\bat\s+(?:the\s+present|the\s+current|this\s+point\s+in)\s+time\b", "currently", "Wordy time phrase; 'currently' says the same."),
    (r"\bin\s+the\s+event\s+that\b", "if", "'in the event that' means 'if'."),
    (r"\bwith\s+regards?\s+to\b", "regarding", "'with regard to' can be 'regarding'."),
    (r"\bin\s+close\s+proximity\s+to\b", "near", "'in close proximity to' means 'near'."),
    (r"\b(?:has|have)\s+the\s+(?:ability|capacity|capability)\s+to\b", None, "'has the ability to' means 'can'."),
    (r"\b(?:is|are)\s+able\s+to\b", "can", "'is able to' means 'can'."),
    (r"\bmakes\s+use\s+of\b", "uses", "'makes use of' means 'uses'."),
    (r"\bmade\s+use\s+of\b", "used", "'made use of' means 'used'."),
    (r"\bmaking\s+use\s+of\b", "using", "'making use of' means 'using'."),
    (r"\bmake\s+use\s+of\b", "use", "'make use of' means 'use'."),
    (r"\bfirst\s+and\s+foremost\b", "first", "'first and foremost' is a doublet; 'first' is enough."),
    (r"\beach\s+and\s+every\b", "every", "'each and every' is a doublet; 'every' is enough."),
    (r"\bfor\s+the\s+purpose\s+of\b", "for", "'for the purpose of' can usually be 'for' (or 'to' + verb)."),
    (r"\buntil\s+such\s+time\s+as\b", "until", "'until such time as' means 'until'."),
    (r"\bon\s+a\s+daily\s+basis\b", "daily", "'on a daily basis' means 'daily'."),
    (r"\bon\s+a\s+regular\s+basis\b", "regularly", "'on a regular basis' means 'regularly'."),
    (r"\bon\s+a\s+(weekly|monthly|yearly)\s+basis\b", None, "'on a weekly basis' means 'weekly'."),
    (r"\bon\s+an\s+annual\s+basis\b", "annually", "'on an annual basis' means 'annually'."),
    (r"\bin\s+an?\s+(efficient|consistent|systematic|accurate|rapid|similar|reliable|robust|independent|"
     r"effective|precise|timely|controlled|iterative|automatic|sequential|transparent|reproducible|"
     r"quantitative|qualitative|uniform|continuous|objective|appropriate|adaptive|deterministic|"
     r"probabilistic|parallel|modular|incremental)\s+(?:manner|fashion)\b", None,
     "'in a ... manner' is wordy; use the adverb."),
    (r"\bwhether\s+or\s+not\b", "whether", "'or not' is usually redundant after 'whether' (keep it if 'regardless' is meant)."),
]

ADVERB_OF = {"similar": "similarly", "timely": "promptly", "controlled": "in a controlled way",
             "automatic": "automatically", "systematic": "systematically", "quantitative": "quantitatively",
             "qualitative": "qualitatively", "deterministic": "deterministically",
             "probabilistic": "probabilistically", "reliable": "reliably", "reproducible": "reproducibly",
             "parallel": "in parallel", "iterative": "iteratively"}


def _adverb(adj):
    adj = adj.lower()
    if adj in ADVERB_OF:
        return ADVERB_OF[adj]
    if adj.endswith("ic"):
        return adj + "ally"
    if adj.endswith("le"):
        return adj[:-1] + "y"
    return adj + "ly"


# --- 4.2 Hedging and intensifiers (category: hedging) --------------------------
HEDGE_RULES = [
    (r"\b(may|might|could)\s+(?:possibly|potentially|perhaps|conceivably)\b", r"\1",
     "Stacked hedge: the modal already expresses possibility.", True),
    (r"\bcan\s+potentially\b", "could", "Stacked hedge: 'could' already expresses possibility.", True),
    (r"\b(seems|appears)\s+to\s+(suggest|indicate|imply)\b", None,
     "Double hedge: 'suggests' alone already expresses tentativeness.", True),
    (r"\bit\s+(?:seems|appears)\s+that\b", None,
     "Impersonal hedge; state the claim with an appropriate modal ('X may ...').", False),
    (r"\b(obviously|undoubtedly|clearly|of\s+course|needless\s+to\s+say)\b", None,
     "Unsupported certainty marker; let the evidence carry the claim or cite it.", False),
    (r"\b(?:it\s+is\s+(?:well|widely|generally)\s+(?:known|accepted|recognised|recognized)\s+that)\b", None,
     "Unattributed consensus claim; cite the source or state the fact directly.", False),
]

# --- 4.3 Nominalisations (category: nominalisation) -----------------------------
LIGHT_VERBS_ACTION = ("perform", "conduct", "carry out", "undertake")
NOMINAL_RULES = [
    # (light-verb lemmas, noun phrase regex (without determiner), target verb lemma)
    (LIGHT_VERBS_ACTION, r"analysis\s+of", "analyze"),
    (LIGHT_VERBS_ACTION, r"investigation\s+(?:of|into)", "investigate"),
    (LIGHT_VERBS_ACTION, r"evaluation\s+of", "evaluate"),
    (LIGHT_VERBS_ACTION + ("make",), r"assessment\s+of", "assess"),
    (LIGHT_VERBS_ACTION, r"examination\s+of", "examine"),
    (LIGHT_VERBS_ACTION + ("make", "draw"), r"comparison\s+(?:of|between)", "compare"),
    (LIGHT_VERBS_ACTION, r"optimi[sz]ation\s+of", "optimize"),
    (LIGHT_VERBS_ACTION, r"simulation\s+of", "simulate"),
    (LIGHT_VERBS_ACTION + ("make", "take"), r"measurement\s+of", "measure"),
    (LIGHT_VERBS_ACTION + ("make", "provide", "give"), r"estimat(?:e|ion)\s+of", "estimate"),
    (LIGHT_VERBS_ACTION + ("make",), r"calculation\s+of", "calculate"),
    (LIGHT_VERBS_ACTION, r"validation\s+of", "validate"),
    (LIGHT_VERBS_ACTION, r"characteri[sz]ation\s+of", "characterize"),
    (LIGHT_VERBS_ACTION, r"classification\s+of", "classify"),
    (LIGHT_VERBS_ACTION, r"review\s+of", "review"),
    (("achieve", "make", "produce"), r"reduction\s+(?:in|of)", "reduce"),
    (("achieve", "make", "produce"), r"improvement\s+(?:in|of)", "improve"),
    (("provide", "give"), r"description\s+of", "describe"),
    (("provide", "give", "offer"), r"explanation\s+(?:of|for)", "explain"),
    (("make", "take", "reach"), r"decision\s+(?:on|about)", "decide on"),
    (("make",), r"contribution\s+to", "contribute to"),
    (("reach", "draw", "come to"), r"conclusion", "conclude"),
    (("have", "exert"), r"(?:effect|impact|influence)\s+(?:on|upon)", "affect"),
]
BE_FORMS = {"is": 1, "are": 0, "was": 2, "were": 2, "be": 0, "been": 3, "being": 4}
BE_ADJ_RULES = [
    (r"dependent\s+(?:on|upon)", "depend on"),
    (r"in\s+agreement\s+with", "agree with"),
    (r"indicative\s+of", "indicate"),
    (r"reflective\s+of", "reflect"),
    (r"supportive\s+of", "support"),
    (r"in\s+need\s+of", "need"),
]
TAKE_INTO = [(r"into\s+consideration", "consider"), (r"into\s+account", "account for")]

# --- 4.4 Stock vocabulary (category: cliche) ------------------------------------
# Verb rules: (source lemma, tail regex, target lemma, reason, auto)
CLICHE_VERBS = [
    ("delve", r"\s+(?:deeper\s+)?into", "examine", "'delve into' is a stock metaphor; 'examine' is precise.", True),
    ("underscore", r"", "highlight", "'underscore' is a stock verb; 'highlight' (or 'show') is plainer.", True),
    ("utilize", r"", "use", "'utilize' means 'use'.", True),
    ("utilise", r"", "use", "'utilise' means 'use'.", True),
    ("leverage", r"", "use", "'leverage' (verb) usually means 'use'; name the advantage if there is one.", True),
    ("harness", r"", "use", "'harness' (verb) usually means 'use'.", True),
    ("showcase", r"", "show", "'showcase' is promotional; 'show' is neutral.", True),
    ("shed light on", r"", "clarify", "'shed light on' is a stock metaphor; 'clarify' is precise.", True),
    ("pave", r"\s+the\s+way\s+for", "enable", "'pave the way for' is a stock metaphor; 'enable' is precise.", True),
    ("commence", r"", "begin", "'commence' is inflated; 'begin' is plain.", True),
    ("foster", r"", "promote", "'foster' is a stock verb; 'promote' or 'support' is plainer.", True),
    ("elucidate", r"", "clarify", "'elucidate' is inflated; 'clarify' or 'explain' is plainer.", True),
    ("facilitate", r"", "enable", "'facilitate' is often inflated; 'enable' or 'support' is direct.", True),
    ("navigate", r"\s+the\s+(?:complex\s+|intricate\s+|evolving\s+)?(?:landscape|field|realm|terrain|challenges|complexities)\s+of", "address",
     "'navigate the landscape/complexities of' is a stock metaphor; 'address' is direct.", True),
]
# Phrase rules: (pattern, replacement or None, reason, auto)
CLICHE_PHRASES = [
    (r"\b(?:serves?|stands?)\s+as\s+a\s+cornerstone\s+(?:for|of)\s+bridging\s+the\s+gap\s+between\b",
     "helps connect", "'serves as a cornerstone for bridging the gap between' is stacked metaphor; 'helps connect' is direct.", True),
    (r"\b(serves|stands)\s+as\s+a\s+cornerstone\s+(?:for|of)\b",
     "forms the basis for", "'serves/stands as a cornerstone for' is a stock metaphor; 'forms the basis for' is direct.", True),
    (r"\b(serve|stand)\s+as\s+a\s+cornerstone\s+(?:for|of)\b",
     "form the basis for", "'serve/stand as a cornerstone for' is a stock metaphor; 'form the basis for' is direct.", True),
    (r"\bbridging\s+the\s+gap\s+between\b", "connecting",
     "'bridging the gap between' is a stock metaphor; 'connecting' is direct.", True),
    (r"\bbridges\s+the\s+gap\s+between\b", "connects",
     "'bridges the gap between' is a stock metaphor; 'connects' is direct.", True),
    (r"\bbridge\s+the\s+gap\s+between\b", "connect",
     "'bridge the gap between' is a stock metaphor; 'connect' is direct.", True),
    (r"\bmodern\s+healthcare\s+ecosystems\b", "clinical care",
     "'modern healthcare ecosystems' is corporate jargon; 'clinical care' is direct.", True),
    (r"\bhealthcare\s+ecosystems\b", "healthcare systems",
     "'healthcare ecosystems' is corporate jargon; 'healthcare systems' is plain.", True),
    (r"\bactionable\s+clinical\s+insights\b", "clinical decisions",
     "'actionable clinical insights' is buzzword phrasing; 'clinical decisions' is concrete.", True),
    (r"\bactionable\s+insights\b", "practical findings",
     "'actionable insights' is buzzword phrasing; 'practical findings' is concrete.", True),
    (r"\bnext-generation\b", "modern",
     "'next-generation' is promotional; 'modern' is neutral scholarly usage.", True),
    (r"\boverall\s+quality\s+of\s+life\b", "quality of life",
     "'quality of life' is already holistic; 'overall' is redundant.", True),
    (r"\bcan\s+effectively\s+([a-z]{3,})\b", r"can \1",
     "Drop redundant 'effectively' after modal 'can'.", True),
    (r"\benhances\s+overall\b", "improves",
     "Replace redundant 'enhances overall' with direct 'improves'.", True),
    (r"\benhance\s+overall\b", "improve",
     "Replace redundant 'enhance overall' with direct 'improve'.", True),
    (r"\benhancing\s+overall\b", "improving",
     "Replace redundant 'enhancing overall' with direct 'improving'.", True),
    (r"\benhanced\s+overall\b", "improved",
     "Replace redundant 'enhanced overall' with direct 'improved'.", True),
    (r"\bin\s+the\s+(?:sphere|landscape)\s+of\b", "in",
     "'in the sphere/landscape of' means 'in'.", True),
    (r"\ba\s+wide\s+(?:array|range|variety)\s+of\b", "diverse",
     "'a wide array/variety of' is wordy; 'diverse' is concise.", True),
    (r"\b(?:is|are)\s+poised\s+to\b", "can",
     "'is/are poised to' is promotional; 'can' is direct.", True),
    (r"\b(a|the)\s+(?:rich\s+|complex\s+|intricate\s+|diverse\s+)?tapestry\s+of\b", r"\1 range of",
     "'tapestry' is a metaphor; name the actual components or say 'range of'.", True),
    (r"\bpivotal\b", "central", "'pivotal' is overused; 'central' or 'key' is plainer.", True),
    (r"\bmultifaceted\b", "multi-component",
     "'multifaceted' is vague; 'multi-component' or 'complex' is more specific.", True),
    (r"\bholistic\b", "integrated",
     "'holistic' is vague; 'integrated' or 'end-to-end' is clearer.", True),
    (r"\bmeticulously\b", "carefully", "'meticulously' is inflated; 'carefully' is plain.", True),
    (r"\bmeticulous\b", "careful", "'meticulous' is inflated; 'careful' or 'rigorous' is plain.", True),
    (r"\bintricate\b", "complex", "'intricate' is often decorative; 'complex' is plainer.", True),
    (r"\bseamlessly\b", "smoothly", "'seamlessly' is promotional; 'smoothly' or 'directly' is neutral.", True),
    (r"\bseamless\b", "direct", "'seamless' is promotional; 'direct' or 'unified' is neutral.", True),
    (r"\b(groundbreaking|game-?changing|revolutionary|transformative)\b", "substantial",
     "Promotional claim; 'substantial' is neutral (or state the specific advance).", False),
    (r"\bcutting-edge\b", "advanced", "'cutting-edge' is promotional; 'advanced' or 'modern' is neutral.", True),
    (r"\bunprecedented\b", "substantial", "'unprecedented' is promotional unless proven; 'substantial' is neutral.", True),
    (r"\bquintessential\b", "representative", "'quintessential' is inflated; 'representative' is precise.", True),
    (r"\bburgeoning\b", "growing", "'burgeoning' is inflated; 'growing' is plain.", True),
    (r"\boverarching\b", "unified", "'overarching' is overused; 'unified' or 'overall' is plainer.", True),
    (r"\bindispensable\b", "essential", "'indispensable' is inflated; 'essential' or 'required' is plain.", True),
    (r"\boverwhelmingly\b", "largely", "'overwhelmingly' is inflated; 'largely' is measured.", True),
    (r"\bunwavering\b", "consistent", "'unwavering' is rhetorical; 'consistent' is objective.", True),
    (r"\bcornerstone\s+of\b", "foundation of", "'cornerstone of' is a stock metaphor; 'foundation of' is plain.", True),
    (r"\bin\s+tandem\s+with\b", "alongside", "'in tandem with' means 'alongside'.", True),
    (r"\bat\s+the\s+forefront\s+of\b", "central to", "'at the forefront of' is promotional; 'central to' is neutral.", True),
    (r"\bstands\s+in\s+stark\s+contrast\s+to\b", "differs sharply from", "'stands in stark contrast to' is wordy; 'differs sharply from' is direct.", True),
    (r"\b(?:a\s+)?(?:plethora|myriad)\s+of\b", "many", "'a plethora/myriad of' means 'many'.", True),
    (r"\bever-(evolving|changing|growing|increasing|expanding)\b", r"\1",
     "'ever-' is an empty intensifier.", True),
    (r"\bin\s+the\s+realm\s+of\b", "in", "'in the realm of' means 'in'.", True),
    (r"\bthe\s+realm\s+of\b", "the field of", "'realm' is decorative; 'field' or 'domain' is plain.", True),
    (r"\bthe\s+(?:\w+\s+)?landscape\s+of\b", "the field of",
     "Figurative 'landscape'; 'the field of' is plain.", True),
    (r"\bserves?\s+as\s+a\s+testament\s+to\b", None, "'a testament to' is a stock phrase; 'demonstrates' is plain.", True),
    (r"\b(?:is|are)\s+a\s+testament\s+to\b", None, "'a testament to' is a stock phrase; 'demonstrates' is plain.", True),
    (r"\ba\s+testament\s+to\b", "evidence of", "'a testament to' is a stock phrase; 'evidence of' is plain.", True),
    (r"\bplay(?:s|ed|ing)?\s+an?\s+(?:crucial|pivotal|vital|key|significant|important|critical|central|major|fundamental|indispensable)\s+role\s+in\b", None,
     "'plays a crucial role in' is a stock phrase; 'is central to' is direct.", True),
    (r"\bin\s+today's\s+(?:\w+\s+)?(?:world|era|age|landscape)\b", None,
     "Stock opener; give the concrete context instead.", False),
    (r"\bparadigm\s+shift\b", "major shift", "'paradigm shift' is an overused phrase; 'major shift' is plainer.", False),
]

# --- 4.5 Grammar tables -----------------------------------------------------------
CONTRACTIONS = {
    "don't": "do not", "doesn't": "does not", "didn't": "did not", "can't": "cannot", "won't": "will not",
    "isn't": "is not", "aren't": "are not", "wasn't": "was not", "weren't": "were not", "hasn't": "has not",
    "haven't": "have not", "hadn't": "had not", "shouldn't": "should not", "couldn't": "could not",
    "wouldn't": "would not", "mustn't": "must not", "it's": "it is", "that's": "that is",
    "there's": "there is", "let's": "let us", "we're": "we are", "they're": "they are",
    "we've": "we have", "they've": "they have", "we'll": "we will", "it'll": "it will",
    "what's": "what is", "here's": "here is",
    "dont": "do not", "doesnt": "does not", "didnt": "did not", "cant": "cannot",
    "isnt": "is not", "arent": "are not", "wasnt": "was not", "werent": "were not", "hasnt": "has not",
    "havent": "have not", "hadnt": "had not", "shouldnt": "should not", "couldnt": "could not", "wouldnt": "would not",
}

# confusables: (pattern, replacement (str/template/None), reason, auto)
CONFUSABLE_RULES = [
    (r"\b(more|less|greater|higher|lower|better|worse|larger|smaller|fewer|rather|faster|slower|stronger|weaker|longer|shorter|earlier|later|other)\s+then\b",
     r"\1 than", "Comparisons take 'than', not 'then'.", True),
    (r"\b(more|less|greater|higher|lower|better|worse|larger|smaller|fewer|faster|slower|stronger|weaker|longer|shorter)(\s+[a-z][a-z\-]*)\s+then(?=\s+(?:the|a|an|in|for|that|those|any|all|prior|existing|baseline|previous|other|conventional|standard|traditional|observed|expected|reported)\b)",
     r"\1\2 than", "Comparisons take 'than', not 'then'.", True),
    (r"\bprinciple\s+(component|components|investigator|investigators|axis|axes|stress|stresses|strain|strains|author)\b",
     r"principal \1", "'principal' (main) is required here; 'principle' means a rule or law.", True),
    (r"\bin\s+principal\b", "in principle", "'in principle' (in theory) uses 'principle'.", True),
    (r"\b(?:the|a)\s+principal\s+of\b", None, "'principle of' (a law or rule) is probably meant.", False),
    (r"\b(a|an|the|no|any|significant|positive|negative|adverse|beneficial|large|small|strong|weak|direct|indirect|main|net|causal|treatment|side)\s+affects?\s+(?=on\b|of\b)",
     None, "As a noun, 'effect' (a result) is meant; 'affect' is normally the verb.", True),
    (r"\b(will|can|may|could|might|would|should|must|to|not|does|do|did|cannot)\s+effect\s+(the|a|an|this|these|their|its|our|patient|patients|outcomes?|performance|results?)\b",
     None, "As a verb meaning 'influence', 'affect' is meant ('effect' as a verb means 'bring about').", False),
    (r"\bless\s+(patients|participants|samples|subjects|errors|studies|trials|people|cases|items|steps|parameters|features|iterations|days|hours|words|sentences|joints|images|points|nodes|layers|variables|cycles|events|observations|records|files|pages|models)\b",
     r"fewer \1", "Use 'fewer' with countable plural nouns; 'less' is for uncountable quantities.", True),
    (r"\bcomprised\s+of\b", "composed of", "'comprise' takes no 'of': 'X comprises A and B' or 'X is composed of A and B'.", False),
    (r"\bcomplimentary\s+(approach|approaches|method|methods|information|data|techniques?|strategies|strategy|roles?|modalities|modality|tools?|views?|perspectives?)\b",
     r"complementary \1", "'complementary' (completing each other) is meant; 'complimentary' means praising or free.", True),
    (r"\b(could|should|would|must|might)\s+of\b", r"\1 have", "'could of' is a mishearing of 'could have'.", True),
    (r"\birregardless\b", "regardless", "'irregardless' is non-standard; use 'regardless'.", True),
    (r"\balot\b", "a lot", "Spelling: 'a lot' is two words (formal: 'many'/'much').", True),
    (r"\binspite\s+of\b", "in spite of", "Spelling: 'in spite of' is three words.", True),
    (r"\bupto\b", "up to", "Spelling: 'up to' is two words.", True),
    (r"\beachother\b", "each other", "Spelling: 'each other' is two words.", True),
    (r"\binfact\b", "in fact", "Spelling: 'in fact' is two words.", True),
    (r"\batleast\b", "at least", "Spelling: 'at least' is two words.", True),
    (r"\bdifferent\s+than\b", "different from", "Formal usage prefers 'different from'.", False),
    (r"\ba\s+lot\s+of\b", None, "Informal; use 'many' (countable) or 'much' (uncountable).", False),
    (r"\bbased\s+off(?:\s+of)?\b", "based on", "Formal usage prefers 'based on'.", True),
    (r"\b(will|can|may|could|might|would|should|must|to|not|does|do|did|cannot)\s+loose\b", r"\1 lose",
     "'lose' is the verb (opposite of win/keep); 'loose' is an adjective (not tight).", True),
    (r"\bto\s+insure\s+that\b", "to ensure that", "'ensure' means guarantee; 'insure' refers to insurance.", True),
    (r"\bdiscreet\s+(values?|variables?|steps?|bins?|levels?|classes|states?|time|points?|events?|signals?|intervals?|categories|data|features?|measurements?|outputs?)\b",
     r"discrete \1", "'discrete' means separate/distinct; 'discreet' means tactful or unobtrusive.", True),
    (r"\b(has|have|had)\s+lead\s+to\b", r"\1 led to", "The past participle of 'lead' is 'led', not 'lead'.", True),
    (r"\bweather\s+(or\s+not|the|a|an|this|these|it|they|we)\b", r"whether \1",
     "Use 'whether' for alternatives/conditions; 'weather' refers to atmospheric conditions.", True),
    (r"\bits\s+(is|was|has|been)\b", None, "Did you mean 'it is' / 'it was' / 'it has'? 'its' is possessive.", False),
]

COMMON_VERBS = ("achieve", "provide", "reduce", "improve", "increase", "decrease", "show", "yield", "require",
                "allow", "enable", "lead", "help", "cause", "make", "use", "indicate", "suggest", "affect",
                "produce", "perform", "remain", "become", "contain", "include", "offer", "support", "ensure",
                "predict", "detect", "capture", "generate", "explain", "limit", "reflect", "measure", "estimate",
                "demonstrate", "confirm", "reveal", "depend", "occur", "differ", "exceed", "reach", "follow",
                "describe", "identify", "apply", "obtain", "compute", "calculate", "evaluate", "assess",
                "compare", "outperform", "converge", "fail", "need", "work", "change", "run", "take", "give",
                "seem", "appear", "represent", "involve", "exhibit", "consist", "integrate", "combine",
                "determine", "maintain", "prevent", "lack", "produce", "deliver", "account", "drive")
_VERB3 = {}
_VERBPAST = {}
for _v in set(COMMON_VERBS):
    _f = forms_of(_v)
    _VERB3[_f[1]] = _f[0]
    _VERBPAST[_f[2]] = _f[0]
_VERBPAST.update({"showed": "show", "led": "lead", "made": "make", "ran": "run", "took": "take", "gave": "give",
                  "became": "become", "found": "find", "chose": "choose", "drew": "draw", "grew": "grow"})
HAVE_IRREGULAR = {"went": "gone", "began": "begun", "saw": "seen", "took": "taken", "gave": "given",
                  "wrote": "written", "chose": "chosen", "drew": "drawn", "grew": "grown", "knew": "known",
                  "ran": "run", "rose": "risen", "fell": "fallen", "spoke": "spoken", "broke": "broken",
                  "drove": "driven", "became": "become", "came": "come", "did": "done", "ate": "eaten",
                  "shook": "shaken", "hid": "hidden", "forgot": "forgotten", "swam": "swum", "sang": "sung"}

MODALS = r"(?:can|could|will|would|shall|should|may|might|must|cannot)"
FINITE_WORDS = set("""is are was were be been am has have had can could will would shall should may might must
does do did shows showed remains remained requires required provides provided yields yielded seems seemed
appears appeared indicates indicated suggests suggested means meant allows allowed achieves achieved reduces
reduced increases increased becomes became makes made leads led uses used performs performed consists consisted
contains contained depends depended occurs occurred exceeds exceeded reaches reached produces produced
demonstrates demonstrated confirms confirmed reveals revealed differs differed lies lay falls fell rises rose
drops dropped governs governed explains explained captures captured supports supported ensures ensured limits
limited affects affected follows followed includes included returns returned generates generated outperforms
outperformed tends tended enables enabled improves improved compares compared exhibits exhibited represents
represented involves involved determines determined maintains maintained prevents prevented lacks lacked
offers offered estimates estimated predicts predicted detects detected measures measured identifies identified
found find finds show suggest indicate remain require provide yield allow enable reduce increase improve
produce exceed reach depend occur differ lie fall rise drop govern explain capture support ensure limit affect
follow include generate outperform tend need needs needed works worked took takes gave gives ran runs began
begins grew grows drives drove achieve reflect reflects reflected obtain obtains obtained""".split())
FINITE_WORDS.update(_VERB3.keys())
FINITE_WORDS.update(_VERBPAST.keys())
FINITE_WORDS.update(COMMON_VERBS)

SUBORDINATORS = ("although", "though", "because", "since", "when", "whenever", "while", "whereas", "if",
                 "unless", "once", "until", "after", "before", "as", "even", "whether", "which", "who",
                 "where", "so that", "such as", "especially", "including", "for example", "for instance")

ACRONYM_IGNORE = set("I II III IV V VI VII VIII IX X XI XII XIII XIV XV XVI XVII XVIII XIX XX AND OR NOT "
                     "OK TODO FIXME NB PS AM PM BC AD".split())

# Spelling families -----------------------------------------------------------
IZE_STEMS = ("real organ optim minim maxim normal character util general standard recogn summar special visual "
             "categor priorit emphas hypothes random parameter regular stabil synchron initial final local critic "
             "author central custom harmon ideal memor modern neutral polar scrutin symbol synthes theor token "
             "vector linear discret quant personal crystall ion steril homogen immun hospital mobil immobil fertil "
             "digit sensit desensit metabol formal functional internal conceptual contextual operational penal "
             "rational sanit social urban vascular capital commercial decentral depolar repolar hyperpolar equal "
             "global individual institutional jeopard magnet marginal mechan miniatur natural oxid popular privat "
             "radical stigmat symmetr systemat tranquil verbal apolog familiar trivial industrial mineral solubil "
             "anonym pressur revital colon agon emphas lyophil"
             ).split()
IZE_RE = re.compile(r"\b(" + "|".join(sorted(set(IZE_STEMS), key=len, reverse=True)) +
                    r")(i[sz])(e|es|ed|ing|ation|ations|er|ers|able)\b", re.I)
YSE_RE = re.compile(r"\b(analy|paraly|cataly|dialy|hydroly|electroly)(s|z)(e|ed|ing|er|ers|es)\b", re.I)
OUR_STEMS = ("colo behavio favo hono labo neighbo tumo humo vapo odo rumo flavo harbo rigo vigo savo armo "
             "clamo endeavo fervo splendo cando valo parlo").split()
OUR_RE = re.compile(r"\b(" + "|".join(OUR_STEMS) + r")(ur|r)(s|ed|ing|al|ally|ful|less|able|ably|ite|ites|ist|ists|ism|hood|er|ers)?\b", re.I)
PAIR_WORDS = [  # (british, us)
    ("centre", "center"), ("centres", "centers"), ("centred", "centered"), ("fibre", "fiber"), ("fibres", "fibers"),
    ("litre", "liter"), ("litres", "liters"), ("ageing", "aging"), ("grey", "gray"), ("modelling", "modeling"),
    ("modelled", "modeled"), ("labelling", "labeling"), ("labelled", "labeled"), ("signalling", "signaling"),
    ("travelling", "traveling"), ("cancelled", "canceled"), ("fuelled", "fueled"), ("counselling", "counseling"),
    ("oedema", "edema"), ("haemoglobin", "hemoglobin"), ("haemorrhage", "hemorrhage"), ("anaemia", "anemia"),
    ("anaesthesia", "anesthesia"), ("oestrogen", "estrogen"), ("paediatric", "pediatric"),
    ("orthopaedic", "orthopedic"), ("leukaemia", "leukemia"), ("haematology", "hematology"),
    ("ischaemia", "ischemia"), ("ischaemic", "ischemic"), ("haemodynamic", "hemodynamic"),
    ("oesophagus", "esophagus"), ("coeliac", "celiac"), ("diarrhoea", "diarrhea"), ("faeces", "feces"),
    ("defence", "defense"), ("catalogue", "catalog"), ("sceptical", "skeptical"), ("mould", "mold"),
    ("aluminium", "aluminum"), ("enrolment", "enrollment"), ("fulfil", "fulfill"), ("skilful", "skillful"),
    ("acknowledgement", "acknowledgment"), ("manoeuvre", "maneuver"), ("artefact", "artifact"),
    ("artefacts", "artifacts"), ("haematoma", "hematoma"), ("anaesthetic", "anesthetic"),
]
PAIR_BY_BR = {b: u for b, u in PAIR_WORDS}
PAIR_BY_US = {u: b for b, u in PAIR_WORDS}
PAIR_RE = re.compile(r"\b(" + "|".join(sorted(set(PAIR_BY_BR) | set(PAIR_BY_US), key=len, reverse=True)) + r")\b", re.I)
OUR_NO_AL = ("humo", "tumo")


# ==============================================================================
# 5. RULE ENGINE
# ==============================================================================

class Ctx(object):
    def __init__(self, doc, sentences, cats, spelling):
        self.doc = doc
        self.sentences = sentences
        self.cats = set(cats)
        self.spelling = spelling
        self.out = []

    def on(self, cat):
        return cat in self.cats

    def add(self, cat, fs, fe, repl, reason, auto=True, rule="", hint=None):
        if cat in self.cats:
            self.out.append(_sug(cat, fs, fe, repl, reason, auto, rule, hint))


_ITER_RX_CACHE = {}


def _iter(pat, s, flags=0):
    """finditer over one sentence; yields (match, absolute frozen offset of the sentence)."""
    if hasattr(pat, "finditer"):
        rx = pat
    else:
        key = (pat, flags)
        rx = _ITER_RX_CACHE.get(key)
        if rx is None:
            rx = re.compile(pat, flags)
            _ITER_RX_CACHE[key] = rx
    for m in rx.finditer(s.text):
        yield m, s.start


def _prev_word(text, pos):
    m = re.search(r"([A-Za-z']+)\W*$", text[:pos])
    return m.group(1).lower() if m else ""


# --- 5.1 filler / hedging / nominalisation / cliche ---------------------------------

def rule_filler(ctx):
    for s in ctx.sentences:
        t = s.text
        for m in OPENING_FILLERS.finditer(t):
            pre = t[:m.start()]
            at_start = not prose_words(pre)
            if at_start:
                ctx.add("filler", s.start + m.start(), s.start + m.end() + 1, t[m.end()].upper(),
                        "Throat-clearing opener ('%s'); start with the claim itself." % m.group(0).strip(), rule="opening_filler")
            elif re.search(r",\s*$", pre):
                ctx.add("filler", s.start + m.start(), s.start + m.end(), "",
                        "Throat-clearing phrase ('%s') adds no meaning." % m.group(0).strip(), rule="opening_filler")
        for pat, repl, reason in WORDY_PHRASES:
            for m, off in _iter(pat, s, re.I):
                g = m.group(0)
                low = g.lower()
                if repl is not None:
                    r = repl
                elif "ability" in low or "capacity" in low or "capability" in low:
                    r = "can"
                elif "basis" in low:
                    r = m.group(1).lower()
                elif "manner" in low or "fashion" in low:
                    r = _adverb(m.group(1))
                else:
                    continue
                ctx.add("filler", off + m.start(), off + m.end(), _match_case(g, r), reason,
                        auto=not low.startswith("whether"), rule="wordy_phrase")


def rule_hedging(ctx):
    for s in ctx.sentences:
        for pat, repl, reason, auto in HEDGE_RULES:
            for m, off in _iter(pat, s, re.I):
                g = m.group(0)
                if repl is None and m.re.groups >= 2 and m.group(1).lower() in ("seems", "appears"):
                    r = forms_of(m.group(2).lower())[1]
                elif repl is None:
                    ctx.add("hedging", off + m.start(), off + m.end(), None, reason, False, "hedge_flag")
                    continue
                else:
                    r = m.expand(repl)
                ctx.add("hedging", off + m.start(), off + m.end(), _match_case(g, r), reason, auto, "stacked_hedge")


_NOMINAL_RX = []


def _nominal_patterns():
    if _NOMINAL_RX:
        return _NOMINAL_RX
    for lemmas, np, target in NOMINAL_RULES:
        alts = [(lv, _forms_alt(lv)) for lv in lemmas]
        rx = re.compile(r"\b(?P<lv>" + "|".join(a for _, a in alts) + r")\s+(?:a|an|the)\s+(?P<np>" + np + r")\b", re.I)
        _NOMINAL_RX.append((rx, lemmas, target))
    return _NOMINAL_RX


def _which_lemma(lemmas, text):
    t = re.sub(r"\s+", " ", text.lower())
    for lv in lemmas:
        if t in forms_of(lv):
            return lv
    return lemmas[0]


def rule_nominalisation(ctx):
    sp = ctx.spelling
    for s in ctx.sentences:
        for rx, lemmas, target in _nominal_patterns():
            for m, off in _iter(rx, s):
                lv = _which_lemma(lemmas, m.group("lv"))
                idx = _form_index(lv, m.group("lv"))
                rep = sp.word(forms_of(target)[idx].split(" ")[0])
                tail = " ".join(forms_of(target)[idx].split(" ")[1:])
                rep = rep + (" " + tail if tail else "")
                ctx.add("nominalisation", off + m.start(), off + m.end(), _match_case(m.group(0), rep),
                        "Nominalisation: '%s' says more directly what '%s' says." % (rep, re.sub(r"\s+", " ", m.group(0))),
                        rule="light_verb")
        for np, target in BE_ADJ_RULES:
            for m, off in _iter(r"\b(?P<be>is|are|was|were|be|been|being)\s+(?P<np>" + np + r")\b", s, re.I):
                rep = forms_of(target)[BE_FORMS[m.group("be").lower()]]
                ctx.add("nominalisation", off + m.start(), off + m.end(), _match_case(m.group(0), rep),
                        "Adjectival nominalisation: the verb '%s' is more direct." % target, rule="be_adjective")
        for np, target in TAKE_INTO:
            for m, off in _iter(r"\b(?P<lv>" + _forms_alt("take") + r")\s+" + np + r"\b", s, re.I):
                rep = forms_of(target)[_form_index("take", m.group("lv"))]
                ctx.add("nominalisation", off + m.start(), off + m.end(), _match_case(m.group(0), rep),
                        "'take into %s' is wordy; '%s' is direct (check the object's position)." % (np.split("+")[-1].replace("into\\s+", ""), target),
                        auto=False, rule="take_into")
        for m, off in _iter(r"\b(?:an?|the)\s+(analysis|evaluation|assessment|investigation|comparison|examination|"
                            r"optimi[sz]ation|simulation|validation)\s+of\b[^.;]{1,80}?\b(?:was|were|is|are|has\s+been|have\s+been)\s+"
                            r"(?:performed|conducted|carried\s+out|undertaken)\b", s, re.I):
            ctx.add("nominalisation", off + m.start(), off + m.end(), None,
                    "Passive nominalisation; use the verb (e.g. 'the data were analysed').", False, "passive_nominal")

        # Williams & Bizup Subject De-Nominalisation ("The utilization/integration of X..." -> "Using/Integrating X...")
        for m, off in _iter(
            r"\b(The|the)\s+integration\s+of\s+([^,.;]{3,55}?)\s+is\s+(central|essential|critical|important|vital|crucial)\s+to\b",
            s,
        ):
            head_g = "Integrating" if m.group(1)[0].isupper() else "integrating"
            adj = m.group(3).lower()
            adj_out = "central" if adj in ("crucial", "vital") else adj
            rep = "%s %s is %s to" % (head_g, m.group(2), adj_out)
            ctx.add(
                "nominalisation",
                off + m.start(),
                off + m.end(),
                rep,
                "Subject nominalisation (Williams & Bizup): '%s …' states the action directly." % head_g,
                True,
                "subject_denom_integration",
            )

        _subj_gerund_map = {
            "utilization": "using",
            "utilisation": "using",
            "use": "using",
            "application": "applying",
            "adoption": "adopting",
            "implementation": "implementing",
            "deployment": "deploying",
        }
        _subj_verb_norm = {"facilitates": "enables", "enhances": "improves"}
        for m, off in _iter(
            r"\b(The|the)\s+(utilization|utilisation|use|application|adoption|implementation|deployment)\s+of\s+([^,.;]{3,55}?)\s+"
            r"(enables|allows|permits|supports|improves|reduces|provides|enhances|facilitates|yields|produces)\b",
            s,
        ):
            g_base = _subj_gerund_map[m.group(2).lower()]
            g_out = _cap(g_base) if m.group(1)[0].isupper() else g_base
            v_raw = m.group(4)
            v_out = _subj_verb_norm.get(v_raw.lower(), v_raw)
            rep = "%s %s %s" % (g_out, m.group(3), v_out)
            ctx.add(
                "nominalisation",
                off + m.start(),
                off + m.end(),
                rep,
                "Subject nominalisation (Williams & Bizup): replace 'The %s of …' with active gerund '%s …'." % (m.group(2).lower(), g_out),
                True,
                "subject_denom_action",
            )


_CLICHE_VERB_RX = []


def rule_cliche(ctx):
    if not _CLICHE_VERB_RX:
        for lemma, tail, target, reason, auto in CLICHE_VERBS:
            rx = re.compile(r"\b(?P<v>" + _forms_alt(lemma) + r")" + tail + r"\b", re.I)
            _CLICHE_VERB_RX.append((rx, lemma, target, reason, auto))
    for s in ctx.sentences:
        t = s.text
        for rx, lemma, target, reason, auto in _CLICHE_VERB_RX:
            for m, off in _iter(rx, s):
                pw = _prev_word(t, m.start())
                if lemma in ("leverage", "harness", "underscore", "showcase") and pw in (
                        "a", "an", "the", "of", "mechanical", "financial", "greater", "more", "less", "safety",
                        "wire", "wiring", "this", "that", "its", "their"):
                    continue
                idx = _form_index(lemma, m.group("v"))
                rep = forms_of(target)[idx]
                ctx.add("cliche", off + m.start(), off + m.end(), _match_case(m.group(0), rep), reason, auto, "stock_verb")
        for pat, repl, reason, auto in CLICHE_PHRASES:
            for m, off in _iter(pat, s, re.I):
                g = m.group(0)
                low = g.lower()
                if repl is not None:
                    r = m.expand(repl)
                elif "testament" in low:
                    first = low.split()[0]
                    r = {"serves": "demonstrates", "serve": "demonstrate", "is": "demonstrates", "are": "demonstrate"}.get(first)
                    if r is None:
                        continue
                elif " role " in low + " ":
                    first = low.split()[0]
                    r = {"plays": "is central to", "play": "are central to", "played": "was central to",
                         "playing": "being central to"}.get(first)
                else:
                    r = None
                ctx.add("cliche", off + m.start(), off + m.end(), _match_case(g, r) if r is not None else None,
                        reason, auto, "stock_phrase")


# --- 5.2 grammar -----------------------------------------------------------------

_NOT_GERUND = set("during nothing something anything everything thing things string strings spring ring king "
                  "morning evening bring sing swing wing ceiling sibling according".split())
_PREPS = set("in of by to from for on at with through under during after upon into among between via within "
             "without over across against toward towards about around beyond".split())


def _vowel_sound(word, raw=None):
    """True if 'word' starts with a vowel sound (for a/an); None if unknown."""
    if raw is not None:  # numeric token
        m = re.match(r"\d+", raw.replace(",", ""))
        if not m:
            return None
        d = m.group(0)
        return d.startswith("8") or (d[:2] in ("11", "18") and len(d) in (2, 5, 6))
    w = word.strip("-")
    if not w:
        return None
    if re.match(r"^[A-Z][A-Z0-9]+s?$", w):  # acronym
        letters = re.sub(r"[^A-Z]", "", w)
        word_like = len(letters) >= 4 and re.search(r"[AEIOU]", letters[1:3]) and not re.match(r"^[A-Z][^AEIOU]{2}", letters)
        if word_like:
            return letters[0] in "AEIO"
        return letters[:1] in tuple("AEFHILMNORSX")
    lw = w.lower()
    if lw.startswith(("hour", "honest", "honor", "honour", "heir")):
        return True
    if lw.startswith(("uninv", "unint", "uninf", "uninh", "unind", "unimp", "uninc", "unins", "unimm", "unign", "unide")):
        return True  # un- + in-/im-/ig-/id- is a vowel sound (/ʌn/)
    if lw.startswith(("uni", "use", "usa", "usu", "uti", "ura", "ure", "uri", "uro", "eu", "ewe", "one", "once",
                      "ubiq", "ufo", "uk", "ukr", "uv", "ux")):
        return False
    return lw[0] in "aeiou"


def rule_grammar(ctx):
    doc = ctx.doc
    us = ctx.spelling.variety == "us"
    for s in ctx.sentences:
        t = s.text
        off = s.start
        # doubled words
        for m in re.finditer(r"\b([A-Za-z]+)(\s+)\1\b", t, re.I):
            if m.group(1).lower() in ("that", "had", "do", "bye", "so", "very", "is"):
                if m.group(1).lower() != "is":
                    continue
            if "\n\n" in m.group(2):
                continue
            ctx.add("doubled_word", off + m.start(), off + m.end(), m.group(1),
                    "Repeated word '%s'." % m.group(1), rule="doubled_word")
        # contractions and it's own
        for m in re.finditer(r"\bit['\u2019]s\s+own\b", t, re.I):
            ctx.add("confusable", off + m.start(), off + m.end(), _match_case(m.group(0), "its own"),
                    "Possessive 'its' has no apostrophe ('it's' = 'it is').", rule="its_own")
        for m in re.finditer(r"\b(" + "|".join(re.escape(k).replace("'", "['\u2019]") for k in CONTRACTIONS) + r")\b", t, re.I):
            key = m.group(0).lower().replace("\u2019", "'")
            if key == "it's" and re.match(r"\s+own\b", t[m.end():], re.I):
                continue
            exp_val = CONTRACTIONS[key]
            if key in ("don't", "dont") and re.search(
                r"\b(?:he|she|it|this|that|each|every|one)\b$|\b(?:a|an|the|this|that|each|every)\s+(?:[a-z\-]+\s+)?(?:model|study|method|approach|algorithm|system|framework|equation|parameter|variable|metric|score|index|threshold|classifier|estimator|network|pipeline|device|sensor|rule|gate)$",
                t[:m.start()].rstrip(), re.I,
            ):
                exp_val = "does not"
            ctx.add("contraction", off + m.start(), off + m.end(), _match_case(m.group(0), exp_val),
                    "Contraction in formal prose; write '%s'." % exp_val, rule="contraction")
        # confusables
        for pat, repl, reason, auto in CONFUSABLE_RULES:
            for m in re.finditer(pat, t, re.I):
                g = m.group(0)
                if repl is not None:
                    r = m.expand(repl)
                elif "affect" in g.lower() and re.search(r"affects?\s*$", g, re.I):
                    r = re.sub(r"affect(s?)\s*$", lambda mm: "effect" + mm.group(1) + " ", g, flags=re.I)
                elif re.search(r"\beffect\s", g, re.I):
                    r = re.sub(r"\beffect\b", "affect", g)
                else:
                    r = None
                ctx.add("confusable", off + m.start(), off + m.end(), _match_case(g, r) if r is not None else None,
                        reason, auto, "confusable")
        if us:
            for m in re.finditer(r"(?<=[a-z])(\s+)which\b(?!\s+(?:is|are|was|were)\s+(?:why|how))", t):
                pw = _prev_word(t, m.start())
                if pw in _PREPS or pw in ("each", "all", "some", "both", "none", "many", "most", "one", "and", "or", "but"):
                    continue
                ctx.add("confusable", off + m.end() - 5, off + m.end(), "that",
                        "In US usage, a restrictive clause (no comma) takes 'that'; add a comma if the clause is non-restrictive.",
                        False, "which_that")
        # articles a/an
        for m in re.finditer(r"\b(a|an|A|An)(\s+)(?=(" + TOK + r"|[A-Za-z][\w-]*))", t):
            art = m.group(1)
            if art[0].isupper() and not _sentence_initial(t, m.start()):
                continue  # Mid-sentence 'A' (e.g. 'Model A achieves', 'Appendix A') is a label, not an article
            nxt = m.group(3)
            if nxt.startswith("@@"):
                raw = doc.token_raw_at(off + m.end())
                if not raw or not re.match(r"^\d", raw):
                    continue
                vs = _vowel_sound("", raw)
                is_acr = False
            else:
                if len(nxt) == 1 and nxt not in ("a", "A"):
                    continue
                vs = _vowel_sound(nxt)
                is_acr = bool(re.match(r"^[A-Z][A-Z0-9]+s?$", nxt.strip("-")))
            if vs is None:
                continue
            want = "an" if vs else "a"
            if art.lower() != want:
                ctx.add("grammar_article", off + m.start(1), off + m.end(1), _match_case(art, want),
                        "Use '%s' before '%s' (%s sound)." % (want, nxt if not nxt.startswith("@@") else "this number",
                                                            "vowel" if vs else "consonant"),
                        auto=not is_acr, rule="a_an")
        # redundant / missing articles
        for m in re.finditer(r"\b(the)\s+(both|each|every|another)\b", t, re.I):
            ctx.add("grammar_article", off + m.start(), off + m.end(), _match_case(m.group(0), m.group(2).lower()),
                    "Redundant article 'the' before '%s'." % m.group(2), True, "redundant_article")
        for m in re.finditer(r"\b(a|an)\s+(same|another)\b", t, re.I):
            rep = "the same" if m.group(2).lower() == "same" else "another"
            ctx.add("grammar_article", off + m.start(), off + m.end(), _match_case(m.group(0), rep),
                    "Use '%s' instead of '%s'." % (rep, m.group(0)), True, "redundant_article")
        # subject-verb agreement
        _COMPLEMENT_PREV = {
            "fact", "evidence", "hypothesis", "assumption", "claim", "conclusion", "finding", "observation",
            "indication", "proof", "idea", "belief", "view", "sense", "extent", "degree", "case", "way",
            "reason", "notion", "principle", "rule", "condition", "requirement", "property", "guarantee",
            "show", "shows", "showed", "shown", "indicate", "indicates", "indicated", "suggest", "suggests",
            "suggested", "demonstrate", "demonstrates", "demonstrated", "confirm", "confirms", "confirmed",
            "imply", "implies", "implied", "mean", "means", "meant", "prove", "proves", "proved", "ensure",
            "ensures", "ensured", "require", "requires", "assume", "assumes", "reveal", "reveals", "report",
            "reports", "state", "states", "argue", "argues", "note", "notes", "noting", "noted", "know",
            "known", "see", "seen", "find", "found", "observe", "observed", "verify", "verifies", "verified",
            "establish", "establishes", "so", "such", "in", "now", "except", "given", "provided", "assuming",
        }
        for m in re.finditer(r"\b(this|that|This|That)\s+([a-z]+[^suiy\W]s)\s+(are|were|have|show|indicate|suggest)\b", t):
            noun = m.group(2)
            if re.search(r"(ss|us|is|ics|sis|ous|ness)$", noun):
                continue
            det_low = m.group(1).lower()
            if det_low == "that" and _prev_word(t, m.start()) in _COMPLEMENT_PREV:
                continue
            rep = {"this": "these", "that": "those"}[det_low]
            ctx.add("grammar_agreement", off + m.start(1), off + m.end(1), _match_case(m.group(1), rep),
                    "'%s' is singular but '%s %s' is plural." % (m.group(1), noun, m.group(3)),
                    det_low == "this", "det_number")
        for m in re.finditer(r"\b(these|those|These|Those)\s+(model|study|method|approach|paper|review|algorithm|system|framework|equation|figure|table|section|analysis|experiment|cohort|dataset|network|pipeline|device|sensor|splint|orthosis|result|finding)\s+(is|was|has)\b", t):
            rep = {"these": "this", "those": "that"}[m.group(1).lower()]
            ctx.add("grammar_agreement", off + m.start(1), off + m.end(1), _match_case(m.group(1), rep),
                    "'%s' is plural but '%s %s' is singular." % (m.group(1), m.group(2), m.group(3)), True, "det_number_sg")
        for m in re.finditer(r"\b[Tt]here\s+(is|was)\s+(?=(?:many|several|numerous|various|multiple|few|two|three|four|five|six|seven|eight|nine|ten)\b)", t):
            rep = {"is": "are", "was": "were"}[m.group(1)]
            ctx.add("grammar_agreement", off + m.start(1), off + m.end(1), rep,
                    "The subject that follows is plural, so use '%s'." % rep, rule="there_is_plural")
        for m in re.finditer(r"\b[Tt]here\s+(are|were)\s+(?=(?:a|an|one)\s+[a-z]+(?!\s+(?:few|number|lot|variety|range|couple|pair|dozen|hundred|thousand)\b))", t):
            rep = {"are": "is", "were": "was"}[m.group(1)]
            ctx.add("grammar_agreement", off + m.start(1), off + m.end(1), rep,
                    "Singular noun phrase after 'there' takes '%s'." % rep, False, "there_are_singular")
        for m in re.finditer(r"\b(they|we|these|those|They|We|These|Those)\s+(is|was|has|does)\b", t):
            if _prev_word(t, m.start()) in ("of",):
                continue
            rep = {"is": "are", "was": "were", "has": "have", "does": "do"}[m.group(2)]
            ctx.add("grammar_agreement", off + m.start(2), off + m.end(2), rep,
                    "Plural subject '%s' takes '%s'." % (m.group(1), rep), False, "plural_subject")
        for m in re.finditer(r"\b(he|she|it|He|She|It)\s+(have|are|were|do)\b", t):
            if _prev_word(t, m.start()) in ("does", "do", "did", "will", "would", "can", "could", "may", "might",
                                             "should", "must", "to", "as", "if", "let", "make", "makes", "made", "help", "helps", "whether", "wish"):
                continue
            if m.group(2) == "were" and re.search(r"\b(?:if|as\s+if|as\s+though|wish)\b", t[:m.start()].lower()):
                continue
            rep = {"have": "has", "are": "is", "were": "was", "do": "does"}[m.group(2)]
            ctx.add("grammar_agreement", off + m.start(2), off + m.end(2), rep,
                    "Singular subject '%s' takes '%s'." % (m.group(1), rep), False, "singular_subject")
        for m in re.finditer(r"\b(?:[Ee]ach|[Ee]very|[Nn]?[Ee]ither|[Oo]ne)\s+of\s+(?:the|these|those|our|their|its)\s+[a-z]+s\s+(are|were|have)\b", t):
            if re.search(r"\b(?:that|who)\s*$", t[:m.start()], re.I):
                continue
            rep = {"are": "is", "were": "was", "have": "has"}[m.group(1)]
            ctx.add("grammar_agreement", off + m.start(1), off + m.end(1), rep,
                    "Singular head pronoun ('each/one/neither of ...') takes '%s'." % rep, rule="each_of")
        for m in re.finditer(r"\b[Tt]he\s+number\s+of\s+[a-z]+\s+(are|were|have)\b", t):
            rep = {"are": "is", "were": "was", "have": "has"}[m.group(1)]
            ctx.add("grammar_agreement", off + m.start(1), off + m.end(1), rep,
                    "'The number of ...' is singular ('a number of' is plural).", False, "the_number_of")
        for m in re.finditer(r"\b[Aa]\s+number\s+of\s+[a-z]+s\s+(is|was|has)\b", t):
            rep = {"is": "are", "was": "were", "has": "have"}[m.group(1)]
            ctx.add("grammar_agreement", off + m.start(1), off + m.end(1), rep,
                    "'A number of <plural>' takes a plural verb ('%s')." % rep, False, "a_number_of")
        for m in re.finditer(r"\b(a|an|one|single)\s+(criteria|phenomena|stimuli|nuclei|foci|radii|indices|matrices|hypotheses|analyses)\b", t, re.I):
            sg_map = {"criteria": "criterion", "phenomena": "phenomenon", "stimuli": "stimulus",
                      "nuclei": "nucleus", "foci": "focus", "radii": "radius", "indices": "index",
                      "matrices": "matrix", "hypotheses": "hypothesis", "analyses": "analysis"}
            rep = sg_map[m.group(2).lower()]
            ctx.add("grammar_agreement", off + m.start(2), off + m.end(2), rep,
                    "'%s' is plural; the singular is '%s'." % (m.group(2), rep), rule="latin_plural")
        # Singular academic noun + plural base verb (excluding 'of/among/between the ...')
        for m in re.finditer(
            r"\b(?:The|the|This|this|Each|each|Every|every|A|An)\s+(model|study|method|approach|paper|review|algorithm|system|"
            r"framework|equation|figure|table|section|analysis|experiment|cohort|dataset|network|pipeline|device|"
            r"sensor|splint|orthosis|classifier|estimator|metric|score|index|parameter|variable|result|finding|threshold)\s+"
            r"(are|were|have|show|demonstrate|indicate|suggest|require|provide|yield|achieve|reduce|increase|"
            r"improve|remain|contain|include|depend|differ|exceed|exhibit|represent|confirm|reveal|predict|"
            r"detect|capture|explain|describe|evaluate|compare|outperform|converge|fail|need|affect|work)\b", t):
            if _prev_word(t, m.start()) in ("of", "among", "between", "and", "or", "if", "that", "whether", "let", "make", "makes", "made", "help", "helps"):
                continue
            v = m.group(2)
            v3 = {"are": "is", "were": "was", "have": "has"}.get(v) or forms_of(v)[1]
            ctx.add("grammar_agreement", off + m.start(2), off + m.end(2), v3,
                    "Singular subject '%s' takes '%s'." % (m.group(1), v3), True, "sg_subj_pl_verb")
        # Plural academic noun + 3sg verb (excluding 'one/each of the ...')
        for m in re.finditer(
            r"\b(?:The|the|These|these|Those|those|All|all|Both|both|Many|many|Several|several|Our|our)\s+(models|studies|methods|approaches|papers|"
            r"reviews|algorithms|systems|frameworks|equations|figures|tables|sections|analyses|experiments|cohorts|"
            r"datasets|networks|pipelines|devices|sensors|splints|orthoses|results|findings|errors|parameters|"
            r"variables|metrics|scores|indices|tests|trials|patients|subjects|samples|groups|curves|matrices|plots|simulations)\s+"
            r"(is|was|has|shows|demonstrates|indicates|suggests|requires|provides|yields|achieves|reduces|increases|"
            r"improves|remains|contains|includes|depends|differs|exceeds|exhibits|represents|confirms|reveals|"
            r"predicts|detects|captures|explains|describes|evaluates|compares|outperforms|converges|fails|needs|affects|works)\b", t):
            if _prev_word(t, m.start()) in ("of", "among", "between"):
                continue
            v = m.group(2)
            vpl = {"is": "are", "was": "were", "has": "have", "works": "work", "affects": "affect"}.get(v) or _VERB3.get(v)
            if vpl:
                ctx.add("grammar_agreement", off + m.start(2), off + m.end(2), vpl,
                        "Plural subject '%s' takes '%s'." % (m.group(1), vpl), True, "pl_subj_sg_verb")
        # Relative-clause singular agreement: 'a/an/each/every ... <sg-noun> ...,? which/that <pl-verb>'
        for m in re.finditer(
            r"\b(?:a|an|each|every|one|single)\s+(?:[a-z\-]+\s+){0,2}(model|study|method|approach|algorithm|system|"
            r"framework|equation|parameter|variable|metric|score|index|threshold|classifier|estimator|network|"
            r"pipeline|device|sensor|layer|module|rule|gate|criterion|constraint)(?:[^.;:!?]{0,42}?,\s+|\s+)"
            r"(which|that)\s+(are|were|have|affect|show|indicate|suggest|demonstrate|require|enable|reduce|increase|"
            r"improve|limit|cause|prevent|allow|produce|yield)\b", t):
            v = m.group(3)
            v3 = {"are": "is", "were": "was", "have": "has"}.get(v) or forms_of(v)[1]
            ctx.add("grammar_agreement", off + m.start(3), off + m.end(3), v3,
                    "Relative pronoun '%s' refers to singular '%s', so use '%s'." % (m.group(2), m.group(1), v3),
                    True, "rel_sg_verb")
        # verb forms
        for m in re.finditer(r"\b(" + MODALS + r"|does|do|did)(\s+not)?\s+([a-z]+)\b", t, re.I):
            aux, w = m.group(1).lower(), m.group(3)
            base = _VERB3.get(w)
            if base is None and aux not in ("do", "does"):
                base = _VERBPAST.get(w) if aux == "did" or aux in ("can", "could", "will", "would", "shall", "should", "may", "might", "must", "cannot") else None
            if base is None or base == w:
                continue
            ctx.add("grammar_verb_form", off + m.start(3), off + m.end(3), base,
                    "After '%s' use the base verb '%s'." % (m.group(1), base), rule="modal_base")
        for m in re.finditer(
            r"\bto\s+(achieves|provides|demonstrates|indicates|suggests|requires|enables|reduces|increases|improves|"
            r"performs|obtains|evaluates|compares|validates|estimates|generates|identifies|describes|explains|"
            r"determines|maintains|prevents|converges|outperforms|represents|exhibits|involves|consists|depends|"
            r"occurs|differs|exceeds)\b", t):
            base = _VERB3.get(m.group(1))
            if base:
                ctx.add("grammar_verb_form", off + m.start(1), off + m.end(1), base,
                        "After infinitive 'to', use the base verb '%s'." % base, True, "to_base")
        for m in re.finditer(r"\b(has|have|had|having)(\s+not)?\s+(" + "|".join(HAVE_IRREGULAR) + r")\b", t, re.I):
            pp = HAVE_IRREGULAR[m.group(3).lower()]
            ctx.add("grammar_verb_form", off + m.start(3), off + m.end(3), pp,
                    "Perfect tenses take the past participle ('%s %s')." % (m.group(1), pp), rule="perfect_pp")
        for m in re.finditer(r"\b(is|are|was|were|be|been)(\s+not)?\s+(wrote|broke|took|gave|chose|drew|drove|knew|saw|spoke|shook|forgot)\b", t, re.I):
            pp = HAVE_IRREGULAR[m.group(3).lower()]
            ctx.add("grammar_verb_form", off + m.start(3), off + m.end(3), pp,
                    "Passive voice takes the past participle ('%s %s')." % (m.group(1), pp), rule="passive_pp")
        # punctuation spacing
        for m in re.finditer(r"(?<=[A-Za-z\)])[ \t]+([,;:!?]|\.(?!\.))(?=[A-Za-z]{2})", t):
            ctx.add("punctuation", off + m.start(), off + m.end(), m.group(1) + " ",
                    "Remove space before '%s' and add one after it." % m.group(1), rule="space_around_punct")
        for m in re.finditer(r"(?<=[A-Za-z\)])[ \t]+([,;:!?]|\.(?!\.))(?=\s|$|" + TOK + r")", t):
            ctx.add("punctuation", off + m.start(), off + m.end(), m.group(1),
                    "No space before '%s'." % m.group(1), rule="space_before_punct")
        for m in re.finditer(r"(?<=[a-z])([,;])(?=[A-Za-z]{2})", t):
            ctx.add("punctuation", off + m.start(), off + m.end(), m.group(1) + " ",
                    "Add a space after '%s'." % m.group(1), rule="space_after_punct")
        for m in re.finditer(r"(?<=[a-z]{2})\.(?=[A-Z][a-z])", t):
            if _ABBREV_TAIL.search(t[:m.start()]):
                continue
            ctx.add("punctuation", off + m.start(), off + m.end(), ". ",
                    "Add a space after the full stop.", rule="space_after_stop")
        for m in re.finditer(r",\s*,|;\s*;|(?<![.\\])\.\.(?!\.)", t):
            ctx.add("punctuation", off + m.start(), off + m.end(), m.group(0)[0],
                    "Doubled punctuation.", rule="double_punct")
        # capitalisation after a full stop (inside what the segmenter kept as one sentence)
        for m in re.finditer(r"(?<=[a-z]{2})\.\s+([a-z])(?=[a-z]{2,})", t):
            before = t[:m.start()]
            pw = _prev_word(t, m.start())
            if _ABBREV_TAIL.search(before) or pw in ("etc", "approx", "resp", "cf", "viz", "al", "vs", "ca"):
                continue
            ctx.add("capitalization", off + m.start(1), off + m.end(1), m.group(1).upper(),
                    "A new sentence begins with a capital letter.", rule="cap_after_stop")
    _rule_sentence_grammar(ctx)


def _has_finite(words_lower):
    return any(w in FINITE_WORDS for w in words_lower)


def _rule_sentence_grammar(ctx):
    for s in ctx.sentences:
        t = s.text
        off = s.start
        lead = s.lead_raw or ""
        words = [w.lower() for w in prose_words(t)]
        listy = lead.startswith("\\item") or lead.startswith("\\caption") or "IEEEkeywords" in lead or \
            lead.startswith("\\begin{abstract") is False and lead.startswith("\\begin{") and "abstract" not in lead
        # fragments (high-precision subordinate-clause and example/list fragments)
        if ctx.on("fragment") and not listy and 3 <= len(words) <= 30 and t.rstrip().endswith("."):
            low = " ".join(words)
            sub = next((x for x in ("because", "although", "though", "whereas", "unless", "while", "since", "if",
                                    "when", "whenever", "which", "who", "whose", "where", "even though", "even if",
                                    "provided that") if low.startswith(x + " ")), None)
            if sub and "," not in t and ";" not in t:
                ctx.add("fragment", off, s.end, None,
                        "Starts with '%s' without a main clause; join it to the neighbouring sentence or add a main clause." % sub,
                        False, "subordinate_fragment")
            else:
                lead_frag = next((x for x in ("such as", "especially", "including", "for example", "for instance")
                                  if low.startswith(x + " ")), None)
                if lead_frag and not _has_finite(words) and not any(w.endswith("ed") for w in words[1:]):
                    ctx.add("fragment", off, s.end, None,
                            "Starts with '%s' without a finite verb; attach this example to the preceding sentence." % lead_frag,
                            False, "example_fragment")
        # comma splices (pronoun clause OR conjunctive adverb between two independent clauses)
        if ctx.on("comma_splice"):
            for m in re.finditer(r",\s+(?=(it|this|these|they|we|there|he|she)\s+(?:\w+ly\s+)?(\w+)\b)", t, re.I):
                verb = m.group(2).lower()
                if verb not in FINITE_WORDS:
                    continue
                seg_start = max(t.rfind(";", 0, m.start()), t.rfind(":", 0, m.start()), -1) + 1
                seg = t[seg_start:m.start()]
                seg_words = [w.lower() for w in prose_words(seg)]
                if len(seg_words) < 4 or not _has_finite(seg_words):
                    continue
                first = seg_words[0]
                if first in SUBORDINATORS or first in _PREPS or first in (
                        "however", "thus", "therefore", "hence", "moreover", "furthermore", "first", "second", "finally",
                        "here", "similarly", "consequently", "additionally", "specifically", "notably", "using", "given",
                        "following", "despite", "like", "unlike", "taken", "together", "overall", "instead", "rather"):
                    continue
                if re.search(r"\b(?:which|who|whom|whose|that|when|where|while|if|because|although|since|unless|as)\b", seg.split(",")[-1], re.I):
                    continue
                if re.search(r"\b(?:and|but|or|so|yet)\s*$", seg):
                    continue
                ctx.add("comma_splice", off + m.start(), off + m.start() + 1, ";",
                        "Comma splice: two independent clauses joined by a comma. Use a semicolon, a full stop or a conjunction.",
                        False, "comma_splice")
            for m in re.finditer(
                r",\s+(however|therefore|thus|hence|moreover|furthermore|consequently|nevertheless|nonetheless|instead|meanwhile|similarly|likewise|otherwise),\s+",
                t, re.I):
                left = t[:m.start()]
                right = t[m.end():]
                lw = [w.lower() for w in prose_words(left)]
                rw = [w.lower() for w in prose_words(right)]
                if len(lw) >= 4 and len(rw) >= 4 and _has_finite(lw) and _has_finite(rw):
                    if lw[0] not in SUBORDINATORS:
                        ctx.add("comma_splice", off + m.start(), off + m.start() + 1, ";",
                                "Comma splice before '%s': join two independent clauses with a semicolon ('; %s,') or a full stop." % (
                                    m.group(1), m.group(1)), True, "conj_adv_splice")
        # passive with explicit agent
        if ctx.on("passive_voice"):
            for m in re.finditer(r"\b(is|are|was|were|been|be|being)\s+(\w+ed|done|made|shown|given|taken|found|written|chosen|drawn|known|seen|built|held|led)\s+by(?=\s+(?!(?:means|using|default|hand|design|definition|construction|contrast|far|comparison|chance|itself|themselves)\b)[a-z])", t):
                ctx.add("passive_voice", off + m.start(), off + m.end(), None,
                        "Passive with an explicit agent; the active voice ('<agent> %s ...') is usually clearer." % m.group(2),
                        False, "passive_agent")
        # unclear This/These
        if ctx.on("dangling_this"):
            for m in re.finditer(r"(?:^|;\s+)(This|These|That|Those)\s+(?:(?:also|further|then|thus|therefore|in\s+turn|clearly|directly|again|alone|only|partly|largely|primarily|mainly|ultimately|in\s+part)\s+)?([a-z]+)\b", t):
                verb = m.group(2)
                det = m.group(1)
                if det == "That" and re.match(r"\s*is\s*,", t[m.end(2) - len(verb):][len(verb):]) is not None:
                    continue
                if verb in FINITE_WORDS or verb in ("means", "implies", "highlights", "underscores", "motivates", "creates",
                                                   "causes", "helps", "contrasts", "gives", "happens", "becomes"):
                    is_pl = det in ("These", "Those")
                    ex1, ex2 = ("results", "approaches") if is_pl else ("result", "approach")
                    hint_nouns = "results/findings/approaches/methods" if is_pl else "result/finding/approach/difference"
                    ctx.add("dangling_this", off + m.start(1), off + m.end(1), None,
                            "'%s' has no noun; name what it refers to (e.g. '%s %s', '%s %s')." % (
                                det, det, ex1, det, ex2), False, "bare_this",
                            hint="%s [%s] %s" % (det, hint_nouns, verb))
        # parallelism
        if ctx.on("parallelism"):
            low = t.lower()
            if re.search(r"\bnot\s+only\b", low) and not re.search(r"\bbut\b", low[low.find("not only"):]):
                i = low.find("not only")
                ctx.add("parallelism", off + i, off + i + 8, None,
                        "'not only' needs a matching 'but (also)'.", False, "not_only")
            mb = re.search(r"\bboth\b", low)
            if mb:
                ma = re.search(r"\s(as\s+well\s+as)\s", t[mb.end():], re.I)
                if ma and not re.search(r"\band\b", low[mb.end():mb.end() + ma.start()]):
                    st = off + mb.end() + ma.start(1)
                    ctx.add("parallelism", st, st + len(ma.group(1)), "and",
                            "Correlative pair: 'both ... and', not 'both ... as well as'.", True, "both_and")
            mn = re.search(r"\bneither\b", low)
            if mn and not re.search(r"\bnor\b", low[mn.end():]):
                mo = re.search(r"\sor\s", t[mn.end():])
                if mo:
                    st = off + mn.end() + mo.start() + 1
                    ctx.add("parallelism", st, st + 2, "nor", "Correlative pair: 'neither ... nor'.", True, "neither_nor")
            for m in re.finditer(r"((?:[^,;:()]{2,80},\s+){2,}(?:and|or)\s+[^,;:.()]{2,80})", t):
                items = re.split(r",\s+(?:(?:and|or)\s+)?|\s+(?:and|or)\s+(?=[^,]*$)", m.group(1))
                items = [i.strip() for i in items if i.strip()]
                if len(items) < 3:
                    continue
                kinds = []
                for k, it in enumerate(items):
                    ws = re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*", TOKEN_RE.sub(" ", it))
                    if not ws:
                        kinds.append("x")
                        continue
                    if k == 0:
                        tail_ws = [w.lower() for w in ws[-6:]]
                        if "to" in tail_ws[:-1]:
                            kinds.append("inf")
                        elif any(w.endswith("ing") and len(w) > 4 and w not in _NOT_GERUND for w in tail_ws[:2]):
                            kinds.append("ger")
                        else:
                            kinds.append("x")
                        continue
                    w0 = ws[0].lower()
                    if w0 == "to":
                        kinds.append("inf")
                    elif w0.endswith("ing") and len(w0) > 4 and w0 not in _NOT_GERUND:
                        kinds.append("ger")
                    elif w0 in ("the", "a", "an"):
                        kinds.append("det")
                    else:
                        kinds.append("x")
                kc = Counter(kinds)
                if (kc["ger"] and kc["inf"]) or (kc["ger"] >= 2 and kc["det"]) or (kc["inf"] >= 2 and kc["ger"]):
                    ctx.add("parallelism", off + m.start(), off + m.end(), None,
                            "Series mixes grammatical forms (%s); make every item the same form." % ", ".join(
                                {"ger": "-ing", "inf": "to + verb", "det": "noun phrase", "x": "other"}[k] for k in kinds),
                            False, "series_form")


def rule_tense(ctx):
    past = set("was were had did showed found observed performed used obtained achieved reduced increased "
               "improved yielded remained demonstrated indicated suggested revealed reported measured".split())
    pres = set("is are has does shows finds observes performs uses obtains achieves reduces increases "
               "improves yields remains demonstrates indicates suggests reveals reports measures".split())
    by_para = {}
    for s in ctx.sentences:
        by_para.setdefault(s.para, []).append(s)
    for para, ss in by_para.items():
        stats = []
        for s in ss:
            ws = [w.lower() for w in prose_words(s.text)]
            stats.append((sum(w in past for w in ws), sum(w in pres for w in ws)))
        tp = sum(a for a, _ in stats)
        tn = sum(b for _, b in stats)
        if tp + tn < 6:
            continue
        dom = "past" if tp >= 0.8 * (tp + tn) else "present" if tn >= 0.8 * (tp + tn) else None
        if not dom:
            continue
        for s, (a, b) in zip(ss, stats):
            if "@@" in s.text and re.search(TOK, s.text) and any(
                    ctx.doc.raw(int(x)).startswith("\\cite") for x in TOKEN_RE.findall(s.text)):
                continue
            minority, majority = (b, a) if dom == "past" else (a, b)
            if minority >= 2 and majority == 0:
                ctx.add("tense_consistency", s.start, s.end, None,
                        "This sentence is in the %s tense while its paragraph is mainly %s; check that the switch is intended." % (
                            "present" if dom == "past" else "past", dom), False, "tense_shift")


# --- 5.3 long sentences ------------------------------------------------------------

_SUBJ_START = set("the this these those we it its they their our each all both such no there one most many "
                  "several some a an his her either neither".split())


_CLAUSE_ADVERBS = set(
    "moreover furthermore additionally consequently therefore thus hence simultaneously subsequently "
    "meanwhile instead accordingly specifically overall".split()
)
_EXTRA_FINITE_VERBS = set(
    "facilitates facilitated integrates integrated computes computed enforces enforced produces produced "
    "reduces reduced increases increased enables enabled yields yielded demonstrates demonstrated requires required "
    "provides provided shows showed indicates indicated operates operated combines combined collects collected "
    "prevents prevented blocks blocked matches matched evaluates evaluated improves improved maintains maintained "
    "preserves preserved generates generated supports supported governs governed".split()
)
_PARTICIPIAL_TO_3SG = {
    "enabling": "enables", "allowing": "allows", "yielding": "yields", "producing": "produces",
    "ensuring": "ensures", "eliminating": "eliminates", "preventing": "prevents", "reducing": "reduces",
    "increasing": "increases", "improving": "improves", "preserving": "preserves", "maintaining": "maintains",
    "generating": "generates",
}


def _clause_follows(text):
    """True if text starts like an independent clause (subject + finite verb within 9 words)."""
    rest = re.sub(
        r"^(?:(?:moreover|furthermore|additionally|consequently|therefore|thus|hence|simultaneously|subsequently|meanwhile|instead|accordingly|specifically),?\s+)+",
        "",
        text.lstrip(),
        flags=re.I,
    )
    head = re.split(r"[,;:]", rest, 1)[0]
    ws = re.findall(TOK + r"|[A-Za-z]+", head)[:10]
    if len(ws) < 2:
        return False
    w0 = ws[0]
    w0l = w0.lower()
    is_plural_noun = len(w0l) >= 4 and w0l.endswith("s") and not w0l.endswith(("ss", "us", "is", "ous", "ness")) and w0l not in SUBORDINATORS
    if not (w0l in _SUBJ_START or w0.startswith("@@") or is_plural_noun or (w0[0].isupper() and w0l not in SUBORDINATORS)):
        return False
    lw = [w.lower() for w in ws[1:]]
    for w in lw:
        if w in ("who", "which", "that", "whose", "whom"):
            return False
        if w in FINITE_WORDS or w in _EXTRA_FINITE_VERBS:
            return True
    return False


SPLIT_PIVOTS = [
    # (regex on sentence text, builder(match) -> replacement, needs independent clause after, name)
    (re.compile(r";\s+(?:(however|therefore|thus|hence|consequently|moreover|instead|nevertheless|in\s+contrast),\s+)?(?=[a-z@])"),
     lambda m: ". " + (_cap(m.group(1)) + ", " if m.group(1) else ""), True, "semicolon"),
    (re.compile(r",\s+(however|therefore|thus|hence|moreover|furthermore|consequently|nevertheless|nonetheless|meanwhile|instead),\s+"),
     lambda m: ". " + _cap(m.group(1)) + ", ", True, "conjunctive_adverb"),
    (re.compile(r",\s+whereas\s+"), lambda m: ". In contrast, ", False, "whereas"),
    (re.compile(r",\s+although\s+"), lambda m: ". However, ", True, "although"),
    (re.compile(r",\s+while\s+"), lambda m: ". Meanwhile, ", True, "while"),
    (re.compile(r",\s+whereby\s+"), lambda m: ". Through this mechanism, ", True, "whereby"),
    (re.compile(r",\s+where\s+(?=(?:each|every|the|this|these|all|both)\s+[a-z]+\s+)"),
     lambda m: ". Here, ", True, "where_clause"),
    (re.compile(r",\s+which\s+(indicates|shows|confirms|suggests|demonstrates|implies|means|allows|enables|reduces|increases|improves|limits|reflects|ensures|prevents)\b"),
     lambda m: ". This result " + m.group(1), False, "which_clause"),
    (re.compile(r",\s+which\s+(explains)\b"),
     lambda m: ". This mechanism " + m.group(1), False, "which_clause"),
    (re.compile(r",\s+(?:thereby\s+|thus\s+)?(enabling|allowing|yielding|producing|ensuring|eliminating|preventing|reducing|increasing|improving|preserving|maintaining|generating)\s+"),
     lambda m: ". This step " + _PARTICIPIAL_TO_3SG[m.group(1).lower()] + " ", False, "participial_result"),
    (re.compile(r",\s+but\s+"), lambda m: ". However, ", True, "but"),
    (re.compile(r",\s+yet\s+"), lambda m: ". However, ", True, "yet"),
    (re.compile(r",\s+so\s+(?!that\b|as\b|far\b)"), lambda m: ". Therefore, ", True, "so"),
    (re.compile(r",\s+and\s+(?:(moreover|furthermore|additionally|consequently|therefore|thus|hence|simultaneously|subsequently),?\s+)?"),
     lambda m: ". " + (_cap(m.group(1)) + ", " if m.group(1) else ""), True, "and"),
    (re.compile(r",?\s+because\s+"), lambda m: ". This is because ", True, "because"),
]


def _split_candidates(t):
    cands = []
    for rx, build, need_clause, name in SPLIT_PIVOTS:
        for m in rx.finditer(t):
            after = t[m.end():]
            if need_clause and not _clause_follows(after):
                continue
            if name == "because":
                if len(prose_words(t[:m.start()])) < 14 or len(prose_words(after)) < 7:
                    continue
            if name == "participial_result":
                if len(prose_words(t[:m.start()])) < 13 or len(prose_words(after)) < 7:
                    continue
            if name == "and":
                # Skip list items: 'A, B, and C' (a comma-separated element right before).
                prev_seg = t[:m.start()].split(",")[-1]
                if len(prose_words(prev_seg)) < 5 and t[:m.start()].count(",") >= 1 and not m.group(1):
                    continue
            rep = build(m)
            # capitalise the first letter of the following clause when the pivot is a bare full stop
            fe = m.end()
            if rep == ". " and fe < len(t) and t[fe].isalpha():
                rep = ". " + t[fe].upper()
                fe += 1
            elif rep.endswith(", ") and fe < len(t) and t[fe].isupper() and not re.match(r"[A-Z][A-Z0-9]", t[fe:fe + 2]):
                rep = rep  # keep proper nouns as they are
            cands.append((m.start(), fe, rep, name))
    return cands


def rule_sentence_length(ctx, limit=MAX_SENTENCE_WORDS):
    for s in ctx.sentences:
        if s.words <= limit:
            continue
        t = s.text
        cands = sorted(_split_candidates(t))
        segs = [(0, len(t))]
        chosen = []
        for _ in range(4):
            changed = False
            new_segs = []
            for a, b in segs:
                n = len(prose_words(t[a:b]))
                if n <= limit:
                    new_segs.append((a, b))
                    continue
                best = None
                for cs, ce, rep, name in cands:
                    if not (a < cs and ce < b):
                        continue
                    left = len(prose_words(t[a:cs]))
                    right = len(prose_words(t[ce:b]))
                    if left < 8 or right < 8:
                        continue
                    score = abs(left - right)
                    if best is None or score < best[0]:
                        best = (score, cs, ce, rep, name)
                if best:
                    _, cs, ce, rep, name = best
                    chosen.append((cs, ce, rep, name))
                    new_segs.extend([(a, cs), (ce, b)])
                    changed = True
                else:
                    new_segs.append((a, b))
            segs = new_segs
            if not changed:
                break
        for cs, ce, rep, name in chosen:
            ctx.add("sentence_length", s.start + cs, s.start + ce, rep,
                    "Sentence has %d words (> %d); split at the '%s' clause boundary." % (s.words, limit, name),
                    True, "split_" + name)
        if any(len(prose_words(t[a:b])) > limit for a, b in segs):
            ctx.add("sentence_length", s.start, s.end, None,
                    "Sentence has %d words (> %d) and no safe clause boundary was found; split it by hand." % (s.words, limit),
                    False, "long_unsplittable")


_ING_TAIL_TO_3SG = {
    "promoting": "promotes", "improving": "improves", "reducing": "reduces",
    "enabling": "enables", "allowing": "allows", "increasing": "increases",
    "enhancing": "enhances", "ensuring": "ensures", "supporting": "supports",
    "preventing": "prevents", "yielding": "yields", "producing": "produces",
    "generating": "generates", "eliminating": "eliminates", "preserving": "preserves",
    "maintaining": "maintains", "lowering": "lowers", "raising": "raises",
    "cutting": "cuts", "accelerating": "accelerates", "strengthening": "strengthens",
    "simplifying": "simplifies", "clarifying": "clarifies", "mitigating": "mitigates",
    "minimizing": "minimizes", "minimising": "minimises", "maximizing": "maximizes",
    "maximising": "maximises", "facilitating": "enables", "fostering": "promotes",
    "bolstering": "strengthens", "streamlining": "simplifies", "delivering": "delivers",
    "providing": "provides", "offering": "offers", "creating": "creates",
    "leading": "leads", "resulting": "results", "contributing": "contributes",
}
_ING_TAIL_ALT = "|".join(sorted(_ING_TAIL_TO_3SG.keys(), key=len, reverse=True))
_PART_TAIL_THEREBY_RE = re.compile(
    r",\s+(thereby|thus)\s+(" + _ING_TAIL_ALT + r")\b(?:([^,.;]{1,75}?)\band\s+(" + _ING_TAIL_ALT + r")\b)?",
    re.I,
)
_PART_TAIL_ULT_RE = re.compile(
    r",\s+ultimately\s+(" + _ING_TAIL_ALT + r")\b(?:([^,.;]{1,75}?)\band\s+(" + _ING_TAIL_ALT + r")\b)?",
    re.I,
)
_PART_TAIL_OPP_RE = re.compile(
    r",\s+(offering|providing|delivering|creating)\s+((?:(?:substantial|significant|new|broad|direct|important|practical|promising)\s+)?opportunities\s+for)\b",
    re.I,
)


def rule_participial_tails(ctx):
    """Split bloated non-finite trailing participial tails on sentences >= 16 words into finite second sentences."""
    target_cat = "sentence_length" if ctx.on("sentence_length") else "nominalisation"
    for s in ctx.sentences:
        if s.words < 16:
            continue
        t = s.text
        matched = False
        for m in _PART_TAIL_THEREBY_RE.finditer(t):
            if len(prose_words(t[:m.start()])) < 7:
                continue
            v1 = _ING_TAIL_TO_3SG[m.group(2).lower()]
            mid = m.group(3) or ""
            v2_raw = m.group(4)
            if v2_raw:
                v2 = _ING_TAIL_TO_3SG[v2_raw.lower()]
                rep = ". In turn, this %s%sand %s" % (v1, mid, v2)
                fend = s.start + m.end()
            else:
                # Only replace `, thereby V-ing` when no unmapped second `-ing` immediately coordinates
                if re.search(r"\band\s+[a-z]{4,}ing\b", t[m.end():]):
                    continue
                rep = ". In turn, this %s" % v1
                fend = s.start + m.end(2)
            ctx.add(
                target_cat,
                s.start + m.start(),
                fend,
                rep,
                "Trailing non-finite participial tail (', %s %s…'); convert into a crisp finite sentence." % (m.group(1).lower(), m.group(2).lower()),
                True,
                "participial_tail_thereby",
            )
            matched = True
            break
        if matched:
            continue

        for m in _PART_TAIL_ULT_RE.finditer(t):
            if len(prose_words(t[:m.start()])) < 7:
                continue
            v1 = _ING_TAIL_TO_3SG[m.group(1).lower()]
            mid = m.group(2) or ""
            v2_raw = m.group(3)
            if v2_raw:
                v2 = _ING_TAIL_TO_3SG[v2_raw.lower()]
                rep = ". Ultimately, this %s%sand %s" % (v1, mid, v2)
                fend = s.start + m.end()
            else:
                if re.search(r"\band\s+[a-z]{4,}ing\b", t[m.end():]):
                    continue
                rep = ". Ultimately, this %s" % v1
                fend = s.start + m.end(1)
            ctx.add(
                target_cat,
                s.start + m.start(),
                fend,
                rep,
                "Trailing ', ultimately %s…' tail; convert into a finite concluding sentence." % m.group(1).lower(),
                True,
                "participial_tail_ultimately",
            )
            matched = True
            break
        if matched:
            continue

        for m in _PART_TAIL_OPP_RE.finditer(t):
            if len(prose_words(t[:m.start()])) < 7:
                continue
            v_fin = _ING_TAIL_TO_3SG[m.group(1).lower()]
            rep = ". This capability %s %s" % (v_fin, m.group(2))
            ctx.add(
                target_cat,
                s.start + m.start(),
                s.start + m.end(),
                rep,
                "Trailing participial tail (', %s … opportunities for'); convert into a finite sentence." % m.group(1).lower(),
                True,
                "participial_tail_opportunities",
            )
            break


# --- 5.4 connectives -----------------------------------------------------------------

def rule_connectives(ctx):
    by_para = {}
    for s in ctx.sentences:
        by_para.setdefault(s.para, []).append(s)

    orphan_rx = re.compile(
        r"^(Moreover|Furthermore|Additionally|In\s+addition|Also|Besides|Notably|Importantly|Interestingly|Crucially|Significantly|Remarkably),\s+([A-Za-z]|@@TPX)"
    )
    add_rx = re.compile(r"^(Moreover|Furthermore|Additionally|In\s+addition|Also|Besides),\s+([A-Za-z]|@@TPX)")
    sign_rx = re.compile(r"^(Notably|Importantly|Interestingly|Crucially|Significantly|Remarkably),\s+([A-Za-z]|@@TPX)")

    for _para_id, p_sents in sorted(by_para.items()):
        additive_count = 0
        for idx, s in enumerate(p_sents):
            if idx == 0:
                m0 = orphan_rx.match(s.text)
                if m0:
                    nxt = m0.group(2)
                    if nxt == "@@TPX":
                        ctx.add(
                            "connective_overuse",
                            s.start,
                            s.start + m0.start(2),
                            "",
                            "Orphaned paragraph-opening '%s,' has no prior sentence in this paragraph; start directly with the subject." % m0.group(1),
                            True,
                            "orphan_discourse_opener",
                        )
                    else:
                        ctx.add(
                            "connective_overuse",
                            s.start,
                            s.start + m0.end(),
                            nxt.upper(),
                            "Orphaned paragraph-opening '%s,' has no prior sentence in this paragraph; start directly with the subject." % m0.group(1),
                            True,
                            "orphan_discourse_opener",
                        )
                    continue

            ms = sign_rx.match(s.text)
            if ms:
                nxt = ms.group(2)
                if nxt == "@@TPX":
                    ctx.add("connective_overuse", s.start, s.start + ms.start(2), "",
                            "'%s,' is an empty signpost; state why the point matters directly." % ms.group(1), True, "signpost")
                else:
                    ctx.add("connective_overuse", s.start, s.start + ms.end(), nxt.upper(),
                            "'%s,' is an empty signpost; state why the point matters directly." % ms.group(1), True, "signpost")
                continue

            ma = add_rx.match(s.text)
            if ma:
                additive_count += 1
                if additive_count >= 2:
                    nxt = ma.group(2)
                    if nxt == "@@TPX":
                        ctx.add("connective_overuse", s.start, s.start + ma.start(2), "",
                                "Repeated additive connective in this paragraph; drop '%s,'." % ma.group(1), True, "additive_repeat")
                    else:
                        ctx.add("connective_overuse", s.start, s.start + ma.end(), nxt.upper(),
                                "Repeated additive connective in this paragraph; drop '%s,'." % ma.group(1), True, "additive_repeat")


# --- 5.5 acronyms ----------------------------------------------------------------------

ACR_RE = re.compile(r"(?<![A-Za-z0-9\-\+])([A-Z][A-Z0-9]*[A-Z][A-Z0-9]*)(s?)(?![A-Za-z0-9\-\+])")

BUILTIN_ACRONYMS = {
    "AI": "artificial intelligence",
    "ML": "machine learning",
    "DL": "deep learning",
    "NLP": "natural language processing",
    "CNN": "convolutional neural network",
    "RNN": "recurrent neural network",
    "LSTM": "long short-term memory",
    "SVM": "support vector machine",
    "SVR": "support vector regression",
    "PCA": "principal component analysis",
    "OLS": "ordinary least squares",
    "RBF": "radial basis function",
    "CFD": "computational fluid dynamics",
    "CAD": "computer-aided design",
    "FEM": "finite-element method",
    "RCT": "randomized controlled trial",
    "VAS": "visual analogue scale",
    "MRI": "magnetic resonance imaging",
    "CT": "computed tomography",
    "EEG": "electroencephalography",
    "ECG": "electrocardiography",
    "IMU": "inertial measurement unit",
    "FSR": "force-sensitive resistor",
    "NTC": "negative-temperature-coefficient",
    "AUC": "area under the curve",
    "ROC": "receiver operating characteristic",
    "CI": "confidence interval",
    "SD": "standard deviation",
    "IQR": "interquartile range",
    "BMI": "body mass index",
    "STL": "stereolithography",
    "SLS": "selective laser sintering",
    "SLA": "stereolithography apparatus",
    "FFF": "fused filament fabrication",
    "PETG": "polyethylene terephthalate glycol",
    "TPU": "thermoplastic polyurethane",
    "QUEST": "Quebec User Evaluation of Satisfaction with Assistive Technology",
    "DASH": "Disabilities of the Arm, Shoulder and Hand",
    "AAU": "Assam Agricultural University",
    "ADO": "Agricultural Development Officer",
    "AWD": "Alternate Wetting and Drying",
    "CSA": "Climate-Smart Agriculture",
    "CSC": "Common Service Centre",
    "DPDP": "Digital Personal Data Protection",
    "GKMS": "Gramin Krishi Mausam Sewa",
    "IMD": "India Meteorological Department",
    "INM": "Integrated Nutrient Management",
    "ISRO": "Indian Space Research Organisation",
    "JSONB": "Binary JavaScript Object Notation",
    "KVK": "Krishi Vigyan Kendra",
    "MMKSSY": "Mukhya Mantrir Krishi Sa-Sajuli Yojana",
    "NABARD": "National Bank for Agriculture and Rural Development",
    "NFC": "Unicode Normalization Form C",
    "PMKSY": "Pradhan Mantri Krishi Sinchayee Yojana",
    "PWA": "Progressive Web Application",
    "RAG": "Retrieval-Augmented Generation",
    "RBAC": "Role-Based Access Control",
    "SHC": "Soil Health Card",
    "SOC": "Soil Organic Carbon",
    "SRI": "System of Rice Intensification",
    "WRIS": "Water Resources Information System",
    "KTGF": "kinetic theory of granular flow",
    "RANS": "Reynolds-averaged Navier--Stokes",
    "VOF": "volume of fluid",
    "AUPRC": "area under the precision--recall curve",
    "AUROC": "area under the receiver operating characteristic curve",
}

GENE_OR_STD_IGNORE = set("HLA PTPN22 STAT4 TRAF1 TNF IL ISO IEEE IEC ASTM ANSI RFC ISBN ISSN DOI ICD PMC".split())


def _known_expansions():
    out = dict(BUILTIN_ACRONYMS)
    try:
        out.update({a: f for a, f, _ in _ae().FIRST_USE_ACRONYM_EXPANSIONS})
    except Exception:
        pass
    return out


_ACR_PAREN_DEF_RE = re.compile(r"\(\s*([A-Z][A-Z0-9\-]{1,10})\s*[),;]")
_ACR_INLINE_DEF_RE = re.compile(r"\b([A-Z][A-Z0-9\-]{1,10})\s*\(\s*[A-Za-z][a-z]")


def rule_acronyms(ctx):
    doc = ctx.doc
    tex_nc = re.sub(r"(?<!\\)%[^\n]*", lambda m: " " * len(m.group(0)), doc.tex)
    known = _known_expansions()
    first_def = {}
    for m_def in _ACR_PAREN_DEF_RE.finditer(tex_nc):
        tok = m_def.group(1)
        pos = m_def.start()
        if tok not in first_def or pos < first_def[tok]:
            first_def[tok] = pos
        if tok.endswith("s") and len(tok) >= 3:
            base = tok[:-1]
            if base not in first_def or pos < first_def[base]:
                first_def[base] = pos
    for m_def in _ACR_INLINE_DEF_RE.finditer(tex_nc):
        tok = m_def.group(1)
        pos = m_def.start()
        if tok not in first_def or pos < first_def[tok]:
            first_def[tok] = pos

    done = set()
    for s in ctx.sentences:
        for m in ACR_RE.finditer(s.text):
            acr = m.group(1)
            if acr in done or acr in ACRONYM_IGNORE or acr in GENE_OR_STD_IGNORE or len(acr) > 10:
                continue
            done.add(acr)
            fpos = s.start + m.start()
            opos = doc.to_orig(fpos)
            pre = s.text[:m.start()].rstrip()
            post = s.text[m.end():]
            if pre.endswith("(") or re.match(r"\s*\(\s*[A-Za-z][a-z]", post):
                continue  # this occurrence is itself the definition
            def_pos = first_def.get(acr)
            if def_pos is not None and def_pos <= opos:
                continue
            expansion = known.get(acr)
            later = ""
            if def_pos is not None:
                later = " It is defined later (line %d); move the definition to this first use." % doc.line_of(def_pos)
                if not expansion:
                    before = re.sub(r"\\[A-Za-z]+|[{}~]", " ", tex_nc[max(0, def_pos - 160):def_pos])
                    ws = re.findall(r"[A-Za-z][A-Za-z\-]*", before)
                    n = max(len(re.sub(r"[^A-Z]", "", acr)), 1)
                    if len(ws) >= n:
                        cand = ws[-n:]
                        if "".join(w[0] for w in cand).upper().startswith(acr[:1]):
                            expansion = " ".join(cand)
            is_curated = bool(acr in known and def_pos is None)
            repl = ("%s (%s%s)" % (expansion, acr, m.group(2))) if expansion else None
            ctx.add("acronym", fpos, s.start + m.end(), repl,
                    "Acronym '%s' is used before it is written out in full.%s" % (acr, later), is_curated, "acronym_first_use")


# --- 5.6 spelling consistency -------------------------------------------------------

def _sentence_initial(text, pos):
    return not prose_words(text[:pos])


def detect_spelling(doc, sentences, forced="auto"):
    ize = Counter()
    var = Counter()
    for s in sentences:
        t = s.text
        for rx, fam in ((IZE_RE, "ize"), (YSE_RE, "yse"), (OUR_RE, "our"), (PAIR_RE, "pair")):
            for m in rx.finditer(t):
                w = m.group(0)
                if w[0].isupper() and not _sentence_initial(t, m.start()):
                    continue
                if fam == "ize":
                    ize["z" if m.group(2).lower() == "iz" else "s"] += 1
                elif fam == "yse":
                    if m.group(3).lower() == "es":
                        continue
                    var["us" if m.group(2).lower() == "z" else "british"] += 1
                elif fam == "our":
                    var["british" if m.group(2).lower() == "ur" else "us"] += 1
                else:
                    var["british" if w.lower() in PAIR_BY_BR else "us"] += 1
    f = (forced or "auto").lower()
    if f in ("british", "uk", "en-gb"):
        return Spelling("s", "british"), ize, var, True
    if f in ("oxford",):
        return Spelling("z", "british"), ize, var, True
    if f in ("us", "american", "en-us"):
        return Spelling("z", "us"), ize, var, True
    z = "z" if ize["z"] > ize["s"] else "s" if ize["s"] > ize["z"] else None
    v = "us" if var["us"] > var["british"] else "british" if var["british"] > var["us"] else None
    if v is None:
        v = "british" if z == "s" else "us" if z == "z" else None
    sp = Spelling(z or "z", v or "us")
    sp.ize_decided = z is not None
    sp.variety_decided = v is not None
    sp.variety_tied = (var["us"] > 0 and var["british"] > 0 and var["us"] == var["british"])
    return sp, ize, var, False


def rule_spelling(ctx, forced):
    sp = ctx.spelling
    ize_ok = forced or getattr(sp, "ize_decided", False)
    var_ok = forced or getattr(sp, "variety_decided", False)
    var_tied = getattr(sp, "variety_tied", False) and not var_ok
    label = {"z": "-ize", "s": "-ise"}
    for s in ctx.sentences:
        t = s.text
        if ize_ok:
            for m in IZE_RE.finditer(t):
                w = m.group(0)
                if w[0].isupper() and not _sentence_initial(t, m.start()):
                    continue
                have = "z" if m.group(2).lower() == "iz" else "s"
                if have != sp.ize:
                    rep = m.group(1) + ("iz" if sp.ize == "z" else "is") + m.group(3)
                    ctx.add("spelling_consistency", s.start + m.start(), s.start + m.end(), _match_case(w, rep.lower()),
                            "The document mostly uses %s spellings." % label[sp.ize], True, "ize_ise")
        if not (var_ok or var_tied):
            continue
        for m in YSE_RE.finditer(t):
            w = m.group(0)
            if w[0].isupper() and not _sentence_initial(t, m.start()):
                continue
            have = "us" if m.group(2).lower() == "z" else "british"
            if have != sp.variety and not (have == "british" and m.group(3).lower() == "es"):
                rep = m.group(1) + ("z" if sp.variety == "us" else "s") + m.group(3)
                msg = ("Mixed British/US spelling in this document; choose one variety consistently." if var_tied
                       else "The document mostly uses %s spelling." % ("US" if sp.variety == "us" else "British"))
                ctx.add("spelling_consistency", s.start + m.start(), s.start + m.end(), _match_case(w, rep.lower()),
                        msg, not var_tied, "yse_yze")
        for m in OUR_RE.finditer(t):
            w = m.group(0)
            if w[0].isupper() and not _sentence_initial(t, m.start()):
                continue
            stem, mid, suf = m.group(1), m.group(2), m.group(3) or ""
            if stem.lower() in OUR_NO_AL and suf.lower() in ("al", "ally"):
                continue
            have = "british" if mid.lower() == "ur" else "us"
            if have != sp.variety:
                rep = stem + ("ur" if sp.variety == "british" else "r") + suf
                msg = ("Mixed British/US spelling in this document; choose one variety consistently." if var_tied
                       else "The document mostly uses %s spelling." % ("US" if sp.variety == "us" else "British"))
                ctx.add("spelling_consistency", s.start + m.start(), s.start + m.end(), _match_case(w, rep.lower()),
                        msg, not var_tied, "our_or")
        for m in PAIR_RE.finditer(t):
            w = m.group(0)
            lw = w.lower()
            if w[0].isupper() and not _sentence_initial(t, m.start()):
                continue
            if sp.variety == "us" and lw in PAIR_BY_BR:
                rep = PAIR_BY_BR[lw]
            elif sp.variety == "british" and lw in PAIR_BY_US:
                rep = PAIR_BY_US[lw]
            else:
                continue
            msg = ("Mixed British/US spelling in this document; choose one variety consistently." if var_tied
                   else "The document mostly uses %s spelling." % ("US" if sp.variety == "us" else "British"))
            ctx.add("spelling_consistency", s.start + m.start(), s.start + m.end(), _match_case(w, rep),
                    msg, not var_tied, "word_pair")


# --- 5.7 typography & ranges -----------------------------------------------------------

REF_NOUNS = r"(?:Figure|Figures|Fig\.|Figs\.|Table|Tables|Section|Sections|Sec\.|Chapter|Chapters|Eq\.|Eqs\.|Equation|Equations|Appendix|Algorithm|Theorem|Lemma|Corollary|Definition|Proposition|Step|Part|Listing|Supplementary\s+Table|Supplementary\s+Figure)"


def rule_typography(ctx):
    doc = ctx.doc
    for s in ctx.sentences:
        t = s.text
        for m in re.finditer(r"\b" + REF_NOUNS + r"([ \t]+|[ \t]*\n[ \t]*)(?=" + TOK + r")", t):
            raw = doc.token_raw_at(s.start + m.end()) or ""
            if re.match(r"\\(?:ref|eqref|pageref)\{", raw) or re.match(r"^\d", raw):
                ctx.add("typography", s.start + m.start(1), s.start + m.end(1), "~",
                        "Use a non-breaking space (~) so the reference number never starts a new line.", True, "ref_tie")
        for m in re.finditer(r'"([^"\n]{1,200})"', t):
            ctx.add("typography", s.start + m.start(), s.start + m.end(), "``" + m.group(1) + "''",
                    "LaTeX quotation marks are ``...''; straight quotes print as two closing marks.", True, "latex_quotes")


_STD_PREFIX = set("iso ieee iec astm din en ansi bs rfc isbn issn doi icd sars covid fig figure table eq "
                  "equation section chapter no model type version part grade stage class code standard "
                  "series layer step case run seed fold patient id sub ref".split())


def rule_dash_ranges(ctx):
    doc = ctx.doc
    fr = doc.frozen
    in_prose = set()
    for s in ctx.sentences:
        for m in TOKEN_RE.finditer(s.text):
            in_prose.add(s.start + m.start())
    for fs, fe, idx in doc.tok_spans:
        if fs not in in_prose:
            continue
        raw = doc.raw(idx)
        if not NUMRANGE_RE.match(raw):
            continue
        if fr[fs - 1:fs] in ("-", ".", "/") or fr[fe:fe + 1] in ("-", "/") or fr[fe:fe + 1].isdigit():
            continue
        parts = re.split(r"\s*-\s*", raw, maxsplit=1)
        try:
            lo, hi = float(parts[0].replace(",", "")), float(parts[1].replace(",", ""))
        except Exception:
            continue
        if lo >= hi:
            continue  # Standard/ID codes like ISO 10993-5 or dates like 2026-11 are not ascending ranges
        pw = _prev_word(fr[max(0, fs - 40):fs], len(fr[max(0, fs - 40):fs]))
        if pw in _STD_PREFIX:
            continue
        new = re.sub(r"\s*-\s*", "--", raw)
        if pw in ("between", "from"):
            ctx.add("dash_range", fs, fe, None,
                    "After '%s', write the range in words ('%s X and Y' / 'from X to Y') rather than with a dash." % (pw, pw),
                    False, "between_dash")
            continue
        sug = _sug("dash_range", fs, fe, new, "Numeric ranges take an en dash (--) in LaTeX.", True, "en_dash_range")
        sug["token_edit"] = True
        if ctx.on("dash_range"):
            ctx.out.append(sug)


# ==============================================================================
# 6. OPTIONAL BACKENDS: LanguageTool (local server) and Ollama clarity rewrites
# ==============================================================================

def _http_json(url, payload=None, timeout=2.0, form=False):
    if payload is None:
        req = urllib.request.Request(url)
    elif form:
        from urllib.parse import urlencode
        req = urllib.request.Request(url, data=urlencode(payload).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/x-www-form-urlencoded"})
    else:
        req = urllib.request.Request(url, data=json.dumps(payload).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _plainify(frozen_seg, doc):
    """Plain text for external checkers + index map plain->frozen (tokens: math/number -> 'X', others dropped)."""
    out, idx = [], []
    pos = 0
    for m in TOKEN_RE.finditer(frozen_seg):
        for i in range(pos, m.start()):
            out.append(frozen_seg[i])
            idx.append(i)
        raw = doc.raw(int(m.group(1)))
        if raw.startswith("$") or raw.startswith("\\(") or re.match(r"^[-+]?\d", raw):
            out.append("X")
            idx.append(-1)
        pos = m.end()
    for i in range(pos, len(frozen_seg)):
        out.append(frozen_seg[i])
        idx.append(i)
    return "".join(out), idx


def rule_languagetool(ctx, url, lang):
    if not url:
        return {"available": False}
    try:
        _http_json(url.rstrip("/") + "/v2/languages", timeout=1.0)
    except Exception:
        return {"available": False}
    n = 0
    for s in ctx.sentences:
        plain, idx = _plainify(s.text, ctx.doc)
        try:
            res = _http_json(url.rstrip("/") + "/v2/check", {"text": plain, "language": lang}, timeout=8.0, form=True)
        except Exception:
            continue
        for mt in res.get("matches", []):
            a, ln = mt.get("offset", 0), mt.get("length", 0)
            span = idx[a:a + ln]
            if not span or -1 in span or span[-1] - span[0] != ln - 1:
                continue
            reps = [r.get("value", "") for r in mt.get("replacements", [])[:1]]
            rep = reps[0] if reps else None
            if rep is not None and re.search(r"[\\{}$%&#^_]|\d", rep):
                rep = None
            ctx.add("languagetool", s.start + span[0], s.start + span[-1] + 1, rep,
                    mt.get("message", "LanguageTool"), False, "lt_" + (mt.get("rule", {}).get("id", "rule")))
            n += 1
    return {"available": True, "matches": n}


def ollama_status(ollama_url):
    try:
        tags = _http_json(ollama_url.rstrip("/") + "/api/tags", timeout=1.5)
        return True, [m.get("name") for m in tags.get("models", [])]
    except Exception:
        return False, []


def _llm_clarity_rewrite(frozen_para, ollama_url, model):
    prompt = (
        "You are a careful scientific copy-editor. Rewrite the paragraph below for clarity and concision: "
        "keep every claim, hedge, number and technical term; keep the author's voice; prefer active verbs; keep "
        "each sentence under 30 words; do not add information. Placeholders of the form @@TPX000000@@ stand for "
        "equations, citations, numbers or LaTeX commands: copy every placeholder exactly, in the same order, and "
        "do not add new ones. Output only the rewritten paragraph.\n\n" + frozen_para
    )
    data = _http_json(ollama_url.rstrip("/") + "/api/chat",
                      {"model": model, "stream": False, "options": {"temperature": 0.2},
                       "messages": [{"role": "user", "content": prompt}]}, timeout=60)
    cand = ((data.get("message") or {}).get("content") or "").strip()
    return cand or None


def rule_llm(ctx, ollama_url, model, max_paragraphs):
    info = {"requested": bool(model), "available": False, "model": model, "paragraphs_sent": 0,
            "accepted": 0, "rejected_shield": 0}
    if not model or "built-in" in model:
        return info
    ok, names = ollama_status(ollama_url)
    info["available"] = ok
    if not ok:
        info["note"] = "Ollama is not running; clarity rewrites skipped."
        return info
    flagged_paras = Counter()
    for sg in ctx.out:
        for s in ctx.sentences:
            if s.start <= sg["fstart"] < s.end:
                flagged_paras[s.para] += 1
                break
    by_para = {}
    for s in ctx.sentences:
        by_para.setdefault(s.para, []).append(s)
    order = sorted(by_para, key=lambda p: -flagged_paras.get(p, 0))
    for p in order:
        if info["paragraphs_sent"] >= max_paragraphs:
            break
        ss = by_para[p]
        if sum(s.words for s in ss) < 40 or not flagged_paras.get(p):
            continue
        a, b = ss[0].start, ss[-1].end
        para = ctx.doc.frozen[a:b]
        if "\n\n" in para:
            continue
        info["paragraphs_sent"] += 1
        try:
            cand = _llm_clarity_rewrite(para, ollama_url, model)
        except Exception as e:
            info["note"] = "Ollama error: %s" % e
            break
        if not cand:
            continue
        ok_tokens = TOKEN_RE.findall(cand) == TOKEN_RE.findall(para)
        no_new = not re.search(r"\d|[\\{}$]", TOKEN_RE.sub(" ", cand)) or bool(re.search(r"\d|[\\{}$]", TOKEN_RE.sub(" ", para)))
        ratio = len(cand) / max(1, len(para))
        if not ok_tokens or not no_new or not (0.5 <= ratio <= 1.3) or "@@TPX" in TOKEN_RE.sub("", cand):
            info["rejected_shield"] += 1
            continue
        if re.sub(r"\s+", " ", cand) == re.sub(r"\s+", " ", para):
            continue
        ctx.add("llm_clarity", a, b, cand, "Clarity rewrite proposed by local model '%s' (all placeholders verified)." % model,
                False, "ollama_clarity")
        info["accepted"] += 1
    return info


# ==============================================================================
# 7. ASSEMBLY: resolve, convert, apply, verify
# ==============================================================================

def readability(doc, sentences, limit=MAX_SENTENCE_WORDS):
    """FKGL, mean sentence length and share of sentences > limit words (prose words only)."""
    W = Y = 0
    S = 0
    long_n = 0
    for s in sentences:
        ws = prose_words(s.text)
        if len(ws) < 3:
            continue
        S += 1
        W += len(ws)
        Y += sum(_syllables(w) for w in ws)
        if len(ws) > limit:
            long_n += 1
    if not S or not W:
        return {"sentences": 0, "words": 0, "fkgl": 0.0, "mean_sentence_length": 0.0,
                "pct_sentences_over_34": 0.0, "long_sentence_count": 0}
    return {
        "sentences": S,
        "words": W,
        "fkgl": round(0.39 * W / S + 11.8 * Y / W - 15.59, 2),
        "mean_sentence_length": round(W / S, 2),
        "pct_sentences_over_34": round(100.0 * long_n / S, 2),
        "long_sentence_count": long_n,
    }


def _syllables(word):
    w = word.lower()
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    return max(1, len(re.findall(r"[aeiouy]{1,2}", w)))


def _resolve(doc, sugs):
    """Validates spans and drops lower-priority overlapping edits (flags never conflict)."""
    valid = []
    for sg in sugs:
        fs, fe = sg["fstart"], sg["fend"]
        if fs < 0 or fe > len(doc.frozen) or fe < fs:
            continue
        if doc.inside_token(fs) or doc.inside_token(fe):
            continue
        if sg["frepl"] is not None and not sg.get("token_edit"):
            if TOKEN_RE.findall(doc.frozen[fs:fe]) != TOKEN_RE.findall(sg["frepl"]):
                continue
            if "@@TPX" in TOKEN_RE.sub("", sg["frepl"]) or re.search(r"[\\{}$%]", TOKEN_RE.sub("", sg["frepl"])):
                continue
            if sg["frepl"] == doc.frozen[fs:fe]:
                continue
        valid.append(sg)
    edits = [s for s in valid if s["frepl"] is not None]
    flags = [s for s in valid if s["frepl"] is None]
    edits.sort(key=lambda s: (CATEGORY_PRIORITY.get(s["category"], 99), s["fstart"]))
    taken = []
    kept = []
    for sg in edits:
        fs, fe = sg["fstart"], sg["fend"]
        clash = False
        for a, b in taken:
            if fs < b and a < fe or (fs == fe and a < fs < b):
                clash = True
                break
            if fs == fe == a or (fs == a and fe == b):
                clash = True
                break
        if sg["category"] == "llm_clarity":
            kept.append(sg)  # paragraph alternative; never mixed into the safe batch
            continue
        if clash:
            continue
        taken.append((fs, fe))
        kept.append(sg)
    out = kept + flags
    out.sort(key=lambda s: (s["fstart"], CATEGORY_PRIORITY.get(s["category"], 99)))
    return out


def _utf16_index(text):
    if all(ord(c) < 0x10000 for c in text):
        return None
    acc = [0]
    for c in text:
        acc.append(acc[-1] + (2 if ord(c) >= 0x10000 else 1))
    return acc


def _finalise(doc, sugs):
    u16 = _utf16_index(doc.tex)
    out = []
    for n, sg in enumerate(sugs, 1):
        os_, oe = doc.to_orig(sg["fstart"]), doc.to_orig(sg["fend"])
        if sg.get("token_edit"):
            orig_txt = doc.tex[os_:oe]
            repl = sg["frepl"]
        else:
            orig_txt = doc.tex[os_:oe]
            repl = doc.unfreeze(sg["frepl"]) if sg["frepl"] is not None else None
        cat = sg["category"]
        info = CATEGORY_INFO.get(cat, (cat, "info", ""))
        out.append({
            "id": "S%04d" % n,
            "category": cat,
            "category_label": info[0],
            "severity": info[1],
            "rule": sg["rule"],
            "line": doc.line_of(os_),
            "start": os_,
            "end": oe,
            "js_start": u16[os_] if u16 else os_,
            "js_end": u16[oe] if u16 else oe,
            "original": orig_txt,
            "suggestion": repl,
            "reason": sg["reason"],
            "auto": bool(sg["auto"] and repl is not None),
            "hint": sg.get("hint"),
        })
    return out


def apply_suggestions(tex, suggestions, ids=None, only_auto=True):
    """Applies suggestions (python offsets) to tex; skips overlaps and stale spans."""
    chosen = []
    for sg in suggestions:
        if sg.get("suggestion") is None:
            continue
        if ids is not None and sg["id"] not in ids:
            continue
        if ids is None and only_auto and not sg.get("auto"):
            continue
        if tex[sg["start"]:sg["end"]] != sg["original"]:
            continue
        chosen.append(sg)
    chosen.sort(key=lambda s: (s["start"], s["end"]))
    out, last, applied = [], 0, []
    for sg in chosen:
        if sg["start"] < last:
            continue
        out.append(tex[last:sg["start"]])
        out.append(sg["suggestion"])
        last = sg["end"]
        applied.append(sg["id"])
    out.append(tex[last:])
    return "".join(out), applied


def _analyse(tex, cats, spelling, ollama_url, ollama_model, llm_max_paragraphs, lt_url, lt_lang):
    doc = ShieldedDoc(tex)
    if not doc.roundtrip_ok:
        return doc, [], None, {}, {"error": "shield round-trip failed"}
    sentences = segment(doc)
    sp, ize_c, var_c, forced = detect_spelling(doc, sentences, spelling)
    ctx = Ctx(doc, sentences, cats, sp)
    if ctx.on("filler"):
        rule_filler(ctx)
    if ctx.on("hedging"):
        rule_hedging(ctx)
    if ctx.on("nominalisation"):
        rule_nominalisation(ctx)
    if ctx.on("cliche"):
        rule_cliche(ctx)
    if any(ctx.on(c) for c in GRAMMAR_CATS + ("passive_voice", "dangling_this", "parallelism")):
        rule_grammar(ctx)
    if ctx.on("tense_consistency"):
        rule_tense(ctx)
    if ctx.on("sentence_length"):
        rule_sentence_length(ctx)
    if ctx.on("sentence_length") or ctx.on("nominalisation"):
        rule_participial_tails(ctx)
    if ctx.on("connective_overuse"):
        rule_connectives(ctx)
    if ctx.on("acronym"):
        rule_acronyms(ctx)
    if ctx.on("spelling_consistency"):
        rule_spelling(ctx, forced)
    if ctx.on("typography"):
        rule_typography(ctx)
    if ctx.on("dash_range"):
        rule_dash_ranges(ctx)
    extras = {"spelling": {"ize": sp.ize, "variety": sp.variety, "forced": forced,
                           "ize_counts": dict(ize_c), "variety_counts": dict(var_c)}}
    if ctx.on("languagetool"):
        extras["languagetool"] = rule_languagetool(ctx, lt_url, lt_lang)
    if ctx.on("llm_clarity"):
        extras["llm"] = rule_llm(ctx, ollama_url, ollama_model, llm_max_paragraphs)
    resolved = _resolve(doc, ctx.out)
    return doc, sentences, resolved, extras, None


def edit_prose(tex, mode="full_edit", ollama_url="http://127.0.0.1:11434", ollama_model="",
               spelling="auto", llm_max_paragraphs=6, languagetool_url="http://127.0.0.1:8081",
               languagetool_lang="en-US", accept_ids=None, compute_after=True, _pass_depth=0):
    """Analyses tex and returns suggestions, the safely edited text, a diff and integrity/readability reports."""
    cmode = canonical_mode(mode)
    cats = MODE_CATEGORIES[cmode]
    doc, sentences, resolved, extras, err = _analyse(tex, cats, spelling, ollama_url, ollama_model,
                                                     llm_max_paragraphs, languagetool_url, languagetool_lang)
    if err:
        return {"ok": False, "error": err["error"], "mode": cmode, "requested_mode": mode, "changed": False,
                "polished_tex": tex, "suggestions": [], "diff": "", "integrity": strict_integrity(tex, tex)}
    suggestions = _finalise(doc, resolved)

    edited, applied = apply_suggestions(tex, suggestions, ids=set(accept_ids) if accept_ids else None)
    integrity = strict_integrity(tex, edited)
    rejected = []
    if not integrity["ok"]:
        # isolate offending suggestions one by one, keep only verified ones
        good = []
        for sg in suggestions:
            if sg["id"] not in applied:
                continue
            single, _ = apply_suggestions(tex, [sg], ids={sg["id"]})
            if strict_integrity(tex, single)["ok"]:
                good.append(sg["id"])
            else:
                rejected.append(sg["id"])
        for sg in suggestions:
            if sg["id"] in rejected:
                sg["auto"] = False
                sg["suggestion"] = None
                sg["reason"] += " [withdrawn: failed the integrity check]"
        edited, applied = apply_suggestions(tex, suggestions, ids=set(good))
        integrity = strict_integrity(tex, edited)
        if not integrity["ok"]:
            edited, applied = tex, []
            integrity = strict_integrity(tex, tex)
    integrity["rejected_suggestions"] = rejected

    # Second fast deterministic convergence pass for overlapping structural + lexical rewrites
    # (e.g. 'Moreover, ' + 'the utilization of...', or 'enhancing overall' + ', thereby promoting...'),
    # strictly re-verified against the original `tex`.
    if accept_ids is None and _pass_depth == 0 and not ollama_model and edited != tex:
        pass2 = edit_prose(
            edited,
            mode=cmode,
            ollama_url="",
            ollama_model="",
            spelling=spelling,
            llm_max_paragraphs=0,
            languagetool_url="",
            languagetool_lang=languagetool_lang,
            accept_ids=None,
            compute_after=False,
            _pass_depth=1,
        )
        if pass2.get("changed"):
            cand2 = pass2.get("polished_tex", edited)
            chk2 = strict_integrity(tex, cand2)
            if chk2["ok"]:
                edited = cand2
                chk2["rejected_suggestions"] = rejected + (pass2.get("integrity", {}).get("rejected_suggestions") or [])
                integrity = chk2
                for p2_id in (pass2.get("applied_ids") or []):
                    applied.append("P2_" + p2_id)

    by_cat = Counter(s["category"] for s in suggestions)
    auto_cat = Counter(s["category"] for s in suggestions if s["id"] in applied)
    before = readability(doc, sentences)
    if compute_after and edited != tex:
        d2 = ShieldedDoc(edited)
        after = readability(d2, segment(d2))
    else:
        after = dict(before)
    diff_lines = list(difflib.unified_diff(tex.splitlines(), edited.splitlines(), fromfile="original.tex",
                                           tofile="edited.tex", lineterm="", n=2))
    return {
        "ok": True,
        "engine": ENGINE_VERSION,
        "mode": cmode,
        "mode_label": MODE_LABELS[cmode],
        "requested_mode": mode,
        "changed": edited != tex,
        "changed_lines": sum(1 for l in diff_lines if l.startswith("+") and not l.startswith("+++")),
        "polished_tex": edited,
        "applied_ids": applied,
        "suggestions": suggestions,
        "suggestion_count": len(suggestions),
        "auto_applicable_count": sum(1 for s in suggestions if s["auto"]),
        "counts_by_category": dict(sorted(by_cat.items())),
        "applied_by_category": dict(sorted(auto_cat.items())),
        "diff": "\n".join(diff_lines),
        "integrity": integrity,
        "readability": {"before": before, "after": after},
        "spelling": extras.get("spelling"),
        "llm": extras.get("llm", {"requested": False}),
        "languagetool": extras.get("languagetool", {"available": False}),
        "categories": {k: {"label": v[0], "severity": v[1], "description": v[2]} for k, v in CATEGORY_INFO.items()
                       if k in cats},
    }


def polish_compat(tex, mode="full_edit", ollama_url="http://127.0.0.1:11434", ollama_model="", **kw):
    """Result of edit_prose plus the legacy keys older callers read (before/after summaries)."""
    res = edit_prose(tex, mode=mode, ollama_url=ollama_url, ollama_model=ollama_model, **kw)
    rb = res.get("readability", {}).get("before", {})
    ra = res.get("readability", {}).get("after", {})
    open_after = res.get("suggestion_count", 0) - len(res.get("applied_ids", []))
    res["before"] = dict(rb, suggestion_count=res.get("suggestion_count", 0),
                         flagged_count=res.get("suggestion_count", 0))
    res["after"] = dict(ra, suggestion_count=open_after, flagged_count=open_after)
    return res


# ==============================================================================
# 8. CLI (dry run only; never writes the input file)
# ==============================================================================

def _main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="TeXPad scholarly editor (dry run)")
    ap.add_argument("files", nargs="+")
    ap.add_argument("--mode", default="full_edit")
    ap.add_argument("--spelling", default="auto")
    ap.add_argument("--show", type=int, default=0, help="print the first N suggestions")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    for fp in a.files:
        with open(fp, "r", encoding="utf-8", errors="replace") as fh:
            tex = fh.read()
        res = edit_prose(tex, mode=a.mode, spelling=a.spelling)
        if a.json:
            print(json.dumps({k: v for k, v in res.items() if k not in ("polished_tex", "diff")}, indent=1))
            continue
        print("==", fp)
        print("mode:", res["mode"], "| suggestions:", res["suggestion_count"], "| safe auto edits applied:",
              len(res["applied_ids"]), "| integrity ok:", res["integrity"]["ok"],
              "| protected tokens:", res["integrity"]["protected_tokens_total"])
        print("by category:", res["counts_by_category"])
        print("readability before:", res["readability"]["before"])
        print("readability after: ", res["readability"]["after"])
        for sg in res["suggestions"][:a.show]:
            print("  L%-4d %-20s %r -> %r | %s" % (sg["line"], sg["category"], sg["original"][:70],
                                                 (sg["suggestion"] or "")[:70], sg["reason"][:90]))


if __name__ == "__main__":
    import sys
    _main(sys.argv[1:])
