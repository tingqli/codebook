# SPDX-License-Identifier: MIT
"""cb_layout.py — Layout classes of SIMT kernel code (the 🎨 Layout background).

Each lane of a wave holds its own value of a variable; which element a lane holds is the
variable's layout. Variables connected by dataflow share a layout and form one class,
found without annotations:

- element-wise expressions, and loads / atomics (through their address), keep the class
  of their lane-dependent operands;
- an expression of a lane name (``rules["lane"]``) starts a class (a "birth");
- the cross-lane primitives in the rules cut the flow: a gather takes its index's class,
  the uniform ones give a wave-uniform value;
- a helper called once joins its parameters with the arguments; one called from several
  places is summarized per call.

Values that never depend on a lane name are wave-uniform ("U"). Each line is tinted by
the class of what it computes; lines with a lane-dependent cross-lane call are marked.
A book adds its own names and helpers with ``layout_rules`` in its spec.
"""

import ast
import collections
import io
import keyword
import tokenize

DEFAULT_RULES = {
    # names holding thread coordinates: every expression of one starts a layout
    "lane": ["lane", "tid", "tx"],
    # names that are wave-uniform whatever they are assigned from
    "uniform_names": ["wave", "warp"],
    # calls whose result is wave-uniform
    "uniform": ["readlane", "readfirstlane", "ballot", "wave_uniform_i32", "wave_uniform_i64"],
    # gathers: the result takes the layout of the index argument (its position)
    "gather": {"shuffle_idx": 1},
    # calls returning a tuple of (G)enerator / (U)niform values
    "tuple": {},
    # other cross-lane calls: marked on their lines, element-wise for the classes
    "cross": ["shuffle_xor", "shuffle_up", "shuffle_down", "gemm"],
}
# No red: red stripes mark the cross-lane lines. Consecutive entries (what nearby
# classes usually get) are far apart in hue.
PALETTE = ["#ff9e64", "#7aa2f7", "#9ece6a", "#bb9af7", "#e6c35c", "#3fd5c4", "#e27ee2", "#7dcfff"]
NEAR = 40  # classes whose tinted lines are this close never share a color


def merge_rules(extra=None):
    """DEFAULT_RULES extended by a book's ``layout_rules`` (lists add, dicts update)."""
    rules = {k: (dict(v) if isinstance(v, dict) else list(v)) for k, v in DEFAULT_RULES.items()}
    for k, v in (extra or {}).items():
        if isinstance(rules.get(k), dict):
            rules[k].update(v)
        else:
            rules[k] = list(dict.fromkeys(rules.get(k, []) + list(v)))
    return rules


def _fname(f):
    return f.id if isinstance(f, ast.Name) else getattr(f, "attr", None)


def _bnames(t):
    if isinstance(t, ast.Name):
        return [t.id]
    if isinstance(t, (ast.Tuple, ast.List)):
        return [n for e in t.elts for n in _bnames(e)]
    if isinstance(t, ast.Starred):
        return _bnames(t.value)
    return []


class _Scope:
    def __init__(self, node, qname, parent):
        self.node, self.qname, self.parent = node, qname, parent
        self.bound, self.defs, self.params = set(), {}, []


class FileLayout:
    """The layout classes of one source file (top-level functions and their closures)."""

    def __init__(self, src, rules):
        self.src = src
        self.lines = src.splitlines()
        self.tree = ast.parse(src)
        self.gen = set(rules["lane"])
        self.unames = set(rules["uniform_names"])
        self.sanit = set(rules["uniform"])
        self.gather = dict(rules["gather"])
        self.tuple = {k: tuple(v) for k, v in rules["tuple"].items()}
        self.crossfn = set(rules["cross"]) | self.sanit | set(self.gather)
        self.root = _Scope(self.tree, "", None)
        self.scopes = []
        self.edges = collections.defaultdict(set)  # node -> the nodes it is computed from
        self.calls = []  # (helper scope, argument contributions, target map, statement)
        self.cross = []  # (line, function name, dependencies, lane-name lines)
        self.birth_lines = collections.defaultdict(set)
        self.birth_text = {}
        self.assigned = collections.defaultdict(set)
        self.cur = None
        for st in self.tree.body:
            if isinstance(st, ast.FunctionDef):
                self.root.defs[st.name] = self._build(st, st.name, self.root)
                self.root.bound.add(st.name)
        for sc in list(self.root.defs.values()):
            self._process(sc)
        self._resolve_calls()
        self._classes()

    # ------------------------------------------------------------------ scopes
    def _build(self, fn, qname, parent):
        sc = _Scope(fn, qname, parent)
        self.scopes.append(sc)
        a = fn.args
        sc.params = [x.arg for x in a.posonlyargs + a.args + a.kwonlyargs]
        sc.bound.update(sc.params)
        if a.kwarg:
            sc.bound.add(a.kwarg.arg)

        def visit(body):
            for st in body:
                if isinstance(st, ast.FunctionDef):
                    sc.defs[st.name] = self._build(st, qname + "." + st.name, sc)
                    sc.bound.add(st.name)
                    continue
                if isinstance(st, ast.Assign):
                    for t in st.targets:
                        sc.bound.update(_bnames(t))
                elif isinstance(st, (ast.AugAssign, ast.AnnAssign, ast.For)):
                    sc.bound.update(_bnames(st.target))
                for n in ast.walk(st):
                    if isinstance(n, ast.comprehension):
                        sc.bound.update(_bnames(n.target))
                    elif isinstance(n, ast.withitem) and n.optional_vars is not None:
                        sc.bound.update(_bnames(n.optional_vars))
                for f in ("body", "orelse", "finalbody"):
                    sub = getattr(st, f, None)
                    if isinstance(sub, list):
                        visit(sub)
                for h in getattr(st, "handlers", None) or ():
                    visit(h.body)

        visit(fn.body)
        return sc

    def _lookup(self, sc, name):
        while sc is not None:
            if name in sc.bound:
                return sc
            sc = sc.parent
        return None

    def _var(self, sc, name):
        s = self._lookup(sc, name)
        if s is None or s is self.root or name in s.defs:
            return None
        return ("v", s.qname, name)

    def _helper(self, sc, f):
        if isinstance(f, ast.Name):
            s = self._lookup(sc, f.id)
            if s is not None and f.id in s.defs:
                return s.defs[f.id]
        return None

    # ------------------------------------------------------------------ dataflow
    def _text(self, st):
        if isinstance(st, (ast.If, ast.While, ast.For)):
            t = self.lines[st.lineno - 1].strip()
        else:
            t = " ".join((ast.get_source_segment(self.src, st) or "").split())
        return t if len(t) <= 110 else t[:107] + "..."

    def _birth(self, ln, glines, stmt=None):
        b = ("birth", ln)
        self.birth_lines[b] |= glines
        if b not in self.birth_text:
            self.birth_text[b] = self._text(stmt or self.cur)
        return b

    def _add_node(self, node, deps, glines, ctrl=(), name=None):
        ds = set(deps)
        for cd, cg, cl, before, cst in ctrl:
            if name in before:  # a real merge: the variable had a value before the branch
                ds |= cd
                if cg:
                    ds.add(self._birth(cl, cg, cst))
        if glines:
            ds.add(self._birth(self.cur.lineno, glines))
        self.edges[node] |= ds

    def _add(self, sc, names, deps, glines, ctrl):
        for nm in names:
            v = None if nm in self.gen or nm in self.unames else self._var(sc, nm)
            if v:
                self._add_node(v, deps, glines, ctrl, nm)
                self.assigned[sc.qname].add(nm)

    def _contrib(self, e, sc, ctrl):
        """(nodes, lines of lane names) that the value of expression ``e`` depends on."""
        deps, glines = set(), set()

        def walk(n):
            if n is None:
                return
            if isinstance(n, ast.Name):
                if n.id in self.gen:
                    glines.add(n.lineno)
                else:
                    v = self._var(sc, n.id)
                    if v:
                        deps.add(v)
                return
            if isinstance(n, ast.Call):
                f = n.func
                fn = _fname(f)
                if fn in self.crossfn:
                    sub = [self._contrib(a, sc, ctrl) for a in n.args]
                    if isinstance(f, ast.Attribute):
                        sub.append(self._contrib(f.value, sc, ctrl))
                    self.cross.append((
                        n.lineno, fn,
                        set().union(*(d for d, _ in sub)), set().union(*(g for _, g in sub)),
                    ))
                    if fn in self.sanit:
                        return
                    if fn in self.gather:
                        i = self.gather[fn]
                        if len(n.args) > i:
                            deps.update(sub[i][0])
                            glines.update(sub[i][1])
                        return
                    for d, g in sub:  # other cross-lane calls: element-wise here
                        deps.update(d)
                        glines.update(g)
                    for k in n.keywords:
                        walk(k.value)
                    return
                if fn in self.tuple:
                    glines.add(n.lineno)
                    return
                h = self._helper(sc, f)
                if h is not None:
                    node = ("call", n.lineno, n.col_offset)
                    args = [self._contrib(a, sc, ctrl) for a in n.args]
                    self.calls.append((h, args, [(node, None)], self.cur))
                    deps.add(node)
                    return
                if isinstance(f, ast.Attribute):
                    walk(f.value)
                for a in n.args:
                    walk(a)
                for k in n.keywords:
                    walk(k.value)
                return
            if isinstance(n, ast.Lambda):
                return
            if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp)):
                for g in n.generators:
                    d, gl = self._contrib(g.iter, sc, ctrl)
                    self._add(sc, _bnames(g.target), d, gl, ctrl)
                walk(n.elt)
                return
            for c in ast.iter_child_nodes(n):
                walk(c)

        walk(e)
        return deps, glines

    def _assign(self, sc, t, value, ctrl):
        if isinstance(t, (ast.Tuple, ast.List)) and isinstance(value, ast.Call):
            fn = _fname(value.func)
            if fn in self.tuple:
                for e, k in zip(t.elts, self.tuple[fn]):
                    if k == "G":
                        self.gen.update(_bnames(e))
                return
            h = self._helper(sc, value.func)
            if h is not None:
                tmap = [
                    (self._var(sc, nm), i)
                    for i, e in enumerate(t.elts)
                    for nm in _bnames(e)
                    if nm not in self.gen and nm not in self.unames and self._var(sc, nm)
                ]
                args = [self._contrib(a, sc, ctrl) for a in value.args]
                self.calls.append((h, args, tmap, self.cur))
                for nm in _bnames(t):
                    self.assigned[sc.qname].add(nm)
                return
        if (
            isinstance(t, (ast.Tuple, ast.List))
            and isinstance(value, (ast.Tuple, ast.List))
            and len(t.elts) == len(value.elts)
        ):
            for e, ve in zip(t.elts, value.elts):
                d, g = self._contrib(ve, sc, ctrl)
                self._add(sc, _bnames(e), d, g, ctrl)
            return
        d, g = self._contrib(value, sc, ctrl)
        self._add(sc, _bnames(t), d, g, ctrl)

    def _stmts(self, sc, body, ctrl):
        for st in body:
            self.cur = st
            if isinstance(st, ast.FunctionDef):
                self._process(sc.defs[st.name])
                continue
            if isinstance(st, ast.Assign):
                for t in st.targets:
                    self._assign(sc, t, st.value, ctrl)
            elif isinstance(st, ast.AnnAssign) and st.value is not None:
                self._assign(sc, st.target, st.value, ctrl)
            elif isinstance(st, ast.AugAssign):
                d, g = self._contrib(st.value, sc, ctrl)
                v = self._var(sc, _bnames(st.target)[0]) if _bnames(st.target) else None
                if v:
                    d.add(v)
                self._add(sc, _bnames(st.target), d, g, ctrl)
            elif isinstance(st, ast.Expr) and isinstance(st.value, ast.Call):
                f = st.value.func
                if (
                    isinstance(f, ast.Attribute)
                    and f.attr in ("append", "extend")
                    and isinstance(f.value, ast.Name)
                ):
                    d, g = self._contrib(st.value, sc, ctrl)
                    self._add(sc, [f.value.id], d, g, ctrl)
                else:
                    self._contrib(st.value, sc, ctrl)
            elif isinstance(st, ast.For):
                d, g = self._contrib(st.iter, sc, ctrl)
                self._add(sc, _bnames(st.target), d, g, ctrl)
                self._stmts(sc, st.body, ctrl)
                self._stmts(sc, st.orelse, ctrl)
            elif isinstance(st, (ast.If, ast.While)):
                d, g = self._contrib(st.test, sc, ctrl)
                c2 = ctrl + [(d, g, st.lineno, set(self.assigned[sc.qname]), st)]
                self._stmts(sc, st.body, c2)
                self._stmts(sc, st.orelse, c2)
            elif isinstance(st, ast.With):
                self._stmts(sc, st.body, ctrl)
            elif isinstance(st, ast.Try):
                for b in (st.body, st.orelse, st.finalbody):
                    self._stmts(sc, b, ctrl)
                for h in st.handlers:
                    self._stmts(sc, h.body, ctrl)
            elif isinstance(st, ast.Return) and st.value is not None:
                vals = st.value.elts if isinstance(st.value, ast.Tuple) else [st.value]
                for i, e in enumerate(vals):
                    d, g = self._contrib(e, sc, ctrl)
                    self._add_node(("ret", sc.qname, i if len(vals) > 1 else None), d, g)

    def _process(self, sc):
        self.assigned[sc.qname] |= set(sc.params)
        self._stmts(sc, sc.node.body, [])

    def _rets(self, h, i):
        return {
            n for n in list(self.edges)
            if n[0] == "ret" and n[1] == h.qname and (i is None or n[2] in (i, None))
        }

    def _summary(self, h, i):
        """What return value ``i`` of helper ``h`` depends on: ("param", index), births and
        variables of enclosing scopes."""
        out, seen, todo = set(), set(), list(self._rets(h, i))
        while todo:
            n = todo.pop()
            if n in seen:
                continue
            seen.add(n)
            if n[0] == "v" and n[1] == h.qname and n[2] in h.params:
                out.add(("param", h.params.index(n[2])))
                continue
            inside = n[0] in ("v", "ret") and (n[1] == h.qname or n[1].startswith(h.qname + "."))
            if n[0] == "birth" or (n[0] == "v" and not inside):
                out.add(n)
                continue
            todo.extend(self.edges.get(n, ()))
        return out

    def _resolve_calls(self):
        ncall = collections.Counter(h.qname for h, *_ in self.calls)
        for _ in range(3):  # calls inside helpers are resolved by the later rounds
            for h, args, tmap, st in self.calls:
                self.cur = st
                if ncall[h.qname] == 1:
                    for j, p in enumerate(h.params):
                        if p not in self.gen and p not in self.unames and j < len(args):
                            self._add_node(("v", h.qname, p), args[j][0], args[j][1])
                    for t, i in tmap:
                        self._add_node(t, self._rets(h, i), set())
                else:
                    for t, i in tmap:
                        d, g = set(), set()
                        for s in self._summary(h, i):
                            if s[0] == "param":
                                if s[1] < len(args):
                                    d |= args[s[1]][0]
                                    g |= args[s[1]][1]
                            else:
                                d.add(s)
                        self._add_node(t, d, g)

    # ------------------------------------------------------------------ classes
    def _classes(self):
        dep = {n for n in self.birth_lines}
        changed = True
        while changed:
            changed = False
            for n, ds in self.edges.items():
                if n not in dep and ds & dep:
                    dep.add(n)
                    changed = True
        self.dep = dep
        par = {}

        def find(x):
            par.setdefault(x, x)
            while par[x] != x:
                par[x] = par[par[x]]
                x = par[x]
            return x

        for n, ds in self.edges.items():
            if n in dep:
                for d in ds & dep:
                    par[find(n)] = find(d)
        self.find = find

    def _scope_at(self, line):
        best = self.root
        for sc in self.scopes:
            if sc.node.lineno <= line <= sc.node.end_lineno:
                if best is self.root or sc.node.lineno >= best.node.lineno:
                    best = sc
        return best

    def _roots_in(self, e, sc):
        """Class roots of the lane-dependent names in ``e`` (none inside the uniform
        primitives; of a gather only its index)."""
        out = []

        def walk(n):
            if n is None or isinstance(n, ast.Lambda):
                return
            if isinstance(n, ast.Name):
                v = None if n.id in self.gen else self._var(sc, n.id)
                if v in self.dep and self.find(v) not in out:
                    out.append(self.find(v))
                return
            if isinstance(n, ast.Call):
                fn = _fname(n.func)
                if fn in self.sanit:
                    return
                if fn in self.gather:
                    if len(n.args) > self.gather[fn]:
                        walk(n.args[self.gather[fn]])
                    return
            for c in ast.iter_child_nodes(n):
                walk(c)

        walk(e)
        return out

    def line_roots(self):
        """{line: [class roots]}: what each statement computes (its targets, else its
        lane-dependent operands) on all of its lines; compound statements: the header."""
        res = {}

        def put(lines, roots):
            for ln in lines:
                lst = res.setdefault(ln, [])
                lst.extend(r for r in roots if r not in lst)

        def targets(sc, names):
            out = []
            for nm in names:
                v = None if nm in self.gen else self._var(sc, nm)
                if v in self.dep and self.find(v) not in out:
                    out.append(self.find(v))
            return out

        def visit(sc, body):
            for st in body:
                if isinstance(st, ast.FunctionDef):
                    visit(sc.defs[st.name], st.body)
                elif isinstance(st, (ast.If, ast.While)):
                    put(range(st.lineno, st.test.end_lineno + 1), self._roots_in(st.test, sc))
                    visit(sc, st.body)
                    visit(sc, st.orelse)
                elif isinstance(st, ast.For):
                    roots = targets(sc, _bnames(st.target)) or self._roots_in(st.iter, sc)
                    put(range(st.lineno, st.iter.end_lineno + 1), roots)
                    visit(sc, st.body)
                    visit(sc, st.orelse)
                elif isinstance(st, ast.With):
                    visit(sc, st.body)
                elif isinstance(st, ast.Try):
                    for b in (st.body, st.orelse, st.finalbody):
                        visit(sc, b)
                    for h in st.handlers:
                        visit(sc, h.body)
                elif not isinstance(st, ast.ClassDef):
                    if isinstance(st, ast.Assign):
                        names = [n for t in st.targets for n in _bnames(t)]
                        roots = targets(sc, names) or self._roots_in(st.value, sc)
                    elif isinstance(st, (ast.AugAssign, ast.AnnAssign)):
                        roots = targets(sc, _bnames(st.target)) or self._roots_in(st.value, sc)
                    elif isinstance(st, ast.Return):
                        roots = list(dict.fromkeys(
                            self.find(n) for n in self.edges
                            if n[0] == "ret" and n[1] == sc.qname and n in self.dep
                        ))
                    elif isinstance(st, ast.Expr):
                        f = getattr(st.value, "func", None)
                        mut = (
                            isinstance(f, ast.Attribute)
                            and f.attr in ("append", "extend")
                            and isinstance(f.value, ast.Name)
                        )
                        roots = (mut and targets(sc, [f.value.id])) or self._roots_in(st.value, sc)
                    else:
                        roots = []
                    put(range(st.lineno, st.end_lineno + 1), roots)

        for sc in self.root.defs.values():
            visit(sc, sc.node.body)
        return res

    def tokens(self):
        """[(line, col, name, kind)] of the variable names, kind: a class root, "U" or "G"."""
        out = []
        toks = list(tokenize.generate_tokens(io.StringIO(self.src).readline))
        skip = (tokenize.NL, tokenize.NEWLINE, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT)
        sig = [t for t in toks if t.type not in skip]
        depth = 0
        for k, tk in enumerate(sig):
            if tk.type == tokenize.OP and tk.string in "([{":
                depth += 1
            elif tk.type == tokenize.OP and tk.string in ")]}":
                depth -= 1
            if tk.type != tokenize.NAME or keyword.iskeyword(tk.string):
                continue
            prev = sig[k - 1].string if k else ""
            nxt = sig[k + 1].string if k + 1 < len(sig) else ""
            if prev in (".", "def", "class") or (depth > 0 and nxt == "="):
                continue  # attributes, definitions, keyword arguments
            line, col = tk.start
            name = tk.string
            if name in self.gen:
                out.append((line, col, name, "G"))
                continue
            v = self._var(self._scope_at(line), name)
            if v is None:
                continue
            out.append((line, col, name, self.find(v) if v in self.dep else "U"))
        return out


def _short(qname):
    return qname.split(".kernel.", 1)[1] if ".kernel." in qname else qname.split(".")[-1]


def collect_layout(src_root, rels, rules=None):
    """Layout classes of the files ``rels`` under ``src_root`` (``rules``: a book's
    ``layout_rules``). Returns (tok {(rel, line, name): label | "U" | "G"},
    marks {(rel, line): {"birth": label, "cross": True}}, xtok {(rel, line, function)},
    info {label: {rel, color, members, births}}, lines {(rel, line): [labels]})."""
    rules = merge_rules(rules)
    tok, marks, xtok, info, lines = {}, {}, set(), {}, {}
    n = 0
    near = {}  # label -> labels with tinted lines within NEAR lines
    for rel in rels:
        try:
            fl = FileLayout((src_root / rel).read_text(encoding="utf-8"), rules)
        except Exception as exc:  # a construct the analysis does not model
            print(f"layout: skipped {rel}: {type(exc).__name__}: {exc}")
            continue
        label = {}
        for line, col, name, kind in fl.tokens():
            if kind in ("U", "G"):
                tok[(rel, line, name)] = kind
                continue
            if kind not in label:
                n += 1
                label[kind] = str(n)
            tok[(rel, line, name)] = label[kind]
        members = collections.defaultdict(lambda: collections.defaultdict(set))
        first_line = {sc.qname: sc.node.lineno for sc in fl.scopes}
        for node in sorted((n for n in fl.dep if n[0] == "v"), key=lambda n: first_line.get(n[1], 0)):
            if fl.find(node) in label:
                members[label[fl.find(node)]][_short(node[1])].add(node[2])
        births = collections.defaultdict(list)
        for b, glines in sorted(fl.birth_lines.items(), key=lambda kv: kv[0][1]):
            lab = label.get(fl.find(b))
            if lab is None:
                continue
            births[lab].append([rel, min(glines), fl.birth_text[b]])
            for gl in glines:
                marks.setdefault((rel, gl), {}).setdefault("birth", lab)
        for line, fname, deps, glines in fl.cross:
            if glines or deps & fl.dep:
                marks.setdefault((rel, line), {})["cross"] = True
                xtok.add((rel, line, fname))
        tinted = []
        for line, roots in fl.line_roots().items():
            labs = [label[r] for r in roots if r in label]
            if labs:
                lines[(rel, line)] = labs
                tinted.extend((line, lab) for lab in labs)
        tinted.sort()
        for i, (ln, lab) in enumerate(tinted):
            near.setdefault(lab, set())
            j = i - 1
            while j >= 0 and ln - tinted[j][0] <= NEAR:
                if tinted[j][1] != lab:
                    near[lab].add(tinted[j][1])
                    near.setdefault(tinted[j][1], set()).add(lab)
                j -= 1
        for root, lab in label.items():
            info[lab] = {
                "rel": rel,
                "members": [[s, sorted(v)] for s, v in members[lab].items()],
                "births": births[lab],
            }
    # colors cycle through the palette; a class never takes the color of a near class
    ptr = 0
    for lab in sorted(info, key=int):
        used = {info[o]["color"] for o in near.get(lab, ()) if "color" in info.get(o, {})}
        free = [(ptr + j) % len(PALETTE) for j in range(len(PALETTE))
                if PALETTE[(ptr + j) % len(PALETTE)] not in used]
        pick = free[0] if free else ptr
        info[lab]["color"] = PALETTE[pick]
        ptr = (pick + 1) % len(PALETTE)
    return tok, marks, xtok, info, lines
