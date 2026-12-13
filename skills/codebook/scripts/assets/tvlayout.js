// SPDX-License-Identifier: MIT
// tvlayout.js — pictures of thread-value layouts (spec tv_layouts), a port of flydsl_block's
// viz.py / LinearLayout.from_tv. A layout is a Gluon / Triton linear layout (one basis, i.e. a
// coordinate step, per reg / lane / warp bit) or a CuTe TV layout ((thread modes), (value modes))
// : (strides) onto the colex index of a tile. The picture is "lens" panels (warp tiles -> one warp
// tile's lanes -> one thread tile's registers) when every dim's coordinate bits go
// reg* lane* (warp | reg)*, else a "grid" of all elements; both list the bases, a lane colour key
// and the F2 matrix A of w = A v ("bare": the panels / grid only, for a hover tip). Runs in the
// book (window.TVL) and in node (require) for checks.
(function (root) {
  "use strict";

  const isPow2 = (x) => Number.isInteger(x) && x > 0 && (x & (x - 1)) === 0;
  const bitLength = (x) => (x > 0 ? 32 - Math.clz32(x) : 0);
  function log2(x) {
    if (!isPow2(x)) throw new Error(`${x} is not a power of two`);
    return bitLength(x) - 1;
  }
  const xor = (a, b) => a.map((x, i) => x ^ b[i]);
  const prod = (xs) => xs.reduce((p, x) => p * x, 1);
  const range = (n) => Array.from({ length: n }, (_, i) => i);
  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;" }[c]));
  const r1 = (x) => Math.round(x * 10) / 10;
  const pyTuple = (b) => `(${b.join(", ")}${b.length === 1 ? "," : ""})`;

  function atoms(b) {
    const out = [];
    b.forEach((c, d) => {
      for (let bit = 0; bit < bitLength(c); bit++) if ((c >> bit) & 1) out.push([d, bit]);
    });
    return out;
  }

  // ------------------------------------------------------------------ layout
  function makeLayout(shape, reg, lane, warp) {
    shape = shape.map(Number);
    const rank = shape.length;
    for (const s of shape) if (!isPow2(s)) throw new Error(`tile shape (${shape}) must be powers of two`);
    const fix = (bs) => (bs || []).map((b) => {
      b = [].concat(b).map(Number);
      if (b.length !== rank) throw new Error(`basis (${b}) does not match rank ${rank}`);
      b.forEach((c, i) => {
        if (!Number.isInteger(c) || c < 0 || c >= shape[i]) throw new Error(`basis (${b}) is outside tile (${shape})`);
      });
      return b;
    });
    const L = { shape, rank, reg: fix(reg), lane: fix(lane), warp: fix(warp) };
    L.numRegs = 1 << L.reg.length;
    L.warpSize = 1 << L.lane.length;
    L.numWarps = 1 << L.warp.length;
    L.numThreads = L.warpSize * L.numWarps;
    L.threadBases = L.lane.concat(L.warp);
    return L;
  }
  const zeroCoord = (L) => new Array(L.rank).fill(0);
  function regCoord(L, r) {
    let c = zeroCoord(L);
    L.reg.forEach((b, i) => { if ((r >> i) & 1) c = xor(c, b); });
    return c;
  }
  function threadCoord(L, t) {
    let c = zeroCoord(L);
    L.threadBases.forEach((b, j) => { if ((t >> j) & 1) c = xor(c, b); });
    return c;
  }
  const coordAt = (L, r, t) => xor(regCoord(L, r), threadCoord(L, t));

  function isDisjoint(L) {
    const seen = new Set();
    for (const b of L.reg.concat(L.threadBases)) {
      for (const a of atoms(b)) {
        const k = a.join(",");
        if (seen.has(k)) return false;
        seen.add(k);
      }
    }
    return true;
  }

  // ------------------------------------------------------------------ CuTe
  // "((16,4),(4,1)):((16,4),(1,16))" -> {shape, stride} as nested arrays of numbers
  function parseCute(text) {
    const s = String(text).replace(/\s+/g, "");
    let i = 0;
    function node() {
      if (s[i] === "(") {
        i++;
        const kids = [node()];
        while (s[i] === ",") { i++; kids.push(node()); }
        if (s[i] !== ")") throw new Error(`')' expected at ${i} in ${text}`);
        i++;
        return kids;
      }
      const m = /^\d+/.exec(s.slice(i));
      if (!m) throw new Error(`a number expected at ${i} in ${text}`);
      i += m[0].length;
      return Number(m[0]);
    }
    const shape = node();
    if (s[i] !== ":") throw new Error(`':' expected after the shape in ${text}`);
    i++;
    const stride = node();
    if (i !== s.length) throw new Error(`unexpected '${s.slice(i)}' in ${text}`);
    return { shape, stride };
  }
  const fmtCute = (x) => (typeof x === "number" ? String(x) : `(${x.map(fmtCute).join(",")})`);

  function leaves(shape, stride) {
    if (typeof shape === "number") {
      if (typeof stride !== "number") throw new Error("shape and stride differ in structure");
      return [[shape, stride]];
    }
    if (!Array.isArray(stride) || stride.length !== shape.length) throw new Error("shape and stride differ in structure");
    return shape.flatMap((sh, k) => leaves(sh, stride[k]));
  }
  function evalModes(ls, i) {
    let idx = 0;
    for (const [size, stride] of ls) {
      idx += (i % size) * stride;
      i = Math.floor(i / size);
    }
    return idx;
  }

  // CuTe TV layout ((thr), (val)) -> colex tile index, as a linear layout; checked to be F2-linear
  function fromTV(shape, stride, tile, warpSize) {
    if (!Array.isArray(shape) || shape.length !== 2 || !Array.isArray(stride) || stride.length !== 2) {
      throw new Error("a TV layout is ((thread modes),(value modes)):((strides),(strides))");
    }
    const thr = leaves(shape[0], stride[0]), val = leaves(shape[1], stride[1]);
    const nthr = prod(thr.map((m) => m[0])), nval = prod(val.map((m) => m[0]));
    if (!isPow2(nthr) || !isPow2(nval)) throw new Error(`TV layout with ${nthr} threads x ${nval} values is not a power of two`);
    tile = tile && tile.length ? tile.map(Number) : [nthr * nval];
    function coord(idx) {
      const c = [];
      for (const s of tile) { c.push(idx % s); idx = Math.floor(idx / s); }
      if (idx) throw new Error(`TV layout reaches outside the tile (${tile})`);
      return c;
    }
    const tb = range(log2(nthr)).map((j) => coord(evalModes(thr, 1 << j)));
    const vb = range(log2(nval)).map((i) => coord(evalModes(val, 1 << i)));
    const nl = Math.min(log2(warpSize || 64), tb.length);
    const L = makeLayout(tile, vb, tb.slice(0, nl), tb.slice(nl));
    const tv = range(nthr).map((t) => evalModes(thr, t)), vv = range(nval).map((v) => evalModes(val, v));
    for (let t = 0; t < nthr; t++) {
      const tc = threadCoord(L, t);
      for (let v = 0; v < nval; v++) {
        if (coord(tv[t] + vv[v]).join(",") !== xor(tc, regCoord(L, v)).join(",")) {
          throw new Error(`TV layout is not F2-linear at thread ${t}, value ${v}`);
        }
      }
    }
    return L;
  }

  // the CuTe TV form of a disjoint linear layout (size-2 modes merged), else null
  function toCute(L) {
    if (!isDisjoint(L)) return null;
    const mul = range(L.rank).map((d) => prod(L.shape.slice(0, d)));
    const lin = (b) => b.reduce((s, c, d) => s + c * mul[d], 0);
    function merge(strides) {
      const modes = [];
      for (const s of strides) {
        const last = modes[modes.length - 1];
        if (last && ((s === 0 && last[1] === 0) || (s !== 0 && last[1] * last[0] === s))) last[0] *= 2;
        else modes.push([2, s]);
      }
      if (!modes.length) return [1, 0];
      if (modes.length === 1) return modes[0];
      return [modes.map((m) => m[0]), modes.map((m) => m[1])];
    }
    const thr = merge(L.threadBases.map(lin)), val = merge(L.reg.map(lin));
    return `${fmtCute([thr[0], val[0]])}:${fmtCute([thr[1], val[1]])}`;
  }

  const basesText = (L) => ["reg", "lane", "warp"]
    .map((k) => `${k} ${L[k].map((b) => `(${b.join(",")})`).join(" ") || "–"}`).join(" · ");
  const cuteLine = (e) => `${String(e.cute).replace(/\s+/g, "")}${e.tile ? ` · tile (${e.tile})` : ""}`;

  // every thread holds the same elements in both layouts (register numbering may differ)
  function sameOwnership(a, b) {
    if (a.shape.join() !== b.shape.join() || a.numThreads !== b.numThreads || a.numRegs !== b.numRegs) return false;
    for (let t = 0; t < a.numThreads; t++) {
      const held = (L) => range(L.numRegs).map((r) => coordAt(L, r, t).join(",")).sort().join(" ");
      if (held(a) !== held(b)) return false;
    }
    return true;
  }

  // spec tv_layouts entry -> {layout, linear, cute (texts), derived: the form computed from the other}
  function fromSpec(e) {
    let L = null;
    if (e.linear) {
      const g = e.linear;
      L = makeLayout(g.shape, g.reg_bases || g.reg, g.lane_bases || g.lane, g.warp_bases || g.warp);
    }
    if (e.cute) {
      const { shape, stride } = parseCute(e.cute);
      const C = fromTV(shape, stride, e.tile, e.warp_size);
      if (L && !sameOwnership(L, C)) throw new Error("the linear and cute forms give different layouts");
      L = L || C;
    }
    if (!L) throw new Error("a tv_layouts entry needs \"linear\" (shape + reg / lane / warp bases) or \"cute\" (a TV layout + tile)");
    const linear = `shape (${L.shape}) · ${basesText(L)}`;
    const cute = e.cute ? cuteLine(e) : toCute(L);
    return { layout: L, linear, cute, derived: e.linear && e.cute ? null : e.linear ? "cute" : "linear" };
  }

  // ------------------------------------------------------------------ picture
  const SHADES = [0.86, 0.77, 0.68, 0.59];
  const WARP_FILLS = ["#cfe2f3", "#fde2c4", "#d5ecd4", "#f4cccc", "#e1d5f0", "#fff2cc", "#d0e0e3", "#ead1dc"];
  const LENS = ["#e8590c", "#7048e8"];
  const STYLE = (
    "<style>text{font-family:DejaVu Sans Mono,Menlo,Consolas,monospace;font-size:11px}"
    + ".c{text-anchor:middle;font-size:9px}.r{text-anchor:middle;font-size:8px;fill:#333}"
    + ".ax{font-size:9px;fill:#666;paint-order:stroke;stroke:#fff;stroke-width:3px}.k{fill:#444}"
    + ".lc{text-anchor:middle;font-size:11px}.ls{text-anchor:middle;font-size:9px;fill:#333}"
    + ".pt{font-size:12px;font-weight:bold}"
    + ".mh{font-size:12px;text-anchor:middle}.ml{font-size:13px;font-style:italic}.ma{font-size:15px}"
    + ".m1{font-size:12px;text-anchor:middle;font-weight:bold}.m0{font-size:12px;text-anchor:middle;fill:#9a9a9a}"
    + "</style>"
  );

  function hlsToRgb(h, l, s) {
    if (s === 0) return [l, l, l];
    const m2 = l <= 0.5 ? l * (1 + s) : l + s - l * s, m1 = 2 * l - m2;
    const v = (hue) => {
      hue = ((hue % 1) + 1) % 1;
      if (hue < 1 / 6) return m1 + (m2 - m1) * hue * 6;
      if (hue < 0.5) return m2;
      if (hue < 2 / 3) return m1 + (m2 - m1) * (2 / 3 - hue) * 6;
      return m1;
    };
    return [v(h + 1 / 3), v(h), v(h - 1 / 3)];
  }
  const roundEven = (x) => {  // Python round()
    const r = Math.round(x);
    return Math.abs(x % 1) === 0.5 && r % 2 ? r - 1 : r;
  };
  function laneColor(lane) {
    const rgb = hlsToRgb((lane % 16) / 16, SHADES[Math.floor(lane / 16) % 4], 0.62);
    return "#" + rgb.map((v) => roundEven(v * 255).toString(16).padStart(2, "0")).join("");
  }

  function owners(L) {
    const regs = range(L.numRegs).map((r) => regCoord(L, r));
    const out = new Map();
    for (let t = 0; t < L.numThreads; t++) {
      const tc = threadCoord(L, t);
      regs.forEach((rc, r) => {
        const k = xor(tc, rc).join(",");
        const o = out.get(k);
        if (o) o[2] += 1;
        else out.set(k, [t, r, 1]);
      });
    }
    return out;
  }

  function wrapItems(items, widthPx, charPx = 6.7) {
    const lines = [];
    let cur = "";
    const limit = Math.max(20, Math.floor(widthPx / charPx));
    for (const it of items) {
      const cand = cur ? `${cur}  ${it}` : it;
      if (cand.length > limit && cur) { lines.push(cur); cur = "      " + it; } else cur = cand;
    }
    if (cur) lines.push(cur);
    return lines;
  }

  // thread tile (registers) inside warp tile (lanes) inside the block, or null
  function hierarchy(L) {
    if (L.rank !== 1 && L.rank !== 2) return null;
    const src = new Map(), zero = { lane: 0, warp: 0 };
    for (const [kind, bases] of [["reg", L.reg], ["lane", L.lane], ["warp", L.warp]]) {
      for (let i = 0; i < bases.length; i++) {
        const a = atoms(bases[i]);
        if (!a.length) {
          if (kind === "reg") return null;  // duplicated registers
          zero[kind] += 1;
          continue;
        }
        if (a.length !== 1 || src.has(a[0].join(","))) return null;
        src.set(a[0].join(","), [kind, i]);
      }
    }
    const threadTile = [], warpTile = [];
    for (let d = 0; d < L.rank; d++) {
      const kinds = range(bitLength(L.shape[d]) - 1).map((b) => (src.get(`${d},${b}`) || [null])[0]);
      if (kinds.includes(null)) return null;
      let k = 0;
      while (k < kinds.length && kinds[k] === "reg") k++;
      const t = k;
      while (k < kinds.length && kinds[k] === "lane") k++;
      if (kinds.slice(k).includes("lane")) return null;
      threadTile.push(1 << t);
      warpTile.push(1 << k);
    }
    const outerRegs = [...src.entries()].some(([key, [kind]]) => {
      const [d, b] = key.split(",").map(Number);
      return kind === "reg" && 1 << b >= threadTile[d];
    });
    function locate(coord) {
      const idx = { reg: 0, lane: 0, warp: 0 };
      coord.forEach((c, d) => {
        for (let b = 0; b < bitLength(c); b++) {
          if ((c >> b) & 1) {
            const [kind, i] = src.get(`${d},${b}`);
            idx[kind] |= 1 << i;
          }
        }
      });
      return [idx.reg, idx.lane, idx.warp];
    }
    return { threadTile, warpTile, outerRegs, locate, laneCopies: 1 << zero.lane, warpCopies: 1 << zero.warp };
  }

  // the F2 matrix A of w = A v, drawn like the LinearLayout paper: [width, height, render(x, y)]
  function matrixPanel(L) {
    const names = { 1: ["i"], 2: ["m", "n"] }[L.rank] || range(L.rank).map((d) => `d${d}`);
    const dimRows = range(L.rank).reverse().map((d) => [d, bitLength(L.shape[d]) - 1]).filter(([, n]) => n);
    const rows = dimRows.flatMap(([d, n]) => range(n).map((b) => [d, b]));
    const groups = [["Reg", L.reg], ["Lane", L.lane], ["Warp", L.warp]].filter(([, bs]) => bs.length);
    if (!rows.length || !groups.length) return null;
    const cw = 15, ch = 17, gap = 10, xLbr = 40, xLab = xLbr + 9;
    const offs = [];
    let x = xLab + 16 + gap / 2;
    for (const [, bs] of groups) { offs.push(x); x += bs.length * cw + gap; }
    const xEnd = x - gap, xRbr = xEnd + 8, yLine = 20, yRows = 24, yBot = yRows + rows.length * ch + 2;
    const caption = ["w = A v (mod 2)", "v: reg | lane | warp bits", "w: coordinate bits, low bit first"];
    const width = Math.max(xRbr + 6, 6.7 * Math.max(...caption.map((c) => c.length)));
    const height = yBot + 10 + 14 * caption.length;
    function render(x0, y0) {
      const out = [];
      groups.forEach(([h, bs], g) => {
        out.push(`<text class="mh" x="${x0 + offs[g] + bs.length * cw / 2}" y="${y0 + 14}">${h}</text>`);
      });
      const d = [`M${x0 + xLab} ${y0 + yLine}H${x0 + xEnd}`].concat(offs.map((ox) => `M${x0 + ox - gap / 2} ${y0 + yLine}V${y0 + yBot}`));
      let k = 0;
      dimRows.forEach(([dim, n], i) => {
        const y = y0 + yRows + k * ch;
        out.push(`<text class="ml" x="${x0 + xLab}" y="${y + ch / 2 + 4}">${names[dim]}</text>`);
        if (i) d.push(`M${x0 + xLab} ${y}H${x0 + xEnd}`);
        k += n;
      });
      rows.forEach(([dim, b], r) => {
        const y = y0 + yRows + r * ch + ch / 2 + 4;
        groups.forEach(([, bs], g) => {
          bs.forEach((basis, c) => {
            const bit = (basis[dim] >> b) & 1;
            out.push(`<text class="m${bit}" x="${x0 + offs[g] + c * cw + cw / 2}" y="${y}">${bit}</text>`);
          });
        });
      });
      const top = y0 + 2, bot = y0 + yBot + 2;
      d.push(`M${x0 + xLbr + 6} ${top}H${x0 + xLbr}V${bot}H${x0 + xLbr + 6}`);
      d.push(`M${x0 + xRbr - 6} ${top}H${x0 + xRbr}V${bot}H${x0 + xRbr - 6}`);
      out.push(`<path d="${d.join(" ")}" stroke="#222" stroke-width="1.2" fill="none"/>`);
      out.push(`<text class="ma" x="${x0}" y="${(top + bot) / 2 + 5}">A =</text>`);
      caption.forEach((line, i) => out.push(`<text class="k" x="${x0}" y="${bot + 16 + 14 * i}">${esc(line)}</text>`));
      return out;
    }
    return [width, height, render];
  }

  // one cell per element; cells of one thread merge into a block: [width, height, key, render(top)]
  function gridBody(L, highlightThread, cell) {
    let rows, cols, rowStep = 1, rc;
    if (L.rank === 1) {
      cols = Math.min(L.shape[0], 32);
      rows = L.shape[0] / cols;
      rowStep = cols;
      rc = (c) => [Math.floor(c[0] / cols), c[0] % cols];
    } else {
      [rows, cols] = L.shape;
      rc = (c) => c;
    }
    let cw, ch;
    if (cell) [cw, ch] = cell;
    else {
      cw = cols <= 64 ? 34 : Math.max(6, Math.floor(2176 / cols));
      ch = rows <= 64 ? 22 : Math.max(6, Math.floor(1408 / rows));
    }
    const showText = cw >= 26 && ch >= 18, W = L.warpSize;
    const grid = range(rows).map(() => new Array(cols).fill(null));
    for (const [k, o] of owners(L)) {
      const [i, j] = rc(k.split(",").map(Number));
      grid[i][j] = o;
    }
    const mine = new Set();
    if (highlightThread !== null && highlightThread !== undefined) {
      for (let r = 0; r < L.numRegs; r++) mine.add(rc(coordAt(L, r, highlightThread)).join(","));
    }
    const thread = (i, j) => {
      const o = i >= 0 && i < rows && j >= 0 && j < cols ? grid[i][j] : null;
      return o === null ? null : o[0];
    };
    const heads = new Set(), seen = new Set();
    for (let i = 0; i < rows; i++) {
      for (let j = 0; j < cols; j++) {
        if (seen.has(`${i},${j}`) || grid[i][j] === null) continue;
        const t = grid[i][j][0], stack = [[i, j]], block = [];
        seen.add(`${i},${j}`);
        while (stack.length) {
          const [a, b] = stack.pop();
          block.push([a, b]);
          for (const [na, nb] of [[a + 1, b], [a - 1, b], [a, b + 1], [a, b - 1]]) {
            if (!seen.has(`${na},${nb}`) && thread(na, nb) === t) { seen.add(`${na},${nb}`); stack.push([na, nb]); }
          }
        }
        let best = block[0];
        for (const p of block) if (grid[p[0]][p[1]][1] < grid[best[0]][best[1]][1]) best = p;
        heads.add(best.join(","));
      }
    }
    const left = 44, pad = 14;
    const key = [
      "block = one thread: T<thread> once, r<register> per element [xN = N copies]",
      "colour = lane (hue = lane%16, shade = lane/16)",
      "thick line = warp boundary",
    ];
    if (highlightThread !== null && highlightThread !== undefined) key.push(`black outline = thread ${highlightThread}`);
    function render(top) {
      const s = [];
      const stepC = cw >= 20 ? 1 : 8, stepR = ch >= 12 ? 1 : 8;
      for (let j = 0; j < cols; j += stepC) s.push(`<text class="ax" x="${left + j * cw + cw / 2}" y="${top - 6}" text-anchor="middle">${j}</text>`);
      for (let i = 0; i < rows; i += stepR) {
        s.push(`<text class="ax" x="${left - 5}" y="${top + i * ch + ch / 2 + 3}" text-anchor="end">${i * rowStep}</text>`);
      }
      if (L.rank === 2) s.push(`<text class="ax" x="${pad}" y="${top - 6}">m\\n</text>`);
      for (let i = 0; i < rows; i++) {
        for (let j = 0; j < cols; j++) {
          const x = left + j * cw, y = top + i * ch, o = grid[i][j];
          s.push(`<rect x="${x}" y="${y}" width="${cw}" height="${ch}" fill="${o === null ? "#dddddd" : laneColor(o[0] % W)}"/>`);
          if (!showText || o === null) continue;
          const [t, r, k] = o, reg = `r${r}` + (k > 1 ? `x${k}` : "");
          if (heads.has(`${i},${j}`)) {
            s.push(`<text class="c" x="${x + cw / 2}" y="${y + ch / 2 - 1}">T${t}</text>`);
            s.push(`<text class="r" x="${x + cw / 2}" y="${y + ch / 2 + 8}">${reg}</text>`);
          } else {
            s.push(`<text class="r" x="${x + cw / 2}" y="${y + ch / 2 + 3}">${reg}</text>`);
          }
        }
      }
      function edges(differs) {
        const d = [];
        for (let i = 0; i < rows; i++) {
          for (let j = 0; j < cols; j++) {
            const x = left + j * cw, y = top + i * ch;
            if (differs([i, j], [i, j + 1])) d.push(`M${x + cw} ${y}v${ch}`);
            if (differs([i, j], [i + 1, j])) d.push(`M${x} ${y + ch}h${cw}`);
            if (j === 0 && differs([i, j], [i, -1])) d.push(`M${x} ${y}v${ch}`);
            if (i === 0 && differs([i, j], [-1, j])) d.push(`M${x} ${y}h${cw}`);
          }
        }
        return d.join(" ");
      }
      const warp = (p) => { const t = thread(...p); return t === null ? null : Math.floor(t / W); };
      s.push(`<path d="${edges((a, b) => thread(...a) !== thread(...b))}" stroke="#777" stroke-width="0.8" fill="none"/>`);
      s.push(`<path d="${edges((a, b) => warp(a) !== warp(b))}" stroke="#111" stroke-width="2.6" fill="none"/>`);
      if (mine.size) {
        s.push(`<path d="${edges((a, b) => mine.has(a.join(",")) !== mine.has(b.join(",")))}" stroke="black" stroke-width="2.2" fill="none"/>`);
      }
      return s;
    }
    return [left + cols * cw, rows * ch, key, render];
  }

  // block of warp tiles -> lens into one warp tile (lanes) -> lens into one thread tile
  // (registers); the framed top-right cell of a panel is magnified in the next panel
  function lensBody(L, h) {
    const rank = L.rank, T = h.threadTile, Wt = h.warpTile, W = L.warpSize, wrap = 16;
    const sz = (v) => v.join("x");
    const tiles = (n, what) => `${n} ${what}${n > 1 ? "s" : ""}`;
    const counts = (outer, inner) => {
      const n = outer.map((a, i) => Math.floor(a / inner[i]));
      return rank === 1 ? [1, n[0]] : n;
    };
    const origin = (i, j, ext) => (rank === 1 ? [j * ext[0]] : [i * ext[0], j * ext[1]]);
    const phys = (i, j, C) => (rank === 1 && C > wrap ? [Math.floor(j / wrap), j % wrap] : [i, j]);
    const panels = [];
    let [R, C] = counts(L.shape, Wt);
    if (R * C > 1 || h.warpCopies > 1) {
      const cells = [];
      for (let i = 0; i < R; i++) {
        for (let j = 0; j < C; j++) {
          const [reg, , warp] = h.locate(origin(i, j, Wt));
          const small = (h.outerRegs ? [`r+${reg}`] : []).concat(h.warpCopies > 1 ? [`x${h.warpCopies}`] : []);
          cells.push([i, j, WARP_FILLS[warp % WARP_FILLS.length], `w${warp}`, small.join(" ")]);
        }
      }
      const note = h.outerRegs ? "cell: warp, + register offset" : "cell: warp";
      panels.push([[`block ${sz(L.shape)}`, tiles(R * C, "warp tile") + ` of ${sz(Wt)}`, note], [R, C], Wt, cells]);
    }
    [R, C] = counts(Wt, T);
    const lsmall = h.laneCopies > 1 ? `x${h.laneCopies}` : "";
    const lcells = [];
    for (let i = 0; i < R; i++) {
      for (let j = 0; j < C; j++) {
        const lane = h.locate(origin(i, j, T))[1];
        lcells.push([i, j, laneColor(lane), `L${lane}`, lsmall]);
      }
    }
    panels.push([[`warp tile ${sz(Wt)}`, tiles(R * C, "thread tile") + ` of ${sz(T)}`, "cell: lane"], [R, C], T, lcells]);
    if (prod(T) > 1) {
      const unit = new Array(rank).fill(1);
      [R, C] = counts(T, unit);
      const rcells = [];
      for (let i = 0; i < R; i++) for (let j = 0; j < C; j++) rcells.push([i, j, "#eef2f7", `r${h.locate(origin(i, j, unit))[0]}`, ""]);
      panels.push([[`thread tile ${sz(T)}`, `${prod(T)} elements`, "cell: register"], [R, C], unit, rcells]);
    }
    const pad = 14, lm = 30, gap = 70, titleH = 58, geo = [];
    let x = pad + lm;
    for (const [titles, [pR, pC], ext] of panels) {
      const [eh, ew] = rank === 1 ? [1, ext[0]] : ext;
      const [pr, pc] = rank === 1 && pC > wrap ? [Math.ceil(pC / wrap), wrap] : [pR, pC];
      let k = 240 / Math.max(pr * eh, pc * ew);
      k = Math.min(k, (eh === 1 && ew === 1 ? 56 : 160) / Math.max(eh, ew));
      const cw = r1(Math.max(k * ew, 34)), ch = r1(Math.max(k * eh, 26));
      geo.push([x, cw, ch, pr, pc]);
      x = r1(x + Math.max(pc * cw, 7.4 * Math.max(...titles.map((t) => t.length))) + gap + lm);
    }
    const width = x - gap - lm;
    const height = titleH + Math.max(...geo.map(([, , ch, pr]) => pr * ch));
    const key = ["lens: the framed top-right cell of a panel is magnified in the next panel (same colour)", `thread = lane + ${W} * warp`];
    if (h.outerRegs) key.push("register = r+offset of the warp tile + r in the thread tile");
    if (h.warpCopies > 1 || h.laneCopies > 1) key.push("xN = held by N warps / lanes (copies)");
    function render(top) {
      const out = [], y0 = top + titleH;
      for (let n = 0; n < panels.length - 1; n++) {  // lens lines first, everything else on top
        const [px, cw, ch, , pc] = geo[n], [qx, , qch, qpr] = geo[n + 1];
        const d = `M${px + pc * cw} ${y0}L${qx} ${y0}M${px + pc * cw} ${y0 + ch}L${qx} ${y0 + qpr * qch}`;
        out.push(`<path d="${d}" stroke="${LENS[n % 2]}" stroke-width="1.3" stroke-dasharray="5 3" fill="none"/>`);
      }
      panels.forEach(([[t1, t2, t3], [, C2], ext, cells], n) => {
        const [px, cw, ch, pr, pc] = geo[n];
        out.push(`<text class="pt" x="${px}" y="${top + 12}">${esc(t1)}</text>`);
        out.push(`<text class="k" x="${px}" y="${top + 27}">${esc(t2)}</text>`);
        out.push(`<text class="k" x="${px}" y="${top + 41}">${esc(t3)}</text>`);
        for (const [i, j, fill, label, small] of cells) {
          const [pi, pj] = phys(i, j, C2), cx = px + pj * cw, cy = y0 + pi * ch;
          out.push(`<rect x="${cx}" y="${cy}" width="${cw}" height="${ch}" fill="${fill}" stroke="white"/>`);
          if (small) {
            out.push(`<text class="lc" x="${cx + cw / 2}" y="${cy + ch / 2 - 1}">${label}</text>`);
            out.push(`<text class="ls" x="${cx + cw / 2}" y="${cy + ch / 2 + 10}">${esc(small)}</text>`);
          } else {
            out.push(`<text class="lc" x="${cx + cw / 2}" y="${cy + ch / 2 + 4}">${label}</text>`);
          }
        }
        for (let j = 0; j < pc; j++) {
          out.push(`<text class="ax" x="${px + j * cw + cw / 2}" y="${y0 - 4}" text-anchor="middle">${j * ext[ext.length - 1]}</text>`);
        }
        const rowStep = rank === 2 ? ext[0] : wrap * ext[0] * (pr > 1 ? 1 : 0);
        for (let i = 0; i < (rowStep ? pr : 0); i++) {
          out.push(`<text class="ax" x="${px - 4}" y="${y0 + i * ch + ch / 2 + 3}" text-anchor="end">${i * rowStep}</text>`);
        }
        const [color, sw] = n ? [LENS[(n - 1) % 2], 2.4] : ["#333", 1.2];
        out.push(`<rect x="${px}" y="${y0}" width="${pc * cw}" height="${pr * ch}" fill="none" stroke="${color}" stroke-width="${sw}"/>`);
        if (n + 1 < panels.length) {
          out.push(`<rect x="${px + (pc - 1) * cw}" y="${y0}" width="${cw}" height="${ch}" fill="none" stroke="${LENS[n % 2]}" stroke-width="3"/>`);
        }
      });
      return out;
    }
    return [width, height, key, render];
  }

  // a rank-1 or rank-2 layout as an SVG string (rows = dim 0, cols = dim 1); style "auto" (lens
  // when the layout has the hierarchy, else grid), "lens" or "grid"
  function layoutSvg(L, opts = {}) {
    const { title = null, cell = null, matrix = true } = opts;
    const style = opts.style || "auto";
    const highlightThread = opts.highlightThread === undefined ? 0 : opts.highlightThread;
    if (L.rank !== 1 && L.rank !== 2) throw new Error("only rank-1 and rank-2 tiles are drawn");
    if (!["auto", "grid", "lens"].includes(style)) throw new Error(`unknown style ${style}`);
    const h = style === "grid" ? null : hierarchy(L);
    if (style === "lens" && !h) throw new Error("the layout has no reg | lane | warp hierarchy in every dim; use the grid");
    const [bodyW, bodyH, key, renderBody] = h ? lensBody(L, h) : gridBody(L, highlightThread, cell);
    const pad = 14, W = L.warpSize;
    if (opts.bare) {
      const top = h ? 4 : 20, width = Math.trunc(bodyW + pad), height = Math.trunc(top + bodyH + pad);
      return [
        `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
        STYLE,
        `<rect width="${width}" height="${height}" fill="white"/>`,
        ...renderBody(top),
        "</svg>",
      ].join("\n");
    }
    const mat = matrix ? matrixPanel(L) : null;
    const width = Math.trunc(Math.max(bodyW + pad, 760, 2 * pad + (mat ? mat[0] : 0)));
    const head = title !== null ? title
      : `LinearLayout ${L.shape.join("x")}: ${L.numThreads} threads (${L.numWarps} warps x ${W}), ${L.numRegs} regs/thread`;
    const keyLines = wrapItems(key, width - 2 * pad);
    const legend = [];
    for (const [hd, name, bases] of [["reg ", "r", L.reg], ["lane", "l", L.lane], ["warp", "w", L.warp]]) {
      const items = bases.map((b, i) => `${name}${i}${pyTuple(b)}`);
      legend.push(...wrapItems([hd].concat(items.length ? items : ["-"]), width - 2 * pad));
    }
    const rep = L.threadBases.map((b, j) => (b.some((c) => c) ? -1 : j)).filter((j) => j >= 0);
    if (rep.length) legend.push(`zero thread bases (copies): thread-id bits [${rep.join(", ")}]`);
    legend.push("element coordinate = XOR of the bases of all set reg / lane / warp bits");
    const top = 56 + 14 * keyLines.length + 8, swW = 26, swH = 16;
    const ly = top + bodyH + 26, keyY = ly + 16 * legend.length + 14;
    const keyW = 16 * swW, keyH = 12 + swH * Math.floor((W + 15) / 16);
    let foot = keyH, mx = 0, my = 0;
    if (mat) {
      if (pad + keyW + 56 + mat[0] <= width - pad) {
        [mx, my] = [pad + keyW + 56, keyY - 14];
        foot = Math.max(keyH, mat[1] - 14);
      } else {
        [mx, my] = [pad, keyY + keyH + 16];
        foot = keyH + 16 + mat[1];
      }
    }
    const height = Math.trunc(keyY + foot + pad);
    const s = [
      `<svg xmlns="http://www.w3.org/2000/svg" width="${width}" height="${height}" viewBox="0 0 ${width} ${height}">`,
      STYLE,
      `<rect width="${width}" height="${height}" fill="white"/>`,
      `<text x="${pad}" y="26" style="font-size:16px;font-weight:bold">${esc(head)}</text>`,
    ];
    keyLines.forEach((line, k) => s.push(`<text class="k" x="${pad}" y="${48 + 14 * k}" xml:space="preserve">${esc(line)}</text>`));
    s.push(...renderBody(top));
    legend.forEach((line, k) => s.push(`<text x="${pad}" y="${ly + 16 * k}" xml:space="preserve">${esc(line)}</text>`));
    s.push(`<text class="k" x="${pad}" y="${keyY}">lane colour key</text>`);
    for (let lane = 0; lane < W; lane++) {
      const x = pad + (lane % 16) * swW, y = keyY + 8 + Math.floor(lane / 16) * swH;
      s.push(`<rect x="${x}" y="${y}" width="${swW}" height="${swH}" fill="${laneColor(lane)}" stroke="white"/>`);
      s.push(`<text class="c" x="${x + swW / 2}" y="${y + swH - 4}">${lane}</text>`);
    }
    if (mat) s.push(...mat[2](mx, my));
    s.push("</svg>");
    return s.join("\n");
  }

  const TVL = { makeLayout, parseCute, fromTV, toCute, fromSpec, hierarchy, layoutSvg, laneColor };
  if (typeof module === "object" && module.exports) module.exports = TVL;
  else root.TVL = TVL;
})(typeof window !== "undefined" ? window : this);
