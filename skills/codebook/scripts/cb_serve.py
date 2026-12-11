# SPDX-License-Identifier: MIT
"""cb_serve.py — Local HTTP server for codebook with Copilot CLI Q&A,
JSON Patch live edit and direct in-page note CRUD (/api/note).

Copilot calls (/api/ask, /api/edit) run as background jobs: the POST returns a
job id at once and the page polls GET /api/job?id=..., so no HTTP request stays
open for minutes (port forwarders / tunnel proxies drop such idle requests).
"""

import argparse
import http.server
import json
import mimetypes
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid

from cb_ast import collect_python_files, extract_sources_from_html
from cb_render import _render_with_root


def find_copilot_bin() -> str:
    """Locate the native GitHub Copilot CLI binary (preferring /usr/local/bin/copilot over shims)."""
    for cand in ("/usr/local/bin/copilot", os.path.expanduser("~/.local/bin/copilot")):
        if os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return shutil.which("copilot") or ""


def detect_default_model() -> str:
    """Read default model from ~/.copilot/settings.json if configured."""
    sp = pathlib.Path(os.path.expanduser("~/.copilot/settings.json"))
    if sp.is_file():
        try:
            data = json.loads(sp.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("model"):
                return str(data["model"])
        except Exception:
            pass
    return "default"


def _extract_json_object(text: str) -> dict:
    """Extract a JSON object from LLM output (with or without ```json fences)."""
    s = text.strip()
    m = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", s)
    if m:
        return json.loads(m.group(1))
    start = s.find("{")
    end = s.rfind("}")
    if start != -1 and end > start:
        return json.loads(s[start : end + 1])
    return json.loads(s)


def apply_spec_ops(spec: dict, ops: list) -> int:
    """Apply structured patch operations directly to spec dict in memory."""
    applied = 0
    for op in ops:
        if not isinstance(op, dict):
            continue
        kind = op.get("op")
        if kind == "add_inline_note":
            rel, needle, title, body = op.get("file"), op.get("needle"), op.get("title", "精注"), op.get("body", "")
            opts = op.get("opts") if isinstance(op.get("opts"), dict) else None
            if rel and needle and title:
                notes = spec.setdefault("inline_notes", {}).setdefault(rel, [])
                if not any(n[0] == needle and n[1] == title for n in notes):
                    entry = [needle, title, body, opts] if opts else [needle, title, body]
                    notes.append(entry)
                    applied += 1
        elif kind == "set_var_meta":
            name, entry = op.get("name"), op.get("entry")
            if name and isinstance(entry, list) and len(entry) >= 3:
                e = list(entry[:4])
                while len(e) < 4:
                    e.append(None)
                if op.get("file"):
                    spec.setdefault("file_var_overrides", {}).setdefault(op["file"], {})[name] = e
                else:
                    spec.setdefault("var_meta", {})[name] = e
                applied += 1
        elif kind == "set_func_doc":
            key = op.get("key")
            if key and "::" in key:
                fd = spec.setdefault("func_docs", {}).setdefault(
                    key, {"qname": key, "kind": "def", "summary": "", "params": [], "ret": ""}
                )
                if op.get("summary"):
                    fd["summary"] = op["summary"]
                if "ret" in op and op["ret"] is not None:
                    fd["ret"] = op["ret"]
                if isinstance(op.get("params"), list):
                    fd["params"] = op["params"]
                applied += 1
        elif kind == "set_deep_dive":
            key = op.get("key")
            if key and "::" in key and op.get("html"):
                dd = spec.setdefault("func_deep_dives", {}).setdefault(
                    key, {"title": op.get("title", key), "subtitle": op.get("subtitle", ""), "html": ""}
                )
                if op.get("title"):
                    dd["title"] = op["title"]
                if op.get("subtitle"):
                    dd["subtitle"] = op["subtitle"]
                if op.get("mode") == "append" and dd.get("html"):
                    dd["html"] = dd["html"] + "\n" + op["html"]
                else:
                    dd["html"] = op["html"]
                applied += 1
        elif kind == "append_principles":
            if op.get("html"):
                spec["principles_html"] = (spec.get("principles_html") or "") + "\n" + op["html"]
                applied += 1
        elif kind == "append_chapter_intro":
            cid, html_s = op.get("chapter_id"), op.get("html")
            if cid and html_s:
                for ch in spec.get("chapters") or []:
                    if ch.get("id") == cid:
                        ch["intro_html"] = (ch.get("intro_html") or "") + "\n" + html_s
                        applied += 1
                        break
    return applied


def cmd_serve(args):
    book_path = pathlib.Path(args.book).resolve()
    if not book_path.is_file():
        raise SystemExit(f"Book HTML not found: {book_path}")
    serve_dir = book_path.parent
    src_dir = pathlib.Path(args.src).resolve() if args.src else None
    spec_path = pathlib.Path(args.spec).resolve() if args.spec else None
    if spec_path is not None and not spec_path.is_file():
        raise SystemExit(f"Spec JSON not found: {spec_path}")
    can_edit = bool(spec_path)
    copilot_bin = find_copilot_bin()
    model = args.model
    active_model = model or detect_default_model()
    edit_lock = threading.Lock()
    render_lock = threading.Lock()

    # If --src is not provided, extract embedded .py sources from book_path into a temp dir
    # so Copilot CLI always has clean read-only access to the full source tree (e.g. small_m.py).
    tmp_src_ctx = None
    if src_dir and src_dir.exists():
        effective_src, all_rels = collect_python_files(src_dir, args.follow_imports)
        src_origin = str(effective_src)
    else:
        tmp_src_ctx = tempfile.TemporaryDirectory(prefix="codebook_serve_src_")
        effective_src = pathlib.Path(tmp_src_ctx.name)
        all_rels = extract_sources_from_html(book_path, effective_src)
        src_origin = f"extracted {len(all_rels)} files from {book_path.name}"

    def persist_html_sync():
        with render_lock:
            ns = argparse.Namespace(
                spec=str(spec_path),
                out=str(book_path),
                strict=False,
                follow_imports=args.follow_imports,
            )
            _render_with_root(ns, effective_src, all_rels)

    def persist_html_async():
        def _run():
            try:
                persist_html_sync()
            except Exception as exc:
                sys.stderr.write(f"[codebook] background render failed: {exc}\n")

        threading.Thread(target=_run, daemon=True).start()

    ASK_TIMEOUT, EDIT_TIMEOUT, JOB_TTL = 600, 300, 1800
    jobs: dict = {}
    jobs_lock = threading.Lock()

    def start_job(kind: str, fn) -> str:
        """Run fn() (returns a JSON payload dict) in a background thread; return the job id."""
        jid = uuid.uuid4().hex[:16]
        now = time.time()
        with jobs_lock:
            for k in [k for k, j in jobs.items() if j["status"] == "done" and now - j["t1"] > JOB_TTL]:
                del jobs[k]
            jobs[jid] = {"status": "running", "t0": now, "t1": now, "payload": None}

        def _run():
            try:
                payload = fn()
            except subprocess.TimeoutExpired as exc:
                payload = {"ok": False, "error": f"Copilot CLI 响应超时（>{int(exc.timeout)}s），请精简问题后重试。"}
            except Exception as exc:
                payload = {"ok": False, "error": str(exc)}
            with jobs_lock:
                job = jobs[jid]
                job.update(status="done", t1=time.time(), payload=payload)
                took = job["t1"] - job["t0"]
            sys.stderr.write(f"[codebook] {kind} job {jid} finished in {took:.1f}s ok={payload.get('ok')}\n")

        threading.Thread(target=_run, daemon=True).start()
        return jid

    def run_copilot(prompt: str, timeout: int) -> subprocess.CompletedProcess:
        # Prompt goes through stdin: long multi-turn histories can exceed the 128 KB argv limit.
        cmd = [
            copilot_bin, "-s",
            "--no-ask-user", "--no-color", "--no-auto-update",
            "--allow-tool=read",
            "--deny-tool=write",
            "--deny-tool=shell",
            "--add-dir", str(effective_src),
        ]
        if model:
            cmd += ["--model", model]
        return subprocess.run(cmd, input=prompt, cwd=str(effective_src), capture_output=True, text=True, timeout=timeout)

    def ask_job(prompt: str) -> dict:
        proc = run_copilot(prompt, ASK_TIMEOUT)
        reply = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode != 0 or not reply:
            msg = err or reply or f"copilot CLI 退出码 {proc.returncode}"
            if "No authentication" in msg or "login" in msg.lower():
                msg = "本机 copilot CLI 尚未登录认证，请在终端运行 `copilot` 后输入 `/login` 完成授权。"
            return {"ok": False, "error": msg[:600]}
        return {"ok": True, "reply": reply}

    def edit_job(prompt: str) -> dict:
        # The Copilot call runs without edit_lock so /api/note stays responsive meanwhile.
        proc = run_copilot(prompt, EDIT_TIMEOUT)
        raw_out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode != 0 or not raw_out:
            return {"ok": False, "error": (err or raw_out or f"exit {proc.returncode}")[:600]}
        try:
            patch = _extract_json_object(raw_out)
            ops = patch.get("ops") or []
            summary = patch.get("summary") or "已完成热更新。"
        except Exception as pexc:
            return {"ok": False, "error": f"未能解析 Copilot 返回的 JSON Patch：{pexc} | 原始输出：{raw_out[:240]}"}
        with edit_lock:
            spec_obj = json.loads(spec_path.read_bytes().decode("utf-8"))
            applied = apply_spec_ops(spec_obj, ops)
            if applied == 0:
                return {"ok": True, "updated": False, "ops": [], "reply": summary + "（未产生实际变更）"}
            spec_path.write_text(json.dumps(spec_obj, ensure_ascii=False), encoding="utf-8")
            persist_html_async()
        return {"ok": True, "updated": True, "ops": ops, "reply": summary}

    def build_prompt(location: str, context: str, messages: list) -> str:
        src_hint = (
            f"所有完整原始 `.py` 源码均已就绪在当前工作目录 `{effective_src}` 下（如 `small_m.py`、`mega.py`、`comm.py` 等），"
            "你已获授权以**只读方式**直接读取该目录下任意源码文件，不要声称读不到源码；"
        )
        parts = [
            "你是一位正在帮读者精读源码的资深架构师。请使用清晰、精炼的中文直接回答读者的问题。",
            f"要求：1) 紧密结合下方给出的代码/章节上下文作答，{src_hint}2) 严禁修改任何文件或执行写操作；3) 回答直击本质，使用规范 Markdown 排版；若需画图，直接输出 ```svg 代码块，前端会自动渲染为实时矢量图。",
            f"\n【当前阅读位置】{location}",
        ]
        if context:
            parts.append(f"\n【局部上下文】\n{context[:4000]}")
        parts.append("\n【多轮对话历史】")
        for m in messages[-12:]:
            role = "读者" if m.get("role") == "user" else "助手"
            parts.append(f"{role}：{m.get('text', '')}")
        parts.append("\n请直接给出助手对最后一轮读者问题的中文回答：")
        return "\n".join(parts)

    def build_edit_prompt(location: str, context: str, messages: list, instruction: str, spec_meta: dict) -> str:
        parts = [
            "你是一个极速 codebook Patch 生成器。**不要调用任何写文件或 shell 工具**，直接只输出一个合法 JSON 对象（不要输出多余解释）：",
            '格式：{"ops": [...], "summary": "简短中文总结修改了什么"}',
            "支持的 op 类型（可组合多个）：",
            '1. {"op":"add_inline_note","file":"相对.py路径","needle":"目标行上的精确唯一子串","title":"短标题","body":"简短HTML中文精注（可用 [[文件名:行号:序号]] 或 [[文件名:行号:序号|显示文字|click=pin]] 链接到任意精注，悬浮弹出浮窗）","opts":{"display":"below或float","trigger":"both或hover或click","click":"pin或jump或none"}(可选)}',
            '2. {"op":"set_var_meta","name":"变量名","file":null,"entry":["类型","形状/范围","中文含义",null]}',
            '3. {"op":"set_func_doc","key":"相对.py路径::定义行号","summary":"中文功能说明","ret":"返回值(可选)"}',
            '4. {"op":"set_deep_dive","key":"相对.py路径::定义行号","title":"标题","subtitle":"副标题","html":"HTML内容","mode":"append或replace"}',
            '5. {"op":"append_principles","html":"追加到全局原理章节的HTML"}',
            '6. {"op":"append_chapter_intro","chapter_id":"ch1..chN","html":"追加到对应章节引言的HTML"}',
            f"\n【可用文件】{', '.join(spec_meta['files'])}",
            f"【可用章节】{', '.join(spec_meta['chapters'])}",
            f"【当前阅读位置】{location}",
        ]
        if context:
            parts.append(f"\n【局部上下文】\n{context[:3000]}")
        if messages:
            parts.append("\n【刚才的讨论历史】")
            for m in messages[-8:]:
                role = "读者" if m.get("role") == "user" else "助手"
                parts.append(f"{role}：{m.get('text', '')}")
        parts.append(f"\n【读者的修改指令】\n{instruction}")
        parts.append("\n请直接输出 JSON Patch：")
        return "\n".join(parts)

    class Handler(http.server.BaseHTTPRequestHandler):
        def _send_json(self, code: int, obj: dict):
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path == "/api/status":
                ok = bool(copilot_bin)
                reason = "" if ok else "本机未找到 copilot CLI，请运行 curl -fsSL https://gh.io/copilot-install | bash 安装后执行 copilot 并 /login。"
                self._send_json(200, {
                    "available": ok,
                    "can_edit": bool(ok and can_edit),
                    "can_note_edit": bool(can_edit),
                    "backend": "copilot-cli",
                    "copilot_bin": copilot_bin,
                    "model": active_model,
                    "src": str(effective_src),
                    "spec": str(spec_path) if spec_path else "",
                    "reason": reason,
                })
                return

            if parsed.path == "/api/job":
                jid = (urllib.parse.parse_qs(parsed.query).get("id") or [""])[0]
                with jobs_lock:
                    job = dict(jobs[jid]) if jid in jobs else None
                if job is None:
                    self._send_json(404, {"ok": False, "status": "missing", "error": "任务不存在：codebook serve 可能已重启，请重新发送。"})
                    return
                if job["status"] == "running":
                    self._send_json(200, {"ok": True, "status": "running", "elapsed": int(time.time() - job["t0"])})
                else:
                    self._send_json(200, dict(job["payload"], status="done", elapsed=int(job["t1"] - job["t0"])))
                return

            if parsed.path in ("/", "", f"/{book_path.name}"):
                target = book_path
            else:
                rel = urllib.parse.unquote(parsed.path.lstrip("/"))
                cand = (serve_dir / rel).resolve()
                if not str(cand).startswith(str(serve_dir)) or not cand.is_file():
                    self.send_error(404, "Not Found")
                    return
                target = cand
            data = target.read_bytes()
            ctype, _ = mimetypes.guess_type(str(target))
            self.send_response(200)
            self.send_header("Content-Type", (ctype or "application/octet-stream") + ("; charset=utf-8" if (ctype or "").startswith("text/") else ""))
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_POST(self):
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path not in ("/api/ask", "/api/edit", "/api/note"):
                self.send_error(404, "Not Found")
                return
            if parsed.path == "/api/note":
                if not can_edit:
                    self._send_json(400, {"ok": False, "error": "未开启编辑模式（需在 serve 时传入 --spec）。"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(length).decode("utf-8"))
                    action = body.get("action")
                    rel = body.get("file", "")
                    with edit_lock:
                        orig_bytes = spec_path.read_bytes()
                        spec_obj = json.loads(orig_bytes.decode("utf-8"))
                        changed = False
                        summary = ""
                        if action == "add":
                            needle = (body.get("needle") or "").strip()
                            title = (body.get("title") or "").strip()
                            nbody = (body.get("body") or "").strip()
                            opts = body.get("opts") if isinstance(body.get("opts"), dict) and body.get("opts") else None
                            if not (rel and needle and title):
                                self._send_json(400, {"ok": False, "error": "缺少 file / needle / title"})
                                return
                            notes = spec_obj.setdefault("inline_notes", {}).setdefault(rel, [])
                            entry = [needle, title, nbody, opts] if opts else [needle, title, nbody]
                            notes.append(entry)
                            changed = True
                            summary = f"新增精注：{title}"
                        elif action == "update":
                            title = (body.get("title") or "").strip()
                            nbody = (body.get("body") or "").strip()
                            opts = body.get("opts") if isinstance(body.get("opts"), dict) and body.get("opts") else None
                            if not title:
                                self._send_json(400, {"ok": False, "error": "标题不能为空"})
                                return
                            if body.get("is_deep"):
                                dk = body.get("deep_key", "")
                                dd = spec_obj.get("func_deep_dives", {}).get(dk)
                                if dd is not None:
                                    dd["title"] = title
                                    dd["html"] = nbody
                                    dd["subtitle"] = ""
                                    changed = True
                                    summary = f"更新精注：{title}"
                            else:
                                orig_needle = body.get("orig_needle", "")
                                orig_title = body.get("orig_title", "")
                                notes = spec_obj.get("inline_notes", {}).get(rel, [])
                                match_idx = next((idx_n for idx_n, n in enumerate(notes) if n[0] == orig_needle and n[1] == orig_title), -1)
                                if match_idx == -1:
                                    match_idx = next((idx_n for idx_n, n in enumerate(notes) if n[1] == orig_title), -1)
                                if match_idx != -1:
                                    n = notes[match_idx]
                                    notes[match_idx] = [n[0], title, nbody, opts] if opts else [n[0], title, nbody]
                                    changed = True
                                    summary = f"更新精注：{title}"
                        elif action == "delete":
                            if body.get("is_deep"):
                                dk = body.get("deep_key", "")
                                if dk in spec_obj.get("func_deep_dives", {}):
                                    del spec_obj["func_deep_dives"][dk]
                                    changed = True
                                    summary = f"删除精注：{dk}"
                            else:
                                orig_needle = body.get("orig_needle", "")
                                orig_title = body.get("orig_title", "")
                                notes = spec_obj.get("inline_notes", {}).get(rel, [])
                                match_idx = next((idx_n for idx_n, n in enumerate(notes) if n[0] == orig_needle and n[1] == orig_title), -1)
                                if match_idx == -1:
                                    match_idx = next((idx_n for idx_n, n in enumerate(notes) if n[1] == orig_title), -1)
                                if match_idx != -1:
                                    notes.pop(match_idx)
                                    changed = True
                                    summary = f"删除精注：{orig_title}"
                        if not changed:
                            self._send_json(404, {"ok": False, "error": "未找到目标精注条目"})
                            return
                        spec_path.write_text(json.dumps(spec_obj, ensure_ascii=False), encoding="utf-8")
                        persist_html_sync()
                        self._send_json(200, {"ok": True, "summary": summary})
                except Exception as exc:
                    self._send_json(500, {"ok": False, "error": str(exc)})
                return
            if not copilot_bin:
                self._send_json(503, {
                    "ok": False,
                    "error": "本机未检测到 copilot CLI，无法进行实时问答。请先安装并登录：curl -fsSL https://gh.io/copilot-install | bash && copilot (/login)",
                })
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                body = json.loads(self.rfile.read(length).decode("utf-8"))

                if parsed.path == "/api/ask":
                    messages = body.get("messages") or []
                    if not messages:
                        self._send_json(400, {"ok": False, "error": "问题不能为空"})
                        return
                    prompt = build_prompt(body.get("location", ""), body.get("context", ""), messages)
                    self._send_json(202, {"ok": True, "job": start_job("ask", lambda: ask_job(prompt))})
                    return

                # /api/edit — single-turn JSON Patch job; the page hot-applies the returned ops
                if not can_edit:
                    self._send_json(400, {
                        "ok": False,
                        "error": "未开启改书模式：请在启动 serve 时传入 --spec <spec.json>。",
                    })
                    return
                instruction = (body.get("instruction") or "").strip()
                if not instruction:
                    self._send_json(400, {"ok": False, "error": "修改指令不能为空"})
                    return
                with edit_lock:
                    spec_obj = json.loads(spec_path.read_bytes().decode("utf-8"))
                spec_meta = {
                    "files": all_rels,
                    "chapters": [f"{c['id']}({c['title']})" for c in (spec_obj.get("chapters") or [])],
                }
                prompt = build_edit_prompt(
                    body.get("location", ""),
                    body.get("context", ""),
                    body.get("messages") or [],
                    instruction,
                    spec_meta,
                )
                self._send_json(202, {"ok": True, "job": start_job("edit", lambda: edit_job(prompt))})
            except Exception as exc:
                self._send_json(500, {"ok": False, "error": str(exc)})

        def log_message(self, fmt, *margs):
            line = str(margs[0]) if margs else ""
            if "/api/" in line and "/api/job" not in line:
                sys.stderr.write(f"[codebook] {fmt % margs}\n")

    server = http.server.ThreadingHTTPServer((args.host, args.port), Handler)
    status_str = f"copilot CLI ready ({copilot_bin})" if copilot_bin else "WARNING: copilot CLI not found (Q&A will show setup hint)"
    edit_str = f"ENABLED ({spec_path})" if (copilot_bin and can_edit) else "disabled (pass --spec to enable)"
    print(f"Serving {book_path.name} at http://{args.host}:{args.port}/{book_path.name}")
    print(f"Q&A backend: {status_str}")
    print(f"Source tree: {src_origin}")
    print(f"Live edit:   {edit_str}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if tmp_src_ctx is not None:
            tmp_src_ctx.cleanup()


