# 01 · 整体架构

## 要解决什么问题

一个「能看懂」的 Agent 项目，最大障碍是分层不清：协议、循环、工具、模型、UI 混成一团，读代码像在迷宫里转。pyt-plus 的第一目标是**可教学**，所以架构必须先回答两个问题：

- 这堆代码分几层？谁依赖谁？
- 为什么是这个分法，而不是套一个现成框架？

## 设计决策与取舍

### 四层依赖图

单仓单包 `pyt_plus`，四个子包，依赖方向严格自上而下、不可逆：

```
web/        （FastAPI + WebSocket + 前端面板）
  ↑ 依赖
agent/      （ReAct 循环 / 协议 / 规划器 / LLM 适配层）
  ↑ 依赖
skills/     （注册表 / 加载器 / 内置技能）
finetune/   （读 skills 元数据合成数据 → 训练 → 模型挂回 agent）
```

`skills` 无内部依赖，是地基；`agent` 只依赖 `skills` 的接口；`finetune` 读 `skills` 元数据、产出的模型再喂给 `agent`；`web` 在最顶层组装一切。**禁止反向依赖**——`skills` 永远不知道有 Agent，更不知道有 Web。这条规则让每一层都能独立测试。

### 为什么不用 LangChain

设计文档把这条列为「学习重点」。LangChain 把 prompt 模板、链式调用、工具调用、记忆全包了，结果是：你看不见任何一步是怎么发生的。pyt-plus 反过来——`protocol.py` 用 pydantic 把协议写成显式 schema，`core.py` 的 `run()` 一个 for 循环就是 ReAct 全部，`loader.py` 用 `importlib` 三行实现动态加载。**手写的目的不是更优，是更可见**。代价是要自己处理重试、超时、错误回喂——但这些恰恰是 Agent 工程的核心难点，值得亲手写一遍。

### 事件流如何解耦 CLI 与 Web

`Agent.run()` 内部不 print、不 return 历史，只通过 `on_event` 回调发 `AgentEvent`（`src/pyt_plus/agent/events.py`）。六种合法事件类型在 `EVENT_KINDS` 里写死：

```python
EVENT_KINDS = ("plan", "thought", "action", "observation", "final_answer", "error")
```

于是 CLI 和 Web 只是「订阅事件」的两种姿势：

- **CLI**（`cli.py` 的 `_print_event`）：把事件渲染成带 emoji 的终端行。
- **Web**（`web/runner.py` 的 `on_event` 闭包）：把事件 `to_dict()` 后落库 + 推 WebSocket。

核心循环（`Agent.run`）对此完全无感。这种解耦的回报是：同一个 Agent，CLI 能跑、Web 能跑、测试里塞个 MockLLM 也能跑。

## 代码导览

| 关切点 | 文件 | 锚点 |
|---|---|---|
| 四层目录边界 | `src/pyt_plus/{skills,agent,finetune,web}/` | 包目录本身 |
| 事件类型契约 | `src/pyt_plus/agent/events.py:11` | `EVENT_KINDS` |
| Agent 只通过回调发事件 | `src/pyt_plus/agent/core.py:33` | `Agent._emit` |
| CLI 订阅事件 | `src/pyt_plus/cli.py:17` | `_print_event` |
| Web 订阅事件 | `src/pyt_plus/web/runner.py:60` | `on_event` 闭包 |
| 微调模型回灌 Agent | `src/pyt_plus/agent/llm/transformers_llm.py:23` | `PeftModel.from_pretrained` |

## 动手实验

1. 打开 `src/pyt_plus/agent/core.py`，找到 `Agent.run`。它没有 `print`，没有 `requests`，没有 `websocket`——确认核心循环对交付渠道一无所知。
2. 在 `cli.py` 的 `_print_event` 里加一行 `print("DEBUG", e.kind)`，再跑 `uv run pyt-plus run "计算 1+1" --llm mock`，观察事件顺序：`plan → thought → final_answer`（mock 大脑只演示到这）。
3. 验证依赖方向：在 `skills/registry.py` 顶部尝试加 `from pyt_plus.agent import Agent`，跑 `uv run pytest`——应触发循环 import 或测试失败。删掉它。这证明 `skills` 不依赖 `agent`。
4. 找到 `web/runner.py` 的 `_publish`，它是「事件 → 落库 → 编号 → 广播」的唯一通道。CLI 路径完全不经过它——这就是为什么 CLI 测试不需要数据库。
