# codebook

📖 **在线访问**：[codebook](https://tingqli.github.io/codebook/)

将任意 Python 或 C / C++ / HIP 目录或入口文件变成**单文件离线交互式 codebook**——内嵌全部源码，由一棵从对外接口出发、按调用关系逐层展开的**导读树**引导阅读：设计说明（含架构/GEMM/Layout 矢量图解）嵌在它所讲的代码上方，不在主线上的函数折叠成 `⋯` 胶囊、辅助函数集中成一个目录，复杂代码段带段落注释；加上全量函数/Closure 与变量悬浮注释、点击跳转与引用反查、行尾精注胶囊，以及本机 **Copilot CLI 实时多轮问答（对话可存进书里，留在提问处）**。

> 零第三方依赖（仅需 Python 3 标准库），支持跨仓库、跨主机、跨用户使用。

---

## 快速上手（3 种使用场景）

### 场景 1：直接在线阅读（零安装）

打开 [codebook](https://tingqli.github.io/codebook/) 即可在线浏览所有已发布内容（纯静态模式，支持悬浮注释、点击跳转、引用反查、交互式精注与图解）。

---

### 场景 2：在任意电脑上继续阅读 + Copilot 实时问答 / 存对话

即使当前电脑**没有 clone 原始源码仓库**，也只需要 clone 本仓库即可直接启动（后台会自动从 HTML 反抽完整源码供 Copilot 只读查阅与重渲染）：

```bash
git clone https://github.com/tingqli/codebook.git
cd codebook

# 启动本地服务（默认 http://127.0.0.1:8080），打开后在书架页任选一本阅读/编辑
python3 skills/codebook/scripts/codebook.py serve books --port 8080
```

> **开启实时问答前置条件**（一次性）：安装并登录本机 [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli)：
> ```bash
> curl -fsSL https://gh.io/copilot-install | bash
> copilot   # 进入后输入 /login 完成授权
> ```
> 如需指定模型，可在 `serve` 后追加 `--model <模型名>`。`serve` 按 `books/<name>/<name>_book.html` + `spec.json` 识别每本书，有 `spec.json` 的书即可在网页中编辑。
>
> 问答需要源码以外的资料（官方文档、ISA 手册、LLVM 文档、论文、GitHub……）时，Copilot 会自己上网查（CLI 的 web_fetch，只读公网页面，回环、内网地址它自己就拒绝），答案里注明出处，末尾列出查阅过的网页；目录顶部的状态显示「+ 联网」。不想让它上网，在 `serve` 后追加 `--no-web`。

修改满意后，直接提交并推送即可同步到其他电脑与 GitHub Pages：
```bash
git add books/ && git commit -m "Update notes" && git push
```

---

### 场景 3：为新项目生成 codebook

#### 方式 A：作为 VS Code Agent Plugin 一句话生成（推荐，跨主机/容器通用）

1. 在 VS Code 设置（`chat.plugins.locations` 或 Agent Plugins 面板）中添加：`github.com/tingqli/codebook`。
2. 在任意仓库、任意 SSH 远程主机或容器里，直接对 Agent 说：
   > 用 `codebook` 给 `path/to/your_dir` 生成一份 codebook

#### 方式 B：命令行直接运行

```bash
# 1. AST 盘点目标目录（或单入口文件加 --follow-imports）
python3 skills/codebook/scripts/codebook.py inventory path/to/dir --out /tmp/inv.json

# 2. （可选）书外导入的名字（FlyDSL / torch / 仓库其它模块）的说明写进 spec 的 ext_docs：
#    --root 给出这些包的源码目录（仓库 checkout、site-packages），只读文件不 import；中文 zh 手写，重跑保留
#    整个仓库成书、包在子目录下时 --package 写成 DIR/=PKG 规则（如 python/=：python/mori/x.py 即 mori.x）
python3 skills/codebook/scripts/codebook.py externals \
  --src path/to/dir --spec books/<name>/spec.json --package <目录对应的包名> \
  --root path/to/repo --root path/to/site-packages

# 3. （可选，FlyDSL 内核）每条访存指令的 TV layout 写进 spec 的 access_layouts：
#    先在内核的运行镜像里用 FLYDSL_DUMP_IR=1 + flyc.compile(..., compile_only=True) 编译出各内核的 IR（不需 GPU）
python3 skills/codebook/scripts/codebook.py access \
  --spec books/<name>/spec.json --dump <内核 1 的 dump 目录> --dump <内核 2 的 dump 目录>

# 4. 按 spec.json 渲染单文件离线 HTML
python3 skills/codebook/scripts/codebook.py render \
  --src path/to/dir \
  --spec books/<name>/spec.json \
  --out books/<name>/<name>_book.html \
  --strict

# 5. 刷新 GitHub Pages 首页 index.html（启用下面的 git hook 后，commit 时自动完成）
python3 skills/codebook/scripts/codebook.py index
```

> 生成的 `index.html` 自带书目同步：在 GitHub Pages 上打开时，它用 GitHub API（`git/trees`，每次 1 个请求）扫描仓库里的 `books/`，新增、更新或删除的书会自动体现（只对有变化的书拉取其 `spec.json`），所以 push 新书后不必重新生成首页。API 不可用时（如未登录访问每 IP 每小时 60 次的限额）显示生成时的快照。仓库与分支默认取自 `origin`，可用 `--repo owner/name --branch main` 指定；`--static` 生成不同步的纯快照。
>
> **自动更新首页（git hook）**：clone 后执行一次 `git config core.hooksPath .githooks`。之后每次 `git commit`，`pre-commit` 都会按本次提交（暂存区）里的 `books/` 重新生成 `index.html` 并一起提交，未提交的书不会进首页；`git push` 到 `main` 时，`pre-push` 再核对一次，首页与要推送的书不一致就拦下，并把新首页生成到工作区供你提交。临时跳过：`CODEBOOK_SKIP_INDEX=1 git commit ...` 或 `--no-verify`。

---

## 网页交互速查表

| 操作 | 效果 |
| :--- | :--- |
| 左侧 **🧭 导读** 树 | 从对外接口出发、按调用关系逐层展开到每个子函数；样式同 VS Code 的资源管理器（每行一行、过长省略，指针移到树上时显示缩进线），默认全部收起（唯一的根只展开一层）。点 `›` 展开/收起；点行跳到那段代码并展开它的下一层，设计说明就嵌在代码上方；悬停看这一层的摘要。当前读到的节点在树中高亮（它的上级随之展开），顶栏显示它的面包屑 |
| 代码上方的**设计说明卡片** | 点标题栏收起/展开；顶栏 `▾ 设计说明` 一次收起/展开本文件的全部卡片；卡片底部「继续阅读」直达下一层，面包屑回到上一层。函数的卡片同时是它的函数说明：开头的 `▸ 参数 N` 展开参数类型、含义与返回值（卡片里有算法时默认展开，便于对照），标题栏 `🔍 N` 列出全部引用/调用位置。公式由 KaTeX 排版（随书内嵌，离线可用）；流程写成论文式算法框：左半边是注释（右对齐、`▷` 指向右边的语句），右半边是带行号、关键字与缩进引导线的算法。符号按所在存储着色（HBM 蓝、LDS 黄、VGPR 绿、SGPR 粉，框右上角有图例），鼠标悬停显示含义、存储、类型与形状和代码里的名字；寄存器写成 x⟨ℓ⟩ 时是 lane ℓ 上的值，下标则是第几个值；带虚下划线的过程名点击跳到它的代码 |
| 目录顶部的 **浅色设计说明** 开关 | 打开后设计说明卡片改用浅色纸面：暖白底、墨色正文，青绿色是可点的（面包屑、行号跳转、继续阅读），靛蓝色是代码里的名字，图示、算法框与符号换成浅色页面上的配色；代码与段落注释保持深色。对所有书生效，记在本机浏览器里，已打开的其它书同步切换 |
| **悬停 / 点击** `⋯ N 行` 折叠胶囊（不在导读树上的函数、import 块） | 悬停看这个函数做什么；点击展开/收起函数体。跳到折叠里的定义时自动展开 |
| 段落注释（代码段上方颜色较淡的说明，标题旁 `La–b`） | 全文直接显示，不可点击；右侧竖线从注释向下延伸到它所讲的最后一行，标出覆盖范围；鼠标移到注释上时，这些行在代码首列与竖线之间淡淡加亮 |
| **🧰 辅助 / 公共小函数**（导读页签底部） | 同级列出值得一讲的辅助函数：悬停看说明，点击跳到它的代码并展开 |
| **📄 N 个文件** 页签 | 章节像文件夹（默认收起，当前文件所在的章节自动展开），文件显示为“文件名 + 所在目录”；主窗口一次只显示一个文件（按需生成）。再次打开本书时回到上次读到的位置 |
| **鼠标悬停**函数/Closure（定义或调用处） | 显示中文功能、参数类型与含义、返回值，并同步高亮全部定义（金）与引用（蓝）。上方有设计说明卡片的函数，在定义处不再弹出（这些内容在卡片里；卡片收起时照常弹出） |
| **鼠标悬停**变量（全局/单次定义局部/核心 Fragment） | 显示类型、形状、精确 `赋值 = ...`、中文含义与微型 Layout SVG 图解；变量对应 spec `tv_layouts` 里的 layout 时，图由浏览器按简洁形式画出，**Shift + 点击**看完整图 |
| **点击**调用处函数名 / 任意变量 | 自动展开目标文件并跳转到定义行（金色闪烁高亮） |
| **点击**函数定义名或左侧 `ƒ` | 弹出**全部引用/调用位置列表**，点击任意项直达 |
| **悬停 / 点击**书外导入的名字（`rocdl.ballot`、`fx.Int32`、`_u`…，青色虚线；spec 有 `ext_docs` 的书） | 悬停：它在哪个包、哪个版本的哪一行定义，中文说明、签名与 docstring 首段；点击：完整 docstring、源码与本书中全部使用位置 |
| **`Alt + ←`** 或右下角返回按钮 | 沿跳转历史栈一键返回上一处 |
| **悬浮 / 点击**行尾蓝色精注胶囊（`▸ 标题`） | 悬浮在代码正下方临时展开精注卡片（移走自动隐藏）；点击固定打开/关闭 |
| **悬浮 / 点击**代码里带点状下划线的文字（spec 的 `token_refs`，如 kernarg 下标 `a["sym"]` 的 `"sym"`） | 悬浮弹出它引用的精注；点击跳到那条精注所在的行 |
| **悬浮 / 点击**紫色 layout 胶囊（`▦ …`，spec 的 `tv_layouts`） | 悬浮：这个 thread-value layout 的简洁形式（CuTe TV `(线程,值):(步长)` / Gluon linear 各 bit 的基）；点击：按需画出 layout 图（`分层放大` / `逐元素`，同 [flydsl_block](https://github.com/tingqli/flydsl_block/tree/main/figs) 的图），✕ 或 Esc 关闭 |
| **悬浮 / 点击**代码行尾的访存胶囊（`ld·LDS 16B`、`st·HBM 4B`…，spec 的 `access_layouts`，FlyDSL 内核） | 悬浮：这条访存指令的 TV layout（每个 lane 访问哪些字节，LDS 按一行 128 B = 32 个 bank 画）、指令条数与调用链；点击：完整的图。虚线胶囊 = 没有静态 layout（地址取决于读到的数据、所有 lane 同一地址…），悬浮说明原因 |
| **拖动**右下角「返回上一处」上方的 **`Copilot`** 按钮（`codebook.py serve` 且本机 copilot CLI 可用时才有） | 拖过哪里，哪一段就被蓝框框出：代码是空行之间的一段，设计说明是一段话、一项列表、一张表或图（拖到卡片标题栏就是整篇），还有段落注释、行下精注和模块说明；指针正下方的词（代码里的名字、公式、图中的字）同时用黄色标出，框上的小标签写着将要问的是什么。松开就弹出问这一段的问答窗口，告诉 Copilot 的上下文里有指着的词、它所在的句子（代码：第几行第几列）和整段，输入框里已写好“关于「词」，”；在框外的空白处松开或按 Esc 则不问。同一段再拖一次，回到它已开的窗口并换成新指的词 |
| **划词选中** | 弹出 `💬 问 Copilot`，点它就选中的文字提问 |
| **Copilot 问答窗口** | 浮在页面上，点答案里的链接跳转时窗口留在原处：拖标题栏移动，拖边缘或四角改大小（最后一次的位置和大小记在本机浏览器，新窗口沿用），`–` 或双击标题栏收起成一条。点 **`写入电子书`** 把这段对话原样存进书里（spec 的 `qa_threads`，不改正文、不生成精注）：提问处出现一个小对话图标（代码行在行号左侧，设计说明在那一段末尾），点它打开对话历史接着问，接着问的自动存进去；标题栏的 🗑 从书里删掉它。离线或 GitHub Pages 上也能看已存的对话，只是不能再问 |
| 目录的 **`💬 N 个对话`** 标签（书里有存下的对话时出现） | 按在书中的位置列出每段对话的第一个问题与提问处；点一条跳到提问处（那一行或那一段闪一下）并弹出对话历史 |
| **手机 / 触屏**：轻点函数、变量或精注胶囊 | 第一次点显示悬浮信息框，再点同一处才执行点击动作（跳转 / 引用列表）；点别处关闭。信息框和弹出框随双指缩放一起放大缩小，始终留在屏幕内；比屏幕高时在框内上下滑动 |
| **手机 / 触屏**：双指放大后 | 停手片刻，代码里的设计说明、段落注释和行下精注按屏幕上看得到的区域重新排版；之后左右拖动页面或横滑代码，它们也随之移回屏幕内，不用来回拖着读。屏幕顶部那一行保持不动 |
| 代码行最左侧的彩色竖条（spec 设了 `layout_files` 的书） | 颜色 = 这一行算出的值的 layout（每个 lane 持有哪个元素），同色 = 同一 layout；虚线竖条 = 跨 lane 操作（shuffle / bcast / readlane…）；**点击**行号右边的彩色圆点 ●（一类的起点）加亮这一类的整行底色并突出其竖条，再点或 Esc 取消 |

---

## 仓库目录说明

```text
codebook/
├── index.html                        # GitHub Pages 首页（codebook.py index 生成，打开时自动同步 books/）
├── .githooks/                        # pre-commit / pre-push：提交与推送时保持 index.html 与 books/ 一致
├── .claude-plugin/plugin.json        # VS Code / Claude Code Agent Plugin 清单
├── skills/codebook/
│   ├── SKILL.md                      # Agent 自动生成 codebook 的固定工作流规范
│   ├── scripts/codebook.py           # 零依赖 CLI：inventory / render / serve / index
│   └── scripts/assets/katex/         # KaTeX 0.19.1（MIT）：书里写了公式或算法时连同字体内嵌进页面
└── books/
    └── mega_moe_gfx942/
        ├── spec.json                 # 结构化配置（导读树与设计说明、段落注释、辅助函数、精注、函数/变量说明）
        └── mega_moe_gfx942_book.html # 单文件离线 HTML
```

---

### English Summary

**Codebook** is a zero-dependency Python 3 CLI & VS Code Agent Plugin that turns any Python or C / C++ / HIP codebase into a self-contained, offline interactive HTML reading book: a guided tree from the public entry down the call graph, design docs and diagrams embedded in the code they explain, folded helpers, block notes, hover docs, Go-to-Definition, Find References, and live Copilot CLI Q&A + instant hot-editing (`codebook.py serve`). Browse published books online at [tingqli.github.io/codebook](https://tingqli.github.io/codebook/).
