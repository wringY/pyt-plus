"""技能执行结果的统一封装。

为什么单独一个类型：Agent 循环里所有技能返回值都要喂回给 LLM，
统一成 (ok, output, error) 三元组后，拼 observation 的逻辑就不关心具体技能了。
"""
from dataclasses import dataclass


@dataclass
class SkillResult:
    ok: bool                # 执行是否成功
    output: str             # 成功时的输出（会作为 observation 喂回 LLM）
    error: str | None = None  # 失败时的错误描述（同样喂回 LLM 让它自我纠正）
