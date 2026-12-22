# SPDX-License-Identifier: MIT
"""cb_render.py — Self-contained interactive HTML renderer and GitHub Pages index generator."""

import base64
import hashlib
import fnmatch
import html
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import tempfile
import types

from cb_ast import (
    DEF_LINE_RE,
    PY_BUILTINS,
    PY_CONSTANTS,
    PY_KEYWORDS,
    TOKEN_RE,
    collect_def_spans,
    collect_global_meta,
    collect_python_files,
    collect_single_def_locals,
    collect_var_defs,
    extract_sources_from_html,
    slug,
)
from cb_ext import BookRefs
from cb_cpp import CPP_CONSTANTS, CPP_KEYWORDS, CPP_TOKEN_RE, is_cpp
from cb_layout import collect_layout
from cb_spec import book_sources, is_split, load_spec

ASSETS_DIR = pathlib.Path(__file__).resolve().parent / "assets"
# the data format book.js reads (boot.json "format"); a page and data of different formats stop
BOOK_FORMAT = 1
# what a site page loads from assets/ (book.js finds katex/ next to itself)
SITE_ASSETS = ("book.css", "tvlayout.js", "book.js")


def _version(obj) -> str:
    """A short content hash of JSON data (the ?v= of its URL, a fragment's v)."""
    return hashlib.sha1(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def _json(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def _embed(obj) -> str:
    """JSON for a <script type="application/json"> block: nothing in it closes the script."""
    return _json(obj).replace("</", "<\\/").replace("<!--", "\\u003c!--")


def _ext_tip(e: dict) -> dict:
    """What the tip of an external name shows (book.js showExtTip): the full entry goes to ext.json."""
    t = {k: e[k] for k in ("kind", "op", "src", "sig", "zh") if k in e}
    if e.get("doc"):
        t["doc"] = re.split(r"\n\s*\n", e["doc"], maxsplit=1)[0].strip()[:400]
    if e.get("code"):
        if e.get("doc") or e.get("zh"):
            t["has_code"] = True
        else:
            t["code"] = "\n".join(e["code"].split("\n")[:9])
    return t


def copy_assets(site: pathlib.Path):
    """site/assets/: book.css, tvlayout.js, book.js and KaTeX (its CSS naming the woff2 fonts only,
    the files there are)."""
    dst = site / "assets"
    if dst.exists():
        shutil.rmtree(dst)
    (dst / "katex" / "fonts").mkdir(parents=True)
    for name in SITE_ASSETS:
        shutil.copy2(ASSETS_DIR / name, dst / name)
    k = ASSETS_DIR / "katex"
    for name in ("katex.min.js", "LICENSE", "VERSION"):
        shutil.copy2(k / name, dst / "katex" / name)
    css = re.sub(
        r'(src:url\(fonts/KaTeX_[\w-]+\.woff2\) format\("woff2"\))(?:,url\([^)]*\) format\("[^"]*"\))*',
        r"\1",
        (k / "katex.min.css").read_text(encoding="utf-8"),
    )
    (dst / "katex" / "katex.min.css").write_text(css, encoding="utf-8")
    for f in (k / "fonts").glob("*.woff2"):
        shutil.copy2(f, dst / "katex" / "fonts" / f.name)


def _write_site_book(out: pathlib.Path, page_values: dict, boot: dict, frags: dict, refs: dict, ext: dict, book_dir, covered):
    """A book of the site in out/ (books/<name>/, emptied first): the page shell, data/, and the
    book's src/ and spec/ (for the noscript links and AIs reading the site)."""
    if out.exists():
        shutil.rmtree(out)
    (out / "data" / "files").mkdir(parents=True)
    for f in boot["files"]:
        (out / "data" / "files" / f"{f['slug']}.json").write_text(_json(frags[f["rel"]]), encoding="utf-8")
    (out / "data" / "refs.json").write_text(_json(refs), encoding="utf-8")
    (out / "data" / "ext.json").write_text(_json(ext), encoding="utf-8")
    (out / "data" / "boot.json").write_text(_json(boot), encoding="utf-8")
    links = []
    if book_dir is not None:
        for part in ("src", "spec"):
            if (pathlib.Path(book_dir) / part).is_dir():
                shutil.copytree(pathlib.Path(book_dir) / part, out / part)
        if (out / "spec" / "book.json").is_file():
            links.append("spec/book.json")
        if (out / "src").is_dir():
            links += [f"src/{f}" for f in covered]
    v = {name: hashlib.sha1((ASSETS_DIR / name).read_bytes()).hexdigest()[:10] for name in SITE_ASSETS}
    values = dict(page_values)
    values["__HEAD__"] = f'<link rel="stylesheet" href="../../assets/book.css?v={v["book.css"]}" />' + "".join(
        f'\n<link rel="alternate" type="{"application/json" if p.endswith(".json") else "text/plain"}" href="{html.escape(p)}" />'
        for p in links[:1]
    )
    values["__BODY_END__"] = (
        "<noscript><p>这本书要用 JavaScript 显示。它的源码与注释是普通文件：</p><ul>"
        + "".join(f'<li><a href="{html.escape(p)}">{html.escape(p)}</a></li>' for p in links)
        + "</ul></noscript>\n"
        + f'<script src="../../assets/tvlayout.js?v={v["tvlayout.js"]}"></script>\n'
        + f'<script src="../../assets/book.js?v={v["book.js"]}"></script>'
    )
    page = re.sub(r"__[A-Z][A-Z_]*__", lambda m: values.get(m.group(0), m.group(0)), (ASSETS_DIR / "book.html").read_text(encoding="utf-8"))
    (out / f"{out.name}_book.html").write_text(page, encoding="utf-8")


def _plain(html_s: str, limit: int = 0) -> str:
    """The text of an HTML snippet on one line (``limit``: cut there with an ellipsis); figures and
    algorithm blocks left out, formulas as their TeX."""
    text = re.sub(r"<svg\b.*?</svg>|<pre\b.*?</pre>|<[^>]+>", " ", html_s or "", flags=re.S)
    text = re.sub(r"\\[()\[\]]|\$\$", "", text)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    return text if not limit or len(text) <= limit else text[: limit - 1].rstrip() + "…"


# Formulas (\( \), \[ \], $$ $$) and algorithm blocks (<pre class="algo">) in the docs
MATH_RE = re.compile(r'\\\(|\\\[|\$\$|<pre class="algo"')


def _katex_assets() -> tuple:
    """KaTeX (assets/katex, MIT) for a page with formulas: its CSS, the woff2 fonts inlined as data
    URIs so the page stays one offline file, and its script."""
    kdir = ASSETS_DIR / "katex"

    def font(m):
        data = base64.b64encode((kdir / "fonts" / f"{m.group(1)}.woff2").read_bytes()).decode("ascii")
        return f'src:url(data:font/woff2;base64,{data}) format("woff2")'

    css = re.sub(
        r'src:url\(fonts/(KaTeX_[\w-]+)\.woff2\) format\("woff2"\)(?:,url\([^)]*\) format\("[^"]*"\))*',
        font,
        (kdir / "katex.min.css").read_text(encoding="utf-8"),
    )
    js = (kdir / "katex.min.js").read_text(encoding="utf-8").replace("</script", "<\\/script")
    return f"<style>{css}</style>", f"<script>{js}</script>"


def _legacy_roadmap(spec: dict) -> list:
    """The guided tree of a spec without ``roadmap``: the book's principles (with its
    overview figure and description) and a node per chapter, its intro as the doc at the top of
    the chapter's first file, its files below it."""
    chapters = [ch for ch in spec.get("chapters", []) if ch.get("files")]
    nodes = []
    if not chapters:
        return nodes
    prose = "".join(
        part for part in (
            f'<p>{spec["hero_desc"]}</p>' if spec.get("hero_desc") else "",
            spec.get("overview_svg") or "",
            spec.get("principles_html") or "",
        )
    )
    if prose:
        title = spec.get("principles_title") or "全局原理与核心流程"
        nodes.append({"at": chapters[0]["files"][0], "title": f"★ {title}", "doc": prose})
    for ch in chapters:
        nodes.append({
            "at": ch["files"][0],
            "title": f'{ch.get("num", "")} {ch.get("title", "")}'.strip(),
            "doc": ch.get("intro_html") or "",
            "children": [{"at": f, "title": f} for f in ch["files"]],
        })
    return nodes


def _triple_close(line: str, q: str) -> int:
    """Index just past the first unescaped closing triple quote q in line, or -1."""
    i = 0
    while (j := line.find(q, i)) >= 0:
        k = j
        while k > 0 and line[k - 1] == "\\":
            k -= 1
        if (j - k) % 2 == 0:
            return j + 3
        i = j + 1
    return -1


def render_book(book: pathlib.Path, out=None, site=None, strict=False):
    """Render books/<name>/ (spec/ or the old spec.json; sources from src/, an old book without it:
    those in its HTML) to one self-contained page (out) or into the site (site/books/<name>/; the
    site's assets/ are copy_assets'). Returns the spec it rendered."""
    book = pathlib.Path(book)
    if strict and is_split(book):
        from cb_check import check_book, print_report

        if print_report(book, check_book(book)):
            raise SystemExit("STRICT FAIL: check found errors")
    spec = load_spec(book)
    tmp_ctx = None
    if (book / "src").is_dir():
        src_root, all_rels = book_sources(book)
    else:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="codebook_src_")
        src_root = pathlib.Path(tmp_ctx.name)
        all_rels = extract_sources_from_html(book / f"{book.name}_book.html", src_root)
    args = types.SimpleNamespace(
        strict=strict, out=out, book=str(book), site_out=None if out else str(pathlib.Path(site) / "books" / book.name)
    )
    try:
        _render_with_root(args, src_root, all_rels, spec)
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()
    return spec


def default_site(book: pathlib.Path) -> pathlib.Path:
    """_site/ next to the books/ directory a book is in."""
    return pathlib.Path(book).resolve().parent.parent / "_site"


def cmd_render(args):
    tmp_ctx = None
    if getattr(args, "book", None):
        # a book directory: one page with --out, else into the site (--site, default _site/ next
        # to books/)
        book = pathlib.Path(args.book)
        site = None
        if not args.out:
            site = pathlib.Path(args.site) if args.site else default_site(book)
            copy_assets(site)
        render_book(book, args.out, site, args.strict)
        return
    if not args.spec or not args.out:
        raise SystemExit("render requires --book <dir>, or --spec <spec.json> and --out <book.html>")
    if args.src:
        src_root, all_rels = collect_python_files(pathlib.Path(args.src), args.follow_imports)
    elif args.from_html:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="codebook_src_")
        src_root = pathlib.Path(tmp_ctx.name)
        all_rels = extract_sources_from_html(pathlib.Path(args.from_html), src_root)
    else:
        raise SystemExit("render requires either --src <dir|file> or --from-html <book.html>")
    try:
        _render_with_root(args, src_root, all_rels)
    finally:
        if tmp_ctx is not None:
            tmp_ctx.cleanup()


def _render_with_root(args, src_root: pathlib.Path, all_rels: list[str], spec=None):
    if spec is None:
        spec = json.loads(pathlib.Path(args.spec).read_text(encoding="utf-8"))

    title = spec.get("title", f"深入剖析 {src_root.name}：全源码内嵌精读版")
    subtitle = spec.get("subtitle", "")
    badge = spec.get("badge") or spec.get("hero_badge") or "100% 离线全源码精读版"
    # The page shows one file at a time and no prose of its own: the book's overview and
    # design docs sit in the code, at the places of the guided tree (spec roadmap; a spec
    # without one: its principles and chapter intros, see _legacy_roadmap)
    chapters = spec.get("chapters", [])
    inline_notes = spec.get("inline_notes", {})
    func_docs = spec.get("func_docs", {})
    func_deep_dives = spec.get("func_deep_dives", {})
    mod_docs = spec.get("mod_docs", {})
    var_meta = spec.get("var_meta", {})
    file_var_overrides = spec.get("file_var_overrides", {})
    layout_svgs = spec.get("layout_svgs", {})
    # Thread-value layouts in concise form (CuTe TV and / or Gluon linear), drawn on demand by
    # tvlayout.js when a [[tv:name]] pill in a note, intro or deep dive is clicked, and in the hover
    # tip of a variable whose var_meta svgKey names one
    tv_layouts = spec.get("tv_layouts", {})
    tv_refs = re.findall(r"\[\[tv:([^\]|]+)", json.dumps(spec, ensure_ascii=False))
    tv_vars = [n for n, m in var_meta.items() if len(m) > 3 and m[3] in tv_layouts] + [
        f"{f}:{n}" for f, d in file_var_overrides.items() for n, m in d.items() if len(m) > 3 and m[3] in tv_layouts
    ]
    # The layouts of the memory instructions (codebook.py access, from FlyDSL IR dumps): one pill per
    # line and layout, drawn like tv_layouts (generated entries "@rel:line#k")
    access_layouts = spec.get("access_layouts", {})
    # Code text that links to a note: a regex per rule (its group "ref", else the whole match) in the
    # rule's files; hover shows the note at "ref" ("rel:line[:idx]"), a click jumps to its line
    token_rules = []
    for rule in spec.get("token_refs", []):
        pat = re.compile(rule["pattern"])
        files = rule.get("files", "*")
        files = [files] if isinstance(files, str) else list(files)
        attrs = "".join(
            f' data-{k}="{html.escape(str(rule[k]))}"' for k in ("display", "trigger", "click") if rule.get(k)
        )
        tag = f'<span class="ref-pill tok-ref" data-ref-loc="{html.escape(rule["ref"])}"{attrs}>'
        token_rules.append((files, pat, rule["ref"], tag))

    def token_ref_line(hl, line, rules):
        """Wrap the code text the rules match, piece by piece inside its text nodes (so tags stay
        nested; a match over several tokens gives one link per token)."""
        owner = {}
        for files, pat, ref, tag in rules:
            for m in pat.finditer(line):
                a, b = m.span("ref") if "ref" in pat.groupindex and m.group("ref") is not None else m.span()
                if a < b and not any(x in owner for x in range(a, b)):
                    stats["token_refs"] += 1
                    for x in range(a, b):
                        owner[x] = tag
        if not owner:
            return hl
        out, pos = [], 0
        for part in re.split(r"(<[^>]+>)", hl):
            if not part or part[0] == "<":
                out.append(part)
                continue
            text = html.unescape(part)
            i = 0
            while i < len(text):
                tag = owner.get(pos + i)
                j = i + 1
                while j < len(text) and owner.get(pos + j) == tag:
                    j += 1
                seg = html.escape(text[i:j])
                out.append(seg if tag is None else f"{tag}{seg}</span>")
                i = j
            pos += len(text)
        return "".join(out)

    acc_pills = {}
    if access_layouts:
        tv_layouts = dict(tv_layouts)
        for key, ents in access_layouts.items():
            for k, e in enumerate(ents):
                name = f"@{key}#{k}"
                what = {"load": "读", "store": "写", "atomic": "原子"}.get(e["op"], e["op"])
                where = "LDS" if e["space"] == "lds" else "HBM"
                ent = {"title": f"{where} {what} {e['bytes']} B/lane · {key}", "acc": e}
                if e.get("linear"):
                    ent["linear"] = e["linear"]
                tv_layouts[name] = ent
                short = {"load": "ld", "store": "st", "atomic": "atom"}.get(e["op"], e["op"])
                acc_pills.setdefault(key, []).append((name, f"{short}·{where} {e['bytes']}B", bool(e.get("linear"))))

    # Build call-site resolution indices
    file_funcs = {}
    global_funcs = {}
    for fkey, info in func_docs.items():
        rel, _, ln_s = fkey.rpartition("::")
        if not ln_s.isdigit():
            print(f"WARNING: func_docs key without a def line number is ignored: {fkey}")
            continue
        ln = int(ln_s)
        # the bare name a call site uses: after the last "." (Python) or "::" (C++)
        bare = re.split(r"::|\.", info["qname"])[-1]
        file_funcs.setdefault(rel, {}).setdefault(bare, []).append((ln, fkey))
        if info.get("kind") in ("def", "class") and bare not in global_funcs:
            global_funcs[bare] = fkey
    for fmap in file_funcs.values():
        for lst in fmap.values():
            lst.sort()

    def resolve_func_call(rel_path, lineno, bare_name, is_call):
        fmap = file_funcs.get(rel_path, {})
        if bare_name in fmap:
            cands = fmap[bare_name]
            best = cands[0][1]
            for ln, fk in cands:
                if ln <= lineno:
                    best = fk
                else:
                    break
            return best
        if bare_name in global_funcs and (is_call or bare_name not in var_meta):
            return global_funcs[bare_name]
        return ""

    file_var_defs, global_var_defs = collect_var_defs(src_root, all_rels)
    file_globals, all_globals = collect_global_meta(src_root, all_rels)
    local_defs = collect_single_def_locals(src_root, all_rels)
    # Layout bars: classes of per-lane values in the spec's layout_files ("*": all)
    layout_sel = spec.get("layout_files", [])
    layout_files = {r for r in all_rels if (layout_sel == "*" and not is_cpp(r)) or r in layout_sel}
    _, ly_marks, ly_xtok, ly_info, ly_lines = collect_layout(
        src_root, sorted(layout_files), spec.get("layout_rules")
    )
    # External tips: tokens naming what the book imports from outside it (spec ext_docs,
    # written by `codebook.py externals`); an alias entry {"see": path} uses that entry
    ext_docs = spec.get("ext_docs", {})
    ext_refs = BookRefs(src_root, all_rels, spec.get("package", "")) if ext_docs else None
    ext_tok = ext_refs.tok if ext_refs else {}
    ext_dec = ext_refs.dec if ext_refs else {}
    ext_used = {}

    def ext_span(path, rel_path, lineno, cls, txt, extra=""):
        key = ext_docs.get(path, {}).get("see", path)
        ext_used[key] = ext_docs.get(key, {})
        if ext_used[key].get("kind") == "module":
            cls += " xmod"
        stats["xtoks"] += 1
        rk = ("x::" + key, rel_path, lineno)
        if rk not in func_refs_seen:  # [file, line]: the page shows the line's text
            func_refs_seen.add(rk)
            func_refs.setdefault("x::" + key, []).append([rel_path, lineno])
        return f'<span class="{cls}" data-x="{html.escape(key)}"{extra}>{txt}</span>'

    # Enrich var_meta and file_var_overrides with AST-extracted module globals (type, value, def);
    # an entry [type, shape, meaning] has no figure (4th field None)
    def _pad4(v):
        v = list(v)
        return v + [None] * (4 - len(v)) if len(v) < 4 else v

    eff_var_meta = {k: _pad4(v) for k, v in var_meta.items()}
    eff_file_ovr = {rel: {k: _pad4(v) for k, v in ovr.items()} for rel, ovr in file_var_overrides.items()}

    def _enrich_entry(existing, g):
        if existing is not None:
            e = list(existing)
            while len(e) < 4:
                e.append(None)
            e.append(g["value"])
            e.append(f"global · {g['def']}")
            return e
        desc = g["comment"] or "模块级全局变量/常量。"
        return [g["type"], "global", desc, None, g["value"], f"global · {g['def']}"]

    for name, g in all_globals.items():
        eff_var_meta[name] = _enrich_entry(eff_var_meta.get(name), g)
    for rel, gmap in file_globals.items():
        for name, g in gmap.items():
            # Add file-specific override if this file defines a global that collides across files or has a file override
            if (rel in eff_file_ovr and name in eff_file_ovr[rel]) or all_globals[name]["def"] != g["def"]:
                base = eff_file_ovr.get(rel, {}).get(name) or var_meta.get(name)
                eff_file_ovr.setdefault(rel, {})[name] = _enrich_entry(base, g)

    var_meta = eff_var_meta
    file_var_overrides = eff_file_ovr

    def resolve_var_def(rel_path, lineno, name):
        """Return 'rel::def_lineno' for a variable reference, or '' if already on its def line or unknown."""
        fmap = file_var_defs.get(rel_path, {})
        if name in fmap:
            cands = fmap[name]
            best = cands[0]
            for ln in cands:
                if ln <= lineno:
                    best = ln
                else:
                    break
            return f"{rel_path}::{best}"
        if name in global_var_defs:
            return global_var_defs[name]
        return ""

    stats = {"fdefs": 0, "fcalls": 0, "vtoks": 0, "vsvgs": 0, "vjumps": 0, "notes": 0, "missed_notes": [], "xtoks": 0, "token_refs": 0, "docs": 0, "blocks": 0}
    func_refs = {}
    func_refs_seen = set()

    def highlight_line(line, rel_path, lineno, func_key):
        """Returns (html, open_q): open_q closes what the line leaves open for the next lines, a
        Python string's triple quote or the "*/" of a C / C++ block comment."""
        file_ovr = file_var_overrides.get(rel_path, {})
        cpp = is_cpp(rel_path)
        if cpp:
            token_re, keywords, constants = CPP_TOKEN_RE, CPP_KEYWORDS, CPP_CONSTANTS
            def_span = cpp_def_cols.get((rel_path, lineno))
        else:
            token_re, keywords, constants = TOKEN_RE, PY_KEYWORDS, PY_CONSTANTS
            dm = DEF_LINE_RE.match(line)
            def_span = dm.span(3) if dm else None
        out = []
        pos = 0
        open_q = None
        n_line = len(line)
        for m in token_re.finditer(line):
            if m.start() > pos:
                out.append(html.escape(line[pos : m.start()]))
            kind = m.lastgroup
            raw_tok = m.group()
            txt = html.escape(raw_tok)
            if func_key and m.span() == def_span:
                stats["fdefs"] += 1
                out.append(f'<span class="ftok fdef" data-f="{html.escape(func_key)}">{txt}</span>')
            elif kind == "comment":
                out.append(f'<span class="cm">{txt}</span>')
            elif kind == "comment_open":
                out.append(f'<span class="cm">{txt}</span>')
                open_q = "*/"
            elif kind == "string":
                out.append(f'<span class="str">{txt}</span>')
            elif kind == "string_open":
                out.append(f'<span class="str">{txt}</span>')
                open_q = raw_tok.lstrip("furbFURB")[:3]
            elif kind == "decorator":
                xp = ext_dec.get((rel_path, lineno))
                if xp:
                    out.append(ext_span(xp, rel_path, lineno, "dec xtok", txt))
                elif cpp:  # a preprocessor directive
                    out.append(f'<span class="kw">{txt}</span>')
                else:
                    out.append(f'<span class="dec">{txt}</span>')
            elif kind == "number":
                out.append(f'<span class="num">{txt}</span>')
            elif kind == "ident":
                if raw_tok in constants:
                    out.append(f'<span class="bi">{txt}</span>')
                elif raw_tok in keywords:
                    out.append(f'<span class="kw">{txt}</span>')
                else:
                    nxt = m.end()
                    while nxt < n_line and line[nxt] == " ":
                        nxt += 1
                    is_call = nxt < n_line and line[nxt] == "("
                    # a called name (function, method, class) and the name a def / class line
                    # defines get the function color
                    is_def = m.span() == def_span
                    fn = " fn" if is_call or is_def else ""
                    ly_attr = ' data-lyx="1"' if (rel_path, lineno, raw_tok) in ly_xtok else ""
                    xp = ext_tok.get((rel_path, lineno, m.start()))
                    if xp:
                        out.append(ext_span(xp, rel_path, lineno, "xtok" + fn, txt, ly_attr))
                        pos = m.end()
                        continue
                    ref_fk = ""
                    if is_call or (raw_tok not in file_ovr and raw_tok not in var_meta):
                        ref_fk = resolve_func_call(rel_path, lineno, raw_tok, is_call)
                    if ref_fk:
                        stats["fcalls"] += 1
                        rk = (ref_fk, rel_path, lineno)
                        if rk not in func_refs_seen:
                            func_refs_seen.add(rk)
                            func_refs.setdefault(ref_fk, []).append([rel_path, lineno, line.strip()[:110]])
                        out.append(f'<span class="ftok{fn}" data-f="{html.escape(ref_fk)}"{ly_attr}>{txt}</span>')
                    else:
                        vdef = resolve_var_def(rel_path, lineno, raw_tok)
                        is_vdef = bool(vdef and vdef == f"{rel_path}::{lineno}")
                        def_attr = f' data-def="{html.escape(vdef)}"' if vdef else ""
                        if vdef:
                            stats["vjumps"] += 1
                        if raw_tok in file_ovr:
                            vkey = f"{rel_path}::{raw_tok}"
                            has_svg = bool(file_ovr[raw_tok][3])
                            stats["vtoks"] += 1
                            if has_svg:
                                stats["vsvgs"] += 1
                            cls = ("vtok has-svg" if has_svg else "vtok") + fn
                            if is_vdef:
                                cls += " vdef"
                            out.append(f'<span class="{cls}" data-v="{html.escape(vkey)}"{def_attr}{ly_attr}>{txt}</span>')
                        elif raw_tok in var_meta:
                            has_svg = bool(var_meta[raw_tok][3])
                            stats["vtoks"] += 1
                            if has_svg:
                                stats["vsvgs"] += 1
                            cls = ("vtok has-svg" if has_svg else "vtok") + fn
                            if is_vdef:
                                cls += " vdef"
                            out.append(f'<span class="{cls}" data-v="{txt}"{def_attr}{ly_attr}>{txt}</span>')
                        elif vdef:
                            cls = ("jtok vdef" if is_vdef else "jtok") + fn
                            out.append(f'<span class="{cls}"{def_attr}{ly_attr}>{txt}</span>')
                        else:
                            # a builtin called by its bare name: not an attribute, not a name the
                            # book defines or imports (those took the branches above)
                            if is_call and not is_def and not cpp and raw_tok in PY_BUILTINS and line[m.start() - 1 : m.start()] != ".":
                                fn = " bi"
                            cls = f' class="{fn[1:]}"' if fn else ""
                            out.append(f'<span{cls}{ly_attr}>{txt}</span>' if cls or ly_attr else txt)
            pos = m.end()
        if pos < len(line):
            out.append(html.escape(line[pos:]))
        return "".join(out), open_q

    _note_ref_re = re.compile(r"\[\[([^\[\]]+)\]\]")
    short_notes = {}
    note_by_loc = {}
    stats["pill_notes"] = 0

    def _deep_pill_label(fkey: str) -> str:
        t = (func_deep_dives.get(fkey) or {}).get("title") or "精注"
        if "：" in t:
            t = t.split("：", 1)[1].strip() or t
        elif ": " in t:
            t = t.split(": ", 1)[1].strip() or t
        return t

    _html_tag_split_re = re.compile(r"(<[^>]+>)")

    def _compile_note_refs(text_html: str) -> str:
        """Replace [[file:line(:idx)(|label)(|k=v)...]] in HTML text nodes only (never inside tag attributes)."""
        if "[[" not in text_html:
            return text_html

        def repl(m):
            raw = m.group(1).strip()
            parts = [p.strip() for p in raw.split("|")]
            target = parts[0]
            if target.startswith("tv:") and target[3:].strip() in tv_layouts:
                name = target[3:].strip()
                label = next((p for p in parts[1:] if not re.match(r"[a-z_]+\s*=", p)), "") or tv_layouts[name].get("title") or name
                return f'<a class="tv-pill" href="javascript:void(0)" data-tv="{html.escape(name)}">▦ {html.escape(label)}</a>'
            if ":" not in target:
                return m.group(0)
            label = ""
            opts = {}
            for p in parts[1:]:
                if "=" in p:
                    k, v = p.split("=", 1)
                    opts[k.strip().lower()] = v.strip().lower()
                elif not label:
                    label = p
            nid = note_by_loc.get(target)
            if not nid and target.count(":") == 1:
                nid = note_by_loc.get(f"{target}:0")
            if not nid:
                return m.group(0)
            if not label:
                label = short_notes[nid][0]
            disp = opts.get("display", "float")
            trig = opts.get("trigger", "both")
            clk = opts.get("click", "jump")
            return (
                f'<a class="ref-pill" href="javascript:void(0)" data-ref-note="{html.escape(nid)}" '
                f'data-ref-loc="{html.escape(target)}" data-display="{html.escape(disp)}" '
                f'data-trigger="{html.escape(trig)}" data-click="{html.escape(clk)}">'
                f'↗ {html.escape(label)}</a>'
            )

        segs = _html_tag_split_re.split(text_html)
        for idx_s in range(0, len(segs), 2):
            if "[[" in segs[idx_s]:
                segs[idx_s] = _note_ref_re.sub(repl, segs[idx_s])
        return "".join(segs)

    # ---- The guided tree (spec roadmap), its design docs in the code, folds, block notes ----
    covered = [f for ch in chapters for f in ch["files"]]
    covered = list(dict.fromkeys(covered))
    file_text = {rel: (src_root / rel).read_text(encoding="utf-8") for rel in all_rels}
    file_nlines = {rel: len(t.splitlines()) for rel, t in file_text.items()}
    def_spans, import_runs = collect_def_spans(src_root, all_rels)
    span_at = {(rel, s["line"]): s for rel, ss in def_spans.items() for s in ss}
    # C / C++: where each def's name sits on its line (highlight_line marks it as the def)
    cpp_def_cols = {(rel, s["line"]): (s["col"], s["colend"]) for rel, ss in def_spans.items() for s in ss if "col" in s}
    legacy = "roadmap" not in spec
    roadmap = _legacy_roadmap(spec) if legacy else (spec.get("roadmap") or [])
    helpers = spec.get("helpers", [])

    def locate(at):
        """(rel, line, start, end) of a location: "rel" (the file, line 0) or "rel::line" (a
        def: from its first decorator to its end; another line: to the end of the def around
        it); None if there is no such place."""
        rel, sep, ln_s = (at or "").partition("::")
        n = file_nlines.get(rel)
        if n is None:
            return None
        if not sep:
            return rel, 0, 1, n
        if not ln_s.isdigit() or not 1 <= int(ln_s) <= n:
            return None
        ln = int(ln_s)
        s = span_at.get((rel, ln))
        if s:
            return rel, ln, s["start"], s["end"]
        around = [s["end"] for s in def_spans.get(rel, []) if s["start"] <= ln <= s["end"]]
        return rel, ln, ln, min(around, default=n)

    def short_title(t):
        return re.split(r"[：:]", t, maxsplit=1)[0].strip() or t

    nodes, bad_nodes = [], []

    def add_nodes(items, parent, depth):
        ids = []
        for item in items:
            nid = f"n{len(nodes)}"
            at = item.get("at") or ""
            loc = locate(at) if at else None
            if at and loc is None:
                bad_nodes.append(at)
            title = item.get("title") or (func_docs.get(at, {}).get("qname") if "::" in at else at) or at
            node = {"id": nid, "at": at, "loc": loc, "title": title, "doc": item.get("doc") or "",
                    "parent": parent, "depth": depth, "kids": []}
            nodes.append(node)
            node["kids"] = add_nodes(item.get("children") or [], nid, depth + 1)
            ids.append(nid)
        return ids

    top_ids = add_nodes(roadmap, None, 0)
    node_by_id = {n["id"]: n for n in nodes}

    def first_loc(n):
        """A node's place: its own, else (a group) its first placed descendant's."""
        if n["loc"]:
            return n["loc"]
        for k in n["kids"]:
            loc = first_loc(node_by_id[k])
            if loc:
                return loc
        return None

    # a node without a doc whose place has a doc elsewhere in the tree is a reference to it
    doc_places = {n["loc"][:2] for n in nodes if n["loc"] and n["doc"]}
    canon = {}
    for n in nodes:
        n["ref"] = bool(n["loc"] and not n["doc"] and n["loc"][:2] in doc_places)
        if n["loc"] and not n["ref"]:
            canon.setdefault(n["loc"][:2], n["id"])
    # design docs (cards) before their line: a def's first decorator line, a file's line 1
    cards = {}
    for n in nodes:
        loc = first_loc(n) if n["doc"] else None
        if loc:
            cards.setdefault((loc[0], loc[2]), []).append(n["id"])
    node_lines = {}
    for n in nodes:
        if n["loc"] and n["loc"][1]:
            node_lines.setdefault(n["loc"][0], []).append(n["loc"][1])
    helper_at, bad_helpers = {}, []
    for i, h in enumerate(helpers):
        at = h.get("at") or ""
        rel, _, ln_s = at.partition("::")
        if ln_s.isdigit() and (rel, int(ln_s)) in span_at:
            helper_at[at] = i
        else:
            bad_helpers.append(at)
    # Folds (books with a roadmap): every def or class the tree does not pass through, its
    # body behind a capsule on its signature's last line; runs of imports likewise
    folds = {}
    if not legacy:
        for rel, ss in def_spans.items():
            inside = node_lines.get(rel, [])
            for s in ss:
                if s["end"] - s["head"] < 2 or (rel, s["line"]) in canon:
                    continue
                if any(s["start"] <= x <= s["end"] for x in inside):
                    continue
                folds.setdefault(rel, []).append({"head": s["head"], "a": s["head"] + 1, "b": s["end"], "key": s["key"]})
        for rel, runs in import_runs.items():
            for a, b in runs:
                if b - a >= 2:
                    folds.setdefault(rel, []).append({"head": a, "a": a + 1, "b": b, "key": None})
    # Block notes: a note on a range of lines, its summary row above the range
    bnotes, bad_blocks = {}, []
    for rel, items in spec.get("block_notes", {}).items():
        for i, it in enumerate(items):
            ab = it.get("lines") or []
            n = file_nlines.get(rel)
            if n is None or len(ab) != 2 or not 1 <= ab[0] <= ab[1] <= n:
                bad_blocks.append(f"{rel}#{i} {ab}")
                continue
            bnotes.setdefault(rel, {}).setdefault(ab[0], []).append((i, ab[0], ab[1], it.get("title") or "", it.get("html") or ""))
    # HTML compiled after every file is rendered (note refs may point forward)
    deferred = {}

    def defer(key, html_s):
        deferred[key] = html_s
        return f"\x00{key}\x00"

    def gutter(rel_path):
        """Empty cells as wide as a code line's gutter (rows that are not code)."""
        return (
            '<span class="ask-pad"></span><span class="add-note-pad"></span><span class="ln"></span>'
            + ('<span class="ly-mark"></span>' if rel_path in layout_files else "")
            + '<span class="fdoc-pad"></span>'
        )

    def indent_of(line):
        return min(len(line) - len(line.lstrip(" ")), 16)

    def doc_card(n, rel_path, indent):
        crumbs, p = [], n["parent"]
        while p is not None:
            crumbs.append(f'<a class="doc-crumb" data-goto-node="{p}">{html.escape(short_title(node_by_id[p]["title"]))}</a>')
            p = node_by_id[p]["parent"]
        crumbs.reverse()
        nxt = "".join(
            f'<a class="doc-go" data-goto-node="{k}">{html.escape(short_title(node_by_id[k]["title"]))}</a>'
            for k in n["kids"]
        )
        # the card of a def is also its reference (what its tip shows elsewhere): its parameters and
        # return value, folded under their names, and its uses
        fkey = n["at"] if n["at"] in func_docs else ""
        fd = func_docs.get(fkey) or {}
        params = [(list(p) + ["", "", ""])[:3] for p in fd.get("params") or []]
        sig = ""
        if params or fd.get("ret"):
            rows = "".join(
                f'<div class="ft-param-row"><span class="ft-pname">{html.escape(str(pn))}</span>'
                f'<span class="ft-ptype">{html.escape(str(pt))}</span><span class="ft-pdesc">{html.escape(str(pd))}</span></div>'
                for pn, pt, pd in params
            )
            ret = f'<div class="ft-ret">→ 返回: {html.escape(str(fd["ret"]))}</div>' if fd.get("ret") else ""
            # first in the card, open when an algorithm below names them
            opened = " open" if '<pre class="algo"' in n["doc"] else ""
            sig = (
                f'<details class="doc-sig"{opened}>'
                f'<summary><span class="doc-sig-k">{f"参数 {len(params)}" if params else "返回值"}</span>'
                f'<span class="doc-sig-names">{html.escape(" · ".join(str(p[0]) for p in params))}</span></summary>'
                + (f'<div class="ft-params">{rows}</div>' if rows else "") + f"{ret}</details>"
            )
        refs = f'<a class="doc-refs" data-f="{html.escape(fkey)}" title="全部引用 / 调用位置">🔍</a>' if fkey else ""
        stats["docs"] += 1
        return (
            f'<div class="doc-row" id="doc-{n["id"]}" data-node="{n["id"]}"' + (f' data-f="{html.escape(fkey)}"' if fkey else "") + ">"
            f'{gutter(rel_path)}<span class="ind">{" " * indent}</span>'
            f'<div class="doc-card"><div class="doc-head" title="点击收起 / 展开这段设计说明">'
            f'<span class="doc-caret"></span><span class="doc-crumbs">{" › ".join(crumbs)}{" › " if crumbs else ""}</span>'
            f'<span class="doc-title">{html.escape(n["title"])}</span>{refs}</div>'
            f'{sig}<div class="doc-body">{defer("D" + n["id"], n["doc"])}</div>'
            + (f'<div class="doc-next"><span class="doc-next-k">继续阅读</span>{nxt}</div>' if nxt else "")
            + "</div></div>"
        )

    def bn_row(rel_path, item, lines):
        i, a, b, title, body = item
        stats["blocks"] += 1
        # the note, and the tint of its lines, start at the leftmost code column of the range
        ind = min((len(t) - len(t.lstrip(" ")) for t in lines[a - 1:b] if t.strip()), default=0)
        return (
            f'<div class="bn-row" data-bn="{html.escape(rel_path)}#{i}" data-from="{a}" data-to="{b}" data-ind="{ind}">'
            f'{gutter(rel_path)}<span class="ind">{" " * min(ind, 16)}</span><div class="bn-card">'
            f'<div class="bn-head"><span class="bn-title">{html.escape(title)}</span>'
            f'<span class="bn-span">L{a}–{b}</span></div>'
            f'<div class="bn-body">{defer(f"B{rel_path}#{i}", body)}</div><span class="bn-range"></span></div></div>'
        )

    def fold_pill(rel_path, f):
        n = f["b"] - f["a"] + 1
        fid = f"fold-{slug(rel_path)}-{f['head']}"
        if f["key"] is None:
            return fid, f'<span class="fold-pill" data-fold="{fid}" data-kind="import">⋯ {n} 行 import</span>'
        hi = helper_at.get(f["key"])
        summary = _plain(helpers[hi].get("note", ""), 30) if hi is not None else _plain(func_docs.get(f["key"], {}).get("summary", ""), 30)
        hattr = f' data-helper="{hi}"' if hi is not None else ""
        return fid, (
            f'<span class="fold-pill" data-fold="{fid}" data-fkey="{html.escape(f["key"])}"{hattr}>'
            f'<span class="fold-n">⋯ {n} 行</span>' + (f'<span class="fold-sum">{html.escape(summary)}</span>' if summary else "") + "</span>"
        )

    def render_file(rel_path):
        lines = file_text[rel_path].splitlines()
        annots = inline_notes.get(rel_path, [])
        file_rules = [r for r in token_rules if any(fnmatch.fnmatch(rel_path, f) for f in r[0])]
        # a note's line: {line, needle, title, body, display / trigger / click} (cb_spec), or
        # [needle, title, body, opts] of an old spec: the first line holding needle
        pill_map = {}
        used = set()
        for ai, entry in enumerate(annots):
            if isinstance(entry, dict):
                needle, ntitle, nbody = entry.get("needle", ""), entry.get("title", ""), entry.get("body", "")
                nopts = {k: v for k, v in entry.items() if k not in ("line", "needle", "title", "body")}
                ln = entry.get("line")
                idx = ln - 1 if isinstance(ln, int) and 1 <= ln <= len(lines) else None
            else:
                needle, ntitle, nbody = entry[0], entry[1], entry[2]
                nopts = dict(entry[3]) if len(entry) > 3 and isinstance(entry[3], dict) else {}
                idx = next((j for j, line in enumerate(lines) if needle in line), None)
            if nopts.get("display") == "static":
                nopts.pop("display", None)
            if idx is None:
                stats["missed_notes"].append((rel_path, needle))
                continue
            pill_map.setdefault(idx, []).append((needle, ntitle, nbody, nopts))
            used.add(ai)

        fslug = slug(rel_path)
        func_cnt = 0
        rows_html = []
        if rel_path in mod_docs:
            rows_html.append(
                f'<div class="mod-row">{gutter(rel_path)}<div class="mod-card"><span class="mod-k">模块</span>'
                f'{html.escape(mod_docs[rel_path])}</div></div>'
            )
        file_folds = folds.get(rel_path, [])
        opens, closes, heads = {}, {}, {}
        for f in sorted(file_folds, key=lambda f: (f["a"], -f["b"])):
            opens.setdefault(f["a"], []).append(f)
        for f in sorted(file_folds, key=lambda f: -f["a"]):
            closes.setdefault(f["b"], []).append(f)
        for f in file_folds:
            heads[f["head"]] = f
        file_bnotes = bnotes.get(rel_path, {})
        open_q = None  # triple quote of a string still open from earlier lines
        for i, line in enumerate(lines, start=1):
            for f in opens.get(i, []):
                rows_html.append(f'<div class="fold" id="fold-{fslug}-{f["head"]}">')
            for nid in cards.get((rel_path, i), []):
                n = node_by_id[nid]
                ind_line = lines[n["loc"][1] - 1] if n["loc"] and n["loc"][1] and n["loc"][0] == rel_path else line
                rows_html.append(doc_card(n, rel_path, indent_of(ind_line)))
            for item in file_bnotes.get(i, []):
                rows_html.append(bn_row(rel_path, item, lines))
            loc_idx = 0
            fkey = f"{rel_path}::{i}"
            has_func = fkey in func_docs
            has_deep = fkey in func_deep_dives
            if has_func:
                func_cnt += 1
            if open_q:
                # a Python string or a C / C++ block comment still open from earlier lines
                if open_q == "*/":
                    j = line.find("*/")
                    close, cls = (j + 2 if j >= 0 else -1), "cm"
                else:
                    close, cls = _triple_close(line, open_q), "str"
                if close < 0:
                    hl = f'<span class="{cls}">{html.escape(line)}</span>' if line else ""
                else:
                    rest_hl, open_q = highlight_line(line[close:], rel_path, i, "")
                    hl = f'<span class="{cls}">{html.escape(line[:close])}</span>' + rest_hl
            else:
                hl, open_q = highlight_line(line, rel_path, i, fkey if has_func else "")
            if file_rules and line:
                hl = token_ref_line(hl, line, file_rules)
            hl = hl or "&nbsp;"
            fbadge = (
                f'<span class="fdoc-pin ftok" data-f="{html.escape(fkey)}">ƒ</span>'
                if has_func
                else '<span class="fdoc-pad"></span>'
            )
            note_pills_parts = []
            if has_deep:
                stats["notes"] += 1
                stats["pill_notes"] += 1
                deep_obj = func_deep_dives[fkey]
                dlabel = _deep_pill_label(fkey)
                dsub = (deep_obj.get("subtitle") or "").strip()
                dhtml = deep_obj.get("html") or ""
                if dsub:
                    dhtml = f'<div class="nb-annot-sub">{html.escape(dsub)}</div>' + dhtml
                loc_str = f"{rel_path}:{i}:{loc_idx}"
                dnid = f"d::{fkey}"
                short_notes[dnid] = [dlabel, dhtml, fkey, {}, "", loc_str]
                note_by_loc[loc_str] = dnid
                if loc_idx == 0:
                    note_by_loc[f"{rel_path}:{i}"] = dnid
                loc_idx += 1
                note_pills_parts.append(f'<span class="note-pill" data-note="{html.escape(dnid)}">▸ {html.escape(dlabel)}</span>')
            if (i - 1) in pill_map:
                for needle, ititle, ibody, iopts in pill_map[i - 1]:
                    stats["notes"] += 1
                    stats["pill_notes"] += 1
                    loc_str = f"{rel_path}:{i}:{loc_idx}"
                    nid = f"n{stats['pill_notes']}"
                    short_notes[nid] = [ititle, ibody, fkey, iopts, needle, loc_str]
                    note_by_loc[loc_str] = nid
                    if loc_idx == 0:
                        note_by_loc[f"{rel_path}:{i}"] = nid
                    loc_idx += 1
                    disp_attr = f' data-display="{html.escape(iopts["display"])}"' if iopts.get("display") else ""
                    trig_attr = f' data-trigger="{html.escape(iopts["trigger"])}"' if iopts.get("trigger") else ""
                    clk_attr = f' data-click="{html.escape(iopts["click"])}"' if iopts.get("click") else ""
                    is_title_only = not (ibody and ibody.strip())
                    cls = "note-pill title-only" if is_title_only else "note-pill"
                    prefix = "" if is_title_only else "▸ "
                    mini_tools = (
                        f'<span class="npill-mini-tools nb-edit-only">'
                        f'<button class="npill-mini-btn" data-edit-note="{nid}" title="编辑此精注">✏️</button>'
                        f'<button class="npill-mini-btn nb-tool-del" data-del-note="{nid}" title="删除此精注">🗑</button>'
                        f'</span>'
                        if is_title_only
                        else ""
                    )
                    note_pills_parts.append(
                        f'<span class="{cls}" data-note="{nid}"{disp_attr}{trig_attr}{clk_attr}>{prefix}{html.escape(ititle)}{mini_tools}</span>'
                    )
            note_pills_html = "".join(note_pills_parts) + "".join(
                f'<span class="tv-pill acc-pill{"" if drawn else " acc-nolay"}" data-tv="{html.escape(nm)}">{html.escape(lab)}</span>'
                for nm, lab, drawn in acc_pills.get(f"{rel_path}:{i}", [])
            )
            if i in heads:
                note_pills_html += fold_pill(rel_path, heads[i])[1]
            # the gutter: a blank cell (rows have the same, gutter()), ＋ (serve: a note of one's own), line number
            lead = (
                '<span class="ask-pad"></span>'
                f'<span class="add-note-btn" data-add-note="{html.escape(rel_path)}::{i}" title="在此行手动新增精注">＋</span>'
            )
            ly_mark = ly_div = ""
            if rel_path in layout_files:
                mk = ly_marks.get((rel_path, i), {})
                dot = (
                    f'<span class="ly-dot" data-ly="{mk["birth"]}" title="一类 layout 的起点：点击加亮这一类的行（再点或 Esc 取消）">●</span>'
                    if "birth" in mk else ""
                )
                xs = '<span class="ly-x">⇄</span>' if mk.get("cross") else ""
                ly_mark = f'<span class="ly-mark">{dot}{xs}</span>'
                labs = ly_lines.get((rel_path, i), [])
                ly_div = "".join(f' data-lyl{"2" if j else ""}="{lab}"' for j, lab in enumerate(labs[:2]))
                if mk.get("cross"):
                    ly_div += ' data-lyxl="1"'
            rows_html.append(
                f'<div class="code-line" id="L-{fslug}-{i}"{ly_div}>{lead}<span class="ln">{i}</span>{ly_mark}{fbadge}<span class="lc">{hl}</span>{note_pills_html}</div>'
            )
            for _f in closes.get(i, []):
                rows_html.append("</div>")

        meta = {
            "rel": rel_path, "slug": fslug, "lines": len(lines), "funcs": func_cnt, "notes": len(used),
            "ly": rel_path in layout_files, "mod": rel_path in mod_docs,
            "folds": len(file_folds), "blocks": sum(len(v) for v in file_bnotes.values()),
        }
        view = (
            f'<section class="file-view src-cell{" has-ly" if rel_path in layout_files else ""}" id="{fslug}" '
            f'data-rel="{html.escape(rel_path)}"><div class="src-body">{"".join(rows_html)}</div></section>'
        )
        return view, meta

    missing_files = sorted(set(all_rels) - set(covered))
    if missing_files and args.strict:
        raise SystemExit(f"STRICT FAIL: uncovered source files: {missing_files}")
    # an algorithm's procedure jumps to its symbol's place
    bad_syms = [f"{k}: {v['at']}" for k, v in (spec.get("symbols") or {}).items() if v.get("at") and not locate(v["at"])]
    if args.strict and (bad_nodes or bad_helpers or bad_blocks or bad_syms):
        raise SystemExit(
            "STRICT FAIL: roadmap places " + repr(bad_nodes) + ", helpers " + repr(bad_helpers)
            + ", block notes " + repr(bad_blocks) + ", symbols " + repr(bad_syms) + " name no def / line of the book"
        )

    views, file_meta = {}, []
    ch_of = {}
    for ch in chapters:
        for f in ch["files"]:
            ch_of.setdefault(f, ch)
    for f in covered:
        views[f], m = render_file(f)
        m["ch"] = ch_of[f].get("num", "")
        file_meta.append(m)
    total_lines = sum(file_nlines[f] for f in covered)

    # Second pass: docs, block notes and helper notes with their [[file:line(:idx)|...]] refs
    # compiled now that every note has its id (short_notes keeps raw [[...]] for the editor)
    def fill(text):
        return re.sub(r"\x00([^\x00]+)\x00", lambda m: _compile_note_refs(deferred[m.group(1)]), text)

    # Sidebar: the guided tree (roadmap, then the helpers) and the files by chapter, as the rows of
    # a VS Code explorer: --d is a row's depth (its indent), and every node starts closed but a lone
    # root, which shows its children as a workspace folder shows its entries
    def tree_html(ids):
        out = ['<ul class="rm-list">']
        for nid in ids:
            n = node_by_id[nid]
            loc = first_loc(n)
            where = (f"{loc[0]}:{loc[1]}" if loc[1] else loc[0]) if loc else ""
            name, _, desc = n["title"].partition("：")
            label = f'<span class="rm-name">{html.escape(name)}</span>' + (f'<span class="rm-desc">{html.escape(desc)}</span>' if desc else "")
            lone_root = n["depth"] == 0 and len(top_ids) == 1
            cls = "rm-node" + (" has-kids" if n["kids"] else "") + (" open" if lone_root and n["kids"] else "") + (" rm-ref" if n["ref"] else "")
            out.append(
                f'<li class="{cls}" data-node="{nid}" style="--d:{n["depth"]}"><div class="rm-row"><span class="rm-caret"></span>'
                f'<a class="rm-link" data-goto-node="{nid}" title="{html.escape(where)}">{label}</a></div>'
                + (tree_html(n["kids"]) if n["kids"] else "") + "</li>"
            )
        out.append("</ul>")
        return "".join(out)

    helper_items = []
    helper_meta = []
    for i, h in enumerate(helpers):
        if h.get("at") not in helper_at:
            continue
        rel, _, ln_s = h["at"].partition("::")
        s = span_at[(rel, int(ln_s))]
        helper_meta.append({"at": h["at"], "name": s["qname"], "note": _compile_note_refs(h.get("note") or "")})
        bare = re.split(r"::|\.", s["qname"])[-1]
        helper_items.append(
            f'<li class="rm-helper" data-helper="{i}" style="--d:1"><div class="rm-row"><span class="rm-caret"></span>'
            f'<a class="rm-link" data-goto-helper="{i}"><span class="rm-name">{html.escape(bare)}</span>'
            f'<span class="rm-desc">{html.escape(_plain(h.get("note", ""), 40))}</span></a></div></li>'
        )
    toc_tree = tree_html(top_ids) if top_ids else ""
    if helper_items:
        toc_tree += (
            '<ul class="rm-list rm-helpers"><li class="rm-node has-kids rm-hroot" style="--d:0"><div class="rm-row"><span class="rm-caret"></span>'
            f'<a class="rm-link rm-htitle"><span class="rm-name">🧰 辅助 / 公共小函数</span></a><span class="rm-count">{len(helper_items)}</span></div>'
            f'<ul class="rm-list">{"".join(helper_items)}</ul></li></ul>'
        )
    toc_files = ['<ul class="rm-list fl-tree">']
    for ch in chapters:
        items = []
        for f in ch["files"]:
            fdir, _, base = f.rpartition("/")
            items.append(
                f'<li style="--d:1"><a class="rm-row fl-item" data-file="{html.escape(f)}" title="{html.escape(f)}"><span class="rm-caret"></span>'
                f'<span class="rm-link"><span class="rm-name">{html.escape(base)}</span>'
                + (f'<span class="rm-desc">{html.escape(fdir)}</span>' if fdir else "")
                + f'</span><span class="fl-n">{file_nlines[f]}</span></a></li>'
            )
        toc_files.append(
            f'<li class="rm-node has-kids fl-chn" style="--d:0"><div class="rm-row"><span class="rm-caret"></span>'
            f'<span class="rm-link fl-ch"><span class="toc-num">{html.escape(ch.get("num", ""))}</span>'
            f'<span class="rm-name">{html.escape(ch.get("title", ""))}</span></span><span class="rm-count">{len(ch["files"])}</span></div>'
            f'<ul class="rm-list">{"".join(items)}</ul></li>'
        )
    toc_files.append("</ul>")
    tree_meta = {
        n["id"]: {
            "rel": n["loc"][0] if n["loc"] else "", "line": n["loc"][1] if n["loc"] else 0,
            "start": n["loc"][2] if n["loc"] else 0, "end": n["loc"][3] if n["loc"] else 0,
            "title": n["title"], "parent": n["parent"], "kids": n["kids"], "ref": n["ref"],
            "card": bool(n["doc"]), "go": list(first_loc(n) or ())[:2], "sum": _plain(n["doc"], 150),
        }
        for n in nodes
    }

    if not subtitle:
        subtitle = f"{len(covered)} 文件 · {total_lines:,} 行 · {len(func_docs)} 函数悬浮注"

    merged_vars = {k: list(v) for k, v in var_meta.items()}
    for rel, ovr in file_var_overrides.items():
        for k, v in ovr.items():
            merged_vars[f"{rel}::{k}"] = list(v)

    # ---- The page's data (book.js): boot (all the tables a page needs when it opens), a fragment
    # per file (its view's HTML, its locals), refs (every use, with its line's text) and ext (the
    # external names in full; boot has their tips)
    file_math = dict.fromkeys(covered, False)  # KaTeX for formulas / algorithms in its docs or block notes
    for n in nodes:
        loc = first_loc(n) if n["doc"] else None
        if loc and loc[0] in file_math and MATH_RE.search(n["doc"]):
            file_math[loc[0]] = True
    for rel, by_line in bnotes.items():
        if rel in file_math and any(MATH_RE.search(it[4] or "") for its in by_line.values() for it in its):
            file_math[rel] = True
    local_by_file = {}
    for k, v in local_defs.items():
        local_by_file.setdefault(k.split("::", 1)[0], {})[k] = v
    frags = {}
    for m in file_meta:
        f = m["rel"]
        frag = {"html": fill(views[f]), "local_defs": local_by_file.get(f, {}), "math": file_math[f]}
        m["v"] = frag["v"] = _version(frag)
        m["math"] = file_math[f]
        frags[f] = frag
    file_lines = {}
    for lst in func_refs.values():
        for r in lst:
            if len(r) == 2:  # an external name's use: the line's text too
                ls = file_lines.get(r[0]) or file_lines.setdefault(r[0], file_text.get(r[0], "").splitlines())
                r.append(ls[r[1] - 1].strip()[:110] if 0 < r[1] <= len(ls) else "")
    ext_full = {k: {f: v for f, v in e.items() if f != "uses"} for k, e in sorted(ext_used.items()) if e}
    boot = {
        "format": BOOK_FORMAT,
        "python": platform.python_version(),  # ast.unparse output depends on it
        "title": title,
        "badge": badge,
        "subtitle": subtitle,
        "toc_tree": toc_tree,
        "toc_files": "".join(toc_files),
        "files": file_meta,
        "tree": {"top": top_ids, "nodes": tree_meta},
        # a helper's note that is its def's summary is left out (book.js: helperNote)
        "helpers": [
            {k: v for k, v in h.items() if not (k == "note" and v == (func_docs.get(h["at"]) or {}).get("summary"))}
            for h in helper_meta
        ],
        "func_docs": func_docs,
        "var_meta": merged_vars,
        "symbols": spec.get("symbols") or {},
        "tv_layouts": tv_layouts,
        "layout_svgs": layout_svgs,
        "short_notes": short_notes,
        "note_by_loc": note_by_loc,
        "mod_docs": mod_docs,
        "ly_info": {k: {"color": v["color"]} for k, v in ly_info.items()},
        "ext": {k: _ext_tip(e) for k, e in ext_full.items()},
        "ref_counts": {k: len(v) for k, v in func_refs.items()},
        "qa_threads": spec.get("qa_threads") or [],
        "refs_v": _version(func_refs),
        "ext_v": _version(ext_full),
    }
    page_values = {
        "__TITLE__": html.escape(title),
        "__BADGE__": html.escape(badge),
        "__SUBTITLE__": html.escape(subtitle),
        "__FILE_COUNT__": str(len(covered)),
    }
    site_out = getattr(args, "site_out", None)
    if site_out:
        out_path = pathlib.Path(site_out)
        _write_site_book(out_path, page_values, boot, frags, func_refs, ext_full, getattr(args, "book", None), covered)
        size = sum(p.stat().st_size for p in (out_path / "data").rglob("*") if p.is_file())
        where = f"{out_path}/ (data {size / 1024:.1f} KiB, boot {(out_path / 'data' / 'boot.json').stat().st_size / 1024:.1f} KiB)"
    else:
        # KaTeX only for a book whose docs or block notes write formulas or algorithms
        uses_math = any(
            MATH_RE.search(t or "")
            for t in [n["doc"] for n in nodes] + [it[4] for by_line in bnotes.values() for its in by_line.values() for it in its]
        )
        katex_css, katex_js = _katex_assets() if uses_math else ("", "")
        css = (ASSETS_DIR / "book.css").read_text(encoding="utf-8")
        js = (ASSETS_DIR / "tvlayout.js").read_text(encoding="utf-8") + "\n" + (ASSETS_DIR / "book.js").read_text(encoding="utf-8")
        page_values["__HEAD__"] = f"<style>\n{css}</style>\n{katex_css}"
        page_values["__BODY_END__"] = (
            "".join(
                f'<script type="application/json" data-cb-file="{m["slug"]}">{_embed(frags[m["rel"]])}</script>\n'
                for m in file_meta
            )
            + f'<script type="application/json" id="cb-boot">{_embed(boot)}</script>\n'
            + f'<script type="application/json" id="cb-refs">{_embed(func_refs)}</script>\n'
            + f'<script type="application/json" id="cb-ext">{_embed(ext_full)}</script>\n'
            # the sources verbatim: Copilot's context, and extract_sources_from_html (serve, --from-html)
            + f'<script type="application/json" id="cb-sources">{_embed({f: file_text[f] for f in covered})}</script>\n'
            + katex_js + f"\n<script>\n{js}</script>"
        )
        page = re.sub(r"__[A-Z][A-Z_]*__", lambda m: page_values.get(m.group(0), m.group(0)), (ASSETS_DIR / "book.html").read_text(encoding="utf-8"))
        out_path = pathlib.Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(page, encoding="utf-8")
        where = f"{out_path} ({out_path.stat().st_size / 1024:.1f} KiB)"

    n_folds = sum(len(v) for v in folds.values())
    print(
        f"Rendered {where} | "
        f"Files: {len(covered)}/{len(all_rels)} | Defs: {stats['fdefs']} | "
        f"Call jumps: {stats['fcalls']} | Deep-dives: {len(func_deep_dives)} | "
        f"Var hovers: {stats['vtoks']} ({stats['vsvgs']} SVG) | "
        f"Var jumps: {stats['vjumps']} | Inline notes: {stats['notes']} "
        f"(pills: {stats['pill_notes']}, blocks: {stats['notes'] - stats['pill_notes']}, missed: {len(stats['missed_notes'])})"
        + (
            f" | Roadmap: {len(nodes)} nodes ({stats['docs']} docs, {sum(n['ref'] for n in nodes)} refs"
            + (f", bad: {bad_nodes}" if bad_nodes else "") + ")"
            + f" | Helpers: {len(helper_meta)}" + (f" (bad: {bad_helpers})" if bad_helpers else "")
            + f" | Folds: {n_folds} | Block notes: {stats['blocks']}" + (f" (bad: {bad_blocks})" if bad_blocks else "")
            if not legacy else f" | Roadmap: legacy ({len(nodes)} nodes from chapters)"
        )
        + (f" | Layout: {len(ly_info)} classes on {len(ly_lines)} lines" if layout_files else "")
        + (
            f" | External: {stats['xtoks']} tokens, {len(ext_used)} symbols "
            f"({sum(1 for e in ext_used.values() if e.get('zh'))} zh, "
            f"{sum(1 for e in ext_used.values() if not e)} without entry)"
            if ext_docs else ""
        )
        + (
            f" | TV layouts: {len(spec.get('tv_layouts', {}))} ({len(tv_refs)} pills, {len(tv_vars)} variables"
            + (f", unknown: {sorted(set(n.strip() for n in tv_refs) - set(tv_layouts))}" if set(n.strip() for n in tv_refs) - set(tv_layouts) else "")
            + ")"
            if tv_layouts or tv_refs else ""
        )
        + (
            f" | Access: {len(access_layouts)} lines, {sum(len(v) for v in acc_pills.values())} pills "
            f"({sum(1 for v in acc_pills.values() for _, _, d in v if d)} drawn)"
            if access_layouts else ""
        )
        + (
            f" | Token refs: {stats['token_refs']} links ({len(token_rules)} rules"
            + "".join(
                f", no note at {ref}" for _, _, ref, _ in token_rules
                if ref not in note_by_loc and f"{ref}:0" not in note_by_loc
            )
            + ")"
            if token_rules else ""
        )
    )
    if args.strict and stats["missed_notes"]:
        raise SystemExit(f"STRICT FAIL: missed inline note anchors: {stats['missed_notes']}")




def _pick_book_name(dir_name: str, names):
    """The book file among a book dir's file names: <dir>_book.html, else *_book.html, else *.html."""
    names = sorted(names)
    if f"{dir_name}_book.html" in names:
        return f"{dir_name}_book.html"
    return next((n for n in names if n.endswith("_book.html")), None) or next((n for n in names if n.endswith(".html")), None)


def find_book_html(book_dir: pathlib.Path):
    """The rendered book in books/<name>/: <name>_book.html, else *_book.html, else any *.html."""
    if not book_dir.is_dir():
        return None
    name = _pick_book_name(book_dir.name, [p.name for p in book_dir.iterdir() if p.is_file()])
    return book_dir / name if name else None


def _git_blob_sha(path: pathlib.Path) -> str:
    """The git blob SHA-1 of a file, as the GitHub trees API reports it."""
    data = path.read_bytes()
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _fs_books(books_dir: pathlib.Path):
    """{book dir: {file name: (size, sha(), read())}} of books_dir/*/* on disk."""
    books = {}
    if books_dir.is_dir():
        for sub in sorted(p for p in books_dir.iterdir() if p.is_dir()):
            books[sub.name] = {
                f.name: (f.stat().st_size, (lambda f=f: _git_blob_sha(f)), f.read_bytes)
                for f in sub.iterdir()
                if f.is_file()
            }
    return books


def _git_books(top: str, rev: str, tree_prefix: str):
    """_fs_books' listing for <tree_prefix>/*/* of the git commit or tree `rev`."""

    def git(*cmd, text=True):
        return subprocess.run(["git", "-C", top, *cmd], capture_output=True, check=True, text=text).stdout

    pre = f"{tree_prefix}/" if tree_prefix else ""
    books = {}
    for entry in git("ls-tree", "-r", "-l", "-z", "--full-tree", rev, "--", pre or ".").split("\0"):
        meta, _, path = entry.partition("\t")
        if not path.startswith(pre) or len(meta.split()) != 4:
            continue
        _mode, kind, sha, size = meta.split()
        parts = path[len(pre):].split("/")
        if kind == "blob" and len(parts) == 2:
            books.setdefault(parts[0], {})[parts[1]] = (
                int(size), (lambda s=sha: s), (lambda s=sha: git("cat-file", "blob", s, text=False))
            )
    return dict(sorted(books.items()))


def _github_origin(path: pathlib.Path):
    """(owner/name, origin default branch, path of `path` in its repo, repo top) of the git
    repo holding `path`; "" for anything git cannot tell (prefix None outside a repo)."""

    def git(*cmd):
        try:
            proc = subprocess.run(["git", "-C", str(path), *cmd], capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError):
            return ""
        return proc.stdout.strip() if proc.returncode == 0 else ""

    m = re.search(r"github\.com[:/]+([\w.-]+/[\w.-]+?)(?:\.git)?/?$", git("remote", "get-url", "origin"))
    top = git("rev-parse", "--show-toplevel")
    prefix = None
    if top:
        try:
            prefix = pathlib.Path(path).resolve().relative_to(pathlib.Path(top).resolve()).as_posix()
        except ValueError:
            pass
    head = git("symbolic-ref", "--short", "refs/remotes/origin/HEAD")
    return (m.group(1) if m else ""), head.partition("/")[2], ("" if prefix == "." else prefix), top


def cmd_site(args):
    """The whole site in --out (default _site/): assets/, every book under books/<name>/ (a book
    with spec/ rendered; an old one, its HTML and spec.json, copied as they are; other HTML
    articles of a book dir copied too) and index.html."""
    books_dir = pathlib.Path(args.books_dir)
    site = pathlib.Path(args.out)
    site.mkdir(parents=True, exist_ok=True)
    if (site / "books").exists():
        shutil.rmtree(site / "books")
    copy_assets(site)
    listing = {}
    for sub in sorted(p for p in books_dir.iterdir() if p.is_dir()):
        out = site / "books" / sub.name
        if is_split(sub):
            spec = render_book(sub, site=site, strict=args.strict)
            for f in sub.glob("*.html"):
                shutil.copy2(f, out / f.name)
            files = _fs_books(site / "books").get(sub.name, {})
            # the card: the page counts as its data; spec.json, never written, as the index reads it
            book = f"{sub.name}_book.html"
            data = sum(p.stat().st_size for p in (out / "data").rglob("*") if p.is_file())
            files[book] = (data,) + files[book][1:]
            card = {k: spec.get(k) for k in ("title", "hero_badge", "hero_desc", "chapters", "func_docs", "inline_notes")}
            raw = json.dumps(card, ensure_ascii=False).encode("utf-8")
            files["spec.json"] = (len(raw), lambda: "", lambda raw=raw: raw)
            listing[sub.name] = files
        elif find_book_html(sub):
            out.mkdir(parents=True)
            for f in sub.iterdir():
                if f.is_file():
                    shutil.copy2(f, out / f.name)
            listing[sub.name] = _fs_books(site / "books").get(sub.name, {})
    page, n = render_index_page(site / "books", site, args.title, None, listing)
    (site / "index.html").write_text(page, encoding="utf-8")
    (site / ".nojekyll").write_text("", encoding="utf-8")
    print(f"Site {site}/: {n} book(s), index.html, assets/")


def cmd_index(args):
    """Scan books/* and generate a clean GitHub Pages landing page (index.html). Unless
    --static, the page also re-scans books/ through the GitHub API when it is opened, so books
    pushed after the last `index` run show up without regenerating it. --rev reads books/
    from a git commit or tree instead of the working tree (the git hooks use it); --check
    writes nothing and exits 1 when the index.html of --rev (else on disk) is stale."""
    books_dir = pathlib.Path(args.books_dir).resolve()
    out_path = pathlib.Path(args.out).resolve()
    repo, branch, tree_prefix, top = _github_origin(books_dir)
    books = None
    if args.rev:
        if not top or tree_prefix is None:
            raise SystemExit(f"--rev: {books_dir} is not inside a git work tree")
        books = _git_books(top, args.rev, tree_prefix)
    live = None
    if not args.static:
        href_prefix = os.path.relpath(books_dir, out_path.parent).replace(os.sep, "/")
        live = {
            "repo": args.repo or repo,
            "branch": args.branch or branch or "main",
            # books/ in the repo tree (git), else assume the index sits at the repo root
            "tree_prefix": tree_prefix if tree_prefix is not None else href_prefix,
            "prefix": href_prefix,
        }
    page, n_books = render_index_page(books_dir, out_path.parent, args.title, live, books)
    source = f"books/ of {args.rev}" if args.rev else "books/ on disk"
    if args.check:
        if args.rev:
            rel = os.path.relpath(out_path, top).replace(os.sep, "/")
            proc = subprocess.run(["git", "-C", top, "cat-file", "blob", f"{args.rev}:{rel}"], capture_output=True)
            old = proc.stdout if proc.returncode == 0 else None
        else:
            old = out_path.read_bytes() if out_path.is_file() else None
        fresh = old == page.encode("utf-8")
        if not args.quiet:
            print(f"{'Up to date' if fresh else 'STALE'}: {out_path} vs {source} ({n_books} book(s))")
        raise SystemExit(0 if fresh else 1)
    out_path.write_text(page, encoding="utf-8")
    if not args.quiet:
        scan = ""
        if live:
            scan = f" | scans {live['repo'] or '<owner/repo from the github.io URL>'}@{live['branch']}:{live['tree_prefix'] or '.'}/ when opened"
        print(f"Generated index {out_path} from {source} ({n_books} book(s)){scan}")


def _html_doc_meta(text: str, name: str):
    """(title, description) of a standalone HTML article: its <title> and first <p> text."""
    m = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
    doc_title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    m = re.search(r"<body.*?<p\b[^>]*>(.*?)</p>", text, re.S | re.I)
    desc = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1)))).strip() if m else ""
    return doc_title or name.rsplit(".", 1)[0], desc


# Index page script (GitHub Pages): list books/ from the GitHub trees API when the page is
# opened and rebuild the cards of new / changed books (data-sig = git blob SHAs of a book
# dir's HTML files and spec.json at `index` time); the pre-rendered cards stay as the
# fallback when the API is unreachable or rate limited (60 requests/hour/IP).
_INDEX_LIVE_JS = r"""
(() => {
  const CFG = __INDEX_CFG__;
  const grid = document.getElementById("grid");
  const say = t => { const s = document.getElementById("sync"); if (s) s.textContent = t; };
  if (!grid || !window.fetch || !window.DOMParser) return;
  if (location.protocol === "file:" || /^(localhost|127\.0\.0\.1|\[::1\]|0\.0\.0\.0)$/.test(location.hostname)) return;
  let repo = CFG.repo;
  if (!repo && location.hostname.endsWith(".github.io")) {
    const owner = location.hostname.split(".")[0];
    const seg = location.pathname.split("/").filter(Boolean)[0] || "";
    repo = seg && !seg.endsWith(".html") ? `${owner}/${seg}` : `${owner}/${location.hostname}`;
  }
  if (!repo) return;
  const branch = CFG.branch || "main";
  const el = (tag, cls, txt) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt != null) e.textContent = txt;
    return e;
  };
  const plain = s => new DOMParser().parseFromString(s || "", "text/html").body.textContent.replace(/\s+/g, " ").trim();
  const cut = (s, n) => Array.from(s).slice(0, n).join("");
  const row = (href, title, meta, tip, isDoc) => {
    const a = el("a", isDoc ? "book-row doc-row" : "book-row");
    a.href = href;
    if (tip) a.title = tip;
    if (isDoc) a.append(el("span", "row-kind", "专题"));
    a.append(el("span", "row-title", title), el("span", "row-meta", meta), el("span", "row-go", "→"));
    return a;
  };
  // the book HTML of a dir, as find_book_html: <dir>_book.html, else *_book.html, else *.html
  const pickBook = (dir, files) => {
    if (files[`${dir}_book.html`]) return `${dir}_book.html`;
    const names = Object.keys(files).sort();
    return names.find(n => n.endsWith("_book.html")) || names.find(n => n.endsWith(".html")) || "";
  };
  const sigOf = (book, files) => Object.keys(files)
    .filter(n => n === book || n === "spec.json" || n.endsWith(".html"))
    .sort().map(n => `${n}:${files[n].sha}`).join(",");
  const getText = async url => { const r = await fetch(url, { cache: "no-cache" }); if (!r.ok) throw new Error(r.status); return r.text(); };
  async function buildGroup(dir, files, book, sig) {
    const base = `${CFG.prefix}/${dir}/`;
    const g = el("div", "book-group");
    g.dataset.book = dir;
    g.dataset.sig = sig;
    const size = files[book].size || 0;
    let title = dir, tag = "", desc = "", stats = `${Math.round(size / 1024)} KiB`;
    if (files["spec.json"]) {
      try {
        const sp = JSON.parse(await getText(base + "spec.json"));
        title = sp.title || title;
        tag = sp.hero_badge || "";
        desc = plain(sp.hero_desc);
        const nFiles = (sp.chapters || []).reduce((s, c) => s + (c.files || []).length, 0);
        const nFuncs = Object.keys(sp.func_docs || {}).length;
        const nNotes = Object.values(sp.inline_notes || {}).reduce((s, v) => s + v.length, 0)
          + Object.keys(sp.func_deep_dives || {}).length;
        stats = `${nFiles} 文件 · ${nFuncs} 函数悬浮 · ${nNotes} 精注 · ${(size / 1048576).toFixed(2)} MiB`;
      } catch (e) { /* keep the bare row */ }
    }
    g.append(row(base + book, title, tag || stats, [cut(desc, 300), stats].filter(Boolean).join("\n"), false));
    for (const n of Object.keys(files).filter(n => n.endsWith(".html") && n !== book).sort()) {
      let dt = n.replace(/\.html$/, ""), dd = "";
      try {
        const d = new DOMParser().parseFromString(await getText(base + n), "text/html");
        dt = (d.title || "").replace(/\s+/g, " ").trim() || dt;
        const p = d.body && d.body.querySelector("p");
        dd = p ? p.textContent.replace(/\s+/g, " ").trim() : "";
      } catch (e) { /* keep the bare row */ }
      g.append(row(base + n, dt, `${Math.round((files[n].size || 0) / 1024)} KiB`, cut(dd, 300), true));
    }
    return g;
  }
  (async () => {
    say(`🔄 正在从 GitHub 同步 ${repo}@${branch} 的书目…`);
    try {
      const r = await fetch(`https://api.github.com/repos/${repo}/git/trees/${encodeURI(branch)}?recursive=1`);
      if (!r.ok) throw new Error(`GitHub API ${r.status}`);
      const data = await r.json();
      const pre = CFG.tree_prefix ? CFG.tree_prefix.replace(/\/+$/, "") + "/" : "";
      const dirs = {};
      for (const e of data.tree || []) {
        if (e.type !== "blob" || !e.path.startsWith(pre)) continue;
        const parts = e.path.slice(pre.length).split("/");
        if (parts.length === 2) (dirs[parts[0]] = dirs[parts[0]] || {})[parts[1]] = e;
      }
      const want = Object.keys(dirs).sort().map(d => [d, pickBook(d, dirs[d])]).filter(([, b]) => b);
      const have = new Map([...grid.querySelectorAll(".book-group")].map(g => [g.dataset.book, g]));
      const fresh = await Promise.all(want.map(([d, b]) => {
        const sig = sigOf(b, dirs[d]);
        const g = have.get(d);
        return g && g.dataset.sig === sig ? null : buildGroup(d, dirs[d], b, sig);
      }));
      let changed = 0;
      want.forEach(([d], i) => {
        if (!fresh[i]) return;
        changed++;
        const g = have.get(d);
        if (g) g.replaceWith(fresh[i]);
        else grid.insertBefore(fresh[i], [...grid.querySelectorAll(".book-group")].find(x => x.dataset.book > d) || null);
        have.set(d, fresh[i]);
      });
      if (!data.truncated) {
        const keep = new Set(want.map(([d]) => d));
        for (const [d, g] of have) if (!keep.has(d)) { g.remove(); changed++; }
      }
      const empty = grid.querySelector(".empty");
      if (empty && grid.querySelector(".book-group")) empty.remove();
      say(`✓ 书目已与 GitHub ${repo}@${branch} 同步（${want.length} 本${changed ? `，更新 ${changed} 处` : ""}）`);
    } catch (err) {
      say(`⚠ 未能从 GitHub 同步书目（${err.message || err}），显示的是生成时的快照`);
    }
  })();
})();
"""


def render_index_page(books_dir: pathlib.Path, base_dir: pathlib.Path, title: str, live=None, books=None):
    """Landing page listing books/* (plus each book dir's other HTML articles); hrefs are
    relative to base_dir. ``live`` ({repo, branch, tree_prefix, prefix}, see cmd_index) adds
    the script that re-scans books/ on GitHub when the page is opened; ``books`` (the
    _git_books listing of a revision) replaces the scan of books_dir on disk. Returns
    (html, n_books)."""
    cards = []
    n_books = 0
    href_dir = os.path.relpath(books_dir, base_dir).replace(os.sep, "/")
    for name, files in (_fs_books(books_dir) if books is None else books).items():
        book = _pick_book_name(name, files)
        if book is None:
            continue
        href_base = f"{name}/" if href_dir == "." else f"{href_dir}/{name}/"
        docs = sorted(n for n in files if n.endswith(".html") and n != book)
        sig_attr = ""
        if live:
            sig_names = sorted([book, *docs] + (["spec.json"] if "spec.json" in files else []))
            sig = ",".join(f"{n}:{files[n][1]()}" for n in sig_names)
            sig_attr = f' data-sig="{html.escape(sig)}"'
        cards.append(f'\n            <div class="book-group" data-book="{html.escape(name)}"{sig_attr}>')
        size = files[book][0]
        book_title = name
        tag = ""
        desc = ""
        stats_line = f"{size / 1024:.0f} KiB"
        if "spec.json" in files:
            try:
                sp = json.loads(files["spec.json"][2]().decode("utf-8"))
                book_title = sp.get("title") or book_title
                tag = sp.get("hero_badge") or ""
                desc = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", sp.get("hero_desc") or ""))).strip()
                n_files = sum(len(ch.get("files") or []) for ch in (sp.get("chapters") or []))
                n_funcs = len(sp.get("func_docs") or {})
                n_notes = sum(len(v) for v in (sp.get("inline_notes") or {}).values()) + len(sp.get("func_deep_dives") or {})
                stats_line = f"{n_files} 文件 · {n_funcs} 函数悬浮 · {n_notes} 精注 · {size / 1024 / 1024:.2f} MiB"
            except Exception:
                pass
        tip = "\n".join(x for x in (desc[:300], stats_line) if x)
        cards.append(f"""
            <a class="book-row" href="{html.escape(href_base + book)}" title="{html.escape(tip)}">
              <span class="row-title">{html.escape(book_title)}</span>
              <span class="row-meta">{html.escape(tag or stats_line)}</span>
              <span class="row-go">→</span>
            </a>""")
        n_books += 1
        for doc in docs:
            doc_title, doc_desc = _html_doc_meta(files[doc][2]().decode("utf-8", errors="replace"), doc)
            cards.append(f"""
            <a class="book-row doc-row" href="{html.escape(href_base + doc)}" title="{html.escape(doc_desc[:300])}">
              <span class="row-kind">专题</span>
              <span class="row-title">{html.escape(doc_title)}</span>
              <span class="row-meta">{files[doc][0] / 1024:.0f} KiB</span>
              <span class="row-go">→</span>
            </a>""")
        cards.append("\n            </div>")

    live_script = ""
    sync_line = ""
    if live:
        cfg = json.dumps(live, ensure_ascii=False).replace("</", "<\\/")
        live_script = "<script>" + _INDEX_LIVE_JS.replace("__INDEX_CFG__", cfg) + "</script>"
        sync_line = '\n    <p class="sync" id="sync"></p>'
    empty_html = '<div class="empty">暂无内容，请将生成的 HTML 放入 <code>books/&lt;name&gt;/</code> 后重新运行 <code>codebook.py index</code>。</div>'
    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(title)}</title>
<style>
  :root {{
    --bg: #0d1117; --bg-card: #161b22; --bg-soft: #1c2430;
    --text: #e6edf3; --muted: #8b949e; --border: #30363d;
    --accent: #58a6ff; --accent-soft: #1b2f4a;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    --font-mono: "JetBrains Mono", "Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; font-family: var(--font-sans); background: var(--bg); color: var(--text);
    line-height: 1.65; min-height: 100vh;
  }}
  .wrap {{ max-width: 960px; margin: 0 auto; padding: 48px 24px 80px; }}
  header {{
    margin-bottom: 34px; padding-bottom: 24px; border-bottom: 1px solid var(--border);
  }}
  .logo {{
    display: inline-block; font-family: var(--font-mono); font-size: 12px; font-weight: 700;
    color: var(--accent); background: var(--accent-soft); padding: 3px 10px;
    border-radius: 999px; margin-bottom: 10px;
  }}
  h1 {{ margin: 0 0 8px; font-size: 30px; letter-spacing: -0.02em; }}
  .lead {{ margin: 0; color: var(--muted); font-size: 15px; }}
  .grid {{ display: flex; flex-direction: column; background: var(--bg-card); border: 1px solid var(--border); border-radius: 12px; overflow: hidden; }}
  a.book-row {{
    display: flex; align-items: baseline; gap: 14px; padding: 14px 20px; text-decoration: none; color: inherit;
    border-top: 1px solid var(--border); transition: background 0.15s;
  }}
  .book-group:first-child > a.book-row:first-child {{ border-top: 0; }}
  a.book-row:hover {{ background: var(--bg-soft); }}
  a.book-row:hover .row-title {{ color: var(--accent); }}
  .row-title {{ flex: 0 1 auto; min-width: 0; font-size: 16px; font-weight: 600; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .row-meta {{ flex: 0 1000 auto; min-width: 0; margin-left: auto; font-family: var(--font-mono); font-size: 12px; color: var(--muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .row-go {{ flex: none; color: var(--accent); }}
  a.doc-row {{ padding: 10px 20px 10px 40px; border-top-style: dashed; }}
  a.doc-row .row-title {{ font-size: 14px; font-weight: 500; }}
  .row-kind {{ flex: none; font-family: var(--font-mono); font-size: 11px; color: #d2a8ff; background: #241a35; border: 1px solid #8957e5; padding: 0 7px; border-radius: 999px; }}
  @media (max-width: 640px) {{ .row-meta {{ display: none; }} .row-go {{ margin-left: auto; }} }}
  .book-group {{ display: contents; }}
  .sync {{ margin: 10px 0 0; font-family: var(--font-mono); font-size: 12px; color: var(--muted); }}
  .sync:empty {{ display: none; }}
  .empty {{ padding: 24px; color: var(--muted); }}
  footer {{ margin-top: 48px; padding-top: 20px; border-top: 1px solid var(--border); font-size: 12.5px; color: var(--muted); display: flex; justify-content: space-between; flex-wrap: wrap; gap: 8px; }}
  footer a {{ color: var(--accent); text-decoration: none; }}
  footer a:hover {{ text-decoration: underline; }}
  code {{ font-family: var(--font-mono); background: var(--bg-soft); padding: 1px 5px; border-radius: 4px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <span class="logo">📚 CODEBOOK</span>
    <h1>{html.escape(title)}</h1>
    <p class="lead">全源码内嵌、支持函数/Closure/变量悬浮注释与点击跳转、引用反查、交互式精注与图解。克隆仓库后运行 <code>codebook.py serve</code> 还可开启本机 Copilot CLI 实时问答与热更新。</p>{sync_line}
  </header>
  <div class="grid" id="grid">
    {"".join(cards) if cards else empty_html}
  </div>
  <footer>
    <span>Powered by <a href="https://github.com/tingqli/codebook" target="_blank" rel="noopener">tingqli/codebook</a></span>
    <span>在线版为纯静态模式；克隆后运行 <code>codebook.py serve</code> 解锁 Copilot 实时问答与改书</span>
  </footer>
</div>
{live_script}
</body>
</html>
"""
    return page, n_books


