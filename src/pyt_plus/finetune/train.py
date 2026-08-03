"""LoRA 微调训练脚本。

关键设计（教学要点）：
1. 用 trl 的 SFTTrainer —— 它封装了「只计算 assistant 回答部分 loss」
   的细节（completion_only_loss），这是工具调用微调的核心技巧：
   我们不想让模型学 user 说了什么，只想让它学 assistant 怎么答。
2. LoRA 冻结基座、只训低秩旁路：1.5B 模型在 M 系列 Mac 上也能训。
3. 超参全部来自 YAML，脚本本身不写死任何数字。

运行：uv run python -m pyt_plus.finetune.train --config src/pyt_plus/finetune/configs/qlora_qwen1.5b.yaml
"""
import argparse

import yaml


def main() -> None:
    parser = argparse.ArgumentParser(description="LoRA 微调（工具调用 SFT）")
    parser.add_argument("--config", required=True, help="YAML 配置路径")
    args = parser.parse_args()
    cfg = yaml.safe_load(open(args.config, encoding="utf-8"))

    # 延迟 import：让 --help 也能在未装训练依赖的机器上跑
    import torch
    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    tokenizer = AutoTokenizer.from_pretrained(cfg["base_model"])
    dtype = torch.float16 if torch.backends.mps.is_available() or torch.cuda.is_available() else torch.float32
    model = AutoModelForCausalLM.from_pretrained(cfg["base_model"], torch_dtype=dtype)

    lora_cfg = LoraConfig(
        r=cfg["lora"]["r"], lora_alpha=cfg["lora"]["alpha"],
        lora_dropout=cfg["lora"]["dropout"], target_modules=cfg["lora"]["target_modules"],
        task_type="CAUSAL_LM",
    )
    dataset = load_dataset("json", data_files=cfg["train_file"], split="train")

    t = cfg["training"]
    sft_cfg = SFTConfig(
        output_dir=cfg["output_dir"],
        num_train_epochs=t["epochs"],
        per_device_train_batch_size=t["batch_size"],
        gradient_accumulation_steps=t["grad_accum"],
        learning_rate=t["lr"],
        max_length=t["max_seq_len"],
        logging_steps=t["logging_steps"],
        save_strategy="epoch",
        report_to=[],
        # NOTE: brief 原含 use_mps_device=...，但新版 transformers（>=4.40 后）
        # 已移除该参数（MPS 设备会自动启用），故省略。详见任务报告。
    )
    trainer = SFTTrainer(model=model, args=sft_cfg, train_dataset=dataset,
                         peft_config=lora_cfg, processing_class=tokenizer)
    trainer.train()
    trainer.save_model(cfg["output_dir"])
    tokenizer.save_pretrained(cfg["output_dir"])
    print(f"✅ adapter 已保存到 {cfg['output_dir']}")


if __name__ == "__main__":
    main()
