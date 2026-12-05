#!/usr/bin/env python3
"""SlideKit: JSON deck spec -> professional 16:9 .pptx (ppt-development skill standard).

Usage:
    python3 slidekit.py build deck.json [-o out.pptx] [--render] [--audit]
    python3 slidekit.py render deck.pptx        # LibreOffice -> PDF -> PNGs + contact sheet
    python3 slidekit.py audit deck.pptx         # TeXPad 18-dimension grader

Schema: SPEC_SCHEMA.md (same folder).
"""
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt
from lxml import etree

HERE = os.path.dirname(os.path.abspath(__file__))
SW, SH = 13.333, 7.5
FONT = "Times New Roman"
MIN_PT = 16.0

PAL = {
    # Blue-black executive palette (zero #000000)
    "ink": "0B1626",      # blue-black body text
    "navy": "13294B",     # blue-black headings / panels
    "blue": "1F5FBF",     # single bright accent (numbers, active marks)
    "cobalt": "1F5FBF",
    "steel": "3E5F8A",
    "slate": "3E5F8A",
    "emerald": "2B4C7E",  # legacy colour names map onto blue family
    "gold": "3D6FA8",
    "crimson": "9B1C31",  # risk / blocked only
    "ice": "EEF3F9", "mist": "F5F7FA", "rose": "FBEFF1", "mint": "EEF3F9", "goldtint": "EEF3F9",
    "hair": "D3DCE8", "white": "FFFFFF", "muted": "44556B", "pale": "C9D6E8",
}
TINT = {"crimson": "rose"}
CYCLE = ["navy", "blue", "steel", "navy", "blue"]

WARNINGS = []


def rgb(name):
    return RGBColor.from_string(PAL.get(name, name))


# ----------------------------------------------------------------------------
# Text measurement (mirrors TeXPad academic_engine._estimate_pptx_text_overflow,
# slightly more conservative so the grader never flags overflow)
# ----------------------------------------------------------------------------
def _lines(text, w_in, pt, bold):
    usable = max(0.25, w_in - 0.16)
    cw = (pt / 72.0) * (0.455 if bold else 0.425)
    letters = [c for c in str(text) if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / float(len(letters)) > 0.6:
        cw *= 1.4  # all-caps runs are much wider
    cpl = max(6.0, usable / cw)
    n = 0
    for hard in str(text).splitlines() or [""]:
        words = hard.split()
        if not words:
            n += 1
            continue
        cur, ln = 0, 1
        for w in words:
            wl = len(w)
            if cur == 0:
                cur = wl
            elif cur + 1 + wl <= cpl:
                cur += 1 + wl
            else:
                ln += 1
                cur = wl
        n += ln
    return n


def text_height(paras, w_in, pt, bold=False, space_after=3.0, line=1.15):
    h = 0.0
    for i, p in enumerate(paras):
        txt = strip_md(p)
        h += _lines(txt, w_in, pt, bold) * (pt / 72.0) * line + (space_after / 72.0 if i else 0.0)
    return h + 0.08


def fit_pt(paras, w_in, h_in, max_pt, min_pt=MIN_PT, bold=False, where=""):
    if isinstance(paras, str):
        paras = [paras]
    pt = max_pt
    while pt >= min_pt:
        if text_height(paras, w_in, pt, bold) <= h_in:
            return pt
        pt -= 0.5
    WARNINGS.append("%s: text does not fit (%.2f x %.2f in) even at %.1f pt: %r" % (
        where, w_in, h_in, min_pt, " | ".join(paras)[:90]))
    return min_pt


def strip_md(s):
    return re.sub(r"\*\*(.+?)\*\*", r"\1", str(s))


UNIT_TOK = re.compile(r"^(μm|um|mm|cm|nm|km|kPa|MPa|Pa|Hz|kHz|MHz|GHz|mL|μL|mg|kg|g|ms|μs|mV|μV|kΩ|°C)$")


def safe_upper(s):
    out = []
    for tok in str(s).split(" "):
        core = tok.strip(",.;:()")
        out.append(tok if UNIT_TOK.match(core) else tok.upper())
    return " ".join(out)


def fix_units(s):
    s = re.sub(r"(\d)\s?o\s?C\b", r"\1 °C", s)
    s = s.replace("°°", "°")
    return s


# ----------------------------------------------------------------------------
# Primitive drawing
# ----------------------------------------------------------------------------
class Canvas:
    def __init__(self, slide):
        self.s = slide

    def rect(self, x, y, w, h, fill=None, line=None, lw=0.75, shape=MSO_SHAPE.RECTANGLE, radius=None):
        sh = self.s.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
        if radius is not None and shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            sh.adjustments[0] = radius
        if fill:
            sh.fill.solid()
            sh.fill.fore_color.rgb = rgb(fill)
        else:
            sh.fill.background()
        if line:
            sh.line.color.rgb = rgb(line)
            sh.line.width = Pt(lw)
        else:
            sh.line.fill.background()
        sh.shadow.inherit = False
        tf = sh.text_frame
        tf.text = ""
        return sh

    def rrect(self, x, y, w, h, fill=None, line=None, lw=0.75, radius=0.06):
        return self.rect(x, y, w, h, fill, line, lw, MSO_SHAPE.ROUNDED_RECTANGLE, radius)

    def oval(self, x, y, d, fill):
        return self.rect(x, y, d, d, fill, None, shape=MSO_SHAPE.OVAL)

    def line(self, x1, y1, x2, y2, color="hair", lw=0.75):
        ln = self.s.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        ln.line.color.rgb = rgb(color)
        ln.line.width = Pt(lw)
        return ln

    def arrow(self, x, y, w, h, fill="gold"):
        return self.rect(x, y, w, h, fill, None, shape=MSO_SHAPE.CHEVRON)

    def text(self, x, y, w, h, paras, pt=14, color="ink", bold=False, italic=False,
             align="l", anchor="t", min_pt=MIN_PT, fit=True, where="", space_after=3.0,
             bullets=False):
        """paras: str or list of str. Supports **bold** spans. Returns the font size used."""
        if isinstance(paras, str):
            paras = [paras]
        paras = [fix_units(p) for p in paras if p is not None and str(p) != ""]
        if not paras:
            return pt
        if bullets:
            paras = ["• " + p for p in paras]
        if fit:
            pt = fit_pt(paras, w, h, pt, min_pt, bold, where)
        tb = self.s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.auto_size = None
        for side in ("left", "right"):
            setattr(tf, "margin_" + side, Inches(0.05))
        tf.margin_top = Inches(0.03)
        tf.margin_bottom = Inches(0.03)
        tf.vertical_anchor = {"t": MSO_ANCHOR.TOP, "m": MSO_ANCHOR.MIDDLE, "b": MSO_ANCHOR.BOTTOM}[anchor]
        for i, p in enumerate(paras):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.alignment = {"l": PP_ALIGN.LEFT, "c": PP_ALIGN.CENTER, "r": PP_ALIGN.RIGHT}[align]
            para.space_after = Pt(space_after)
            para.line_spacing = 1.0
            parts = re.split(r"(\*\*.+?\*\*)", str(p))
            for part in parts:
                if not part:
                    continue
                b = bold
                if part.startswith("**") and part.endswith("**"):
                    part, b = part[2:-2], True
                r = para.add_run()
                r.text = part
                f = r.font
                f.name = FONT
                f.size = Pt(pt)
                f.bold = b
                f.italic = italic
                f.color.rgb = rgb(color)
                _set_cs_font(r)
        return pt

    def image(self, path, x, y, w, h, align="c", border=True):
        from pptx.parts.image import Image as PImage
        if not path or not os.path.isfile(path):
            WARNINGS.append("missing image: %s" % path)
            self.rect(x, y, w, h, "mist", "hair")
            self.text(x, y + h / 2 - 0.25, w, 0.5, "[image missing: %s]" % os.path.basename(str(path)),
                      13, "crimson", align="c")
            return (x, y, w, h)
        iw, ih = PImage.from_file(path).size
        ar = iw / float(ih)
        if w / h > ar:
            nh, nw = h, h * ar
        else:
            nw, nh = w, w / ar
        nx = x + (w - nw) / 2 if align == "c" else x
        ny = y + (h - nh) / 2
        if border:
            self.rect(nx - 0.05, ny - 0.05, nw + 0.1, nh + 0.1, "white", "hair", 0.75)
        self.s.shapes.add_picture(path, Inches(nx), Inches(ny), Inches(nw), Inches(nh))
        return (nx, ny, nw, nh)


def _set_cs_font(run):
    rPr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        el = rPr.find(qn(tag))
        if el is None:
            el = etree.SubElement(rPr, qn(tag))
        el.set("typeface", FONT)


# ----------------------------------------------------------------------------
# Table with all borders
# ----------------------------------------------------------------------------
def _cell_border(cell, color, w_pt):
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        old = tcPr.find(qn(tag))
        if old is not None:
            tcPr.remove(old)
        ln = etree.SubElement(tcPr, qn(tag), w=str(int(w_pt * 12700)), cap="flat", cmpd="sng", algn="ctr")
        sf = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(sf, qn("a:srgbClr"), val=PAL.get(color, color))
        etree.SubElement(ln, qn("a:prstDash"), val="solid")
    # borders must precede fill in schema order: move fill after borders
    for tag in ("a:solidFill", "a:noFill"):
        f = tcPr.find(qn(tag))
        if f is not None:
            tcPr.remove(f)
            tcPr.append(f)


def draw_table(cv, x, y, w, h_max, columns, rows, col_widths=None, where="", min_row=0.0, status_highlight=False):
    ncol = len(columns)
    cw = col_widths or [1] * ncol
    tot = float(sum(cw))
    widths = [w * c / tot for c in cw]
    pt = 18.0
    while True:
        def row_h(cells, bold):
            return max(min_row, max(text_height([str(c)], widths[i], pt, bold, space_after=0)
                                    for i, c in enumerate(cells)) + 0.06)
        hh = row_h(columns, True)
        rh = [row_h(r, False) for r in rows]
        total = hh + sum(rh)
        if total <= h_max or pt <= MIN_PT:
            break
        pt -= 0.5
    if total > h_max:
        WARNINGS.append("%s: table taller than space (%.2f > %.2f in)" % (where, total, h_max))
    gs = cv.s.shapes.add_table(len(rows) + 1, ncol, Inches(x), Inches(y), Inches(w), Inches(total))
    tbl = gs.table
    # strip default style banding
    tblPr = tbl._tbl.tblPr
    for a in ("firstRow", "bandRow", "firstCol", "lastRow", "lastCol", "bandCol"):
        tblPr.set(a, "0")
    sid = tblPr.find(qn("a:tableStyleId"))
    if sid is None:
        sid = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid.text = "{5940675A-B579-460E-94D1-54222C63F5DA}"  # No Style, Table Grid
    for i, wi in enumerate(widths):
        tbl.columns[i].width = Inches(wi)
    tbl.rows[0].height = Inches(hh)
    for r, hgt in enumerate(rh, 1):
        tbl.rows[r].height = Inches(hgt)
    for r in range(len(rows) + 1):
        for c in range(ncol):
            cell = tbl.cell(r, c)
            val = columns[c] if r == 0 else rows[r - 1][c] if c < len(rows[r - 1]) else ""
            cell.margin_left = cell.margin_right = Inches(0.06)
            cell.margin_top = cell.margin_bottom = Inches(0.03)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            tf.text = ""
            p = tf.paragraphs[0]
            st_col = None
            st_bold = False
            if status_highlight and r > 0 and c == ncol - 1:
                low_v = str(val).strip().lower()
                if "risk" in low_v or "block" in low_v:
                    st_col, st_bold = "crimson", True
                elif "done" in low_v:
                    st_col, st_bold = "navy", True
                elif "track" in low_v or "doing" in low_v:
                    st_col, st_bold = "blue", True
            parts = re.split(r"(\*\*.+?\*\*)", fix_units(str(val)))
            for part in parts:
                if not part:
                    continue
                b = (r == 0) or (c == 0) or st_bold
                if part.startswith("**") and part.endswith("**"):
                    part, b = part[2:-2], True
                run = p.add_run()
                run.text = part
                run.font.name = FONT
                run.font.size = Pt(pt)
                run.font.bold = b
                run.font.color.rgb = rgb("white" if r == 0 else (st_col if st_col else ("navy" if c == 0 else "ink")))
                _set_cs_font(run)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb("navy" if r == 0 else ("rose" if st_col == "crimson" else ("white" if r % 2 else "ice")))
            _cell_border(cell, "navy" if r == 0 else "pale", 0.75)
    return y + total


# ----------------------------------------------------------------------------
# Deck builder
# ----------------------------------------------------------------------------
class Deck:
    """Blue-black executive layout. Every text run >= 16 pt."""

    def __init__(self, spec, base_dir):
        self.spec = spec
        self.meta = spec.get("meta", {})
        self.base = base_dir
        self.prs = Presentation()
        self.prs.slide_width = Inches(SW)
        self.prs.slide_height = Inches(SH)
        self.layout = self.prs.slide_layouts[6]
        self.n = len(spec.get("slides", []))
        self.idx = 0
        self.glossary = dict(self.meta.get("glossary", {}) or {})

    def path(self, p):
        if not p:
            return p
        p = os.path.expanduser(p)
        return p if os.path.isabs(p) else os.path.join(self.base, p)

    def w(self, what):
        return "slide %d %s" % (self.idx, what)

    # ---- chrome ----------------------------------------------------------
    def new_slide(self):
        s = self.prs.slides.add_slide(self.layout)
        bg = s.background.fill
        bg.solid()
        bg.fore_color.rgb = rgb("white")
        return s, Canvas(s)

    def abbrev_text(self, sd):
        blob = json.dumps({k: v for k, v in sd.items() if k not in ("notes", "image", "images", "path", "type",
                                                                    "color", "section")}, ensure_ascii=False)
        blob = re.sub(r'"(?:path|image|color|type)"\s*:\s*"[^"]*"', "", blob)
        found = []
        keys = [k for k in self.glossary
                if re.search(r"(?<![A-Za-z0-9])" + re.escape(k) + r"(?![A-Za-z0-9])", blob)]
        # drop keys that are substrings of a longer found key at the same spot (DAS28 vs DAS28-ESR)
        keys = [k for k in keys if not any(k != o and k in o and o in blob and
                                           blob.count(k) == blob.count(o) for o in keys)]
        keys.sort(key=lambda z: blob.find(z))
        for k in keys:
            full = self.glossary[k]
            if re.search(re.escape(full) + r"\s*\(\s*" + re.escape(k) + r"\s*\)", blob, re.I):
                continue
            found.append("%s = %s" % (k, full))
        return "; ".join(found)

    def chrome(self, cv, sd):
        """Header (kicker, headline, rule, chapter progress) + footer. Returns (top, bottom)."""
        m = self.meta
        x0, x1 = 0.55, SW - 0.55
        secs = m.get("sections") or []
        # chapter progress: segmented bar top-right, active chapter filled
        if secs:
            active = sd.get("section")
            segw, gap = 0.42, 0.06
            bx = x1 - len(secs) * segw - (len(secs) - 1) * gap
            for i in range(len(secs)):
                on = (active is not None and i <= active)
                cv.rect(bx + i * (segw + gap), 0.42, segw, 0.07, "blue" if i == active else ("navy" if on else "pale"))
        cv.rect(0, 0, SW, 0.1, "navy")
        kick = sd.get("kicker") or ""
        if secs and sd.get("section") is not None and "·" not in kick:
            kick = ("%s · %s" % (kick, secs[sd["section"]])) if kick else secs[sd["section"]]
        if kick:
            cv.text(x0, 0.28, 9.4, 0.38, safe_upper(kick), 16, "blue", bold=True, min_pt=16, where=self.w("kicker"))
        head = sd.get("headline", "")
        hpt = fit_pt([head], x1 - x0, 1.0, 26, 22, True, self.w("headline"))
        hh = min(1.05, text_height([head], x1 - x0, hpt, True))
        cv.text(x0, 0.66, x1 - x0, hh, head, hpt, "navy", bold=True, fit=False)
        ry = 0.66 + hh + 0.08
        cv.rect(x0, ry, 0.9, 0.05, "blue")
        content_top = ry + 0.25
        # footer: source (left) + slide number (right)
        cv.line(x0, 6.98, x1, 6.98, "hair", 0.75)
        if sd.get("source"):
            cv.text(x0, 7.0, x1 - x0 - 1.3, 0.4, "Source: " + sd["source"], 16, "muted", italic=True,
                    min_pt=16, where=self.w("source"))
        cv.text(x1 - 1.2, 7.0, 1.2, 0.4, "%d / %d" % (self.idx, self.n), 16, "navy", bold=True, align="r",
                fit=False)
        bottom = 6.94
        ab = self.abbrev_text(sd)
        if ab:
            txt = "Abbreviations: " + ab
            hh2 = min(1.2, max(0.4, text_height([txt], x1 - x0, 16)))
            bottom -= hh2
            cv.text(x0, bottom, x1 - x0, hh2, txt, 16, "muted", where=self.w("abbreviations"))
        return content_top, bottom - 0.1

    def notes(self, s, sd):
        txt = sd.get("notes") or ""
        if len(txt.split()) < 12:
            WARNINGS.append(self.w("speaker notes shorter than 12 words"))
        tf = s.notes_slide.notes_text_frame
        tf.text = ""
        r = tf.paragraphs[0].add_run()
        r.text = txt
        r.font.name = FONT
        r.font.size = Pt(16)
        r.font.color.rgb = rgb("ink")

    # ---- components ------------------------------------------------------
    def banner_h(self, text, w=SW - 1.1):
        return max(0.6, text_height([text], w - 0.5, 18, True) + 0.08) if text else 0

    def banner(self, cv, y, text, color="navy", x=0.55, w=SW - 1.1):
        h = self.banner_h(text, w)
        cv.rect(x, y, w, h, "crimson" if color == "crimson" else "navy")
        cv.text(x + 0.3, y, w - 0.5, h, text, 18, "white", bold=True, anchor="m", where=self.w("banner"))
        return h

    def tile(self, cv, x, y, w, h, t, color):
        color = color if color in ("crimson",) else "blue"
        cv.rect(x, y, w, h, "ice" if color != "crimson" else "rose")
        cv.rect(x, y, 0.07, h, color if color == "crimson" else "navy")
        iy = y + 0.12
        if t.get("value") and t.get("label") and h < 2.3:
            if not t.get("text"):
                iy = y + max(0.08, (h - 0.62) / 2)
            vw = min(2.0, 0.35 + 0.24 * len(str(t["value"])))
            cv.text(x + 0.22, iy, vw, 0.62, t["value"], 30, color, bold=True, min_pt=20, where=self.w("tile value"))
            lh = min(0.7, text_height([t["label"]], w - vw - 0.4, 17, True))
            cv.text(x + 0.25 + vw, iy + max(0, 0.62 - lh) / 2, w - vw - 0.4, lh, t["label"], 17, "navy", bold=True,
                    min_pt=16, where=self.w("tile label"))
            iy += max(0.66, lh + 0.04)
        else:
            if t.get("value"):
                cv.text(x + 0.25, iy, w - 0.4, 0.62, t["value"], 32, color, bold=True, min_pt=22,
                        where=self.w("tile value"))
                iy += 0.64
            if t.get("label"):
                lh = text_height([t["label"]], w - 0.4, 18, True)
                cv.text(x + 0.25, iy, w - 0.4, lh, t["label"], 18, "navy", bold=True, min_pt=16,
                        where=self.w("tile label"))
                iy += lh
        if t.get("text") and y + h - iy > 0.4:
            cv.text(x + 0.25, iy, w - 0.4, y + h - iy - 0.06, t["text"], 17, "ink", where=self.w("tile text"))
        elif t.get("text"):
            WARNINGS.append(self.w("tile text dropped: no room"))

    def figure_block(self, cv, x, y, w, h, path, label, caption, explanation):
        cap = ("**%s** %s" % (label or "", caption or "")).strip() if (label or caption) else ""
        exp = ("**Figure explanation:** " + explanation) if explanation else ""
        cap_h = text_height([cap], w, 17) if cap else 0
        exp_h = text_height([exp], w, 16) if exp else 0
        img_h = h - cap_h - exp_h - 0.1
        if img_h < 2.2:
            WARNINGS.append(self.w("figure squeezed to %.2f in; shorten explanation" % img_h))
            img_h = 2.2
        cv.image(self.path(path), x + 0.05, y + 0.05, w - 0.1, img_h - 0.1)
        cy = y + img_h + 0.04
        if cap:
            cv.text(x, cy, w, cap_h, cap, 17, "navy", fit=False)
            cy += cap_h
        if exp:
            cv.text(x, cy, w, exp_h + 0.02, exp, 16, "muted", where=self.w("figure explanation"))

    # ---- slide types -----------------------------------------------------
    def s_cover(self, sd):
        m = self.meta
        s, cv = self.new_slide()
        band = 4.3
        cv.rect(0, 0, SW, band, "navy")
        cv.rect(0, band, SW, 0.06, "blue")
        logo = self.path(m.get("logo"))
        if logo and os.path.isfile(logo):
            cv.rect(SW - 1.95, 0.45, 1.4, 1.4, "white", shape=MSO_SHAPE.OVAL)
            cv.image(logo, SW - 1.85, 0.55, 1.2, 1.2, border=False)
        cv.text(0.7, 0.45, 10.3, 0.42, safe_upper(m.get("event", "")), 17, "pale", bold=True, min_pt=16,
                where="cover event")
        tpt = fit_pt([m.get("title", "")], 10.6, 2.3, 34, 24, True, "cover title")
        th = min(2.3, text_height([m.get("title", "")], 10.6, tpt, True))
        cv.text(0.7, 0.92, 10.6, th, m.get("title", ""), tpt, "white", bold=True, fit=False)
        cv.text(0.7, 0.92 + th + 0.1, 11.4, band - th - 1.15, m.get("subtitle", ""), 19, "pale", italic=True,
                min_pt=16, where="cover subtitle")
        cols = [("PRESENTED BY", m.get("presenter", ""), m.get("presenter_role", "")),
                ("SUPERVISOR", m.get("supervisor", ""), m.get("supervisor_role", "")),
                ("INSTITUTE", m.get("institute", ""), m.get("date", ""))]
        kp = sd.get("kpis") or []
        cw = (SW - 1.4) / 3
        y0 = band + 0.25
        for i, (k, v, sub) in enumerate(cols):
            x = 0.7 + i * cw
            cv.text(x, y0, cw - 0.25, 0.36, k, 16, "blue", bold=True, fit=False)
            vh = min(0.75, text_height([v], cw - 0.25, 18, True))
            cv.text(x, y0 + 0.36, cw - 0.25, vh, v, 18, "navy", bold=True, min_pt=16, where="cover meta")
            cv.text(x, y0 + 0.36 + vh, cw - 0.25, 1.25 - vh, sub, 16, "muted", where="cover meta sub")
        if kp:
            n = len(kp)
            yk = y0 + 1.68
            hk = SH - 0.2 - yk
            tw = (SW - 1.4) / n
            cv.line(0.7, yk - 0.05, SW - 0.7, yk - 0.05, "hair", 1.0)
            for i, k in enumerate(kp):
                x = 0.7 + i * tw
                if i:
                    cv.line(x - 0.1, yk + 0.1, x - 0.1, yk + hk - 0.05, "hair", 1.0)
                cv.text(x, yk + 0.02, tw - 0.25, 0.6, k.get("value", ""), 30, "blue", bold=True, min_pt=20,
                        where="cover kpi")
                cv.text(x, yk + 0.6, tw - 0.25, hk - 0.6, k.get("label", ""), 16, "navy", bold=True,
                        where="cover kpi label")
        ab = self.abbrev_text(dict(sd, _m=[m.get("title"), m.get("subtitle"), m.get("event")]))
        if ab:
            WARNINGS.append("cover uses acronyms without expansion: %s" % ab)
        self.notes(s, sd)

    def s_roadmap(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        items = sd.get("items", [])
        n = max(1, len(items))
        rh = min(0.95, (bot - top) / n)
        d = min(0.46, rh * 0.65)
        cx = 0.82
        if n > 1:
            cv.line(cx, top + rh * 0.5, cx, top + (n - 0.5) * rh, "pale", 2.5)
        for i, it in enumerate(items):
            y = top + i * rh
            ncol = "navy" if i == 0 else ("blue" if i == n - 1 else "steel")
            cv.oval(cx - d / 2, y + (rh - d) / 2, d, ncol)
            cv.text(1.18, y, 0.68, rh, it.get("num", str(i + 1)).zfill(2), 26, "blue", bold=True, anchor="m",
                    fit=False)
            cv.text(1.94, y, 4.25, rh, it.get("title", ""), 20, "navy", bold=True, anchor="m", min_pt=16,
                    where=self.w("roadmap title"))
            cv.text(6.28, y, SW - 6.83, rh, it.get("text", ""), 17, "ink", anchor="m", where=self.w("roadmap text"))
            if i < n - 1:
                cv.line(1.18, y + rh, SW - 0.55, y + rh, "hair", 0.75)
        self.notes(s, sd)

    def s_hero(self, sd):
        """Big figure left; right column holds compact insight tiles and the figure explanation.
        Wide figures (aspect > 1.9) keep caption + explanation underneath instead."""
        from pptx.parts.image import Image as PImage
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        tiles = sd.get("tiles", [])[:3]
        path = self.path(sd.get("image"))
        ar = 1.4
        if path and os.path.isfile(path):
            iw_px, ih_px = PImage.from_file(path).size
            ar = iw_px / float(ih_px)
        H = bot - top
        cap = ("**%s** %s" % (sd.get("fig_label", ""), sd.get("caption", ""))).strip()
        exp = sd.get("explanation", "")
        side = ar <= 1.9 and (tiles or exp)
        if not side:
            iw = 8.1 if tiles else SW - 1.1
            self.figure_block(cv, 0.55, top, iw, H, sd.get("image"), sd.get("fig_label"), sd.get("caption"), exp)
            rx, rw, ry, rbot = 0.55 + iw + 0.3, SW - 0.55 - (0.55 + iw + 0.3), top, bot
        else:
            # image sized to full height, capped so the right column keeps >= 3.9 in
            iw = min(SW - 1.1 - 4.2, H * ar + 0.1)
            cv.image(path, 0.6, top + 0.05, iw - 0.1, H - 0.1)
            rx = 0.55 + iw + 0.3
            rw = SW - 0.55 - rx
            # explanation block at the bottom of the right column
            etxt = [cap] + (["**Figure explanation:** " + exp] if exp else [])
            eh = text_height(etxt, rw - 0.3, 16) + 0.1
            ey = bot - eh
            cv.rect(rx, ey, rw, eh, "white", "hair", 1.0)
            cv.text(rx + 0.15, ey + 0.04, rw - 0.3, eh - 0.06, etxt, 16, "ink", where=self.w("figure explanation"))
            ry, rbot = top, ey - 0.18
        if tiles:
            n = len(tiles)
            gap = 0.14
            need = []
            for t in tiles:
                h = 0.2 + 0.66
                if t.get("text"):
                    h += text_height([t["text"]], rw - 0.45, 17) + 0.02
                need.append(h)
            avail = rbot - ry - gap * (n - 1)
            scale = min(1.6, avail / sum(need)) if sum(need) else 1
            if scale < 1:
                WARNINGS.append(self.w("tiles squeezed (%.0f%%); shorten tile text" % (100 * scale)))
            y = ry
            for t, h in zip(tiles, need):
                th = min(h * max(scale, 1.0), h + 0.35) if scale >= 1 else h * scale
                self.tile(cv, rx, y, rw, th, t, t.get("color"))
                y += th + gap
        self.notes(s, sd)

    def s_flow(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        steps = sd.get("steps", [])
        bn = sd.get("banner")
        bh = self.banner_h(bn)
        n = max(1, len(steps))
        aw = 0.3
        w = (SW - 1.1 - (aw + 0.2) * (n - 1)) / n
        y = top
        h = bot - y - (bh + 0.25 if bn else 0)
        th = max([text_height([st.get("title", "")], w - 0.4, 20, True) for st in steps] or [0.4])
        body_max = h - 1.05 - th
        tpt = 20
        while tpt > MIN_PT and max(text_height([st.get("text", "")], w - 0.4, tpt) for st in steps) > body_max:
            tpt -= 0.5
        h = min(h, 1.05 + th + max(text_height([st.get("text", "")], w - 0.4, tpt) for st in steps) + 0.25)
        for i, st in enumerate(steps):
            x = 0.55 + i * (w + aw + 0.2)
            cv.rect(x, y, w, h, "ice")
            cv.rect(x, y, w, 0.07, "navy")
            cv.text(x + 0.2, y + 0.2, 1.2, 0.7, "%02d" % (i + 1), 32, "blue", bold=True, fit=False)
            cv.text(x + 0.2, y + 0.95, w - 0.4, th, st.get("title", ""), 20, "navy", bold=True, fit=False)
            cv.text(x + 0.2, y + 1.0 + th, w - 0.4, h - 1.05 - th, st.get("text", ""), tpt, "ink", fit=False)
            if i < n - 1:
                cv.arrow(x + w + 0.1, y + h / 2 - 0.25, aw, 0.5, "blue")
        if bn:
            self.banner(cv, min(y + h + 0.35, bot - bh), bn)
        self.notes(s, sd)

    def s_cards(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        cards = sd.get("cards", [])
        bn = sd.get("banner")
        bh = self.banner_h(bn)
        n = max(1, len(cards))
        gap = 0.25
        w = (SW - 1.1 - gap * (n - 1)) / n
        y = top
        h = bot - y - (bh + 0.25 if bn else 0)
        th = max(text_height([c.get("title", "")], w - 0.5, 20, True) for c in cards) if cards else 0.5
        tgh = max([text_height([safe_upper(c["tag"])], w - 0.5, 16, True) for c in cards if c.get("tag")] or [0])
        head_h = 0.22 + (tgh + 0.02 if tgh else 0) + th + 0.23
        body_max = h - head_h - 0.15
        tpt = 20
        while tpt > MIN_PT and max(text_height([c.get("text", "")], w - 0.5, tpt) for c in cards) > body_max:
            tpt -= 0.5
        body = max(text_height([c.get("text", "")], w - 0.5, tpt) for c in cards)
        h = min(h, head_h + body + 0.3)
        for i, cd in enumerate(cards):
            x = 0.55 + i * (w + gap)
            red = cd.get("color") == "crimson"
            cv.rect(x, y, w, h, "white", "hair", 1.0)
            cv.rect(x, y, w, 0.08, "crimson" if red else "navy")
            iy = y + 0.22
            if cd.get("tag"):
                cv.text(x + 0.25, iy, w - 0.5, tgh, safe_upper(cd["tag"]), 16, "crimson" if red else "blue",
                        bold=True, fit=False)
                iy += tgh + 0.02
            cv.text(x + 0.25, iy, w - 0.5, th, cd.get("title", ""), 20, "navy", bold=True, min_pt=16,
                    where=self.w("card title"))
            iy += th + 0.08
            cv.rect(x + 0.25, iy, 0.5, 0.035, "blue")
            iy += 0.15
            cv.text(x + 0.25, iy, w - 0.5, y + h - iy - 0.08, cd.get("text", ""), tpt, "ink", fit=False)
        if bn:
            self.banner(cv, min(y + h + 0.3, bot - bh), bn, sd.get("banner_color", "navy"))
        self.notes(s, sd)

    def s_table(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        bn = sd.get("banner")
        bh = self.banner_h(bn)
        avail = bot - top - (bh + 0.25 if bn else 0)
        ty = draw_table(cv, 0.55, top, SW - 1.1, avail, sd.get("columns", []), sd.get("rows", []),
                        sd.get("col_widths"), where=self.w("table"), min_row=0.5)
        if bn:
            self.banner(cv, min(ty + 0.3, bot - bh), bn, sd.get("banner_color", "navy"))
        self.notes(s, sd)

    def s_formula(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        bands = sd.get("bands", [])[:2]
        n = max(1, len(bands))
        gap = 0.25
        bh_max = (bot - top - gap * (n - 1)) / n
        x, w = 0.55, SW - 1.1
        half = (w - 0.7) / 2
        y = top
        for i, b in enumerate(bands):
            eq_pt = fit_pt([b.get("eq", "")], w - 0.8, 0.75, 26, 18, True, self.w("equation"))
            eq_h = max(0.85, text_height([b.get("eq", "")], w - 0.8, eq_pt, True) + 0.15)
            need = max(text_height(["Symbols: " + b.get("symbols", "")], half, 17),
                       text_height(["Worked example: " + b.get("example", "")], half, 17))
            bh = min(bh_max, 0.55 + eq_h + 0.15 + need + 0.15)
            cv.rect(x, y, w, bh, "white", "hair", 1.0)
            cv.rect(x, y, 0.07, bh, "navy")
            cv.text(x + 0.25, y + 0.08, w * 0.5, 0.42, b.get("title", ""), 19, "navy", bold=True, min_pt=16,
                    where=self.w("formula title"))
            cv.text(x + w * 0.5, y + 0.08, w * 0.5 - 0.2, 0.42, b.get("cite", ""), 16, "blue", italic=True,
                    align="r", where=self.w("formula citation"))
            cv.rect(x + 0.25, y + 0.55, w - 0.45, eq_h, "ice")
            cv.text(x + 0.4, y + 0.55, w - 0.8, eq_h, b.get("eq", ""), eq_pt, "navy", bold=True, align="c",
                    anchor="m", fit=False)
            ly = y + 0.55 + eq_h + 0.15
            lh = y + bh - ly - 0.08
            cv.text(x + 0.25, ly, half, lh, "**Symbols:** " + b.get("symbols", ""), 17, "ink",
                    where=self.w("formula symbols"))
            cv.line(x + 0.35 + half, ly, x + 0.35 + half, ly + lh, "hair", 1.0)
            cv.text(x + 0.45 + half, ly, half, lh, "**Worked example:** " + b.get("example", ""), 17, "navy",
                    where=self.w("formula example"))
            y += bh + gap
        self.notes(s, sd)

    def s_gallery(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        imgs = sd.get("images", [])
        exp = sd.get("explanation")
        exp_txt = ("**Figure explanation:** " + exp) if exp else ""
        exp_h = text_height([exp_txt], SW - 1.1, 16) if exp else 0
        n = max(1, len(imgs))
        gap = 0.25
        w = (SW - 1.1 - gap * (n - 1)) / n
        h = bot - top - exp_h - 0.1
        for i, im in enumerate(imgs):
            x = 0.55 + i * (w + gap)
            cap = ("**%s** %s" % (im.get("badge", ""), im.get("caption", ""))).strip()
            ch = text_height([cap], w, 17)
            cv.image(self.path(im.get("path")), x + 0.05, top + 0.05, w - 0.1, h - ch - 0.15)
            cv.text(x, top + h - ch, w, ch, cap, 17, "navy", where=self.w("gallery caption"))
        if exp:
            cv.text(0.55, bot - exp_h, SW - 1.1, exp_h, exp_txt, 16, "muted", where=self.w("gallery explanation"))
        self.notes(s, sd)

    def s_kpi(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        ms = sd.get("metrics", [])
        bn = sd.get("banner")
        bh = self.banner_h(bn)
        n = max(1, len(ms))
        gap = 0.3
        w = (SW - 1.1 - gap * (n - 1)) / n
        h = bot - top - (bh + 0.25 if bn else 0)
        for i, mt in enumerate(ms):
            x = 0.55 + i * (w + gap)
            red = mt.get("color") == "crimson"
            cv.rect(x, top, w, h, "rose" if red else "ice")
            cv.rect(x, top, w, 0.08, "crimson" if red else "navy")
            cv.text(x + 0.25, top + 0.3, w - 0.5, 1.0, mt.get("value", ""), 44, "crimson" if red else "blue",
                    bold=True, min_pt=24, where=self.w("kpi value"))
            lh = text_height([mt.get("label", "")], w - 0.5, 20, True)
            cv.text(x + 0.25, top + 1.35, w - 0.5, lh, mt.get("label", ""), 20, "navy", bold=True, min_pt=16,
                    where=self.w("kpi label"))
            cv.text(x + 0.25, top + 1.4 + lh, w - 0.5, h - 1.5 - lh, mt.get("text", ""), 17, "ink",
                    where=self.w("kpi text"))
        if bn:
            self.banner(cv, bot - bh, bn)
        self.notes(s, sd)

    def s_status(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        done_l = sd.get("done", [])
        doing_l = sd.get("doing", [])
        blk_l = sd.get("blocked", [])
        n_d, n_g, n_b = len(done_l), len(doing_l), len(blk_l)
        tot = n_d + n_g + n_b
        pct = int(round(100.0 * n_d / tot)) if tot else 0
        summary = "WORK DONE: %d%% DONE (%d/%d)  |  %d IN PROGRESS  |  %d BLOCKED" % (pct, n_d, tot, n_g, n_b)
        cv.text(0.55, top, SW - 1.1, 0.36, summary, 16, "navy", bold=True, min_pt=16, where=self.w("status summary"))
        bw = SW - 1.1
        by = top + 0.36
        bh_bar = 0.24
        segs = [(c, col) for c, col in ((n_d, "navy"), (n_g, "blue"), (n_b, "crimson")) if c > 0]
        if not segs:
            cv.rect(0.55, by, bw, bh_bar, "pale")
        else:
            sg = 0.05
            uw = bw - sg * (len(segs) - 1)
            raw = [max(0.45, uw * c / float(tot)) for c, _ in segs]
            sc = uw / sum(raw)
            bx = 0.55
            for r_w, (_, col) in zip(raw, segs):
                sw_i = r_w * sc
                cv.rect(bx, by, sw_i, bh_bar, col)
                bx += sw_i + sg

        y_col = top + 0.72
        cols = [("DONE", "navy", done_l), ("IN PROGRESS", "blue", doing_l), ("BLOCKED", "crimson", blk_l)]
        gap = 0.3
        w = (SW - 1.1 - gap * 2) / 3
        h = bot - y_col
        for i, (title, c, items) in enumerate(cols):
            x = 0.55 + i * (w + gap)
            cv.rect(x, y_col, w, h, "rose" if c == "crimson" else "ice")
            cv.rect(x, y_col, w, 0.54, c)
            cv.text(x + 0.2, y_col, w - 0.4, 0.54, "%s  ·  %d" % (title, len(items)), 18, "white", bold=True,
                    anchor="m", fit=False)
            items = items[:4] or ["Nothing to report"]
            slot = (h - 0.72) / max(3, len(items))
            pt = 18.5
            while pt > MIN_PT and max(text_height([it], w - 0.6, pt) for it in items) > slot - 0.05:
                pt -= 0.5
            iy = y_col + 0.68
            for j, it in enumerate(items):
                ih = min(slot, text_height([it], w - 0.6, pt) + 0.08)
                cv.rect(x + 0.22, iy + 0.12, 0.1, 0.1, c)
                cv.text(x + 0.42, iy, w - 0.6, ih, it, pt, "ink", where=self.w("status item"))
                iy += ih + 0.12
        self.notes(s, sd)

    def s_plan(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        tasks = sd.get("tasks", [])
        bn = sd.get("banner")
        bh = self.banner_h(bn)
        n_t = len(tasks)
        table_top = top
        if n_t:
            x0, x1 = 0.55, SW - 0.55
            tw = (x1 - x0) / n_t
            lx0 = x0 + tw * 0.5 if n_t > 1 else x0 + 0.6
            lx1 = x0 + (n_t - 0.5) * tw if n_t > 1 else x1 - 0.6
            cv.line(lx0, top + 0.20, lx1, top + 0.20, "pale", 2.5)
            cmap = {"done": "navy", "on-track": "blue", "at-risk": "crimson", "planned": "steel"}
            for i, t in enumerate(tasks):
                cx = x0 + (i + 0.5) * tw
                col = cmap.get(t.get("status", "planned"), "steel")
                cv.oval(cx - 0.15, top + 0.05, 0.30, col)
                due_lbl = str(t.get("due") or ("Task %d" % (i + 1)))
                cv.text(x0 + i * tw + 0.04, top + 0.39, tw - 0.08, 0.36, due_lbl, 16, col, bold=True, align="c",
                        min_pt=16, where=self.w("plan milestone due"))
            table_top = top + 0.84
        lab = {"planned": "Planned", "on-track": "On track", "at-risk": "At risk", "done": "Done"}
        rows = [[t.get("task", ""), t.get("owner", ""), t.get("due", ""),
                 lab.get(t.get("status", "planned"), t.get("status", ""))] for t in tasks]
        avail = bot - table_top - (bh + 0.25 if bn else 0)
        ty = draw_table(cv, 0.55, table_top, SW - 1.1, avail, ["Task", "Owner", "Due", "Status"], rows,
                        [7, 1.8, 1.5, 1.7], where=self.w("plan"), min_row=0.42, status_highlight=True)
        if bn:
            self.banner(cv, min(ty + 0.25, bot - bh), bn)
        self.notes(s, sd)

    def s_progress(self, sd):
        """Visual horizontal completion bars dashboard for work done across streams."""
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        items = sd.get("items", [])[:6]
        bn = sd.get("banner")
        bh = self.banner_h(bn)
        avail = bot - top - (bh + 0.25 if bn else 0)
        n = max(1, len(items))
        gap = 0.14
        rh = min(0.92, (avail - gap * (n - 1)) / n)
        bar_h = max(0.24, min(0.36, rh * 0.52))
        lbl_w = 3.60
        tx, tw = 4.30, 5.85
        rx, rw = tx + tw + 0.18, SW - 0.55 - (tx + tw + 0.18)
        cmap = {"done": "navy", "doing": "blue", "on-track": "blue", "blocked": "crimson", "at-risk": "crimson", "planned": "steel"}
        y = top
        for i, it in enumerate(items):
            pct = max(0.0, min(100.0, float(it.get("pct", 0))))
            st = it.get("status", "done" if pct >= 100 else "doing")
            col = cmap.get(st, "blue")
            lbl_txt = it.get("label", "")
            det_txt = it.get("detail", "")
            lbl_h = text_height([lbl_txt], lbl_w, 17, True)
            det_h = text_height([det_txt], lbl_w, 16) if det_txt else 0.0
            if det_txt and (lbl_h + det_h <= rh - 0.02):
                cv.text(0.55, y + 0.02, lbl_w, lbl_h, lbl_txt, 17, "navy", bold=True, min_pt=16,
                        where=self.w("progress label"))
                cv.text(0.55, y + 0.02 + lbl_h, lbl_w, rh - lbl_h - 0.02, det_txt, 16, "muted",
                        min_pt=16, where=self.w("progress detail"))
            else:
                cv.text(0.55, y, lbl_w, rh, lbl_txt, 17, "navy", bold=True, anchor="m", min_pt=16,
                        where=self.w("progress label"))
            by = y + (rh - bar_h) / 2
            cv.rect(tx, by, tw, bar_h, "ice", "hair", 0.75)
            if pct > 0:
                fw = max(0.28, tw * pct / 100.0)
                cv.rect(tx, by, fw, bar_h, col)
            met = str(it.get("metric") or "").strip()
            rtxt = ("%d%% · %s" % (int(round(pct)), met)) if met else ("%d%%" % int(round(pct)))
            cv.text(rx, y, rw, rh, rtxt, 17, col, bold=True, align="r", anchor="m", min_pt=16,
                    where=self.w("progress metric"))
            if i < n - 1:
                cv.line(0.55, y + rh + gap * 0.5, SW - 0.55, y + rh + gap * 0.5, "hair", 0.5)
            y += rh + gap
        if bn:
            self.banner(cv, min(y + 0.15, bot - bh), bn, sd.get("banner_color", "navy"))
        self.notes(s, sd)

    def s_bars(self, sd):
        """Visual horizontal benchmark bar chart with optional threshold line and KPI tiles."""
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        items = sd.get("items", [])[:7]
        tiles = sd.get("tiles", [])[:3]
        bn = sd.get("banner")
        bh = self.banner_h(bn)
        avail = bot - top - (bh + 0.25 if bn else 0)
        cw = 8.2 if tiles else (SW - 1.1)
        lbl_w = 2.65 if tiles else 3.25
        val_w = 1.35
        bx0 = 0.55 + lbl_w + 0.12
        bw = cw - lbl_w - val_w - 0.24
        max_v = float(sd.get("max_value") or max([float(it.get("value", 0)) for it in items] + [1.0]))
        if max_v <= 0:
            max_v = 1.0
        thr = sd.get("threshold")
        top_pad = 0.42 if thr else 0.10
        n = max(1, len(items))
        gap = 0.12
        rh = min(0.76, (avail - top_pad - gap * (n - 1)) / n)
        bar_h = max(0.24, min(0.40, rh * 0.68))
        y_end = top + top_pad + n * rh + (n - 1) * gap
        cv.line(bx0, top + top_pad - 0.04, bx0, y_end, "navy", 1.25)
        if thr:
            tv = float(thr.get("value", 0))
            tx_ref = bx0 + bw * max(0.0, min(1.0, tv / max_v))
            cv.line(tx_ref, top + top_pad - 0.06, tx_ref, y_end + 0.04, "crimson", 1.75)
            tlbl = str(thr.get("label") or ("Target " + str(tv)))
            lw_t = min(2.6, max(1.4, len(tlbl) * 0.115 + 0.3))
            tx_box = min(bx0 + bw - lw_t, max(bx0, tx_ref - lw_t / 2))
            cv.text(tx_box, top, lw_t, 0.34, tlbl, 16, "crimson", bold=True, align="c", min_pt=16,
                    where=self.w("bars threshold"))
        for i, it in enumerate(items):
            y = top + top_pad + i * (rh + gap)
            v = max(0.0, float(it.get("value", 0)))
            col = it.get("color", "blue")
            if col not in ("navy", "blue", "steel", "crimson"):
                col = "blue"
            cv.text(0.55, y, lbl_w, rh, it.get("label", ""), 17, "navy", bold=True, anchor="m", min_pt=16,
                    where=self.w("bars label"))
            by = y + (rh - bar_h) / 2
            cv.rect(bx0, by, bw, bar_h, "mist")
            fw = max(0.24, bw * min(1.0, v / max_v)) if v > 0 else 0.0
            if fw > 0:
                cv.rect(bx0, by, fw, bar_h, col)
            disp = str(it.get("display") if it.get("display") is not None else v)
            cv.text(bx0 + bw + 0.12, y, val_w, rh, disp, 17, col, bold=True, align="r", anchor="m", min_pt=16,
                    where=self.w("bars value"))
        if tiles:
            rx = 0.55 + cw + 0.3
            rw = SW - 0.55 - rx
            tn = len(tiles)
            tgap = 0.14
            need = []
            for t in tiles:
                h_t = 0.2 + 0.66
                if t.get("text"):
                    h_t += text_height([t["text"]], rw - 0.45, 17) + 0.02
                need.append(h_t)
            avail_t = avail - tgap * (tn - 1)
            scale = min(1.6, avail_t / sum(need)) if sum(need) else 1
            ty_t = top
            for t, h_t in zip(tiles, need):
                th_t = min(h_t * max(scale, 1.0), h_t + 0.35) if scale >= 1 else h_t * scale
                self.tile(cv, rx, ty_t, rw, th_t, t, t.get("color"))
                ty_t += th_t + tgap
        if bn:
            self.banner(cv, min(y_end + 0.20, bot - bh), bn, sd.get("banner_color", "navy"))
        self.notes(s, sd)

    def s_asks(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        items = sd.get("items", [])[:3]
        n = max(1, len(items))
        gap = 0.25
        heads = [("ISSUE", "crimson"), ("IMPACT IF UNRESOLVED", "steel"), ("DECISION NEEDED", "navy")]
        cw = (SW - 1.1 - 0.5) / 3
        rh_max = (bot - top - 0.5 - gap * (n - 1)) / n
        need = max([text_height([it.get(k, "")], cw - 0.45, 20, k == "ask")
                    for it in items for k in ("issue", "impact", "ask")] or [1])
        rh = min(rh_max, max(1.4, need + 0.4))
        for k, (hd, c) in enumerate(heads):
            cv.text(0.55 + k * (cw + 0.25), top, cw, 0.4, hd, 16, c, bold=True, fit=False)
        for i, it in enumerate(items):
            y = top + 0.5 + i * (rh + gap)
            for k, (key, (hd, c)) in enumerate(zip(("issue", "impact", "ask"), heads)):
                x = 0.55 + k * (cw + 0.25)
                cv.rect(x, y, cw, rh, "navy" if k == 2 else ("rose" if k == 0 else "ice"))
                cv.text(x + 0.22, y + 0.08, cw - 0.4, rh - 0.16, it.get(key, ""), 20,
                        "white" if k == 2 else "ink", bold=(k == 2), anchor="m", where=self.w("asks"))
                if k < 2:
                    cv.arrow(x + cw + 0.04, y + rh / 2 - 0.15, 0.17, 0.3, "steel")
        self.notes(s, sd)

    def s_qa(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        pairs = sd.get("pairs", [])[:2]
        n = max(1, len(pairs))
        gap = 0.3
        ph_max = (bot - top - gap * (n - 1)) / n
        y = top
        for i, p in enumerate(pairs):
            qtxt = "Q%d.  %s" % (i + 1 + sd.get("q_offset", 0), p.get("q", ""))
            qpt = fit_pt([qtxt], SW - 1.6, 1.0, 20, 16, True, self.w("question"))
            qh = max(0.6, text_height([qtxt], SW - 1.6, qpt, True) + 0.06)
            atxt = p.get("a", "")
            apt = fit_pt([atxt], SW - 1.6, ph_max - qh - 0.2, 19, MIN_PT, False, self.w("answer"))
            ah = min(ph_max - qh, text_height([atxt], SW - 1.6, apt) + 0.25)
            cv.rect(0.55, y, SW - 1.1, qh, "navy")
            cv.text(0.8, y, SW - 1.6, qh, qtxt, qpt, "white", bold=True, anchor="m", fit=False)
            cv.rect(0.55, y + qh, SW - 1.1, ah, "ice")
            cv.rect(0.55, y + qh, 0.07, ah, "blue")
            cv.text(0.8, y + qh + 0.1, SW - 1.6, ah - 0.14, atxt, apt, "ink", fit=False)
            y += qh + ah + gap
        self.notes(s, sd)

    def s_closing(self, sd):
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        pts = sd.get("points", [])
        nxt = sd.get("next")
        lw = 7.9 if nxt else SW - 1.1
        n = max(1, len(pts))
        gap = 0.15
        rh = (bot - top - gap * (n - 1)) / n
        for i, p in enumerate(pts):
            y = top + i * (rh + gap)
            cv.rect(0.55, y, lw, rh, "ice")
            cv.text(0.65, y, 0.9, rh, "%d" % (i + 1), 34, "blue", bold=True, align="c", anchor="m", fit=False)
            th = text_height([p.get("title", "")], lw - 1.3, 20, True)
            cv.text(1.6, y + 0.08, lw - 1.2, th, p.get("title", ""), 20, "navy", bold=True, min_pt=16,
                    where=self.w("closing title"))
            cv.text(1.6, y + 0.1 + th, lw - 1.2, rh - th - 0.14, p.get("text", ""), 17, "ink",
                    where=self.w("closing text"))
        if nxt:
            x = 0.55 + lw + 0.3
            w = SW - 0.55 - x
            cv.rect(x, top, w, bot - top, "navy")
            cv.rect(x, top, w, 0.07, "blue")
            cv.text(x + 0.3, top + 0.3, w - 0.6, 0.45, "NEXT STEPS", 17, "pale", bold=True, fit=False)
            cv.text(x + 0.3, top + 0.85, w - 0.6, bot - top - 1.1, nxt, 20, "white", where=self.w("closing next"))
        self.notes(s, sd)

    def s_gantt(self, sd):
        """Timeline matrix: rows = work streams, columns = periods, cells = done/doing/planned/''."""
        s, cv = self.new_slide()
        top, bot = self.chrome(cv, sd)
        cols = sd.get("columns", [])
        rows = sd.get("rows", [])
        legend = sd.get("legend") or {"done": "Completed", "doing": "In progress", "planned": "Planned"}
        fill = {"done": "navy", "doing": "blue", "planned": "pale"}
        lw = sd.get("label_width", 3.4)
        x0 = 0.55
        cw = (SW - 1.1 - lw) / max(1, len(cols))
        hh = max(text_height([c], cw, 16, True) for c in cols) if cols else 0.5
        leg_h = 0.4
        rh = min(0.5, (bot - top - hh - leg_h - 0.06) / max(1, len(rows)))
        if rh < 0.27:
            WARNINGS.append(self.w("gantt rows too tight (%.2f in)" % rh))
        for j, c in enumerate(cols):
            cv.text(x0 + lw + j * cw, top, cw, hh, c, 16, "navy", bold=True, align="c", anchor="b", fit=False)
        y = top + hh + 0.04
        cv.line(x0, y, SW - 0.55, y, "navy", 1.25)
        for i, r in enumerate(rows):
            ry = y + i * rh
            if i % 2 == 1:
                cv.rect(x0, ry, SW - 1.1, rh, "mist")
            cv.text(x0, ry, lw - 0.1, rh, r.get("label", ""), 16, "ink", bold=r.get("bold", False), anchor="m",
                    fit=False)
            for j, st in enumerate(r.get("cells", [])):
                if st in fill:
                    cv.rect(x0 + lw + j * cw + 0.04, ry + 0.05, cw - 0.08, rh - 0.1, fill[st])
        ly = y + len(rows) * rh + 0.12
        lx = x0
        for key in ("done", "doing", "planned"):
            if key not in legend:
                continue
            cv.rect(lx, ly + 0.1, 0.4, 0.22, fill[key])
            tw = 0.25 + len(legend[key]) * 0.1
            cv.text(lx + 0.48, ly, tw, 0.42, legend[key], 16, "ink", anchor="m", fit=False)
            lx += 0.55 + tw + 0.3
        self.notes(s, sd)

    def s_section(self, sd):
        s, cv = self.new_slide()
        cv.rect(0, 0, SW, SH, "navy")
        cv.rect(0.9, 2.2, 0.08, 3.0, "blue")
        cv.text(1.2, 2.1, 10, 0.5, safe_upper(sd.get("kicker", "")), 18, "pale", bold=True, fit=False)
        cv.text(1.2, 2.65, 11, 1.4, sd.get("headline", ""), 36, "white", bold=True, min_pt=24,
                where=self.w("section title"))
        cv.text(1.2, 4.1, 11, 1.1, sd.get("text", ""), 20, "pale", italic=True, where=self.w("section text"))
        self.notes(s, sd)

    # ---- build -----------------------------------------------------------
    def build(self, out):
        for i, sd in enumerate(self.spec.get("slides", []), 1):
            self.idx = i
            fn = getattr(self, "s_" + sd.get("type", "cards"), None)
            if fn is None:
                WARNINGS.append("slide %d: unknown type %r" % (i, sd.get("type")))
                fn = self.s_cards
            fn(sd)
        props = self.prs.core_properties
        props.title = self.meta.get("title", "")
        props.author = self.meta.get("presenter", "")
        bio = io.BytesIO()
        self.prs.save(bio)
        write_clean(bio.getvalue(), out)
        return out


def write_clean(data, out):
    """OOXML post-processor: no #000000 anywhere, Times New Roman theme fonts."""
    zin = zipfile.ZipFile(io.BytesIO(data))
    tmp = out + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            buf = zin.read(item.filename)
            if item.filename.endswith((".xml", ".rels")):
                t = buf.decode("utf-8")
                t = t.replace('val="000000"', 'val="183153"').replace('lastClr="000000"', 'lastClr="183153"')
                if "theme" in item.filename:
                    t = re.sub(r'(<a:(?:latin|ea|cs) typeface=")[^"]*(")', r"\1" + FONT + r"\2", t)
                buf = t.encode("utf-8")
            zout.writestr(item, buf)
    os.replace(tmp, out)


# ----------------------------------------------------------------------------
# Render + audit
# ----------------------------------------------------------------------------
SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"


def render(pptx, out_dir=None, dpi=110):
    import fitz
    pptx = os.path.abspath(pptx)
    stem = os.path.splitext(os.path.basename(pptx))[0]
    out_dir = out_dir or os.path.join(os.path.dirname(pptx), ".texpad", "slidekit_qa", stem)
    try:
        os.makedirs(out_dir, exist_ok=True)
        for f in os.listdir(out_dir):
            os.remove(os.path.join(out_dir, f))
    except OSError:
        out_dir = tempfile.mkdtemp(prefix="slidekit_qa_" + stem[:20] + "_")
    prof = "file://" + os.path.join(tempfile.gettempdir(), "slidekit_lo_profile_%d" % os.getpid())
    soff = shutil.which("soffice") or SOFFICE
    subprocess.run([soff, "-env:UserInstallation=" + prof, "--headless", "--norestore",
                    "--convert-to", "pdf", "--outdir", out_dir, pptx],
                   capture_output=True, text=True, timeout=300)
    pdf = os.path.join(out_dir, stem + ".pdf")
    if not os.path.isfile(pdf):
        raise SystemExit("LibreOffice render failed")
    doc = fitz.open(pdf)
    pngs = []
    for i, page in enumerate(doc, 1):
        p = os.path.join(out_dir, "slide_%02d.png" % i)
        page.get_pixmap(dpi=dpi, alpha=False).save(p)
        pngs.append(p)
    # contact sheets: 6 slides per sheet (2 cols x 3 rows)
    sheets = []
    per = 6
    for k in range(0, len(doc), per):
        sheet = fitz.open()
        W, H = 2 * 960 + 30, 3 * 540 + 40
        pg = sheet.new_page(width=W, height=H)
        for j, idx in enumerate(range(k, min(k + per, len(doc)))):
            cx, cy = (j % 2) * 970 + 5, (j // 2) * 550 + 5
            r = fitz.Rect(cx, cy, cx + 960, cy + 540)
            pg.show_pdf_page(r, doc, idx)
            pg.draw_rect(r, color=(0.75, 0.8, 0.88), width=1)
        sp = os.path.join(out_dir, "sheet_%02d.png" % (k // per + 1))
        pg.get_pixmap(dpi=60, alpha=False).save(sp)
        sheets.append(sp)
    return {"pdf": pdf, "pngs": pngs, "sheets": sheets}


def audit(pptx):
    sys.path.insert(0, os.path.dirname(HERE))
    import academic_engine as ae
    r = ae.audit_pptx_deck(os.path.abspath(pptx))
    return r


def summarize_audit(r):
    lines = ["Grade %s (%.1f) | slides %d | min %.1f pt | notes %.0f%% | AE %.0f%%" % (
        r["scientific_grade"], r["scientific_grade_score"], r["slide_count"], r["min_pt"],
        r["notes_coverage_pct"], r["ae_headline_score_pct"])]
    for c in r["checks"]:
        if c["status"] != "pass":
            lines.append("  [%s] %s: %s" % (c["status"].upper(), c["title"], c["detail"]))
    for k in ("text_overflow_details", "text_collision_details", "weak_headlines", "bullet_wall_slides"):
        if r.get(k):
            lines.append("  %s: %s" % (k, json.dumps(r[k][:6], ensure_ascii=False)))
    if r.get("unexplained_acronyms_by_slide"):
        lines.append("  acronyms: %s" % json.dumps(r["unexplained_acronyms_by_slide"]))
    return "\n".join(lines)


def build_file(spec_path, out=None):
    del WARNINGS[:]
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    base = os.path.dirname(os.path.abspath(spec_path))
    if not out:
        out = os.path.join(base, (spec.get("meta", {}).get("filename") or
                                  os.path.splitext(os.path.basename(spec_path))[0]) + ".pptx")
    Deck(spec, base).build(out)
    return out, list(WARNINGS)


def extract(pptx, out_dir):
    """Dump an existing deck to out_dir/content.md (text, tables, notes per slide) and
    out_dir/media/*.png|jpg (deduplicated images, largest first). Used when rebuilding old decks."""
    import hashlib
    from pptx.enum.shapes import MSO_SHAPE_TYPE
    prs = Presentation(pptx)
    os.makedirs(os.path.join(out_dir, "media"), exist_ok=True)
    seen = {}
    lines = ["# Extracted from %s (%d slides)" % (os.path.basename(pptx), len(prs.slides)), ""]

    def walk(shapes):
        for sh in shapes:
            if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
                yield from walk(sh.shapes)
            else:
                yield sh

    for i, slide in enumerate(prs.slides, 1):
        lines.append("## Slide %d" % i)
        for sh in walk(slide.shapes):
            if sh.has_text_frame and sh.text_frame.text.strip():
                lines.append("- " + " / ".join(p.text.strip() for p in sh.text_frame.paragraphs if p.text.strip()))
            if getattr(sh, "has_table", False) and sh.has_table:
                for r in sh.table.rows:
                    lines.append("  | " + " | ".join(c.text.strip().replace("\n", " ") for c in r.cells) + " |")
            if sh.shape_type == MSO_SHAPE_TYPE.PICTURE:
                try:
                    blob, ext = sh.image.blob, sh.image.ext
                except Exception:
                    continue
                h = hashlib.md5(blob).hexdigest()[:10]
                if h not in seen:
                    name = "s%02d_%s.%s" % (i, h, ext)
                    with open(os.path.join(out_dir, "media", name), "wb") as f:
                        f.write(blob)
                    seen[h] = name
                    w, hh = sh.image.size
                    lines.append("- [image] media/%s (%dx%d px)" % (name, w, hh))
                else:
                    lines.append("- [image again] media/%s" % seen[h])
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame.text.strip():
            lines.append("- NOTES: " + slide.notes_slide.notes_text_frame.text.strip().replace("\n", " "))
        lines.append("")
    with open(os.path.join(out_dir, "content.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return os.path.join(out_dir, "content.md")


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(prog="slidekit")
    sub = ap.add_subparsers(dest="cmd")
    b = sub.add_parser("build")
    b.add_argument("spec")
    b.add_argument("-o", "--out")
    b.add_argument("--render", action="store_true")
    b.add_argument("--audit", action="store_true")
    r = sub.add_parser("render")
    r.add_argument("pptx")
    a = sub.add_parser("audit")
    a.add_argument("pptx")
    e = sub.add_parser("extract")
    e.add_argument("pptx")
    e.add_argument("out_dir")
    args = ap.parse_args(argv)
    if args.cmd == "build":
        out, warns = build_file(args.spec, args.out)
        print("built:", out)
        for w in warns:
            print("WARN:", w)
        if args.audit:
            print(summarize_audit(audit(out)))
        if args.render:
            res = render(out)
            print("rendered:", res["pdf"])
            for sp in res["sheets"]:
                print("sheet:", sp)
    elif args.cmd == "render":
        res = render(args.pptx)
        print("rendered:", res["pdf"])
        for sp in res["sheets"]:
            print("sheet:", sp)
    elif args.cmd == "audit":
        print(summarize_audit(audit(args.pptx)))
    elif args.cmd == "extract":
        print("extracted:", extract(args.pptx, args.out_dir))
    else:
        ap.print_help()


if __name__ == "__main__":
    main(sys.argv[1:])
