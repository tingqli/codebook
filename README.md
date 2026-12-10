# codebook

Cross-repo, cross-host, cross-user VS Code / Claude Code Agent Plugin & portable CLI that turns any Python directory or entry file into a **self-contained, 100% offline interactive HTML reading book** — and lets you clone this repo on any machine to keep reading, asking Copilot, and refining any saved book.

## Features
- **100% embedded source** (zero external links, single HTML file)
- **Unified Chinese hover tooltips** for every `class`, `def`, method, and **nested closure** — works on both **definitions and call sites** (function summary, parameter types & meanings, return value)
- **Click-to-jump to definition (Go to Definition)** for both functions/closures and variables (auto-expands target file, flashes target line, with floating `↩ 返回上一处 (Alt+←)` history stack)
- **Find References popover**: clicking any function/closure definition opens a list of all call/reference sites and jumps directly to any selected one
- **Inline multi-turn Copilot CLI Q&A + Live Book Editing**: click `💬` on any code line, `💬 对本章提问` on any chapter, or select any text to open an inline multi-turn chat box backed by local `copilot` CLI via `codebook.py serve`. Passing `--spec <spec.json>` enables `✏️ 写入电子书` to let Copilot update `spec.json` and auto re-render the HTML (with JSON validation & atomic rollback).
- **Portable cross-machine editing (no original source repo required)**: `codebook.py render --from-html <book.html> --spec <spec.json>` and `codebook.py serve <book.html> --spec <spec.json>` can extract embedded sources directly from the HTML when `--src` is not present on the current machine.
- **Side-by-side deep-dive split view**: clicking a complex function's `📖 精讲` pill opens a closable, resizable right-hand deep-dive chapter alongside the source code, with clickable `Lxx` anchors
- **IDE-style occurrence highlighting**: hovering any function/closure or variable highlights its definition (amber) and all references (blue) simultaneously across open files
- **Variable hover cards** with type, shape, meaning, and inline **SVG layout diagrams** for key fragments / vectors / LDS / buffers
- **Zero dependencies**: `codebook.py` uses only the Python 3 standard library

## Repository Layout

```text
codebook/
├── .claude-plugin/plugin.json        # VS Code / Claude Code Agent Plugin manifest
├── skills/codebook/
│   ├── SKILL.md                      # Fixed 5-step Agent workflow & quality bar
│   └── scripts/codebook.py           # Zero-dependency CLI: inventory / render / serve
└── books/
    └── mega_moe_gfx942/
        ├── spec.json                 # Editable structured spec (chapters, notes, docs, SVGs)
        └── mega_moe_gfx942_book.html # Self-contained offline HTML book
```

## Install as VS Code Agent Plugin

Add `github.com/tingqli/codebook` in VS Code Agent Plugins (`chat.plugins.locations`). Because VS Code stores plugins locally and injects `SKILL.md` into Remote SSH / Dev Container sessions automatically, it works across **all hosts, containers, users, and repos**.

## Continue Refining a Book on Any Machine

Clone this repo on another laptop/server and start `serve` directly (even if the original source repo is NOT cloned there):

```bash
git clone https://github.com/tingqli/codebook.git
cd codebook

# Works standalone without original source repo (extracts source from HTML on re-render):
python3 skills/codebook/scripts/codebook.py serve \
  books/mega_moe_gfx942/mega_moe_gfx942_book.html \
  --spec books/mega_moe_gfx942/spec.json \
  --port 8080

# Or pass --src if the source repo is also available locally (enables cross-file read-only Q&A):
python3 skills/codebook/scripts/codebook.py serve \
  books/mega_moe_gfx942/mega_moe_gfx942_book.html \
  --spec books/mega_moe_gfx942/spec.json \
  --src /path/to/aiter/aiter/ops/flydsl/kernels/mega_moe_gfx942 \
  --port 8080
```

After refining a book via `✏️ 写入电子书` or editing `spec.json`, commit and push `books/<name>/` to sync across machines.

## Generate a New Book

In any repo on any host, ask your Agent:

> 用 `codebook` 给 `path/to/dir` 生成交互式源码精读电子书

Or run the CLI directly:

```bash
python3 skills/codebook/scripts/codebook.py inventory path/to/dir --out /tmp/inv.json
python3 skills/codebook/scripts/codebook.py render --src path/to/dir --spec /tmp/spec.json --out books/<name>/<name>_book.html --strict
```
