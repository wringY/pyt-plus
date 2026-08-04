"""Agent 核心循环测试 —— 全程用 MockLLM，离线确定性。"""
from pyt_plus.agent.core import Agent
from pyt_plus.agent.llm.mock import MockLLM
from pyt_plus.skills.registry import SkillRegistry, SkillSpec
from pyt_plus.skills.result import SkillResult


def _registry():
    reg = SkillRegistry()
    reg.register(SkillSpec(
        name="calculator", description="算数", args_schema={},
        handler=lambda args: SkillResult(ok=True, output="42"),
    ))
    return reg


def test_full_loop_action_then_answer():
    """一轮调技能、一轮给答案：验证 计划→思考→行动→观察→回答 全链路。"""
    llm = MockLLM([
        '{"steps": ["算一下"]}',                                                # planner
        '{"thought": "需要算", "action": {"skill": "calculator", "args": {}}}',  # 第 1 轮
        '{"thought": "算完了", "final_answer": "42"}',                           # 第 2 轮
    ])
    events = []
    agent = Agent(llm, _registry(), on_event=events.append)
    answer = agent.run("6*7 等于几")
    assert answer == "42"
    kinds = [e.kind for e in events]
    assert kinds == ["plan", "thought", "action", "observation", "thought", "final_answer"]


def test_observation_fed_back_to_llm():
    """技能结果必须出现在下一轮的 messages 里（ReAct 的 Observation）。"""
    llm = MockLLM([
        '{"steps": ["s"]}',
        '{"thought": "t", "action": {"skill": "calculator", "args": {}}}',
        '{"thought": "t", "final_answer": "done"}',
    ])
    Agent(llm, _registry()).run("task")
    third_call_messages = llm.received[2]
    assert any("42" in m["content"] for m in third_call_messages)


def test_protocol_error_is_fed_back_and_retried():
    """解析失败 → 错误回喂 → 模型自我修正。"""
    llm = MockLLM([
        '{"steps": ["s"]}',
        "乱输出一通",
        '{"thought": "t", "final_answer": "self-fixed"}',
    ])
    events = []
    answer = Agent(llm, _registry(), on_event=events.append).run("task")
    assert answer == "self-fixed"
    assert any(e.kind == "error" for e in events)
    # 第三轮 messages 里应包含协议错误的反馈
    assert any("协议" in m["content"] or "格式" in m["content"] for m in llm.received[2])


def test_skill_error_becomes_observation():
    """技能失败不终止循环，错误作为 observation 让模型看到。"""
    reg = SkillRegistry()  # 空注册表：任何技能都"不存在"
    llm = MockLLM([
        '{"steps": ["s"]}',
        '{"thought": "t", "action": {"skill": "ghost", "args": {}}}',
        '{"thought": "t", "final_answer": "放弃"}',
    ])
    answer = Agent(llm, reg).run("task")
    assert answer == "放弃"
    assert any("不存在" in m["content"] for m in llm.received[2])


def test_max_steps_gives_up():
    llm = MockLLM(['{"steps": ["s"]}'] + [
        '{"thought": "t", "action": {"skill": "calculator", "args": {}}}'
    ] * 20)
    answer = Agent(llm, _registry(), max_steps=3).run("task")
    assert "上限" in answer
