# SPDX-License-Identifier: MIT
"""cb_access.py — the thread-value layout of every memory instruction of a FlyDSL kernel.

FlyDSL tags each op it builds with the Python call stack (``loc(callsite(...))``). After
``convert_fly_to_rocdl`` (the IR dump stage ``*_canonicalize.mlir`` right after it) a kernel is
SCF + arith + rocdl / llvm ops: every buffer, LDS and global load, store and atomic has its
byte offset as arithmetic on ``gpu.thread_id``. This module evaluates that arithmetic for every
thread of the workgroup (the first iteration of each loop; random values for kernel arguments,
block ids and wave-uniform loads; loaded per-lane data makes an address data-dependent), fits
the threads' offsets to a linear layout (one basis per lane / wave bit; the units of one access
are its registers) and writes them by source line into the spec (``access_layouts``). The book
shows them as pills on those lines, drawn by tvlayout.js like ``tv_layouts``.

    codebook.py access --spec S --dump DUMP_DIR ... [--src-root DIR]
"""

import json
import pathlib
import random
import re
import sys
import threading

DATA, RUNTIME = 1, 2  # taint: per-lane values read from memory / unknown wave-uniform values
OOB = 0x7F000000  # a buffer offset at or past this is a masked lane (out of range)
NAME = r"%[\w.$-]+(?:#\d+)?"


# ------------------------------------------------------------------ locations
class Loc:
    """``#locN = loc(...)`` table -> frames (file, line, col), innermost first."""

    def __init__(self, text):
        self.defs = {}
        for m in re.finditer(r"^#(loc\d*)\s*=\s*loc\((.*)\)\s*$", text, re.M):
            self.defs[m.group(1)] = m.group(2)
        self.cache = {}

    def frames(self, expr):
        if expr is None:
            return []
        if expr not in self.cache:
            self.cache[expr] = []  # cycles
            self.cache[expr] = self._parse(expr.strip())
        return self.cache[expr]

    def _parse(self, s):
        if s.startswith("#loc"):
            return self.frames(self.defs.get(s[1:]))
        m = re.fullmatch(r'"([^"]*)":(\d+):(\d+)', s)
        if m:
            return [(m.group(1), int(m.group(2)), int(m.group(3)))]
        if s.startswith("callsite(") and s.endswith(")"):
            inner = s[len("callsite("):-1]
            depth = 0
            for i, ch in enumerate(inner):
                depth += ch in "([<"
                depth -= ch in ")]>"
                if depth == 0 and inner.startswith(" at ", i):
                    return self._parse(inner[:i].strip()) + self._parse(inner[i + 4:].strip())
            return []
        m = re.match(r"fused(?:<[^>]*>)?\[(.*)\]$", s)
        if m:
            first = m.group(1).split(",")[0].strip()
            return self._parse(first)
        m = re.match(r'"[^"]*"\((.*)\)$', s)
        if m:
            return self._parse(m.group(1))
        return []


def split_loc(line):
    """'op ... loc(X)' -> ('op ...', 'X')."""
    s = line.rstrip()
    if not s.endswith(")"):
        return s, None
    depth = 0
    for i in range(len(s) - 1, -1, -1):
        depth += s[i] == ")"
        depth -= s[i] == "("
        if depth == 0:
            if s[:i].endswith("loc"):
                return s[: i - 3].rstrip(), s[i + 1:-1]
            return s, None
    return s, None


# ------------------------------------------------------------------ IR
class Op:
    __slots__ = ("id", "name", "results", "operands", "text", "loc", "regions", "path", "extra")

    def __init__(self, oid, name, text, loc, path):
        self.id, self.name, self.text, self.loc, self.path = oid, name, text, loc, path
        self.results, self.operands, self.regions, self.extra = [], [], [], {}


class Val:
    """An SSA value: ('res', op, i) | ('arg', op, region, i) | ('farg', i)."""

    __slots__ = ("kind", "op", "idx", "region", "type")

    def __init__(self, kind, op=None, idx=0, region=0, type=None):
        self.kind, self.op, self.idx, self.region, self.type = kind, op, idx, region, type


def _names(s):
    return re.findall(NAME, s)


def parse_kernel(text):
    """The first gpu.func of an MLIR dump -> (ops in program order, func args, block size)."""
    lines = text.splitlines()
    start = next((i for i, l in enumerate(lines) if l.lstrip().startswith("gpu.func @")), None)
    if start is None:
        raise ValueError("no gpu.func in the dump")
    head = lines[start]
    m = re.search(r"known_block_size\s*=\s*array<i32:\s*(\d+)", text)
    nt = int(m.group(1)) if m else 64
    scopes = [{}]
    fargs = []
    for i, mm in enumerate(re.finditer(r"(%arg\d+):\s*([\w<>!.]+)", head)):
        v = Val("farg", idx=i, type=mm.group(2))
        scopes[0][mm.group(1)] = v
        fargs.append(v)
    ops, stack = [], []  # stack: (op, region index)

    def lookup(n):
        base, _, k = n.partition("#")
        for sc in reversed(scopes):
            if n in sc:
                return sc[n]
            if base in sc and isinstance(sc[base], list):
                return sc[base][int(k or 0)]
        raise KeyError(n)

    def define(names_spec, op):
        """'%a:3' / '%a, %b' -> results of op."""
        out = []
        for part in [p.strip() for p in names_spec.split(",")]:
            n, _, cnt = part.partition(":")
            if cnt:
                vals = [Val("res", op, len(out) + j) for j in range(int(cnt))]
                scopes[-1][n] = vals
                out.extend(vals)
            else:
                v = Val("res", op, len(out))
                scopes[-1][n] = v
                out.append(v)
        op.results = out

    def open_region(op, args):
        op.regions.append(args)
        stack.append((op, len(op.regions) - 1))
        sc = {}
        for j, n in enumerate(args):
            sc[n] = Val("arg", op, j, len(op.regions) - 1)
        scopes.append(sc)

    oid = 0
    depth0 = None
    for raw in lines[start + 1:]:
        s = raw.strip()
        if not s:
            continue
        if s.startswith("}"):
            if not stack:
                break  # end of gpu.func
            scopes.pop()
            op, _ = stack.pop()
            rest = s[1:].strip()
            if rest.startswith("else {") or rest.startswith("do {"):
                open_region(op, [])
            continue
        if s.startswith("^bb"):
            # block label of the region just opened (scf.while's after-region): its arguments
            args = re.findall(r"(%[\w.$-]+):", s)
            op, r = stack[-1]
            op.regions[r] = args
            for j, n in enumerate(args):
                scopes[-1][n] = Val("arg", op, j, r)
            continue
        body, loc = split_loc(s)
        res = None
        m = re.match(r"^((?:%[\w.$-]+(?::\d+)?)(?:\s*,\s*%[\w.$-]+(?::\d+)?)*)\s*=\s*(.*)$", body)
        if m:
            res, body = m.group(1), m.group(2)
        nm = re.match(r'^"?([\w.]+)"?', body)
        if not nm:
            continue
        name = nm.group(1)
        oid += 1
        op = Op(oid, name, body, loc, list(stack))
        ops.append(op)
        if body.endswith("{"):
            if name == "scf.for":
                f = re.match(rf"scf\.for\s+(%[\w.$-]+)\s*=\s*({NAME})\s+to\s+({NAME})\s+step\s+({NAME})"
                             r"(?:\s+iter_args\((.*?)\))?", body)
                iv, lb, ub, st, iters = f.groups()
                pairs = re.findall(rf"(%[\w.$-]+)\s*=\s*({NAME})", iters or "")
                op.operands = [lookup(lb), lookup(ub), lookup(st)] + [lookup(b) for _, b in pairs]
                if res:
                    define(res, op)
                open_region(op, [iv] + [a for a, _ in pairs])
            elif name == "scf.if":
                f = re.match(rf"scf\.if\s+({NAME})", body)
                op.operands = [lookup(f.group(1))]
                if res:
                    define(res, op)
                open_region(op, [])
            elif name == "scf.while":
                f = re.match(r"scf\.while\s*\((.*?)\)\s*:", body)
                pairs = re.findall(rf"(%[\w.$-]+)\s*=\s*({NAME})", f.group(1) if f else "")
                op.operands = [lookup(b) for _, b in pairs]
                if res:
                    define(res, op)
                open_region(op, [a for a, _ in pairs])
            else:
                if res:
                    define(res, op)
                op.operands = []
                open_region(op, [])
            continue
        head_ops = body
        if name.startswith("llvm.inline_asm"):
            head_ops = re.sub(r'"(?:[^"\\]|\\.)*"', "", body)  # asm text may hold '%'
        op.operands = [lookup(n) for n in _names(head_ops.split(" : ")[0]) if n]
        if res:
            define(res, op)
        if stack and name in ("scf.yield", "scf.condition"):
            owner, r = stack[-1]
            owner.extra.setdefault("term", {})[r] = op
    return ops, fargs, nt


# ------------------------------------------------------------------ evaluation
def _bits(t):
    t = (t or "").strip()
    if t == "index":
        return 64
    m = re.fullmatch(r"i(\d+)", t)
    return int(m.group(1)) if m else None


def _bytes(t):
    t = t.strip()
    m = re.fullmatch(r"vector<(\d+)x(.+)>", t)
    if m:
        return int(m.group(1)) * _bytes(m.group(2))
    m = re.fullmatch(r"!llvm\.array<(\d+)\s*x\s*(.+)>", t)
    if m:
        return int(m.group(1)) * _bytes(m.group(2))
    m = re.fullmatch(r"[a-z]*?(\d+)(?:[A-Za-z].*)?", t)  # i32, f16, bf16, f8E4M3FNUZ, i128
    if m:
        return max(1, int(m.group(1)) // 8)
    if t.startswith("!llvm.ptr"):
        return 8
    return 0


def _result_type(op):
    """The type after the last ' : ' (or after '->')."""
    sig = op.text.split(" : ")[-1] if " : " in op.text else ""
    if "->" in sig:
        sig = sig.split("->")[-1]
    return sig.strip().strip("()")


class Eval:
    def __init__(self, ops, fargs, nt, seed):
        self.ops, self.fargs, self.nt, self.seed = ops, fargs, nt, seed
        self.memo = {}
        self.unif = {}

    # random values, fixed per (run, key)
    def _rand(self, key, lo, hi):
        if key not in self.unif:
            self.unif[key] = random.Random(f"{self.seed}:{key}").randrange(lo, hi)
        return self.unif[key]

    def uniform(self, key, bits=32):
        if bits >= 64:
            v = self._rand(key, 1, 1 << 20) << 20
        else:
            v = self._rand(key, 1, 1 << 12)
        return [v] * self.nt

    def per_wave(self, key):
        return [self._rand(f"{key}:{t // 64}", 1, 1 << 12) for t in range(self.nt)]

    def per_lane(self, key):
        r = random.Random(f"{self.seed}:{key}:lane")
        return [r.randrange(0, 1 << 16) for _ in range(self.nt)]

    def wave_uniform(self, arr):
        return all(len(set(arr[w:w + 64])) == 1 for w in range(0, self.nt, 64))

    def get(self, v):
        key = id(v)
        if key not in self.memo:
            self.memo[key] = self._eval(v)
        return self.memo[key]

    def _eval(self, v):
        nt = self.nt
        if v.kind == "farg":
            return self.uniform(f"farg{v.idx}", 64 if v.type == "i64" else 32), RUNTIME
        op = v.op
        if v.kind == "arg":
            if op.name == "scf.for":
                if v.region == 0:
                    src = op.operands[0] if v.idx == 0 else op.operands[2 + v.idx]
                    return self.get(src)
            elif op.name == "scf.while":
                if v.region == 0:
                    return self.get(op.operands[v.idx])
                cond = op.extra.get("term", {}).get(0)
                if cond is not None and v.idx + 1 < len(cond.operands):
                    return self.get(cond.operands[v.idx + 1])
            return self.per_lane(f"arg{op.id}:{v.region}:{v.idx}"), DATA
        return self._eval_op(op, v.idx)

    def _ints(self, op):
        vals = [self.get(o) for o in op.operands]
        taint = 0
        for _, t in vals:
            taint |= t
        return [a for a, _ in vals], taint

    def _eval_op(self, op, idx):
        name, nt = op.name, self.nt
        if name in ("scf.for", "scf.while"):
            # a loop's results: its initial values if wave-uniform, else unknown per lane
            k = idx + (3 if name == "scf.for" else 0)
            if k < len(op.operands):
                a, t = self.get(op.operands[k])
                if self.wave_uniform(a):
                    return self.per_wave(f"loop{op.id}:{idx}"), t | RUNTIME
            return self.per_lane(f"loop{op.id}:{idx}"), DATA
        if name == "scf.if":
            c, tc = self.get(op.operands[0])
            term = op.extra.get("term", {})
            if 0 in term and 1 in term and idx < len(term[0].operands) and idx < len(term[1].operands):
                a, ta = self.get(term[0].operands[idx])
                if tc:  # a condition on runtime values or data: the then-branch (normal case)
                    return a, ta | RUNTIME
                b, tb = self.get(term[1].operands[idx])
                return [x if cc & 1 else y for cc, x, y in zip(c, a, b)], ta | tb
            return self.per_lane(f"if{op.id}:{idx}"), DATA
        rtype = _result_type(op)
        w = _bits(rtype) or 64
        M = (1 << w) - 1

        def s(x):
            x &= M
            return x - (1 << w) if x >> (w - 1) & 1 else x

        if name == "arith.constant":
            m = re.match(r"arith\.constant\s+(-?\d+|true|false)\b", op.text)
            if not m:
                return [0] * nt, DATA
            val = {"true": 1, "false": 0}.get(m.group(1))
            return [(int(m.group(1)) if val is None else val) & M] * nt, 0
        if name == "ub.poison":
            return [0] * nt, 0
        if name == "gpu.thread_id":
            return list(range(nt)), 0
        if name in ("gpu.block_id", "gpu.grid_dim", "gpu.block_dim"):
            return self.uniform(f"{name}{op.text}"), RUNTIME
        if name == "llvm.mlir.addressof":
            sym = re.search(r"@([\w.$-]+)", op.text).group(1)
            return [0] * nt, 0 if "shared" in sym else RUNTIME
        ints, taint = self._ints(op)
        if name in ("arith.index_cast", "arith.index_castui", "arith.extui", "arith.trunci", "arith.bitcast",
                    "llvm.ptrtoint", "llvm.inttoptr", "llvm.bitcast", "llvm.addrspacecast", "llvm.zext",
                    "llvm.trunc"):
            if not ints:
                return [0] * nt, DATA
            return [x & M for x in ints[0]], taint
        if name in ("arith.extsi", "llvm.sext"):
            sw = _bits(op.text.split(" : ")[-1].split(" to ")[0]) or w
            sm = (1 << sw) - 1
            return [((x & sm) - (1 << sw) if (x >> (sw - 1)) & 1 else x & sm) & M for x in ints[0]], taint
        binops = {
            "arith.addi": lambda x, y: x + y, "llvm.add": lambda x, y: x + y,
            "arith.subi": lambda x, y: x - y, "llvm.sub": lambda x, y: x - y,
            "arith.muli": lambda x, y: x * y, "llvm.mul": lambda x, y: x * y,
            "arith.andi": lambda x, y: x & y, "llvm.and": lambda x, y: x & y,
            "arith.ori": lambda x, y: x | y, "llvm.or": lambda x, y: x | y,
            "arith.xori": lambda x, y: x ^ y, "llvm.xor": lambda x, y: x ^ y,
            "arith.shli": lambda x, y: x << y if y < w else 0, "llvm.shl": lambda x, y: x << y if y < w else 0,
            "arith.shrui": lambda x, y: x >> y if y < w else 0, "llvm.lshr": lambda x, y: x >> y if y < w else 0,
            "arith.shrsi": lambda x, y: s(x) >> min(y, w - 1), "llvm.ashr": lambda x, y: s(x) >> min(y, w - 1),
            "arith.divui": lambda x, y: x // y if y else 0, "arith.remui": lambda x, y: x % y if y else 0,
            "arith.divsi": lambda x, y: int(s(x) / s(y)) if s(y) else 0,
            "arith.remsi": lambda x, y: s(x) - s(y) * int(s(x) / s(y)) if s(y) else 0,
            "arith.floordivsi": lambda x, y: s(x) // s(y) if s(y) else 0,
            "arith.ceildivsi": lambda x, y: -((-s(x)) // s(y)) if s(y) else 0,
            "arith.maxsi": lambda x, y: max(s(x), s(y)), "arith.minsi": lambda x, y: min(s(x), s(y)),
            "arith.maxui": lambda x, y: max(x & M, y & M), "arith.minui": lambda x, y: min(x & M, y & M),
        }
        if name in binops and len(ints) == 2:
            f = binops[name]
            return [f(x & M, y & M) & M for x, y in zip(*ints)], taint
        if name == "arith.cmpi":
            pred = re.match(r"arith\.cmpi\s+(\w+)", op.text).group(1)
            ow = _bits(op.text.split(" : ")[-1]) or 64
            om = (1 << ow) - 1

            def so(x):
                x &= om
                return x - (1 << ow) if x >> (ow - 1) & 1 else x

            cmp = {"eq": lambda x, y: x & om == y & om, "ne": lambda x, y: x & om != y & om,
                   "slt": lambda x, y: so(x) < so(y), "sle": lambda x, y: so(x) <= so(y),
                   "sgt": lambda x, y: so(x) > so(y), "sge": lambda x, y: so(x) >= so(y),
                   "ult": lambda x, y: x & om < y & om, "ule": lambda x, y: x & om <= y & om,
                   "ugt": lambda x, y: x & om > y & om, "uge": lambda x, y: x & om >= y & om}[pred]
            return [int(cmp(x, y)) for x, y in zip(*ints)], taint
        if name == "arith.select" and len(ints) == 3:
            (c, b, e), tc = ints, self.get(op.operands[0])[1]
            if tc:  # on runtime values or data: the in-range branch, else the true one
                keep = e if all(x >= OOB for x in b) else b
                return keep, taint & ~tc | RUNTIME | self.get(op.operands[1 if keep is b else 2])[1]
            return [x if cc & 1 else y for cc, x, y in zip(c, b, e)], taint
        if name == "rocdl.readfirstlane":
            a = ints[0]
            return [a[t - t % 64] for t in range(nt)], taint & ~DATA | (RUNTIME if taint & DATA else 0)
        if name == "rocdl.readlane":
            a, l = ints[0], ints[1]
            return [a[t - t % 64 + l[t - t % 64] % 64] for t in range(nt)], taint & ~DATA | (RUNTIME if taint & DATA else 0)
        if name == "gpu.shuffle":
            a, src = ints[0], ints[1]
            if idx == 1:
                return [1] * nt, taint
            return [a[t - t % 64 + src[t] % 64] for t in range(nt)], taint
        if name == "rocdl.ballot":
            c = ints[0]
            out = []
            for t in range(nt):
                wv = t - t % 64
                out.append(sum((c[wv + j] & 1) << j for j in range(64)) & M)
            return out, taint
        if name == "rocdl.mbcnt.lo":
            mask, add = ints
            return [(bin(mask[t] & ((1 << min(t % 64, 32)) - 1)).count("1") + add[t]) & M for t in range(nt)], taint
        if name == "rocdl.mbcnt.hi":
            mask, add = ints
            return [(bin(mask[t] & ((1 << max(t % 64 - 32, 0)) - 1)).count("1") + add[t]) & M for t in range(nt)], taint
        if name == "llvm.inline_asm":
            asm = re.search(r'"((?:[^"\\]|\\.)*)"', op.text).group(1)
            if re.match(r"[vs]_mov_b(32|64) \$0, \$1$", asm) and ints:
                return [x & M for x in ints[0]], taint
            if not ints or all(self.wave_uniform(a) for a in ints):
                return self.per_wave(f"asm{op.id}"), RUNTIME
            return self.per_lane(f"asm{op.id}"), DATA
        if name == "llvm.call_intrinsic":
            return self.uniform(f"intr{op.id}", 64), RUNTIME
        if name == "llvm.getelementptr" and ints:
            elem = op.text.split(",")[-1].strip()
            size = _bytes(elem) or 1
            m = re.search(r"\[(.*?)\]", op.text)
            idxs = [x.strip() for x in m.group(1).split(",")] if m else []
            base = ints[0]
            if len(idxs) == 1:  # one index (SSA or constant); others are not addresses here
                if idxs[0].startswith("%"):
                    return [(b + i * size) & M for b, i in zip(base, ints[1])], taint
                return [(b + int(idxs[0]) * size) & M for b in base], taint
            return self.per_lane(f"gep{op.id}"), DATA
        if name == "rocdl.make.buffer.rsrc":
            return ints[0], taint
        if name in ("llvm.load", "rocdl.raw.ptr.buffer.load", "llvm.atomicrmw", "rocdl.raw.ptr.buffer.atomic.add",
                    "llvm.cmpxchg"):
            sp = re.search(r"!llvm\.ptr<(\d+)>", op.text)
            if name == "llvm.load" and sp and sp.group(1) == "4":
                return self.uniform(f"karg{op.id}", w), RUNTIME
            addr = mem_address(self, op)
            if addr is None:
                return self.per_lane(f"ld{op.id}"), DATA
            a, ta = addr
            if not ta & DATA and self.wave_uniform(a):
                return self.per_wave(f"ld{op.id}:{a[0]}"), RUNTIME
            return self.per_lane(f"ld{op.id}"), DATA
        # vectors, floats, anything else: unknown per lane
        return self.per_lane(f"op{op.id}:{idx}"), DATA | taint


MEM_OPS = {
    "rocdl.raw.ptr.buffer.load": ("load", "global"),
    "rocdl.raw.ptr.buffer.store": ("store", "global"),
    "rocdl.raw.ptr.buffer.atomic.add": ("atomic", "global"),
    "llvm.load": ("load", None),
    "llvm.store": ("store", None),
    "llvm.atomicrmw": ("atomic", None),
    "llvm.cmpxchg": ("atomic", None),
}


def mem_address(ev, op):
    """-> (byte address per thread, taint): buffer ops voffset + soffset, else the pointer."""
    n = op.name
    if n == "rocdl.raw.ptr.buffer.load":
        vo, so = op.operands[1:3]
    elif n in ("rocdl.raw.ptr.buffer.store", "rocdl.raw.ptr.buffer.atomic.add"):
        vo, so = op.operands[2:4]
    elif n == "llvm.store":
        p, tp = ev.get(op.operands[1])
        return p, tp
    elif n in ("llvm.load", "llvm.atomicrmw", "llvm.cmpxchg"):
        p, tp = ev.get(op.operands[0])
        return p, tp
    else:
        return None
    a, ta = ev.get(vo)
    b, tb = ev.get(so)
    return [(x + y) & 0xFFFFFFFF for x, y in zip(a, b)], ta | tb


def mem_info(op):
    """(kind, space, bytes) of a memory op, or None."""
    kind, space = MEM_OPS.get(op.name, (None, None))
    if not kind:
        return None
    sp = re.search(r"!llvm\.ptr<(\d+)>", op.text)
    if space is None:
        a = sp.group(1) if sp else "0"
        if a == "4":
            return None  # kernel arguments
        space = {"3": "lds", "1": "global", "0": "global"}.get(a, f"as{a}")
    sig = op.text.split(" : ")[-1]
    if op.name == "llvm.load":
        t = sig.split("->")[-1]
    elif op.name in ("llvm.store", "llvm.atomicrmw", "llvm.cmpxchg"):
        t = [x for x in re.split(r",\s*(?![^<]*>)", sig) if "ptr" not in x][0] if "," in sig else sig
    else:
        t = sig
    return kind, space, _bytes(t.strip())


def active_mask(ev, op):
    """Threads that execute ``op`` in the first iteration. A condition on kernel arguments or
    memory contents is taken as met (the normal case): only exact conditions (on the lane, the
    wave, constants) mask threads. -> (mask, whether such a condition was skipped)"""
    nt = ev.nt
    act = [1] * nt
    skipped = False
    for owner, r in op.path:
        if owner.name == "scf.if":
            c, tc = ev.get(owner.operands[0])
            if tc:
                skipped = True
                continue
            act = [a & (cc & 1 if r == 0 else 1 - (cc & 1)) for a, cc in zip(act, c)]
        elif owner.name == "scf.for":
            lb, t1 = ev.get(owner.operands[0])
            ub, t2 = ev.get(owner.operands[1])
            if t1 | t2:
                skipped = True
                continue
            act = [a & (x < y) for a, x, y in zip(act, lb, ub)]
        elif owner.name == "scf.while" and r == 1:
            cond = owner.extra.get("term", {}).get(0)
            if cond is not None:
                c, tc = ev.get(cond.operands[0])
                if tc:
                    skipped = True
                    continue
                act = [a & (cc & 1) for a, cc in zip(act, c)]
    return act, skipped


# ------------------------------------------------------------------ layouts
def _comb(basis, x, mode):
    acc = 0
    for b, v in basis.items():
        if x >> b & 1:
            acc = acc + v if mode == "affine" else acc ^ v
    return acc


def fit_bits(val, ids):
    """Linear fit of ``val[i]`` over the bits of the ids ``ids`` (a set, maybe masked: a bit
    counts when two ids differ in it alone): -> (mode, {bit: basis}) where val[i] - val[i0] is
    the XOR of the bases of the bits of i ^ i0 ("xor"; differences by subtraction first, then by
    XOR) or their sum ("affine": strides that are not powers of two), else (None, None)."""
    i0, have = ids[0], set(ids)
    bits = sorted({b for i in ids for b in range(max(ids).bit_length() + 1) if i ^ (1 << b) in have})
    for mode in ("add", "xor", "affine"):
        d = {i: (val[i] ^ val[i0]) if mode == "xor" else (val[i] - val[i0]) for i in ids}
        if mode != "xor" and min(d.values()) < 0:
            continue
        basis = {}
        for b in bits:
            i = next(i for i in ids if i ^ (1 << b) in have)
            j = i ^ (1 << b)
            if mode == "xor":
                basis[b] = d[i] ^ d[j]
            else:
                basis[b] = d[j] - d[i] if not (i ^ i0) >> b & 1 else d[i] - d[j]
        if all(_comb(basis, i ^ i0, "affine" if mode == "affine" else "xor") == d[i] for i in ids):
            return ("affine" if mode == "affine" else "xor"), basis
    return None, None


def fit(addr, act, nt, buffer=True):
    """Per-thread byte addresses -> the lane bases (the first wave's; the waves with the same
    pattern) and, when those waves' offsets are linear too, the wave bases. Lanes or waves that do
    not execute the op (a mask) are left out of the fit; the bases still span all of them."""
    ts = [t for t in range(nt) if act[t] and (addr[t] < OOB or not buffer)]
    if not ts:
        return {"status": "inactive"}
    by_wave = {}
    for t in ts:
        by_wave.setdefault(t // 64, []).append(t % 64)
    waves = sorted(by_wave)
    lanes0 = by_wave[waves[0]]

    def lane_fit(w):
        return fit_bits({l: addr[w * 64 + l] for l in lanes0}, lanes0)

    mode, basis = lane_fit(waves[0])
    if mode is None:
        w = waves[0]
        return {"status": "nonlinear", "lanes": len(lanes0), "sample": [addr[w * 64 + l] - addr[w * 64 + lanes0[0]] for l in lanes0[:16]]}
    same = [w for w in waves if by_wave[w] == lanes0 and lane_fit(w) == (mode, basis)]
    if not any(basis.values()):
        return {"status": "broadcast", "lanes": len(lanes0), "waves": len(waves)}
    out = {"status": "linear" if mode == "xor" else "affine", "mode": mode, "lane_basis": basis,
           "lanes": sorted(basis), "lane_count": len(lanes0), "waves": len(same),
           "other_waves": len(waves) - len(same), "wave_bits": None, "wave_basis": None}
    if len(same) > 1:
        wmode, wbasis = fit_bits({w: addr[w * 64 + lanes0[0]] for w in same}, same)
        if wmode == mode or (wmode == "xor" and mode == "affine"):
            out["wave_bits"], out["wave_basis"] = sorted(wbasis), wbasis
    return out


def to_layout(f, nbytes, space):
    """A fitted access -> {unit, pitch, linear: tvlayout's {shape, reg / lane / warp bases}}: the
    unit is 4 B when every offset allows it; LDS is drawn in rows of 128 B (its 32 banks), other
    memory 1-D, or 2-D split at the first unused offset bit or at a stride that is no power of 2."""
    lb, wb = f["lane_basis"], f.get("wave_basis") or {}
    vals = list(lb.values()) + list(wb.values())
    unit = 4 if nbytes % 4 == 0 and all(v % 4 == 0 for v in vals) else 1
    nregs = max(1, nbytes // unit)
    if nregs & (nregs - 1):
        return None
    reg = [1 << i for i in range(nregs.bit_length() - 1)]
    lane = [lb[b] // unit for b in f["lanes"]]
    warp = [wb[b] // unit for b in (f.get("wave_bits") or [])]
    allb = reg + lane + warp
    pitch = None
    odd = sorted(v for v in allb if v & (v - 1))
    if space != "lds" and odd and f["mode"] == "xor":
        # rows of a stride that is no power of two whose bits happen not to overlap: drawn as rows
        p0 = odd[0]
        if all(v % p0 == 0 and not (v // p0) & (v // p0 - 1) for v in odd) and sum(v for v in allb if v < p0) < p0:
            f = dict(f, mode="affine")
    if f["mode"] == "affine":
        pitch = odd[0] if odd else None
        if not pitch:
            return None
        cols = [v for v in allb if v < pitch]
        rows = [v // pitch for v in allb if v >= pitch]
        if any(v >= pitch and v % pitch for v in allb) or any(r & (r - 1) for r in rows) or sum(cols) + 1 > pitch:
            return None
        if any(bin(x).count("1") != 1 for x in cols + rows):
            return None

        def conv(v):
            return [v // pitch, 0] if v >= pitch else [0, v]

        shape = [1 << (sum(rows)).bit_length(), 1 << max(1, sum(cols).bit_length())]
    else:
        used = 0
        for v in allb:
            used |= v
        top = max(1, used.bit_length())
        split = None
        if not used:
            pass  # one address for every lane
        elif space == "lds":
            rb = (128 // unit).bit_length() - 1
            if top > rb:
                split = (rb, rb)
        elif top > 12:  # past 4096 units: rows at the first unused bit (else 1-D, holes shown)
            low = 0
            while low < top and used >> low & 1:
                low += 1
            if low < top:
                hi = low
                while not used >> hi & 1:
                    hi += 1
                split = (low, hi)
        if split is None:
            def conv(v):
                return [v]

            shape = [1 << top]
        else:
            low, hi = split

            def conv(v):
                return [v >> hi, v & ((1 << low) - 1)]

            shape = [1 << max(0, top - hi), 1 << low]
    return {
        "unit": unit, "pitch": pitch * unit if pitch else None,
        "linear": {"shape": shape, "reg_bases": [conv(v) for v in reg], "lane_bases": [conv(v) for v in lane],
                   "warp_bases": [conv(v) for v in warp]},
    }


def analyze(text, rel_of, runs=2):
    """MLIR dump text -> (access records, threads per workgroup)."""
    loc = Loc(text)
    ops, fargs, nt = parse_kernel(text)
    evs = [Eval(ops, fargs, nt, seed) for seed in range(1, runs + 1)]
    recs = []
    for op in ops:
        info = mem_info(op)
        if not info:
            continue
        kind, space, nbytes = info
        frames = [(rel_of(f), l, c) for f, l, c in loc.frames(op.loc)]
        book = [(r, l, c) for r, l, c in frames if r]
        if not book:
            continue
        rec = {"op": kind, "space": space, "bytes": nbytes, "at": book, "nt": nt}
        fits = []
        for ev in evs:
            addr, ta = mem_address(ev, op)
            act, skipped = active_mask(ev, op)
            if ta & DATA:
                fits.append({"status": "data"})
                continue
            f = fit(addr, act, nt, op.name.startswith("rocdl.raw.ptr.buffer"))
            f["conditional"] = skipped
            fits.append(f)
        f0 = dict(fits[0])
        if f0["status"] in ("linear", "affine"):
            if any(f.get("lane_basis") != f0["lane_basis"] for f in fits[1:]):
                f0["status"] = "runtime"
            elif any(f.get("wave_basis") != f0["wave_basis"] for f in fits[1:]):
                f0["wave_bits"] = f0["wave_basis"] = None  # the waves' offsets depend on runtime values
                f0["wave_runtime"] = True
        rec.update(f0)
        if rec["status"] in ("linear", "affine"):
            lay = to_layout(rec, nbytes, space)
            if lay is None:
                rec["status"] = "nonlinear"
            else:
                rec.update(lay)
        recs.append(rec)
    return recs, nt


def run_threaded(fn, *a):
    """Deep def chains: evaluate in a thread with a big stack."""
    sys.setrecursionlimit(1 << 17)
    threading.stack_size(1 << 29)
    box = {}

    def target():
        try:
            box["r"] = fn(*a)
        except BaseException as e:  # noqa: BLE001
            box["e"] = e

    th = threading.Thread(target=target)
    th.start()
    th.join()
    if "e" in box:
        raise box["e"]
    return box["r"]


# ------------------------------------------------------------------ book
def _key(r):
    return (r["op"], r["space"], r["bytes"], r["status"], json.dumps(r.get("linear"), sort_keys=True), r.get("pitch"))


def attach(recs):
    """The frame each record is shown at: its innermost book frame, unless that line is a helper
    (its records, grouped by the calling line, have different layouts: the callers pass the
    address), then the caller's line, and so on."""
    pos = [0] * len(recs)
    while True:
        by_line = {}
        for i, r in enumerate(recs):
            by_line.setdefault(r["at"][pos[i]][:2], []).append(i)
        moved = False
        for idxs in by_line.values():
            groups = {}
            for i in idxs:
                nxt = recs[i]["at"][pos[i] + 1][:2] if pos[i] + 1 < len(recs[i]["at"]) else None
                groups.setdefault(nxt, set()).add(_key(recs[i]))
            if len(groups) > 1 and len({frozenset(v) for v in groups.values()}) > 1:
                for i in idxs:
                    if pos[i] + 1 < len(recs[i]["at"]):
                        pos[i] += 1
                        moved = True
        if not moved:
            return pos


def summarize(recs):
    """Records of all kernels -> {"rel:line": [entry, ...]} (one entry per distinct layout)."""
    pos = attach(recs)
    out = {}
    for r, p in zip(recs, pos):
        rel, line, _ = r["at"][p]
        ents = out.setdefault(f"{rel}:{line}", {})
        e = ents.get(_key(r))
        if e is None:
            e = ents[_key(r)] = {k: r[k] for k in ("op", "space", "bytes", "status") if k in r}
            for k in ("unit", "pitch", "linear", "lane_count", "waves", "nt"):
                if r.get(k) is not None:
                    e[k] = r[k]
            e.update(count=0, kernels=[], calls=[], conditional=False, other_waves=0, wave_runtime=False)
        e["count"] += 1
        if r["kernel"] not in e["kernels"]:
            e["kernels"].append(r["kernel"])
        chain = " ← ".join(f"{a}:{b}" for a, b, _ in r["at"][p:p + 4])
        if chain not in e["calls"] and len(e["calls"]) < 4:
            e["calls"].append(chain)
        e["conditional"] |= bool(r.get("conditional"))
        e["other_waves"] = max(e["other_waves"], r.get("other_waves") or 0)
        e["wave_runtime"] |= bool(r.get("wave_runtime"))
    return {k: list(v.values()) for k, v in out.items()}


def stage_file(path):
    """A dump directory -> its IR right after convert_fly_to_rocdl (the canonicalize after it)."""
    p = pathlib.Path(path)
    if p.is_file():
        return p
    files = sorted(p.glob("*.mlir"))
    i = next((k for k, f in enumerate(files) if f.name.split("_", 1)[-1].startswith("convert_fly_to_rocdl")), None)
    if i is None:
        raise SystemExit(f"{p}: no *_convert_fly_to_rocdl.mlir (FLYDSL_DUMP_IR=1 dump directory?)")
    for f in files[i + 1:]:
        if f.name.split("_", 1)[-1] == "canonicalize.mlir":
            return f
    return files[i]


def cmd_access(args):
    """codebook.py access: the layouts of the memory instructions of FlyDSL kernel IR dumps -> spec."""
    spec_path = pathlib.Path(args.spec)
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    pkg = spec.get("package") or ""
    frag = args.src_root or ("/" + pkg.replace(".", "/") + "/" if pkg and "=" not in pkg else None)
    if not frag:
        raise SystemExit("give --src-root (the book's directory as the dump's locations name it) or a dotted spec package")
    frag = frag.rstrip("/") + "/"

    def rel_of(f):
        k = f.find(frag)
        return f[k + len(frag):] if k >= 0 else None

    recs, kernels = [], []
    for d in args.dump:
        f = stage_file(d)
        text = f.read_text(encoding="utf-8")
        name = pathlib.Path(d).name if pathlib.Path(d).is_dir() else re.search(r"gpu\.func @([\w.$-]+)", text).group(1)
        rs, nt = run_threaded(analyze, text, rel_of)
        for r in rs:
            r["kernel"] = name
        counts = {}
        for r in rs:
            counts[r["status"]] = counts.get(r["status"], 0) + 1
        print(f"{name}: {len(rs)} memory ops in {nt} threads ({', '.join(f'{v} {k}' for k, v in sorted(counts.items()))})")
        kernels.append(name)
        recs.extend(rs)
    acc = summarize(recs)
    spec["access_layouts"] = dict(sorted(acc.items(), key=lambda kv: (kv[0].rsplit(":", 1)[0], int(kv[0].rsplit(":", 1)[1]))))
    spec["access_kernels"] = kernels
    spec_path.write_text(json.dumps(spec, ensure_ascii=False), encoding="utf-8")
    drawn = sum(1 for v in acc.values() for e in v if e.get("linear"))
    print(f"access_layouts: {len(acc)} lines, {sum(len(v) for v in acc.values())} entries ({drawn} drawn) -> {spec_path}")

