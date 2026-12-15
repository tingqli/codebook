---
name: codebook
description: Generate a self-contained, offline interactive HTML reading book ("codebook") for any Python or C / C++ / HIP directory or entry file. Embeds 100% of source files, one file on the page at a time, guided by a tree that unfolds from the public entry down the call graph; each tree node's design doc (with architecture/GEMM/Lens SVG diagrams) sits in the code above the place it explains, code off the main line folds behind capsules, complex stretches carry block notes, and helpers are gathered in one list. Unified Chinese hover docs for every class/function/nested closure (definition and call sites) and variable (type, shape, meaning, layout diagrams), click-to-jump & find-references, live Copilot CLI Q&A + spec editing. Use when the user asks to create a reading guide, interactive book, or visual walkthrough for a codebase or kernel directory.
---

# Codebook Workflow

Generate a single-file, 100% offline interactive HTML book for a target Python or C / C++ / HIP directory or entry file.

## Step 0: Get the Codebook Scripts (Cross-Host / Cross-User Safe)

The CLI is `scripts/codebook.py` together with its sibling modules (`cb_*.py`) and `scripts/assets/`: it runs from that whole directory, on the Python 3 standard library alone.
1. If `scripts/codebook.py` exists next to this `SKILL.md` on the host where the target code is, use that directory.
2. Otherwise fetch the repository once (later runs update it):
   ```bash
   git -C /tmp/codebook pull -q 2>/dev/null || git clone -q --depth 1 https://github.com/tingqli/codebook /tmp/codebook
   ```
   Without git: `curl -fsSL https://github.com/tingqli/codebook/archive/refs/heads/main.tar.gz | tar -xz -C /tmp && mv /tmp/codebook-main /tmp/codebook`.
3. Set `CB=<that directory>/codebook.py` (fetched: `CB=/tmp/codebook/skills/codebook/scripts/codebook.py`); every command below runs `python3 $CB`.

Done when `python3 $CB --help` lists `inventory`, `render`, `externals`, `access`, `serve` and `index`.

## Step 1: AST Inventory

Run the inventory command on the user's target directory (or single entry file, adding `--follow-imports` if tracing local relative imports):
```bash
python3 $CB inventory <target> --out /tmp/codebook_inventory.json
```
This outputs:
- Every `.py` file, line count, and module docstring
- Every `class`, `def`, method, and **nested `closure`** (`key: "rel_path::lineno"`, args, annotations, docstring, and body preview)
- Top frequent variable/parameter identifiers (`top_vars`)

C, C++ and HIP files (`.c .cc .cpp .cxx .h .hh .hpp .hxx .cu .cuh .hip .inl`) are read the same way, without a compiler: a scanner finds classes, structs and unions (a `typedef struct` by its alias), functions, methods, operators and explicit template specializations, keyed by the line of the name; namespaces and enclosing classes make the qname (`anvil::AnvilLib::connect`); a comment that starts its line right above a def is its docstring; parameters, `const` / `constexpr` / `#define` constants are the variables a hover or jump resolves. Preprocessor lines are skipped (both branches of an `#if` are read; macros are not expanded, so the functions a macro generates are not defs: a run of `FOO(a, b)` invocation lines is passed over, and a block note on the macro is how such a family gets explained), and `ext_docs` (Step 3b) covers Python imports only: give the external names of C++ code (runtime APIs, builtins, struct fields) a `var_meta` entry instead.

## Step 2: Read Source & Design the Book

Read the files from the entry point down the call graph (entry/API → its execution paths → their phases → the functions each phase calls → low-level helpers) and design:
1. **Chapters**: Group all files into logical chapters (`01`, `02`, ...) for the file list, ensuring **100% of files** from the inventory appear in `chapters`.
2. **The guided tree (`roadmap`)**: the reading order. Its root is the public interface users call (a class, an entry function); its children are what that runs next (execution paths, phases), and so on down to every sub-function of the main logic. A phase of a long body without a def of its own (a kernel's main flow, one step of it) is a node at its first line. Small and shared helpers stay out of the tree.
3. **Design docs**: every tree node gets a `doc`, the design behind the code at its place, shown in the code above it. Diagrams go into the doc of the place they explain:
   - the root's doc: an **overview architecture SVG** of the modules and paths;
   - for **GPU / GEMM / kernel code**: classic **inverted-L GEMM diagrams** (A on bottom-left, B on top-right, C wave/tile grid on bottom-right) and **`flydsl_block` Lens-style colored grids** (magnifying tile → lane → register/fragment, plus LDS XOR-swizzle bank grids when applicable);
   - for **general Python / systems code**: dataflow, memory/protocol layout, or state-machine SVGs.
4. **Block notes**: long or intricate stretches of code (a loop nest, a handshake, index arithmetic) that a note per line cannot explain.
5. **Helpers**: the small functions worth knowing (atomics, address / buffer wrappers, conversions), one note each.

## Step 3: Author `book_spec.json`

Write `/tmp/codebook_spec.json` (or a small generator script that emits it) matching this schema:

```json
{
  "title": "深入剖析 <name>：全源码内嵌精读版",
  "badge": "100% 离线全源码精读版",
  "hero_badge": "Repo · Domain",
  "hero_desc": "一句话总览本书覆盖范围与核心设计（书架页显示）。",
  "chapters": [
    {"id": "ch1", "num": "01", "title": "章节标题", "files": ["a.py", "b.py"]}
  ],
  "roadmap": [
    {"at": "a.py::12", "title": "Api：对外接口", "doc": "<p>设计说明…</p><div class=\"diagram-box\"><svg ...>...</svg><div class=\"diagram-caption\">图 0-1：模块全景</div></div>",
     "children": [
       {"at": "a.py::40", "title": "fast_path：小批量路径", "doc": "<p>...</p>", "children": []},
       {"at": "b.py::88", "title": "主流程：一次调用的三步", "doc": "<p>见 <a class=\"line-jump\" data-jump=\"b.py::95\">L95</a> ...</p>"}
     ]}
  ],
  "helpers": [
    {"at": "c.py::7", "note": "这个辅助函数做什么（一段中文）。"}
  ],
  "block_notes": {
    "b.py": [{"lines": [120, 158], "title": "段落标题", "html": "<p>这一段在做什么、为什么这样写。</p>"}]
  },
  "symbols": {
    "Wbuf": {"tex": "\\mathcal W", "space": "vgpr", "type": "4×i32", "shape": "$[P][2]$", "desc": "W 预取缓冲（可含 $…$ 与 \\code{…}）", "code": "wbufs[u][p]"},
    "TileStep": {"tex": "", "space": "proc", "desc": "一个 K-tile 的排程", "code": "tile_step", "at": "b.py::269"}
  },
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
  "tv_layouts": {
    "mfma_c": {"title": "MFMA 16×16 的 C 片段", "cute": "((16,4),(4,1)):((16,4),(1,16))", "tile": [16, 16]},
    "mfma_c_linear": {"title": "同一个 layout 的 linear 形式",
      "linear": {"shape": [16, 16], "reg_bases": [[1,0],[2,0]], "lane_bases": [[0,1],[0,2],[0,4],[0,8],[4,0],[8,0]], "warp_bases": []}}
  },
  "token_refs": [
    {"files": ["a.py"], "pattern": "\\b(?:a|args)\\[(?P<ref>\"(?:x|ids|out)\")\\]", "ref": "a.py:72:0"}
  ]
}
```

The guided tree, the helpers and the block notes:
- `roadmap` node: `at` is `"rel::line"`, the line of a def / class (its doc card goes above the first decorator, the node spans the def) or any other line (a phase inside a body: the card goes above that line, the node spans to the end of the def around it), or `"rel"` (the file's top); a node without `at` groups its children. `title` is `名字：一句话`: the tree shows the name in code font followed by the rest; the card shows the whole title after the breadcrumb of its ancestors and ends with links to its children (继续阅读). `doc` is HTML; a node without `doc` at a place another node documents is a cross-reference to that card (a path reached from two parents). The card of a def also shows its `func_docs` parameters and return value (first in the card, folded, open when the doc holds an algorithm) and its uses; its definition then shows no tip while the card is open, so `doc` need not repeat the parameter list.
- `helpers`: `at` the def line, `note` HTML; listed under 🧰 辅助 / 公共小函数, the note shown on the def's folded capsule.
- `block_notes`: per file, `lines` `[first, last]`; the whole note sits above `first` in quiet colors, a line down its right side runs to `last`, and hovering it tints the range.
- On the page every def or class the tree does not pass through (with a body of two lines or more) is folded behind a `⋯` capsule on its signature, and so is each run of three or more import lines.
- Formulas and algorithms (in `doc` and block notes): `\( … \)`, `\[ … \]`, `$$ … $$` are typeset with KaTeX, which the page then carries with its fonts (only when used, so it stays one offline file). A procedure is a paper's algorithm block, `<pre class="algo" title="\Call{Name}{$args$}：what it does">`, one algpseudocode command per line: `\Input{…}`, `\Output{…}`, `\State …`, `\For{…}` / `\ForAll{…}` / `\ForPar{…}` … `\EndFor`, `\While{…}` … `\EndWhile`, `\If{…}` `\ElsIf{…}` `\Else` `\EndIf`, `\Function{Name}{args}` … `\EndFunction`, `\Return …`, `\Comment{…}` at a line's end (a `\For` / `\If` with a statement after its condition is one line, which may start with `\Return`; `%` starts a comment line). In a line: `$…$` math, `\Call{Name}{args}` a procedure (outside `$…$`), `\code{name}` a name of the code, `\textbf{…}` a keyword (a strided loop is `\For{$t = a$ \textbf{to} $b$ \textbf{step} $s$}`, not `t = a, t + s, …`); several targets are assigned as in Python, `$a, b \gets c, d$` (parentheses only for a nested tuple or fields packed into one value, `$\mathrm{rid} \gets (\ell, \mathrm{me}, t)$`); `<`, `>`, `&` escaped as HTML. Each line shows its comment at the left, set toward the statement at the right (a phone puts it under the statement).
- Symbols: every symbol a formula or an algorithm names is an entry of `symbols` (id → `tex`, `space`: `hbm` / `sysmem` / `mmio` / `lds` / `vgpr` / `sgpr` / `const` / `host` / `proc`, `type`, `shape`, `desc`, `code`: its name in the code), written `\v{id}` in the TeX (`$\v{Wbuf}_{\v{u},\v{p}} \gets \v{Wg}[\v{k}]$`); `\Call{Name}` and `\Function{Name}` take the entry of id `Name`, and a procedure's `at` (`"rel::line"`, checked by `--strict`) makes its name a jump there, so an algorithm keeps the links a list of steps had. A symbol shows in the color of where it lives (HBM blue, host system memory cyan, an MMIO register or doorbell orange, LDS amber, VGPR green, SGPR pink; constants plain; the algorithm's caption has the legend), and hovering it shows its meaning, space, type and shape and its code name, so there is no notation table. Give data in HBM a symbol too (an HBM tensor indexed by tile, `$\v{a} \gets \v{Ag}[\v{k}]$`), so loads and stores read as moves between colors.
- Lanes and values (a TV layout's T and V): a register symbol alone is the whole wave's register (every lane its own part; a statement runs on every lane); `\v{g}\lane{\ell}` is its value on lane ℓ (shown g⟨ℓ⟩; the caption then explains ⟨ℓ⟩); a subscript is a value index, one lane's i-th register (`\v{r}_{\v{i}}`, `\v{acc}_{j,m}`) or a data coordinate (route j's `info_j`); a superscript `(d)` is a rank. In a `\ForPar{lane $\ell$}` every register a lane fills for itself carries `\lane{\ell}`; a row or a tile spread over the lanes (`r ← LoadRow(x[t])`) carries none, and its symbol's `desc` says which lane holds which part.
- A spec without `roadmap` (older books) shows `hero_desc`, `overview_svg` and `principles_html` as the first doc and each chapter's `intro_html` at the top of its first file; `func_deep_dives` (`{"rel::line": {title, subtitle, html}}`) still opens as a side pane.

### Quality Bar (Mandatory)
- **100% function/closure coverage**: Every single item in `inventory.defs` (including every nested closure without an English docstring) MUST have an entry in `func_docs` with Chinese `summary` and structured `params` (`[name, type, meaning]`).
- **Definition + call-site hover & click-to-jump**: Handled automatically by `codebook.py render` once `func_docs` is populated (clicking any function/closure or variable jumps to its definition line, opens its file and any fold around it, highlights the line, and pushes onto the `Alt+←` jump-back stack).
- **The guided tree reaches every main-line function**: from the root down the call graph to each sub-function the main logic runs, nested as the calls nest. Small or shared helpers (atomics, address / buffer wrappers, conversions, one-line getters) stay out of it: a def the tree does not pass through is folded, so a tree that skips main-line code hides that code.
- **Design docs stand on their own**: a node's `doc` says what the code at its place does and why (data flow, invariants, protocol, cost, why it cannot deadlock), so the reader understands it without opening the children; it names the children's roles, links lines with `<a class="line-jump" data-jump="rel::ln">Lln</a>` and carries the figures and tables of its level. It does not retell the code line by line: notes do that. A procedure (a K-loop, a protocol, a scheduler) is an algorithm block whose symbols are all in `symbols`, not a numbered list of sentences.
- **Block notes on the hard stretches**: a stretch of 5–60 lines that per-line notes cannot explain (a loop nest, a handshake, a slice / index computation) gets a `block_notes` entry: a title and 1–3 sentences (a figure when it helps).
- **Helpers gathered**: every helper the main line calls and every shared utility of the book's files gets a `helpers` entry with a one-paragraph Chinese `note`.
- **Sleek inline notes**: Keep `inline_notes` concise (1–2 sentences) so they blend smoothly into the code flow.
- **Code that links to its note (`token_refs`)**: code a note explains and that recurs over many lines (a kernel's argument subscripts `a["sym"]`, a config dict's keys) gets a rule, not a note per line: `files` (paths or globs, default all), `pattern` (a Python regex; its group `ref` is the linked text, else the whole match: link one token, e.g. the subscript string), `ref` (the note, `rel:line[:idx]` as in `[[...]]`), optional `display` / `trigger` / `click` as for ref pills. The matched text gets a dotted underline: hover shows the note, a click jumps to its line.
- **Variable hover + Layout SVGs**: Cover core dimensions, tensors, buffers, thread coordinates, and fragments; attach compact `330px`-wide SVGs in `layout_svgs` for key fragment/vector/LDS/buffer variables.
- **Thread-value layouts as data**: every register/lane layout the text explains (MFMA fragments and accumulators, per-lane loads) gets a `tv_layouts` entry instead of a drawn SVG, and the text cites it as `[[tv:name|label]]` (notes, design docs, block notes). The page draws it on demand: hover the ▦ pill for the concise forms, click it for the picture (layer-by-layer lens or per-element grid, as in flydsl_block's figures). A variable whose `var_meta` / `file_var_overrides` 4th field names a `tv_layouts` entry gets that layout drawn in its hover tip (Shift+click: the full picture); `layout_svgs` stays for what is not a thread-value layout (LDS maps, bit fields, buffers). An entry gives one or both forms over a power-of-two tile:
  - `cute`: a CuTe TV layout `(threads,values):(strides)` with `tile` (default: one dimension of threads × values); the flat tile index is column-major, as in CuTe; `warp_size` defaults to 64;
  - `linear`: a Gluon linear layout, the coordinate each `reg` / `lane` / `warp` bit adds (XOR) over `shape`;
  - both: they must give every element the same owner, else the pill shows the error.
  Optional: `title`, `style` (`lens` / `grid`), `highlight_thread` (default 0), `matrix: false` (no F2 matrix). Check every entry with `node -e 'const T=require("<scripts>/assets/tvlayout.js"); for (const [k,e] of Object.entries(require("<spec>").tv_layouts||{})) console.log(k, T.fromSpec(e).cute)'`.

## Step 4: Layout Bars (Per-Lane Kernel Code)

Code that computes per lane (GPU kernels written with `thread_idx`, lane / wave ids, `shuffle`, `readlane`, `ballot`) gets layout bars: every line has a bar at its left in the color of the lane layout of what it computes. `cb_layout.py` finds the classes from dataflow (no annotations); lines with a lane-dependent cross-lane call get a dashed bar, and a ● after the line number marks where a class starts (clicking it tints the class's lines). Code without per-lane values goes on to Step 6.

1. Add `"layout_files": "*"` (or the list of kernel files) to the spec.
2. Grep the code for `thread_idx`, `lane`, `shuffle`, `readlane`, `readfirstlane`, `ballot` and the helpers wrapping them, and name the book's own ones in `layout_rules`. The defaults already know `lane`/`tid`/`tx`, `wave`/`warp`, `readlane`/`readfirstlane`/`ballot`, `shuffle_*` and `gemm`; lists extend them, dicts update them:
   - `lane`: names holding thread coordinates
   - `uniform_names`: names that are always wave-uniform
   - `uniform`: calls returning a wave-uniform value
   - `gather`: call → position of its index argument (the result takes the index's layout)
   - `tuple`: call → per-element `G` (lane) / `U` (uniform)
   - `cross`: other cross-lane calls
   ```json
   "layout_files": "*",
   "layout_rules": {
     "lane": ["lane0", "lane_div_16"],
     "uniform_names": ["wave0"],
     "uniform": ["_u", "_readlane"],
     "gather": {"_bcast_lane": 1},
     "tuple": {"_opaque_tx": ["G", "G", "U"]},
     "cross": ["_quant_fp8"]
   }
   ```

Done when every lane, uniform, gather and cross-lane helper the grep found is in `layout_rules` (Step 7 checks the bars).

## Step 5: Access Layouts (FlyDSL Kernels)

Every memory instruction of a FlyDSL kernel (buffer / global / LDS load, store, atomic) maps (lane, byte) to an address: a thread-value layout. `codebook.py access` reads it off the kernel's compiled IR, and the book shows it as a pill at the end of the line that computes the address (hover: the drawing, LDS in rows of 128 B = its 32 banks; click: the full picture). An access without a static layout (an address from loaded data, a broadcast, a non-linear one) gets a dashed pill saying why. Code that is no FlyDSL kernel goes on to Step 6.

1. Compile every kernel the book shows, once, for one representative configuration, with IR dumps and no GPU: in the image the code runs in, with the FlyDSL version the target pins, set `FLYDSL_DUMP_IR=1 FLYDSL_DUMP_DIR=<dir> FLYDSL_GPU_ARCH=<gfx>` and call `flyc.compile(launcher, *dummy_args, compile_only=True)` on each kernel builder's launcher (integers for pointer and size arguments). Keep each kernel's dump in its own directory (variants of one kernel share FlyDSL's dump name), and keep the script next to the book (`books/<name>/access_dumps.py`; mega_moe_gfx942's is an example).
2. Run:
   ```bash
   python3 $CB access --spec /tmp/codebook_spec.json --dump <dump dir> --dump <dump dir> ...
   ```
   It takes the IR right after `convert_fly_to_rocdl`, evaluates each access's address for every thread of the workgroup (first loop iteration; conditions on kernel arguments or memory taken as met), fits lane and wave bases, attaches each access to the innermost line of its call stack that is not a helper passing the address through, and writes `access_layouts` and `access_kernels` into the spec. `--src-root` names the book's directory as the dump's source locations spell it, when the spec's `package` does not.

Done when it lists every kernel with its memory ops and prints `access_layouts: N lines, M entries (K drawn)`.

## Step 6: External Tips

Names the code imports from outside the target (its framework, torch, the rest of its repo: `rocdl.ballot`, `fx.Int32`, a helper an embedded module re-exports as `_u`) get hover tips from their original source: kind, signature, docstring, short body, and the defining file, version and line.

1. Collect a source root for everything the imports reach, at the versions the code runs with:
   - the target's own repository at the commit the book shows: its checkout, or `git -C <repo> archive <commit> <dirs> | tar -x -C /tmp/cb-roots/<repo>`;
   - each third-party package: the `site-packages` holding it (`python3 -c "import pkg, os; print(os.path.dirname(os.path.dirname(pkg.__file__)))"`); when the code runs in a docker image, copy the `.py` / `.pyi` files out of that image's `site-packages`:
     `docker run --rm --entrypoint bash IMAGE -c 'cd SITE_PACKAGES && find pkg pkg-*.dist-info -name "*.py" -o -name "*.pyi" -o -name METADATA -o -name top_level.txt | tar -cf - -T -' | tar -x -C /tmp/cb-roots/site`;
   - the standard library (`python3 -c "import sysconfig; print(sysconfig.get_paths()['stdlib'])"`).
2. Run:
   ```bash
   python3 $CB externals --src <target> --spec /tmp/codebook_spec.json --package <dotted package of target> --root [LABEL=]DIR ...
   ```
   `--package` names the target directory as an import path (`aiter.ops.flydsl.kernels.mega_moe_gfx942`), so relative imports above it resolve; a book of a whole repository whose packages live under a directory takes `DIR/=PKG` rules instead (`--package python/=`: `python/mori/x.py` is `mori.x`; embed a package's `__init__.py` so the names it re-exports resolve to the book). A root without `LABEL=` is labelled by its dist-info version or git commit (give the repo archive one: `aiter@4bd2c36=/tmp/cb-roots/aiter`). It reads files and imports nothing; it writes `package` and `ext_docs` into the spec and prints the names it could not find.
3. Write a one-line Chinese `zh` into every `ext_docs` entry, and add a `{"zh": ...}` entry for each name it could not find. Re-runs refresh the extracted fields and keep `zh`.

Done when a re-run prints `0 without zh` and its `not found` list holds only names without Python source (C extensions, builtins); a missing root shows up there.

## Step 7: Render & Verify

Render into a books-directory layout (`<books_dir>/<name>/<name>_book.html` next to its `spec.json`; use `/tmp/codebook_books` for previews, or the repo's `books/` when publishing) with `--strict`:
```bash
mkdir -p /tmp/codebook_books/<name> && cp /tmp/codebook_spec.json /tmp/codebook_books/<name>/spec.json
python3 $CB render --src <target> --spec /tmp/codebook_books/<name>/spec.json --out /tmp/codebook_books/<name>/<name>_book.html --strict
```
Confirm:
- `Files: N/N` (all files embedded)
- `missed: 0` (all inline note anchors matched)
- `Defs` equals `inventory.total_defs`
- with `roadmap`: `Roadmap: N nodes (D docs, R refs) | Helpers: H | Folds: F | Block notes: B` with no `bad:` (`--strict` fails on a place that names no def or line of the book); open the page and walk the tree: each node lands on its code with its card above it, and no main-line def stays folded
- with `layout_files`: `Layout: N classes on M lines`, and the `.code-line` of a line computing only wave-uniform values (a `readfirstlane` result, a loop bound) carries no `data-lyl` (a missing `uniform` rule merges unrelated classes)
- with `ext_docs`: `External: … (K zh, 0 without entry)`, K = the symbols
- with `tv_layouts`: `TV layouts: N (M pills, K variables)` with no `unknown:` list
- with `access_layouts`: `Access: N lines, M pills (K drawn)`
- with `token_refs`: `Token refs: N links (M rules)`, N the occurrences a grep of the pattern finds, and no `no note at`

Tell the user the output HTML path and a one-line preview command with live multi-turn Copilot CLI Q&A and in-browser book editing (it serves every book in the directory; open `http://127.0.0.1:8080/` and pick one):
```bash
python3 $CB serve /tmp/codebook_books --port 8080
```
(A book's `spec.json` lets the reader keep conversations: `写入电子书` in a Q&A window stores the conversation as it is in spec `qa_threads`, and the page marks the place it was asked with an icon and lists it under the sidebar's `💬 对话` tab; nothing is written into the docs or notes.)
