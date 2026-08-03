# pyt-plus 设计文档

> 手写 Manus 式通用 Agent 学习项目：Python 技能包系统 × 模型微调 × 手写 Agent 内核
>
> 日期：2026-08-03 ｜ 目的：**学习**

## 1. 项目定位

一个以学习为目的的单仓项目，把三个关键词串成一条完整链路：

```
finetune/  →  构造工具调用 SFT 数据 → LoRA 微调本地小模型
                ↓ 产出：会输出 ReAct 协议（思考 + 工具调用 JSON）的模型
agent/     →  手写 Manus 内核：规划 → 推理 → 工具调用 → 观察 → 循环
                ↓ 大脑可插拔：微调模型 / Ollama / OpenAI 系 API
skills/    →  技能包系统：每个技能一个目录（SKILL.md + Python 实现），动态发现加载
                ↓ 微调数据正是从这些技能定义自动生成的 —— 闭环
web/       →  FastAPI + WebSocket + 前端面板，可视化 Agent 执行流
```

**已确认的关键决策**：

| 决策点 | 结论 |
|---|---|
| 项目结构 | 统一整体（三模块闭环），非独立模块 |
| 模型方案 | 本地小模型（LoRA 可跑通全流程）+ API 适配层，两者都要 |
| 微调目标 | 工具调用 SFT（ReAct 格式数据），微调成果插回 Manus 当大脑 |
| 运行形态 | 完整 Web 应用（FastAPI 后端 + 前端面板，模拟 Manus 产品形态） |
| 仓库架构 | 单仓分层包（单 Python 包，四个分层子包） |

## 2. 技术栈

| 领域 | 选型 | 理由 |
|---|---|---|
| 语言 / 包管理 | Python 3.11+，`uv` | 现代、快，顺便学习新工具 |
| Agent 核心 | 零框架手写 + `pydantic` | 不用 LangChain 正是学习重点；pydantic 做 schema 校验 |
| LLM 适配层 | 抽象 `BaseLLM` + `TransformersLLM` / `OllamaLLM` / `OpenAILLM` | 大脑热切换 |
| 微调 | `transformers` + `peft`(LoRA/QLoRA) + `trl`(SFTTrainer) + `datasets` | 主流微调栈；基座 Qwen2.5-1.5B-Instruct（M 系列 Mac 可跑） |
| Web 后端 | FastAPI + WebSocket | 流式推送 Agent 执行过程 |
| 存储 | SQLite（SQLModel） | 零配置，任务记录持久化 |
| Web 前端 | 原生 HTML/JS + Vue3 CDN，无构建步骤 | 减少构建复杂度，聚焦学习主线 |
| 测试 | `pytest` + MockLLM | 核心循环可离线单测 |
| 文档 | README + `docs/` 教学系列 | 学习目的的第一公民 |

## 3. 分层架构

单仓单包（`pyt_plus`），四个子包，依赖方向严格自上而下：

| 层 | 职责 | 依赖 |
|---|---|---|
| `skills/` | 技能注册表、动态加载器、内置技能 | 无内部依赖 |
| `agent/` | Manus 内核：ReAct 循环、消息历史、规划器、LLM 抽象适配层 | 只依赖 `skills` 的接口 |
| `finetune/` | SFT 数据合成、LoRA 训练、评估、导出 | 读 `skills` 元数据 |
| `web/` | FastAPI 路由、WebSocket 流式推送、静态前端面板 | 依赖以上全部 |

## 4. 模块设计

### 4.1 `skills/` —— 技能包系统

每个技能是一个目录，仿 Claude skills 的设计思想：

```
skills/builtin/file_ops/
├── SKILL.md        # 元数据：名称、描述、参数 schema（YAML frontmatter）
└── handler.py      # 实现：def run(args: dict) -> SkillResult
```

- `SkillLoader`：扫描目录 → 解析 SKILL.md → 动态 import handler → 注册进 `SkillRegistry`
- `SkillRegistry` 向 Agent 暴露两件事：**给 LLM 看的工具描述**（生成 prompt）+ **可执行的 handler**
- 内置 5 个技能：
  - `file_ops` —— 读写文件（限定工作目录内）
  - `shell` —— 白名单命令执行
  - `python_exec` —— 子进程隔离执行 Python 代码（超时限制）
  - `web_search` —— DuckDuckGo 搜索（无需 API Key）
  - `calculator` —— 安全表达式求值
- 支持第三方技能目录：`pyt-plus --skills-dir ./my_skills`，放目录即插即用

### 4.2 `agent/` —— Manus 内核

- **协议**：手写 ReAct 变体。LLM 每轮输出以下二者之一：
  - `{"thought": "...", "action": {"skill": "...", "args": {...}}}`
  - `{"thought": "...", "final_answer": "..."}`
  由 pydantic 校验；解析失败时把错误信息喂回模型重试（上限 3 次）
- **循环**：`Agent.run(task)` → 拼 prompt（系统提示 + 技能描述 + 历史）→ LLM 生成 → 解析 → 调技能 → 观察结果入历史 → 循环，直到 `final_answer` 或步数上限
- **规划器**：收到任务先让 LLM 输出分步计划（Plan-Execute 思想），每轮对照计划推进
- **LLM 适配层**：`BaseLLM.generate(messages) -> str` 单方法抽象，三实现可热切换；微调模型加载方式 = 基座 + `peft` 挂载 LoRA adapter
- **事件流**：循环中每步发出 `AgentEvent`（plan / thought / action / observation / final_answer），Web 层订阅转发；CLI 与 Web 共用同一事件机制

### 4.3 `finetune/` —— 微调流水线（闭环关键）

四个脚本，各配一节教学文档：

1. `gen_data.py` —— **从技能注册表自动合成 SFT 数据**：模板化任务（"把 X 写入文件""计算 23*47"等）× 多轮 ReAct 轨迹，产出 JSONL
2. `train.py` —— LoRA/QLoRA 微调（`trl.SFTTrainer`），M 系列 Mac 走 MPS，配置全部走 YAML
3. `eval.py` —— 留出测试集，对比微调前后模型的工具调用格式正确率
4. `export.py` —— 合并 LoRA 权重导出，或保留 adapter 供 `TransformersLLM` 挂载

### 4.4 `web/` —— 产品形态

- FastAPI：
  - `POST /api/tasks` 创建任务
  - `GET /api/tasks` 任务列表
  - WebSocket `/ws/tasks/{id}` 推送 AgentEvent 流
  - `GET /api/llms` 可用大脑列表，`POST /api/llm/switch` 切换
- 前端单页（Vue3 CDN，无构建）：左侧任务列表；右侧 Manus 风格执行流 —— 计划卡片、思考气泡、工具调用卡片（可展开参数/结果）、最终回答；顶部大脑切换器
- 任务记录存 SQLite（轻量、零配置、顺便学 SQLAlchemy/SQLModel）

## 5. 数据流（一次任务的完整路径）

```
用户输入任务 → Web 层 → Agent.run()
  → Planner 生成计划            → [事件: plan]
  → 循环: LLM → 解析 action → Skill 执行 → observation
       每步 → [事件] → WebSocket → 前端气泡
  → final_answer → 任务完成，记录入 SQLite
```

## 6. 错误处理

| 场景 | 策略 |
|---|---|
| LLM 输出解析失败 | 错误信息回喂模型重试，上限 3 次后任务失败 |
| 技能执行异常 | 捕获后作为 observation 喂回，让模型自我纠正 |
| 死循环 / 跑飞 | 步数上限 + 单步超时兜底 |
| `shell` / `python_exec` 安全 | 命令白名单 + 子进程隔离 + 超时；`file_ops` 限定工作目录 |

## 7. 测试策略

- `MockLLM`（预录响应序列）单测：ReAct 循环、协议解析器、规划器、重试逻辑
- 技能注册表与加载器单测（含畸形 SKILL.md 的容错）
- 每个内置技能独立单测
- Web 层用 FastAPI `TestClient` 测 REST 端点
- 微调模块只测数据生成的格式正确性（训练过程本身不测）

## 8. 文档规划

- `README.md` —— 项目总览、快速开始、架构图
- `docs/01-architecture.md` —— 整体架构与分层讲解
- `docs/02-skills-system.md` —— 技能包系统原理与如何编写自定义技能
- `docs/03-agent-core.md` —— ReAct 协议、规划器、事件流详解
- `docs/04-finetune.md` —— 微调实战：数据合成 → 训练 → 评估 → 接入 Agent
- `docs/05-web.md` —— Web 层与前端面板说明
- 代码内：教学导向的中文注释（解释"为什么这么做"，不只是"做了什么"）

## 9. 目录结构（目标形态）

```
pyt-plus/
├── pyproject.toml
├── README.md
├── docs/                        # 教学文档 + 本设计文档
├── src/pyt_plus/
│   ├── agent/                   # Manus 内核
│   │   ├── core.py              # ReAct 循环
│   │   ├── planner.py           # 规划器
│   │   ├── protocol.py          # pydantic 协议 schema + 解析器
│   │   ├── events.py            # AgentEvent 事件流
│   │   └── llm/                 # LLM 适配层
│   │       ├── base.py
│   │       ├── transformers_llm.py
│   │       ├── ollama_llm.py
│   │       └── openai_llm.py
│   ├── skills/                  # 技能包系统
│   │   ├── loader.py
│   │   ├── registry.py
│   │   ├── result.py
│   │   └── builtin/             # 5 个内置技能（各一目录）
│   ├── finetune/                # 微调流水线
│   │   ├── gen_data.py
│   │   ├── train.py
│   │   ├── eval.py
│   │   ├── export.py
│   │   └── configs/
│   ├── web/                     # Web 层
│   │   ├── app.py
│   │   ├── routes.py
│   │   ├── ws.py
│   │   ├── store.py             # SQLite 任务记录
│   │   └── static/              # 前端单页
│   └── cli.py                   # CLI 入口（与 Web 共用事件机制）
└── tests/
```
