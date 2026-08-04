"""导出脚本：把 LoRA adapter 合并进基座权重。

adapter（几十 MB）适合日常挂载使用；合并后的完整模型（几个 GB）
适合分发给不想装 peft 的环境，或转成 GGUF 给 Ollama 用。

运行：uv run python -m pyt_plus.finetune.export --adapter data/adapter --out data/merged
"""
import argparse

from ..agent.llm.transformers_llm import DEFAULT_BASE_MODEL


def main() -> None:
    parser = argparse.ArgumentParser(description="合并 LoRA 权重并导出完整模型")
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--out", default="data/merged")
    parser.add_argument("--base", default=DEFAULT_BASE_MODEL)
    args = parser.parse_args()

    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    base = AutoModelForCausalLM.from_pretrained(args.base, torch_dtype=torch.float32)
    merged = PeftModel.from_pretrained(base, args.adapter).merge_and_unload()
    merged.save_pretrained(args.out)
    AutoTokenizer.from_pretrained(args.base).save_pretrained(args.out)
    print(f"✅ 合并模型已导出到 {args.out}")


if __name__ == "__main__":
    main()
