# SPDX-License-Identifier: MIT
"""cb_ext.py — Tips for the names a book imports from outside it.

The embedded code calls into code the book does not embed (FlyDSL, torch, the rest of its
repo). ``BookRefs`` finds, from the imports of the embedded files, every token that names
such a symbol, with its import path: ``rocdl.ballot`` -> ``flydsl.expr.rocdl.ballot``; a
name an embedded module re-exports (``_u``) -> the import path of what it re-exports.
``Sources.entry`` looks an import path up in source roots (a repo checkout, installed
packages; read as text, nothing is imported) and keeps what a reader needs: kind,
signature, docstring, a short body, where it is defined. ``codebook.py externals`` writes
these into the spec (``ext_docs``); the render marks the tokens and shows them on hover.
"""

import ast
import collections
import json
import pathlib
import re
import subprocess
import tempfile

DOC_MAX = 1200  # characters of a docstring kept
CODE_MAX = 16  # a function of at most this many lines (without its docstring) keeps its code
VALUE_MAX = 200  # characters of an assignment kept
MLIR_PLUMBING = ("loc", "ip")  # keyword-only arguments of every MLIR op builder


def module_name(rel, package):
    """Module name of the embedded file ``rel`` ("large_m/kloop.py") in ``package``: the dotted
    package of the book's directory, or comma-separated ``DIR/=PKG`` rules for a book of a whole
    repository whose packages live under a directory ("python/=": python/mori/x.py is mori.x;
    files under no rule are named from the book's root)."""
    pkg = package or ""
    if "=" in pkg:
        rules = [r.split("=", 1) for r in pkg.split(",") if r]
        pkg = ""
        for d, p in rules:
            if rel.startswith(d):
                rel, pkg = rel[len(d):], p
                break
    parts = rel[: -len(".py")].split("/")
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(([pkg] if pkg else []) + parts)


def _abs_module(cur, is_pkg, level, module):
    """Absolute module of ``from <level dots><module> import`` in module ``cur``, or None."""
    if not level:
        return module
    base = cur.split(".") if cur else []
    if not is_pkg:
        base = base[:-1]
    up = level - 1
    if up > len(base):
        return None
    parts = base[: len(base) - up] + ([module] if module else [])
    return ".".join(parts) or None


def _import_bindings(node, cur, is_pkg):
    """(name, import path) of each name an import statement binds (path None: unknown)."""
    if isinstance(node, ast.Import):
        for a in node.names:
            if a.asname:
                yield a.asname, a.name
            else:
                top = a.name.split(".")[0]
                yield top, top
        return
    base = _abs_module(cur, is_pkg, node.level, node.module)
    for a in node.names:
        if a.name != "*":
            yield a.asname or a.name, (f"{base}.{a.name}" if base else None)


_SCOPES = (
    ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef,
    ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp,
)


def _own_nodes(stmts):
    """The nodes of a scope's statements, not descending into nested scopes."""
    stack = list(reversed(stmts))
    while stack:
        n = stack.pop()
        yield n
        if not isinstance(n, _SCOPES):
            stack.extend(reversed(list(ast.iter_child_nodes(n))))


def _bindings(stmts, cur, is_pkg):
    """name -> import path (bound by an import) or None (bound otherwise) in a scope."""
    b = {}
    for n in _own_nodes(stmts):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            for name, path in _import_bindings(n, cur, is_pkg):
                b[name] = path
        elif isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
            b[n.id] = None
        elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            b[n.name] = None
        elif isinstance(n, ast.ExceptHandler) and n.name:
            b[n.name] = None
    return b


def _star_modules(stmts, cur, is_pkg):
    """Absolute modules of the ``from X import *`` statements of a module, in order."""
    out = []
    for n in _statements(stmts):
        if isinstance(n, ast.ImportFrom) and any(a.name == "*" for a in n.names):
            m = _abs_module(cur, is_pkg, n.level, n.module)
            if m:
                out.append(m)
    return out


def _statements(stmts):
    """A module's statements, inside if / try / with / loops too, not inside defs."""
    for st in stmts:
        yield st
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        for f in ("body", "orelse", "finalbody"):
            sub = getattr(st, f, None)
            if isinstance(sub, list):
                yield from _statements(sub)
        for h in getattr(st, "handlers", None) or ():
            yield from _statements(h.body)


def _dotted(node):
    """["a", "b", "c"] of the expression a.b.c, else None."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return None
    parts.append(node.id)
    return parts[::-1]


class BookRefs:
    """The tokens of the embedded files that name something outside the book.

    ``tok[(rel, line, col)]``: import path of the identifier at that position (col in
    characters); ``dec[(rel, line)]``: import path of the decorator on that line;
    ``uses``: tokens per import path."""

    def __init__(self, src_root, rels, package=""):
        self.package = package or ""
        self.mods = {}  # module -> (rel, tree, is_pkg, lines)
        for rel in rels:
            if not rel.endswith(".py"):
                continue  # C / C++ files: no Python imports
            try:
                text = (pathlib.Path(src_root) / rel).read_text(encoding="utf-8")
                tree = ast.parse(text)
            except (OSError, SyntaxError, ValueError):
                continue
            mod = module_name(rel, self.package)
            self.mods[mod] = (rel, tree, rel == "__init__.py" or rel.endswith("/__init__.py"), text.splitlines())
        self.tops = {m: _bindings(t.body, m, p) for m, (_, t, p, _) in self.mods.items()}
        self.stars = {m: _star_modules(t.body, m, p) for m, (_, t, p, _) in self.mods.items()}
        self.tok = {}
        self.dec = {}
        self.uses = collections.Counter()
        for mod, (rel, tree, is_pkg, lines) in self.mods.items():
            _Walker(self, rel, mod, is_pkg, lines).visit(tree)

    def external(self, path, depth=0):
        """The import path outside the book that ``path`` stands for, following what the
        embedded modules re-export; None for the book's own symbols and unknown names."""
        if not path or depth > 16:
            return None
        parts = path.split(".")
        for i in range(len(parts), 0, -1):
            mod = ".".join(parts[:i])
            if mod in self.mods:
                break
        else:
            return path
        if i == len(parts):
            return None
        name = parts[i]
        if name in self.tops[mod]:
            target = self.tops[mod][name]
            return self.external(".".join([target] + parts[i + 1 :]), depth + 1) if target else None
        for star in self.stars[mod]:
            r = self.external(".".join([star] + parts[i:]), depth + 1)
            if r:
                return r
        # a name an embedded package does not bind: one of its submodules the book leaves out
        return path if self.mods[mod][2] else None


class _Walker(ast.NodeVisitor):
    def __init__(self, book, rel, mod, is_pkg, lines):
        self.book, self.rel, self.mod, self.is_pkg, self.lines = book, rel, mod, is_pkg, lines
        self.env = {}  # name -> import path (None: a local binding hides an import)

    def _rec(self, lineno, col, tok, path, chars=False):
        ext = self.book.external(path)
        if not ext or not 0 < lineno <= len(self.lines):
            return None
        line = self.lines[lineno - 1]
        if not chars:  # ast columns count UTF-8 bytes
            col = len(line.encode("utf-8")[:col].decode("utf-8", "ignore"))
        if line[col : col + len(tok)] != tok:
            return None
        self.book.tok[(self.rel, lineno, col)] = ext
        self.book.uses[ext] += 1
        return ext

    def _chain(self, node):
        """Record the tokens of a dotted name whose root is an import; the last one's path."""
        parts = []
        n = node
        while isinstance(n, ast.Attribute):
            parts.append(n)
            n = n.value
        if not isinstance(n, ast.Name) or not self.env.get(n.id):
            return None
        path = self.env[n.id]
        last = self._rec(n.lineno, n.col_offset, n.id, path)
        for a in reversed(parts):
            path = f"{path}.{a.attr}"
            last = self._rec(a.end_lineno, a.end_col_offset - len(a.attr), a.attr, path) or last
        return last

    def visit_Module(self, node):
        self.env = _bindings(node.body, self.mod, self.is_pkg)
        for st in node.body:
            self.visit(st)

    def visit_Name(self, node):
        if isinstance(node.ctx, ast.Load):
            self._chain(node)

    def visit_Attribute(self, node):
        if not (isinstance(node.ctx, ast.Load) and self._chain(node)):
            self.generic_visit(node)

    def _decorators(self, node):
        for d in node.decorator_list:
            f = d.func if isinstance(d, ast.Call) else d
            ext = self._chain(f) if isinstance(f, (ast.Name, ast.Attribute)) else None
            if ext:
                self.book.dec[(self.rel, f.lineno)] = ext
            if isinstance(d, ast.Call):
                for a in d.args + [k.value for k in d.keywords]:
                    self.visit(a)
            elif not ext:
                self.visit(d)

    def _scope(self, body, args=None):
        saved = self.env
        self.env = dict(saved)
        if args is not None:
            for a in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]:
                if a is not None:
                    self.env[a.arg] = None
        if isinstance(body, list):
            self.env.update(_bindings(body, self.mod, self.is_pkg))
            for st in body:
                self.visit(st)
        else:
            self.visit(body)
        self.env = saved

    def visit_FunctionDef(self, node):
        self._decorators(node)
        for d in node.args.defaults + [x for x in node.args.kw_defaults if x is not None]:
            self.visit(d)
        self._scope(node.body, node.args)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        for d in node.args.defaults + [x for x in node.args.kw_defaults if x is not None]:
            self.visit(d)
        self._scope(node.body, node.args)

    def visit_ClassDef(self, node):
        self._decorators(node)
        for b in node.bases + [k.value for k in node.keywords]:
            self.visit(b)
        self._scope(node.body)

    def _comprehension(self, node):
        saved = self.env
        self.env = dict(saved)
        for g in node.generators:
            for n in ast.walk(g.target):
                if isinstance(n, ast.Name):
                    self.env[n.id] = None
        self.generic_visit(node)
        self.env = saved

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _comprehension

    def _dotted_tokens(self, lineno, start, dotted, base):
        """Record the parts of a dotted module name written at ``start`` (characters)."""
        col, path = start, base
        for part in dotted.split("."):
            path = f"{path}.{part}" if path else part
            self._rec(lineno, col, part, path, chars=True)
            col += len(part) + 1

    def visit_Import(self, node):
        for a in node.names:
            if not hasattr(a, "lineno"):  # Python < 3.10: no alias positions
                return
            line = self.lines[a.lineno - 1]
            col = len(line.encode("utf-8")[: a.col_offset].decode("utf-8", "ignore"))
            self._dotted_tokens(a.lineno, col, a.name, "")
            if a.asname:
                at = line.find(a.asname, col + len(a.name))
                if at >= 0:
                    self._rec(a.lineno, at, a.asname, a.name, chars=True)

    def visit_ImportFrom(self, node):
        base = _abs_module(self.mod, self.is_pkg, node.level, node.module)
        if not base:
            return
        if node.module:
            line = self.lines[node.lineno - 1] if 0 < node.lineno <= len(self.lines) else ""
            at = line.find(node.module)
            if at >= 0:
                parent = base[: len(base) - len(node.module)].rstrip(".")
                self._dotted_tokens(node.lineno, at, node.module, parent)
        for a in node.names:
            if a.name == "*" or not hasattr(a, "lineno"):
                continue
            path = f"{base}.{a.name}"
            self._rec(a.lineno, a.col_offset, a.name, path)
            if a.asname:
                line = self.lines[a.lineno - 1]
                col = len(line.encode("utf-8")[: a.col_offset].decode("utf-8", "ignore"))
                at = line.find(a.asname, col + len(a.name))
                if at >= 0:
                    self._rec(a.lineno, at, a.asname, path, chars=True)


# ---------------------------------------------------------------------- sources
class _Mod:
    def __init__(self, name, label, rel, tree, lines, is_pkg):
        self.name, self.label, self.rel, self.tree, self.lines, self.is_pkg = (
            name, label, rel, tree, lines, is_pkg,
        )


def _root_label(root, top):
    """Name and version of the package ``top`` installed in ``root`` (its dist-info), the
    commit of a git checkout, else the directory name."""
    for di in sorted(root.glob("*.dist-info")):
        tl = di / "top_level.txt"
        names = tl.read_text(encoding="utf-8").split() if tl.is_file() else []
        if top in names or di.name.split("-")[0].lower().replace("_", "-") == top.lower().replace("_", "-"):
            meta = {}
            mp = di / "METADATA"
            if mp.is_file():
                for line in mp.read_text(encoding="utf-8", errors="replace").splitlines():
                    if not line.strip():
                        break
                    k, _, v = line.partition(":")
                    meta.setdefault(k.strip(), v.strip())
            if meta.get("Name"):
                return f"{meta['Name']} {meta.get('Version', '')}".strip()
    if (root / ".git").exists():
        try:
            h = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
                capture_output=True, text=True, timeout=10,
            ).stdout.strip()
            if h:
                return f"{root.name}@{h}"
        except (OSError, subprocess.SubprocessError):
            pass
    return root.name


def _binding(stmts, name):
    """The last module-level statement binding ``name``."""
    found = None
    for st in _statements(stmts):
        if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if st.name == name:
                found = st
        elif isinstance(st, ast.Assign):
            if any(name in _target_names(t) for t in st.targets):
                found = st
        elif isinstance(st, ast.AnnAssign):
            if name in _target_names(st.target):
                found = st
        elif isinstance(st, (ast.Import, ast.ImportFrom)):
            if any(a.name != "*" and (a.asname or a.name.split(".")[0]) == name for a in st.names):
                found = st
    return found


def _target_names(t):
    if isinstance(t, ast.Name):
        return [t.id]
    if isinstance(t, (ast.Tuple, ast.List)):
        return [n for e in t.elts for n in _target_names(e)]
    if isinstance(t, ast.Starred):
        return _target_names(t.value)
    return []


def _exports(m):
    """A module's ``__all__`` when it is a literal list (or lists added up), else None."""
    names, seen = set(), False
    for st in _statements(m.tree.body):
        val = None
        if isinstance(st, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in st.targets):
            val, seen = st.value, True
        elif isinstance(st, ast.AugAssign) and isinstance(st.target, ast.Name) and st.target.id == "__all__":
            val = st.value
        if val is None:
            continue
        lits = []
        stack = [val]
        while stack:
            v = stack.pop()
            if isinstance(v, ast.BinOp) and isinstance(v.op, ast.Add):
                stack += [v.left, v.right]
            elif isinstance(v, (ast.List, ast.Tuple)):
                lits += v.elts
            else:
                return None
        names.update(e.value for e in lits if isinstance(e, ast.Constant) and isinstance(e.value, str))
    return names if seen else None


def _str_value(node):
    """The text of a string literal, also of ``"...".format(...)``."""
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        node = node.func.value
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else ""


class Sources:
    """Python sources under roots ``[(label, dir)]`` (label "": found out), read as text.

    A hit is ``(kind, module, node, extra)``: extra is the class of a member, the text of a
    documented builtin."""

    def __init__(self, roots):
        self.roots = [(label, pathlib.Path(d)) for label, d in roots]
        self._mods = {}
        self._labels = {}
        self._docstr = {}

    def _label(self, root, label, top):
        if label:
            return label
        if (root, top) not in self._labels:
            self._labels[(root, top)] = _root_label(root, top)
        return self._labels[(root, top)]

    def module(self, name):
        if name in self._mods:
            return self._mods[name]
        found = None
        rel = name.replace(".", "/")
        top = name.split(".")[0]
        for label, d in self.roots:
            for cand, is_pkg in (
                (f"{rel}.py", False), (f"{rel}/__init__.py", True),
                (f"{rel}.pyi", False), (f"{rel}/__init__.pyi", True),  # stubs of C modules
            ):
                p = d / cand
                if not p.is_file():
                    continue
                try:
                    text = p.read_text(encoding="utf-8")
                    tree = ast.parse(text)
                except (OSError, SyntaxError, UnicodeDecodeError, ValueError):
                    continue
                found = _Mod(name, self._label(d, label, top), cand, tree, text.splitlines(), is_pkg)
                break
            if found:
                break
        if found is None:
            for label, d in self.roots:
                if (d / rel).is_dir():  # a namespace package
                    empty = ast.Module(body=[], type_ignores=[])
                    found = _Mod(name, self._label(d, label, top), f"{rel}/", empty, [], True)
                    break
        self._mods[name] = found
        return found

    def documented(self, path):
        """The hit of an ``add_docstr(<path>, "doc")`` in the package's ``_*docs.py``
        modules (how torch documents its C functions), or None."""
        top = path.split(".")[0]
        if top not in self._docstr:
            idx = self._docstr[top] = {}
            for _, d in self.roots:
                if not (d / top).is_dir():
                    continue
                for f in sorted((d / top).glob("_*docs.py")):
                    m = self.module(f"{top}.{f.stem}")
                    for n in ast.walk(m.tree) if m else ():
                        if (
                            isinstance(n, ast.Call)
                            and (_dotted(n.func) or [""])[-1] in ("add_docstr", "_add_docstr")
                            and len(n.args) >= 2
                        ):
                            target, text = _dotted(n.args[0]), _str_value(n.args[1])
                            if target and text:
                                idx.setdefault(".".join(target), ("builtin", m, n, text))
                break
        return self._docstr[top].get(path)

    def find(self, path, depth=0):
        """(kind, module, node, class) of what the dotted ``path`` names, or None."""
        if depth > 24:
            return None
        parts = path.split(".")
        for i in range(len(parts), 0, -1):
            m = self.module(".".join(parts[:i]))
            if m:
                break
        else:
            return None
        if i == len(parts):
            return ("module", m, m.tree, None)
        return self._member(m, parts[i:], depth + 1)

    def _member(self, m, attrs, depth):
        if depth > 24:
            return None
        name, rest = attrs[0], attrs[1:]
        node = _binding(m.tree.body, name)
        if node is None:
            for star in reversed(_star_modules(m.tree.body, m.name, m.is_pkg)):
                sm = self.module(star)
                if sm is None:
                    continue
                exp = _exports(sm)
                if (name in exp) if exp is not None else not name.startswith("_"):
                    r = self._member(sm, attrs, depth + 1)
                    if r:
                        return r
            if self.module(f"{m.name}.{name}"):
                return self.find(".".join([f"{m.name}.{name}"] + rest), depth + 1)
            return None
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            target = dict(_import_bindings(node, m.name, m.is_pkg)).get(name)
            return self.find(".".join([target] + rest), depth + 1) if target else None
        if isinstance(node, ast.ClassDef):
            return self._class_member(m, node, rest, depth + 1) if rest else ("class", m, node, None)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            return None if rest else ("def", m, node, None)
        value = getattr(node, "value", None)
        chain = _dotted(value)
        if chain and chain != [name]:  # an alias of another name of the module
            r = self._member(m, chain + rest, depth + 1)
            if r:
                return r
        if rest and isinstance(value, ast.Call):  # an instance: T = Types(); T.i64
            chain = _dotted(value.func)
            r = self._member(m, chain, depth + 1) if chain else None
            if r and r[0] == "class":
                return self._class_member(r[1], r[2], rest, depth + 1)
        return None if rest else ("var", m, node, None)

    def _class_member(self, m, cls, rest, depth):
        if depth > 24:
            return None
        name, more = rest[0], rest[1:]
        found = None
        for st in cls.body:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and st.name == name:
                found = st
            elif isinstance(st, ast.Assign) and any(name in _target_names(t) for t in st.targets):
                found = st
            elif isinstance(st, ast.AnnAssign) and name in _target_names(st.target):
                found = st
        if found is not None:
            if isinstance(found, ast.ClassDef):
                return self._class_member(m, found, more, depth + 1) if more else ("class", m, found, cls)
            if more:
                return None
            kind = "attr"
            if isinstance(found, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decs = {(_dotted(d) or [""])[-1] for d in found.decorator_list}
                kind = "property" if decs & {"property", "cached_property"} else "method"
            return (kind, m, found, cls)
        for b in cls.bases:  # inherited
            chain = _dotted(b)
            r = self._member(m, chain, depth + 1) if chain else None
            if r and r[0] == "class":
                rr = self._class_member(r[1], r[2], rest, depth + 1)
                if rr:
                    return rr
        dyn = next((s for s in cls.body if isinstance(s, ast.FunctionDef) and s.name == "__getattr__"), None)
        return ("dynamic attr", m, dyn, cls) if dyn is not None and not more else None

    # ------------------------------------------------------------------ entries
    def entry(self, path):
        """The tip of an import path: {kind, src, sig, doc, code, op, via} (what is known),
        and the identity of its definition (for aliases); (None, None) when not found."""
        hit = self._shadowed(path) or self.find(path) or self.documented(path)
        if hit is None:
            return None, None
        _, m, node, _ = hit
        return self._entry(hit), (m.label, m.rel, getattr(node, "lineno", 0))

    def _shadowed(self, path):
        """The hit of a path whose module part is also a name its package binds (by an
        assignment, a def or a star import): code reading ``fx.struct`` gets that name,
        not the submodule ``flydsl.expr.struct``."""
        parts = path.split(".")
        for i in range(len(parts), 1, -1):
            if self.module(".".join(parts[:i])):
                break
        else:
            return None
        parent, name = self.module(".".join(parts[: i - 1])), parts[i - 1]
        if parent is None:
            return None
        sub = f"{parent.name}.{name}"
        node = _binding(parent.tree.body, name)
        if node is not None:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                if dict(_import_bindings(node, parent.name, parent.is_pkg)).get(name) == sub:
                    return None  # the package imports its submodule
            return self._member(parent, parts[i - 1 :], 1)
        for star in reversed(_star_modules(parent.tree.body, parent.name, parent.is_pkg)):
            sm = self.module(star)
            exp = _exports(sm) if sm else None
            if sm and ((name in exp) if exp is not None else not name.startswith("_")):
                r = self._member(sm, parts[i - 1 :], 1)
                if r and not (r[0] == "module" and r[1].name == sub):
                    return r
        return None

    def _entry(self, hit, depth=0):
        kind, m, node, extra = hit
        line = getattr(node, "lineno", 0)
        e = {"kind": kind, "src": f"{m.label} · {m.rel}" + (f":L{line}" if line else "")}
        if kind == "builtin":
            doc = extra
        elif kind == "module":
            doc = ast.get_docstring(node) or ""
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node) or ""
            op = None if doc else _builder_op(m, node)
            if op:
                e["kind"] = "MLIR op"
                e["op"], doc = op
            e["sig"] = _signature(node, drop_self=extra is not None, drop=MLIR_PLUMBING if op else ())
            if not op:
                code = "" if m.rel.endswith(".pyi") else _code(m, node)  # stub bodies are "..."
                if code:
                    e["code"] = code
                callee = None if doc or depth > 2 else self._delegate(m, node)
                if callee:  # an undocumented wrapper: the doc of what it calls
                    inner = self._entry(callee, depth + 1)
                    doc = inner.get("doc", "")
                    if inner.get("op"):
                        e["op"] = inner["op"]
                    if doc or inner.get("op"):
                        e["via"] = inner["src"]
        elif isinstance(node, ast.ClassDef):
            doc = ast.get_docstring(node) or ""
            e["sig"] = _class_header(m, node)
            init = next((s for s in node.body if isinstance(s, ast.FunctionDef) and s.name == "__init__"), None)
            opname = _op_name(node)
            if opname:
                e["kind"], e["op"] = "MLIR op", opname
            elif init is not None:
                e["sig"] += "\n" + _signature(init, drop_self=True).replace("__init__", node.name, 1)
            if not doc:
                doc = self._base_doc(m, node)
        else:  # an assignment
            doc = _comment_above(m.lines, line)
            e["code"] = _stmt_text(m.lines, node)
            value = getattr(node, "value", None)
            chain = _dotted(value.func) if isinstance(value, ast.Call) else None
            r = self._member(m, chain, 1) if chain and not doc else None
            if r and r[0] == "class":  # an instance: the doc of its class
                cdoc = ast.get_docstring(r[2]) or self._base_doc(r[1], r[2])
                if cdoc:
                    doc = cdoc if cdoc.startswith("(") else f"({r[2].name}) {cdoc}"
        if doc:
            e["doc"] = _trim(doc)
        return e

    def _delegate(self, m, fn):
        """The hit of the function an undocumented wrapper returns the call of (a name of
        its module, or one the wrapper imports itself)."""
        last = fn.body[-1] if fn.body else None
        v = last.value if isinstance(last, ast.Return) else None
        while isinstance(v, ast.Attribute):  # f(...).result
            v = v.value
        chain = _dotted(v.func) if isinstance(v, ast.Call) else None
        if not chain:
            return None
        a = fn.args
        if chain[0] in {x.arg for x in a.posonlyargs + a.args + a.kwonlyargs}:
            return None
        local = _bindings(fn.body, m.name, m.is_pkg)
        if chain[0] in local:
            if not local[chain[0]]:  # a local variable
                return None
            r = self.find(".".join([local[chain[0]]] + chain[1:]), 1)
        else:
            r = self._member(m, chain, 1)
        return r if r and r[0] in ("def", "method") and r[2] is not fn else None

    def _base_doc(self, m, cls, depth=0):
        """The docstring of the first documented base class: "(Base) doc"."""
        for b in cls.bases:
            chain = _dotted(b)
            r = self._member(m, chain, depth + 1) if chain and depth < 6 else None
            if r and r[0] == "class":
                d = ast.get_docstring(r[2]) or self._base_doc(r[1], r[2], depth + 1)
                if d:
                    return d if d.startswith("(") else f"({r[2].name}) {d}"
        return ""


def _short(node, n=28):
    s = ast.unparse(node)
    return s if len(s) <= n else s[: n - 1] + "…"


def _signature(fn, drop_self=False, drop=()):
    a = fn.args
    pos = a.posonlyargs + a.args
    defaults = [None] * (len(pos) - len(a.defaults)) + list(a.defaults)
    parts = []
    for i, (x, d) in enumerate(zip(pos, defaults)):
        if not (drop_self and i == 0 and x.arg in ("self", "cls")):
            parts.append(x.arg + (f"={_short(d)}" if d is not None else ""))
        if a.posonlyargs and i == len(a.posonlyargs) - 1:
            parts.append("/")
    if a.vararg:
        parts.append("*" + a.vararg.arg)
    elif [x for x in a.kwonlyargs if x.arg not in drop]:
        parts.append("*")
    for x, d in zip(a.kwonlyargs, a.kw_defaults):
        if x.arg not in drop:
            parts.append(x.arg + (f"={_short(d)}" if d is not None else ""))
    if a.kwarg:
        parts.append("**" + a.kwarg.arg)
    ret = f" -> {_short(fn.returns, 40)}" if fn.returns is not None else ""
    return f"{fn.name}({', '.join(parts)}){ret}"


def _class_header(m, cls):
    bases = [ast.unparse(b) for b in cls.bases] + [ast.unparse(k) for k in cls.keywords]
    return f"class {cls.name}" + (f"({', '.join(bases)})" if bases else "")


def _op_name(cls):
    for st in cls.body:
        if (
            isinstance(st, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "OPERATION_NAME" for t in st.targets)
            and isinstance(st.value, ast.Constant)
        ):
            return st.value.value
    return None


def _builder_op(m, fn):
    """(op name, op docstring) of an MLIR op builder ``def x(...): return XOp(...).result``."""
    body = fn.body
    if len(body) != 1 or not isinstance(body[0], ast.Return) or body[0].value is None:
        return None
    for n in ast.walk(body[0].value):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            cls = _binding(m.tree.body, n.func.id)
            if isinstance(cls, ast.ClassDef):
                name = _op_name(cls)
                if name:
                    return name, ast.get_docstring(cls) or ""
    return None


def _code(m, fn):
    """The source of a short function, without its docstring."""
    first = min([fn.lineno] + [d.lineno for d in fn.decorator_list])
    skip = set()
    if fn.body and isinstance(fn.body[0], ast.Expr) and isinstance(getattr(fn.body[0], "value", None), ast.Constant) and isinstance(fn.body[0].value.value, str):
        skip = set(range(fn.body[0].lineno, fn.body[0].end_lineno + 1))
    lines = [m.lines[i - 1] for i in range(first, fn.end_lineno + 1) if i not in skip and i <= len(m.lines)]
    if not lines or len(lines) > CODE_MAX:
        return ""
    ind = min(len(s) - len(s.lstrip()) for s in lines if s.strip())
    return "\n".join(s[ind:] for s in lines)


def _stmt_text(lines, node):
    text = "\n".join(lines[node.lineno - 1 : min(node.end_lineno, node.lineno + 3)]).strip()
    return text if len(text) <= VALUE_MAX else text[: VALUE_MAX - 1] + "…"


_PRAGMA = re.compile(r"^(type|noqa|pyrefly|pylint|mypy|pyright|fmt|isort|ruff)\b")


def _comment_above(lines, lineno):
    """The # comment lines right above a statement, else its trailing comment (lint
    pragmas left out)."""
    out = []
    i = lineno - 2
    while i >= 0 and lines[i].strip().startswith("#"):
        text = lines[i].strip().lstrip("#").strip()
        if not _PRAGMA.match(text):
            out.append(text)
        i -= 1
    if out:
        return " ".join(reversed(out))
    line = lines[lineno - 1] if 0 < lineno <= len(lines) else ""
    at = line.find("  #")
    text = line[at:].strip().lstrip("#").strip() if at >= 0 else ""
    return "" if _PRAGMA.match(text) else text


def _trim(doc):
    doc = doc.strip()
    if len(doc) <= DOC_MAX:
        return doc
    cut = doc.rfind("\n\n", 0, DOC_MAX)
    return doc[: cut if cut > DOC_MAX // 3 else DOC_MAX].rstrip() + " …"


def extract(paths, roots, uses=None):
    """``ext_docs`` for the import paths: {path: entry}; an import path whose definition
    another one already has gets {"see": that path}. Also returns the unresolved paths."""
    src = Sources(roots)
    uses = uses or {}
    order = sorted(paths, key=lambda p: (-uses.get(p, 0), len(p), p))
    out, first, missing = {}, {}, []
    for p in order:
        e, ident = src.entry(p)
        if e is None:
            missing.append(p)
            continue
        if ident in first:
            out[p] = {"see": first[ident]}
            continue
        first[ident] = p
        if uses.get(p):
            e["uses"] = uses[p]
        out[p] = e
    return dict(sorted(out.items())), sorted(missing)


MANUAL = ("zh",)  # fields of an ext_docs entry written by hand: kept by ``externals``


def merge_ext_docs(old, new, used):
    """The ext_docs of the import paths ``used``: the fresh entries of ``new`` with the
    hand-written fields of ``old``; a path not found this time keeps its old entry."""
    out = {}
    for p in sorted(used):
        prev = old.get(p, {})
        if p not in new:
            if prev:
                out[p] = prev
            continue
        out[p] = dict(new[p], **{k: prev[k] for k in MANUAL if k in prev})
    for p, e in out.items():  # a summary written for an alias goes to its entry
        target = out.get(e.get("see", ""))
        for k in MANUAL:
            if k in e and "see" in e:
                if target is not None and k not in target:
                    target[k] = e[k]
                del e[k]
    return out


def cmd_externals(args):
    from cb_ast import collect_python_files, extract_sources_from_html

    spec_path = pathlib.Path(args.spec)
    text = spec_path.read_text(encoding="utf-8")
    spec = json.loads(text)
    package = spec.get("package", "") if args.package is None else args.package
    with tempfile.TemporaryDirectory(prefix="codebook_src_") as tmp:
        if args.src:
            src_root, rels = collect_python_files(pathlib.Path(args.src))
        elif args.from_html:
            src_root = pathlib.Path(tmp)
            rels = extract_sources_from_html(pathlib.Path(args.from_html), src_root)
        else:
            raise SystemExit("externals requires either --src <dir> or --from-html <book.html>")
        book = BookRefs(src_root, rels, package)
    roots = []
    for r in args.root:
        label, sep, d = r.partition("=")
        label, d = (label, d) if sep else ("", r)
        if not pathlib.Path(d).is_dir():
            raise SystemExit(f"--root is not a directory: {d}")
        roots.append((label.strip(), d))
    docs, missing = extract(book.uses, roots, book.uses)
    merged = merge_ext_docs(spec.get("ext_docs", {}), docs, book.uses)
    if package:
        spec["package"] = package
    spec["ext_docs"] = merged
    indent = 2 if text.lstrip().startswith("{\n") else None
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=indent), encoding="utf-8")
    full = [e for e in docs.values() if "see" not in e]
    unwritten = [p for p, e in merged.items() if "see" not in e and not e.get("zh")]
    print(
        f"ext_docs written to {spec_path}: {sum(book.uses.values())} tokens name {len(book.uses)} "
        f"symbols outside the book; {len(full)} found ({sum(1 for e in full if e.get('doc'))} with a "
        f"docstring, {sum(1 for e in full if e.get('code') and not e.get('doc'))} code only), "
        f"{len(docs) - len(full)} aliases, {len(missing)} not found; {len(unwritten)} without zh"
    )
    for p in sorted(missing, key=lambda p: -book.uses[p]):
        print(f"  not found: {p} ({book.uses[p]} tokens)" + (" - old entry kept" if p in merged else ""))
