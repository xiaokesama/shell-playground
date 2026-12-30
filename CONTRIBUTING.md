# Contributing to Shell Playground（贡献指南）

感谢你愿意为 **Shell Playground** 贡献新题目、文档改进或功能优化！本文档说明如何高效地向题库添加自动判题练习并通过完整 CI 验证。

---

## 1. 快速添加新练习（推荐方式）

`server.py` 会自动扫描并合并所有 `data/extra_exercises_*.json` 文件，因此你**无需修改** `lessons_part1.json` 或 `lessons_part2.json`。

### 1.1 JSON 文件格式

在 `data/` 目录下新建或编辑 `extra_exercises_<your_topic>.json`，顶层是一个以 `lesson_id` 为键的 JSON 对象，值为练习数组：

```json
{
  "m2-grep": [
    {
      "id": "m2-grep-15",
      "title": "6-10字简短题名",
      "difficulty": "实战",
      "prompt": "清晰描述任务，明确指定输出文件路径 ~/shell-interactive-lab/workspace/m2_g15.txt",
      "expected": "期望文件内容或格式说明",
      "hint": "友好的思路或关键参数提示",
      "solution": "可直接运行并通过 verify_cmd 的标准参考命令",
      "verify_cmd": "在 bash -lc 中运行的校验脚本：通过返回 0，失败打印明确原因并返回非 0",
      "setup_commands": []
    }
  ]
}
```

### 1.2 字段说明

| 字段 | 类型 | 必填 | 说明 |
| :--- | :--- | :---: | :--- |
| `id` | string | ✅ | 全局唯一 ID，推荐格式 `<lesson_id>-<序号>`（如 `m2-grep-15`） |
| `title` | string | ✅ | 简短中文题名，展示在题目详情与切换提示中 |
| `difficulty` | string | ✅ | 仅限 `"入门"` / `"实战"` / `"进阶"` 三档之一 |
| `prompt` | string | ✅ | 清晰的任务描述（支持行内 Markdown 代码与加粗） |
| `expected` | string | ✅ | 期望输出示例或验收标准 |
| `hint` | string | ✅ | 面向学习者的思路提示 |
| `solution` | string | ✅ | 可直接在终端运行并通过 `verify_cmd` 的参考命令 |
| `verify_cmd` | string | ✅ | 在独立 `bash -lc` 子进程中执行的判题命令 |
| `setup_commands` | string[] | ✅ | 切到本题时自动注入到终端的准备命令，不需要时写 `[]` |

---

## 2. 必须遵守的工程规范

1. **输出文件严格隔离（严禁互相覆盖）**
   - 每道题必须将产物写入 `~/shell-interactive-lab/workspace/` 下的**独立文件名**（例如 `m2_g15.txt`），不能与已有题目撞名。
   - 如果题目涉及原地修改配置文件（如 `sed -i`），请在 `setup_commands` 中从 `~/shell-interactive-lab/configs/` 复制出独立副本再编辑，切勿破坏源模板文件。
2. **判题命令须自包含且幂等**
   - `verify_cmd` 运行在全新的 `bash -lc` 子进程中，不会共享用户交互终端里的内存变量，因此必须通过校验 `workspace/` 中的文件或执行用户编写的脚本来判题。
   - 单题校验耗时应控制在 **2 秒以内**，避免依赖公网请求；涉及后台进程（如 `sleep`）时务必安全清理。
3. **脚本与配置文件保持纯 LF (`\n`) 行尾**
   - 所有 `.sh`、`.py`、`Dockerfile`、`docker-compose.yml`、`.github/workflows/*.yml` 必须使用 Unix LF 换行符（不要提交 CRLF `\r\n`）。
4. **保持 100% 离线可用**
   - 请勿在 `web/` 中引入任何外部 CDN 链接。

---

## 3. 提交前本地自检

在 Linux 或 WSL2 终端的仓库根目录下运行以下检查，全部通过后再发起 Pull Request：

```bash
# 1. 静态语法检查
python3 -m py_compile server.py
bash -n scripts/init_lab_data.sh start.sh

# 2. 运行全量端到端判题测试（验证所有课程与题目 100% 通过）
python3 tests/test_all_exercises.py
```

如果在 Docker 环境下测试，也可以顺手验证镜像构建：

```bash
docker build -t shell-playground:dev .
```

期待你的贡献！
