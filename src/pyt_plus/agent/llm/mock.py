"""MockLLM：按序播放预录响应的假大脑。

Agent 循环的单元测试全靠它 —— 把「LLM 会说什么」变成测试输入，
从而可以离线、确定性地测试循环逻辑（重试、解析、技能调用）。
"""
from .base import BaseLLM, Message


class MockLLM(BaseLLM):
    name = "mock"

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        #: 记录收到的所有 messages，方便测试断言 prompt 内容
        self.received: list[list[Message]] = []

    def generate(self, messages: list[Message]) -> str:
        self.received.append(messages)
        if not self._responses:
            raise IndexError("MockLLM 的预录响应已播完")
        return self._responses.pop(0)
