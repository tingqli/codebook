# SPDX-License-Identifier: MIT
"""cb_render.py — Self-contained interactive HTML renderer and GitHub Pages index generator."""

import html
import json
import os
import pathlib
import re
import tempfile

from cb_ast import (
    DEF_LINE_RE,
    PY_KEYWORDS,
    TOKEN_RE,
    collect_global_meta,
    collect_python_files,
    collect_single_def_locals,
    collect_var_defs,
    extract_sources_from_html,
    slug,
)

ASSETS_DIR = pathlib.Path(__file__).resolve().parent / "assets"


def load_html_template() -> str:
    shell = (ASSETS_DIR / "book.html").read_text(encoding="utf-8")
    css = (ASSETS_DIR / "book.css").read_text(encoding="utf-8")
    js = (ASSETS_DIR / "book.js").read_text(encoding="utf-8")
    return shell.replace("__BOOK_CSS__", css).replace("__BOOK_JS__", js)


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


def cmd_render(args):
    tmp_ctx = None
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


def _render_with_root(args, src_root: pathlib.Path, all_rels: list[str]):
    spec = json.loads(pathlib.Path(args.spec).read_text(encoding="utf-8"))

    title = spec.get("title", f"深入剖析 {src_root.name}：全源码内嵌精读版")
    subtitle = spec.get("subtitle", "")
    badge = spec.get("badge", "100% 离线全源码精读版")
    hero_badge = spec.get("hero_badge", src_root.name)
    hero_desc = spec.get("hero_desc", "")
    pills = spec.get("pills", [])
    overview_svg = spec.get("overview_svg", "")
    principles_title = spec.get("principles_title", "全局原理与核心流程")
    principles_html = spec.get("principles_html", "")
    chapters = spec.get("chapters", [])
    inline_notes = spec.get("inline_notes", {})
    func_docs = spec.get("func_docs", {})
    func_deep_dives = spec.get("func_deep_dives", {})
    mod_docs = spec.get("mod_docs", {})
    var_meta = spec.get("var_meta", {})
    file_var_overrides = spec.get("file_var_overrides", {})
    layout_svgs = spec.get("layout_svgs", {})

    # Build call-site resolution indices
    file_funcs = {}
    global_funcs = {}
    for fkey, info in func_docs.items():
        rel, _, ln_s = fkey.rpartition("::")
        if not ln_s.isdigit():
            print(f"WARNING: func_docs key without a def line number is ignored: {fkey}")
            continue
        ln = int(ln_s)
        bare = info["qname"].split(".")[-1]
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

    # Enrich var_meta and file_var_overrides with AST-extracted module globals (type, value, def)
    eff_var_meta = {k: list(v) for k, v in var_meta.items()}
    eff_file_ovr = {rel: {k: list(v) for k, v in ovr.items()} for rel, ovr in file_var_overrides.items()}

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

    stats = {"fdefs": 0, "fcalls": 0, "vtoks": 0, "vsvgs": 0, "vjumps": 0, "notes": 0, "missed_notes": []}
    func_refs = {}
    func_refs_seen = set()

    def highlight_line(line, rel_path, lineno, func_key):
        """Returns (html, open_q): open_q is the triple quote left open at the end of the line."""
        file_ovr = file_var_overrides.get(rel_path, {})
        def_span = None
        if func_key:
            dm = DEF_LINE_RE.match(line)
            if dm:
                def_span = dm.span(3)
        out = []
        pos = 0
        open_q = None
        n_line = len(line)
        for m in TOKEN_RE.finditer(line):
            if m.start() > pos:
                out.append(html.escape(line[pos : m.start()]))
            kind = m.lastgroup
            raw_tok = m.group()
            txt = html.escape(raw_tok)
            if def_span and m.span() == def_span:
                stats["fdefs"] += 1
                out.append(f'<span class="ftok fdef" data-f="{html.escape(func_key)}">{txt}</span>')
            elif kind == "comment":
                out.append(f'<span class="cm">{txt}</span>')
            elif kind == "string":
                out.append(f'<span class="str">{txt}</span>')
            elif kind == "string_open":
                out.append(f'<span class="str">{txt}</span>')
                open_q = raw_tok.lstrip("furbFURB")[:3]
            elif kind == "decorator":
                out.append(f'<span class="dec">{txt}</span>')
            elif kind == "number":
                out.append(f'<span class="num">{txt}</span>')
            elif kind == "ident":
                if raw_tok in PY_KEYWORDS:
                    out.append(f'<span class="kw">{txt}</span>')
                else:
                    nxt = m.end()
                    while nxt < n_line and line[nxt] == " ":
                        nxt += 1
                    is_call = nxt < n_line and line[nxt] == "("
                    ref_fk = ""
                    if is_call or (raw_tok not in file_ovr and raw_tok not in var_meta):
                        ref_fk = resolve_func_call(rel_path, lineno, raw_tok, is_call)
                    if ref_fk:
                        stats["fcalls"] += 1
                        rk = (ref_fk, rel_path, lineno)
                        if rk not in func_refs_seen:
                            func_refs_seen.add(rk)
                            func_refs.setdefault(ref_fk, []).append([rel_path, lineno, line.strip()[:110]])
                        out.append(f'<span class="ftok" data-f="{html.escape(ref_fk)}">{txt}</span>')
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
                            cls = "vtok has-svg" if has_svg else "vtok"
                            if is_vdef:
                                cls += " vdef"
                            out.append(f'<span class="{cls}" data-v="{html.escape(vkey)}"{def_attr}>{txt}</span>')
                        elif raw_tok in var_meta:
                            has_svg = bool(var_meta[raw_tok][3])
                            stats["vtoks"] += 1
                            if has_svg:
                                stats["vsvgs"] += 1
                            cls = "vtok has-svg" if has_svg else "vtok"
                            if is_vdef:
                                cls += " vdef"
                            out.append(f'<span class="{cls}" data-v="{txt}"{def_attr}>{txt}</span>')
                        elif vdef:
                            cls = "jtok vdef" if is_vdef else "jtok"
                            out.append(f'<span class="{cls}"{def_attr}>{txt}</span>')
                        else:
                            out.append(txt)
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

    def render_file(rel_path):
        lines = (src_root / rel_path).read_text(encoding="utf-8").splitlines()
        annots = inline_notes.get(rel_path, [])
        pill_map = {}
        used = set()
        for idx, line in enumerate(lines):
            for ai, entry in enumerate(annots):
                needle, ntitle, nbody = entry[0], entry[1], entry[2]
                nopts = dict(entry[3]) if len(entry) > 3 and isinstance(entry[3], dict) else {}
                if nopts.get("display") == "static":
                    nopts.pop("display", None)
                if ai not in used and needle in line:
                    pill_map.setdefault(idx, []).append((needle, ntitle, nbody, nopts))
                    used.add(ai)
        for ai, entry in enumerate(annots):
            if ai not in used:
                stats["missed_notes"].append((rel_path, entry[0]))

        fslug = slug(rel_path)
        func_cnt = 0
        rows_html = []
        open_q = None  # triple quote of a string still open from earlier lines
        for i, line in enumerate(lines, start=1):
            loc_idx = 0
            fkey = f"{rel_path}::{i}"
            has_func = fkey in func_docs
            has_deep = fkey in func_deep_dives
            if has_func:
                func_cnt += 1
            if open_q:
                close = _triple_close(line, open_q)
                if close < 0:
                    hl = f'<span class="str">{html.escape(line)}</span>' if line else ""
                else:
                    rest_hl, open_q = highlight_line(line[close:], rel_path, i, "")
                    hl = f'<span class="str">{html.escape(line[:close])}</span>' + rest_hl
            else:
                hl, open_q = highlight_line(line, rel_path, i, fkey if has_func else "")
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
            note_pills_html = "".join(note_pills_parts)
            ask_btn = (
                f'<span class="ask-line-btn" data-ask-line="{html.escape(rel_path)}::{i}" title="在此行插入 Copilot 问答">💬</span>'
                f'<span class="add-note-btn" data-add-note="{html.escape(rel_path)}::{i}" title="在此行手动新增精注">＋</span>'
            )
            rows_html.append(
                f'<div class="code-line" id="L-{fslug}-{i}">{ask_btn}<span class="ln">{i}</span>{fbadge}<span class="lc">{hl}</span>{note_pills_html}</div>'
            )

        mod_badge = (
            f'<span class="badge-mod ftok" data-mod="{html.escape(rel_path)}">🌐 模块说明</span>'
            if rel_path in mod_docs
            else ""
        )
        return f"""
        <details class="src-cell" id="{slug(rel_path)}">
          <summary class="src-summary">
            <span class="src-path">📄 {html.escape(rel_path)}</span>
            <span class="src-meta">
              {mod_badge}
              <span class="badge-lines">{len(lines)} 行</span>
              <span class="badge-doczh">ƒ {func_cnt} 函数悬浮注</span>
              <span class="badge-annots">▸ {len(used)} 精注</span>
            </span>
          </summary>
          <div class="src-body">{''.join(rows_html)}</div>
        </details>"""

    covered = [f for ch in chapters for f in ch["files"]]
    missing_files = sorted(set(all_rels) - set(covered))
    if missing_files and args.strict:
        raise SystemExit(f"STRICT FAIL: uncovered source files: {missing_files}")

    toc_ch, toc_fl, ch_blocks = [], [], []
    if principles_html:
        toc_ch.append(f'<a href="#principles"><span class="toc-num">★</span>{html.escape(principles_title)}</a>')
    principles_block = (
        f'<section class="chapter principles" id="principles">'
        f'<div class="chapter-label">Architecture &amp; Principles</div>'
        f'<div class="sec-head-row"><h2>{html.escape(principles_title)}</h2>'
        f'<button class="ask-sec-btn" data-ask-sec="★ {html.escape(principles_title)}">💬 对本节提问</button></div>'
        f'{principles_html}</section>'
        if principles_html
        else ""
    )
    total_lines = sum(len((src_root / f).read_text(encoding="utf-8").splitlines()) for f in covered)
    for ch in chapters:
        cid, num, ctitle = ch["id"], ch["num"], ch["title"]
        toc_ch.append(f'<a href="#{cid}"><span class="toc-num">{html.escape(num)}</span>{html.escape(ctitle)}</a>')
        chips = "".join(
            f'<a class="file-chip" href="#{slug(f)}" onclick="openFile(\'{slug(f)}\')">{html.escape(f)}</a>'
            for f in ch["files"]
        )
        for f in ch["files"]:
            toc_fl.append(
                f'<a href="#{slug(f)}" onclick="openFile(\'{slug(f)}\')">'
                f'<span class="toc-num">{html.escape(num)}</span>{html.escape(f)}</a>'
            )
        embedded = "".join(render_file(f) for f in ch["files"])
        ch_blocks.append(f"""
        <section class="chapter" id="{cid}">
          <div class="chapter-label">Chapter {html.escape(num)}</div>
          <div class="sec-head-row"><h2>{html.escape(ctitle)}</h2><button class="ask-sec-btn" data-ask-sec="Chapter {html.escape(num)} · {html.escape(ctitle)}">💬 对本章提问</button></div>
          <div class="file-chips">{chips}</div>
          {ch.get("intro_html", "")}
          <h3 class="src-section-title">📂 本章完整内嵌源码（点击展开 · 支持函数与变量悬浮）</h3>
          {embedded}
        </section>""")

    if not subtitle:
        subtitle = f"{len(covered)} 文件 · {total_lines:,} 行 · {len(func_docs)} 函数悬浮注"
    pills_html = "".join(f'<span class="pill">{html.escape(p)}</span>' for p in pills)

    merged_vars = {k: list(v) for k, v in var_meta.items()}
    for rel, ovr in file_var_overrides.items():
        for k, v in ovr.items():
            merged_vars[f"{rel}::{k}"] = list(v)

    # Second pass: compile [[file:line(:idx)|...]] note links in chapter/principles HTML
    # (short_notes keeps raw [[...]] so the web inline editor edits source syntax; JS compiles on render)
    principles_block = _compile_note_refs(principles_block)
    ch_blocks = [_compile_note_refs(cb) for cb in ch_blocks]

    page = load_html_template().replace("__TITLE__", html.escape(title)) \
        .replace("__BADGE__", html.escape(badge)) \
        .replace("__HERO_BADGE__", html.escape(hero_badge)) \
        .replace("__SUBTITLE__", html.escape(subtitle)) \
        .replace("__HERO_DESC__", hero_desc) \
        .replace("__PILLS__", pills_html) \
        .replace("__OVERVIEW_SVG__", overview_svg) \
        .replace("__PRINCIPLES__", principles_block) \
        .replace("__TOC_CH__", "".join(toc_ch)) \
        .replace("__TOC_FL__", "".join(toc_fl)) \
        .replace("__FILE_COUNT__", str(len(covered))) \
        .replace("__CHAPTERS__", "".join(ch_blocks)) \
        .replace("__VAR_META_JSON__", json.dumps(merged_vars, ensure_ascii=False)) \
        .replace("__LOCAL_DEFS_JSON__", json.dumps(local_defs, ensure_ascii=False)) \
        .replace("__LAYOUT_SVGS_JSON__", json.dumps(layout_svgs, ensure_ascii=False)) \
        .replace("__FUNC_DOCS_JSON__", json.dumps(func_docs, ensure_ascii=False)) \
        .replace("__FUNC_REFS_JSON__", json.dumps(func_refs, ensure_ascii=False)) \
        .replace("__SHORT_NOTES_JSON__", json.dumps(short_notes, ensure_ascii=False)) \
        .replace("__NOTE_BY_LOC_JSON__", json.dumps(note_by_loc, ensure_ascii=False)) \
        .replace("__MOD_DOCS_JSON__", json.dumps(mod_docs, ensure_ascii=False))

    out_path = pathlib.Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")

    print(
        f"Rendered {out_path} ({out_path.stat().st_size / 1024:.1f} KiB) | "
        f"Files: {len(covered)}/{len(all_rels)} | Defs: {stats['fdefs']} | "
        f"Call jumps: {stats['fcalls']} | Deep-dives: {len(func_deep_dives)} | "
        f"Var hovers: {stats['vtoks']} ({stats['vsvgs']} SVG) | "
        f"Var jumps: {stats['vjumps']} | Inline notes: {stats['notes']} "
        f"(pills: {stats['pill_notes']}, blocks: {stats['notes'] - stats['pill_notes']}, missed: {len(stats['missed_notes'])})"
    )
    if args.strict and stats["missed_notes"]:
        raise SystemExit(f"STRICT FAIL: missed inline note anchors: {stats['missed_notes']}")




def find_book_html(book_dir: pathlib.Path):
    """The rendered book in books/<name>/: <name>_book.html, else *_book.html, else any *.html."""
    named = book_dir / f"{book_dir.name}_book.html"
    if named.is_file():
        return named
    cands = sorted(book_dir.glob("*_book.html")) or sorted(book_dir.glob("*.html"))
    return cands[0] if cands else None


def cmd_index(args):
    """Scan books/* and generate a clean GitHub Pages landing page (index.html)."""
    out_path = pathlib.Path(args.out).resolve()
    page, n_books = render_index_page(pathlib.Path(args.books_dir).resolve(), out_path.parent, args.title)
    out_path.write_text(page, encoding="utf-8")
    print(f"Generated index {out_path} ({n_books} book(s))")


def _html_doc_meta(path: pathlib.Path):
    """(title, description) of a standalone HTML article: its <title> and first <p> text."""
    text = path.read_text(encoding="utf-8", errors="replace")
    m = re.search(r"<title>(.*?)</title>", text, re.S | re.I)
    doc_title = html.unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    m = re.search(r"<body.*?<p\b[^>]*>(.*?)</p>", text, re.S | re.I)
    desc = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", m.group(1)))).strip() if m else ""
    return doc_title or path.stem, desc


def render_index_page(books_dir: pathlib.Path, base_dir: pathlib.Path, title: str):
    """Landing page listing books/* (plus each book dir's other HTML articles); hrefs are
    relative to base_dir. Returns (html, n_books)."""
    cards = []
    n_books = 0
    if books_dir.is_dir():
        for sub in sorted(p for p in books_dir.iterdir() if p.is_dir()):
            html_file = find_book_html(sub)
            if html_file is None:
                continue
            rel_href = os.path.relpath(html_file, base_dir).replace(os.sep, "/")
            spec_file = sub / "spec.json"
            book_title = sub.name
            badge = "Codebook"
            desc = ""
            pills = []
            stats_line = f"{html_file.stat().st_size / 1024:.0f} KiB"
            if spec_file.is_file():
                try:
                    sp = json.loads(spec_file.read_text(encoding="utf-8"))
                    book_title = sp.get("title") or book_title
                    badge = sp.get("hero_badge") or badge
                    desc = re.sub(r"<[^>]+>", "", sp.get("hero_desc") or "").strip()
                    pills = sp.get("pills") or []
                    n_files = sum(len(ch.get("files") or []) for ch in (sp.get("chapters") or []))
                    n_funcs = len(sp.get("func_docs") or {})
                    n_notes = sum(len(v) for v in (sp.get("inline_notes") or {}).values()) + len(sp.get("func_deep_dives") or {})
                    stats_line = f"{n_files} 文件 · {n_funcs} 函数悬浮 · {n_notes} 精注 · {html_file.stat().st_size / 1024 / 1024:.2f} MiB"
                except Exception:
                    pass
            pills_html = "".join(f'<span class="pill">{html.escape(p)}</span>' for p in pills[:5])
            cards.append(f"""
            <a class="book-card" href="{html.escape(rel_href)}">
              <div class="card-top">
                <span class="badge">{html.escape(badge)}</span>
                <span class="stats">{html.escape(stats_line)}</span>
              </div>
              <h2>{html.escape(book_title)}</h2>
              <p>{html.escape(desc[:220])}</p>
              <div class="pills">{pills_html}</div>
              <div class="card-cta">📖 开始在线阅读 →</div>
            </a>""")
            n_books += 1
            for doc in sorted(sub.glob("*.html")):
                if doc == html_file:
                    continue
                doc_title, doc_desc = _html_doc_meta(doc)
                doc_href = os.path.relpath(doc, base_dir).replace(os.sep, "/")
                cards.append(f"""
            <a class="book-card doc-card" href="{html.escape(doc_href)}">
              <div class="card-top">
                <span class="badge doc">专题文章 · {html.escape(sub.name)}</span>
                <span class="stats">{doc.stat().st_size / 1024:.0f} KiB</span>
              </div>
              <h2>{html.escape(doc_title)}</h2>
              <p>{html.escape(doc_desc[:220])}</p>
              <div class="card-cta">📄 阅读专题 →</div>
            </a>""")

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
  .grid {{ display: grid; grid-template-columns: 1fr; gap: 18px; }}
  a.book-card {{
    display: block; text-decoration: none; color: inherit;
    background: var(--bg-card); border: 1px solid var(--border); border-radius: 14px;
    padding: 22px 24px; transition: border-color 0.16s, transform 0.16s, box-shadow 0.16s;
  }}
  a.book-card:hover {{
    border-color: var(--accent); transform: translateY(-2px);
    box-shadow: 0 10px 28px rgba(0, 0, 0, 0.35);
  }}
  .card-top {{ display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }}
  .badge {{ font-family: var(--font-mono); font-size: 11.5px; color: #7ee787; background: #12261e; border: 1px solid #238636; padding: 2px 9px; border-radius: 999px; }}
  .stats {{ font-family: var(--font-mono); font-size: 11.5px; color: var(--muted); }}
  .book-card h2 {{ margin: 4px 0 8px; font-size: 20px; color: var(--text); }}
  .book-card p {{ margin: 0 0 12px; font-size: 14px; color: var(--muted); }}
  .pills {{ display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }}
  .pill {{ font-family: var(--font-mono); font-size: 11px; background: var(--bg-soft); border: 1px solid var(--border); color: #c9d1d9; padding: 2px 8px; border-radius: 999px; }}
  .card-cta {{ font-size: 13.5px; font-weight: 600; color: var(--accent); }}
  a.doc-card {{ margin-left: 28px; padding: 16px 22px; }}
  a.doc-card h2 {{ font-size: 17px; }}
  .badge.doc {{ color: #d2a8ff; background: #241a35; border-color: #8957e5; }}
  .empty {{ padding: 24px; border: 1px dashed var(--border); border-radius: 10px; color: var(--muted); }}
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
    <p class="lead">全源码内嵌、支持函数/Closure/变量悬浮注释与点击跳转、引用反查、交互式精注与图解。克隆仓库后运行 <code>codebook.py serve</code> 还可开启本机 Copilot CLI 实时问答与热更新。</p>
  </header>
  <div class="grid">
    {"".join(cards) if cards else empty_html}
  </div>
  <footer>
    <span>Powered by <a href="https://github.com/tingqli/codebook" target="_blank" rel="noopener">tingqli/codebook</a></span>
    <span>在线版为纯静态模式；克隆后运行 <code>codebook.py serve</code> 解锁 Copilot 实时问答与改书</span>
  </footer>
</div>
</body>
</html>
"""
    return page, n_books


