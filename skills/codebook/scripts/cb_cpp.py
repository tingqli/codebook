# SPDX-License-Identifier: MIT
"""cb_cpp.py — C, C++ and HIP sources in a codebook.

No compiler: a lexer and a brace-matching scan find what a book needs from a file — its defs
(functions, methods, classes / structs / unions / enums) with their line spans, parameters and
the comment above them, its #include runs and its namespace-scope constants (const, constexpr,
object-like #define) — and a per-line token pattern colors the code. Preprocessor lines are
skipped whole, so both branches of an #if are read (they must each balance their braces).
"""

import pathlib
import re

CPP_EXTS = {".c", ".cc", ".cpp", ".cxx", ".h", ".hh", ".hpp", ".hxx", ".cu", ".cuh", ".hip", ".inl"}


def is_cpp(rel) -> bool:
    return pathlib.PurePosixPath(str(rel)).suffix.lower() in CPP_EXTS


CPP_KEYWORDS = {
    "alignas", "alignof", "asm", "auto", "bool", "break", "case", "catch", "char", "char8_t",
    "char16_t", "char32_t", "class", "const", "consteval", "constexpr", "constinit", "const_cast",
    "continue", "decltype", "default", "delete", "do", "double", "dynamic_cast", "else", "enum",
    "explicit", "export", "extern", "float", "for", "friend", "goto", "if", "inline", "int", "long",
    "mutable", "namespace", "new", "noexcept", "operator", "private", "protected", "public",
    "register", "reinterpret_cast", "requires", "return", "short", "signed", "sizeof", "static",
    "static_assert", "static_cast", "struct", "switch", "template", "thread_local", "throw", "try",
    "typedef", "typeid", "typename", "union", "unsigned", "using", "virtual", "void", "volatile",
    "wchar_t", "while",
    # CUDA / HIP
    "__global__", "__device__", "__host__", "__shared__", "__constant__", "__forceinline__",
    "__launch_bounds__", "__restrict__",
}
CPP_CONSTANTS = {"true", "false", "nullptr", "NULL", "this"}

# One line of code for coloring (cb_render's highlight_line): the groups of cb_ast.TOKEN_RE, a
# preprocessor directive in "decorator", and "comment_open" for a /* the line does not close
# (the lines after it stay comment up to its */)
CPP_TOKEN_RE = re.compile(
    r"(?P<comment>//.*|/\*.*?\*/)"
    r"|(?P<comment_open>/\*.*)"
    r"|(?P<decorator>^\s*#\s*[A-Za-z_]\w*)"
    r'|(?P<string>(?:u8|[uUL])?"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])+\'|(?<=include)\s*<[^<>]*>)'
    r"|(?P<number>\b(?:0[xX][0-9a-fA-F']+|\d[\d']*(?:\.\d*)?(?:[eE][+-]?\d+)?)[uUlLfF]*\b)"
    r"|(?P<ident>\b[A-Za-z_]\w*\b)"
)

_LEX = re.compile(
    r"(?P<nl>\n)|(?P<ws>[ \t\r\f\v]+)"
    r"|(?P<lc>//[^\n]*)|(?P<bc>/\*.*?\*/)"
    r'|(?P<str>(?:u8|[uUL])?R"(?P<dl>[^()\\\s]{0,16})\(.*?\)(?P=dl)"'
    r'|(?:u8|[uUL])?"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\')'
    r"|(?P<num>\.?\d(?:[\w.']|[eEpP][+-])*)"
    r"|(?P<id>[A-Za-z_]\w*)"
    r"|(?P<op>::|->|\.\.\.|\S)",
    re.S,
)
_PP_START = re.compile(r"[ \t]*#")

# a name before "(" that is not a function's: attributes, operators on types, control statements
NON_FUNC = {
    "alignas", "alignof", "decltype", "sizeof", "noexcept", "__attribute__", "__declspec",
    "__launch_bounds__", "static_assert", "throw", "if", "for", "while", "switch", "catch", "return",
    "typeid", "requires", "defined", "_Pragma",
}
CLASS_KEYS = {"class", "struct", "union", "enum"}
ACCESS = {"public", "private", "protected"}


class Tok:
    __slots__ = ("kind", "text", "line", "col", "pos")

    def __init__(self, kind, text, line, col, pos):
        self.kind, self.text, self.line, self.col, self.pos = kind, text, line, col, pos


def _lex(text):
    """-> (tokens, comments [(first line, last line, text)], preprocessor lines [(first, last, text)])."""
    toks, comments, pps = [], [], []
    pos, line, bol, at_bol, n = 0, 1, 0, True, len(text)
    while pos < n:
        if at_bol and _PP_START.match(text, pos):
            # a preprocessor line with its backslash continuations, skipped whole
            first, end = line, pos
            while True:
                e = text.find("\n", end)
                e = n if e < 0 else e
                if text[end:e].rstrip().endswith("\\") and e < n:
                    end, line = e + 1, line + 1
                    continue
                end = e
                break
            pps.append((first, line, text[pos:end]))
            pos, at_bol = end, False
            continue
        m = _LEX.match(text, pos)
        kind, s = m.lastgroup, m.group()
        if kind == "nl":
            line, bol, at_bol = line + 1, m.end(), True
        elif kind != "ws":
            if kind in ("lc", "bc"):
                comments.append((line, line + s.count("\n"), s))
            else:
                toks.append(Tok("str" if kind == "dl" else kind, s, line, pos - bol, pos))
            if "\n" in s:
                line += s.count("\n")
                bol = pos + s.rfind("\n") + 1
            at_bol = False
        pos = m.end()
    return toks, comments, pps


def _strip_template(h):
    """The head without its leading template <...> clauses."""
    k = 0
    while k < len(h) and h[k].text == "template" and k + 1 < len(h) and h[k + 1].text == "<":
        depth, k = 0, k + 1
        while k < len(h):
            if h[k].text == "<":
                depth += 1
            elif h[k].text == ">":
                depth -= 1
                if depth == 0:
                    break
            elif h[k].text == ">>":
                depth -= 2
                if depth <= 0:
                    break
            k += 1
        k += 1
    return h[k:]


def _drop_macro_calls(h):
    """The head without the function-like macro invocations it starts with ("FOO(a, b)" lines
    with no ";" after them, as macro-generated definitions are written), which would otherwise
    pass for the name of the function that follows them."""
    while len(h) > 3 and h[0].kind == "id" and re.fullmatch(r"[A-Z_][A-Z0-9_]*", h[0].text) and h[1].text == "(":
        depth, j = 0, 1
        while j < len(h):
            depth += (h[j].text == "(") - (h[j].text == ")")
            if depth == 0:
                break
            j += 1
        if j + 1 >= len(h) or h[j + 1].kind != "id" or h[j + 1].text in ("const", "noexcept", "override", "final", "throw"):
            break
        h = h[j + 1:]
    return h


def _groups(h):
    """Top-level (...) groups of a head: [(open index, close index)]."""
    out, depth, start = [], 0, 0
    for j, t in enumerate(h):
        if t.text == "(":
            if depth == 0:
                start = j
            depth += 1
        elif t.text == ")" and depth:
            depth -= 1
            if depth == 0:
                out.append((start, j))
    return out


def _top_level_eq(h):
    depth = 0
    for t in h:
        if t.text in "([":
            depth += 1
        elif t.text in ")]":
            depth -= 1
        elif t.text == "=" and depth == 0:
            return True
    return False


def _class_def(h):
    """(name or None, class key index) when the head opens a class / struct / union / enum."""
    depth = 0
    for j, t in enumerate(h):
        if t.text in "([":
            depth += 1
        elif t.text in ")]":
            depth -= 1
        elif depth == 0 and t.text in CLASS_KEYS:
            k = j + 1
            if t.text == "enum" and k < len(h) and h[k].text in ("class", "struct"):
                k += 1
            # attributes between the key and the name
            while k < len(h) and h[k].text in ("alignas", "__attribute__", "__declspec"):
                k += 1
                if k < len(h) and h[k].text == "(":
                    d = 0
                    while k < len(h):
                        d += h[k].text == "("
                        d -= h[k].text == ")"
                        k += 1
                        if d == 0:
                            break
            if k >= len(h) or h[k].text == ":":
                return None, j  # anonymous
            if h[k].kind != "id":
                return False, j
            name = h[k].text
            if k + 1 >= len(h) or h[k + 1].text in (":", "final", "<"):
                return name, j
            return False, j  # "struct X* f(...)": a function returning a struct
    return False, -1


def _func_def(h):
    """(name token index, name, params (open, close)) when the head is a function's signature."""
    for o, c in _groups(h):
        p = o - 1
        if p < 0:
            continue
        prev = h[p]
        if prev.kind == "id" and prev.text not in NON_FUNC and prev.text not in CPP_KEYWORDS - {"operator"}:
            if prev.text == "operator":
                continue
            name = ("~" if p >= 1 and h[p - 1].text == "~" else "") + prev.text
            return p, name, (o, c)
        if prev.text in (">", ">>"):
            # name<template args>(...): an explicit specialization or a call-like template name
            depth, q = 0, p
            while q >= 0:
                tx = h[q].text
                depth += 2 if tx == ">>" else 1 if tx == ">" else -1 if tx == "<" else 0
                if depth == 0:
                    break
                q -= 1
            if q >= 1 and h[q - 1].kind == "id" and h[q - 1].text not in NON_FUNC and h[q - 1].text not in CPP_KEYWORDS:
                return q - 1, h[q - 1].text, (o, c)
        if prev.text == ")":
            # operator()(...): the group before is "()" after "operator"
            q = [g for g in _groups(h) if g[1] == p]
            if q and q[0][0] >= 1 and h[q[0][0] - 1].text == "operator":
                return q[0][0] - 1, "operator()", (o, c)
        if p >= 1 and h[p - 1].text == "operator":
            return p - 1, "operator" + prev.text, (o, c)
    return None


def _qualifier(h, p):
    """The "A::B::" before the name at index p."""
    parts, k = [], p - 1
    if k >= 0 and h[k].text == "~":
        k -= 1
    while k >= 1 and h[k].text == "::" and h[k - 1].kind == "id":
        parts.insert(0, h[k - 1].text)
        k -= 2
    return "::".join(parts)


def _params(text, h, o, c):
    """[[name, type]] of a parameter list h[o..c]."""
    out, cur, depth = [], [], 0
    for t in h[o + 1:c]:
        if t.text in ("(", "<", "[", "{"):
            depth += 1
        elif t.text in (")", ">", "]", "}"):
            depth -= 1
        if t.text == "," and depth == 0:
            out.append(cur)
            cur = []
        else:
            cur.append(t)
    if cur:
        out.append(cur)
    res = []
    for toks in out:
        eq = next((j for j, t in enumerate(toks) if t.text == "="), len(toks))
        toks = toks[:eq]
        # a leading attribute ([[maybe_unused]]) is not part of the type
        while len(toks) > 1 and toks[0].text == "[" and toks[1].text == "[":
            close = next((j for j in range(2, len(toks) - 1) if toks[j].text == "]" and toks[j + 1].text == "]"), None)
            if close is None:
                break
            toks = toks[close + 2:]
        if not toks or [t.text for t in toks] == ["void"]:
            continue
        last = toks[-1]
        # the name: alone in a parenthesized declarator (T (&name)[N], T (*name)(...)), else the
        # identifier before any array bounds (T name[N])
        name_i = next((j + 2 for j in range(1, len(toks) - 3) if toks[j].text == "("
                       and toks[j + 1].text in ("&", "*", "&&") and toks[j + 2].kind == "id"
                       and toks[j + 3].text == ")"), None)
        if name_i is None:
            k = len(toks)
            while k > 1 and toks[k - 1].text == "]":
                depth, j = 0, k - 1
                while j > 0:
                    depth += (toks[j].text == "]") - (toks[j].text == "[")
                    if depth == 0:
                        break
                    j -= 1
                k = j
            if k >= 2 and toks[k - 1].kind == "id" and toks[k - 2].text != "::":
                name_i = k - 1
        if name_i is not None:
            nm = toks[name_i]
            ty = text[toks[0].pos:nm.pos] + text[nm.pos + len(nm.text):last.pos + len(last.text)]
            res.append([nm.text, " ".join(ty.split()), nm.line])
        else:
            ty = text[toks[0].pos:last.pos + len(last.text)]
            res.append(["", " ".join(ty.split()), last.line])
    return res


def _doc_above(comments_by_end, start, lines):
    """The comment block that ends right above line start (comments that begin their line)."""
    out, ln = [], start - 1
    while ln in comments_by_end:
        first, body = comments_by_end[ln]
        if not (0 < first <= len(lines) and lines[first - 1].lstrip().startswith(("//", "/*"))):
            break
        out.insert(0, body)
        ln = first - 1
    text = "\n".join(out)
    text = re.sub(r"^\s*(//+!?|/\*+!?|\*+/|\*(?!/))", "", text, flags=re.M)
    text = text.replace("*/", "")
    text = re.sub(r"[-=*]{4,}", " ", text)  # rules of a banner comment
    return " ".join(text.split())


def scan(text: str) -> dict:
    """The structure of one C / C++ / HIP file:
      defs: [{name, qname, kind ("def" | "class"), start (first line of the declaration), line (the
             name's line), col, colend (the name's columns there), head (the line of its "{"),
             end (the line of its "}"), parent (index of the enclosing class or None), args
             [[name, type, line]], doc (the comment above it)}]
      includes: [(first line, last line)] of runs of #include lines
      consts: {name: {type, value, line, comment}} of namespace- and class-scope const / constexpr
              values and object-like #defines
      params: {name: [lines]} where function parameters are declared
    """
    toks, comments, pps = _lex(text)
    lines = text.splitlines()
    comments_by_end = {}
    for first, last, body in comments:
        if last not in comments_by_end:
            comments_by_end[last] = (first, body)
    defs, stack, head, consts, params = [], [], [], {}, {}
    in_func = 0

    def prefix():
        return "::".join(s["name"] for s in stack if s["t"] in ("ns", "class") and s.get("name"))

    def enclosing_class():
        for s in reversed(stack):
            if s["t"] == "class":
                return s.get("def")
            if s["t"] == "ns":
                return None
        return None

    def record_const(h):
        if not h or not _top_level_eq(h):
            return
        words = [t.text for t in h]
        if "const" not in words and "constexpr" not in words:
            return
        eq = words.index("=")
        if eq < 2 or h[eq - 1].kind != "id" or "(" in words[:eq] or "operator" in words[:eq]:
            return
        name_tok = h[eq - 1]
        name = name_tok.text
        first = next((t for t in h[: eq - 1] if t.text not in ("inline", "static", "extern")), name_tok)
        ty = " ".join(text[first.pos:name_tok.pos].split())
        end = h[-1].pos + len(h[-1].text)
        value = " ".join(text[h[eq].pos + 1:end].split())
        line = name_tok.line
        if name not in consts:
            consts[name] = {"type": ty, "value": value[:120], "line": line, "comment": _comment_for(line)}

    def _comment_for(line):
        src = lines[line - 1] if 0 < line <= len(lines) else ""
        m = re.search(r"//\s*(.*)$", src)
        if m and m.group(1).strip():
            return m.group(1).strip()[:220]
        return _doc_above(comments_by_end, line, lines)[:220]

    k = 0
    while k < len(toks):
        t = toks[k]
        x = t.text
        if in_func:
            if x == "{":
                stack.append({"t": "block"})
            elif x == "}" and stack:
                s = stack.pop()
                if s["t"] == "func":
                    in_func -= 1
                    defs[s["def"]]["end"] = t.line
            k += 1
            continue
        if x == ";":
            if not stack or stack[-1]["t"] in ("ns", "class", "extern"):
                record_const(head)
            head = []
        elif x == ":" and len(head) == 1 and head[0].text in ACCESS:
            head = []
        elif x == "{":
            head = _drop_macro_calls(head)
            h = _strip_template(head)
            words = [tok.text for tok in h]
            entry = {"t": "init"}
            if "namespace" in words:
                j = words.index("namespace")
                name = "::".join(tok.text for tok in h[j + 1:] if tok.kind == "id")
                entry = {"t": "ns", "name": name}
            elif words[:1] == ["extern"] and len(h) > 1 and h[1].kind == "str":
                entry = {"t": "extern"}
            elif h and not _top_level_eq(h) and not (h[-1].kind == "id" and ":" in words and _func_def(h)):
                cname, ck = _class_def(h)
                fn = _func_def(h) if cname is False else None
                start = (head[0].line if head else t.line)
                if cname is not False:
                    entry = {"t": "class", "name": cname}
                    if cname:
                        name_tok = next(tok for tok in h[ck + 1:] if tok.text == cname)
                        d = {
                            "name": cname, "qname": "::".join(p for p in (prefix(), cname) if p), "kind": "class",
                            "start": start, "line": name_tok.line, "col": name_tok.col,
                            "colend": name_tok.col + len(cname), "head": t.line, "end": t.line,
                            "parent": enclosing_class(), "args": [], "typedef": "typedef" in words,
                            "doc": _doc_above(comments_by_end, start, lines),
                        }
                        defs.append(d)
                        entry["def"] = len(defs) - 1
                elif fn:
                    p, name, (o, c) = fn
                    qual = _qualifier(h, p)
                    name_tok = h[p]
                    full = "::".join(x for x in (prefix(), qual, name) if x)
                    args = _params(text, h, o, c)
                    for an, _, al in args:
                        if an:
                            params.setdefault(an, []).append(al)
                    d = {
                        "name": name, "qname": full, "kind": "def", "start": start, "line": name_tok.line,
                        "col": name_tok.col, "colend": name_tok.col + len(name_tok.text), "head": t.line,
                        "end": t.line, "parent": enclosing_class(), "args": [[a, b] for a, b, _ in args],
                        "doc": _doc_above(comments_by_end, start, lines),
                    }
                    defs.append(d)
                    entry = {"t": "func", "def": len(defs) - 1}
                    in_func += 1
            stack.append(entry)
            if entry["t"] != "init":
                head = []
        elif x == "}":
            s = stack.pop() if stack else {"t": "ns"}
            if s["t"] == "class" and s.get("def") is not None:
                d = defs[s["def"]]
                d["end"] = t.line
                if d.get("typedef") and k + 1 < len(toks) and toks[k + 1].kind == "id":
                    # typedef struct TAG {...} NAME: the code names it NAME
                    alias = toks[k + 1].text
                    d["qname"] = "::".join(p for p in (d["qname"].rpartition("::")[0], alias) if p)
            if s["t"] == "init":
                head.append(t)
            else:
                head = []
        else:
            head.append(t)
        k += 1

    # object-like #defines
    for first, last, body in pps:
        m = re.match(r"\s*#\s*define\s+([A-Za-z_]\w*)\b(?!\()\s*(.*)", body, re.S)
        if m and m.group(1) not in consts:
            val = re.sub(r"\s*\\\n\s*", " ", m.group(2))
            val = re.sub(r"//.*|/\*.*?\*/", "", val).strip()
            consts[m.group(1)] = {"type": "#define", "value": val[:120], "line": first, "comment": _comment_for(first)}
    # runs of #include lines (blank lines between keep a run)
    includes = []
    for first, last, body in pps:
        if not re.match(r"\s*#\s*include\b", body):
            continue
        if includes and all(not lines[j - 1].strip() for j in range(includes[-1][1] + 1, first)):
            includes[-1][1] = last
        else:
            includes.append([first, last])
    for d in defs:
        d.pop("typedef", None)
    return {"defs": defs, "includes": [tuple(r) for r in includes], "consts": consts, "params": params}
