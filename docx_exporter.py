#!/usr/bin/env python3
r"""
TeXPad v4.0 World-Class LaTeX -> Editable Microsoft Word (.docx) Exporter.

Publication-grade hybrid architecture combining Pandoc 3.x Native Word OMML Equations (<m:oMath>)
with exact Royal Academic / IIT Guwahati / IEEE python-docx formatting:
  1. Native Editable Word Equations (OMML <m:oMath>): batch-compiles ALL display & inline LaTeX
     math in a single fast Pandoc pass -> real stacked fractions, radicals, integrals, matrices,
     and Greek/sub/superscripts clickable in Word's Equation Editor (with clean Unicode fallback).
  2. Real Word Heading Styles (Heading 1/2/3 with outlineLvl): enables Word Navigation Pane & TOC.
  3. 14.0 pt Times New Roman body (2.0x double spacing), >= 12.0 pt strict minimum floor.
  4. Smart Palette Respect: Royal Academic Palette (#1B365D Navy, #183153 Deep Sapphire Ink,
     #8A2438 Crimson, #0D7468 Teal; strictly zero #000000) by default, OR authentic black-on-white
     when the LaTeX manuscript explicitly defines pure-black theme (e.g., Rahul Dev MTP).
  5. Balanced-Brace Table Parser (tabular / tabularx / longtable / bare tabular): strips nested
     column specs like {|p{0.165\textwidth}|L{0.52\textwidth}|} cleanly (ZERO leaked specs!),
     merges \multicolumn cells natively, handles \multirow, repeats headers, cantSplit rows,
     and draws clean 4-sided All-Borders grid lines.
  6. Aspect-Ratio-Safe Un-Squeezed Figures + Below-Figure Explanations: fits every PNG/PDF figure
     inside (max_w=6.35", max_h=6.80") at 260 DPI so tall diagrams never clip off-page, and
     preserves standalone below-figure explanations right under every caption.
  7. Recursive Balanced-Token Stack Rich Emitter: arbitrary nested bold/italic/sup/sub/inline OMML
     with ZERO leaked sentinel tokens, ZERO raw LaTeX commands ('roman', duplicate titles, etc.).
  8. Full Cross-Reference & Citation Resolver: handles figure*/table*/longtable/equation/align,
     \cref/\Cref/\autoref/\eqref/\ref, .bbl + .bib + inline thebibliography, and siunitx (\SI/\qty/\num).
"""

import copy
import glob
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

import fitz
from PIL import Image
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import nsdecls, qn

# ----------------------------------------------------------------------------
# Palettes (Royal Academic default vs Explicit Pure-Black student report mode)
# ----------------------------------------------------------------------------
ROYAL_PALETTE = {
    "navy": RGBColor(27, 54, 93),
    "crimson": RGBColor(138, 36, 56),
    "ink": RGBColor(24, 49, 83),
    "teal": RGBColor(13, 116, 104),
    "white": RGBColor(255, 255, 255),
    "hex_navy": "1B365D",
    "hex_crimson": "8A2438",
    "hex_ink": "183153",
    "hex_soft": "F4F7FC",
    "hex_card": "F5F8FE",
    "hex_white": "FFFFFF",
    "hdr_fill": "1B365D",
    "hdr_text": RGBColor(255, 255, 255),
    "zero_black": True,
}

BLACK_PALETTE = {
    "navy": RGBColor(0, 0, 0),
    "crimson": RGBColor(0, 0, 0),
    "ink": RGBColor(0, 0, 0),
    "teal": RGBColor(0, 0, 0),
    "white": RGBColor(255, 255, 255),
    "hex_navy": "000000",
    "hex_crimson": "000000",
    "hex_ink": "000000",
    "hex_soft": "FFFFFF",
    "hex_card": "FFFFFF",
    "hex_white": "FFFFFF",
    "hdr_fill": "F2F2F2",
    "hdr_text": RGBColor(0, 0, 0),
    "zero_black": False,
}

GREEK_AND_OPS = [
    (r"\\Delta\s+(?=[A-Za-z])", "Δ"),
    (r"\\Phi(?![A-Za-z])", "Φ"), (r"\\Psi(?![A-Za-z])", "Ψ"), (r"\\Delta(?![A-Za-z])", "Δ"), (r"\\Sigma(?![A-Za-z])", "Σ"),
    (r"\\Omega(?![A-Za-z])", "Ω"), (r"\\Theta(?![A-Za-z])", "Θ"), (r"\\Lambda(?![A-Za-z])", "Λ"), (r"\\Gamma(?![A-Za-z])", "Γ"),
    (r"\\alpha(?![A-Za-z])", "α"), (r"\\beta(?![A-Za-z])", "β"), (r"\\gamma(?![A-Za-z])", "γ"), (r"\\delta(?![A-Za-z])", "δ"),
    (r"\\varepsilon(?![A-Za-z])", "ε"), (r"\\epsilon(?![A-Za-z])", "ϵ"), (r"\\zeta(?![A-Za-z])", "ζ"), (r"\\eta(?![A-Za-z])", "η"),
    (r"\\theta(?![A-Za-z])", "θ"), (r"\\vartheta(?![A-Za-z])", "ϑ"), (r"\\kappa(?![A-Za-z])", "κ"), (r"\\lambda(?![A-Za-z])", "λ"),
    (r"\\mu(?![A-Za-z])", "μ"), (r"\\nu(?![A-Za-z])", "ν"), (r"\\xi(?![A-Za-z])", "ξ"), (r"\\pi(?![A-Za-z])", "π"),
    (r"\\rho(?![A-Za-z])", "ρ"), (r"\\varrho(?![A-Za-z])", "ϱ"), (r"\\sigma(?![A-Za-z])", "σ"), (r"\\tau(?![A-Za-z])", "τ"),
    (r"\\phi(?![A-Za-z])", "φ"), (r"\\varphi(?![A-Za-z])", "φ"), (r"\\chi(?![A-Za-z])", "χ"), (r"\\psi(?![A-Za-z])", "ψ"),
    (r"\\omega(?![A-Za-z])", "ω"), (r"\\ell(?![A-Za-z])", "ℓ"), (r"\\infty(?![A-Za-z])", "∞"), (r"\\partial(?![A-Za-z])", "∂"),
    (r"\\nabla(?![A-Za-z])", "∇"), (r"\\emptyset(?![A-Za-z])|\\varnothing(?![A-Za-z])", "∅"),
    (r"\\mathbb\{R\}", "ℝ"), (r"\\mathbb\{Z\}", "ℤ"), (r"\\mathbb\{N\}", "ℕ"),
    (r"\\mathbb\{E\}", "𝔼"), (r"\\mathbb\{P\}", "ℙ"), (r"\\mathbb\{I\}", "𝕀"),
    (r"\\prod(?![A-Za-z])", "∏"), (r"\\sum(?![A-Za-z])", "∑"), (r"\\int(?![A-Za-z])", "∫"),
    (r"\\bigwedge(?![A-Za-z])", "⋀"), (r"\\bigvee(?![A-Za-z])", "⋁"), (r"\\sqcup(?![A-Za-z])", "⊔"),
    (r"\\cup(?![A-Za-z])", "∪"), (r"\\cap(?![A-Za-z])", "∩"), (r"\\(?:setminus|backslash)(?![A-Za-z])", "∖"),
    (r"\\subseteq(?![A-Za-z])", "⊆"), (r"\\subset(?![A-Za-z])", "⊂"), (r"\\supseteq(?![A-Za-z])", "⊇"),
    (r"\\in(?![A-Za-z])", "∈"), (r"\\notin(?![A-Za-z])", "∉"), (r"\\forall(?![A-Za-z])", "∀"), (r"\\exists(?![A-Za-z])", "∃"),
    (r"\\ge(?![A-Za-z])|\\geq(?![A-Za-z])", "≥"), (r"\\le(?![A-Za-z])|\\leq(?![A-Za-z])", "≤"), (r"\\ne(?![A-Za-z])|\\neq(?![A-Za-z])", "≠"),
    (r"\\approx(?![A-Za-z])", "≈"), (r"\\sim(?![A-Za-z])", "∼"), (r"\\equiv(?![A-Za-z])", "≡"), (r"\\triangleq(?![A-Za-z])", "≜"),
    (r"\\propto(?![A-Za-z])", "∝"), (r"\\pm(?![A-Za-z])", "±"), (r"\\mp(?![A-Za-z])", "∓"), (r"\\times(?![A-Za-z])", "×"),
    (r"\\cdot(?![A-Za-z])", "·"), (r"\\mapsto(?![A-Za-z])", "↦"), (r"\\rightarrow(?![A-Za-z])|\\to(?![A-Za-z])", "→"),
    (r"\\leftarrow(?![A-Za-z])", "←"), (r"\\Rightarrow(?![A-Za-z])", "⇒"), (r"\\Leftrightarrow(?![A-Za-z])|\\iff(?![A-Za-z])", "⇔"),
    (r"\\perp\s*\\!*\\perp", "⊥⊥"), (r"\\perp(?![A-Za-z])", "⊥"), (r"\\top(?![A-Za-z])", "⊤"),
    (r"\\mid(?![A-Za-z])", " | "), (r"\\dots(?![A-Za-z])|\\ldots(?![A-Za-z])|\\cdots(?![A-Za-z])", "…"),
    (r"\\dagger(?![A-Za-z])", "†"), (r"\\ddagger(?![A-Za-z])", "‡"), (r"\\star(?![A-Za-z])", "*"),
    (r"\\AA(?![A-Za-z])", "Å"), (r"\\circ(?![A-Za-z])|\\degree(?![A-Za-z])|\\textdegree(?![A-Za-z])", "°"),
    # Standard math functions — NEVER strip these!
    (r"\\(ln|log|exp|sin|cos|tan|cot|sec|csc|sinh|cosh|tanh|max|min|sup|inf|arg|lim|det|Pr|var|cov|sd|clip|sign|Re|Im)(?![A-Za-z])", r"\1"),
]

SI_UNIT_MAP = [
    (r"\\micro\b", "μ"), (r"\\milli\b", "m"), (r"\\centi\b", "c"), (r"\\kilo\b", "k"),
    (r"\\mega\b", "M"), (r"\\giga\b", "G"), (r"\\nano\b", "n"),
    (r"\\meter\b|\\metre\b", "m"), (r"\\gram\b", "g"), (r"\\second\b", "s"),
    (r"\\pascal\b", "Pa"), (r"\\kelvin\b", "K"), (r"\\celsius\b", "°C"),
    (r"\\hertz\b", "Hz"), (r"\\newton\b", "N"), (r"\\watt\b", "W"), (r"\\joule\b", "J"),
    (r"\\percent\b", "%"), (r"\\per\b", "/"), (r"\\squared\b", "²"), (r"\\cubed\b", "³"),
    (r"\\tothe\{([^}]+)\}", r"^{\1}"),
]

_M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
_W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"

# Private-use sentinels that survive brace/math stripping and restore to literal characters at the very end.
_PU_LBRACE, _PU_RBRACE, _PU_BSLASH, _PU_DOLLAR = "\ue000", "\ue001", "\ue002", "\ue003"

_HRULE_STRIP_RE = re.compile(
    r"\\(?:hrule|vrule)(?:\s+(?:height|width|depth)\s+(?:[0-9.]+\s*(?:pt|mm|cm|in|em|ex|bp|pc|dd|sp)|\\[A-Za-z]+))+"
    r"|\\(?:hrule|vrule|hrulefill)\b"
)

_UPRIGHT_MATH_OPS_RE = re.compile(
    r"(?<![\\{A-Za-z])(clip|sd|var|cov|RMSE|MAE|MSE|AUROC|AUPRC|ECE|nDCG|IQR|MAD|SNR|sim)"
    r"(\s*(?:\\!)?\s*(?:\\(?:left|bigl|Bigl|biggl|big|Big)\b\s*)?\()"
)


def normalize_degree_notation(s: str, for_omml: bool = False) -> str:
    """Convert ^\\circ, ^{\\circ}, ^\\degree, ^{\\degree}, ^{\\textdegree}, ^° -> ° BEFORE any superscript/math fallback
    so 220^\\circ ALWAYS renders as 220° (NEVER 220^°!) and 0.1^\\circ\\mathrm{C} renders as 0.1 °C."""
    if not s or ("circ" not in s and "degree" not in s and "°" not in s):
        return s
    deg_tok = r"\^\s*(?:\{\s*(?:\\(?:circ|degree|textdegree)\b|°)\s*\}|\\(?:circ|degree|textdegree)(?![A-Za-z])|°)"
    c_tok = r"(?:\\(?:mathrm|text|textrm|mbox)\s*\{\s*C\s*\}|(?<![A-Za-z\\])C(?![A-Za-z]))"
    if for_omml:
        s = re.sub(r"(\d)\s*(?:\\[,;!]|\~)?\s*" + deg_tok + r"\s*" + c_tok, r"\1\\,\\text{°C}", s)
        s = re.sub(deg_tok + r"\s*" + c_tok, r"\\text{°C}", s)
        s = re.sub(deg_tok, r"\\text{°}", s)
    else:
        s = re.sub(r"(\d)\s*(?:\\[,;!]|\~|\u00a0)?\s*" + deg_tok + r"\s*" + c_tok, r"\1 °C", s)
        s = re.sub(deg_tok + r"\s*" + c_tok, "°C", s)
        s = re.sub(deg_tok, "°", s)
    return s


def _promote_upright_math_ops(expr: str) -> str:
    """Wrap bare multi-letter operators (clip, sd, RMSE, nDCG, sim, ...) in \\operatorname{...} outside \\text/\\mathrm."""
    skip_pat = re.compile(r"\\(?:text|textrm|textbf|textit|mathrm|operatorname|mathcal|mathbb|mbox)\s*\{")
    out, pos = [], 0
    while pos < len(expr):
        m = skip_pat.search(expr, pos)
        if not m:
            out.append(_UPRIGHT_MATH_OPS_RE.sub(r"\\operatorname{\1}\2", expr[pos:]))
            break
        out.append(_UPRIGHT_MATH_OPS_RE.sub(r"\\operatorname{\1}\2", expr[pos : m.start()]))
        b = expr.find("{", m.start())
        if b == -1:
            out.append(expr[m.start():])
            break
        _, end_b = extract_balanced(expr, b)
        out.append(expr[m.start():end_b])
        pos = end_b
    return "".join(out)


# ----------------------------------------------------------------------------
# Balanced-Brace & LaTeX Preprocessor Utilities
# ----------------------------------------------------------------------------
def extract_balanced(s: str, brace_pos: int, open_ch="{", close_ch="}") -> tuple:
    if brace_pos >= len(s) or s[brace_pos] != open_ch:
        return "", brace_pos
    depth = 0
    i = brace_pos
    while i < len(s):
        if s[i] == "\\" and i + 1 < len(s):
            i += 2
            continue
        if s[i] == open_ch:
            depth += 1
        elif s[i] == close_ch:
            depth -= 1
            if depth == 0:
                return s[brace_pos + 1 : i], i + 1
        i += 1
    return s[brace_pos + 1 :], len(s)


def unwrap_makecells(s: str) -> str:
    """Unwrap \\makecell[opt]{a \\\\ b} and \\shortstack[opt]{a \\\\ b} into single-line 'a b' so internal \\\\ never splits table rows."""
    if "makecell" not in s and "shortstack" not in s:
        return s
    pat = re.compile(r"\\(?:makecell|shortstack)\*?(?![A-Za-z])")
    for _ in range(200):
        m = pat.search(s)
        if not m:
            break
        pos = m.end()
        while pos < len(s) and s[pos].isspace():
            pos += 1
        if pos < len(s) and s[pos] == "[":
            _, pos = extract_balanced(s, pos, "[", "]")
            while pos < len(s) and s[pos].isspace():
                pos += 1
        if pos < len(s) and s[pos] == "{":
            inner, end_p = extract_balanced(s, pos, "{", "}")
            flat = re.sub(r"\\\\\*?(?:\s*\[[^\]]*\])?", " ", inner)
            s = s[: m.start()] + flat + s[end_p:]
        else:
            s = s[: m.start()] + s[pos:]
    return s


def find_cmd_arg(s: str, cmd_regex: str) -> str:
    m = re.search(cmd_regex, s)
    if not m:
        return ""
    pos = m.end()
    while pos < len(s) and s[pos].isspace():
        pos += 1
    if pos < len(s) and s[pos] == "[":
        _, pos = extract_balanced(s, pos, "[", "]")
        while pos < len(s) and s[pos].isspace():
            pos += 1
    if pos < len(s) and s[pos] == "{":
        content, _ = extract_balanced(s, pos, "{", "}")
        return content
    return ""


def strip_cmd_with_args(s: str, cmd_name: str, n_args: int = 1, opt_arg: bool = True) -> str:
    """Remove \\cmd[opt]{arg1}...{argN} cleanly using balanced braces (never leaks args!)."""
    out, i = [], 0
    pat = re.compile(r"\\" + re.escape(cmd_name) + r"\*?(?![A-Za-z])")
    while True:
        m = pat.search(s, i)
        if not m:
            out.append(s[i:])
            break
        out.append(s[i : m.start()])
        if out and re.search(r"\\[A-Za-z]+$", out[-1][-40:]):
            out.append(" ")  # keep a preceding control word (e.g. \\bfseries) from fusing with the following text
        pos = m.end()
        if opt_arg:
            while pos < len(s) and s[pos].isspace():
                pos += 1
            if pos < len(s) and s[pos] == "[":
                _, pos = extract_balanced(s, pos, "[", "]")
        for _ in range(n_args):
            while pos < len(s) and s[pos].isspace():
                pos += 1
            if pos < len(s) and s[pos] == "{":
                _, pos = extract_balanced(s, pos, "{", "}")
            else:
                break
        i = pos
    return "".join(out)


def replace_2arg_macro(s: str, cmd: str, fmt_fn) -> str:
    out, i = [], 0
    pat = re.compile(r"\\" + re.escape(cmd) + r"\s*\{")
    while True:
        m = pat.search(s, i)
        if not m:
            out.append(s[i:])
            break
        out.append(s[i : m.start()])
        b1 = s.find("{", m.start())
        a1, p1 = extract_balanced(s, b1)
        while p1 < len(s) and s[p1].isspace():
            p1 += 1
        if p1 < len(s) and s[p1] == "{":
            a2, p2 = extract_balanced(s, p1)
            out.append(fmt_fn(a1, a2))
            i = p2
        else:
            out.append(a1)
            i = p1
    return "".join(out)


def unwrap_1arg_cmd(s: str, cmd_names: tuple, wrap_fn=lambda x: x) -> str:
    pat = re.compile(r"\\(?:" + "|".join(cmd_names) + r")\s*\{")
    for _ in range(500):
        m = pat.search(s)
        if not m:
            break
        b = s.find("{", m.start())
        inner, end_p = extract_balanced(s, b)
        s = s[: m.start()] + wrap_fn(inner) + s[end_p:]
    return s


def expand_siunitx(s: str) -> str:
    def _fmt_unit(u):
        for pat, rep in SI_UNIT_MAP:
            u = re.sub(pat, rep, u)
        u = u.replace(".", "·").replace(" ", "")
        return u

    def _fmt_num(v: str) -> str:
        vs = v.strip()
        m_e = re.match(r"^(-?\d+(?:\.\d+)?)e([+-]?\d+)$", vs, flags=re.I)
        if m_e:
            exp_s = m_e.group(2).lstrip("+")
            return f"{m_e.group(1)}×10^{{{exp_s}}}"
        return v

    s = replace_2arg_macro(s, "SI", lambda val, u: f"{_fmt_num(val)} {_fmt_unit(u)}")
    s = replace_2arg_macro(s, "qty", lambda val, u: f"{_fmt_num(val)} {_fmt_unit(u)}")
    s = unwrap_1arg_cmd(s, ("num",), _fmt_num)
    s = unwrap_1arg_cmd(s, ("si", "unit"), _fmt_unit)
    return s


# ----------------------------------------------------------------------------
# Batch LaTeX -> Native Editable Microsoft Word Equations (OMML via Pandoc 3.x)
# ----------------------------------------------------------------------------
def find_pandoc() -> str:
    for cand in (shutil.which("pandoc"), "/usr/local/bin/pandoc", "/opt/homebrew/bin/pandoc"):
        if cand and os.path.isfile(cand):
            return cand
    return ""


def _tint_omml_element(el, hex_color: str, size_half_pt: str = "28", bold: bool = False):
    """Apply >= 14.0 pt Times New Roman sizing and Royal/Ink/White color to an OMML <m:oMath> node."""
    eff_hp = str(max(28, int(size_half_pt))) if str(size_half_pt).isdigit() else "28"
    def _apply_rpr(w_rpr):
        for old_f in list(w_rpr.findall(f"{{{_W_NS}}}rFonts")):
            w_rpr.remove(old_f)
        rf_el = ET.Element(f"{{{_W_NS}}}rFonts")
        for attr in ("ascii", "hAnsi", "cs", "eastAsia"):
            rf_el.set(f"{{{_W_NS}}}{attr}", "Times New Roman")
        w_rpr.insert(0, rf_el)
        for old_c in list(w_rpr.findall(f"{{{_W_NS}}}color")):
            w_rpr.remove(old_c)
        c_el = ET.SubElement(w_rpr, f"{{{_W_NS}}}color")
        c_el.set(f"{{{_W_NS}}}val", hex_color)
        for old_s in list(w_rpr.findall(f"{{{_W_NS}}}sz")):
            w_rpr.remove(old_s)
        sz_el = ET.SubElement(w_rpr, f"{{{_W_NS}}}sz")
        sz_el.set(f"{{{_W_NS}}}val", eff_hp)
        for old_scs in list(w_rpr.findall(f"{{{_W_NS}}}szCs")):
            w_rpr.remove(old_scs)
        szcs_el = ET.SubElement(w_rpr, f"{{{_W_NS}}}szCs")
        szcs_el.set(f"{{{_W_NS}}}val", eff_hp)
        if bold and w_rpr.find(f"{{{_W_NS}}}b") is None:
            ET.SubElement(w_rpr, f"{{{_W_NS}}}b")

    for r in el.findall(f".//{{{_M_NS}}}r"):
        w_rpr = r.find(f"{{{_W_NS}}}rPr")
        if w_rpr is None:
            w_rpr = ET.Element(f"{{{_W_NS}}}rPr")
            r.insert(0, w_rpr)
        _apply_rpr(w_rpr)
    for cp in el.findall(f".//{{{_M_NS}}}ctrlPr"):
        w_rpr = cp.find(f"{{{_W_NS}}}rPr")
        if w_rpr is None:
            w_rpr = ET.Element(f"{{{_W_NS}}}rPr")
            cp.insert(0, w_rpr)
        _apply_rpr(w_rpr)
    return el


def batch_compile_latex_math_to_omml(math_items: list, macros: dict, hex_color: str) -> dict:
    """Compile a list of (id_key, latex_math_expr, is_display) into native Word <m:oMath> XML strings
    in ONE single Pandoc invocation (< 0.5s even for 150 equations!).
    Returns dict: id_key -> xml_bytes_str of <m:oMath ...>...</m:oMath>.
    """
    pandoc_bin = find_pandoc()
    if not pandoc_bin or not math_items:
        return {}

    lines = [r"\documentclass{article}", r"\usepackage{amsmath,amssymb}", r"\begin{document}"]
    for key, expr, is_disp in math_items:
        e = expr.strip().replace(_PU_DOLLAR, r"\$").replace("{,}", ",")
        for mk, mv in macros.items():
            e = re.sub(re.escape(mk) + r"(?![A-Za-z])", lambda _, val=mv: val, e)
        e = expand_siunitx(e)
        e = normalize_degree_notation(e, for_omml=True)
        e = re.sub(r"\\backslash(?![A-Za-z])", r"\\setminus", e)
        e = re.sub(r"\\(?:label|tag|nonumber|notag)\*?(?:\{[^}]*\})?", "", e)
        e = re.sub(r"\\(?:displaystyle|textstyle|scriptstyle|scriptscriptstyle)\b", "", e)
        # Clean spacing macros that Pandoc handles cleanly
        e = e.replace(r"\mbox{", r"\text{").replace(r"\hbox{", r"\text{")
        e = _promote_upright_math_ops(e)
        if not e.strip():
            continue
        lines.append(f"MATHMARKER{key}START")
        if is_disp:
            lines.append(f"$$\n{e}\n$$")
        else:
            lines.append(f"${e}$")
        lines.append(f"MATHMARKER{key}END\n")
    lines.append(r"\end{document}")
    src = "\n".join(lines)

    omml_map = {}
    with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tf:
        tmp_docx = tf.name
    try:
        proc = subprocess.run(
            [pandoc_bin, "-f", "latex", "-t", "docx", "-o", tmp_docx],
            input=src.encode("utf-8"),
            capture_output=True,
            timeout=35,
        )
        if proc.returncode != 0 or not os.path.isfile(tmp_docx):
            return {}
        with zipfile.ZipFile(tmp_docx, "r") as zf:
            doc_xml = zf.read("word/document.xml")
        ET.register_namespace("w", _W_NS)
        ET.register_namespace("m", _M_NS)
        root = ET.fromstring(doc_xml)
        body = root.find(f"{{{_W_NS}}}body")
        if body is None:
            return {}
        cur_key = None
        for p in body.findall(f"{{{_W_NS}}}p"):
            txt = "".join(t.text or "" for t in p.findall(f".//{{{_W_NS}}}t"))
            m_s = re.search(r"MATHMARKER(\d+)START", txt)
            if m_s:
                cur_key = int(m_s.group(1))
            if cur_key is not None:
                om = p.find(f".//{{{_M_NS}}}oMath")
                if om is not None:
                    # Only accept if pandoc produced real math runs (not empty)
                    if om.findall(f".//{{{_M_NS}}}t"):
                        _tint_omml_element(om, hex_color, size_half_pt="28")
                        omml_map[cur_key] = ET.tostring(om, encoding="unicode")
            if re.search(r"MATHMARKER\d+END", txt):
                cur_key = None
    except Exception:
        return {}
    finally:
        if os.path.exists(tmp_docx):
            try:
                os.unlink(tmp_docx)
            except Exception:
                pass
    return omml_map


def append_omml_to_paragraph(p, omml_xml_str: str, recolor_hex: str = "", size_half_pt: str = "", bold: bool = False):
    """Attach a compiled native Word <m:oMath> XML node directly onto a python-docx paragraph,
    optionally cloning & re-tinting (e.g. to 'FFFFFF' white inside dark #1B365D Navy table headers)."""
    if recolor_hex or size_half_pt or bold:
        ET.register_namespace("w", _W_NS)
        ET.register_namespace("m", _M_NS)
        om_clone = ET.fromstring(omml_xml_str)
        # Read existing color if not overriding
        cur_col = recolor_hex
        if not cur_col:
            c_existing = om_clone.find(f".//{{{_W_NS}}}color")
            cur_col = (c_existing.get(f"{{{_W_NS}}}val") if c_existing is not None else "") or "1B365D"
        _tint_omml_element(om_clone, cur_col, size_half_pt=size_half_pt or "28", bold=bold)
        omml_xml_str = ET.tostring(om_clone, encoding="unicode")
    el = parse_xml(omml_xml_str)
    p._p.append(el)


# ----------------------------------------------------------------------------
# Clean Fallback Math & Inline Rich-Text Tokenizer + Recursive Stack Emitter
# ----------------------------------------------------------------------------
def clean_math_expr_fallback(expr: str, macros: dict) -> str:
    s = expr.replace(_PU_DOLLAR, "$").replace("{,}", ",")
    for k, v in macros.items():
        s = re.sub(re.escape(k) + r"(?![A-Za-z])", lambda _, val=v: val, s)
    s = expand_siunitx(s)
    s = normalize_degree_notation(s, for_omml=False)
    # Handle \frac{a}{b} iteratively
    for _ in range(5):
        m = re.search(r"\\(?:d|t)?frac\s*\{", s)
        if not m:
            break
        b1 = s.find("{", m.start())
        num, p1 = extract_balanced(s, b1)
        while p1 < len(s) and s[p1].isspace():
            p1 += 1
        if p1 < len(s) and s[p1] == "{":
            den, p2 = extract_balanced(s, p1)
            nc, dc = num.strip(), den.strip()
            lhs = f"({nc})" if any(ch in nc for ch in "+- ") else nc
            rhs = f"({dc})" if any(ch in dc for ch in "+- ") else dc
            s = s[: m.start()] + f"{lhs}/{rhs}" + s[p2:]
        else:
            break
    for _ in range(4):
        m = re.search(r"\\sqrt\s*\{", s)
        if not m:
            break
        b1 = s.find("{", m.start())
        rad, p1 = extract_balanced(s, b1)
        s = s[: m.start()] + f"√({rad.strip()})" + s[p1:]

    s = unwrap_1arg_cmd(s, ("hat", "widehat"), lambda x: x.strip() + "\u0302")
    s = unwrap_1arg_cmd(s, ("bar", "overline"), lambda x: x.strip() + "\u0304")
    s = unwrap_1arg_cmd(s, ("tilde", "widetilde"), lambda x: x.strip() + "\u0303")
    s = unwrap_1arg_cmd(s, ("dot",), lambda x: x.strip() + "\u0307")
    s = unwrap_1arg_cmd(s, ("vec", "mathbf", "boldsymbol", "bm", "mathcal", "mathrm", "text", "mbox", "operatorname", "emph", "textit", "textbf"), lambda x: x)

    if "\\begin{cases}" in s:
        cm = re.search(r"([\s\S]*?)\\begin\{cases\}([\s\S]*?)\\end\{cases\}", s)
        if cm:
            rows = [r.replace("&", "  ").strip() for r in cm.group(2).split("\\\\") if r.replace("&", "").strip()]
            s = cm.group(1) + "{ " + " ;  ".join(rows) + " }"

    s = re.sub(r"\\begin\{(?:aligned|split|array|pmatrix|bmatrix)\}(?:\{[^}]*\})?|\\end\{(?:aligned|split|array|pmatrix|bmatrix)\}", " ", s)
    s = s.replace("&", " ").replace("\\\\", " ;  ")
    # Strip TeX math spacing macros cleanly BEFORE Greek/ops (prevents leaked '\!' / '\,' / '\;')
    s = re.sub(r"\\(?:!|,|;|:|quad|qquad|left|right|bigl|bigr|Bigl|Bigr|biggl|biggr|displaystyle|textstyle)\b", " ", s)
    s = re.sub(r"\\[!,:;]", " ", s)
    s = s.replace("\\{", "{").replace("\\}", "}").replace("\\|", "‖").replace("\\%", "%").replace("\\$", "$")

    for pat, rep in GREEK_AND_OPS:
        s = re.sub(pat, lambda m, r=rep: m.expand(r) if "\\" in r else r, s)
    s = normalize_degree_notation(s, for_omml=False)

    # Preserve ^{...} and _{...} as sentinel tokens for true Word sup/sub runs
    for op, tag in (("_", "SUB"), ("^", "SUP")):
        while True:
            m = re.search(re.escape(op) + r"\{", s)
            if not m:
                break
            b = s.find("{", m.start())
            inner, p2 = extract_balanced(s, b)
            inner_clean = re.sub(r"\\[A-Za-z]+|[{}]", "", inner).strip()
            s = s[: m.start()] + f"⟪{tag}:{inner_clean}⟫" + s[p2:]
        s = re.sub(re.escape(op) + r"([+-]?[A-Za-z0-9+\-*′α-ωΑ-Ω]+)", lambda mm, tg=tag: f"⟪{tg}:{mm.group(1)}⟫", s)

    s = re.sub(r"\\[A-Za-z@]+\*?", "", s)
    s = s.replace("{", "").replace("}", "").replace("'", "′").replace("\\", "")
    s = re.sub(r"\s+", " ", s).strip()
    return s


_ACCENT_MARKS = {"`": "\u0300", "'": "\u0301", "^": "\u0302", '"': "\u0308", "~": "\u0303", "=": "\u0304",
                 ".": "\u0307", "u": "\u0306", "v": "\u030C", "H": "\u030B", "c": "\u0327", "k": "\u0328",
                 "r": "\u030A", "d": "\u0323", "b": "\u0331"}
_TEX_SPECIAL_LETTERS = {"ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "aa": "å", "AA": "Å",
                        "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "i": "ı", "j": "ȷ"}


def tex_text_escapes_to_unicode(s: str) -> str:
    """Convert TeX text-mode escapes (accents, \\, \\; \\{ \\} \\ldots ...) to Unicode. Call AFTER math extraction."""
    import unicodedata

    def _compose(base: str, mark_key: str) -> str:
        base = {"\\i": "i", "\\j": "j"}.get(base, base)
        return unicodedata.normalize("NFC", base + _ACCENT_MARKS[mark_key])

    # symbol accents: \'e  \'{e}  \"{\i}  \^o
    s = re.sub(r"(?<!\\)\\([`'^\"~=.])[ ]?(?:\{\s*(\\[ij]|[A-Za-z])\s*\}|(\\[ij](?![A-Za-z])|[A-Za-z]))",
               lambda m: _compose(m.group(2) or m.group(3), m.group(1)), s)
    # letter accents (brace form only): \c{c} \v{s} \u{g} \H{o} \k{a} \r{a} \d{a} \b{a}
    s = re.sub(r"(?<!\\)\\([cvuHkrdb])\s*\{\s*(\\[ij]|[A-Za-z])\s*\}",
               lambda m: _compose(m.group(2), m.group(1)), s)
    s = re.sub(r"(?<!\\)\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i|j)(?![A-Za-z])(?:\{\})?[ ]?",
               lambda m: _TEX_SPECIAL_LETTERS[m.group(1)], s)
    s = re.sub(r"(?<!\\)\\(?:ldots|dots|textellipsis)(?![A-Za-z])(?:\{\})?", "…", s)
    s = re.sub(r"(?<!\\)\\(?:setminus|backslash)(?![A-Za-z])(?:\{\})?", "∖", s)
    s = re.sub(r"(?<!\\)\\textbackslash(?![A-Za-z])(?:\{\}|[ ]?)", _PU_BSLASH, s)
    s = re.sub(r"(?<!\\)\\textasciitilde(?![A-Za-z])(?:\{\})?", "~", s)
    s = re.sub(r"(?<!\\)\\textasciicircum(?![A-Za-z])(?:\{\})?", "^", s)
    s = re.sub(r"(?<!\\)\\textless(?![A-Za-z])(?:\{\})?", "<", s)
    s = re.sub(r"(?<!\\)\\textgreater(?![A-Za-z])(?:\{\})?", ">", s)
    s = re.sub(r"(?<!\\)\\(?:textquotesingle|textquoteright)(?![A-Za-z])(?:\{\})?", "’", s)
    s = re.sub(r"(?<!\\)\\textquoteleft(?![A-Za-z])(?:\{\})?", "‘", s)
    s = re.sub(r"(?<!\\)\\(?:textpm)(?![A-Za-z])(?:\{\})?", "±", s)
    s = re.sub(r"(?<!\\)\\(?:texttimes|times)(?![A-Za-z])(?:\{\})?", "×", s)
    s = re.sub(r"(?<!\\)\\[,;:]", "\u00a0", s)
    s = re.sub(r"(?<!\\)\\[!/]", "", s)
    s = s.replace("\\{", _PU_LBRACE).replace("\\}", _PU_RBRACE)
    return s


def restore_pu_sentinels(s: str) -> str:
    return s.replace(_PU_LBRACE, "{").replace(_PU_RBRACE, "}").replace(_PU_BSLASH, "\\").replace(_PU_DOLLAR, "$")


def preprocess_inline_to_tokens(text: str, macros: dict, cite_map: dict, label_map: dict, math_collector=None) -> str:
    s = re.sub(r"(?<!\\)%.*", "", text or "")
    for k, v in macros.items():
        s = re.sub(re.escape(k) + r"(?![A-Za-z])", lambda _, val=v: val, s)

    # Strip \hrule height 1.0pt / \vrule / \hrulefill cleanly BEFORE layout/arg stripping!
    s = _HRULE_STRIP_RE.sub(" ", s)
    s = unwrap_makecells(s)

    # Strip non-content layout/metadata directives cleanly so arguments never leak as body prose!
    s = re.sub(r"\\setbox\\strutbox\s*=\s*\\hbox\{[^{}]*\}", " ", s)
    for cmd_1 in ("pagenumbering", "pagestyle", "thispagestyle", "bibliographystyle", "bibliography",
                  "label", "vspace", "hspace", "graphicspath", "geometry", "hypersetup", "setstretch",
                  "IEEEpubid", "markright", "chaptermark", "sectionmark", "color", "pagecolor",
                  "cellcolor", "rowcolor", "columncolor", "arrayrulecolor", "doublerulesepcolor"):
        s = strip_cmd_with_args(s, cmd_1, 1)
    for cmd_2 in ("setcounter", "addtocounter", "setlength", "addtolength", "renewcommand",
                  "newcommand", "providecommand", "markboth", "definecolor", "rule", "fontsize"):
        s = strip_cmd_with_args(s, cmd_2, 2)
    s = strip_cmd_with_args(s, "addcontentsline", 3)

    # Protect escaped literal dollar signs (\$ -> _PU_DOLLAR) BEFORE inline $...$ math runs!
    s = re.sub(r"(?<!\\)((?:\\\\)*)\\\$", lambda m: m.group(1) + _PU_DOLLAR, s)

    # Normalize cross-boundary 40\,$^\circ$C / 0.1$^\circ$C BEFORE inline math splitting
    s = re.sub(r"(\d)\s*(?:\\[,;!]|\~)?\s*\$\s*\^\s*\{?\s*(?:\\(?:circ|degree|textdegree)\b|°)\s*\}?\s*\$\s*C\b", r"\1 °C", s)
    s = re.sub(r"\$\s*\^\s*\{?\s*(?:\\(?:circ|degree|textdegree)\b|°)\s*\}?\s*\$\s*C\b", "°C", s)

    s = expand_siunitx(s)
    s = replace_2arg_macro(s, "texorpdfstring", lambda a, _b: a)
    s = replace_2arg_macro(s, "asmterm", lambda a, b: f"⟪IT:{a}⟫ ({b})")
    s = replace_2arg_macro(s, "href", lambda _u, lbl: lbl)
    s = replace_2arg_macro(s, "textcolor", lambda _c, body: body)
    s = unwrap_1arg_cmd(s, ("footnote",), lambda x: f" (Note: {x.strip()})")

    def cite_repl(m):
        sp = " " if m.group(1) else ""
        keys = [k.strip() for k in m.group(2).split(",") if k.strip()]
        nums = [str(cite_map[k]) for k in keys if k in cite_map]
        if not nums:
            nums = keys
        return sp + "[" + ", ".join(nums) + "]"

    s = re.sub(r"(~?)\\cite[a-z]*(?:\[[^\]]*\])?(?:\[[^\]]*\])?\{([^}]+)\}", cite_repl, s)
    s = re.sub(r"(~?)\\eqref\{([^}]+)\}", lambda m: (" " if m.group(1) else "") + f"({label_map.get(m.group(2).strip(), m.group(2).strip())})", s)
    s = re.sub(r"(~?)\\(?:auto|c|C)?ref\{([^}]+)\}", lambda m: (" " if m.group(1) else "") + str(label_map.get(m.group(2).strip(), m.group(2).strip())), s)

    s = unwrap_1arg_cmd(s, ("textsuperscript",), lambda x: f"⟪SUP:{x}⟫")
    s = unwrap_1arg_cmd(s, ("textsubscript",), lambda x: f"⟪SUB:{x}⟫")

    # Inline math $...$ -> use native Word OMML for nontrivial formulas, crisp sup/sub/Unicode for tiny tokens
    def _handle_inline_math(m):
        raw_m = m.group(1).strip()
        if not raw_m:
            return ""
        probe_m = normalize_degree_notation(raw_m, for_omml=False)
        # Complex inline math (fractions, sqrt, sum, int, multi-op, Greek+scripts) -> native OMML!
        is_complex = bool(re.search(
            r"\\(?:frac|dfrac|tfrac|sqrt|sum|int|prod|partial|nabla|bar|overline|hat|widehat|tilde|widetilde|dot|vec|"
            r"mathbb|mathcal|operatorname|ln|log|exp|left|right|times|cdot|approx|le|leq|ge|geq|ne|neq|pm|in|notin|"
            r"subset|subseteq|sim|setminus|backslash)|[_^]\{",
            probe_m,
        ))
        # A bare sub/superscript with no base (e.g. pIC$_{50}$, m$^{-3}$) or simple Base^k / ΔR^2 -> real Word sub/sup run!
        if re.fullmatch(r"(?:[_^]\s*(?:\{[^{}]*\}|[+-]?[A-Za-z0-9+\-*]))+", probe_m):
            is_complex = False
        elif re.fullmatch(
            r"(?:\\Delta\s*)?[A-Za-zα-ωΑ-Ω](?:[_^]\s*(?:\{\s*(?:\\(?:mathrm|text)\{[^{}]+\}|[A-Za-z0-9+\-′,]+)\s*\}|[A-Za-z0-9+\-*]))+"
            r"(?:\s*(?:=|\\le|\\leq|\\ge|\\geq|<|>|\\approx|\\pm)\s*[+-]?[0-9.,]+(?:\s*\\?%)?)?",
            probe_m,
        ):
            is_complex = False
        if math_collector is not None and is_complex:
            mid = math_collector.add(raw_m, is_display=False)
            return f"⟪OMML:{mid}⟫"
        return clean_math_expr_fallback(raw_m, macros)

    s = re.sub(r"\$([^$\n]+?)\$", _handle_inline_math, s)

    s = normalize_degree_notation(s, for_omml=False)
    s = tex_text_escapes_to_unicode(s)
    # Convert any text-mode exponents left by \si / \num (e.g. kW·m^{-3} or 1×10^{-4}) into real Word SUP runs
    s = re.sub(r"\^\{([^{}]+)\}", r"⟪SUP:\1⟫", s)
    s = re.sub(r"\^([+-]?\d+)", r"⟪SUP:\1⟫", s)

    s = unwrap_1arg_cmd(s, ("textbf",), lambda x: f"⟪BD:{x}⟫")
    s = unwrap_1arg_cmd(s, ("emph", "textit"), lambda x: f"⟪IT:{x}⟫")
    s = unwrap_1arg_cmd(s, ("texttt", "textsc", "underline", "url", "textrm", "textnormal", "mbox", "mathrm"), lambda x: x)

    s = s.replace("\\&", "&").replace("\\%", "%").replace("\\_", "_").replace("\\#", "#").replace("\\$", "$")
    s = s.replace("---", " — ").replace("--", "–").replace("~", " ").replace("\\ ", " ")
    s = s.replace("\\textbar", "|").replace("``", "“").replace("''", "”").replace("\\-", "")
    s = re.sub(r"`([^`'\n]{1,60})'", "‘\\1’", s)
    s = s.replace("`", "‘")
    s = s.replace("\\textdegree", "°").replace("\\degree", "°").replace("\\textmu", "μ")
    s = normalize_degree_notation(s, for_omml=False)
    s = re.sub(r"\\(?:noindent|centering|raggedright|raggedleft|arraybackslash|normalsize|small|footnotesize|scriptsize|tiny|large|Large|LARGE|huge|Huge|bfseries|itshape|rmfamily|mdseries|upshape|sloppy|newline|linebreak|par|smallskip|medskip|bigskip|vfill|hfill|quad|qquad|clearpage|newpage|cleardoublepage|phantomsection|tableofcontents|listoffigures|listoftables|appendix|frontmatter|mainmatter|backmatter|doublespacing|onehalfspacing|singlespacing|mtpspacing|soasspacing|raggedbottom|iitgack)\b", " ", s)
    s = re.sub(r"\\\\\*?(?:\s*\[[^\]]*\])?", " ", s)
    s = re.sub(r"\\[A-Za-z@]+\*?(?:\[[^\]]*\])?", "", s)
    s = s.replace("{", "").replace("}", "")
    s = restore_pu_sentinels(s)
    s = re.sub(r"[ \t\r\n\f\v]+", " ", s).strip()
    return s


def strip_sentinel_tokens(marked_str: str) -> str:
    s = marked_str
    for _ in range(8):
        ns = re.sub(r"⟪(?:BD|IT|SUB|SUP):([^⟪⟫]*)⟫", r"\1", s)
        if ns == s:
            break
        s = ns
    s = re.sub(r"⟪OMML:\d+⟫", "", s)
    return s.replace("⟪", "").replace("⟫", "")


def visible_text_for_sizing(marked_str: str, math_collector=None) -> str:
    """Return full human-visible text of a cell/run string, expanding ⟪OMML:id⟫ via fallback so math width is counted!"""
    s = marked_str
    if math_collector is not None and "⟪OMML:" in s:
        s = re.sub(
            r"⟪OMML:(\d+)⟫",
            lambda m: strip_sentinel_tokens(math_collector.get_fallback(int(m.group(1)))),
            s,
        )
    return strip_sentinel_tokens(s)


class MathCollector:
    """Collects LaTeX math expressions during parsing and maps IDs to compiled Word OMML XML."""
    def __init__(self, macros: dict):
        self.macros = macros
        self.items = []  # (id, raw_expr, is_display)
        self.omml = {}

    def add(self, expr: str, is_display: bool = False) -> int:
        mid = len(self.items)
        self.items.append((mid, expr, is_display))
        return mid

    def compile_all(self, hex_color: str):
        self.omml = batch_compile_latex_math_to_omml(self.items, self.macros, hex_color)

    def get_omml(self, mid: int) -> str:
        return self.omml.get(mid, "")

    def get_fallback(self, mid: int) -> str:
        if 0 <= mid < len(self.items):
            return clean_math_expr_fallback(self.items[mid][1], self.macros)
        return ""


# ----------------------------------------------------------------------------
# Recursive Stack-Based Rich Run Emitter (Handles Arbitrary Nesting + OMML!)
# ----------------------------------------------------------------------------
def style_run(run, size_pt=14.0, bold=False, italic=False, color=None, sub=False, sup=False):
    run.font.name = "Times New Roman"
    rPr = run._r.get_or_add_rPr()
    for old in rPr.findall(qn("w:rFonts")):
        rPr.remove(old)
    rPr.insert(0, parse_xml(
        f'<w:rFonts {nsdecls("w")} w:ascii="Times New Roman" '
        f'w:hAnsi="Times New Roman" w:cs="Times New Roman" w:eastAsia="Times New Roman"/>'
    ))
    min_floor = 14.0
    run.font.size = Pt(max(min_floor, float(size_pt)))
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    if sub:
        run.font.subscript = True
    if sup:
        run.font.superscript = True
    return run


def emit_rich_runs(p, marked_str: str, pal: dict, math_collector=None,
                   base_pt=14.0, base_bold=False, base_italic=False, base_color=None,
                   base_sub=False, base_sup=False):
    """True balanced stack parser for arbitrarily nested ⟪BD:...⟫, ⟪IT:...⟫, ⟪SUB:...⟫, ⟪SUP:...⟫, and ⟪OMML:id⟫."""
    if base_color is None:
        base_color = pal["ink"]
    i, n = 0, len(marked_str)
    buf = []

    def _flush():
        if buf:
            txt = "".join(buf)
            buf.clear()
            if txt:
                r = p.add_run(txt)
                style_run(r, size_pt=base_pt, bold=base_bold, italic=base_italic,
                          color=base_color, sub=base_sub, sup=base_sup)

    while i < n:
        ch = marked_str[i]
        if ch == "⟪":
            m_tag = re.match(r"⟪(BD|IT|SUB|SUP|OMML):", marked_str[i:])
            if m_tag:
                _flush()
                kind = m_tag.group(1)
                start_val = i + m_tag.end()
                # Find matching closing ⟫ respecting nested ⟪ ... ⟫
                depth = 1
                j = start_val
                while j < n and depth > 0:
                    if marked_str[j] == "⟪":
                        depth += 1
                    elif marked_str[j] == "⟫":
                        depth -= 1
                    j += 1
                inner = marked_str[start_val : j - 1] if depth == 0 else marked_str[start_val:]
                i = j
                if kind == "OMML":
                    mid = int(inner.strip()) if inner.strip().isdigit() else -1
                    omml_xml = math_collector.get_omml(mid) if math_collector else ""
                    if omml_xml:
                        is_white_hdr = (base_color == RGBColor(255, 255, 255))
                        sz_hp = str(int(round(max(14.0, float(base_pt)) * 2.0)))
                        if is_white_hdr:
                            append_omml_to_paragraph(p, omml_xml, recolor_hex="FFFFFF", size_half_pt=sz_hp, bold=base_bold)
                        elif abs(float(base_pt) - 14.0) > 0.2:
                            append_omml_to_paragraph(p, omml_xml, recolor_hex="", size_half_pt=sz_hp, bold=base_bold)
                        else:
                            append_omml_to_paragraph(p, omml_xml)
                    elif math_collector:
                        fb = math_collector.get_fallback(mid)
                        emit_rich_runs(p, fb, pal, None, base_pt=base_pt, base_bold=base_bold,
                                       base_italic=base_italic, base_color=base_color)
                else:
                    next_col = pal["navy"] if (kind == "BD" and base_color == pal["ink"]) else base_color
                    emit_rich_runs(
                        p, inner, pal, math_collector,
                        base_pt=base_pt,
                        base_bold=base_bold or (kind == "BD"),
                        base_italic=base_italic or (kind == "IT"),
                        base_color=next_col,
                        base_sub=base_sub or (kind == "SUB"),
                        base_sup=base_sup or (kind == "SUP"),
                    )
                continue
        if ch not in ("⟪", "⟫"):
            buf.append(ch)
        i += 1
    _flush()


# ----------------------------------------------------------------------------
# Document Styling, Tables, Equations & Figures
# ----------------------------------------------------------------------------
def configure_word_styles(doc, pal: dict):
    from docx.enum.style import WD_STYLE_TYPE
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(14.0)
    normal.font.color.rgb = pal["ink"]

    heading_specs = [
        ("Heading 1", 18.0, pal["navy"], 14, 8),
        ("Heading 2", 16.0, pal["navy"], 12, 5),
        ("Heading 3", 14.5, pal["crimson"], 10, 4),
        ("TOC Heading", 18.0, pal["navy"], 14, 8),
    ]
    for name, pt_sz, col, sp_b, sp_a in heading_specs:
        try:
            try:
                st = doc.styles[name]
            except KeyError:
                st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
                st.base_style = doc.styles["Normal"]
            st.font.name = "Times New Roman"
            st.font.size = Pt(pt_sz)
            st.font.bold = True
            st.font.color.rgb = col
            st.paragraph_format.space_before = Pt(sp_b)
            st.paragraph_format.space_after = Pt(sp_a)
            st.paragraph_format.line_spacing = 1.25
            st.paragraph_format.keep_with_next = True
        except Exception:
            pass


def set_fixed_table_column_widths(table, col_widths_in: list, exact_total_dxa: int = 0):
    """Explicitly write <w:tblW>, <w:tblLayout w:type='fixed'/>, <w:tblGrid>, and <w:tcW> in dxa
    so Microsoft Word AND LibreOffice Writer obey exact proportional column widths (never 50/50 clipping!).
    """
    dxa_widths = [max(360, int(round(w * 1440.0))) for w in col_widths_in]
    if exact_total_dxa > 0 and dxa_widths:
        diff = exact_total_dxa - sum(dxa_widths)
        if diff != 0:
            widest_i = max(range(len(dxa_widths)), key=lambda idx: dxa_widths[idx])
            dxa_widths[widest_i] = max(360, dxa_widths[widest_i] + diff)
    tot_dxa = sum(dxa_widths)
    tbl = table._tbl
    tblPr = tbl.tblPr
    for tag in ("w:tblW", "w:tblLayout"):
        for old in tblPr.findall(qn(tag)):
            tblPr.remove(old)
    tblPr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{tot_dxa}" w:type="dxa"/>'))
    tblPr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))

    for old_g in tbl.findall(qn("w:tblGrid")):
        tbl.remove(old_g)
    grid_xml = f'<w:tblGrid {nsdecls("w")}>' + "".join(f'<w:gridCol w:w="{dw}"/>' for dw in dxa_widths) + "</w:tblGrid>"
    tblPr.addnext(parse_xml(grid_xml))

    for row in table.rows:
        for ci, cell in enumerate(row.cells):
            if ci < len(dxa_widths):
                tcPr = cell._tc.get_or_add_tcPr()
                for old_w in tcPr.findall(qn("w:tcW")):
                    tcPr.remove(old_w)
                tcPr.insert(0, parse_xml(f'<w:tcW {nsdecls("w")} w:w="{dxa_widths[ci]}" w:type="dxa"/>'))
    return dxa_widths


def set_closed_table_borders(table, border_hex: str):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    tblPr.append(parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="8" w:space="0" w:color="{border_hex}"/>'
        f'<w:left w:val="single" w:sz="8" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="{border_hex}"/>'
        f'<w:right w:val="single" w:sz="8" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideH w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
        f'<w:insideV w:val="single" w:sz="6" w:space="0" w:color="{border_hex}"/>'
        f'</w:tblBorders>'
    ))


def format_cell_closed(cell, fill_hex: str, border_hex: str, sz="8", pad_v=95, pad_h=105, bottom_double=False):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("w:shd", "w:tcBorders", "w:tcMar"):
        for old in tcPr.findall(qn(tag)):
            tcPr.remove(old)
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))
    bot_val = "double" if bottom_double else "single"
    tcPr.append(parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
        f'<w:left w:val="single" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
        f'<w:bottom w:val="{bot_val}" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
        f'<w:right w:val="single" w:sz="{sz}" w:space="0" w:color="{border_hex}"/>'
        f'</w:tcBorders>'
    ))
    tcPr.append(parse_xml(
        f'<w:tcMar {nsdecls("w")}>'
        f'<w:top w:w="{pad_v}" w:type="dxa"/>'
        f'<w:bottom w:w="{pad_v}" w:type="dxa"/>'
        f'<w:left w:w="{pad_h}" w:type="dxa"/>'
        f'<w:right w:w="{pad_h}" w:type="dxa"/>'
        f'</w:tcMar>'
    ))
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER


def prevent_row_split(row, is_header=False):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
    if is_header:
        trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))


def parse_tabular_body_balanced(block_tex: str) -> str:
    """Safely extract the inner body of tabular / tabularx / longtable / array,
    skipping arbitrarily nested column specifications like {|p{0.165\\textwidth}|L{0.52\\textwidth}|}!
    """
    m = re.search(r"\\begin\{(tabularx|tabular\*?|longtable|array)\}", block_tex)
    if not m:
        return ""
    env = m.group(1)
    pos = m.end()
    # Optional [t/b/c] alignment
    while pos < len(block_tex) and block_tex[pos].isspace():
        pos += 1
    if pos < len(block_tex) and block_tex[pos] == "[":
        _, pos = extract_balanced(block_tex, pos, "[", "]")
    # tabularx and tabular* take {width} first, then {colspec}
    n_spec_args = 2 if env in ("tabularx", "tabular*") else 1
    for _ in range(n_spec_args):
        while pos < len(block_tex) and block_tex[pos].isspace():
            pos += 1
        if pos < len(block_tex) and block_tex[pos] == "{":
            _, pos = extract_balanced(block_tex, pos, "{", "}")
    end_tag = f"\\end{{{env}}}"
    end_idx = block_tex.rfind(end_tag)
    inner = block_tex[pos:end_idx] if end_idx != -1 else block_tex[pos:]

    if env == "longtable":
        # Strip \caption...\label...\\ cleanly using balanced braces
        inner = strip_cmd_with_args(inner, "caption", 1)
        inner = strip_cmd_with_args(inner, "label", 1)
        if "\\endhead" in inner:
            hdr_part = inner.split("\\endfirsthead")[0] if "\\endfirsthead" in inner else inner.split("\\endhead")[0]
            body_part = inner.split("\\endhead", 1)[1]
            if "\\endlastfoot" in body_part:
                body_part = body_part.split("\\endlastfoot", 1)[1]
            elif "\\endfoot" in body_part:
                body_part = body_part.split("\\endfoot", 1)[1]
            inner = hdr_part + "\n\\\\\n" + body_part
    return unwrap_makecells(inner)


def split_tabular_rows_balanced(inner: str) -> list:
    """Split a tabular body on top-level \\\\ (outside braces) so braced expressions never fracture rows."""
    rows = []
    cur = []
    depth = 0
    i, n = 0, len(inner)
    while i < n:
        ch = inner[i]
        if ch == "\\" and i + 1 < n:
            if inner[i + 1] == "\\" and depth == 0:
                rows.append("".join(cur).strip())
                cur = []
                i += 2
                while i < n and inner[i] in " \t":
                    i += 1
                if i < n and inner[i] == "*":
                    i += 1
                while i < n and inner[i] in " \t":
                    i += 1
                if i < n and inner[i] == "[":
                    _, i = extract_balanced(inner, i, "[", "]")
                continue
            cur.append(inner[i : i + 2])
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        cur.append(ch)
        i += 1
    tail = "".join(cur).strip()
    if tail:
        rows.append(tail)
    return [r for r in rows if r]


def _detect_latex_cell_fill(raw_tex: str, pal: dict) -> tuple:
    """Detect semantic LaTeX \\cellcolor{...} or \\rowcolor{...} tags and return (fill_hex, text_rgb_or_None)."""
    if not pal.get("zero_black", True):
        return "", None
    m = re.search(r"\\(?:cellcolor|rowcolor)\s*(?:\[[^\]]*\])?\s*\{([^}]+)\}", raw_tex or "")
    if not m:
        return "", None
    cname = m.group(1).strip().lower()
    if "secondary" in cname or "crimson" in cname or "iitgred" in cname:
        return "8A2438", RGBColor(255, 255, 255)
    if cname in ("primary", "iitgnavy", "navy", "soashead"):
        return pal["hdr_fill"], pal["hdr_text"]
    if "complete" in cname or "emerald" in cname or "taga" in cname:
        return "E6F4EF", None
    if "inprogress" in cname or "gold" in cname or "accent" in cname:
        return "FDF3DC", None
    if "planned" in cname or "cobalt" in cname or "icealt" in cname:
        return "E8F1FB", None
    if "soasrow" in cname or "softbg" in cname or "cardbg" in cname:
        return pal["hex_soft"], None
    if cname == "white":
        return pal["hex_white"], None
    return "", None


def parse_row_cells_with_spans(row_str: str) -> list:
    """Split a LaTeX table row into list of (cell_tex, colspan, cell_fill_override, cell_fg_override) preserving \\multicolumn spans cleanly."""
    row_fill_ov, row_fg_ov = _detect_latex_cell_fill(row_str, ROYAL_PALETTE)
    row_str = strip_cmd_with_args(row_str, "rowcolor", 1)
    # Unwrap \multirow{k}{w}{text} -> text
    row_str = re.sub(r"\\multirow\s*\{[^}]*\}\s*\{[^}]*\}\s*\{", lambda m: "{", row_str)
    # Split on unescaped & outside braces
    raw_parts = []
    cur = []
    depth = 0
    i = 0
    while i < len(row_str):
        ch = row_str[i]
        if ch == "\\" and i + 1 < len(row_str):
            cur.append(row_str[i : i + 2])
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
        elif ch == "&" and depth == 0:
            raw_parts.append("".join(cur).strip())
            cur = []
            i += 1
            continue
        cur.append(ch)
        i += 1
    raw_parts.append("".join(cur).strip())

    cells = []
    for part in raw_parts:
        c_fill, c_fg = _detect_latex_cell_fill(part, ROYAL_PALETTE)
        m_mc = re.match(r"^\\multicolumn\s*\{(\d+)\}\s*\{", part)
        if m_mc:
            span = max(1, int(m_mc.group(1)))
            b1 = part.find("{", m_mc.end() - 1)
            _, p1 = extract_balanced(part, b1)
            while p1 < len(part) and part[p1].isspace():
                p1 += 1
            txt = ""
            if p1 < len(part) and part[p1] == "{":
                txt, _ = extract_balanced(part, p1)
            if not c_fill:
                c_fill, c_fg = _detect_latex_cell_fill(txt, ROYAL_PALETTE)
            cells.append((txt.strip(), span, c_fill or row_fill_ov, c_fg or row_fg_ov))
        else:
            cells.append((part, 1, c_fill or row_fill_ov, c_fg or row_fg_ov))
    return cells


def _unbreakable_word_chunks(plain: str) -> list:
    """Split cell text into unbreakable word/number tokens (allowing natural breaks after spaces, '/', '–', or hyphens)."""
    chunks = []
    for tok in plain.split():
        parts = re.split(r"(?<=[/–—-])(?=[A-Za-z0-9(])", tok)
        for p in parts:
            if p:
                chunks.append(p)
    return chunks


def compute_table_column_widths(rows_with_spans: list, ncols: int, math_collector=None,
                                pad_h_dxa: int = 95, total_in: float = 6.50) -> list:
    """Inspect BOTH longest unbreakable word length AND average/max cell text length in every column across
    header + ALL body rows, guaranteeing no mid-word wrapping (e.g. 'Reference', 'Estimator', '0.001') while
    totaling exactly 6.50 inches (9360 dxa)."""
    if ncols <= 0:
        return []
    if ncols == 1:
        return [total_in]

    pad_in = 2.0 * float(pad_h_dxa) / 1440.0
    max_word_eff = [3.0] * ncols
    cell_lens = [[] for _ in range(ncols)]

    for r_idx, r_items in enumerate(rows_with_spans):
        is_hdr = (r_idx == 0)
        col_i = 0
        for item_tup in r_items:
            txt, sp = item_tup[0], item_tup[1]
            if sp == 1 and col_i < ncols:
                plain = visible_text_for_sizing(txt, math_collector).strip()
                if plain:
                    is_bold_c = is_hdr or (col_i == 0 and len(plain) < 32)
                    bmul = 1.08 if is_bold_c else 1.0
                    for ck in _unbreakable_word_chunks(plain):
                        max_word_eff[col_i] = max(max_word_eff[col_i], float(len(ck)) * bmul)
                    cell_lens[col_i].append(float(len(plain)) * (1.06 if is_hdr else 1.0))
            col_i += sp

    # Minimum width required so the longest single word (up to 18 chars) never wraps mid-word at 12.5 pt TNR
    min_w = [max(0.55, pad_in + 0.08 + min(mw, 18.0) * 0.086) for mw in max_word_eff]
    sum_min = sum(min_w)
    if sum_min >= total_in * 0.94:
        # Very dense multi-column table: scale minimums to 94% of total_in and give 6% to prose columns
        hard_floor = min(0.48, total_in / float(ncols))
        scale_m = (total_in * 0.94) / sum_min
        min_w = [max(hard_floor, w * scale_m) for w in min_w]
        sum_min = sum(min_w)
        if sum_min >= total_in:
            s2 = total_in / sum_min
            return [w * s2 for w in min_w]

    rem = max(0.0, total_in - sum_min)
    surplus_wts = []
    for ci in range(ncols):
        lens = cell_lens[ci]
        avg_l = (sum(lens) / len(lens)) if lens else 4.0
        max_l = min(64.0, max(lens) if lens else 4.0)
        desire_w = pad_in + 0.08 + (0.58 * avg_l + 0.42 * max_l) * 0.076
        surplus_wts.append(max(0.03, desire_w - min_w[ci]))

    wt_sum = sum(surplus_wts) or 1.0
    col_widths = [min_w[ci] + rem * (surplus_wts[ci] / wt_sum) for ci in range(ncols)]
    scale = total_in / sum(col_widths)
    return [w * scale for w in col_widths]


def add_closed_word_table(doc, rows_with_spans: list, pal: dict, math_collector=None, caption_marked: str = ""):
    if not rows_with_spans:
        return
    if caption_marked:
        p_cap = doc.add_paragraph()
        p_cap.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p_cap.paragraph_format.space_before = Pt(10)
        p_cap.paragraph_format.space_after = Pt(4)
        p_cap.paragraph_format.line_spacing = 1.3
        p_cap.paragraph_format.keep_with_next = True
        emit_rich_runs(p_cap, caption_marked, pal, math_collector, base_pt=14.0, base_color=pal["ink"])

    ncols = max(sum(it[1] for it in r) for r in rows_with_spans)
    tbl = doc.add_table(rows=len(rows_with_spans), cols=ncols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_closed_table_borders(tbl, pal["hex_navy"])

    pad_h = 65 if ncols >= 7 else (90 if ncols >= 5 else 108)
    col_widths = compute_table_column_widths(rows_with_spans, ncols, math_collector, pad_h_dxa=pad_h, total_in=6.50)
    dxa_widths = set_fixed_table_column_widths(tbl, col_widths, exact_total_dxa=9360)

    for r_idx, r_items in enumerate(rows_with_spans):
        row = tbl.rows[r_idx]
        is_hdr = (r_idx == 0)
        prevent_row_split(row, is_header=is_hdr)
        base_fill = pal["hdr_fill"] if is_hdr else (pal["hex_white"] if r_idx % 2 == 1 else pal["hex_soft"])

        # Format every cell border cleanly first
        for ci in range(ncols):
            row.cells[ci].width = Inches(dxa_widths[ci] / 1440.0)
            format_cell_closed(row.cells[ci], base_fill, border_hex=pal["hex_navy"],
                               sz="8" if is_hdr else "6", pad_h=pad_h, bottom_double=is_hdr)

        col_i = 0
        for item_tup in r_items:
            val_marked, sp = item_tup[0], item_tup[1]
            c_fill_ov = item_tup[2] if (len(item_tup) > 2 and pal.get("zero_black", True)) else ""
            c_fg_ov = item_tup[3] if (len(item_tup) > 3 and pal.get("zero_black", True)) else None
            eff_fill = c_fill_ov or base_fill
            if col_i >= ncols:
                break
            end_c = min(ncols - 1, col_i + sp - 1)
            cell = row.cells[col_i]
            if end_c > col_i or eff_fill != base_fill:
                if end_c > col_i:
                    cell = cell.merge(row.cells[end_c])
                format_cell_closed(cell, eff_fill, border_hex=pal["hex_navy"],
                                   sz="8" if is_hdr else "6", pad_h=pad_h, bottom_double=is_hdr)
                tcPr = cell._tc.get_or_add_tcPr()
                for old_w in tcPr.findall(qn("w:tcW")):
                    tcPr.remove(old_w)
                span_dxa = sum(dxa_widths[col_i : end_c + 1])
                tcPr.insert(0, parse_xml(f'<w:tcW {nsdecls("w")} w:w="{span_dxa}" w:type="dxa"/>'))
            p = cell.paragraphs[0]
            vis_cell = visible_text_for_sizing(val_marked, math_collector).strip()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER if ((sp > 1 and is_hdr) or (ncols >= 7 and col_i > 0 and len(vis_cell) <= 14)) else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(1.5)
            p.paragraph_format.line_spacing = 1.18
            cell_pt = 12.5 if ncols >= 7 else 14.0
            if is_hdr or c_fg_ov is not None:
                emit_rich_runs(p, val_marked, pal, math_collector, base_pt=cell_pt, base_bold=True, base_color=c_fg_ov or pal["hdr_text"])
            else:
                emit_rich_runs(p, val_marked, pal, math_collector, base_pt=cell_pt,
                               base_bold=(col_i == 0 and sp == 1 and len(vis_cell) < 32),
                               base_color=pal["ink"])
            col_i = end_c + 1

    sp_p = doc.add_paragraph()
    sp_p.paragraph_format.space_before = Pt(0)
    sp_p.paragraph_format.space_after = Pt(4)


emit_table = add_closed_word_table


_LEAD_REL = {"=": "=", "\\approx": "≈", "\\simeq": "≃", "\\le": "≤", "\\leq": "≤", "\\ge": "≥", "\\geq": "≥",
             "\\ne": "≠", "\\neq": "≠", "\\equiv": "≡", "\\sim": "∼", "\\propto": "∝", "<": "<", ">": ">", "+": "+"}


def split_leading_relation(expr: str) -> tuple:
    """Align-continuation rows start with a bare relation ('= ...', '+ ...'). Word/LibreOffice show a missing-operand
    placeholder for those, so peel the operator off and let the emitter print it as a plain text run."""
    m = re.match(r"\s*(?:\\(?:quad|qquad|;|,|:|!)\s*)*(\\[A-Za-z]+|[=<>+])\s*", expr)
    if m and m.group(1) in _LEAD_REL:
        rest = expr[m.end():].strip()
        if rest:
            return _LEAD_REL[m.group(1)], rest
    return "", expr


def add_native_equation_block(doc, eq_lines: list, pal: dict, math_collector: MathCollector):
    """Render 1 or more display equation lines in a clean 2-column alignment table:
    centered Native Word OMML equation in col 0 (5.65 in) + right-aligned equation number in col 1 (0.90 in).
    """
    tbl = doc.add_table(rows=len(eq_lines), cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_fixed_table_column_widths(tbl, [5.75, 0.80])

    # Outer soft border card for Royal mode, clean borderless IEEE layout for black mode
    tblPr = tbl._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    if pal["zero_black"]:
        b_col = pal["hex_navy"]
        tblPr.append(parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{b_col}"/>'
            f'<w:left w:val="single" w:sz="18" w:space="0" w:color="{b_col}"/>'
            f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{b_col}"/>'
            f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{b_col}"/>'
            f'<w:insideH w:val="none"/><w:insideV w:val="none"/>'
            f'</w:tblBorders>'
        ))
    else:
        tblPr.append(parse_xml(
            f'<w:tblBorders {nsdecls("w")}>'
            f'<w:top w:val="none"/><w:left w:val="none"/><w:bottom w:val="none"/>'
            f'<w:right w:val="none"/><w:insideH w:val="none"/><w:insideV w:val="none"/>'
            f'</w:tblBorders>'
        ))

    for ri, eq_item in enumerate(eq_lines):
        mid, eq_num = eq_item[0], eq_item[1]
        lead_op = eq_item[2] if len(eq_item) > 2 else ""
        row = tbl.rows[ri]
        prevent_row_split(row, is_header=False)
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(5.65)
        c1.width = Inches(0.90)
        for c in (c0, c1):
            tcPr = c._tc.get_or_add_tcPr()
            for tag in ("w:shd", "w:tcMar"):
                for old in tcPr.findall(qn(tag)):
                    tcPr.remove(old)
            tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{pal["hex_card"]}"/>'))
            tcPr.append(parse_xml(
                f'<w:tcMar {nsdecls("w")}><w:top w:w="90" w:type="dxa"/><w:bottom w:w="90" w:type="dxa"/>'
                f'<w:left w:w="110" w:type="dxa"/><w:right w:w="80" w:type="dxa"/></w:tcMar>'
            ))
            c.vertical_alignment = WD_ALIGN_VERTICAL.CENTER

        p0 = c0.paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p0.paragraph_format.space_before = Pt(3)
        p0.paragraph_format.space_after = Pt(3)
        omml_xml = math_collector.get_omml(mid)
        if lead_op:
            style_run(p0.add_run(lead_op + "\u2009"), size_pt=14.0, color=pal["navy"])
        if omml_xml:
            append_omml_to_paragraph(p0, omml_xml)
        else:
            emit_rich_runs(p0, math_collector.get_fallback(mid), pal, None, base_pt=14.0, base_color=pal["navy"])

        p1 = c1.paragraphs[0]
        p1.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        p1.paragraph_format.space_before = Pt(3)
        p1.paragraph_format.space_after = Pt(3)
        if eq_num:
            style_run(p1.add_run(f"({eq_num})"), size_pt=14.0, bold=True, color=pal["crimson"])

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)


def add_fitted_picture(doc, png_path: str, max_w_in=6.35, max_h_in=6.80):
    """Insert an image scaled cleanly inside (max_w_in, max_h_in) preserving exact natural aspect ratio."""
    try:
        with Image.open(png_path) as im:
            iw, ih = im.size
    except Exception:
        iw, ih = 1600, 1000
    asp = iw / float(max(1, ih))
    w_in = max_w_in
    h_in = w_in / asp
    if h_in > max_h_in:
        h_in = max_h_in
        w_in = h_in * asp
    fp = doc.add_paragraph()
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    fp.paragraph_format.space_before = Pt(8)
    fp.paragraph_format.space_after = Pt(4)
    fp.paragraph_format.line_spacing = 1.0
    fp.paragraph_format.keep_with_next = True
    fp.add_run().add_picture(png_path, width=Inches(w_in), height=Inches(h_in))


# ----------------------------------------------------------------------------
# Macros, Inputs, Bibliography & Cross-References
# ----------------------------------------------------------------------------
def load_macros(proj_dir: str, merged_raw: str = "") -> dict:
    macros = {}
    sources = []
    for cand in (
        os.path.join(proj_dir, "config", "mtp_metadata.tex"),
        os.path.join(proj_dir, "numbers.tex"),
        os.path.join(proj_dir, "ieeepre.tex"),
    ):
        if os.path.isfile(cand):
            sources.append(open(cand, encoding="utf-8", errors="ignore").read())
    if merged_raw:
        pre = merged_raw.split("\\begin{document}")[0] if "\\begin{document}" in merged_raw else ""
        if pre:
            sources.append(pre)
    for txt in sources:
        txt = re.sub(r"(?<!\\)%[^\n]*", "", txt)
        for m in re.finditer(r"\\(?:newcommand|providecommand|def)\s*\{?(\\[A-Za-z]+)\}?", txt):
            name = m.group(1)
            if name in ("\\iitgauthors", "\\maketitle", "\\thesection", "\\thefigure", "\\thetable"):
                continue
            pos = m.end()
            while pos < len(txt) and txt[pos].isspace():
                pos += 1
            if pos < len(txt) and txt[pos] == "[":
                continue
            if pos < len(txt) and txt[pos] == "{":
                val, _ = extract_balanced(txt, pos, "{", "}")
                if "\\begin{" not in val and len(val) < 220:
                    macros[name] = val.replace("\\ ", " ").strip()
    return macros


def expand_inputs(tex_path: str, proj_dir: str, seen=None) -> str:
    seen = seen if seen is not None else set()
    abs_p = os.path.abspath(tex_path)
    if abs_p in seen or not os.path.isfile(abs_p):
        return ""
    seen.add(abs_p)
    txt = open(abs_p, encoding="utf-8", errors="ignore").read()
    txt = re.sub(r"(?<!\\)%[^\n]*", "", txt)
    base_dir = os.path.dirname(abs_p)

    def repl(m):
        rel = m.group(1).strip()
        if not rel.endswith(".tex"):
            rel += ".tex"
        if os.path.basename(rel) in ("mtp_metadata.tex", "ieeepre.tex", "numbers.tex", "tnr12.sty"):
            return ""
        for cand in (os.path.join(proj_dir, rel), os.path.join(base_dir, rel)):
            if os.path.isfile(cand):
                return "\n" + expand_inputs(cand, proj_dir, seen) + "\n"
        return ""

    return re.sub(r"\\(?:input|include|tabinput)\{([^}]+)\}", repl, txt)


def parse_bib_keys_order(tex_body: str, bbl_path: str, bib_path: str, macros: dict) -> tuple:
    cite_map = {}
    bib_entries = []

    # 1. Check inline \begin{thebibliography}...\end{thebibliography} inside .tex OR .bbl file
    bbl_src = ""
    if "\\begin{thebibliography}" in tex_body:
        m_tb = re.search(r"\\begin\{thebibliography\}[\s\S]*?\\end\{thebibliography\}", tex_body)
        if m_tb:
            bbl_src = m_tb.group(0)
    elif bbl_path and os.path.isfile(bbl_path):
        bbl_src = open(bbl_path, encoding="utf-8", errors="ignore").read()

    if bbl_src:
        parts = re.split(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", bbl_src)
        idx = 1
        for i in range(1, len(parts), 2):
            key = parts[i].strip()
            raw_entry = parts[i + 1].split("\\end{thebibliography}")[0]
            raw_entry = re.sub(r"\\newblock\b", " ", raw_entry)
            clean_entry = strip_sentinel_tokens(preprocess_inline_to_tokens(raw_entry, macros, {}, {}))
            cite_map[key] = idx
            bib_entries.append((idx, clean_entry))
            idx += 1
        return cite_map, bib_entries

    # 2. Fallback: full balanced .bib parser (handles braced & quoted fields, volume, pages, DOI!)
    if bib_path and os.path.isfile(bib_path):
        bib_txt = open(bib_path, encoding="utf-8", errors="ignore").read()
        bib_dict = {}
        for bm in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib_txt):
            key = bm.group(1).strip()
            b_start = bib_txt.find("{", bm.start())
            entry_body, _ = extract_balanced(bib_txt, b_start)
            flds = {}
            for fm in re.finditer(r"(\w+)\s*=\s*", entry_body):
                fk = fm.group(1).lower()
                p0 = fm.end()
                if p0 < len(entry_body) and entry_body[p0] == "{":
                    fv, _ = extract_balanced(entry_body, p0)
                elif p0 < len(entry_body) and entry_body[p0] == '"':
                    p1 = entry_body.find('"', p0 + 1)
                    fv = entry_body[p0 + 1 : p1] if p1 != -1 else ""
                else:
                    m_num = re.match(r"([A-Za-z0-9_.-]+)", entry_body[p0:])
                    fv = m_num.group(1) if m_num else ""
                flds[fk] = re.sub(r"\s+", " ", strip_sentinel_tokens(preprocess_inline_to_tokens(fv, macros, {}, {}))).strip()
            auth = flds.get("author", flds.get("editor", "")).replace(" and ", ", ")
            auth = re.sub(r",\s*others\.?$", ", et al.", auth)
            ttl = flds.get("title", "")
            ven = flds.get("journal", flds.get("booktitle", flds.get("institution", flds.get("publisher", ""))))
            vol = flds.get("volume", "")
            pgs = flds.get("pages", "").replace("--", "–")
            yr = flds.get("year", "")
            vp = f"{ven} {vol}" if (ven and vol) else ven
            if pgs:
                vp = f"{vp}, pp. {pgs}" if vp else f"pp. {pgs}"
            _parts = [x for x in (auth, f"({yr})" if yr else "", ttl, vp) if x]
            _txt = ""
            for _i, _x in enumerate(_parts):
                if _i == 0:
                    _txt = _x
                else:
                    _txt += ("" if _txt.endswith((".", "?", "!")) else ".") + " " + _x
            bib_dict[key] = _txt + ("" if _txt.endswith((".", "?", "!")) else ".")

        seen = []
        for m in re.finditer(r"\\cite[a-z]*(?:\[[^\]]*\])?(?:\[[^\]]*\])?\{([^}]+)\}", tex_body):
            for k in m.group(1).split(","):
                ks = k.strip()
                if ks and ks not in seen:
                    seen.append(ks)
        for idx, k in enumerate(seen, 1):
            cite_map[k] = idx
            bib_entries.append((idx, bib_dict.get(k, k)))
    return cite_map, bib_entries


def split_equation_rows(env_name: str, inner_eq: str) -> list:
    """Split an equation-family body into numbered/unnumbered display rows (shared by label map AND emitter)."""
    if env_name in ("align", "gather") and "\\\\" in inner_eq and "\\begin{cases}" not in inner_eq:
        return [ln.strip() for ln in re.split(r"\\\\(?:\[[^\]]*\])?", inner_eq) if ln.strip()]
    return [inner_eq.strip()]


def eq_block_key(block_text: str) -> str:
    return re.sub(r"\s+", "", block_text)


def _int_to_roman(n: int) -> str:
    if n <= 0:
        return str(n)
    vals = [
        (1000, "M"), (900, "CM"), (500, "D"), (400, "CD"),
        (100, "C"), (90, "XC"), (50, "L"), (40, "XL"),
        (10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I"),
    ]
    out = []
    rem = int(n)
    for v, sym in vals:
        while rem >= v:
            out.append(sym)
            rem -= v
    return "".join(out)


def build_label_map(tex_body: str, is_ieee: bool = False) -> dict:
    labels = {}
    eq_queue = {}  # block-key -> [ [row numbers...], ... ] consumed in document order by the emitter
    ch_num = sec_num = sub_num = subsub_num = fig_num = tab_num = eq_num = 0
    is_report = bool(re.search(r"\\chapter\s*(?:\[[^\]]*\])?\{", tex_body))

    events = []
    for m in re.finditer(r"\\chapter(?!\*)\s*(?:\[[^\]]*\])?\{", tex_body):
        events.append((m.start(), "chapter", ""))
    for m in re.finditer(r"\\section(?!\*)\s*(?:\[[^\]]*\])?\{", tex_body):
        events.append((m.start(), "section", ""))
    for m in re.finditer(r"\\subsection(?!\*)\s*(?:\[[^\]]*\])?\{", tex_body):
        events.append((m.start(), "subsection", ""))
    for m in re.finditer(r"\\subsubsection(?!\*)\s*(?:\[[^\]]*\])?\{", tex_body):
        events.append((m.start(), "subsubsection", ""))
    for m in re.finditer(r"\\begin\{(figure\*?|table\*?|longtable|equation|align|gather|multline)\}", tex_body):
        env = m.group(1)
        end_m = re.search(r"\\end\{" + re.escape(env) + r"\}", tex_body[m.start():])
        blk = tex_body[m.start(): m.start() + (end_m.end() if end_m else 800)]
        trail = ""
        if end_m and env in ("equation", "align", "gather", "multline"):
            tail_txt = tex_body[m.start() + end_m.end(): m.start() + end_m.end() + 400]
            tm = re.match(r"(?:\s*(?:%[^\n]*)?\s*\\label\{[^}]+\})+", tail_txt)
            trail = tm.group(0) if tm else ""
        events.append((m.start(), env.rstrip("*"), (blk, trail)))
    for m in re.finditer(r"\\label\{([^}]+)\}", tex_body):
        # any label not claimed by a figure/table/equation env resolves to its enclosing heading number
        events.append((m.start(), "sec_label", m.group(1)))

    events.sort(key=lambda x: x[0])
    head_lvl = ""
    for _, kind, payload in events:
        if kind == "chapter":
            ch_num += 1
            sec_num = sub_num = subsub_num = fig_num = tab_num = eq_num = 0
            head_lvl = "chapter"
        elif kind == "section":
            sec_num += 1
            sub_num = subsub_num = 0
            head_lvl = "section"
        elif kind == "subsection":
            sub_num += 1
            subsub_num = 0
            head_lvl = "subsection"
        elif kind == "subsubsection":
            subsub_num += 1
            head_lvl = "subsubsection"
        elif kind == "sec_label":
            if payload.startswith("ch:") or payload.startswith("part:") or (head_lvl == "chapter" and is_report):
                labels.setdefault(payload, str(ch_num))
            elif head_lvl == "subsubsection":
                labels.setdefault(payload, f"{ch_num}.{sec_num}.{sub_num}.{subsub_num}" if is_report else f"{sec_num}.{sub_num}.{subsub_num}")
            elif payload.startswith("subsec:") or head_lvl == "subsection":
                sub_lbl = f"{_int_to_roman(sec_num)}-{chr(65 + ((max(1, sub_num) - 1) % 26))}" if (is_ieee and not is_report) else f"{sec_num}.{sub_num}"
                labels.setdefault(payload, f"{ch_num}.{sec_num}.{sub_num}" if is_report else sub_lbl)
            else:
                sec_lbl = _int_to_roman(sec_num) if (is_ieee and not is_report) else str(sec_num)
                labels.setdefault(payload, f"{ch_num}.{sec_num}" if is_report else sec_lbl)
        elif kind == "figure":
            fig_num += 1
            for lm in re.finditer(r"\\label\{([^}]+)\}", payload[0]):
                labels[lm.group(1)] = f"{ch_num}.{fig_num}" if (is_report and ch_num > 0) else str(fig_num)
        elif kind in ("table", "longtable"):
            tab_num += 1
            for lm in re.finditer(r"\\label\{([^}]+)\}", payload[0]):
                labels[lm.group(1)] = f"{ch_num}.{tab_num}" if (is_report and ch_num > 0) else str(tab_num)
        elif kind in ("equation", "align", "gather", "multline"):
            blk, trail = payload
            mi = re.match(r"\\begin\{" + kind + r"\}([\s\S]*)\\end\{" + kind + r"\}$", blk)
            inner = mi.group(1) if mi else blk
            rows = split_equation_rows(kind, inner)
            nums, last = [], ""
            for rl in rows:
                if re.search(r"\\(?:nonumber|notag)\b", rl):
                    nums.append("")
                    continue
                eq_num += 1
                last = f"{ch_num}.{eq_num}" if (is_report and ch_num > 0) else str(eq_num)
                nums.append(last)
                for lb in re.findall(r"\\label\{([^}]+)\}", rl):
                    labels[lb] = last
            for lb in re.findall(r"\\label\{([^}]+)\}", trail):
                if last:
                    labels[lb] = last
            eq_queue.setdefault(eq_block_key(blk), []).append(nums)
    labels["__eq_queue__"] = eq_queue
    return labels


def resolve_figure_png(fig_ref: str, proj_dir: str, scratch_dir: str) -> str:
    stem = os.path.splitext(os.path.basename(fig_ref))[0]
    rel_dir = os.path.dirname(fig_ref)
    cands = [
        os.path.join(proj_dir, fig_ref),
        os.path.join(proj_dir, fig_ref + ".png"),
        os.path.join(proj_dir, fig_ref + ".pdf"),
        os.path.join(proj_dir, rel_dir, stem + ".png") if rel_dir else "",
        os.path.join(proj_dir, "figures", "secondary_data", stem + ".png"),
        os.path.join(proj_dir, "figures", "secondary_data", stem + ".pdf"),
        os.path.join(proj_dir, "figures", "slide_png", stem + ".png"),
        os.path.join(proj_dir, "figures", stem + ".png"),
        os.path.join(proj_dir, "figures", stem + ".pdf"),
        os.path.join(proj_dir, "figures_clean", stem + ".pdf"),
        os.path.join(proj_dir, stem + ".png"),
        os.path.join(proj_dir, stem + ".pdf"),
    ]
    for cand in cands:
        if cand and os.path.isfile(cand):
            if cand.lower().endswith((".png", ".jpg", ".jpeg")):
                return cand
            if cand.lower().endswith(".pdf"):
                os.makedirs(scratch_dir, exist_ok=True)
                out_png = os.path.join(scratch_dir, stem + "_docx260.png")
                doc = fitz.open(cand)
                pix = doc[0].get_pixmap(dpi=260, alpha=False)
                pix.save(out_png)
                doc.close()
                return out_png
    return ""


def add_page_number_field(run):
    """Insert a real Word PAGE field (begin / instrText / separate / cached '1' / end as distinct runs)."""
    from copy import deepcopy
    p_el = run._r.getparent()
    rpr = run._r.find(qn("w:rPr"))

    def _mk(child_xml):
        r_el = OxmlElement("w:r")
        if rpr is not None:
            r_el.append(deepcopy(rpr))
        r_el.append(parse_xml(child_xml % nsdecls("w")))
        return r_el

    seq = [
        _mk('<w:fldChar %s w:fldCharType="begin"/>'),
        _mk('<w:instrText %s xml:space="preserve"> PAGE </w:instrText>'),
        _mk('<w:fldChar %s w:fldCharType="separate"/>'),
        _mk('<w:t %s>1</w:t>'),
        _mk('<w:fldChar %s w:fldCharType="end"/>'),
    ]
    anchor = run._r
    for el in seq:
        anchor.addnext(el)
        anchor = el


def _add_toc_dotted_right_tab(el_with_ppr):
    """Attach a right-aligned dotted tab leader at 9350 dxa (6.49 in) onto a style or paragraph element."""
    pPr = el_with_ppr.get_or_add_pPr()
    for old_tabs in pPr.findall(qn("w:tabs")):
        pPr.remove(old_tabs)
    pPr.append(parse_xml(
        f'<w:tabs {nsdecls("w")}><w:tab w:val="right" w:leader="dot" w:pos="9350"/></w:tabs>'
    ))


def _ensure_toc_styles(doc, pal: dict):
    """Create Word built-in 'toc 1/2/3' paragraph styles (Times New Roman, Royal ink, dotted tab leaders) used by TOC."""
    from docx.enum.style import WD_STYLE_TYPE
    out = {}
    for lvl, (ind, bold) in {1: (0.0, True), 2: (0.30, False), 3: (0.60, False)}.items():
        name = f"toc {lvl}"
        try:
            st = doc.styles[name]
        except KeyError:
            st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
            st.base_style = doc.styles["Normal"]
        st.font.name = "Times New Roman"
        st.font.size = Pt(14.0)
        st.font.bold = bold
        st.font.color.rgb = pal["navy"] if lvl == 1 else pal["ink"]
        st.paragraph_format.left_indent = Inches(ind)
        st.paragraph_format.space_before = Pt(4 if lvl == 1 else 0)
        st.paragraph_format.space_after = Pt(2)
        st.paragraph_format.line_spacing = 1.15
        _add_toc_dotted_right_tab(st.element)
        out[lvl] = st
    return out


def add_real_toc_field(doc, entries: list, pal: dict, math_col, title_runs_fn=None):
    """Emit a REAL Word TOC field (TOC \\o "1-3" \\h \\z \\u) pre-populated with cached heading entries + dotted leaders.
    Combined with <w:updateFields w:val="true"/> in word/settings.xml, Word refreshes page numbers on open."""
    styles = _ensure_toc_styles(doc, pal)

    def _fld(p, ftype, dirty=False):
        r = p.add_run()
        el = parse_xml('<w:fldChar %s w:fldCharType="%s"%s/>' % (nsdecls("w"), ftype, ' w:dirty="true"' if dirty else ""))
        r._r.append(el)

    first = doc.add_paragraph(style=styles[1])
    _add_toc_dotted_right_tab(first._p)
    _fld(first, "begin", dirty=True)
    r_i = first.add_run()
    r_i._r.append(parse_xml('<w:instrText %s xml:space="preserve"> TOC \\o "1-3" \\h \\z \\u </w:instrText>' % nsdecls("w")))
    _fld(first, "separate")
    cur = first
    shown = entries if entries else [(1, "Right-click and choose Update Field to build the table of contents.")]
    for i, (lvl, marked) in enumerate(shown):
        if i > 0:
            cur = doc.add_paragraph(style=styles[min(3, max(1, lvl))])
        else:
            cur.style = styles[min(3, max(1, lvl))]
        _add_toc_dotted_right_tab(cur._p)
        emit_rich_runs(cur, marked, pal, math_col, base_pt=13.0, base_bold=(lvl == 1),
                       base_color=(pal["navy"] if lvl == 1 else pal["ink"]))
    _fld(cur, "end")
    return cur


def sanitize_docx_zero_black(docx_path: str, ink_hex: str):
    buf = io.BytesIO()
    with zipfile.ZipFile(docx_path, "r") as zin:
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename.endswith(".xml"):
                    txt = data.decode("utf-8")
                    txt = re.sub(r'w:val="000000"', f'w:val="{ink_hex}"', txt, flags=re.I)
                    txt = re.sub(r'w:color="000000"', f'w:color="{ink_hex}"', txt, flags=re.I)
                    txt = re.sub(r'w:color="auto"', f'w:color="{ink_hex}"', txt, flags=re.I)
                    txt = re.sub(r'w:fill="000000"', f'w:fill="{ink_hex}"', txt, flags=re.I)
                    txt = re.sub(r'(?<!w:)val="000000"', f'val="{ink_hex}"', txt, flags=re.I)
                    txt = re.sub(r'lastClr="000000"', f'lastClr="{ink_hex}"', txt, flags=re.I)
                    data = txt.encode("utf-8")
                zout.writestr(item, data)
    with open(docx_path, "wb") as f:
        f.write(buf.getvalue())


def _unwrap_iffileexists(s: str, proj_dir: str) -> str:
    """Resolve \\IfFileExists{file}{then}{else} cleanly so the filename argument never leaks into prose."""
    out, i = [], 0
    pat = re.compile(r"\\IfFileExists\s*\{")
    while True:
        m = pat.search(s, i)
        if not m:
            out.append(s[i:])
            break
        out.append(s[i : m.start()])
        b1 = s.find("{", m.start())
        fn, p1 = extract_balanced(s, b1)
        while p1 < len(s) and s[p1].isspace(): p1 += 1
        then_b, p2 = extract_balanced(s, p1) if (p1 < len(s) and s[p1] == "{") else ("", p1)
        while p2 < len(s) and s[p2].isspace(): p2 += 1
        else_b, p3 = extract_balanced(s, p2) if (p2 < len(s) and s[p2] == "{") else ("", p2)
        exists = os.path.isfile(os.path.join(proj_dir, fn.strip()))
        out.append(then_b if exists else else_b)
        i = p3
    return "".join(out)


def _extract_titlepage_lines(tp_tex: str, macros: dict, proj_dir: str, scratch_dir: str) -> list:
    """Parse an arbitrary LaTeX \\begin{titlepage}...\\end{titlepage} cleanly while preserving brace-scoped
    size (\\Large/\\large/\\Huge), bold (\\bfseries/\\textbf), color (\\color{secondary|primary}), and vertical gaps
    across \\\\ line breaks so multi-line titles stay uniformly bold and styled."""
    inner = _unwrap_iffileexists(tp_tex, proj_dir)
    inner = re.sub(r"(?<!\\)%[^\n]*", "", inner)
    inner = re.sub(r"\\begin\{titlepage\}|\\end\{titlepage\}", "", inner)
    inner = re.sub(r"\\begin\{center\}|\\end\{center\}", "\n", inner)

    # Walk character-by-character tracking brace-scoped font size, bold, and color across \\ and blank lines
    state_stack = [{"sz": 14.0, "bold": False, "col": "ink"}]
    segs = []
    cur = []
    seg_state = None
    gap_before = 4.0
    i, n = 0, len(inner)
    while i < n:
        if inner[i] == "{":
            state_stack.append(dict(state_stack[-1]))
            cur.append("{")
            i += 1
            continue
        if inner[i] == "}":
            cur.append("}")
            if len(state_stack) > 1:
                state_stack.pop()
            i += 1
            continue
        # Detect \\ linebreaks with optional [0.55cm] spacing
        m_br = re.match(r"\\\\\*?(?:\s*\[([^\]]*)\])?", inner[i:])
        if m_br:
            segs.append(("".join(cur), dict(seg_state or state_stack[-1]), gap_before))
            cur = []
            seg_state = None
            sp_opt = (m_br.group(1) or "").strip()
            gap_before = 10.0 if ("0.5" in sp_opt or "0.6" in sp_opt or "0.45" in sp_opt) else 3.0
            i += m_br.end()
            continue
        # Detect blank paragraph break
        m_par = re.match(r"\n\s*\n+", inner[i:])
        if m_par:
            segs.append(("".join(cur), dict(seg_state or state_stack[-1]), gap_before))
            cur = []
            seg_state = None
            gap_before = 8.0
            i += m_par.end()
            continue
        # Update active group styling when encountering declarations
        m_cmd = re.match(r"\\([A-Za-z]+)\*?(?:\s*\{([^}]*)\})?", inner[i:])
        if m_cmd:
            cname = m_cmd.group(1)
            carg = (m_cmd.group(2) or "").strip()
            top = state_stack[-1]
            if cname in ("Huge", "huge"):
                top["sz"], top["bold"] = 19.5, True
            elif cname in ("LARGE", "Large"):
                top["sz"], top["bold"] = 17.0, True
            elif cname == "large":
                top["sz"] = 15.0
            elif cname == "normalsize":
                top["sz"] = 14.0
            elif cname == "bfseries":
                top["bold"] = True
            elif cname == "mdseries":
                top["bold"] = False
            elif cname == "color":
                if "secondary" in carg or "crimson" in carg:
                    top["col"] = "crimson"
                elif "primary" in carg or "navy" in carg:
                    top["col"] = "navy"
                else:
                    top["col"] = "ink"
            elif cname == "vfill":
                gap_before = max(gap_before, 18.0)
            elif cname == "vspace":
                if "1." in carg or "0.8" in carg or "0.9" in carg:
                    gap_before = max(gap_before, 14.0)
                elif "0.6" in carg or "0.5" in carg:
                    gap_before = max(gap_before, 10.0)
        elif not inner[i].isspace() and seg_state is None:
            seg_state = dict(state_stack[-1])
        cur.append(inner[i])
        i += 1
    if "".join(cur).strip():
        segs.append(("".join(cur), dict(seg_state or state_stack[-1]), gap_before))

    items = []
    pending_gap = 0.0
    for raw_c, st, g_bef in segs:
        c = raw_c.strip()
        pending_gap = max(pending_gap, g_bef)
        if not c:
            continue
        m_img = re.search(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", c)
        if m_img:
            p = resolve_figure_png(m_img.group(1), proj_dir, scratch_dir)
            if p:
                items.append(("img", p, 1.30, False, "ink", max(10.0, pending_gap)))
                pending_gap = 4.0
            c = re.sub(r"\\includegraphics(?:\[[^\]]*\])?\{[^}]+\}", "", c).strip()
            if not c:
                continue
        sz = st["sz"]
        is_b = st["bold"] or ("\\textbf" in c) or ("\\bfseries" in c)
        col_k = st["col"]
        if "\\color{secondary}" in c:
            col_k = "crimson"
        elif "\\color{primary}" in c or "\\color{iitgnavy}" in c or (is_b and sz >= 16.5 and col_k == "ink"):
            col_k = "navy"
        txt = strip_sentinel_tokens(preprocess_inline_to_tokens(c, macros, {}, {}))
        if txt and len(txt) > 1:
            items.append(("text", txt, sz, is_b, col_k, pending_gap))
            pending_gap = 2.0
    return items


# ----------------------------------------------------------------------------
# Master Export Engine (Two-Pass: Parse & Collect Math -> Batch OMML -> Emit)
# ----------------------------------------------------------------------------
def export_tex_target_to_docx(proj_dir: str, target_rel: str, out_docx_path: str, bbl_path: str = ""):
    tex_abs = os.path.join(proj_dir, target_rel)
    merged = expand_inputs(tex_abs, proj_dir)
    macros = load_macros(proj_dir, merged)

    # Respect explicit pure-black monochrome directive (e.g. Rahul Dev MTP),
    # otherwise enforce Royal Academic Palette (strictly zero #000000 pure black in OOXML).
    is_explicit_black = bool(
        re.search(r"\\definecolor\{primary\}\{RGB\}\{0\s*,\s*0\s*,\s*0\}", merged)
        and re.search(r"\\definecolor\{docink\}\{RGB\}\{0\s*,\s*0\s*,\s*0\}", merged)
    )
    pal = BLACK_PALETTE if is_explicit_black else ROYAL_PALETTE
    suppress_header = bool(re.search(r"\\pagestyle\{plain\}", merged)) and not bool(re.search(r"\\pagestyle\{fancy\}", merged))

    body_m = re.search(r"\\begin\{document\}([\s\S]*?)\\end\{document\}", merged)
    body = body_m.group(1) if body_m else merged

    doc_title_raw = find_cmd_arg(body, r"\\title") or find_cmd_arg(merged, r"\\title") or macros.get("\\mtpTitle", "")
    if not doc_title_raw:
        m_pt = re.search(r"pdftitle\s*=\s*\{([^}]+)\}", merged)
        if m_pt:
            doc_title_raw = m_pt.group(1).split(":")[0].strip()
        elif "State-of-the-Art Seminar Report" in body:
            doc_title_raw = "State-of-the-Art Seminar Report"
        else:
            doc_title_raw = re.sub(r"\s*\(Overleaf\)\s*", "", os.path.basename(proj_dir), flags=re.I).strip()
    doc_author_raw = find_cmd_arg(body, r"\\author") or find_cmd_arg(merged, r"\\author")
    has_iitg_authors = ("\\iitgauthors" in body)

    # Strip inline \title{...}, \author{...}, \date{...}, \begin{thebibliography}... from body so they never duplicate!
    bib_cand = ""
    tex_dir = os.path.dirname(tex_abs)
    for m_bib in re.finditer(r"\\(?:bibliography|addbibresource)\{([^}]+)\}", merged):
        for raw_bn in m_bib.group(1).split(","):
            bn = raw_bn.strip()
            if not bn:
                continue
            if not bn.lower().endswith(".bib"):
                bn += ".bib"
            for base_d in (proj_dir, tex_dir):
                cand_b = os.path.join(base_d, bn)
                if os.path.isfile(cand_b):
                    bib_cand = cand_b
                    break
            if bib_cand:
                break
        if bib_cand:
            break
    if not bib_cand:
        for bf in ("references.bib", "refs.bib", "references_canonical.bib"):
            if os.path.isfile(os.path.join(proj_dir, bf)):
                bib_cand = os.path.join(proj_dir, bf)
                break
    if not bib_cand:
        any_bibs = sorted(glob.glob(os.path.join(proj_dir, "*.bib")))
        if any_bibs:
            bib_cand = any_bibs[0]

    if not bbl_path or not os.path.isfile(bbl_path):
        stem = os.path.splitext(os.path.basename(target_rel))[0]
        norm_rel = (target_rel or "main.tex").replace("\\", "/").lstrip("/")
        slug_stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", stem)[:40] or "doc"
        slug = "%s_%s" % (slug_stem, hashlib.sha1(norm_rel.encode("utf-8")).hexdigest()[:10])
        bbl_cands = [
            os.path.join(proj_dir, ".texpad", "output", slug, stem + ".bbl"),
            os.path.join(proj_dir, ".texpad", "out", stem, stem + ".bbl"),
            os.path.join(proj_dir, stem + ".bbl"),
            os.path.join(tex_dir, stem + ".bbl"),
            os.path.join(proj_dir, ".texpad", "output", stem, stem + ".bbl"),
        ]
        bbl_cands.extend(sorted(glob.glob(os.path.join(proj_dir, ".texpad", "output", "*", stem + ".bbl"))))
        bbl_cands.extend(sorted(glob.glob(os.path.join(proj_dir, ".texpad", "out", "*", stem + ".bbl"))))
        existing_bbls = [p for p in bbl_cands if os.path.isfile(p)]
        if existing_bbls:
            bbl_path = max(existing_bbls, key=lambda p: os.path.getmtime(p))

    cite_map, bib_entries = parse_bib_keys_order(body, bbl_path, bib_cand, macros)
    is_ieee_doc = bool(re.search(r"\\documentclass(?:\[[^\]]*\])?\{IEEEtran\}", merged))
    label_map = build_label_map(body, is_ieee=is_ieee_doc)

    # Clean non-body blocks from main stream
    body = _unwrap_iffileexists(body, proj_dir)
    body = re.sub(r"\\setbox\\strutbox\s*=\s*\\hbox\{[^{}]*\}", "", body)
    body = re.sub(r"\\begin\{thebibliography\}[\s\S]*?\\end\{thebibliography\}", "", body)
    body = re.sub(r"\\begin\{tikzpicture\}[\s\S]*?\\end\{tikzpicture\}", "", body)
    body = strip_cmd_with_args(body, "title", 1)
    body = strip_cmd_with_args(body, "author", 1)
    body = strip_cmd_with_args(body, "date", 1)

    # Expand \qa{Q}{Title}{Answer} if present
    out_qa, idx_q = [], 0
    while True:
        mq = re.search(r"\\qa\s*\{", body[idx_q:])
        if not mq:
            out_qa.append(body[idx_q:])
            break
        p0 = idx_q + mq.start()
        out_qa.append(body[idx_q:p0])
        a1, p1 = extract_balanced(body, body.find("{", p0))
        while p1 < len(body) and body[p1].isspace(): p1 += 1
        a2, p2 = extract_balanced(body, p1)
        while p2 < len(body) and body[p2].isspace(): p2 += 1
        a3, p3 = extract_balanced(body, p2)
        out_qa.append(f"\n\\subsection*{{{a1}. {a2}}}\n\\textbf{{Answer:}} {a3}\n")
        idx_q = p3
    body = "".join(out_qa)

    # Expand \authorguide{Section}{Guidance} if present
    body = replace_2arg_macro(
        body,
        "authorguide",
        lambda sec_l, g_txt: f"\n\\begin{{quote}}\\textbf{{[Author Drafting Guide — {sec_l}: Write Narrative in Your Own Words]}} {g_txt}\\end{{quote}}\n",
    )

    # Normalize \[ ... \] and $$ ... $$ display math into \begin{equation*}...\end{equation*}
    body = re.sub(r"(?<!\\)\\\[([\s\S]*?)(?<!\\)\\\]", r"\\begin{equation*}\1\\end{equation*}", body)
    body = re.sub(r"\$\$([\s\S]*?)\$\$", r"\\begin{equation*}\1\\end{equation*}", body)

    scratch_img_dir = os.path.join(proj_dir, ".texpad", "docx_imgs")
    is_report = bool(re.search(r"\\chapter\{", body))
    math_col = MathCollector(macros)

    # ------------------------------------------------------------------------
    # PASS 1: Parse document into structured IR while collecting ALL math!
    # ------------------------------------------------------------------------
    ir_blocks = []

    if "\\maketitle" in body:
        body = body.replace("\\maketitle", "").replace("\\iitgauthors", "")
        t_marked = preprocess_inline_to_tokens(doc_title_raw, macros, cite_map, label_map, math_col)
        if has_iitg_authors:
            au_lines = [
                ("Arpan Nishu⟪SUP:1,†⟫ and Nanda Kishore⟪SUP:2,‡⟫", 15.0, True, "navy"),
                ("⟪SUP:1⟫Department of Biosciences and Bioengineering, Indian Institute of Technology Guwahati, Guwahati 781039, Assam, India; ⟪SUP:+⟫corresponding author's mail: n.arpan@iitg.ac.in", 14.0, False, "ink"),
                ("⟪SUP:2⟫Department of Chemical Engineering, Indian Institute of Technology Guwahati, Guwahati 781039, Assam, India; ⟪SUP:#⟫corresponding author's mail: nkishore@iitg.ac.in", 14.0, False, "ink"),
            ]
        elif doc_author_raw:
            thanks_notes = []
            idx_th = 0
            while True:
                m_th = re.search(r"\\thanks\s*\{", doc_author_raw[idx_th:])
                if not m_th:
                    break
                th_val, next_th = extract_balanced(doc_author_raw, idx_th + m_th.end() - 1)
                thanks_notes.append(strip_sentinel_tokens(preprocess_inline_to_tokens(th_val, macros, {}, {})).strip())
                idx_th = next_th
            clean_au_src = strip_cmd_with_args(doc_author_raw, "thanks", 1)
            au_head = strip_sentinel_tokens(preprocess_inline_to_tokens(clean_au_src, macros, {}, {})).strip()
            au_lines = [(au_head, 14.5, True, "navy")] if au_head else []
            for tn in thanks_notes:
                if tn:
                    au_lines.append((tn, 14.0, False, "ink"))
        else:
            au_lines = []
        ir_blocks.append(("maketitle", t_marked, au_lines))

    token_re = re.compile(
        r"(\\begin\{titlepage\}[\s\S]*?\\end\{titlepage\}"
        r"|\\begin\{abstract\}[\s\S]*?\\end\{abstract\}"
        r"|\\begin\{IEEEkeywords\}[\s\S]*?\\end\{IEEEkeywords\}"
        r"|\\begin\{table\*?\}[\s\S]*?\\end\{table\*?\}"
        r"|\\begin\{longtable\}[\s\S]*?\\end\{longtable\}"
        r"|\\begin\{tabularx?\}[\s\S]*?\\end\{tabularx?\}"
        r"|\\begin\{figure\*?\}[\s\S]*?\\end\{figure\*?\}"
        r"|\\begin\{equation\*?\}[\s\S]*?\\end\{equation\*?\}"
        r"|\\begin\{align\*?\}[\s\S]*?\\end\{align\*?\}"
        r"|\\begin\{gather\*?\}[\s\S]*?\\end\{gather\*?\}"
        r"|\\begin\{multline\*?\}[\s\S]*?\\end\{multline\*?\}"
        r"|\\begin\{itemize\}[\s\S]*?\\end\{itemize\}"
        r"|\\begin\{enumerate\}[\s\S]*?\\end\{enumerate\}"
        r"|\\begin\{description\}[\s\S]*?\\end\{description\}"
        r"|\\begin\{quote\}[\s\S]*?\\end\{quote\}"
        r"|\{\s*(?:\\color\{[^}]*\}\s*)?\\hrule(?:\s+(?:height|width|depth)\s+[^\n}]+)?\s*\}"
        r"|\\hrule(?:\s+(?:height|width|depth)\s+(?:[0-9.]+\s*(?:pt|mm|cm|in|em|ex|bp|pc|dd|sp)|\\[A-Za-z]+))+"
        r"|\\chapter\*?(?:\[[^\]]*\])?\{(?:[^{}]|\{[^{}]*\})*\}"
        r"|\\section\*?(?:\[[^\]]*\])?\{(?:[^{}]|\{[^{}]*\})*\}"
        r"|\\subsection\*?(?:\[[^\]]*\])?\{(?:[^{}]|\{[^{}]*\})*\}"
        r"|\\subsubsection\*?(?:\[[^\]]*\])?\{(?:[^{}]|\{[^{}]*\})*\}"
        r"|\\tableofcontents\b"
        r"|\\listoffigures\b"
        r"|\\listoftables\b)"
    )

    ch_idx = sec_idx = sub_idx = subsub_idx = eq_fallback_idx = 0

    def _eq_block_lines(t_env: str) -> list:
        """Convert one \\begin{equation|align|gather|multline}[*] ... \\end{...} string into (omml_id, number) rows."""
        nonlocal eq_fallback_idx
        m_e = re.match(r"\\begin\{(equation|align|gather|multline)(\*?)\}([\s\S]*)\\end\{\1\2\}$", t_env.strip())
        if not m_e:
            return []
        env_name, starred, inner_eq = m_e.group(1), bool(m_e.group(2)), m_e.group(3)
        raw_lines = split_equation_rows(env_name, inner_eq)
        out_lines = []
        q_nums = None
        if not starred:
            q_list = (label_map.get("__eq_queue__") or {}).get(eq_block_key(t_env.strip()))
            if q_list:
                q_nums = q_list.pop(0)
        for row_i, rl in enumerate(raw_lines):
            lm = re.search(r"\\label\{([^}]+)\}", rl)
            no_num = starred or bool(re.search(r"\\(?:nonumber|notag)\b", rl))
            if q_nums is not None and row_i < len(q_nums):
                enum = q_nums[row_i]
            elif lm:
                enum = label_map.get(lm.group(1), "")
            elif not no_num:
                eq_fallback_idx += 1
                enum = f"{ch_idx}.{eq_fallback_idx}" if (is_report and ch_idx > 0) else str(eq_fallback_idx)
            else:
                enum = ""
            clean_rl = re.sub(r"\\(?:label|nonumber|notag)\*?(?:\{[^}]*\})?", "", rl).strip()
            # Unwrap \begin{aligned|split}...\end{aligned|split} inside single-numbered equations
            # so continuation lines starting with '&=' never render as red missing-operand glyphs in LibreOffice.
            m_al = re.match(r"\\begin\{(aligned|split)\}(?:\[[^\]]*\])?([\s\S]*?)\\end\{\1\}$", clean_rl)
            if m_al and "\\\\" in m_al.group(2) and "\\begin{cases}" not in m_al.group(2):
                sub_rows = [sr.replace("&", " ").strip() for sr in re.split(r"\\\\(?:\[[^\]]*\])?", m_al.group(2)) if sr.replace("&", " ").strip()]
                for s_i, sr in enumerate(sub_rows):
                    lead_op, sr_expr = split_leading_relation(sr)
                    mid = math_col.add(sr_expr, is_display=True)
                    out_lines.append((mid, enum if s_i == 0 else "", lead_op))
                continue
            clean_rl = clean_rl.replace("&", " ").strip()
            if clean_rl:
                lead_op, clean_rl = split_leading_relation(clean_rl)
                mid = math_col.add(clean_rl, is_display=True)
                out_lines.append((mid, enum, lead_op))
        return out_lines

    _disp_env_re = re.compile(r"\\begin\{(equation|align|gather|multline)(\*?)\}[\s\S]*?\\end\{\1\2\}")

    def _split_display_envs(txt: str) -> list:
        segs, pos = [], 0
        for me in _disp_env_re.finditer(txt):
            segs.append(("text", txt[pos:me.start()]))
            segs.append(("env", me.group(0)))
            pos = me.end()
        segs.append(("text", txt[pos:]))
        return segs

    for tok in token_re.split(body):
        t = tok.strip()
        if not t:
            continue

        if t == "\\tableofcontents":
            ir_blocks.append(("toc",))
            continue
        if t == "\\listoffigures":
            ir_blocks.append(("lof",))
            continue
        if t == "\\listoftables":
            ir_blocks.append(("lot",))
            continue

        if re.match(r"^(?:\{\s*(?:\\color\{[^}]*\}\s*)?)?\\hrule\b", t):
            ir_blocks.append(("hrule",))
            continue

        if t.startswith("\\begin{titlepage}"):
            tp_items = _extract_titlepage_lines(t, macros, proj_dir, scratch_img_dir)
            ir_blocks.append(("titlepage", tp_items))
            continue

        if t.startswith("\\begin{abstract}"):
            ab_inner = re.sub(r"\\begin\{abstract\}|\\end\{abstract\}", "", t).strip()
            ab_paras = [preprocess_inline_to_tokens(rp, macros, cite_map, label_map, math_col)
                        for rp in re.split(r"\n\s*\n", ab_inner) if rp.strip()]
            ir_blocks.append(("abstract", [x for x in ab_paras if x]))
            continue

        if t.startswith("\\begin{IEEEkeywords}"):
            kw_inner = re.sub(r"\\begin\{IEEEkeywords\}|\\end\{IEEEkeywords\}", "", t).strip()
            ir_blocks.append(("keywords", preprocess_inline_to_tokens(kw_inner, macros, cite_map, label_map, math_col)))
            continue

        m_ch = re.match(r"\\chapter(\*?)(?:\[[^\]]*\])?\{([\s\S]*)\}$", t)
        if m_ch:
            starred = bool(m_ch.group(1))
            ttl = preprocess_inline_to_tokens(m_ch.group(2), macros, cite_map, label_map, math_col)
            if not starred:
                ch_idx += 1
                sec_idx = sub_idx = 0
                ir_blocks.append(("heading", 1, f"Chapter {ch_idx}: {ttl}", True))
            else:
                ir_blocks.append(("heading", 1, ttl, ch_idx > 0 or len(ir_blocks) > 1))
            continue

        m_sec = re.match(r"\\section(\*?)(?:\[[^\]]*\])?\{([\s\S]*)\}$", t)
        if m_sec:
            starred = bool(m_sec.group(1))
            ttl = preprocess_inline_to_tokens(m_sec.group(2), macros, cite_map, label_map, math_col)
            if not starred:
                sec_idx += 1
                sub_idx = subsub_idx = 0
                if is_report and ch_idx > 0:
                    prefix = f"{ch_idx}.{sec_idx}  "
                elif is_ieee_doc:
                    prefix = f"{_int_to_roman(sec_idx)}.  "
                else:
                    prefix = f"{sec_idx}.  "
            else:
                prefix = ""
            lvl = 2 if is_report else 1
            ir_blocks.append(("heading", lvl, prefix + ttl, False))
            continue

        m_sub = re.match(r"\\(sub)?subsection(\*?)(?:\[[^\]]*\])?\{([\s\S]*)\}$", t)
        if m_sub:
            is_subsub = bool(m_sub.group(1))
            starred = bool(m_sub.group(2))
            ttl = preprocess_inline_to_tokens(m_sub.group(3), macros, cite_map, label_map, math_col)
            if not starred and not is_subsub:
                sub_idx += 1
                subsub_idx = 0
                if is_report and ch_idx > 0:
                    prefix = f"{ch_idx}.{sec_idx}.{sub_idx}  "
                elif is_ieee_doc:
                    prefix = f"{chr(65 + ((sub_idx - 1) % 26))}.  "
                else:
                    prefix = f"{sec_idx}.{sub_idx}  "
            elif not starred and is_subsub:
                subsub_idx += 1
                if is_report and ch_idx > 0:
                    prefix = f"{ch_idx}.{sec_idx}.{sub_idx}.{subsub_idx}  "
                elif is_ieee_doc:
                    prefix = f"{subsub_idx})  "
                else:
                    prefix = f"{sec_idx}.{sub_idx}.{subsub_idx}  "
            else:
                prefix = ""
            lvl = 3 if (is_report or is_subsub) else 2
            ir_blocks.append(("heading", lvl, prefix + ttl, False))
            continue

        if t.startswith("\\begin{table") or t.startswith("\\begin{longtable}") or t.startswith("\\begin{tabular"):
            cap_raw = find_cmd_arg(t, r"\\caption")
            lbl_m = re.search(r"\\label\{([^}]+)\}", t)
            tnum = label_map.get(lbl_m.group(1), "") if lbl_m else ""
            cap_marked = (
                ((f"⟪BD:Table {tnum}:⟫ " if tnum else "⟪BD:Table:⟫ ") + preprocess_inline_to_tokens(cap_raw, macros, cite_map, label_map, math_col))
                if cap_raw else ""
            )
            inner = parse_tabular_body_balanced(t)
            if inner:
                inner = re.sub(r"\\(?:toprule|midrule|bottomrule|hline|endfirsthead|endhead|endfoot|endlastfoot|tabularnewline)\b", " ", inner)
                inner = re.sub(r"\\cmidrule(?:\([^)]*\))?\{[^}]*\}", " ", inner)
                inner = re.sub(r"\\cline\{[^}]*\}", " ", inner)
                raw_rows = split_tabular_rows_balanced(inner)
                rows_spans = []
                for rr in raw_rows:
                    parsed_cells = parse_row_cells_with_spans(rr)
                    cells_m = [(preprocess_inline_to_tokens(ct, macros, cite_map, label_map, math_col), sp, cf, fg) for ct, sp, cf, fg in parsed_cells]
                    if any(strip_sentinel_tokens(ct).strip() or "⟪OMML:" in ct for ct, _, _, _ in cells_m):
                        rows_spans.append(cells_m)
                if rows_spans:
                    ir_blocks.append(("table", rows_spans, cap_marked))
            continue

        if t.startswith("\\begin{figure"):
            imgs = re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}", t)
            pngs = [resolve_figure_png(r, proj_dir, scratch_img_dir) for r in imgs]
            pngs = [p for p in pngs if p]
            cap_raw = find_cmd_arg(t, r"\\caption")
            lbl_m = re.search(r"\\label\{([^}]+)\}", t)
            fnum = label_map.get(lbl_m.group(1), "") if lbl_m else ""
            cap_marked = (
                ((f"⟪BD:Figure {fnum}:⟫ " if fnum else "⟪BD:Figure:⟫ ") + preprocess_inline_to_tokens(cap_raw, macros, cite_map, label_map, math_col))
                if cap_raw else ""
            )
            # Extract any standalone explanation placed INSIDE the figure block after \caption{...}
            expl_marked = ""
            m_cap = re.search(r"\\caption", t)
            if m_cap:
                p_c = m_cap.end()
                while p_c < len(t) and t[p_c].isspace(): p_c += 1
                if p_c < len(t) and t[p_c] == "[":
                    _, p_c = extract_balanced(t, p_c, "[", "]")
                    while p_c < len(t) and t[p_c].isspace(): p_c += 1
                if p_c < len(t) and t[p_c] == "{":
                    _, p_after_cap = extract_balanced(t, p_c, "{", "}")
                    tail = re.sub(r"\\end\{figure\*?\}[\s\S]*$", "", t[p_after_cap:])
                    tail = strip_cmd_with_args(tail, "label", 1)
                    tail = re.sub(r"\\includegraphics(?:\[[^\]]*\])?\{[^}]+\}", "", tail)
                    expl_cand = preprocess_inline_to_tokens(tail, macros, cite_map, label_map, math_col)
                    if len(strip_sentinel_tokens(expl_cand)) >= 20:
                        expl_marked = expl_cand
            if pngs or cap_marked:
                ir_blocks.append(("figure", pngs, cap_marked, expl_marked))
            continue

        if re.match(r"\\begin\{(equation|align|gather|multline)\*?\}", t) and _disp_env_re.fullmatch(t):
            eq_lines = _eq_block_lines(t)
            if eq_lines:
                ir_blocks.append(("equation", eq_lines))
            continue

        if t.startswith("\\begin{itemize}") or t.startswith("\\begin{enumerate}") or t.startswith("\\begin{description}"):
            is_enum = t.startswith("\\begin{enumerate}")
            is_desc = t.startswith("\\begin{description}")
            inner = re.sub(r"\\begin\{(?:itemize|enumerate|description)\}(?:\[[^\]]*\])?|\\end\{(?:itemize|enumerate|description)\}", "", t)
            raw_items = re.split(r"\\item\b", inner)[1:]
            parsed_items = []
            for idx_i, it in enumerate(raw_items, 1):
                it_s = it.strip()
                if not it_s:
                    continue
                if is_desc and it_s.startswith("["):
                    opt_lbl, p_rest = extract_balanced(it_s, 0, "[", "]")
                    lbl_m = preprocess_inline_to_tokens(opt_lbl, macros, cite_map, label_map, math_col)
                    pref = f"⟪BD:{lbl_m}:⟫ "
                    it_s = it_s[p_rest:]
                else:
                    if it_s.startswith("["):
                        _, p_rest = extract_balanced(it_s, 0, "[", "]")
                        it_s = it_s[p_rest:].strip()
                    pref = f"⟪BD:{idx_i}.⟫ " if is_enum else "⟪BD:•⟫ "
                segs = _split_display_envs(it_s)
                marked = preprocess_inline_to_tokens(segs[0][1], macros, cite_map, label_map, math_col)
                if marked or len(segs) == 1:
                    if marked:
                        parsed_items.append(pref + marked)
                else:
                    parsed_items.append(pref.rstrip())
                if len(segs) > 1:
                    # display math nested inside a list item: flush the list so far, emit real equation blocks
                    if parsed_items:
                        ir_blocks.append(("list", parsed_items))
                        parsed_items = []
                    for kind_s, val_s in segs[1:]:
                        if kind_s == "env":
                            el = _eq_block_lines(val_s)
                            if el:
                                ir_blocks.append(("equation", el))
                        else:
                            mk_s = preprocess_inline_to_tokens(val_s, macros, cite_map, label_map, math_col)
                            if strip_sentinel_tokens(mk_s).strip() or "⟪OMML:" in mk_s:
                                ir_blocks.append(("para", mk_s))
            if parsed_items:
                ir_blocks.append(("list", parsed_items))
            continue

        if t.startswith("\\begin{quote}"):
            q_in = re.sub(r"\\begin\{quote\}|\\end\{quote\}", "", t).strip()
            for kind_q, val_q in _split_display_envs(q_in):
                if kind_q == "env":
                    el_q = _eq_block_lines(val_q)
                    if el_q:
                        ir_blocks.append(("equation", el_q))
                    continue
                qm = preprocess_inline_to_tokens(val_q, macros, cite_map, label_map, math_col)
                if qm:
                    ir_blocks.append(("quote", qm))
            continue

        # Preserve pure-text \begin{center}...\end{center} title/banner blocks cleanly
        for seg_c in re.split(r"(\\begin\{center\}[\s\S]*?\\end\{center\})", t):
            if not seg_c.strip():
                continue
            if seg_c.startswith("\\begin{center}") and seg_c.endswith("\\end{center}") and "\\hfill" not in seg_c:
                c_inner = re.sub(r"^\\begin\{center\}|\\end\{center\}$", "", seg_c).strip()
                c_lines = []
                for cl in re.split(r"\\\\(?:\[[^\]]*\])?|\n\s*\n|\\par\b", c_inner):
                    cl_s = cl.strip()
                    if not cl_s:
                        continue
                    sz_c = 14.0
                    is_bc = "\\textbf" in cl_s or "\\bfseries" in cl_s
                    col_k = "crimson" if "\\color{secondary}" in cl_s else ("navy" if (is_bc or "\\color{primary}" in cl_s or "\\color{iitgnavy}" in cl_s) else "ink")
                    if "\\Huge" in cl_s or "\\huge" in cl_s:
                        sz_c, is_bc, col_k = 20.0, True, "navy"
                    elif "\\LARGE" in cl_s or "\\Large" in cl_s:
                        sz_c, is_bc = 17.5, True
                    elif "\\large" in cl_s:
                        sz_c = 15.0
                    cm = preprocess_inline_to_tokens(cl_s, macros, cite_map, label_map, math_col)
                    if strip_sentinel_tokens(cm).strip() or "⟪OMML:" in cm:
                        c_lines.append((cm, sz_c, is_bc, col_k))
                if c_lines:
                    ir_blocks.append(("center_banner", c_lines))
                continue

            # Detect paired \begin{minipage}...\end{minipage}\hfill\begin{minipage}...\end{minipage} signature blocks BEFORE stripping minipage tags!
            def _convert_minipage_sig(m_mp):
                l_body, r_body = m_mp.group(1), m_mp.group(2)
                l_rows = [x.strip() for x in re.split(r"\\\\(?:\[[^\]]*\])?|\n", l_body) if x.strip() and not re.match(r"^\\(?:raggedright|raggedleft|centering)$", x.strip())]
                r_rows = [x.strip() for x in re.split(r"\\\\(?:\[[^\]]*\])?|\n", r_body) if x.strip() and not re.match(r"^\\(?:raggedright|raggedleft|centering)$", x.strip())]
                n_r = max(len(l_rows), len(r_rows))
                paired = []
                for idx_r in range(n_r):
                    lv = re.sub(r"\\(?:raggedright|raggedleft)\b", "", l_rows[idx_r]).strip() if idx_r < len(l_rows) else ""
                    rv = re.sub(r"\\(?:raggedright|raggedleft)\b", "", r_rows[idx_r]).strip() if idx_r < len(r_rows) else ""
                    paired.append(f"{lv} \\hfill {rv}")
                return "\n\n" + "\\\\\n".join(paired) + "\n\n"

            seg_c_mp = re.sub(
                r"\\begin\{minipage\}(?:\[[^\]]*\])?\{[^}]*\}([\s\S]*?)\\end\{minipage\}\s*\\hfill\s*\\begin\{minipage\}(?:\[[^\]]*\])?\{[^}]*\}([\s\S]*?)\\end\{minipage\}",
                _convert_minipage_sig,
                seg_c,
            )

            # Standard prose paragraphs (plus \hfill left-right signature blocks)
            t_clean = re.sub(
                r"\\begin\{(?:center|minipage|flushleft|flushright|tcolorbox|algorithm\*?|algorithmic|subfigure)\}(?:\[[^\]]*\])?(?:\{[^}]*\})?"
                r"|\\end\{(?:center|minipage|flushleft|flushright|tcolorbox|algorithm\*?|algorithmic|subfigure)\}",
                "\n\n",
                seg_c_mp,
            )
            for raw_p in re.split(r"\n\s*\n", t_clean):
                if not raw_p.strip():
                    continue
                if "\\hfill" in raw_p:
                    sig_pairs = []
                    for s_ln in re.split(r"\\\\(?:\[[^\]]*\])?|\n", raw_p):
                        if "\\hfill" in s_ln:
                            lhs, rhs = s_ln.split("\\hfill", 1)
                            lm = preprocess_inline_to_tokens(lhs, macros, cite_map, label_map, math_col)
                            rm = preprocess_inline_to_tokens(rhs, macros, cite_map, label_map, math_col)
                            if strip_sentinel_tokens(lm).strip() or strip_sentinel_tokens(rm).strip():
                                sig_pairs.append((lm, rm))
                        else:
                            sm = preprocess_inline_to_tokens(s_ln, macros, cite_map, label_map, math_col)
                            if strip_sentinel_tokens(sm).strip():
                                sig_pairs.append((sm, ""))
                    if sig_pairs:
                        ir_blocks.append(("sig_lines", sig_pairs))
                    continue
                marked = preprocess_inline_to_tokens(raw_p, macros, cite_map, label_map, math_col)
                plain_check = strip_sentinel_tokens(marked).strip()
                if re.match(r"^List of Abbreviations\b", plain_check, flags=re.I) and len(plain_check) <= 60:
                    ir_blocks.append(("heading", 1, plain_check, True))
                    continue
                if (len(plain_check) > 1 or "⟪OMML:" in marked) and plain_check not in ("roman", "arabic", "plain", "fancy", "empty"):
                    ir_blocks.append(("para", marked))

    # ------------------------------------------------------------------------
    # PASS 2: Batch-compile ALL collected LaTeX math -> Native Word OMML!
    # ------------------------------------------------------------------------
    math_col.compile_all(pal["hex_navy"])

    # ------------------------------------------------------------------------
    # PASS 3: Emit Clean Publication-Grade Microsoft Word (.docx)
    # ------------------------------------------------------------------------
    doc = Document()
    # Enable automatic TOC & field refresh when opened in Microsoft Word
    settings_el = doc.settings.element
    for old_uf in settings_el.findall(qn("w:updateFields")):
        settings_el.remove(old_uf)
    settings_el.append(parse_xml(f'<w:updateFields {nsdecls("w")} w:val="true"/>'))

    sec = doc.sections[0]
    sec.page_width = Inches(8.27)
    sec.page_height = Inches(11.69)
    sec.left_margin = Inches(0.86)
    sec.right_margin = Inches(0.86)
    sec.top_margin = Inches(0.85)
    sec.bottom_margin = Inches(0.85)
    sec.different_first_page_header_footer = True

    configure_word_styles(doc, pal)

    raw_hdr_title = strip_sentinel_tokens(preprocess_inline_to_tokens(doc_title_raw, macros, {}, {}))
    if len(raw_hdr_title) > 58:
        hdr_title = raw_hdr_title[:58].rsplit(" ", 1)[0].rstrip(" ,;:-") + "…"
    else:
        hdr_title = raw_hdr_title
    if not suppress_header:
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        style_run(hp.add_run(f"{hdr_title}  |  Indian Institute of Technology Guwahati"), size_pt=11.5, bold=True, color=pal["navy"])

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_pg = fp.add_run()
    style_run(r_pg, size_pt=12.5, bold=True, color=pal["navy"])
    add_page_number_field(r_pg)

    in_abstract_sec = False
    for blk in ir_blocks:
        kind = blk[0]
        if kind != "para":
            in_abstract_sec = False

        if kind == "maketitle":
            _, t_marked, au_lines = blk
            p_t = doc.add_paragraph()
            p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_t.paragraph_format.space_before = Pt(24)
            p_t.paragraph_format.space_after = Pt(16)
            p_t.paragraph_format.line_spacing = 1.38
            emit_rich_runs(p_t, t_marked, pal, math_col, base_pt=20.0, base_bold=True, base_color=pal["navy"])
            for au_m, au_sz, au_b, au_col_k in au_lines:
                p_au = doc.add_paragraph()
                p_au.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_au.paragraph_format.space_before = Pt(2)
                p_au.paragraph_format.space_after = Pt(8 if au_b else 6)
                p_au.paragraph_format.line_spacing = 1.45
                emit_rich_runs(p_au, au_m, pal, math_col, base_pt=au_sz, base_bold=au_b,
                               base_color=pal.get(au_col_k, pal["ink"]))
            doc.add_page_break()

        elif kind == "center_banner":
            for cm, sz_c, is_bc, col_k in blk[1]:
                p_cb = doc.add_paragraph()
                p_cb.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_cb.paragraph_format.space_before = Pt(2)
                p_cb.paragraph_format.space_after = Pt(4)
                p_cb.paragraph_format.line_spacing = 1.28
                emit_rich_runs(p_cb, cm, pal, math_col, base_pt=sz_c, base_bold=is_bc, base_color=pal.get(col_k, pal["ink"]))

        elif kind == "hrule":
            p_hr = doc.add_paragraph()
            p_hr.paragraph_format.space_before = Pt(2)
            p_hr.paragraph_format.space_after = Pt(8)
            p_hr.paragraph_format.line_spacing = 1.0
            pPr = p_hr._p.get_or_add_pPr()
            pPr.append(parse_xml(
                f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="8" w:space="1" w:color="{pal["hex_navy"]}"/></w:pBdr>'
            ))

        elif kind == "titlepage":
            tp_items = blk[1]
            if tp_items:
                for it_idx, tp_it in enumerate(tp_items):
                    it_kind, val, sz, is_b = tp_it[0], tp_it[1], tp_it[2], tp_it[3]
                    col_k = tp_it[4] if len(tp_it) > 4 else ("navy" if sz >= 17 else "ink")
                    g_bef = tp_it[5] if len(tp_it) > 5 else 4.0
                    if it_kind == "img":
                        fp_img = doc.add_paragraph()
                        fp_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        fp_img.paragraph_format.space_before = Pt(min(18.0, g_bef))
                        fp_img.paragraph_format.space_after = Pt(4)
                        fp_img.paragraph_format.line_spacing = 1.0
                        try:
                            with Image.open(val) as im:
                                iw, ih = im.size
                            asp = iw / float(max(1, ih))
                        except Exception:
                            asp = 1.0
                        w_in = 1.25
                        h_in = min(1.25, w_in / asp)
                        fp_img.add_run().add_picture(val, width=Inches(w_in), height=Inches(h_in))
                    else:
                        p = doc.add_paragraph()
                        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                        p.paragraph_format.space_before = Pt(6.0 if it_idx == 0 else min(14.0, g_bef))
                        p.paragraph_format.space_after = Pt(2.5)
                        p.paragraph_format.line_spacing = 1.15
                        style_run(p.add_run(val), size_pt=sz, bold=is_b, color=pal.get(col_k, pal["ink"]))
            else:
                p2 = doc.add_paragraph()
                p2.alignment = WD_ALIGN_PARAGRAPH.CENTER
                style_run(p2.add_run(macros.get("\\mtpTitle", hdr_title)), size_pt=20.0, bold=True, color=pal["navy"])
            doc.add_page_break()

        elif kind == "abstract":
            ph = doc.add_paragraph(style="Heading 1")
            ph.paragraph_format.space_before = Pt(4)
            ph.paragraph_format.space_after = Pt(6)
            style_run(ph.add_run("Abstract"), size_pt=18.0, bold=True, color=pal["navy"])
            for ap in blk[1]:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.line_spacing = 1.72
                p.paragraph_format.space_after = Pt(4)
                emit_rich_runs(p, ap, pal, math_col, base_pt=14.0)

        elif kind == "keywords":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.line_spacing = 2.0
            p.paragraph_format.space_after = Pt(10)
            style_run(p.add_run("Index Terms — "), size_pt=14.0, bold=True, color=pal["navy"])
            emit_rich_runs(p, blk[1], pal, math_col, base_pt=14.0, base_italic=False)
            if is_ieee_doc:
                doc.add_page_break()

        elif kind == "heading":
            _, lvl, text_m, need_pb = blk
            st_name = f"Heading {min(3, max(1, lvl))}"
            p = doc.add_paragraph(style=st_name)
            if need_pb:
                p.paragraph_format.page_break_before = True
            plain_h = strip_sentinel_tokens(text_m).strip()
            if plain_h.lower() == "abstract":
                in_abstract_sec = True
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(5)
            sz_h = 18.0 if lvl == 1 else (16.0 if lvl == 2 else 14.5)
            col_h = pal["navy"] if lvl <= 2 else pal["crimson"]
            emit_rich_runs(p, text_m, pal, math_col, base_pt=sz_h, base_bold=True, base_color=col_h)

        elif kind in ("toc", "lof", "lot"):
            sec_title = {"toc": "Table of Contents", "lof": "List of Figures", "lot": "List of Tables"}[kind]
            ph = doc.add_paragraph(style="Heading 1" if kind != "toc" else "TOC Heading")
            ph.paragraph_format.page_break_before = True
            style_run(ph.add_run(sec_title), size_pt=18.0, bold=True, color=pal["navy"])
            idx_rows = []
            if kind == "toc":
                toc_entries = []
                for b2 in ir_blocks:
                    if b2[0] == "heading" and b2[1] <= 3:
                        toc_entries.append((b2[1], b2[2]))
                    elif b2[0] == "lof":
                        toc_entries.append((1, "List of Figures"))
                    elif b2[0] == "lot":
                        toc_entries.append((1, "List of Tables"))
                if bib_entries:
                    toc_entries.append((1, "References"))
                add_real_toc_field(doc, toc_entries, pal, math_col)
            elif kind == "lof":
                idx_rows.append([("⟪BD:Figure Entry and Caption⟫", 1)])
                for b2 in ir_blocks:
                    if b2[0] == "figure" and b2[2]:
                        idx_rows.append([(b2[2], 1)])
            elif kind == "lot":
                idx_rows.append([("⟪BD:Table Entry and Caption⟫", 1)])
                for b2 in ir_blocks:
                    if b2[0] == "table" and b2[2]:
                        idx_rows.append([(b2[2], 1)])
            if len(idx_rows) > 1:
                add_closed_word_table(doc, idx_rows, pal, math_col, "")

        elif kind == "sig_lines":
            p_sp = doc.add_paragraph()
            p_sp.paragraph_format.space_before = Pt(14)
            p_sp.paragraph_format.space_after = Pt(2)
            for lm, rm in blk[1]:
                has_l = bool(strip_sentinel_tokens(lm).strip())
                has_r = bool(strip_sentinel_tokens(rm).strip())
                p = doc.add_paragraph()
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(2)
                p.paragraph_format.line_spacing = 1.35
                if has_l and has_r:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    p.paragraph_format.tab_stops.add_tab_stop(Inches(6.50), WD_ALIGN_PARAGRAPH.RIGHT)
                    emit_rich_runs(p, lm, pal, math_col, base_pt=14.0, base_color=pal["ink"])
                    style_run(p.add_run("\t"), size_pt=14.0, color=pal["ink"])
                    emit_rich_runs(p, rm, pal, math_col, base_pt=14.0, base_color=pal["ink"])
                elif has_r and not has_l:
                    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
                    emit_rich_runs(p, rm, pal, math_col, base_pt=14.0, base_color=pal["ink"])
                elif has_l:
                    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    emit_rich_runs(p, lm, pal, math_col, base_pt=14.0, base_color=pal["ink"])

        elif kind == "table":
            add_closed_word_table(doc, blk[1], pal, math_col, blk[2])

        elif kind == "figure":
            _, pngs, cap_m, expl_m = blk
            for png_p in pngs:
                add_fitted_picture(doc, png_p, max_w_in=6.35, max_h_in=6.80)
            if cap_m:
                p_c = doc.add_paragraph()
                p_c.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p_c.paragraph_format.space_before = Pt(2)
                p_c.paragraph_format.space_after = Pt(4 if expl_m else 10)
                p_c.paragraph_format.line_spacing = 1.35
                if expl_m:
                    p_c.paragraph_format.keep_with_next = True
                emit_rich_runs(p_c, cap_m, pal, math_col, base_pt=14.0, base_color=pal["ink"])
            if expl_m:
                p_e = doc.add_paragraph()
                p_e.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p_e.paragraph_format.space_before = Pt(2)
                p_e.paragraph_format.space_after = Pt(10)
                p_e.paragraph_format.line_spacing = 1.5
                emit_rich_runs(p_e, expl_m, pal, math_col, base_pt=14.0, base_color=pal["ink"])

        elif kind == "equation":
            add_native_equation_block(doc, blk[1], pal, math_col)

        elif kind == "list":
            for it_m in blk[1]:
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p.paragraph_format.left_indent = Inches(0.28)
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(4)
                p.paragraph_format.line_spacing = 1.85
                emit_rich_runs(p, it_m, pal, math_col, base_pt=14.0, base_color=pal["ink"])

        elif kind == "quote":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Inches(0.35)
            p.paragraph_format.right_indent = Inches(0.35)
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.line_spacing = 1.5
            emit_rich_runs(p, blk[1], pal, math_col, base_pt=14.0, base_italic=False, base_color=pal["ink"])

        elif kind == "para":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(4 if in_abstract_sec else 6)
            p.paragraph_format.line_spacing = 1.72 if in_abstract_sec else 2.0
            emit_rich_runs(p, blk[1], pal, math_col, base_pt=14.0, base_color=pal["ink"])

    if bib_entries:
        if is_report:
            doc.add_page_break()
        p_r = doc.add_paragraph(style="Heading 1")
        style_run(p_r.add_run("References"), size_pt=18.0, bold=True, color=pal["navy"])
        for idx, btxt in bib_entries:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.left_indent = Inches(0.35)
            p.paragraph_format.first_line_indent = Inches(-0.35)
            p.paragraph_format.space_before = Pt(1)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.line_spacing = 1.5
            style_run(p.add_run(f"[{idx}]  "), size_pt=14.0, bold=True, color=pal["crimson"])
            style_run(p.add_run(btxt), size_pt=14.0, bold=False, color=pal["ink"])

    if len(doc.paragraphs) == 0 and len(doc.tables) == 0:
        # Pure-TikZ / A0 conference poster fallback: embed high-res rasterized compiled PDF page(s)
        stem_fb = os.path.splitext(os.path.basename(target_rel))[0]
        pdf_fb = ""
        cand_pdfs = [os.path.join(proj_dir, stem_fb + ".pdf")]
        out_root = os.path.join(proj_dir, ".texpad", "output")
        if os.path.isdir(out_root):
            for sub in sorted(os.listdir(out_root)):
                cand_pdfs.append(os.path.join(out_root, sub, stem_fb + ".pdf"))
        for cp in cand_pdfs:
            if os.path.isfile(cp):
                pdf_fb = cp
                break
        p_t = doc.add_paragraph(style="Heading 1")
        p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        title_clean = os.path.basename(os.path.realpath(proj_dir)).replace("_", " ")
        style_run(p_t.add_run(title_clean), size_pt=16.0, bold=True, color=pal["navy"])
        if pdf_fb:
            try:
                import fitz
                pdf_doc = fitz.open(pdf_fb)
                with tempfile.TemporaryDirectory() as tmp_d:
                    for pi in range(min(len(pdf_doc), 8)):
                        pg = pdf_doc[pi]
                        max_dim = max(pg.rect.width, pg.rect.height, 1.0)
                        scale = min(2.0, 2600.0 / max_dim)
                        pix = pg.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                        png_p = os.path.join(tmp_d, f"page_{pi + 1}.png")
                        pix.save(png_p)
                        add_fitted_picture(doc, png_p, max_w_in=6.35, max_h_in=8.20)
                pdf_doc.close()
                p_cap = doc.add_paragraph()
                p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                style_run(
                    p_cap.add_run(f"Vector-rendered snapshot from compiled PDF ({os.path.basename(pdf_fb)})."),
                    size_pt=14.0,
                    italic=False,
                    color=pal["ink"],
                )
            except Exception:
                pass

    os.makedirs(os.path.dirname(os.path.abspath(out_docx_path)), exist_ok=True)
    doc.save(out_docx_path)
    if pal["zero_black"]:
        sanitize_docx_zero_black(out_docx_path, pal["hex_ink"])
    return out_docx_path


def audit_exported_docx(docx_path: str) -> dict:
    """Self-audit an exported .docx: native OMML equations, real Word headings/TOC field, zero leaked LaTeX tokens,
    zero caret-degree or \\hrule leaks, zero unresolved references, A4-safe figure sizes, and zero pure black."""
    d = Document(docx_path)
    leak_re = re.compile(
        r"⟪|⟫|\\\\|\\(?:begin|end|ref|eqref|cite|textbf|textit|emph|par|noindent|caption|label|hline|hrule|makecell|"
        r"toprule|midrule|bottomrule|item|section|subsection|chapter|includegraphics|frac|mathrm|text|cellcolor|rowcolor|arrayrulecolor)\b"
        r"|\|p\{|\|L\d|(?:^|\b)(?:primary|secondary|docink|soascomplete|soasinprogress|soasplanned|soasrow)(?=[A-Z0-9])")
    unresolved_re = re.compile(r"\((?:eq|sec|fig|tab|ch|app|alg|lst|thm|lem|subsec):[A-Za-z0-9_.:-]+\)|\?\?|\[\?\]|\b(?:Figure|Table|Eq\.|Section) \?")
    caret_deg_re = re.compile(r"\^[°\d]")
    hrule_leak_re = re.compile(
        r"\\(?:hrule|vrule)\b"
        r"|\b(?:height|width|depth)\s+\d+(?:\.\d+)?\s*(?:pt|em|ex|bp|pc|dd|sp)\b"
        r"|\b(?:height|width|depth)\s+\d+(?:\.\d+)?(?:mm|cm|in)\b"
        r"|^\s*(?:(?:height|width|depth)\s+\d+(?:\.\d+)?\s*(?:pt|mm|cm|in|em|ex)\s*)+\s*$"
    )

    seen_tc = set()
    unique_cell_texts = []
    for t in d.tables:
        for r in t.rows:
            for c in r.cells:
                tc_id = id(c._tc)
                if tc_id not in seen_tc:
                    seen_tc.add(tc_id)
                    unique_cell_texts.append(c.text)

    bad_paras = [p.text[:80] for p in d.paragraphs if leak_re.search(p.text)]
    bad_cells = [ct[:80] for ct in unique_cell_texts if (leak_re.search(ct) or "|p0." in ct or "|L0." in ct)]
    unresolved = [p.text[:80] for p in d.paragraphs if unresolved_re.search(p.text)]
    unresolved += [ct[:80] for ct in unique_cell_texts if unresolved_re.search(ct)]

    caret_hits = [p.text[:80] for p in d.paragraphs if caret_deg_re.search(p.text)]
    caret_hits += [ct[:80] for ct in unique_cell_texts if caret_deg_re.search(ct)]
    hrule_hits = [p.text[:80] for p in d.paragraphs if hrule_leak_re.search(p.text)]
    hrule_hits += [ct[:80] for ct in unique_cell_texts if hrule_leak_re.search(ct)]

    headings = sum(1 for p in d.paragraphs if p.style and p.style.name.startswith("Heading"))
    has_update_fields = False
    with zipfile.ZipFile(docx_path, "r") as zf:
        doc_xml = zf.read("word/document.xml").decode("utf-8", errors="ignore")
        if "word/settings.xml" in zf.namelist():
            settings_xml = zf.read("word/settings.xml").decode("utf-8", errors="ignore")
            has_update_fields = bool(re.search(r"<w:updateFields\b", settings_xml))
        omml_cnt = doc_xml.count("<m:oMath")
        img_cnt = sum(1 for n in zf.namelist() if n.startswith("word/media/"))
        blk_cnt = len(re.findall(r'w:(?:val|color)="000000"', doc_xml, re.I))
        for mt in re.findall(r"<m:t[^>]*>([^<]+)</m:t>", doc_xml):
            if caret_deg_re.search(mt):
                caret_hits.append(mt[:80])

    ext = [(int(a_), int(b_)) for a_, b_ in re.findall(r'<wp:extent cx="(\d+)" cy="(\d+)"', doc_xml)]
    oversize = [(round(a_ / 914400, 2), round(b_ / 914400, 2)) for a_, b_ in ext if a_ / 914400 > 6.5 or b_ / 914400 > 9.2]
    has_toc_field = bool(re.search(r"TOC\s+\\o\s+&quot;1-3&quot;|TOC\s+\\o\s+\"1-3\"", doc_xml))
    return {
        "paragraphs": len(d.paragraphs),
        "tables": len(d.tables),
        "headings": headings,
        "native_omml_equations": omml_cnt,
        "embedded_images": img_cnt,
        "bad_para_tokens": len(bad_paras),
        "bad_table_cells": len(bad_cells),
        "unresolved_refs": len(unresolved),
        "caret_deg_count": len(caret_hits),
        "hrule_leak_count": len(hrule_hits),
        "oversize_images": len(oversize),
        "toc_field": has_toc_field,
        "toc_update_fields": has_update_fields,
        "pure_black_xml_tags": blk_cnt,
        "sample_bad_paras": bad_paras[:5],
        "sample_bad_cells": bad_cells[:5],
        "sample_unresolved": unresolved[:5],
        "sample_caret_deg": caret_hits[:5],
        "sample_hrule_leaks": hrule_hits[:5],
    }


# ----------------------------------------------------------------------------
# Public Studio Upload / Download Helpers (server.py / Studio Integration)
# ----------------------------------------------------------------------------
def extract_text_from_docx_bytes(raw_bytes) -> dict:
    """Extract structured scholarly text from raw .docx bytes in exact XML order:
      - Headings mapped to '# / ## / ###'
      - Paragraphs + inline <m:t> OMML equation text in exact child order
      - Display equation cards preserved as clean lines, data tables as Markdown pipe rows
      - Never crashes on malformed/empty bytes.
    """
    if not raw_bytes:
        return {"ok": False, "error": "Empty .docx payload", "text": "", "paragraphs": 0, "tables": 0, "words": 0}
    try:
        bio = io.BytesIO(bytes(raw_bytes))
        with zipfile.ZipFile(bio, "r") as zf:
            if "word/document.xml" not in zf.namelist():
                return {"ok": False, "error": "Missing word/document.xml", "text": "", "paragraphs": 0, "tables": 0, "words": 0}
            doc_bytes = zf.read("word/document.xml")
            styles_bytes = zf.read("word/styles.xml") if "word/styles.xml" in zf.namelist() else b""

        style_heading_lvl = {}
        if styles_bytes:
            try:
                s_root = ET.fromstring(styles_bytes)
                for st_el in s_root.findall(f".//{{{_W_NS}}}style"):
                    sid = st_el.get(f"{{{_W_NS}}}styleId") or ""
                    nm_el = st_el.find(f"{{{_W_NS}}}name")
                    nm = (nm_el.get(f"{{{_W_NS}}}val") if nm_el is not None else "") or ""
                    m_h = re.match(r"heading\s*([1-6])", nm.strip(), flags=re.I) or re.match(r"heading([1-6])$", sid.strip(), flags=re.I)
                    if m_h and sid:
                        style_heading_lvl[sid] = int(m_h.group(1))
                    elif nm.strip().lower() == "title" and sid:
                        style_heading_lvl[sid] = 1
            except Exception:
                pass

        root = ET.fromstring(doc_bytes)
        body_el = root.find(f"{{{_W_NS}}}body")
        if body_el is None:
            return {"ok": True, "text": "", "paragraphs": 0, "tables": 0, "words": 0}

        w_t_tag = f"{{{_W_NS}}}t"
        m_t_tag = f"{{{_M_NS}}}t"
        w_tab_tag = f"{{{_W_NS}}}tab"
        w_br_tag = f"{{{_W_NS}}}br"
        w_cr_tag = f"{{{_W_NS}}}cr"
        w_instr_tag = f"{{{_W_NS}}}instrText"
        w_p_tag = f"{{{_W_NS}}}p"
        w_tbl_tag = f"{{{_W_NS}}}tbl"
        w_tr_tag = f"{{{_W_NS}}}tr"
        w_tc_tag = f"{{{_W_NS}}}tc"
        m_omath_tag = f"{{{_M_NS}}}oMath"

        def _extract_p_el(p_el) -> tuple:
            hlvl = 0
            ppr = p_el.find(f"{{{_W_NS}}}pPr")
            if ppr is not None:
                ps = ppr.find(f"{{{_W_NS}}}pStyle")
                if ps is not None:
                    sv = ps.get(f"{{{_W_NS}}}val") or ""
                    hlvl = style_heading_lvl.get(sv, 0)
                    if not hlvl:
                        mh = re.match(r"heading\s*([1-6])", sv, flags=re.I)
                        if mh:
                            hlvl = int(mh.group(1))
                if not hlvl:
                    ol = ppr.find(f"{{{_W_NS}}}outlineLvl")
                    if ol is not None:
                        ov = ol.get(f"{{{_W_NS}}}val") or ""
                        if ov.isdigit() and int(ov) <= 5:
                            hlvl = int(ov) + 1
            parts = []
            for sub in p_el.iter():
                tg = sub.tag
                if tg == w_instr_tag:
                    continue
                if tg in (w_t_tag, m_t_tag):
                    if sub.text:
                        parts.append(sub.text)
                elif tg == w_tab_tag:
                    parts.append("\t")
                elif tg in (w_br_tag, w_cr_tag):
                    parts.append("\n")
            txt = re.sub(r"[ \t]+", " ", "".join(parts)).strip()
            return hlvl, txt

        blocks = []
        para_cnt = 0
        tbl_cnt = 0

        for child in list(body_el):
            if child.tag == w_p_tag:
                hlvl, ptxt = _extract_p_el(child)
                if not ptxt:
                    continue
                para_cnt += 1
                if hlvl > 0 and not ptxt.startswith("#"):
                    blocks.append("#" * min(3, hlvl) + " " + ptxt)
                else:
                    blocks.append(ptxt)
            elif child.tag == w_tbl_tag:
                tr_els = child.findall(w_tr_tag)
                if not tr_els:
                    continue
                # Detect 2-column native display equation cards vs data tables
                is_eq_card = True
                eq_lines_out = []
                for tr_el in tr_els:
                    tcs = tr_el.findall(w_tc_tag)
                    if len(tcs) != 2 or tcs[0].find(f".//{m_omath_tag}") is None:
                        is_eq_card = False
                        break
                    c0_txt = " ".join(_extract_p_el(px)[1] for px in tcs[0].findall(w_p_tag)).strip()
                    c1_txt = " ".join(_extract_p_el(px)[1] for px in tcs[1].findall(w_p_tag)).strip()
                    if c1_txt and not re.match(r"^\([0-9A-Za-z.\-]+\)$", c1_txt):
                        is_eq_card = False
                        break
                    if c0_txt:
                        eq_lines_out.append(f"{c0_txt}  {c1_txt}".strip())
                if is_eq_card and eq_lines_out:
                    para_cnt += len(eq_lines_out)
                    blocks.append("\n".join(eq_lines_out))
                    continue

                tbl_rows = []
                for tr_el in tr_els:
                    row_vals = []
                    for tc_el in tr_el.findall(w_tc_tag):
                        tcpr = tc_el.find(f"{{{_W_NS}}}tcPr")
                        if tcpr is not None:
                            vm = tcpr.find(f"{{{_W_NS}}}vMerge")
                            if vm is not None and (vm.get(f"{{{_W_NS}}}val") or "continue") == "continue":
                                row_vals.append("")
                                continue
                        cell_p = [_extract_p_el(px)[1] for px in tc_el.findall(w_p_tag)]
                        c_str = " ".join(x for x in cell_p if x).replace("|", "/").replace("\n", " ").strip()
                        row_vals.append(c_str)
                    if any(row_vals):
                        tbl_rows.append(row_vals)
                if tbl_rows:
                    tbl_cnt += 1
                    max_c = max(len(r) for r in tbl_rows)
                    md_lines = []
                    for ri, rvals in enumerate(tbl_rows):
                        padded = rvals + [""] * (max_c - len(rvals))
                        md_lines.append("| " + " | ".join(padded) + " |")
                        if ri == 0 and len(tbl_rows) >= 2:
                            md_lines.append("| " + " | ".join(["---"] * max_c) + " |")
                    blocks.append("\n".join(md_lines))

        extracted_str = "\n\n".join(blocks).strip()
        words = len(re.findall(r"\S+", extracted_str))
        return {
            "ok": True,
            "text": extracted_str,
            "paragraphs": para_cnt,
            "tables": tbl_cnt,
            "words": words,
        }
    except Exception as exc:
        return {"ok": False, "error": str(exc), "text": "", "paragraphs": 0, "tables": 0, "words": 0}


def _plain_or_markdown_to_latex_body(raw_text: str) -> str:
    """Convert plain or Markdown scholarly prose (paragraphs, # / 1. headings, bullet/numbered lists,
    pipe tables, **bold**/*italic*, and $...$ / $$...$$ math) into clean LaTeX body markup."""
    math_vault = []

    def _stash_math(m):
        idx = len(math_vault)
        math_vault.append(m.group(0))
        return f"@@MATHVAULT{idx}@@"

    def _fmt_inline(s: str) -> str:
        # Protect escaped \$ and plain-English currency amounts (e.g. $442, $1,200) before stashing $...$ math
        s_sh = s.replace(r"\$", "@@LITDOLLAR@@")
        s_sh = re.sub(r"(?:(?<=^)|(?<=[\s(\[{])|(?<=US)|(?<=AU))\$(\d[\d,]*(?:\.\d+)?)(?=\s|[),;:!?]|\.(?!\d)|$)", r"@@LITDOLLAR@@\1", s_sh)
        # Shield inline $...$ math before escaping plain-text LaTeX specials
        s_sh = re.sub(r"\$[^$\n]+?\$", _stash_math, s_sh)
        s_sh = (
            s_sh.replace("\\", r"\textbackslash ")
            .replace("&", r"\&")
            .replace("%", r"\%")
            .replace("#", r"\#")
            .replace("_", r"\_")
            .replace("{", r"\{")
            .replace("}", r"\}")
            .replace("$", r"\$")
            .replace("~", r"\textasciitilde{}")
            .replace("^", r"\textasciicircum{}")
            .replace("@@LITDOLLAR@@", r"\$")
        )
        s_sh = re.sub(r"\*\*([^*]+)\*\*", r"\\textbf{\1}", s_sh)
        s_sh = re.sub(r"(?<!\*)\*([^*\s][^*]*?)\*(?!\*)", r"\\textit{\1}", s_sh)
        return re.sub(r"@@MATHVAULT(\d+)@@", lambda mm: math_vault[int(mm.group(1))], s_sh)

    # Shield multi-line $$...$$ display math first
    work = re.sub(r"\$\$[\s\S]+?\$\$", _stash_math, raw_text.replace("\r\n", "\n"))
    lines = work.split("\n")
    out = []
    i, n = 0, len(lines)

    def _is_pipe_row(ln: str) -> bool:
        st = ln.strip()
        return ("|" in st) and (st.count("|") >= 2 or (st.startswith("|") and st.endswith("|")))

    def _is_pipe_sep(ln: str) -> bool:
        return bool(re.match(r"^\s*\|?[\s:\-]+(?:\|[\s:\-]+)+\|?\s*$", ln))

    while i < n:
        ln = lines[i]
        st = ln.strip()
        if not st:
            i += 1
            continue

        # Standalone stashed $$...$$ display equation
        m_dv = re.fullmatch(r"@@MATHVAULT(\d+)@@", st)
        if m_dv:
            raw_eq = math_vault[int(m_dv.group(1))]
            inner_eq = raw_eq[2:-2].strip() if raw_eq.startswith("$$") else raw_eq
            out.append(f"\\begin{{equation*}}\n{inner_eq}\n\\end{{equation*}}")
            i += 1
            continue

        # Markdown pipe table block
        if _is_pipe_row(st):
            t_lines = []
            while i < n and _is_pipe_row(lines[i]):
                if not _is_pipe_sep(lines[i]):
                    raw_cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                    t_lines.append(raw_cells)
                i += 1
            if t_lines:
                ncols = max(len(r) for r in t_lines)
                col_spec = "|" + "|".join(["l"] * ncols) + "|"
                tb = [f"\\begin{{table}}[!htbp]\n\\centering\n\\begin{{tabular}}{{{col_spec}}}\n\\hline"]
                for ri, rcells in enumerate(t_lines):
                    padded = rcells + [""] * (ncols - len(rcells))
                    fmt_c = [
                        (f"\\textbf{{{_fmt_inline(c)}}}" if (ri == 0 and c) else _fmt_inline(c))
                        for c in padded
                    ]
                    sep_rule = "\\hline\\hline" if ri == 0 else "\\hline"
                    tb.append(" & ".join(fmt_c) + f" \\\\ {sep_rule}")
                tb.append("\\end{tabular}\n\\end{table}")
                out.append("\n".join(tb))
            continue

        # Markdown # / ## / ### headings
        m_md_h = re.match(r"^(#{1,4})\s+(.+)$", st)
        if m_md_h:
            hl = len(m_md_h.group(1))
            htxt = m_md_h.group(2).strip()
            already_num = bool(re.match(r"^(?:Chapter\s+\d+|\d+(?:\.\d+)*\.?\s+)", htxt, flags=re.I))
            cmd = "section" if hl == 1 else ("subsection" if hl == 2 else "subsubsection")
            star = "*" if already_num else ""
            out.append(f"\\{cmd}{star}{{{_fmt_inline(htxt)}}}")
            i += 1
            continue

        # Bullet list (- / * / •)
        if re.match(r"^(?:[-*•])\s+\S", st):
            items = []
            while i < n and re.match(r"^\s*(?:[-*•])\s+\S", lines[i]):
                it_txt = re.sub(r"^\s*(?:[-*•])\s+", "", lines[i]).strip()
                items.append(f"  \\item {_fmt_inline(it_txt)}")
                i += 1
            out.append("\\begin{itemize}\n" + "\n".join(items) + "\n\\end{itemize}")
            continue

        # Standalone numbered section heading vs numbered list
        m_num = re.match(r"^(\d+(?:\.\d+)*)\.?\s+(.+)$", st)
        if m_num:
            num_tok, rest_txt = m_num.group(1), m_num.group(2).strip()
            next_is_num = (i + 1 < n and bool(re.match(r"^\s*\d+[.)]\s+\S", lines[i + 1])))
            prev_blank = (i == 0 or not lines[i - 1].strip())
            next_blank = (i + 1 >= n or not lines[i + 1].strip())
            if prev_blank and next_blank and (not next_is_num) and len(st) <= 88 and not rest_txt.endswith("."):
                sub_lvl = num_tok.count(".")
                cmd = "section*" if sub_lvl == 0 else ("subsection*" if sub_lvl == 1 else "subsubsection*")
                out.append(f"\\{cmd}{{{_fmt_inline(st)}}}")
                i += 1
                continue
            if re.match(r"^\d+[.)]\s+\S", st) and (next_is_num or "." not in num_tok):
                e_items = []
                while i < n and re.match(r"^\s*\d+[.)]\s+\S", lines[i]):
                    it_txt = re.sub(r"^\s*\d+[.)]\s+", "", lines[i]).strip()
                    e_items.append(f"  \\item {_fmt_inline(it_txt)}")
                    i += 1
                if len(e_items) >= 2:
                    out.append("\\begin{enumerate}\n" + "\n".join(e_items) + "\n\\end{enumerate}")
                    continue
                # Single numbered paragraph line: fall through or emit paragraph
                out.append(_fmt_inline(st))
                continue

        # Gather contiguous prose lines into one paragraph
        para_lns = []
        while i < n:
            cur_s = lines[i].strip()
            if (
                not cur_s
                or _is_pipe_row(cur_s)
                or re.match(r"^#{1,4}\s+", cur_s)
                or re.match(r"^(?:[-*•])\s+\S", cur_s)
                or re.fullmatch(r"@@MATHVAULT\d+@@", cur_s)
            ):
                break
            para_lns.append(_fmt_inline(cur_s))
            i += 1
        if para_lns:
            out.append(" ".join(para_lns))

    return "\n\n".join(out)


def export_text_or_latex_to_docx_bytes(text: str, title: str = "Scholarly Manuscript", sober_colors: bool = True) -> bytes:
    """Export EITHER full/partial LaTeX OR plain/Markdown scholarly prose to publication-grade .docx bytes
    (14 pt Times New Roman, 2.0x double spacing, Royal Academic Palette with 0 #000000 when sober_colors=True,
    closed #1B365D All-Borders tables, and native <m:oMath> OMML equations)."""
    raw = (text or "").strip()
    clean_title = (title or "Scholarly Manuscript").strip()
    esc_title = (
        clean_title.replace("\\", " ")
        .replace("&", r"\&")
        .replace("%", r"\%")
        .replace("#", r"\#")
        .replace("_", r"\_")
    )
    mono_preamble = (
        "\\definecolor{primary}{RGB}{0,0,0}\n\\definecolor{docink}{RGB}{0,0,0}\n"
        if not sober_colors else ""
    )

    is_full_latex = ("\\documentclass" in raw and "\\begin{document}" in raw)
    is_latex_frag = (not is_full_latex) and bool(re.search(
        r"\\(?:chapter|section|subsection|subsubsection|begin\{(?:abstract|itemize|enumerate|description|"
        r"table|tabular|tabularx|longtable|equation|align|gather|quote|titlepage)\}|maketitle|qa\s*\{)",
        raw,
    ))

    if is_full_latex:
        tex_src = raw
        if sober_colors:
            tex_src = re.sub(r"\\definecolor\{(?:primary|docink)\}\{RGB\}\{0\s*,\s*0\s*,\s*0\}", "", tex_src)
        elif not (
            re.search(r"\\definecolor\{primary\}\{RGB\}\{0\s*,\s*0\s*,\s*0\}", tex_src)
            and re.search(r"\\definecolor\{docink\}\{RGB\}\{0\s*,\s*0\s*,\s*0\}", tex_src)
        ):
            tex_src = tex_src.replace("\\begin{document}", mono_preamble + "\\begin{document}", 1)
    elif is_latex_frag:
        doc_cls = "report" if "\\chapter" in raw else "article"
        has_mt = ("\\maketitle" in raw or "\\begin{titlepage}" in raw)
        mt_cmd = "" if has_mt else "\\maketitle\n\n"
        tex_src = (
            f"\\documentclass[12pt,a4paper]{{{doc_cls}}}\n"
            f"\\usepackage{{amsmath,amssymb}}\n"
            f"{mono_preamble}"
            f"\\title{{{esc_title}}}\n"
            f"\\begin{{document}}\n"
            f"{mt_cmd}{raw}\n"
            f"\\end{{document}}\n"
        )
    else:
        body_tex = _plain_or_markdown_to_latex_body(raw) if raw else esc_title
        tex_src = (
            f"\\documentclass[12pt,a4paper]{{article}}\n"
            f"\\usepackage{{amsmath,amssymb}}\n"
            f"{mono_preamble}"
            f"\\title{{{esc_title}}}\n"
            f"\\begin{{document}}\n"
            f"\\maketitle\n\n"
            f"{body_tex}\n"
            f"\\end{{document}}\n"
        )

    with tempfile.TemporaryDirectory(prefix="texpad_studio_docx_") as tmp_d:
        tex_p = os.path.join(tmp_d, "main.tex")
        out_p = os.path.join(tmp_d, "export.docx")
        with open(tex_p, "w", encoding="utf-8") as f:
            f.write(tex_src)
        export_tex_target_to_docx(tmp_d, "main.tex", out_p)
        aud = audit_exported_docx(out_p)
        if sober_colors and aud.get("pure_black_xml_tags", 0) > 0:
            sanitize_docx_zero_black(out_p, ROYAL_PALETTE["hex_ink"])
        with open(out_p, "rb") as f:
            return f.read()


if __name__ == "__main__":
    if len(sys.argv) >= 4:
        proj_d, tgt_r, out_p = sys.argv[1], sys.argv[2], sys.argv[3]
        bbl_p = sys.argv[4] if len(sys.argv) >= 5 else ""
        export_tex_target_to_docx(proj_d, tgt_r, out_p, bbl_p)
        print("Exported:", out_p)
