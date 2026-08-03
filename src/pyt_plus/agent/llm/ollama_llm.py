"""Ollama 本地推理实现 —— 复用 OpenAI 兼容端点，零额外依赖。

Ollama 自带 OpenAI 兼容 API（http://localhost:11434/v1），
所以这里直接用 openai SDK 指向本地端口即可。api_key 任意值占位。
"""
from openai import OpenAI

from .base import BaseLLM, Message


class OllamaLLM(BaseLLM):
    def __init__(self, model: str = "qwen2.5:1.5b",
                 base_url: str = "http://localhost:11434/v1") -> None:
        self.name = f"ollama:{model}"
        self._model = model
        self._client = OpenAI(base_url=base_url, api_key="ollama")

    def generate(self, messages: list[Message]) -> str:
        resp = self._client.chat.completions.create(
            model=self._model, messages=messages, temperature=0)
        return resp.choices[0].message.content or ""
