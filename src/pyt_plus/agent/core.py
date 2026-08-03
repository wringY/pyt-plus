"""Agent 核心：Plan-Execute + ReAct 循环。

这是整个项目的心脏，也是 Manus 类产品的最小内核：
    计划 → [思考 → 行动 → 观察] × N → 最终回答

设计上两个关键决策：
1. LLM 输出解析失败时，把错误喂回让它重试（self-healing），而不是直接判死。
2. 技能执行永不抛异常（见 registry.execute），错误即 observation。
"""
from .events import AgentEvent, EventCallback
from .llm.base import BaseLLM, Message
from .planner import Planner
from .protocol import SYSTEM_PROMPT_TEMPLATE, ProtocolError, parse_turn
from ..skills.registry import SkillRegistry

#: 协议解析失败时的回喂重试上限
MAX_PARSE_RETRIES = 3


class Agent:
    def __init__(
        self,
        llm: BaseLLM,
        registry: SkillRegistry,
        max_steps: int = 15,
        on_event: EventCallback | None = None,
    ) -> None:
        self._llm = llm
        self._registry = registry
        self._max_steps = max_steps
        self._emit_cb = on_event or (lambda e: None)

    def _emit(self, kind: str, **data) -> None:
        self._emit_cb(AgentEvent(kind=kind, data=data))

    def run(self, task: str) -> str:
        """执行任务，返回最终回答文本。"""
        skills_desc = self._registry.describe_for_prompt()

        # ---- Plan 阶段 ----
        plan = Planner(self._llm).make_plan(task, skills_desc)
        self._emit("plan", steps=plan)

        # ---- Execute 阶段：组装初始对话 ----
        system = SYSTEM_PROMPT_TEMPLATE.format(skills=skills_desc)
        plan_text = "\n".join(f"{i}. {s}" for i, s in enumerate(plan, 1))
        messages: list[Message] = [
            {"role": "system", "content": system},
            {"role": "user", "content": f"任务：{task}\n\n执行计划：\n{plan_text}"},
        ]

        for step in range(1, self._max_steps + 1):
            turn = self._generate_valid_turn(messages)
            if turn is None:
                self._emit("error", message=f"连续 {MAX_PARSE_RETRIES} 次输出不合协议，放弃")
                return "任务失败：模型持续输出不合协议的格式"

            self._emit("thought", text=turn.thought, step=step)
            messages.append({"role": "assistant", "content": turn.model_dump_json()})

            if turn.final_answer is not None:
                self._emit("final_answer", text=turn.final_answer)
                return turn.final_answer

            # ---- 调用技能，观察结果 ----
            action = turn.action
            self._emit("action", skill=action.skill, args=action.args, step=step)
            result = self._registry.execute(action.skill, action.args)
            observation = result.output if result.ok else f"错误：{result.error}"
            self._emit("observation", text=observation, ok=result.ok, step=step)
            messages.append({"role": "user", "content": f"技能执行结果：{observation}"})

        self._emit("error", message=f"达到步数上限 {self._max_steps}")
        return f"任务未完成：已达到步数上限 {self._max_steps}"

    def _generate_valid_turn(self, messages: list[Message]):
        """生成并解析一轮输出；解析失败则把错误喂回重试。

        每次解析失败都发出一个 error 事件（即便后续重试成功）——
        因为「协议出错」本身就是 Agent 执行过程中值得观测的事件，
        Web 面板与日志都应记录模型犯过的错，而非只在彻底放弃时才暴露。
        """
        for _ in range(MAX_PARSE_RETRIES):
            text = self._llm.generate(messages)
            try:
                return parse_turn(text)
            except ProtocolError as e:
                # self-healing：告诉模型错在哪，让它按协议重说一遍
                self._emit("error", message=f"协议解析失败：{e.reason}")
                messages.append({"role": "assistant", "content": text})
                messages.append({"role": "user", "content":
                                 f"你的输出不符合协议（{e.reason}）。"
                                 f"请只输出一个符合协议的 JSON 对象。"})
        return None
