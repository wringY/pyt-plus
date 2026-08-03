"""LLM 工厂：一行字符串指定大脑。

spec 语法：
  mock                          测试用假大脑（内置两个演示响应）
  openai:<model>                OpenAI 兼容 API
  ollama:<model>                Ollama 本地
  local[:<adapter_path>]        Transformers 本地（可挂 LoRA adapter）
"""
from .base import BaseLLM
from .mock import MockLLM
from .ollama_llm import OllamaLLM
from .openai_llm import OpenAILLM
from .transformers_llm import DEFAULT_BASE_MODEL, TransformersLLM

_DEMO_RESPONSES = [
    '{"steps": ["演示"]}',
    '{"thought": "mock 大脑不能直接完成任务", "final_answer": '
    '"这是 mock 大脑的演示回答。请用 --llm 指定真实大脑（openai:/ollama:/local）。"}',
]


def create_llm(spec: str) -> BaseLLM:
    kind, _, rest = spec.partition(":")
    if kind == "mock":
        return MockLLM(list(_DEMO_RESPONSES))
    if kind == "openai":
        return OpenAILLM(model=rest or "deepseek-chat")
    if kind == "ollama":
        return OllamaLLM(model=rest or "qwen2.5:1.5b")
    if kind == "local":
        return TransformersLLM(adapter_path=rest or None)
    raise ValueError(f"未知的 LLM spec: {spec!r}（支持 mock/openai:/ollama:/local）")
