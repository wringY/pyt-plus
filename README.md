# pyt-plus

> 手写 Manus 式通用 Agent 学习项目：把 **技能包系统 × 模型微调 × 手写 Agent 内核** 串成一条完整链路。
>
> 目的不是造产品，而是把「一个 Agent 是怎么从零搭起来的」每一步都看清。

## 这是什么

一个以学习为目的的单仓项目。三个关键词构成闭环：

```
finetune/  →  从技能定义合成工具调用 SFT 数据 → LoRA 微调本地小模型
                ↓ 产出：会输出 ReAct 协议（思考 + 工具调用 JSON）的模型
agent/     →  手写 Manus 内核：规划 → 推理 → 工具调用 → 观察 → 循环
                ↓ 大脑可插拔：微调模型 / Ollama / OpenAI 系 API
skills/    →  技能包系统：每个技能一个目录（SKILL.md + Python 实现），动态发现加载
                ↓ 微调数据正是从这些技能定义自动生成的 —— 闭环
web/       →  FastAPI + WebSocket + 前端面板，可视化 Agent 执行流
```

闭环的关键：**finetune 从 skills 自动合成数据 → 训出的模型挂回 agent 当大脑**。读一遍 `src/pyt_plus/finetune/gen_data.py` 就能看清这条链路。

## 快速开始

需要 Python 3.11+ 与 [uv](https://docs.astral.sh/uv/)。

```bash
uv sync                                                    # 装依赖
uv run pyt-plus run "计算 23*47" --llm mock                # 离线跑通（mock 大脑）
uv run uvicorn pyt_plus.web.app:app                        # 启 Web 面板
# 浏览器打开 http://localhost:8000
```

`mock` 大脑内置两段预录响应，不联网、不加载模型，用来验证脚手架与事件流。要看真实推理，换下面三种大脑之一。

## 三种大脑怎么配

`create_llm(spec)` 用一行字符串指定大脑（`src/pyt_plus/agent/llm/factory.py`）：

| spec | 说明 | 准备 |
|---|---|---|
| `mock` | 离线演示，内置预录响应 | 无 |
| `openai:<model>` | OpenAI 兼容 API（含 DeepSeek） | 设环境变量 |
| `ollama:<model>` | Ollama 本地推理 | `ollama pull` |
| `local[:<adapter>]` | Transformers 本地（可挂 LoRA adapter） | 先微调 |

**DeepSeek（走 OpenAI 兼容协议）**：

```bash
export OPENAI_API_KEY=sk-xxx
export OPENAI_BASE_URL=https://api.deepseek.com/v1
uv run pyt-plus run "把『学 ReAct』写入文件 todo.txt" --llm openai:deepseek-chat
```

**Ollama**：

```bash
ollama pull qwen2.5:1.5b
uv run pyt-plus run "计算 sqrt(144) + 3" --llm ollama:qwen2.5:1.5b
```

**本地微调模型**：先走完下方「微调四步」，再用 `--llm local:data/adapter` 接入。

## 微调四步

```bash
# 1. 合成 SFT 数据（从技能定义自动生成 ReAct 轨迹）
uv run python -m pyt_plus.finetune.gen_data --n 50 --out data/

# 2. LoRA 微调（基座 Qwen2.5-1.5B-Instruct，M 系列 Mac 走 MPS）
uv run python -m pyt_plus.finetune.train \
    --config src/pyt_plus/finetune/configs/qlora_qwen1.5b.yaml

# 3. 评估协议合格率（微调前 vs 微调后）
uv run python -m pyt_plus.finetune.eval \
    --adapter data/adapter --test data/sft_test.jsonl

# 4. 把微调模型接回 Agent 当大脑
uv run pyt-plus run "计算 12+34" --llm local:data/adapter
```

详见 [docs/04-finetune.md](docs/04-finetune.md)。

## 写一个自定义技能

每个技能是一个目录，放进来即插即用，不改任何已有代码：

```
my_skills/weather/
├── SKILL.md      # 元数据：name / description / args (YAML frontmatter)
└── handler.py    # def run(args: dict) -> SkillResult
```

`SKILL.md`：

```yaml
---
name: weather
description: 查询某城市天气（演示用，返回固定值）
args:
  type: object
  properties:
    city: {type: string, description: 城市名}
  required: [city]
---
```

`handler.py`：

```python
from pyt_plus.skills.result import SkillResult

def run(args: dict) -> SkillResult:
    city = args.get("city", "未知")
    return SkillResult(ok=True, output=f"{city} 今天晴，22°C")
```

跑：

```bash
uv run pyt-plus run "北京天气如何" --llm ollama:qwen2.5:1.5b --skills-dir ./my_skills
```

加载原理见 [docs/02-skills-system.md](docs/02-skills-system.md)。

## 目录导览

```
pyt-plus/
├── pyproject.toml
├── README.md
├── docs/                         # 教学文档 + 设计文档
├── src/pyt_plus/
│   ├── agent/                    # Manus 内核
│   │   ├── core.py               # ReAct 循环 + self-healing 重试
│   │   ├── protocol.py           # pydantic 协议 schema + 解析器
│   │   ├── planner.py            # Plan-Execute 规划器
│   │   ├── events.py             # AgentEvent 事件流
│   │   └── llm/                  # 三大脑 + factory
│   ├── skills/                   # 技能包系统
│   │   ├── loader.py             # 动态 import handler
│   │   ├── registry.py           # 注册表（永不抛异常）
│   │   └── builtin/              # 5 个内置技能
│   ├── finetune/                 # 微调流水线
│   │   ├── gen_data.py           # 从技能定义合成 SFT 数据
│   │   ├── train.py              # LoRA 训练
│   │   ├── eval.py               # 协议合格率评估
│   │   └── configs/qlora_qwen1.5b.yaml
│   ├── web/                      # FastAPI + WebSocket + SQLite
│   │   ├── app.py / routes.py / ws.py / runner.py / store.py
│   │   └── static/index.html     # Vue3 CDN 无构建前端
│   └── cli.py                    # CLI 入口（与 Web 共用事件机制）
└── tests/                        # 48 个测试
```

## docs 索引

| 文档 | 主题 |
|---|---|
| [docs/00-prerequisites.md](docs/00-prerequisites.md) | **零基础前置**：模型是什么、参数与内存换算、Mac 本地跑模型三条路、LoRA 直觉 |
| [docs/01-architecture.md](docs/01-architecture.md) | 整体架构：四层依赖、为什么不用 LangChain、事件流解耦 CLI/Web |
| [docs/02-skills-system.md](docs/02-skills-system.md) | 技能包契约、loader 动态 import、开放-封闭原则 |
| [docs/03-agent-core.md](docs/03-agent-core.md) | ReAct 协议设计、self-healing 重试、Planner、MockLLM 测试法 |
| [docs/04-finetune.md](docs/04-finetune.md) | 数据合成、LoRA、completion-only loss、M 系列 Mac 训练建议 |
| [docs/05-web.md](docs/05-web.md) | FastAPI 结构、线程↔asyncio.Queue 桥、WebSocket 回放+seq 去重 |
| [docs/06-finetune-retro.md](docs/06-finetune-retro.md) | **微调实战复盘**：三轮真实实验、指标饱和陷阱、数据分布决定行为边界 |

设计文档：[docs/superpowers/specs/2026-08-03-pyt-plus-design.md](docs/superpowers/specs/2026-08-03-pyt-plus-design.md)

## 学习路径建议

按 `00 → 05` 顺序读，每篇都附「动手实验」（零基础从 00 开始，有基础可跳到 01）：

1. **架构** —— 先建立全局视图，理解四层依赖与事件流。
2. **技能系统** —— Agent 的「手」，最简单的扩展点，先在这里动手。
3. **Agent 内核** —— 项目心脏：ReAct 协议 + self-healing + Planner。
4. **微调** —— 闭环关键：数据从技能来，模型回 Agent 去。
5. **Web** —— 把前面三件事变成可点的产品形态。
6. **复盘** —— 三轮真实微调实验的坑与结论（跑过微调后再读最有共鸣）。

读完五篇，你应当能：解释 ReAct 协议为什么这样设计、自己加一个技能、跑通微调闭环、说清 WebSocket 回放为什么「先订阅后回放」。
