# SPDX-License-Identifier: MIT
"""cb_render.py — Self-contained interactive HTML renderer and GitHub Pages index generator."""

import hashlib
import fnmatch
import html
import json
import os
import pathlib
import re
import subprocess
import tempfile

from cb_ast import (
    DEF_LINE_RE,
    PY_BUILTINS,
    PY_CONSTANTS,
    PY_KEYWORDS,
    TOKEN_RE,
    collect_global_meta,
    collect_python_files,
    collect_single_def_locals,
    collect_var_defs,
    extract_sources_from_html,
    slug,
)
from cb_ext import BookRefs
from cb_layout import collect_layout

ASSETS_DIR = pathlib.Path(__file__).resolve().parent / "assets"


def load_html_template() -> str:
    shell = (ASSETS_DIR / "book.html").read_text(encoding="utf-8")
    css = (ASSETS_DIR / "book.css").read_text(encoding="utf-8")
    # tvlayout.js (layout pictures, window.TVL) runs before book.js
    js = (ASSETS_DIR / "tvlayout.js").read_text(encoding="utf-8") + "\n" + (ASSETS_DIR / "book.js").read_text(encoding="utf-8")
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
    # Layout bars: classes of per-lane values in the spec's layout_files ("*": all)
    layout_sel = spec.get("layout_files", [])
    layout_files = {r for r in all_rels if layout_sel == "*" or r in layout_sel}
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

    stats = {"fdefs": 0, "fcalls": 0, "vtoks": 0, "vsvgs": 0, "vjumps": 0, "notes": 0, "missed_notes": [], "xtoks": 0, "token_refs": 0}
    func_refs = {}
    func_refs_seen = set()

    def highlight_line(line, rel_path, lineno, func_key):
        """Returns (html, open_q): open_q is the triple quote left open at the end of the line."""
        file_ovr = file_var_overrides.get(rel_path, {})
        dm = DEF_LINE_RE.match(line)
        def_span = dm.span(3) if dm else None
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
            if func_key and m.span() == def_span:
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
                xp = ext_dec.get((rel_path, lineno))
                if xp:
                    out.append(ext_span(xp, rel_path, lineno, "dec xtok", txt))
                else:
                    out.append(f'<span class="dec">{txt}</span>')
            elif kind == "number":
                out.append(f'<span class="num">{txt}</span>')
            elif kind == "ident":
                if raw_tok in PY_CONSTANTS:
                    out.append(f'<span class="bi">{txt}</span>')
                elif raw_tok in PY_KEYWORDS:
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
                            if is_call and not is_def and raw_tok in PY_BUILTINS and line[m.start() - 1 : m.start()] != ".":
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

    def render_file(rel_path):
        lines = (src_root / rel_path).read_text(encoding="utf-8").splitlines()
        annots = inline_notes.get(rel_path, [])
        file_rules = [r for r in token_rules if any(fnmatch.fnmatch(rel_path, f) for f in r[0])]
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
            ask_btn = (
                f'<span class="ask-line-btn" data-ask-line="{html.escape(rel_path)}::{i}" title="在此行插入 Copilot 问答">💬</span>'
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
                f'<div class="code-line" id="L-{fslug}-{i}"{ly_div}>{ask_btn}<span class="ln">{i}</span>{ly_mark}{fbadge}<span class="lc">{hl}</span>{note_pills_html}</div>'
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
        .replace("__TV_LAYOUTS_JSON__", json.dumps(tv_layouts, ensure_ascii=False)) \
        .replace("__FUNC_DOCS_JSON__", json.dumps(func_docs, ensure_ascii=False)) \
        .replace("__FUNC_REFS_JSON__", json.dumps(func_refs, ensure_ascii=False)) \
        .replace("__SHORT_NOTES_JSON__", json.dumps(short_notes, ensure_ascii=False)) \
        .replace("__NOTE_BY_LOC_JSON__", json.dumps(note_by_loc, ensure_ascii=False)) \
        .replace("__MOD_DOCS_JSON__", json.dumps(mod_docs, ensure_ascii=False)) \
        .replace("__LY_INFO_JSON__", json.dumps({k: {"color": v["color"]} for k, v in ly_info.items()})) \
        .replace("__EXT_DOCS_JSON__", json.dumps(
            {k: {f: v for f, v in e.items() if f != "uses"} for k, e in sorted(ext_used.items()) if e},
            ensure_ascii=False,
        ))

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


