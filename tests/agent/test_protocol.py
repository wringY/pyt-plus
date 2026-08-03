"""协议解析器测试：LLM 输出 -> AgentTurn。

解析器是 Agent 可靠性的命门：小模型输出经常不"干净"，
必须容忍 markdown 围栏、前后废话，并在彻底失败时给出可回喂的错误。
"""
import pytest

from pyt_plus.agent.protocol import ProtocolError, parse_turn


def test_parse_action_turn():
    text = '{"thought": "先算一下", "action": {"skill": "calculator", "args": {"expression": "1+1"}}}'
    turn = parse_turn(text)
    assert turn.thought == "先算一下"
    assert turn.action.skill == "calculator"
    assert turn.action.args == {"expression": "1+1"}
    assert turn.final_answer is None


def test_parse_final_answer_turn():
    turn = parse_turn('{"thought": "搞定了", "final_answer": "答案是 2"}')
    assert turn.final_answer == "答案是 2" and turn.action is None


def test_tolerates_markdown_fence_and_chatter():
    text = '好的，我来回答：\n```json\n{"thought": "t", "final_answer": "A"}\n```\n以上就是结果。'
    assert parse_turn(text).final_answer == "A"


def test_both_action_and_answer_rejected():
    """action 与 final_answer 互斥 —— 协议必须单一语义。"""
    with pytest.raises(ProtocolError):
        parse_turn('{"thought": "t", "action": {"skill": "s", "args": {}}, "final_answer": "x"}')


def test_garbage_raises_protocol_error_with_raw():
    with pytest.raises(ProtocolError) as exc_info:
        parse_turn("我完全没按格式来")
    assert "我完全没按格式来" in exc_info.value.raw
