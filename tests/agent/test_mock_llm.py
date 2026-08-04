"""MockLLM：测试 Agent 循环的必备工具 —— 预录响应，按序播放。"""
import pytest

from pyt_plus.agent.llm.mock import MockLLM


def test_replays_responses_in_order():
    llm = MockLLM(["第一轮", "第二轮"])
    assert llm.generate([{"role": "user", "content": "x"}]) == "第一轮"
    assert llm.generate([{"role": "user", "content": "x"}]) == "第二轮"


def test_exhausted_raises():
    llm = MockLLM([])
    with pytest.raises(IndexError):
        llm.generate([])


def test_records_received_messages():
    """测试里经常要断言「Agent 给 LLM 喂了什么 prompt」。"""
    llm = MockLLM(["a"])
    llm.generate([{"role": "user", "content": "你好"}])
    assert llm.received[0][0]["content"] == "你好"
