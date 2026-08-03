"""OpenAI 兼容 API 实现 —— 同样适配 DeepSeek / 通义 / 月之暗面等兼容端点。

通过 base_url 切换服务商：
- DeepSeek:  https://api.deepseek.com
- OpenAI:    默认（不传 base_url）
API Key 从环境变量 OPENAI_API_KEY 读（DeepSeek 也沿用这个变量名，少一个配置项）。
"""
import os

from openai import OpenAI

from .base import BaseLLM, Message


class OpenAILLM(BaseLLM):
    def __init__(self, model: str = "deepseek-chat",
                 base_url: str | None = None, api_key: str | None = None) -> None:
        self.name = f"openai:{model}"
        self._model = model
        # 没有显式 key 时给占位符：让构造不抛错（openai SDK 2.x 强制要求凭据），
        # 真正发起请求时若 key 无效才会报 401——保持 lazy 与测试友好。
        key = api_key or os.environ.get("OPENAI_API_KEY") or "placeholder"
        self._client = OpenAI(
            base_url=base_url or os.environ.get("OPENAI_BASE_URL"),
            api_key=key,
        )

    def generate(self, messages: list[Message]) -> str:
        resp = self._client.chat.completions.create(
            model=self._model, messages=messages, temperature=0)
        return resp.choices[0].message.content or ""
