"""AgentEvent：Agent 对外的唯一状态出口（CLI 打印、WebSocket 推送都靠它）。"""
from pyt_plus.agent.events import EVENT_KINDS, AgentEvent


def test_event_kinds_match_spec():
    assert set(EVENT_KINDS) == {"plan", "thought", "action", "observation", "final_answer", "error"}


def test_event_to_dict_for_websocket():
    e = AgentEvent(kind="action", data={"skill": "calculator", "args": {"expression": "1+1"}})
    d = e.to_dict()
    assert d == {"kind": "action", "data": {"skill": "calculator", "args": {"expression": "1+1"}}}
