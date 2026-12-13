---
name: codebook
description: Generate a self-contained, offline interactive HTML reading book ("codebook") for any Python directory or entry file. Embeds 100% of source files inline with sleek code-integrated notes, unified Chinese hover docs for every class/function/nested closure (both definition and call sites), variable hover cards (type, shape, meaning, plus inline SVG layout diagrams for key fragments/tensors/buffers), click-to-jump & find-references, side-by-side deep dives, live Copilot CLI Q&A + spec editing, and architecture/GEMM/Lens SVG diagrams. Use when the user asks to create a reading guide, interactive book, or visual walkthrough for a codebase or kernel directory.
---

# Codebook Workflow

Generate a single-file, 100% offline interactive HTML book for a target Python directory or entry file.

## Step 0: Locate `codebook.py` (Cross-Host / Cross-User Safe)

`codebook.py` is a single-file, zero-dependency Python 3 standard-library CLI.
1. If running locally where the plugin script exists at `scripts/codebook.py` next to this `SKILL.md`, use it directly.
2. Otherwise (e.g. inside a Remote SSH host or Dev Container), fetch it once into `/tmp/codebook.py`:
   ```bash
   test -f /tmp/codebook.py || curl -fsSL https://raw.githubusercontent.com/tingqli/codebook/main/skills/codebook/scripts/codebook.py -o /tmp/codebook.py
   ```

## Step 1: AST Inventory

Run the inventory command on the user's target directory (or single entry file, adding `--follow-imports` if tracing local relative imports):
```bash
python3 /tmp/codebook.py inventory <target> --out /tmp/codebook_inventory.json
```
This outputs:
- Every `.py` file, line count, and module docstring
- Every `class`, `def`, method, and **nested `closure`** (`key: "rel_path::lineno"`, args, annotations, docstring, and body preview)
- Top frequent variable/parameter identifiers (`top_vars`)

## Step 2: Read Source & Design the Book

Read the files in architectural order (entry/API → protocol/scheduling → core compute/logic → low-level helpers) and design:
1. **Chapters**: Group all files into logical reading chapters (`01`, `02`, ...), ensuring **100% of files** from the inventory appear in `chapters`.
2. **Inline SVG Diagrams**:
   - Always include an **overview architecture SVG** (`overview_svg`).
   - For **GPU / GEMM / kernel code**, include:
     - Classic **inverted-L GEMM diagrams** (A on bottom-left, B on top-right, C wave/tile grid on bottom-right)
     - **`flydsl_block` Lens-style colored grids** (magnifying tile → lane → register/fragment, plus LDS XOR-swizzle bank grids when applicable)
   - For **general Python / systems code**, include dataflow, memory/protocol layout, or state-machine SVGs.

## Step 3: Author `book_spec.json`

Write `/tmp/codebook_spec.json` (or a small generator script that emits it) matching this schema:

```json
{
  "title": "深入剖析 <name>：全源码内嵌精读版",
  "badge": "100% 离线全源码精读版",
  "hero_badge": "Repo · Domain",
  "hero_desc": "一句话总览本书覆盖范围与核心设计。",
  "pills": ["N 源码文件全内嵌", "全部函数/Closure 定义+调用悬浮", "变量悬浮+Layout图"],
  "overview_svg": "<div class=\"diagram-box\">...</div>",
  "principles_title": "全局原理与核心流程",
  "principles_html": "<h3>★.1 核心执行流程</h3><p>...</p>",
  "chapters": [
    {"id": "ch1", "num": "01", "title": "章节标题", "files": ["a.py", "b.py"], "intro_html": "<p>...</p>"}
  ],
  "inline_notes": {
    "a.py": [["exact_substring_on_target_line", "短标题", "精炼中文解释（不破坏阅读连贯性）"]]
  },
  "mod_docs": {
    "a.py": "该模块的中文职责总述。"
  },
  "func_docs": {
    "a.py::42": {
      "qname": "Outer.inner",
      "kind": "closure",
      "summary": "中文功能说明（即使没有英文 docstring 也必须分析代码写出）。",
      "params": [["x", "Tensor", "参数含义"]],
      "ret": "返回值类型与含义"
    }
  },
  "var_meta": {
    "acc": ["dict[key, list[rmem f32x4]]", "[key][MR] × (4×f32)", "中文含义", "mfma_c_acc"]
  },
  "file_var_overrides": {
    "b.py": {"lds": ["LDS Ptr", "64 KiB", "该文件特有含义", "lds_b"]}
  },
  "layout_svgs": {
    "mfma_c_acc": "<svg viewBox=\"0 0 330 105\" width=\"330\" height=\"105\">...</svg>"
  },
  "func_deep_dives": {
    "a.py::42": {
      "title": "复杂函数专栏标题",
      "subtitle": "核心算法与流水线拆解",
      "html": "<h4>1. 原理</h4><p>点击 <a class=\"line-jump\" data-jump=\"a.py::60\">L60</a> 联动定位左侧代码...</p>"
    }
  },
  "layout_files": "*",
  "layout_rules": {
    "lane": ["lane0", "lane_div_16"],
    "uniform": ["_u"],
    "gather": {"_bcast_lane": 1},
    "tuple": {"_opaque_tx": ["G", "G", "U"]},
    "cross": ["_quant_fp8"]
  },
  "package": "aiter.ops.flydsl.kernels.mega_moe_gfx942",
  "ext_docs": {
    "flydsl.expr.rocdl.ballot": {"kind": "def", "src": "flydsl 0.5.3 · flydsl/expr/rocdl/__init__.py:L894", "sig": "ballot(res, pred, **kw)", "doc": "Wrap ROCDL ``ballot``...", "code": "...", "zh": "中文一句话说明"}
  }
}
```

### Quality Bar (Mandatory)
- **100% function/closure coverage**: Every single item in `inventory.defs` (including every nested closure without an English docstring) MUST have an entry in `func_docs` with Chinese `summary` and structured `params` (`[name, type, meaning]`).
- **Definition + call-site hover & click-to-jump**: Handled automatically by `codebook.py render` once `func_docs` is populated (clicking any function/closure or variable jumps to its definition line, auto-expands the target file, highlights the line, and pushes onto the `Alt+←` jump-back stack).
- **Side-by-side deep-dive chapters (`func_deep_dives`)**: For the 3–6 most complex functions (e.g. persistent schedulers, K-loops, communication prep/plan), provide dedicated deep-dive walkthroughs in `func_deep_dives` with clickable `<a class="line-jump" data-jump="rel::ln">Lxx</a>` anchors; clicking the function definition or its `📖 精讲` pill opens a closable, resizable right-hand split pane alongside the code.
- **Sleek inline notes**: Keep `inline_notes` concise (1–2 sentences) so they blend smoothly into the code flow.
- **Variable hover + Layout SVGs**: Cover core dimensions, tensors, buffers, thread coordinates, and fragments; attach compact `330px`-wide SVGs in `layout_svgs` for key fragment/vector/LDS/buffer variables.
- **Layout bars (SIMT kernel books)**: Set `layout_files` (`"*"` or a list of files) and every line gets a bar at its left in the color of the lane layout of what it computes (variables tied by dataflow share a color; no annotations), dashed on lines with a lane-dependent cross-lane call; a ● after the line number marks where a class starts, and clicking it tints that class's lines and brings out their bars (again: off). `cb_layout.py` already knows `lane`/`tid`/`tx`, `wave`/`warp`, `readlane`/`readfirstlane`/`ballot`, `shuffle_*` and `fx.gemm`; list the book's own names in `layout_rules`, found by grepping the code for `thread_idx`, `shuffle`, `readlane`, `ballot` and the helpers wrapping them: `lane` (names holding thread coordinates), `uniform_names` (always wave-uniform), `uniform` (calls returning a wave-uniform value), `gather` (call → index argument position; the result takes the index's layout), `tuple` (call → per-element `G` lane / `U` uniform), `cross` (other cross-lane calls). Lists extend the defaults, dicts update them. Check the render summary's `Layout: N classes` and open a kernel: a line computing only wave-uniform values must have no bar (a missing `uniform` rule merges unrelated classes).
- **External names (`ext_docs`)**: what the code imports from outside the book (FlyDSL, torch, the rest of its repo: `rocdl.ballot`, `fx.Int32`, a helper an embedded module re-exports as `_u`) gets tips too. Run `codebook.py externals --src <target> --spec <spec> --package <dotted package of target> --root [LABEL=]DIR ...` with every source root the imports reach: the repo checkout at the commit the book shows (a `git archive` of it), the site-packages of FlyDSL / torch / mori (or a copy of them from the docker image the code runs in), the stdlib. It reads the files (imports nothing) and writes, per import path, kind, signature, docstring, a short body and where it is defined, following re-exports, star imports, `.pyi` stubs, undocumented wrappers (doc of what they call) and torch's `add_docstr`; it prints what it could not find. Then write a one-line Chinese `zh` for every entry (it prints `N without zh`; re-runs keep `zh`); a name it could not find may get a hand-written `{"zh": ...}` entry. Re-run it when the sources change.

## Step 4: Render & Verify

Render into a books-directory layout (`<books_dir>/<name>/<name>_book.html` next to its `spec.json`; use `/tmp/codebook_books` for previews, or the repo's `books/` when publishing) with `--strict`:
```bash
mkdir -p /tmp/codebook_books/<name> && cp /tmp/codebook_spec.json /tmp/codebook_books/<name>/spec.json
python3 /tmp/codebook.py render --src <target> --spec /tmp/codebook_books/<name>/spec.json --out /tmp/codebook_books/<name>/<name>_book.html --strict
```
Confirm:
- `Files: N/N` (all files embedded)
- `missed: 0` (all inline note anchors matched)
- `Defs` equals `inventory.total_defs`
- with `ext_docs`: `External: … (K zh, 0 without entry)`, K = the symbols

Tell the user the output HTML path and a one-line preview command with live multi-turn Copilot CLI Q&A and in-browser book editing (it serves every book in the directory; open `http://127.0.0.1:8080/` and pick one):
```bash
python3 /tmp/codebook.py serve /tmp/codebook_books --port 8080
```
(A book's `spec.json` enables editing: clicking `✏️ 写入电子书` lets Copilot update it and the HTML is re-rendered automatically.)
