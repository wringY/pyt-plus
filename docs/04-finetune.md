# 04 · 微调流水线

## 要解决什么问题

通用小模型（1.5B 量级）开箱不会按 ReAct 协议输出 JSON——它更可能给你一段散文。pyt-plus 的微调模块解决一个具体问题：**用最少标注，把一个 1.5B 模型教会「按协议说话 + 调对工具」**，然后把训出的模型挂回 Agent 当大脑，闭环成立。

## 设计决策与取舍

### 为什么工具调用微调能从小模型挤出协议能力

关键不在「让模型变聪明」，而在**收窄输出空间**。基座模型的输出空间是整个自然语言；微调后，给定系统提示（协议课本）+ 任务，模型被推向一个极小的子空间——只输出符合 schema 的 JSON。1.5B 参数足以学会这个窄分布，因为它本质是格式对齐，不是知识灌输。协议本身（`SYSTEM_PROMPT_TEMPLATE`）就是课本，微调是让模型把课本背进权重。

### 数据合成如何保证协议一致

`gen_data.py` 的核心 trick：**技能的 SKILL.md 已经声明了参数 schema，所以训练数据可以程序化合成，无需人工标注**。每条样本是一段多轮对话（`gen_data.py:26`）：

```
system(协议课本) → user(任务)
  → assistant(调技能 JSON) → user(observation) → assistant(final_answer JSON)
```

关键约束：assistant 的每一轮都是 `json.dumps({...})`，字段结构与 `protocol.py` 的 `AgentTurn` 完全一致。**训练数据即协议的 rehearsal（排练）**——模型在数据里见过的格式，就是它线上要输出的格式。`generate_dataset` 用固定 `seed=42` 保证可复现（论文级好习惯）。

### LoRA 原理一图流

```
基座权重 W（冻结，不训）
       ↑
   低秩旁路 ΔW = B·A   （A: r×n, B: n×r, r 远小于 n，只训 A/B）
       ↓
   输出 = W·x + (B·A)·x
```

LoRA 冻结基座、只训两个小矩阵的乘积。1.5B 模型全量训练要几十 GB 显存，LoRA 把可训参数压到 1% 以下，M 系列 Mac 16GB 内存也能跑。配置全在 YAML（`configs/qlora_qwen1.5b.yaml`）：`r=16, alpha=32`（常取 2r），`target_modules` 覆盖 attention 的 q/k/v/o 和 FFN 的 gate/up/down。

### completion-only loss

`train.py` 用 `trl.SFTTrainer`，它封装了「只计算 assistant 回答部分 loss」的细节。这是工具调用微调的核心技巧：**我们不想让模型学 user 说了什么，只想让它学 assistant 怎么答**。如果对整个序列算 loss，模型会花容量去模仿 user 的提问风格，反而稀释了协议学习。

### M 系列 Mac 训练实测建议

配置文件已为 M 系列 Mac 调好（`configs/qlora_qwen1.5b.yaml`）：

- `batch_size: 2` + `grad_accum: 8` → 等效 batch 16。内存吃紧时调小 batch、调大累积。
- MPS 后端：新版 transformers（>=4.40）已自动检测 MPS 并启用，**不需要**也不应再传 `use_mps_device` 参数（旧版有，新版已移除，传了会报错）。`train.py:42` 的 SFTConfig 因此省略该参数，`transformers_llm.py:21` 用 `torch.backends.mps.is_available()` 判断 dtype。
- `max_seq_len: 1024`：工具调用轨迹通常不长，1024 够用且省内存。
- 实测 M4 Pro：900 条 × 3 epochs（171 步）约 **95 分钟**（约 33 秒/步）。按数据量线性估算，250 条约 25-30 分钟——别信"十分钟"的说法，留出整段时间。

### eval 指标解读

`eval.py` 不看 BLEU/ROUGE，看**协议合格率**：测试集每条样本取 `system + 第一个 user`，让模型现场生成，再用 `parse_turn` 解析，能过就算合格（`eval.py:16`）。这对工具调用 Agent 才是第一指标——格式不对，回答再漂亮也没用。脚本会打印基座 vs 微调后两个合格率。预期：基座可能 0-30%（看模型），微调后通常 90%+。

**实测教训（2026-08 首轮训练）**：现代 1.5B Instruct 模型在明确 system prompt 下，基座单轮格式合格率也可能直接 100%——这个指标会**饱和**，区分不出微调效果。但把首轮（纯单步模板数据）训出的模型放进真实多步任务，它在最后一步把 `action` 和 `final_answer` 同时输出、违反互斥协议，重试 3 次都犯同一个错；而不微调的基座反而完成了任务。根因：**旧版数据的模板全是单步任务，模型没见过「两次 action 之后单独一轮 final_answer」的收尾示范**。这引出两条比格式合格率更有区分度的启示：

1. **数据模板的轨迹多样性 > 样本数量**——`_calc_then_write_sample` 多步模板就是为此加的；
2. **评估要测多轮轨迹与技能选择准确率**，单轮格式合格率只是底线。

这也提醒你：微调不是「数据越多越好」，而是「数据覆盖的行为分布越匹配线上场景越好」。

## 代码导览

| 关切点 | 文件 | 锚点 |
|---|---|---|
| 数据合成（协议一致） | `src/pyt_plus/finetune/gen_data.py:26` | `_calculator_sample` |
| 系统 prompt 复用协议课本 | `src/pyt_plus/finetune/gen_data.py:96` | `SYSTEM_PROMPT_TEMPLATE.format(...)` |
| LoRA 配置 | `src/pyt_plus/finetune/configs/qlora_qwen1.5b.yaml` | `lora:` 段 |
| SFTConfig（无 use_mps_device） | `src/pyt_plus/finetune/train.py:42` | `sft_cfg = SFTConfig(...)` |
| completion-only loss | `src/pyt_plus/finetune/train.py:55` | `SFTTrainer(...)` |
| 协议合格率评估 | `src/pyt_plus/finetune/eval.py:16` | `_format_ok_rate` |
| adapter 挂载回 Agent | `src/pyt_plus/agent/llm/transformers_llm.py:23` | `PeftModel.from_pretrained` |

## 动手实验

1. 跑 `uv run python -m pyt_plus.finetune.gen_data --n 5 --out data/`，打开 `data/sft_train.jsonl`，确认每条 assistant 消息都是合法 JSON 且字段符合 `AgentTurn`。用 `python -c "import json; print(json.dumps(json.loads(l)['messages'][2]['content']))"` 抽查一条。
2. 读 `train.py:42` 的 SFTConfig，确认没有 `use_mps_device`。然后 `uv run python -c "from trl import SFTConfig; import inspect; print('use_mps_device' in inspect.signature(SFTConfig).parameters)"` 验证新版已移除该参数。
3. 如果有 Mac/GPU，跑完整微调：`uv run python -m pyt_plus.finetune.train --config src/pyt_plus/finetune/configs/qlora_qwen1.5b.yaml`。没有就跳过，直接读 `train.py` 理解流程。
4. 训完后跑 `uv run python -m pyt_plus.finetune.eval --adapter data/adapter --test data/sft_test.jsonl`，对比两个合格率。
5. 把微调模型接回 Agent：`uv run pyt-plus run "计算 12+34" --llm local:data/adapter`。观察 thought/action/final_answer 事件——微调后的小模型应当能稳定输出协议 JSON。
6. 闭环验证：把 `gen_data.py:96` 的 `SYSTEM_PROMPT_TEMPLATE` 临时改成另一段文字，思考——为什么这会让微调效果失效？（因为训练数据的 system 与线上推理的 system 必须一致，协议课本变了模型就白学了。改回。）
