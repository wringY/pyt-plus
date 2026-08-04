# 02 · 技能包系统

## 要解决什么问题

Agent 要能干活，就得调用工具。但工具怎么组织、怎么注册、怎么让 LLM 知道有这些工具？最常见的做法是把工具写成一个函数列表硬编码进 Agent——加一个工具就改一次 Agent 代码。pyt-plus 要解决的是：**加技能不改任何已有代码**。

## 设计决策与取舍

### SKILL.md 契约

每个技能是一个自包含目录，仿 Claude skills 的设计思想：

```
skills/builtin/calculator/
├── SKILL.md        # YAML frontmatter：name / description / args (JSON Schema)
└── handler.py      # def run(args: dict) -> SkillResult
```

`SKILL.md` 的 frontmatter 是给**两方**看的契约：

- 给 **LLM** 看：`description` 和 `args` schema 会被 `SkillRegistry.describe_for_prompt()` 渲染成系统提示的一部分，告诉模型「有什么工具、参数长什么样」。
- 给 **loader** 看：`name` 是注册键，`args` schema 让 LLM 的输出有据可循。

正文 markdown 是给人读的文档，运行时不参与。看 `calculator/SKILL.md`：

```yaml
---
name: calculator
description: 安全地计算数学表达式（加减乘除、幂、括号、math 模块常量如 pi）
args:
  type: object
  properties:
    expression: {type: string, description: 数学表达式，例如 "2 + 3 * 4"}
  required: [expression]
---
```

### loader 动态 import 原理

`SkillLoader._import_handler`（`src/pyt_plus/skills/loader.py:52`）用 `importlib` 三行就把任意目录变成可加载模块：

```python
spec = importlib.util.spec_from_file_location(path.parent.name, path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
return module.run
```

为什么不用插件框架：因为「扫描目录 → import 一个文件 → 取出 `run` 函数」就这么点事，三行 `importlib` 比任何框架都清楚。新技能只需把目录丢进来，loader 自动发现。

### 开放-封闭原则

`SkillRegistry.execute`（`registry.py:37`）有一个关键设计：**永不抛异常**。

```python
try:
    return spec.handler(args)
except Exception:
    return SkillResult(ok=False, output="",
                       error=f"技能执行异常：\n{traceback.format_exc(limit=3)}")
```

技能崩了不杀掉整个 Agent，而是把错误信息包成 `SkillResult` 喂回 LLM 当 observation——模型看到「技能执行异常」就能自我纠正。这是 ReAct 论文的核心思想：错误也是反馈。同时 `_load_one` 对损坏的 SKILL.md 也只警告不中断（`loader.py:39`），一个坏技能拖不垮整个系统。

这两点合起来就是开放-封闭：**对扩展开放**（丢目录即插），**对修改封闭**（加技能不改 Agent / Registry 一行），**对故障隔离**（坏技能 / 技能异常都不影响主循环）。

## 代码导览

| 关切点 | 文件 | 锚点 |
|---|---|---|
| SKILL.md frontmatter 解析 | `src/pyt_plus/skills/loader.py:43` | `_parse_skill_md` |
| handler 动态 import | `src/pyt_plus/skills/loader.py:52` | `_import_handler` |
| 给 LLM 的技能说明书 | `src/pyt_plus/skills/registry.py:49` | `describe_for_prompt` |
| 永不抛异常的 execute | `src/pyt_plus/skills/registry.py:37` | `SkillRegistry.execute` |
| 内置技能范本 | `src/pyt_plus/skills/builtin/calculator/handler.py` | AST 白名单求值 |
| 额外技能目录接入 | `src/pyt_plus/cli.py:48` | `--skills-dir` 参数 |

## 动手实验：写一个天气技能

1. 新建目录 `my_skills/weather/`，写 `SKILL.md` 与 `handler.py`（README 里有完整代码）。
2. 跑 `uv run pyt-plus run "北京天气如何" --llm ollama:qwen2.5:1.5b --skills-dir ./my_skills`，观察 action 事件里 skill 名是 `weather`。
3. 故意把 `handler.py` 里的函数名改成 `execute`（不是 `run`），重跑——loader 会报「模块没有 run 属性」并跳过，Agent 仍能用其他内置技能。这是故障隔离在起作用。
4. 故意让 `run` 抛 `raise RuntimeError("boom")`，重跑——observation 里会出现「技能执行异常」+ traceback，任务不崩，模型可能改调别的技能。验证「错误即 observation」。
5. 读 `describe_for_prompt` 的输出：在 `Agent.run` 第 38 行后加 `print(skills_desc)` 跑一次，看 LLM 实际收到的工具说明书长什么样。
