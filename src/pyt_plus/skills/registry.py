"""技能注册表：Agent 与技能之间的唯一接口。

注册表对 Agent 暴露两样东西：
1. describe_for_prompt() —— 给 LLM 看的技能说明书（拼进系统提示）
2. execute() —— 真正执行技能，永不抛异常（异常一律包成 SkillResult 喂回）
"""
import json
import traceback
from dataclasses import dataclass
from typing import Callable

from .result import SkillResult


@dataclass
class SkillSpec:
    """一个技能的完整描述：元数据 + 可执行 handler。"""
    name: str
    description: str
    args_schema: dict                      # JSON Schema，给 LLM 看的参数说明
    handler: Callable[[dict], SkillResult]


class SkillRegistry:
    def __init__(self) -> None:
        self._skills: dict[str, SkillSpec] = {}

    def register(self, spec: SkillSpec) -> None:
        self._skills[spec.name] = spec

    def get(self, name: str) -> SkillSpec:
        return self._skills[name]

    def list(self) -> list[SkillSpec]:
        return list(self._skills.values())

    def execute(self, name: str, args: dict) -> SkillResult:
        """执行技能。设计上绝不抛异常 —— 错误信息对 LLM 是有价值的反馈。"""
        spec = self._skills.get(name)
        if spec is None:
            return SkillResult(ok=False, output="",
                               error=f"技能 '{name}' 不存在，可用技能：{sorted(self._skills)}")
        try:
            return spec.handler(args)
        except Exception:
            return SkillResult(ok=False, output="",
                               error=f"技能执行异常：\n{traceback.format_exc(limit=3)}")

    def describe_for_prompt(self) -> str:
        """把所有技能的说明书渲染成纯文本，拼进系统提示给 LLM 看。"""
        blocks = []
        for s in self._skills.values():
            schema = json.dumps(s.args_schema, ensure_ascii=False)
            blocks.append(f"- {s.name}: {s.description}\n  参数 JSON Schema: {schema}")
        return "\n".join(blocks)
