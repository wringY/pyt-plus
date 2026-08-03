"""演示技能实现。"""
from pyt_plus.skills.result import SkillResult


def run(args: dict) -> SkillResult:
    return SkillResult(ok=True, output="demo-ok")
