"""SFT 数据合成测试。

闭环的核心：训练数据的 system prompt 与 assistant 协议 JSON
必须与线上 Agent 完全一致 —— 模型学的就是这套"课本"。
"""
import json

from pyt_plus.agent.protocol import SYSTEM_PROMPT_TEMPLATE, parse_turn
from pyt_plus.finetune.gen_data import generate_dataset


def test_dataset_items_are_chat_format():
    data = generate_dataset(n_per_template=2, seed=0)
    assert len(data) > 0
    for item in data:
        roles = [m["role"] for m in item["messages"]]
        assert roles[0] == "system" and roles[1] == "user"
        assert "assistant" in roles


def test_assistant_turns_are_valid_protocol():
    """每条 assistant 输出都必须能被线上解析器 parse —— 这是数据质量的硬标准。"""
    data = generate_dataset(n_per_template=2, seed=0)
    for item in data:
        for m in item["messages"]:
            if m["role"] == "assistant":
                parse_turn(m["content"])  # 不抛异常即通过


def test_system_prompt_matches_online():
    data = generate_dataset(n_per_template=1, seed=0)
    system = data[0]["messages"][0]["content"]
    assert system.startswith("你是一个通用任务执行 Agent")
    assert len(system) > len(SYSTEM_PROMPT_TEMPLATE)  # 技能说明书已填入


def test_deterministic_with_seed():
    assert generate_dataset(2, seed=7) == generate_dataset(2, seed=7)


def test_last_assistant_is_final_answer():
    data = generate_dataset(n_per_template=1, seed=0)
    for item in data:
        last = item["messages"][-1]
        assert last["role"] == "assistant"
        assert json.loads(last["content"]).get("final_answer")
