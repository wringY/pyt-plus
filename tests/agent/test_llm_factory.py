"""LLM 工厂：把命令行/前端的字符串 spec 变成具体 LLM 实例。"""
from pyt_plus.agent.llm.factory import create_llm
from pyt_plus.agent.llm.mock import MockLLM


def test_create_mock():
    llm = create_llm("mock")
    assert isinstance(llm, MockLLM)


def test_openai_spec_parses_model():
    llm = create_llm("openai:deepseek-chat")
    assert llm.name == "openai:deepseek-chat"


def test_ollama_spec():
    llm = create_llm("ollama:qwen2.5:1.5b")
    assert llm.name == "ollama:qwen2.5:1.5b"


def test_unknown_spec_raises():
    import pytest
    with pytest.raises(ValueError, match="未知"):
        create_llm("alien:brain")
