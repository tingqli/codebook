#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""codebook.py — Zero-dependency CLI to inventory Python codebases, render interactive HTML
codebooks, serve them with live Q&A/editing, and build the site GitHub Pages serves.

Subcommands:
  inventory <target> [--out FILE] [--follow-imports]
  render    --book <dir> [--site _site] [--strict]            (into the site: _site/books/<name>/)
  render    --book <dir> --out <book.html> [--strict]         (one self-contained page)
  render    --src <target>|--from-html <book.html> --spec <spec.json> --out <book.html> [--strict]
  check     --book <dir> [--file <rel>] [--all]
  site      [--books-dir books] [--out _site] [--strict]     (every book, index.html, assets/)
  migrate   --book <dir> [--source owner/repo@commit:path]  (old book -> src/ + spec/)
  externals --src <target>|--from-html <book.html> --spec <spec.json> --root [LABEL=]DIR ... [--package P]
  access    --spec <spec.json> --dump <FlyDSL IR dump dir> ... [--src-root DIR]
  serve     [books_dir] [--port 8080]     (default books/; pick a book on the index page)
"""

import argparse
import pathlib
import sys

_SCRIPTS_DIR = str(pathlib.Path(__file__).resolve().parent)
if _SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, _SCRIPTS_DIR)

from cb_access import cmd_access
from cb_ast import cmd_inventory
from cb_check import cmd_check
from cb_ext import cmd_externals
from cb_render import cmd_migrate, cmd_render, cmd_site
from cb_serve import cmd_serve


def main():
    ap = argparse.ArgumentParser(prog="codebook.py")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_inv = sub.add_parser("inventory", help="AST-inventory a Python directory or entry file")
    p_inv.add_argument("target", help="Directory or entry .py file")
    p_inv.add_argument("--out", help="Write JSON inventory to file (else stdout)")
    p_inv.add_argument("--follow-imports", action="store_true", help="Follow local relative imports from an entry file")
    p_inv.set_defaults(func=cmd_inventory)

    p_ren = sub.add_parser("render", help="Render a book: into the site (--book; _site/books/<name>/) or as one self-contained HTML (--out)")
    p_ren.add_argument("--book", help="Book directory: spec/ (or spec.json) with its sources in src/")
    p_ren.add_argument("--site", help="With --book and no --out: the site directory (default: _site/ next to books/)")
    p_ren.add_argument("--src", help="Source directory or entry .py file")
    p_ren.add_argument("--from-html", help="Fallback: extract embedded sources from an existing codebook .html when --src is unavailable")
    p_ren.add_argument("--spec", help="Path to spec.json (without --book)")
    p_ren.add_argument("--out", help="Output .html path (one self-contained page)")
    p_ren.add_argument("--follow-imports", action="store_true")
    p_ren.add_argument("--strict", action="store_true", help="Fail if any file or inline note anchor is missed (--book with spec/: if check finds an error)")
    p_ren.set_defaults(func=cmd_render)

    p_chk = sub.add_parser("check", help="List every problem of a book's spec/ against its src/ (exit 1 on an error); writes nothing")
    p_chk.add_argument("--book", required=True, help="Book directory (spec/ + src/)")
    p_chk.add_argument("--file", help="Every item of this source file (its path under src/)")
    p_chk.add_argument("--all", action="store_true", help="Every item (default: counts and the first 5 per check)")
    p_chk.set_defaults(func=cmd_check)

    p_site = sub.add_parser("site", help="Build the whole site (what GitHub Pages serves): every book, index.html, assets/")
    p_site.add_argument("--books-dir", default="books", help="Directory of books/<name>/ (default: books)")
    p_site.add_argument("--out", default="_site", help="Site directory (default: _site)")
    p_site.add_argument("--title", default="codebook", help="Landing page title")
    p_site.add_argument("--strict", action="store_true", help="Fail if check finds an error in a book with spec/")
    p_site.set_defaults(func=cmd_site)

    p_mig = sub.add_parser("migrate", help="Turn an old book (<name>_book.html + spec.json) into src/ + spec/ + snapshot.json; the old files are deleted when check finds no error")
    p_mig.add_argument("--book", required=True, help="Book directory books/<name>/")
    p_mig.add_argument("--source", help="Where the sources come from, for snapshot.json: owner/repo@commit:path")
    p_mig.add_argument("--site", help="Site directory to render into (default: _site/ next to books/)")
    p_mig.set_defaults(func=cmd_migrate)

    p_ext = sub.add_parser("externals", help="Write the tips of the names the book imports from outside it into spec.json (ext_docs)")
    p_ext.add_argument("--src", help="Source directory of the book")
    p_ext.add_argument("--from-html", help="Else: the sources embedded in a rendered book")
    p_ext.add_argument("--spec", required=True, help="spec.json to update (hand-written zh summaries are kept)")
    p_ext.add_argument("--root", action="append", default=[], help="[LABEL=]DIR holding imported packages as source (a repo checkout, site-packages); repeat; LABEL defaults to the dist-info version or git commit")
    p_ext.add_argument("--package", default=None, help="Dotted package of the book's directory, for relative imports above it, "
                       "or comma-separated DIR/=PKG rules for packages under a subdirectory (python/=) (stored in the spec)")
    p_ext.set_defaults(func=cmd_externals)

    p_acc = sub.add_parser("access", help="Write the thread-value layout of every memory instruction of FlyDSL kernels (from their IR dumps) into spec.json (access_layouts)")
    p_acc.add_argument("--spec", required=True, help="spec.json to update")
    p_acc.add_argument("--dump", action="append", required=True, help="A kernel's FLYDSL_DUMP_IR=1 directory (or its IR file after convert_fly_to_rocdl); repeat per kernel")
    p_acc.add_argument("--src-root", default=None, help="The book's directory as the dump's source locations name it (default: from the spec's package, e.g. /aiter/ops/flydsl/kernels/mega_moe_gfx942/)")
    p_acc.set_defaults(func=cmd_access)

    p_srv = sub.add_parser("serve", help="Serve a books directory with live Q&A and note editing (pick a book in the browser)")
    p_srv.add_argument("books_dir", nargs="?", default="books", help="Directory of books/<name>/ (<name>_book.html + spec.json); default: books")
    p_srv.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    p_srv.add_argument("--port", type=int, default=8080, help="Bind port (default: 8080)")
    p_srv.add_argument("--model", default="", help="Optional --model passed to copilot CLI")
    p_srv.add_argument("--no-web", action="store_true", help="Answer without web access (by default Copilot may fetch web pages when an answer needs them)")
    p_srv.set_defaults(func=cmd_serve)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
