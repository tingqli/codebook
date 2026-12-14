# SPDX-License-Identifier: MIT
"""cb_ast.py — Python file discovery, AST inventory, variable/global/local indexing,
and embedded HTML source recovery for codebook. C, C++ and HIP files (cb_cpp) are found,
inventoried and indexed alongside.
"""

import ast
import builtins
import collections
import html
import io
import json
import pathlib
import re
import tokenize

from cb_cpp import CPP_CONSTANTS, CPP_EXTS, CPP_KEYWORDS, is_cpp, scan as cpp_scan, _lex as cpp_lex

EXCLUDED_DIRS = {"__pycache__", ".git", ".venv", "venv", "build", "dist", "node_modules"}

PY_KEYWORDS = {
    "and", "as", "assert", "async", "await", "break", "class", "continue",
    "def", "del", "elif", "else", "except", "False", "finally", "for", "from",
    "global", "if", "import", "in", "is", "lambda", "None", "nonlocal", "not",
    "or", "pass", "raise", "return", "True", "try", "while", "with", "yield",
}
# Code colors (GitHub dark): True / False / None and a builtin called by its bare name are
# constants (blue), not keywords
PY_CONSTANTS = {"True", "False", "None"}
PY_BUILTINS = {n for n in dir(builtins) if not n.startswith("_")} - PY_KEYWORDS

TOKEN_RE = re.compile(
    r'(?P<comment>#[^\n]*)'
    r'|(?P<string>(?:[furbFURB]*)(?:"""[\s\S]*?"""|\'\'\'[\s\S]*?\'\'\'|"(?!"")(?:\\.|[^"\\\n])*"|\'(?!\'\')(?:\\.|[^\'\\\n])*\'))'
    # A triple quote not closed on this line: the string runs to the end of the line
    # (the renderer carries it over to the following lines).
    r'|(?P<string_open>(?:[furbFURB]*)(?:"""|\'\'\')[\s\S]*)'
    r'|(?P<decorator>@[A-Za-z_][A-Za-z0-9_\.]*)'
    r'|(?P<number>\b(?:0x[0-9a-fA-F_]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b)'
    r'|(?P<ident>\b[A-Za-z_][A-Za-z0-9_]*\b)'
)

DEF_LINE_RE = re.compile(r"^(\s*)(?:async\s+)?(def|class)\s+([A-Za-z_][A-Za-z0-9_]*)")


def collect_python_files(target: pathlib.Path, follow_imports: bool = False):
    """Return (root_dir, sorted list of relative POSIX file paths): the Python and the C / C++ /
    HIP sources of a directory, or a file (with follow_imports, the Python files it imports)."""
    target = target.resolve()
    if target.is_dir():
        rels = sorted(
            p.relative_to(target).as_posix()
            for p in target.rglob("*")
            if p.is_file() and (p.suffix == ".py" or p.suffix.lower() in CPP_EXTS)
            and not (set(p.relative_to(target).parts) & EXCLUDED_DIRS)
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
        if is_cpp(rel):
            st = cpp_scan(src)
            files_info.append({"file": rel, "lines": len(lines), "module_doc": ""})
            for t in cpp_lex(src)[0]:
                if t.kind == "id" and len(t.text) > 1 and t.text not in CPP_KEYWORDS and t.text not in CPP_CONSTANTS:
                    var_counts[t.text] += 1
            for d in st["defs"]:
                preview = " | ".join(l.strip() for l in lines[d["line"] - 1 : min(d["end"], d["line"] + 6)])[:240]
                defs_info.append({
                    "key": f"{rel}::{d['line']}", "file": rel, "lineno": d["line"], "end_lineno": d["end"],
                    "kind": d["kind"], "name": d["name"], "qname": d["qname"],
                    "args": [[n, t] for n, t in d["args"]], "doc": d["doc"], "preview": preview,
                })
            continue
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


def collect_def_spans(src_root: pathlib.Path, rels: list[str]):
    """The line spans of every def / class and of the import blocks, for folding and for
    placing a def's design doc. Returns (spans, imports):
      spans: {rel: [{key, qname, kind, start, line, head, end, parent}]} in source order:
        start the first decorator line, line the def line, head the line of the signature's
        closing ':', end the last line, parent the key of the enclosing def / class (or None)
      imports: {rel: [(first line, last line)]} of runs of top-level import statements
    """
    spans, imports = {}, {}
    for rel in rels:
        src = (src_root / rel).read_text(encoding="utf-8")
        if is_cpp(rel):
            # C / C++: col / colend name the def's name on its line; head is the line of its "{"
            st, out, seen = cpp_scan(src), [], set()
            for d in st["defs"]:
                key = f"{rel}::{d['line']}"
                if key in seen:
                    continue
                seen.add(key)
                parent = st["defs"][d["parent"]]["line"] if d["parent"] is not None else None
                out.append({
                    "key": key, "qname": d["qname"], "kind": d["kind"], "start": d["start"], "line": d["line"],
                    "head": d["head"], "end": d["end"], "parent": f"{rel}::{parent}" if parent else None,
                    "col": d["col"], "colend": d["colend"],
                })
            spans[rel] = out
            imports[rel] = list(st["includes"])
            continue
        try:
            tree = ast.parse(src)
            toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
        except (SyntaxError, tokenize.TokenError):
            continue
        # the ':' closing each def / class header, by the line of its keyword
        heads, pending, depth = {}, None, 0
        for tok in toks:
            if tok.type == tokenize.NAME and tok.string in ("def", "class") and pending is None:
                pending, depth = tok.start[0], 0
            elif tok.type == tokenize.OP and pending is not None:
                if tok.string in "([{":
                    depth += 1
                elif tok.string in ")]}":
                    depth -= 1
                elif tok.string == ":" and depth == 0:
                    heads[pending] = tok.start[0]
                    pending = None
        out = []

        def walk(node, prefix, parent):
            for ch in ast.iter_child_nodes(node):
                if isinstance(ch, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    qname = f"{prefix}.{ch.name}" if prefix else ch.name
                    key = f"{rel}::{ch.lineno}"
                    kind = "class" if isinstance(ch, ast.ClassDef) else ("closure" if prefix else "def")
                    start = min([ch.lineno] + [d.lineno for d in ch.decorator_list])
                    out.append({
                        "key": key, "qname": qname, "kind": kind, "start": start, "line": ch.lineno,
                        "head": heads.get(ch.lineno, ch.lineno), "end": ch.end_lineno, "parent": parent,
                    })
                    walk(ch, qname, key)
                else:
                    walk(ch, prefix, parent)

        walk(tree, "", None)
        spans[rel] = out
        runs, prev = [], None
        for stmt in tree.body:
            if isinstance(stmt, (ast.Import, ast.ImportFrom)):
                if isinstance(prev, (ast.Import, ast.ImportFrom)):
                    runs[-1][1] = stmt.end_lineno
                else:
                    runs.append([stmt.lineno, stmt.end_lineno])
            prev = stmt
        imports[rel] = [tuple(r) for r in runs]
    return spans, imports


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
        if is_cpp(rel):
            # C / C++: function parameters, and the constants a file defines (global by name)
            st = cpp_scan(src)
            fmap = {k: set(v) for k, v in st["params"].items()}
            for name, c in st["consts"].items():
                fmap.setdefault(name, set()).add(c["line"])
                global_var_defs.setdefault(name, f"{rel}::{c['line']}")
            file_var_defs[rel] = {k: sorted(v) for k, v in fmap.items()}
            continue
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
        if is_cpp(rel):
            for name, c in cpp_scan(src)["consts"].items():
                entry = {"type": c["type"], "value": c["value"], "comment": c["comment"], "def": f"{rel}::{c['line']}"}
                file_globals.setdefault(rel, {})[name] = entry
                all_globals.setdefault(name, entry)
            continue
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
        if is_cpp(rel):
            continue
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
    root = dst_dir.resolve()
    # books rendered with one file at a time on the page carry the sources verbatim
    sm = re.search(r'<script type="application/json" id="cb-sources">(.*?)</script>', text, re.S)
    if sm:
        rels = []
        for rel, src in json.loads(sm.group(1)).items():
            out_f = (root / rel).resolve()
            if not out_f.is_relative_to(root):
                continue  # a crafted path must never write outside dst_dir
            out_f.parent.mkdir(parents=True, exist_ok=True)
            out_f.write_text(src, encoding="utf-8")
            rels.append(rel)
        if not rels:
            raise SystemExit(f"No embedded sources found in HTML: {html_path}")
        return sorted(rels)
    cell_re = re.compile(
        r'<details class="src-cell"[^>]*>.*?<span class="src-path">📄 ([^<]+)</span>'
        r'.*?<div class="src-body">(.*?)</div>\s*</details>',
        re.S,
    )
    # a line's code ends where its pills (notes, access layouts) or the line end begin
    line_re = re.compile(r'<span class="lc">(.*?)</span>(?=<span class="(?:note-pill|tv-pill)\b|</div>)')
    deep_pill_re = re.compile(r'<span class="deep-pill"[^>]*>.*?</span>')
    tag_re = re.compile(r'<[^>]+>')
    rels = []
    for cm in cell_re.finditer(text):
        rel = html.unescape(cm.group(1)).strip()
        out_f = (root / rel).resolve()
        if not out_f.is_relative_to(root):
            continue  # a crafted src-path must never write outside dst_dir
        body = cm.group(2)
        lines = []
        for lm in line_re.finditer(body):
            raw = deep_pill_re.sub("", lm.group(1))
            plain = tag_re.sub("", raw)
            lines.append("" if plain == "&nbsp;" else html.unescape(plain))
        out_f.parent.mkdir(parents=True, exist_ok=True)
        out_f.write_text("\n".join(lines) + "\n", encoding="utf-8")
        rels.append(rel)
    if not rels:
        raise SystemExit(f"No embedded source cells found in HTML: {html_path}")
    return sorted(rels)


