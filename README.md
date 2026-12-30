<div align="center">

# Shell Playground

**开箱即用的交互式 Linux Shell 实战训练营 — 15 课 × 14 题 = 210 道自动判题练习，内置真实 Linux Bash PTY 终端**

[![CI Tests](https://img.shields.io/badge/exercises-210%2F210%20passing-22c55e?style=flat-square)](./tests/test_all_exercises.py)
[![Docker GHCR](https://img.shields.io/badge/docker-ghcr.io-2496ed?style=flat-square&logo=docker&logoColor=white)](./Dockerfile)
[![Zero Pip Deps](https://img.shields.io/badge/python-stdlib%20only-3776ab?style=flat-square&logo=python&logoColor=white)](./server.py)
[![Offline Ready](https://img.shields.io/badge/frontend-100%25%20offline-06b6d4?style=flat-square)](./web/)
[![License: MIT](https://img.shields.io/badge/license-MIT-f59e0b?style=flat-square)](./LICENSE)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/<OWNER>/shell-playground?quickstart=1)

> **Fork / 部署提示**：将本仓库推到你自己的 GitHub 后，请将本文件中的 `<OWNER>` 替换为你的 GitHub 用户名或组织名，以启用一键 Codespaces 按钮与 GHCR 镜像拉取。

</div>

---

## ✨ 核心特色

- **⚡ 切课自动注入环境，告别枯燥样板命令**
  传统教程每做一题都要自己先建目录、造日志、敲变量；在 Shell Playground 中，每次切换课程或题目，后端会自动把所需的测试文件与 Shell 变量注入到你的实时 Bash 会话中：
  ```bash
  # 传统练习：每次都要自己先手动敲初始化
  $ cd ~/lab && name="Alice Chen" && printf '%s\n' "$name"

  # Shell Playground：切到第 1 课自动就绪，直接上手核心命令！
  $ printf '%s\n' '$name'   # 单引号原样输出 -> $name
  $ printf '%s\n' "$name"   # 双引号安全展开 -> Alice Chen
  ```
- **🎯 15 课 × 14 题 = 210 道分级自动判题练习**
  覆盖中级工程师日常工作 80% 高频场景，每课包含 `入门` / `实战` / `进阶` 渐进式题目，点击 **「✓ 检查本题」** 即时获得真实 Shell 校验结果、提示与可一键运行的参考答案。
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
docker run --rm -p 8765:8765 ghcr.io/<OWNER>/shell-playground:latest
```

或使用源码本地构建并启动：

```bash
git clone https://github.com/<OWNER>/shell-playground.git
cd shell-playground
docker compose up -d
```

### 方式 2：GitHub Codespaces 零安装云端体验

点击顶部 **[Open in GitHub Codespaces](https://codespaces.new/<OWNER>/shell-playground?quickstart=1)** 按钮，云端容器会自动初始化实验数据、拉起 8765 端口服务并自动打开浏览器，无需在本地安装任何环境。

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

---

## 📚 完整课程与 210 题大纲

| 模块 | 课序号 | 课程 ID | 课程主题 | 题量 |
| :--- | :---: | :--- | :--- | :---: |
| **模块 1：Shell 核心语法** | 01 | `m1-quotes` | 单引号 vs 双引号与变量（含参数展开/默认值/算术） | 14 |
| **模块 1：Shell 核心语法** | 02 | `m1-redirect-pipe` | 重定向 (`>` / `>>` / `2>&1` / `&>`)、Here-Doc 与管道 (`\|` / `tee`) | 14 |
| **模块 1：Shell 核心语法** | 03 | `m1-exit-codes` | 退出码 `$?` 与条件执行 (`&&` / `\|\|` / `!` / `;`) | 14 |
| **模块 2：文件查找与文本三剑客** | 04 | `m2-grep` | `grep` 日志检索、正则、上下文 (`-A`/`-B`) 与递归定位 | 14 |
| **模块 2：文件查找与文本三剑客** | 05 | `m2-sort-uniq` | `cut` / `sort` / `uniq` 访问排行、UV 统计与数值排序 | 14 |
| **模块 2：文件查找与文本三剑客** | 06 | `m2-sed` | `sed` 高频配置替换、自定义分隔符、按行截取与原地编辑 | 14 |
| **模块 2：文件查找与文本三剑客** | 07 | `m2-awk` | `awk` 按列提取、数值筛选、求和均值与状态码分组计数 | 14 |
| **模块 2：文件查找与文本三剑客** | 08 | `m2-find` | `find` 按类型/深度/名称查找与 `-exec` 安全处理带空格文件 | 14 |
| **模块 3：日常 Bash 脚本编程** | 09 | `m3-script-args` | 脚本参数 (`$1`/`$#`/`"$@"`/`shift`) 与 `[[ ... ]]` 判断 | 14 |
| **模块 3：日常 Bash 脚本编程** | 10 | `m3-loops-safety` | 安全循环 (`for` / `while IFS= read -r`) 与 `set -euo pipefail` | 14 |
| **模块 3：日常 Bash 脚本编程** | 11 | `m3-functions-debug` | 函数、`local` 变量、`trap` 清理与 `bash -x` 调试 | 14 |
| **模块 4：日常进程与系统排查** | 12 | `m4-process-port` | 进程 (`ps`/`pgrep`/`/proc`) 与监听端口 (`ss`) 排查 | 14 |
| **模块 4：日常进程与系统排查** | 13 | `m4-disk-mem` | 磁盘空间 (`df -h` / `du -sh`)、负载与内存 (`free -h`) 排查 | 14 |
| **模块 5：运维自动化与数据工具** | 14 | `m5-tar-backup` | `tar` 打包压缩、目录排除、清单校验与归档还原 | 14 |
| **模块 5：运维自动化与数据工具** | 15 | `m5-json-jq` | 接口调试 (`curl`) 与 JSON 提取 (`jq` / `python3` 兼容) | 14 |
| **合计** | **15 课** | — | **入门 + 实战 + 进阶全覆盖，全部支持自动判题** | **210 题** |

---

## 🏗️ 项目架构与目录结构

```text
shell-playground/
├── server.py                      # 零依赖 Python 3 异步 HTTP + RFC 6455 WebSocket + PTY 服务
├── scripts/
│   └── init_lab_data.sh           # 幂等初始化 ~/shell-interactive-lab/ 实验数据集
├── data/
│   ├── lessons_part1.json         # 模块 1–2 基础课程与练习（第 1–8 课）
│   ├── lessons_part2.json         # 模块 3–5 基础课程与练习（第 9–15 课）
│   └── extra_exercises_*.json     # 扩展题库（server.py 启动/请求时自动按 lesson_id 合并）
├── web/
│   ├── index.html                 # 暗色 IDE 三栏布局（100% 本地静态资源）
│   ├── styles.css                 # 响应式样式与难度/进度胶囊
│   ├── app.js                     # 课程渲染、WebSocket 终端交互与判题逻辑
│   └── vendor/                    # 本地内置 xterm.js + xterm.css + addon-fit.js（零 CDN）
├── tests/
│   └── test_all_exercises.py      # 端到端 CI 自动化测试（验证 210/210 全部通过）
├── Dockerfile                     # Ubuntu 24.04 非 root 沙箱镜像
├── docker-compose.yml             # 一键编排（含 init: true 防僵尸进程）
├── .devcontainer/
│   └── devcontainer.json          # GitHub Codespaces / VS Code Dev Containers 配置
├── .github/workflows/
│   ├── ci.yml                     # PR / Push 自动运行 210 题测试与 Docker 冒烟检查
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
