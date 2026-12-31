<div align="center">

# Shell Playground

**开箱即用的交互式 Linux Shell 实战训练营 — 三阶体系 35 课 · 410 道自动判题练习，内置真实 Linux Bash PTY 终端**

[![CI Tests](https://img.shields.io/badge/exercises-410%2F410%20passing-22c55e?style=flat-square)](./tests/test_all_exercises.py)
[![Curriculum](https://img.shields.io/badge/tracks-3%20levels%20%C2%B7%2035%20lessons-6366f1?style=flat-square)](#-三阶学习体系与-410-题完整大纲)
[![Docker GHCR](https://img.shields.io/badge/docker-ghcr.io-2496ed?style=flat-square&logo=docker&logoColor=white)](./Dockerfile)
[![Zero Pip Deps](https://img.shields.io/badge/python-stdlib%20only-3776ab?style=flat-square&logo=python&logoColor=white)](./server.py)
[![Offline Ready](https://img.shields.io/badge/frontend-100%25%20offline-06b6d4?style=flat-square)](./web/)
[![License: MIT](https://img.shields.io/badge/license-MIT-f59e0b?style=flat-square)](./LICENSE)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/xiaokesama/shell-playground?quickstart=1)

</div>

---

## ✨ 核心特色

- **⚡ 切课自动注入环境，告别枯燥样板命令**
  传统教程每做一题都要自己先建目录、造日志、敲变量；在 Shell Playground 中，每次切换课程或题目，后端会自动把所需的测试文件与 Shell 变量注入到你的实时 Bash 会话中：
  ```bash
  # 传统练习：每次都要自己先手动敲初始化
  $ cd ~/lab && name="Alice Chen" && printf '%s\n' "$name"

  # Shell Playground：切课自动就绪，直接上手核心命令！
  $ printf '%s\n' '$name'   # 单引号原样输出 -> $name
  $ printf '%s\n' "$name"   # 双引号安全展开 -> Alice Chen
  ```
- **🧭 三阶学习体系：35 课 · 410 道自动判题练习**
  - **🟢 入门篇（8 课 · 80 题）**：面向 Linux 零基础，手把手掌握导航、文件操作、通配符、权限、打包与第一个脚本。
  - **🔵 中级篇（19 课 · 250 题）**：聚焦日常开发与运维 80% 高频场景（三剑客、管道、脚本规范、进程/网络/磁盘排查、同步与 JSON）。
  - **🟣 高级篇（8 课 · 80 题）**：面向资深工程师/SRE，深入展开顺序、Subshell、自定义 FD/FIFO、`gawk` 多表 Join、`flock` 并发锁、防注入安全与 `/proc` 性能剖析。
- **🖥️ 真实 Linux Bash PTY 终端 + 100% 离线可用**
  基于原生 `pty` + RFC 6455 WebSocket 驱动真实交互式 `bash --login`（完整支持 `Tab` 补全、`Ctrl+R` 历史搜索、`Ctrl+C` 与 ANSI 配色），前端内置本地化 `xterm.js`，**零外部 CDN 依赖**，内网/断网也能流畅运行。
- **🪶 零第三方 Python 依赖**
  后端 `server.py` 仅使用 Python 3 标准库，无需 `pip install`，启动秒开。
- **🔒 安全容器沙箱**
  Docker 镜像以非 root 用户 `learner` 运行，配合 `init: true` 清理孤儿进程，随玩随重置，不怕把宿主机玩坏。

---

## 🚀 三种一键启动方式

启动后在浏览器访问：**`http://localhost:8765`**

### 方式 1：Docker 一行命令（推荐，全平台通用）

```bash
# 直接拉取 GHCR 多架构镜像（支持 linux/amd64 与 linux/arm64）
docker run --rm -p 8765:8765 ghcr.io/xiaokesama/shell-playground:latest
```

或使用源码本地构建并启动：

```bash
git clone https://github.com/xiaokesama/shell-playground.git
cd shell-playground
docker compose up -d
```

### 方式 2：GitHub Codespaces 零安装云端体验

点击顶部 **[Open in GitHub Codespaces](https://codespaces.new/xiaokesama/shell-playground?quickstart=1)** 按钮，云端容器会自动初始化实验数据、拉起 8765 端口服务并自动打开浏览器，无需在本地安装任何环境。

### 方式 3：本地 Linux / WSL2 原生直跑

前置要求：Ubuntu / Linux（或 Windows WSL2 Ubuntu 24.04）+ Python 3.8+。

```bash
# Linux / WSL2 终端：
chmod +x start.sh scripts/init_lab_data.sh
./start.sh
```

```powershell
# Windows PowerShell（自动调用 WSL2 启动）：
.\start.ps1
```

### 👥 多人共享 / 小团队训练模式（轻量认证）

需要给团队或同学共享一台服务器一起刷题时，只需通过环境变量传入 `INVITE_CODE` 并挂载 `/data` 持久化目录，即可一键开启**轻量多人模式**：

```bash
docker run -d --name shell-playground \
  -p 8765:8765 \
  -e INVITE_CODE=your_secret_code \
  -v sp-data:/data \
  ghcr.io/xiaokesama/shell-playground:latest
```

- **凭邀请码自助注册/登录**：内置 SQLite 自动持久化每位成员的 410 题进度，换设备登录不丢进度。
- **独立 `~/lab` 工作区**：每位成员拥有各自隔离的 `~/lab` 目录，互不干扰。
- **定位说明**：本模式面向可信小团队/班级内部轻量共享（未设置 `INVITE_CODE` 时自动保持零门槛单人模式，免登录直接开练）。

---

## 📚 三阶学习体系与 410 题完整大纲

### 🟢 入门篇（Beginner Track · 8 课 · 80 题）

| 课序号 | 课程 ID | 所属模块 | 课程主题 | 题量 |
| :---: | :--- | :--- | :--- | :---: |
| 01 | `b1-navigation` | 文件与目录基础 | 路径与目录导航 (`pwd` / `ls` / `cd` / 绝对与相对路径) | 10 |
| 02 | `b2-file-ops` | 文件与目录基础 | 文件与目录增删改查 (`touch` / `mkdir -p` / `cp` / `mv` / `rm`) | 10 |
| 03 | `b3-view-files` | 文件与目录基础 | 查看与统计文件内容 (`cat` / `head` / `tail` / `wc`) | 10 |
| 04 | `b4-wildcards` | 通配符与效率 | 通配符与花括号展开 (`*` / `?` / `[]` / `{a,b}`) | 10 |
| 05 | `b5-help-history` | 通配符与效率 | 命令查询、别名与帮助 (`type` / `which` / `--help` / `alias`) | 10 |
| 06 | `b6-basic-search` | 文本与权限入门 | 文本搜索与排序入门 (`grep` / `sort` / `uniq` 基础) | 10 |
| 07 | `b7-perm-archive` | 文本与权限入门 | 文件权限与打包入门 (`chmod` / `tar -czf` / `tar -xzf`) | 10 |
| 08 | `b8-first-script` | 第一个脚本 | 第一个 Shell 脚本与变量入门 (Shebang / `chmod +x` / 参数) | 10 |

### 🔵 中级篇（Intermediate Track · 19 课 · 250 题）

| 课序号 | 课程 ID | 所属模块 | 课程主题 | 题量 |
| :---: | :--- | :--- | :--- | :---: |
| 01 | `m1-quotes` | 模块 1：Shell 核心语法 | 单引号 vs 双引号与变量（含参数展开/默认值/算术） | 14 |
| 02 | `m1-redirect-pipe` | 模块 1：Shell 核心语法 | 重定向 (`>` / `>>` / `2>&1` / `&>`)、Here-Doc 与管道 (`\|` / `tee`) | 14 |
| 03 | `m1-exit-codes` | 模块 1：Shell 核心语法 | 退出码 `$?` 与条件执行 (`&&` / `\|\|` / `!` / `;`) | 14 |
| 04 | `m2-grep` | 模块 2：文件查找与文本三剑客 | `grep` 日志检索、正则、上下文 (`-A`/`-B`) 与递归定位 | 14 |
| 05 | `m2-sort-uniq` | 模块 2：文件查找与文本三剑客 | `cut` / `sort` / `uniq` 访问排行、UV 统计与数值排序 | 14 |
| 06 | `m2-sed` | 模块 2：文件查找与文本三剑客 | `sed` 高频配置替换、自定义分隔符、按行截取与原地编辑 | 14 |
| 07 | `m2-awk` | 模块 2：文件查找与文本三剑客 | `awk` 按列提取、数值筛选、求和均值与状态码分组计数 | 14 |
| 08 | `m2-find` | 模块 2：文件查找与文本三剑客 | `find` 按类型/深度/名称查找与 `-exec` 安全处理带空格文件 | 14 |
| 09 | `m3-script-args` | 模块 3：日常 Bash 脚本编程 | 脚本参数 (`$1`/`$#`/`"$@"`/`shift`) 与 `[[ ... ]]` 判断 | 14 |
| 10 | `m3-loops-safety` | 模块 3：日常 Bash 脚本编程 | 安全循环 (`for` / `while IFS= read -r`) 与 `set -euo pipefail` | 14 |
| 11 | `m3-functions-debug` | 模块 3：日常 Bash 脚本编程 | 函数、`local` 变量、`trap` 清理与 `bash -x` 调试 | 14 |
| 12 | `m4-process-port` | 模块 4：日常进程与系统排查 | 进程 (`ps`/`pgrep`/`/proc`) 与监听端口 (`ss`) 排查 | 14 |
| 13 | `m4-disk-mem` | 模块 4：日常进程与系统排查 | 磁盘空间 (`df -h` / `du -sh`)、负载与内存 (`free -h`) 排查 | 14 |
| 14 | `m5-tar-backup` | 模块 5：运维自动化与数据工具 | `tar` 打包压缩、目录排除、清单校验与归档还原 | 14 |
| 15 | `m5-json-jq` | 模块 5：运维自动化与数据工具 | 接口调试 (`curl`) 与 JSON 提取 (`jq` / `python3` 兼容) | 14 |
| 16 | `m6-perm-links` | 模块 6：中级核心补强 | 权限、`umask` 与软硬链接 (`chmod` / `stat` / `ln -s`) | 10 |
| 17 | `m6-env-bashrc` | 模块 6：中级核心补强 | 环境变量、`PATH` 与 Shell 配置 (`export` / `env` / `.bashrc`) | 10 |
| 18 | `m6-diff-xargs` | 模块 6：中级核心补强 | 文本对比与批量并行管道 (`diff -u` / `tr` / `paste` / `xargs -0 -P`) | 10 |
| 19 | `m6-rsync-cron` | 模块 6：中级核心补强 | `rsync` 增量同步与定时任务实战 | 10 |

### 🟣 高级篇（Advanced Track · 8 课 · 80 题）

| 课序号 | 课程 ID | 所属模块 | 课程主题 | 题量 |
| :---: | :--- | :--- | :--- | :---: |
| 01 | `a1-expansion-subshell` | 底层执行与流控制 | Bash 展开顺序、Subshell 与进程替换 (`$BASHPID`, `< <(...)`) | 10 |
| 02 | `a2-fd-fifo` | 底层执行与流控制 | 高级文件描述符 FD 与命名管道 (`exec 3>`, `mkfifo`) | 10 |
| 03 | `a3-awk-join` | 高级文本工程 | `gawk` 关联数组与多文件 `NR==FNR` Join | 10 |
| 04 | `a4-sed-multiline` | 高级文本工程 | `sed` 多行模式与复杂文本清洗 (`N` / `D` / 地址范围 / 分组回溯) | 10 |
| 05 | `a5-prod-scripting` | 生产级工程化 | 生产脚本工程化 (`set -Eeuo pipefail` 盲区、`trap` 清理、原子写入) | 10 |
| 06 | `a6-flock-concurrency` | 生产级工程化 | 并发控制与 `flock` 文件锁防重入 | 10 |
| 07 | `a7-safe-cli-security` | 安全与可观测性 | 现代长选项参数解析与防命令注入实战 (`--`, `printf '%q'`, 白名单) | 10 |
| 08 | `a8-proc-profiling` | 安全与可观测性 | `/proc` 深度排障与脚本性能剖析 (`PS4` / `BASH_XTRACEFD` / `EPOCHREALTIME`) | 10 |

> **总计**：**3 个学习阶段 · 35 门课程 · 410 道自动判题练习**（全部通过 CI 端到端自动化验证）。

---

## 🏗️ 项目架构与目录结构

```text
shell-playground/
├── server.py                      # 零依赖 Python 3 异步 HTTP + RFC 6455 WebSocket + PTY 服务
├── scripts/
│   └── init_lab_data.sh           # 幂等初始化 ~/lab/ 实验数据集
├── data/
│   ├── lessons_beginner.json      # 🟢 入门篇（8 课 · 80 题）
│   ├── lessons_part1.json         # 🔵 中级篇 模块 1–2（8 课）
│   ├── lessons_part2.json         # 🔵 中级篇 模块 3–5（7 课）
│   ├── lessons_intermediate_extra.json # 🔵 中级篇 模块 6 补强（4 课 · 40 题）
│   ├── extra_exercises_*.json     # 🔵 中级篇扩展题库（server.py 自动按 lesson_id 合并）
│   ├── lessons_advanced_part1.json # 🟣 高级篇 上半（4 课 · 40 题）
│   └── lessons_advanced_part2.json # 🟣 高级篇 下半（4 课 · 40 题）
├── web/
│   ├── index.html                 # 暗色 IDE 三栏布局 + 三阶切换器（100% 本地静态资源）
│   ├── styles.css                 # 响应式样式与难度/阶段进度胶囊
│   ├── app.js                     # 三阶课程渲染、WebSocket 终端交互与判题逻辑
│   └── vendor/                    # 本地内置 xterm.js + xterm.css + addon-fit.js（零 CDN）
├── tests/
│   └── test_all_exercises.py      # 端到端 CI 自动化测试（验证 410/410 全部通过）
├── Dockerfile                     # Ubuntu 24.04 非 root 沙箱镜像
├── docker-compose.yml             # 一键编排（含 init: true 防僵尸进程）
├── .devcontainer/
│   └── devcontainer.json          # GitHub Codespaces / VS Code Dev Containers 配置
├── .github/workflows/
│   ├── ci.yml                     # PR / Push 自动运行 410 题测试与 Docker 冒烟检查
│   └── docker.yml                 # 自动构建并推送多架构镜像到 GHCR
├── start.sh                       # Linux / WSL2 启动脚本
└── start.ps1                      # Windows PowerShell 启动脚本（自动定位路径）
```

---

## 🤝 参与贡献

欢迎提交 Issue 或 Pull Request 来补充更多有趣的实战题目！

无需修改核心课程文件，只需在 `data/` 目录下新增或扩展 `extra_exercises_<topic>.json`，按既有 Schema 编写题目，然后运行端到端测试确保全量通过：

```bash
python3 tests/test_all_exercises.py
```

详细规范（JSON Schema、文件命名隔离规则、LF 行尾要求等）请参阅 **[CONTRIBUTING.md](./CONTRIBUTING.md)**。

---

## 📄 开源协议

本项目基于 [MIT License](./LICENSE) 开源。
