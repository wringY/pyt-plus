"""Planner：Plan-Execute 里的 Plan —— 先把任务拆成步骤清单再执行。"""
from pyt_plus.agent.llm.mock import MockLLM
from pyt_plus.agent.planner import Planner


def test_make_plan_parses_steps():
    llm = MockLLM(['{"steps": ["搜索资料", "写入文件"]}'])
    steps = Planner(llm).make_plan("整理 Python 资料", "技能说明书...")
    assert steps == ["搜索资料", "写入文件"]


def test_make_plan_fallback_on_bad_output():
    """规划失败不该让任务直接死 —— 退化成「单步计划」照样能跑。"""
    llm = MockLLM(["这不是 JSON"])
    steps = Planner(llm).make_plan("原任务", "技能说明书...")
    assert steps == ["原任务"]
