# SPDX-License-Identifier: MIT
"""cb_check.py — Every problem of a book's spec/ against its src/, at once.

    codebook.py check --book books/<name> [--file <rel>] [--all]

Errors make the exit code 1; warnings do not. By default each check prints its count per file and
its first 5 items; --file <rel> lists every item of one source file, --all every item. check only
reads: it never changes a file.
"""

import collections
import html
import html.parser
import pathlib
import re
import sys

from cb_spec import (
    CALL_RE,
    SPEC_DIR,
    SourceIndex,
    _walk_nodes,
    book_sources,
    build_params,
    call_def,
    doc_file,
    is_split,
    parse_ext_zh,
    read_json,
)

# check id -> what it is about (the summary line)
CHECKS = {
    "json": "JSON 读不进来（语法错误或重复 key）",
    "format": "字段的写法不对",
    "chapters": "章节与 src/ 的文件对不上",
    "summary": "def 没有 summary",
    "params": "参数没有说明（func_docs / 文件 params / shared params 都没有）",
    "func": "func_docs 的名字在源码里找不到",
    "mod_doc": "文件没有 mod_doc",
    "position": "位置找不到（文件、行号或 def）",
    "old": "旧写法的位置（rel:line）",
    "needle": "精注的 needle 不在它的 line 那一行",
    "block": "block note 的行范围不对",
    "note_ref": "引用的精注不存在",
    "tree": "导读树节点有问题",
    "doc": "设计说明文件有问题",
    "helper": "helper 出现在导读树上",
    "html": "HTML 标签没有闭合",
    "include": "<!--#include--> 的文件不存在",
    "sym": "\\v{id} 不在 symbols 里",
    "call": "\\Call{name} 既没有 symbol，也没有唯一的同名函数（显示时没有悬浮说明）",
    "tv": "[[tv:name]] 不在 tv_layouts 里",
    "fig": "变量的图名不在 tv_layouts 或 figs/ 里",
    "ext": "外部符号在 ext_zh.md 里没有一节",
    "ext_long": "长 docstring 的译文可能不全（中文不到英文的 1/4）",
    "ext_orphan": "ext_zh.md 里的节不对应任何外部符号",
}
STDLIB = set(getattr(sys, "stdlib_module_names", ())) | {"__future__"}
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "param"}
_OPTIONAL_END = {"p", "li", "dt", "dd", "tr", "td", "th", "thead", "tbody", "tfoot", "option", "colgroup", "rt", "rp"}


class Item:
    __slots__ = ("level", "check", "rel", "where", "msg")

    def __init__(self, level, check, rel, where, msg):
        self.level, self.check, self.rel, self.where, self.msg = level, check, rel, where, msg


class _Tags(html.parser.HTMLParser):
    """Unclosed and stray end tags of an HTML snippet (void elements and tags whose end may be
    left out are fine)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack, self.bad = [], []

    def handle_starttag(self, tag, attrs):
        if tag not in _VOID:
            self.stack.append((tag, self.getpos()[0]))

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        if not any(t == tag for t, _ in self.stack):
            self.bad.append(f"第 {self.getpos()[0]} 行多了 </{tag}>")
            return
        while self.stack:
            t, ln = self.stack.pop()
            if t == tag:
                break
            if t not in _OPTIONAL_END:
                self.bad.append(f"第 {ln} 行的 <{t}> 没有闭合（遇到 </{tag}>）")


def html_problems(text: str) -> list:
    p = _Tags()
    try:
        p.feed(text)
        p.close()
    except Exception as e:  # html.parser is lenient; anything it raises is worth a look
        return [str(e)]
    return p.bad + [f"第 {ln} 行的 <{t}> 没有闭合" for t, ln in p.stack if t not in _OPTIONAL_END]


def _strings(obj, path=""):
    """(json path, string) of every string value."""
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from _strings(v, f"{path}/{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from _strings(v, f"{path}[{i}]")


_ATTR_RE = re.compile(r'\bdata-(?:jump|f)="([^"]*)"')
_REF_RE = re.compile(r"\[\[([^\[\]]+)\]\]")
_VREF_RE = re.compile(r"\\v\{([^{}]+)\}")
_FUNC_DEF_RE = re.compile(r"\\(?:Function|Procedure)\{([^{}]+)\}")
_INCLUDE_RE = re.compile(r"<!--#include\s+([^\s>]+)\s*-->")


def check_book(book_dir) -> list:
    """Every problem of the book's spec/ as [Item]."""
    book_dir = pathlib.Path(book_dir)
    sdir = book_dir / SPEC_DIR
    items = []

    def add(level, check, rel, where, msg):
        items.append(Item(level, check, rel, where, msg))

    err = lambda *a: add("error", *a)  # noqa: E731
    warn = lambda *a: add("warning", *a)  # noqa: E731
    if not is_split(book_dir):
        err("format", None, str(sdir), "没有 spec/book.json（旧格式的书先 migrate）")
        return items
    if not (book_dir / "src").is_dir():
        err("format", None, str(book_dir / "src"), "没有 src/")
        return items
    src_root, rels = book_sources(book_dir)
    ix = SourceIndex(src_root, rels)

    def load(path, rel=None):
        try:
            return read_json(path)
        except ValueError as e:
            err("json", rel, path.relative_to(book_dir).as_posix(), str(e).split(": ", 1)[-1])
            return None

    book = load(sdir / "book.json") or {}
    shared = (load(sdir / "shared.json") if (sdir / "shared.json").is_file() else {}) or {}
    files = {}
    for p in sorted((sdir / "files").rglob("*.json")) if (sdir / "files").is_dir() else []:
        rel = p.relative_to(sdir / "files").as_posix()[: -len(".json")]
        if rel not in ix.relset:
            err("func", rel, f"spec/files/{rel}.json", "src/ 里没有这个文件（上游删除或改名？）")
            continue
        files[rel] = load(p, rel) or {}
    snap = (load(book_dir / "snapshot.json") if (book_dir / "snapshot.json").is_file() else {}) or {}
    docs = {}
    if (sdir / "docs").is_dir():
        for p in sorted((sdir / "docs").rglob("*.html")):
            docs[p.relative_to(sdir).as_posix()] = p.read_text(encoding="utf-8")
    figs = {p.stem for p in (sdir / "figs").glob("*")} if (sdir / "figs").is_dir() else set()
    symbols = shared.get("symbols") or {}
    tv_layouts = shared.get("tv_layouts") or {}
    glossary = shared.get("params") or {}

    # ---- coverage: chapters, func_docs, params, mod_doc
    chapter_files = [f for ch in book.get("chapters") or [] for f in ch.get("files") or []]
    for f, n in collections.Counter(chapter_files).items():
        if n > 1:
            err("chapters", f, "spec/book.json", f"{f} 出现在 {n} 个章节里")
        if f not in ix.relset:
            err("chapters", f, "spec/book.json", f"章节里的 {f} 不在 src/ 里")
    for rel in rels:
        if rel not in chapter_files:
            err("chapters", rel, "spec/book.json", f"{rel} 不在任何章节里")
    helper_defs = set()
    for rel in rels:
        f = files.get(rel, {})
        fds = f.get("func_docs") or {}
        if not isinstance(fds, dict):
            err("format", rel, f"spec/files/{rel}.json", "func_docs 要是 {限定名: {...}}")
            fds = {}
        gloss = [f.get("params") or {}, glossary]
        for name, e in fds.items():
            if (rel, name) not in ix.line_of:
                err("func", rel, f"spec/files/{rel}.json", f"func_docs[{name!r}]：{rel} 里没有这个 def（改名或删除了？）")
            if not isinstance(e, dict):
                err("format", rel, f"spec/files/{rel}.json", f"func_docs[{name!r}] 要是对象")
                continue
            for pn, pv in (e.get("params") or {}).items():
                if not (pv is None or isinstance(pv, str) or (isinstance(pv, list) and len(pv) == 2 and all(isinstance(x, str) for x in pv))):
                    err("format", rel, f"spec/files/{rel}.json", f"{name} 的参数 {pn}：要写成 \"含义\" 或 [\"类型\", \"含义\"]")
            if e.get("helper"):
                helper_defs.add((rel, name))
        for (r, line), name in sorted(ix.name_of.items(), key=lambda x: x[0][1]):
            if r != rel:
                continue
            e = fds.get(name) if isinstance(fds.get(name), dict) else {}
            where = f"{rel}:{line}"
            if not (e.get("summary") or "").strip():
                err("summary", rel, where, name)
            explicit = e.get("params") or {}
            documented = {p[0] for p in build_params(ix.params(rel, line), explicit, gloss)}
            for pn, _ in ix.params(rel, line) or []:
                if pn and pn not in ("self", "cls") and pn not in documented and not (pn in explicit and explicit[pn] is None):
                    err("params", rel, where, f"{name}({pn})")
        if not (f.get("mod_doc") or "").strip():
            warn("mod_doc", rel, f"spec/files/{rel}.json", rel)

    # ---- notes: needles, block ranges, variable entries
    notes_at = collections.Counter()
    for rel, f in files.items():
        lines = ix.lines(rel)
        for i, n in enumerate(f.get("inline_notes") or []):
            where = f"spec/files/{rel}.json inline_notes[{i}]"
            if not isinstance(n, dict) or not isinstance(n.get("line"), int) or not isinstance(n.get("needle"), str) \
                    or not isinstance(n.get("title"), str):
                err("format", rel, where, "精注要写成 {line, needle, title, body}")
                continue
            if not 1 <= n["line"] <= len(lines):
                err("position", rel, where, f"line {n['line']} 超出 {rel} 的 {len(lines)} 行")
            elif n["needle"] not in lines[n["line"] - 1]:
                err("needle", rel, f"{rel}:{n['line']}", f"「{n['title']}」的 needle {n['needle']!r} 不在这一行")
            notes_at[(rel, n["line"])] += 1
        for i, b in enumerate(f.get("block_notes") or []):
            ab = b.get("lines") if isinstance(b, dict) else None
            if not (isinstance(ab, list) and len(ab) == 2 and all(isinstance(x, int) for x in ab) and 1 <= ab[0] <= ab[1] <= len(lines)):
                err("block", rel, f"spec/files/{rel}.json block_notes[{i}]", f"lines {ab} 不是 {rel} 里的 [起, 止]（共 {len(lines)} 行）")
        for name, v in (f.get("vars") or {}).items():
            if not (isinstance(v, list) and len(v) in (3, 4)):
                err("format", rel, f"spec/files/{rel}.json vars[{name!r}]", "变量要写成 [类型, 形状, 含义] 或 [类型, 形状, 含义, 图]")
    for k in (book.get("func_deep_dives") or {}):  # old books: a deep dive is the first note of its def line
        rel, _, ln = k.rpartition("::")
        if ln.isdigit():
            notes_at[(rel, int(ln))] += 1
    for name, v in (shared.get("var_meta") or {}).items():
        if not (isinstance(v, list) and len(v) in (3, 4)):
            err("format", None, f"spec/shared.json var_meta[{name!r}]", "变量要写成 [类型, 形状, 含义] 或 [类型, 形状, 含义, 图]")
    for where, rel, vs in [("spec/shared.json var_meta", None, shared.get("var_meta") or {})] + [
        (f"spec/files/{r}.json vars", r, f.get("vars") or {}) for r, f in files.items()
    ]:
        for name, v in vs.items():
            if isinstance(v, list) and len(v) == 4 and v[3] and v[3] not in tv_layouts and v[3] not in figs:
                err("fig", rel, f"{where}[{name!r}]", f"图 {v[3]!r} 不在 tv_layouts 或 figs/ 里")

    # ---- positions: tree nodes, symbols, token refs, data-jump / data-f, [[...]] in every text
    def check_pos(at, rel_hint, where, note=False):
        """A position "rel", "rel::123(#k)" or "rel::Qname"; note: it names a note (#k: the k-th)."""
        rel, sep, x = at.partition("::")
        if rel not in ix.relset:
            err("position", rel_hint, where, f"{at}：{rel} 不在 src/ 里")
            return
        if not sep:
            return
        x, _, k = x.partition("#") if re.fullmatch(r"\d+#\d+", x) else (x, "", "")
        if x.isdigit():
            n = int(x)
            if not 1 <= n <= ix.nlines(rel):
                err("position", rel, where, f"{at}：超出 {rel} 的 {ix.nlines(rel)} 行")
                return
        elif (rel, x) in ix.line_of:
            n = ix.line_of[(rel, x)]
        else:
            err("position", rel, where, f"{at}：{rel} 里没有 def {x}")
            return
        if note and notes_at[(rel, n)] < int(k or 1):
            err("note_ref", rel, where, f"{at}：{rel} 第 {n} 行" + (f"没有第 {k} 条精注" if k else "没有精注"))

    texts = []  # (rel or None, where, text) of every string the page shows
    for p, s in _strings(book):
        texts.append((None, f"spec/book.json{p}", s))
    for p, s in _strings(shared):
        texts.append((None, f"spec/shared.json{p}", s))
    for rel, f in files.items():
        for p, s in _strings(f):
            texts.append((rel, f"spec/files/{rel}.json{p}", s))
    for path, t in docs.items():
        texts.append((None, f"spec/{path}", t))
    for rel, where, t in texts:
        for v in _ATTR_RE.findall(t):
            check_pos(html.unescape(v), rel, where)
        for raw in _REF_RE.findall(t):
            target = raw.split("|")[0].strip()
            if target.startswith("tv:"):
                if target[3:].strip() not in tv_layouts:
                    err("tv", rel, where, f"[[{target}]]")
            elif re.fullmatch(r"([^:]+):(\d+)(?::\d+)?", target) and target.split(":")[0] in ix.relset:
                err("old", rel, where, f"[[{target}]]：写成 [[rel::行号]]（:k 写成 #k+1）")
            elif "::" in target and target.partition("::")[0] in ix.relset:
                check_pos(target, rel, where, note=True)
        for vid in _VREF_RE.findall(t):
            if vid not in symbols:
                err("sym", rel, where, f"\\v{{{vid}}}")
        for inc in _INCLUDE_RE.findall(t):
            q = (sdir / inc).resolve()
            if not q.is_relative_to(sdir.resolve()) or not q.is_file():
                err("include", rel, where, inc)
    for i, rule in enumerate(book.get("token_refs") or []):
        ref = rule.get("ref", "")
        if re.fullmatch(r"([^:]+):(\d+)(?::\d+)?", ref):
            err("old", None, f"spec/book.json token_refs[{i}]", f"{ref}：写成 rel::行号（:k 写成 #k+1）")
        else:
            check_pos(ref, None, f"spec/book.json token_refs[{i}]", note=True)
    for name, sym in symbols.items():
        if isinstance(sym, dict) and sym.get("at"):
            check_pos(sym["at"], None, f"spec/shared.json symbols[{name!r}]")

    # ---- \Call: a symbol, the one def of that name, or a procedure an algorithm defines
    func_index = {}
    for rel, f in files.items():
        for name in f.get("func_docs") or {}:
            line = ix.line_of.get((rel, name))
            if line:
                func_index[f"{rel}::{line}"] = {"qname": ix.span[(rel, line)]["qname"]}
    defined = {m for _, _, t in texts for m in _FUNC_DEF_RE.findall(t)}
    seen_calls = set()
    for rel, where, t in texts:
        for name in CALL_RE.findall(t):
            if name not in symbols and name not in defined and name not in seen_calls and not call_def(name, func_index):
                seen_calls.add(name)
                warn("call", rel, where, f"\\Call{{{name}}}")

    # ---- the guided tree and its doc files
    want_docs = {}
    ids = collections.Counter()
    on_def = collections.defaultdict(list)
    for n in _walk_nodes(book.get("roadmap")):
        at = n.get("at") or ""
        where = f"spec/book.json roadmap {at or n.get('id') or n.get('name') or ''}".rstrip()
        r = ix.resolve(at) if at else None
        if at:
            check_pos(at, None, where)
        if r and r[2]:
            on_def[(r[0], r[2])].append(n)
            if not n.get("ref"):
                want_docs.setdefault(doc_file(r[0], r[2]), []).append(where)
            if (r[0], r[2]) in helper_defs:
                err("helper", r[0], where, f"{r[2]} 标了 helper，又在导读树上")
        else:
            if not n.get("id"):
                err("tree", None, where, "不在 def 上的节点要写 id（设计说明在 docs/<id>.html）")
            else:
                ids[n["id"]] += 1
                want_docs.setdefault(f"docs/{n['id']}.html", []).append(where)
        if not (n.get("title") or n.get("name") or (r and r[2])):
            err("tree", None, where, "节点没有 title")
    for i, n in ids.items():
        if n > 1:
            err("tree", None, "spec/book.json roadmap", f"id {i!r} 用了 {n} 次")
    for path, wheres in want_docs.items():
        if len(wheres) > 1 and path in docs:
            err("tree", None, f"spec/{path}", f"{len(wheres)} 个节点都读这份设计说明；只留一个，其余写 \"ref\": true")
    for path in docs:
        if path not in want_docs:
            err("doc", None, f"spec/{path}", "没有节点对应这份设计说明（def 改名、id 改了，或节点删了？）")
    for path, t in docs.items():
        for msg in html_problems(t):
            err("html", None, f"spec/{path}", msg)
    for rel, f in files.items():
        for i, b in enumerate(f.get("block_notes") or []):
            for msg in html_problems(b.get("html") or "") if isinstance(b, dict) else []:
                err("html", rel, f"spec/files/{rel}.json block_notes[{i}]", msg)

    # ---- external names: a section of ext_zh.md each; long docstrings translated in full
    ext = snap.get("ext") or {}
    zh = {}
    if (sdir / "ext_zh.md").is_file():
        try:
            zh = parse_ext_zh((sdir / "ext_zh.md").read_text(encoding="utf-8"))
        except ValueError as e:
            err("json", None, "spec/ext_zh.md", str(e))
    for p, e in ext.items():
        if "see" in e:
            continue
        text = zh.get(p, "")
        if not text:
            err("ext", None, f"spec/ext_zh.md ## {p}", "没有这一节（或是空的）")
            continue
        top = p.split(".")[0]
        doc = e.get("doc") or ""
        if top not in STDLIB and top != "torch" and len(doc) >= 200 and len(text) < len(doc) / 4:
            warn("ext_long", None, f"spec/ext_zh.md ## {p}", f"英文 {len(doc)} 字符，中文 {len(text)} 字")
    for p in zh:
        if p not in ext:
            warn("ext_orphan", None, f"spec/ext_zh.md ## {p}", "snapshot.json 里没有这个符号")
    return items


def print_report(book_dir, items, file=None, show_all=False, out=sys.stdout):
    """The report: errors then warnings, each check with its count per file and its first 5 items
    (every item for --file / --all)."""
    if file:
        items = [i for i in items if i.rel == file]
    errors = [i for i in items if i.level == "error"]
    warnings = [i for i in items if i.level == "warning"]
    print(f"check {book_dir}" + (f" --file {file}" if file else "") + f": {len(errors)} error, {len(warnings)} warning", file=out)
    for title, group in (("ERROR", errors), ("WARNING", warnings)):
        if not group:
            continue
        print(title, file=out)
        by_check = collections.defaultdict(list)
        for i in group:
            by_check[i.check].append(i)
        for check, its in by_check.items():
            per = collections.Counter(i.rel or i.where.split(" ")[0] for i in its)
            spread = ", ".join(f"{k} {n}" for k, n in per.most_common(4)) + (", …" if len(per) > 4 else "")
            print(f"  [{check}] {CHECKS.get(check, check)}: {len(its)}" + (f" — {spread}" if len(per) > 1 or not file else ""), file=out)
            shown = its if (file or show_all) else its[:5]
            for i in shown:
                print(f"    {i.where}: {i.msg}", file=out)
            if len(its) > len(shown):
                print(f"    … 还有 {len(its) - len(shown)} 条（--file <rel> 或 --all）", file=out)
    return len(errors)


def cmd_check(args):
    items = check_book(args.book)
    n = print_report(args.book, items, args.file, args.all)
    raise SystemExit(1 if n else 0)
