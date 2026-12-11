#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""codebook.py — Zero-dependency single-file CLI to inventory Python codebases
and render self-contained, interactive HTML source-code reading books.

Subcommands:
  inventory <target> [--out FILE] [--follow-imports]
  render --src <target> --spec <book_spec.json> --out <book.html> [--strict]
"""

import argparse
import ast
import collections
import html
import http.server
import json
import mimetypes
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import urllib.parse

EXCLUDED_DIRS = {"__pycache__", ".git", ".venv", "venv", "build", "dist", "node_modules"}

PY_KEYWORDS = {
    "and", "as", "assert", "async", "await", "break", "class", "continue",
    "def", "del", "elif", "else", "except", "False", "finally", "for", "from",
    "global", "if", "import", "in", "is", "lambda", "None", "nonlocal", "not",
    "or", "pass", "raise", "return", "True", "try", "while", "with", "yield",
}

TOKEN_RE = re.compile(
    r'(?P<comment>#[^\n]*)'
    r'|(?P<string>(?:[furbFURB]*)(?:"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'))'
    r'|(?P<decorator>@[A-Za-z_][A-Za-z0-9_\.]*)'
    r'|(?P<number>\b(?:0x[0-9a-fA-F_]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b)'
    r'|(?P<ident>\b[A-Za-z_][A-Za-z0-9_]*\b)'
)

DEF_LINE_RE = re.compile(r"^(\s*)(?:async\s+)?(def|class)\s+([A-Za-z_][A-Za-z0-9_]*)")


def collect_python_files(target: pathlib.Path, follow_imports: bool = False):
    """Return (root_dir, sorted list of relative POSIX file paths)."""
    target = target.resolve()
    if target.is_dir():
        rels = sorted(
            p.relative_to(target).as_posix()
            for p in target.rglob("*.py")
            if not (set(p.relative_to(target).parts) & EXCLUDED_DIRS)
        )
        return target, rels
    if not target.is_file():
        raise FileNotFoundError(f"Target not found: {target}")

    root = target.parent
    if not follow_imports:
        return root, [target.name]

    visited = set()
    queue = [target]
    while queue:
        cur = queue.pop(0)
        if cur in visited or not cur.is_file():
            continue
        visited.add(cur)
        try:
            tree = ast.parse(cur.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.level > 0:
                base = cur.parent
                for _ in range(node.level - 1):
                    base = base.parent
                cands = []
                if node.module:
                    sub = base / pathlib.Path(*node.module.split("."))
                    cands += [sub.with_suffix(".py"), sub / "__init__.py"]
                for alias in node.names:
                    sub = base / alias.name
                    cands += [sub.with_suffix(".py"), sub / "__init__.py"]
                for c in cands:
                    c = c.resolve()
                    if c.is_file() and str(c).startswith(str(root)):
                        queue.append(c)
    rels = sorted(p.relative_to(root).as_posix() for p in visited)
    return root, rels


def cmd_inventory(args):
    root, rels = collect_python_files(pathlib.Path(args.target), args.follow_imports)
    files_info = []
    defs_info = []
    var_counts = collections.Counter()

    for rel in rels:
        src = (root / rel).read_text(encoding="utf-8")
        lines = src.splitlines()
        tree = ast.parse(src)
        mod_doc = ""
        if (
            tree.body
            and isinstance(tree.body[0], ast.Expr)
            and isinstance(tree.body[0].value, ast.Constant)
            and isinstance(tree.body[0].value.value, str)
        ):
            mod_doc = " ".join(tree.body[0].value.value.split())
        files_info.append({"file": rel, "lines": len(lines), "module_doc": mod_doc})

        for node in ast.walk(tree):
            if isinstance(node, ast.Name) and len(node.id) > 1:
                var_counts[node.id] += 1
            elif isinstance(node, ast.arg) and len(node.arg) > 1:
                var_counts[node.arg] += 1

        def walk(node, prefix=""):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                qname = f"{prefix}.{node.name}" if prefix else node.name
                kind = "class" if isinstance(node, ast.ClassDef) else ("closure" if prefix else "def")
                fn_args = []
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    all_a = list(node.args.posonlyargs) + list(node.args.args)
                    if node.args.vararg:
                        all_a.append(node.args.vararg)
                    all_a += list(node.args.kwonlyargs)
                    if node.args.kwarg:
                        all_a.append(node.args.kwarg)
                    for a in all_a:
                        ann = ast.unparse(a.annotation) if a.annotation else ""
                        fn_args.append([a.arg, ann])
                doc = ""
                if (
                    node.body
                    and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)
                ):
                    doc = " ".join(node.body[0].value.value.split())
                preview = " | ".join(
                    l.strip() for l in lines[node.lineno - 1 : min(node.end_lineno, node.lineno + 6)]
                )[:240]
                defs_info.append({
                    "key": f"{rel}::{node.lineno}",
                    "file": rel,
                    "lineno": node.lineno,
                    "end_lineno": node.end_lineno,
                    "kind": kind,
                    "name": node.name,
                    "qname": qname,
                    "args": fn_args,
                    "doc": doc,
                    "preview": preview,
                })
                new_prefix = qname
            else:
                new_prefix = prefix
            for ch in ast.iter_child_nodes(node):
                walk(ch, new_prefix)

        walk(tree)

    def_names = {d["name"] for d in defs_info}
    top_vars = [
        [k, v] for k, v in var_counts.most_common(180)
        if k not in PY_KEYWORDS and k not in def_names
    ][:120]

    report = {
        "root": str(root),
        "total_files": len(files_info),
        "total_lines": sum(f["lines"] for f in files_info),
        "total_defs": len(defs_info),
        "undocumented_defs": sum(1 for d in defs_info if not d["doc"]),
        "files": files_info,
        "defs": defs_info,
        "top_vars": top_vars,
    }
    payload = json.dumps(report, ensure_ascii=False, indent=2)
    if args.out:
        out_p = pathlib.Path(args.out)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(payload, encoding="utf-8")
        print(
            f"Inventory written to {out_p}: {report['total_files']} files, "
            f"{report['total_lines']} lines, {report['total_defs']} defs/closures "
            f"({report['undocumented_defs']} without docstring)"
        )
    else:
        print(payload)


def slug(rel_path: str) -> str:
    return "file-" + re.sub(r"[^A-Za-z0-9_-]", "-", rel_path)


def collect_var_defs(src_root: pathlib.Path, rels: list[str]):
    """AST-index variable definitions (assignments, parameters, loop targets, module constants).
    Returns:
      file_var_defs: {rel: {name: sorted [lineno, ...]}}
      global_var_defs: {name: "rel::lineno"}  (module-level constants / assignments)
    """
    file_var_defs = {}
    global_var_defs = {}

    def record_target(t, ln, fmap):
        if isinstance(t, ast.Name):
            fmap.setdefault(t.id, set()).add(ln)
        elif isinstance(t, (ast.Tuple, ast.List)):
            for elt in t.elts:
                record_target(elt, ln, fmap)
        elif isinstance(t, ast.Starred):
            record_target(t.value, ln, fmap)

    for rel in rels:
        src = (src_root / rel).read_text(encoding="utf-8")
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        fmap = {}
        # Module-level assignments -> global_var_defs
        for stmt in tree.body:
            if isinstance(stmt, ast.Assign):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name) and tgt.id not in global_var_defs:
                        global_var_defs[tgt.id] = f"{rel}::{stmt.lineno}"
                    elif isinstance(tgt, (ast.Tuple, ast.List)):
                        for elt in tgt.elts:
                            if isinstance(elt, ast.Name) and elt.id not in global_var_defs:
                                global_var_defs[elt.id] = f"{rel}::{stmt.lineno}"
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                if stmt.target.id not in global_var_defs:
                    global_var_defs[stmt.target.id] = f"{rel}::{stmt.lineno}"

        # All assignments, parameters, for/with targets inside the file
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign):
                for tgt in node.targets:
                    record_target(tgt, node.lineno, fmap)
            elif isinstance(node, ast.AnnAssign):
                record_target(node.target, node.lineno, fmap)
            elif isinstance(node, (ast.For, ast.AsyncFor)):
                record_target(node.target, node.lineno, fmap)
            elif isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if item.optional_vars is not None:
                        record_target(item.optional_vars, node.lineno, fmap)
            elif isinstance(node, ast.comprehension):
                record_target(node.target, getattr(node.target, "lineno", 1), fmap)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                all_a = list(node.args.posonlyargs) + list(node.args.args) + list(node.args.kwonlyargs)
                if node.args.vararg:
                    all_a.append(node.args.vararg)
                if node.args.kwarg:
                    all_a.append(node.args.kwarg)
                for a in all_a:
                    fmap.setdefault(a.arg, set()).add(getattr(a, "lineno", node.lineno))

        file_var_defs[rel] = {k: sorted(v) for k, v in fmap.items()}
    return file_var_defs, global_var_defs


def _infer_expr_type(node: ast.AST, fallback: str = "var") -> str:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bool):
            return "bool"
        if isinstance(node.value, int):
            return "int"
        if isinstance(node.value, float):
            return "float"
        if isinstance(node.value, str):
            return "str"
    if isinstance(node, ast.Tuple):
        return "tuple"
    if isinstance(node, ast.List) or isinstance(node, ast.ListComp):
        return "list"
    if isinstance(node, ast.Dict) or isinstance(node, ast.DictComp):
        return "dict"
    if isinstance(node, ast.Set):
        return "set"
    if isinstance(node, (ast.Compare, ast.BoolOp)):
        return "bool"
    if isinstance(node, ast.BinOp):
        if isinstance(node.op, (ast.FloorDiv, ast.Mod, ast.LShift, ast.RShift, ast.BitAnd, ast.BitOr, ast.BitXor)):
            return "int / i32"
        return "expr"
    if isinstance(node, ast.Call):
        fn = node.func
        if isinstance(fn, ast.Name):
            if fn.id in ("int", "float", "str", "bool", "dict", "list", "tuple"):
                return fn.id
            if fn.id in ("_rsrc", "_rsrc_of", "buffer_rsrc_at"):
                return "BufferRsrc (V#)"
            if fn.id in ("_load_i32", "_u", "_uniform", "_readlane", "_latomic_add", "lane0_add"):
                return "fx.Int32"
            if fn.id == "Vec":
                return "fx.Vector"
            if fn.id == "SimpleNamespace":
                return "SimpleNamespace"
            if fn.id in ("zeros", "symmetric", "peer_table"):
                return "torch.Tensor"
        elif isinstance(fn, ast.Attribute):
            attr = fn.attr
            if attr in ("Int32", "Uint32", "Int64", "Uint64", "Float32", "BFloat16", "Bool"):
                return f"fx.{attr}"
            if attr == "make_rmem_tensor":
                return "rmem Tensor"
            if attr in ("zeros", "empty", "full", "tensor", "arange"):
                return "torch.Tensor"
            if attr == "select":
                return "fx.Value"
            if attr == "bitcast":
                return "fx.Value"
    return fallback


def _extract_comment_for_line(lines: list[str], lineno: int) -> str:
    """Return inline # comment on lineno, or contiguous preceding # comment lines."""
    idx = lineno - 1
    if 0 <= idx < len(lines) and "#" in lines[idx]:
        # Ignore '#' inside quotes by simple check
        code_part, _, cmt = lines[idx].partition("#")
        if code_part.count('"') % 2 == 0 and code_part.count("'") % 2 == 0 and cmt.strip():
            return cmt.strip()
    above = []
    j = idx - 1
    while j >= 0 and lines[j].strip().startswith("#"):
        txt = lines[j].strip().lstrip("#").strip()
        if txt and not txt.startswith("----"):
            above.append(txt)
        j -= 1
    if above:
        above.reverse()
        return " ".join(above)[:220]
    return ""


def collect_global_meta(src_root: pathlib.Path, rels: list[str]):
    """Extract module-level global variable assignments, inferred types, and comments.
    Returns:
      file_globals: {rel: {name: {type, value, comment, def}}}
      all_globals:  {name: {type, value, comment, def}}
    """
    file_globals = {}
    all_globals = {}

    def record(rel, lines, name, val_node, lineno, ann_str=""):
        if name == "__all__":
            return
        try:
            val_src = ast.unparse(val_node) if val_node is not None else ""
        except Exception:
            val_src = ""
        if len(val_src) > 120:
            val_src = val_src[:117] + "..."
        vtype = ann_str or (_infer_expr_type(val_node) if val_node is not None else "global")
        cmt = _extract_comment_for_line(lines, lineno)
        entry = {"type": vtype, "value": val_src, "comment": cmt, "def": f"{rel}::{lineno}"}
        file_globals.setdefault(rel, {})[name] = entry
        if name not in all_globals:
            all_globals[name] = entry

    for rel in rels:
        src = (src_root / rel).read_text(encoding="utf-8")
        lines = src.splitlines()
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for stmt in tree.body:
            if isinstance(stmt, ast.Assign):
                for tgt in stmt.targets:
                    if isinstance(tgt, ast.Name):
                        record(rel, lines, tgt.id, stmt.value, stmt.lineno)
                    elif isinstance(tgt, (ast.Tuple, ast.List)):
                        rhs_elts = (
                            stmt.value.elts
                            if isinstance(stmt.value, (ast.Tuple, ast.List))
                            and len(stmt.value.elts) == len(tgt.elts)
                            else None
                        )
                        for idx, elt in enumerate(tgt.elts):
                            if isinstance(elt, ast.Name):
                                rnode = rhs_elts[idx] if rhs_elts is not None else stmt.value
                                record(rel, lines, elt.id, rnode, stmt.lineno)
            elif isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
                ann = ast.unparse(stmt.annotation) if stmt.annotation else ""
                record(rel, lines, stmt.target.id, stmt.value, stmt.lineno, ann)
    return file_globals, all_globals


def collect_single_def_locals(src_root: pathlib.Path, rels: list[str]) -> dict:
    """AST-extract any local variable that is bound EXACTLY ONCE in its enclosing
    function/method/closure scope via Assign or AnnAssign.
    Returns:
      {"rel::lineno::name": [inferred_type, assign_expr, comment, scope_label]}
    """
    result = {}

    def unpack_names(tgt):
        if isinstance(tgt, ast.Name):
            return [tgt.id]
        if isinstance(tgt, (ast.Tuple, ast.List)):
            out = []
            for elt in tgt.elts:
                out.extend(unpack_names(elt))
            return out
        if isinstance(tgt, ast.Starred):
            return unpack_names(tgt.value)
        return []

    def analyze_func(rel, lines, fn_node, qname):
        counts = collections.Counter()
        defs = {}  # name -> (lineno, val_node, ann_str)

        # Count parameters so reassigned params are not treated as single-def assigns
        all_a = list(fn_node.args.posonlyargs) + list(fn_node.args.args) + list(fn_node.args.kwonlyargs)
        if fn_node.args.vararg:
            all_a.append(fn_node.args.vararg)
        if fn_node.args.kwarg:
            all_a.append(fn_node.args.kwarg)
        for a in all_a:
            counts[a.arg] += 1

        def walk_body(stmts):
            for st in stmts:
                if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    # Do not mix nested scope bindings into outer scope; analyze nested separately
                    if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        analyze_func(rel, lines, st, f"{qname}.{st.name}" if qname else st.name)
                    else:
                        for sub in st.body:
                            if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                                analyze_func(rel, lines, sub, f"{qname}.{st.name}.{sub.name}" if qname else f"{st.name}.{sub.name}")
                    continue
                if isinstance(st, ast.Assign):
                    for tgt in st.targets:
                        if isinstance(tgt, ast.Name):
                            counts[tgt.id] += 1
                            defs[tgt.id] = (st.lineno, st.value, "")
                        elif isinstance(tgt, (ast.Tuple, ast.List)):
                            rhs_elts = (
                                st.value.elts
                                if isinstance(st.value, (ast.Tuple, ast.List))
                                and len(st.value.elts) == len(tgt.elts)
                                else None
                            )
                            for idx, elt in enumerate(tgt.elts):
                                if isinstance(elt, ast.Name):
                                    counts[elt.id] += 1
                                    rnode = rhs_elts[idx] if rhs_elts is not None else st.value
                                    defs[elt.id] = (st.lineno, rnode, "")
                                else:
                                    for nm in unpack_names(elt):
                                        counts[nm] += 1
                        else:
                            for nm in unpack_names(tgt):
                                counts[nm] += 1
                elif isinstance(st, ast.AnnAssign):
                    if isinstance(st.target, ast.Name):
                        counts[st.target.id] += 1
                        ann = ast.unparse(st.annotation) if st.annotation else ""
                        if st.value is not None:
                            defs[st.target.id] = (st.lineno, st.value, ann)
                elif isinstance(st, ast.AugAssign):
                    for nm in unpack_names(st.target):
                        counts[nm] += 2
                elif isinstance(st, (ast.For, ast.AsyncFor)):
                    for nm in unpack_names(st.target):
                        counts[nm] += 2
                    walk_body(st.body)
                    walk_body(st.orelse)
                elif isinstance(st, (ast.If, ast.While)):
                    walk_body(st.body)
                    walk_body(st.orelse)
                elif isinstance(st, (ast.With, ast.AsyncWith)):
                    for item in st.items:
                        if item.optional_vars is not None:
                            for nm in unpack_names(item.optional_vars):
                                counts[nm] += 2
                    walk_body(st.body)
                elif isinstance(st, ast.Try):
                    walk_body(st.body)
                    for h in st.handlers:
                        if h.name:
                            counts[h.name] += 2
                        walk_body(h.body)
                    walk_body(st.orelse)
                    walk_body(st.finalbody)

        walk_body(fn_node.body)
        scope_label = f"local · {qname}"
        for name, (ln, val_node, ann_str) in defs.items():
            if counts[name] != 1 or name == "_":
                continue
            try:
                val_src = ast.unparse(val_node)
            except Exception:
                continue
            if len(val_src) > 120:
                val_src = val_src[:117] + "..."
            vtype = ann_str or _infer_expr_type(val_node, "local")
            cmt = _extract_comment_for_line(lines, ln)
            result[f"{rel}::{ln}::{name}"] = [vtype, val_src, cmt, scope_label]

    for rel in rels:
        src = (src_root / rel).read_text(encoding="utf-8")
        lines = src.splitlines()
        try:
            tree = ast.parse(src)
        except SyntaxError:
            continue
        for stmt in tree.body:
            if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                analyze_func(rel, lines, stmt, stmt.name)
            elif isinstance(stmt, ast.ClassDef):
                for sub in stmt.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        analyze_func(rel, lines, sub, f"{stmt.name}.{sub.name}")
    return result


def extract_sources_from_html(html_path: pathlib.Path, dst_dir: pathlib.Path) -> list[str]:
    """Recover embedded Python source files from an existing codebook HTML into dst_dir."""
    text = html_path.read_text(encoding="utf-8")
    cell_re = re.compile(
        r'<details class="src-cell"[^>]*>.*?<span class="src-path">📄 ([^<]+)</span>'
        r'.*?<div class="src-body">(.*?)</div>\s*</details>',
        re.S,
    )
    line_re = re.compile(r'<span class="lc">(.*?)</span>(?:<span class="note-pill"[^>]*>.*?</span>)*</div>')
    deep_pill_re = re.compile(r'<span class="deep-pill"[^>]*>.*?</span>')
    tag_re = re.compile(r'<[^>]+>')
    rels = []
    for cm in cell_re.finditer(text):
        rel = html.unescape(cm.group(1)).strip()
        body = cm.group(2)
        lines = []
        for lm in line_re.finditer(body):
            raw = deep_pill_re.sub("", lm.group(1))
            plain = tag_re.sub("", raw)
            lines.append("" if plain == "&nbsp;" else html.unescape(plain))
        out_f = dst_dir / rel
        out_f.parent.mkdir(parents=True, exist_ok=True)
        out_f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rels.append(rel)
    if not rels:
        raise SystemExit(f"No embedded source cells found in HTML: {html_path}")
    return sorted(rels)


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
        rel, ln_s = fkey.split("::")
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
        file_ovr = file_var_overrides.get(rel_path, {})
        def_span = None
        if func_key:
            dm = DEF_LINE_RE.match(line)
            if dm:
                def_span = dm.span(3)
        out = []
        pos = 0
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
        return "".join(out)

    _block_tag_re = re.compile(r"<(?:table|ul|ol|p|div|br|pre|blockquote|h[1-6])\b", re.I)
    _strip_tag_re = re.compile(r"<[^>]+>")
    _note_ref_re = re.compile(r"\[\[([^\[\]]+)\]\]")
    short_notes = {}
    note_by_loc = {}
    stats["pill_notes"] = 0

    def _is_short_pill(nbody: str, nopts: dict) -> bool:
        if nopts.get("display") == "float":
            return True
        if nopts.get("display") == "static":
            return False
        if "\n" in nbody or _block_tag_re.search(nbody):
            return False
        return True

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
        before_map = {}
        pill_map = {}
        used = set()
        for idx, line in enumerate(lines):
            for ai, entry in enumerate(annots):
                needle, ntitle, nbody = entry[0], entry[1], entry[2]
                nopts = entry[3] if len(entry) > 3 and isinstance(entry[3], dict) else {}
                if ai not in used and needle in line:
                    indent = len(line) - len(line.lstrip(" "))
                    if _is_short_pill(nbody, nopts):
                        pill_map.setdefault(idx, []).append((needle, ntitle, nbody, nopts))
                    else:
                        before_map.setdefault(idx, []).append((needle, ntitle, nbody, indent, nopts))
                    used.add(ai)
        for ai, entry in enumerate(annots):
            if ai not in used:
                stats["missed_notes"].append((rel_path, entry[0]))

        fslug = slug(rel_path)
        func_cnt = 0
        rows_html = []
        for i, line in enumerate(lines, start=1):
            loc_idx = 0
            if (i - 1) in before_map:
                for needle, ntitle, nbody, indent, nopts in before_map[i - 1]:
                    stats["notes"] += 1
                    loc_str = f"{rel_path}:{i}:{loc_idx}"
                    bnid = f"b::{loc_str}"
                    short_notes[bnid] = [ntitle, nbody, f"{rel_path}::{i}", nopts, needle, loc_str]
                    note_by_loc[loc_str] = bnid
                    if loc_idx == 0:
                        note_by_loc[f"{rel_path}:{i}"] = bnid
                    loc_idx += 1
                    pad_ch = min(indent, 24)
                    rows_html.append(
                        f'<div class="nb-annot" data-static-note="{html.escape(bnid)}" style="margin-left: calc(58px + {pad_ch}ch);">'
                        f'<span class="nb-annot-tools">'
                        f'<button class="nb-tool-btn" data-copy-ref="{html.escape(loc_str)}" title="复制引用 [[{html.escape(loc_str)}]]">🔗</button>'
                        f'<button class="nb-tool-btn nb-edit-only" data-edit-note="{html.escape(bnid)}" title="编辑此精注">✏️</button>'
                        f'</span>'
                        f'<span class="nb-annot-t">▸ {html.escape(ntitle)}：</span>{nbody}</div>'
                    )
            fkey = f"{rel_path}::{i}"
            has_func = fkey in func_docs
            has_deep = fkey in func_deep_dives
            if has_func:
                func_cnt += 1
            hl = highlight_line(line, rel_path, i, fkey if has_func else "") or "&nbsp;"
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
                    note_pills_parts.append(
                        f'<span class="note-pill" data-note="{nid}"{disp_attr}{trig_attr}{clk_attr}>▸ {html.escape(ititle)}</span>'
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

    page = HTML_TEMPLATE.replace("__TITLE__", html.escape(title)) \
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


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>__TITLE__</title>
<style>
  :root {
    --bg: #fafbfc; --bg-sidebar: #f3f5f8; --bg-card: #ffffff;
    --bg-code: #0d1117; --bg-callout: #f0f6ff; --bg-warn: #fff8eb;
    --text: #1f2328; --text-muted: #59636e; --text-code: #e6edf3;
    --border: #d8dee4; --accent: #0969da; --accent-soft: #ddf4ff;
    --warn-border: #d4a72c; --shadow: 0 1px 3px rgba(31,35,40,0.06), 0 4px 12px rgba(31,35,40,0.04);
    --sidebar-w: 300px; --drawer-w: 44vw;
    --font-sans: -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif;
    --font-mono: "JetBrains Mono", "Fira Code", ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  }
  [data-theme="dark"] {
    --bg: #0d1117; --bg-sidebar: #131820; --bg-card: #161b22;
    --bg-code: #090d12; --bg-callout: #122136; --bg-warn: #2a2110;
    --text: #e6edf3; --text-muted: #8b949e; --text-code: #e6edf3;
    --border: #30363d; --accent: #58a6ff; --accent-soft: #1b2f4a;
    --shadow: 0 2px 8px rgba(0,0,0,0.35);
  }
  * { box-sizing: border-box; }
  html { scroll-behavior: smooth; }
  body { margin: 0; font-family: var(--font-sans); background: var(--bg); color: var(--text); line-height: 1.7; font-size: 15px; display: flex; min-height: 100vh; }
  #progress-bar { position: fixed; top: 0; left: 0; height: 3px; width: 0%; z-index: 1000; background: linear-gradient(90deg, #0969da, #2da44e, #a371f7); }
  aside.sidebar { position: fixed; top: 0; left: 0; width: var(--sidebar-w); height: 100vh; background: var(--bg-sidebar); border-right: 1px solid var(--border); display: flex; flex-direction: column; z-index: 100; }
  .sidebar-header { padding: 16px 16px 12px; border-bottom: 1px solid var(--border); }
  .book-badge { display: inline-block; font-size: 11px; font-weight: 700; letter-spacing: 0.05em; color: var(--accent); background: var(--accent-soft); padding: 2px 8px; border-radius: 999px; margin-bottom: 5px; }
  .sidebar-title { margin: 0; font-size: 15.5px; font-weight: 700; }
  .sidebar-sub { font-size: 11.5px; color: var(--text-muted); margin-top: 3px; }
  .sidebar-controls { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; padding: 10px 14px; border-bottom: 1px solid var(--border); }
  .btn-sm { border: 1px solid var(--border); background: var(--bg-card); color: var(--text); font-size: 11.5px; padding: 5px 6px; border-radius: 6px; cursor: pointer; font-family: var(--font-sans); }
  .btn-sm:hover { border-color: var(--accent); color: var(--accent); }
  .sidebar-tabs { display: flex; border-bottom: 1px solid var(--border); }
  .tab-btn { flex: 1; padding: 8px; border: none; background: transparent; color: var(--text-muted); font-size: 12.5px; font-weight: 600; cursor: pointer; border-bottom: 2px solid transparent; }
  .tab-btn.active { color: var(--accent); border-bottom-color: var(--accent); }
  nav.toc { flex: 1; overflow-y: auto; padding: 10px 8px 28px; }
  nav.toc.hidden { display: none; }
  .toc a { display: flex; align-items: baseline; gap: 7px; padding: 5px 9px; border-radius: 6px; text-decoration: none; color: var(--text); font-size: 13px; line-height: 1.4; }
  .toc a:hover, .toc a.active { background: var(--accent-soft); color: var(--accent); font-weight: 600; }
  .toc-num { font-family: var(--font-mono); font-size: 11px; color: var(--text-muted); min-width: 22px; }
  main.content { margin-left: var(--sidebar-w); flex: 1; max-width: 1040px; padding: 32px 44px 96px; }
  .hero { background: var(--bg-card); border: 1px solid var(--border); border-radius: 14px; padding: 26px 30px; box-shadow: var(--shadow); margin-bottom: 28px; }
  .hero h1 { margin: 0 0 8px; font-size: 26px; }
  .hero p { margin: 6px 0; color: var(--text-muted); }
  .pill-row { display: flex; flex-wrap: wrap; gap: 7px; margin-top: 12px; }
  .pill { font-family: var(--font-mono); font-size: 11.5px; background: var(--bg-sidebar); border: 1px solid var(--border); padding: 2px 9px; border-radius: 999px; }
  section.chapter { margin-top: 44px; padding-top: 22px; border-top: 1px solid var(--border); }
  .chapter-label { font-family: var(--font-mono); font-size: 11.5px; font-weight: 700; color: var(--accent); text-transform: uppercase; }
  h2 { margin: 4px 0 12px; font-size: 22px; }
  h3.src-section-title { margin: 22px 0 10px; font-size: 15px; color: var(--text-muted); }
  .file-chips { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
  .file-chip { font-family: var(--font-mono); font-size: 12px; padding: 3px 9px; border-radius: 6px; background: var(--accent-soft); color: var(--accent); text-decoration: none; border: 1px solid transparent; }
  .file-chip:hover { border-color: var(--accent); }
  .callout { border-left: 4px solid var(--accent); background: var(--bg-callout); padding: 12px 15px; border-radius: 0 8px 8px 0; margin: 14px 0; font-size: 14px; }
  .callout.warn { border-left-color: var(--warn-border); background: var(--bg-warn); }
  main.content table { width: 100%; border-collapse: collapse; margin: 14px 0; font-size: 13.5px; background: var(--bg-card); border: 1px solid var(--border); border-radius: 8px; overflow: hidden; }
  main.content th, main.content td { padding: 8px 11px; border-bottom: 1px solid var(--border); text-align: left; vertical-align: top; }
  main.content th { background: var(--bg-sidebar); font-weight: 600; }
  main.content tr:last-child td { border-bottom: none; }
  .principles h3 { margin: 26px 0 10px; font-size: 17.5px; color: var(--accent); }
  .principles h4 { margin: 18px 0 6px; font-size: 15px; }
  .flow-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin: 16px 0; }
  .flow-card { background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 15px 18px; box-shadow: var(--shadow); }
  .flow-card h4 { margin: 0 0 8px; font-size: 15px; }
  .flow-card ul { margin: 6px 0 0; padding-left: 18px; font-size: 13.5px; }
  @media (max-width: 900px) { .flow-grid { grid-template-columns: 1fr; } }
  .diagram-box { background: var(--bg-card); border: 1px solid var(--border); border-radius: 10px; padding: 16px 14px 10px; margin: 18px 0; box-shadow: var(--shadow); overflow-x: auto; }
  .diagram-caption { text-align: center; font-size: 12px; color: var(--text-muted); margin-top: 8px; }
  svg.diagram { display: block; margin: 0 auto; max-width: 100%; height: auto; }
  details.src-cell { border: 1px solid var(--border); border-radius: 10px; margin: 12px 0; background: var(--bg-code); color: var(--text-code); overflow: hidden; box-shadow: var(--shadow); transition: box-shadow 0.25s; }
  details.src-cell.flash { box-shadow: 0 0 0 3px var(--accent); }
  summary.src-summary { display: flex; justify-content: space-between; align-items: center; padding: 10px 15px; background: #161b22; color: #e6edf3; cursor: pointer; font-family: var(--font-mono); font-size: 13px; font-weight: 600; user-select: none; border-bottom: 1px solid #262c36; }
  summary.src-summary:hover { background: #1e2530; }
  .src-meta { display: flex; gap: 8px; font-size: 11.5px; font-weight: 500; }
  .badge-lines { background: #262c36; color: #9da7b3; padding: 2px 8px; border-radius: 999px; }
  .badge-mod { background: #143326; color: #56d364; padding: 2px 8px; border-radius: 999px; border: 1px solid #238636; cursor: help; }
  .badge-doczh { background: #271e3d; color: #d2a8ff; padding: 2px 8px; border-radius: 999px; }
  .badge-annots { background: #1c3252; color: #79c0ff; padding: 2px 8px; border-radius: 999px; }
  .src-body { padding: 10px 0; overflow-x: auto; font-family: var(--font-mono); font-size: 12.2px; line-height: 1.55; }
  .code-line { display: flex; align-items: baseline; padding: 0 14px 0 6px; white-space: pre; transition: background 0.35s; }
  .code-line:hover { background: rgba(88, 166, 255, 0.08); }
  .code-line.jump-hit { background: rgba(210, 153, 34, 0.30) !important; box-shadow: inset 3px 0 0 #d29922; }
  .ask-line-btn {
    display: inline-block; width: 18px; flex-shrink: 0; text-align: center; font-size: 11px;
    opacity: 0; cursor: pointer; user-select: none; transition: opacity 0.12s;
  }
  .add-note-btn {
    display: none; width: 15px; flex-shrink: 0; text-align: center; font-size: 12px; font-weight: 700;
    color: #58a6ff; opacity: 0; cursor: pointer; user-select: none; transition: opacity 0.12s;
  }
  body.can-note-edit .add-note-btn { display: inline-block; }
  .code-line:hover .ask-line-btn, .ask-line-btn:hover,
  .code-line:hover .add-note-btn, .add-note-btn:hover { opacity: 0.95; }
  .nb-annot-tools { float: right; display: inline-flex; gap: 4px; margin-left: 8px; opacity: 0.68; }
  .nb-annot:hover .nb-annot-tools { opacity: 1; }
  .nb-tool-btn {
    border: 1px solid rgba(88, 166, 255, 0.28); background: rgba(22, 27, 34, 0.72);
    color: #8cc8ff; font-size: 11px; padding: 0 5px;
    border-radius: 4px; cursor: pointer; line-height: 1.5;
  }
  .nb-tool-btn:hover { background: #1f6feb; border-color: #58a6ff; color: #fff; }
  .nb-edit-only { display: none; }
  body.can-note-edit .nb-edit-only { display: inline-flex; }
  .note-editor {
    margin: 5px 18px 8px 58px; padding: 10px 12px; border: 1px solid #388bfd; border-radius: 8px;
    background: #111824; color: #e6edf3; font-family: var(--font-sans); font-size: 12.5px;
    white-space: normal; box-shadow: 0 8px 24px rgba(0,0,0,0.45);
  }
  .ne-head { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px; font-weight: 600; color: #79c0ff; font-size: 12px; }
  .ne-row { display: flex; gap: 8px; align-items: center; margin-bottom: 7px; flex-wrap: wrap; }
  .ne-input, .ne-textarea, .ne-select {
    background: #161b22; color: #e6edf3; border: 1px solid #30415d; border-radius: 6px;
    font-family: var(--font-sans); font-size: 12.5px; padding: 5px 9px;
  }
  .ne-input { flex: 1; min-width: 200px; }
  .ne-textarea { width: 100%; min-height: 76px; resize: vertical; font-family: var(--font-mono); font-size: 12px; line-height: 1.5; }
  .ne-input:focus, .ne-textarea:focus, .ne-select:focus { outline: none; border-color: #58a6ff; }
  .ne-lbl { font-size: 11.5px; color: #8b949e; }
  .ne-foot { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-top: 8px; flex-wrap: wrap; }
  .ne-hint { font-size: 11px; color: #8b949e; font-family: var(--font-mono); }
  .ne-btns { display: flex; gap: 6px; }
  .ne-save { padding: 4px 13px; border-radius: 6px; border: none; background: #238636; color: #fff; font-weight: 600; font-size: 12px; cursor: pointer; }
  .ne-save:hover { background: #2ea043; }
  .ne-del { padding: 4px 10px; border-radius: 6px; border: 1px solid #8b3a3a; background: #2a1418; color: #ffa198; font-size: 12px; cursor: pointer; }
  .ne-del:hover { background: #6e262c; color: #fff; }
  .ne-cancel { padding: 4px 10px; border-radius: 6px; border: 1px solid #30415d; background: #1c2430; color: #c9d1d9; font-size: 12px; cursor: pointer; }
  .ne-cancel:hover { border-color: #58a6ff; color: #fff; }
  .sec-head-row { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .ask-sec-btn {
    border: 1px solid var(--border); background: var(--bg-card); color: var(--text-muted);
    font-size: 12px; padding: 4px 10px; border-radius: 999px; cursor: pointer; font-family: var(--font-sans);
  }
  .ask-sec-btn:hover { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
  #copilot-status { font-size: 11px; margin-top: 5px; font-family: var(--font-mono); color: var(--text-muted); }
  #copilot-status.online { color: #2da44e; }
  #copilot-status.offline { color: #d29922; }
  #sel-ask-btn {
    position: fixed; z-index: 9800; display: none; padding: 5px 11px; border-radius: 999px;
    border: 1px solid #388bfd; background: #161b22; color: #79c0ff; font-size: 12px; font-weight: 600;
    cursor: pointer; box-shadow: 0 6px 18px rgba(0,0,0,0.45); font-family: var(--font-sans);
  }
  #sel-ask-btn:hover { background: #1f6feb; color: #fff; }
  /* Inline Multi-Turn Q&A Box */
  .qa-box {
    margin: 10px 0 16px 0; border: 1px solid #388bfd; border-radius: 10px;
    background: #111824; color: #e6edf3; font-family: var(--font-sans); font-size: 13px;
    white-space: normal; overflow: hidden; box-shadow: 0 6px 22px rgba(0,0,0,0.32);
  }
  .src-body .qa-box { margin: 8px 16px 12px 46px; }
  .qa-head {
    display: flex; justify-content: space-between; align-items: center; gap: 10px;
    padding: 8px 12px; background: #172234; border-bottom: 1px solid #26364f; font-size: 12px;
  }
  .qa-loc {
    font-family: var(--font-mono); color: #79c0ff; font-weight: 600;
    min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
  }
  .qa-head-btns { display: flex; gap: 6px; flex-shrink: 0; }
  .qa-mini-btn {
    border: 1px solid #30415d; background: #1c2940; color: #c9d1d9;
    font-size: 11.5px; padding: 3px 9px; border-radius: 5px; cursor: pointer;
    white-space: nowrap; flex-shrink: 0;
  }
  .qa-mini-btn:hover { border-color: #58a6ff; color: #fff; }
  .qa-warn {
    padding: 9px 13px; background: #2c220e; border-bottom: 1px solid #5c4414;
    color: #f5c451; font-size: 12.2px; line-height: 1.55;
  }
  .qa-warn code { background: #3b2d12; border-color: #6b5018; color: #ffe08a; }
  .qa-msgs { max-height: 380px; overflow-y: auto; padding: 10px 12px; display: flex; flex-direction: column; gap: 8px; }
  .qa-msgs:empty { display: none; }
  .qa-msg { padding: 8px 11px; border-radius: 8px; line-height: 1.6; word-break: break-word; }
  .qa-msg-user { align-self: flex-end; max-width: 86%; background: #1d3b66; color: #e6edf3; border: 1px solid #2f5b99; }
  .qa-msg-bot { align-self: flex-start; max-width: 96%; background: #161b22; color: #d6dee7; border: 1px solid #2d3540; }
  .qa-msg-bot > *:first-child { margin-top: 0; }
  .qa-msg-bot > *:last-child { margin-bottom: 0; }
  .qa-msg-bot p { margin: 6px 0; }
  .qa-msg-bot h1, .qa-msg-bot h2, .qa-msg-bot h3, .qa-msg-bot h4 { margin: 10px 0 5px; color: #79c0ff; font-weight: 700; line-height: 1.35; }
  .qa-msg-bot h1 { font-size: 15.5px; } .qa-msg-bot h2 { font-size: 14.5px; } .qa-msg-bot h3 { font-size: 13.5px; } .qa-msg-bot h4 { font-size: 13px; }
  .qa-msg-bot ul, .qa-msg-bot ol { margin: 5px 0 7px; padding-left: 20px; }
  .qa-msg-bot li { margin: 2px 0; }
  .qa-msg-bot blockquote { margin: 6px 0; padding: 4px 10px; border-left: 3px solid #388bfd; background: rgba(56,139,253,0.08); color: #b1bac4; border-radius: 0 5px 5px 0; }
  .qa-msg-bot hr { border: none; border-top: 1px solid #30363d; margin: 8px 0; }
  .qa-msg-bot table { width: 100%; border-collapse: collapse; margin: 7px 0; font-size: 12px; background: #0d1117; border: 1px solid #30363d; }
  .qa-msg-bot th, .qa-msg-bot td { padding: 5px 8px; border: 1px solid #30363d; text-align: left; }
  .qa-msg-bot th { background: #1c2430; color: #e6edf3; font-weight: 600; }
  .qa-msg-bot pre { background: #0b0f14; border: 1px solid #2b323c; padding: 8px 10px; border-radius: 6px; overflow-x: auto; font-family: var(--font-mono); font-size: 11.8px; margin: 7px 0; line-height: 1.5; white-space: pre; }
  .qa-msg-bot pre code { background: none; border: none; padding: 0; color: #e6edf3; }
  .qa-msg-bot code { background: #222b38; border-color: #313d4f; color: #a5d6ff; }
  .qa-msg-bot a { color: #58a6ff; text-decoration: underline; }
  .qa-msg-err { background: #31161b; border: 1px solid #8b2e3b; color: #ffa198; }
  .qa-input-row { display: flex; flex-direction: column; gap: 8px; padding: 10px 12px; background: #0e141f; border-top: 1px solid #223047; }
  .qa-input {
    width: 100%; resize: vertical; min-height: 54px; max-height: 180px; padding: 8px 11px;
    border-radius: 7px; border: 1px solid #30415d; background: #161b22; color: #e6edf3;
    font-family: var(--font-sans); font-size: 13px; line-height: 1.5;
  }
  .qa-input:focus { outline: none; border-color: #58a6ff; }
  .qa-action-bar { display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-wrap: wrap; }
  .qa-hint { font-size: 11px; color: #6e7681; }
  .qa-actions { display: flex; gap: 8px; flex-shrink: 0; margin-left: auto; }
  .qa-send {
    padding: 6px 15px; border-radius: 7px; border: none; background: #1f6feb; color: #fff;
    font-weight: 600; font-size: 12.5px; cursor: pointer; white-space: nowrap;
  }
  .qa-send:hover { background: #388bfd; }
  .qa-send:disabled { opacity: 0.45; cursor: not-allowed; }
  .qa-edit-btn {
    padding: 6px 13px; border-radius: 7px; border: 1px solid #d29922; background: #2c220e; color: #f5c451;
    font-weight: 600; font-size: 12.2px; cursor: pointer; white-space: nowrap;
  }
  .qa-edit-btn:hover { background: #9e6a03; color: #fff; border-color: #f5c451; }
  .qa-edit-btn:disabled { opacity: 0.4; cursor: not-allowed; }
  .qa-reload-btn {
    display: inline-block; margin-top: 8px; padding: 5px 12px; border-radius: 6px;
    border: 1px solid #3fb950; background: #143326; color: #7ee787;
    font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .qa-reload-btn:hover { background: #238636; color: #fff; }
  .qa-status-row {
    margin-top: 8px; display: flex; align-items: center; justify-content: space-between;
    gap: 8px; flex-wrap: wrap; font-size: 11.8px; color: #7ee787; font-family: var(--font-mono);
  }
  .qa-undo-btn {
    padding: 2px 9px; border-radius: 5px; border: 1px solid #8b3a3a; background: #2a1418;
    color: #ffa198; font-family: var(--font-sans); font-size: 11.5px; font-weight: 600;
    cursor: pointer; white-space: nowrap;
  }
  .qa-undo-btn:hover { background: #6e262c; color: #fff; border-color: #ff7b72; }
  .qa-undo-btn:disabled { opacity: 0.55; cursor: default; border-color: #30363d; background: #21262d; color: #8b949e; }
  #undo-edit-btn { display: none; grid-column: span 2; border-color: #8b3a3a; color: #ff7b72; }
  #undo-edit-btn:hover { border-color: #ff7b72; background: rgba(248, 81, 73, 0.14); color: #ffa198; }
  .qa-box.collapsed .qa-msgs, .qa-box.collapsed .qa-input-row, .qa-box.collapsed .qa-warn { display: none; }
  /* Function References / Callers Popover */
  #refs-popover {
    position: fixed; z-index: 9850; display: none; width: 470px; max-width: 92vw;
    background: #161b22; color: #e6edf3; border: 1px solid #a371f7; border-radius: 10px;
    box-shadow: 0 12px 34px rgba(0, 0, 0, 0.62); overflow: hidden; font-family: var(--font-sans);
  }
  .refs-head {
    display: flex; justify-content: space-between; align-items: center; gap: 8px;
    padding: 9px 13px; background: #1c1829; border-bottom: 1px solid #332a4d; font-size: 12.5px;
  }
  .refs-title { font-family: var(--font-mono); color: #d2a8ff; font-weight: 700; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .refs-list { max-height: 310px; overflow-y: auto; padding: 6px 0; }
  .refs-item {
    display: flex; flex-direction: column; gap: 2px; padding: 7px 13px; cursor: pointer;
    border-bottom: 1px solid rgba(48, 54, 61, 0.55); transition: background 0.12s;
  }
  .refs-item:last-child { border-bottom: none; }
  .refs-item:hover { background: rgba(163, 113, 247, 0.18); }
  .refs-loc { font-family: var(--font-mono); font-size: 11.5px; color: #79c0ff; font-weight: 600; }
  .refs-code { font-family: var(--font-mono); font-size: 11.5px; color: #c9d1d9; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .refs-empty { padding: 14px 15px; font-size: 12.5px; color: #8b949e; }
  .ln { min-width: 40px; padding-right: 8px; text-align: right; color: #545d68; user-select: none; }
  .fdoc-pad { display: inline-block; width: 18px; flex-shrink: 0; }
  .fdoc-pin { display: inline-block; width: 18px; flex-shrink: 0; text-align: center; color: #d2a8ff; font-weight: 700; font-style: italic; font-size: 11.5px; cursor: pointer; opacity: 0.82; user-select: none; }
  .fdoc-pin:hover { opacity: 1; color: #e9d5ff; }
  .lc { flex: 0 0 auto; }
  .note-pill {
    display: inline-flex; align-items: center; flex-shrink: 0;
    margin-left: 12px; padding: 0 9px; border-radius: 999px;
    background: rgba(56, 139, 253, 0.16); border: 1px solid rgba(88, 166, 255, 0.48);
    color: #8cc8ff; font-family: var(--font-sans); font-size: 11px; font-weight: 600;
    cursor: pointer; line-height: 1.52; user-select: none; white-space: nowrap;
    transition: background 0.12s, border-color 0.12s, color 0.12s;
  }
  .note-pill:hover, .note-pill.open { background: rgba(56, 139, 253, 0.32); border-color: #79c0ff; color: #ffffff; }
  .note-pill.pinned { background: rgba(56, 139, 253, 0.42); border-color: #9ecbff; color: #ffffff; box-shadow: 0 0 0 1px rgba(121, 192, 255, 0.35); }
  .ref-pill {
    display: inline-flex; align-items: center; padding: 0 6px; margin: 0 2px; border-radius: 999px;
    background: rgba(56, 139, 253, 0.18); border: 1px solid rgba(88, 166, 255, 0.55);
    color: #8cc8ff; font-family: var(--font-sans); font-size: 0.92em; font-weight: 600;
    text-decoration: none; cursor: pointer; line-height: 1.45; vertical-align: baseline;
    transition: background 0.12s, border-color 0.12s, color 0.12s;
  }
  .ref-pill:hover, .ref-pill.active { background: rgba(56, 139, 253, 0.38); border-color: #79c0ff; color: #ffffff; }
  .note-popover {
    position: fixed; z-index: 9920; width: 460px; max-width: 90vw; max-height: 62vh;
    display: flex; flex-direction: column; overflow: hidden;
    background: #161b22; color: #e6edf3; border: 1px solid #388bfd; border-radius: 10px;
    box-shadow: 0 12px 34px rgba(0, 0, 0, 0.65); font-family: var(--font-sans); font-size: 12.5px; line-height: 1.56;
  }
  .note-popover.pinned { border-color: #79c0ff; box-shadow: 0 12px 36px rgba(56, 139, 253, 0.28), 0 0 0 1px rgba(121, 192, 255, 0.4); }
  .np-head {
    display: flex; align-items: center; justify-content: space-between; gap: 8px;
    padding: 9px 12px; background: #141c29; border-bottom: 1px solid #26364f;
  }
  .np-head-left { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; min-width: 0; }
  .np-head-btns { display: flex; gap: 4px; flex-shrink: 0; }
  .np-btn {
    border: 1px solid #30415d; background: #1c2940; color: #c9d1d9;
    font-size: 11px; padding: 1px 6px; border-radius: 5px; cursor: pointer;
  }
  .np-btn:hover, .np-btn.on { border-color: #58a6ff; background: #1f6feb; color: #fff; }
  .np-body { padding: 10px 13px; overflow-y: auto; color: #d0d7de; }
  .np-body p { margin: 4px 0; }
  .np-body h4 { margin: 10px 0 4px; font-size: 13px; color: #79c0ff; }
  .np-body ul, .np-body ol { margin: 4px 0 6px; padding-left: 18px; }
  .np-body code { background: #26303d; border: 1px solid #364152; color: #a5d6ff; padding: 0 4px; border-radius: 3px; }
  .np-body table { width: 100%; border-collapse: collapse; margin: 7px 0; font-size: 11.8px; background: #101620; border: 1px solid #2b3648; }
  .np-body th, .np-body td { padding: 4px 8px; border: 1px solid #222c3c; text-align: left; color: #d0d7de; }
  .np-body th { background: #182232; color: #79c0ff; }
  .np-foot {
    padding: 6px 12px; border-top: 1px dotted #30363d; font-size: 11px;
    color: #8b949e; font-family: var(--font-mono); cursor: pointer; background: #12171f;
  }
  .np-foot:hover { color: #79c0ff; background: #172133; }
  .nb-annot.nb-annot-below { margin-top: 2px; margin-bottom: 4px; }
  body.hide-annots .note-pill { display: none; }
  .vtok { border-bottom: 1px dotted rgba(139, 148, 158, 0.50); cursor: help; border-radius: 2px; transition: background 0.12s; }
  .vtok[data-def] { cursor: pointer; }
  .vtok:hover { background: rgba(88, 166, 255, 0.22); border-bottom-color: #58a6ff; }
  .vtok.has-svg { border-bottom: 1.5px dashed rgba(56, 189, 248, 0.72); }
  .vtok.has-svg:hover { background: rgba(56, 189, 248, 0.25); border-bottom-color: #38bdf8; }
  .jtok { cursor: pointer; border-radius: 2px; transition: background 0.12s; }
  .jtok:hover { background: rgba(88, 166, 255, 0.16); text-decoration: underline dotted rgba(121, 192, 255, 0.7); }
  .ftok { border-bottom: 1px dotted rgba(210, 168, 255, 0.55); cursor: pointer; border-radius: 2px; transition: background 0.12s; }
  .ftok.fdef { color: #d2a8ff; border-bottom: 1px dashed rgba(210, 168, 255, 0.7); }
  .ftok:hover { background: rgba(163, 113, 247, 0.24); border-bottom-color: #d2a8ff; }
  .sym-hi-ref { background: rgba(56, 139, 253, 0.30) !important; box-shadow: 0 0 0 1px rgba(88, 166, 255, 0.78); border-radius: 3px; }
  .sym-hi-def { background: rgba(210, 153, 34, 0.38) !important; box-shadow: 0 0 0 1px rgba(240, 180, 41, 0.95); border-radius: 3px; }
  .line-jump {
    display: inline-block; font-family: var(--font-mono); font-size: 11.5px; padding: 0 6px;
    border-radius: 4px; background: rgba(56, 139, 253, 0.16); color: #79c0ff;
    text-decoration: none; cursor: pointer; border: 1px solid rgba(88, 166, 255, 0.32); margin: 0 2px;
  }
  .line-jump:hover { border-color: #79c0ff; background: rgba(56, 139, 253, 0.30); }
  #jump-back-btn {
    position: fixed; right: 24px; bottom: 24px; z-index: 950; display: none;
    padding: 8px 14px; border-radius: 999px; border: 1px solid #388bfd;
    background: #161b22; color: #79c0ff; font-family: var(--font-sans); font-size: 12.5px; font-weight: 600;
    cursor: pointer; box-shadow: 0 6px 20px rgba(0,0,0,0.45);
  }
  #jump-back-btn:hover { background: #1f6feb; color: #ffffff; }
  .vt-jump-hint { margin-top: 6px; padding-top: 4px; border-top: 1px dotted #30363d; font-size: 11px; color: #8b949e; font-family: var(--font-mono); }
  .nb-annot { margin: 2px 18px 1px 58px; padding: 3px 10px 4px 10px; border-left: 2px solid rgba(88, 166, 255, 0.55); background: rgba(56, 139, 253, 0.08); border-radius: 0 5px 5px 0; font-family: var(--font-sans); font-size: 12.2px; line-height: 1.52; color: #b8cde0; white-space: normal; }
  .nb-annot-t { font-weight: 600; color: #79c0ff; }
  .nb-annot-sub { font-family: var(--font-mono); font-size: 11.2px; color: #8b949e; margin: 2px 0 6px; }
  .nb-annot h4 { margin: 10px 0 4px; font-size: 12.8px; color: #79c0ff; }
  .nb-annot p { margin: 4px 0; }
  .nb-annot ul, .nb-annot ol { margin: 4px 0 6px; padding-left: 18px; }
  .nb-annot code { background: rgba(56, 139, 253, 0.16); border: 1px solid rgba(88, 166, 255, 0.22); color: #a5d6ff; padding: 0 4px; border-radius: 3px; }
  main.content .nb-annot table { width: 100%; border-collapse: collapse; margin: 7px 0; font-size: 12px; background: #101620; color: #d0d7de; border: 1px solid #2b3648; border-radius: 6px; overflow: hidden; }
  main.content .nb-annot th, main.content .nb-annot td { padding: 5px 9px; border-bottom: 1px solid #222c3c; border-right: 1px solid #1c2533; text-align: left; color: #d0d7de; }
  main.content .nb-annot th:last-child, main.content .nb-annot td:last-child { border-right: none; }
  main.content .nb-annot th { background: #182232; color: #79c0ff; font-weight: 600; }
  main.content .nb-annot tr:nth-child(even) td { background: rgba(255, 255, 255, 0.02); }
  main.content .nb-annot tr:last-child td { border-bottom: none; }
  body.hide-annots .nb-annot { display: none; }
  #var-tooltip { position: fixed; z-index: 9999; pointer-events: none; display: none; max-width: 440px; background: #161b22; color: #e6edf3; border: 1px solid #388bfd; border-radius: 10px; padding: 11px 14px; box-shadow: 0 10px 30px rgba(0, 0, 0, 0.58); font-family: var(--font-sans); font-size: 12.5px; line-height: 1.52; }
  #var-tooltip.func-tip { border-color: #a371f7; }
  #var-tooltip.mod-tip { border-color: #3fb950; }
  .vt-head { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-bottom: 6px; }
  .vt-name { font-family: var(--font-mono); font-size: 13.2px; font-weight: 700; color: #79c0ff; }
  .func-tip .vt-name { color: #d2a8ff; }
  .mod-tip .vt-name { color: #56d364; }
  .vt-badge { font-family: var(--font-mono); font-size: 10.5px; padding: 1px 6px; border-radius: 4px; background: #21262d; border: 1px solid #30363d; color: #d2a8ff; }
  .vt-shape { color: #7ee787; border-color: #238636; background: #12261e; }
  .vt-assign {
    margin: 5px 0 6px; padding: 4px 8px; border-radius: 5px;
    background: #0d1117; border: 1px solid #30363d;
    font-family: var(--font-mono); font-size: 11.5px; color: #f5c451;
    overflow-x: auto; white-space: pre-wrap; word-break: break-all;
  }
  .vt-assign-k { color: #8b949e; margin-right: 6px; }
  .vt-desc { color: #d0d7de; margin-bottom: 4px; }
  .vt-desc code { background: #26303d; border-color: #364152; color: #a5d6ff; }
  .vt-svg { margin-top: 8px; border-top: 1px solid #30363d; background: #0d1117; border-radius: 6px; padding: 6px; }
  .vt-svg svg { display: block; width: 100%; height: auto; }
  .ft-params { margin-top: 7px; padding-top: 6px; border-top: 1px solid #2b323c; font-size: 11.8px; max-height: 210px; overflow: hidden; }
  .ft-param-row { display: flex; gap: 6px; margin-bottom: 3px; align-items: baseline; }
  .ft-pname { font-family: var(--font-mono); color: #79c0ff; font-weight: 600; white-space: nowrap; }
  .ft-ptype { font-family: var(--font-mono); font-size: 10.5px; color: #a5d6ff; background: #21262d; padding: 0 5px; border-radius: 3px; white-space: nowrap; }
  .ft-pdesc { color: #b1bac4; }
  .ft-ret { margin-top: 6px; padding-top: 5px; border-top: 1px dashed #30363d; font-size: 11.8px; color: #7ee787; font-family: var(--font-mono); }
  .kw { color: #ff7b72; } .cm { color: #8b949e; font-style: italic; } .str { color: #a5d6ff; } .num { color: #79c0ff; } .dec { color: #d2a8ff; }
  code { font-family: var(--font-mono); font-size: 0.88em; background: var(--bg-sidebar); padding: 1px 5px; border-radius: 4px; border: 1px solid var(--border); }
  @media (max-width: 1020px) { aside.sidebar { display: none; } main.content { margin-left: 0; padding: 20px 16px 64px; } }
</style>
</head>
<body>
<div id="progress-bar"></div>
<div id="var-tooltip"></div>
<div id="refs-popover"></div>
<button id="sel-ask-btn">💬 问 Copilot</button>
<button id="jump-back-btn" title="Alt + ←">↩ 返回上一处 (Alt+←)</button>
<aside class="sidebar">
  <div class="sidebar-header">
    <div class="book-badge">__BADGE__</div>
    <h1 class="sidebar-title">__TITLE__</h1>
    <div class="sidebar-sub">__SUBTITLE__</div>
    <div id="copilot-status">⏳ 检测 Copilot CLI 后端...</div>
  </div>
  <div class="sidebar-controls">
    <button class="btn-sm" id="theme-toggle">🌓 明暗切换</button>
    <button class="btn-sm" id="annot-toggle">▸ 隐藏精注</button>
    <button class="btn-sm" id="open-all-src">📂 展开源码</button>
    <button class="btn-sm" id="close-all-src">📁 折叠源码</button>
    <button class="btn-sm" id="undo-edit-btn" title="撤销最近一次写入电子书的改动">↩ 撤销写入</button>
  </div>
  <div class="sidebar-tabs">
    <button class="tab-btn active" id="tab-ch">📚 章节导航</button>
    <button class="tab-btn" id="tab-fl">📄 __FILE_COUNT__ 文件索引</button>
  </div>
  <nav class="toc" id="toc-ch">
    <a href="#ch0"><span class="toc-num">00</span>全景图与阅读导航</a>
    __TOC_CH__
  </nav>
  <nav class="toc hidden" id="toc-fl">__TOC_FL__</nav>
</aside>
<main class="content">
  <div class="hero" id="ch0">
    <div class="book-badge">__HERO_BADGE__</div>
    <h1>__TITLE__</h1>
    <p>__HERO_DESC__</p>
    <div class="pill-row">__PILLS__</div>
  </div>
  __OVERVIEW_SVG__
  __PRINCIPLES__
  __CHAPTERS__
</main>
<script>
  const VAR_META = __VAR_META_JSON__;
  const LOCAL_DEFS = __LOCAL_DEFS_JSON__;
  const LAYOUT_SVGS = __LAYOUT_SVGS_JSON__;
  const FUNC_DOCS = __FUNC_DOCS_JSON__;
  const FUNC_REFS = __FUNC_REFS_JSON__;
  const SHORT_NOTES = __SHORT_NOTES_JSON__;
  const NOTE_BY_LOC = __NOTE_BY_LOC_JSON__;
  const MOD_DOCS = __MOD_DOCS_JSON__;
  const root = document.documentElement;
  if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) root.setAttribute("data-theme", "dark");
  document.getElementById("theme-toggle").onclick = () => root.setAttribute("data-theme", root.getAttribute("data-theme") === "dark" ? "light" : "dark");
  const annotBtn = document.getElementById("annot-toggle");
  annotBtn.onclick = () => { const h = document.body.classList.toggle("hide-annots"); annotBtn.textContent = h ? "▸ 显示精注" : "▸ 隐藏精注"; };
  document.getElementById("open-all-src").onclick = () => document.querySelectorAll("details.src-cell").forEach(d => d.open = true);
  document.getElementById("close-all-src").onclick = () => document.querySelectorAll("details.src-cell").forEach(d => d.open = false);
  const tabCh = document.getElementById("tab-ch"), tabFl = document.getElementById("tab-fl");
  const tocCh = document.getElementById("toc-ch"), tocFl = document.getElementById("toc-fl");
  tabCh.onclick = () => { tabCh.classList.add("active"); tabFl.classList.remove("active"); tocCh.classList.remove("hidden"); tocFl.classList.add("hidden"); };
  tabFl.onclick = () => { tabFl.classList.add("active"); tabCh.classList.remove("active"); tocFl.classList.remove("hidden"); tocCh.classList.add("hidden"); };
  function openFile(id) {
    const el = document.getElementById(id);
    if (!el) return;
    el.open = true; el.classList.remove("flash"); void el.offsetWidth; el.classList.add("flash");
    setTimeout(() => el.classList.remove("flash"), 1400);
  }
  function escHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  // ===== Auto Symbol & File:Line Linkifier for Notes, Popovers & Copilot Q&A =====
  const ALL_FILES = new Set();
  const FILE_BY_BASE = {};
  document.querySelectorAll("details.src-cell .src-path").forEach(el => {
    const rel = el.textContent.replace(/^📄\\s*/, "").trim();
    if (!rel) return;
    ALL_FILES.add(rel);
    const base = rel.split("/").pop();
    if (!FILE_BY_BASE[base]) FILE_BY_BASE[base] = rel;
  });
  const FUNC_BY_FILE = {};
  const FUNC_BY_NAME = {};
  for (const [fkey, info] of Object.entries(FUNC_DOCS)) {
    const rel = fkey.split("::")[0];
    const bare = (info.qname || "").split(".").pop();
    if (!bare) continue;
    (FUNC_BY_FILE[rel] = FUNC_BY_FILE[rel] || {})[bare] = fkey;
    if (!FUNC_BY_NAME[bare] || info.kind === "def" || info.kind === "class") {
      FUNC_BY_NAME[bare] = fkey;
    }
  }
  const LOCAL_BY_FILE = {};
  for (const k of Object.keys(LOCAL_DEFS)) {
    const parts = k.split("::");
    if (parts.length === 3) {
      const [rel, ln, nm] = parts;
      const m = (LOCAL_BY_FILE[rel] = LOCAL_BY_FILE[rel] || {});
      if (!m[nm]) m[nm] = `${rel}::${ln}`;
    }
  }
  const VAR_DEF_GLOBAL = {};
  for (const [k, v] of Object.entries(VAR_META)) {
    if (v && typeof v[5] === "string" && v[5].startsWith("global · ")) {
      const defLoc = v[5].slice("global · ".length).trim();
      const nm = k.includes("::") ? k.split("::")[1] : k;
      if (!VAR_DEF_GLOBAL[nm]) VAR_DEF_GLOBAL[nm] = defLoc;
      VAR_DEF_GLOBAL[k] = defLoc;
    }
  }
  const PY_KW_SET = new Set([
    "and","as","assert","async","await","break","class","continue","def","del","elif","else",
    "except","False","finally","for","from","global","if","import","in","is","lambda","None",
    "nonlocal","not","or","pass","raise","return","True","try","while","with","yield"
  ]);
  function resolveRelFile(name) {
    if (ALL_FILES.has(name)) return name;
    return FILE_BY_BASE[name] || "";
  }
  function linkifyCodeText(raw, currentFile) {
    const re = /([A-Za-z0-9_./-]+\\.py):L?(\\d+)|(?<![A-Za-z0-9_])L(\\d+)(?![A-Za-z0-9_])|"[^"\\n]*"|'[^'\\n]*'|\\b[A-Za-z_][A-Za-z0-9_]*\\b/g;
    let out = "", pos = 0, m;
    while ((m = re.exec(raw)) !== null) {
      if (m.index > pos) out += escHtml(raw.slice(pos, m.index));
      const full = m[0];
      if (m[1] && m[2]) {
        const rel = resolveRelFile(m[1]);
        if (rel) {
          out += `<a class="line-jump" data-jump="${escHtml(rel)}::${m[2]}">${escHtml(full)}</a>`;
        } else {
          out += escHtml(full);
        }
      } else if (m[3]) {
        if (currentFile && ALL_FILES.has(currentFile)) {
          out += `<a class="line-jump" data-jump="${escHtml(currentFile)}::${m[3]}">${escHtml(full)}</a>`;
        } else {
          out += escHtml(full);
        }
      } else if (full[0] === '"' || full[0] === "'") {
        out += escHtml(full);
      } else if (PY_KW_SET.has(full)) {
        out += escHtml(full);
      } else {
        const nxt = raw[re.lastIndex] === "(";
        const fInFile = currentFile && FUNC_BY_FILE[currentFile] && FUNC_BY_FILE[currentFile][full];
        const fGlob = FUNC_BY_NAME[full];
        const vFileKey = currentFile ? `${currentFile}::${full}` : "";
        const hasVFile = !!(vFileKey && VAR_META[vFileKey]);
        const hasVGlob = !!VAR_META[full];
        const lDef = currentFile && LOCAL_BY_FILE[currentFile] && LOCAL_BY_FILE[currentFile][full];
        if (fInFile && (nxt || (!hasVFile && !hasVGlob))) {
          out += `<span class="ftok" data-f="${escHtml(fInFile)}">${escHtml(full)}</span>`;
        } else if (fGlob && (nxt || (!hasVFile && !hasVGlob && !lDef))) {
          out += `<span class="ftok" data-f="${escHtml(fGlob)}">${escHtml(full)}</span>`;
        } else if (hasVFile) {
          const def = VAR_DEF_GLOBAL[vFileKey] || lDef || VAR_DEF_GLOBAL[full] || "";
          const cls = VAR_META[vFileKey][3] ? "vtok has-svg" : "vtok";
          out += `<span class="${cls}" data-v="${escHtml(vFileKey)}"${def ? ` data-def="${escHtml(def)}"` : ""}>${escHtml(full)}</span>`;
        } else if (hasVGlob) {
          const def = lDef || VAR_DEF_GLOBAL[full] || "";
          const cls = VAR_META[full][3] ? "vtok has-svg" : "vtok";
          out += `<span class="${cls}" data-v="${escHtml(full)}"${def ? ` data-def="${escHtml(def)}"` : ""}>${escHtml(full)}</span>`;
        } else if (lDef) {
          out += `<span class="jtok" data-def="${escHtml(lDef)}">${escHtml(full)}</span>`;
        } else {
          out += escHtml(full);
        }
      }
      pos = re.lastIndex;
    }
    if (pos < raw.length) out += escHtml(raw.slice(pos));
    return out;
  }
  function linkifySymbols(rootEl, currentFile) {
    if (!rootEl) return;
    if (!currentFile) {
      const cell = rootEl.closest && rootEl.closest("details.src-cell");
      const sp = cell && cell.querySelector(".src-path");
      if (sp) currentFile = sp.textContent.replace(/^📄\\s*/, "").trim();
    }
    // 1. Enhance <code> elements with interactive .ftok / .vtok / .jtok / .line-jump
    rootEl.querySelectorAll("code").forEach(codeEl => {
      if (codeEl.closest(".nb-annot-tools, .ref-pill, .line-jump")) return;
      if (codeEl.querySelector(".ftok, .vtok, .jtok, .line-jump, .ref-pill")) return;
      const raw = codeEl.textContent || "";
      if (!raw || raw.length > 4000) return;
      const htmlRes = linkifyCodeText(raw, currentFile);
      if (htmlRes !== escHtml(raw)) codeEl.innerHTML = htmlRes;
    });
    // 2. Linkify explicit file.py:123 and same-file L524/L555 in plain text nodes
    const locRe = /([A-Za-z0-9_./-]+\\.py):L?(\\d+)|(?<![A-Za-z0-9_])L(\\d+)(?![A-Za-z0-9_])/g;
    const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT);
    const tnodes = [];
    let tn;
    while ((tn = walker.nextNode())) {
      if (!tn.nodeValue || (!tn.nodeValue.includes(".py:") && !tn.nodeValue.includes("L"))) continue;
      const p = tn.parentElement;
      if (!p || p.closest("code, pre, a, button, .nb-annot-tools, .nb-annot-t, .ftok, .vtok, .jtok, .line-jump, .ref-pill")) continue;
      tnodes.push(tn);
    }
    for (const node of tnodes) {
      const txt = node.nodeValue;
      locRe.lastIndex = 0;
      let last = 0, m, changed = false;
      const frag = document.createDocumentFragment();
      while ((m = locRe.exec(txt)) !== null) {
        let target = "";
        if (m[1] && m[2]) {
          const rel = resolveRelFile(m[1]);
          if (rel) target = `${rel}::${m[2]}`;
        } else if (m[3] && currentFile && ALL_FILES.has(currentFile)) {
          target = `${currentFile}::${m[3]}`;
        }
        if (!target) continue;
        if (m.index > last) frag.appendChild(document.createTextNode(txt.slice(last, m.index)));
        const a = document.createElement("a");
        a.className = "line-jump";
        a.dataset.jump = target;
        a.textContent = m[0];
        frag.appendChild(a);
        last = locRe.lastIndex;
        changed = true;
      }
      if (changed) {
        if (last < txt.length) frag.appendChild(document.createTextNode(txt.slice(last)));
        node.parentNode.replaceChild(frag, node);
      }
    }
  }
  function fileFromLocation(locLabel) {
    if (!locLabel) return "";
    const m = String(locLabel).match(/([A-Za-z0-9_./-]+\\.py)/);
    return m ? resolveRelFile(m[1]) : "";
  }
  // Enhance all statically rendered inline notes on page load
  document.querySelectorAll(".nb-annot").forEach(el => linkifySymbols(el, ""));
  const tip = document.getElementById("var-tooltip");
  let activeTok = null;
  function moveTip(e) {
    const pad = 14, tw = tip.offsetWidth, th = tip.offsetHeight;
    let x = e.clientX + pad, y = e.clientY + pad;
    if (x + tw > window.innerWidth - 10) x = Math.max(10, e.clientX - tw - pad);
    if (y + th > window.innerHeight - 10) y = Math.max(10, e.clientY - th - pad);
    tip.style.left = x + "px"; tip.style.top = y + "px";
  }
  function showVarTip(tok, e) {
    const key = tok.dataset.v, meta = VAR_META[key];
    if (!meta) return;
    let [vtype, vshape, vdesc, svgKey, assignExpr, scopeTag] = meta;
    const disp = key.includes("::") ? key.split("::")[1] : key;
    if (!assignExpr && tok.dataset.def) {
      const ld = LOCAL_DEFS[tok.dataset.def + "::" + disp];
      if (ld) {
        assignExpr = ld[1];
        if (!scopeTag) scopeTag = ld[3];
      }
    }
    tip.className = "";
    const shapeBadge = (vshape && vshape !== "global") ? `<span class="vt-badge vt-shape">${escHtml(vshape)}</span>` : "";
    const scopeBadge = scopeTag ? `<span class="vt-badge" style="color:#f5c451;border-color:#5c4414;background:#2c220e;">${escHtml(scopeTag)}</span>` : "";
    let h = `<div class="vt-head"><span class="vt-name">${escHtml(disp)}</span><span class="vt-badge">${escHtml(vtype)}</span>${shapeBadge}${scopeBadge}</div>`;
    if (assignExpr) {
      h += `<div class="vt-assign"><span class="vt-assign-k">赋值</span>= ${escHtml(assignExpr)}</div>`;
    }
    h += `<div class="vt-desc">${escHtml(vdesc)}</div>`;
    if (svgKey && LAYOUT_SVGS[svgKey]) h += `<div class="vt-svg">${LAYOUT_SVGS[svgKey]}</div>`;
    if (tok.dataset.def) {
      const [dr, dl] = tok.dataset.def.split("::");
      h += `<div class="vt-jump-hint">↵ 点击跳转到定义 · ${escHtml(dr)}:L${dl}</div>`;
    }
    tip.innerHTML = h; tip.style.display = "block"; moveTip(e);
  }
  function showFuncTip(tok, e) {
    if (tok.dataset.mod) {
      const rel = tok.dataset.mod, summary = MOD_DOCS[rel];
      if (!summary) return;
      tip.className = "mod-tip";
      tip.innerHTML = `<div class="vt-head"><span class="vt-name">📄 ${escHtml(rel)}</span><span class="vt-badge vt-shape">模块中文说明</span></div><div class="vt-desc">${escHtml(summary)}</div>`;
      tip.style.display = "block"; moveTip(e); return;
    }
    const fkey = tok.dataset.f, info = FUNC_DOCS[fkey];
    if (!info) return;
    const [rel, ln] = fkey.split("::");
    tip.className = "func-tip";
    let h = `<div class="vt-head"><span class="vt-name">${escHtml(info.qname)}</span><span class="vt-badge">${escHtml(info.kind || "def")}</span><span class="vt-badge vt-shape">${escHtml(rel)}:L${ln}</span></div><div class="vt-desc">${escHtml(info.summary)}</div>`;
    if (info.params && info.params.length) {
      const shown = info.params.slice(0, 10);
      h += `<div class="ft-params">` + shown.map(([pn, pt, pd]) => `<div class="ft-param-row"><span class="ft-pname">${escHtml(pn)}</span><span class="ft-ptype">${escHtml(pt)}</span><span class="ft-pdesc">${escHtml(pd)}</span></div>`).join("") + (info.params.length > 10 ? `<div class="ft-pdesc">… 其余 ${info.params.length - 10} 个参数见定义</div>` : "") + `</div>`;
    }
    if (info.ret) h += `<div class="ft-ret">→ 返回: ${escHtml(info.ret)}</div>`;
    const isDefTok = tok.classList.contains("fdef") || tok.classList.contains("fdoc-pin");
    const refCnt = (FUNC_REFS[fkey] || []).length;
    if (isDefTok) {
      h += `<div class="vt-jump-hint" style="color:#d2a8ff;">🔍 点击查看全部 ${refCnt} 处引用/调用位置` + (SHORT_NOTES["d::" + fkey] ? ` · 悬浮/点击行尾精注胶囊展开` : "") + `</div>`;
    } else {
      h += `<div class="vt-jump-hint">↵ 点击跳转到定义 · ${escHtml(rel)}:L${ln}</div>`;
    }
    tip.innerHTML = h; tip.style.display = "block"; moveTip(e);
  }

  // Function References / Call Sites Popover (on clicking a function definition)
  const refsPop = document.getElementById("refs-popover");
  let refsOriginEl = null;
  function closeRefsPop() {
    refsPop.style.display = "none";
    refsOriginEl = null;
  }
  function openRefsPop(fkey, anchorEl, clickEvt) {
    const info = FUNC_DOCS[fkey];
    const refs = FUNC_REFS[fkey] || [];
    refsOriginEl = anchorEl;
    const title = info ? info.qname : fkey;
    const deepBtn = SHORT_NOTES["d::" + fkey]
      ? `<button class="qa-mini-btn" id="refs-open-deep" style="border-color:#58a6ff;color:#8cc8ff;">▸ 展开精注</button>`
      : "";
    let listHtml = "";
    if (!refs.length) {
      listHtml = `<div class="refs-empty">暂无内部调用/引用位置（可能为外部公共 API 或入口函数）。</div>`;
    } else {
      listHtml = `<div class="refs-list">` + refs.map(([rfile, rln, rcode]) =>
        `<div class="refs-item" data-ref-jump="${escHtml(rfile)}::${rln}">`
        + `<span class="refs-loc">${escHtml(rfile)}:L${rln}</span>`
        + `<span class="refs-code">${escHtml(rcode)}</span></div>`
      ).join("") + `</div>`;
    }
    refsPop.innerHTML = `
      <div class="refs-head">
        <span class="refs-title">🔍 ${escHtml(title)} · 引用/调用 (${refs.length})</span>
        <div class="qa-head-btns">${deepBtn}<button class="qa-mini-btn" id="refs-close">✕</button></div>
      </div>${listHtml}`;
    tip.style.display = "none";
    activeTok = null;
    refsPop.style.display = "block";
    const pw = refsPop.offsetWidth, ph = refsPop.offsetHeight;
    let x = (clickEvt ? clickEvt.clientX : 200) + 10;
    let y = (clickEvt ? clickEvt.clientY : 160) + 12;
    if (x + pw > window.innerWidth - 12) x = Math.max(12, window.innerWidth - pw - 12);
    if (y + ph > window.innerHeight - 12) y = Math.max(12, (clickEvt ? clickEvt.clientY : 160) - ph - 12);
    refsPop.style.left = x + "px";
    refsPop.style.top = y + "px";
    const cbtn = document.getElementById("refs-close");
    if (cbtn) cbtn.onclick = closeRefsPop;
    const dbtn = document.getElementById("refs-open-deep");
    if (dbtn) dbtn.onclick = () => {
      closeRefsPop();
      const pill = document.querySelector(`.note-pill[data-note="${CSS.escape("d::" + fkey)}"]`);
      if (pill) {
        const cell = pill.closest("details.src-cell");
        if (cell) cell.open = true;
        if (!pill.classList.contains("pinned")) togglePinNoteBox(pill);
        pill.closest(".code-line").scrollIntoView({ behavior: "smooth", block: "center" });
      }
    };
  }

  // Click-to-jump-to-definition + jump history stack
  const jumpHistory = [];
  const backBtn = document.getElementById("jump-back-btn");
  function updateBackBtn() {
    backBtn.style.display = jumpHistory.length ? "block" : "none";
    backBtn.textContent = `↩ 返回上一处 (${jumpHistory.length}) · Alt+←`;
  }
  function fileSlug(rel) {
    return "file-" + rel.replace(/[^A-Za-z0-9_-]/g, "-");
  }
  function flashLine(el) {
    el.classList.remove("jump-hit");
    void el.offsetWidth;
    el.classList.add("jump-hit");
    setTimeout(() => el.classList.remove("jump-hit"), 1800);
  }
  function jumpToTarget(targetKey, originEl) {
    if (!targetKey || !targetKey.includes("::")) return;
    const [rel, ln] = targetKey.split("::");
    const fid = fileSlug(rel);
    const cell = document.getElementById(fid);
    const lineEl = document.getElementById(`L-${fid}-${ln}`);
    if (!cell || !lineEl) return;
    if (originEl && originEl.closest && originEl.closest(".code-line") === lineEl) {
      flashLine(lineEl);
      return;
    }
    const curLine = originEl && originEl.closest ? originEl.closest(".code-line") : null;
    jumpHistory.push({ y: window.scrollY, lineId: curLine ? curLine.id : null });
    updateBackBtn();
    cell.open = true;
    tip.style.display = "none";
    activeTok = null;
    clearSymHi();
    lineEl.scrollIntoView({ behavior: "smooth", block: "center" });
    flashLine(lineEl);
  }
  function jumpBack() {
    if (!jumpHistory.length) return;
    const prev = jumpHistory.pop();
    updateBackBtn();
    if (prev.lineId) {
      const el = document.getElementById(prev.lineId);
      if (el) {
        const cell = el.closest("details.src-cell");
        if (cell) cell.open = true;
        el.scrollIntoView({ behavior: "smooth", block: "center" });
        flashLine(el);
        return;
      }
    }
    window.scrollTo({ top: prev.y, behavior: "smooth" });
  }
  backBtn.onclick = jumpBack;
  document.addEventListener("keydown", e => {
    if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); jumpBack(); }
    if (e.key === "Escape") {
      if (popStack.length) { closePopFrom(0, true); return; }
      if (refsPop.style.display === "block") { closeRefsPop(); return; }
      hideHoverNoteBox();
    }
  });
  document.addEventListener("click", e => {
    const rItem = e.target.closest && e.target.closest(".refs-item[data-ref-jump]");
    if (rItem) {
      e.preventDefault(); e.stopPropagation();
      const origin = refsOriginEl;
      closeRefsPop();
      jumpToTarget(rItem.dataset.refJump, origin);
      return;
    }
    if (refsPop.style.display === "block" && !refsPop.contains(e.target)) {
      closeRefsPop();
    }
    const askLine = e.target.closest && e.target.closest(".ask-line-btn[data-ask-line]");
    if (askLine) { e.preventDefault(); e.stopPropagation(); openCodeQA(askLine.dataset.askLine, askLine.closest(".code-line")); return; }
    const addNoteBtn = e.target.closest && e.target.closest(".add-note-btn[data-add-note]");
    if (addNoteBtn) { e.preventDefault(); e.stopPropagation(); openNoteEditor({ mode: "add", lineEl: addNoteBtn.closest(".code-line"), lineKey: addNoteBtn.dataset.addNote }); return; }
    const copyRefBtn = e.target.closest && e.target.closest("[data-copy-ref]");
    if (copyRefBtn) {
      e.preventDefault(); e.stopPropagation();
      const refTxt = `[[${copyRefBtn.dataset.copyRef}]]`;
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(refTxt).catch(() => {});
      const old = copyRefBtn.textContent;
      copyRefBtn.textContent = "✓";
      setTimeout(() => { copyRefBtn.textContent = old; }, 1100);
      return;
    }
    const editNoteBtn = e.target.closest && e.target.closest("[data-edit-note]");
    if (editNoteBtn) {
      e.preventDefault(); e.stopPropagation();
      const nid = editNoteBtn.dataset.editNote;
      const box = editNoteBtn.closest(".nb-annot, .note-popover");
      let lineEl = null;
      if (box && box.classList.contains("nb-annot")) {
        let cur = box.previousElementSibling;
        while (cur && !cur.classList.contains("code-line")) cur = cur.previousElementSibling;
        if (!cur) {
          cur = box.nextElementSibling;
          while (cur && !cur.classList.contains("code-line")) cur = cur.nextElementSibling;
        }
        lineEl = cur;
      }
      if (!lineEl && SHORT_NOTES[nid] && SHORT_NOTES[nid][2]) {
        const [r, l] = SHORT_NOTES[nid][2].split("::");
        lineEl = document.getElementById(`L-${fileSlug(r)}-${l}`);
      }
      closePopFrom(0, true);
      if (lineEl) openNoteEditor({ mode: "edit", nid, lineEl });
      return;
    }
    const askSec = e.target.closest && e.target.closest(".ask-sec-btn[data-ask-sec]");
    if (askSec) { e.preventDefault(); e.stopPropagation(); openSectionQA(askSec.dataset.askSec, askSec.closest(".sec-head-row")); return; }
    const lj = e.target.closest && e.target.closest(".line-jump[data-jump]");
    if (lj) { e.preventDefault(); e.stopPropagation(); jumpToTarget(lj.dataset.jump, null); return; }
    const refPill = e.target.closest && e.target.closest(".ref-pill[data-ref-note]");
    if (refPill) {
      e.preventDefault(); e.stopPropagation();
      handleRefPillClick(refPill);
      return;
    }
    const npill = e.target.closest && e.target.closest(".note-pill[data-note]");
    if (npill) {
      e.preventDefault(); e.stopPropagation();
      handleNotePillClick(npill);
      return;
    }
    const fdefTok = e.target.closest && e.target.closest(".ftok.fdef[data-f], .fdoc-pin[data-f]");
    if (fdefTok) { e.preventDefault(); e.stopPropagation(); openRefsPop(fdefTok.dataset.f, fdefTok, e); return; }
    const ftok = e.target.closest && e.target.closest(".ftok[data-f]");
    if (ftok) { e.preventDefault(); e.stopPropagation(); jumpToTarget(ftok.dataset.f, ftok); return; }
    const vdef = e.target.closest && e.target.closest("[data-def]");
    if (vdef) { e.preventDefault(); e.stopPropagation(); jumpToTarget(vdef.dataset.def, vdef); }
  });

  // Highlight all occurrences (definitions + references) of the hovered symbol
  let hiNodes = [];
  function clearSymHi() {
    for (const n of hiNodes) n.classList.remove("sym-hi-ref", "sym-hi-def");
    hiNodes = [];
  }
  function highlightSymbol(tok) {
    clearSymHi();
    if (!tok || tok.dataset.mod) return;
    let nodes = [];
    if (tok.dataset.f) {
      const sel = `details.src-cell[open] .ftok[data-f="${CSS.escape(tok.dataset.f)}"]:not(.fdoc-pin)`;
      nodes = Array.from(document.querySelectorAll(sel));
      for (const n of nodes) n.classList.add(n.classList.contains("fdef") ? "sym-hi-def" : "sym-hi-ref");
    } else if (tok.dataset.def) {
      const sel = `details.src-cell[open] [data-def="${CSS.escape(tok.dataset.def)}"]`;
      nodes = Array.from(document.querySelectorAll(sel));
      for (const n of nodes) n.classList.add(n.classList.contains("vdef") ? "sym-hi-def" : "sym-hi-ref");
    } else if (tok.dataset.v) {
      const cell = tok.closest("details.src-cell");
      if (cell) {
        const sel = `.vtok[data-v="${CSS.escape(tok.dataset.v)}"]`;
        nodes = Array.from(cell.querySelectorAll(sel));
        for (const n of nodes) n.classList.add("sym-hi-ref");
      }
    }
    hiNodes = nodes;
  }

  // ===== Floating Note Popover Stack (supports [[file:line:idx]] nested up to 3 levels) =====
  const popStack = []; // [{level, triggerEl, popEl, nid, pinned, hideTimer}]
  function compileNoteRefsJS(htmlStr) {
    if (!htmlStr || !htmlStr.includes("[[")) return htmlStr;
    const segs = htmlStr.split(/(<[^>]+>)/g);
    for (let s = 0; s < segs.length; s += 2) {
      if (!segs[s] || !segs[s].includes("[[")) continue;
      segs[s] = segs[s].replace(/\[\[([^\[\]]+)\]\]/g, (m, inner) => {
        const parts = inner.trim().split("|").map(x => x.trim());
        const target = parts[0];
        if (!target.includes(":")) return m;
        let label = "";
        const opts = {};
        for (let i = 1; i < parts.length; i++) {
          const p = parts[i];
          const eq = p.indexOf("=");
          if (eq > 0) opts[p.slice(0, eq).trim().toLowerCase()] = p.slice(eq + 1).trim().toLowerCase();
          else if (!label) label = p;
        }
        let nid = NOTE_BY_LOC[target];
        if (!nid && target.split(":").length === 2) nid = NOTE_BY_LOC[target + ":0"];
        if (!nid || !SHORT_NOTES[nid]) return m;
        if (!label) label = SHORT_NOTES[nid][0];
        const disp = opts.display || "float";
        const trig = opts.trigger || "both";
        const clk = opts.click || "jump";
        return `<a class="ref-pill" href="javascript:void(0)" data-ref-note="${escHtml(nid)}" data-ref-loc="${escHtml(target)}" data-display="${escHtml(disp)}" data-trigger="${escHtml(trig)}" data-click="${escHtml(clk)}">↗ ${escHtml(label)}</a>`;
      });
    }
    return segs.join("");
  }
  function popoverLevelOf(el) {
    const p = el && el.closest && el.closest(".note-popover");
    return p ? (parseInt(p.dataset.level, 10) + 1) : 0;
  }
  function clearPopTimersUpTo(lvl) {
    for (let i = 0; i < popStack.length && i <= lvl; i++) {
      if (popStack[i].hideTimer) { clearTimeout(popStack[i].hideTimer); popStack[i].hideTimer = null; }
    }
  }
  function closePopFrom(fromLevel, includePinned = false) {
    for (let i = popStack.length - 1; i >= fromLevel; i--) {
      const it = popStack[i];
      if (!includePinned && it.pinned) continue;
      if (it.hideTimer) clearTimeout(it.hideTimer);
      it.popEl.remove();
      if (it.triggerEl) it.triggerEl.classList.remove("active", "open", "pinned");
      popStack.splice(i, 1);
    }
  }
  function scheduleClosePopFrom(fromLevel) {
    if (fromLevel >= popStack.length) return;
    const it = popStack[fromLevel];
    if (it.pinned) return;
    if (it.hideTimer) clearTimeout(it.hideTimer);
    it.hideTimer = setTimeout(() => closePopFrom(fromLevel, false), 140);
  }
  function openFloatPopover(triggerEl, nid, pin = false) {
    const note = SHORT_NOTES[nid];
    if (!note) return null;
    const level = Math.min(2, popoverLevelOf(triggerEl));
    clearPopTimersUpTo(level);
    const existing = popStack[level];
    if (existing && existing.triggerEl === triggerEl && existing.nid === nid) {
      if (pin) {
        existing.pinned = true;
        existing.popEl.classList.add("pinned");
        const pb = existing.popEl.querySelector(".np-pin");
        if (pb) pb.classList.add("on");
        triggerEl.classList.add("pinned");
      }
      return existing;
    }
    closePopFrom(level, false);
    const [ntitle, nbody, nloc, _nopts, _nneedle, locStr] = note;
    const locDisp = nloc ? nloc.replace("::", ":L") : "";
    const pop = document.createElement("div");
    pop.className = "note-popover" + (pin ? " pinned" : "");
    pop.dataset.level = String(level);
    pop.style.zIndex = String(9920 + level * 10);
    pop.innerHTML = `
      <div class="np-head">
        <div class="np-head-left">
          <span class="vt-name">▸ ${compileNoteRefsJS(escHtml(ntitle))}</span>
          ${locDisp ? `<span class="vt-badge vt-shape">${escHtml(locDisp)}</span>` : ""}
        </div>
        <div class="np-head-btns">
          ${locStr ? `<button class="np-btn" data-copy-ref="${escHtml(locStr)}" title="复制引用 [[${escHtml(locStr)}]]">🔗</button>` : ""}
          <button class="np-btn nb-edit-only" data-edit-note="${escHtml(nid)}" title="编辑此精注">✏️</button>
          <button class="np-btn np-pin${pin ? " on" : ""}" title="固定/取消固定">📌</button>
          <button class="np-btn np-close" title="关闭">✕</button>
        </div>
      </div>
      <div class="np-body">${compileNoteRefsJS(nbody)}</div>
      ${nloc ? `<div class="np-foot" data-jump="${escHtml(nloc)}">↵ 点击跳转到源码 · ${escHtml(locDisp)}</div>` : ""}`;
    linkifySymbols(pop.querySelector(".np-body"), nloc ? nloc.split("::")[0] : "");
    document.body.appendChild(pop);
    const rect = triggerEl.getBoundingClientRect();
    const pw = pop.offsetWidth, ph = pop.offsetHeight;
    let x = level === 0 ? rect.left : rect.right + 10;
    let y = level === 0 ? rect.bottom + 6 : rect.top - 8;
    if (x + pw > window.innerWidth - 12) x = Math.max(12, window.innerWidth - pw - 12);
    if (y + ph > window.innerHeight - 12) y = Math.max(12, rect.top - ph - 6);
    pop.style.left = x + "px";
    pop.style.top = y + "px";
    triggerEl.classList.add("active");
    if (pin) triggerEl.classList.add("pinned");

    const entry = { level, triggerEl, popEl: pop, nid, pinned: !!pin, hideTimer: null };
    popStack[level] = entry;

    pop.addEventListener("mouseenter", () => clearPopTimersUpTo(level));
    pop.addEventListener("mouseleave", e => {
      const rt = e.relatedTarget;
      const inChild = popStack.some((p, idx) => idx > level && p.popEl.contains(rt));
      if (!inChild && (!rt || !triggerEl.contains(rt))) scheduleClosePopFrom(level);
    });
    const pinBtn = pop.querySelector(".np-pin");
    if (pinBtn) pinBtn.onclick = ev => {
      ev.stopPropagation();
      entry.pinned = !entry.pinned;
      pop.classList.toggle("pinned", entry.pinned);
      pinBtn.classList.toggle("on", entry.pinned);
      triggerEl.classList.toggle("pinned", entry.pinned);
    };
    const closeBtn = pop.querySelector(".np-close");
    if (closeBtn) closeBtn.onclick = ev => { ev.stopPropagation(); closePopFrom(level, true); };
    const foot = pop.querySelector(".np-foot[data-jump]");
    if (foot) foot.onclick = ev => {
      ev.stopPropagation();
      const dst = foot.dataset.jump;
      closePopFrom(0, false);
      jumpToTarget(dst, triggerEl);
    };
    return entry;
  }
  function handleRefPillClick(refPill) {
    const nid = refPill.dataset.refNote;
    const note = SHORT_NOTES[nid];
    if (!note) return;
    const clk = refPill.dataset.click || "jump";
    if (clk === "none") return;
    if (clk === "pin") {
      const level = Math.min(2, popoverLevelOf(refPill));
      const ex = popStack[level];
      if (ex && ex.triggerEl === refPill && ex.pinned) {
        closePopFrom(level, true);
      } else {
        openFloatPopover(refPill, nid, true);
      }
      return;
    }
    if (note[2]) {
      closePopFrom(0, false);
      jumpToTarget(note[2], refPill);
    }
  }
  function handleNotePillClick(npill) {
    const nid = npill.dataset.note;
    const note = SHORT_NOTES[nid];
    if (!note) return;
    const disp = npill.dataset.display || (note[3] && note[3].display) || "below";
    const trig = npill.dataset.trigger || (note[3] && note[3].trigger) || "both";
    const clk = npill.dataset.click || (note[3] && note[3].click) || "pin";
    if (trig === "hover" || clk === "none") return;
    if (clk === "jump" && note[2]) { jumpToTarget(note[2], npill); return; }
    if (disp === "float") {
      const ex = popStack[0];
      if (ex && ex.triggerEl === npill && ex.pinned) closePopFrom(0, true);
      else openFloatPopover(npill, nid, true);
      return;
    }
    togglePinNoteBox(npill);
  }

  // Unified inline note pills: hover temporarily opens, click pins open / closes
  let hoverNotePill = null, hoverNoteBox = null, noteHideTimer = null;
  function createNoteBoxEl(npill, nid, note) {
    const lineEl = npill.closest(".code-line");
    if (!lineEl || !lineEl.parentElement) return null;
    const lc = lineEl.querySelector(".lc");
    const rawTxt = lc ? lc.textContent : "";
    const indent = rawTxt.length - rawTxt.trimStart().length;
    const div = document.createElement("div");
    div.className = "nb-annot nb-annot-below";
    div.dataset.noteBox = nid;
    div.style.marginLeft = `calc(58px + ${Math.min(indent, 24)}ch)`;
    const locStr = note[5] || "";
    const toolsHtml = `<span class="nb-annot-tools">`
      + (locStr ? `<button class="nb-tool-btn" data-copy-ref="${escHtml(locStr)}" title="复制引用 [[${escHtml(locStr)}]]">🔗</button>` : "")
      + `<button class="nb-tool-btn nb-edit-only" data-edit-note="${escHtml(nid)}" title="编辑此精注">✏️</button></span>`;
    div.innerHTML = `${toolsHtml}<span class="nb-annot-t">▸ ${compileNoteRefsJS(escHtml(note[0]))}：</span>${compileNoteRefsJS(note[1])}`;
    let anchor = lineEl;
    while (anchor.nextElementSibling && anchor.nextElementSibling.classList.contains("nb-annot-below")) {
      anchor = anchor.nextElementSibling;
    }
    anchor.insertAdjacentElement("afterend", div);
    linkifySymbols(div, note[2] ? note[2].split("::")[0] : "");
    return div;
  }

  // ===== Direct In-Page Note Editor (no LLM required; works whenever served with --spec) =====
  function openNoteEditor({ mode, nid, lineEl, lineKey }) {
    if (!copilotStatus.can_note_edit) {
      alert("当前为只读模式。请通过 `python3 codebook.py serve <book.html> --spec <spec.json>` 启动以启用网页直接编辑精注。");
      return;
    }
    document.querySelectorAll(".note-editor").forEach(e => e.remove());
    const isEdit = mode === "edit" && nid && SHORT_NOTES[nid];
    const existing = isEdit ? SHORT_NOTES[nid] : null;
    const isDeep = isEdit && nid.startsWith("d::");
    const [rel, ln] = (isEdit ? existing[2] : lineKey).split("::");
    const lc = lineEl.querySelector(".lc");
    const lineText = (lc ? lc.textContent : "").trim();
    const curOpts = (existing && existing[3]) || {};
    const curDisp = curOpts.display || (isEdit && nid.startsWith("b::") ? "static" : "below");
    const curTrig = curOpts.trigger || "both";
    const curClick = curOpts.click || "pin";

    const ed = document.createElement("div");
    ed.className = "note-editor";
    ed.innerHTML = `
      <div class="ne-head">
        <span>${isEdit ? `✏️ 编辑精注 · ${escHtml(existing[5] || (rel + ":L" + ln))}` : `＋ 新增精注 · ${escHtml(rel)}:L${escHtml(ln)}`}</span>
        <span class="ne-hint">支持 [[文件名:行号:序号]] 或 [[文件名:行号:序号|显示文字|click=pin]]</span>
      </div>
      <div class="ne-row">
        <span class="ne-lbl">标题</span>
        <input class="ne-input ne-title" type="text" placeholder="简短标题（可含 [[file:line:0]]）" />
      </div>
      <textarea class="ne-textarea ne-body" placeholder="精注内容（支持 HTML 与 [[small_m.py:72:0|自定义文字]] 悬浮引用）"></textarea>
      ${isDeep ? "" : `<div class="ne-row" style="margin-top:6px;">
        <span class="ne-lbl">显示</span>
        <select class="ne-select ne-disp">
          <option value="below">行尾胶囊 → 下方卡片</option>
          <option value="float">行尾胶囊 → 暗色浮窗</option>
          <option value="static">常驻展开卡片</option>
        </select>
        <span class="ne-lbl">触发</span>
        <select class="ne-select ne-trig">
          <option value="both">悬浮预览 + 点击固定</option>
          <option value="hover">仅悬浮</option>
          <option value="click">仅点击</option>
        </select>
        <span class="ne-lbl">点击</span>
        <select class="ne-select ne-click">
          <option value="pin">固定开关</option>
          <option value="jump">跳转源码</option>
          <option value="none">无动作</option>
        </select>
      </div>`}
      <div class="ne-foot">
        <span class="ne-hint">Ctrl+Enter 保存 · Esc 取消</span>
        <div class="ne-btns">
          ${isEdit ? `<button class="ne-del" type="button">🗑 删除</button>` : ""}
          <button class="ne-cancel" type="button">取消</button>
          <button class="ne-save" type="button">💾 保存</button>
        </div>
      </div>`;
    lineEl.insertAdjacentElement("afterend", ed);
    const titleIn = ed.querySelector(".ne-title");
    const bodyIn = ed.querySelector(".ne-body");
    const dispSel = ed.querySelector(".ne-disp");
    const trigSel = ed.querySelector(".ne-trig");
    const clickSel = ed.querySelector(".ne-click");
    if (isEdit) {
      titleIn.value = existing[0] || "";
      bodyIn.value = existing[1] || "";
    }
    if (dispSel) dispSel.value = curDisp;
    if (trigSel) trigSel.value = curTrig;
    if (clickSel) clickSel.value = curClick;
    titleIn.focus();

    const saveBtn = ed.querySelector(".ne-save");
    const delBtn = ed.querySelector(".ne-del");
    ed.querySelector(".ne-cancel").onclick = () => ed.remove();
    ed.addEventListener("keydown", ev => {
      if (ev.key === "Escape") { ev.stopPropagation(); ed.remove(); }
      if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") { ev.preventDefault(); saveBtn.click(); }
    });

    saveBtn.onclick = async () => {
      const newTitle = titleIn.value.trim();
      const newBody = bodyIn.value.trim();
      if (!newTitle || !newBody) { alert("标题和内容不能为空"); return; }
      const opts = {};
      if (dispSel && dispSel.value !== "below") opts.display = dispSel.value;
      if (trigSel && trigSel.value !== "both") opts.trigger = trigSel.value;
      if (clickSel && clickSel.value !== "pin") opts.click = clickSel.value;
      saveBtn.disabled = true;
      try {
        const payload = isEdit
          ? {
              action: "update",
              file: rel,
              is_deep: isDeep,
              deep_key: isDeep ? existing[2] : "",
              orig_needle: existing[4] || lineText,
              orig_title: existing[0],
              title: newTitle,
              body: newBody,
              opts,
            }
          : {
              action: "add",
              file: rel,
              needle: lineText,
              title: newTitle,
              body: newBody,
              opts,
            };
        const r = await fetch("/api/note", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (r.status === 404) {
          alert("当前运行的 serve 进程版本较旧，请先 Ctrl+C 重启终端里的 `codebook.py serve` 再保存。");
          saveBtn.disabled = false;
          return;
        }
        const data = await r.json();
        if (!r.ok || !data.ok) { alert("保存失败：" + (data.error || r.status)); saveBtn.disabled = false; return; }
        updateUndoBtn(data.undo_count || 0);
        if (isEdit) {
          existing[0] = newTitle;
          existing[1] = newBody;
          existing[3] = opts;
          const pill = lineEl.querySelector(`.note-pill[data-note="${CSS.escape(nid)}"]`);
          if (pill) {
            if (opts.display) pill.dataset.display = opts.display; else delete pill.dataset.display;
            if (opts.trigger) pill.dataset.trigger = opts.trigger; else delete pill.dataset.trigger;
            if (opts.click) pill.dataset.click = opts.click; else delete pill.dataset.click;
            setPillTitle(pill, pill.classList.contains("open"), newTitle);
          }
          const openBox = lineEl.parentElement && lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(nid)}"], .nb-annot[data-static-note="${CSS.escape(nid)}"]`);
          if (openBox) {
            const ls = existing[5] || "";
            const tools = `<span class="nb-annot-tools">`
              + (ls ? `<button class="nb-tool-btn" data-copy-ref="${escHtml(ls)}" title="复制引用 [[${escHtml(ls)}]]">🔗</button>` : "")
              + `<button class="nb-tool-btn nb-edit-only" data-edit-note="${escHtml(nid)}" title="编辑此精注">✏️</button></span>`;
            openBox.innerHTML = `${tools}<span class="nb-annot-t">▸ ${compileNoteRefsJS(escHtml(newTitle))}：</span>${compileNoteRefsJS(newBody)}`;
            linkifySymbols(openBox, rel);
          }
          flashLine(lineEl);
        } else {
          const existingPills = lineEl.querySelectorAll(".note-pill").length;
          const locStr = `${rel}:${ln}:${existingPills}`;
          const newNid = "nu" + Date.now().toString(36);
          SHORT_NOTES[newNid] = [newTitle, newBody, `${rel}::${ln}`, opts, lineText, locStr];
          NOTE_BY_LOC[locStr] = newNid;
          if (existingPills === 0) NOTE_BY_LOC[`${rel}:${ln}`] = newNid;
          if (opts.display === "static") {
            const rawTxt = lc ? lc.textContent : "";
            const indent = rawTxt.length - rawTxt.trimStart().length;
            const div = document.createElement("div");
            div.className = "nb-annot";
            div.dataset.staticNote = newNid;
            div.style.marginLeft = `calc(58px + ${Math.min(indent, 24)}ch)`;
            div.innerHTML = `<span class="nb-annot-tools"><button class="nb-tool-btn" data-copy-ref="${escHtml(locStr)}" title="复制引用 [[${escHtml(locStr)}]]">🔗</button><button class="nb-tool-btn nb-edit-only" data-edit-note="${escHtml(newNid)}" title="编辑此精注">✏️</button></span><span class="nb-annot-t">▸ ${compileNoteRefsJS(escHtml(newTitle))}：</span>${compileNoteRefsJS(newBody)}`;
            lineEl.insertAdjacentElement("beforebegin", div);
            linkifySymbols(div, rel);
          } else {
            const pill = document.createElement("span");
            pill.className = "note-pill";
            pill.dataset.note = newNid;
            if (opts.display) pill.dataset.display = opts.display;
            if (opts.trigger) pill.dataset.trigger = opts.trigger;
            if (opts.click) pill.dataset.click = opts.click;
            setPillTitle(pill, false, newTitle);
            lineEl.appendChild(pill);
          }
          flashLine(lineEl);
        }
        ed.remove();
      } catch (err) {
        alert("保存请求失败：" + err.message);
        saveBtn.disabled = false;
      }
    };

    if (delBtn) delBtn.onclick = async () => {
      if (!confirm(`确定删除精注「${existing[0]}」吗？`)) return;
      delBtn.disabled = true;
      try {
        const r = await fetch("/api/note", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            action: "delete",
            file: rel,
            is_deep: isDeep,
            deep_key: isDeep ? existing[2] : "",
            orig_needle: existing[4] || lineText,
            orig_title: existing[0],
          }),
        });
        const data = await r.json();
        if (!r.ok || !data.ok) { alert("删除失败：" + (data.error || r.status)); delBtn.disabled = false; return; }
        updateUndoBtn(data.undo_count || 0);
        const pill = lineEl.querySelector(`.note-pill[data-note="${CSS.escape(nid)}"]`);
        if (pill) pill.remove();
        const box = lineEl.parentElement && lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(nid)}"], .nb-annot[data-static-note="${CSS.escape(nid)}"]`);
        if (box) box.remove();
        delete SHORT_NOTES[nid];
        ed.remove();
      } catch (err) {
        alert("删除请求失败：" + err.message);
        delBtn.disabled = false;
      }
    };
  }
  function setPillTitle(npill, open, title) {
    npill.innerHTML = (open ? "▾ " : "▸ ") + compileNoteRefsJS(escHtml(title));
  }
  function hideHoverNoteBox() {
    if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
    if (hoverNotePill && !hoverNotePill.classList.contains("pinned")) {
      if (hoverNoteBox) hoverNoteBox.remove();
      const note = SHORT_NOTES[hoverNotePill.dataset.note];
      hoverNotePill.classList.remove("open");
      if (note) setPillTitle(hoverNotePill, false, note[0]);
    }
    hoverNotePill = null;
    hoverNoteBox = null;
  }
  function scheduleHideNoteBox() {
    if (noteHideTimer) clearTimeout(noteHideTimer);
    noteHideTimer = setTimeout(hideHoverNoteBox, 80);
  }
  function previewNoteBox(npill) {
    if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
    if (npill.classList.contains("pinned") || hoverNotePill === npill) return;
    hideHoverNoteBox();
    const nid = npill.dataset.note;
    const note = SHORT_NOTES[nid];
    if (!note) return;
    const div = createNoteBoxEl(npill, nid, note);
    if (!div) return;
    npill.classList.add("open");
    setPillTitle(npill, true, note[0]);
    hoverNotePill = npill;
    hoverNoteBox = div;
  }
  function togglePinNoteBox(npill) {
    if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
    const nid = npill.dataset.note;
    const note = SHORT_NOTES[nid];
    const lineEl = npill.closest(".code-line");
    if (!note || !lineEl || !lineEl.parentElement) return;
    const existing = lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(nid)}"]`);
    if (npill.classList.contains("pinned")) {
      if (existing) existing.remove();
      npill.classList.remove("pinned", "open");
      setPillTitle(npill, false, note[0]);
      if (hoverNotePill === npill) { hoverNotePill = null; hoverNoteBox = null; }
    } else {
      if (!existing) createNoteBoxEl(npill, nid, note);
      npill.classList.add("pinned", "open");
      setPillTitle(npill, true, note[0]);
      if (hoverNotePill === npill) { hoverNotePill = null; hoverNoteBox = null; }
    }
  }

  document.addEventListener("mouseover", e => {
    const refPill = e.target.closest && e.target.closest(".ref-pill[data-ref-note]");
    if (refPill) {
      const trig = refPill.dataset.trigger || "both";
      if (trig !== "click") openFloatPopover(refPill, refPill.dataset.refNote, false);
      return;
    }
    const npill = e.target.closest && e.target.closest(".note-pill[data-note]");
    if (npill) {
      const note = SHORT_NOTES[npill.dataset.note];
      const disp = npill.dataset.display || (note && note[3] && note[3].display) || "below";
      const trig = npill.dataset.trigger || (note && note[3] && note[3].trigger) || "both";
      if (trig === "click") return;
      if (disp === "float") openFloatPopover(npill, npill.dataset.note, false);
      else previewNoteBox(npill);
      return;
    }
    if (hoverNoteBox && hoverNoteBox.contains(e.target)) {
      if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
      return;
    }
    const ftok = e.target.closest && e.target.closest(".ftok");
    if (ftok) { activeTok = ftok; showFuncTip(ftok, e); highlightSymbol(ftok); return; }
    const vtok = e.target.closest && e.target.closest(".vtok");
    if (vtok) { activeTok = vtok; showVarTip(vtok, e); highlightSymbol(vtok); return; }
    const jtok = e.target.closest && e.target.closest(".jtok[data-def]");
    if (jtok) {
      activeTok = jtok;
      const [dr, dl] = jtok.dataset.def.split("::");
      const ld = LOCAL_DEFS[jtok.dataset.def + "::" + jtok.textContent];
      tip.className = "";
      if (ld) {
        const [vtype, assignExpr, cmt, scopeTag] = ld;
        let h = `<div class="vt-head"><span class="vt-name">${escHtml(jtok.textContent)}</span>`
          + `<span class="vt-badge">${escHtml(vtype)}</span>`
          + `<span class="vt-badge" style="color:#f5c451;border-color:#5c4414;background:#2c220e;">${escHtml(scopeTag)}</span></div>`;
        if (assignExpr) {
          h += `<div class="vt-assign"><span class="vt-assign-k">赋值</span>= ${escHtml(assignExpr)}</div>`;
        }
        if (cmt) {
          h += `<div class="vt-desc">${escHtml(cmt)}</div>`;
        }
        h += `<div class="vt-jump-hint">↵ 点击跳转到定义 · ${escHtml(dr)}:L${dl}</div>`;
        tip.innerHTML = h;
      } else {
        tip.innerHTML = `<div class="vt-head"><span class="vt-name">${escHtml(jtok.textContent)}</span><span class="vt-badge vt-shape">${escHtml(dr)}:L${dl}</span></div><div class="vt-jump-hint" style="margin-top:0;border-top:none;padding-top:0;">↵ 点击跳转到定义</div>`;
      }
      tip.style.display = "block";
      moveTip(e);
      highlightSymbol(jtok);
    }
  });
  document.addEventListener("mousemove", e => { if (activeTok) moveTip(e); });
  document.addEventListener("mouseout", e => {
    const leftRef = e.target.closest && e.target.closest(".ref-pill[data-ref-note], .note-pill[data-display='float']");
    if (leftRef) {
      const rt = e.relatedTarget;
      const lvl = Math.min(2, popoverLevelOf(leftRef));
      const entry = popStack[lvl];
      if (entry && entry.triggerEl === leftRef && !entry.pinned) {
        if (!rt || (!leftRef.contains(rt) && !entry.popEl.contains(rt))) {
          scheduleClosePopFrom(lvl);
        }
      }
    }
    if (hoverNotePill && (hoverNotePill.contains(e.target) || (hoverNoteBox && hoverNoteBox.contains(e.target)))) {
      const rt = e.relatedTarget;
      const inPop = popStack.some(p => p.popEl.contains(rt));
      if (!inPop && (!rt || (!hoverNotePill.contains(rt) && !(hoverNoteBox && hoverNoteBox.contains(rt))))) {
        scheduleHideNoteBox();
      }
    }
    if (activeTok && (!e.relatedTarget || !activeTok.contains(e.relatedTarget))) {
      activeTok = null; tip.style.display = "none"; clearSymHi();
    }
  });
  const bar = document.getElementById("progress-bar");
  window.addEventListener("scroll", () => { const h = document.documentElement; bar.style.width = Math.min(100, Math.max(0, (h.scrollTop / (h.scrollHeight - h.clientHeight || 1)) * 100)) + "%"; }, { passive: true });

  // ===== Inline Multi-Turn Copilot CLI Q&A (Mode 2) =====
  let copilotStatus = { available: false, checked: false, reason: "当前为离线静态模式（未通过 codebook.py serve 启动）。请运行：python3 codebook.py serve <book.html> --src <src_dir>" };
  const statusEl = document.getElementById("copilot-status");
  async function checkBackend() {
    if (location.protocol === "file:") {
      copilotStatus.checked = true;
      statusEl.className = "offline";
      statusEl.textContent = "○ 离线模式（启动 serve 开启问答）";
      return;
    }
    try {
      const r = await fetch("/api/status", { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const data = await r.json();
      copilotStatus = { ...data, checked: true };
      const noteEditOn = !!(data.can_note_edit || data.can_edit || data.spec);
      copilotStatus.can_note_edit = noteEditOn;
      document.body.classList.toggle("can-note-edit", noteEditOn);
      updateUndoBtn(data.undo_count || 0);
      if (data.available) {
        statusEl.className = "online";
        const modeTxt = data.can_edit ? "问答 + 编辑" : "实时问答";
        const mdlTxt = data.model && data.model !== "default" ? data.model : "CLI 默认";
        const roTxt = data.src ? " · 源码只读" : "";
        statusEl.textContent = `● ${modeTxt} (${mdlTxt}${roTxt})`;
      } else if (data.can_note_edit) {
        statusEl.className = "online";
        statusEl.textContent = "● 本地精注编辑已开启";
      } else {
        statusEl.className = "offline";
        statusEl.textContent = "○ Copilot CLI 不可用";
      }
    } catch (_) {
      copilotStatus.checked = true;
      statusEl.className = "offline";
      statusEl.textContent = "○ 静态预览（用 codebook.py serve 开启问答）";
    }
  }
  checkBackend();

  function renderMd(raw) {
    const src = String(raw || "").replace(/\\r\\n?/g, "\\n");
    const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    function renderInline(txt) {
      const codes = [];
      let s = esc(txt).replace(/`([^`\\n]+)`/g, (_, c) => {
        codes.push(`<code>${c}</code>`);
        return `\\x00C${codes.length - 1}\\x00`;
      });
      s = s.replace(/\\[([^\\]]+)\\]\\((https?:\\/\\/[^)\\s]+)\\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
      s = s.replace(/\\*\\*([^*\\n]+?)\\*\\*/g, "<strong>$1</strong>");
      s = s.replace(/__([^_\\n]+?)__/g, "<strong>$1</strong>");
      s = s.replace(/(^|[^\\w*])\\*([^*\\n]+?)\\*(?!\\*)/g, "$1<em>$2</em>");
      s = s.replace(/~~([^~\\n]+?)~~/g, "<del>$1</del>");
      s = s.replace(/\\x00C(\\d+)\\x00/g, (_, idx) => codes[+idx]);
      return s;
    }
    const lines = src.split("\\n");
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      // Fenced code block
      const fm = line.match(/^\\s*```([a-zA-Z0-9_+-]*)/);
      if (fm) {
        const lang = fm[1];
        const buf = [];
        i++;
        while (i < lines.length && !/^\\s*```\\s*$/.test(lines[i])) {
          buf.push(lines[i]);
          i++;
        }
        if (i < lines.length) i++;
        const cls = lang ? ` class="lang-${esc(lang)}"` : "";
        out.push(`<pre><code${cls}>${esc(buf.join("\\n"))}</code></pre>`);
        continue;
      }
      // Blank line
      if (/^\\s*$/.test(line)) { i++; continue; }
      // Horizontal rule
      if (/^\\s*(?:---|\\*\\*\\*|___)\\s*$/.test(line)) { out.push("<hr/>"); i++; continue; }
      // Heading
      const hm = line.match(/^\\s*(#{1,4})\\s+(.+)$/);
      if (hm) {
        const lvl = hm[1].length;
        out.push(`<h${lvl}>${renderInline(hm[2].trim())}</h${lvl}>`);
        i++; continue;
      }
      // Blockquote
      if (/^\\s*>\\s?/.test(line)) {
        const q = [];
        while (i < lines.length && /^\\s*>\\s?/.test(lines[i])) {
          q.push(lines[i].replace(/^\\s*>\\s?/, ""));
          i++;
        }
        out.push(`<blockquote>${q.map(renderInline).join("<br/>")}</blockquote>`);
        continue;
      }
      // Markdown table
      if (line.includes("|") && i + 1 < lines.length && /^\\s*\\|?[\\s:-]+\\|[\\s|:-]*$/.test(lines[i + 1])) {
        const splitRow = r => r.trim().replace(/^\\|/, "").replace(/\\|$/, "").split("|").map(c => c.trim());
        const headers = splitRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && !/^\\s*$/.test(lines[i])) {
          rows.push(splitRow(lines[i]));
          i++;
        }
        let th = "<thead><tr>" + headers.map(h => `<th>${renderInline(h)}</th>`).join("") + "</tr></thead>";
        let tb = "<tbody>" + rows.map(r => "<tr>" + headers.map((_, ci) => `<td>${renderInline(r[ci] || "")}</td>`).join("") + "</tr>").join("") + "</tbody>";
        out.push(`<table>${th}${tb}</table>`);
        continue;
      }
      // Unordered list
      if (/^\\s*[-*+]\\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\\s*[-*+]\\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\\s*[-*+]\\s+/, ""));
          i++;
        }
        out.push("<ul>" + items.map(it => `<li>${renderInline(it)}</li>`).join("") + "</ul>");
        continue;
      }
      // Ordered list
      if (/^\\s*\\d+\\.\\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\\s*\\d+\\.\\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\\s*\\d+\\.\\s+/, ""));
          i++;
        }
        out.push("<ol>" + items.map(it => `<li>${renderInline(it)}</li>`).join("") + "</ol>");
        continue;
      }
      // Paragraph
      const p = [];
      while (
        i < lines.length
        && !/^\\s*$/.test(lines[i])
        && !/^\\s*(?:```|#{1,4}\\s|>\\s?|[-*+]\\s+|\\d+\\.\\s+|(?:---|\\*\\*\\*|___)\\s*$)/.test(lines[i])
      ) {
        p.push(lines[i]);
        i++;
      }
      out.push(`<p>${p.map(renderInline).join("<br/>")}</p>`);
    }
    return out.join("");
  }

  function gatherCodeContext(rel, ln) {
    const fid = fileSlug(rel), lineNum = parseInt(ln, 10);
    const out = [];
    for (let i = Math.max(1, lineNum - 12); i <= lineNum + 12; i++) {
      const el = document.getElementById(`L-${fid}-${i}`);
      if (!el) continue;
      const lc = el.querySelector(".lc");
      const marker = i === lineNum ? ">>> " : "    ";
      out.push(`${marker}${i}: ${lc ? lc.textContent : ""}`);
    }
    return out.join("\\n");
  }

  function insertQABox(anchorEl, locationLabel, contextText, initialQuote) {
    const next = anchorEl.nextElementSibling;
    if (next && next.classList.contains("qa-box") && next.dataset.loc === locationLabel) {
      next.classList.remove("collapsed");
      const ta = next.querySelector(".qa-input");
      if (initialQuote && ta && !ta.value) ta.value = `关于「${initialQuote.slice(0, 80)}」：`;
      if (ta) ta.focus();
      return next;
    }
    const box = document.createElement("div");
    box.className = "qa-box";
    box.dataset.loc = locationLabel;
    const messages = [];
    const warnHtml = copilotStatus.available
      ? ""
      : `<div class="qa-warn">⚠️ <strong>实时问答当前不可用</strong>：${escHtml(copilotStatus.reason || "未连接 codebook.py serve 后台或本机未安装/登录 copilot CLI。")}<br/>启用方式：<code>python3 codebook.py serve &lt;book.html&gt; --src &lt;源码目录&gt;</code>（需先安装并 <code>/login</code> 本机 <code>copilot</code> CLI）。</div>`;
    box.innerHTML = `
      <div class="qa-head">
        <span class="qa-loc">💬 Copilot 问答 · ${escHtml(locationLabel)}</span>
        <div class="qa-head-btns">
          <button class="qa-mini-btn qa-toggle">收起</button>
          <button class="qa-mini-btn qa-close">✕ 关闭</button>
        </div>
      </div>
      ${warnHtml}
      <div class="qa-msgs"></div>
      <div class="qa-input-row">
        <textarea class="qa-input" rows="2" placeholder="${copilotStatus.available ? "输入疑问，或输入改书指令点击「✏️ 写入电子书」..." : "当前未连接 Copilot CLI 后台（见上方启用提示）"}" ${copilotStatus.available ? "" : "disabled"}></textarea>
        <div class="qa-action-bar">
          <span class="qa-hint">Enter 发送 · Shift+Enter 换行</span>
          <div class="qa-actions">
            <button class="qa-send" ${copilotStatus.available ? "" : "disabled"}>发送</button>
            <button class="qa-edit-btn" title="${copilotStatus.can_edit ? "让 Copilot 修改 spec.json 并自动重新生成本电子书（留空则自动提炼上方对话沉淀到此处）" : "需在 serve 时传入 --spec <spec.json> --src <src_dir> 开启"}" ${copilotStatus.available ? "" : "disabled"}>✏️ 写入电子书</button>
          </div>
        </div>
      </div>`;
    anchorEl.insertAdjacentElement("afterend", box);
    const msgsEl = box.querySelector(".qa-msgs");
    const ta = box.querySelector(".qa-input");
    const sendBtn = box.querySelector(".qa-send");
    const editBtn = box.querySelector(".qa-edit-btn");
    if (initialQuote && copilotStatus.available) ta.value = `关于「${initialQuote.slice(0, 80)}」，`;
    box.querySelector(".qa-close").onclick = () => box.remove();
    const tog = box.querySelector(".qa-toggle");
    tog.onclick = () => { const c = box.classList.toggle("collapsed"); tog.textContent = c ? "展开" : "收起"; };

    function setBusy(busy) {
      sendBtn.disabled = busy;
      editBtn.disabled = busy;
      ta.disabled = busy;
    }

    async function doSend() {
      const q = ta.value.trim();
      if (!q || sendBtn.disabled) return;
      messages.push({ role: "user", text: q });
      const uDiv = document.createElement("div");
      uDiv.className = "qa-msg qa-msg-user";
      uDiv.textContent = q;
      msgsEl.appendChild(uDiv);
      ta.value = "";
      const bDiv = document.createElement("div");
      bDiv.className = "qa-msg qa-msg-bot";
      bDiv.textContent = "⏳ Copilot 思考中...";
      msgsEl.appendChild(bDiv);
      msgsEl.scrollTop = msgsEl.scrollHeight;
      setBusy(true);
      try {
        const r = await fetch("/api/ask", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ location: locationLabel, context: contextText, messages })
        });
        const data = await r.json();
        if (!r.ok || !data.ok) {
          bDiv.className = "qa-msg qa-msg-err";
          bDiv.textContent = "⚠️ " + (data.error || ("请求失败 HTTP " + r.status));
          messages.pop();
        } else {
          messages.push({ role: "assistant", text: data.reply });
          bDiv.innerHTML = compileNoteRefsJS(renderMd(data.reply));
          linkifySymbols(bDiv, fileFromLocation(locationLabel));
        }
      } catch (err) {
        bDiv.className = "qa-msg qa-msg-err";
        bDiv.textContent = "⚠️ 无法连接后台服务：" + err.message;
        messages.pop();
      } finally {
        setBusy(false);
        msgsEl.scrollTop = msgsEl.scrollHeight;
        ta.focus();
      }
    }

    async function doEdit() {
      if (editBtn.disabled) return;
      if (!copilotStatus.can_edit) {
        const wDiv = document.createElement("div");
        wDiv.className = "qa-msg qa-msg-err";
        wDiv.innerHTML = "⚠️ 当前未开启改书模式。请使用 <code>--spec &lt;spec.json&gt; --src &lt;源码目录&gt;</code> 重新启动 <code>codebook.py serve</code>。";
        msgsEl.appendChild(wDiv);
        msgsEl.scrollTop = msgsEl.scrollHeight;
        return;
      }
      let instr = ta.value.trim();
      if (!instr) {
        if (!messages.length) {
          ta.placeholder = "请先输入修改指令（或先进行一轮问答后再点此沉淀）...";
          ta.focus();
          return;
        }
        instr = `请把上方对话中的核心结论提炼精简后，以最合适的形式（如 inline_notes 行间精注、var_meta 变量悬浮、func_deep_dives 函数精注或章节正文）写入电子书对应位置（${locationLabel}）。`;
      }
      const uDiv = document.createElement("div");
      uDiv.className = "qa-msg qa-msg-user";
      uDiv.textContent = "✏️ [写入电子书] " + instr;
      msgsEl.appendChild(uDiv);
      ta.value = "";
      const bDiv = document.createElement("div");
      bDiv.className = "qa-msg qa-msg-bot";
      bDiv.textContent = "⏳ Copilot 正在更新 spec.json 并自动重新渲染电子书...";
      msgsEl.appendChild(bDiv);
      msgsEl.scrollTop = msgsEl.scrollHeight;
      setBusy(true);
      try {
        const r = await fetch("/api/edit", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            location: locationLabel,
            context: contextText,
            messages,
            instruction: instr
          })
        });
        const data = await r.json();
        if (!r.ok || !data.ok) {
          bDiv.className = "qa-msg qa-msg-err";
          bDiv.textContent = "⚠️ 写入失败（已自动保持原书不变）：" + (data.error || ("HTTP " + r.status));
        } else {
          const res = applyLiveOps(data.ops || []);
          bDiv.innerHTML = compileNoteRefsJS(renderMd(data.reply || "已完成更新。"));
          linkifySymbols(bDiv, fileFromLocation(locationLabel));
          const row = document.createElement("div");
          row.className = "qa-status-row";
          const txtSpan = document.createElement("span");
          txtSpan.textContent = res.count > 0
            ? `⚡ 已实时热更新 ${res.count} 处（后台已持久化）`
            : "✓ 已更新 spec.json（后台已持久化）";
          row.appendChild(txtSpan);
          if (data.updated) {
            const editId = data.edit_id || 0;
            const ubtn = document.createElement("button");
            ubtn.className = "qa-undo-btn";
            ubtn.textContent = "↩ 撤销本次写入";
            liveReverts.push({ editId, revert: res.revert, btn: ubtn, txtSpan });
            updateUndoBtn(data.undo_count || liveReverts.length);
            ubtn.onclick = () => doUndoLast(ubtn);
            row.appendChild(ubtn);
          }
          bDiv.appendChild(row);
        }
      } catch (err) {
        bDiv.className = "qa-msg qa-msg-err";
        bDiv.textContent = "⚠️ 无法连接后台服务：" + err.message;
      } finally {
        setBusy(false);
        msgsEl.scrollTop = msgsEl.scrollHeight;
      }
    }

    sendBtn.onclick = doSend;
    editBtn.onclick = doEdit;
    ta.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); doSend(); }
    });
    if (copilotStatus.available) ta.focus();
    return box;
  }

  const liveReverts = [];
  const undoSidebarBtn = document.getElementById("undo-edit-btn");
  function updateUndoBtn(n) {
    if (!undoSidebarBtn) return;
    if (n > 0) {
      undoSidebarBtn.style.display = "block";
      undoSidebarBtn.textContent = `↩ 撤销写入 (${n})`;
    } else {
      undoSidebarBtn.style.display = "none";
    }
  }
  async function doUndoLast(triggerBtn) {
    if (triggerBtn) triggerBtn.disabled = true;
    if (undoSidebarBtn) undoSidebarBtn.disabled = true;
    try {
      const r = await fetch("/api/undo", { method: "POST" });
      const data = await r.json();
      if (!r.ok || !data.ok) {
        alert("撤销失败：" + (data.error || ("HTTP " + r.status)));
        if (triggerBtn) triggerBtn.disabled = false;
        return;
      }
      updateUndoBtn(data.undo_count || 0);
      const top = liveReverts.length ? liveReverts[liveReverts.length - 1] : null;
      if (top && (!data.undone_id || top.editId === data.undone_id)) {
        liveReverts.pop();
        try { top.revert(); } catch (_) {}
        if (top.btn) { top.btn.textContent = "✓ 已撤销"; top.btn.disabled = true; }
        if (top.txtSpan) {
          top.txtSpan.style.color = "#ffa198";
          top.txtSpan.textContent = "↩ 已实时撤销该写入（spec.json 与 HTML 已回滚）";
        }
      } else {
        // Snapshot came from before a page reload; reload cleanly after disk restore
        location.reload();
      }
    } catch (err) {
      alert("撤销请求失败：" + err.message);
      if (triggerBtn) triggerBtn.disabled = false;
    } finally {
      if (undoSidebarBtn) undoSidebarBtn.disabled = false;
    }
  }
  if (undoSidebarBtn) undoSidebarBtn.onclick = () => doUndoLast(null);

  function applyLiveOps(ops) {
    let count = 0;
    const undoFns = [];
    for (const op of ops) {
      if (!op || !op.op) continue;
      if (op.op === "set_var_meta" && op.name && Array.isArray(op.entry)) {
        const key = op.file ? `${op.file}::${op.name}` : op.name;
        const hadPrev = Object.prototype.hasOwnProperty.call(VAR_META, key);
        const prevVal = hadPrev ? VAR_META[key] : undefined;
        const old = VAR_META[key] || VAR_META[op.name];
        const merged = [...op.entry];
        while (merged.length < 4) merged.push(null);
        if (old && old[4] && !merged[4]) merged[4] = old[4];
        if (old && old[5] && !merged[5]) merged[5] = old[5];
        VAR_META[key] = merged;
        const touched = [];
        const scope = op.file ? document.getElementById(fileSlug(op.file)) : document;
        if (scope) {
          scope.querySelectorAll(".jtok, .vtok").forEach(el => {
            if (el.textContent === op.name) {
              touched.push([el, el.className, el.dataset.v]);
              el.classList.remove("jtok");
              el.classList.add("vtok");
              if (merged[3]) el.classList.add("has-svg");
              el.dataset.v = key;
            }
          });
        }
        undoFns.push(() => {
          if (hadPrev) VAR_META[key] = prevVal; else delete VAR_META[key];
          for (const [el, cls, dv] of touched) {
            el.className = cls;
            if (dv === undefined) delete el.dataset.v; else el.dataset.v = dv;
          }
        });
        count++;
      } else if (op.op === "set_func_doc" && op.key) {
        const hadPrev = Object.prototype.hasOwnProperty.call(FUNC_DOCS, op.key);
        const prevVal = hadPrev ? JSON.parse(JSON.stringify(FUNC_DOCS[op.key])) : undefined;
        const cur = FUNC_DOCS[op.key] || { qname: op.key, kind: "def", summary: "", params: [], ret: "" };
        if (op.summary) cur.summary = op.summary;
        if (op.ret !== undefined) cur.ret = op.ret;
        if (Array.isArray(op.params)) cur.params = op.params;
        FUNC_DOCS[op.key] = cur;
        undoFns.push(() => { if (hadPrev) FUNC_DOCS[op.key] = prevVal; else delete FUNC_DOCS[op.key]; });
        count++;
      } else if (op.op === "set_deep_dive" && op.key) {
        const dnid = "d::" + op.key;
        const hadPrev = Object.prototype.hasOwnProperty.call(SHORT_NOTES, dnid);
        const prevVal = hadPrev ? SHORT_NOTES[dnid].slice() : undefined;
        let label = op.title || (prevVal ? prevVal[0] : op.key);
        if (label.includes("：")) label = label.split("：").slice(1).join("：").trim() || label;
        else if (label.includes(": ")) label = label.split(": ").slice(1).join(": ").trim() || label;
        const prevBody = prevVal ? prevVal[1] : "";
        const bodyHtml = op.mode === "append" ? (prevBody + "\\n" + (op.html || "")) : (op.html || prevBody);
        SHORT_NOTES[dnid] = [label, bodyHtml];
        let createdPill = null;
        const [rel, ln] = op.key.split("::");
        const lineEl = document.getElementById(`L-${fileSlug(rel)}-${ln}`);
        if (lineEl) {
          let pill = lineEl.querySelector(`.note-pill[data-note="${CSS.escape(dnid)}"]`);
          if (!pill) {
            createdPill = document.createElement("span");
            createdPill.className = "note-pill";
            createdPill.dataset.note = dnid;
            createdPill.textContent = "▸ " + label;
            lineEl.appendChild(createdPill);
          } else {
            pill.textContent = (pill.classList.contains("open") ? "▾ " : "▸ ") + label;
          }
          const openBox = lineEl.parentElement && lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(dnid)}"]`);
          if (openBox) openBox.innerHTML = `<span class="nb-annot-t">▸ ${escHtml(label)}：</span>${bodyHtml}`;
          flashLine(lineEl);
        }
        undoFns.push(() => {
          if (hadPrev) SHORT_NOTES[dnid] = prevVal; else delete SHORT_NOTES[dnid];
          if (createdPill) createdPill.remove();
          if (lineEl && lineEl.parentElement) {
            const box = lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(dnid)}"]`);
            if (box) {
              if (hadPrev) box.innerHTML = `<span class="nb-annot-t">▸ ${escHtml(prevVal[0])}：</span>${prevVal[1]}`;
              else box.remove();
            }
          }
        });
        count++;
      } else if (op.op === "add_inline_note" && op.file && op.needle) {
        const cell = document.getElementById(fileSlug(op.file));
        if (cell) {
          const lines = cell.querySelectorAll(".code-line");
          const bodyHtml = op.body || "";
          const titleTxt = op.title || "补充精注";
          const nopts = (op.opts && typeof op.opts === "object") ? op.opts : {};
          const hasBlock = /<(?:table|ul|ol|p|div|br|pre|blockquote|h[1-6])\\b/i.test(bodyHtml) || bodyHtml.includes("\\n");
          const isShort = nopts.display === "float" || (nopts.display !== "static" && !hasBlock);
          for (const lineEl of lines) {
            const lc = lineEl.querySelector(".lc");
            if (lc && lc.textContent.includes(op.needle)) {
              const lnEl = lineEl.querySelector(".ln");
              const lnNum = lnEl ? lnEl.textContent.trim() : "";
              const existingPills = lineEl.querySelectorAll(".note-pill").length;
              const locKey = lnNum ? `${op.file}:${lnNum}:${existingPills}` : "";
              const locAlias = (lnNum && existingPills === 0) ? `${op.file}:${lnNum}` : "";
              if (isShort) {
                const nid = "nl" + Date.now().toString(36) + "_" + count;
                SHORT_NOTES[nid] = [titleTxt, bodyHtml, lnNum ? `${op.file}::${lnNum}` : "", nopts];
                if (locKey) NOTE_BY_LOC[locKey] = nid;
                if (locAlias) NOTE_BY_LOC[locAlias] = nid;
                const pill = document.createElement("span");
                pill.className = "note-pill";
                pill.dataset.note = nid;
                if (nopts.display) pill.dataset.display = nopts.display;
                if (nopts.trigger) pill.dataset.trigger = nopts.trigger;
                if (nopts.click) pill.dataset.click = nopts.click;
                setPillTitle(pill, false, titleTxt);
                lineEl.appendChild(pill);
                flashLine(lineEl);
                undoFns.push(() => {
                  const box = lineEl.parentElement && lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(nid)}"]`);
                  if (box) box.remove();
                  pill.remove();
                  delete SHORT_NOTES[nid];
                  if (locKey) delete NOTE_BY_LOC[locKey];
                  if (locAlias) delete NOTE_BY_LOC[locAlias];
                });
              } else {
                const rawTxt = lc.textContent;
                const indent = rawTxt.length - rawTxt.trimStart().length;
                const div = document.createElement("div");
                div.className = "nb-annot";
                div.style.marginLeft = `calc(58px + ${Math.min(indent, 24)}ch)`;
                div.innerHTML = `<span class="nb-annot-t">▸ ${escHtml(titleTxt)}：</span>${compileNoteRefsJS(bodyHtml)}`;
                lineEl.insertAdjacentElement("beforebegin", div);
                linkifySymbols(div, op.file);
                flashLine(lineEl);
                undoFns.push(() => div.remove());
              }
              count++;
              break;
            }
          }
        }
      } else if (op.op === "append_principles" && op.html) {
        const sec = document.getElementById("principles");
        if (sec) {
          const wrap = document.createElement("div");
          wrap.innerHTML = op.html;
          sec.appendChild(wrap);
          flashLine(wrap);
          undoFns.push(() => wrap.remove());
          count++;
        }
      } else if (op.op === "append_chapter_intro" && op.chapter_id && op.html) {
        const sec = document.getElementById(op.chapter_id);
        if (sec) {
          const srcHead = sec.querySelector(".src-section-title");
          const wrap = document.createElement("div");
          wrap.innerHTML = op.html;
          if (srcHead) srcHead.insertAdjacentElement("beforebegin", wrap);
          else sec.appendChild(wrap);
          flashLine(wrap);
          undoFns.push(() => wrap.remove());
          count++;
        }
      }
    }
    return {
      count,
      revert: () => { for (let i = undoFns.length - 1; i >= 0; i--) undoFns[i](); }
    };
  }

  function openCodeQA(key, lineEl) {
    const [rel, ln] = key.split("::");
    insertQABox(lineEl, `${rel}:L${ln}`, gatherCodeContext(rel, ln), "");
  }
  function openSectionQA(secTitle, headRowEl) {
    const sec = headRowEl.closest("section.chapter");
    const clone = sec ? sec.cloneNode(true) : null;
    if (clone) clone.querySelectorAll("details.src-cell, svg, .qa-box").forEach(n => n.remove());
    const ctx = clone ? clone.textContent.replace(/\\s+/g, " ").trim().slice(0, 2400) : secTitle;
    insertQABox(headRowEl, secTitle, ctx, "");
  }

  // Floating "💬 问 Copilot" pill on text selection
  const selBtn = document.getElementById("sel-ask-btn");
  let selAnchor = null, selQuote = "", selLoc = "", selCtx = "";
  document.addEventListener("mouseup", () => {
    const sel = window.getSelection();
    const txt = sel ? sel.toString().trim() : "";
    if (!txt || txt.length < 2) { selBtn.style.display = "none"; return; }
    const node = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    if (!node || node.closest(".qa-box, aside.sidebar")) { selBtn.style.display = "none"; return; }
    const codeLine = node.closest(".code-line");
    const sec = node.closest("section.chapter");
    if (codeLine) {
      const btn = codeLine.querySelector(".ask-line-btn[data-ask-line]");
      if (!btn) return;
      const [rel, ln] = btn.dataset.askLine.split("::");
      selAnchor = codeLine; selLoc = `${rel}:L${ln}`; selCtx = gatherCodeContext(rel, ln); selQuote = txt;
    } else if (sec) {
      const flowGrid = node.closest(".flow-grid");
      const listEl = node.closest("ul, ol");
      const p = node.closest("p, li, table, .callout, .sec-head-row") || sec.querySelector(".sec-head-row");
      selAnchor = flowGrid || listEl || p;
      const h2 = sec.querySelector("h2");
      selLoc = h2 ? h2.textContent.trim() : "章节内容";
      selCtx = `选中内容：${txt}\\n段落上下文：${(p ? p.textContent : "").slice(0, 1600)}`;
      selQuote = txt;
    } else {
      selBtn.style.display = "none"; return;
    }
    const rect = sel.getRangeAt(0).getBoundingClientRect();
    selBtn.style.left = Math.min(window.innerWidth - 130, Math.max(12, rect.right + 6)) + "px";
    selBtn.style.top = Math.max(10, rect.top - 34) + "px";
    selBtn.style.display = "block";
  });
  selBtn.addEventListener("mousedown", e => {
    e.preventDefault();
    selBtn.style.display = "none";
    if (selAnchor) insertQABox(selAnchor, selLoc, selCtx, selQuote);
  });
</script>
</body>
</html>
"""


def find_copilot_bin() -> str:
    """Locate the native GitHub Copilot CLI binary (preferring /usr/local/bin/copilot over shims)."""
    for cand in ("/usr/local/bin/copilot", os.path.expanduser("~/.local/bin/copilot")):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return shutil.which("copilot") or ""


def detect_default_model() -> str:
    """Read default model from ~/.copilot/settings.json if configured."""
    sp = pathlib.Path(os.path.expanduser("~/.copilot/settings.json"))
    if sp.is_file():
        try:
            data = json.loads(sp.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("model"):
                return str(data["model"])
        except Exception:
            pass
    return "default"


def _extract_json_object(text: str) -> dict:
    """Extract a JSON object from LLM output (with or without ```json fences)."""
    s = text.strip()
    m = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", s)
    if m:
        return json.loads(m.group(1))
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end > start:
        return json.loads(s[start : end + 1])
    return json.loads(s)


def apply_spec_ops(spec: dict, ops: list) -> int:
    """Apply structured patch operations directly to spec dict in memory."""
    applied = 0
    for op in ops:
        if not isinstance(op, dict):
            continue
        kind = op.get("op")
        if kind == "add_inline_note":
            rel, needle, title, body = op.get("file"), op.get("needle"), op.get("title", "精注"), op.get("body", "")
            opts = op.get("opts") if isinstance(op.get("opts"), dict) else None
            if rel and needle and body:
                notes = spec.setdefault("inline_notes", {}).setdefault(rel, [])
                if not any(n[0] == needle and n[1] == title for n in notes):
                    entry = [needle, title, body, opts] if opts else [needle, title, body]
                    notes.append(entry)
                    applied += 1
        elif kind == "set_var_meta":
            name, entry = op.get("name"), op.get("entry")
            if name and isinstance(entry, list) and len(entry) >= 3:
                e = list(entry[:4])
                while len(e) < 4:
                    e.append(None)
                if op.get("file"):
                    spec.setdefault("file_var_overrides", {}).setdefault(op["file"], {})[name] = e
                else:
                    spec.setdefault("var_meta", {})[name] = e
                applied += 1
        elif kind == "set_func_doc":
            key = op.get("key")
            if key and "::" in key:
                fd = spec.setdefault("func_docs", {}).setdefault(
                    key, {"qname": key, "kind": "def", "summary": "", "params": [], "ret": ""}
                )
                if op.get("summary"):
                    fd["summary"] = op["summary"]
                if "ret" in op and op["ret"] is not None:
                    fd["ret"] = op["ret"]
                if isinstance(op.get("params"), list):
                    fd["params"] = op["params"]
                applied += 1
        elif kind == "set_deep_dive":
            key = op.get("key")
            if key and "::" in key and op.get("html"):
                dd = spec.setdefault("func_deep_dives", {}).setdefault(
                    key, {"title": op.get("title", key), "subtitle": op.get("subtitle", ""), "html": ""}
                )
                if op.get("title"):
                    dd["title"] = op["title"]
                if op.get("subtitle"):
                    dd["subtitle"] = op["subtitle"]
                if op.get("mode") == "append" and dd.get("html"):
                    dd["html"] = dd["html"] + "\n" + op["html"]
                else:
                    dd["html"] = op["html"]
                applied += 1
        elif kind == "append_principles":
            if op.get("html"):
                spec["principles_html"] = (spec.get("principles_html") or "") + "\n" + op["html"]
                applied += 1
        elif kind == "append_chapter_intro":
            cid, html_s = op.get("chapter_id"), op.get("html")
            if cid and html_s:
                for ch in spec.get("chapters") or []:
                    if ch.get("id") == cid:
                        ch["intro_html"] = (ch.get("intro_html") or "") + "\n" + html_s
                        applied += 1
                        break
    return applied


def cmd_serve(args):
    book_path = pathlib.Path(args.book).resolve()
    if not book_path.is_file():
        raise SystemExit(f"Book HTML not found: {book_path}")
    serve_dir = book_path.parent
    src_dir = pathlib.Path(args.src).resolve() if args.src else None
    spec_path = pathlib.Path(args.spec).resolve() if args.spec else None
    if spec_path is not None and not spec_path.is_file():
        raise SystemExit(f"Spec JSON not found: {spec_path}")
    can_edit = bool(spec_path)
    copilot_bin = find_copilot_bin()
    model = args.model
    active_model = model or detect_default_model()
    edit_lock = threading.Lock()
    render_lock = threading.Lock()
    undo_stack = []  # [{"id": int, "spec_bytes": bytes, "summary": str}]
    edit_seq = [0]

    # If --src is not provided, extract embedded .py sources from book_path into a temp dir
    # so Copilot CLI always has clean read-only access to the full source tree (e.g. small_m.py).
    tmp_src_ctx = None
    if src_dir and src_dir.exists():
        effective_src, all_rels = collect_python_files(src_dir, args.follow_imports)
        src_origin = str(effective_src)
    else:
        tmp_src_ctx = tempfile.TemporaryDirectory(prefix="codebook_serve_src_")
        effective_src = pathlib.Path(tmp_src_ctx.name)
        all_rels = extract_sources_from_html(book_path, effective_src)
        src_origin = f"extracted {len(all_rels)} files from {book_path.name}"

    def persist_html_async():
        def _run():
            with render_lock:
                try:
                    ns = argparse.Namespace(
                        spec=str(spec_path),
                        out=str(book_path),
                        strict=False,
                        follow_imports=args.follow_imports,
                    )
                    _render_with_root(ns, effective_src, all_rels)
                except Exception as exc:
                    sys.stderr.write(f"[codebook] background render failed: {exc}\n")

        threading.Thread(target=_run, daemon=True).start()

    def build_prompt(location: str, context: str, messages: list) -> str:
        src_hint = (
            f"所有完整原始 `.py` 源码均已就绪在当前工作目录 `{effective_src}` 下（如 `small_m.py`、`mega.py`、`comm.py` 等），"
            "你已获授权以**只读方式**直接读取该目录下任意源码文件，不要声称读不到源码；"
        )
        parts = [
            "你是一位正在帮读者精读源码的资深架构师。请使用清晰、精炼的中文直接回答读者的问题。",
            f"要求：1) 紧密结合下方给出的代码/章节上下文作答，{src_hint}2) 严禁修改任何文件或执行写操作；3) 回答直击本质，使用规范 Markdown 排版。",
            f"\n【当前阅读位置】{location}",
        ]
        if context:
            parts.append(f"\n【局部上下文】\n{context[:4000]}")
        parts.append("\n【多轮对话历史】")
        for m in messages[-12:]:
            role = "读者" if m.get("role") == "user" else "助手"
            parts.append(f"{role}：{m.get('text', '')}")
        parts.append("\n请直接给出助手对最后一轮读者问题的中文回答：")
        return "\n".join(parts)

    def build_edit_prompt(location: str, context: str, messages: list, instruction: str, spec_meta: dict) -> str:
        parts = [
            "你是一个极速 codebook Patch 生成器。**不要调用任何写文件或 shell 工具**，直接只输出一个合法 JSON 对象（不要输出多余解释）：",
            '格式：{"ops": [...], "summary": "简短中文总结修改了什么"}',
            "支持的 op 类型（可组合多个）：",
            '1. {"op":"add_inline_note","file":"相对.py路径","needle":"目标行上的精确唯一子串","title":"短标题","body":"简短HTML中文精注（可用 [[文件名:行号:序号]] 或 [[文件名:行号:序号|显示文字|click=pin]] 链接到任意精注，悬浮弹出浮窗）","opts":{"display":"below或float","trigger":"both或hover或click","click":"pin或jump或none"}(可选)}',
            '2. {"op":"set_var_meta","name":"变量名","file":null,"entry":["类型","形状/范围","中文含义",null]}',
            '3. {"op":"set_func_doc","key":"相对.py路径::定义行号","summary":"中文功能说明","ret":"返回值(可选)"}',
            '4. {"op":"set_deep_dive","key":"相对.py路径::定义行号","title":"标题","subtitle":"副标题","html":"HTML内容","mode":"append或replace"}',
            '5. {"op":"append_principles","html":"追加到全局原理章节的HTML"}',
            '6. {"op":"append_chapter_intro","chapter_id":"ch1..chN","html":"追加到对应章节引言的HTML"}',
            f"\n【可用文件】{', '.join(spec_meta['files'])}",
            f"【可用章节】{', '.join(spec_meta['chapters'])}",
            f"【当前阅读位置】{location}",
        ]
        if context:
            parts.append(f"\n【局部上下文】\n{context[:3000]}")
        if messages:
            parts.append("\n【刚才的讨论历史】")
            for m in messages[-8:]:
                role = "读者" if m.get("role") == "user" else "助手"
                parts.append(f"{role}：{m.get('text', '')}")
        parts.append(f"\n【读者的修改指令】\n{instruction}")
        parts.append("\n请直接输出 JSON Patch：")
        return "\n".join(parts)

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send_json(self, code: int, obj: dict):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/status":
                ok = bool(copilot_bin)
                reason = "" if ok else "本机未找到 copilot CLI，请运行 curl -fsSL https://gh.io/copilot-install | bash 安装后执行 copilot 并 /login。"
                self._send_json(200, {
                    "available": ok,
                    "can_edit": bool(ok and can_edit),
                    "can_note_edit": bool(can_edit),
                    "backend": "copilot-cli",
                    "copilot_bin": copilot_bin,
                    "model": active_model,
                    "src": str(effective_src),
                    "spec": str(spec_path) if spec_path else "",
                    "undo_count": len(undo_stack),
                    "reason": reason,
                })
                return

            if parsed.path in ("/", "", f"/{book_path.name}"):
                target = book_path
            else:
                rel = urllib.parse.unquote(parsed.path.lstrip("/"))
                cand = (serve_dir / rel).resolve()
                if not str(cand).startswith(str(serve_dir)) or not cand.is_file():
                    self.send_error(404, "Not Found")
                    return
                target = cand
            data = target.read_bytes()
            ctype, _ = mimetypes.guess_type(str(target))
            self.send_response(200)
            self.send_header("Content-Type", (ctype or "application/octet-stream") + ("; charset=utf-8" if (ctype or "").startswith("text/") else ""))
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path not in ("/api/ask", "/api/edit", "/api/undo", "/api/note"):
                self.send_error(404, "Not Found")
                return
            if parsed.path == "/api/undo":
                if not can_edit:
                    self._send_json(400, {"ok": False, "error": "未开启改书模式（需 --spec）。"})
                    return
                with edit_lock:
                    if not undo_stack:
                        self._send_json(400, {"ok": False, "error": "没有可撤销的写入记录"})
                        return
                    snap = undo_stack.pop()
                    spec_path.write_bytes(snap["spec_bytes"])
                    persist_html_async()
                    self._send_json(200, {
                        "ok": True,
                        "undone_id": snap["id"],
                        "undone_summary": snap["summary"],
                        "undo_count": len(undo_stack),
                    })
                return
            if parsed.path == "/api/note":
                if not can_edit:
                    self._send_json(400, {"ok": False, "error": "未开启编辑模式（需在 serve 时传入 --spec）。"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    action = body.get("action")
                    rel = body.get("file", "")
                    with edit_lock:
                        orig_bytes = spec_path.read_bytes()
                        spec_obj = json.loads(orig_bytes.decode("utf-8"))
                        changed = False
                        summary = ""
                        if action == "add":
                            needle = (body.get("needle") or "").strip()
                            title = (body.get("title") or "").strip()
                            nbody = (body.get("body") or "").strip()
                            opts = body.get("opts") if isinstance(body.get("opts"), dict) and body.get("opts") else None
                            if not (rel and needle and title and nbody):
                                self._send_json(400, {"ok": False, "error": "缺少 file / needle / title / body"})
                                return
                            notes = spec_obj.setdefault("inline_notes", {}).setdefault(rel, [])
                            entry = [needle, title, nbody, opts] if opts else [needle, title, nbody]
                            notes.append(entry)
                            changed = True
                            summary = f"新增精注：{title}"
                        elif action == "update":
                            title = (body.get("title") or "").strip()
                            nbody = (body.get("body") or "").strip()
                            opts = body.get("opts") if isinstance(body.get("opts"), dict) and body.get("opts") else None
                            if body.get("is_deep"):
                                dk = body.get("deep_key", "")
                                dd = spec_obj.get("func_deep_dives", {}).get(dk)
                                if dd is not None:
                                    dd["title"] = title
                                    dd["html"] = nbody
                                    dd["subtitle"] = ""
                                    changed = True
                                    summary = f"更新精注：{title}"
                            else:
                                orig_needle = body.get("orig_needle", "")
                                orig_title = body.get("orig_title", "")
                                notes = spec_obj.get("inline_notes", {}).get(rel, [])
                                for idx_n, n in enumerate(notes):
                                    if n[0] == orig_needle and n[1] == orig_title:
                                        notes[idx_n] = [n[0], title, nbody, opts] if opts else [n[0], title, nbody]
                                        changed = True
                                        summary = f"更新精注：{title}"
                                        break
                        elif action == "delete":
                            if body.get("is_deep"):
                                dk = body.get("deep_key", "")
                                if dk in spec_obj.get("func_deep_dives", {}):
                                    del spec_obj["func_deep_dives"][dk]
                                    changed = True
                                    summary = f"删除精注：{dk}"
                            else:
                                orig_needle = body.get("orig_needle", "")
                                orig_title = body.get("orig_title", "")
                                notes = spec_obj.get("inline_notes", {}).get(rel, [])
                                for idx_n, n in enumerate(notes):
                                    if n[0] == orig_needle and n[1] == orig_title:
                                        notes.pop(idx_n)
                                        changed = True
                                        summary = f"删除精注：{orig_title}"
                                        break
                        if not changed:
                            self._send_json(404, {"ok": False, "error": "未找到目标精注条目"})
                            return
                        edit_seq[0] += 1
                        undo_stack.append({"id": edit_seq[0], "spec_bytes": orig_bytes, "summary": summary})
                        if len(undo_stack) > 30:
                            undo_stack.pop(0)
                        spec_path.write_text(json.dumps(spec_obj, ensure_ascii=False), encoding="utf-8")
                        persist_html_async()
                        self._send_json(200, {"ok": True, "undo_count": len(undo_stack), "summary": summary})
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})
                return
            if not copilot_bin:
                self._send_json(503, {
                    "ok": False,
                    "error": "本机未检测到 copilot CLI，无法进行实时问答。请先安装并登录：curl -fsSL https://gh.io/copilot-install | bash && copilot (/login)",
                })
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))

                if parsed.path == "/api/ask":
                    messages = body.get("messages") or []
                    if not messages:
                        self._send_json(400, {"ok": False, "error": "问题不能为空"})
                        return
                    prompt = build_prompt(body.get("location", ""), body.get("context", ""), messages)
                    cmd = [
                        copilot_bin, "-p", prompt, "-s",
                        "--no-ask-user", "--no-color", "--no-auto-update",
                        "--allow-tool=read",
                        "--deny-tool=write",
                        "--deny-tool=shell",
                        "--add-dir", str(effective_src),
                    ]
                    if model:
                        cmd += ["--model", model]
                    proc = subprocess.run(cmd, cwd=str(effective_src), capture_output=True, text=True, timeout=180)
                    reply = (proc.stdout or "").strip()
                    err = (proc.stderr or "").strip()
                    if proc.returncode != 0 or not reply:
                        msg = err or reply or f"copilot CLI 退出码 {proc.returncode}"
                        if "No authentication" in msg or "login" in msg.lower():
                            msg = "本机 copilot CLI 尚未登录认证，请在终端运行 `copilot` 后输入 `/login` 完成授权。"
                        self._send_json(502, {"ok": False, "error": msg[:600]})
                        return
                    self._send_json(200, {"ok": True, "reply": reply})
                    return

                # /api/edit — Fast single-turn JSON Patch + instant browser hot-update + async HTML persist
                if not can_edit:
                    self._send_json(400, {
                        "ok": False,
                        "error": "未开启改书模式：请在启动 serve 时传入 --spec <spec.json>。",
                    })
                    return
                instruction = (body.get("instruction") or "").strip()
                if not instruction:
                    self._send_json(400, {"ok": False, "error": "修改指令不能为空"})
                    return
                with edit_lock:
                    orig_bytes = spec_path.read_bytes()
                    spec_obj = json.loads(orig_bytes.decode("utf-8"))
                    spec_meta = {
                        "files": all_rels,
                        "chapters": [f"{c['id']}({c['title']})" for c in (spec_obj.get("chapters") or [])],
                    }
                    prompt = build_edit_prompt(
                        body.get("location", ""),
                        body.get("context", ""),
                        body.get("messages") or [],
                        instruction,
                        spec_meta,
                    )
                    cmd = [
                        copilot_bin, "-p", prompt, "-s",
                        "--no-ask-user", "--no-color", "--no-auto-update",
                        "--deny-tool=write",
                        "--deny-tool=shell",
                        "--allow-tool=read",
                        "--add-dir", str(effective_src),
                    ]
                    if model:
                        cmd += ["--model", model]
                    proc = subprocess.run(cmd, cwd=str(effective_src), capture_output=True, text=True, timeout=120)
                    raw_out = (proc.stdout or "").strip()
                    err = (proc.stderr or "").strip()
                    if proc.returncode != 0 or not raw_out:
                        self._send_json(502, {"ok": False, "error": (err or raw_out or f"exit {proc.returncode}")[:600]})
                        return
                    try:
                        patch = _extract_json_object(raw_out)
                        ops = patch.get("ops") or []
                        summary = patch.get("summary") or "已完成热更新。"
                    except Exception as pexc:
                        self._send_json(502, {"ok": False, "error": f"未能解析 Copilot 返回的 JSON Patch：{pexc} | 原始输出：{raw_out[:240]}"})
                        return
                    applied = apply_spec_ops(spec_obj, ops)
                    if applied == 0:
                        self._send_json(200, {"ok": True, "updated": False, "ops": [], "undo_count": len(undo_stack), "reply": summary + "（未产生实际变更）"})
                        return
                    edit_seq[0] += 1
                    eid = edit_seq[0]
                    undo_stack.append({"id": eid, "spec_bytes": orig_bytes, "summary": summary})
                    if len(undo_stack) > 30:
                        undo_stack.pop(0)
                    spec_path.write_text(json.dumps(spec_obj, ensure_ascii=False), encoding="utf-8")
                    persist_html_async()
                    self._send_json(200, {
                        "ok": True,
                        "updated": True,
                        "edit_id": eid,
                        "undo_count": len(undo_stack),
                        "ops": ops,
                        "reply": summary,
                    })
            except subprocess.TimeoutExpired:
                self._send_json(504, {"ok": False, "error": "Copilot CLI 响应超时（>180s），请精简指令后重试。"})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})

        def log_message(self, fmt, *margs):
            if "/api/" in (margs[0] if margs else ""):
                sys.stderr.write(f"[codebook] {fmt % margs}\n")

    server = http.server.ThreadingHTTPServer((args.host, args.port), Handler)
    status_str = f"copilot CLI ready ({copilot_bin})" if copilot_bin else "WARNING: copilot CLI not found (Q&A will show setup hint)"
    edit_str = f"ENABLED ({spec_path})" if (copilot_bin and can_edit) else "disabled (pass --spec to enable)"
    print(f"Serving {book_path.name} at http://{args.host}:{args.port}/{book_path.name}")
    print(f"Q&A backend: {status_str}")
    print(f"Source tree: {src_origin}")
    print(f"Live edit:   {edit_str}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if tmp_src_ctx is not None:
            tmp_src_ctx.cleanup()


def cmd_index(args):
    """Scan books/* and generate a clean GitHub Pages landing page (index.html)."""
    books_dir = pathlib.Path(args.books_dir).resolve()
    out_path = pathlib.Path(args.out).resolve()
    base_dir = out_path.parent
    cards = []
    if books_dir.is_dir():
        for sub in sorted(p for p in books_dir.iterdir() if p.is_dir()):
            htmls = sorted(sub.glob("*.html"))
            if not htmls:
                continue
            html_file = htmls[0]
            rel_href = os.path.relpath(html_file, base_dir).replace(os.sep, "/")
            spec_file = sub / "spec.json"
            title = sub.name
            badge = "Codebook"
            desc = ""
            pills = []
            stats_line = f"{html_file.stat().st_size / 1024:.0f} KiB"
            if spec_file.is_file():
                try:
                    sp = json.loads(spec_file.read_text(encoding="utf-8"))
                    title = sp.get("title") or title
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
              <h2>{html.escape(title)}</h2>
              <p>{html.escape(desc[:220])}</p>
              <div class="pills">{pills_html}</div>
              <div class="card-cta">📖 开始在线阅读 →</div>
            </a>""")

    empty_html = '<div class="empty">暂无内容，请将生成的 HTML 放入 <code>books/&lt;name&gt;/</code> 后重新运行 <code>codebook.py index</code>。</div>'
    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{html.escape(args.title)}</title>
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
    <h1>{html.escape(args.title)}</h1>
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
    out_path.write_text(page, encoding="utf-8")
    print(f"Generated index {out_path} ({len(cards)} book(s))")


def main():
    ap = argparse.ArgumentParser(prog="codebook.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_inv = sub.add_parser("inventory", help="AST-inventory a Python directory or entry file")
    p_inv.add_argument("target", help="Directory or entry .py file")
    p_inv.add_argument("--out", help="Write JSON inventory to file (else stdout)")
    p_inv.add_argument("--follow-imports", action="store_true", help="Follow local relative imports from an entry file")
    p_inv.set_defaults(func=cmd_inventory)

    p_ren = sub.add_parser("render", help="Render a self-contained HTML codebook from book_spec.json")
    p_ren.add_argument("--src", help="Source directory or entry .py file")
    p_ren.add_argument("--from-html", help="Fallback: extract embedded sources from an existing codebook .html when --src is unavailable")
    p_ren.add_argument("--spec", required=True, help="Path to book_spec.json")
    p_ren.add_argument("--out", required=True, help="Output .html path")
    p_ren.add_argument("--follow-imports", action="store_true")
    p_ren.add_argument("--strict", action="store_true", help="Fail if any file or inline note anchor is missed")
    p_ren.set_defaults(func=cmd_render)

    p_srv = sub.add_parser("serve", help="Serve an HTML codebook with live multi-turn Copilot CLI Q&A and optional spec editing")
    p_srv.add_argument("book", help="Path to rendered codebook .html")
    p_srv.add_argument("--src", help="Optional source directory or entry .py file (enables cross-file read-only Q&A)")
    p_srv.add_argument("--spec", help="Optional book_spec.json to allow Copilot to update the book and auto re-render (works even without --src)")
    p_srv.add_argument("--follow-imports", action="store_true")
    p_srv.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_srv.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080)")
    p_srv.add_argument("--model", default="", help="Optional --model passed to copilot CLI")
    p_srv.set_defaults(func=cmd_serve)

    p_idx = sub.add_parser("index", help="Generate GitHub Pages index.html from books/*")
    p_idx.add_argument("--books-dir", default="books", help="Directory containing book subdirectories (default: books)")
    p_idx.add_argument("--out", default="index.html", help="Output index HTML path (default: index.html)")
    p_idx.add_argument("--title", default="codebook", help="Landing page title")
    p_idx.set_defaults(func=cmd_index)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
