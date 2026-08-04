"""规划器：Manus 的 Plan-Execute 思想 —— 先出计划，再逐步执行。

教学要点：没有计划的 ReAct 容易「走一步看一步」走丢；
先让模型拆步骤，执行时把计划放在上下文里对照，长任务稳定性显著提升。
"""
import json

from .llm.base import BaseLLM

_PLAN_PROMPT = """把下面的任务拆成 2-5 个可执行步骤，只输出 JSON：{{"steps": ["步骤1", "步骤2", ...]}}

可用技能：
{skills}

任务：{task}"""


class Planner:
    def __init__(self, llm: BaseLLM) -> None:
        self._llm = llm

    def make_plan(self, task: str, skills_desc: str) -> list[str]:
        """生成步骤清单；任何失败都退化为 [task] —— 计划是优化项，不是必需品。"""
        prompt = _PLAN_PROMPT.format(skills=skills_desc, task=task)
        try:
            text = self._llm.generate([{"role": "user", "content": prompt}])
            data = json.loads(text[text.find("{"):text.rfind("}") + 1])
            steps = [str(s) for s in data["steps"]]
            return steps or [task]
        except Exception:
            return [task]
