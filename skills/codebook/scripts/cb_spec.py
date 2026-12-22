# SPDX-License-Identifier: MIT
"""cb_spec.py — A book's hand-written content as plain files, and the spec the renderer reads.

books/<name>/
  src/                 the sources (snapshot of upstream)
  snapshot.json        tool-written: source, package, ext (the names the book imports from outside)
  access.json          tool-written (optional): access_layouts, access_kernels
  spec/book.json       title, hero_badge, hero_desc, chapters, roadmap, layout_files, layout_rules, token_refs
  spec/docs/           the design docs of the roadmap nodes: docs/<rel>/<Qname>.html for a node on a
                       def, docs/<id>.html for any other; may hold <!--#include figs/x.svg-->
  spec/figs/<key>.svg  figures (the layout_svgs a variable's hover draws)
  spec/files/<rel>.json  mod_doc, params, func_docs, inline_notes, block_notes, vars of one source file
  spec/shared.json     var_meta, params, symbols, tv_layouts
  spec/ext_zh.md       the Chinese of the external names, one "## import.path" section each
  spec/qa_threads.json conversations saved by serve

Positions, one syntax everywhere: "rel" (a file), "rel::Qname" (a def / class by its qualified name;
"#2", "#3" for later defs of that name in the file), "rel::123" (a line; in a note reference "#2"
for the second note on it). load_spec turns them into the "rel::<line>" positions of the renderer.

  load_spec(book_dir)              -> the renderer's spec (spec/ or, for an old book, spec.json)
  save_part(book_dir, part, data)  write one file of spec/
  split_spec(spec, book_dir)       an old spec.json -> spec/, snapshot.json, access.json (lossless;
                                   book_dir/src/ must hold the sources)
  remap_lines(book_dir, old, new)  move the line numbers in spec/ from old sources to new ones
"""

import ast
import collections
import difflib
import html
import json
import pathlib
import re

from cb_ast import collect_def_spans, collect_python_files
from cb_cpp import is_cpp, scan as cpp_scan

SPEC_DIR = "spec"
# fields of an old spec.json that split_spec spreads over the files above; any other is kept in book.json
_HANDLED = {
    "title", "badge", "subtitle", "hero_badge", "hero_desc", "chapters", "roadmap", "helpers",
    "block_notes", "inline_notes", "func_docs", "mod_docs", "var_meta", "file_var_overrides",
    "symbols", "tv_layouts", "layout_files", "layout_rules", "layout_svgs", "package", "source",
    "ext_docs", "access_layouts", "access_kernels", "token_refs", "qa_threads",
}
_NODE_KEYS = ("at", "id", "name", "title", "ref", "children")
_PROC_DEFAULTS = (("tex", ""), ("space", "proc"))  # a symbol on a def: tex, space, code (its bare name)
_BAD_FILE_CHARS = re.compile(r'[<>:"/\\|?*\s]')


# ---------------------------------------------------------------- JSON files


def _no_dup_keys(pairs):
    d = {}
    for k, v in pairs:
        if k in d:
            raise ValueError(f"duplicate key {k!r}")
        d[k] = v
    return d


def read_json(path):
    """A JSON file; a key written twice in one object is an error (json.load keeps the last)."""
    path = pathlib.Path(path)
    try:
        return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_dup_keys)
    except ValueError as e:
        raise ValueError(f"{path}: {e}") from None


def dump_json(data) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"


def _write(path: pathlib.Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else dump_json(data), encoding="utf-8")


def save_part(book_dir, part: str, data):
    """Write spec/<part> of a book: a str as is (docs, figs, ext_zh.md), anything else as JSON
    (indent 1, UTF-8, final newline) so a change stays a small diff."""
    base = (pathlib.Path(book_dir) / SPEC_DIR).resolve()
    path = (base / part).resolve()
    if not path.is_relative_to(base) or path == base:
        raise ValueError(f"not a file of {base}: {part}")
    _write(path, data)


# ---------------------------------------------------------------- the sources


def book_sources(book_dir):
    """(src root, rels) of a book's src/."""
    return collect_python_files(pathlib.Path(book_dir) / "src")


def _bare(qname: str) -> str:
    return re.split(r"::|\.", qname)[-1]


class SourceIndex:
    """The defs of a book's sources by line and by name ("Qname", "Qname#2" for the second def of
    that qualified name in a file) and their parameters."""

    def __init__(self, src_root, rels):
        self.root = pathlib.Path(src_root)
        self.rels = list(rels)
        self.relset = set(self.rels)
        spans, _ = collect_def_spans(self.root, self.rels)
        self.span = {}  # (rel, line) -> span
        self.name_of = {}  # (rel, line) -> "Qname[#n]"
        self.line_of = {}  # (rel, "Qname[#n]") -> line
        for rel, ss in spans.items():
            seen = collections.Counter()
            for s in sorted(ss, key=lambda s: s["line"]):
                seen[s["qname"]] += 1
                name = s["qname"] + (f"#{seen[s['qname']]}" if seen[s["qname"]] > 1 else "")
                self.span[(rel, s["line"])] = s
                self.name_of[(rel, s["line"])] = name
                self.line_of[(rel, name)] = s["line"]
        self._sigs = {}
        self._nlines = {}

    def nlines(self, rel):
        if rel not in self._nlines:
            self._nlines[rel] = len((self.root / rel).read_text(encoding="utf-8").splitlines())
        return self._nlines[rel]

    def lines(self, rel):
        return (self.root / rel).read_text(encoding="utf-8").splitlines()

    def params(self, rel, line):
        """[(name, annotation)] of the def at rel:line, None for a class (or no def)."""
        if rel not in self._sigs:
            sigs = {}
            text = (self.root / rel).read_text(encoding="utf-8")
            if is_cpp(rel):
                for d in cpp_scan(text)["defs"]:
                    sigs.setdefault(d["line"], [tuple(a[:2]) for a in d["args"]] if d["kind"] == "def" else None)
            else:
                for node in ast.walk(ast.parse(text)):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        a = node.args
                        args = list(a.posonlyargs) + list(a.args) + ([a.vararg] if a.vararg else [])
                        args += list(a.kwonlyargs) + ([a.kwarg] if a.kwarg else [])
                        sigs[node.lineno] = [(x.arg, ast.unparse(x.annotation) if x.annotation else "") for x in args]
                    elif isinstance(node, ast.ClassDef):
                        sigs[node.lineno] = None
            self._sigs[rel] = sigs
        return self._sigs[rel].get(line)

    # positions ------------------------------------------------------------

    def to_new(self, at: str) -> str:
        """An old "rel::<line>" on a def -> "rel::Qname"; anything else as is."""
        rel, sep, x = at.partition("::")
        if sep and x.isdigit() and (rel, int(x)) in self.name_of:
            return f"{rel}::{self.name_of[(rel, int(x))]}"
        return at

    def resolve(self, at: str):
        """(rel, line, Qname or None) of a position; line 0 for a file; None if there is no such place."""
        rel, sep, x = at.partition("::")
        if rel not in self.relset:
            return None
        if not sep:
            return rel, 0, None
        if x.isdigit():
            return rel, int(x), self.name_of.get((rel, int(x)))
        line = self.line_of.get((rel, x))
        return (rel, line, x) if line else None

    def to_old(self, at: str) -> str:
        """A position -> the renderer's "rel::<line>" ("rel" for a file); unresolvable as is."""
        r = self.resolve(at) if at else None
        if not r:
            return at
        return f"{r[0]}::{r[1]}" if r[1] else r[0]


# ------------------------------------------------- positions inside HTML strings

_ATTR_RE = re.compile(r'(\bdata-(?:jump|f)=")([^"]*)(")')
_REF_RE = re.compile(r"\[\[([^\[\]]+)\]\]")


def _ref_target(raw: str):
    """(start, end) of the target of a [[target|label|k=v]] reference inside raw."""
    end = raw.find("|")
    end = len(raw) if end < 0 else end
    seg = raw[:end]
    start = len(seg) - len(seg.lstrip())
    return start, start + len(seg.strip())


def _strings_fwd(text: str, ix: SourceIndex) -> str:
    """Old positions in HTML -> new: data-jump / data-f on a def line by Qname; note references
    [[rel:line(:k)|...]] -> [[rel::line(#k+1)|...]]."""
    if "data-" in text:
        def attr(m):
            new = ix.to_new(m.group(2))
            return m.group(0) if new == m.group(2) else m.group(1) + html.escape(new, quote=True) + m.group(3)

        text = _ATTR_RE.sub(attr, text)
    if "[[" in text:
        def ref(m):
            raw = m.group(1)
            a, b = _ref_target(raw)
            mm = re.fullmatch(r"([^:]+):(\d+)(?::(\d+))?", raw[a:b])
            if not mm or mm.group(1) not in ix.relset:
                return m.group(0)
            new = f"{mm.group(1)}::{mm.group(2)}" + (f"#{int(mm.group(3)) + 1}" if mm.group(3) is not None else "")
            return "[[" + raw[:a] + new + raw[b:] + "]]"

        text = _REF_RE.sub(ref, text)
    return text


def _strings_back(text: str, ix: SourceIndex) -> str:
    """_strings_fwd undone: positions in HTML -> the renderer's."""
    if "data-" in text:
        def attr(m):
            val = html.unescape(m.group(2))
            rel, sep, x = val.partition("::")
            if not sep or x.isdigit() or rel not in ix.relset:
                return m.group(0)
            old = ix.to_old(val)
            return m.group(0) if old == val else m.group(1) + old + m.group(3)

        text = _ATTR_RE.sub(attr, text)
    if "[[" in text:
        def ref(m):
            raw = m.group(1)
            a, b = _ref_target(raw)
            rel, sep, x = raw[a:b].partition("::")
            if not sep or rel not in ix.relset:
                return m.group(0)
            if re.fullmatch(r"\d+(#\d+)?", x):
                line, _, k = x.partition("#")
                old = f"{rel}:{line}" + (f":{int(k) - 1}" if k else "")
            else:
                r = ix.resolve(raw[a:b])
                if not r:
                    return m.group(0)
                old = f"{rel}:{r[1]}"
            return "[[" + raw[:a] + old + raw[b:] + "]]"

        text = _REF_RE.sub(ref, text)
    return text


def _map_strings(obj, fn):
    """obj with fn applied to every string value (not to keys)."""
    if isinstance(obj, str):
        return fn(obj)
    if isinstance(obj, list):
        return [_map_strings(v, fn) for v in obj]
    if isinstance(obj, dict):
        return {k: _map_strings(v, fn) for k, v in obj.items()}
    return obj


# ----------------------------------------------------------------- small formats


def _title_join(stored: dict, default_name):
    name = stored.get("name", default_name)
    title = stored.get("title", "")
    return f"{name}：{title}" if name and title else (name or title or "")


def _title_split(full: str, default_name) -> dict:
    """A tree node's title "name：description" as {name, title}; name left out when it is the
    def's own name (default_name)."""
    name, sep, desc = full.partition("：")
    for nm, ds in ([(name, desc)] if sep else []) + [(full, "")]:
        stored = {}
        if nm != default_name:
            stored["name"] = nm
        if ds:
            stored["title"] = ds
        if _title_join(stored, default_name) == full:
            return stored
    raise ValueError(f"title cannot be stored: {full!r}")


def doc_file(rel: str, defname: str) -> str:
    """The design doc of the node on def rel::defname, relative to spec/ ("::" -> ".", "#2" -> "-2")."""
    f = defname.replace("::", ".").replace("#", "-")
    return f"docs/{rel}/{_BAD_FILE_CHARS.sub('_', f)}.html"


def _id_slug(text: str) -> str:
    s = re.sub(r"[\s<>:\"/\\|?*#.]+", "-", text).strip("-")
    return s[:40].strip("-") or "node"


def _var_entry(v):
    """A var_meta entry as written: [type, shape, meaning(, figure)], the figure left out when empty."""
    v = list(v)
    return v[:3] if len(v) == 4 and not v[3] else v


def _var_full(v):
    v = list(v)
    return v + [None] * (4 - len(v)) if len(v) < 4 else v


def _param_value(ann, typ, desc):
    return desc if typ == ann else [typ, desc]


def build_params(sig, explicit: dict, glossaries) -> list:
    """The renderer's params [[name, type, meaning]] of a def: the names in ``explicit`` that its
    signature does not have (C++ template parameters, a class's fields) first, then its signature's
    parameters in order, each from ``explicit`` or else the first glossary that has it (self / cls
    only when explicit; None in explicit: left out). A value is "meaning" (type: the annotation)
    or [type, meaning]."""
    sig = sig or []
    names = {n for n, _ in sig}
    out = []

    def add(n, ann, v):
        out.append([n, v[0], v[1]] if isinstance(v, list) else [n, ann, v])

    for n, v in explicit.items():
        if n not in names and v is not None:
            add(n, "", v)
    for n, ann in sig:
        if n in explicit:
            v = explicit[n]
        elif not n or n in ("self", "cls"):
            continue
        else:
            v = next((g[n] for g in glossaries if n in g), None)
        if v is not None:
            add(n, ann, v)
    return out


# ext_zh.md: one "## import.path" section per name; the first paragraph is the hover summary,
# the whole section the translation shown when the name is opened
_EXT_ZH_HEAD = "<!-- 外部符号的中文说明：每节标题是 import 路径；第一段是悬浮提示，整节是点开后显示的译文。 -->\n"
_EXT_HEAD_RE = re.compile(r"## (\S+)[ \t]*$")


def parse_ext_zh(text: str) -> dict:
    """{import path: section text} of an ext_zh.md (HTML comments dropped)."""
    secs, cur, buf = {}, None, []

    def flush():
        if cur is not None:
            if cur in secs:
                raise ValueError(f"ext_zh.md: section written twice: {cur}")
            secs[cur] = re.sub(r"<!--.*?-->", "", "\n".join(buf), flags=re.S).strip()

    for line in text.splitlines():
        m = _EXT_HEAD_RE.match(line)
        if m:
            flush()
            cur, buf = m.group(1), []
        elif cur is not None:
            buf.append(line)
    flush()
    return secs


def write_ext_zh(entries) -> str:
    """ext_zh.md of [(import path, text)]."""
    out = [_EXT_ZH_HEAD]
    for path, text in entries:
        out.append(f"## {path}\n\n{text}\n")
    return "\n".join(out)


def _chapter_order(chapters):
    order = {}
    for i, ch in enumerate(chapters or []):
        for f in ch.get("files") or []:
            order.setdefault(f, i)
    return order


def _walk_nodes(nodes):
    for n in nodes or []:
        yield n
        yield from _walk_nodes(n.get("children"))


CALL_RE = re.compile(r"\\Call\{([^{}]+)\}")


def plain_text(s, limit=0) -> str:
    """The text of an HTML snippet on one line (cut at limit with an ellipsis)."""
    t = re.sub(r"<svg\b.*?</svg>|<[^>]+>", " ", s or "", flags=re.S)
    t = re.sub(r"\s+", " ", html.unescape(t)).strip()
    return t if not limit or len(t) <= limit else t[: limit - 1].rstrip() + "…"


def call_def(name, func_docs):
    """The func_docs key of the one def a \\Call{name} names (qualified name, else bare name), or None."""
    for same in (lambda q: q == name, lambda q: _bare(q) == name):
        keys = [k for k, fd in func_docs.items() if same(fd.get("qname", ""))]
        if keys:
            return keys[0] if len(keys) == 1 else None
    return None


# ------------------------------------------------------------------- split_spec


def split_spec(spec: dict, book_dir) -> dict:
    """Write an old spec.json as spec/, snapshot.json and access.json of book_dir (whose src/ holds
    the book's sources). Lossless: what is left out comes back from the sources (load_spec).
    Returns {"files": n, "docs": n, "figs": n} for a report."""
    book_dir = pathlib.Path(book_dir)
    src_root, rels = book_sources(book_dir)
    ix = SourceIndex(src_root, rels)
    fwd = lambda obj: _map_strings(obj, lambda s: _strings_fwd(s, ix))  # noqa: E731
    sdir = book_dir / SPEC_DIR
    if sdir.exists() and any(sdir.iterdir()):
        raise SystemExit(f"{sdir} is not empty")
    files = {rel: {"mod_doc": ""} for rel in rels}

    def file_of(rel):
        if rel not in files:
            raise ValueError(f"spec names a file that is not in src/: {rel}")
        return files[rel]

    # func_docs (by qualified name), their parameters against a book-wide glossary, helpers
    func_docs = spec.get("func_docs") or {}
    entries = []
    for key, fd in func_docs.items():
        rel, _, ln = key.rpartition("::")
        if not ln.isdigit() or (rel, int(ln)) not in ix.span:
            raise ValueError(f"func_docs key is not a def of src/: {key}")
        entries.append((rel, int(ln), fd))
    counts = collections.Counter()
    for rel, ln, fd in entries:
        ann = dict(ix.params(rel, ln) or [])
        for n, t, d in fd.get("params") or []:
            if n and n not in ("self", "cls"):
                counts[(n, json.dumps(_param_value(ann.get(n, ""), t, d), ensure_ascii=False))] += 1
    glossary = {}
    for (n, v), c in counts.most_common():
        if c >= 2 and n not in glossary:
            glossary[n] = json.loads(v)
    helpers = {h.get("at"): h.get("note", "") for h in spec.get("helpers") or []}
    for at in helpers:
        if at not in func_docs:
            raise ValueError(f"helper without a func_docs entry: {at}")
    for rel, ln, fd in entries:
        span = ix.span[(rel, ln)]
        sig = ix.params(rel, ln)
        ann = dict(sig or [])
        e = {}
        if fd.get("qname", span["qname"]) != span["qname"]:
            e["qname"] = fd["qname"]
        if fd.get("kind", span["kind"]) != span["kind"]:
            e["kind"] = fd["kind"]
        e["summary"] = fd.get("summary", "")
        params = fd.get("params") or []
        explicit = {}
        for n, t, d in params:
            v = _param_value(ann.get(n, ""), t, d)
            if n in explicit:
                raise ValueError(f"{rel}::{ln}: parameter {n!r} written twice")
            if n in ("self", "cls") or not n or n not in ann or glossary.get(n) != v:
                explicit[n] = v
        listed = {p[0] for p in params}
        for n, _ in sig or []:
            if n and n not in listed and n not in ("self", "cls") and n in glossary:
                explicit[n] = None  # the original leaves it out
        if build_params(sig, explicit, [glossary]) != [list(p) for p in params]:
            raise ValueError(f"{rel}::{ln}: parameters cannot be stored: {params}")
        if explicit:
            e["params"] = explicit
        for k, v in fd.items():
            if k not in ("qname", "kind", "summary", "params"):
                e[k] = v
        key = f"{rel}::{ln}"
        if key in helpers:
            e["helper"] = True if helpers[key] == fd.get("summary") else helpers[key]
        file_of(rel).setdefault("func_docs", {})[ix.name_of[(rel, ln)]] = e

    for rel, text in (spec.get("mod_docs") or {}).items():
        file_of(rel)["mod_doc"] = text
    for rel, notes in (spec.get("inline_notes") or {}).items():
        lines = ix.lines(rel) if rel in ix.relset else []
        out = []
        for i, n in enumerate(notes):
            needle, title, body = n[0], n[1], n[2]
            line = next((j for j, t in enumerate(lines, 1) if needle in t), None)
            if line is None:
                raise ValueError(f"{rel}: inline note #{i} matches no line: {needle!r}")
            e = {"line": line, "needle": needle, "title": title, "body": body}
            opts = n[3] if len(n) > 3 and isinstance(n[3], dict) else {}
            for k, v in opts.items():
                e[k] = v
            out.append(e)
        file_of(rel)["inline_notes"] = out
    for rel, items in (spec.get("block_notes") or {}).items():
        file_of(rel)["block_notes"] = items
    for rel, d in (spec.get("file_var_overrides") or {}).items():
        file_of(rel)["vars"] = {k: _var_entry(v) for k, v in d.items()}

    # the guided tree: positions by name, titles without the def's own name, docs as files
    docs = {}
    used_ids = set()
    doc_defs = set()

    def scan_doc_defs(nodes):
        for n in nodes or []:
            r = ix.resolve(n.get("at") or "") if n.get("at") else None
            if r and r[2] and n.get("doc"):
                if (r[0], r[2]) in doc_defs:
                    raise ValueError(f"two nodes with a design doc on {n['at']}")
                doc_defs.add((r[0], r[2]))
            scan_doc_defs(n.get("children"))

    def node_new(n):
        out = {}
        at = n.get("at") or ""
        r = ix.resolve(at) if at else None
        defname = r[2] if r else None
        if "at" in n:
            out["at"] = ix.to_new(at)
        if not defname:
            name = _title_split(n.get("title") or "", None).get("name") or n.get("title") or at or "node"
            nid = base = _id_slug(name)
            k = 2
            while nid in used_ids:
                nid, k = f"{base}-{k}", k + 1
            used_ids.add(nid)
            out["id"] = nid
        out.update(_title_split(n.get("title") or "", _bare(ix.span[(r[0], r[1])]["qname"]) if defname else None))
        if n.get("doc"):
            path = doc_file(r[0], defname) if defname else f"docs/{out['id']}.html"
            if path in docs:
                raise ValueError(f"two nodes write {path}")
            docs[path] = n["doc"]
        elif defname and (r[0], defname) in doc_defs:
            out["ref"] = True
        if n.get("children"):
            out["children"] = [node_new(c) for c in n["children"]]
        for k, v in n.items():
            if k not in ("at", "title", "doc", "children"):
                out[k] = v
        return out

    book = {}
    for k in ("title", "hero_badge", "hero_desc"):
        if k in spec:
            book[k] = spec[k]
    book["chapters"] = [{k: v for k, v in ch.items() if k not in ("id", "num")} for ch in spec.get("chapters") or []]
    for i, ch in enumerate(spec.get("chapters") or [], 1):
        if ch.get("num", f"{i:02d}") != f"{i:02d}":
            raise ValueError(f"chapter {i} is numbered {ch['num']!r}")
    if "roadmap" in spec:
        scan_doc_defs(spec["roadmap"])
        book["roadmap"] = [node_new(n) for n in spec["roadmap"]]
    for k in ("layout_files", "layout_rules"):
        if k in spec:
            book[k] = spec[k]
    if spec.get("token_refs"):
        book["token_refs"] = []
        for rule in spec["token_refs"]:
            rule = dict(rule)
            m = re.fullmatch(r"([^:]+):(\d+)(?::(\d+))?", rule.get("ref", ""))
            if m:
                k = int(m.group(3) or 0)
                rule["ref"] = f"{m.group(1)}::{m.group(2)}" + (f"#{k + 1}" if k else "")
            book["token_refs"].append(rule)
    for k, v in spec.items():
        if k not in _HANDLED:
            book[k] = v

    # shared: variables, parameter glossary, symbols (procedures on a def by name), TV layouts
    symbols = {}
    for name, sym in (spec.get("symbols") or {}).items():
        sym = dict(sym)
        r = ix.resolve(sym["at"]) if sym.get("at") else None
        if r and r[2]:
            sym["at"] = ix.to_new(sym["at"])
            defaults = dict(_PROC_DEFAULTS, code=_bare(ix.span[(r[0], r[1])]["qname"]))
            sym = {k: v for k, v in sym.items() if not (k in defaults and v == defaults[k])}
            for k in defaults:
                if k not in (spec["symbols"][name]):
                    sym[k] = None  # the original has no such field
        symbols[name] = sym
    shared = {
        "var_meta": {k: _var_entry(v) for k, v in (spec.get("var_meta") or {}).items()},
        "params": glossary,
        "symbols": symbols,
        "tv_layouts": spec.get("tv_layouts") or {},
    }

    # write: positions in HTML by name / new syntax
    _write(sdir / "book.json", fwd(book))
    _write(sdir / "shared.json", fwd(shared))
    for rel, f in files.items():
        _write(sdir / "files" / f"{rel}.json", fwd(f))
    for path, text in docs.items():
        _write(sdir / path, _strings_fwd(text, ix) + "\n")
    figs = spec.get("layout_svgs") or {}
    for key, svg in figs.items():
        if not re.fullmatch(r"[\w.-]+", key):
            raise ValueError(f"layout_svgs key is not a file name: {key}")
        _write(sdir / "figs" / f"{key}.svg", svg)
    ext = spec.get("ext_docs") or {}
    zh = [(p, e["zh"]) for p, e in ext.items() if e.get("zh")]
    if zh:
        for p, text in zh:
            if not re.fullmatch(r"\S+", p) or text != text.strip() or re.search(r"\n\s*\n|^## ", text, re.M):
                raise ValueError(f"ext_docs zh cannot be written to ext_zh.md: {p}")
        _write(sdir / "ext_zh.md", write_ext_zh(zh))
    if spec.get("qa_threads"):
        _write(sdir / "qa_threads.json", spec["qa_threads"])
    snap = {}
    if spec.get("source"):
        snap["source"] = spec["source"]
    if spec.get("package"):
        snap["package"] = spec["package"]
    snap["ext"] = {p: {k: v for k, v in e.items() if k != "zh"} for p, e in ext.items()}
    _write(book_dir / "snapshot.json", snap)
    if spec.get("access_layouts") or spec.get("access_kernels"):
        _write(book_dir / "access.json", {k: spec[k] for k in ("access_layouts", "access_kernels") if k in spec})
    return {"files": len(files), "docs": len(docs), "figs": len(figs)}


# -------------------------------------------------------------------- load_spec


def _read_doc(sdir: pathlib.Path, path: str):
    """A doc file's HTML (one final newline dropped, <!--#include figs/x.svg--> expanded), or None."""
    p = sdir / path
    if not p.is_file():
        return None
    text = p.read_text(encoding="utf-8")
    text = text[:-1] if text.endswith("\n") else text

    def include(m):
        q = (sdir / m.group(1)).resolve()
        if not q.is_relative_to(sdir.resolve()) or not q.is_file():
            return m.group(0)
        t = q.read_text(encoding="utf-8")
        return t[:-1] if t.endswith("\n") else t

    return re.sub(r"<!--#include\s+([^\s>]+)\s*-->", include, text)


def is_split(book_dir) -> bool:
    return (pathlib.Path(book_dir) / SPEC_DIR / "book.json").is_file()


def load_spec(book_dir) -> dict:
    """The spec the renderer reads (the one of an old spec.json): spec/ with snapshot.json and
    access.json, positions resolved against src/, what was left out filled in from the sources."""
    book_dir = pathlib.Path(book_dir)
    if not is_split(book_dir):
        return read_json(book_dir / "spec.json")
    sdir = book_dir / SPEC_DIR
    src_root, rels = book_sources(book_dir)
    ix = SourceIndex(src_root, rels)
    back = lambda obj: _map_strings(obj, lambda s: _strings_back(s, ix))  # noqa: E731
    book = back(read_json(sdir / "book.json"))
    shared = back(read_json(sdir / "shared.json")) if (sdir / "shared.json").is_file() else {}
    files = {}
    # by path: func_docs order decides which of two same-named defs in different files a call
    # elsewhere falls back to (cb_render global_funcs)
    for rel in sorted(rels):
        p = sdir / "files" / f"{rel}.json"
        if p.is_file():
            files[rel] = back(read_json(p))
    spec = {}
    for k in ("title", "hero_badge", "hero_desc"):
        if k in book:
            spec[k] = book[k]
    chapters = []
    for i, ch in enumerate(book.get("chapters") or [], 1):
        chapters.append({"id": f"ch{i}", "num": f"{i:02d}", **ch})
    spec["chapters"] = chapters
    order = _chapter_order(chapters)

    def node_old(n):
        out = {}
        at = n.get("at") or ""
        r = ix.resolve(at) if at else None
        defname = r[2] if r else None
        if "at" in n:
            out["at"] = ix.to_old(at)
        default = _bare(ix.span[(r[0], r[1])]["qname"]) if defname else None
        out["title"] = _title_join(n, default)
        if defname:
            doc = None if n.get("ref") else _read_doc(sdir, doc_file(r[0], defname))
        else:
            doc = _read_doc(sdir, f"docs/{n['id']}.html") if n.get("id") else None
        if doc is not None:
            out["doc"] = _strings_back(doc, ix)
        if n.get("children"):
            out["children"] = [node_old(c) for c in n["children"]]
        for k, v in n.items():
            if k not in _NODE_KEYS:
                out[k] = v
        return out

    if "roadmap" in book:
        spec["roadmap"] = [node_old(n) for n in book["roadmap"]]

    glossaries = [shared.get("params") or {}]
    func_docs, helpers = {}, []
    for rel, f in files.items():
        file_gloss = [f.get("params") or {}] + glossaries
        for name, e in (f.get("func_docs") or {}).items():
            line = ix.line_of.get((rel, name))
            if not line:
                continue  # check reports it
            span = ix.span[(rel, line)]
            fd = {"qname": e.get("qname", span["qname"]), "kind": e.get("kind", span["kind"])}
            fd["summary"] = e.get("summary", "")
            fd["params"] = build_params(ix.params(rel, line), e.get("params") or {}, file_gloss)
            for k, v in e.items():
                if k not in ("qname", "kind", "summary", "params", "helper"):
                    fd[k] = v
            key = f"{rel}::{line}"
            func_docs[key] = fd
            if e.get("helper"):
                note = fd["summary"] if e["helper"] is True else e["helper"]
                helpers.append(((order.get(rel, len(chapters)), rel, line), {"at": key, "note": note}))
    spec["helpers"] = [h for _, h in sorted(helpers, key=lambda x: x[0])]
    spec["block_notes"] = {rel: f["block_notes"] for rel, f in files.items() if f.get("block_notes")}
    inline = {}
    for rel, f in files.items():
        if f.get("inline_notes"):
            inline[rel] = [dict(n) for n in f["inline_notes"]]
    spec["inline_notes"] = inline
    spec["func_docs"] = func_docs
    spec["mod_docs"] = {rel: f["mod_doc"] for rel, f in files.items() if f.get("mod_doc")}
    spec["var_meta"] = {k: _var_full(v) for k, v in (shared.get("var_meta") or {}).items()}
    spec["file_var_overrides"] = {
        rel: {k: _var_full(v) for k, v in f["vars"].items()} for rel, f in files.items() if f.get("vars")
    }
    symbols = {}
    for name, sym in (shared.get("symbols") or {}).items():
        r = ix.resolve(sym["at"]) if sym.get("at") else None
        if r and r[2]:
            defaults = dict(_PROC_DEFAULTS, code=_bare(ix.span[(r[0], r[1])]["qname"]))
            full = {k: sym.get(k, d) for k, d in _PROC_DEFAULTS}
            full.update((k, v) for k, v in sym.items() if k not in ("tex", "space", "code", "at"))
            full["code"] = sym.get("code", defaults["code"])
            full["at"] = ix.to_old(sym["at"])
            sym = {k: v for k, v in full.items() if v is not None}
        symbols[name] = sym
    spec["symbols"] = symbols
    # \Call{name} of an algorithm without a symbol: the one def of that name (qualified, else bare)
    # gives its jump and tip
    texts = [n.get("doc") or "" for n in _walk_nodes(spec.get("roadmap"))]
    texts += [b.get("html") or "" for bs in spec["block_notes"].values() for b in bs]
    for name in sorted({m for t in texts for m in CALL_RE.findall(t)}):
        if name not in symbols:
            key = call_def(name, func_docs)
            if key:
                fd = func_docs[key]
                symbols[name] = {"tex": "", "space": "proc", "desc": plain_text(fd.get("summary"), 120), "code": fd["qname"], "at": key}
    spec["tv_layouts"] = shared.get("tv_layouts") or {}
    figs = sdir / "figs"
    if figs.is_dir():
        spec["layout_svgs"] = {p.stem: p.read_text(encoding="utf-8") for p in sorted(figs.glob("*.svg"))}
    for k in ("layout_files", "layout_rules"):
        if k in book:
            spec[k] = book[k]
    if book.get("token_refs"):
        spec["token_refs"] = []
        for rule in book["token_refs"]:
            rule = dict(rule)
            rel, sep, x = rule.get("ref", "").partition("::")
            if sep:
                x, _, k = x.partition("#")
                r = ix.resolve(f"{rel}::{x}")
                line = r[1] if r else x
                rule["ref"] = f"{rel}:{line}:{int(k) - 1 if k else 0}"
            spec["token_refs"].append(rule)
    snap = read_json(book_dir / "snapshot.json") if (book_dir / "snapshot.json").is_file() else {}
    for k in ("source", "package"):
        if snap.get(k):
            spec[k] = snap[k]
    ext = {p: dict(e) for p, e in (snap.get("ext") or {}).items()}
    if (sdir / "ext_zh.md").is_file():
        for p, text in parse_ext_zh((sdir / "ext_zh.md").read_text(encoding="utf-8")).items():
            if p in ext and text:
                first = re.split(r"\n[ \t]*\n", text, maxsplit=1)[0].strip()
                ext[p]["zh"] = first
                if first != text:
                    ext[p]["zh_full"] = text
    spec["ext_docs"] = ext
    if (book_dir / "access.json").is_file():
        spec.update(read_json(book_dir / "access.json"))
    if (sdir / "qa_threads.json").is_file():
        spec["qa_threads"] = read_json(sdir / "qa_threads.json")
    for k, v in book.items():
        if k not in spec and k not in ("roadmap", "token_refs"):
            spec[k] = v
    return spec


# ------------------------------------------------------------------ remap_lines


def line_map(old_lines, new_lines):
    """({old line: new line}, {old lines changed in place}) by difflib (1-based): unchanged lines,
    and the lines of a replaced run as long as its replacement, line by line."""
    m, changed = {}, set()
    sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal" or (tag == "replace" and i2 - i1 == j2 - j1):
            for k in range(i2 - i1):
                m[i1 + k + 1] = j1 + k + 1
                if tag == "replace":
                    changed.add(i1 + k + 1)
    return m, changed


def remap_lines(book_dir, old_src, new_src) -> list:
    """Move every line number in spec/ (positions "rel::123", notes' line, block notes' lines,
    conversations' places) from the sources in old_src to those in new_src. Returns what needs a
    look as [(spec file, rel, old line, "changed" | "deleted")]: a line changed in place moves to
    its new version; a deleted one keeps its number."""
    book_dir, old_src, new_src = pathlib.Path(book_dir), pathlib.Path(old_src), pathlib.Path(new_src)
    sdir = book_dir / SPEC_DIR
    _, old_rels = collect_python_files(old_src)
    new_rels = set(collect_python_files(new_src)[1])
    maps, changed = {}, {}
    for rel in old_rels:
        old = (old_src / rel).read_text(encoding="utf-8").splitlines()
        new = (new_src / rel).read_text(encoding="utf-8").splitlines() if rel in new_rels else []
        maps[rel], changed[rel] = line_map(old, new)
    lost = []

    def move(rel, n, where):
        if rel not in maps:
            return n
        if n in changed[rel]:
            lost.append((where, rel, n, "changed"))
        if n in maps[rel]:
            return maps[rel][n]
        lost.append((where, rel, n, "deleted"))
        return n

    rel_alt = "|".join(re.escape(r) for r in sorted(maps, key=len, reverse=True))
    pos_re = re.compile(rf"(?<![\w./-])({rel_alt})::(\d+)(?!\d)") if maps else None
    for p in sorted(sdir.rglob("*")):
        if not p.is_file() or p.suffix not in (".json", ".html", ".md"):
            continue
        where = p.relative_to(sdir).as_posix()
        text = p.read_text(encoding="utf-8")
        new = pos_re.sub(lambda m: f"{m.group(1)}::{move(m.group(1), int(m.group(2)), where)}", text) if pos_re else text
        rel = where[len("files/"):-len(".json")] if where.startswith("files/") and where.endswith(".json") else None
        if rel in maps or where == "qa_threads.json":
            data = json.loads(new)
            if rel in maps:
                for n in data.get("inline_notes") or []:
                    n["line"] = move(rel, n["line"], where)
                for b in data.get("block_notes") or []:
                    # a range keeps what is left of it: its first and last lines that still exist
                    a, z = b["lines"]
                    na = next((maps[rel][x] for x in range(a, z + 1) if x in maps[rel]), None)
                    nz = next((maps[rel][x] for x in range(z, a - 1, -1) if x in maps[rel]), None)
                    for x in (a, z) if a != z else (a,):
                        if x in changed[rel]:
                            lost.append((where, rel, x, "changed"))
                    if na is None:
                        lost.append((where, rel, a, "deleted"))
                    else:
                        if a not in maps[rel] or z not in maps[rel]:
                            lost.append((where, rel, a, "shrunk"))
                        b["lines"] = [na, nz]
            else:
                for t in data:
                    at = t.get("at") or {}
                    if at.get("rel") in maps and at.get("line"):
                        old_line = at["line"]
                        at["line"] = move(at["rel"], old_line, where)
                        if at["line"] != old_line:
                            t["loc"] = re.sub(
                                rf"(?<![\w./-]){re.escape(at['rel'])}:L(\d+)(?:-L(\d+))?",
                                lambda m: f"{at['rel']}:L{maps[at['rel']].get(int(m.group(1)), int(m.group(1)))}"
                                + (f"-L{maps[at['rel']].get(int(m.group(2)), int(m.group(2)))}" if m.group(2) else ""),
                                t.get("loc") or "",
                            )
            new = dump_json(data)
        if new != text:
            p.write_text(new, encoding="utf-8")
    return lost
