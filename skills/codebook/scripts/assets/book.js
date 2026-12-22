(async () => {
  // where book.js came from: its directory holds katex/ (a single-file page: "", KaTeX is inline);
  // read before the first await, while this script is document.currentScript
  const ASSETS = document.currentScript && document.currentScript.src
    ? document.currentScript.src.split(/[?#]/)[0].replace(/[^/]*$/, "") : "";
  const root = document.documentElement;
  // the theme follows the OS setting, live (light pages dim around big code cells: initCodeDim)
  const darkOs = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)");
  const followOs = () => root.setAttribute("data-theme", darkOs && darkOs.matches ? "dark" : "light");
  followOs();
  if (darkOs && darkOs.addEventListener) darkOs.addEventListener("change", followOs);
  // 浅色设计说明: the switch in the 目录's header puts the design cards on light paper (html.doc-light).
  // One setting for every book, remembered like the sidebar's; set before any file is built, and
  // followed when another open book changes it
  (function initDocLight() {
    const sw = document.getElementById("opt-doc-light"), KEY = "codebook:doc-light";
    let on = false;
    try { on = localStorage.getItem(KEY) === "1"; } catch (_) {}
    const apply = () => {
      root.classList.toggle("doc-light", on);
      if (sw) sw.checked = on;
    };
    apply();
    if (sw) sw.addEventListener("change", () => {
      on = sw.checked;
      try { localStorage.setItem(KEY, on ? "1" : "0"); } catch (_) {}
      apply();
    });
    window.addEventListener("storage", e => {
      if (e.key !== KEY) return;
      on = e.newValue === "1";
      apply();
    });
  })();
  // ===== The book's data =====
  // A page of `render --book` (the site) fetches it from data/ next to it: boot.json when it opens
  // (revalidated every time), a file's fragment when the file is first shown, refs.json / ext.json
  // when a list of uses or an external name's full doc is first opened. A single-file page
  // (render --out) carries the same JSON in <script type="application/json"> blocks: #cb-boot,
  // #cb-refs, #cb-ext and one [data-cb-file="<slug>"] per file.
  const FORMAT = 1;
  const viewsEl = document.getElementById("file-views");
  async function getJson(url, opts) {
    const r = await fetch(url, opts);
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return r.json();
  }
  // a message in place of the code, with a 重试 button: resolves when it is clicked
  function pageMessage(msg, retry) {
    viewsEl.innerHTML = `<div class="cb-page-msg"><p></p>${retry ? '<button type="button">重试</button>' : ""}</div>`;
    viewsEl.querySelector("p").textContent = msg;
    return new Promise(res => {
      const b = viewsEl.querySelector("button");
      if (b) b.onclick = () => { viewsEl.innerHTML = ""; res(); };
    });
  }
  async function loadBoot() {
    const el = document.getElementById("cb-boot");
    if (el) return JSON.parse(el.textContent);
    for (;;) {
      try {
        return await getJson("data/boot.json", { cache: "no-cache" });
      } catch (err) {
        await pageMessage(`读取这本书的数据（data/boot.json）失败：${err.message}`, true);
      }
    }
  }
  const BOOK = await loadBoot();
  if (BOOK.format !== FORMAT) {
    pageMessage("页面脚本与这本书的数据版本不一致（书刚更新过）：请强制刷新页面（Ctrl + Shift + R）。", false);
    return;
  }
  // a JSON file loaded once, on first use (embedded: the block of that id)
  const lazyJson = {};
  function loadOnce(id, url) {
    return lazyJson[id] || (lazyJson[id] = (async () => {
      const el = document.getElementById(id);
      return el ? JSON.parse(el.textContent) : getJson(url);
    })().catch(err => { delete lazyJson[id]; throw err; }));
  }
  // every use of a def / an external name: key -> [[rel, line, line text]] (counts: REF_COUNT)
  const loadRefs = () => loadOnce("cb-refs", `data/refs.json?v=${BOOK.refs_v}`);
  // the external names in full (EXT_DOCS: their tips): zh, zh_full, sig, doc, via, code
  const loadExt = () => loadOnce("cb-ext", `data/ext.json?v=${BOOK.ext_v}`);
  // KaTeX, for the first file with formulas or algorithms (a single-file page has it inline)
  let katexP = null;
  function loadKatex() {
    if (window.katex || !ASSETS) return Promise.resolve();
    return katexP || (katexP = Promise.all([
      ["link", { rel: "stylesheet", href: ASSETS + "katex/katex.min.css" }],
      ["script", { src: ASSETS + "katex/katex.min.js" }],
    ].map(([tag, attrs]) => new Promise(res => {
      const el = Object.assign(document.createElement(tag), attrs);
      el.onload = el.onerror = res;
      document.head.appendChild(el);
    }))));
  }
  const VAR_META = BOOK.var_meta;
  const LAYOUT_SVGS = BOOK.layout_svgs;
  const FUNC_DOCS = BOOK.func_docs;
  const SHORT_NOTES = BOOK.short_notes;
  const NOTE_BY_LOC = BOOK.note_by_loc;
  const MOD_DOCS = BOOK.mod_docs;
  const LY_INFO = BOOK.ly_info;
  // What the book imports from outside it, by import path (spec ext_docs), for the tips: kind,
  // src, sig, op, zh, doc (its first paragraph), code (its first lines, without doc and zh)
  const EXT_DOCS = BOOK.ext;
  // how many uses each def / external name ("x::" + path) has (the lists: loadRefs)
  const REF_COUNT = BOOK.ref_counts;
  // Thread-value layouts by name (spec tv_layouts): cute + tile and / or linear bases, title, style
  const TV_LAYOUTS = BOOK.tv_layouts;
  // The files (in chapter order): rel, slug, lines, funcs, notes, ly (layout bars), mod, ch, v
  // (its fragment's version), math (it needs KaTeX)
  const FILES = BOOK.files;
  // The guided tree (spec roadmap): top ids, nodes by id {rel, line, start, end, title, parent,
  // kids, ref, card, go: [rel, line] of the place a click goes to}
  const TREE = BOOK.tree;
  // The helpers' list (spec helpers): at, name, note (HTML; without it: the def's summary)
  const HELPERS = BOOK.helpers;
  const helperNote = hp => (hp.note !== undefined ? hp.note : (FUNC_DOCS[hp.at] || {}).summary || "");
  // The symbols formulas and algorithms write as \v{id} (spec symbols): id -> {tex, space (hbm /
  // lds / vgpr / sgpr / const / host / proc), type, shape, desc, code}
  const SYMS = BOOK.symbols;
  // Conversations saved into the book with 写入电子书 (spec qa_threads): id, loc, at (where it was
  // asked), title, ctx, messages [{role, text, urls}], created, updated
  const QA_THREADS = BOOK.qa_threads;
  // the locals of the files built so far: "rel::line::name" -> [type, value, comment, scope]
  const LOCAL_DEFS = {};
  const SPACES = { hbm: "HBM", sysmem: "主机内存", mmio: "MMIO 门铃", lds: "LDS", vgpr: "VGPR 寄存器", sgpr: "SGPR 标量", const: "常量", host: "主机", proc: "过程" };
  // the sidebar from the book (the page may be a cached copy from before an update)
  document.title = BOOK.title;
  for (const [sel, text] of [[".book-badge", BOOK.badge], [".sidebar-title", BOOK.title], [".sidebar-sub", BOOK.subtitle]]) {
    const el = document.querySelector(sel);
    if (el) el.textContent = text;
  }
  document.getElementById("toc-ch").innerHTML = BOOK.toc_tree;
  document.getElementById("toc-fl").innerHTML = BOOK.toc_files;
  document.getElementById("tab-fl").textContent = `📄 ${FILES.length} 个文件`;
  const tabCh = document.getElementById("tab-ch"), tabFl = document.getElementById("tab-fl"), tabQa = document.getElementById("tab-qa");
  const tocCh = document.getElementById("toc-ch"), tocFl = document.getElementById("toc-fl"), tocQa = document.getElementById("toc-qa");
  const TABS = [[tabCh, tocCh], [tabFl, tocFl], [tabQa, tocQa]].filter(([t, n]) => t && n);
  function showTab(btn) {
    for (const [t, n] of TABS) {
      t.classList.toggle("active", t === btn);
      n.classList.toggle("hidden", t !== btn);
    }
  }
  for (const [t] of TABS) t.onclick = () => showTab(t);
  // 目录: a docked sidebar on wide screens, a panel over the page on narrow ones; closed, it is the
  // square #toc-btn. The wide-screen choice is remembered across books and applied before the first
  // slide can show; on narrow screens the panel starts closed and closes again once a link is picked.
  (function initSideToggle() {
    const btn = document.getElementById("side-toggle"), tocBtn = document.getElementById("toc-btn");
    const side = document.querySelector("aside.sidebar"), backdrop = document.getElementById("toc-backdrop");
    if (!btn || !tocBtn || !side || !backdrop) return;
    const KEY = "codebook:sidebar-collapsed";
    const narrow = window.matchMedia("(max-width: 1020px)");
    let wideCollapsed = false, narrowOpen = false;
    try { wideCollapsed = localStorage.getItem(KEY) === "1"; } catch (_) {}
    const apply = () => {
      const collapsed = narrow.matches ? !narrowOpen : wideCollapsed;
      document.body.classList.toggle("side-collapsed", collapsed);
      btn.setAttribute("aria-expanded", String(!collapsed));
      tocBtn.setAttribute("aria-expanded", String(!collapsed));
    };
    const setOpen = open => {
      if (narrow.matches) narrowOpen = open;
      else {
        wideCollapsed = !open;
        try { localStorage.setItem(KEY, open ? "0" : "1"); } catch (_) {}
      }
      apply();
    };
    document.body.classList.add("side-init");
    apply();
    requestAnimationFrame(() => requestAnimationFrame(() => document.body.classList.remove("side-init")));
    btn.addEventListener("click", () => setOpen(false));
    tocBtn.addEventListener("click", () => setOpen(true));
    backdrop.addEventListener("click", () => setOpen(false));
    side.addEventListener("click", e => {
      if (narrow.matches && e.target.closest("nav.toc a[data-goto-node], nav.toc a[data-goto-helper], nav.toc a[data-file], nav.toc a[data-th]")) setOpen(false);
    });
    const onWidth = () => { narrowOpen = false; apply(); };
    if (narrow.addEventListener) narrow.addEventListener("change", onWidth);
    else if (narrow.addListener) narrow.addListener(onWidth);
  })();
  // position: fixed pins to the layout viewport, which pinch-zoom (and, on phones, content wider than
  // the screen) leaves partly off screen. Two layers follow the visual viewport: #cb-vv holds the
  // floating controls (目录, 返回上一处), counter-scaled so they keep their screen size; #cb-pop holds
  // the popups at page scale, so pinch-zoom enlarges them like the page (--vvw / --vvh: its size).
  (function initVisualViewport() {
    const layer = document.getElementById("cb-vv"), pops = document.getElementById("cb-pop"), vv = window.visualViewport;
    if (!layer || !vv) return;
    let placed = "";
    function place() {
      const s = vv.scale, key = `${vv.offsetLeft},${vv.offsetTop},${vv.width},${vv.height},${s}`;
      if (key === placed) return;
      placed = key;
      layer.style.width = vv.width * s + "px";
      layer.style.height = vv.height * s + "px";
      layer.style.transform = `translate(${vv.offsetLeft}px, ${vv.offsetTop}px) scale(${1 / s})`;
      if (pops) {
        pops.style.width = vv.width + "px";
        pops.style.height = vv.height + "px";
        pops.style.transform = `translate(${vv.offsetLeft}px, ${vv.offsetTop}px)`;
        pops.style.setProperty("--vvw", vv.width + "px");
        pops.style.setProperty("--vvh", vv.height + "px");
      }
    }
    vv.addEventListener("resize", place);
    vv.addEventListener("scroll", place);
    window.addEventListener("scroll", place, { passive: true });
    place();
  })();
  // Popups are placed in #cb-pop px (CSS px from the visual viewport's top-left); getBoundingClientRect()
  // and clientX/Y are layout-viewport px.
  const vvLayer = document.getElementById("cb-pop") || document.getElementById("cb-vv");
  function vvPoint(x, y) {
    const v = window.visualViewport;
    return v ? [x - v.offsetLeft, y - v.offsetTop] : [x, y];
  }
  function vvRect(el) {
    const r = el.getBoundingClientRect(), [left, top] = vvPoint(r.left, r.top), [right, bottom] = vvPoint(r.right, r.bottom);
    return { left, top, right, bottom, width: right - left, height: bottom - top };
  }
  function vvSize() {
    const v = window.visualViewport;
    return v ? [v.width, v.height] : [window.innerWidth, window.innerHeight];
  }
  // ===== Files: one on the page at a time, built from its fragment on first use =====
  const FILE_META = {};
  for (const f of FILES) FILE_META[f.rel] = f;
  const FILE_BY_SLUG = {};
  for (const f of FILES) FILE_BY_SLUG[f.slug] = f.rel;
  let SOURCES = null;
  const srcLineCache = {};
  // the source lines of a file: a single-file page carries every file verbatim (cb-sources); a
  // site page has those of the files built (every line is a row of the view, folded or not)
  function sourceLines(rel) {
    if (srcLineCache[rel]) return srcLineCache[rel];
    if (!SOURCES) {
      const el = document.getElementById("cb-sources");
      try { SOURCES = el ? JSON.parse(el.textContent) : {}; } catch (_) { SOURCES = {}; }
    }
    if (SOURCES[rel] !== undefined) return (srcLineCache[rel] = SOURCES[rel].split("\n"));
    if (!views[rel]) return null;
    return (srcLineCache[rel] = Array.from(views[rel].querySelectorAll(".code-line > .lc"), el => (el.textContent === "\u00a0" ? "" : el.textContent)));
  }
  const views = {}, building = {};
  let curRel = "";
  // a file's view (a promise): its fragment fetched (or embedded) and built once; null if it fails
  function fileView(rel) {
    if (views[rel]) return Promise.resolve(views[rel]);
    return building[rel] || (building[rel] = buildView(rel).finally(() => { delete building[rel]; }));
  }
  async function buildView(rel) {
    const meta = FILE_META[rel];
    if (!meta) return null;
    let frag;
    const el = document.querySelector(`script[data-cb-file="${CSS.escape(meta.slug)}"]`);
    const math = meta.math ? loadKatex() : null;
    if (el) frag = JSON.parse(el.textContent);
    else {
      document.body.classList.add("cb-loading");
      try {
        frag = await getJson(`data/files/${meta.slug}.json?v=${meta.v}`);
      } catch (err) {
        showToast(`读取 ${rel} 失败（${err.message}），请再点一次重试`, true);
        return null;
      } finally {
        if (!Object.keys(building).some(r => r !== rel)) document.body.classList.remove("cb-loading");
      }
      if (frag.v !== meta.v) showToast("这本书刚更新过：请刷新页面，读到前后一致的版本", true);
    }
    if (math) await math;
    if (views[rel]) return views[rel];
    addLocalDefs(frag.local_defs || {});
    const tpl = document.createElement("template");
    tpl.innerHTML = frag.html;
    const sec = tpl.content.firstElementChild;
    viewsEl.appendChild(sec);
    views[rel] = sec;
    initFileView(sec, rel);
    if (bnRangeObs) bnRangeObs.observe(sec.querySelector(".src-body"));
    return sec;
  }
  // Navigations wait for a file's view; one started later wins (a slow fragment does not take the
  // page back to where an earlier click went)
  let navSeq = 0;
  async function viewFor(rel) {
    const seq = ++navSeq;
    const sec = await fileView(rel);
    return sec && seq === navSeq ? sec : null;
  }
  // Put the built view of rel on the page (keepScroll: the caller scrolls) -> its section
  function switchTo(rel, keepScroll) {
    const sec = views[rel];
    if (!sec) return null;
    if (curRel !== rel) {
      if (curRel && views[curRel]) views[curRel].classList.remove("active");
      sec.classList.add("active");
      curRel = rel;
      closeRefsPop();
      tip.style.display = "none";
      activeTok = null;
      clearSymHi();
      onFileShown(rel);
      if (!keepScroll) window.scrollTo({ top: 0, behavior: "instant" });
    }
    return sec;
  }
  // Show file rel -> its section (null: it failed, or another navigation came after)
  async function showFile(rel, keepScroll) {
    return (await viewFor(rel)) ? switchTo(rel, keepScroll) : null;
  }
  // a folded body (def / class / imports) open or closed, its capsule following
  function setFold(f, open) {
    if (!f || f.classList.contains("open") === open) return;
    f.classList.toggle("open", open);
    const sec = f.closest(".file-view");
    const pill = sec && sec.querySelector(`.fold-pill[data-fold="${CSS.escape(f.id)}"]`);
    if (pill) pill.classList.toggle("open", open);
  }
  // open the folds around a line (or any element in a file view)
  function revealLine(el) {
    for (let f = el && el.closest(".fold"); f; f = f.parentElement && f.parentElement.closest(".fold")) setFold(f, true);
  }
  function openFile(id) {
    const rel = FILE_BY_SLUG[id];
    if (rel) showFile(rel);
  }
  function escHtml(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/`([^`]+)`/g, "<code>$1</code>");
  }
  let toastTimer = null;
  function showToast(msg, isError = false) {
    let el = document.getElementById("cb-toast");
    if (!el) {
      el = document.createElement("div");
      el.id = "cb-toast";
      document.body.appendChild(el);
    }
    el.className = isError ? "err" : "";
    el.textContent = msg;
    el.style.display = "block";
    if (toastTimer) clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { el.style.display = "none"; }, isError ? 4200 : 1800);
  }
  function attachPillSpinner(pill) {
    if (!pill) return null;
    pill.classList.add("saving");
    const sp = document.createElement("span");
    sp.className = "note-spinner";
    sp.title = "正在保存并更新 HTML...";
    pill.appendChild(sp);
    return () => { sp.remove(); pill.classList.remove("saving"); };
  }

  // ===== Auto Symbol & File:Line Linkifier for Notes, Popovers & Copilot Q&A =====
  const ALL_FILES = new Set();
  const FILE_BY_BASE = {};
  for (const { rel } of FILES) {
    ALL_FILES.add(rel);
    const base = rel.split("/").pop();
    if (!FILE_BY_BASE[base]) FILE_BY_BASE[base] = rel;
  }
  const FUNC_BY_FILE = {};
  const FUNC_BY_NAME = {};
  for (const [fkey, info] of Object.entries(FUNC_DOCS)) {
    const rel = fkey.split("::")[0];
    const bare = (info.qname || "").split(".").pop();
    if (!bare) continue;
    (FUNC_BY_FILE[rel] = FUNC_BY_FILE[rel] || {})[bare] = fkey;
    if (!FUNC_BY_NAME[bare] || info.kind === "def" || info.kind === "class") {
      FUNC_BY_NAME[bare] = fkey;
    }
  }
  const LOCAL_BY_FILE = {};
  // a built file's locals: LOCAL_DEFS, and by file and name the first def place of each
  function addLocalDefs(defs) {
    for (const [k, v] of Object.entries(defs)) {
      LOCAL_DEFS[k] = v;
      const parts = k.split("::");
      if (parts.length === 3) {
        const [rel, ln, nm] = parts;
        const m = (LOCAL_BY_FILE[rel] = LOCAL_BY_FILE[rel] || {});
        if (!m[nm]) m[nm] = `${rel}::${ln}`;
      }
    }
  }
  const VAR_DEF_GLOBAL = {};
  for (const [k, v] of Object.entries(VAR_META)) {
    if (v && typeof v[5] === "string" && v[5].startsWith("global · ")) {
      const defLoc = v[5].slice("global · ".length).trim();
      const nm = k.includes("::") ? k.split("::")[1] : k;
      if (!VAR_DEF_GLOBAL[nm]) VAR_DEF_GLOBAL[nm] = defLoc;
      VAR_DEF_GLOBAL[k] = defLoc;
    }
  }
  const PY_KW_SET = new Set([
    "and","as","assert","async","await","break","class","continue","def","del","elif","else",
    "except","False","finally","for","from","global","if","import","in","is","lambda","None",
    "nonlocal","not","or","pass","raise","return","True","try","while","with","yield"
  ]);
  function resolveRelFile(name) {
    if (ALL_FILES.has(name)) return name;
    return FILE_BY_BASE[name] || "";
  }
  function linkifyCodeText(raw, currentFile) {
    const re = /([A-Za-z0-9_./-]+\.py):L?(\d+)|(?<![A-Za-z0-9_])L(\d+)(?![A-Za-z0-9_])|"[^"\n]*"|'[^'\n]*'|\b[A-Za-z_][A-Za-z0-9_]*\b/g;
    let out = "", pos = 0, m;
    while ((m = re.exec(raw)) !== null) {
      if (m.index > pos) out += escHtml(raw.slice(pos, m.index));
      const full = m[0];
      if (m[1] && m[2]) {
        const rel = resolveRelFile(m[1]);
        if (rel) {
          out += `<a class="line-jump" data-jump="${escHtml(rel)}::${m[2]}">${escHtml(full)}</a>`;
        } else {
          out += escHtml(full);
        }
      } else if (m[3]) {
        if (currentFile && ALL_FILES.has(currentFile)) {
          out += `<a class="line-jump" data-jump="${escHtml(currentFile)}::${m[3]}">${escHtml(full)}</a>`;
        } else {
          out += escHtml(full);
        }
      } else if (full[0] === '"' || full[0] === "'") {
        out += escHtml(full);
      } else if (PY_KW_SET.has(full)) {
        out += escHtml(full);
      } else {
        const nxt = raw[re.lastIndex] === "(";
        const fInFile = currentFile && FUNC_BY_FILE[currentFile] && FUNC_BY_FILE[currentFile][full];
        const fGlob = FUNC_BY_NAME[full];
        const vFileKey = currentFile ? `${currentFile}::${full}` : "";
        const hasVFile = !!(vFileKey && VAR_META[vFileKey]);
        const hasVGlob = !!VAR_META[full];
        const lDef = currentFile && LOCAL_BY_FILE[currentFile] && LOCAL_BY_FILE[currentFile][full];
        if (fInFile && (nxt || (!hasVFile && !hasVGlob))) {
          out += `<span class="ftok" data-f="${escHtml(fInFile)}">${escHtml(full)}</span>`;
        } else if (fGlob && (nxt || (!hasVFile && !hasVGlob && !lDef))) {
          out += `<span class="ftok" data-f="${escHtml(fGlob)}">${escHtml(full)}</span>`;
        } else if (hasVFile) {
          const def = VAR_DEF_GLOBAL[vFileKey] || lDef || VAR_DEF_GLOBAL[full] || "";
          const cls = VAR_META[vFileKey][3] ? "vtok has-svg" : "vtok";
          out += `<span class="${cls}" data-v="${escHtml(vFileKey)}"${def ? ` data-def="${escHtml(def)}"` : ""}>${escHtml(full)}</span>`;
        } else if (hasVGlob) {
          const def = lDef || VAR_DEF_GLOBAL[full] || "";
          const cls = VAR_META[full][3] ? "vtok has-svg" : "vtok";
          out += `<span class="${cls}" data-v="${escHtml(full)}"${def ? ` data-def="${escHtml(def)}"` : ""}>${escHtml(full)}</span>`;
        } else if (lDef) {
          out += `<span class="jtok" data-def="${escHtml(lDef)}">${escHtml(full)}</span>`;
        } else {
          out += escHtml(full);
        }
      }
      pos = re.lastIndex;
    }
    if (pos < raw.length) out += escHtml(raw.slice(pos));
    return out;
  }
  function linkifySymbols(rootEl, currentFile) {
    if (!rootEl) return;
    if (!currentFile) {
      const view = rootEl.closest && rootEl.closest(".file-view");
      if (view) currentFile = view.dataset.rel || "";
    }
    // 1. Enhance <code> elements with interactive .ftok / .vtok / .jtok / .line-jump
    rootEl.querySelectorAll("code").forEach(codeEl => {
      if (codeEl.closest(".nb-annot-tools, .ref-pill, .line-jump, svg, .qa-svg-box")) return;
      if (codeEl.querySelector(".ftok, .vtok, .jtok, .line-jump, .ref-pill")) return;
      const raw = codeEl.textContent || "";
      if (!raw || raw.length > 4000) return;
      const htmlRes = linkifyCodeText(raw, currentFile);
      if (htmlRes !== escHtml(raw)) codeEl.innerHTML = htmlRes;
    });
    // 2. Linkify explicit file.py:123 and same-file L524/L555 in plain text nodes
    const locRe = /([A-Za-z0-9_./-]+\.py):L?(\d+)|(?<![A-Za-z0-9_])L(\d+)(?![A-Za-z0-9_])/g;
    const walker = document.createTreeWalker(rootEl, NodeFilter.SHOW_TEXT);
    const tnodes = [];
    let tn;
    while ((tn = walker.nextNode())) {
      if (!tn.nodeValue || (!tn.nodeValue.includes(".py:") && !tn.nodeValue.includes("L"))) continue;
      const p = tn.parentElement;
      if (!p || p.closest("code, pre, a, button, svg, .katex, .qa-svg-box, .nb-annot-tools, .nb-annot-t, .ftok, .vtok, .jtok, .line-jump, .ref-pill")) continue;
      tnodes.push(tn);
    }
    for (const node of tnodes) {
      const txt = node.nodeValue;
      locRe.lastIndex = 0;
      let last = 0, m, changed = false;
      const frag = document.createDocumentFragment();
      while ((m = locRe.exec(txt)) !== null) {
        let target = "";
        if (m[1] && m[2]) {
          const rel = resolveRelFile(m[1]);
          if (rel) target = `${rel}::${m[2]}`;
        } else if (m[3] && currentFile && ALL_FILES.has(currentFile)) {
          target = `${currentFile}::${m[3]}`;
        }
        if (!target) continue;
        if (m.index > last) frag.appendChild(document.createTextNode(txt.slice(last, m.index)));
        const a = document.createElement("a");
        a.className = "line-jump";
        a.dataset.jump = target;
        a.textContent = m[0];
        frag.appendChild(a);
        last = locRe.lastIndex;
        changed = true;
      }
      if (changed) {
        if (last < txt.length) frag.appendChild(document.createTextNode(txt.slice(last)));
        node.parentNode.replaceChild(frag, node);
      }
    }
  }
  function fileFromLocation(locLabel) {
    if (!locLabel) return "";
    const m = String(locLabel).match(/([A-Za-z0-9_./-]+\.py)/);
    return m ? resolveRelFile(m[1]) : "";
  }
  // ===== Formulas (KaTeX, in the page when its docs use them) and algorithm blocks =====
  // Design docs and block notes: \( … \) inline, \[ … \] or $$ … $$ display. A <pre class="algo"
  // title="…"> holds a paper-style algorithm, one algpseudocode command per line: \State, \For{…} /
  // \ForAll{…} / \ForPar{…} … \EndFor, \While{…} … \EndWhile, \If{…} \ElsIf{…} \Else \EndIf,
  // \Function{Name}{args} … \EndFunction, \Input{…}, \Output{…}, \Return …, \Comment{…} at the end
  // (a \For or \If with a statement after its condition is one line; % starts a comment line).
  // In a line: $…$ math, \Call{Name}{args} a procedure, \code{…} a name of the code. Drawn
  // numbered, keywords in bold, a guide line per level.
  // \Call{Name}{args} inside a formula: an upright name. \v{id}: symbol id of SYMS, in the color of
  // where it lives, with its tip (KaTeX \htmlData / \htmlClass, trusted for these two only)
  // \lane{ℓ} after a register: its value on lane ℓ (a TV layout's T); a subscript stays its value index (V)
  const TEX_MACROS = { "\\Call": "\\operatorname{#1}(#2)", "\\lane": "\\langle #1\\rangle" };
  const TEX_TRUST = c => c.command === "\\htmlData" || c.command === "\\htmlClass";
  const TEX_STRICT = code => (code === "htmlExtension" ? "ignore" : "warn");
  function symTex(src) {
    return src.replace(/\\v\{([^{}]+)\}/g, (m, id) => {
      const s = SYMS[id];
      return s ? `{\\htmlData{sym=${id}}{\\htmlClass{ms-${s.space || "const"}}{${s.tex || id}}}}` : `\\mathrm{${id.replace(/_/g, "\\_")}}`;
    });
  }
  function tex(src, display) {
    if (!window.katex) return escHtml(src);
    try {
      return katex.renderToString(symTex(src), { displayMode: display, throwOnError: false, macros: { ...TEX_MACROS }, trust: TEX_TRUST, strict: TEX_STRICT });
    } catch (_) {
      return escHtml(src);
    }
  }
  function renderMath(root) {
    if (!window.katex) return;
    const re = /\\\(([\s\S]+?)\\\)|\\\[([\s\S]+?)\\\]|\$\$([\s\S]+?)\$\$/g;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    for (let n; (n = walker.nextNode()); ) {
      if (/\\\(|\\\[|\$\$/.test(n.nodeValue) && !n.parentElement.closest("code, pre, script, style, svg, .katex")) nodes.push(n);
    }
    for (const n of nodes) {
      const s = n.nodeValue;
      let html = "", last = 0, m;
      re.lastIndex = 0;
      while ((m = re.exec(s))) {
        html += escHtml(s.slice(last, m.index)) + (m[1] !== undefined ? tex(m[1], false) : tex(m[2] !== undefined ? m[2] : m[3], true));
        last = re.lastIndex;
      }
      if (!last) continue;
      const span = document.createElement("span");
      span.innerHTML = html + escHtml(s.slice(last));
      n.replaceWith(...span.childNodes);
    }
  }
  // the {…} at i (after spaces): [its text, the index after it]; braces nest
  function braceArg(s, i) {
    while (s[i] === " ") i++;
    if (s[i] !== "{") return ["", i];
    for (let j = i, depth = 0; j < s.length; j++) {
      if (s[j] === "{") depth++;
      else if (s[j] === "}" && --depth === 0) return [s.slice(i + 1, j), j + 1];
    }
    return [s.slice(i + 1), s.length];
  }
  // A procedure's name: with a spec symbol its tip, with the symbol's at a jump there
  function procName(name) {
    const s = SYMS[name];
    return `<span class="al-proc"${s ? ` data-sym="${escHtml(name)}"` : ""}${s && s.at ? ` data-jump="${escHtml(s.at)}"` : ""}>${escHtml(name)}</span>`;
  }
  function algText(t) {
    let out = "";
    for (let i = 0; i < t.length; ) {
      const j = t[i] === "$" ? t.indexOf("$", i + 1) : -1;
      if (j > i) {
        out += tex(t.slice(i + 1, j), false);
        i = j + 1;
      } else if (t.startsWith("\\Call{", i)) {
        const [name, e1] = braceArg(t, i + 5), [args, e2] = braceArg(t, e1);
        out += `${procName(name)}(${algText(args)})`;
        i = e2;
      } else if (t.startsWith("\\code{", i)) {
        const [c, e] = braceArg(t, i + 5);
        out += `<code>${escHtml(c)}</code>`;
        i = e;
      } else if (t.startsWith("\\textbf{", i)) {
        // a keyword inside a line, as in a strided loop: \For{$t = a$ \textbf{to} $b$ \textbf{step} $s$}
        const [c, e] = braceArg(t, i + 7);
        out += `<b>${algText(c)}</b>`;
        i = e;
      } else {
        out += escHtml(t[i]);
        i++;
      }
    }
    return out;
  }
  const ALG_OPEN = { For: ["for", "do"], ForAll: ["for all", "do"], ForPar: ["for", "in parallel do"], While: ["while", "do"], If: ["if", "then"] };
  const ALG_END = { EndFor: "end for", EndWhile: "end while", EndIf: "end if", EndFunction: "end function", EndProcedure: "end procedure" };
  function renderAlgos(root) {
    root.querySelectorAll("pre.algo").forEach(pre => {
      let depth = 0, no = 0, body = "";
      const b = k => `<b>${k}</b>`;
      // a line: its comment (left, toward the statement), its number, the statement
      const row = (html, cm, numbered) => {
        body += `<div class="al-ln" style="--d:${depth}"><span class="al-cm">${cm ? algText(cm) : ""}</span>`
          + `<span class="al-no">${numbered ? ++no + ":" : ""}</span><span class="al-tx">${html}</span></div>`;
      };
      for (const raw of pre.textContent.split("\n")) {
        let s = raw.trim(), cm = "";
        if (!s || s[0] === "%") continue;
        const ci = s.indexOf("\\Comment{");
        if (ci >= 0) {
          const [c, e] = braceArg(s, ci + 8);
          cm = c;
          s = (s.slice(0, ci) + s.slice(e)).trim();
        }
        const m = s.match(/^\\([A-Za-z]+)\s*/);
        const cmd = m ? m[1] : "", rest = m ? s.slice(m[0].length) : s;
        if (ALG_OPEN[cmd]) {
          const [cond, e] = braceArg(rest, 0), tail = rest.slice(e).trim(), [k1, k2] = ALG_OPEN[cmd];
          // a statement after the condition: a one-line if / for (it may be a \Return)
          const st = tail.match(/^\\(Return|State)\b\s*/);
          const tailHtml = !tail ? "" : st ? (st[1] === "Return" ? b("return") + " " : "") + algText(tail.slice(st[0].length)) : algText(tail);
          row(`${b(k1)} ${algText(cond)} ${b(k2)}` + (tail ? " " + tailHtml : ""), cm, true);
          if (!tail) depth++;
        } else if (cmd === "ElsIf" || cmd === "Else") {
          depth = Math.max(0, depth - 1);
          row(cmd === "Else" ? b("else") : `${b("else if")} ${algText(braceArg(rest, 0)[0])} ${b("then")}`, cm, true);
          depth++;
        } else if (ALG_END[cmd]) {
          depth = Math.max(0, depth - 1);
          row(b(ALG_END[cmd]), cm, true);
        } else if (cmd === "Function" || cmd === "Procedure") {
          const [name, e1] = braceArg(rest, 0), [args] = braceArg(rest, e1);
          row(`${b(cmd.toLowerCase())} ${procName(name)}(${algText(args)})`, cm, true);
          depth++;
        } else if (["Input", "Require", "Output", "Ensure"].includes(cmd)) {
          const [arg, e] = braceArg(rest, 0);
          row(`${b(cmd === "Input" || cmd === "Require" ? "Input:" : "Output:")} ${algText(arg || rest.slice(e))}`, cm, false);
        } else if (cmd === "Return") {
          row(`${b("return")} ${algText(rest)}`, cm, true);
        } else {
          row(algText(cmd === "State" || cmd === "Statex" ? rest : s), cm, cmd !== "Statex");
        }
      }
      const box = document.createElement("div");
      box.className = "algo";
      const title = pre.getAttribute("title");
      // where its symbols live, as a legend in the caption
      const used = new Set();
      for (const m of pre.textContent.matchAll(/\\v\{([^{}]+)\}/g)) if (SYMS[m[1]]) used.add(SYMS[m[1]].space || "const");
      const legend = ["hbm", "sysmem", "mmio", "lds", "vgpr", "sgpr"].filter(k => used.has(k)).map(k => `<span class="al-key ms-${k}">${SPACES[k]}</span>`).join("")
        + (pre.textContent.includes("\\lane{") ? `<span class="al-lanekey">${tex("x\\lane{\\ell}", false)}：lane ℓ 上的值</span>` : "");
      box.innerHTML = `<div class="algo-cap"><span><b>Algorithm</b>${title ? " " + algText(title) : ""}</span>`
        + (legend ? `<span class="al-legend">${legend}</span>` : "") + `</div><div class="algo-body">${body}</div>`;
      pre.replaceWith(box);
    });
  }
  // A file's view, once built: formulas and algorithms typeset, then its notes, docs and block
  // notes link their symbols, title-only pills get their links, code linked to notes (token_refs)
  // its note ids
  function initFileView(sec, rel) {
    sec.querySelectorAll(".doc-body, .bn-body").forEach(el => {
      renderAlgos(el);
      renderMath(el);
    });
    sec.querySelectorAll(".nb-annot, .doc-body, .bn-body").forEach(el => linkifySymbols(el, rel));
    sec.querySelectorAll(".note-pill.title-only").forEach(el => {
      const note = SHORT_NOTES[el.dataset.note];
      if (note) setPillTitle(el, false, note[0]);
    });
    sec.querySelectorAll(".tok-ref[data-ref-loc]").forEach(el => {
      const loc = el.dataset.refLoc, nid = NOTE_BY_LOC[loc] || NOTE_BY_LOC[loc + ":0"];
      if (nid) el.dataset.refNote = nid;
    });
    // a def's design card: how many uses its 🔍 lists
    sec.querySelectorAll(".doc-refs[data-f]").forEach(el => {
      const n = REF_COUNT[el.dataset.f] || 0;
      el.textContent = `🔍 ${n}`;
      el.title = `全部 ${n} 处引用 / 调用位置`;
    });
    initAddedBlocks(sec);
    placeThreadIcons(sec, rel);
  }
  const tip = document.getElementById("var-tooltip");
  let activeTok = null;
  // The last pointer was a finger: the hover handlers skip its mouse events (see "Touch" below).
  let touchInput = false;
  for (const t of ["pointerover", "pointerdown"]) document.addEventListener(t, e => { touchInput = e.pointerType === "touch"; }, true);
  const tapWord = () => (touchInput ? "再点一次" : "点击");
  // Like the note-capsule tips: above-right of the symbol, below it when there is no room
  // above, beside it when it fits neither; it stays put while the mouse moves.
  let tipAnchor = null;
  function placeTip(anchor) {
    // shown by a tap, a tip taller than the screen scrolls: it takes touches (see "Touch")
    tip.classList.toggle("tip-touch", touchInput);
    if (anchor !== tipAnchor) tip.scrollTop = 0;
    tipAnchor = anchor;
    const r = vvRect(anchor), [vw, vh] = vvSize(), tw = tip.offsetWidth, th = tip.offsetHeight, m = 12;
    let x = r.right - 6, y = r.top - th - 6;
    if (y < m) {
      y = r.bottom + 6;
      if (y + th > vh - m) {
        x = r.right + 10;
        y = Math.min(r.top + r.height / 2 - th / 2, vh - th - m);
      }
    }
    tip.style.left = Math.max(m, Math.min(x, vw - tw - m)) + "px";
    tip.style.top = Math.max(m, y) + "px";
  }
  document.addEventListener("scroll", e => { if (e.target !== tip && activeTok && tip.style.display === "block") placeTip(activeTok); }, { capture: true, passive: true });
  function showVarTip(tok) {
    const key = tok.dataset.v, meta = VAR_META[key];
    if (!meta) return false;
    let [vtype, vshape, vdesc, svgKey, assignExpr, scopeTag] = meta;
    const disp = key.includes("::") ? key.split("::")[1] : key;
    if (!assignExpr && tok.dataset.def) {
      const ld = LOCAL_DEFS[tok.dataset.def + "::" + disp];
      if (ld) {
        assignExpr = ld[1];
        if (!scopeTag) scopeTag = ld[3];
      }
    }
    tip.className = "";
    const tvName = svgKey && TV_LAYOUTS[svgKey] && window.TVL ? svgKey : null;
    if (tvName) tip.className = "tv-var";
    const shapeBadge = (vshape && vshape !== "global") ? `<span class="vt-badge vt-shape">${escHtml(vshape)}</span>` : "";
    const scopeBadge = scopeTag ? `<span class="vt-badge" style="color:#f5c451;border-color:#5c4414;background:#2c220e;">${escHtml(scopeTag)}</span>` : "";
    let h = `<div class="vt-head"><span class="vt-name">${escHtml(disp)}</span><span class="vt-badge">${escHtml(vtype)}</span>${shapeBadge}${scopeBadge}</div>`;
    if (assignExpr) {
      h += `<div class="vt-assign"><span class="vt-assign-k">赋值</span>= ${escHtml(assignExpr)}</div>`;
    }
    h += `<div class="vt-desc">${escHtml(vdesc)}</div>`;
    if (tvName) h += tvTipFigure(tvName);
    else if (svgKey && LAYOUT_SVGS[svgKey]) h += `<div class="vt-svg">${LAYOUT_SVGS[svgKey]}</div>`;
    if (tvName && !touchInput) h += `<div class="vt-jump-hint tv-hint">▦ Shift + 点击：完整 layout 图</div>`;
    if (tok.dataset.def) {
      const [dr, dl] = tok.dataset.def.split("::");
      h += `<div class="vt-jump-hint">↵ ${tapWord()}跳转到定义 · ${escHtml(dr)}:L${dl}</div>`;
    }
    tip.innerHTML = h; tip.style.display = "block"; placeTip(tok);
    return true;
  }
  function showFuncTip(tok) {
    if (tok.dataset.mod) {
      const rel = tok.dataset.mod, summary = MOD_DOCS[rel];
      if (!summary) return false;
      tip.className = "mod-tip";
      tip.innerHTML = `<div class="vt-head"><span class="vt-name">📄 ${escHtml(rel)}</span><span class="vt-badge vt-shape">模块中文说明</span></div><div class="vt-desc">${escHtml(summary)}</div>`;
      tip.style.display = "block"; placeTip(tok); return true;
    }
    const fkey = tok.dataset.f, info = FUNC_DOCS[fkey];
    if (!info) return false;
    const isDefTok = tok.classList.contains("fdef") || tok.classList.contains("fdoc-pin");
    // at the definition, the open design card above it is the function's doc: no tip
    const sec = isDefTok && tok.closest(".file-view");
    const cardRow = sec && sec.querySelector(`.doc-row[data-f="${CSS.escape(fkey)}"]`);
    if (cardRow && !cardRow.querySelector(".doc-card.collapsed")) {
      tip.style.display = "none";
      return false;
    }
    const [rel, ln] = fkey.split("::");
    tip.className = "func-tip";
    let h = `<div class="vt-head"><span class="vt-name">${escHtml(info.qname)}</span><span class="vt-badge">${escHtml(info.kind || "def")}</span><span class="vt-badge vt-shape">${escHtml(rel)}:L${ln}</span></div><div class="vt-desc">${escHtml(info.summary)}</div>`;
    if (info.params && info.params.length) {
      h += `<div class="ft-params">` + info.params.map(([pn, pt, pd]) => `<div class="ft-param-row"><span class="ft-pname">${escHtml(pn)}</span><span class="ft-ptype">${escHtml(pt)}</span><span class="ft-pdesc">${escHtml(pd)}</span></div>`).join("") + `</div>`;
    }
    if (info.ret) h += `<div class="ft-ret">→ 返回: ${escHtml(info.ret)}</div>`;
    const refCnt = REF_COUNT[fkey] || 0;
    if (isDefTok) {
      h += `<div class="vt-jump-hint" style="color:#d2a8ff;">🔍 ${tapWord()}查看全部 ${refCnt} 处引用/调用位置` + (SHORT_NOTES["d::" + fkey] ? ` · 悬浮/点击行尾精注胶囊展开` : "") + `</div>`;
    } else {
      h += `<div class="vt-jump-hint">↵ ${tapWord()}跳转到定义 · ${escHtml(rel)}:L${ln}</div>`;
    }
    tip.innerHTML = h; tip.style.display = "block"; placeTip(tok);
    return true;
  }
  // External names (.xtok[data-x]: an import path): the tip has the summary, the click opens
  // the whole docstring, the code and the uses (openRefsPop "x::" + path)
  // A symbol of a formula or an algorithm ([data-sym]: \v{id}, \Call{Name}): what it is, where it
  // lives, its type and shape, its name in the code
  function showSymTip(el) {
    const id = el.dataset.sym, s = SYMS[id];
    if (!s) return false;
    const space = s.space || "const";
    tip.className = "sym-tip";
    let h = `<div class="vt-head"><span class="vt-name ms-${space}">${s.tex ? tex(s.tex, false) : `<span class="al-proc">${escHtml(id)}</span>`}</span>`
      + `<span class="vt-badge sym-space ms-${space}">${SPACES[space] || escHtml(space)}</span>`
      + (s.code ? `<span class="vt-badge vt-shape">${escHtml(s.code)}</span>` : "") + "</div>";
    const ts = [s.type, s.shape].filter(Boolean).map(algText);
    if (ts.length) h += `<div class="sym-type">${ts.join(" · ")}</div>`;
    if (s.desc) h += `<div class="vt-desc">${algText(s.desc)}</div>`;
    if (el.dataset.jump) h += `<div class="sym-at">${tapWord()}跳到 <code>${escHtml(el.dataset.jump)}</code></div>`;
    tip.innerHTML = h;
    tip.style.display = "block";
    placeTip(el);
    return true;
  }
  function extHead(key, info) {
    return `<div class="vt-head"><span class="vt-name">${escHtml(key).replace(/\./g, ".<wbr>")}</span><span class="vt-badge">${escHtml(info.kind || "外部")}</span>`
      + (info.op ? `<span class="vt-badge vt-shape">${escHtml(info.op)}</span>` : "") + `</div>`
      + `<div class="xt-src">📦 ${escHtml(info.src || "外部符号：提取说明时未找到它的定义")}</div>`;
  }
  function showExtTip(tok) {
    const key = tok.dataset.x, info = EXT_DOCS[key] || {};
    tip.className = "ext-tip";
    let h = extHead(key, info);
    if (info.zh) h += `<div class="vt-desc">${escHtml(info.zh)}</div>`;
    if (info.sig) h += `<div class="xt-sig">${escHtml(info.sig)}</div>`;
    let para = String(info.doc || "").split(/\n\s*\n/)[0].trim();
    const max = info.zh ? 160 : 360;
    if (para.length > max) para = para.slice(0, max - 1) + "…";
    if (para) h += `<div class="xt-doc">${escHtml(para)}</div>`;
    if (info.code && !info.doc && !info.zh) {
      const lines = info.code.split("\n");
      h += `<div class="xt-code">${escHtml(lines.slice(0, 8).join("\n") + (lines.length > 8 ? "\n…" : ""))}</div>`;
    }
    const n = REF_COUNT["x::" + key] || 0;
    h += `<div class="vt-jump-hint">🔍 ${tapWord()}查看完整说明` + (info.code || info.has_code ? "、源码" : "") + `与本书中 ${n} 处使用</div>`;
    tip.innerHTML = h; tip.style.display = "block"; placeTip(tok);
    return true;
  }
  // A [[tv:name]] pill: the concise forms of the layout; a click draws it (initTvPanel)
  const ACC_WHY = {
    broadcast: "所有 lane 访问同一个地址（广播）",
    data: "地址取决于从内存读到的数据（如 token 下标、路由表），没有静态 layout",
    runtime: "lane 的地址模式取决于运行时的参数",
    nonlinear: "lane 的地址不是 lane 编号各位的线性组合（取模、钳位或步长不规则）",
    partial: "只有一部分 lane 执行，且地址不成线性",
    inactive: "第一轮迭代时没有 lane 执行这条指令（由循环状态决定的条件）",
  };
  function accLines(a) {
    const out = [];
    const n = a.count > 1 ? `${a.count} 条指令（同一 lane 模式，地址相差 wave 内统一的偏移）` : "1 条指令";
    out.push(`${n} · 内核 ${a.kernels.map((k) => k.replace(/_[a-z]+\d.*$/, "")).join("、")}`);
    if (a.linear) {
      const u = a.unit === 4 ? "一格 = 4 B" : "一格 = 1 B";
      const shape = a.space === "lds" && a.linear.shape.length === 2 && !a.pitch ? "，一行 = 128 B（32 个 bank）" : a.pitch ? `，行距 ${a.pitch} B` : "";
      const wb = a.linear.warp_bases;
      let waves = `${a.waves} 个 wave`;
      if (a.waves > 1 && wb.length && wb.every((b) => b.every((c) => !c))) waves += "（访问同样的地址）";
      else if (a.waves > 1 && !wb.length) waves += "（wave 之间的偏移取决于运行时值或不成线性，只画一个 wave）";
      if (a.other_waves) waves += `；另有 ${a.other_waves} 个 wave 的地址模式不同`;
      out.push(`${u}${shape}；${a.lane_count < 64 ? a.lane_count : 64} 个 lane × ${waves}`);
    } else {
      out.push(ACC_WHY[a.status] || a.status);
    }
    if (a.conditional) out.push("在取决于运行时值的条件内（按条件成立画）");
    return out;
  }
  function showTvTip(tok) {
    const name = tok.dataset.tv, e = TV_LAYOUTS[name];
    if (!e || !window.TVL) return false;
    tip.className = "tv-tip";
    let h = `<div class="vt-head"><span class="vt-name">▦ ${escHtml(e.title || name)}</span><span class="vt-badge">${e.acc ? "访存指令" : "TV layout"}</span></div>`;
    if (e.acc) {
      h += accLines(e.acc).map((l) => `<div class="vt-desc">${escHtml(l)}</div>`).join("");
      h += `<div class="xt-src">${e.acc.calls.slice(0, 2).map(escHtml).join("<br>")}${e.acc.calls.length > 2 ? `<br>… 另有 ${e.acc.calls.length - 2} 条调用链` : ""}</div>`;
      if (!e.linear) {
        tip.innerHTML = h; tip.style.display = "block"; placeTip(tok);
        return true;
      }
      h += tvTipFigure(name, true);
      h += `<div class="vt-jump-hint">🔍 ${tapWord()}画完整的 layout 图</div>`;
      tip.innerHTML = h; tip.style.display = "block"; placeTip(tok);
      return true;
    }
    try {
      const r = TVL.fromSpec(e), L = r.layout;
      h += `<div class="xt-sig">cute   ${escHtml(r.cute || "–")}</div><div class="xt-sig">linear ${escHtml(r.linear)}</div>`
        + `<div class="vt-desc">${L.numThreads} 个线程（${L.numWarps} 个 wave × ${L.warpSize}）× 每线程 ${L.numRegs} 个元素（reg），tile (${L.shape.join(" × ")})</div>`;
    } catch (err) {
      h += `<div class="vt-desc">${escHtml(err.message)}</div>`;
    }
    h += `<div class="vt-jump-hint">🔍 ${tapWord()}画出 layout 图</div>`;
    tip.innerHTML = h; tip.style.display = "block"; placeTip(tok);
    return true;
  }
  // A variable's tip: the drawing of its tv_layouts entry (panels only; Shift+click: the full one)
  const tvBare = {};
  function tvTipFigure(name, noHead) {
    const e = TV_LAYOUTS[name];
    try {
      if (!tvBare[name]) {
        const r = TVL.fromSpec(e);
        tvBare[name] = { cute: r.cute, svg: TVL.layoutSvg(r.layout, { style: e.style, bare: true }) };
      }
      const f = tvBare[name];
      return `<div class="vt-svg vt-tv">${noHead ? "" : `<div class="vt-tv-head">▦ ${escHtml(e.title || name)}</div>`}`
        + (f.cute ? `<div class="vt-tv-form">cute ${escHtml(f.cute)}</div>` : "") + f.svg + `</div>`;
    } catch (err) {
      return `<div class="vt-svg vt-tv"><div class="tv-err">画不出来：${escHtml(err.message)}</div></div>`;
    }
  }

  // Function References / Call Sites Popover (on clicking a function definition)
  const refsPop = document.getElementById("refs-popover");
  let refsOriginEl = null;
  function closeRefsPop() {
    refsPop.style.display = "none";
    refsOriginEl = null;
  }
  let refsSeq = 0;
  async function openRefsPop(fkey, anchorEl, clickEvt) {
    const seq = ++refsSeq;
    const extKey = fkey.startsWith("x::") ? fkey.slice(3) : null;
    let allRefs, allExt;
    try {
      [allRefs, allExt] = await Promise.all([loadRefs(), extKey === null ? null : loadExt()]);
    } catch (err) {
      showToast(`读取引用列表失败（${err.message}），请再点一次重试`, true);
      return;
    }
    if (seq !== refsSeq) return;
    const info = FUNC_DOCS[fkey];
    const refs = allRefs[fkey] || [];
    refsOriginEl = anchorEl;
    const ext = extKey === null ? null : allExt[extKey] || EXT_DOCS[extKey] || {};
    const title = ext ? extKey : info ? info.qname : fkey;
    let extHtml = "";
    if (ext) {
      // the Chinese in full (its paragraphs), the English docstring folded under it
      const zh = ext.zh_full || ext.zh;
      const en = ext.doc ? `<div class="xt-doc">${escHtml(ext.doc)}</div>` : "";
      extHtml = `<div class="xt-detail">` + extHead(extKey, ext)
        + (zh ? String(zh).split(/\n\s*\n/).map(p => `<div class="vt-desc">${escHtml(p.trim())}</div>`).join("") : "")
        + (ext.sig ? `<div class="xt-sig">${escHtml(ext.sig)}</div>` : "")
        + (en && zh ? `<details class="xt-en"><summary>英文原文</summary>${en}</details>` : en)
        + (ext.via ? `<div class="xt-src">↑ 说明取自它所调用的 ${escHtml(ext.via)}</div>` : "")
        + (ext.code ? `<div class="xt-code">${escHtml(ext.code)}</div>` : "") + `</div>`;
    }
    refsPop.classList.toggle("ext-pop", !!ext);
    const deepBtn = SHORT_NOTES["d::" + fkey]
      ? `<button class="qa-mini-btn" id="refs-open-deep" style="border-color:#58a6ff;color:#8cc8ff;">▸ 展开精注</button>`
      : "";
    let listHtml = "";
    if (!refs.length) {
      listHtml = `<div class="refs-empty">暂无内部调用/引用位置（可能为外部公共 API 或入口函数）。</div>`;
    } else {
      listHtml = `<div class="refs-list">` + refs.map(([rfile, rln, rcode]) =>
        `<div class="refs-item" data-ref-jump="${escHtml(rfile)}::${rln}">`
        + `<span class="refs-loc">${escHtml(rfile)}:L${rln}</span>`
        + `<span class="refs-code">${escHtml(rcode !== undefined ? rcode : lineText(rfile, rln))}</span></div>`
      ).join("") + `</div>`;
    }
    refsPop.innerHTML = `
      <div class="refs-head">
        <span class="refs-title">${ext ? "📦" : "🔍"} ${escHtml(title)} · ${ext ? "本书中的使用" : "引用/调用"} (${refs.length})</span>
        <div class="qa-head-btns">${deepBtn}<button class="qa-mini-btn" id="refs-close">✕</button></div>
      </div>${extHtml}${listHtml}`;
    tip.style.display = "none";
    activeTok = null;
    refsPop.style.display = "block";
    const pw = refsPop.offsetWidth, ph = refsPop.offsetHeight, [vw, vh] = vvSize();
    const [cx, cy] = clickEvt ? vvPoint(clickEvt.clientX, clickEvt.clientY) : [200, 160];
    let x = cx + 10, y = cy + 12;
    if (x + pw > vw - 12) x = Math.max(12, vw - pw - 12);
    if (y + ph > vh - 12) y = Math.max(12, cy - ph - 12);
    refsPop.style.left = x + "px";
    refsPop.style.top = y + "px";
    const cbtn = document.getElementById("refs-close");
    if (cbtn) cbtn.onclick = closeRefsPop;
    const dbtn = document.getElementById("refs-open-deep");
    if (dbtn) dbtn.onclick = async () => {
      closeRefsPop();
      if (!(await showFile(fkey.split("::")[0], true))) return;
      const pill = document.querySelector(`.note-pill[data-note="${CSS.escape("d::" + fkey)}"]`);
      if (pill) {
        revealLine(pill);
        if (!pill.classList.contains("pinned")) togglePinNoteBox(pill);
        pill.closest(".code-line").scrollIntoView({ behavior: "smooth", block: "center" });
      }
    };
  }

  // Click-to-jump-to-definition + jump history stack
  const jumpHistory = [];
  const backBtn = document.getElementById("jump-back-btn");
  function updateBackBtn() {
    backBtn.style.display = jumpHistory.length ? "block" : "none";
    backBtn.textContent = `↩ 返回上一处 (${jumpHistory.length}) · Alt+←`;
  }
  function fileSlug(rel) {
    return "file-" + rel.replace(/[^A-Za-z0-9_-]/g, "-");
  }
  function lineText(rel, ln) {
    const lines = sourceLines(rel);
    return lines && lines[ln - 1] !== undefined ? lines[ln - 1].trim().slice(0, 110) : "";
  }
  function flashLine(el) {
    el.classList.remove("jump-hit");
    void el.offsetWidth;
    el.classList.add("jump-hit");
    setTimeout(() => el.classList.remove("jump-hit"), 1800);
  }
  // the place to come back to (Alt+←): the line of the element the jump starts from, else the scroll
  function pushHistory(originEl) {
    if (!curRel) return;
    const curLine = originEl && originEl.closest ? originEl.closest(".code-line") : null;
    jumpHistory.push({ rel: curRel, y: window.scrollY, lineId: curLine ? curLine.id : null });
    updateBackBtn();
  }
  async function jumpToTarget(targetKey, originEl) {
    if (!targetKey || !targetKey.includes("::")) return;
    const [rel, ln] = targetKey.split("::");
    if (!(await viewFor(rel))) return;
    const lineEl = document.getElementById(`L-${fileSlug(rel)}-${ln}`);
    if (!lineEl) return;
    if (originEl && originEl.closest && originEl.closest(".code-line") === lineEl) {
      flashLine(lineEl);
      return;
    }
    const same = rel === curRel;
    pushHistory(originEl);
    switchTo(rel, true);
    revealLine(lineEl);
    // a jump to a folded def shows its body
    openFoldOf(targetKey, views[rel]);
    tip.style.display = "none";
    activeTok = null;
    clearSymHi();
    lineEl.scrollIntoView({ behavior: same ? "smooth" : "instant", block: "center" });
    flashLine(lineEl);
  }
  async function jumpBack() {
    if (!jumpHistory.length) return;
    const prev = jumpHistory.pop();
    updateBackBtn();
    const same = prev.rel === curRel;
    if (prev.rel && !(await showFile(prev.rel, true))) return;
    if (prev.lineId) {
      const el = document.getElementById(prev.lineId);
      if (el) {
        revealLine(el);
        el.scrollIntoView({ behavior: same ? "smooth" : "instant", block: "center" });
        flashLine(el);
        return;
      }
    }
    window.scrollTo({ top: prev.y, behavior: same ? "smooth" : "instant" });
  }
  backBtn.onclick = jumpBack;
  document.addEventListener("keydown", e => {
    if (e.altKey && e.key === "ArrowLeft") { e.preventDefault(); jumpBack(); }
    if (e.key === "Control") {
      tip.style.display = "none";
      hideHoverNoteBox();
      closePopFrom(0, false);
    }
    if (e.key === "Escape") {
      if (popStack.length) { closePopFrom(0, true); return; }
      if (refsPop.style.display === "block") { closeRefsPop(); return; }
      hideHoverNoteBox();
    }
  });
  document.addEventListener("click", e => {
    const rItem = e.target.closest && e.target.closest(".refs-item[data-ref-jump]");
    if (rItem) {
      e.preventDefault(); e.stopPropagation();
      const origin = refsOriginEl;
      closeRefsPop();
      jumpToTarget(rItem.dataset.refJump, origin);
      return;
    }
    if (refsPop.style.display === "block" && !refsPop.contains(e.target)) {
      closeRefsPop();
    }
    const addNoteBtn = e.target.closest && e.target.closest(".add-note-btn[data-add-note]");
    if (addNoteBtn) { e.preventDefault(); e.stopPropagation(); openNoteEditor({ mode: "add", lineEl: addNoteBtn.closest(".code-line"), lineKey: addNoteBtn.dataset.addNote }); return; }
    const copyRefBtn = e.target.closest && e.target.closest("[data-copy-ref]");
    if (copyRefBtn) {
      e.preventDefault(); e.stopPropagation();
      const refTxt = `[[${copyRefBtn.dataset.copyRef}]]`;
      if (navigator.clipboard && navigator.clipboard.writeText) navigator.clipboard.writeText(refTxt).catch(() => {});
      const old = copyRefBtn.textContent;
      copyRefBtn.textContent = "✓";
      setTimeout(() => { copyRefBtn.textContent = old; }, 1100);
      return;
    }
    const delNoteBtn = e.target.closest && e.target.closest("[data-del-note]");
    if (delNoteBtn) {
      e.preventDefault(); e.stopPropagation();
      const nid = delNoteBtn.dataset.delNote;
      const box = delNoteBtn.closest(".nb-annot, .note-popover");
      let lineEl = null;
      if (SHORT_NOTES[nid] && SHORT_NOTES[nid][2]) {
        const [r, l] = SHORT_NOTES[nid][2].split("::");
        lineEl = document.getElementById(`L-${fileSlug(r)}-${l}`);
      }
      if (!lineEl && box && box.classList.contains("nb-annot")) {
        let cur = box.nextElementSibling;
        while (cur && !cur.classList.contains("code-line")) cur = cur.nextElementSibling;
        if (!cur) {
          cur = box.previousElementSibling;
          while (cur && !cur.classList.contains("code-line")) cur = cur.previousElementSibling;
        }
        lineEl = cur;
      }
      deleteNoteById(nid, lineEl, delNoteBtn, box);
      return;
    }
    const delBlockBtn = e.target.closest && e.target.closest("[data-del-block]");
    if (delBlockBtn) {
      e.preventDefault(); e.stopPropagation();
      deleteAddedBlock(delBlockBtn);
      return;
    }
    const editNoteBtn = e.target.closest && e.target.closest("[data-edit-note]");
    if (editNoteBtn) {
      e.preventDefault(); e.stopPropagation();
      const nid = editNoteBtn.dataset.editNote;
      const box = editNoteBtn.closest(".nb-annot, .note-popover");
      let lineEl = null;
      if (box && box.classList.contains("nb-annot")) {
        let cur = box.previousElementSibling;
        while (cur && !cur.classList.contains("code-line")) cur = cur.previousElementSibling;
        if (!cur) {
          cur = box.nextElementSibling;
          while (cur && !cur.classList.contains("code-line")) cur = cur.nextElementSibling;
        }
        lineEl = cur;
      }
      if (!lineEl && SHORT_NOTES[nid] && SHORT_NOTES[nid][2]) {
        const [r, l] = SHORT_NOTES[nid][2].split("::");
        lineEl = document.getElementById(`L-${fileSlug(r)}-${l}`);
      }
      closePopFrom(0, true);
      if (lineEl) openNoteEditor({ mode: "edit", nid, lineEl });
      return;
    }
    const lj = e.target.closest && e.target.closest(".line-jump[data-jump], .al-proc[data-jump]");
    if (lj) { e.preventDefault(); e.stopPropagation(); jumpToTarget(lj.dataset.jump, null); return; }
    const refPill = e.target.closest && e.target.closest(".ref-pill[data-ref-note]");
    if (refPill) {
      e.preventDefault(); e.stopPropagation();
      handleRefPillClick(refPill);
      return;
    }
    const npill = e.target.closest && e.target.closest(".note-pill[data-note]");
    if (npill && !npill.classList.contains("title-only")) {
      e.preventDefault(); e.stopPropagation();
      handleNotePillClick(npill);
      return;
    }
    const fdefTok = e.target.closest && e.target.closest(".ftok.fdef[data-f], .fdoc-pin[data-f], .doc-refs[data-f]");
    if (fdefTok) { e.preventDefault(); e.stopPropagation(); openRefsPop(fdefTok.dataset.f, fdefTok, e); return; }
    const xtok = e.target.closest && e.target.closest(".xtok[data-x]");
    if (xtok) { e.preventDefault(); e.stopPropagation(); openRefsPop("x::" + xtok.dataset.x, xtok, e); return; }
    const ftok = e.target.closest && e.target.closest(".ftok[data-f]");
    if (ftok) { e.preventDefault(); e.stopPropagation(); jumpToTarget(ftok.dataset.f, ftok); return; }
    const vdef = e.target.closest && e.target.closest("[data-def]");
    if (vdef) { e.preventDefault(); e.stopPropagation(); jumpToTarget(vdef.dataset.def, vdef); }
  });

  // Highlight all occurrences (definitions + references) of the hovered symbol + Per-File Overview Ruler
  let hiNodes = [];
  let hiCell = null;
  let symRuler = null;
  function ensureSymRuler() {
    if (!symRuler) {
      symRuler = document.createElement("div");
      symRuler.id = "sym-ruler";
      document.body.appendChild(symRuler);
    }
    return symRuler;
  }
  function renderSymRuler() {
    if (!hiNodes.length) {
      if (symRuler) { symRuler.style.display = "none"; symRuler.innerHTML = ""; }
      return;
    }
    const ruler = ensureSymRuler();
    const winH = window.innerHeight;
    const scrollY = window.scrollY;
    const railH = Math.max(1, winH - 68);

    // Scope to the current file so ticks are well-spaced, and dock ruler right next to the code box
    const cell = (hiCell && hiCell.classList.contains("active")) ? hiCell : null;
    let baseTop = 0, baseH = Math.max(1, document.documentElement.scrollHeight);
    let leftPx = window.innerWidth - 22;
    if (cell) {
      const cr = cell.getBoundingClientRect();
      baseTop = cr.top + scrollY;
      baseH = Math.max(1, cr.height);
      leftPx = Math.min(window.innerWidth - 26, Math.round(cr.right + 10));
    }
    ruler.style.left = leftPx + "px";

    const vpStart = Math.max(0, Math.min(baseH, scrollY - baseTop));
    const vpEnd = Math.max(vpStart, Math.min(baseH, scrollY + winH - baseTop));
    const vpTop = Math.max(0, Math.min(railH - 10, (vpStart / baseH) * railH));
    const vpH = Math.max(10, Math.min(railH - vpTop, ((vpEnd - vpStart) / baseH) * railH));

    // Bucket ticks by 4px so dense lines stay crisp; count off-screen occurrences above & below viewport
    const buckets = new Map();
    let aboveCnt = 0, belowCnt = 0;
    for (const n of hiNodes) {
      const r = n.getBoundingClientRect();
      if (r.width === 0 && r.height === 0) continue;
      if (r.bottom < 0) aboveCnt++;
      else if (r.top > winH) belowCnt++;
      if (cell && !cell.contains(n)) continue;
      const relY = (r.top + scrollY) - baseTop;
      const py = Math.max(1, Math.min(railH - 5, Math.round((relY / baseH) * railH)));
      const bkey = Math.round(py / 4);
      const isDef = n.classList.contains("sym-hi-def");
      const prev = buckets.get(bkey);
      if (!prev || (isDef && !prev.isDef)) {
        buckets.set(bkey, { py, isDef });
      }
    }
    let html = `<div class="sym-ruler-vp" style="top:${vpTop.toFixed(1)}px;height:${vpH.toFixed(1)}px;"></div>`;
    for (const { py, isDef } of buckets.values()) {
      html += `<div class="sym-tick ${isDef ? "sym-tick-def" : "sym-tick-ref"}" style="top:${py}px;"></div>`;
    }
    if (aboveCnt > 0) html += `<div class="sym-edge-badge sym-edge-top">↑${aboveCnt}</div>`;
    if (belowCnt > 0) html += `<div class="sym-edge-badge sym-edge-bot">↓${belowCnt}</div>`;
    ruler.innerHTML = html;
    ruler.style.display = "block";
  }
  window.addEventListener("scroll", () => { if (hiNodes.length) renderSymRuler(); }, { passive: true });
  function clearSymHi() {
    for (const n of hiNodes) n.classList.remove("sym-hi-ref", "sym-hi-def");
    hiNodes = [];
    hiCell = null;
    if (symRuler) { symRuler.style.display = "none"; symRuler.innerHTML = ""; }
  }
  function highlightSymbol(tok) {
    clearSymHi();
    if (!tok || tok.dataset.mod) return;
    hiCell = tok.closest ? tok.closest(".file-view") : null;
    let nodes = [];
    if (tok.dataset.x) {
      const sel = `.file-view.active .xtok[data-x="${CSS.escape(tok.dataset.x)}"]`;
      nodes = Array.from(document.querySelectorAll(sel));
      for (const n of nodes) n.classList.add("sym-hi-ref");
    } else if (tok.dataset.f) {
      const sel = `.file-view.active .ftok[data-f="${CSS.escape(tok.dataset.f)}"]:not(.fdoc-pin)`;
      nodes = Array.from(document.querySelectorAll(sel));
      for (const n of nodes) n.classList.add(n.classList.contains("fdef") ? "sym-hi-def" : "sym-hi-ref");
    } else if (tok.dataset.def) {
      const sel = `.file-view.active [data-def="${CSS.escape(tok.dataset.def)}"]`;
      nodes = Array.from(document.querySelectorAll(sel));
      for (const n of nodes) n.classList.add(n.classList.contains("vdef") ? "sym-hi-def" : "sym-hi-ref");
    } else if (tok.dataset.v) {
      const cell = hiCell;
      if (cell) {
        const sel = `.vtok[data-v="${CSS.escape(tok.dataset.v)}"]`;
        nodes = Array.from(cell.querySelectorAll(sel));
        for (const n of nodes) n.classList.add("sym-hi-ref");
      }
    }
    hiNodes = nodes;
    renderSymRuler();
  }

  // ===== Floating Note Popover Stack (supports [[file:line:idx]] nested up to 3 levels) =====
  const popStack = []; // [{level, triggerEl, popEl, nid, pinned, hideTimer}]
  function compileNoteRefsJS(htmlStr) {
    if (!htmlStr || !htmlStr.includes("[[")) return htmlStr;
    const segs = htmlStr.split(/(<[^>]+>)/g);
    for (let s = 0; s < segs.length; s += 2) {
      if (!segs[s] || !segs[s].includes("[[")) continue;
      segs[s] = segs[s].replace(/\[\[([^\[\]]+)\]\]/g, (m, inner) => {
        const parts = inner.trim().split("|").map(x => x.trim());
        const target = parts[0];
        if (target.startsWith("tv:") && TV_LAYOUTS[target.slice(3).trim()]) {
          const name = target.slice(3).trim();
          const label = parts.slice(1).find(p => !/^[a-z_]+\s*=/.test(p)) || TV_LAYOUTS[name].title || name;
          return `<a class="tv-pill" href="javascript:void(0)" data-tv="${escHtml(name)}">▦ ${escHtml(label)}</a>`;
        }
        if (!target.includes(":")) return m;
        let label = "";
        const opts = {};
        for (let i = 1; i < parts.length; i++) {
          const p = parts[i];
          const eq = p.indexOf("=");
          if (eq > 0) opts[p.slice(0, eq).trim().toLowerCase()] = p.slice(eq + 1).trim().toLowerCase();
          else if (!label) label = p;
        }
        let nid = NOTE_BY_LOC[target];
        if (!nid && target.split(":").length === 2) nid = NOTE_BY_LOC[target + ":0"];
        if (!nid || !SHORT_NOTES[nid]) return m;
        if (!label) label = SHORT_NOTES[nid][0];
        const disp = opts.display || "float";
        const trig = opts.trigger || "both";
        const clk = opts.click || "jump";
        return `<a class="ref-pill" href="javascript:void(0)" data-ref-note="${escHtml(nid)}" data-ref-loc="${escHtml(target)}" data-display="${escHtml(disp)}" data-trigger="${escHtml(trig)}" data-click="${escHtml(clk)}">↗ ${escHtml(label)}</a>`;
      });
    }
    return segs.join("");
  }
  function popoverLevelOf(el) {
    const p = el && el.closest && el.closest(".note-popover");
    return p ? (parseInt(p.dataset.level, 10) + 1) : 0;
  }
  function clearPopTimersUpTo(lvl) {
    for (let i = 0; i < popStack.length && i <= lvl; i++) {
      if (popStack[i].hideTimer) { clearTimeout(popStack[i].hideTimer); popStack[i].hideTimer = null; }
    }
  }
  function closePopFrom(fromLevel, includePinned = false) {
    for (let i = popStack.length - 1; i >= fromLevel; i--) {
      const it = popStack[i];
      if (!includePinned && it.pinned) continue;
      if (it.hideTimer) clearTimeout(it.hideTimer);
      it.popEl.remove();
      if (it.triggerEl) it.triggerEl.classList.remove("active", "open", "pinned");
      popStack.splice(i, 1);
    }
  }
  function scheduleClosePopFrom(fromLevel) {
    if (fromLevel >= popStack.length) return;
    const it = popStack[fromLevel];
    if (it.pinned) return;
    if (it.hideTimer) clearTimeout(it.hideTimer);
    it.hideTimer = setTimeout(() => closePopFrom(fromLevel, false), 140);
  }
  function openFloatPopover(triggerEl, nid, pin = false, tip = false) {
    const note = SHORT_NOTES[nid];
    if (!note) return null;
    const level = Math.min(2, popoverLevelOf(triggerEl));
    clearPopTimersUpTo(level);
    const existing = popStack[level];
    if (existing && existing.triggerEl === triggerEl && existing.nid === nid) {
      if (pin) {
        existing.pinned = true;
        existing.popEl.classList.add("pinned");
        const pb = existing.popEl.querySelector(".np-pin");
        if (pb) pb.classList.add("on");
        triggerEl.classList.add("pinned");
      }
      return existing;
    }
    closePopFrom(level, false);
    const [ntitle, nbody, nloc, _nopts, _nneedle, locStr] = note;
    const locDisp = nloc ? nloc.replace("::", ":L") : "";
    const pop = document.createElement("div");
    pop.className = "note-popover" + (pin ? " pinned" : "") + (tip ? " np-tip" : "");
    pop.dataset.level = String(level);
    pop.style.zIndex = String(9920 + level * 10);
    pop.innerHTML = `
      <div class="np-head">
        <div class="np-head-left">
          <span class="vt-name">▸ ${compileNoteRefsJS(escHtml(ntitle))}</span>
          ${locDisp ? `<span class="vt-badge vt-shape">${escHtml(locDisp)}</span>` : ""}
        </div>
        <div class="np-head-btns">
          ${locStr ? `<button class="np-btn" data-copy-ref="${escHtml(locStr)}" title="复制引用 [[${escHtml(locStr)}]]">🔗</button>` : ""}
          <button class="np-btn nb-edit-only" data-edit-note="${escHtml(nid)}" title="编辑此精注">✏️</button>
          <button class="np-btn nb-tool-del nb-edit-only" data-del-note="${escHtml(nid)}" title="删除此精注">🗑</button>
          ${tip ? "" : `<button class="np-btn np-pin${pin ? " on" : ""}" title="固定/取消固定">📌</button>
          <button class="np-btn np-close" title="关闭">✕</button>`}
        </div>
      </div>
      <div class="np-body">${compileNoteRefsJS(nbody)}</div>
      ${nloc && !tip ? `<div class="np-foot" data-jump="${escHtml(nloc)}">↵ 点击跳转到源码 · ${escHtml(locDisp)}</div>` : ""}`;
    linkifySymbols(pop.querySelector(".np-body"), nloc ? nloc.split("::")[0] : "");
    vvLayer.appendChild(pop);
    const rect = vvRect(triggerEl), [vw, vh] = vvSize();
    const pw = pop.offsetWidth, ph = pop.offsetHeight;
    let x = level === 0 ? rect.left : rect.right + 10;
    let y = level === 0 ? rect.bottom + 6 : rect.top - 8;
    if (tip) {
      // Above-right of the pill, just touching its right end so the pointer can move in.
      x = rect.right - 16;
      y = rect.top - ph - 4;
      if (y < 12) y = rect.bottom + 4;
    }
    if (x + pw > vw - 12) x = Math.max(12, vw - pw - 12);
    if (y + ph > vh - 12) y = Math.max(12, rect.top - ph - 6);
    pop.style.left = x + "px";
    pop.style.top = y + "px";
    triggerEl.classList.add("active");
    if (pin) triggerEl.classList.add("pinned");

    const entry = { level, triggerEl, popEl: pop, nid, pinned: !!pin, hideTimer: null };
    popStack[level] = entry;

    pop.addEventListener("mouseenter", () => clearPopTimersUpTo(level));
    pop.addEventListener("mouseleave", e => {
      if (touchInput) return;
      const rt = e.relatedTarget;
      const inChild = popStack.some((p, idx) => idx > level && p.popEl.contains(rt));
      if (!inChild && (!rt || !triggerEl.contains(rt))) scheduleClosePopFrom(level);
    });
    const pinBtn = pop.querySelector(".np-pin");
    if (pinBtn) pinBtn.onclick = ev => {
      ev.stopPropagation();
      entry.pinned = !entry.pinned;
      pop.classList.toggle("pinned", entry.pinned);
      pinBtn.classList.toggle("on", entry.pinned);
      triggerEl.classList.toggle("pinned", entry.pinned);
    };
    const closeBtn = pop.querySelector(".np-close");
    if (closeBtn) closeBtn.onclick = ev => { ev.stopPropagation(); closePopFrom(level, true); };
    const foot = pop.querySelector(".np-foot[data-jump]");
    if (foot) foot.onclick = ev => {
      ev.stopPropagation();
      const dst = foot.dataset.jump;
      closePopFrom(0, false);
      jumpToTarget(dst, triggerEl);
    };
    return entry;
  }
  function handleRefPillClick(refPill) {
    const nid = refPill.dataset.refNote;
    const note = SHORT_NOTES[nid];
    if (!note) return;
    const clk = refPill.dataset.click || "jump";
    if (clk === "none") return;
    if (clk === "pin") {
      const level = Math.min(2, popoverLevelOf(refPill));
      const ex = popStack[level];
      if (ex && ex.triggerEl === refPill && ex.pinned) {
        closePopFrom(level, true);
      } else {
        openFloatPopover(refPill, nid, true);
      }
      return;
    }
    if (note[2]) {
      closePopFrom(0, false);
      jumpToTarget(note[2], refPill);
    }
  }
  // Notes without explicit display/trigger/click options pick a display by content: image-free
  // ones are a hover tip above-right of the pill (not pinnable), ones with SVG/img the card below.
  function noteDisplay(npill, note) {
    const o = note[3] || {};
    const explicit = npill.dataset.display || o.display;
    if (explicit) return explicit;
    if (npill.dataset.trigger || npill.dataset.click || o.trigger || o.click) return "below";
    return /<(svg|img)\b/i.test(note[1] || "") ? "below" : "tip";
  }
  function handleNotePillClick(npill) {
    const nid = npill.dataset.note;
    const note = SHORT_NOTES[nid];
    if (!note || !(note[1] && note[1].trim())) return;
    const disp = noteDisplay(npill, note);
    if (disp === "tip") return;  // hover tips are not pinnable
    const trig = npill.dataset.trigger || (note[3] && note[3].trigger) || "both";
    const clk = npill.dataset.click || (note[3] && note[3].click) || "pin";
    if (trig === "hover" || clk === "none") return;
    if (clk === "jump" && note[2]) { jumpToTarget(note[2], npill); return; }
    if (disp === "float") {
      const ex = popStack[0];
      if (ex && ex.triggerEl === npill && ex.pinned) closePopFrom(0, true);
      else openFloatPopover(npill, nid, true);
      return;
    }
    togglePinNoteBox(npill);
  }

  function renderNoteToolsHtml(nid, locStr) {
    return `<span class="nb-annot-tools">`
      + (locStr ? `<button class="nb-tool-btn" data-copy-ref="${escHtml(locStr)}" title="复制引用 [[${escHtml(locStr)}]]">🔗</button>` : "")
      + `<button class="nb-tool-btn nb-edit-only" data-edit-note="${escHtml(nid)}" title="编辑此精注">✏️</button>`
      + `<button class="nb-tool-btn nb-tool-del nb-edit-only" data-del-note="${escHtml(nid)}" title="删除此精注">🗑</button></span>`;
  }
  async function deleteNoteById(nid, lineEl, triggerBtn, directBox) {
    if (!copilotStatus.can_note_edit) {
      showToast("当前为只读模式：请用 `codebook.py serve <books目录>` 启动，且该书目录下需有 spec.json。", true);
      return false;
    }
    const existing = SHORT_NOTES[nid];
    if (!existing) return false;
    if (!confirm(`确定要删除精注「${existing[0]}」吗？`)) return false;
    const isDeep = nid.startsWith("d::");
    const [rel, ln] = (existing[2] || "").split("::");
    const lc = lineEl && lineEl.querySelector(".lc");
    const lineText = (lc ? lc.textContent : "").trim();
    if (triggerBtn) triggerBtn.disabled = true;
    const pillEl = lineEl ? lineEl.querySelector(`.note-pill[data-note="${CSS.escape(nid)}"]`) : null;
    const stopSpinner = attachPillSpinner(pillEl);
    try {
      const r = await fetch("api/note", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          action: "delete",
          file: rel,
          line: +ln,
          is_deep: isDeep,
          deep_key: isDeep ? existing[2] : "",
          orig_needle: existing[4] || lineText,
          orig_title: existing[0],
        }),
      });
      if (stopSpinner) stopSpinner();
      if (r.status === 404) {
        showToast("未找到目标精注条目（或 serve 进程版本较旧，请重启 codebook.py serve）。", true);
        if (triggerBtn) triggerBtn.disabled = false;
        return false;
      }
      const data = await r.json();
      if (!r.ok || !data.ok) {
        showToast("删除失败：" + (data.error || r.status), true);
        if (triggerBtn) triggerBtn.disabled = false;
        return false;
      }
      closePopFrom(0, true);
      if (hoverNotePill && hoverNotePill.dataset.note === nid) { hoverNotePill = null; hoverNoteBox = null; }
      if (directBox && directBox.classList.contains("nb-annot")) directBox.remove();
      document.querySelectorAll(
        `.note-pill[data-note="${CSS.escape(nid)}"], .nb-annot[data-note-box="${CSS.escape(nid)}"], .nb-annot[data-static-note="${CSS.escape(nid)}"]`
      ).forEach(el => el.remove());
      delete SHORT_NOTES[nid];
      return true;
    } catch (err) {
      if (stopSpinner) stopSpinner();
      showToast("删除请求失败：" + err.message, true);
      if (triggerBtn) triggerBtn.disabled = false;
      return false;
    }
  }

  // Body text appended by 「写入电子书」 is tagged .cb-added[data-add-id] by the server; give it a 🗑.
  function initAddedBlocks(root) {
    root.querySelectorAll(".cb-added[data-add-id]").forEach(blk => {
      if (blk.querySelector(":scope > .cb-added-tools")) return;
      blk.insertAdjacentHTML("afterbegin", `<span class="cb-added-tools nb-edit-only">`
        + `<button class="nb-tool-btn nb-tool-del" data-del-block="${escHtml(blk.dataset.addId)}" title="删除这段 Copilot 写入的正文">🗑</button></span>`);
    });
  }
  async function deleteAddedBlock(btn) {
    const blk = btn.closest(".cb-added");
    if (!blk) return;
    const preview = blk.textContent.replace(/^\s*🗑/, "").replace(/\s+/g, " ").trim().slice(0, 60);
    if (!confirm(`确定要删除这段 Copilot 写入的正文吗？\n\n「${preview}…」`)) return;
    btn.disabled = true;
    blk.classList.add("deleting");
    try {
      const r = await fetch("api/block", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "delete", id: blk.dataset.addId }),
      });
      const data = await r.json().catch(() => ({}));
      if (r.status === 404 && !data.error) throw new Error("当前 serve 进程版本较旧（不支持删除正文），请重启 codebook.py serve 后刷新页面");
      if (!r.ok || !data.ok) throw new Error(data.error || ("HTTP " + r.status));
      blk.remove();
      showToast("已删除这段正文");
    } catch (err) {
      btn.disabled = false;
      blk.classList.remove("deleting");
      showToast("删除失败：" + err.message, true);
    }
  }

  // Unified inline note pills: hover temporarily opens, click pins open / closes
  let hoverNotePill = null, hoverNoteBox = null, noteHideTimer = null;
  function createNoteBoxEl(npill, nid, note) {
    const lineEl = npill.closest(".code-line");
    if (!lineEl || !lineEl.parentElement) return null;
    const lc = lineEl.querySelector(".lc");
    const rawTxt = lc ? lc.textContent : "";
    const indent = rawTxt.length - rawTxt.trimStart().length;
    const div = document.createElement("div");
    div.className = "nb-annot nb-annot-below";
    div.dataset.noteBox = nid;
    div.style.marginLeft = `calc(58px + ${Math.min(indent, 24)}ch)`;
    const locStr = note[5] || "";
    div.innerHTML = `${renderNoteToolsHtml(nid, locStr)}<span class="nb-annot-t">▸ ${compileNoteRefsJS(escHtml(note[0]))}：</span>${compileNoteRefsJS(note[1])}`;
    let anchor = lineEl;
    while (anchor.nextElementSibling && anchor.nextElementSibling.classList.contains("nb-annot-below")) {
      anchor = anchor.nextElementSibling;
    }
    anchor.insertAdjacentElement("afterend", div);
    linkifySymbols(div, note[2] ? note[2].split("::")[0] : "");
    return div;
  }

  // ===== Clean HTML serializer & WYSIWYG helpers for the In-Page Note Editor =====
  const ALLOWED_NOTE_TAGS = new Set([
    "code", "b", "strong", "em", "i", "br", "p", "ul", "ol", "li",
    "h4", "table", "thead", "tbody", "tr", "th", "td", "a"
  ]);
  function sanitizeEditorHtml(rootEl) {
    function walk(node, inCode) {
      if (node.nodeType === 3) {
        return node.nodeValue.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
      }
      if (node.nodeType !== 1) return "";
      const tag = node.tagName.toLowerCase();
      if (tag === "br") return "<br>";
      if (tag === "svg") return node.outerHTML;
      if (tag === "div") {
        let inner = "";
        node.childNodes.forEach(ch => { inner += walk(ch, inCode); });
        if (!inner || inner === "<br>") return "<br>";
        return (node.previousSibling ? "<br>" : "") + inner;
      }
      if (tag === "code") {
        let inner = "";
        node.childNodes.forEach(ch => { inner += walk(ch, true); });
        if (!inner) return "";
        return inCode ? inner : `<code>${inner}</code>`;
      }
      let inner = "";
      node.childNodes.forEach(ch => { inner += walk(ch, inCode); });
      if (!ALLOWED_NOTE_TAGS.has(tag)) return inner;
      if (tag === "a") {
        const dj = node.getAttribute("data-jump");
        if (dj) return `<a class="line-jump" data-jump="${escHtml(dj)}">${inner}</a>`;
        return inner;
      }
      if (tag === "strong") return `<b>${inner}</b>`;
      return `<${tag}>${inner}</${tag}>`;
    }
    let out = "";
    rootEl.childNodes.forEach(ch => { out += walk(ch, false); });
    return out.replace(/(?:<br>\s*)+$/, "").trim();
  }
  function toggleCodeSelection(richEl) {
    richEl.focus();
    const sel = window.getSelection();
    if (!sel || !sel.rangeCount) return;
    const range = sel.getRangeAt(0);
    if (!richEl.contains(range.commonAncestorContainer)) return;
    const anc = range.commonAncestorContainer.nodeType === 1
      ? range.commonAncestorContainer
      : range.commonAncestorContainer.parentElement;
    const existingCode = anc && anc.closest ? anc.closest("code") : null;
    if (existingCode && richEl.contains(existingCode)) {
      const txt = document.createTextNode(existingCode.textContent || "");
      existingCode.parentNode.replaceChild(txt, existingCode);
      const nr = document.createRange();
      nr.selectNodeContents(txt);
      sel.removeAllRanges();
      sel.addRange(nr);
      return;
    }
    const text = range.toString();
    const code = document.createElement("code");
    code.textContent = text || "code";
    range.deleteContents();
    range.insertNode(code);
    const nr = document.createRange();
    if (text) {
      // Place caret after the newly created <code> so user can keep typing normal text
      nr.setStartAfter(code);
      nr.collapse(true);
    } else {
      nr.selectNodeContents(code);
    }
    sel.removeAllRanges();
    sel.addRange(nr);
  }

  // ===== Direct In-Page Note Editor (WYSIWYG + HTML mode; works whenever the book directory has spec.json) =====
  function openNoteEditor({ mode, nid, lineEl, lineKey }) {
    if (!copilotStatus.can_note_edit) {
      alert("当前为只读模式。请通过 `python3 codebook.py serve <books目录>` 启动（该书目录下需有 spec.json）以启用网页直接编辑精注。");
      return;
    }
    document.querySelectorAll(".note-editor").forEach(e => e.remove());
    const isEdit = mode === "edit" && nid && SHORT_NOTES[nid];
    const existing = isEdit ? SHORT_NOTES[nid] : null;
    const isDeep = isEdit && nid.startsWith("d::");
    const [rel, ln] = (isEdit ? existing[2] : lineKey).split("::");
    const lc = lineEl.querySelector(".lc");
    const lineText = (lc ? lc.textContent : "").trim();
    const curOpts = (existing && existing[3]) || {};
    const curDisp = ["below", "float"].includes(curOpts.display) ? curOpts.display : "auto";
    const curTrig = curOpts.trigger || "both";
    const curClick = curOpts.click || "pin";

    const ed = document.createElement("div");
    ed.className = "note-editor";
    ed.innerHTML = `
      <div class="ne-head">
        <span>${isEdit ? `✏️ 编辑精注 · ${escHtml(existing[5] || (rel + ":L" + ln))}` : `＋ 新增精注 · ${escHtml(rel)}:L${escHtml(ln)}`}</span>
        <span class="ne-hint">支持 [[文件名:行号:序号]] 或 [[文件名:行号:序号|显示文字|click=pin]]</span>
      </div>
      <div class="ne-row">
        <span class="ne-lbl">标题</span>
        <input class="ne-input ne-title" type="text" placeholder="简短标题（可含 [[file:line:0]]）" />
      </div>
      <div class="ne-toolbar">
        <button class="ne-tb-btn ne-tb-code" type="button" data-tb="code" title="将选中文字设为/取消行内代码 (Ctrl+E)">&lt;/&gt; Code</button>
        <button class="ne-tb-btn" type="button" data-tb="bold" title="加粗 / 取消加粗 (Ctrl+B)"><b>B</b></button>
        <button class="ne-tb-btn" type="button" data-tb="ul" title="无序列表">• 列表</button>
        <span class="ne-tb-sep"></span>
        <button class="ne-tb-btn" type="button" data-tb="ref" title="插入精注悬浮引用 [[file:line:0]]">🔗 插入引用</button>
        <button class="ne-tb-btn ne-tb-right" type="button" data-tb="html" title="切换所见即所得 / 原始 HTML 源码">HTML</button>
      </div>
      <div class="ne-rich" contenteditable="true" spellcheck="false" data-placeholder="可选：留空则仅显示胶囊标题（悬浮/点击由标题内链接或符号决定）；也可输入正文并用 </> Code 格式化..."></div>
      <textarea class="ne-textarea ne-body hidden" spellcheck="false" placeholder="原始 HTML 内容..."></textarea>
      ${isDeep ? "" : `<div class="ne-row" style="margin-top:6px;">
        <span class="ne-lbl">显示</span>
        <select class="ne-select ne-disp">
          <option value="auto">自动：无图→右上方悬浮提示，含图→下方卡片</option>
          <option value="below">行尾胶囊 → 下方卡片</option>
          <option value="float">行尾胶囊 → 暗色浮窗</option>
        </select>
        <span class="ne-lbl">触发</span>
        <select class="ne-select ne-trig">
          <option value="both">悬浮预览 + 点击固定</option>
          <option value="hover">仅悬浮</option>
          <option value="click">仅点击</option>
        </select>
        <span class="ne-lbl">点击</span>
        <select class="ne-select ne-click">
          <option value="pin">固定开关</option>
          <option value="jump">跳转源码</option>
          <option value="none">无动作</option>
        </select>
      </div>`}
      <div class="ne-foot">
        <span class="ne-hint">Ctrl+E 代码 · Ctrl+B 加粗 · Ctrl+Enter 保存 · Esc 取消</span>
        <div class="ne-btns">
          ${isEdit ? `<button class="ne-del" type="button">🗑 删除</button>` : ""}
          <button class="ne-cancel" type="button">取消</button>
          <button class="ne-save" type="button">💾 保存</button>
        </div>
      </div>`;
    lineEl.insertAdjacentElement("afterend", ed);
    const titleIn = ed.querySelector(".ne-title");
    const richEl = ed.querySelector(".ne-rich");
    const bodyIn = ed.querySelector(".ne-body");
    const dispSel = ed.querySelector(".ne-disp");
    const trigSel = ed.querySelector(".ne-trig");
    const clickSel = ed.querySelector(".ne-click");
    const htmlToggleBtn = ed.querySelector('[data-tb="html"]');
    let isHtmlMode = false;

    if (isEdit) {
      titleIn.value = existing[0] || "";
      richEl.innerHTML = existing[1] || "";
      bodyIn.value = existing[1] || "";
    }
    if (dispSel) dispSel.value = curDisp;
    if (trigSel) trigSel.value = curTrig;
    if (clickSel) clickSel.value = curClick;
    if (isEdit) richEl.focus(); else titleIn.focus();

    function getBodyHtml() {
      return isHtmlMode ? bodyIn.value.trim() : sanitizeEditorHtml(richEl);
    }

    // Plain-text paste in WYSIWYG mode to keep HTML clean
    richEl.addEventListener("paste", ev => {
      ev.preventDefault();
      const txt = (ev.clipboardData || window.clipboardData).getData("text/plain");
      document.execCommand("insertText", false, txt);
    });

    // Toolbar interactions (preventDefault on mousedown keeps editor text selection intact)
    ed.querySelectorAll(".ne-tb-btn").forEach(btn => {
      btn.addEventListener("mousedown", ev => ev.preventDefault());
      btn.addEventListener("click", () => {
        const act = btn.dataset.tb;
        if (act === "html") {
          isHtmlMode = !isHtmlMode;
          htmlToggleBtn.classList.toggle("active", isHtmlMode);
          if (isHtmlMode) {
            bodyIn.value = sanitizeEditorHtml(richEl);
            richEl.classList.add("hidden");
            bodyIn.classList.remove("hidden");
            bodyIn.focus();
          } else {
            richEl.innerHTML = bodyIn.value;
            bodyIn.classList.add("hidden");
            richEl.classList.remove("hidden");
            richEl.focus();
          }
          return;
        }
        if (act === "code") {
          if (isHtmlMode) {
            const s = bodyIn.selectionStart, e = bodyIn.selectionEnd;
            const selTxt = bodyIn.value.slice(s, e) || "code";
            bodyIn.setRangeText(`<code>${selTxt}</code>`, s, e, "end");
            bodyIn.focus();
          } else {
            toggleCodeSelection(richEl);
          }
        } else if (act === "bold") {
          if (isHtmlMode) {
            const s = bodyIn.selectionStart, e = bodyIn.selectionEnd;
            const selTxt = bodyIn.value.slice(s, e) || "粗体";
            bodyIn.setRangeText(`<b>${selTxt}</b>`, s, e, "end");
            bodyIn.focus();
          } else {
            richEl.focus();
            document.execCommand("bold");
          }
        } else if (act === "ul") {
          if (!isHtmlMode) {
            richEl.focus();
            document.execCommand("insertUnorderedList");
          }
        } else if (act === "ref") {
          const target = prompt("输入目标精注地址（例如 small_m.py:72:0，可先点目标精注的 🔗 复制）：", `${rel}:${ln}:0`);
          if (!target) return;
          const clean = target.trim().replace(/^\[\[|\]\]$/g, "");
          if (isHtmlMode) {
            const s = bodyIn.selectionStart, e = bodyIn.selectionEnd;
            const selTxt = bodyIn.value.slice(s, e).trim();
            const token = selTxt ? `[[${clean}|${selTxt}]]` : `[[${clean}]]`;
            bodyIn.setRangeText(token, s, e, "end");
            bodyIn.focus();
          } else {
            richEl.focus();
            const sel = window.getSelection();
            const selTxt = sel ? sel.toString().trim() : "";
            const token = selTxt ? `[[${clean}|${selTxt}]]` : `[[${clean}]]`;
            document.execCommand("insertText", false, token);
          }
        }
      });
    });

    const saveBtn = ed.querySelector(".ne-save");
    const delBtn = ed.querySelector(".ne-del");
    ed.querySelector(".ne-cancel").onclick = () => ed.remove();
    ed.addEventListener("keydown", ev => {
      if (ev.key === "Escape") { ev.stopPropagation(); ed.remove(); }
      if ((ev.ctrlKey || ev.metaKey) && ev.key === "Enter") { ev.preventDefault(); saveBtn.click(); }
      if ((ev.ctrlKey || ev.metaKey) && ev.key.toLowerCase() === "e" && !isHtmlMode && document.activeElement === richEl) {
        ev.preventDefault();
        toggleCodeSelection(richEl);
      }
    });

    saveBtn.onclick = async () => {
      const newTitle = titleIn.value.trim();
      const newBody = getBodyHtml();
      if (!newTitle) { showToast("标题不能为空", true); titleIn.focus(); return; }
      const opts = {};
      if (dispSel && dispSel.value !== "auto") opts.display = dispSel.value;
      if (trigSel && trigSel.value !== "both") opts.trigger = trigSel.value;
      if (clickSel && clickSel.value !== "pin") opts.click = clickSel.value;

      const payload = isEdit
        ? {
            action: "update",
            file: rel,
            line: +ln,
            is_deep: isDeep,
            deep_key: isDeep ? existing[2] : "",
            orig_needle: existing[4] || lineText,
            orig_title: existing[0],
            title: newTitle,
            body: newBody,
            opts,
          }
        : {
            action: "add",
            file: rel,
            line: +ln,
            needle: lineText,
            title: newTitle,
            body: newBody,
            opts,
          };

      // Close editor immediately and show a spinning loader on the note pill while updating
      ed.remove();
      let targetPill = null;
      let prevSnap = null;
      let createdNid = "";
      let createdLoc = "";
      let createdAlias = "";
      const isTitleOnly = !newBody;

      if (isEdit) {
        prevSnap = [existing[0], existing[1], existing[3] ? { ...existing[3] } : {}];
        existing[0] = newTitle;
        existing[1] = newBody;
        existing[3] = opts;
        targetPill = lineEl.querySelector(`.note-pill[data-note="${CSS.escape(nid)}"]`);
        if (targetPill) {
          if (opts.display) targetPill.dataset.display = opts.display; else delete targetPill.dataset.display;
          if (opts.trigger) targetPill.dataset.trigger = opts.trigger; else delete targetPill.dataset.trigger;
          if (opts.click) targetPill.dataset.click = opts.click; else delete targetPill.dataset.click;
          targetPill.classList.toggle("title-only", isTitleOnly);
          if (isTitleOnly) targetPill.classList.remove("open", "pinned");
          setPillTitle(targetPill, !isTitleOnly && targetPill.classList.contains("open"), newTitle);
        }
        const openBox = lineEl.parentElement && lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(nid)}"], .nb-annot[data-static-note="${CSS.escape(nid)}"]`);
        if (openBox) {
          if (isTitleOnly) {
            openBox.remove();
          } else {
            const ls = existing[5] || "";
            openBox.innerHTML = `${renderNoteToolsHtml(nid, ls)}<span class="nb-annot-t">▸ ${compileNoteRefsJS(escHtml(newTitle))}：</span>${compileNoteRefsJS(newBody)}`;
            linkifySymbols(openBox, rel);
          }
        }
      } else {
        const existingPills = lineEl.querySelectorAll(".note-pill").length;
        createdLoc = `${rel}:${ln}:${existingPills}`;
        createdAlias = existingPills === 0 ? `${rel}:${ln}` : "";
        createdNid = "nu" + Date.now().toString(36);
        SHORT_NOTES[createdNid] = [newTitle, newBody, `${rel}::${ln}`, opts, lineText, createdLoc];
        NOTE_BY_LOC[createdLoc] = createdNid;
        if (createdAlias) NOTE_BY_LOC[createdAlias] = createdNid;
        targetPill = document.createElement("span");
        targetPill.className = newBody ? "note-pill" : "note-pill title-only";
        targetPill.dataset.note = createdNid;
        if (opts.display) targetPill.dataset.display = opts.display;
        if (opts.trigger) targetPill.dataset.trigger = opts.trigger;
        if (opts.click) targetPill.dataset.click = opts.click;
        setPillTitle(targetPill, false, newTitle);
        lineEl.appendChild(targetPill);
      }

      const stopSpinner = attachPillSpinner(targetPill);
      try {
        const r = await fetch("api/note", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(payload),
        });
        if (stopSpinner) stopSpinner();
        if (r.status === 404) {
          throw new Error("未找到目标精注条目（或 serve 进程版本较旧，请重启 codebook.py serve）");
        }
        const data = await r.json();
        if (!r.ok || !data.ok) throw new Error(data.error || ("HTTP " + r.status));
        flashLine(lineEl);
      } catch (err) {
        if (stopSpinner) stopSpinner();
        if (isEdit && prevSnap) {
          existing[0] = prevSnap[0];
          existing[1] = prevSnap[1];
          existing[3] = prevSnap[2];
          if (targetPill) {
            targetPill.classList.toggle("title-only", !(prevSnap[1] && prevSnap[1].trim()));
            setPillTitle(targetPill, targetPill.classList.contains("open"), prevSnap[0]);
          }
        } else if (!isEdit && targetPill) {
          targetPill.remove();
          delete SHORT_NOTES[createdNid];
          if (createdLoc) delete NOTE_BY_LOC[createdLoc];
          if (createdAlias) delete NOTE_BY_LOC[createdAlias];
        }
        showToast("保存失败：" + err.message, true);
      }
    };

    if (delBtn) delBtn.onclick = async () => {
      const ok = await deleteNoteById(nid, lineEl, delBtn);
      if (ok) ed.remove();
    };
  }
  function setPillTitle(npill, open, title) {
    const nid = npill.dataset.note || "";
    const note = SHORT_NOTES[nid];
    const isTitleOnly = npill.classList.contains("title-only") || (note && !(note[1] && note[1].trim()));
    if (isTitleOnly) {
      npill.classList.add("title-only");
      const mini = `<span class="npill-mini-tools nb-edit-only">`
        + `<button class="npill-mini-btn" data-edit-note="${escHtml(nid)}" title="编辑此精注">✏️</button>`
        + `<button class="npill-mini-btn nb-tool-del" data-del-note="${escHtml(nid)}" title="删除此精注">🗑</button>`
        + `</span>`;
      npill.innerHTML = compileNoteRefsJS(escHtml(title)) + mini;
      linkifySymbols(npill, note && note[2] ? note[2].split("::")[0] : "");
    } else {
      npill.classList.remove("title-only");
      npill.innerHTML = (open ? "▾ " : "▸ ") + compileNoteRefsJS(escHtml(title));
    }
  }
  function hideHoverNoteBox() {
    if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
    if (hoverNotePill && !hoverNotePill.classList.contains("pinned")) {
      if (hoverNoteBox) hoverNoteBox.remove();
      const note = SHORT_NOTES[hoverNotePill.dataset.note];
      hoverNotePill.classList.remove("open");
      if (note) setPillTitle(hoverNotePill, false, note[0]);
    }
    hoverNotePill = null;
    hoverNoteBox = null;
  }
  function scheduleHideNoteBox() {
    if (noteHideTimer) clearTimeout(noteHideTimer);
    noteHideTimer = setTimeout(hideHoverNoteBox, 80);
  }
  function previewNoteBox(npill) {
    if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
    if (npill.classList.contains("pinned") || hoverNotePill === npill) return;
    hideHoverNoteBox();
    const nid = npill.dataset.note;
    const note = SHORT_NOTES[nid];
    if (!note) return;
    const div = createNoteBoxEl(npill, nid, note);
    if (!div) return;
    npill.classList.add("open");
    setPillTitle(npill, true, note[0]);
    hoverNotePill = npill;
    hoverNoteBox = div;
  }
  function togglePinNoteBox(npill) {
    if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
    const nid = npill.dataset.note;
    const note = SHORT_NOTES[nid];
    const lineEl = npill.closest(".code-line");
    if (!note || !lineEl || !lineEl.parentElement) return;
    const existing = lineEl.parentElement.querySelector(`.nb-annot[data-note-box="${CSS.escape(nid)}"]`);
    if (npill.classList.contains("pinned")) {
      if (existing) existing.remove();
      npill.classList.remove("pinned", "open");
      setPillTitle(npill, false, note[0]);
      if (hoverNotePill === npill) { hoverNotePill = null; hoverNoteBox = null; }
    } else {
      if (!existing) createNoteBoxEl(npill, nid, note);
      npill.classList.add("pinned", "open");
      setPillTitle(npill, true, note[0]);
      if (hoverNotePill === npill) { hoverNotePill = null; hoverNoteBox = null; }
    }
  }

  // What hovering `target` shows: a note popover/box, or a symbol's tip and highlight (none of the
  // popups when `quiet`, i.e. Ctrl held). Returns whether a popup is up; taps use it too (Touch).
  function hoverOn(target, quiet) {
    const refPill = target.closest(".ref-pill[data-ref-note]");
    if (refPill) {
      if (quiet || (refPill.dataset.trigger || "both") === "click") return false;
      return !!openFloatPopover(refPill, refPill.dataset.refNote, false);
    }
    const npill = target.closest(".note-pill[data-note]");
    if (npill && !npill.classList.contains("title-only")) {
      const note = SHORT_NOTES[npill.dataset.note];
      if (note && note[1] && note[1].trim()) {
        const disp = noteDisplay(npill, note);
        const trig = npill.dataset.trigger || (note[3] && note[3].trigger) || "both";
        if (quiet || trig === "click") return false;
        if (disp === "float" || disp === "tip") return !!openFloatPopover(npill, npill.dataset.note, false, disp === "tip");
        previewNoteBox(npill);
        return hoverNotePill === npill;
      }
    }
    if (hoverNoteBox && hoverNoteBox.contains(target)) {
      if (noteHideTimer) { clearTimeout(noteHideTimer); noteHideTimer = null; }
      return false;
    }
    const nav = target.closest(".rm-link[data-goto-node], .rm-link[data-goto-helper], .fold-pill[data-fold], .bar-crumb[data-goto-node], .doc-go[data-goto-node], .doc-crumb[data-goto-node]");
    if (nav) {
      activeTok = nav;
      if (quiet) { tip.style.display = "none"; return false; }
      return showNavTip(nav);
    }
    const sym = target.closest("[data-sym]");
    if (sym) {
      activeTok = sym;
      if (quiet) { tip.style.display = "none"; return false; }
      return showSymTip(sym);
    }
    const xtok = target.closest(".xtok");
    if (xtok) {
      activeTok = xtok;
      highlightSymbol(xtok);
      if (quiet) { tip.style.display = "none"; return false; }
      return showExtTip(xtok);
    }
    const tvp = target.closest(".tv-pill[data-tv]");
    if (tvp) {
      activeTok = tvp;
      if (quiet) { tip.style.display = "none"; return false; }
      return showTvTip(tvp);
    }
    const ftok = target.closest(".ftok");
    if (ftok) {
      activeTok = ftok;
      highlightSymbol(ftok);
      if (quiet) { tip.style.display = "none"; return false; }
      return showFuncTip(ftok);
    }
    const vtok = target.closest(".vtok");
    if (vtok) {
      activeTok = vtok;
      highlightSymbol(vtok);
      if (quiet) { tip.style.display = "none"; return false; }
      return showVarTip(vtok);
    }
    const jtok = target.closest(".jtok[data-def]");
    if (!jtok) return false;
    activeTok = jtok;
    highlightSymbol(jtok);
    if (quiet) { tip.style.display = "none"; return false; }
    const [dr, dl] = jtok.dataset.def.split("::");
    const ld = LOCAL_DEFS[jtok.dataset.def + "::" + jtok.textContent];
    tip.className = "";
    if (ld) {
      const [vtype, assignExpr, cmt, scopeTag] = ld;
      let h = `<div class="vt-head"><span class="vt-name">${escHtml(jtok.textContent)}</span>`
        + `<span class="vt-badge">${escHtml(vtype)}</span>`
        + `<span class="vt-badge" style="color:#f5c451;border-color:#5c4414;background:#2c220e;">${escHtml(scopeTag)}</span></div>`;
      if (assignExpr) {
        h += `<div class="vt-assign"><span class="vt-assign-k">赋值</span>= ${escHtml(assignExpr)}</div>`;
      }
      if (cmt) {
        h += `<div class="vt-desc">${escHtml(cmt)}</div>`;
      }
      h += `<div class="vt-jump-hint">↵ ${tapWord()}跳转到定义 · ${escHtml(dr)}:L${dl}</div>`;
      tip.innerHTML = h;
    } else {
      tip.className = "vt-capsule";
      tip.innerHTML = `<div class="vt-head"><span class="vt-name">${escHtml(jtok.textContent)}</span><span class="vt-badge vt-shape">${escHtml(dr)}:L${dl}</span><span class="vt-go">↵ ${tapWord()}跳转</span></div>`;
    }
    tip.style.display = "block";
    placeTip(jtok);
    return true;
  }
  document.addEventListener("mouseover", e => { if (!touchInput && e.target.closest) hoverOn(e.target, !!e.ctrlKey); });
  document.addEventListener("mousemove", e => {
    if (e.ctrlKey) {
      if (tip.style.display !== "none") tip.style.display = "none";
      return;
    }
  });
  document.addEventListener("mouseout", e => {
    if (touchInput) return;
    let leftRef = e.target.closest && e.target.closest(".ref-pill[data-ref-note]");
    if (!leftRef) {
      const np = e.target.closest && e.target.closest(".note-pill[data-note]");
      const nn = np && SHORT_NOTES[np.dataset.note];
      if (nn && ["float", "tip"].includes(noteDisplay(np, nn))) leftRef = np;
    }
    if (leftRef) {
      const rt = e.relatedTarget;
      const lvl = Math.min(2, popoverLevelOf(leftRef));
      const entry = popStack[lvl];
      if (entry && entry.triggerEl === leftRef && !entry.pinned) {
        if (!rt || (!leftRef.contains(rt) && !entry.popEl.contains(rt))) {
          scheduleClosePopFrom(lvl);
        }
      }
    }
    if (hoverNotePill && (hoverNotePill.contains(e.target) || (hoverNoteBox && hoverNoteBox.contains(e.target)))) {
      const rt = e.relatedTarget;
      const inPop = popStack.some(p => p.popEl.contains(rt));
      if (!inPop && (!rt || (!hoverNotePill.contains(rt) && !(hoverNoteBox && hoverNoteBox.contains(rt))))) {
        scheduleHideNoteBox();
      }
    }
    if (activeTok && (!e.relatedTarget || !activeTok.contains(e.relatedTarget))) {
      activeTok = null; tip.style.display = "none"; clearSymHi();
    }
  });

  // ===== Touch: a tap shows what hovering shows, a second tap on the same thing clicks it =====
  // A tap's mouse events (mouseover ... click), if the browser sends them at all, follow its
  // pointer events; the hover handlers skip them. A tap on a symbol or pill is handled on
  // pointerup and its own click dropped: the first tap shows the hover, unless the click opens
  // the same content itself (a note pill shown as a card or below its line, which the click
  // pins); otherwise, and on a second tap, the tap clicks.
  function tapHovers(el) {
    if (el.classList.contains("ref-pill")) return (el.dataset.trigger || "both") !== "click" && el.dataset.click !== "pin";
    if (!el.classList.contains("note-pill")) return true;
    const note = SHORT_NOTES[el.dataset.note];
    if (!note) return false;
    const o = note[3] || {};
    return noteDisplay(el, note) === "tip" || (el.dataset.trigger || o.trigger) === "hover" || (el.dataset.click || o.click || "pin") !== "pin";
  }
  function hoverOff(el) {
    if (el === activeTok) { activeTok = null; tip.style.display = "none"; clearSymHi(); }
    if (el === hoverNotePill) hideHoverNoteBox();
    const i = popStack.findIndex(p => p.triggerEl === el);
    if (i >= 0) closePopFrom(i, false);
  }
  let tapDown = null, dropClickUntil = 0;
  document.addEventListener("pointerdown", e => {
    tapDown = null;
    dropClickUntil = 0;
    if (e.pointerType !== "touch") return;
    // touching anything else closes what a tap showed; popups stay while touched inside
    const t = e.target;
    if (activeTok && !activeTok.contains(t) && !tip.contains(t)) { activeTok = null; tip.style.display = "none"; clearSymHi(); }
    if (!t.closest(".note-popover, .nb-annot") && !popStack.some(p => p.triggerEl.contains(t)) && !(hoverNotePill && hoverNotePill.contains(t))) {
      closePopFrom(0, false);
      hideHoverNoteBox();
    }
    if (refsPop.style.display === "block" && !refsPop.contains(t)) closeRefsPop();
    const el = e.isPrimary && t.closest(".ftok, .vtok, .xtok, [data-sym], .tv-pill[data-tv], .jtok[data-def], .ref-pill[data-ref-note], .note-pill[data-note]:not(.title-only)");
    if (el) tapDown = { el, t, x: e.clientX, y: e.clientY };
  }, true);
  document.addEventListener("pointercancel", () => { tapDown = null; }, true);
  document.addEventListener("pointerup", e => {
    const d = tapDown;
    tapDown = null;
    if (!d || e.pointerType !== "touch" || Math.hypot(e.clientX - d.x, e.clientY - d.y) > 10) return;
    const showing = d.el === activeTok || d.el === hoverNotePill || popStack.some(p => p.triggerEl === d.el);
    if (showing) hoverOff(d.el);
    if (showing || !tapHovers(d.el) || !hoverOn(d.el, false)) {
      d.t.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true, view: window, clientX: e.clientX, clientY: e.clientY }));
    }
    dropClickUntil = e.timeStamp + 600;
  }, true);
  document.addEventListener("click", e => {
    if (e.isTrusted && e.timeStamp < dropClickUntil) { dropClickUntil = 0; e.preventDefault(); e.stopPropagation(); }
  }, true);
  const bar = document.getElementById("progress-bar");
  window.addEventListener("scroll", () => { const h = document.documentElement; bar.style.width = Math.min(100, Math.max(0, (h.scrollTop / (h.scrollHeight - h.clientHeight || 1)) * 100)) + "%"; }, { passive: true });

  // ===== Multi-turn Copilot CLI Q&A (codebook.py serve), in floating windows =====
  let copilotStatus = { available: false, checked: false, reason: "当前为离线静态模式（未通过 codebook.py serve 启动）。请运行：python3 codebook.py serve <books目录>" };
  const statusEl = document.getElementById("copilot-status");
  async function checkBackend() {
    if (location.protocol === "file:") {
      copilotStatus.checked = true;
      statusEl.className = "offline";
      statusEl.textContent = "○ 离线模式（启动 serve 开启问答）";
      return;
    }
    try {
      const r = await fetch("api/status", { cache: "no-store" });
      if (!r.ok) throw new Error("HTTP " + r.status);
      const data = await r.json();
      copilotStatus = { ...data, checked: true };
      if (!document.getElementById("library-link")) {
        const a = document.createElement("a");
        a.id = "library-link";
        a.href = "../";
        a.textContent = "📚 返回书架";
        document.querySelector(".sidebar-header").prepend(a);
      }
      const noteEditOn = !!(data.can_note_edit || data.can_edit || data.spec);
      copilotStatus.can_note_edit = noteEditOn;
      document.body.classList.toggle("can-note-edit", noteEditOn);
      document.body.classList.toggle("cb-copilot", !!data.available);
      if (data.available) {
        statusEl.className = "online";
        const modeTxt = (data.can_edit ? "问答 + 编辑" : "实时问答") + (data.web ? " + 联网" : "");
        const mdlTxt = data.model && data.model !== "default" ? data.model : "CLI 默认";
        const roTxt = data.src ? " · 源码只读" : "";
        statusEl.textContent = `● ${modeTxt} (${mdlTxt}${roTxt})`;
      } else if (data.can_note_edit) {
        statusEl.className = "online";
        statusEl.textContent = "● 本地精注编辑已开启";
      } else {
        statusEl.className = "offline";
        statusEl.textContent = "○ Copilot CLI 不可用";
      }
    } catch (_) {
      copilotStatus.checked = true;
      statusEl.className = "offline";
      statusEl.textContent = "○ 静态预览（用 codebook.py serve 开启问答）";
    }
  }
  checkBackend();

  // An SVG of an answer, made safe to show (answers can be saved into a book that is published): the
  // drawing elements only, no event handlers, no javascript: values, links only within the drawing.
  // Parsed in an inert template, so nothing in it loads or runs meanwhile.
  const SVG_TAGS = new Set(("svg g defs symbol title desc path rect circle ellipse line polyline polygon text tspan textpath "
    + "marker lineargradient radialgradient stop pattern clippath mask use filter fegaussianblur feoffset feblend "
    + "feflood fecomposite femerge femergenode fecolormatrix fedropshadow").split(" "));
  function sanitizeSvg(rawSvg) {
    const tpl = document.createElement("template");
    tpl.innerHTML = String(rawSvg || "");
    for (const el of Array.from(tpl.content.querySelectorAll("*"))) {
      if (el.localName.toLowerCase() === "a") {
        el.replaceWith(...el.childNodes);  // a link's drawing stays, the link goes
        continue;
      }
      if (!SVG_TAGS.has(el.localName.toLowerCase())) {
        el.remove();
        continue;
      }
      for (const a of Array.from(el.attributes)) {
        const n = a.name.toLowerCase(), v = a.value.replace(/[\s\u0000-\u001f]+/g, "").toLowerCase();
        if (n.startsWith("on") || v.includes("javascript:") || (/(^|:)href$/.test(n) && !v.startsWith("#"))) el.removeAttribute(a.name);
      }
    }
    return tpl.innerHTML;
  }

  function renderMd(raw) {
    const src = String(raw || "").replace(/\r\n?/g, "\n");
    const esc = s => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    function renderInline(txt) {
      const codes = [];
      let s = esc(txt).replace(/`([^`\n]+)`/g, (_, c) => {
        codes.push(`<code>${c}</code>`);
        return `\x00C${codes.length - 1}\x00`;
      });
      s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
      s = s.replace(/\*\*([^*\n]+?)\*\*/g, "<strong>$1</strong>");
      s = s.replace(/__([^_\n]+?)__/g, "<strong>$1</strong>");
      s = s.replace(/(^|[^\w*])\*([^*\n]+?)\*(?!\*)/g, "$1<em>$2</em>");
      s = s.replace(/~~([^~\n]+?)~~/g, "<del>$1</del>");
      s = s.replace(/\x00C(\d+)\x00/g, (_, idx) => codes[+idx]);
      return s;
    }
    function renderSvgBlock(svgStr) {
      return `<div class="qa-svg-box">${sanitizeSvg(svgStr)}<details class="qa-svg-src"><summary>查看 SVG 源码</summary><pre><code class="lang-svg">${esc(svgStr)}</code></pre></details></div>`;
    }
    const lines = src.split("\n");
    const out = [];
    let i = 0;
    while (i < lines.length) {
      const line = lines[i];
      // Fenced code block (auto-renders SVG blocks inline)
      const fm = line.match(/^\s*```([a-zA-Z0-9_+-]*)/);
      if (fm) {
        const lang = fm[1];
        const buf = [];
        i++;
        while (i < lines.length && !/^\s*```\s*$/.test(lines[i])) {
          buf.push(lines[i]);
          i++;
        }
        if (i < lines.length) i++;
        const codeTxt = buf.join("\n");
        const trimmed = codeTxt.trim();
        if ((lang.toLowerCase() === "svg" && trimmed.startsWith("<svg")) || (/^<svg[\s>]/i.test(trimmed) && /<\/svg>\s*$/i.test(trimmed))) {
          out.push(renderSvgBlock(trimmed));
        } else {
          const cls = lang ? ` class="lang-${esc(lang)}"` : "";
          out.push(`<pre><code${cls}>${esc(codeTxt)}</code></pre>`);
        }
        continue;
      }
      // Raw unfenced <svg ...>...</svg> block
      if (/^\s*<svg[\s>]/i.test(line)) {
        const buf = [line];
        i++;
        while (i < lines.length && !/<\/svg>/i.test(buf[buf.length - 1])) {
          buf.push(lines[i]);
          i++;
        }
        out.push(renderSvgBlock(buf.join("\n").trim()));
        continue;
      }
      // Blank line
      if (/^\s*$/.test(line)) { i++; continue; }
      // Horizontal rule
      if (/^\s*(?:---|\*\*\*|___)\s*$/.test(line)) { out.push("<hr/>"); i++; continue; }
      // Heading
      const hm = line.match(/^\s*(#{1,4})\s+(.+)$/);
      if (hm) {
        const lvl = hm[1].length;
        out.push(`<h${lvl}>${renderInline(hm[2].trim())}</h${lvl}>`);
        i++; continue;
      }
      // Blockquote
      if (/^\s*>\s?/.test(line)) {
        const q = [];
        while (i < lines.length && /^\s*>\s?/.test(lines[i])) {
          q.push(lines[i].replace(/^\s*>\s?/, ""));
          i++;
        }
        out.push(`<blockquote>${q.map(renderInline).join("<br/>")}</blockquote>`);
        continue;
      }
      // Markdown table
      if (line.includes("|") && i + 1 < lines.length && /^\s*\|?[\s:-]+\|[\s|:-]*$/.test(lines[i + 1])) {
        const splitRow = r => r.trim().replace(/^\|/, "").replace(/\|$/, "").split("|").map(c => c.trim());
        const headers = splitRow(line);
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].includes("|") && !/^\s*$/.test(lines[i])) {
          rows.push(splitRow(lines[i]));
          i++;
        }
        let th = "<thead><tr>" + headers.map(h => `<th>${renderInline(h)}</th>`).join("") + "</tr></thead>";
        let tb = "<tbody>" + rows.map(r => "<tr>" + headers.map((_, ci) => `<td>${renderInline(r[ci] || "")}</td>`).join("") + "</tr>").join("") + "</tbody>";
        out.push(`<table>${th}${tb}</table>`);
        continue;
      }
      // Unordered list
      if (/^\s*[-*+]\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*[-*+]\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*[-*+]\s+/, ""));
          i++;
        }
        out.push("<ul>" + items.map(it => `<li>${renderInline(it)}</li>`).join("") + "</ul>");
        continue;
      }
      // Ordered list
      if (/^\s*\d+\.\s+/.test(line)) {
        const items = [];
        while (i < lines.length && /^\s*\d+\.\s+/.test(lines[i])) {
          items.push(lines[i].replace(/^\s*\d+\.\s+/, ""));
          i++;
        }
        out.push("<ol>" + items.map(it => `<li>${renderInline(it)}</li>`).join("") + "</ol>");
        continue;
      }
      // Paragraph
      const p = [];
      while (
        i < lines.length
        && !/^\s*$/.test(lines[i])
        && !/^\s*(?:```|#{1,4}\s|>\s?|[-*+]\s+|\d+\.\s+|(?:---|\*\*\*|___)\s*$)/.test(lines[i])
      ) {
        p.push(lines[i]);
        i++;
      }
      out.push(`<p>${p.map(renderInline).join("<br/>")}</p>`);
    }
    return out.join("");
  }

  function gatherCodeContext(rel, ln) {
    const lines = sourceLines(rel) || [], lineNum = parseInt(ln, 10);
    const out = [];
    for (let i = Math.max(1, lineNum - 12); i <= Math.min(lines.length, lineNum + 12); i++) {
      const marker = i === lineNum ? ">>> " : "    ";
      out.push(`${marker}${i}: ${lines[i - 1]}`);
    }
    return out.join("\n");
  }

  async function fetchJson(url, opts, ms) {
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), ms);
    try {
      const r = await fetch(url, { cache: "no-store", ...(opts || {}), signal: ctl.signal });
      let data = null;
      try { data = await r.json(); } catch (_) { /* non-JSON body (proxy / login page) */ }
      return { r, data };
    } finally {
      clearTimeout(timer);
    }
  }

  async function diagnoseServe() {
    try {
      const { r, data } = await fetchJson("api/status", null, 8000);
      if (r.ok && data) return "后台 serve 仍在运行，是本次连接被中途断开（多为端口转发/隧道代理的问题），可直接重试。";
    } catch (_) { /* unreachable */ }
    return "无法访问 codebook serve：可能已停止/重启，或端口转发/隧道登录已失效。请确认 serve 在运行后刷新本页再试。";
  }

  // Copilot calls take minutes; holding one HTTP request open that long gets it dropped by
  // port forwarders / tunnel proxies ("Failed to fetch"). Submit a job, then poll briefly.
  async function runCopilotJob(url, payload, onTick) {
    const t0 = Date.now();
    let start;
    try {
      start = await fetchJson(url, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }, 30000);
    } catch (err) {
      return { ok: false, error: `提交失败（${err.message}）。` + await diagnoseServe() };
    }
    if (!start.data) return { ok: false, error: `请求失败 HTTP ${start.r.status}（返回的不是 JSON）。` + await diagnoseServe() };
    if (!start.r.ok || !start.data.ok || !start.data.job) return start.data;
    let fails = 0;
    for (;;) {
      await new Promise(res => setTimeout(res, 1500));
      onTick(Math.round((Date.now() - t0) / 1000));
      try {
        const { r, data } = await fetchJson("api/job?id=" + encodeURIComponent(start.data.job), null, 15000);
        if (!data) throw new Error("HTTP " + r.status);
        fails = 0;
        if (data.status !== "running") return data;
      } catch (err) {
        if (++fails >= 8) return { ok: false, error: `获取结果失败（${err.message}）。` + await diagnoseServe() };
      }
    }
  }

  // Q&A windows: one per place asked about (a paragraph the Copilot button was let go on, a
  // selection), floating on #cb-pop over the page, so an answer stays in view while the reader
  // follows its links. The title bar drags a window, its edges and corners resize it, – folds it to
  // the bar. The geometry of the last window moved or resized is kept for the next ones
  // (localStorage, every book).
  const QA_GEOM_KEY = "codebook:qa-geom", QA_MIN_W = 300, QA_MIN_H = 200;
  const QA_ICON = {
    min: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M3.5 8h9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
    close: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M4.5 4.5l7 7M11.5 4.5l-7 7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>',
    chat: '<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M2.8 3h10.4c.44 0 .8.36.8.8v6.4c0 .44-.36.8-.8.8H8.6l-3.1 2.6V11H2.8a.8.8 0 0 1-.8-.8V3.8c0-.44.36-.8.8-.8z" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round"/></svg>',
    thread: '<svg viewBox="0 0 16 16" width="12" height="12" aria-hidden="true"><path d="M2.8 2.5h10.4c.44 0 .8.36.8.8v6.9c0 .44-.36.8-.8.8H8.6l-3.1 2.6v-2.6H2.8a.8.8 0 0 1-.8-.8V3.3c0-.44.36-.8.8-.8z" fill="currentColor"/><path d="M5 5.6h6M5 8h4" stroke="#0d1117" stroke-width="1.2" stroke-linecap="round"/></svg>',
    trash: '<svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true"><path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.6 4.5l.6 8.5h5.6l.6-8.5" fill="none" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round"/></svg>',
    send: '<svg viewBox="0 0 16 16" width="15" height="15" aria-hidden="true"><path d="M8 12.5v-9M4 7.5l4-4 4 4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };
  const qaWins = [];  // the open windows, back to front
  function qaFront(win) {
    const i = qaWins.indexOf(win);
    if (i >= 0) qaWins.splice(i, 1);
    qaWins.push(win);
    qaWins.forEach((w, k) => { w.style.zIndex = String(9700 + k); });
  }
  function qaPlace(win) {
    const g = win.qaGeom;
    win.style.left = Math.round(g.x) + "px";
    win.style.top = Math.round(g.y) + "px";
    win.style.width = Math.round(g.w) + "px";
    win.style.height = Math.round(g.h) + "px";
  }
  function qaSave(win) {
    const g = win.qaGeom;
    try {
      localStorage.setItem(QA_GEOM_KEY, JSON.stringify({ x: Math.round(g.x), y: Math.round(g.y), w: Math.round(g.w), h: Math.round(g.h) }));
    } catch (_) { /* no storage */ }
  }
  // part of the title bar stays on screen
  function qaKeep(g) {
    const [vw, vh] = vvSize();
    return { ...g, x: Math.min(Math.max(g.x, 64 - g.w), vw - 64), y: Math.min(Math.max(g.y, 0), vh - 36) };
  }
  // a new window: the kept geometry (else the bottom right, above the Copilot and 返回上一处 buttons),
  // off the windows open there, inside the view
  function qaNewGeom() {
    const [vw, vh] = vvSize();
    let g = null;
    try { g = JSON.parse(localStorage.getItem(QA_GEOM_KEY) || "null"); } catch (_) { /* no storage */ }
    if (!g || !(g.w > 0 && g.h > 0)) {
      const w = Math.min(460, vw - 32), h = Math.min(560, vh - 160);
      g = { x: vw - w - 16, y: vh - h - 128, w, h };
    }
    const dx = g.x + g.w / 2 > vw / 2 ? -24 : 24, dy = g.y + g.h / 2 > vh / 2 ? -24 : 24;
    for (let k = 0; k < 12 && qaWins.some(o => Math.abs(o.qaGeom.x - g.x) < 12 && Math.abs(o.qaGeom.y - g.y) < 12); k++) {
      g = { ...g, x: g.x + dx, y: g.y + dy };
    }
    const w = Math.min(g.w, vw - 16), h = Math.min(g.h, vh - 16);
    return { w, h, x: Math.min(Math.max(8, g.x), vw - w - 8), y: Math.min(Math.max(8, g.y), vh - h - 8) };
  }
  // follow the pointer pressed on el: onMove(dx, dy) in CSS px, onEnd() when it is released
  function qaTrack(e, el, onMove, onEnd) {
    e.preventDefault();
    const id = e.pointerId, x0 = e.clientX, y0 = e.clientY;
    try { el.setPointerCapture(id); } catch (_) { /* not an active pointer */ }
    const move = ev => { if (ev.pointerId === id) onMove(ev.clientX - x0, ev.clientY - y0); };
    const end = ev => {
      if (ev.pointerId !== id) return;
      el.removeEventListener("pointermove", move);
      el.removeEventListener("pointerup", end);
      el.removeEventListener("pointercancel", end);
      onEnd();
    };
    el.addEventListener("pointermove", move);
    el.addEventListener("pointerup", end);
    el.addEventListener("pointercancel", end);
  }
  window.addEventListener("resize", () => qaWins.forEach(w => { w.qaGeom = qaKeep(w.qaGeom); qaPlace(w); }));
  // a page Copilot fetched for an answer, as a short link: a search as its words, else host + path
  function webLink(u) {
    let x;
    try { x = new URL(u); } catch (_) { return ""; }
    if (x.protocol !== "https:" && x.protocol !== "http:") return "";
    const q = x.searchParams.get("q") || x.searchParams.get("wd") || x.searchParams.get("query");
    const host = x.hostname.replace(/^www\./, ""), path = x.pathname.length > 1 ? x.pathname : "";
    let label = q ? `${host} 搜索「${q}」` : host + path;
    if (label.length > 48) label = label.slice(0, 47) + "…";
    return `<a href="${escHtml(x.href)}" target="_blank" rel="noopener noreferrer" title="${escHtml(x.href)}">${escHtml(label)}</a>`;
  }

  // ===== Shared by the Copilot button and the saved conversations =====
  // the blocks of a design doc a question can be about
  const DOC_BLOCK = "p, li, pre, table, blockquote, .callout, .diagram-box, .flow-card, .algo, h1, h2, h3, h4, h5, h6";
  const squash = s => (s || "").replace(/\s+/g, " ").trim();
  // a formula as TeX, without the wrappers of its symbols (symTex)
  function texOf(kx) {
    const a = kx.querySelector("annotation");
    if (!a) return squash(kx.textContent);
    let t = a.textContent;
    for (let i; (i = t.search(/\\html(?:Data|Class)\{/)) >= 0;) {
      const [, j] = braceArg(t, t.indexOf("{", i));
      const [inner, k] = braceArg(t, j);
      t = t.slice(0, i) + inner + t.slice(k);
    }
    return `$${squash(t)}$`;
  }
  // an element's text, formulas as their TeX
  function plainText(el) {
    if (!el.querySelector(".katex")) return squash(el.textContent);
    const c = el.cloneNode(true);
    c.querySelectorAll(".katex").forEach(k => k.replaceWith(texOf(k)));
    return squash(c.textContent);
  }
  // what finds a block of a design doc again: the start of its text (a figure: of its caption)
  function blkKey(blk) {
    const cap = blk.matches(".diagram-box") && blk.querySelector(".diagram-caption");
    return (cap ? squash(cap.textContent) : plainText(blk)).slice(0, 40);
  }
  // a tree node's place as spec roadmap writes it: "rel::line", or "rel"
  const docKey = n => (n.line ? `${n.rel}::${n.line}` : n.rel);

  // the question a quote starts; it gives way to the next quote until the reader edits it
  const qaPrefill = (win, quote) => {
    const ta = win.querySelector(".qa-input");
    if (!quote || ta.disabled || (ta.value && ta.value !== win.qaPre)) return;
    ta.value = win.qaPre = `关于「${quote.slice(0, 80)}」，`;
    ta.dispatchEvent(new Event("input"));
  };

  // A window per place asked about, or per conversation saved into the book (thread). The window of
  // a place already asked about comes to the front with the new context (what the reader points at
  // now) and quote. at: where the conversation hangs in the book once it is saved (see threadHost).
  function openQA(locationLabel, contextText, initialQuote, at, thread) {
    const open = thread ? qaWins.find(w => w.qaThread === thread.id) : qaWins.find(w => w.dataset.loc === locationLabel);
    if (open) {
      open.classList.remove("min");
      qaFront(open);
      if (!thread) open.qaCtx = contextText;
      qaPrefill(open, initialQuote);
      const ta = open.querySelector(".qa-input");
      if (!ta.disabled) ta.focus({ preventScroll: true });
      return open;
    }
    const on = copilotStatus.available, canSave = !!copilotStatus.can_note_edit;
    const win = document.createElement("div");
    win.className = "qa-win";
    win.dataset.loc = locationLabel;
    win.setAttribute("role", "dialog");
    win.setAttribute("aria-label", "Copilot 问答 · " + locationLabel);
    const messages = thread ? thread.messages.map(m => ({ ...m })) : [];
    const warnHtml = on ? "" : `<div class="qa-warn">实时问答不可用：${escHtml(copilotStatus.reason || "未连接 codebook.py serve 后台，或本机 copilot CLI 未安装 / 未登录。")}<br/>启用：<code>python3 codebook.py serve &lt;books目录&gt;</code>，本机 <code>copilot</code> CLI 需已安装并 <code>/login</code>。</div>`;
    win.innerHTML = `<div class="qa-body">
        <div class="qa-head" title="拖动移动 · 双击收起">
          <span class="qa-loc" title="${escHtml(locationLabel)}"><b>Copilot</b>${escHtml(locationLabel)}</span>
          <button class="qa-ic qa-del" type="button" title="从书里删掉这段对话" hidden>${QA_ICON.trash}</button>
          <button class="qa-ic qa-min" type="button" title="收起">${QA_ICON.min}</button>
          <button class="qa-ic qa-close" type="button" title="关闭">${QA_ICON.close}</button>
        </div>${warnHtml}
        <div class="qa-msgs" data-empty="${on ? "就这一处提问；「写入电子书」把这段对话存进书里" : ""}"></div>
        <div class="qa-foot">
          <textarea class="qa-input" rows="2" placeholder="${on ? "问点什么…（Enter 发送，Shift+Enter 换行）" : "未连接 Copilot"}" ${on ? "" : "disabled"}></textarea>
          <div class="qa-actions">
            <button class="qa-edit-btn" type="button">写入电子书</button>
            <button class="qa-send" type="button" title="发送（Enter）" aria-label="发送" ${on ? "" : "disabled"}>${QA_ICON.send}</button>
          </div>
        </div>
      </div>${["n", "e", "s", "w", "ne", "se", "sw", "nw"].map(d => `<i class="qa-rz qa-rz-${d}" data-rz="${d}"></i>`).join("")}`;
    win.qaGeom = qaNewGeom();
    win.qaCtx = contextText;
    win.qaAt = at || null;
    win.qaThread = thread ? thread.id : "";
    qaPlace(win);
    vvLayer.appendChild(win);
    qaFront(win);
    const head = win.querySelector(".qa-head");
    const msgsEl = win.querySelector(".qa-msgs");
    const ta = win.querySelector(".qa-input");
    const sendBtn = win.querySelector(".qa-send");
    const editBtn = win.querySelector(".qa-edit-btn");
    const delBtn = win.querySelector(".qa-del");
    const fold = () => win.classList.toggle("min");
    win.querySelector(".qa-min").onclick = fold;
    win.querySelector(".qa-close").onclick = () => {
      qaWins.splice(qaWins.indexOf(win), 1);
      win.remove();
    };
    win.addEventListener("pointerdown", () => qaFront(win), true);
    head.addEventListener("dblclick", e => { if (!e.target.closest("button")) fold(); });
    head.addEventListener("pointerdown", e => {
      if (e.button !== 0 || e.target.closest("button")) return;
      const g0 = win.qaGeom;
      qaTrack(e, head, (dx, dy) => {
        win.qaGeom = qaKeep({ ...g0, x: g0.x + dx, y: g0.y + dy });
        qaPlace(win);
      }, () => qaSave(win));
    });
    win.querySelectorAll(".qa-rz").forEach(zone => zone.addEventListener("pointerdown", e => {
      if (e.button !== 0) return;
      const d = zone.dataset.rz, g0 = win.qaGeom;
      const mw = Math.min(QA_MIN_W, g0.w), mh = Math.min(QA_MIN_H, g0.h);
      qaTrack(e, zone, (dx, dy) => {
        const [vw, vh] = vvSize(), g = { ...g0 };
        if (d.includes("e")) g.w = Math.max(mw, Math.min(g0.w + dx, Math.max(g0.w, vw - g0.x)));
        if (d.includes("s")) g.h = Math.max(mh, Math.min(g0.h + dy, Math.max(g0.h, vh - g0.y)));
        if (d.includes("w")) { g.x = Math.min(Math.max(Math.min(0, g0.x), g0.x + dx), g0.x + g0.w - mw); g.w = g0.x + g0.w - g.x; }
        if (d.includes("n")) { g.y = Math.min(Math.max(Math.min(0, g0.y), g0.y + dy), g0.y + g0.h - mh); g.h = g0.y + g0.h - g.y; }
        win.qaGeom = g;
        qaPlace(win);
      }, () => qaSave(win));
    }));
    // the box grows with what is typed, up to its max-height
    function fitInput() {
      ta.style.height = "auto";
      ta.style.height = Math.min(ta.scrollHeight, 160) + "px";
    }
    ta.addEventListener("input", fitInput);
    qaPrefill(win, initialQuote);

    // 写入电子书 and the delete button follow whether the conversation is in the book
    function syncSave(busy) {
      const saved = !!win.qaThread;
      editBtn.textContent = saved ? "已写入电子书" : "写入电子书";
      editBtn.classList.toggle("saved", saved);
      editBtn.disabled = !!busy || saved || !canSave || !on;
      editBtn.title = !canSave ? "该书目录下需有 spec.json 才能写入"
        : saved ? "这段对话在书里了：提问处有对话图标，目录的「对话」里也有；接着问的会一起存进去"
          : "把这段对话存进书里：提问处出现对话图标，目录的「对话」里也能找到";
      delBtn.hidden = !saved || !canSave || !on;
    }
    function setBusy(busy) {
      sendBtn.disabled = busy;
      ta.disabled = busy;
      syncSave(busy);
    }
    function addMsg(cls, text) {
      const d = document.createElement("div");
      d.className = cls;
      d.textContent = text;
      msgsEl.appendChild(d);
      return d;
    }
    // an answer: Markdown, its symbols linked, the pages Copilot read under it
    function showAnswer(div, text, urls) {
      div.className = "qa-msg qa-msg-bot";
      div.innerHTML = compileNoteRefsJS(renderMd(text));
      linkifySymbols(div, fileFromLocation(locationLabel));
      const pages = (urls || []).map(webLink).filter(Boolean);
      if (pages.length) {
        const web = document.createElement("div");
        web.className = "qa-web";
        web.innerHTML = "查阅的网页：" + pages.join("");
        div.appendChild(web);
      }
    }
    for (const m of messages) {
      if (m.role === "user") addMsg("qa-msg qa-msg-user", m.text);
      else showAnswer(addMsg("", ""), m.text, m.urls);
    }
    msgsEl.scrollTop = msgsEl.scrollHeight;
    syncSave(false);

    async function postThread(body) {
      const { r, data } = await fetchJson("api/thread", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body)
      }, 30000);
      if (!data || !data.ok) throw new Error((data && data.error) || `HTTP ${r.status}`);
      return data;
    }
    // into the book (a new conversation gets its id); once there, again after each answer
    async function save(quiet) {
      if (!messages.some(m => m.role === "assistant")) {
        if (!quiet) addMsg("qa-msg qa-msg-err", "先问一轮，再把对话写进书里。");
        return;
      }
      const first = messages.find(m => m.role === "user");
      const t = {
        id: win.qaThread, loc: locationLabel, at: win.qaAt, ctx: win.qaCtx, messages,
        title: squash(first ? first.text : locationLabel).slice(0, 80),
      };
      syncSave(true);
      try {
        const data = await postThread({ action: "save", thread: t });
        win.qaThread = data.thread.id;
        upsertThread(data.thread);
      } catch (err) {
        if (quiet) showToast("这段对话没能存进书里：" + err.message, true);
        else addMsg("qa-msg qa-msg-err", "写入失败：" + err.message);
      } finally {
        syncSave(false);
        msgsEl.scrollTop = msgsEl.scrollHeight;
      }
    }
    delBtn.onclick = async () => {
      if (!win.qaThread || !confirm("从书里删掉这段对话？窗口里的内容还在，可以再写入。")) return;
      try {
        await postThread({ action: "delete", id: win.qaThread });
        removeThread(win.qaThread);
        win.qaThread = "";
      } catch (err) {
        showToast("删除失败：" + err.message, true);
      }
      syncSave(false);
    };

    async function doSend() {
      const q = ta.value.trim();
      if (!q || sendBtn.disabled) return;
      messages.push({ role: "user", text: q });
      addMsg("qa-msg qa-msg-user", q);
      ta.value = "";
      fitInput();
      const bDiv = addMsg("qa-msg qa-msg-bot qa-wait", "思考中…");
      msgsEl.scrollTop = msgsEl.scrollHeight;
      setBusy(true);
      let answered = false;
      try {
        const asked = messages.map(m => ({ role: m.role, text: m.text }));
        const data = await runCopilotJob("api/ask", { location: locationLabel, context: win.qaCtx, messages: asked }, s => {
          bDiv.textContent = `思考中… ${s}s`;
        });
        if (!data.ok) {
          bDiv.className = "qa-msg qa-msg-err";
          bDiv.textContent = data.error || "请求失败";
          messages.pop();
        } else {
          messages.push({ role: "assistant", text: data.reply, urls: data.urls || [] });
          showAnswer(bDiv, data.reply, data.urls);
          answered = true;
        }
      } catch (err) {
        bDiv.className = "qa-msg qa-msg-err";
        bDiv.textContent = "回答渲染失败：" + err.message;
        messages.pop();
      } finally {
        setBusy(false);
        msgsEl.scrollTop = msgsEl.scrollHeight;
        ta.focus({ preventScroll: true });
      }
      if (answered && win.qaThread) save(true);
    }

    sendBtn.onclick = doSend;
    editBtn.onclick = () => save(false);
    ta.addEventListener("keydown", e => {
      if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); doSend(); }
    });
    if (on) ta.focus({ preventScroll: true });
    return win;
  }

  // ===== Conversations saved into the book (写入电子书 -> serve api/thread -> spec qa_threads) =====
  // Each hangs where it was asked (at): a code line {rel, line} (its icon in the line's gutter), a
  // design doc {rel, doc, para?} (the icon at the end of that block, else in the doc's title bar), a
  // block note {rel, bn: "a-b"} (its title bar) or the module summary {rel, mod}. The 对话 tab
  // lists them in book order; a click there goes to the place and opens the conversation.
  const thrById = id => QA_THREADS.find(t => t.id === id);
  // the tree node whose design card stands at a place "rel::line"
  function docNodeOf(key) {
    for (const [id, n] of Object.entries(TREE.nodes)) if (n.card && docKey(n) === key) return id;
    return null;
  }
  // where a conversation's icon goes in the built view of its file: [element, "pad" | "end" | "float"]
  function threadHost(sec, t) {
    const at = t.at || {};
    const nid = at.doc && docNodeOf(at.doc);
    const card = nid && sec.querySelector(`.doc-row[data-node="${CSS.escape(nid)}"] .doc-card`);
    if (card) {
      const body = card.querySelector(".doc-body");
      const blk = at.para && body && Array.from(body.querySelectorAll(DOC_BLOCK)).find(b => blkKey(b) === at.para);
      if (!blk) return [card.querySelector(".doc-head"), "end"];
      if (blk.matches("table")) return [blk.querySelector("th, td") || blk, "end"];
      const cap = blk.matches(".diagram-box") && blk.querySelector(".diagram-caption");
      if (cap) return [cap, "end"];
      return [blk, blk.matches("pre, .algo, .flow-card, .diagram-box") ? "float" : "end"];
    }
    if (at.bn) {
      const [a, b] = at.bn.split("-");
      const bnHead = sec.querySelector(`.bn-row[data-from="${+a}"][data-to="${+b}"] .bn-head`);
      if (bnHead) return [bnHead, "end"];
    }
    const mod = at.mod && sec.querySelector(".mod-card");
    if (mod) return [mod, "end"];
    const line = at.line && document.getElementById(`L-${fileSlug(at.rel)}-${at.line}`);
    const pad = line && line.querySelector(":scope > .ask-pad");
    return pad ? [pad, "pad"] : null;
  }
  // the icons of the saved conversations in a built file view (again after a save or delete)
  function placeThreadIcons(sec, rel) {
    sec.querySelectorAll(".qa-th").forEach(el => el.remove());
    const hosts = new Map();
    for (const t of QA_THREADS) {
      if (!t.at || t.at.rel !== rel) continue;
      const h = threadHost(sec, t);
      if (!h || !h[0]) continue;
      if (!hosts.has(h[0])) hosts.set(h[0], { how: h[1], ts: [] });
      hosts.get(h[0]).ts.push(t);
    }
    for (const [host, { how, ts }] of hosts) {
      const b = document.createElement("button");
      b.type = "button";
      b.className = `qa-th qa-th-${how}`;
      b.dataset.th = ts.map(t => t.id).join(" ");
      b.title = ts.map(t => `Copilot 对话：${t.title}`).join("\n") + "\n点击打开";
      b.innerHTML = QA_ICON.thread;
      if (how === "float") host.prepend(b);
      else host.appendChild(b);
    }
  }
  function refreshThreads(rel) {
    if (views[rel]) placeThreadIcons(views[rel], rel);
    renderThreadList();
  }
  function upsertThread(t) {
    const i = QA_THREADS.findIndex(x => x.id === t.id);
    if (i >= 0) QA_THREADS[i] = t;
    else QA_THREADS.push(t);
    refreshThreads(t.at.rel);
  }
  function removeThread(id) {
    const i = QA_THREADS.findIndex(x => x.id === id);
    if (i >= 0) refreshThreads(QA_THREADS.splice(i, 1)[0].at.rel);
  }
  function openThread(id) {
    const t = thrById(id);
    return t ? openQA(t.loc, t.ctx, "", t.at, t) : null;
  }
  // [file index, line] of a conversation, for the list in book order
  function threadOrder(t) {
    const at = t.at || {}, fi = FILES.findIndex(f => f.rel === at.rel);
    const nid = at.doc && docNodeOf(at.doc);
    const ln = at.line || (nid && (TREE.nodes[nid].start || TREE.nodes[nid].line)) || (at.bn ? +at.bn.split("-")[0] : 0);
    return [fi < 0 ? FILES.length : fi, ln || 0];
  }
  function threadWhere(t) {
    const at = t.at || {}, file = (at.rel || "").split("/").pop();
    const nid = at.doc && docNodeOf(at.doc);
    if (nid) return shortTitle(TREE.nodes[nid].title);
    if (at.bn) return `${file}:L${at.bn.replace("-", "–")}`;
    if (at.mod) return `${file} · 模块说明`;
    return at.line ? `${file}:L${at.line}` : file;
  }
  // the 对话 tab: one row per conversation, its first question and where it was asked
  function renderThreadList() {
    if (!tabQa || !tocQa) return;
    const ts = QA_THREADS.slice().sort((a, b) => {
      const x = threadOrder(a), y = threadOrder(b);
      return x[0] - y[0] || x[1] - y[1];
    });
    tabQa.hidden = !ts.length;
    tabQa.textContent = `💬 ${ts.length} 个对话`;
    tocQa.innerHTML = `<ul class="rm-list">${ts.map(t => `<li class="rm-node"><a class="rm-row" data-th="${escHtml(t.id)}" title="${escHtml(t.title)}">`
      + `<span class="rm-caret"></span><span class="rm-link"><span class="rm-name">${escHtml(t.title)}</span>`
      + `<span class="rm-desc">${escHtml(threadWhere(t))}</span></span></a></li>`).join("")}</ul>`;
    if (!ts.length && tabQa.classList.contains("active")) showTab(tabCh);
  }
  // go where a conversation was asked (its folds and folded doc open) and open it
  async function goThread(id, fromEl) {
    const t = thrById(id);
    if (!t || !t.at) return;
    const built = await viewFor(t.at.rel);
    const same = t.at.rel === curRel;
    if (built) pushHistory(fromEl);
    const sec = built && switchTo(t.at.rel, true);
    const h = sec && threadHost(sec, t);
    if (h && h[0]) {
      const card = h[0].closest(".doc-card");
      if (card) card.classList.remove("collapsed");
      revealLine(h[0]);
      const el = h[1] === "pad" ? h[0].closest(".code-line") : h[0].closest(`${DOC_BLOCK}, .doc-head, .bn-head, .mod-card`) || h[0];
      scrollToRow(el, same);
      if (el.classList.contains("code-line")) flashLine(el);
      else {
        el.classList.add("qa-th-hit");
        setTimeout(() => el.classList.remove("qa-th-hit"), 1800);
      }
    }
    openThread(id);
  }
  document.addEventListener("click", e => {
    const icon = e.target.closest && e.target.closest(".qa-th[data-th]");
    if (icon) {
      e.preventDefault();
      e.stopPropagation();
      icon.dataset.th.split(" ").forEach(id => openThread(id));
      return;
    }
    const item = e.target.closest && e.target.closest("#toc-qa a[data-th]");
    if (item) {
      e.preventDefault();
      goThread(item.dataset.th, item);
    }
  });
  renderThreadList();

  // Floating "💬 问 Copilot" pill on text selection
  const selBtn = document.getElementById("sel-ask-btn");
  let selAnchor = null, selQuote = "", selLoc = "", selCtx = "", selAt = null;
  document.addEventListener("mouseup", () => {
    const sel = window.getSelection();
    const txt = sel ? sel.toString().trim() : "";
    if (!txt || txt.length < 2) { selBtn.style.display = "none"; return; }
    const node = sel.anchorNode && (sel.anchorNode.nodeType === 1 ? sel.anchorNode : sel.anchorNode.parentElement);
    if (!node || node.closest(".qa-win, aside.sidebar")) { selBtn.style.display = "none"; return; }
    const codeLine = node.closest(".code-line");
    const docCard = node.closest(".doc-card, .bn-card");
    if (codeLine) {
      const view = codeLine.closest(".file-view");
      if (!view) return;
      const rel = view.dataset.rel, ln = lineOfRow(codeLine);
      selAnchor = codeLine; selLoc = `${rel}:L${ln}`; selCtx = gatherCodeContext(rel, ln); selQuote = txt;
      selAt = { rel, line: ln };
    } else if (docCard) {
      const row = docCard.closest(".doc-row, .bn-row");
      const view = docCard.closest(".file-view");
      const head = docCard.querySelector(".doc-title, .bn-title");
      const p = node.closest("p, li, table, .callout") || docCard;
      selAnchor = row;
      selLoc = `${head ? head.textContent.trim() : "设计说明"}${view ? " · " + view.dataset.rel : ""}`;
      selCtx = `选中内容：${txt}\n段落上下文：${(p.textContent || "").slice(0, 1600)}`;
      selQuote = txt;
      const rel = view ? view.dataset.rel : "", n = row && TREE.nodes[row.dataset.node];
      const blk = node.closest(DOC_BLOCK);
      selAt = row && row.classList.contains("bn-row") ? { rel, bn: `${row.dataset.from}-${row.dataset.to}`, line: +row.dataset.from }
        : n ? { rel, doc: docKey(n), ...(blk && docCard.contains(blk) ? { para: blkKey(blk) } : {}) } : { rel };
    } else {
      selBtn.style.display = "none"; return;
    }
    const rect = sel.getRangeAt(0).getBoundingClientRect();
    selBtn.style.left = Math.min(window.innerWidth - 130, Math.max(12, rect.right + 6)) + "px";
    selBtn.style.top = Math.max(10, rect.top - 34) + "px";
    selBtn.style.display = "block";
  });
  selBtn.addEventListener("mousedown", e => {
    e.preventDefault();
    selBtn.style.display = "none";
    if (selAnchor) openQA(selLoc, selCtx, selQuote, selAt);
  });

  // ===== The Copilot button, above 返回上一处 (serve with copilot: body.cb-copilot). Dragged over the
  // page it frames the paragraph under the pointer -- a run of code lines between blank lines; a
  // paragraph, list item, table or figure of a design doc (its title bar: the whole doc); a block
  // note, a note under a line, the module summary -- and marks what is right under the pointer: a
  // word of the text, a name of the code, a formula, a label of a figure. Let go, a Q&A window asks
  // about that paragraph: the context names the word with its sentence (code: line and column) and
  // the paragraph, and the question starts with 关于「word」. Over a gap of the same paragraph or
  // doc the last target stays; elsewhere there is none and letting go asks nothing.
  (function initCopilotFab() {
    const back = document.getElementById("jump-back-btn");
    if (!back) return;
    const fab = document.createElement("button");
    fab.id = "qa-fab";
    fab.type = "button";
    fab.title = "按住拖到一段代码或说明上：框出这一段、标出指着的词，松开就问它";
    fab.innerHTML = QA_ICON.chat + "<span>Copilot</span>";
    const hint = document.createElement("div");
    hint.id = "qa-fab-hint";
    hint.textContent = "按住它拖到一段代码或说明上，指着要问的词松开";
    back.after(fab, hint);
    const frame = document.createElement("div"), marks = document.createElement("div"), ghost = document.createElement("div");
    frame.id = "qa-pick";
    frame.innerHTML = '<span class="qa-pick-tag"></span>';
    marks.id = "qa-pick-word";
    ghost.id = "qa-ghost";
    ghost.innerHTML = QA_ICON.chat;
    vvLayer.append(frame, marks, ghost);
    const tagEl = frame.firstChild;

    const SENT_SCOPE = "td, th, li, p, h1, h2, h3, h4, h5, h6, .diagram-caption, .al-ln, dd, dt, blockquote, pre";
    const seg = g => (window.Intl && Intl.Segmenter ? new Intl.Segmenter("zh", { granularity: g }) : null);
    const segWord = seg("word"), segSent = seg("sentence");
    const cut = (s, n) => (s.length > n ? s.slice(0, n) + "…" : s);
    // lines a..b of a file and 6 around them, the asked ones marked >>>
    function codeRange(rel, a, b) {
      const lines = sourceLines(rel) || [], out = [];
      for (let i = Math.max(1, a - 6); i <= Math.min(lines.length, b + 6); i++) out.push(`${i >= a && i <= b ? ">>> " : "    "}${i}: ${lines[i - 1]}`);
      return out.join("\n");
    }
    // the length of the text of scope before (node, k)
    function textBefore(scope, node, k) {
      const r = document.createRange();
      r.setStart(scope, 0);
      r.setEnd(node, k);
      return r.toString().length;
    }
    // [start, end) of the word (code: the name) around index k of a text, or null
    function wordAt(text, k, code) {
      if (!code && segWord) {
        for (const s of segWord.segment(text)) {
          if (k < s.index + s.segment.length) return s.isWordLike ? [s.index, s.index + s.segment.length] : null;
        }
        return null;
      }
      const re = /[A-Za-z0-9_]/;
      if (!re.test(text[k] || "")) return null;
      let a = k, b = k + 1;
      while (a > 0 && re.test(text[a - 1])) a--;
      while (b < text.length && re.test(text[b])) b++;
      return [a, b];
    }
    // what is right under (x, y) in el: a formula, a label of a figure or a word of a text node ->
    // { text, rects (client), node + k (a word: its text node and start) or at (the element) }
    function wordUnder(el, x, y, code) {
      const kx = el.closest(".katex");
      if (kx) return { text: texOf(kx), rects: [kx.getBoundingClientRect()], at: kx };
      if (el.closest("svg")) {
        const t = el.closest("text");
        return t && squash(t.textContent) ? { text: squash(t.textContent), rects: [t.getBoundingClientRect()], at: t } : null;
      }
      let node = null, off = 0;
      if (document.caretPositionFromPoint) {
        const p = document.caretPositionFromPoint(x, y);
        if (p) [node, off] = [p.offsetNode, p.offset];
      } else if (document.caretRangeFromPoint) {
        const r = document.caretRangeFromPoint(x, y);
        if (r) [node, off] = [r.startContainer, r.startOffset];
      }
      if (!node || node.nodeType !== 3 || !el.contains(node)) return null;
      // the caret is between characters: the one whose box holds the pointer
      const r = document.createRange();
      for (const k of [off, off - 1]) {
        if (k < 0 || k >= node.length) continue;
        r.setStart(node, k);
        r.setEnd(node, k + 1);
        const b = r.getBoundingClientRect();
        if (x < b.left - 1 || x > b.right + 1 || y < b.top - 1 || y > b.bottom + 1) continue;
        const w = wordAt(node.data, k, code);
        if (!w) return null;
        r.setStart(node, w[0]);
        r.setEnd(node, w[1]);
        return { text: node.data.slice(w[0], w[1]), rects: Array.from(r.getClientRects()), node, k: w[0] };
      }
      return null;
    }
    // the sentence of the word inside within (a table cell, list item, paragraph... of it)
    function sentenceOf(w, within) {
      if (!w) return "";
      const from = w.node ? w.node.parentElement : w.at;
      let scope = from && from.closest(SENT_SCOPE);
      if (!scope || !within.contains(scope)) scope = within;
      if (!w.node || scope.querySelector(".katex")) return plainText(scope);
      const at = textBefore(scope, w.node, w.k);
      if (segSent) {
        for (const s of segSent.segment(scope.textContent)) if (at < s.index + s.segment.length) return squash(s.segment);
      }
      return squash(scope.textContent);
    }
    const pointed = (w, sent) => (w ? `所指：「${w.text}」` + (sent && sent !== w.text ? `\n所在句子：${cut(sent, 400)}` : "") + "\n" : "");

    // code: the lines around the pointed one up to blank lines (60 at most)
    function pickCode(line, el, x, y, rel) {
      const blank = l => !squash((l.querySelector(".lc") || l).textContent);
      if (blank(line)) return null;
      const next = (l, up) => {
        for (let s = up ? l.previousElementSibling : l.nextElementSibling; s; s = up ? s.previousElementSibling : s.nextElementSibling) {
          if (s.classList.contains("nb-annot")) continue;
          return s.classList.contains("code-line") && !blank(s) ? s : null;
        }
        return null;
      };
      let first = line, last = line;
      for (let n = 1, up = true, down = true; n < 60 && (up || down);) {
        const p = up && next(first, true);
        if (p) { first = p; n++; } else up = false;
        const q = down && n < 60 && next(last, false);
        if (q) { last = q; n++; } else down = false;
      }
      const ln = lineOfRow(line), a = lineOfRow(first), b = lineOfRow(last), lc = line.querySelector(".lc");
      const w = lc && lc.contains(el) ? wordUnder(el, x, y, true) : null;
      const col = w && w.node ? textBefore(lc, w.node, w.k) + 1 : 0;
      const src = ((sourceLines(rel) || [])[ln - 1] || "").trim();
      return {
        els: [first, last], clip: line.closest(".src-body"),
        keep: e => { const l = e.closest(".code-line"); return !!l && l.parentElement === first.parentElement && blank(l); },
        loc: a === b ? `${rel}:L${a}` : `${rel}:L${a}-L${b}`,
        at: { rel, line: ln },
        tag: `L${ln}` + (w ? ` · ${cut(w.text, 40)}` : ""),
        word: w, quote: w ? w.text : "",
        ctx: (w ? `所指：${rel} 第 ${ln} 行第 ${col} 列的「${w.text}」` : `所指：${rel} 第 ${ln} 行`)
          + `\n该行：${src}\n所在代码段（>>> 标出段内各行）：\n${codeRange(rel, a, b)}`,
      };
    }
    // a design doc: the block under the pointer; its title bar or anything else outside the body: all of it
    function pickDoc(card, el, x, y, rel) {
      const row = card.closest(".doc-row"), n = row && TREE.nodes[row.dataset.node];
      const title = n ? n.title : squash((card.querySelector(".doc-title") || card).textContent);
      const where = n && n.rel ? `${n.rel}${n.line ? ":L" + n.line : ""}` : rel;
      const body = card.querySelector(".doc-body");
      const all = cut(plainText(body || card), 1600);
      const keep = e => card.contains(e);
      const at = n ? { rel, doc: docKey(n) } : { rel };
      const blk = body && body.contains(el) ? el.closest(DOC_BLOCK) : null;
      if (!blk || !body.contains(blk)) {
        if (body && body.contains(el)) return null;  // between two blocks
        return { els: [card], keep, at, loc: `${title} · ${where}`, tag: "整段设计说明", word: null, quote: "", ctx: `设计说明「${title}」（${where}）：${all}` };
      }
      const cap = blk.classList.contains("diagram-box") && blk.querySelector(".diagram-caption");
      const para = blk.classList.contains("diagram-box")
        ? `${cap ? squash(cap.textContent) : "图"}（图中文字：${Array.from(blk.querySelectorAll("svg text")).map(t => squash(t.textContent)).filter(Boolean).join(" · ")}）`
        : plainText(blk);
      const snip = cut(cap ? squash(cap.textContent) : para, 16);
      const w = wordUnder(el, x, y, false);
      return {
        els: [blk], keep, loc: `${title} · ${where} · 「${snip}」`,
        at: n ? { ...at, para: blkKey(blk) } : at,
        tag: w ? `「${cut(w.text, 30)}」` : `「${snip}」`,
        word: w, quote: w ? w.text : "",
        ctx: pointed(w, sentenceOf(w, blk)) + `所在段落：${cut(para, 1600)}\n所在设计说明「${title}」（${where}）：${all}`,
      };
    }
    // a block note, a note under a line or the module summary: all of it
    function pickNote(box, el, x, y, rel) {
      let loc, head, code = "", at = { rel };
      if (box.classList.contains("bn-card")) {
        const row = box.closest(".bn-row"), a = +row.dataset.from, b = +row.dataset.to;
        const title = squash((box.querySelector(".bn-title") || box).textContent);
        loc = `${title} · ${rel}:L${a}-L${b}`;
        head = `段落注释「${title}」`;
        code = codeRange(rel, a, b);
        at = { rel, bn: `${a}-${b}`, line: a };
      } else if (box.classList.contains("nb-annot")) {
        const note = SHORT_NOTES[box.dataset.noteBox] || [];
        const ln = +((note[2] || "").split("::")[1] || 0), title = note[0] || "精注";
        loc = `${title} · ${rel}${ln ? ":L" + ln : ""}`;
        head = `行间精注「${title}」`;
        code = ln ? codeRange(rel, ln, ln) : "";
        if (ln) at = { rel, line: ln };
      } else {
        loc = `模块说明 · ${rel}`;
        head = "模块说明";
        at = { rel, mod: true };
      }
      const w = wordUnder(el, x, y, false);
      return {
        els: [box], keep: e => box.contains(e), loc, at,
        tag: w ? `「${cut(w.text, 30)}」` : head,
        word: w, quote: w ? w.text : "",
        ctx: pointed(w, sentenceOf(w, box)) + `${head}：${cut(plainText(box.querySelector(".bn-body") || box), 1600)}`
          + (code ? `\n它讲的代码（>>> 标出的行）：\n${code}` : ""),
      };
    }
    function pick(el, x, y) {
      const view = el.closest(".file-view");
      if (!view || el.closest(".qa-win")) return null;
      const rel = view.dataset.rel;
      const card = el.closest(".doc-card");
      if (card) return pickDoc(card, el, x, y, rel);
      const note = el.closest(".bn-card, .nb-annot, .mod-card");
      if (note) return pickNote(note, el, x, y, rel);
      const line = el.closest(".code-line");
      return line ? pickCode(line, el, x, y, rel) : null;
    }

    // the frame around the paragraph (code: cut to the code box), the marks on the word
    function draw(t) {
      marks.textContent = "";
      if (!t) {
        frame.style.display = marks.style.display = "none";
        return;
      }
      const rs = t.els.map(vvRect);
      let left = Math.min(...rs.map(r => r.left)), right = Math.max(...rs.map(r => r.right));
      const top = Math.min(...rs.map(r => r.top)), bottom = Math.max(...rs.map(r => r.bottom));
      if (t.clip) {
        const c = vvRect(t.clip);
        left = Math.max(left, c.left);
        right = Math.min(right, c.right);
      }
      frame.style.cssText = `display:block;left:${left - 4}px;top:${top - 3}px;width:${right - left + 8}px;height:${bottom - top + 6}px`;
      tagEl.textContent = t.tag;
      for (const r of t.word ? t.word.rects : []) {
        const [x0, y0] = vvPoint(r.left, r.top), m = document.createElement("i");
        m.style.cssText = `left:${x0 - 1}px;top:${y0}px;width:${r.width + 2}px;height:${r.height}px`;
        marks.appendChild(m);
      }
      marks.style.display = t.word ? "block" : "none";
    }
    let drag = null;  // { id, x0, y0, x, y, on: moved past the threshold, cur: the target, raf }
    function update() {
      drag.raf = 0;
      const el = document.elementFromPoint(drag.x, drag.y);
      let t = el ? pick(el, drag.x, drag.y) : null;
      if (!t && el && drag.cur && drag.cur.keep(el)) t = drag.cur;
      drag.cur = t;
      draw(t);
    }
    let hintTimer = 0;
    function finish(cancel) {
      const d = drag;
      drag = null;
      if (d.raf) cancelAnimationFrame(d.raf);
      draw(null);
      ghost.style.display = "none";
      document.documentElement.classList.remove("qa-dragging");
      if (!d.on) {
        // a click: how to use it
        if (cancel) return;
        hint.classList.add("on");
        clearTimeout(hintTimer);
        hintTimer = setTimeout(() => hint.classList.remove("on"), 2600);
      } else if (!cancel && d.cur) {
        openQA(d.cur.loc, d.cur.ctx, d.cur.quote, d.cur.at);
      }
    }
    fab.addEventListener("pointerdown", e => {
      if (e.button !== 0 || drag) return;
      e.preventDefault();
      try { fab.setPointerCapture(e.pointerId); } catch (_) { /* not an active pointer */ }
      drag = { id: e.pointerId, x0: e.clientX, y0: e.clientY, x: e.clientX, y: e.clientY, on: false, cur: null, raf: 0 };
    });
    fab.addEventListener("pointermove", e => {
      if (!drag || e.pointerId !== drag.id) return;
      drag.x = e.clientX;
      drag.y = e.clientY;
      if (!drag.on) {
        if (Math.hypot(drag.x - drag.x0, drag.y - drag.y0) < 6) return;
        drag.on = true;
        document.documentElement.classList.add("qa-dragging");
        hint.classList.remove("on");
        tip.style.display = "none";
        selBtn.style.display = "none";
      }
      const [gx, gy] = vvPoint(drag.x, drag.y);
      ghost.style.cssText = `display:flex;left:${gx + 18}px;top:${gy + 18}px`;
      if (!drag.raf) drag.raf = requestAnimationFrame(update);
    });
    fab.addEventListener("pointerup", e => { if (drag && e.pointerId === drag.id) finish(false); });
    fab.addEventListener("pointercancel", e => { if (drag && e.pointerId === drag.id) finish(true); });
    fab.addEventListener("lostpointercapture", e => { if (drag && e.pointerId === drag.id) finish(true); });
    document.addEventListener("keydown", e => { if (e.key === "Escape" && drag) finish(true); });
    // the wheel scrolls the page under the pointer: pick again
    document.addEventListener("scroll", () => {
      if (drag && drag.on && !drag.raf) drag.raf = requestAnimationFrame(update);
    }, { capture: true, passive: true });
  })();

  // ===== Where the reader is: the tree node at the top of the file (sidebar + bar), saved per book =====
  const barEl = document.getElementById("cb-bar");
  const bookKey = "codebook:state:" + ((location.pathname || "").replace(/\/+$/, "") || document.title);
  let restoring = true;  // until startBook placed the first file
  // located nodes per file (no references), sorted by start then depth: the innermost one around a
  // line is the last that starts at or before it and ends after it
  const SPY = {};
  (function () {
    const depth = id => { let d = 0; for (let p = TREE.nodes[id].parent; p; p = TREE.nodes[p].parent) d++; return d; };
    for (const [id, n] of Object.entries(TREE.nodes)) {
      if (!n.rel || n.ref) continue;
      (SPY[n.rel] = SPY[n.rel] || []).push({ id, start: n.start, end: n.end, depth: depth(id) });
    }
    for (const list of Object.values(SPY)) list.sort((a, b) => a.start - b.start || a.depth - b.depth);
  })();
  function nodeAt(rel, ln) {
    let best = null;
    for (const s of SPY[rel] || []) {
      if (s.start > ln) break;
      if (s.end >= ln) best = s.id;
    }
    return best;
  }
  // the row (code line, doc card, note row) at the top of the shown file, under the bar
  function rowAtTop() {
    const sec = views[curRel];
    if (!sec) return null;
    const r = sec.getBoundingClientRect();
    const top = barEl.getBoundingClientRect().bottom;
    for (const dy of [6, 26, 60]) {
      for (const dx of [140, 60, 320]) {
        const el = document.elementFromPoint(Math.min(r.left + dx, r.right - 4), top + dy);
        const row = el && el.closest && el.closest(".code-line, .doc-row, .bn-row, .mod-row");
        if (row && sec.contains(row)) return row;
      }
    }
    return null;
  }
  function lineOfRow(row) {
    if (row.classList.contains("code-line")) return parseInt(row.id.slice(row.id.lastIndexOf("-") + 1), 10);
    if (row.classList.contains("bn-row")) return parseInt(row.dataset.from, 10);
    if (row.classList.contains("doc-row")) return (TREE.nodes[row.dataset.node] || {}).start || 1;
    return 1;
  }
  let curNode = null;
  function setCurrentNode(nid) {
    if (nid === curNode) return;
    curNode = nid;
    document.querySelectorAll(".rm-node.current").forEach(li => li.classList.remove("current"));
    const crumbs = [];
    for (let p = nid; p; p = TREE.nodes[p] && TREE.nodes[p].parent) crumbs.unshift(p);
    document.getElementById("bar-crumbs").innerHTML = crumbs.map(id =>
      `<a class="bar-crumb" data-goto-node="${escHtml(id)}">${escHtml(shortTitle(TREE.nodes[id].title))}</a>`
    ).join('<span class="bar-sep">›</span>');
    const li = nid && document.querySelector(`#toc-ch .rm-node[data-node="${CSS.escape(nid)}"]`);
    if (!li) return;
    li.classList.add("current");
    for (let p = li.parentElement.closest(".rm-node"); p; p = p.parentElement.closest(".rm-node")) p.classList.add("open");
    const nav = document.getElementById("toc-ch"), row = li.querySelector(".rm-row");
    if (nav && row && !nav.classList.contains("hidden")) {
      const nr = nav.getBoundingClientRect(), rr = row.getBoundingClientRect();
      if (rr.top < nr.top + 8 || rr.bottom > nr.bottom - 8) nav.scrollTop += rr.top - nr.top - nr.height / 3;
    }
  }
  function shortTitle(t) {
    return String(t || "").split(/[：:]/)[0].trim() || t;
  }
  let spyRaf = 0, saveTimer = null;
  function spy() {
    spyRaf = 0;
    const row = rowAtTop();
    if (!row) return;
    const nid = row.classList.contains("doc-row") ? row.dataset.node : nodeAt(curRel, lineOfRow(row));
    setCurrentNode(nid || nodeAt(curRel, 1));
  }
  function saveStateNow() {
    if (restoring || !curRel) return;
    try {
      const row = rowAtTop();
      const anchor = row && row.id ? row : null;
      localStorage.setItem(bookKey, JSON.stringify({
        rel: curRel,
        anchorId: anchor ? anchor.id : "",
        anchorTop: anchor ? Math.round(anchor.getBoundingClientRect().top) : 0,
        scrollY: Math.round(window.scrollY || 0),
        ts: Date.now(),
      }));
    } catch (_) {}
  }
  window.addEventListener("scroll", () => {
    if (!spyRaf) spyRaf = requestAnimationFrame(spy);
    if (restoring) return;
    if (saveTimer) clearTimeout(saveTimer);
    saveTimer = setTimeout(saveStateNow, 220);
  }, { passive: true });
  window.addEventListener("pagehide", saveStateNow);
  window.addEventListener("beforeunload", saveStateNow);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") saveStateNow(); });
  // the bar and the files list follow the shown file
  function onFileShown(rel) {
    const m = FILE_META[rel] || {};
    document.getElementById("bar-file").innerHTML = `<span class="bar-path">📄 ${escHtml(rel)}</span>`
      + `<span class="bar-meta">${m.lines || 0} 行` + (m.funcs ? ` · ƒ ${m.funcs}` : "") + (m.notes ? ` · ▸ ${m.notes}` : "")
      + (m.blocks ? ` · ┏ ${m.blocks}` : "") + (m.folds ? ` · ⋯ ${m.folds}` : "") + `</span>`;
    const mod = document.getElementById("bar-mod");
    mod.style.display = MOD_DOCS[rel] ? "" : "none";
    mod.dataset.mod = rel;
    const docsBtn = document.getElementById("bar-docs");
    const cards = views[rel] ? views[rel].querySelectorAll(".doc-card") : [];
    docsBtn.style.display = cards.length ? "" : "none";
    docsBtn.textContent = cards.length && Array.from(cards).every(c => c.classList.contains("collapsed")) ? "▸ 设计说明" : "▾ 设计说明";
    document.querySelectorAll("#toc-fl .fl-item").forEach(a => {
      const on = a.dataset.file === rel;
      a.classList.toggle("active", on);
      if (on && a.closest(".fl-chn")) a.closest(".fl-chn").classList.add("open");
    });
    curNode = undefined;
    if (!spyRaf) spyRaf = requestAnimationFrame(spy);
    if (cbDimKick) cbDimKick();
    fitNotesToView(false);
  }

  // ===== Light theme: dim the page and sidebar while open (dark) code cells fill the screen =====
  // t eases toward smoothstep of the viewport-height share covered by open cells. The page is
  // dimmed by #cb-veil (between the prose and the cells), whose opacity is the only thing that
  // changes per frame: re-theming the page itself restyles every code line (~70 ms with all
  // cells open). The sidebar is small, so it morphs its own palette: its background dims with
  // t, and once t passes 0.6 it fades (u) to the dark theme colors so the TOC stays legible.
  let cbDimKick = null;
  (function initCodeDim() {
    const side = document.querySelector("aside.sidebar");
    const cells = document.getElementsByClassName("file-view");
    const veil = document.createElement("div");
    veil.id = "cb-veil";
    document.body.appendChild(veil);
    const VEIL = 0.94, LO = 0.35, HI = 0.9;
    const VARS = ["--bg-sidebar", "--text", "--text-muted", "--border", "--accent", "--accent-soft"];
    const ease = !(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    let pal = null, t = 0, u = 0, dark = false, raf = 0, last = 0, painted = "";

    function palette() { // [var, light rgb, dark rgb] as the stylesheet defines them
      const probe = document.createElement("div");
      probe.hidden = true;
      document.body.appendChild(probe);
      const read = () => VARS.map(v => {
        probe.style.color = `var(${v})`;
        return (getComputedStyle(probe).color.match(/[\d.]+/g) || [0, 0, 0]).slice(0, 3).map(Number);
      });
      const light = read();
      probe.setAttribute("data-theme", "dark");
      const darkPal = read();
      probe.remove();
      return VARS.map((v, i) => [v, light[i], darkPal[i]]);
    }
    function coverage() {
      const vh = window.innerHeight || 1;
      let px = 0;
      for (const d of cells) {
        if (!d.classList.contains("active")) continue;
        const r = d.getBoundingClientRect();
        if (r.bottom > 0 && r.top < vh) px += Math.min(r.bottom, vh) - Math.max(r.top, 0);
      }
      return px / vh;
    }
    const mix = (a, b, k) => a.map((x, i) => Math.round(x + (b[i] - x) * k));
    function paint() {
      const key = `${t.toFixed(3)}/${u.toFixed(3)}`;
      if (key === painted) return;
      painted = key;
      veil.style.opacity = (VEIL * t).toFixed(3);
      veil.style.display = t > 0 ? "block" : "none";
      if (!t && !u) { VARS.forEach(v => side && side.style.removeProperty(v)); return; }
      if (side) for (const [v, lo, hi] of pal) {
        const base = v === "--bg-sidebar" ? mix(lo, hi, 0.25 * t) : lo;
        side.style.setProperty(v, `rgb(${mix(base, hi, u).join(",")})`);
      }
    }
    function frame(now) {
      raf = 0;
      const dt = Math.max(0, Math.min(0.1, (now - last) / 1000));
      last = now;
      if (root.getAttribute("data-theme") === "dark") { t = u = 0; dark = false; paint(); return; }
      if (!pal) pal = palette();
      const x = Math.min(1, Math.max(0, (coverage() - LO) / (HI - LO)));
      const tt = x * x * (3 - 2 * x);
      if (t > 0.6) dark = true;
      else if (t < 0.4) dark = false;
      const ut = dark ? 1 : 0;
      t = ease ? tt + (t - tt) * Math.exp(-dt / 0.12) : tt;
      u = ease ? ut + (u - ut) * Math.exp(-dt / 0.08) : ut;
      if (Math.abs(t - tt) < 0.002) t = tt;
      if (Math.abs(u - ut) < 0.002) u = ut;
      paint();
      if (t !== tt || u !== ut) raf = requestAnimationFrame(frame);
    }
    function kick() {
      if (raf) return;
      last = performance.now();
      raf = requestAnimationFrame(frame);
    }
    window.addEventListener("scroll", kick, { passive: true });
    window.addEventListener("resize", kick);
    document.addEventListener("toggle", kick, true);
    cbDimKick = kick;
    new MutationObserver(kick).observe(root, { attributes: true, attributeFilter: ["data-theme"] });
    kick();
  })();

  // ===== Layout bars (books whose spec sets layout_files; classes from cb_layout.py) =====
  // Each line has a bar at its left in the color of the layout class of what it computes
  // (data-lyl, two classes: data-lyl2), dashed where the line has a cross-lane call
  // (data-lyxl). A click on a ● (where a class starts) tints the lines of its class, makes
  // their bars stand out and dims the others in that file; another click on that class's ●,
  // or Esc, ends it.
  (function initLayoutBars() {
    const classes = Object.keys(LY_INFO);
    if (!classes.length) return;
    const style = document.createElement("style");
    style.textContent = classes.map(k => {
      const c = LY_INFO[k].color;
      return `.ly-dot[data-ly="${k}"],.code-line[data-lyl="${k}"]{--c:${c}}.code-line[data-lyl2="${k}"]{--c2:${c}}`;
    }).join("");
    document.head.appendChild(style);
    const tint = c => `rgba(${[1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)).join(", ")}, 0.36)`;
    let cur = null;  // the highlighted class: {k, cell, lines, dot}
    function clear() {
      if (!cur) return;
      for (const x of cur.lines) {
        x.classList.remove("ly-lhl");
        x.style.removeProperty("--lh");
      }
      cur.cell.classList.remove("ly-focus");
      cur.dot.classList.remove("ly-dot-on");
      cur = null;
    }
    document.addEventListener("click", e => {
      const dot = e.target.closest && e.target.closest(".ly-dot[data-ly]");
      if (!dot) return;
      e.preventDefault();
      e.stopPropagation();
      const k = dot.dataset.ly, cell = dot.closest(".file-view");
      const same = cur && cur.k === k;
      clear();
      if (same || !cell || !LY_INFO[k]) return;
      const lines = Array.from(cell.querySelectorAll(`.code-line[data-lyl="${k}"], .code-line[data-lyl2="${k}"]`));
      const bg = tint(LY_INFO[k].color);
      for (const x of lines) {
        x.classList.add("ly-lhl");
        x.style.setProperty("--lh", bg);
      }
      cell.classList.add("ly-focus");
      dot.classList.add("ly-dot-on");
      cur = { k, cell, lines, dot };
    }, true);
    document.addEventListener("keydown", e => { if (e.key === "Escape") clear(); });
  })();

  // ===== TV layout pictures: a [[tv:name]] pill opens spec tv_layouts[name], drawn on demand by
  // tvlayout.js like flydsl_block's figs (lens = warp tiles -> lanes -> registers, or one cell per
  // element); ✕, Esc or the pill again closes it.
  (function initTvPanel() {
    if (!Object.keys(TV_LAYOUTS).length || !window.TVL) return;
    const pop = document.createElement("div");
    pop.id = "tv-pop";
    (vvLayer || document.body).appendChild(pop);
    const svgs = {};
    let cur = null;  // {name, pill}
    function close() {
      pop.style.display = "none";
      if (cur && cur.pill) cur.pill.classList.remove("open");
      cur = null;
    }
    function open(name, style, pill) {
      const e = TV_LAYOUTS[name];
      if (!e) return;
      let forms = "", body, lensOk = false;
      try {
        const r = TVL.fromSpec(e);
        lensOk = !!TVL.hierarchy(r.layout);
        style = style || e.style || (lensOk ? "lens" : "grid");
        if (style === "lens" && !lensOk) style = "grid";
        const key = `${name}|${style}`;
        svgs[key] = svgs[key] || TVL.layoutSvg(r.layout, {
          title: e.title || name, style,
          highlightThread: e.highlight_thread === undefined ? 0 : e.highlight_thread,
          matrix: e.matrix !== false,
        });
        const from = (f) => (r.derived === f ? ` <i>（由 ${f === "cute" ? "linear" : "cute"} 推得）</i>` : "");
        forms = `<div><b>cute</b>${escHtml(r.cute || "–（XOR 式的 layout 没有 CuTe TV 形式）")}${from("cute")}</div>`
          + `<div><b>linear</b>${escHtml(r.linear)}${from("linear")}</div>`;
        body = `<div class="tv-svg">${svgs[key]}</div>`;
      } catch (err) {
        body = `<div class="tv-err">画不出来：${escHtml(err.message)}</div>`;
      }
      const btn = (st, label) => `<button class="qa-mini-btn tv-style${style === st ? " on" : ""}" data-tv-style="${st}">${label}</button>`;
      pop.innerHTML = `<div class="tv-head"><span class="tv-title">▦ ${escHtml(e.title || name)}</span>`
        + `<span class="qa-head-btns">${lensOk ? btn("lens", "分层放大") + btn("grid", "逐元素") : ""}<button class="qa-mini-btn" data-tv-close>✕</button></span></div>`
        + (forms ? `<div class="tv-forms">${forms}</div>` : "") + body;
      pill = pill || (cur && cur.pill);
      if (cur && cur.pill && cur.pill !== pill) cur.pill.classList.remove("open");
      if (pill) pill.classList.add("open");
      cur = { name, pill };
      pop.style.display = "flex";
    }
    document.addEventListener("click", ev => {
      const tv = ev.shiftKey && tvVar(ev.target);
      if (tv) {
        ev.preventDefault();
        ev.stopPropagation();
        tip.style.display = "none";
        close();
        open(tv, null, null);
        return;
      }
      const t = ev.target.closest && ev.target.closest(".tv-pill[data-tv], #tv-pop [data-tv-style], #tv-pop [data-tv-close]");
      if (!t) return;
      ev.preventDefault();
      ev.stopPropagation();
      if (t.hasAttribute("data-tv-close")) { close(); return; }
      if (t.dataset.tvStyle) { if (cur) open(cur.name, t.dataset.tvStyle); return; }
      const te = TV_LAYOUTS[t.dataset.tv];
      if (te && !te.linear && !te.cute) return;  // an access without a static layout: the tip says why
      if (cur && cur.name === t.dataset.tv && pop.style.display !== "none") { close(); return; }
      tip.style.display = "none";
      open(t.dataset.tv, null, t);
    }, true);
    // Shift+click on a variable drawn in its tip: no text selection, the panel instead of the jump
    function tvVar(el) {
      const v = el.closest && el.closest(".vtok[data-v]"), m = v && VAR_META[v.dataset.v];
      return m && TV_LAYOUTS[m[3]] ? m[3] : null;
    }
    document.addEventListener("mousedown", ev => { if (ev.shiftKey && tvVar(ev.target)) ev.preventDefault(); }, true);
    document.addEventListener("keydown", ev => { if (ev.key === "Escape" && cur) close(); });
  })();

  // ===== The guided tree (sidebar 导读), the helpers' list, folds, design docs and block notes =====
  // The card standing for a node: its own, else (a reference without a doc) the card at its place.
  function canonCard(nid) {
    const n = TREE.nodes[nid];
    if (!n) return null;
    if (n.card) return nid;
    if (!n.rel) return null;
    for (const [id, m] of Object.entries(TREE.nodes)) if (m.card && m.rel === n.rel && m.line === n.line) return id;
    return null;
  }
  // a row at the top of the screen, under the bar
  function scrollToRow(el, smooth) {
    const top = el.getBoundingClientRect().top + window.scrollY - barEl.getBoundingClientRect().height - 12;
    window.scrollTo({ top: Math.max(0, top), behavior: smooth ? "smooth" : "instant" });
  }
  // the folded body of def `key` (its signature stays visible) open
  function openFoldOf(key, sec) {
    const pill = sec && sec.querySelector(`.fold-pill[data-fkey="${CSS.escape(key)}"]`);
    if (pill) setFold(document.getElementById(pill.dataset.fold), true);
  }
  async function goNode(nid, fromEl) {
    const n = TREE.nodes[nid];
    if (!n || !n.go || !n.go.length) return;
    const [rel, line] = n.go;
    if (!(await viewFor(rel))) return;
    const same = rel === curRel;
    pushHistory(fromEl);
    const sec = switchTo(rel, true);
    if (!sec) return;
    const cid = canonCard(nid);
    let el = cid ? sec.querySelector(`.doc-row[data-node="${CSS.escape(cid)}"]`) : null;
    if (el) el.querySelector(".doc-card").classList.remove("collapsed");
    if (!el && line) el = document.getElementById(`L-${fileSlug(rel)}-${line}`);
    if (el) {
      revealLine(el);
      scrollToRow(el, same);
      flashLine(el);
    } else {
      window.scrollTo({ top: 0, behavior: same ? "smooth" : "instant" });
    }
    const li = document.querySelector(`#toc-ch .rm-node[data-node="${CSS.escape(nid)}"]`);
    if (li && li.classList.contains("has-kids")) li.classList.add("open");
  }
  async function goHelper(i, fromEl) {
    const h = HELPERS[i];
    if (!h) return;
    const [rel, ln] = h.at.split("::");
    if (!(await viewFor(rel))) return;
    const same = rel === curRel;
    pushHistory(fromEl);
    const sec = switchTo(rel, true);
    const lineEl = document.getElementById(`L-${fileSlug(rel)}-${ln}`);
    if (!sec || !lineEl) return;
    revealLine(lineEl);
    openFoldOf(h.at, sec);
    scrollToRow(lineEl, same);
    flashLine(lineEl);
  }
  // Block notes: a hovered note tints the lines it describes, from the leftmost code column of the
  // range (data-ind) to its right edge, where its range line runs
  function refreshBlockHl(sec) {
    if (!sec) return;
    sec.querySelectorAll(".bn-hl").forEach(el => el.classList.remove("bn-hl"));
    // every line of a file has the same gutter; line 1 is never folded away
    const l1 = sec.querySelector(".code-line"), lc = l1 && l1.querySelector(".lc");
    const x0 = l1 ? l1.getBoundingClientRect().left : 0;
    const gutter = lc ? lc.getBoundingClientRect().left - x0 : 0;
    sec.querySelectorAll(".bn-row.hl").forEach(row => {
      const a = +row.dataset.from, b = +row.dataset.to;
      const right = row.querySelector(".bn-card").getBoundingClientRect().right - x0;
      for (let i = a; i <= b; i++) {
        const el = document.getElementById(`L-${sec.id}-${i}`);
        if (!el) continue;
        el.style.setProperty("--bn-x", `calc(${gutter}px + ${+row.dataset.ind || 0}ch)`);
        el.style.setProperty("--bn-r", right + "px");
        el.classList.add("bn-hl");
      }
    });
  }
  function setBlockNote(row, on) {
    row.classList.toggle("hl", on);
    refreshBlockHl(row.closest(".file-view"));
  }
  document.addEventListener("mouseover", e => {
    if (touchInput || !e.target.closest) return;
    const row = e.target.closest(".bn-row");
    if (row && !row.classList.contains("hl")) setBlockNote(row, true);
  });
  document.addEventListener("mouseout", e => {
    if (touchInput || !e.target.closest) return;
    const row = e.target.closest(".bn-row");
    if (row && !(e.relatedTarget && row.contains(e.relatedTarget))) setBlockNote(row, false);
  });
  // A line down a note's right side (.bn-range) reaches the bottom of the last line it covers that
  // is on the page (in a closed fold: the fold's head), measured again whenever the code changes
  // height (folds, notes, Q&A boxes, wrapping)
  function layoutBlockRanges(sec) {
    sec.querySelectorAll(".bn-row").forEach(row => {
      const card = row.querySelector(".bn-card");
      let end = null;
      for (let i = +row.dataset.to; i >= +row.dataset.from && !end; i--) {
        const el = document.getElementById(`L-${sec.id}-${i}`);
        if (el && el.offsetParent !== null) end = el;
      }
      const h = end ? end.getBoundingClientRect().bottom - card.getBoundingClientRect().bottom : 0;
      row.style.setProperty("--bn-h", Math.max(0, Math.round(h)) + "px");
    });
  }
  const bnRangeObs = window.ResizeObserver
    ? new ResizeObserver(entries => entries.forEach(en => layoutBlockRanges(en.target.closest(".file-view"))))
    : null;
  function setDocsCollapsed(sec, collapsed) {
    sec.querySelectorAll(".doc-card").forEach(c => c.classList.toggle("collapsed", collapsed));
    document.getElementById("bar-docs").textContent = collapsed ? "▸ 设计说明" : "▾ 设计说明";
  }
  document.addEventListener("click", e => {
    const t = e.target;
    if (!t.closest) return;
    // A sidebar row: its twistie, or the whole row when it goes nowhere (the helpers' title, a
    // chapter), opens or closes it; anywhere else on the row does what its link does
    const navRow = t.closest("nav.toc .rm-row");
    if (navRow) {
      const li = navRow.parentElement;
      const link = navRow.querySelector("[data-goto-node], [data-goto-helper]");
      if (li.classList.contains("has-kids") && (!link || t.closest(".rm-caret"))) {
        li.classList.toggle("open");
        return;
      }
      if (link && !t.closest("[data-goto-node], [data-goto-helper]")) {
        e.preventDefault();
        if (link.dataset.gotoNode) goNode(link.dataset.gotoNode, null);
        else goHelper(+link.dataset.gotoHelper, null);
        return;
      }
    }
    const gn = t.closest("[data-goto-node]");
    if (gn) {
      e.preventDefault();
      goNode(gn.dataset.gotoNode, gn.closest(".code-line") ? gn : null);
      return;
    }
    const gh = t.closest("[data-goto-helper]");
    if (gh) {
      e.preventDefault();
      goHelper(+gh.dataset.gotoHelper, null);
      return;
    }
    const fl = t.closest("#toc-fl .fl-item[data-file]");
    if (fl) {
      if (fl.dataset.file !== curRel) {
        pushHistory(null);
        showFile(fl.dataset.file);
      } else {
        window.scrollTo({ top: 0, behavior: "smooth" });
      }
      return;
    }
    const fp = t.closest(".fold-pill[data-fold]");
    if (fp) {
      const f = document.getElementById(fp.dataset.fold);
      if (f) setFold(f, !f.classList.contains("open"));
      tip.style.display = "none";
      return;
    }
    const dh = t.closest(".doc-head");
    if (dh && !t.closest("a, button")) {
      dh.closest(".doc-card").classList.toggle("collapsed");
      return;
    }
    if (t.closest("#bar-docs") && views[curRel]) {
      const sec = views[curRel];
      setDocsCollapsed(sec, !!sec.querySelector(".doc-card:not(.collapsed)"));
    }
  });
  // Tips of the guided tree, the helpers and the folded bodies
  function showNavTip(el) {
    let h = "";
    const nid = el.dataset.gotoNode;
    if (nid && TREE.nodes[nid]) {
      const n = TREE.nodes[nid];
      const at = n.rel ? `${n.rel}${n.line ? ":L" + n.line : ""}` : "";
      const fd = n.rel && n.line ? FUNC_DOCS[`${n.rel}::${n.line}`] : null;
      h = `<div class="vt-head"><span class="vt-name">${escHtml(n.title)}</span>`
        + (at ? `<span class="vt-badge vt-shape">${escHtml(at)}</span>` : "")
        + (n.ref ? `<span class="vt-badge">↗ 同一处</span>` : "") + `</div>`;
      if (n.sum) h += `<div class="vt-desc">${escHtml(n.sum)}</div>`;
      else if (fd) h += `<div class="vt-desc">${escHtml(fd.summary)}</div>`;
      if (n.kids.length) h += `<div class="vt-jump-hint">下一层：${n.kids.map(k => escHtml(shortTitle(TREE.nodes[k].title))).join(" · ")}</div>`;
      h += `<div class="vt-jump-hint">↵ ${tapWord()}跳到代码${n.card || canonCard(nid) ? "与设计说明" : ""}</div>`;
    } else if (el.dataset.gotoHelper !== undefined) {
      const hp = HELPERS[+el.dataset.gotoHelper];
      if (!hp) return false;
      h = `<div class="vt-head"><span class="vt-name">${escHtml(hp.name)}</span><span class="vt-badge vt-shape">${escHtml(hp.at.replace("::", ":L"))}</span></div>`
        + `<div class="vt-desc nav-note">${helperNote(hp)}</div>`
        + `<div class="vt-jump-hint">↵ ${tapWord()}跳到它的代码（展开）</div>`;
    } else if (el.classList.contains("fold-pill")) {
      const lines = (el.querySelector(".fold-n") || el).textContent.replace(/[^\d]/g, "");
      if (el.dataset.kind === "import") {
        h = `<div class="vt-desc">${lines} 行 import 语句（导入的名字悬浮可看来源）</div>`;
      } else {
        const hp = el.dataset.helper !== undefined ? HELPERS[+el.dataset.helper] : null;
        const fd = FUNC_DOCS[el.dataset.fkey];
        h = `<div class="vt-head"><span class="vt-name">${escHtml(hp ? hp.name : fd ? fd.qname : el.dataset.fkey)}</span><span class="vt-badge">⋯ ${lines} 行</span>`
          + (hp ? `<span class="vt-badge vt-shape">🧰 辅助函数</span>` : "") + `</div>`
          + (hp ? `<div class="vt-desc nav-note">${helperNote(hp)}</div>` : fd ? `<div class="vt-desc">${escHtml(fd.summary)}</div>` : "");
      }
      h += `<div class="vt-jump-hint">${el.classList.contains("open") ? "点击收起" : "点击展开函数体"}</div>`;
    } else {
      return false;
    }
    tip.className = "nav-tip";
    tip.innerHTML = h;
    tip.style.display = "block";
    const side = el.closest("aside.sidebar");
    if (side) {
      const r = vvRect(el), sr = vvRect(side), [, vh] = vvSize();
      tip.classList.toggle("tip-touch", touchInput);
      tip.style.left = Math.round(sr.right + 8) + "px";
      tip.style.top = Math.round(Math.max(12, Math.min(r.top - 6, vh - tip.offsetHeight - 12))) + "px";
    } else {
      placeTip(el);
    }
    return true;
  }

  // ===== Pinch zoom: the notes in the code wrap to the visible area =====
  // Zoomed in (html.cb-zoomed), design docs, block notes and notes under lines span the
  // area visible when a pinch, pan or sideways scroll of the code settles (--vis-l / --vis-r of the
  // file view, from the rows' left), so their lines read without panning sideways. Applied then
  // (anchor: what is at the top of the screen stays where it was) and when another file is shown.
  let zoomKey = "";
  function fitNotesToView(anchor) {
    const vv = window.visualViewport, sec = curRel && views[curRel];
    if (!vv || !sec) return;
    // the rows' left (code lines share it; it moves when the code box scrolls sideways)
    const line = vv.scale > 1.05 && sec.querySelector(".code-line");
    const x0 = line ? line.getBoundingClientRect().left : 0;
    const key = line ? `${Math.round(vv.width)},${Math.round((vv.offsetLeft - x0) / 16)}@${curRel}` : "";
    if (key === zoomKey) return;
    let probe = null, top0 = 0;
    if (anchor) {
      const bar = document.getElementById("cb-bar");
      let y = Math.max(vv.offsetTop + 8, bar ? bar.getBoundingClientRect().bottom + 4 : 0);
      for (let k = 0; k < 6 && !probe; k++, y += 12) {
        // the innermost element there, in a row (not a gap between rows)
        const el = document.elementFromPoint(vv.offsetLeft + vv.width / 2, y);
        if (el && sec.contains(el) && el.closest(".code-line, .doc-row, .bn-row, .mod-row, .nb-annot")) probe = el;
      }
      if (probe) top0 = probe.getBoundingClientRect().top;
    }
    zoomKey = key;
    document.documentElement.classList.toggle("cb-zoomed", !!line);
    if (line) {
      sec.style.setProperty("--vis-l", vv.offsetLeft - x0 + "px");
      sec.style.setProperty("--vis-r", vv.offsetLeft + vv.width - x0 + "px");
    }
    if (probe) {
      const dy = probe.getBoundingClientRect().top - top0;
      if (Math.abs(dy) >= 1) window.scrollBy(0, dy);
    }
  }
  if (window.visualViewport) {
    let zoomTimer = 0;
    const later = () => {
      clearTimeout(zoomTimer);
      zoomTimer = setTimeout(() => fitNotesToView(true), 250);
    };
    window.visualViewport.addEventListener("resize", later);
    window.visualViewport.addEventListener("scroll", later);
    // the page and the code box (scroll events do not bubble: caught on the way down)
    document.addEventListener("scroll", later, { capture: true, passive: true });
  }

  // Where the book opens: a #node / #L-file-line / #file link, else where the reader left it,
  // else the first place of the guided tree
  async function startBook() {
    if ("scrollRestoration" in history) history.scrollRestoration = "manual";
    let placed = false;
    const hash = decodeURIComponent((location.hash || "").slice(1));
    if (hash && TREE.nodes[hash]) {
      await goNode(hash);
      placed = true;
    } else if (hash) {
      const m = hash.match(/^L-(.+)-(\d+)$/);
      const rel = m ? FILE_BY_SLUG[m[1]] : FILE_BY_SLUG[hash];
      if (rel) {
        await showFile(rel, true);
        const el = m && document.getElementById(hash);
        if (el) {
          revealLine(el);
          el.scrollIntoView({ behavior: "instant", block: "center" });
          flashLine(el);
        }
        placed = true;
      }
    }
    if (!placed) {
      let st = null;
      try { st = JSON.parse(localStorage.getItem(bookKey) || "null"); } catch (_) {}
      if (st && st.rel && FILE_META[st.rel]) {
        await showFile(st.rel, true);
        const el = st.anchorId && document.getElementById(st.anchorId);
        if (el) {
          revealLine(el);
          window.scrollTo({ top: Math.max(0, el.getBoundingClientRect().top + window.scrollY - (st.anchorTop || 0)), behavior: "instant" });
        } else {
          window.scrollTo({ top: st.scrollY || 0, behavior: "instant" });
        }
        placed = true;
      }
    }
    if (!placed) {
      const first = TREE.top.find(id => TREE.nodes[id].go && TREE.nodes[id].go.length);
      if (first) await goNode(first);
      else if (FILES.length) await showFile(FILES[0].rel);
    }
    requestAnimationFrame(() => {
      restoring = false;
      spy();
    });
  }
  startBook();
})();
