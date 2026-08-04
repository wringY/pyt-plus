# 00 · 前置知识：模型是什么，本地怎么跑

> 这份文档假设你**完全没接触过**大语言模型。读完你会理解：模型文件里装的到底是什么、
> 为什么 1.5B 模型要 3GB 内存、"下载模型"下载的是什么、Mac 上跑模型有哪几条路，
> 以及 pyt-plus 项目里每一行相关代码在干什么。

## 1. 先建立直觉：模型到底是什么

### 1.1 一个巨大的「概率计算器」

大语言模型（LLM）本质上只做一件事：**给定前面的文字，计算下一个词（token）最可能是什么**。

```
输入："中国的首都是"
模型计算：下一个 token 的概率分布
  "北京" → 97%
  "上海" → 1.2%
  "南京" → 0.5%
  ...
输出："北京"（然后把它接在输入后面，重复这个过程，一个词一个词往外蹦）
```

你看到的「模型在写文章/回答问题」，其实是这个单步预测循环了成百上千次的结果。

**Token（词元）**：模型不认识汉字或单词，它认识 token——把文本切碎后的最小单位。
大致上 1 个汉字 ≈ 1 个 token，1 个英文单词 ≈ 0.75 个 token。
`"计算 23*47"` 大约会被切成 `["计算", " 23", "*", "47"]` 这样的序列。

### 1.2 「参数」就是模型的全部知识

模型为什么知道"北京"概率最高？因为它内部有**几十亿个数字**（参数/权重），
这些数字在训练时被调整成了「能准确预测下一个词」的状态。

一个最常用的类比：

> 模型 ≈ 一个有几十亿个旋钮的巨型函数。
> 训练 = 把旋钮拧到合适的位置（花掉巨额算力和数据）。
> 推理 = 你转动输入，它吐出输出（旋钮不再动）。
> **下载模型 = 把这几十亿个旋钮的位置（一堆数字）拷到你电脑上。**

"1.5B 模型"的 B 是 Billion（十亿）——这个模型有 15 亿个参数（旋钮）。

### 1.3 参数量 → 文件大小 → 内存占用（最重要的换算）

每个参数就是一个浮点数，浮点数占多少字节取决于**精度**：

| 精度 | 每参数字节数 | 1.5B 模型大小 | 7B 模型大小 |
|---|---|---|---|
| fp32（32 位全精度） | 4 字节 | ~6 GB | ~28 GB |
| **fp16（16 位半精度）** | **2 字节** | **~3 GB** | ~14 GB |
| 4bit 量化 | 0.5 字节 | ~0.8 GB | ~4 GB |

记住这个公式：**模型文件大小 ≈ 参数量 × 每参数字节数**。
运行时的内存 ≈ 文件大小 + 少量工作空间。所以：

- 你 16GB 内存的 Mac：fp16 跑 1.5B-7B 没问题，4bit 量化能跑 13B
- 这也解释了项目的微调为什么选 1.5B——它是「真能在你机器上训练」的最大甜点位

## 2. 模型文件：下载的到底是什么

打开 HuggingFace 上任意一个模型页（比如 `Qwen/Qwen2.5-1.5B-Instruct`），你会看到这些文件：

```
Qwen2.5-1.5B-Instruct/
├── model.safetensors      ← 核心：15 亿个参数数字（~3GB）
├── config.json            ← 模型结构：多少层、隐藏维度多大
├── tokenizer.json         ← 分词器：文本 ↔ token 的换算表
├── tokenizer_config.json  ← 分词器配置
└── generation_config.json ← 默认生成参数（温度等）
```

**safetensors**：存权重的主流格式，安全（不会执行任意代码）且加载快（内存映射）。
**GGUF**：另一种格式，给 llama.cpp/Ollama 用的，内置量化支持——下面细说。

### 2.1 两个容易混淆的东西：Base 模型 vs Instruct 模型

- **Base（基座）模型**：只会「续写」。给它"1+1="，它可能续写"2。2+2=4。3+3=…"——它把自己当文本补全器。
- **Instruct（指令）模型**：在 Base 之上用「指令→回答」数据微调过，会**回答问题**而不是续写。给它"1+1="，它说"2"。

日常聊天、Agent 大脑都用 Instruct 版。pyt-plus 的微调也是以 Instruct 版为起点
（`Qwen2.5-1.5B-Instruct`），再教它 Agent 协议。

### 2.2 Chat Template：对话是怎么变成模型输入的

模型只接受「一串 token」，那多轮对话（system/user/assistant）怎么喂进去？
答案是每种模型有自己的**对话模板**，把消息列表拼成特定格式的字符串：

```
<|im_start|>system
你是一个通用任务执行 Agent...<|im_end|>
<|im_start|>user
计算 23*47<|im_end|>
<|im_start|>assistant
```

（这是 Qwen 系列的格式，别的模型记号不同。）

项目 `transformers_llm.py` 里的 `tokenizer.apply_chat_template(messages, ...)` 干的就是这件事。
**这就是为什么微调数据的格式必须和线上推理完全一致**——模型只在特定格式上学过怎么接话。

## 3. 推理时你在控制什么：三个常见参数

调用模型时经常见到这几个参数，用做菜类比：

| 参数 | 作用 | 类比 |
|---|---|---|
| `temperature` | 随机性。0 = 永远选概率最高的词；越大越野 | 厨师的自由发挥程度 |
| `max_new_tokens` | 最多生成多少个词 | 菜的份量上限 |
| `top_p` | 只在累计概率前 p% 的词里挑 | 只用最靠谱的食材 |

Agent 场景要**确定性强**（输出必须是合法 JSON），所以项目里三个 LLM 实现
统一 `temperature=0`（或 `do_sample=False`）。

## 4. 本地跑 vs 调 API：为什么要折腾本地

| | 云端 API（DeepSeek/OpenAI） | 本地运行 |
|---|---|---|
| 成本 | 按 token 计费 | 免费（电费） |
| 隐私 | 数据出机器 | 数据不出机器 |
| 模型能力 | 强（几百 B 参数） | 弱（你内存装得下的尺寸） |
| 网络 | 必须联网 | 完全离线 |
| **可微调性** | 受限/收费 | **随便玩** |

对**学习**而言，本地的价值无可替代：你能看到权重文件、能改每一层、能亲手微调。
这就是 pyt-plus 把本地模型作为主线的原因。

## 5. Mac 上跑模型的三条路（详解）

### 5.1 路线 A：Transformers + MPS（项目的 `local:` 大脑）

```
HuggingFace Hub（模型仓库）
      │  from_pretrained() 首次自动下载
      ▼
~/.cache/huggingface/hub/（本地缓存，下次离线直接用）
      │  model.to("mps")
      ▼
Mac GPU 上推理（Metal Performance Shaders）
```

**MPS** 是 PyTorch 给 Apple Silicon 准备的 GPU 后端。没有它，模型就在 CPU 上跑，
速度慢 5-10 倍。判断和启用的代码在 `src/pyt_plus/agent/llm/transformers_llm.py:21`：

```python
dtype = torch.float16 if torch.backends.mps.is_available() else torch.float32
```

含义：「有 MPS（说明是 Apple Silicon）就用半精度省内存，否则退回全精度」。

**这条路的最大优势：能挂 LoRA adapter**（微调产物），这是项目闭环的必要条件。

### 5.2 路线 B：Ollama（项目的 `ollama:` 大脑）

```bash
brew install ollama        # 装
ollama pull qwen2.5:1.5b   # 下载（自动选 GGUF 量化版，~1GB）
ollama serve               # 常驻服务，监听 localhost:11434
```

Ollama 帮你把「找模型→下载→量化→起服务」全包了，还自带 OpenAI 兼容 API。
项目的 `ollama_llm.py` 就是拿 openai SDK 直接连本地端口——**对代码来说，
调本地 Ollama 和调云端 DeepSeek 长得一模一样**，这就是适配层的意义。

**代价**：GGUF 量化模型不能挂 LoRA 微调（格式不兼容）。所以 Ollama 适合
「日常用」，不适合「学习微调」。

### 5.3 量化是什么（顺便搞懂 GGUF）

量化 = 把参数的精度砍低，换取体积和速度：

```
原始：  每个参数 fp16 存 → 3.14159265… 用 2 字节
4bit：  每 16 个参数共享一个缩放因子，每个参数只存 4 bit
        体积 ÷4，质量损失一点点（对 1.5B 小模型损失更明显）
```

直觉类比：**把无损 FLAC 转成 128kbps MP3**——文件小很多，仔细听有区别，日常够用。
`Q4_K_M` 这类 GGUF 文件名后缀就是不同的量化方案（4bit、不同的分组策略）。

### 5.4 Mac 的特殊性：统一内存

普通 PC：CPU 有内存（比如 32GB），显卡有显存（比如 12GB），模型必须整个塞进显存。
Apple Silicon：CPU 和 GPU **共享同一块内存**。

所以 Mac 上没有「显存不足」，只有「内存不足」——16GB 的 Mac，
扣掉系统和日常软件占用，大约有 10-12GB 能给模型，即 fp16 跑 7B 或 4bit 跑 13B。

## 6. 微调的前置概念（为 docs/04 打底）

### 6.1 三种让模型「变强」的方式，别混淆

| 方式 | 原理 | 何时用 |
|---|---|---|
| **Prompt 工程** | 把要求写进输入 | 成本零，先试这个 |
| **RAG**（检索增强） | 先查资料，把资料塞进输入 | 模型需要它没学过的知识 |
| **微调** | 真的去改模型的参数 | 要改**行为/格式/风格**（知识靠 RAG，行为靠微调） |

pyt-plus 微调的目标是后者：不是教模型新知识，而是教它**永远按 ReAct 协议输出 JSON**
——这是行为对齐，微调正是干这个的。

### 6.2 全量微调 vs LoRA

```
全量微调：15 亿个旋钮全部重新拧
  → 训练时要存 参数+梯度+优化器状态 ≈ 模型大小的 4-8 倍
  → 1.5B 模型要 20GB+ 内存，Mac 跑不动

LoRA：冻结所有原旋钮，只在旁边加一小排新旋钮（原参数的 1%）
  → 只训新旋钮，内存需求骤降
  → 产物是个几十 MB 的 adapter 文件，不是完整模型
  → 用的时候：基座模型 + adapter 叠加加载
```

形象地说：全量微调是**重新装修**，LoRA 是**贴墙纸**——
墙纸（adapter）随时可以撕下来换一张，而房子（基座）不动。

### 6.3 训练数据长什么样

监督微调（SFT）的数据就是「标准答案示范」。pyt-plus 里每条样本是一段对话：

```json
{"messages": [
  {"role": "system",    "content": "你是一个通用任务执行 Agent…（协议课本）"},
  {"role": "user",      "content": "任务：请计算：5 + 6 * 6 等于多少？"},
  {"role": "assistant", "content": "{\"thought\": \"…\", \"action\": {\"skill\": \"calculator\", …}}"},
  {"role": "user",      "content": "技能执行结果：41"},
  {"role": "assistant", "content": "{\"thought\": \"…\", \"final_answer\": \"5 + 6 * 6 = 41\"}"}
]}
```

训练 = 让模型反复看这些示范，把自己的输出往示范上调。
几百条高质量示范就足以教会一个小模型一种**格式**（教知识需要几百万条，教格式几百条就够）。

## 7. 把概念映射到 pyt-plus 的代码

| 概念 | 项目里的位置 |
|---|---|
| 模型下载/缓存 | `transformers_llm.py` 的 `from_pretrained()` |
| MPS 与半精度 | `transformers_llm.py:21` |
| Chat template | `transformers_llm.py` 的 `apply_chat_template` |
| temperature=0 | 三个 LLM 实现的 `generate()` |
| LoRA adapter 挂载 | `transformers_llm.py:23` 的 `PeftModel.from_pretrained` |
| Ollama = 本地 OpenAI 服务 | `ollama_llm.py`（base_url 指向 11434 端口） |
| SFT 训练数据 | `finetune/gen_data.py` 生成，样例见 `data/sft_train.jsonl` |
| LoRA 超参（r/alpha） | `finetune/configs/qlora_qwen1.5b.yaml` |

## 8. 动手实验（每步 5 分钟，建立肌肉记忆）

1. **看一眼模型文件**：访问 <https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct/tree/main>，
   找到 `model.safetensors`，核对它的体积是不是 ≈ 15 亿 × 2 字节。
2. **感受 token**：访问 <https://platform.deepseek.com/tokenizer>（或搜 "tokenizer online"），
   输入「计算 23*47 并写入 result.txt」，数一数被切成了几个 token。
3. **体验本地推理**（如果装了 Ollama）：`ollama pull qwen2.5:0.5b && ollama run qwen2.5:0.5b "你好"`，
   观察回答逐字蹦出——那就是 1.1 节说的单步预测循环。
4. **验证 MPS 是否可用**：
   `uv run --python cpython-3.11.15-macos-aarch64-none python -c "import torch; print(torch.backends.mps.is_available())"`，
   打印 `True` 说明你的 Mac 能用 GPU 跑模型。
5. **算一道题**：你机器的内存减去 8GB（系统+日常），剩下的 GB 数 ÷ 2，
   就是你 fp16 能跑的最大模型 B 数。你的 Mac 上限是多少？

## 9. 读完这里，接下来

- 想理解项目整体 → `docs/01-architecture.md`
- 想直接跑微调 → `docs/04-finetune.md`（现在里面的每个名词你都认识了）
- 想深入 LoRA 数学 → 搜 "LoRA: Low-Rank Adaptation" 原论文（读摘要和图 1 即可）

## 术语速查表

| 术语 | 一句话解释 |
|---|---|
| 参数 / 权重 | 模型内部的数字，知识的载体 |
| token | 文本被切碎后的最小单位 |
| 推理（inference） | 用模型生成输出（不训练） |
| 基座模型 | 只会续写的原始模型 |
| Instruct 模型 | 微调过、会回答问题的模型 |
| fp16 / 半精度 | 每个参数 2 字节，省一半内存 |
| 量化 | 把参数精度压到 8bit/4bit，体积剧减、质量略损 |
| safetensors | HuggingFace 系模型的权重文件格式 |
| GGUF | llama.cpp/Ollama 系的量化模型格式 |
| MPS | PyTorch 的 Apple Silicon GPU 后端 |
| SFT | 监督微调：用「标准答案」数据训模型 |
| LoRA | 只训 1% 参数的轻量微调方法，产物是 adapter |
| adapter | LoRA 的产物文件，需叠加在基座模型上用 |
| context window | 模型一次能看的最大 token 数（上下文长度） |
