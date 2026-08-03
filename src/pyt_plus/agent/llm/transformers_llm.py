"""本地 Transformers 推理：基座模型 + 可选 LoRA adapter。

这是微调模块的「出口」—— finetune/ 训出的 adapter 在这里挂载，
成为 Agent 的本地大脑。延迟 import 重量级库，
让不用本地模型的用户不必等 transformers/torch 加载。
"""
from .base import BaseLLM, Message

DEFAULT_BASE_MODEL = "Qwen/Qwen2.5-1.5B-Instruct"


class TransformersLLM(BaseLLM):
    def __init__(self, base_model: str = DEFAULT_BASE_MODEL,
                 adapter_path: str | None = None) -> None:
        self.name = f"local:{base_model}" + ("+lora" if adapter_path else "")
        # 延迟 import：torch/transformers 加载很慢，只在真正用时付出成本
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer

        self._tokenizer = AutoTokenizer.from_pretrained(base_model)
        dtype = torch.float16 if torch.backends.mps.is_available() or torch.cuda.is_available() else torch.float32
        self._model = AutoModelForCausalLM.from_pretrained(base_model, torch_dtype=dtype)
        if adapter_path:
            from peft import PeftModel
            self._model = PeftModel.from_pretrained(self._model, adapter_path)
        self._device = ("mps" if torch.backends.mps.is_available()
                        else "cuda" if torch.cuda.is_available() else "cpu")
        self._model.to(self._device).eval()

    def generate(self, messages: list[Message]) -> str:
        import torch

        # apply_chat_template 把 messages 渲染成模型训练时见过的格式 ——
        # 微调数据的模板必须与此一致，否则微调效果会打折扣
        prompt = self._tokenizer.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True)
        inputs = self._tokenizer(prompt, return_tensors="pt").to(self._device)
        with torch.no_grad():
            out = self._model.generate(**inputs, max_new_tokens=512, do_sample=False)
        new_tokens = out[0][inputs["input_ids"].shape[1]:]
        return self._tokenizer.decode(new_tokens, skip_special_tokens=True)
