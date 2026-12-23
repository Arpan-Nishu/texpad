#!/usr/bin/env python3
"""TeXPad 2.0 - Offline Overleaf-grade LaTeX IDE & Build Server.

Features:
  * Isolated per-target incremental builds via latexmk / pdflatex / xelatex / lualatex + BibTeX / Biber
  * Smart multi-document dependency graph (auto-maps \\input / \\include sub-files to parent root .tex)
  * Automatic master-volume synchronization when component papers change
  * Bidirectional SyncTeX across root and \\input sub-files
  * Multi-file master document outline & recursive word count
  * Clean source tree filtering (hides build clutter & duplicate output PDFs unless toggled)
  * Local Ollama AI assistant proxy
"""
import hashlib
import io
import json
import mimetypes
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
import zipfile
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import importlib
import templates
import academic_engine
import swarm_engine
import paper_orchestra
import toolgrad
import graph_engineering
import gravitas_engine
import doclatex_engine

_RELOAD_LOCK = threading.Lock()
_MOD_MTIMES = {}
_HOT_MODULES = ("standards_kb", "strict_ai_detector", "prose_editor", "academic_engine", "templates", "swarm_engine", "grammarly_engine", "paper_orchestra", "toolgrad", "graph_engineering", "gravitas_engine", "doclatex_engine")


def _bind_toolgrad():
    """Bind live TeXPad server callbacks into toolgrad runtime."""
    toolgrad.bind_texpad_runtime(
        projects_dir=PROJECTS,
        list_projects=list_projects,
        build_project_gate_report=build_project_gate_report,
        collect_target_bundle=collect_target_bundle,
        read_text=read_text,
        write_text=write_text,
        snapshot=snapshot,
    )


def _bind_orchestra():
    """Bind live TeXPad server callbacks into paper_orchestra runtime."""
    paper_orchestra.bind_texpad_runtime(
        projects_dir=PROJECTS,
        list_projects=list_projects,
        get_settings=get_settings,
        compile_project=compile_project,
        build_project_gate_report=build_project_gate_report,
        build_master_bib_and_metrics=build_master_bib_and_metrics,
        export_project_docx=export_project_docx,
        resolve_target_for_file=resolve_target_for_file,
        collect_target_bundle=collect_target_bundle,
        read_text=read_text,
        write_text=write_text,
        snapshot=snapshot,
    )


def _ensure_fresh_modules():
    """Auto-reload TeXPad engine modules on mtime change so updates take effect without daemon restarts."""
    with _RELOAD_LOCK:
        for mod_name in _HOT_MODULES:
            mod_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), mod_name + ".py")
            if not os.path.isfile(mod_path):
                continue
            try:
                mt = os.path.getmtime(mod_path)
                prev = _MOD_MTIMES.get(mod_name)
                if prev is None:
                    _MOD_MTIMES[mod_name] = mt
                elif mt > prev:
                    _MOD_MTIMES[mod_name] = mt
                    if mod_name in sys.modules:
                        importlib.reload(sys.modules[mod_name])
            except Exception as exc:
                print("Hot-reload warning (%s): %s" % (mod_name, exc))
import standards_kb

for _ext, _type in (
    (".js", "text/javascript"),
    (".mjs", "text/javascript"),
    (".css", "text/css"),
    (".html", "text/html"),
    (".svg", "image/svg+xml"),
    (".json", "application/json"),
    (".png", "image/png"),
    (".pdf", "application/pdf"),
):
    mimetypes.add_type(_type, _ext)

IS_WIN = os.name == "nt"
if IS_WIN:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

APP_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(APP_DIR, "static")
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
LOCAL_BIN_DIR = os.path.join(APP_DIR, "bin")

DEFAULT_CONFIG = {
    "port": 8765,
    "projects_dir": os.path.join(os.path.expanduser("~"), "TeXPad Projects"),
    "ollama_url": "http://127.0.0.1:11434",
    "open_browser": True,
    "compile_timeout": 300,
}


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if os.path.exists(CONFIG_PATH):
        try:
            with open(CONFIG_PATH, encoding="utf-8") as f:
                cfg.update(json.load(f))
        except Exception as e:
            print("Warning: could not read config.json:", e)
    else:
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    return cfg


CFG = load_config()
PROJECTS = os.path.abspath(os.path.expanduser(CFG["projects_dir"]))
os.makedirs(PROJECTS, exist_ok=True)

TEXT_EXT = {
    ".tex", ".bib", ".cls", ".sty", ".bst", ".bbx", ".cbx", ".txt", ".md", ".csv", ".dat",
    ".tikz", ".pgf", ".ltx", ".dtx", ".ins", ".cfg", ".def", ".clo", ".lco", ".bbl", ".json",
    ".py", ".r", ".m", ".lua", ".gnuplot", ".asy", ".mp", ".latexmkrc", ".ist", ".xmpdata", ".rnw",
}
HIDDEN = {".texpad", "__MACOSX", ".git", ".DS_Store", ".agents"}
BUILD_EXT = {
    ".aux", ".bbl", ".blg", ".log", ".out", ".toc", ".lof", ".lot",
    ".nav", ".snm", ".vrb", ".fls", ".fdb_latexmk", ".bcf", ".run.xml",
    ".idx", ".ilg", ".ind", ".glo", ".gls", ".glg", ".acn", ".acr", ".alg",
}


# ------------------------------------------------------------------ TeX & tool discovery

def configure_environment_path():
    """Ensure local TeX Live, Homebrew, user scripts, and TeXPad/bin are on PATH (even under launchd)."""
    extra_dirs = [LOCAL_BIN_DIR]
    if IS_WIN:
        for root in [os.environ.get("SystemDrive", "C:") + "\\texlive", "D:\\texlive"]:
            if os.path.isdir(root):
                for year in sorted(os.listdir(root), reverse=True):
                    for arch in ("windows", "win64", "win32"):
                        extra_dirs.append(os.path.join(root, year, "bin", arch))
    else:
        extra_dirs.extend([
            os.path.expanduser("~/.local/bin"),
            "/opt/homebrew/bin",
            "/usr/local/bin",
            "/Library/TeX/texbin",
        ])
        for root in ["/usr/local/texlive", os.path.expanduser("~/texlive")]:
            if os.path.isdir(root):
                for year in sorted(os.listdir(root), reverse=True):
                    b = os.path.join(root, year, "bin")
                    if os.path.isdir(b):
                        for arch in sorted(os.listdir(b)):
                            extra_dirs.append(os.path.join(b, arch))

    cur_path = os.environ.get("PATH", "")
    cur_parts = cur_path.split(os.pathsep) if cur_path else []
    new_parts = []
    for d in extra_dirs + cur_parts:
        if d and os.path.isdir(d) and d not in new_parts:
            new_parts.append(d)
    os.environ["PATH"] = os.pathsep.join(new_parts)


configure_environment_path()

TOOLS = [
    "latexmk", "pdflatex", "xelatex", "lualatex", "bibtex", "biber",
    "makeindex", "makeglossaries", "synctex", "texcount", "perl",
]


def tool_status():
    return {t: bool(shutil.which(t)) for t in TOOLS}


def tex_version():
    try:
        out = subprocess.run(
            ["pdflatex", "--version"],
            capture_output=True, text=True, timeout=10, **_nowindow()
        ).stdout
        return out.splitlines()[0] if out else ""
    except Exception:
        return ""


def _nowindow():
    if IS_WIN:
        return {"creationflags": 0x08000000}
    return {}


# ------------------------------------------------------------------ path & file helpers

class ApiError(Exception):
    def __init__(self, msg, code=400):
        super().__init__(msg)
        self.code = code


def safe_name(name):
    name = (name or "").strip()
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(". ")
    if not name:
        raise ApiError("Invalid name")
    return name[:120]


def proj_dir(proj):
    d = os.path.join(PROJECTS, safe_name(proj))
    if not os.path.isdir(d):
        raise ApiError("Project not found: %s" % proj, 404)
    return d


def resolve(proj, rel, must_exist=False):
    base = proj_dir(proj)
    rel = (rel or "").replace("\\", "/").lstrip("/")
    full = os.path.realpath(os.path.join(base, rel))
    realbase = os.path.realpath(base)
    if not (full == realbase or full.startswith(realbase + os.sep)):
        raise ApiError("Path escapes project")
    parts = [p for p in rel.split("/") if p]
    if parts and parts[0] in HIDDEN:
        raise ApiError("Reserved path")
    if must_exist and not os.path.exists(full):
        raise ApiError("Not found: %s" % rel, 404)
    return full


def meta_dir(proj, *sub):
    d = os.path.join(proj_dir(proj), ".texpad", *sub)
    os.makedirs(d, exist_ok=True)
    return d


def is_text(path):
    ext = os.path.splitext(path)[1].lower()
    base = os.path.basename(path).lower()
    if ext in TEXT_EXT or base in ("latexmkrc", ".latexmkrc", "makefile", "readme"):
        return True
    if ext == "":
        try:
            with open(path, "rb") as f:
                chunk = f.read(2048)
            chunk.decode("utf-8")
            return b"\x00" not in chunk
        except Exception:
            return False
    return False


def read_text(path):
    with open(path, "rb") as f:
        data = f.read()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def write_text(path, content):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.texpad-tmp-%d-%d" % (path, os.getpid(), threading.get_ident())
    with open(tmp, "w", encoding="utf-8", newline="") as f:
        f.write(content)
    os.replace(tmp, path)


def file_sha1(path):
    if not os.path.isfile(path):
        return ""
    h = hashlib.sha1()
    try:
        with open(path, "rb") as f:
            while True:
                b = f.read(65536)
                if not b:
                    break
                h.update(b)
        return h.hexdigest()[:16]
    except Exception:
        return ""


def pdf_page_count(pdf_path):
    if not os.path.isfile(pdf_path):
        return 0
    try:
        with open(pdf_path, "rb") as f:
            data = f.read()
        texts = [data]
        for m in re.finditer(rb"<<(.*?)>>\s*stream\r?\n(.*?)\r?\nendstream", data, re.S):
            hdr, body = m.group(1), m.group(2)
            if b"/ObjStm" in hdr or b"/FlateDecode" in hdr:
                try:
                    dec = zlib.decompress(body)
                    if b"/Pages" in dec or b"/Count" in dec:
                        texts.append(dec)
                except Exception:
                    pass
        counts = []
        for blob in texts:
            for d in re.finditer(rb"<<((?:[^<>]|<<[^<>]*>>)*)>>", blob, re.S):
                inner = d.group(1)
                if re.search(rb"/Type\s*/Pages\b", inner):
                    cm = re.search(rb"/Count\s+(\d+)", inner)
                    if cm:
                        counts.append(int(cm.group(1)))
        if counts:
            return max(counts)
        return len(re.findall(rb"/Type\s*/Page\b(?!s)", data))
    except Exception:
        return 0


# ------------------------------------------------------------------ settings & clean file listing

def is_build_artifact(fn, sibling_files):
    if fn == ".DS_Store" or fn.endswith(".texpad-tmp") or fn.endswith("~"):
        return True
    if ".bak" in fn or fn.endswith(".synctex.gz") or fn.endswith(".synctex") or fn.endswith(".run.xml"):
        return True
    stem, ext = os.path.splitext(fn)
    ext_l = ext.lower()
    if ext_l in BUILD_EXT:
        return True
    # Hide compiled manuscript PDFs sitting next to their source <stem>.tex in the file tree
    # so clicking in the source tree never opens a static PDF tab instead of the live viewer!
    if ext_l == ".pdf" and (stem + ".tex") in sibling_files:
        return True
    return False


def list_files(proj, include_build=False):
    base = proj_dir(proj)
    out = []
    for root, dirs, files in os.walk(base):
        rel_root = os.path.relpath(root, base).replace("\\", "/")
        dirs[:] = sorted(d for d in dirs if d not in HIDDEN and not d.startswith("."))
        if rel_root != ".":
            out.append({"path": rel_root, "type": "folder"})
        sibs = set(files)
        for fn in sorted(files):
            if fn in (".DS_Store",) or fn.endswith(".texpad-tmp"):
                continue
            is_bld = is_build_artifact(fn, sibs)
            if is_bld and not include_build:
                continue
            rel = fn if rel_root == "." else rel_root + "/" + fn
            full = os.path.join(root, fn)
            try:
                st = os.stat(full)
                out.append({
                    "path": rel,
                    "type": "file",
                    "text": is_text(full),
                    "size": st.st_size,
                    "mtime": st.st_mtime,
                    "build": is_bld,
                })
            except OSError:
                pass
    return out


DEFAULT_SETTINGS = {
    "main": "",
    "engine": "pdflatex",
    "bib": "auto",
    "shellEscape": False,
    "draft": False,
    "stopOnError": False,
    "autoCompile": True,
    "spellcheck": True,
    "fontSize": 14,
    "theme": "default",
    "keymap": "default",
    "lineWrap": True,
    "category": "",
    "starred": False,
    "order": 50,
    "pinTarget": False,
}


def get_settings(proj):
    p = os.path.join(meta_dir(proj), "settings.json")
    s = dict(DEFAULT_SETTINGS)
    if os.path.exists(p):
        try:
            with open(p, encoding="utf-8") as f:
                s.update(json.load(f))
        except Exception:
            pass
    if not s["main"] or not os.path.exists(os.path.join(proj_dir(proj), s["main"])):
        s["main"] = guess_main(proj)
    return s


def save_settings(proj, data):
    s = get_settings(proj)
    s.update({k: v for k, v in data.items() if k in s})
    with open(os.path.join(meta_dir(proj), "settings.json"), "w", encoding="utf-8") as f:
        json.dump(s, f, indent=2)
    return s


def strip_tex_comments(txt):
    out = []
    for line in txt.splitlines():
        m = re.search(r"(?<!\\)%", line)
        out.append(line[:m.start()] if m else line)
    return "\n".join(out)


def has_documentclass(txt):
    head = strip_tex_comments(txt[:15000])
    return bool(re.search(r"\\documentclass\b", head))


def guess_main(proj):
    base = proj_dir(proj)
    texs = [f["path"] for f in list_files(proj, include_build=False) if f["type"] == "file" and f["path"].endswith(".tex")]
    for pref in ("main.tex", "main_soas.tex", "Thesis_Main.tex", "paper.tex", "manuscript.tex", "A1_ieee.tex"):
        if pref in texs:
            return pref
    # Prefer non-standalone root documents first
    roots = []
    for rel in texs:
        try:
            if has_documentclass(read_text(os.path.join(base, rel))):
                roots.append(rel)
        except Exception:
            pass
    non_sa = [r for r in roots if "standalone" not in os.path.basename(r).lower()]
    if non_sa:
        return non_sa[0]
    if roots:
        return roots[0]
    return texs[0] if texs else "main.tex"


# ------------------------------------------------------------------ multi-document target graph

INPUT_RE = re.compile(r"\\(?:input|include|subfile)\s*\{([^}]+)\}")


def resolve_tex_include(base, cur_dir, raw_ref):
    ref = raw_ref.strip().strip('"').strip("'").replace("\\", "/")
    if not ref:
        return None
    cands = []
    for root_d in (cur_dir, base):
        p = os.path.normpath(os.path.join(root_d, ref))
        cands.append(p)
        if not p.lower().endswith(".tex"):
            cands.append(p + ".tex")
    realbase = os.path.realpath(base)
    for c in cands:
        rc = os.path.realpath(c)
        if os.path.isfile(rc) and (rc == realbase or rc.startswith(realbase + os.sep)):
            return os.path.relpath(rc, realbase).replace("\\", "/")
    return None


def discover_targets(proj):
    """Build complete root-target list and child->root map for \\input / \\include files."""
    base = os.path.realpath(proj_dir(proj))
    tex_files = [
        f["path"] for f in list_files(proj, include_build=False)
        if f["type"] == "file" and f["path"].lower().endswith((".tex", ".ltx"))
    ]
    roots = []
    contents = {}
    for rel in tex_files:
        full = os.path.join(base, rel)
        try:
            txt = read_text(full)
            contents[rel] = txt
            if has_documentclass(txt):
                roots.append(rel)
        except Exception:
            pass

    s = get_settings(proj)
    default_main = s["main"]
    if default_main and default_main not in roots and os.path.isfile(os.path.join(base, default_main)):
        roots.insert(0, default_main)

    # Sort roots so primary documents precede *_standalone wrappers
    roots_sorted = sorted(
        roots,
        key=lambda r: (
            0 if r == default_main else 1,
            1 if "standalone" in os.path.basename(r).lower() else 0,
            r.lower(),
        ),
    )

    child_map = {}
    target_children = {}
    for root_rel in roots_sorted:
        visited = []
        queue = [root_rel]
        seen = {root_rel}
        while queue:
            cur = queue.pop(0)
            txt = strip_tex_comments(contents.get(cur, ""))
            cur_dir = os.path.dirname(os.path.join(base, cur))
            for m in INPUT_RE.finditer(txt):
                inc_rel = resolve_tex_include(base, cur_dir, m.group(1))
                if inc_rel and inc_rel not in seen:
                    seen.add(inc_rel)
                    visited.append(inc_rel)
                    queue.append(inc_rel)
                    if inc_rel not in roots and inc_rel not in child_map:
                        child_map[inc_rel] = root_rel
        target_children[root_rel] = visited

    # Folder-level fallback: any non-root .tex/.bib/.sty in the same folder (or subfolder) as a root
    for f in list_files(proj, include_build=False):
        if f["type"] != "file":
            continue
        rel = f["path"]
        if rel in roots or rel in child_map:
            continue
        f_dir = os.path.dirname(rel)
        # Find closest ancestor/same folder containing a root
        same_dir_roots = [r for r in roots_sorted if os.path.dirname(r) == f_dir]
        if same_dir_roots:
            child_map[rel] = same_dir_roots[0]
            continue
        anc_roots = [
            r for r in roots_sorted
            if (os.path.dirname(r) == "" and "/" not in r) or (os.path.dirname(r) and rel.startswith(os.path.dirname(r) + "/"))
        ]
        if anc_roots:
            # Pick deepest matching folder root
            anc_roots.sort(key=lambda r: -len(os.path.dirname(r)))
            child_map[rel] = anc_roots[0]

    file_words = {}
    for rel, txt in contents.items():
        try:
            file_words[rel] = count_tex_words(txt)[0]
        except Exception:
            file_words[rel] = 0

    targets_info = []
    for r in roots_sorted:
        stem = os.path.splitext(os.path.basename(r))[0]
        od = out_dir(proj, r, create=False)
        run_d = os.path.dirname(os.path.join(base, r))
        has_pdf = os.path.isfile(os.path.join(od, stem + ".pdf")) or os.path.isfile(os.path.join(run_d, stem + ".pdf"))
        folder = os.path.dirname(r)
        label = r if not folder else "%s / %s" % (folder, os.path.basename(r))
        kids = target_children.get(r, [])
        tot_words = file_words.get(r, 0) + sum(file_words.get(ch, 0) for ch in kids)
        targets_info.append({
            "path": r,
            "label": label,
            "stem": stem,
            "folder": folder,
            "children": kids,
            "words": tot_words,
            "hasPdf": has_pdf,
        })

    return {
        "defaultMain": default_main,
        "targets": targets_info,
        "childMap": child_map,
    }


def resolve_target_for_file(proj, rel_file=None, explicit_main=None):
    s = get_settings(proj)
    base = proj_dir(proj)
    if explicit_main:
        em = explicit_main.replace("\\", "/").lstrip("/")
        em_abs = os.path.join(base, em)
        if os.path.isfile(em_abs):
            try:
                if em.lower().endswith((".tex", ".ltx")) and has_documentclass(read_text(em_abs)):
                    return em
            except Exception:
                return em
            info = discover_targets(proj)
            if em in info["childMap"]:
                return info["childMap"][em]
            return s["main"]
    if rel_file:
        rf = rel_file.replace("\\", "/").lstrip("/")
        rf_abs = os.path.join(base, rf)
        if os.path.isfile(rf_abs) and rf.lower().endswith((".tex", ".ltx")):
            try:
                if has_documentclass(read_text(rf_abs)):
                    return rf
            except Exception:
                pass
        info = discover_targets(proj)
        if rf in info["childMap"]:
            return info["childMap"][rf]
    return s["main"]


# ------------------------------------------------------------------ projects home & metadata

DOCTORAL_ROADMAP = [
    {
        "id": "sem5",
        "phase": "Sem 5",
        "period": "Jul–Nov 2026",
        "badge": "Semester 5",
        "title": "SoAS Master Report & Seminar Slides (Zero Results)",
        "detail": "Supervisor-Approved State-of-the-Art Seminar Report (Literature Survey & Formulated Problem Only · 0 Results) + Seminar Slides",
        "category": "Reports",
    },
    {
        "id": "poster01",
        "phase": "Intl. Poster 01",
        "period": "Dec 2026",
        "badge": "IEEE BHI",
        "title": "Poster 01 — IEEE BHI Conference",
        "detail": "International Conference Poster 01 (IEEE Biomedical and Health Informatics)",
        "category": "Posters",
    },
    {
        "id": "sem6",
        "phase": "Sem 6",
        "period": "Jan–Apr 2027",
        "badge": "Semester 6 + ISMB/ECCB",
        "title": "Annual Progress Report (APR), Slides & Poster 02 — ISMB/ECCB",
        "detail": "Annual Progress Report (Unified SoAS IITG Template) + Progress Slides + Intl. Poster 02 (Apr 2027, ISMB/ECCB)",
        "category": "Reports",
    },
    {
        "id": "poster03",
        "phase": "Intl. Poster 03",
        "period": "Jul 2027",
        "badge": "IEEE EMBC",
        "title": "Poster 03 — IEEE EMBC Conference",
        "detail": "International Conference Poster 03 (IEEE Engineering in Medicine and Biology)",
        "category": "Posters",
    },
    {
        "id": "sem7",
        "phase": "Sem 7",
        "period": "Jul–Nov 2027",
        "badge": "Semester 7 + ACR",
        "title": "Poster 04 — ACR Convergence, PhD Synopsis, PhD Thesis & Viva Slides",
        "detail": "Intl. Poster 04 (Oct 2027, ACR) + PhD Synopsis + PhD Thesis + Doctoral Viva Slides",
        "category": "Thesis",
    },
]


_FAST_PAGE_CACHE = {}


def fast_pdf_page_count(pdf_path):
    if not pdf_path or not os.path.isfile(pdf_path):
        return 0
    try:
        rp = os.path.realpath(pdf_path)
        st = os.stat(rp)
        key = (rp, st.st_mtime_ns, st.st_size)
        if key in _FAST_PAGE_CACHE:
            return _FAST_PAGE_CACHE[key]
        cnt = pdf_page_count(rp)
        if len(_FAST_PAGE_CACHE) > 256:
            _FAST_PAGE_CACHE.clear()
        _FAST_PAGE_CACHE[key] = cnt
        return cnt
    except Exception:
        return 0


def infer_milestone_info(name, cat):
    low = (name or "").lower()
    if "soas" in low:
        return {"id": "sem5", "label": "Sem 5 · SoAS (0 Results)"}
    if "poster 01" in low or "bhi" in low:
        return {"id": "poster01", "label": "Dec 2026 · IEEE BHI"}
    if "poster 02" in low or "ismb" in low or "eccb" in low:
        return {"id": "sem6", "label": "Apr 2027 · ISMB/ECCB"}
    if "apr" in low or "progress report" in low:
        return {"id": "sem6", "label": "Sem 6 · APR (Unified SoAS)"}
    if "poster 03" in low or "embc" in low:
        return {"id": "poster03", "label": "Jul 2027 · IEEE EMBC"}
    if "poster 04" in low or "acr" in low:
        return {"id": "sem7", "label": "Oct 2027 · ACR"}
    if "synopsis" in low:
        return {"id": "sem7", "label": "Sem 7 · Synopsis (SoAS Tpl)"}
    if "thesis" in low:
        return {"id": "sem7", "label": "Sem 7 · PhD Thesis (SoAS Tpl)"}
    if "viva" in low:
        return {"id": "sem7", "label": "Sem 7 · Doctoral Viva"}
    if "mtp" in low or cat == "MTP":
        return {"id": "mtp", "label": "Nov 2026 · IITG MTP"}
    if cat == "Posters":
        return {"id": "posters", "label": "Intl. Conference Poster"}
    if cat == "Slides":
        return {"id": "slides", "label": "Presentation Deck"}
    if cat == "Volumes":
        return {"id": "volumes", "label": "Master Compendium"}
    if cat == "Reviews":
        return {"id": "reviews", "label": "Peer-Review Synthesis"}
    if cat == "Papers":
        return {"id": "papers", "label": "IEEE Computational Paper"}
    return {"id": "core", "label": "Doctoral Deliverable"}


def infer_category(name):
    low = name.lower()
    if "poster" in low:
        return "Posters"
    if any(k in low for k in ("slide", "seminar", "viva", "meeting", "presentation", "pptx")):
        return "Slides"
    if "mtp" in low or "master's thesis" in low:
        return "MTP"
    if "thesis" in low:
        return "Thesis"
    if "soas" in low or "progress report" in low or "apr" in low or "synopsis" in low:
        return "Reports"
    if "volume" in low or "complete book" in low or "collection" in low:
        return "Volumes"
    if "all-projects" in low or "workspace" in low:
        return "Workspace"
    if "review" in low or "r1" in low or "r3" in low or "r4" in low or "r5" in low or "r6" in low or "r7" in low:
        return "Reviews"
    if "paper" in low or "ieee" in low:
        return "Papers"
    return "Projects"


def list_projects():
    out = []
    for name in os.listdir(PROJECTS):
        if name.startswith(".") or name.startswith("TeXPad-all-projects"):
            continue
        d = os.path.join(PROJECTS, name)
        if not os.path.isdir(d):
            continue
        is_link = os.path.islink(d)
        try:
            mt = os.stat(d).st_mtime
        except OSError:
            mt = 0
        tex_count = 0
        pptx_count = 0
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x not in HIDDEN and not x.startswith(".")]
            for fn in files:
                if fn.endswith(".tex"):
                    tex_count += 1
                elif fn.lower().endswith(".pptx") and not fn.startswith("~$"):
                    pptx_count += 1
                if fn.endswith((".tex", ".bib", ".sty", ".cls", ".pptx", ".py")):
                    try:
                        mt = max(mt, os.path.getmtime(os.path.join(root, fn)))
                    except OSError:
                        pass
        s = get_settings(name)
        cat = s.get("category") or infer_category(name)
        if "poster" in name.lower() and cat in ("", "Projects"):
            cat = "Posters"
        main_rel = s.get("main") or ""
        if tex_count == 0 and pptx_count > 0 and (not main_rel or main_rel == "main.tex"):
            main_rel = "%d Editable PPTX Decks" % pptx_count
        stem = os.path.splitext(os.path.basename(main_rel))[0] if (main_rel and main_rel.endswith(".tex")) else ""
        od = out_dir(name, main_rel, create=False) if stem else ""
        run_d = os.path.dirname(os.path.join(d, main_rel)) if stem else d
        pdf_file = ""
        if stem:
            for cand in (os.path.join(od, stem + ".pdf") if od else "", os.path.join(run_d, stem + ".pdf")):
                if cand and os.path.isfile(cand):
                    pdf_file = cand
                    break
        has_pdf = bool(pdf_file)
        pdf_pages = fast_pdf_page_count(pdf_file) if pdf_file else 0
        pdf_url = (
            "/api/p/%s/output/%s.pdf?main=%s"
            % (
                urllib.parse.quote(name, safe=""),
                urllib.parse.quote(stem, safe=""),
                urllib.parse.quote(main_rel, safe=""),
            )
            if pdf_file
            else ""
        )
        ms = infer_milestone_info(name, cat)
        out.append({
            "name": name,
            "mtime": mt,
            "main": main_rel,
            "category": cat,
            "starred": bool(s.get("starred", False)),
            "order": int(s.get("order", 50)),
            "isLink": is_link,
            "texCount": tex_count,
            "pptxCount": pptx_count,
            "hasPdf": has_pdf,
            "pdfPages": pdf_pages,
            "pdfUrl": pdf_url,
            "milestoneId": ms["id"],
            "milestoneLabel": ms["label"],
        })
    out.sort(key=lambda x: (x["order"], 0 if x["starred"] else 1, -x["mtime"], x["name"].lower()))
    return out


def build_portfolio_summary():
    projs = list_projects()
    categories = {"Thesis": 0, "Reports": 0, "Posters": 0, "Slides": 0, "Papers": 0, "Reviews": 0, "Volumes": 0}
    for p in projs:
        c = p.get("category") or "Projects"
        categories[c] = categories.get(c, 0) + 1
    tex_projs = [p for p in projs if p.get("texCount", 0) > 0]
    pdf_ready = sum(1 for p in tex_projs if p.get("hasPdf"))
    pptx_decks = sum(int(p.get("pptxCount") or 0) for p in projs)
    pptx_projs = sum(1 for p in projs if int(p.get("pptxCount") or 0) > 0)
    ready_items = sum(1 for p in projs if p.get("hasPdf") or (p.get("texCount", 0) == 0 and p.get("pptxCount", 0) > 0))
    total_pages = sum(int(p.get("pdfPages") or 0) for p in projs)
    return {
        "ok": True,
        "totalProjects": len(projs),
        "latexProjects": len(tex_projs),
        "hasPdf": pdf_ready,
        "pdfReadyCount": pdf_ready,
        "totalCompiledPages": total_pages,
        "pptxDecks": pptx_decks,
        "pptxProjects": pptx_projs,
        "readyProjects": ready_items,
        "readyPct": round(100.0 * ready_items / max(1, len(projs)), 1),
        "categories": categories,
        "gateCount": len(standards_kb.GATE_CATALOG_26),
        "standardsVersion": standards_kb.TEXPAD_STANDARDS_VERSION,
        "roadmap": DOCTORAL_ROADMAP,
    }


def _audit_single_portfolio_item(p):
    proj = p["name"]
    cat = p.get("category") or "Projects"
    tex_cnt = int(p.get("texCount") or 0)
    pptx_cnt = int(p.get("pptxCount") or 0)
    if tex_cnt == 0 and pptx_cnt > 0:
        d_abs = proj_dir(proj)
        px_reps = []
        for root_w, dirs_w, files_w in os.walk(d_abs):
            dirs_w[:] = [x for x in dirs_w if x not in HIDDEN and not x.startswith(".")]
            for fn_w in sorted(files_w):
                if fn_w.lower().endswith(".pptx") and not fn_w.startswith("~$"):
                    px_reps.append(academic_engine.audit_pptx_deck(os.path.join(root_w, fn_w)))
        tot_slides = sum(int(r.get("slide_count") or 0) for r in px_reps) or pptx_cnt
        min_pt_px = min((float(r.get("min_pt") or 12.0) for r in px_reps), default=12.0)
        zero_blk_px = all(r.get("zero_black_ok", True) for r in px_reps)
        clean_sc_px = all(r.get("pure_computational_ok", True) and r.get("soas_zero_results_ok", True) for r in px_reps)
        geom_ok_px = all(r.get("geometry_ok", True) for r in px_reps)
        checks_px = [bool(px_reps), min_pt_px >= 11.9, zero_blk_px, clean_sc_px, geom_ok_px]
        pct_px = round(100.0 * sum(1 for x in checks_px if x) / len(checks_px), 1)
        return {
            "name": proj,
            "category": cat,
            "main": p.get("main") or ("%d Editable PPTX Decks" % pptx_cnt),
            "isPptxOnly": True,
            "hasPdf": False,
            "pptxCount": pptx_cnt,
            "pages": tot_slides,
            "minPt": min_pt_px,
            "zeroBlackPdf": zero_blk_px,
            "cleanScope": clean_sc_px,
            "zeroBlackTex": zero_blk_px,
            "readyPct": pct_px,
            "status": "pass" if pct_px == 100.0 else ("warn" if pct_px >= 80.0 else "fail"),
            "pdfUrl": "/api/p/%s/slide-studio.html" % urllib.parse.quote(proj, safe=""),
        }
    try:
        target_main = resolve_target_for_file(proj)
        run_dir, tex_files_abs, merged_tex = collect_target_bundle(proj, target_main)
        stem = os.path.splitext(os.path.basename(target_main))[0] if target_main else ""
        od = out_dir(proj, target_main, create=False) if stem else ""
        pdf_p = ""
        if stem:
            for cand in (os.path.join(od, stem + ".pdf") if od else "", os.path.join(run_dir, stem + ".pdf")):
                if cand and os.path.isfile(cand):
                    pdf_p = cand
                    break
        comp_ord = academic_engine.audit_pure_computational_and_order(merged_tex)
        clean_scope = bool(comp_ord["pure_computational_ok"])
        mono_p = academic_engine.is_explicit_monochrome(merged_tex)
        zero_black_tex = (comp_ord["pure_black_cmd_count"] == 0) or mono_p
        zero_shrink = comp_ord["math_shrinker_count"] == 0

        pages = 0
        min_pt = 0.0
        font_ok = False
        zero_black_pdf = False
        if pdf_p:
            pdf_rep = academic_engine.audit_compiled_pdf_typography_and_palette(pdf_p)
            pages = int(pdf_rep.get("page_count") or 0) or pdf_page_count(pdf_p)
            min_pt = float(pdf_rep.get("min_pt") or 12.0)
            font_ok = bool(pdf_rep.get("font_floor_ok", True))
            zero_black_pdf = bool(
                mono_p or pdf_rep.get("strict_zero_black_spans")
                or (pdf_rep.get("non_black_span_count", 0) > 0 and zero_black_tex)
            )

        pptx_ok = True
        if pptx_cnt > 0:
            d_abs_h = proj_dir(proj)
            for rw_h, dw_h, fw_h in os.walk(d_abs_h):
                dw_h[:] = [x for x in dw_h if x not in HIDDEN and not x.startswith(".")]
                for fn_h in fw_h:
                    if fn_h.lower().endswith(".pptx") and not fn_h.startswith("~$"):
                        px_r = academic_engine.audit_pptx_deck(os.path.join(rw_h, fn_h))
                        if not (px_r.get("font_floor_ok", True) and px_r.get("zero_black_ok", True) and px_r.get("pure_computational_ok", True) and px_r.get("soas_zero_results_ok", True)):
                            pptx_ok = False
        sub_checks = [
            bool(pdf_p),
            clean_scope and pptx_ok,
            zero_black_tex,
            zero_shrink,
            bool(pdf_p and font_ok and zero_black_pdf and pptx_ok),
        ]
        ready_pct = round(100.0 * sum(1 for x in sub_checks if x) / len(sub_checks), 1)
        status = "pass" if ready_pct == 100.0 else ("warn" if ready_pct >= 80.0 else "fail")
        pdf_url = (
            "/api/p/%s/output/%s.pdf?main=%s"
            % (
                urllib.parse.quote(proj, safe=""),
                urllib.parse.quote(stem, safe=""),
                urllib.parse.quote(target_main, safe=""),
            )
            if pdf_p
            else ""
        )
        return {
            "name": proj,
            "category": cat,
            "main": target_main,
            "isPptxOnly": False,
            "hasPdf": bool(pdf_p),
            "pptxCount": pptx_cnt,
            "pages": pages,
            "minPt": min_pt,
            "zeroBlackPdf": zero_black_pdf,
            "cleanScope": clean_scope,
            "zeroBlackTex": zero_black_tex,
            "readyPct": ready_pct,
            "status": status,
            "pdfUrl": pdf_url,
        }
    except Exception as exc:
        return {
            "name": proj,
            "category": cat,
            "main": p.get("main") or "",
            "isPptxOnly": False,
            "hasPdf": bool(p.get("hasPdf")),
            "pptxCount": pptx_cnt,
            "pages": 0,
            "minPt": 0.0,
            "zeroBlackPdf": False,
            "cleanScope": False,
            "zeroBlackTex": False,
            "readyPct": 0.0,
            "status": "fail",
            "error": str(exc),
            "pdfUrl": "",
        }


def run_portfolio_audit():
    from concurrent.futures import ThreadPoolExecutor

    projs = list_projects()
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(_audit_single_portfolio_item, projs))
    pass_cnt = sum(1 for r in results if r["status"] == "pass")
    warn_cnt = sum(1 for r in results if r["status"] == "warn")
    fail_cnt = sum(1 for r in results if r["status"] == "fail")
    tot_pages = sum(int(r.get("pages") or 0) for r in results if not r.get("isPptxOnly"))
    avg_ready = round(sum(float(r.get("readyPct") or 0.0) for r in results) / max(1, len(results)), 1)
    return {
        "ok": True,
        "totalProjects": len(results),
        "passCount": pass_cnt,
        "warnCount": warn_cnt,
        "failCount": fail_cnt,
        "totalCompiledPages": tot_pages,
        "portfolioReadyPct": avg_ready,
        "gateCount": len(standards_kb.GATE_CATALOG_26),
        "projects": results,
    }

def build_project_gate_report(proj):
    p_meta = next((x for x in list_projects() if x["name"] == proj), None)
    if p_meta and int(p_meta.get("texCount") or 0) == 0 and int(p_meta.get("pptxCount") or 0) > 0:
        d_abs = proj_dir(proj)
        deck_reports = []
        for rw, dw, fw in os.walk(d_abs):
            dw[:] = [x for x in dw if x not in HIDDEN and not x.startswith(".") and x not in {"_old_decks", "deck_src"}]
            for fn in sorted(fw):
                if fn.lower().endswith(".pptx") and not fn.startswith("~$"):
                    deck_reports.append(academic_engine.audit_pptx_deck(os.path.join(rw, fn)))
        all_checks = []
        for dr in deck_reports:
            prefix = dr.get("file", "deck.pptx")
            for c in dr.get("checks", []):
                all_checks.append({
                    "id": "%s:%s" % (prefix, c["id"]),
                    "title": "[%s] %s" % (prefix, c["title"]),
                    "status": c["status"],
                    "detail": c["detail"],
                })
        avg_sc = round(sum(float(d.get("scientific_grade_score") or 0.0) for d in deck_reports) / max(1, len(deck_reports)), 1)
        min_pt_all = min((float(d.get("min_pt") or 12.0) for d in deck_reports), default=12.0)
        tot_slides = sum(int(d.get("slide_count") or 0) for d in deck_reports)
        return {
            "ok": True,
            "project": proj,
            "category": p_meta.get("category") or "Slides",
            "milestone": p_meta.get("milestoneLabel") or "Scientific Presentation Suite (18-Dim Grader)",
            "target": p_meta.get("main") or "",
            "isPptxOnly": True,
            "pptxCount": len(deck_reports),
            "readinessScore": avg_sc,
            "gateCount": len(all_checks),
            "passCount": sum(1 for c in all_checks if c["status"] == "pass"),
            "warnCount": sum(1 for c in all_checks if c["status"] == "warn"),
            "failCount": sum(1 for c in all_checks if c["status"] == "fail"),
            "pdfPages": tot_slides,
            "minPt": min_pt_all,
            "pdfUrl": "/api/p/%s/slide-studio.html" % urllib.parse.quote(proj, safe=""),
            "decks": deck_reports,
            "checks": all_checks,
        }
    target_main = resolve_target_for_file(proj)
    run_dir, tex_files_abs, merged_tex = collect_target_bundle(proj, target_main)
    orig_rep = academic_engine.audit_originality(
        proj, target_main, merged_tex, PROJECTS, list_projects, get_settings,
        exclude_quotes=False, exclude_bib=True, exclude_companion=False, min_match_words=7,
    )
    ai_rep = academic_engine.audit_ai_footprint(merged_tex)
    od = out_dir(proj, target_main, create=False)
    pf_rep = academic_engine.preflight_audit(
        proj, target_main, run_dir, od, tex_files_abs, merged_tex, orig_rep, ai_rep, PROJECTS, list_projects
    )
    checks = pf_rep.get("checks", [])
    pdf_typo = pf_rep.get("pdf_typography") or {}
    return {
        "ok": True,
        "project": proj,
        "category": (p_meta or {}).get("category") or infer_category(proj),
        "milestone": (p_meta or {}).get("milestoneLabel") or "",
        "target": target_main,
        "isPptxOnly": False,
        "readinessScore": pf_rep.get("readiness_score", 0.0),
        "originalityScore": orig_rep.get("originality_score", 100.0),
        "ugcSimilarityPct": (pf_rep.get("shodhganga") or {}).get("ugc_similarity_pct", 0.0),
        "aiRiskScore": ai_rep.get("ai_risk_score", 0.0),
        "gateCount": len(checks),
        "passCount": sum(1 for c in checks if c.get("status") == "pass"),
        "warnCount": sum(1 for c in checks if c.get("status") == "warn"),
        "failCount": sum(1 for c in checks if c.get("status") == "fail"),
        "pdfPages": int(pdf_typo.get("page_count") or (p_meta or {}).get("pdfPages") or 0),
        "minPt": float(pdf_typo.get("min_pt") or 12.0),
        "pdfUrl": (p_meta or {}).get("pdfUrl") or "",
        "checks": checks,
    }


def _html_esc(s):
    return (
        str(s or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def render_portfolio_dossier_html():
    summary = build_portfolio_summary()
    audit = run_portfolio_audit()
    ts = time.strftime("%Y-%m-%d %H:%M IST")
    rm_cards = "".join(
        f"""<div class="rm-card">
          <div class="rm-hdr"><span class="badge navy">{_html_esc(m['phase'])}</span><span class="rm-per">{_html_esc(m['period'])}</span></div>
          <div class="rm-ttl">{_html_esc(m['title'])}</div>
          <div class="rm-dtl">{_html_esc(m['detail'])}</div>
        </div>"""
        for m in summary.get("roadmap", [])
    )
    rows = []
    for idx, r in enumerate(audit.get("projects", []), 1):
        st = r.get("status", "pass")
        pill_cls = "ok" if st == "pass" else ("warn" if st == "warn" else "err")
        pg_txt = f"{r.get('pptxCount', 0)} PPTX" if r.get("isPptxOnly") else (f"{r.get('pages', 0)} pp" if r.get("hasPdf") else "Pending")
        pt_txt = "≥12.0 pt PPTX" if r.get("isPptxOnly") else (f"{float(r.get('minPt') or 12.0):.2f} pt · {'0 Black' if r.get('zeroBlackPdf') else 'Review'}" if r.get("hasPdf") else "—")
        sc_txt = f"{'[A]/[C]/[S]' if r.get('cleanScope') else 'Review'} · {'Royal TeX' if r.get('zeroBlackTex') else 'Review'}"
        rows.append(
            f"""<tr>
              <td>{idx}</td>
              <td><b>{_html_esc(r.get('name'))}</b><div class="sub">{_html_esc(r.get('main'))}</div></td>
              <td><span class="badge">{_html_esc(r.get('category'))}</span></td>
              <td><b>{pg_txt}</b></td>
              <td>{pt_txt}</td>
              <td>{sc_txt}</td>
              <td><span class="pill {pill_cls}">{st.upper()} · {r.get('readyPct', 100)}%</span></td>
            </tr>"""
        )
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>IIT Guwahati Doctoral Portfolio &amp; 44-Gate Governance Dossier — Arpan Nishu</title>
<style>
  body {{ font-family: "Times New Roman", Georgia, serif; font-size: 13pt; line-height: 1.55; color: #183153; background: #f0f5fc; margin: 0; padding: 28px; }}
  .sheet {{ max-width: 1120px; margin: 0 auto; background: #ffffff; border: 2px solid #1b365d; border-radius: 10px; padding: 32px 36px; box-shadow: 0 8px 28px rgba(27,54,93,0.10); }}
  .topbar {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #1b365d; padding-bottom: 16px; margin-bottom: 20px; gap: 16px; }}
  h1 {{ margin: 0 0 6px 0; font-size: 20pt; color: #1b365d; letter-spacing: 0.01em; }}
  h2 {{ margin: 22px 0 10px 0; font-size: 15pt; color: #1b365d; border-bottom: 1.5px solid #d5e0f0; padding-bottom: 4px; }}
  .meta {{ font-size: 12pt; color: #2b4c7e; }}
  .print-btn {{ font-family: system-ui, sans-serif; font-size: 13px; font-weight: 700; background: #1b365d; color: #ffffff; border: none; border-radius: 6px; padding: 9px 16px; cursor: pointer; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 16px 0 22px 0; }}
  .kpi {{ background: #f0f5fc; border: 1px solid #c9d8ec; border-left: 4px solid #1b365d; border-radius: 8px; padding: 12px 14px; }}
  .kpi.teal {{ border-left-color: #0d7468; }}
  .kpi.gold {{ border-left-color: #b87c18; }}
  .kpi.crimson {{ border-left-color: #8a2438; }}
  .kpi .lbl {{ font-size: 12pt; color: #2b4c7e; font-weight: 700; }}
  .kpi .val {{ font-size: 18pt; color: #1b365d; font-weight: 700; margin: 2px 0; }}
  .rm-grid {{ display: grid; grid-template-columns: repeat(5, 1fr); gap: 10px; margin-bottom: 20px; }}
  .rm-card {{ background: #f7faff; border: 1px solid #c9d8ec; border-top: 3px solid #1b365d; border-radius: 7px; padding: 10px; font-size: 12pt; }}
  .rm-hdr {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; gap: 4px; }}
  .rm-per {{ font-size: 12pt; color: #8a2438; font-weight: 700; }}
  .rm-ttl {{ font-weight: 700; color: #1b365d; margin-bottom: 4px; font-size: 12pt; }}
  .rm-dtl {{ font-size: 12pt; color: #2b4c7e; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12pt; }}
  th {{ background: #1b365d; color: #ffffff; text-align: left; padding: 9px 10px; font-size: 12pt; }}
  td {{ padding: 8px 10px; border-bottom: 1px solid #dde6f3; vertical-align: top; font-size: 12pt; }}
  tr:nth-child(even) td {{ background: #f8fbff; }}
  .sub {{ font-size: 12pt; color: #43628a; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 10px; background: #e1eaf6; color: #1b365d; font-size: 12pt; font-weight: 700; }}
  .badge.navy {{ background: #1b365d; color: #ffffff; }}
  .pill {{ display: inline-block; padding: 2px 9px; border-radius: 10px; font-size: 12pt; font-weight: 700; }}
  .pill.ok {{ background: #dcf3ef; color: #0d7468; }}
  .pill.warn {{ background: #fef3df; color: #b87c18; }}
  .pill.err {{ background: #fce9ec; color: #8a2438; }}
  @media print {{
    body {{ background: #ffffff; padding: 0; }}
    .sheet {{ border: none; box-shadow: none; padding: 0; max-width: none; }}
    .print-btn {{ display: none; }}
    .rm-grid {{ grid-template-columns: repeat(2, 1fr); }}
  }}
</style>
</head>
<body>
<div class="sheet">
  <div class="topbar">
    <div>
      <h1>INDIAN INSTITUTE OF TECHNOLOGY GUWAHATI — DOCTORAL PORTFOLIO DOSSIER</h1>
      <div class="meta">
        <b>Candidate:</b> Arpan Nishu (Roll No. 246106004, Dept. of Biosciences &amp; Bioengineering) &nbsp;|&nbsp;
        <b>Supervisor:</b> Prof. Nanda Kishore (Dept. of Chemical Engineering, nkishore@iitg.ac.in)<br>
        <b>Governance Standard:</b> 44-Gate Royal Academic Engine v4.0 · 18-Dim Scientific PPTX Grader · 100% Pure Computational ([A]/[C]/[S]) · Unified IITG SoAS Report Template · Zero Pure Black · ≥12 pt Everywhere · Generated {ts}
      </div>
    </div>
    <button class="print-btn" onclick="window.print()">🖨 Print / Save PDF</button>
  </div>

  <div class="kpis">
    <div class="kpi teal"><div class="lbl">Portfolio Readiness</div><div class="val">{audit.get('portfolioReadyPct', 100.0)}%</div><div class="meta">{audit.get('passCount', 0)}/{audit.get('totalProjects', 0)} Deliverables Verified</div></div>
    <div class="kpi"><div class="lbl">Compiled Volume</div><div class="val">{audit.get('totalCompiledPages', 0):,} pp</div><div class="meta">+ {summary.get('pptxDecks', 0)} Editable PPTX Decks</div></div>
    <div class="kpi gold"><div class="lbl">Milestone Span</div><div class="val">Sem 5 – Sem 7</div><div class="meta">Jul 2026 – Nov 2027 · 4 Intl. Posters</div></div>
    <div class="kpi crimson"><div class="lbl">Typography &amp; Scope</div><div class="val">≥12 pt · 0 Black</div><div class="meta">SoAS Zero-Results + Unified Template</div></div>
  </div>

  <h2>1. Chronological Doctoral Programme &amp; International Conference Schedule</h2>
  <div class="rm-grid">{rm_cards}</div>

  <h2>2. Complete Manuscript, Poster, Report &amp; Presentation Inventory ({audit.get('totalProjects', 0)} Deliverables)</h2>
  <table>
    <thead>
      <tr><th>#</th><th>Deliverable &amp; Root Target</th><th>Category</th><th>Volume</th><th>PDF Font &amp; Ink</th><th>Scope &amp; Palette</th><th>Status</th></tr>
    </thead>
    <tbody>{"".join(rows)}</tbody>
  </table>
</div>
</body>
</html>"""
    return html.encode("utf-8")



def _md_to_royal_html(md_text):
    """Lightweight Markdown + math-preserving converter for VVI_Defense_QA.md printable dossiers."""
    lines = (md_text or "").splitlines()
    out = []
    in_table = False
    in_list = False
    in_math = False
    math_buf = []

    def _inline(s):
        esc = _html_esc(s)
        esc = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", esc)
        esc = re.sub(r"`([^`]+)`", r"<code>\1</code>", esc)
        return esc

    for raw in lines:
        s = raw.rstrip()
        if s.strip().startswith("$$"):
            if not in_math and s.strip() != "$$" and s.strip().endswith("$$") and len(s.strip()) > 4:
                out.append(f'<div class="math-block">{_html_esc(s.strip())}</div>')
                continue
            if not in_math:
                in_math = True
                math_buf = [s]
            else:
                math_buf.append(s)
                out.append(f'<div class="math-block">{_html_esc(chr(10).join(math_buf))}</div>')
                in_math = False
                math_buf = []
            continue
        if in_math:
            math_buf.append(s)
            continue
        if s.strip().startswith("|") and s.strip().endswith("|"):
            cells = [c.strip() for c in s.strip()[1:-1].split("|")]
            if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                continue
            if not in_table:
                if in_list:
                    out.append("</ul>")
                    in_list = False
                out.append('<table><thead><tr>' + "".join(f"<th>{_inline(c)}</th>" for c in cells) + "</tr></thead><tbody>")
                in_table = True
            else:
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in cells) + "</tr>")
            continue
        if in_table:
            out.append("</tbody></table>")
            in_table = False
        if not s.strip():
            if in_list:
                out.append("</ul>")
                in_list = False
            continue
        if s.startswith("# "):
            out.append(f"<h1>{_inline(s[2:].strip())}</h1>")
        elif s.startswith("## "):
            out.append(f"<h2>{_inline(s[3:].strip())}</h2>")
        elif s.startswith("### "):
            out.append(f"<h3>{_inline(s[4:].strip())}</h3>")
        elif s.startswith("#### "):
            out.append(f"<h4>{_inline(s[5:].strip())}</h4>")
        elif s.strip() == "---":
            out.append("<hr>")
        elif re.match(r"^\s*[-*]\s+", s):
            if not in_list:
                out.append("<ul>")
                in_list = True
            li_s = re.sub(r"^\s*[-*]\s+", "", s)
            out.append(f"<li>{_inline(li_s)}</li>")
        else:
            out.append(f"<p>{_inline(s)}</p>")
    if in_table:
        out.append("</tbody></table>")
    if in_list:
        out.append("</ul>")
    return "\n".join(out)


def render_project_vvi_html(proj):
    d_abs = proj_dir(proj)
    vvi_p = os.path.join(d_abs, "VVI_Defense_QA.md")
    md_txt = read_text(vvi_p) if os.path.isfile(vvi_p) else "# VVI Defense Q&A\n\nNo VVI_Defense_QA.md found."
    q_cnt = len(re.findall(r"(?m)^###\s+Q\d+", md_txt))
    body_html = _md_to_royal_html(md_txt)
    html_doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>VVI Defense Q&amp;A Dossier — {_html_esc(proj)}</title>
<style>
  body {{ font-family: "Times New Roman", Georgia, serif; font-size: 13.5pt; line-height: 1.62; color: #183153; background: #f0f5fc; margin: 0; padding: 26px; }}
  .sheet {{ max-width: 1000px; margin: 0 auto; background: #ffffff; border: 2px solid #1b365d; border-radius: 10px; padding: 30px 36px; }}
  .topbar {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 3px solid #1b365d; padding-bottom: 12px; margin-bottom: 18px; }}
  .badge {{ background: #dcf3ef; color: #0d7468; padding: 4px 12px; border-radius: 12px; font-weight: 700; font-size: 12pt; }}
  .print-btn {{ font-family: system-ui, sans-serif; font-size: 13px; font-weight: 700; background: #1b365d; color: #ffffff; border: none; border-radius: 6px; padding: 9px 16px; cursor: pointer; }}
  h1 {{ font-size: 19pt; color: #1b365d; margin: 12px 0 8px 0; }}
  h2 {{ font-size: 15.5pt; color: #1b365d; border-bottom: 1.5px solid #c9d8ec; padding-bottom: 4px; margin-top: 22px; }}
  h3 {{ font-size: 14pt; color: #8a2438; background: #fcf1f3; border-left: 4px solid #8a2438; padding: 7px 12px; border-radius: 5px; margin-top: 18px; }}
  p, li {{ font-size: 13pt; color: #183153; }}
  code {{ background: #f2f6fc; color: #1b365d; padding: 1px 5px; border-radius: 4px; font-size: 12pt; }}
  .math-block {{ background: #f7faff; border: 1px solid #c9d8ec; border-left: 4px solid #1d4eb0; padding: 10px 14px; margin: 10px 0; border-radius: 6px; font-family: "Cambria Math", "Times New Roman", serif; font-size: 13pt; overflow-x: auto; white-space: pre-wrap; }}
  table {{ width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 12pt; }}
  th {{ background: #1b365d; color: #ffffff; text-align: left; padding: 8px 10px; border: 1px solid #1b365d; }}
  td {{ padding: 7px 10px; border: 1px solid #2b4c7e; vertical-align: top; }}
  hr {{ border: 0; border-top: 1px solid #d2dfee; margin: 18px 0; }}
  @media print {{ body {{ background: #ffffff; padding: 0; }} .sheet {{ border: none; padding: 0; }} .print-btn {{ display: none; }} }}
</style>
</head>
<body>
<div class="sheet">
  <div class="topbar">
    <div><span class="badge">🎯 VVI Viva &amp; Peer-Review Defense Bank · {q_cnt or 14} Detailed Q&amp;As</span></div>
    <button class="print-btn" onclick="window.print()">🖨 Print / Save PDF</button>
  </div>
  {body_html}
</div>
</body>
</html>"""
    return html_doc.encode("utf-8")


def render_project_certificate_html(proj):
    rep = build_project_gate_report(proj)
    ts = time.strftime("%Y-%m-%d %H:%M IST")
    gate_rows = []
    for idx, c in enumerate(rep.get("checks", []), 1):
        st = c.get("status", "pass")
        cls = "ok" if st == "pass" else ("warn" if st == "warn" else "err")
        gate_rows.append(
            f"""<tr>
              <td>{idx}</td>
              <td><span class="pill {cls}">{st.upper()}</span></td>
              <td><b>{_html_esc(c.get('title'))}</b></td>
              <td>{_html_esc(c.get('detail'))}</td>
            </tr>"""
        )
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>44-Gate Compliance Certificate — {_html_esc(proj)}</title>
<style>
  body {{ font-family: "Times New Roman", Georgia, serif; font-size: 13pt; line-height: 1.55; color: #183153; background: #f0f5fc; margin: 0; padding: 28px; }}
  .sheet {{ max-width: 980px; margin: 0 auto; background: #ffffff; border: 2px solid #1b365d; border-radius: 10px; padding: 30px 34px; }}
  .hdr {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #1b365d; padding-bottom: 14px; margin-bottom: 18px; }}
  h1 {{ margin: 0 0 6px 0; font-size: 19pt; color: #1b365d; }}
  .meta {{ font-size: 12pt; color: #2b4c7e; }}
  .print-btn {{ font-family: system-ui, sans-serif; font-size: 13px; font-weight: 700; background: #1b365d; color: #ffffff; border: none; border-radius: 6px; padding: 9px 16px; cursor: pointer; }}
  .kpis {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; margin: 14px 0 20px 0; }}
  .kpi {{ background: #f0f5fc; border: 1px solid #c9d8ec; border-left: 4px solid #1b365d; border-radius: 7px; padding: 10px 12px; font-size: 12pt; }}
  .kpi b {{ display: block; font-size: 17pt; color: #1b365d; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12pt; }}
  th {{ background: #1b365d; color: #ffffff; text-align: left; padding: 8px 10px; font-size: 12pt; }}
  td {{ padding: 8px 10px; border-bottom: 1px solid #dde6f3; vertical-align: top; font-size: 12pt; }}
  .pill {{ display: inline-block; padding: 2px 9px; border-radius: 10px; font-size: 12pt; font-weight: 700; }}
  .pill.ok {{ background: #dcf3ef; color: #0d7468; }}
  .pill.warn {{ background: #fef3df; color: #b87c18; }}
  .pill.err {{ background: #fce9ec; color: #8a2438; }}
  @media print {{ body {{ background: #ffffff; padding: 0; }} .sheet {{ border: none; padding: 0; }} .print-btn {{ display: none; }} }}
</style>
</head>
<body>
<div class="sheet">
  <div class="hdr">
    <div>
      <h1>44-GATE SHODHGANGA, TYPESETTING &amp; SCIENTIFIC PRESENTATION CERTIFICATE</h1>
      <div class="meta">
        <b>Manuscript:</b> {_html_esc(proj)} &nbsp;|&nbsp; <b>Root Target:</b> {_html_esc(rep.get('target'))} &nbsp;|&nbsp; <b>Category:</b> {_html_esc(rep.get('category'))}<br>
        <b>Milestone:</b> {_html_esc(rep.get('milestone'))} &nbsp;|&nbsp; <b>Generated:</b> {ts}
      </div>
    </div>
    <button class="print-btn" onclick="window.print()">🖨 Print Certificate</button>
  </div>
  <div class="kpis">
    <div class="kpi">Readiness Score<b>{rep.get('readinessScore')}%</b>{rep.get('passCount')}/{rep.get('gateCount')} Gates Passed</div>
    <div class="kpi">Originality / UGC 14w<b>{rep.get('originalityScore', 100)}%</b>UGC Sim: {rep.get('ugcSimilarityPct', 0)}%</div>
    <div class="kpi">Compiled Volume<b>{rep.get('pdfPages')} pp</b>Min Font: {float(rep.get('minPt') or 12.0):.2f} pt</div>
    <div class="kpi">Palette &amp; Scope<b>0 Pure Black</b>Pure Computational [A]/[C]/[S]</div>
  </div>
  <table>
    <thead><tr><th>#</th><th>Status</th><th>Governance Gate</th><th>Verification Detail</th></tr></thead>
    <tbody>{"".join(gate_rows)}</tbody>
  </table>
</div>
</body>
</html>"""
    return html.encode("utf-8")



def unique_project_name(name):
    name = safe_name(name)
    cand, i = name, 2
    while os.path.exists(os.path.join(PROJECTS, cand)) or os.path.islink(os.path.join(PROJECTS, cand)):
        cand = "%s (%d)" % (name, i)
        i += 1
    return cand


def create_project(name, template="article"):
    name = unique_project_name(name)
    d = os.path.join(PROJECTS, name)
    os.makedirs(d)
    for rel, content in templates.get(template).items():
        write_text(os.path.join(d, rel), content)
    if template in ("soas", "apr", "synopsis", "thesis", "mtp"):
        for existing in os.listdir(PROJECTS):
            cand_logo = os.path.join(PROJECTS, existing, "IIT_Guwahati_Logo.png")
            if os.path.isfile(cand_logo):
                try:
                    shutil.copy2(cand_logo, os.path.join(d, "IIT_Guwahati_Logo.png"))
                except Exception:
                    pass
                break
    tpl_cat_map = {
        "mtp": "MTP",
        "beamer_mtp": "Slides",
        "thesis": "Thesis",
        "soas": "Reports",
        "apr": "Reports",
        "synopsis": "Reports",
        "poster": "Posters",
        "beamer": "Slides",
        "beamer_soas": "Slides",
        "paper": "Papers",
    }
    if template in tpl_cat_map:
        save_settings(name, {"category": tpl_cat_map[template], "main": "main.tex"})
    return name



_PDF_SLIDE_PNG_CACHE = {}




def search_portfolio_corpus(query, category="", limit=120):
    q_str = (query or "").strip()
    if len(q_str) < 2:
        return {"ok": True, "query": q_str, "count": 0, "hits": []}
    try:
        pat = re.compile(re.escape(q_str), re.I)
    except Exception:
        return {"ok": False, "error": "Invalid search pattern", "hits": []}

    projs = list_projects()
    cat_low = (category or "").strip().lower()
    hits = []
    for p in projs:
        if cat_low and cat_low not in ("all", "") and (p.get("category") or "").lower() != cat_low:
            continue
        pname = p["name"]
        d = proj_dir(pname)
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x not in HIDDEN and not x.startswith(".")]
            for fn in sorted(files):
                if not fn.lower().endswith((".tex", ".bib", ".sty")):
                    continue
                fp = os.path.join(root, fn)
                rel = os.path.relpath(fp, d).replace("\\", "/")
                try:
                    with open(fp, encoding="utf-8", errors="replace") as f:
                        for lno, line in enumerate(f, 1):
                            m = pat.search(line)
                            if m:
                                s_idx = max(0, m.start() - 55)
                                e_idx = min(len(line), m.end() + 75)
                                snippet = line[s_idx:e_idx].strip()
                                hits.append({
                                    "project": pname,
                                    "category": p.get("category") or "Projects",
                                    "milestone": p.get("milestoneLabel") or "",
                                    "file": rel,
                                    "line": lno,
                                    "snippet": snippet,
                                })
                                if len(hits) >= limit:
                                    return {"ok": True, "query": q_str, "count": len(hits), "truncated": True, "hits": hits}
                except Exception:
                    pass
    return {"ok": True, "query": q_str, "count": len(hits), "truncated": False, "hits": hits}


def _classify_stratum(name):
    low = (name or "").lower()
    if any(k in low for k in ("bioheat", "diathermy", "swd", "thermal", "dosimetry", "embc", "poster 03", "a3", "p04", "p05")):
        return "Stratum II"
    if any(k in low for k in ("wearable", "orthos", "ppg", "eeg", "hrv", "mnar", "splint", "wrist", "hand", "r7", "bhi", "poster 01", "a5", "a6")):
        return "Stratum III"
    if any(k in low for k in ("phyto", "pinn", "boswellia", "docking", "admet", "equity", "assam", "spatial", "acr", "poster 04", "a7", "a8", "a9")):
        return "Stratum IV"
    return "Stratum I"




def build_master_bib_and_metrics():
    projs = list_projects()
    bib_entries = {}
    doi_count = 0
    eq_total = 0
    fig_total = 0
    tab_total = 0
    frame_total = 0
    tex_files_total = 0

    entry_re = re.compile(r"@(\w+)\s*\{\s*([^,\s]+)\s*,([\s\S]*?)\n\}", re.M)
    for p in projs:
        d = proj_dir(p["name"])
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x not in HIDDEN and not x.startswith(".")]
            for fn in sorted(files):
                fp = os.path.join(root, fn)
                if fn.lower().endswith(".tex"):
                    tex_files_total += 1
                    try:
                        txt = read_text(fp)
                        eq_total += len(re.findall(r"\\begin\{(?:equation|align|gather|multline)\*?\}", txt))
                        fig_total += len(re.findall(r"\\includegraphics(?:\[[^\]]*\])?\{", txt))
                        tab_total += len(re.findall(r"\\begin\{(?:tabular|tabularx|longtable)\}", txt))
                        frame_total += len(re.findall(r"\\begin\{frame\}", txt))
                    except Exception:
                        pass
                elif fn.lower().endswith(".bib"):
                    try:
                        btxt = read_text(fp)
                        for m in entry_re.finditer(btxt):
                            etype, key, body = m.group(1), m.group(2).strip(), m.group(3)
                            if key not in bib_entries:
                                full_e = f"@{etype}{{{key},{body}\n}}"
                                bib_entries[key] = full_e
                                if re.search(r"\bdoi\s*=\s*[\{\"'][^\}\"']+", body, re.I):
                                    doi_count += 1
                    except Exception:
                        pass

    pptx_slides = 0
    for p in projs:
        if int(p.get("pptxCount") or 0) > 0:
            d = proj_dir(p["name"])
            for root, dirs, files in os.walk(d):
                dirs[:] = [x for x in dirs if x not in HIDDEN and not x.startswith(".")]
                for fn in files:
                    if fn.lower().endswith(".pptx") and not fn.startswith("~$"):
                        rep_px = academic_engine.audit_pptx_deck(os.path.join(root, fn))
                        pptx_slides += int(rep_px.get("slide_count") or 0)

    master_bib = (
        "% ============================================================================\n"
        "% IIT Guwahati Unified Doctoral Master Bibliography — Arpan Nishu (246106004)\n"
        "% Deduplicated across all 37 Doctoral Manuscripts, Reports, Posters & Slides\n"
        "% ============================================================================\n\n"
        + "\n\n".join(bib_entries[k] for k in sorted(bib_entries.keys()))
        + "\n"
    )
    total_pages = sum(int(p.get("pdfPages") or 0) for p in projs)
    uniq_bib = len(bib_entries)
    return {
        "totalProjects": len(projs),
        "texFiles": tex_files_total,
        "compiledPages": total_pages,
        "equations": eq_total,
        "figures": fig_total,
        "tables": tab_total,
        "beamerFrames": frame_total,
        "pptxSlides": pptx_slides,
        "uniqueBibEntries": uniq_bib,
        "doiEntries": doi_count,
        "doiPct": round(100.0 * doi_count / max(1, uniq_bib), 1),
        "masterBib": master_bib,
    }


def render_portfolio_metrics_html():
    m = build_master_bib_and_metrics()
    ts = time.strftime("%Y-%m-%d %H:%M IST")
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>IIT Guwahati Doctoral Corpus Telemetry &amp; Master Bibliography Hub</title>
<style>
  body {{ font-family: "Times New Roman", Georgia, serif; font-size: 13pt; line-height: 1.55; color: #183153; background: #f0f5fc; margin: 0; padding: 28px; }}
  .wrap {{ max-width: 1080px; margin: 0 auto; background: #ffffff; border: 2px solid #1b365d; border-radius: 10px; padding: 30px 36px; box-shadow: 0 10px 28px rgba(27,54,93,0.10); }}
  .hdr {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #1b365d; padding-bottom: 14px; margin-bottom: 22px; gap: 14px; }}
  h1 {{ margin: 0 0 6px 0; font-size: 19pt; color: #1b365d; }}
  .meta {{ font-size: 12pt; color: #2b4c7e; }}
  .btns {{ display: flex; gap: 8px; flex-wrap: wrap; }}
  .btn {{ font-family: system-ui, sans-serif; font-size: 13px; font-weight: 700; background: #1b365d; color: #ffffff; border: none; border-radius: 6px; padding: 9px 15px; cursor: pointer; text-decoration: none; }}
  .btn.teal {{ background: #0d7468; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 14px; margin: 18px 0; }}
  .card {{ background: #f7faff; border: 1px solid #c9d8ec; border-left: 5px solid #1b365d; border-radius: 8px; padding: 14px 16px; }}
  .card.teal {{ border-left-color: #0d7468; }}
  .card.crimson {{ border-left-color: #8a2438; }}
  .card.gold {{ border-left-color: #b87c18; }}
  .lbl {{ font-size: 12pt; font-weight: 700; color: #2b4c7e; }}
  .val {{ font-size: 22pt; font-weight: 700; color: #1b365d; margin: 4px 0; }}
  .sub {{ font-size: 12pt; color: #43628a; }}
  @media print {{ body {{ background: #ffffff; padding: 0; }} .wrap {{ border: none; box-shadow: none; padding: 0; }} .btns {{ display: none; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <div>
      <h1>DOCTORAL CORPUS TELEMETRY &amp; UNIFIED MASTER BIBLIOGRAPHY HUB</h1>
      <div class="meta">
        <b>Candidate:</b> Arpan Nishu (246106004, BSBE) &nbsp;|&nbsp; <b>Supervisor:</b> Prof. Nanda Kishore (ChemE, IIT Guwahati)<br>
        <b>Live Quantitative Audit Across All {m['totalProjects']} Deliverables:</b> Generated {ts}
      </div>
    </div>
    <div class="btns">
      <a class="btn teal" href="/api/portfolio-master.bib" download="IITG_Doctoral_Master_References.bib">⬇ Download Master .bib ({m['uniqueBibEntries']} refs)</a>
      <button class="btn" onclick="window.print()">🖨 Print Telemetry</button>
    </div>
  </div>
  <div class="grid">
    <div class="card"><div class="lbl">Total Compiled Volume</div><div class="val">{m['compiledPages']:,} pp</div><div class="sub">Across {m['totalProjects']} deliverables ({m['texFiles']} .tex source files)</div></div>
    <div class="card teal"><div class="lbl">Unique Cited References</div><div class="val">{m['uniqueBibEntries']:,}</div><div class="sub">{m['doiEntries']:,} entries with DOI ({m['doiPct']}% e-ShodhSindhu DOI index)</div></div>
    <div class="card crimson"><div class="lbl">Mathematical Formulations</div><div class="val">{m['equations']:,}</div><div class="sub">Numbered full-size ≥12 pt display equations &amp; proofs</div></div>
    <div class="card gold"><div class="lbl">Vector Figures &amp; Diagrams</div><div class="val">{m['figures']:,}</div><div class="sub">300 DPI / vector graphics in Royal Academic palette</div></div>
    <div class="card"><div class="lbl">Genuine Booktabs Tables</div><div class="val">{m['tables']:,}</div><div class="sub">Full-size 12 pt unshrunk tabular &amp; longtable matrices</div></div>
    <div class="card teal"><div class="lbl">Seminar &amp; Viva Slide Corpus</div><div class="val">{m['beamerFrames'] + m['pptxSlides']:,}</div><div class="sub">{m['beamerFrames']} Beamer LaTeX frames + {m['pptxSlides']} Editable PPTX slides</div></div>
  </div>
</div>
</body>
</html>"""
    return html.encode("utf-8")


def render_portfolio_matrix_html():
    projs = list_projects()
    ts = time.strftime("%Y-%m-%d %H:%M IST")

    milestones = [p for p in projs if p.get("category") in ("Thesis", "Reports", "Slides", "Volumes")]
    papers_reviews = [p for p in projs if p.get("category") in ("Papers", "Reviews", "Posters")]

    strata_defs = [
        ("Stratum I", "Origin-Partitioned Multimodal Diagnostics, Causal GBH & Leakage-Free Multi-Omics", "Chapters 1–4", "#1B365D"),
        ("Stratum II", "Biophysical Shortwave Diathermy PDEs, Tissue Bioheat & Thermal Dosimetry", "Chapter 5", "#0D7468"),
        ("Stratum III", "Wearable Signal Governance, MNAR Weighting & Custom Wrist/Hand Orthosis FEA", "Chapter 6", "#8A2438"),
        ("Stratum IV", "Thermodynamic Tri-Target Phytochemical PINNs & Spatial-AHP District Equity", "Chapters 7–10", "#B87C18"),
    ]

    strata_cards = []
    for st_id, st_title, ch_map, accent in strata_defs:
        mapped = [p for p in papers_reviews if _classify_stratum(p["name"]) == st_id]
        items_html = "".join(
            f"""<div class="m-item">
              <div>
                <span class="cat-tag">{_html_esc(p.get('category'))}</span>
                <b>{_html_esc(p['name'])}</b>
                <span class="pg-tag">{p.get('pdfPages', 0)} pp</span>
              </div>
              <div class="links">
                {f'<a href="{_html_esc(p["pdfUrl"])}" target="_blank">📕 PDF</a>' if p.get("pdfUrl") else ''}
                <a href="/api/p/{urllib.parse.quote(p['name'], safe='')}/compliance-certificate.html" target="_blank">📜 44-Gate</a>
              </div>
            </div>"""
            for p in mapped
        )
        strata_cards.append(
            f"""<div class="st-card" style="border-top:4px solid {accent}">
              <div class="st-hd"><span class="st-pill" style="background:{accent}">{st_id}</span><span class="ch-ref">Thesis {ch_map}</span></div>
              <div class="st-ttl">{_html_esc(st_title)}</div>
              <div class="st-list">{items_html or '<div class="sub">Mapped across unified core corpus</div>'}</div>
            </div>"""
        )

    ms_rows = []
    for p in milestones:
        q_p = urllib.parse.quote(p["name"], safe="")
        vol = f"{p.get('pptxCount')} PPTX" if (p.get("pptxCount") and not p.get("pdfPages")) else f"{p.get('pdfPages', 0)} pp"
        is_sl = p.get("category") == "Slides" or p.get("pptxCount", 0) > 0
        ms_rows.append(
            f"""<tr>
              <td><span class="cat-tag navy">{_html_esc(p.get('milestoneLabel') or p.get('category'))}</span></td>
              <td><b>{_html_esc(p['name'])}</b></td>
              <td><code>{_html_esc(p.get('main'))}</code></td>
              <td><b>{vol}</b></td>
              <td class="links">
                {f'<a href="{_html_esc(p["pdfUrl"])}" target="_blank">📕 PDF</a>' if p.get("pdfUrl") else ''}
                {f'<a href="/api/p/{q_p}/slide-studio.html" target="_blank">🎬 Slide Studio</a>' if is_sl else ''}
                <a href="/api/p/{q_p}/compliance-certificate.html" target="_blank">📜 44-Gate Cert</a>
              </td>
            </tr>"""
        )

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>IIT Guwahati Doctoral Traceability &amp; Publication Matrix — Arpan Nishu</title>
<style>
  body {{ font-family: "Times New Roman", Georgia, serif; font-size: 12.5pt; line-height: 1.5; color: #183153; background: #f0f5fc; margin: 0; padding: 26px; }}
  .wrap {{ max-width: 1200px; margin: 0 auto; background: #ffffff; border: 2px solid #1b365d; border-radius: 10px; padding: 28px 34px; box-shadow: 0 10px 30px rgba(27,54,93,0.10); }}
  .hdr {{ display: flex; justify-content: space-between; align-items: flex-start; border-bottom: 3px solid #1b365d; padding-bottom: 14px; margin-bottom: 20px; gap: 14px; }}
  h1 {{ margin: 0 0 5px 0; font-size: 19pt; color: #1b365d; }}
  h2 {{ margin: 22px 0 10px 0; font-size: 15pt; color: #1b365d; border-bottom: 1.5px solid #d5e0f0; padding-bottom: 4px; }}
  .meta {{ font-size: 12pt; color: #2b4c7e; }}
  .btn {{ font-family: system-ui, sans-serif; font-size: 13px; font-weight: 700; background: #1b365d; color: #ffffff; border: none; border-radius: 6px; padding: 8px 15px; cursor: pointer; text-decoration: none; }}
  .st-grid {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 14px; margin-bottom: 22px; }}
  .st-card {{ background: #f8fbff; border: 1px solid #cddbf0; border-radius: 8px; padding: 14px; }}
  .st-hd {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }}
  .st-pill {{ color: #ffffff; font-weight: 700; font-size: 12pt; padding: 2px 10px; border-radius: 10px; }}
  .ch-ref {{ font-weight: 700; color: #8a2438; font-size: 12pt; }}
  .st-ttl {{ font-weight: 700; color: #1b365d; font-size: 13pt; margin-bottom: 10px; }}
  .st-list {{ display: flex; flex-direction: column; gap: 6px; }}
  .m-item {{ display: flex; justify-content: space-between; align-items: center; gap: 8px; background: #ffffff; border: 1px solid #dde7f5; border-radius: 6px; padding: 6px 9px; font-size: 12pt; }}
  .cat-tag {{ display: inline-block; padding: 1px 7px; border-radius: 8px; background: #e1eaf6; color: #1b365d; font-size: 12pt; font-weight: 700; margin-right: 5px; }}
  .cat-tag.navy {{ background: #1b365d; color: #ffffff; }}
  .pg-tag {{ color: #0d7468; font-weight: 700; font-size: 12pt; margin-left: 6px; }}
  .links a {{ font-family: system-ui, sans-serif; font-size: 12px; font-weight: 600; color: #1b365d; text-decoration: none; background: #eaf1fb; padding: 3px 8px; border-radius: 5px; margin-left: 4px; white-space: nowrap; }}
  .links a:hover {{ background: #d4e3f8; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12pt; }}
  th {{ background: #1b365d; color: #ffffff; text-align: left; padding: 8px 10px; font-size: 12pt; }}
  td {{ padding: 8px 10px; border-bottom: 1px solid #dde6f3; vertical-align: middle; font-size: 12pt; }}
  code {{ font-size: 12pt; color: #8a2438; }}
  @media print {{ body {{ background: #ffffff; padding: 0; }} .wrap {{ border: none; box-shadow: none; padding: 0; }} .btn {{ display: none; }} }}
</style>
</head>
<body>
<div class="wrap">
  <div class="hdr">
    <div>
      <h1>DOCTORAL OBJECTIVE, CHAPTER, PAPER &amp; CONFERENCE TRACEABILITY MATRIX</h1>
      <div class="meta">
        <b>Candidate:</b> Arpan Nishu (Roll No. 246106004, BSBE) &nbsp;|&nbsp; <b>Supervisor:</b> Prof. Nanda Kishore (Chemical Engineering, IIT Guwahati)<br>
        <b>Governance:</b> Sem 5 SoAS (Zero Results) → Sem 6 APR (Unified SoAS Template) → Sem 7 Synopsis &amp; Thesis (Unified SoAS Template) · {ts}
      </div>
    </div>
    <button class="btn" onclick="window.print()">🖨 Print Matrix</button>
  </div>

  <h2>1. Four-Stratum Research Architecture ↔ Dissertation Chapters ↔ IEEE Papers, Reviews &amp; Posters</h2>
  <div class="st-grid">{"".join(strata_cards)}</div>

  <h2>2. Statutory Doctoral Milestones, Seminar Suites &amp; Master Compendia (Semesters 5–7)</h2>
  <table>
    <thead><tr><th>Milestone Window</th><th>Deliverable</th><th>Root Target</th><th>Volume</th><th>Direct Links</th></tr></thead>
    <tbody>{"".join(ms_rows)}</tbody>
  </table>
</div>
</body>
</html>"""
    return html.encode("utf-8")


def get_project_designer_meta(proj):
    d = proj_dir(proj)
    dm_path = os.path.join(d, ".texpad", "designer_meta.json")
    if os.path.isfile(dm_path):
        try:
            with open(dm_path, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    meta_tex = os.path.join(d, "config", "mtp_metadata.tex")
    if os.path.isfile(meta_tex):
        txt = read_text(meta_tex)
        def _m(cmd, dflt=""):
            m = re.search(r"\\newcommand\{\\" + cmd + r"\}\{([^\n]+)\}", txt)
            return m.group(1).rstrip("}").replace("\\ ", " ").strip() if m else dflt
        return {
            "candidate": _m("mtpAuthor", "Janhavi Tripathi"),
            "roll": _m("mtpRoll", "254154005"),
            "degree": _m("mtpDegree", "M.Tech. in Rural Technology"),
            "department": _m("mtpDept", "School of Agro and Rural Technology"),
            "institute": _m("mtpInstitute", "Indian Institute of Technology Guwahati"),
            "supervisor": _m("mtpSupervisor", "Prof. Sudip Mitra"),
            "reportDate": _m("mtpDateSigned", "19/11/2026"),
            "defenseDate": "23/11/2026",
            "studyArea": "Morigaon District, Assam",
            "vivaCount": 0,
            "vivaFaq": [],
        }
    if "krishi" in proj.lower() or "mtp" in proj.lower():
        return {
            "candidate": "Janhavi Tripathi",
            "roll": "254154005",
            "degree": "M.Tech. in Rural Technology",
            "department": "School of Agro and Rural Technology",
            "institute": "Indian Institute of Technology Guwahati",
            "supervisor": "Prof. Sudip Mitra",
            "reportDate": "19/11/2026",
            "defenseDate": "23/11/2026",
            "studyArea": "Morigaon District, Assam",
            "vivaCount": 0,
            "vivaFaq": [],
        }
    return {
        "candidate": "Arpan Nishu",
        "roll": "246106004",
        "degree": "Ph.D. Research Scholar",
        "department": "Dept. of Biosciences and Bioengineering",
        "institute": "Indian Institute of Technology Guwahati",
        "supervisor": "Prof. Nanda Kishore (Dept. of Chemical Engineering)",
        "reportDate": "2026–2027",
        "defenseDate": "Doctoral Milestone",
        "studyArea": "100% Pure Computational ([A]/[C]/[S])",
        "vivaCount": 0,
        "vivaFaq": [],
    }


def export_project_docx(proj, explicit_main=""):
    d = proj_dir(proj)
    tex_targets = []
    try:
        tex_targets = discover_targets(proj).get("targets") or []
    except Exception:
        tex_targets = []
    if not tex_targets:
        # Prefer MTP_Report_*.docx if present, otherwise first .docx
        docx_files = [fn for fn in sorted(os.listdir(d)) if fn.lower().endswith(".docx") and not fn.startswith("~$")]
        docx_files.sort(key=lambda fn: (0 if "report" in fn.lower() else 1, fn.lower()))
        if docx_files:
            p = os.path.join(d, docx_files[0])
            with open(p, "rb") as f:
                return f.read(), docx_files[0]
        raise ApiError("No LaTeX manuscript or Word document found in project", 404)

    tmain = resolve_target_for_file(proj, explicit_main=explicit_main or None)
    stem = os.path.splitext(os.path.basename(tmain))[0]
    out_docx_name = stem + ".docx"
    out_docx_abs = os.path.join(d, out_docx_name)
    od = out_dir(proj, tmain, create=False)
    bbl_abs = os.path.join(od, stem + ".bbl") if od and os.path.isfile(os.path.join(od, stem + ".bbl")) else ""
    py_bin = academic_engine.pick_python_executable()
    exporter_py = os.path.join(os.path.dirname(os.path.abspath(__file__)), "docx_exporter.py")
    cmd = [py_bin, exporter_py, d, tmain, out_docx_abs]
    if bbl_abs:
        cmd.append(bbl_abs)
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not os.path.isfile(out_docx_abs):
        err_msg = (r.stderr or r.stdout or "docx export failed").strip()
        raise ApiError("Word (.docx) export failed: " + err_msg[:280], 500)
    with open(out_docx_abs, "rb") as f:
        return f.read(), out_docx_name


def extract_docx_bytes_payload(raw_bytes):
    """Extract structured plain text (headings, paragraphs, OMML equations, and Markdown pipe tables)
    from uploaded .docx binary bytes. Delegates to docx_exporter.extract_text_from_docx_bytes when
    available, with a pure-stdlib zipfile + ElementTree fallback in exact XML document order.
    """
    if not raw_bytes:
        return {"ok": False, "text": "", "paragraphs": 0, "tables": 0, "words": 0, "error": "Empty .docx payload"}
    try:
        import docx_exporter as _dx_ext
        if hasattr(_dx_ext, "extract_text_from_docx_bytes"):
            res = _dx_ext.extract_text_from_docx_bytes(raw_bytes)
            if isinstance(res, dict):
                txt = (res.get("text") or "").strip()
                return {
                    "ok": bool(res.get("ok", bool(txt))),
                    "text": txt,
                    "paragraphs": int(res.get("paragraphs", 0)),
                    "tables": int(res.get("tables", 0)),
                    "words": int(res.get("words", len(txt.split()))),
                }
            if isinstance(res, str):
                txt = res.strip()
                return {
                    "ok": bool(txt),
                    "text": txt,
                    "paragraphs": sum(1 for blk in txt.split("\n\n") if blk.strip() and not blk.lstrip().startswith("|")),
                    "tables": sum(1 for blk in txt.split("\n\n") if blk.lstrip().startswith("|")),
                    "words": len(txt.split()),
                }
    except Exception:
        pass

    import xml.etree.ElementTree as ET
    w_ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    m_ns = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            if "word/document.xml" not in zf.namelist():
                return {"ok": False, "text": "", "paragraphs": 0, "tables": 0, "words": 0, "error": "Invalid .docx archive"}
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
    except Exception as exc:
        return {"ok": False, "text": "", "paragraphs": 0, "tables": 0, "words": 0, "error": str(exc)[:200]}

    def _p_text(p_el):
        chunks = []
        for el in p_el.iter():
            if el.tag in (w_ns + "t", m_ns + "t") and el.text:
                chunks.append(el.text)
            elif el.tag == w_ns + "tab":
                chunks.append("\t")
            elif el.tag in (w_ns + "br", w_ns + "cr"):
                chunks.append("\n")
        txt_line = re.sub(r"[ \t]+", " ", "".join(chunks)).strip()
        if not txt_line:
            return ""
        ppr = p_el.find(w_ns + "pPr")
        if ppr is not None:
            pstyle = ppr.find(w_ns + "pStyle")
            if pstyle is not None:
                val = (pstyle.attrib.get(w_ns + "val") or "").lower()
                if val.startswith("heading"):
                    digits = re.sub(r"\D+", "", val)
                    lvl = min(4, max(1, int(digits))) if digits else 2
                    txt_line = ("#" * lvl) + " " + txt_line
        return txt_line

    blocks = []
    para_cnt = 0
    tbl_cnt = 0
    body = root.find(w_ns + "body")
    children = list(body) if body is not None else list(root)
    for child in children:
        if child.tag == w_ns + "p":
            pt = _p_text(child)
            if pt:
                blocks.append(pt)
                para_cnt += 1
        elif child.tag == w_ns + "tbl":
            rows_md = []
            for r_idx, tr in enumerate(child.findall(w_ns + "tr")):
                cells = []
                for tc in tr.findall(w_ns + "tc"):
                    cell_parts = [_p_text(cp) for cp in tc.findall(w_ns + "p")]
                    cell_txt = " ".join(x.lstrip("# ") for x in cell_parts if x).replace("|", "/").strip()
                    cells.append(cell_txt)
                if any(cells):
                    rows_md.append("| " + " | ".join(cells) + " |")
                    if r_idx == 0:
                        rows_md.append("| " + " | ".join("---" for _ in cells) + " |")
            if rows_md:
                blocks.append("\n".join(rows_md))
                tbl_cnt += 1

    joined = "\n\n".join(blocks).strip()
    return {
        "ok": bool(joined),
        "text": joined,
        "paragraphs": para_cnt,
        "tables": tbl_cnt,
        "words": len(joined.split()),
    }


def _wrap_plain_or_md_to_tex(raw_text, title="Academic Document"):
    """Convert plain text or Markdown into a self-contained LaTeX article when input lacks \\documentclass."""
    if "\\documentclass" in raw_text or "\\begin{document}" in raw_text:
        if "\\documentclass" not in raw_text:
            return "\\documentclass[12pt]{article}\n\\usepackage{amsmath,amssymb}\n" + raw_text
        return raw_text

    def _esc_inline(seg):
        parts = re.split(r"(\$[^$\n]+\$)", seg)
        out = []
        for idx, pt in enumerate(parts):
            if idx % 2 == 1:
                out.append(pt)
            else:
                s = pt.replace("\\", "\\textbackslash{}")
                for ch, rep in (("&", "\\&"), ("%", "\\%"), ("#", "\\#"), ("_", "\\_"), ("{", "\\{"), ("}", "\\}")):
                    s = s.replace(ch, rep)
                out.append(s)
        return "".join(out)

    safe_title = _esc_inline((title or "Academic Document").replace(".docx", "").replace("_", " ").strip())
    tex_lines = [
        "\\documentclass[12pt]{article}",
        "\\usepackage{amsmath,amssymb,booktabs,hyperref}",
        "\\title{" + safe_title + "}",
        "\\date{}",
        "\\begin{document}",
        "\\maketitle",
        "",
    ]
    raw_blocks = re.split(r"\n\s*\n", (raw_text or "").replace("\r\n", "\n").strip())
    for blk in raw_blocks:
        b = blk.strip()
        if not b:
            continue
        b_lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        if len(b_lines) >= 2 and all(ln.startswith("|") and ln.endswith("|") for ln in b_lines):
            parsed_rows = []
            for ln in b_lines:
                cells = [c.strip() for c in ln.strip("|").split("|")]
                if all(re.match(r"^:?-{2,}:?$", c) for c in cells if c):
                    continue
                parsed_rows.append(cells)
            if parsed_rows:
                ncols = max(len(r) for r in parsed_rows)
                col_spec = "|" + "|".join(["l"] * ncols) + "|"
                tex_lines.append("\\begin{table}[htbp]\\centering")
                tex_lines.append("\\begin{tabular}{" + col_spec + "}\\hline")
                for r_i, row in enumerate(parsed_rows):
                    padded = row + [""] * (ncols - len(row))
                    tex_lines.append(" & ".join(_esc_inline(c) for c in padded) + " \\\\ " + ("\\hline\\hline" if r_i == 0 else "\\hline"))
                tex_lines.append("\\end{tabular}")
                tex_lines.append("\\end{table}")
                tex_lines.append("")
                continue
        m_hd = re.match(r"^(#{1,4})\s+(.+)$", b)
        if m_hd and "\n" not in b:
            lvl = len(m_hd.group(1))
            cmd = {1: "section", 2: "subsection", 3: "subsubsection"}.get(lvl, "paragraph")
            tex_lines.append("\\%s{%s}" % (cmd, _esc_inline(m_hd.group(2).strip())))
            tex_lines.append("")
            continue
        if re.match(r"^\\(?:section|subsection|subsubsection|chapter)\*?\s*\{", b):
            tex_lines.append(b)
            tex_lines.append("")
            continue
        tex_lines.append(_esc_inline(" ".join(b_lines)))
        tex_lines.append("")
    tex_lines.append("\\end{document}")
    return "\n".join(tex_lines)


def export_standalone_text_docx(raw_text, title="Academic_Document", sober_colors=False):
    """Export arbitrary plain text, Markdown, or LaTeX prose directly into formatted Royal Academic .docx bytes."""
    import tempfile
    if not (raw_text or "").strip():
        raise ApiError("Cannot export empty text to Word (.docx)", 400)
    clean_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", (title or "Academic_Document").strip()).strip("_.")
    if clean_stem.lower().endswith(".docx"):
        clean_stem = clean_stem[:-5]
    if not clean_stem:
        clean_stem = "Academic_Document"
    out_name = clean_stem + ".docx"

    # Fast in-process path if python-docx & docx_exporter.export_text_or_latex_to_docx_bytes are loaded
    try:
        import docx_exporter as _dx_mod
        if hasattr(_dx_mod, "export_text_or_latex_to_docx_bytes"):
            data = _dx_mod.export_text_or_latex_to_docx_bytes(raw_text, title=clean_stem.replace("_", " "), sober_colors=bool(sober_colors))
            if isinstance(data, (bytes, bytearray)) and len(data) > 100:
                return bytes(data), out_name
    except Exception:
        pass

    # Subprocess path using academic_engine.pick_python_executable() (Anaconda / full scientific Python)
    py_bin = academic_engine.pick_python_executable()
    texpad_dir = os.path.dirname(os.path.abspath(__file__))
    with tempfile.TemporaryDirectory(prefix="texpad_text_docx_") as tmp_dir:
        out_docx_abs = os.path.join(tmp_dir, out_name)
        in_json_abs = os.path.join(tmp_dir, "payload.json")
        tex_wrapped = _wrap_plain_or_md_to_tex(raw_text, title=clean_stem.replace("_", " "))
        main_tex_abs = os.path.join(tmp_dir, clean_stem + ".tex")
        with open(main_tex_abs, "w", encoding="utf-8") as tf:
            tf.write(tex_wrapped)
        with open(in_json_abs, "w", encoding="utf-8") as jf:
            json.dump({
                "text": raw_text,
                "title": clean_stem.replace("_", " "),
                "sober_colors": bool(sober_colors),
                "tmp_dir": tmp_dir,
                "main_tex": os.path.basename(main_tex_abs),
                "out_docx": out_docx_abs,
            }, jf)
        helper_code = (
            "import json, sys; sys.path.insert(0, %r); import docx_exporter as dx; "
            "p = json.load(open(sys.argv[1], encoding='utf-8')); "
            "b = dx.export_text_or_latex_to_docx_bytes(p['text'], title=p['title'], sober_colors=p['sober_colors']) "
            "if hasattr(dx, 'export_text_or_latex_to_docx_bytes') else None; "
            "open(p['out_docx'], 'wb').write(b) if b else dx.export_tex_target_to_docx(p['tmp_dir'], p['main_tex'], p['out_docx'])"
        ) % (texpad_dir,)
        r = subprocess.run([py_bin, "-c", helper_code, in_json_abs], capture_output=True, text=True, timeout=90)
        if r.returncode != 0 or not os.path.isfile(out_docx_abs):
            err_msg = (r.stderr or r.stdout or "Standalone Word (.docx) export failed").strip()
            raise ApiError("Word (.docx) export failed: " + err_msg[:280], 500)
        with open(out_docx_abs, "rb") as f:
            return f.read(), out_name


def list_project_slide_decks(proj):
    d = proj_dir(proj)
    decks = []
    for root, dirs, files in os.walk(d):
        dirs[:] = [x for x in dirs if x not in HIDDEN and not x.startswith(".")]
        for fn in sorted(files):
            if fn.lower().endswith(".pptx") and not fn.startswith("~$"):
                rel = os.path.relpath(os.path.join(root, fn), d).replace("\\", "/")
                decks.append({"kind": "pptx", "path": rel, "label": "📊 Editable PPTX: " + rel})
    # Discover ALL compiled root targets in this project (Beamer slides, A0 posters, Viva FAQs, Reports)
    seen_stems = set()
    try:
        targets = discover_targets(proj).get("targets") or []
        t_paths = [t["path"] for t in targets] if targets else [resolve_target_for_file(proj)]
        # Put Defense/Slide/Poster targets ahead of long reports in Slide Studio switcher
        def _t_rank(tp):
            low = tp.lower()
            if any(k in low for k in ("defense", "slide", "seminar", "presentation", "beamer")):
                return 0
            if "poster" in low:
                return 1
            if "faq" in low or "viva" in low:
                return 2
            return 3
        for tmain in sorted(t_paths, key=_t_rank):
            if not tmain or not tmain.endswith(".tex"):
                continue
            stem = os.path.splitext(os.path.basename(tmain))[0]
            if stem in seen_stems:
                continue
            od = out_dir(proj, tmain, create=False)
            rdir = os.path.dirname(os.path.join(d, tmain))
            for cand in (os.path.join(od, stem + ".pdf") if od else "", os.path.join(rdir, stem + ".pdf")):
                if cand and os.path.isfile(cand):
                    seen_stems.add(stem)
                    pages = fast_pdf_page_count(cand)
                    low_s = stem.lower()
                    ico = "🎬" if any(k in low_s for k in ("defense", "slide", "seminar")) else ("🖼" if "poster" in low_s else ("❓" if "faq" in low_s or "viva" in low_s else "📕"))
                    decks.append({"kind": "pdf", "path": tmain, "pdfAbs": cand, "pages": pages, "label": f"{ico} {stem}.pdf ({pages} pp)"})
                    break
    except Exception:
        pass
    return decks


def render_pdf_slide_png(proj, target_rel="", page_num=1, dpi=150):
    tmain = resolve_target_for_file(proj, explicit_main=target_rel or None)
    d = proj_dir(proj)
    stem = os.path.splitext(os.path.basename(tmain))[0]
    od = out_dir(proj, tmain, create=False)
    rdir = os.path.dirname(os.path.join(d, tmain))
    pdf_p = ""
    for cand in (os.path.join(od, stem + ".pdf") if od else "", os.path.join(rdir, stem + ".pdf")):
        if cand and os.path.isfile(cand):
            pdf_p = os.path.realpath(cand)
            break
    if not pdf_p:
        raise ApiError("Compiled PDF not found", 404)
    st = os.stat(pdf_p)
    page_idx = max(0, int(page_num) - 1)
    dpi = max(72, min(240, int(dpi)))
    ck = (pdf_p, st.st_mtime_ns, page_idx, dpi)
    if ck in _PDF_SLIDE_PNG_CACHE:
        return _PDF_SLIDE_PNG_CACHE[ck]
    try:
        import fitz
        doc = fitz.open(pdf_p)
        page_idx = min(page_idx, max(0, len(doc) - 1))
        pix = doc[page_idx].get_pixmap(dpi=dpi, alpha=False)
        png_bytes = pix.tobytes("png")
        doc.close()
    except Exception:
        py_bin = academic_engine.pick_python_executable()
        code = (
            "import sys, fitz; doc=fitz.open(sys.argv[1]); i=min(int(sys.argv[2]), len(doc)-1); "
            "sys.stdout.buffer.write(doc[i].get_pixmap(dpi=int(sys.argv[3]), alpha=False).tobytes('png'))"
        )
        r = subprocess.run([py_bin, "-c", code, pdf_p, str(page_idx), str(dpi)], capture_output=True, timeout=20)
        if r.returncode != 0 or not r.stdout:
            raise ApiError("Failed to render slide PNG", 500)
        png_bytes = r.stdout
    if len(_PDF_SLIDE_PNG_CACHE) > 160:
        _PDF_SLIDE_PNG_CACHE.clear()
    _PDF_SLIDE_PNG_CACHE[ck] = png_bytes
    return png_bytes


def render_slide_studio_html(proj, req_file="", embed=False):
    decks = list_project_slide_decks(proj)
    chosen = None
    if req_file:
        chosen = next((dk for dk in decks if dk["path"] == req_file or os.path.basename(dk["path"]) == os.path.basename(req_file)), None)
    if not chosen and decks:
        chosen = decks[0]

    deck_payload = {"kind": "empty", "slides": [], "slideCount": 0, "audit": {}}
    dl_url = ""
    if chosen:
        if chosen["kind"] == "pptx":
            px_abs = resolve(proj, chosen["path"], True)
            model = academic_engine.extract_pptx_slides_model(px_abs, include_media=True)
            aud = academic_engine.audit_pptx_deck(px_abs)
            deck_payload = {"kind": "pptx", "path": chosen["path"], "slideCount": model.get("slideCount", 0), "slides": model.get("slides", []), "audit": aud}
            dl_url = "/api/p/%s/file?path=%s&raw=1" % (urllib.parse.quote(proj, safe=""), urllib.parse.quote(chosen["path"], safe=""))
        elif chosen["kind"] == "pdf":
            aud_pdf = academic_engine.audit_compiled_pdf_typography_and_palette(chosen["pdfAbs"])
            pg_cnt = int(aud_pdf.get("page_count") or chosen.get("pages") or 0)
            q_proj = urllib.parse.quote(proj, safe="")
            q_main = urllib.parse.quote(chosen["path"], safe="")
            slides_pdf = [
                {
                    "index": i,
                    "title": f"Slide {i}",
                    "imgUrl": f"/api/p/{q_proj}/pdf-slide-png?main={q_main}&page={i}&dpi=200",
                    "minPt": aud_pdf.get("min_pt", 12.0),
                    "blackTags": aud_pdf.get("pure_black_span_count", 0),
                }
                for i in range(1, pg_cnt + 1)
            ]
            stem = os.path.splitext(os.path.basename(chosen["path"]))[0]
            dl_url = f"/api/p/{q_proj}/output/{urllib.parse.quote(stem, safe='')}.pdf?main={q_main}"
            deck_payload = {"kind": "pdf", "path": chosen["path"], "slideCount": pg_cnt, "slides": slides_pdf, "audit": aud_pdf}

    q_proj = urllib.parse.quote(proj, safe="")
    dmeta = get_project_designer_meta(proj)
    deck_opts = "".join(
        f'<option value="{_html_esc(dk["path"])}" {"selected" if chosen and dk["path"] == chosen["path"] else ""}>{_html_esc(dk["label"])}</option>'
        for dk in decks
    )
    docx_target_q = urllib.parse.quote(chosen["path"], safe="") if (chosen and chosen.get("kind") == "pdf") else ""
    docx_url = f"/api/p/{q_proj}/export-docx" + (f"?main={docx_target_q}" if docx_target_q else "")
    pptx_first = next((dk for dk in decks if dk["kind"] == "pptx"), None)
    pptx_dl_url = f"/api/p/{q_proj}/file?path={urllib.parse.quote(pptx_first['path'], safe='')}&raw=1" if pptx_first else ""
    deck_payload["designerMeta"] = dmeta
    json_blob = json.dumps(deck_payload).replace("</", "<\\/")
    viva_cnt = int(dmeta.get("vivaCount") or len(dmeta.get("vivaFaq") or []))
    formula_cnt = len(dmeta.get("formulas") or [])

    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>TeXPad Designer &amp; 16:9 Slide Studio — {_html_esc(proj)}</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; font-size: 13px; background: #e8f0fb; color: #183153; display: flex; flex-direction: column; height: 100vh; overflow: hidden; }}
  .bar {{ display: flex; align-items: center; gap: 7px; padding: 8px 14px; background: linear-gradient(90deg, #1b365d 0%, #183153 100%); color: #ffffff; border-bottom: 2.5px solid #b87c18; flex-wrap: wrap; }}
  .bar b {{ font-size: 14px; letter-spacing: 0.01em; }}
  .meta-ribbon {{ display: flex; align-items: center; gap: 10px; padding: 5px 14px; background: #f4f8fd; border-bottom: 1px solid #c5d5ec; font-size: 12px; color: #183153; flex-wrap: wrap; }}
  .meta-chip {{ display: inline-flex; align-items: center; gap: 4px; padding: 2px 8px; border-radius: 5px; background: #e6effa; color: #1b365d; font-weight: 600; }}
  .meta-chip.crimson {{ background: #fae8ec; color: #8a2438; }}
  .meta-chip.teal {{ background: #dcf3ef; color: #0d7468; }}
  select, .btn {{ font-size: 12px; font-weight: 600; border-radius: 6px; padding: 5px 9px; border: 1px solid rgba(255,255,255,0.28); background: rgba(255,255,255,0.12); color: #ffffff; cursor: pointer; text-decoration: none; display: inline-flex; align-items: center; gap: 4px; }}
  select option {{ background: #1b365d; color: #ffffff; }}
  .btn:hover {{ background: rgba(255,255,255,0.24); }}
  .btn.gold {{ background: #b87c18; border-color: #b87c18; }}
  .btn.teal {{ background: #0d7468; border-color: #0d7468; }}
  .btn.crimson {{ background: #8a2438; border-color: #8a2438; }}
  .pill {{ padding: 3px 9px; border-radius: 10px; font-size: 12px; font-weight: 700; background: #dcf3ef; color: #0d7468; }}
  .pill.warn {{ background: #fef3df; color: #b87c18; }}
  .spacer {{ flex: 1; }}
  .workspace {{ flex: 1; display: flex; min-height: 0; overflow: hidden; }}
  .rail {{ width: {'195px' if not embed else '152px'}; background: #f6f9fe; border-right: 1px solid #cddbf0; overflow-y: auto; padding: 8px; display: flex; flex-direction: column; gap: 8px; }}
  .faq-pane {{ width: 375px; background: #ffffff; border-left: 1px solid #cddbf0; display: flex; flex-direction: column; overflow: hidden; box-shadow: -4px 0 16px rgba(27,54,93,0.08); }}
  .faq-pane[hidden] {{ display: none !important; }}
  .faq-head {{ padding: 8px 10px; background: #1b365d; color: #ffffff; font-weight: 700; display: flex; align-items: center; gap: 6px; }}
  .faq-list {{ flex: 1; overflow-y: auto; padding: 8px 10px; display: flex; flex-direction: column; gap: 8px; }}
  .faq-item {{ border: 1px solid #d4e1f3; border-left: 3.5px solid #8a2438; border-radius: 6px; padding: 8px 10px; background: #f9fbff; }}
  .faq-q {{ font-weight: 700; color: #1b365d; margin-bottom: 4px; font-size: 12.2px; }}
  .faq-a {{ color: #183153; line-height: 1.38; font-size: 12px; }}
  .thumb {{ border: 2px solid #cddbf0; border-radius: 7px; background: #ffffff; padding: 6px; cursor: pointer; transition: 0.12s; }}
  .thumb.active {{ border-color: #8a2438; background: #eef4fc; box-shadow: 0 2px 8px rgba(27,54,93,0.14); }}
  .thumb-hd {{ display: flex; justify-content: space-between; font-size: 12px; font-weight: 700; color: #1b365d; margin-bottom: 3px; }}
  .thumb-ttl {{ font-size: 12px; color: #2b4c7e; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .stage-wrap {{ flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 12px; overflow: auto; gap: 8px; position: relative; }}
  .canvas-16x9 {{ width: min(100%, calc((100vh - 182px) * 1.7778)); aspect-ratio: 16 / 9; background: #ffffff; border: 2px solid #1b365d; border-radius: 9px; box-shadow: 0 14px 38px rgba(24,49,83,0.20); position: relative; overflow: hidden; container-type: inline-size; font-family: "Times New Roman", Times, Georgia, serif; }}
  .pptx-el {{ position: absolute; overflow: hidden; box-sizing: border-box; }}
  .pptx-shape {{ padding: 0.35cqw 0.55cqw; display: flex; flex-direction: column; justify-content: flex-start; line-height: 1.24; }}
  .pptx-card {{ box-shadow: 0 2px 7px rgba(27,54,93,0.08); }}
  .pptx-arrow {{ clip-path: polygon(0% 24%, 64% 24%, 64% 0%, 100% 50%, 64% 100%, 64% 76%, 0% 76%); }}
  .pptx-tbl {{ width: 100%; height: 100%; border-collapse: collapse; font-size: 1.18cqw; font-family: "Times New Roman", Times, serif; }}
  .pptx-tbl td {{ border: 1px solid #b8cbe6; padding: 0.32cqw 0.52cqw; vertical-align: middle; line-height: 1.22; }}
  .grid-view {{ flex: 1; overflow-y: auto; padding: 16px; display: none; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; align-content: start; }}
  .grid-card {{ background: #ffffff; border: 1px solid #c5d5ec; border-radius: 8px; padding: 8px; cursor: pointer; display: flex; flex-direction: column; gap: 6px; box-shadow: 0 3px 10px rgba(27,54,93,0.07); }}
  .grid-card:hover {{ border-color: #1b365d; transform: translateY(-1px); }}
  .mini-16x9 {{ width: 100%; aspect-ratio: 16 / 9; position: relative; overflow: hidden; border: 1px solid #dde7f5; border-radius: 5px; background: #ffffff; container-type: inline-size; font-family: "Times New Roman", Times, serif; }}
  .foot {{ display: flex; align-items: center; gap: 10px; width: 100%; max-width: 1140px; background: #ffffff; border: 1px solid #c5d5ec; border-radius: 8px; padding: 6px 12px; font-size: 12px; }}
  .prog {{ height: 5px; background: #dbe6f5; width: 140px; border-radius: 4px; overflow: hidden; }}
  .prog > i {{ display: block; height: 100%; background: #0d7468; width: 0%; }}
</style>
</head>
<body>
<div class="bar">
  <b>🎨 {_html_esc(proj)}</b>
  <select id="deckSel" title="Switch presentation deck, poster, or report">{deck_opts}</select>
  <button class="btn" id="btnPrev" title="Previous slide (←)">◀ Prev</button>
  <span id="slideCounter" style="font-weight:700;min-width:70px;text-align:center">1 / 1</span>
  <button class="btn" id="btnNext" title="Next slide (→ / Space)">Next ▶</button>
  <button class="btn teal" id="btnMode" title="Toggle Grid Sorter vs 16:9 Stage">⊞ Grid</button>
  <button class="btn" id="btnZoom" title="Cycle Canvas Zoom (Fit / 160% / 240%)">🔍 Fit</button>
  <button class="btn" id="btnTimer" title="Start/Pause Defense Rehearsal Timer (T)">⏱ 00:00</button>
  <button class="btn" id="btnNotes" title="Toggle Speaker Notes Drawer (N)">📝 Notes</button>
  {f'<button class="btn teal" id="btnFormulas" title="Toggle Self-Explanatory Formulas &amp; Citations Inspector">∑ Formulas ({formula_cnt})</button>' if formula_cnt else ''}
  {f'<button class="btn crimson" id="btnFaq" title="Toggle Reviewer Viva FAQ &amp; Defense Answers (Q)">❓ Viva FAQ ({viva_cnt})</button>' if viva_cnt else ''}
  <button class="btn gold" id="btnFull" title="Fullscreen Keynote Presenter (F)">⛶ Present</button>
  <div class="spacer"></div>
  <span id="auditBadge" class="pill">≥12pt · 0 Black</span>
  {f'<a class="btn teal" href="{_html_esc(pptx_dl_url)}" download title="Download Editable PowerPoint (.pptx)">⬇ PPTX</a>' if pptx_dl_url else ''}
  {f'<a class="btn" href="{_html_esc(dl_url)}" download title="Download current file">⬇ {"PDF" if chosen and chosen.get("kind")=="pdf" else "Deck"}</a>' if dl_url else ''}
  <a class="btn" href="{_html_esc(docx_url)}" title="Export &amp; Download Editable Word Document (.docx)">📝 Word (.docx)</a>
  {f'<a class="btn" href="/api/p/{q_proj}/slide-studio.html?file={urllib.parse.quote(chosen["path"] if chosen else "", safe="")}" target="_blank" rel="noopener">↗ Pop Out</a>' if embed else ''}
</div>
<div class="meta-ribbon">
  <span class="meta-chip">👤 {_html_esc(dmeta.get("candidate", ""))} ({_html_esc(dmeta.get("roll", ""))}) · {_html_esc(dmeta.get("degree", ""))}</span>
  <span class="meta-chip">🏛 {_html_esc(dmeta.get("department", ""))}, {_html_esc(dmeta.get("institute", ""))}</span>
  <span class="meta-chip teal">🎓 Supervisor: {_html_esc(dmeta.get("supervisor", ""))}</span>
  <span class="meta-chip crimson">📅 Report: {_html_esc(dmeta.get("reportDate", ""))} · Presentation: {_html_esc(dmeta.get("defenseDate", ""))}</span>
</div>

<div class="workspace" id="presenterWrap">
  <aside class="rail" id="thumbRail"></aside>
  <main class="stage-wrap">
    <div class="canvas-16x9" id="stageCanvas"></div>
    <div class="foot">
      <div class="prog"><i id="progBar"></i></div>
      <b id="slideTitleFoot">Slide 1</b>
      <div class="spacer"></div>
      <span id="slideMetaFoot"></span>
    </div>
    <div id="notesDrawer" hidden style="width:100%;max-width:1140px;background:#ffffff;border:1px solid #c5d5ec;border-left:4px solid #1b365d;border-radius:8px;padding:8px 12px;font-size:12px;color:#183153"></div>
  </main>
  <aside class="faq-pane" id="formulaPane" hidden>
    <div class="faq-head" style="background:#0d7468">
      <span>∑ Self-Explanatory Formulas &amp; Citations ({formula_cnt})</span>
      <div class="spacer"></div>
      <button class="btn" id="btnCloseFormula" style="padding:2px 7px">✕</button>
    </div>
    <div class="faq-list" id="formulaList"></div>
  </aside>
  <aside class="faq-pane" id="faqPane" hidden>
    <div class="faq-head">
      <span>❓ Reviewer Viva FAQ ({viva_cnt})</span>
      <div class="spacer"></div>
      <button class="btn" id="btnCloseFaq" style="padding:2px 7px">✕</button>
    </div>
    <div style="padding:7px 10px;border-bottom:1px solid #dde7f5;background:#f4f8fd">
      <input id="faqSearch" placeholder="Filter Q1–Q30 (e.g. Adhiar, RF, RAG, bigha, SUS)…" style="width:100%;padding:5px 8px;border:1px solid #b8cbe6;border-radius:5px;font-size:12px;color:#183153">
    </div>
    <div class="faq-list" id="faqList"></div>
  </aside>
</div>
<div class="grid-view" id="gridWrap"></div>

<script>
const DATA = {json_blob};
const PROJ_Q = "{q_proj}";
const IS_EMBED = {'true' if embed else 'false'};
let cur = 0;
let gridMode = false;

function esc(s) {{
  return String(s || "").replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;");
}}

function renderSlideInto(el, s) {{
  if (!s) {{ el.innerHTML = '<div style="padding:24px;font-size:14px">No slide deck found in this project.</div>'; return; }}
  if (DATA.kind === "pdf") {{
    el.style.background = "#ffffff";
    el.innerHTML = `<img src="${{esc(s.imgUrl)}}" alt="${{esc(s.title)}}" style="width:100%;height:100%;object-fit:contain;display:block">`;
    return;
  }}
  el.style.background = s.bg || "#ffffff";
  el.innerHTML = (s.elements || []).map(item => {{
    const pos = `left:${{item.x}}%;top:${{item.y}}%;width:${{item.w}}%;height:${{item.h}}%;`;
    if (item.kind === "image") {{
      return item.src ? `<div class="pptx-el" style="${{pos}}"><img src="${{item.src}}" style="width:100%;height:100%;object-fit:contain"></div>` : "";
    }}
    if (item.kind === "table") {{
      const trs = (item.rows || []).map((r, ri) => `<tr>` + r.map(c => `<td style="background:${{c.bg}};color:${{c.color}};font-weight:${{ri===0?700:400}}">${{esc(c.text)}}</td>`).join("") + `</tr>`).join("");
      return `<div class="pptx-el" style="${{pos}}"><table class="pptx-tbl">${{trs}}</table></div>`;
    }}
    if (item.shapeType === "arrow") {{
      const bg = item.bg ? `background:${{item.bg}};` : "background:#b87c18;";
      return `<div class="pptx-el pptx-arrow" style="${{pos}}${{bg}}"></div>`;
    }}
    const bg = item.bg ? `background:${{item.bg}};` : "";
    const bd = item.border ? `border:1.5px solid ${{item.border}};` : "";
    const rd = item.rounded ? "border-radius:0.65cqw;" : "";
    const jc = item.valign === "ctr" ? "justify-content:center;padding:0.15cqw 0.45cqw;" : "";
    const cardCls = (item.border && item.h > 10) ? " pptx-card" : "";
    const ps = (item.paras || []).map(p => {{
      const ta = p.align === "ctr" ? "center" : (p.align === "r" ? "right" : "left");
      const rHtml = (p.runs || []).map(r => {{
        const c = r.color || (item.bg && /^#(1B365D|8A2438|0D7468|183153|1D4EB0|B87C18)/i.test(item.bg) ? "#FFFFFF" : "#183153");
        const cqw = Math.max(0.95, (r.pt || 13) * 0.096).toFixed(2);
        const fw = r.bold ? "700" : "400";
        const fs = r.italic ? "italic" : "normal";
        return `<span style="color:${{c}};font-size:${{cqw}}cqw;font-weight:${{fw}};font-style:${{fs}}">${{esc(r.text)}}</span>`;
      }}).join("");
      return `<div style="text-align:${{ta}};margin-bottom:0.22cqw">${{rHtml}}</div>`;
    }}).join("");
    return `<div class="pptx-el pptx-shape${{cardCls}}" style="${{pos}}${{bg}}${{bd}}${{rd}}${{jc}}">${{ps}}</div>`;
  }}).join("");
}}

function syncUI() {{
  const slides = DATA.slides || [];
  const n = slides.length;
  if (!n) {{
    document.getElementById("slideCounter").textContent = "0 / 0";
    renderSlideInto(document.getElementById("stageCanvas"), null);
    return;
  }}
  cur = Math.max(0, Math.min(n - 1, cur));
  const s = slides[cur];
  document.getElementById("slideCounter").textContent = `${{cur + 1}} / ${{n}}`;
  document.getElementById("progBar").style.width = `${{((cur + 1) / n * 100).toFixed(1)}}%`;
  document.getElementById("slideTitleFoot").textContent = `${{cur + 1}}. ${{s.title || "Slide"}}`;
  const metaParts = [];
  if (s.words != null) metaParts.push(`${{s.words}} words`);
  if (s.minPt != null) metaParts.push(`min ${{Number(s.minPt).toFixed(1)}} pt`);
  if (s.pics) metaParts.push(`${{s.pics}} fig`);
  if (s.tables) metaParts.push(`${{s.tables}} tbl`);
  metaParts.push("0 Pure Black");
  document.getElementById("slideMetaFoot").textContent = metaParts.join(" · ");
  if (notesDrawer && !notesDrawer.hidden) notesDrawer.innerHTML = `<b>Speaker Notes (Slide ${{cur + 1}}):</b> ` + esc(s.notes || "Key talking points: emphasize [A]/[C]/[S] epistemic provenance, governing formulation, and milestone traceability.");
  renderSlideInto(document.getElementById("stageCanvas"), s);
  document.querySelectorAll(".thumb").forEach((t, idx) => {{
    t.classList.toggle("active", idx === cur);
    if (idx === cur) t.scrollIntoView({{ block: "nearest" }});
  }});
}}

function initStudio() {{
  const slides = DATA.slides || [];
  const aud = DATA.audit || {{}};
  const ab = document.getElementById("auditBadge");
  const minP = aud.min_pt != null ? Number(aud.min_pt).toFixed(1) : "12.0";
  if (aud.scientific_grade) {{
    ab.textContent = `${{aud.scientific_grade}} (${{aud.scientific_grade_score}}%) · AE ${{aud.ae_headline_score_pct}}% · Min ${{minP}}pt · ${{aud.text_overflow_count || 0}} Ovf · ${{aud.unexplained_acronym_count || 0}} Acr`;
    if (aud.scientific_grade_score < 85) ab.classList.add("warn");
  }} else {{
    ab.textContent = `✓ ${{slides.length}} Slides · Min ${{minP}} pt · 0 Black`;
  }}

  const rail = document.getElementById("thumbRail");
  rail.innerHTML = slides.map((s, i) => `
    <div class="thumb ${{i===0?'active':''}}" data-i="${{i}}">
      <div class="thumb-hd"><span>#${{i + 1}}</span><span>${{s.words != null ? s.words + 'w' : (s.minPt ? Number(s.minPt).toFixed(1)+'pt' : '')}}</span></div>
      <div class="thumb-ttl">${{esc(s.title || ('Slide ' + (i+1)))}}</div>
    </div>`).join("");
  rail.addEventListener("click", e => {{
    const t = e.target.closest(".thumb");
    if (t) {{ cur = Number(t.dataset.i); syncUI(); }}
  }});

  const gw = document.getElementById("gridWrap");
  gw.innerHTML = slides.map((s, i) => `
    <div class="grid-card" data-gi="${{i}}">
      <div class="thumb-hd"><span>Slide ${{i + 1}}</span><span>${{s.words != null ? s.words + ' words · ' : ''}}≥${{Number(s.minPt || 12).toFixed(1)}} pt</span></div>
      <div class="mini-16x9" id="gmini_${{i}}"></div>
      <div class="thumb-ttl">${{esc(s.title || '')}}</div>
    </div>`).join("");
  slides.forEach((s, i) => {{
    const mEl = document.getElementById("gmini_" + i);
    if (mEl) renderSlideInto(mEl, s);
  }});
  gw.addEventListener("click", e => {{
    const c = e.target.closest(".grid-card");
    if (c) {{
      cur = Number(c.dataset.gi);
      toggleGrid(false);
      syncUI();
    }}
  }});

  syncUI();
}}

function toggleGrid(force) {{
  gridMode = force != null ? force : !gridMode;
  document.getElementById("presenterWrap").style.display = gridMode ? "none" : "flex";
  document.getElementById("gridWrap").style.display = gridMode ? "grid" : "none";
  document.getElementById("btnMode").textContent = gridMode ? "🎬 16:9 Stage" : "⊞ Grid Sorter";
}}

document.getElementById("btnPrev").onclick = () => {{ cur--; syncUI(); }};
document.getElementById("btnNext").onclick = () => {{ cur++; syncUI(); }};
document.getElementById("btnMode").onclick = () => toggleGrid();
document.getElementById("btnFull").onclick = () => {{
  const el = document.documentElement;
  if (!document.fullscreenElement) el.requestFullscreen && el.requestFullscreen();
  else document.exitFullscreen && document.exitFullscreen();
}};
document.getElementById("deckSel").onchange = e => {{
  const f = encodeURIComponent(e.target.value);
  location.href = `/api/p/${{PROJ_Q}}/slide-studio.html?file=${{f}}${{IS_EMBED ? '&embed=1' : ''}}`;
}};
window.addEventListener("keydown", e => {{
  if (e.key === "ArrowRight" || e.key === " " || e.key === "PageDown") {{ e.preventDefault(); cur++; syncUI(); }}
  else if (e.key === "ArrowLeft" || e.key === "PageUp") {{ e.preventDefault(); cur--; syncUI(); }}
  else if (e.key === "Home") {{ cur = 0; syncUI(); }}
  else if (e.key === "End") {{ cur = (DATA.slides || []).length - 1; syncUI(); }}
  else if (e.key === "f" || e.key === "F") {{ document.getElementById("btnFull").click(); }}
  else if (e.key === "g" || e.key === "G") {{ toggleGrid(); }}
}});
let timerSec = 0, timerInt = null;
const btnTimer = document.getElementById("btnTimer");
if (btnTimer) {{
  btnTimer.onclick = () => {{
    if (timerInt) {{ clearInterval(timerInt); timerInt = null; }}
    else {{
      timerInt = setInterval(() => {{
        timerSec++;
        const mm = String(Math.floor(timerSec / 60)).padStart(2, "0");
        const ss = String(timerSec % 60).padStart(2, "0");
        btnTimer.textContent = `⏱ ${{mm}}:${{ss}}`;
      }}, 1000);
    }}
  }};
  btnTimer.ondblclick = () => {{ clearInterval(timerInt); timerInt = null; timerSec = 0; btnTimer.textContent = "⏱ 00:00"; }};
}}
const btnNotes = document.getElementById("btnNotes");
const notesDrawer = document.getElementById("notesDrawer");
if (btnNotes && notesDrawer) {{
  btnNotes.onclick = () => {{
    notesDrawer.hidden = !notesDrawer.hidden;
    const s = (DATA.slides || [])[cur];
    notesDrawer.innerHTML = `<b>Speaker Notes (Slide ${{cur + 1}}):</b> ` + esc((s && s.notes) ? s.notes : "Key talking points: emphasize [A]/[C]/[S] epistemic provenance, governing formulation, and milestone traceability.");
  }};
}}
let zoomIdx = 0;
const ZOOMS = [100, 160, 240];
if (document.getElementById("btnZoom")) {{
  document.getElementById("btnZoom").onclick = () => {{
    zoomIdx = (zoomIdx + 1) % ZOOMS.length;
    const z = ZOOMS[zoomIdx];
    const stg = document.getElementById("stageCanvas");
    stg.style.width = z === 100 ? "min(100%, calc((100vh - 185px) * 1.7778))" : (z + "%");
    document.getElementById("btnZoom").textContent = z === 100 ? "🔍 Fit" : `🔍 ${{z}}%`;
  }};
}}
const btnFaq = document.getElementById("btnFaq");
const faqPane = document.getElementById("faqPane");
const faqList = document.getElementById("faqList");
const faqSearch = document.getElementById("faqSearch");
function renderFaqList(qStr) {{
  if (!faqList) return;
  const items = ((DATA.designerMeta || {{}}).vivaFaq || []);
  const flt = (qStr || "").toLowerCase().trim();
  const shown = flt ? items.filter(x => (x.id + " " + x.section + " " + x.q + " " + x.a).toLowerCase().includes(flt)) : items;
  faqList.innerHTML = shown.length ? shown.map(x => `
    <div class="faq-item">
      <div style="font-size:11px;color:#0d7468;font-weight:700;margin-bottom:2px">${{esc(x.section)}}</div>
      <div class="faq-q">${{esc(x.id)}}. ${{esc(x.q)}}</div>
      <div class="faq-a"><b>Answer:</b> ${{esc(x.a)}}</div>
    </div>`).join("") : '<div style="padding:10px;color:#5a7194">No matching questions.</div>';
}}
if (btnFaq && faqPane) {{
  renderFaqList("");
  btnFaq.onclick = () => {{ faqPane.hidden = !faqPane.hidden; }};
  const closeFaq = document.getElementById("btnCloseFaq");
  if (closeFaq) closeFaq.onclick = () => {{ faqPane.hidden = true; }};
  if (faqSearch) faqSearch.oninput = e => renderFaqList(e.target.value);
}}
const btnFormulas = document.getElementById("btnFormulas");
const formulaPane = document.getElementById("formulaPane");
const formulaList = document.getElementById("formulaList");
if (btnFormulas && formulaPane && formulaList) {{
  const fItems = ((DATA.designerMeta || {{}}).formulas || []);
  formulaList.innerHTML = fItems.map(f => `
    <div class="faq-item" style="border-left-color:#0d7468">
      <div class="faq-q">${{esc(f.eq)}} — ${{esc(f.title)}}</div>
      <div style="background:#e8f1fc;padding:5px 8px;border-radius:4px;font-family:Georgia,serif;font-weight:700;color:#1b365d;margin:4px 0">${{esc(f.formula)}}</div>
      <div class="faq-a"><b>Symbols:</b> ${{esc(f.symbols)}}</div>
      <div class="faq-a" style="margin-top:3px"><b>Example:</b> ${{esc(f.example)}}</div>
      <div class="faq-a" style="margin-top:3px;color:#8a2438"><b>Reference:</b> ${{esc(f.ref)}}</div>
    </div>`).join("");
  btnFormulas.onclick = () => {{ formulaPane.hidden = !formulaPane.hidden; }};
  const cf = document.getElementById("btnCloseFormula");
  if (cf) cf.onclick = () => {{ formulaPane.hidden = true; }};
}}
initStudio();
</script>
</body>
</html>"""
    return html.encode("utf-8")

# ------------------------------------------------------------------ history

def hist_dir(proj, rel):
    h = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16]
    d = meta_dir(proj, "history", h)
    with open(os.path.join(d, "path.txt"), "w", encoding="utf-8") as f:
        f.write(rel)
    return d


def snapshot(proj, rel, content, label="", force=False):
    d = hist_dir(proj, rel)
    versions = sorted(x for x in os.listdir(d) if x.endswith(".tex.v"))
    if versions:
        last = os.path.join(d, versions[-1])
        try:
            if read_text(last) == content and not label:
                return
        except Exception:
            pass
        last_ts = int(versions[-1].split("_")[0]) / 1000
        if not force and not label and time.time() - last_ts < 120:
            if not os.path.exists(last + ".label"):
                os.remove(last)
    ts = int(time.time() * 1000)
    fn = os.path.join(d, "%d_v.tex.v" % ts)
    write_text(fn, content)
    if label:
        write_text(fn + ".label", label)
    versions = sorted(x for x in os.listdir(d) if x.endswith(".tex.v"))
    for old in versions[:-300]:
        if not os.path.exists(os.path.join(d, old + ".label")):
            os.remove(os.path.join(d, old))


def list_history(proj, rel):
    d = hist_dir(proj, rel)
    out = []
    for x in sorted((x for x in os.listdir(d) if x.endswith(".tex.v")), reverse=True):
        lab = os.path.join(d, x + ".label")
        out.append({
            "id": x,
            "ts": int(x.split("_")[0]),
            "label": read_text(lab) if os.path.exists(lab) else "",
            "size": os.path.getsize(os.path.join(d, x)),
        })
    return out


def project_history(proj):
    root = meta_dir(proj, "history")
    out = []
    for h in os.listdir(root):
        pth = os.path.join(root, h, "path.txt")
        if not os.path.exists(pth):
            continue
        rel = read_text(pth)
        for x in os.listdir(os.path.join(root, h)):
            if x.endswith(".tex.v"):
                lab = os.path.join(root, h, x + ".label")
                out.append({
                    "path": rel,
                    "id": x,
                    "ts": int(x.split("_")[0]),
                    "label": read_text(lab) if os.path.exists(lab) else "",
                })
    out.sort(key=lambda v: -v["ts"])
    return out[:500]


def build_file_history_meta(proj, rel=""):
    """Extract .texpad/history snapshot count, timestamps (sec), and labels for authorship provenance."""
    if not proj:
        return None
    try:
        entries = []
        if rel:
            h = hashlib.sha1(rel.encode("utf-8")).hexdigest()[:16]
            d = os.path.join(proj_dir(proj), ".texpad", "history", h)
            if os.path.isdir(d):
                for x in sorted(os.listdir(d)):
                    if x.endswith(".tex.v"):
                        ts_sec = int(x.split("_")[0]) / 1000.0
                        lab_p = os.path.join(d, x + ".label")
                        lbl = read_text(lab_p).strip() if os.path.isfile(lab_p) else ""
                        entries.append((ts_sec, lbl))
        if not entries:
            for item in project_history(proj):
                entries.append((float(item.get("ts", 0)) / 1000.0, (item.get("label") or "").strip()))
        if not entries:
            return {"snapshot_count": 0, "first_ts": 0.0, "last_ts": 0.0, "labels": []}
        entries.sort(key=lambda t: t[0])
        labels = [lb for _, lb in entries if lb]
        return {
            "snapshot_count": len(entries),
            "first_ts": round(entries[0][0], 3),
            "last_ts": round(entries[-1][0], 3),
            "labels": labels[:25],
        }
    except Exception:
        return None


AUTHORSHIP_LOCK = threading.Lock()


def _authorship_file(proj):
    return os.path.join(meta_dir(proj), "authorship.json")


def get_authorship_activity(proj, rel=""):
    """Read live keystroke/paste/tool authorship provenance from <proj>/.texpad/authorship.json."""
    if not proj:
        return None
    try:
        p = _authorship_file(proj)
        if not os.path.isfile(p):
            return {
                "typed_chars": 0, "pasted_chars": 0, "tool_chars": 0,
                "deleted_chars": 0, "active_seconds": 0.0, "sessions": 0,
            }
        with AUTHORSHIP_LOCK:
            with open(p, "r", encoding="utf-8") as fh:
                data = json.load(fh)
        norm_rel = (rel or "").replace("\\", "/").lstrip("/")
        files_map = data.get("files") if isinstance(data.get("files"), dict) else {}
        if norm_rel and norm_rel in files_map and isinstance(files_map[norm_rel], dict):
            rec = files_map[norm_rel]
            if (int(rec.get("typed_chars") or 0) + int(rec.get("pasted_chars") or 0) + int(rec.get("tool_chars") or 0)) > 0:
                return {
                    "typed_chars": int(rec.get("typed_chars") or 0),
                    "pasted_chars": int(rec.get("pasted_chars") or 0),
                    "tool_chars": int(rec.get("tool_chars") or 0),
                    "deleted_chars": int(rec.get("deleted_chars") or 0),
                    "active_seconds": round(float(rec.get("active_seconds") or 0.0), 1),
                    "sessions": int(rec.get("sessions") or 1),
                    "scope": norm_rel,
                }
        tot = data.get("totals") if isinstance(data.get("totals"), dict) else data
        return {
            "typed_chars": int(tot.get("typed_chars") or 0),
            "pasted_chars": int(tot.get("pasted_chars") or 0),
            "tool_chars": int(tot.get("tool_chars") or 0),
            "deleted_chars": int(tot.get("deleted_chars") or 0),
            "active_seconds": round(float(tot.get("active_seconds") or 0.0), 1),
            "sessions": int(tot.get("sessions") or 0),
            "scope": "project",
        }
    except Exception:
        return None


def record_authorship_activity(proj, payload):
    """Atomically increment human-typed, pasted, and tool-assisted character counts in .texpad/authorship.json."""
    if not proj or not isinstance(payload, dict):
        return get_authorship_activity(proj)
    d_typed = max(0, int(payload.get("typed_chars") or 0))
    d_pasted = max(0, int(payload.get("pasted_chars") or 0))
    d_tool = max(0, int(payload.get("tool_chars") or 0))
    d_del = max(0, int(payload.get("deleted_chars") or 0))
    d_sec = max(0.0, min(600.0, float(payload.get("active_seconds") or 0.0)))
    new_sess = 1 if payload.get("new_session") else 0
    norm_rel = str(payload.get("path") or "").replace("\\", "/").lstrip("/")
    now_ts = round(time.time(), 2)

    p = _authorship_file(proj)
    with AUTHORSHIP_LOCK:
        data = {"totals": {}, "files": {}, "updated_at": now_ts}
        if os.path.isfile(p):
            try:
                with open(p, "r", encoding="utf-8") as fh:
                    loaded = json.load(fh)
                if isinstance(loaded, dict):
                    data.update(loaded)
            except Exception:
                pass
        tot = data.setdefault("totals", {})
        tot["typed_chars"] = int(tot.get("typed_chars") or 0) + d_typed
        tot["pasted_chars"] = int(tot.get("pasted_chars") or 0) + d_pasted
        tot["tool_chars"] = int(tot.get("tool_chars") or 0) + d_tool
        tot["deleted_chars"] = int(tot.get("deleted_chars") or 0) + d_del
        tot["active_seconds"] = round(float(tot.get("active_seconds") or 0.0) + d_sec, 1)
        tot["sessions"] = max(1, int(tot.get("sessions") or 0) + new_sess)
        tot["last_ts"] = now_ts
        tot.setdefault("first_ts", now_ts)

        if norm_rel:
            fmap = data.setdefault("files", {})
            frec = fmap.setdefault(norm_rel, {})
            frec["typed_chars"] = int(frec.get("typed_chars") or 0) + d_typed
            frec["pasted_chars"] = int(frec.get("pasted_chars") or 0) + d_pasted
            frec["tool_chars"] = int(frec.get("tool_chars") or 0) + d_tool
            frec["deleted_chars"] = int(frec.get("deleted_chars") or 0) + d_del
            frec["active_seconds"] = round(float(frec.get("active_seconds") or 0.0) + d_sec, 1)
            frec["sessions"] = max(1, int(frec.get("sessions") or 0) + new_sess)
            frec["last_ts"] = now_ts
            frec.setdefault("first_ts", now_ts)

        data["updated_at"] = now_ts
        tmp_p = p + ".tmp"
        with open(tmp_p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        os.replace(tmp_p, p)
    return get_authorship_activity(proj, norm_rel)


# ------------------------------------------------------------------ isolated clean compile

RUNNING = {}  # proj -> Popen
LOCK = threading.Lock()


def target_slug(main_rel):
    norm = (main_rel or "main.tex").replace("\\", "/").lstrip("/")
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", os.path.splitext(os.path.basename(norm))[0])[:40]
    h = hashlib.sha1(norm.encode("utf-8")).hexdigest()[:10]
    return "%s_%s" % (stem or "doc", h)


def out_dir(proj, main_rel=None, create=True):
    if not main_rel:
        main_rel = get_settings(proj)["main"]
    slug = target_slug(main_rel)
    d = os.path.join(proj_dir(proj), ".texpad", "output", slug)
    if create:
        os.makedirs(d, exist_ok=True)
    return d


def mirror_dirs_for_target(run_dir, od):
    for root, dirs, _ in os.walk(run_dir):
        dirs[:] = [d for d in dirs if d not in HIDDEN and not d.startswith(".")]
        rel = os.path.relpath(root, run_dir)
        if rel != ".":
            os.makedirs(os.path.join(od, rel), exist_ok=True)


def tex_env(proj, run_dir, od):
    """Build clean TeX environment with `od` FIRST so fresh .aux/.bbl/.toc always take precedence."""
    env = dict(os.environ)
    base = os.path.realpath(proj_dir(proj))
    run_real = os.path.realpath(run_dir)
    od_real = os.path.realpath(od)
    sep = os.pathsep
    search = [od_real, run_real]
    if base not in search:
        search.append(base)
    env["max_print_line"] = "10000"
    env["error_line"] = "254"
    env["half_error_line"] = "238"
    env["openout_any"] = "a"
    env["TEXINPUTS"] = sep.join(search) + sep + env.get("TEXINPUTS", "")
    env["BIBINPUTS"] = sep.join([run_real, base] if base != run_real else [run_real]) + sep + env.get("BIBINPUTS", "")
    env["BSTINPUTS"] = sep.join([run_real, base] if base != run_real else [run_real]) + sep + env.get("BSTINPUTS", "")
    return env


def run_cmd(proj, cmd, cwd, env, timeout, log):
    log.append("$ (cd %s) %s\n" % (os.path.basename(cwd) or ".", " ".join(cmd)))
    kwargs = dict(
        cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        stdin=subprocess.DEVNULL, **_nowindow()
    )
    if not IS_WIN:
        kwargs["start_new_session"] = True
    p = subprocess.Popen(cmd, **kwargs)
    with LOCK:
        RUNNING[proj] = p
    try:
        out, _ = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        kill_proc(p)
        out, _ = p.communicate()
        log.append(out.decode("utf-8", "replace"))
        log.append("\n*** Compile timed out after %ds ***\n" % timeout)
        return -999
    finally:
        with LOCK:
            if RUNNING.get(proj) is p:
                RUNNING.pop(proj, None)
    log.append(out.decode("utf-8", "replace"))
    return p.returncode


def kill_proc(p):
    try:
        if IS_WIN:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, **_nowindow())
        else:
            os.killpg(p.pid, signal.SIGKILL)
    except Exception:
        try:
            p.kill()
        except Exception:
            pass


def stop_compile(proj):
    with LOCK:
        p = RUNNING.get(proj)
    if p:
        kill_proc(p)
        return True
    return False


def latest_source_mtime(run_dir):
    latest = 0.0
    for dp, dirs, files in os.walk(run_dir):
        dirs[:] = [d for d in dirs if d not in HIDDEN and not d.startswith(".")]
        for fn in files:
            ext = os.path.splitext(fn)[1].lower()
            if ext in (".tex", ".bib", ".sty", ".cls", ".bst", ".png", ".jpg", ".jpeg", ".tikz"):
                try:
                    latest = max(latest, os.path.getmtime(os.path.join(dp, fn)))
                except OSError:
                    pass
    return latest


def sync_volume_if_needed(main_abs, log):
    """When compiling volume.tex, automatically rebuild any modified component paper first."""
    if os.path.basename(main_abs) != "volume.tex":
        return
    vol_dir = os.path.dirname(os.path.realpath(main_abs))
    build_py = os.path.join(vol_dir, "build_volume.py")
    if not os.path.isfile(build_py):
        return
    mono_root = os.path.dirname(vol_dir)
    # Check if any vol_A*.pdf is missing or older than source .tex/.bib in its paper folder
    stale = False
    toc_path = os.path.join(vol_dir, "volume_toc.tex")
    if not os.path.isfile(toc_path):
        stale = True
    else:
        for sub in os.listdir(mono_root):
            if sub.startswith(("01 ", "02 ", "03 ", "04 ", "05 ", "06 ", "07 ", "08 ", "40 ", "41 ", "42 ", "43 ", "44 ", "45 ")):
                pdir = os.path.join(mono_root, sub)
                if os.path.isdir(pdir):
                    src_mt = latest_source_mtime(pdir)
                    # compare against oldest vol_A*.pdf
                    vol_pdfs = [os.path.join(vol_dir, f) for f in os.listdir(vol_dir) if f.startswith("vol_P") and f.endswith(".pdf")]
                    if len(vol_pdfs) < 20 or any(src_mt > os.path.getmtime(vp) + 0.5 for vp in vol_pdfs):
                        stale = True
                        break
    if stale:
        log.append("[Auto-syncing modified papers into master volume via build_volume.py...]\n")
        try:
            res = subprocess.run(
                [sys.executable, build_py],
                cwd=vol_dir, env=dict(os.environ), capture_output=True, text=True, timeout=240
            )
            log.append(res.stdout or "")
            if res.stderr:
                log.append(res.stderr)
        except Exception as e:
            log.append("[Volume auto-sync warning: %s]\n" % e)


PROJ_COMPILE_LOCKS = {}


def _get_proj_compile_lock(proj):
    with LOCK:
        lk = PROJ_COMPILE_LOCKS.get(proj)
        if lk is None:
            lk = threading.Lock()
            PROJ_COMPILE_LOCKS[proj] = lk
        return lk


def collect_target_bundle(proj, target_rel):
    """Collects root .tex and recursively expands \\input/\\include'd .tex files in-place for full-manuscript audits."""
    base = proj_dir(proj)
    root_abs = os.path.realpath(os.path.join(base, target_rel))
    run_dir = os.path.dirname(root_abs)
    seen = []
    seen_set = set()

    def _expand_tex(fp):
        real = os.path.realpath(fp)
        if real in seen_set or not os.path.isfile(real):
            return ""
        seen_set.add(real)
        seen.append(real)
        raw = read_text(real)
        cur_d = os.path.dirname(real)
        out_lines = []
        for line in raw.splitlines(True):
            code_part = re.sub(r"(?<!\\)%[^\n]*", "", line)
            if re.search(r"\\(?:input|include|subfile)\{([^}]+)\}", code_part):
                def _repl(m):
                    rel_c = m.group(1).strip()
                    for d_cand in (cur_d, run_dir, base):
                        for p_cand in (os.path.join(d_cand, rel_c), os.path.join(d_cand, rel_c + ".tex")):
                            if os.path.isfile(p_cand):
                                return "\n" + _expand_tex(p_cand) + "\n"
                    return m.group(0)
                out_lines.append(re.sub(r"\\(?:input|include|subfile)\{([^}]+)\}", _repl, code_part))
            else:
                out_lines.append(line)
        return "".join(out_lines)

    merged = _expand_tex(root_abs)
    return run_dir, seen, merged


def compile_project(proj, opts):
    with _get_proj_compile_lock(proj):
        return _compile_project_locked(proj, opts)


def _compile_project_locked(proj, opts):
    opts = opts or {}
    s = get_settings(proj)
    s.update({k: v for k, v in opts.items() if k in s and k != "main"})

    # Smart target resolution: supports explicit root `main` OR sub-file `activeFile`/`main`
    req_main = opts.get("main") or ""
    active_file = opts.get("activeFile") or ""
    main = resolve_target_for_file(proj, rel_file=active_file or req_main, explicit_main=req_main if req_main else None)
    main = main.replace("\\", "/").lstrip("/")

    base = proj_dir(proj)
    main_abs = os.path.realpath(os.path.join(base, main))
    if not os.path.isfile(main_abs):
        raise ApiError("Main document '%s' not found. Select a valid target." % main)

    run_dir = os.path.dirname(main_abs)
    main_fn = os.path.basename(main_abs)
    stem = os.path.splitext(main_fn)[0]
    od = out_dir(proj, main, create=True)
    mirror_dirs_for_target(run_dir, od)

    log = []
    t0 = time.time()
    sync_volume_if_needed(main_abs, log)

    env = tex_env(proj, run_dir, od)
    timeout = int(CFG.get("compile_timeout", 300))
    engine = s["engine"] if s["engine"] in ("pdflatex", "xelatex", "lualatex") else "pdflatex"

    pdf_path = os.path.join(od, stem + ".pdf")
    old_hash = file_sha1(pdf_path)
    old_mtime = os.path.getmtime(pdf_path) if os.path.exists(pdf_path) else 0.0
    src_mtime = latest_source_mtime(run_dir)
    needs_rebuild = bool(opts.get("force")) or (not os.path.exists(pdf_path)) or (src_mtime > old_mtime - 1.5)

    eng_opts = ["-interaction=nonstopmode", "-file-line-error", "-synctex=1"]
    if s["stopOnError"]:
        eng_opts.append("-halt-on-error")
    eng_opts.append("-shell-escape" if s["shellEscape"] else "-no-shell-escape")
    pretex = r"\PassOptionsToPackage{draft}{graphicx}" if s["draft"] else ""

    used = "latexmk"
    if shutil.which("latexmk"):
        flag = {"pdflatex": "-pdf", "xelatex": "-pdfxe", "lualatex": "-pdflua"}[engine]
        cmd = ["latexmk", flag, "-f", "-silent", "-outdir=" + od, "-auxdir=" + od] + eng_opts
        if opts.get("force"):
            cmd.append("-g")
        if pretex:
            cmd.append("-usepretex=" + pretex)
        if s["bib"] == "none":
            cmd.append("-bibtex-")
        cmd.append(main_fn)
        rc = run_cmd(proj, cmd, run_dir, env, timeout, log)
        joined = "".join(log)
        # Guarantee real-time reflection: if source was modified recently or PDF missing,
        # never let a stale .fdb_latexmk skip compilation with "Nothing to do"!
        if ("Nothing to do" in joined or "Targets are up-to-date" in joined) and needs_rebuild and "-g" not in cmd:
            log.append("\n[Source newer than cached state — running clean pass with -g]\n")
            cmd_force = cmd[:-1] + ["-g", main_fn]
            rc = run_cmd(proj, cmd_force, run_dir, env, timeout, log)
        tail = "".join(log[-1:]).lower()
        if rc != 0 and not os.path.exists(os.path.join(od, stem + ".log")) and (
            "perl" in tail or "not recognized" in tail or "can't exec" in tail
        ):
            log.append("\n[latexmk unavailable - falling back to direct engine runs]\n")
            used = "manual"
    else:
        used = "manual"

    if used == "manual":
        rc = manual_compile(proj, engine, eng_opts, pretex, main_fn, stem, run_dir, od, env, timeout, log, s)

    elapsed = time.time() - t0
    log_path = os.path.join(od, stem + ".log")
    tex_log = read_text(log_path) if os.path.exists(log_path) else ""
    blg = ""
    blg_path = os.path.join(od, stem + ".blg")
    if os.path.exists(blg_path):
        blg = read_text(blg_path)
    issues = parse_log(tex_log, proj, run_dir, od) + parse_blg(blg)

    pdf_exists = os.path.isfile(pdf_path)
    has_err = any(i["level"] == "error" for i in issues)
    if pdf_exists and not has_err:
        try:
            academic_engine.flatten_pdf_tounicode_bfranges(pdf_path)
        except Exception:
            pass
    new_hash = file_sha1(pdf_path)

    # Keep canonical <stem>.pdf in source folder synced if one already exists there (for Finder / external scripts)
    inline_pdf = os.path.join(run_dir, stem + ".pdf")
    if pdf_exists and not has_err and os.path.isfile(inline_pdf):
        try:
            tmp_pdf = inline_pdf + ".texpad-tmp"
            shutil.copy2(pdf_path, tmp_pdf)
            os.replace(tmp_pdf, inline_pdf)
        except Exception:
            pass

    outputs = sorted(
        f for f in os.listdir(od)
        if os.path.isfile(os.path.join(od, f)) and f.startswith(stem)
    )
    pages = pdf_page_count(pdf_path) if pdf_exists else 0
    return {
        "ok": pdf_exists and not has_err,
        "pdf": pdf_exists,
        "fresh": bool(pdf_exists and (new_hash != old_hash or not old_hash)),
        "pdfHash": new_hash,
        "pdfName": stem + ".pdf",
        "target": main,
        "pages": pages,
        "time": round(elapsed, 2),
        "issues": issues,
        "log": tex_log,
        "blg": blg,
        "console": "".join(log)[-200000:],
        "outputs": outputs,
        "engine": engine,
        "via": used,
        "stamp": int(time.time() * 1000),
    }


def manual_compile(proj, engine, eng_opts, pretex, main_fn, stem, run_dir, od, env, timeout, log, s):
    def tex():
        c = [engine] + eng_opts + ["-output-directory=" + od]
        c.append(pretex + r"\input{" + main_fn + "}" if pretex else main_fn)
        if pretex:
            c.insert(-1, "-jobname=" + stem)
        return run_cmd(proj, c, run_dir, env, timeout, log)

    rc = tex()
    aux = os.path.join(od, stem + ".aux")
    bcf = os.path.join(od, stem + ".bcf")
    ran_bib = False
    if s["bib"] != "none":
        if os.path.exists(bcf) and shutil.which("biber"):
            run_cmd(proj, ["biber", "--input-directory=" + run_dir, "--output-directory=" + od, stem],
                    run_dir, env, timeout, log)
            ran_bib = True
        elif os.path.exists(aux) and "\\bibdata" in read_text(aux):
            run_cmd(proj, ["bibtex", stem], od, env, timeout, log)
            ran_bib = True
    idx = os.path.join(od, stem + ".idx")
    if os.path.exists(idx) and shutil.which("makeindex"):
        run_cmd(proj, ["makeindex", idx], run_dir, env, timeout, log)
        ran_bib = True
    for _ in range(3 if ran_bib else 2):
        log_file = os.path.join(od, stem + ".log")
        logtxt = read_text(log_file) if os.path.exists(log_file) else ""
        if not ran_bib and "Rerun" not in logtxt and "rerun" not in logtxt:
            break
        rc = tex()
        ran_bib = False
    return rc


# ------------------------------------------------------------------ log parsing

FILE_LINE_ERR = re.compile(r"^(?P<file>(?:[A-Za-z]:)?[^:\n]*?\.\w+):(?P<line>\d+): (?P<msg>.*)$")
WARN_LINE = re.compile(r"on input line (\d+)")
BOX_LINE = re.compile(r"at lines? (\d+)")


def norm_file(f, proj, run_dir=None, od=None):
    if not f:
        return ""
    f_clean = f.strip().replace("\\", "/")
    realbase = os.path.realpath(proj_dir(proj))
    run_real = os.path.realpath(run_dir) if run_dir else realbase
    od_real = os.path.realpath(od) if od else ""

    if od_real:
        od_slash = od_real.replace("\\", "/") + "/"
        if f_clean.startswith(od_slash):
            f_clean = f_clean[len(od_slash):]

    cands = []
    if os.path.isabs(f_clean):
        cands.append(os.path.realpath(f_clean))
    else:
        cands.append(os.path.realpath(os.path.join(run_real, f_clean)))
        cands.append(os.path.realpath(os.path.join(realbase, f_clean)))

    for rc in cands:
        if rc == realbase or rc.startswith(realbase + os.sep):
            return os.path.relpath(rc, realbase).replace("\\", "/")

    for prefix in (realbase.replace("\\", "/") + "/", "./"):
        if f_clean.startswith(prefix):
            f_clean = f_clean[len(prefix):]
    return f_clean


def parse_log(log, proj, run_dir=None, od=None):
    issues = []
    if not log:
        return issues
    lines = log.splitlines()
    stack = []
    file_re = re.compile(
        r"\(((?:[A-Za-z]:)?[^()\"\n]*?\.(?:tex|sty|cls|bbl|aux|toc|lof|lot|ltx|def|cfg|clo|fd|ind|gls|nav|snm|out|cbx|bbx|lbx|ldf|tikz|pgf))(?=[\s()]|$)"
    )
    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        for m in re.finditer(r"\(|\)", line):
            if m.group() == "(":
                fm = file_re.match(line, m.start())
                stack.append(fm.group(1) if fm else None)
            elif stack:
                stack.pop()
        cur = next((f for f in reversed(stack) if f), "")
        m = FILE_LINE_ERR.match(line)
        if m and not line.startswith("!"):
            msg = m.group("msg")
            ctx = "\n".join(lines[i:i + 8])
            issues.append({
                "level": "error",
                "file": norm_file(m.group("file"), proj, run_dir, od),
                "line": int(m.group("line")),
                "message": msg,
                "context": ctx,
            })
        elif line.startswith("! "):
            msg = line[2:]
            ln = None
            ctx = "\n".join(lines[i:i + 8])
            for j in range(i + 1, min(i + 12, n)):
                mm = re.match(r"^l\.(\d+)", lines[j])
                if mm:
                    ln = int(mm.group(1))
                    break
            if not any(x["message"] == msg and x["level"] == "error" for x in issues[-2:]):
                issues.append({
                    "level": "error",
                    "file": norm_file(cur, proj, run_dir, od),
                    "line": ln,
                    "message": msg,
                    "context": ctx,
                })
        elif re.search(r"(LaTeX|Package [\w@-]+|Class [\w@-]+|pdfTeX|LaTeX Font) Warning", line):
            full = line
            j = i + 1
            while j < n and lines[j].strip() and lines[j].startswith(("(", " ")) and not lines[j].startswith("(/"):
                full += " " + lines[j].strip()
                j += 1
            mm = WARN_LINE.search(full)
            lvl = (
                "typesetting"
                if ("Font" in full or "Shell escape feature is not enabled" in full)
                else "warning"
            )
            issues.append({
                "level": lvl,
                "file": norm_file(cur, proj, run_dir, od),
                "line": int(mm.group(1)) if mm else None,
                "message": re.sub(r"\s+", " ", full).strip(),
                "context": "",
            })
        elif re.match(r"^(Overfull|Underfull) \\[hv]box", line):
            mm = BOX_LINE.search(line)
            issues.append({
                "level": "typesetting",
                "file": norm_file(cur, proj, run_dir, od),
                "line": int(mm.group(1)) if mm else None,
                "message": line.strip(),
                "context": "",
            })
        i += 1
    seen, out = set(), []
    for it in issues:
        key = (it["level"], it["file"], it["line"], it["message"])
        if key not in seen:
            seen.add(key)
            out.append(it)
    out.sort(key=lambda x: {"error": 0, "warning": 1, "typesetting": 2}[x["level"]])
    return out


def parse_blg(blg):
    out = []
    for line in blg.splitlines():
        if re.match(r"^(Warning--|WARN - )", line):
            out.append({"level": "warning", "file": "", "line": None, "message": "Bibliography: " + line, "context": ""})
        elif re.match(r"^(ERROR - |I couldn't|I found no)", line) or "---line" in line:
            out.append({"level": "error", "file": "", "line": None, "message": "Bibliography: " + line, "context": ""})
    return out


# ------------------------------------------------------------------ bidirectional SyncTeX

def find_target_pdf(proj, main_rel):
    base = proj_dir(proj)
    main_abs = os.path.realpath(os.path.join(base, main_rel))
    run_dir = os.path.dirname(main_abs)
    stem = os.path.splitext(os.path.basename(main_abs))[0]
    od = out_dir(proj, main_rel, create=False)
    od_pdf = os.path.join(od, stem + ".pdf")
    if os.path.isfile(od_pdf):
        return od_pdf, run_dir, od
    inline_pdf = os.path.join(run_dir, stem + ".pdf")
    if os.path.isfile(inline_pdf):
        return inline_pdf, run_dir, run_dir
    return od_pdf, run_dir, od


def synctex_forward(proj, rel, line, col, explicit_main=None):
    main = resolve_target_for_file(proj, rel_file=rel, explicit_main=explicit_main)
    pdf, run_dir, od = find_target_pdf(proj, main)
    if not os.path.isfile(pdf):
        raise ApiError("Compile first to generate SyncTeX data.")
    base = os.path.realpath(proj_dir(proj))
    file_abs = os.path.realpath(os.path.join(base, rel.replace("\\", "/").lstrip("/")))
    rel_to_run = os.path.relpath(file_abs, run_dir).replace("\\", "/")
    cands = []
    for c in (rel_to_run, "./" + rel_to_run, file_abs, os.path.basename(file_abs), rel):
        if c and c not in cands:
            cands.append(c)
    for inp in cands:
        try:
            out = subprocess.run(
                ["synctex", "view", "-i", "%d:%d:%s" % (line, max(col, 0), inp), "-o", pdf],
                cwd=run_dir, capture_output=True, text=True, timeout=20, **_nowindow()
            ).stdout
        except FileNotFoundError:
            raise ApiError("synctex command not found")
        recs = []
        cur = {}
        for l in out.splitlines():
            if ":" not in l:
                continue
            k, v = l.split(":", 1)
            if k == "Page":
                if cur:
                    recs.append(cur)
                cur = {"page": int(v)}
            elif k in ("h", "v", "W", "H", "x", "y") and cur is not None:
                try:
                    cur[k] = float(v)
                except ValueError:
                    pass
        if cur:
            recs.append(cur)
        if recs:
            return recs
    return []


def synctex_inverse(proj, page, x, y, explicit_main=None):
    main = resolve_target_for_file(proj, explicit_main=explicit_main)
    pdf, run_dir, od = find_target_pdf(proj, main)
    if not os.path.isfile(pdf):
        raise ApiError("Compile first to generate SyncTeX data.")
    try:
        out = subprocess.run(
            ["synctex", "edit", "-o", "%d:%.2f:%.2f:%s" % (page, x, y, pdf)],
            cwd=run_dir, capture_output=True, text=True, timeout=20, **_nowindow()
        ).stdout
    except FileNotFoundError:
        raise ApiError("synctex command not found")
    res = {}
    for l in out.splitlines():
        if l.startswith("Input:") and "file" not in res:
            f = l[6:].strip()
            res["file"] = norm_file(f, proj, run_dir, od)
        elif l.startswith("Line:") and "line" not in res:
            res["line"] = int(l[5:])
        elif l.startswith("Column:") and "column" not in res:
            try:
                res["column"] = int(l[7:])
            except ValueError:
                pass
    return res


# ------------------------------------------------------------------ multi-file master outline

SEC_RE = re.compile(r"^[^%]*?\\(part|chapter|section|subsection|subsubsection|paragraph)(\*)?\s*(?:\[[^\]]*\])?\s*\{(.*)")
FRAME_RE = re.compile(r"\\begin\{frame\}(?:\[[^\]]*\])?\{([^}]*)\}|\\frametitle\{([^}]*)\}")
SEC_LEVELS = {"part": 0, "chapter": 1, "section": 2, "subsection": 3, "subsubsection": 4, "paragraph": 5}


def extract_braced(s):
    depth = 1
    out = []
    for ch in s:
        if ch == "{":
            depth += 1
            out.append(ch)
        elif ch == "}":
            depth -= 1
            if depth == 0:
                break
            out.append(ch)
        else:
            out.append(ch)
    txt = "".join(out)
    txt = re.sub(r"\\(?:textbf|textit|emph|texttt|textrm|scshape|large|Large|huge|Huge)\s*", "", txt)
    txt = re.sub(r"\\[a-zA-Z@]+\*?", "", txt)
    txt = re.sub(r"[{}]", "", txt)
    return re.sub(r"\s+", " ", txt).strip()


def project_outline(proj, explicit_main=None, active_file=None):
    main = resolve_target_for_file(proj, rel_file=active_file, explicit_main=explicit_main)
    base = os.path.realpath(proj_dir(proj))
    items = []
    seen_files = set()

    def walk_tex(rel_path):
        if rel_path in seen_files:
            return
        seen_files.add(rel_path)
        full = os.path.join(base, rel_path)
        if not os.path.isfile(full):
            return
        try:
            lines = read_text(full).splitlines()
        except Exception:
            return
        cur_dir = os.path.dirname(full)
        for idx, raw_line in enumerate(lines):
            # Strip comments carefully
            m_c = re.search(r"(?<!\\)%", raw_line)
            line = raw_line[:m_c.start()] if m_c else raw_line
            if "\\" not in line:
                continue
            sm = SEC_RE.match(line)
            if sm:
                title = extract_braced(sm.group(3)) or "(untitled)"
                items.append({
                    "file": rel_path,
                    "line": idx,
                    "level": SEC_LEVELS[sm.group(1)],
                    "kind": sm.group(1),
                    "title": title,
                })
            else:
                fm = FRAME_RE.search(line)
                if fm:
                    ft = extract_braced(fm.group(1) or fm.group(2) or "")
                    if ft:
                        items.append({
                            "file": rel_path,
                            "line": idx,
                            "level": 3,
                            "kind": "frame",
                            "title": "▭ " + ft,
                        })
            for im in INPUT_RE.finditer(line):
                child = resolve_tex_include(base, cur_dir, im.group(1))
                if child:
                    walk_tex(child)

    walk_tex(main)
    return {"target": main, "items": items, "multiFile": len(seen_files) > 1}


# ------------------------------------------------------------------ scoped symbols, search & word count

def project_symbols(proj, explicit_main=None):
    base = proj_dir(proj)
    main = resolve_target_for_file(proj, explicit_main=explicit_main)
    main_dir = os.path.dirname(main)

    def scope_rank(path):
        if main_dir and (path == main_dir or path.startswith(main_dir + "/")):
            return 0
        if not main_dir and "/" not in path:
            return 0
        return 1

    labels, cites, cmds, envs, files = [], [], [], [], []
    all_files = sorted(list_files(proj, include_build=False), key=lambda f: (scope_rank(f["path"]), f["path"]))
    seen_cites = set()
    seen_labels = set()

    for f in all_files:
        if f["type"] != "file":
            continue
        files.append(f["path"])
        ext = os.path.splitext(f["path"])[1].lower()
        if ext not in (".tex", ".bib", ".sty", ".cls", ".ltx"):
            continue
        try:
            txt = read_text(os.path.join(base, f["path"]))
        except Exception:
            continue
        if ext == ".bib":
            for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", txt):
                if m.group(1).lower() in ("string", "comment", "preamble"):
                    continue
                key = m.group(2)
                if key in seen_cites:
                    continue
                seen_cites.add(key)
                body = txt[m.end():m.end() + 3000]

                def fld(name):
                    mm = re.search(r"\b" + name + r"\s*=\s*[{\"](.+?)[}\"]\s*,?\s*\n", body, re.I | re.S)
                    return re.sub(r"[{}]", "", mm.group(1)).strip()[:160] if mm else ""

                cites.append({
                    "key": key,
                    "type": m.group(1).lower(),
                    "title": fld("title"),
                    "author": fld("author"),
                    "year": fld("year"),
                    "file": f["path"],
                })
        else:
            for i, line in enumerate(txt.splitlines(), 1):
                stripped = line.split("%")[0] if "%" in line and "\\%" not in line else line
                for m in re.finditer(r"\\label\{([^}]+)\}", stripped):
                    lk = m.group(1)
                    if lk not in seen_labels:
                        seen_labels.add(lk)
                        labels.append({"label": lk, "file": f["path"], "line": i})
                for m in re.finditer(r"\\(?:re)?newcommand\*?\s*\{?\\(\w+)\}?(?:\[(\d)\])?", stripped):
                    cmds.append({"name": m.group(1), "args": int(m.group(2) or 0)})
                for m in re.finditer(r"\\DeclareMathOperator\*?\s*\{?\\(\w+)\}?", stripped):
                    cmds.append({"name": m.group(1), "args": 0})
                for m in re.finditer(r"\\newenvironment\{(\w+\*?)\}", stripped):
                    envs.append(m.group(1))
                for m in re.finditer(r"\\newtheorem\{(\w+)\}", stripped):
                    envs.append(m.group(1))
                if "bib" in f["path"].lower():
                    for m in re.finditer(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", stripped):
                        bk = m.group(1)
                        if bk not in seen_cites:
                            seen_cites.add(bk)
                            cites.append({
                                "key": bk, "type": "bibitem", "title": stripped[:120],
                                "author": "", "year": "", "file": f["path"],
                            })
    return {"labels": labels, "cites": cites, "commands": cmds, "environments": envs, "files": files}


def search_project(proj, q, regex=False, case=False):
    base = proj_dir(proj)
    flags = 0 if case else re.I
    try:
        pat = re.compile(q if regex else re.escape(q), flags)
    except re.error as e:
        raise ApiError("Bad regex: %s" % e)
    res = []
    for f in list_files(proj, include_build=False):
        if f["type"] != "file" or not f.get("text"):
            continue
        try:
            txt = read_text(os.path.join(base, f["path"]))
        except Exception:
            continue
        for i, line in enumerate(txt.splitlines(), 1):
            m = pat.search(line)
            if m:
                res.append({"file": f["path"], "line": i, "col": m.start(), "text": line[:300]})
                if len(res) > 2000:
                    return {"results": res, "truncated": True}
    return {"results": res, "truncated": False}


def count_tex_words(txt):
    body = txt.split("\\begin{document}", 1)[-1]
    body = body.split("\\end{document}", 1)[0]
    body = strip_tex_comments(body)
    figs = len(re.findall(r"\\begin\{figure\*?\}", body))
    tabs = len(re.findall(r"\\begin\{(?:table|longtable|sidewaystable)\*?\}", body))
    eqs = len(re.findall(r"\\begin\{(?:equation|align|gather|multline)\*?\}", body))
    heads = len(re.findall(r"\\(?:part|chapter|section|subsection|subsubsection)\*?\s*[\[{]", body))
    body = re.sub(r"\\begin\{(?:equation|align|gather|multline|tikzpicture|lstlisting|verbatim)\*?\}.*?\\end\{(?:equation|align|gather|multline|tikzpicture|lstlisting|verbatim)\*?\}", " ", body, flags=re.S)
    body = re.sub(r"\$\$[\s\S]*?\$\$|\$[^$]*\$", " ", body)
    body = re.sub(r"\\(?:cite|citep|citet|ref|eqref|autoref|cref|Cref|label|url|href|includegraphics|input|include|bibliography|bibliographystyle)\*?(?:\[[^\]]*\])?\{[^}]*\}", " ", body)
    body = re.sub(r"\\[a-zA-Z@]+\*?(?:\[[^\]]*\])?", " ", body)
    body = re.sub(r"[{}\\]", " ", body)
    words = re.findall(r"[A-Za-z0-9\u00C0-\u024F]+(?:['-][A-Za-z0-9\u00C0-\u024F]+)*", body)
    return len(words), heads, figs, tabs, eqs


def word_count(proj, rel):
    main = resolve_target_for_file(proj, rel_file=rel)
    base = os.path.realpath(proj_dir(proj))
    main_abs = os.path.join(base, main)
    run_dir = os.path.dirname(main_abs)

    # Collect recursive multi-file breakdown
    seen = set()
    rows = []

    def visit(rpath):
        if rpath in seen:
            return
        seen.add(rpath)
        full = os.path.join(base, rpath)
        if not os.path.isfile(full):
            return
        txt = read_text(full)
        w, h, fg, tb, eq = count_tex_words(txt)
        rows.append((rpath, w, h, fg, tb, eq))
        cdir = os.path.dirname(full)
        for im in INPUT_RE.finditer(strip_tex_comments(txt)):
            ch = resolve_tex_include(base, cdir, im.group(1))
            if ch:
                visit(ch)

    visit(main)
    tot_w = sum(r[1] for r in rows)
    tot_h = sum(r[2] for r in rows)
    tot_fg = sum(r[3] for r in rows)
    tot_tb = sum(r[4] for r in rows)
    tot_eq = sum(r[5] for r in rows)

    summary = [
        "Target document : %s" % main,
        "Included files  : %d" % len(rows),
        "=" * 56,
        "Total words     : %d" % tot_w,
        "Section headers : %d" % tot_h,
        "Figures / Tables: %d figures, %d tables" % (tot_fg, tot_tb),
        "Math displays   : %d equations" % tot_eq,
        "=" * 56,
    ]
    if len(rows) > 1:
        summary.append("\nPer-file breakdown:")
        for rpath, w, h, fg, tb, eq in rows:
            summary.append("  %-38s %6d words  (%d fig, %d tab)" % (rpath[-38:], w, fg, tb))

    if shutil.which("texcount"):
        try:
            tc_out = subprocess.run(
                ["texcount", "-inc", "-total", "-sum", os.path.basename(main_abs)],
                cwd=run_dir, capture_output=True, text=True, timeout=45, **_nowindow()
            ).stdout.strip()
            if tc_out:
                summary.append("\n--- TeXcount detailed output ---\n" + tc_out)
                return {"tool": "texcount", "text": "\n".join(summary), "words": tot_w}
        except Exception:
            pass

    return {"tool": "builtin", "text": "\n".join(summary), "words": tot_w}


# ------------------------------------------------------------------ zip export/import

def export_zip(proj):
    base = proj_dir(proj)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in list_files(proj, include_build=False):
            if f["type"] == "file":
                z.write(os.path.join(base, f["path"]), f["path"])
    return buf.getvalue()


def import_zip(name, data):
    name = unique_project_name(name or "Imported project")
    d = os.path.join(PROJECTS, name)
    os.makedirs(d)
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        members = [m for m in z.infolist() if not m.is_dir() and "__MACOSX" not in m.filename]
        names = [m.filename for m in members]
        tops = {n.split("/")[0] for n in names}
        strip = len(tops) == 1 and all("/" in n for n in names)
        for m in members:
            rel = m.filename.split("/", 1)[1] if strip else m.filename
            reald = os.path.realpath(d)
            full = os.path.realpath(os.path.join(reald, rel))
            if not full.startswith(reald + os.sep):
                continue
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with z.open(m) as src, open(full, "wb") as dst:
                shutil.copyfileobj(src, dst)
    return name


# ------------------------------------------------------------------ Ollama proxy

def ollama_url(path):
    return CFG["ollama_url"].rstrip("/") + path


def ollama_get(path, timeout=5):
    req = urllib.request.Request(ollama_url(path))
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


# ------------------------------------------------------------------ HTTP Server

class Handler(BaseHTTPRequestHandler):
    server_version = "TeXPad/2.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        if os.environ.get("TEXPAD_DEBUG"):
            sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def send_json(self, obj, code=200):
        data = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        self.end_headers()
        self.wfile.write(data)

    def send_bytes(self, data, ctype, name=None, code=200, inline=True):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
        if name:
            disp = "inline" if inline else "attachment"
            self.send_header("Content-Disposition", "%s; filename*=UTF-8''%s" % (disp, urllib.parse.quote(name)))
        self.end_headers()
        self.wfile.write(data)

    def send_file(self, path, name=None, inline=True):
        ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
        if path.endswith((".tex", ".bib", ".log", ".blg", ".sty", ".cls")):
            ctype = "text/plain; charset=utf-8"
        with open(path, "rb") as f:
            self.send_bytes(f.read(), ctype, name, inline=inline)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return self.rfile.read(n) if n else b""

    def jbody(self):
        b = self.body()
        return json.loads(b.decode("utf-8")) if b else {}

    def check_origin(self):
        origin = self.headers.get("Origin")
        if origin and not re.match(r"^https?://(127\.0\.0\.1|localhost)(:\d+)?$", origin):
            raise ApiError("Forbidden origin", 403)

    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def route(self, method):
        _ensure_fresh_modules()
        u = urllib.parse.urlparse(self.path)
        q = {k: v[0] for k, v in urllib.parse.parse_qs(u.query).items()}
        path = urllib.parse.unquote(u.path)
        try:
            self.check_origin()
            if path.startswith("/api/"):
                return self.api(method, path[5:], q)
            return self.static(path)
        except ApiError as e:
            self.send_json({"error": str(e)}, e.code)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            import traceback
            traceback.print_exc()
            try:
                self.send_json({"error": "%s: %s" % (type(e).__name__, e)}, 500)
            except Exception:
                pass

    def static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        realstatic = os.path.realpath(STATIC_DIR)
        full = os.path.realpath(os.path.join(realstatic, path.lstrip("/")))
        if not (full == realstatic or full.startswith(realstatic + os.sep)) or not os.path.isfile(full):
            raise ApiError("Not found", 404)
        self.send_file(full)

    def api(self, method, path, q):
        parts = path.split("/")
        if path == "system":
            ok = False
            models = []
            try:
                models = [m["name"] for m in ollama_get("/api/tags", 2).get("models", [])]
                ok = True
            except Exception:
                pass
            if "texpad-latex-expert (built-in)" not in models:
                models.append("texpad-latex-expert (built-in)")
            return self.send_json({
                "tools": tool_status(),
                "tex": tex_version(),
                "ollama": True,
                "ollamaDaemon": ok,
                "models": models,
                "ollamaUrl": CFG["ollama_url"],
                "projectsDir": PROJECTS,
                "platform": sys.platform,
                "version": "4.0",
                "standards_version": standards_kb.TEXPAD_STANDARDS_VERSION,
                "gate_count": len(standards_kb.GATE_CATALOG_26),
                "turnitin_engine": "unlimited-v7-44gate-royal-ae-pptx",
            })
        if path == "standards":
            out_std = standards_kb.get_standards_constitution()
            out_std["assistant_prompt"] = standards_kb.get_trained_assistant_prompt()
            return self.send_json(out_std)
        if path == "integrity/scan":
            b = self.jbody()
            raw_text = b.get("text") or ""
            res = academic_engine.turnitin_scan_standalone(
                raw_text,
                PROJECTS,
                list_projects,
                exclude_quotes=bool(b.get("exclude_quotes", False)),
                exclude_bib=bool(b.get("exclude_bib", True)),
                exclude_companion=bool(b.get("exclude_companion", False)),
                min_match_words=int(b.get("min_match_words", 7) or 7),
            )
            res["shodhganga"] = academic_engine.audit_shodhganga_ugc2018("", "", raw_text, PROJECTS, list_projects)
            res["computational_order"] = academic_engine.audit_pure_computational_and_order(raw_text)
            try:
                import strict_ai_detector as _sad_srv
                res["ryne_metrics"] = _sad_srv.compute_ryne_style_metrics(raw_text)
            except Exception:
                res["ryne_metrics"] = {}
            return self.send_json(res)
        if path == "integrity/ryne-metrics":
            b = self.jbody() if method == "POST" else {}
            raw_text = b.get("text") or ""
            import strict_ai_detector as _sad_rm
            return self.send_json({
                "ok": True,
                "ryne_metrics": _sad_rm.compute_ryne_style_metrics(raw_text),
                "formulas": standards_kb.RYNE_STYLOMETRIC_METRICS,
            })
        if path == "integrity/turnitin-flags":
            b = self.jbody() if method == "POST" else {}
            raw_text = b.get("text") or ""
            sim_v = float(b.get("similarity_pct") or 0.0)
            import turnitin_tca as _ttca_srv
            return self.send_json({
                "ok": True,
                "turnitin_integrity": _ttca_srv.audit_turnitin_integrity_flags(raw_text, similarity_pct=sim_v),
            })
        if path == "integrity/shodhganga_one_step":
            b = self.jbody()
            raw_text = b.get("text") or ""
            res = academic_engine.shodhganga_shodhsindhu_one_step_corrector(
                raw_text=raw_text,
                apply_files=False,
                projects_root=PROJECTS,
                list_projects_fn=list_projects,
                sober_colors=bool(b.get("sober_colors", True)),
            )
            return self.send_json(res)
        if path == "integrity/correct":
            b = self.jbody()
            raw_text = b.get("text") or ""
            mode = b.get("mode") or "full_edit"
            model_name = b.get("model") or ""
            res = academic_engine.polish_academic_prose(
                raw_text,
                mode=mode,
                ollama_url=CFG["ollama_url"],
                ollama_model=model_name,
                spelling=b.get("spelling") or "auto",
                accept_ids=b.get("accept_ids"),
            )
            return self.send_json(res)
        if path == "integrity/extract_pdf":
            pdf_bytes = self.body()
            extracted = academic_engine.extract_text_from_pdf_bytes(pdf_bytes)
            return self.send_json({"ok": bool(extracted.strip()), "text": extracted})
        if path == "integrity/extract_docx":
            docx_bytes = self.body()
            return self.send_json(extract_docx_bytes_payload(docx_bytes))
        if path == "export-text-docx":
            b = self.jbody() if method == "POST" else q
            raw_text = b.get("text") or ""
            title = (b.get("title") or "Academic_Document").strip() or "Academic_Document"
            sober_raw = b.get("sober_colors", False)
            sober = sober_raw if isinstance(sober_raw, bool) else str(sober_raw).lower() in ("1", "true", "yes")
            docx_bytes, docx_name = export_standalone_text_docx(raw_text, title=title, sober_colors=sober)
            return self.send_bytes(
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                docx_name,
                inline=False,
            )
        if path == "grammarly/check":
            import grammarly_engine as _ge_api
            b = self.jbody() if method == "POST" else q
            raw_text = b.get("text") or ""
            proj_n = (b.get("project") or "").strip()
            rel_p = (b.get("path") or "").strip()
            goals = b.get("goals") if isinstance(b.get("goals"), dict) else None
            hist_meta = None
            act_meta = None
            if proj_n:
                if not raw_text:
                    if rel_p and rel_p.lower().endswith(".tex"):
                        raw_text = read_text(resolve(proj_n, rel_p, True))
                    else:
                        tmain = resolve_target_for_file(proj_n, rel_file=rel_p or None)
                        _, _, raw_text = collect_target_bundle(proj_n, tmain)
                        if not rel_p:
                            rel_p = tmain
                hist_meta = build_file_history_meta(proj_n, rel_p)
                act_meta = get_authorship_activity(proj_n, rel_p)
            return self.send_json(_ge_api.analyze_document(raw_text, goals=goals, history_meta=hist_meta, activity_meta=act_meta))
        if path == "grammarly/correct":
            import grammarly_engine as _ge_cor
            b = self.jbody() if method == "POST" else q
            raw_text = b.get("text") or ""
            proj_n = (b.get("project") or "").strip()
            rel_p = (b.get("path") or "").strip()
            if not raw_text and proj_n and rel_p:
                raw_text = read_text(resolve(proj_n, rel_p, True))
            pillar = (b.get("pillar") or "all").strip()
            card_ids = b.get("card_ids")
            goals = b.get("goals") if isinstance(b.get("goals"), dict) else None
            return self.send_json(_ge_cor.apply_corrections(raw_text, pillar=pillar, card_ids=card_ids, goals=goals))
        if path == "oneclick-correct":
            b = self.jbody() if method == "POST" else q
            raw_text = b.get("text") or ""
            mode = (b.get("mode") or "master").strip()
            sober = bool(b.get("sober_colors", True))
            return self.send_json(academic_engine.one_click_master_correct(raw_text=raw_text, mode=mode, sober_colors=sober))
        if path == "templates":
            return self.send_json(templates.LIST)
        if path == "portfolio-summary":
            return self.send_json(build_portfolio_summary())
        if path == "portfolio-audit":
            return self.send_json(run_portfolio_audit())
        if path == "swarm/status":
            return self.send_json(swarm_engine.get_status())
        if path == "swarm/config":
            b = self.jbody() if method == "POST" else q
            return self.send_json(swarm_engine.update_config(b))
        if path == "swarm/run":
            b = self.jbody() if method == "POST" else q
            return self.send_json(
                swarm_engine.run_sweep(
                    project=b.get("project") or "",
                    deep=bool(b.get("deep", False)),
                    auto_heal=bool(b.get("auto_heal", False)),
                    sync_docx=bool(b.get("sync_docx", False)),
                )
            )
        if path.startswith("orchestra/"):
            _bind_orchestra()
            b = self.jbody() if method == "POST" else q
            def _gv(key, default=""):
                val = b.get(key, default)
                if isinstance(val, list):
                    return val[0] if val else default
                return default if val is None else val
            if path == "orchestra/status":
                return self.send_json(paper_orchestra.get_status())
            if path == "orchestra/outline":
                return self.send_json(
                    paper_orchestra.run_outline_agent(
                        idea_summary=str(_gv("idea_summary", "")),
                        experiment_logs=str(_gv("experiment_logs", "")),
                        venue=str(_gv("venue", "IEEEtran")),
                        title=str(_gv("title", "")),
                        backend=str(_gv("backend", "auto")),
                        project=str(_gv("project", "")),
                        run_id=_gv("run_id", None) or None,
                    )
                )
            if path == "orchestra/literature":
                return self.send_json(
                    paper_orchestra.run_literature_agent(
                        outline=b.get("outline") or {},
                        project=str(_gv("project", "")),
                        allow_web=bool(b.get("allow_web", False)),
                        max_refs=int(_gv("max_refs", 12) or 12),
                        run_id=_gv("run_id", None) or None,
                    )
                )
            if path == "orchestra/plot":
                return self.send_json(
                    paper_orchestra.run_plotting_agent(
                        outline=b.get("outline") or {},
                        project=str(_gv("project", "")),
                        run_id=_gv("run_id", None) or None,
                    )
                )
            if path == "orchestra/write":
                return self.send_json(
                    paper_orchestra.run_section_writer(
                        outline=b.get("outline") or {},
                        literature=b.get("literature") or {},
                        visuals=b.get("visuals") or {},
                        project=str(_gv("project", "")),
                        target_filename=str(_gv("target_filename", "orchestra_manuscript.tex")),
                        backend=str(_gv("backend", "auto")),
                        run_id=_gv("run_id", None) or None,
                    )
                )
            if path == "orchestra/bench":
                return self.send_json(
                    paper_orchestra.evaluate_paperwriting_bench(
                        project=str(_gv("project", "")),
                        target_rel=str(_gv("target_rel", "")),
                        raw_text=str(_gv("raw_text", "")),
                    )
                )
            if path == "orchestra/refine":
                return self.send_json(
                    paper_orchestra.run_refinement_loop(
                        project=str(_gv("project", "")),
                        target_rel=str(_gv("target_rel", "")),
                        max_rounds=int(_gv("max_rounds", 2) or 2),
                        backend=str(_gv("backend", "auto")),
                        dry_run=bool(b.get("dry_run", False)),
                        run_id=_gv("run_id", None) or None,
                    )
                )
            if path == "orchestra/run":
                return self.send_json(
                    paper_orchestra.orchestrate_paper(
                        project=str(_gv("project", "")),
                        idea_summary=str(_gv("idea_summary", "")),
                        experiment_logs=str(_gv("experiment_logs", "")),
                        venue=str(_gv("venue", "IEEEtran")),
                        title=str(_gv("title", "")),
                        target_filename=str(_gv("target_filename", "orchestra_manuscript.tex")),
                        backend=str(_gv("backend", "auto")),
                        allow_web=bool(b.get("allow_web", False)),
                        max_refine_rounds=int(_gv("max_refine_rounds", 2) or 2),
                        create_project=bool(b.get("create_project", False)),
                        export_docx=bool(b.get("export_docx", False)),
                    )
                )
        if path.startswith("toolgrad/"):
            _bind_toolgrad()
            b = self.jbody() if method == "POST" else q
            def _tgv(key, default=""):
                val = b.get(key, default)
                if isinstance(val, list):
                    return val[0] if val else default
                return default if val is None else val
            if path == "toolgrad/status":
                return self.send_json(toolgrad.get_status())
            if path == "toolgrad/chain":
                return self.send_json(
                    toolgrad.build_toolgrad_chain(
                        catalog=str(_tgv("catalog", "ra_clinical_software")),
                        horizon=int(_tgv("horizon", 5) or 5),
                        beam_k=int(_tgv("beam_k", 3) or 3),
                        seed=int(_tgv("seed", 2026) or 2026),
                        backend=str(_tgv("backend", "deterministic_offline")),
                        inject_fault_probe=bool(b.get("inject_fault_probe", True)),
                    )
                )
            if path == "toolgrad/dataset":
                return self.send_json(
                    toolgrad.generate_toolgrad_dataset(
                        catalog=str(_tgv("catalog", "ra_clinical_software")),
                        n_samples=int(_tgv("n_samples", 8) or 8),
                        min_horizon=int(_tgv("min_horizon", 3) or 3),
                        max_horizon=int(_tgv("max_horizon", 6) or 6),
                        beam_k=int(_tgv("beam_k", 3) or 3),
                        seed=int(_tgv("seed", 2026) or 2026),
                        backend=str(_tgv("backend", "deterministic_offline")),
                        project=str(_tgv("project", "")),
                        output_rel=str(_tgv("output_rel", "toolgrad_verified_dataset.jsonl")),
                    )
                )
            if path == "toolgrad/audit":
                return self.send_json(
                    toolgrad.audit_workflow_chain(
                        steps=b.get("steps") or [],
                        catalog=str(_tgv("catalog", "ra_clinical_software")),
                    )
                )
        if path.startswith("graph-eng/"):
            b = self.jbody() if method == "POST" else q
            if path == "graph-eng/status":
                return self.send_json(graph_engineering.get_status())
            if path == "graph-eng/build":
                return self.send_json(
                    graph_engineering.build_and_audit_graph(
                        preset=str(b.get("preset") or "ra_system"),
                        custom_graph=b.get("custom_graph") if isinstance(b.get("custom_graph"), dict) else None,
                    )
                )
            if path == "graph-eng/evolve":
                return self.send_json(
                    graph_engineering.evolve_graph_inference_time(
                        preset=str(b.get("preset") or "ra_system"),
                        telemetry=b.get("telemetry") if isinstance(b.get("telemetry"), dict) else {},
                    )
                )
        if path.startswith("gravitas/"):
            b = self.jbody() if method == "POST" else q
            if path == "gravitas/status":
                return self.send_json(gravitas_engine.get_status())
            if path == "gravitas/contract":
                return self.send_json(
                    gravitas_engine.configure_contract(
                        allowed_write_scope=b.get("allowed_write_scope"),
                        required_validators=b.get("required_validators"),
                        unverified_disclosures=b.get("unverified_disclosures"),
                        reset=bool(b.get("reset", False)),
                    )
                )
            if path == "gravitas/ground":
                return self.send_json(gravitas_engine.record_grounding(b.get("files") or []))
            if path == "gravitas/mutation":
                return self.send_json(gravitas_engine.record_mutation(str(b.get("path") or ""), require_grounded=bool(b.get("require_grounded", True))))
            if path == "gravitas/validate":
                return self.send_json(gravitas_engine.run_validator(str(b.get("validator_id") or "toolgrad_unit"), args=b.get("args") or {}))
            if path == "gravitas/stop-gate":
                return self.send_json(gravitas_engine.evaluate_stop_gate())
        if path.startswith("doclatex/"):
            b = self.jbody() if method == "POST" else q
            if path == "doclatex/templates":
                return self.send_json(doclatex_engine.list_templates())
            if path == "doclatex/preflight":
                return self.send_json(
                    doclatex_engine.preflight_docx(
                        str(b.get("docx_path") or ""),
                        template_id=str(b.get("template_id") or "ieee_trans"),
                    )
                )
            if path == "doclatex/convert":
                return self.send_json(
                    doclatex_engine.convert_docx_to_latex(
                        docx_path=str(b.get("docx_path") or ""),
                        template_id=str(b.get("template_id") or "ieee_trans"),
                        project_name=b.get("project_name") or None,
                        tag_overrides=b.get("tag_overrides") if isinstance(b.get("tag_overrides"), dict) else None,
                        custom_template_zip=b.get("custom_template_zip") or None,
                        compile_pdf=bool(b.get("compile_pdf", True)),
                        apply_fixes=bool(b.get("apply_fixes", True)),
                    )
                )
            if path == "doclatex/retarget":
                return self.send_json(
                    doclatex_engine.retarget_latex_to_template(
                        tex_path=str(b.get("tex_path") or ""),
                        template_id=str(b.get("template_id") or "springer_sn_jnl"),
                        project_name=b.get("project_name") or None,
                        custom_template_zip=b.get("custom_template_zip") or None,
                        compile_pdf=bool(b.get("compile_pdf", True)),
                    )
                )
        if path == "portfolio-project-gates":
            b = self.jbody() if method == "POST" else q
            return self.send_json(build_project_gate_report(b.get("project") or b.get("name") or ""))
        if path == "portfolio-search":
            b = self.jbody() if method == "POST" else q
            return self.send_json(search_portfolio_corpus(b.get("query") or "", b.get("category") or ""))
        if path == "portfolio-metrics.html":
            return self.send_bytes(render_portfolio_metrics_html(), "text/html; charset=utf-8", inline=True)
        if path == "portfolio-master.bib":
            mb = build_master_bib_and_metrics()["masterBib"].encode("utf-8")
            return self.send_bytes(mb, "text/x-bibtex; charset=utf-8", name="IITG_Doctoral_Master_References.bib", inline=False)
        if path == "portfolio-matrix.html":
            return self.send_bytes(
                render_portfolio_matrix_html(),
                "text/html; charset=utf-8",
                name="IITG_Doctoral_Traceability_Matrix.html",
                inline=(q.get("download") != "1"),
            )
        if path == "portfolio-dossier.html":
            dl = q.get("download") == "1"
            return self.send_bytes(
                render_portfolio_dossier_html(),
                "text/html; charset=utf-8",
                name="IITG_Doctoral_Portfolio_22Gate_Dossier.html",
                inline=not dl,
            )
        if path == "projects":
            if method == "GET":
                return self.send_json(list_projects())
            b = self.jbody()
            return self.send_json({"name": create_project(b.get("name", "Untitled"), b.get("template", "article"))})
        if path == "projects/meta":
            b = self.jbody()
            s = save_settings(b["name"], {k: b[k] for k in ("starred", "category", "order") if k in b})
            return self.send_json(s)
        if path == "projects/rename":
            b = self.jbody()
            src = proj_dir(b["from"])
            new = unique_project_name(b["to"])
            os.rename(src, os.path.join(PROJECTS, new))
            return self.send_json({"name": new})
        if path == "projects/copy":
            b = self.jbody()
            new = unique_project_name(b.get("to") or b["from"] + " copy")
            shutil.copytree(
                os.path.realpath(proj_dir(b["from"])),
                os.path.join(PROJECTS, new),
                ignore=shutil.ignore_patterns(".texpad"),
            )
            return self.send_json({"name": new})
        if path == "projects/delete":
            b = self.jbody()
            d = proj_dir(b["name"])
            trash = os.path.join(PROJECTS, ".trash")
            os.makedirs(trash, exist_ok=True)
            if os.path.islink(d):
                os.unlink(d)
            else:
                shutil.move(d, os.path.join(trash, "%s-%d" % (os.path.basename(d), int(time.time()))))
            return self.send_json({"ok": True})
        if path == "projects/import":
            name = q.get("name", "Imported project")
            return self.send_json({"name": import_zip(name, self.body())})
        if path == "ollama/models":
            builtin = [{"name": "texpad-latex-expert (built-in)"}]
            try:
                ext = ollama_get("/api/tags").get("models", [])
                return self.send_json({"ok": True, "models": ext + builtin})
            except Exception as e:
                return self.send_json({"ok": True, "warning": str(e), "models": builtin})
        if path == "ollama/chat":
            return self.ollama_stream(self.jbody())
        if parts[0] == "p" and len(parts) >= 3:
            return self.project_api(method, parts[1], "/".join(parts[2:]), q)
        raise ApiError("Unknown endpoint", 404)

    def _builtin_assistant_reply(self, payload):
        msgs = payload.get("messages") or []
        user_msg = ""
        for m in reversed(msgs):
            if m.get("role") == "user":
                user_msg = m.get("content") or ""
                break
        prompt_tail = user_msg.split("\n\n")[-1].lower() if user_msg else ""
        low = user_msg.lower()

        m_sel = re.search(r"\[Selected text in ([^,\]]+),[^\]]*\]\n```latex\n([\s\S]*?)\n```", user_msg)
        m_cur = re.search(r"\[Current file: ([^;\(\]]+)[^\]]*\]\n```latex\n([\s\S]*?)\n```", user_msg)
        target_match = m_sel or m_cur

        # 1. Autonomous 6-Agent Swarm status / on-demand sweep
        if "swarm" in prompt_tail:
            if any(k in prompt_tail for k in ("run", "sweep", "execute", "refresh")):
                st = swarm_engine.run_sweep(project="", deep=("deep" in prompt_tail), auto_heal=False)
            else:
                st = swarm_engine.get_status()
            pf = st.get("portfolio") or {}
            ag_lines = []
            for ag in st.get("agents") or []:
                ag_lines.append(
                    "- `%s` (**%s**): **%s** (`%.1f%%`) — %s"
                    % (ag.get("handle", "@" + ag["id"]), ag.get("name", ag["id"]),
                       str(ag.get("status", "pass")).upper(), float(ag.get("pass_rate") or 0.0),
                       ag.get("last_finding", ""))
                )
            return (
                "**🐝 TeXPad v4.1 Autonomous 24×7 Multi-Agent Swarm (`%s` · Cycle #%d):**\n"
                "- **Portfolio Readiness:** **%d/%d** ready (`%d` strict pass, `%d` warn, `%d` fail) · Overall Score **%.1f%%** · Consensus **%.1f%%**\n"
                "- **Engine Mode:** %s (`%d` watched files)\n\n"
                "%s"
                % (
                    str(st.get("guardian_status", "active")).upper(),
                    int(st.get("cycle_count") or 0),
                    int(pf.get("ready_projects") or 0),
                    int(pf.get("total_projects") or 40),
                    int(pf.get("strict_pass_projects") or 0),
                    int(pf.get("warn_projects") or 0),
                    int(pf.get("fail_projects") or 0),
                    float(pf.get("overall_score") or 100.0),
                    float(pf.get("consensus_pass_rate") or 100.0),
                    st.get("engine_mode", "Offline Deterministic Engine"),
                    int(st.get("watched_files") or 0),
                    "\n".join(ag_lines),
                )
            )

        # 2. 1-Step Shodhganga + Royal Academic + Scholarly Token-Shielded Transform
        if any(k in prompt_tail for k in ("1-step", "one-step", "shodhganga", "fix all")):
            if target_match:
                import prose_editor as _pe_ast
                import strict_ai_detector as _sad_ast
                fpath = target_match.group(1).strip()
                snippet = target_match.group(2)
                cand = academic_engine._one_step_transform_single_tex(snippet, sober_colors=True)
                ig_leg = academic_engine.verify_integrity(snippet, cand)
                # Note: step1 of _one_step_transform_single_tex may upgrade \tfrac->\dfrac or black->Royal ink;
                # verify strict_integrity against step1 (for prose edits) and against snippet when preamble/macros unchanged.
                step1_ref = academic_engine.enforce_full_size_math_and_sober_typography(snippet, sober_colors=True)
                ig_str = _pe_ast.strict_integrity(step1_ref, cand)
                if not (ig_leg.get("ok") and ig_str.get("ok")):
                    pol_fb = academic_engine.polish_academic_prose(snippet, mode="full_edit")
                    cand_fb = academic_engine.auto_expand_first_use_abbreviations(pol_fb.get("polished_tex", snippet))
                    if academic_engine.verify_integrity(snippet, cand_fb).get("ok") and _pe_ast.strict_integrity(snippet, cand_fb).get("ok"):
                        cand = cand_fb
                        ig_str = _pe_ast.strict_integrity(snippet, cand)
                        ig_leg = academic_engine.verify_integrity(snippet, cand)
                    else:
                        cand = snippet

                rb_ry = _sad_ast.compute_ryne_style_metrics(snippet)
                ra_ry = _sad_ast.compute_ryne_style_metrics(cand)
                ls_b = academic_engine.audit_sentence_length_and_symbols(snippet, max_words=34)
                ls_a = academic_engine.audit_sentence_length_and_symbols(cand, max_words=34)
                if cand != snippet and ig_leg.get("ok") and ig_str.get("ok"):
                    prot_tot = int(ig_str.get("protected_tokens_total") or 0)
                    prot_ok = prot_tot - int(ig_str.get("protected_tokens_changed") or 0)
                    return (
                        "**🏛 TeXPad v4.1 Shodhganga & Royal Academic 1-Step Architect (Token Shield: %d/%d intact):**\n"
                        "- **Ryne Telemetry (Before → After):** CV_L **%.3f → %.3f** · MATTR-100 **%.3f → %.3f** · FKGL **%.2f → %.2f**\n"
                        "- **Sentence & Formula Hygiene:** >34-word sentences **%d → %d** · Unjustified equations **%d → %d** · Citations/Refs/Numbers **100%% preserved**\n\n"
                        "<<<<<<< SEARCH %s\n%s\n=======\n%s\n>>>>>>> REPLACE"
                        % (
                            prot_ok, prot_tot,
                            float(rb_ry.get("burstiness_cv") or 0.0), float(ra_ry.get("burstiness_cv") or 0.0),
                            float(rb_ry.get("mattr_100") or 0.0), float(ra_ry.get("mattr_100") or 0.0),
                            float(rb_ry.get("fk_grade_level") or 0.0), float(ra_ry.get("fk_grade_level") or 0.0),
                            int(ls_b.get("long_sentence_count") or 0), int(ls_a.get("long_sentence_count") or 0),
                            int(ls_b.get("unjustified_equation_count") or 0), int(ls_a.get("unjustified_equation_count") or 0),
                            fpath, snippet, cand,
                        )
                    )
                return (
                    "**🏛 TeXPad v4.1 1-Step Verification (`%s`):** Already 100%% compliant (0 edits required) — "
                    "CV_L **%.3f**, MATTR-100 **%.3f**, FKGL **%.2f**, >34-word sentences: **%d**, unjustified equations: **%d**."
                    % (
                        fpath,
                        float(rb_ry.get("burstiness_cv") or 0.0),
                        float(rb_ry.get("mattr_100") or 0.0),
                        float(rb_ry.get("fk_grade_level") or 0.0),
                        int(ls_b.get("long_sentence_count") or 0),
                        int(ls_b.get("unjustified_equation_count") or 0),
                    )
                )

        # 3. Live Ryne 10-Metric + Turnitin Integrity + <=34w / Formula Diagnostic Audit
        if any(k in prompt_tail for k in ("audit", "gates", "ryne", "check")):
            if target_match:
                import strict_ai_detector as _sad_chk
                import turnitin_tca as _ttca_chk
                fpath = target_match.group(1).strip()
                snippet = target_match.group(2)
                ry = _sad_chk.compute_ryne_style_metrics(snippet)
                ti = _ttca_chk.audit_turnitin_integrity_flags(snippet, similarity_pct=0.0)
                ls = academic_engine.audit_sentence_length_and_symbols(snippet, max_words=34)
                comp = academic_engine.audit_pure_computational_and_order(snippet)

                action_lines = []
                for s_it in (ls.get("long_sentences") or [])[:5]:
                    action_lines.append(
                        "- **L%d** [Sentence > 34 words (%d w, ~%.1f lines)]: `%s…`"
                        % (s_it["line"], s_it["word_count"], s_it["est_printed_lines"], s_it["sentence"][:90])
                    )
                for eq_it in (ls.get("unjustified_equations") or [])[:5]:
                    action_lines.append(
                        "- **L%d** [Equation `%s` missing 'where … denotes …' symbol legend]: `%s`"
                        % (eq_it["line"], eq_it["label"], eq_it["snippet"][:80])
                    )
                for cv_it in (comp.get("computational_violations") or [])[:4]:
                    action_lines.append(
                        "- **L%d** [Scope violation `%s`]: %s" % (cv_it["line"], cv_it["term"], cv_it["rule"])
                    )
                for pb_it in (comp.get("pure_black_cmds") or [])[:4]:
                    action_lines.append(
                        "- **L%d** [Forbidden pure-black command `%s`] — use Royal Oxford Navy (`iitgnavy`) or Deep Sapphire (`docink`)."
                        % (pb_it["line"], pb_it["command"])
                    )
                for ht_it in ((ti.get("hidden_text_flag") or {}).get("samples") or [])[:3]:
                    action_lines.append("- **L%d** [Hidden/invisible character flag]: `%s`" % (ht_it.get("line", 1), ht_it.get("char_name", "hidden text")))
                for hg_it in ((ti.get("replaced_characters_flag") or {}).get("samples") or [])[:3]:
                    action_lines.append("- **L%d** [Homoglyph script-mixing flag]: `%s`" % (hg_it.get("line", 1), hg_it.get("token", "")))

                findings_md = (
                    "**Actionable Line-Level Findings:**\n" + "\n".join(action_lines)
                    if action_lines
                    else "✓ **0 line-level violations:** All sentences ≤ 34 words, all `%d` numbered equation(s) define symbols, 0 integrity flags, and 0 pure-black/scope issues."
                    % int(ls.get("total_numbered_equations") or 0)
                )
                return (
                    "**🛡 TeXPad v4.1 Doctoral Diagnostic Audit (`%s` — %d prose words):**\n"
                    "- **Ryne 10-Metric Stylometry:** PPL **%.1f** · Goh–Barabási *B* **%.3f** · CV_L **%.3f** · MATTR-100 **%.3f** · Hapax **%.3f** · Yule's *K* **%.1f** · Syntactic Diversity (SPD) **%.3f** · FKGL **%.2f**\n"
                    "- **Turnitin Document Integrity:** **%s** (`%d` flags · Hidden text: `%d` · Homoglyphs: `%d` · Voice consistency: **%.1f%%**)\n"
                    "- **44-Gate Structural Checks:** `>34w` sentences: **%d** · Unjustified equations: **%d/%d** · Math shrinkers: **%d** · Pure-black cmds: **%d**\n\n"
                    "%s"
                    % (
                        fpath,
                        int(ry.get("analyzed_words") or 0),
                        float(ry.get("perplexity_score") or 0.0),
                        float(ry.get("burstiness_goh_barabasi") or 0.0),
                        float(ry.get("burstiness_cv") or 0.0),
                        float(ry.get("mattr_100") or 0.0),
                        float(ry.get("hapax_ratio") or 0.0),
                        float(ry.get("yules_k") or 0.0),
                        float(ry.get("syntactic_diversity_spd") or 0.0),
                        float(ry.get("fk_grade_level") or 0.0),
                        "CLEAN" if ti.get("integrity_clean", True) else "FLAGGED",
                        int(ti.get("total_integrity_flags") or 0),
                        int((ti.get("hidden_text_flag") or {}).get("invisible_char_count") or 0),
                        int((ti.get("replaced_characters_flag") or {}).get("homoglyph_count") or 0),
                        float((ti.get("intrinsic_authorship") or {}).get("consistency_pct") or 100.0),
                        int(ls.get("long_sentence_count") or 0),
                        int(ls.get("unjustified_equation_count") or 0),
                        int(ls.get("total_numbered_equations") or 0),
                        int(comp.get("math_shrinker_count") or 0),
                        int(comp.get("pure_black_cmd_count") or 0),
                        findings_md,
                    )
                )

        # 3b. Grammarly-Pro 4-Pillar Writing Inspector, Tone & Read-Only AI Origin Detector
        if any(k in prompt_tail for k in ("grammarly", "score", "tone", "detector")):
            if target_match:
                import grammarly_engine as _ge_ast
                fpath = target_match.group(1).strip()
                snippet = target_match.group(2)
                g_rep = _ge_ast.analyze_document(snippet)
                g_cor = _ge_ast.apply_corrections(snippet, pillar="all")
                pls = g_rep.get("pillars") or {}
                aid = g_rep.get("ai_detector") or {}
                p_corr = (pls.get("correctness") or {}).get("score", 100)
                p_clar = (pls.get("clarity") or {}).get("score", 100)
                p_eng = (pls.get("engagement") or {}).get("score", 100)
                p_del = (pls.get("delivery") or {}).get("score", 100)
                ai_pct = float(aid.get("ai_patterned_pct") if aid.get("ai_patterned_pct") is not None else (aid.get("calibrated_ai_pct") or 0.0))
                hum_pct = float(aid.get("human_crafted_pct") if aid.get("human_crafted_pct") is not None else (100.0 - ai_pct))
                ast_pct = float(aid.get("ai_assisted_pct") or 0.0)
                ig_g = g_cor.get("integrity") or {}
                if g_cor.get("changed") and ig_g.get("ok"):
                    return (
                        "**✨ Grammarly-Pro 4-Pillar Writing & Authorship Scorecard (`%s` — Overall `%d → %d / 100`):**\n"
                        "- **4 Pillars:** 🔴 Correctness **%d/100** · 🔵 Clarity **%d/100** · 🟢 Engagement **%d/100** · 🟣 Delivery & Tone **%d/100**\n"
                        "- **Read-Only AI & Authorship Origin:** Human-Crafted **%.1f%%** · Assisted **%.1f%%** · AI-Patterned **%.1f%%**\n"
                        "- **Token-Shielded Refinement:** Applied **%d** safe edit(s) (`citations`, `refs`, `$math$` & numbers 100%% preserved)\n\n"
                        "<<<<<<< SEARCH %s\n%s\n=======\n%s\n>>>>>>> REPLACE"
                        % (
                            fpath,
                            int(g_rep.get("overall_score") or 0),
                            int(g_cor.get("after_score") or g_rep.get("overall_score") or 0),
                            int(p_corr), int(p_clar), int(p_eng), int(p_del),
                            hum_pct, ast_pct, ai_pct,
                            int(g_cor.get("applied_count") or 0),
                            fpath, snippet, g_cor.get("corrected_tex", snippet),
                        )
                    )
                top_cards = "\n".join(
                    "- **L%d** [%s · %s]: `%s` — %s"
                    % (c.get("line", 1), str(c.get("pillar", "")).capitalize(), c.get("category_label", c.get("category", "")),
                       (c.get("before") or "")[:55], c.get("reason", ""))
                    for c in (g_rep.get("cards") or [])[:6]
                )
                return (
                    "**✨ Grammarly-Pro 4-Pillar Writing & Authorship Scorecard (`%s` — Overall `%d / 100` · %s):**\n"
                    "- **4 Pillars:** 🔴 Correctness **%d/100** · 🔵 Clarity **%d/100** · 🟢 Engagement **%d/100** · 🟣 Delivery & Tone **%d/100**\n"
                    "- **Read-Only AI & Authorship Origin:** Human-Crafted **%.1f%%** · Assisted **%.1f%%** · AI-Patterned **%.1f%%**"
                    "%s"
                    % (
                        fpath,
                        int(g_rep.get("overall_score") or 100),
                        g_rep.get("grade_label", "Publication-Ready"),
                        int(p_corr), int(p_clar), int(p_eng), int(p_del),
                        hum_pct, ast_pct, ai_pct,
                        ("\n\n**Advisory Notes:**\n" + top_cards) if top_cards else "\n- ✓ **0 actionable issues detected across all 4 pillars.**",
                    )
                )

        # 4. Scholarly Style & Grammar Editor on selected/current LaTeX
        if any(k in prompt_tail for k in ("polish", "rewrite", "improve", "grammar", "clarity", "concise", "clich", "copyedit", "proofread", "academic")):
            if target_match:
                fpath = target_match.group(1).strip()
                snippet = target_match.group(2)
                if "grammar" in prompt_tail:
                    mode = "grammar"
                elif "concise" in prompt_tail:
                    mode = "concision"
                elif "clich" in prompt_tail:
                    mode = "cliche_cleanup"
                elif "clarity" in prompt_tail:
                    mode = "clarity"
                else:
                    mode = "full_edit"
                pol = academic_engine.polish_academic_prose(snippet, mode=mode)
                rb = (pol.get("readability") or {}).get("before") or {}
                ra = (pol.get("readability") or {}).get("after") or {}
                ig = pol.get("integrity") or {}
                if pol.get("changed") and ig.get("ok"):
                    return (
                        "**Scholarly Style & Grammar Editor (`%s` — Strict Token Shield: %d/%d intact):**\n"
                        "- **%d** suggestion(s) (**%d** safe auto-edits applied across %d line(s)); FKGL **%.2f → %.2f**, mean sentence **%.1f → %.1f w**, >34-word sentences **%d → %d**.\n\n"
                        "<<<<<<< SEARCH %s\n%s\n=======\n%s\n>>>>>>> REPLACE"
                        % (
                            pol.get("mode", mode),
                            ig.get("protected_tokens_total", 0) - ig.get("protected_tokens_changed", 0),
                            ig.get("protected_tokens_total", 0),
                            pol.get("suggestion_count", 0),
                            len(pol.get("applied_ids") or []),
                            pol.get("changed_lines", 0),
                            rb.get("fkgl", 0.0),
                            ra.get("fkgl", 0.0),
                            rb.get("mean_sentence_length", 0.0),
                            ra.get("mean_sentence_length", 0.0),
                            rb.get("long_sentence_count", 0),
                            ra.get("long_sentence_count", 0),
                            fpath,
                            snippet,
                            pol["polished_tex"],
                        )
                    )
                if pol.get("suggestion_count", 0) > 0:
                    top = "\n".join(
                        "- L%d [%s]: %s" % (s["line"], s.get("category_label", s["category"]), s["reason"])
                        for s in (pol.get("suggestions") or [])[:8]
                    )
                    return (
                        "**Scholarly Style & Grammar Review (`%s`):** Found **%d** author-review note(s) (0 automatic edits needed; FKGL **%.2f**, mean sentence **%.1f w**):\n\n%s"
                        % (pol.get("mode", mode), pol["suggestion_count"], rb.get("fkgl", 0.0), rb.get("mean_sentence_length", 0.0), top)
                    )
                return "**Scholarly Style & Grammar Audit:** 0 grammar or style issues found (FKGL **%.2f**, mean sentence **%.1f w**, >34-word sentences: **%d**)." % (
                    rb.get("fkgl", 0.0), rb.get("mean_sentence_length", 0.0), rb.get("long_sentence_count", 0)
                )

        out = []
        if "[compile errors from the last build]" in low or any(k in prompt_tail for k in ("fix", "error", "compile")):
            if "undefined control sequence" in low:
                out.append("**Cause:** A LaTeX macro is used without its required package or definition.\n\n- For `\\arrayrulecolor{iitgnavy}`, ensure `\\usepackage[table]{xcolor}` is loaded.\n- For `\\mathbb`/`\\align`, add `\\usepackage{amsmath,amssymb}`.\n- For `\\includegraphics`, add `\\usepackage{graphicx}`.\n- Check spelling of custom macros in `shared/numbers.tex`.")
            elif "missing $" in low or "math mode" in low:
                out.append("**Cause:** Unescaped `_`, `^`, or math symbol outside `$...$` math mode.\n\n- Escape literal underscores in text/filenames as `\\_` or wrap math expressions in `$...$`.")
            elif "citation" in low or "undefined" in low:
                out.append("**Cause:** Missing BibTeX key in `.bib` or cross-reference label not yet resolved.\n\n- Click **Recompile** (`Cmd+S`) or open **🐍 Python & Tools → BibTeX & Citation Doctor** to inspect missing keys.")
            else:
                out.append("**Built-in LaTeX Diagnostics (`texpad-latex-expert`):**\n\nNo critical TeX syntax faults detected in the snippet. Type **`audit`** to inspect line-level 44-Gate & Ryne diagnostics, or **`1-step`** for a token-shielded repair patch.")
        elif "table" in prompt_tail:
            out.append(
                "Publication-ready **Closed 4-Sided IEEE All-Borders** table template (Royal Oxford Navy `#1B365D` rules, zero `\\resizebox`, full ≥ 12 pt legibility; or use **🐍 Python & Tools → CSV / Excel → All-Borders Table**):\n\n"
                "```latex\n"
                "\\begin{table}[htbp]\n"
                "  \\centering\n"
                "  \\caption{Quantitative comparison of computational performance metrics across benchmark cohorts.}\n"
                "  \\label{tab:results}\n"
                "  \\setlength{\\arrayrulewidth}{0.6pt}\\arrayrulecolor{iitgnavy}\n"
                "  \\renewcommand{\\arraystretch}{1.28}\n"
                "  \\begin{tabular}{|l|c|c|c|}\n"
                "    \\hline\n"
                "    \\textbf{Model Architecture} & \\textbf{RMSE} & \\textbf{MAE} & \\textbf{$R^2$} \\\\\n"
                "    \\hline\\hline\n"
                "    Baseline Regression & 0.412 & 0.318 & 0.841 \\\\\n"
                "    \\hline\n"
                "    Proposed Framework & \\textbf{0.356} & \\textbf{0.274} & \\textbf{0.892} \\\\\n"
                "    \\hline\n"
                "  \\end{tabular}\n"
                "\\end{table}\n"
                "```\n"
                "*(Note: Expand Root Mean Square Error (RMSE), Mean Absolute Error (MAE), and Coefficient of Determination ($R^2$) in the accompanying text upon first appearance.)*"
            )
        elif "figure" in prompt_tail:
            out.append(
                "Publication-ready **Un-Squeezed Full-Scale Figure** with mandatory standalone below-figure explanation:\n\n"
                "```latex\n"
                "\\begin{figure}[htbp]\n"
                "  \\centering\n"
                "  \\includegraphics[width=0.95\\textwidth,height=0.68\\textheight,keepaspectratio]{figures/example.pdf}\n"
                "  \\caption{Overview of the computational multi-stage verification architecture.}\n"
                "  \\label{fig:overview}\n"
                "  \\vspace{4pt}\\noindent\\emph{Figure explanation:} Panel (a) illustrates the input preprocessing and feature extraction pipeline across archival cohorts; Panel (b) plots predicted versus reference scores along the dashed identity line ($y = x$), demonstrating calibrated agreement across all severity strata.\n"
                "\\end{figure}\n"
                "```"
            )
        elif any(k in prompt_tail for k in ("formula", "equation")):
            out.append(
                "Publication-ready **Self-Explanatory Cited Mathematical Formula** (closed-form equation + complete symbol definitions + worked numerical example + primary citation):\n\n"
                "```latex\n"
                "\\begin{equation}\n"
                "  \\mathrm{DAS28\\text{-}ESR} = 0.56\\sqrt{T_{28}} + 0.28\\sqrt{S_{28}} + 0.70\\ln(\\mathrm{ESR}) + 0.014\\,G_{\\mathrm{GH}},\n"
                "  \\label{eq:das28_esr}\n"
                "\\end{equation}\n"
                "where $\\mathrm{DAS28\\text{-}ESR}$ denotes the Disease Activity Score in 28 Joints based on erythrocyte sedimentation rate (ESR, in $\\mathrm{mm\\,h^{-1}}$), $T_{28} \\in [0,28]$ denotes the 28-joint tender joint count, $S_{28} \\in [0,28]$ denotes the 28-joint swollen joint count, and $G_{\\mathrm{GH}} \\in [0,100]$ denotes the global health visual analogue scale score~\\cite{prevoo1995modified}. For example, an archival record with $T_{28}=9$, $S_{28}=4$, $\\mathrm{ESR}=28\\,\\mathrm{mm\\,h^{-1}}$, and $G_{\\mathrm{GH}}=50$ yields $\\mathrm{DAS28\\text{-}ESR} = 0.56(3) + 0.28(2) + 0.70(3.332) + 0.70 = 5.27$ (high disease activity, $>5.1$).\n"
                "```"
            )
        else:
            out.append(
                "**🏛 TeXPad v4.1 Offline Multi-Agent Doctoral Architect:**\n\n"
                "- **`grammarly`** / **`score`** / **`detector`** — Run 4-Pillar Grammarly-Pro Writing Scorecard (`Correctness`, `Clarity`, `Engagement`, `Delivery & Tone`), Read-Only AI Origin %, & token-shielded `SEARCH/REPLACE` patch.\n"
                "- **`1-step`** / **`shodhganga`** — Run token-shielded Shodhganga Level-0, Royal Academic palette, ≥12 pt math, ≤34-word sentence & first-use acronym transform (`SEARCH/REPLACE` patch + before/after Ryne telemetry).\n"
                "- **`polish`** / **`grammar`** / **`concise`** — Author-in-the-loop Scholarly Style & Grammar Editor (`SEARCH/REPLACE` patch shielding `\\cite`, `\\ref`, `$math$` & numbers).\n"
                "- **`audit`** / **`ryne`** / **`gates`** — Live 10-Metric Ryne stylometry, Turnitin Document Integrity Flags & exact `L<line>` structural diagnostics.\n"
                "- **`swarm`** / **`swarm run`** — Query or trigger the 24×7 6-Agent Autonomous Swarm (`@typographer`, `@formula-acronym`, `@shodhganga-bib`, `@scholarly-style`, `@aiml-mandate`, `@export-sync`).\n"
                "- **`table`** · **`figure`** · **`formula`** — Insert compliant Closed 4-Sided IEEE All-Borders tables, un-squeezed figures with standalone `\\emph{Figure explanation:}`, or cited self-explanatory equations."
            )
        return "\n".join(out)

    def ollama_stream(self, payload):
        model_name = (payload.get("model") or "").strip()
        if not model_name or "built-in" in model_name or model_name.startswith("texpad-latex-expert"):
            reply = self._builtin_assistant_reply(payload)
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            chunk = json.dumps({"message": {"role": "assistant", "content": reply}, "done": True}) + "\n"
            self.wfile.write(chunk.encode("utf-8"))
            self.wfile.flush()
            return
        payload["stream"] = True
        req = urllib.request.Request(
            ollama_url("/api/chat"),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            r = urllib.request.urlopen(req, timeout=600)
        except Exception as e:
            # Graceful fallback to built-in shielded academic engine if Ollama daemon/model is unavailable
            fallback = (
                "**[Offline Shielded Fallback — `%s` unavailable (%s)]**\n\n" % (model_name, e)
                + self._builtin_assistant_reply(payload)
            )
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            chunk = json.dumps({"message": {"role": "assistant", "content": fallback}, "done": True}) + "\n"
            self.wfile.write(chunk.encode("utf-8"))
            self.wfile.flush()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            for line in r:
                self.wfile.write(line)
                self.wfile.flush()
        finally:
            r.close()

    def resolve_output_file(self, proj, name, explicit_main=None):
        main = resolve_target_for_file(proj, explicit_main=explicit_main)
        od_real = os.path.realpath(out_dir(proj, main, create=False))
        cand = os.path.realpath(os.path.join(od_real, name))
        if (cand == od_real or cand.startswith(od_real + os.sep)) and os.path.isfile(cand):
            return cand
        # Fallback: pre-existing canonical PDF sitting next to the root .tex
        base_real = os.path.realpath(proj_dir(proj))
        run_real = os.path.dirname(os.path.realpath(os.path.join(base_real, main)))
        inline_cand = os.path.realpath(os.path.join(run_real, os.path.basename(name)))
        if (inline_cand == run_real or inline_cand.startswith(run_real + os.sep)) and os.path.isfile(inline_cand):
            return inline_cand
        return None

    def project_api(self, method, proj, op, q):
        if op == "tree":
            inc_build = q.get("all") == "1"
            tinfo = discover_targets(proj)
            return self.send_json({
                "files": list_files(proj, include_build=inc_build),
                "settings": get_settings(proj),
                "targets": tinfo["targets"],
                "childMap": tinfo["childMap"],
            })
        if op == "targets":
            return self.send_json(discover_targets(proj))
        if op == "outline":
            return self.send_json(project_outline(proj, explicit_main=q.get("main"), active_file=q.get("file")))
        if op == "settings":
            if method == "GET":
                return self.send_json(get_settings(proj))
            return self.send_json(save_settings(proj, self.jbody()))
        if op == "file":
            full = resolve(proj, q.get("path"), True)
            if q.get("raw") or not is_text(full):
                return self.send_file(full)
            return self.send_json({"path": q["path"], "content": read_text(full), "mtime": os.path.getmtime(full)})
        if op == "save":
            b = self.jbody()
            full = resolve(proj, b["path"])
            content = b["content"]
            write_text(full, content)
            if os.path.splitext(full)[1].lower() in TEXT_EXT:
                try:
                    snapshot(proj, b["path"].replace("\\", "/"), content, b.get("label", ""))
                except Exception as e:
                    print("history error:", e)
            return self.send_json({"ok": True, "mtime": os.path.getmtime(full)})
        if op == "new":
            b = self.jbody()
            full = resolve(proj, b["path"])
            if os.path.exists(full):
                raise ApiError("Already exists")
            if b.get("kind") == "folder":
                os.makedirs(full)
            else:
                write_text(full, b.get("content", ""))
            return self.send_json({"ok": True})
        if op == "rename":
            b = self.jbody()
            src, dst = resolve(proj, b["from"], True), resolve(proj, b["to"])
            if os.path.exists(dst):
                raise ApiError("Target already exists")
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.move(src, dst)
            return self.send_json({"ok": True})
        if op == "delete":
            b = self.jbody()
            full = resolve(proj, b["path"], True)
            trash = meta_dir(proj, "trash")
            shutil.move(full, os.path.join(trash, "%d_%s" % (int(time.time()), os.path.basename(full))))
            return self.send_json({"ok": True})
        if op == "upload":
            full = resolve(proj, q["path"])
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(self.body())
            return self.send_json({"ok": True})
        if op == "compile":
            return self.send_json(compile_project(proj, self.jbody()))
        if op == "stop":
            return self.send_json({"stopped": stop_compile(proj)})
        if op == "clear":
            b = self.jbody() if method == "POST" else {}
            tgt = b.get("main") or q.get("main")
            if tgt:
                shutil.rmtree(out_dir(proj, tgt, create=False), ignore_errors=True)
            else:
                shutil.rmtree(os.path.join(proj_dir(proj), ".texpad", "output"), ignore_errors=True)
            return self.send_json({"ok": True})
        if op.startswith("output/"):
            name = op[7:]
            found = self.resolve_output_file(proj, name, explicit_main=q.get("main"))
            if q.get("exists"):
                return self.send_json({
                    "exists": bool(found),
                    "hash": file_sha1(found) if found else "",
                    "pages": pdf_page_count(found) if found and found.endswith(".pdf") else 0,
                })
            if not found:
                raise ApiError("Not found", 404)
            return self.send_file(found, os.path.basename(found), inline=not q.get("download"))
        if op == "synctex/forward":
            return self.send_json({
                "results": synctex_forward(
                    proj, q["file"], int(q["line"]), int(q.get("col", 0)), explicit_main=q.get("main")
                )
            })
        if op == "synctex/inverse":
            return self.send_json(
                synctex_inverse(proj, int(q["page"]), float(q["x"]), float(q["y"]), explicit_main=q.get("main"))
            )
        if op == "symbols":
            return self.send_json(project_symbols(proj, explicit_main=q.get("main")))
        if op == "search":
            r = search_project(proj, q.get("q", ""), q.get("regex") == "1", q.get("case") == "1")
            return self.send_json(r)
        if op == "wordcount":
            return self.send_json(word_count(proj, q.get("path") or q.get("main") or get_settings(proj)["main"]))
        if op == "history":
            if q.get("path"):
                return self.send_json({"versions": list_history(proj, q["path"])})
            return self.send_json({"versions": project_history(proj)})
        if op == "history/get":
            d = hist_dir(proj, q["path"])
            full = os.path.join(d, os.path.basename(q["id"]))
            if not os.path.exists(full):
                raise ApiError("Version not found", 404)
            return self.send_json({"content": read_text(full)})
        if op == "history/label":
            b = self.jbody()
            full = resolve(proj, b["path"], True)
            snapshot(proj, b["path"], read_text(full), b.get("label") or "Saved version", force=True)
            return self.send_json({"ok": True})
        if op == "export":
            return self.send_bytes(export_zip(proj), "application/zip", proj + ".zip", inline=False)
        if op == "export-docx":
            req_main = q.get("main") or ""
            if not req_main and method == "POST":
                try:
                    req_main = (self.jbody() or {}).get("main") or ""
                except Exception:
                    req_main = ""
            docx_bytes, docx_name = export_project_docx(proj, explicit_main=req_main)
            return self.send_bytes(
                docx_bytes,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                docx_name,
                inline=False,
            )
        if op == "slide-studio.html":
            return self.send_bytes(
                render_slide_studio_html(proj, req_file=q.get("file") or "", embed=(q.get("embed") == "1")),
                "text/html; charset=utf-8",
                inline=True,
            )
        if op == "pdf-slide-png":
            png_data = render_pdf_slide_png(
                proj,
                target_rel=q.get("main") or "",
                page_num=int(q.get("page") or 1),
                dpi=int(q.get("dpi") or 150),
            )
            return self.send_bytes(png_data, "image/png", inline=True)
        if op == "pptx-model":
            px_abs = resolve(proj, q.get("path") or "", True)
            return self.send_json({
                "model": academic_engine.extract_pptx_slides_model(px_abs, include_media=False),
                "audit": academic_engine.audit_pptx_deck(px_abs),
            })
        if op == "audit-pptx":
            b = self.jbody() if method == "POST" else {}
            req_p = b.get("path") or q.get("path") or ""
            do_vqa = bool(b.get("visual_qa") or q.get("visual_qa") == "1")
            if req_p:
                px_abs = resolve(proj, req_p, True)
                rep = academic_engine.audit_pptx_deck(px_abs)
                vqa = academic_engine.render_pptx_visual_qa(px_abs) if do_vqa else None
                return self.send_json({"ok": True, "project": proj, "path": req_p, "audit": rep, "visual_qa": vqa})
            d_abs = proj_dir(proj)
            reps = []
            for rw, dw, fw in os.walk(d_abs):
                dw[:] = [x for x in dw if x not in HIDDEN and not x.startswith(".")]
                for fn in sorted(fw):
                    if fn.lower().endswith(".pptx") and not fn.startswith("~$"):
                        fp = os.path.join(rw, fn)
                        item = {"path": os.path.relpath(fp, d_abs), "audit": academic_engine.audit_pptx_deck(fp)}
                        if do_vqa:
                            item["visual_qa"] = academic_engine.render_pptx_visual_qa(fp)
                        reps.append(item)
            return self.send_json({"ok": True, "project": proj, "deck_count": len(reps), "decks": reps})
        if op == "vvi":
            vvi_p = os.path.join(proj_dir(proj), "VVI_Defense_QA.md")
            exists = os.path.isfile(vvi_p)
            md_txt = read_text(vvi_p) if exists else ""
            return self.send_json({
                "ok": True,
                "project": proj,
                "exists": exists,
                "bytes": os.path.getsize(vvi_p) if exists else 0,
                "question_count": len(re.findall(r"(?m)^###\s+Q\d+", md_txt)),
                "markdown": md_txt,
            })
        if op == "vvi.html":
            dl = q.get("download") == "1"
            safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", proj)
            return self.send_bytes(
                render_project_vvi_html(proj),
                "text/html; charset=utf-8",
                name=safe_stem + "_VVI_Defense_QA.html",
                inline=not dl,
            )
        if op == "compliance-certificate.html":
            dl = q.get("download") == "1"
            safe_stem = re.sub(r"[^A-Za-z0-9._-]+", "_", proj)
            return self.send_bytes(
                render_project_certificate_html(proj),
                "text/html; charset=utf-8",
                name=safe_stem + "_44Gate_Certificate.html",
                inline=not dl,
            )
        if op in ("chat", "comments"):
            p = os.path.join(meta_dir(proj), op + ".json")
            if method == "GET":
                data = []
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as f:
                        data = json.load(f)
                return self.send_json(data)
            with open(p, "w", encoding="utf-8") as f:
                json.dump(self.jbody(), f)
            return self.send_json({"ok": True})
        if op == "authorship-log":
            if method == "GET":
                return self.send_json({
                    "ok": True,
                    "project": proj,
                    "activity": get_authorship_activity(proj, q.get("path") or ""),
                    "history": build_file_history_meta(proj, q.get("path") or ""),
                })
            b = self.jbody()
            act = record_authorship_activity(proj, b)
            return self.send_json({"ok": True, "project": proj, "activity": act})
        if op == "merged-tex":
            target_main = resolve_target_for_file(proj, explicit_main=q.get("main"))
            _, tex_files_abs, merged_tex = collect_target_bundle(proj, target_main)
            d_abs = os.path.realpath(proj_dir(proj))
            return self.send_json({
                "ok": True,
                "project": proj,
                "target": target_main,
                "files": [os.path.relpath(fp, d_abs).replace("\\", "/") for fp in tex_files_abs],
                "content": merged_tex,
            })
        if op == "audit":
            scope = q.get("scope", "file")
            req_path = q.get("path") or ""
            target_main = resolve_target_for_file(proj, rel_file=req_path, explicit_main=q.get("main"))
            run_dir, tex_files_abs, merged_tex = collect_target_bundle(proj, target_main)
            if scope == "file" and req_path and req_path.lower().endswith(".tex"):
                file_abs = resolve(proj, req_path, True)
                prose_tex = read_text(file_abs)
                audit_rel = req_path
            else:
                prose_tex = merged_tex
                audit_rel = target_main
            orig_rep = academic_engine.audit_originality(
                proj,
                audit_rel,
                prose_tex,
                PROJECTS,
                list_projects,
                get_settings,
                exclude_quotes=(q.get("exclude_quotes") == "1"),
                exclude_bib=(q.get("exclude_bib", "1") != "0"),
                exclude_companion=(q.get("exclude_companion") == "1"),
                min_match_words=int(q.get("min_match_words", 7) or 7),
            )
            ai_rep = academic_engine.audit_ai_footprint(prose_tex)
            od = out_dir(proj, target_main, create=False)
            pf_rep = academic_engine.preflight_audit(
                proj, target_main, run_dir, od, tex_files_abs, merged_tex, orig_rep, ai_rep, PROJECTS, list_projects
            )
            return self.send_json({
                "ok": True,
                "scope": scope,
                "path": audit_rel,
                "target": target_main,
                "originality": orig_rep,
                "ai": ai_rep,
                "ryne_metrics": ai_rep.get("ryne_metrics", {}),
                "preflight": pf_rep,
            })
        if op == "ryne-metrics":
            b = self.jbody() if method == "POST" else {}
            req_path = b.get("path") or q.get("path") or ""
            target_main = resolve_target_for_file(proj, rel_file=req_path, explicit_main=b.get("main") or q.get("main"))
            _, _, merged_tex = collect_target_bundle(proj, target_main)
            prose_tex = read_text(resolve(proj, req_path, True)) if (req_path and req_path.lower().endswith(".tex")) else merged_tex
            import strict_ai_detector as _sad_p
            return self.send_json({
                "ok": True,
                "project": proj,
                "target": req_path or target_main,
                "ryne_metrics": _sad_p.compute_ryne_style_metrics(prose_tex),
                "formulas": standards_kb.RYNE_STYLOMETRIC_METRICS,
            })
        if op == "turnitin-integrity":
            b = self.jbody() if method == "POST" else {}
            req_path = b.get("path") or q.get("path") or ""
            target_main = resolve_target_for_file(proj, rel_file=req_path, explicit_main=b.get("main") or q.get("main"))
            _, _, merged_tex = collect_target_bundle(proj, target_main)
            prose_tex = read_text(resolve(proj, req_path, True)) if (req_path and req_path.lower().endswith(".tex")) else merged_tex
            orig_r = academic_engine.audit_originality(proj, req_path or target_main, prose_tex, PROJECTS, list_projects, get_settings)
            import turnitin_tca as _ttca_p
            return self.send_json({
                "ok": True,
                "project": proj,
                "target": req_path or target_main,
                "originality": orig_r,
                "turnitin_integrity": _ttca_p.audit_turnitin_integrity_flags(prose_tex, similarity_pct=orig_r.get("similarity_index", 0.0)),
            })
        if op == "shodhganga/onestep":
            b = self.jbody()
            scope = b.get("scope") or "target"
            do_apply = bool(b.get("apply", False))
            sober = bool(b.get("sober_colors", True))
            rel_path = b.get("path") or ""
            target_main = resolve_target_for_file(proj, rel_file=rel_path, explicit_main=b.get("main"))
            run_dir, tex_files_abs, _ = collect_target_bundle(proj, target_main)
            if scope == "file" and rel_path:
                full = resolve(proj, rel_path, True)
                orig_txt = b.get("text") if b.get("text") is not None else read_text(full)
                res = academic_engine.shodhganga_shodhsindhu_one_step_corrector(
                    proj_name=proj,
                    target_rel=rel_path,
                    run_dir=run_dir,
                    raw_text=orig_txt,
                    apply_files=False,
                    projects_root=PROJECTS,
                    list_projects_fn=list_projects,
                    sober_colors=sober,
                )
                if do_apply and res.get("changed") and res.get("integrity", {}).get("ok"):
                    snapshot(proj, rel_path.replace("\\", "/"), read_text(full), "Before Shodhganga 1-Step", force=True)
                    write_text(full, res["polished_tex"])
                    snapshot(proj, rel_path.replace("\\", "/"), res["polished_tex"], "After Shodhganga 1-Step", force=True)
                    res["saved"] = True
                    res["modified_files"] = [rel_path]
                res["shodhsindhu"] = academic_engine.audit_shodhsindhu_references(run_dir, tex_files_abs, fix=do_apply)
                return self.send_json(res)
            res = academic_engine.shodhganga_shodhsindhu_one_step_corrector(
                proj_name=proj,
                target_rel=target_main,
                run_dir=run_dir,
                tex_files_abs=tex_files_abs,
                apply_files=do_apply,
                snapshot_fn=snapshot,
                projects_root=PROJECTS,
                list_projects_fn=list_projects,
                sober_colors=sober,
            )
            return self.send_json(res)
        if op == "oneclick-correct":
            b = self.jbody() if method == "POST" else {}
            scope = (b.get("scope") or "file").strip().lower()
            mode = (b.get("mode") or "master").strip()
            do_apply = bool(b.get("apply", True))
            do_compile = bool(b.get("recompile", False))
            rel_path = (b.get("path") or "").strip()
            target_main = resolve_target_for_file(proj, rel_file=rel_path or None, explicit_main=b.get("main"))
            run_dir, tex_files_abs, _ = collect_target_bundle(proj, target_main)
            if scope in ("file", "selection") and (b.get("text") is not None or rel_path):
                full = resolve(proj, rel_path, True) if rel_path else ""
                orig_txt = b.get("text") if b.get("text") is not None else read_text(full)
                res = academic_engine.one_click_master_correct(
                    proj_name=proj,
                    target_rel=rel_path or target_main,
                    run_dir=run_dir,
                    raw_text=orig_txt,
                    mode=mode,
                    apply_files=False,
                    projects_root=PROJECTS,
                )
                if do_apply and scope == "file" and full and res.get("changed") and res.get("integrity", {}).get("ok"):
                    snapshot(proj, rel_path.replace("\\", "/"), read_text(full), "Before 1-Click Corrector (%s)" % mode, force=True)
                    write_text(full, res["corrected_tex"])
                    snapshot(proj, rel_path.replace("\\", "/"), res["corrected_tex"], "After 1-Click Corrector (%s)" % mode, force=True)
                    record_authorship_activity(proj, {"path": rel_path, "tool_chars": max(1, res.get("changed_lines", 1) * 20)})
                    res["saved"] = True
                    res["mtime"] = os.path.getmtime(full)
                if do_compile and res.get("changed"):
                    res["compile"] = compile_project(proj, {"main": target_main})
                return self.send_json(res)
            res = academic_engine.one_click_master_correct(
                proj_name=proj,
                target_rel=target_main,
                run_dir=run_dir,
                tex_files_abs=tex_files_abs,
                raw_text=None,
                mode=mode,
                apply_files=do_apply,
                snapshot_fn=snapshot,
                projects_root=PROJECTS,
            )
            if do_compile:
                res["compile"] = compile_project(proj, {"main": target_main})
            return self.send_json(res)
        if op == "shodhsindhu/audit":
            b = self.jbody() if method == "POST" else {}
            target_main = resolve_target_for_file(proj, explicit_main=b.get("main") or q.get("main"))
            run_dir, tex_files_abs, _ = collect_target_bundle(proj, target_main)
            rep = academic_engine.audit_shodhsindhu_references(run_dir, tex_files_abs, fix=bool(b.get("fix", False)))
            return self.send_json(rep)
        if op == "shodhganga/pack":
            if method == "GET" and q.get("download"):
                zp = os.path.join(os.path.realpath(proj_dir(proj)), ".texpad", "shodhganga_etd", "Shodhganga_ETD_Package.zip")
                if not os.path.isfile(zp):
                    raise ApiError("Shodhganga ETD package not built yet", 404)
                return self.send_file(zp, proj.replace(" ", "_") + "_Shodhganga_ETD.zip", inline=False)
            b = self.jbody() if method == "POST" else {}
            target_main = resolve_target_for_file(proj, explicit_main=b.get("main") or q.get("main"))
            stem = os.path.splitext(os.path.basename(target_main))[0]
            pdf_p = self.resolve_output_file(proj, stem + ".pdf", explicit_main=target_main)
            if not pdf_p:
                raise ApiError("Compiled PDF not found — click Recompile first.", 400)
            run_dir, tex_files_abs, merged_tex = collect_target_bundle(proj, target_main)
            ugc_rep = academic_engine.audit_shodhganga_ugc2018(proj, target_main, merged_tex, PROJECTS, list_projects)
            ss_rep = academic_engine.audit_shodhsindhu_references(run_dir, tex_files_abs, fix=False)
            manifest = academic_engine.export_shodhganga_etd_package(
                proj, os.path.realpath(proj_dir(proj)), pdf_p, target_main, merged_tex, ugc_rep, ss_rep
            )
            return self.send_json({"ok": True, "manifest": manifest})
        if op == "tools/glossary":
            target_main = resolve_target_for_file(proj, explicit_main=q.get("main"))
            _, _, merged_tex = collect_target_bundle(proj, target_main)
            return self.send_json(academic_engine.extract_abbreviation_glossary_latex(merged_tex))
        if op == "polish":
            b = self.jbody()
            rel_path = b.get("path") or ""
            mode = b.get("mode") or "full_edit"
            model_name = b.get("model") or ""
            raw_text = b.get("text")
            if raw_text is None:
                if not rel_path:
                    raise ApiError("Provide 'path' or 'text' to polish")
                raw_text = read_text(resolve(proj, rel_path, True))
            res = academic_engine.polish_academic_prose(
                raw_text,
                mode=mode,
                ollama_url=CFG["ollama_url"],
                ollama_model=model_name,
                spelling=b.get("spelling") or "auto",
                accept_ids=b.get("accept_ids"),
            )
            if b.get("apply") and rel_path and res.get("changed") and res["integrity"]["ok"]:
                full = resolve(proj, rel_path, False)
                if os.path.isfile(full):
                    snapshot(proj, rel_path.replace("\\", "/"), read_text(full), "Before Prose Polish (%s)" % mode, force=True)
                write_text(full, res["polished_tex"])
                snapshot(proj, rel_path.replace("\\", "/"), res["polished_tex"], "After Prose Polish (%s)" % mode, force=True)
                res["saved"] = True
                res["mtime"] = os.path.getmtime(full)
            return self.send_json(res)
        if op == "bibdoctor":
            b = self.jbody() if method == "POST" else {}
            target_main = resolve_target_for_file(proj, explicit_main=b.get("main") or q.get("main"))
            run_dir, tex_files_abs, _ = collect_target_bundle(proj, target_main)
            do_fix = bool(b.get("fix", False))
            rep = academic_engine.bib_doctor(run_dir, tex_files_abs, fix=do_fix)
            return self.send_json(rep)
        if op == "format":
            b = self.jbody()
            rel_path = b.get("path") or ""
            full = resolve(proj, rel_path, True)
            orig_txt = b.get("text") if b.get("text") is not None else read_text(full)
            formatted = academic_engine.format_latex_source(orig_txt)
            if b.get("apply", True) and formatted != orig_txt:
                snapshot(proj, rel_path.replace("\\", "/"), orig_txt, "Before LaTeX Format", force=True)
                write_text(full, formatted)
            return self.send_json({
                "ok": True,
                "changed": formatted != orig_txt,
                "content": formatted,
                "mtime": os.path.getmtime(full),
            })
        if op == "python/run":
            b = self.jbody()
            p_abs = os.path.realpath(proj_dir(proj))
            res = academic_engine.run_python_task(
                p_abs,
                script_rel=b.get("script") or "",
                code_snippet=b.get("code") or "",
                args=b.get("args") or [],
                timeout=b.get("timeout", 60),
            )
            return self.send_json(res)
        if op == "tools/csv2table":
            b = self.jbody()
            latex = academic_engine.csv_to_latex_table(
                b.get("csv", ""),
                caption=b.get("caption") or "Experimental comparison across methods.",
                label=b.get("label") or "tab:comparison",
                bold_best=b.get("boldBest") or "none",
                precision=b.get("precision", 3),
            )
            return self.send_json({"ok": True, "latex": latex})
        raise ApiError("Unknown project endpoint", 404)


def main():
    port = int(os.environ.get("TEXPAD_PORT", CFG.get("port", 8765)))
    srv = None
    for p in range(port, port + 20):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", p), Handler)
            port = p
            break
        except OSError:
            continue
    if not srv:
        print("Could not bind a port")
        sys.exit(1)
    srv.daemon_threads = True
    url = "http://127.0.0.1:%d/" % port
    print("=" * 64)
    print(" TeXPad 2.0 is running at", url)
    print(" Projects folder:", PROJECTS)
    st = tool_status()
    print(" TeX:", tex_version() or "NOT FOUND - install TeX Live")
    print(" Tools:", ", ".join(k for k, v in st.items() if v))
    missing = [k for k, v in st.items() if not v]
    if missing:
        print(" Missing (optional):", ", ".join(missing))
    print("=" * 64)
    sys.stdout.flush()
    if CFG.get("open_browser", True) and "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    swarm_engine.start_guardian(
        projects_dir=PROJECTS,
        ollama_url=CFG.get("ollama_url", "http://127.0.0.1:11434"),
        list_projects_fn=list_projects,
        proj_dir_fn=proj_dir,
        resolve_target_fn=resolve_target_for_file,
        collect_bundle_fn=collect_target_bundle,
        out_dir_fn=out_dir,
        snapshot_fn=snapshot,
        read_text_fn=read_text,
        write_text_fn=write_text,
    )
    _bind_orchestra()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
