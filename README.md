# Codebook · 源码精读电子书工具与书库

📖 **在线阅读书库**：[Codebook · 源码精读电子书库](https://tingqli.github.io/codebook/)

将任意 Python 目录或入口文件变成**单文件离线交互式精读电子书**——内嵌全部源码、架构/GEMM/Layout 矢量图解、全量函数/Closure 与变量悬浮注释、点击跳转与引用反查、复杂函数并列精讲专栏，以及本机 **Copilot CLI 实时多轮问答 + 热更新改书**。

> 零第三方依赖（仅需 Python 3 标准库），支持跨仓库、跨主机、跨用户使用。

---

## 快速上手（3 种使用场景）

### 场景 1：直接在线阅读（零安装）

打开 [Codebook · 源码精读电子书库](https://tingqli.github.io/codebook/) 即可在线浏览所有已生成的电子书（纯静态模式，支持悬浮注释、点击跳转、引用反查、并列精讲专栏与图解）。

---

### 场景 2：在任意电脑上继续精读 + Copilot 实时问答 / 热更新改书

即使当前电脑**没有 clone 原始源码仓库**，也只需要 clone 本仓库即可直接启动（后台会自动从 HTML 反抽完整源码供 Copilot 只读查阅与重渲染）：

```bash
git clone https://github.com/tingqli/codebook.git
cd codebook

# 启动本地服务（默认 http://127.0.0.1:8080）
python3 skills/codebook/scripts/codebook.py serve \
  books/mega_moe_gfx942/mega_moe_gfx942_book.html \
  --spec books/mega_moe_gfx942/spec.json \
  --port 8080
```

> **开启实时问答前置条件**（一次性）：安装并登录本机 [GitHub Copilot CLI](https://docs.github.com/en/copilot/how-tos/set-up/install-copilot-cli)：
> ```bash
> curl -fsSL https://gh.io/copilot-install | bash
> copilot   # 进入后输入 /login 完成授权
> ```
> 如需指定模型，可在 `serve` 后追加 `--model <模型名>`；如果本机也有原始源码目录，可追加 `--src <源码路径>`。

修改满意后，直接提交并推送即可同步到其他电脑与 GitHub Pages：
```bash
git add books/ && git commit -m "Update notes" && git push
```

---

### 场景 3：为新项目生成一本源码精读电子书

#### 方式 A：作为 VS Code Agent Plugin 一句话生成（推荐，跨主机/容器通用）

1. 在 VS Code 设置（`chat.plugins.locations` 或 Agent Plugins 面板）中添加：`github.com/tingqli/codebook`。
2. 在任意仓库、任意 SSH 远程主机或容器里，直接对 Agent 说：
   > 用 `codebook` 给 `path/to/your_dir` 生成交互式源码精读电子书

#### 方式 B：命令行直接运行

```bash
# 1. AST 盘点目标目录（或单入口文件加 --follow-imports）
python3 skills/codebook/scripts/codebook.py inventory path/to/dir --out /tmp/inv.json

# 2. 按 spec.json 渲染单文件离线电子书
python3 skills/codebook/scripts/codebook.py render \
  --src path/to/dir \
  --spec books/<name>/spec.json \
  --out books/<name>/<name>_book.html \
  --strict

# 3. 刷新 GitHub Pages 首页 index.html
python3 skills/codebook/scripts/codebook.py index
```

---

## 网页交互速查表

| 操作 | 效果 |
| :--- | :--- |
| **鼠标悬停**函数/Closure（定义或调用处） | 显示中文功能、参数类型与含义、返回值，并同步高亮全部定义（金）与引用（蓝） |
| **鼠标悬停**变量（全局/单次定义局部/核心 Fragment） | 显示类型、形状、精确 `赋值 = ...`、中文含义与微型 Layout SVG 图解 |
| **点击**调用处函数名 / 任意变量 | 自动展开目标文件并跳转到定义行（金色闪烁高亮） |
| **点击**函数定义名或左侧 `ƒ` | 弹出**全部引用/调用位置列表**，点击任意项直达 |
| **`Alt + ←`** 或右下角返回按钮 | 沿跳转历史栈一键返回上一处 |
| **点击**函数行末 **`📖 精讲`** | 右侧滑出可拖拽调宽的**并列精讲专栏**，点击专栏内 `Lxx` 联动定位左侧源码（`Esc` 关闭） |
| **点击**代码行左侧 **`💬`** / 章节 **`💬 对本章提问`** / **划词选中** | 原地展开多轮 Copilot 问答框；点击 **`✏️ 写入电子书`** 秒级热更新页面并异步持久化到 `spec.json` 与 HTML |

---

## 仓库目录说明

```text
codebook/
├── index.html                        # GitHub Pages 电子书库首页（codebook.py index 自动生成）
├── .claude-plugin/plugin.json        # VS Code / Claude Code Agent Plugin 清单
├── skills/codebook/
│   ├── SKILL.md                      # Agent 自动生成电子书的固定工作流规范
│   └── scripts/codebook.py           # 零依赖 CLI：inventory / render / serve / index
└── books/
    └── mega_moe_gfx942/
        ├── spec.json                 # 结构化精读配置（章节、精注、函数/变量说明、SVG）
        └── mega_moe_gfx942_book.html # 单文件离线电子书
```

---

### English Summary

**Codebook** is a zero-dependency Python 3 CLI & VS Code Agent Plugin that turns any Python codebase into a self-contained, offline interactive HTML reading book with embedded source, hover docs, Go-to-Definition, Find References, side-by-side deep dives, SVG diagrams, and live Copilot CLI Q&A + instant hot-editing (`codebook.py serve`). Browse published books online at [tingqli.github.io/codebook](https://tingqli.github.io/codebook/).
