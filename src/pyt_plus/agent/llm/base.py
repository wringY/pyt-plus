"""LLM 抽象基类。

为什么值得抽象：Agent 核心只跟 generate(messages) -> str 打交道，
换大脑（本地微调模型 / Ollama / 云端 API）时核心循环一行不改。
"""
from abc import ABC, abstractmethod

# 消息格式与 OpenAI chat 格式对齐：{"role": ..., "content": ...}
Message = dict[str, str]


class BaseLLM(ABC):
    #: 大脑名字，用于 Web 面板的大脑切换器显示
    name: str = "base"

    @abstractmethod
    def generate(self, messages: list[Message]) -> str:
        """给定对话历史，返回模型的下一段文本输出。"""
