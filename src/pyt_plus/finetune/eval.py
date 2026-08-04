"""微调效果评估：工具调用格式正确率。

评估指标（教学要点）：对工具调用 Agent，第一指标不是 BLEU/ROUGE，
而是「输出能不能被协议解析器接受」+「调用的技能名对不对」。
这里对比基座 vs 基座+adapter 在同一批测试任务上的表现。

运行：uv run python -m pyt_plus.finetune.eval --adapter data/adapter --test data/sft_test.jsonl
"""
import argparse
import json

from ..agent.protocol import ProtocolError, parse_turn
from ..agent.llm.transformers_llm import DEFAULT_BASE_MODEL, TransformersLLM


def _format_ok_rate(llm: TransformersLLM, prompts: list[list[dict]]) -> float:
    ok = 0
    for messages in prompts:
        try:
            parse_turn(llm.generate(messages))
            ok += 1
        except (ProtocolError, Exception):  # noqa: BLE001 —— 评估时任何失败都算不合格
            pass
    return ok / max(len(prompts), 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="对比微调前后的协议合格率")
    parser.add_argument("--adapter", default=None, help="adapter 目录；不传则只评基座")
    parser.add_argument("--test", default="data/sft_test.jsonl")
    parser.add_argument("--base", default=DEFAULT_BASE_MODEL)
    args = parser.parse_args()

    # 取每条样本的「system + 第一个 user」作为测试 prompt（让模型现场发挥）
    prompts = []
    for line in open(args.test, encoding="utf-8"):
        msgs = json.loads(line)["messages"]
        prompts.append(msgs[:2])

    base = TransformersLLM(base_model=args.base)
    print(f"基座模型协议合格率: {_format_ok_rate(base, prompts):.0%}")

    if args.adapter:
        tuned = TransformersLLM(base_model=args.base, adapter_path=args.adapter)
        print(f"微调后协议合格率:   {_format_ok_rate(tuned, prompts):.0%}")


if __name__ == "__main__":
    main()
