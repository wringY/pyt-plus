# 03 · Agent 内核

## 要解决什么问题

ReAct（Reason+Act）论文的核心思想很简单：让模型在「思考」和「行动」之间交替，把工具调用结果作为下一步思考的输入。但论文不告诉你三件事：协议怎么落地成可校验的 schema、模型输出格式错了怎么办、长任务怎么不跑飞。pyt-plus 的 `agent/` 子包就是来回答这三个问题的。

## 设计决策与取舍

### ReAct 论文思想 → JSON 协议设计

原版 ReAct 用自由文本（`Thought: ... Action: ...`）+ 正则解析。pyt-plus 把它 JSON 化（`src/pyt_plus/agent/protocol.py`）：每轮只输出一个 JSON 对象，二选一：

```json
{"thought": "...", "action": {"skill": "...", "args": {...}}}    // 调工具
{"thought": "...", "final_answer": "..."}                          // 任务完成
```

`AgentTurn` 用 pydantic 的 `model_validator` 强制 `action` 与 `final_answer` **互斥**（`protocol.py:36`）：

```python
@model_validator(mode="after")
def _exactly_one_branch(self):
    if (self.action is None) == (self.final_answer is None):
        raise ValueError("action 与 final_answer 必须且只能出现一个")
    return self
```

为什么 JSON 而非自由文本：**可校验、可重试、可微调**。pydantic 把「格式对不对」变成布尔判断；JSON 对象也是 SFT 数据的标准载荷，微调与推理用同一份 schema，闭环天然成立。代价是模型偶尔会套 ` ```json ` 围栏或加废话——`_extract_json` 用括号配对扫描而非正则来解决（`protocol.py:53`），比正则更鲁棒。

### Self-healing 重试

模型输出不合协议时，不直接判死，而是把错误原因喂回去让它重说（`core.py:76` 的 `_generate_valid_turn`）：

```python
except ProtocolError as e:
    self._emit("error", message=f"协议解析失败：{e.reason}")
    messages.append({"role": "assistant", "content": text})      # 它刚才说的
    messages.append({"role": "user", "content":
                     f"你的输出不符合协议（{e.reason}）。请只输出一个符合协议的 JSON 对象。"})
```

上限 3 次（`MAX_PARSE_RETRIES`），超了才放弃。关键细节：**每次解析失败都发 error 事件**，不只最后一次——因为「模型犯过错」本身就是值得观测的信息，Web 面板和日志都该记录。

### Planner 的作用

没有计划的 ReAct 容易「走一步看一步」走丢。`Planner.make_plan`（`planner.py:22`）先让 LLM 把任务拆 2-5 步，执行时把计划放在 user 消息里对照。但 planner 是**优化项不是必需品**——任何异常都退化成 `[task]`：

```python
except Exception:
    return [task]
```

这意味着没有 LLM（mock 大脑）也能跑通主循环，只是没有计划加持。这种「优雅降级」让测试和离线演示都简单。

### MockLLM 测试法

`MockLLM`（`llm/mock.py`）持有一段预录响应序列，每次 `generate` 弹出下一条。它让 ReAct 循环、协议解析、重试逻辑全部可离线单测——不联网、不加载模型、确定性。这是 48 个测试能秒级跑完的根本原因。

## 代码导览

| 关切点 | 文件 | 锚点 |
|---|---|---|
| 协议 schema + 互斥约束 | `src/pyt_plus/agent/protocol.py:31` | `AgentTurn._exactly_one_branch` |
| 系统提示模板（协议课本） | `src/pyt_plus/agent/protocol.py:14` | `SYSTEM_PROMPT_TEMPLATE` |
| 容错的 JSON 提取 | `src/pyt_plus/agent/protocol.py:53` | `_extract_json` |
| self-healing 重试 | `src/pyt_plus/agent/core.py:76` | `_generate_valid_turn` |
| ReAct 主循环 | `src/pyt_plus/agent/core.py:36` | `Agent.run` |
| 规划器优雅降级 | `src/pyt_plus/agent/planner.py:22` | `Planner.make_plan` |
| MockLLM | `src/pyt_plus/agent/llm/mock.py` | 预录响应序列 |

## 动手实验

1. 读 `protocol.py` 的 `_extract_json`，理解为什么用括号配对扫描而非正则。然后想：如果模型输出 `{"thought": "a}b", "final_answer": "x"}`，这个函数会不会被骗？（提示：看 `in_string` 状态机。）
2. 跑 `uv run pytest tests/agent -v`，看协议解析与重试的测试用例——尤其 `test_protocol` 里的畸形输入。
3. 在 `core.py:88` 的 `self._emit("error", ...)` 后加 `print("RETRY", e.reason)`，跑一个会让 mock 大脑输出非法 JSON 的场景（临时改 `_DEMO_RESPONSES`），观察重试链路。
4. 把 `MAX_PARSE_RETRIES` 改成 1，重跑测试——应当有重试相关测试失败，理解上限的边界作用。改回 3。
5. 读 `planner.py`，把 `make_plan` 里 `except Exception` 临时改成 `raise`，跑 `uv run pyt-plus run "x" --llm mock`——mock 大脑的 `_PLAN_PROMPT` 响应能被解析成 `{"steps": ["演示"]}`，所以不会触发异常分支。再换成 `--llm ollama:qwen2.5:1.5b`（不 pull 模型），观察 planner 如何降级为 `[task]`。
