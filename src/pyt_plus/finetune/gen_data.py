"""SFT 数据合成器：从技能定义自动生成工具调用训练数据。

思路（教学重点）：
1. 技能的 SKILL.md 已经声明了参数 schema —— 我们可以程序化地
   构造「合法任务 + 标准 ReAct 轨迹」，而不必人工标注。
2. 每条样本是一段多轮对话：system(协议课本) → user(任务)
   → assistant(调技能) → user(observation) → assistant(final_answer)。
3. 数据协议与线上 protocol.py 完全一致，训练即 rehearsal（排练）。

运行：uv run python -m pyt_plus.finetune.gen_data --n 200 --out data/
"""
import argparse
import json
import random
from pathlib import Path

from ..agent.protocol import SYSTEM_PROMPT_TEMPLATE
from ..skills import BUILTIN_SKILLS_DIR
from ..skills.loader import SkillLoader


def _calculator_sample(rng: random.Random, system: str, task_prefix: str) -> dict:
    a, b = rng.randint(2, 99), rng.randint(2, 99)
    expr, answer = f"{a} + {b} * {b}", a + b * b
    task = f"{task_prefix}{expr} 等于多少？"
    return {"messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": f"任务：{task}"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "这是数学计算，调用 calculator",
             "action": {"skill": "calculator", "args": {"expression": expr}}},
            ensure_ascii=False)},
        {"role": "user", "content": f"技能执行结果：{answer}"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "已得到计算结果", "final_answer": f"{expr} = {answer}"},
            ensure_ascii=False)},
    ]}


def _file_write_sample(rng: random.Random, system: str) -> dict:
    name = rng.choice(["todo.txt", "notes.txt", "idea.md"])
    content = rng.choice(["学习 ReAct 协议", "完成 LoRA 微调", "读论文三遍"])
    return {"messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": f"任务：把「{content}」写入文件 {name}"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "写文件，调用 file_ops 的 write",
             "action": {"skill": "file_ops",
                        "args": {"op": "write", "path": name, "content": content}}},
            ensure_ascii=False)},
        {"role": "user", "content": f"技能执行结果：已写入 {name}（{len(content)} 字符）"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "文件已写入", "final_answer": f"已把内容写入 {name}"},
            ensure_ascii=False)},
    ]}


def _web_search_sample(rng: random.Random, system: str) -> dict:
    topic = rng.choice(["Python GIL", "LoRA 微调", "ReAct 论文", "MPS 后端"])
    return {"messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": f"任务：搜索「{topic}」并告诉我第一个结果的标题"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "需要联网搜索，调用 web_search",
             "action": {"skill": "web_search", "args": {"query": topic, "max_results": 3}}},
            ensure_ascii=False)},
        {"role": "user", "content": f"技能执行结果：1. {topic} 详解\n   https://example.com\n   摘要……"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "拿到了搜索结果", "final_answer": f"第一个结果的标题是「{topic} 详解」"},
            ensure_ascii=False)},
    ]}


def _python_exec_sample(rng: random.Random, system: str) -> dict:
    n = rng.randint(5, 20)
    code = f"print(sum(range({n})))"
    answer = n * (n - 1) // 2
    return {"messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": f"任务：0 到 {n - 1} 的和是多少？用代码算"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "用 python_exec 跑代码计算",
             "action": {"skill": "python_exec", "args": {"code": code}}},
            ensure_ascii=False)},
        {"role": "user", "content": f"技能执行结果：{answer}"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "代码已给出结果", "final_answer": f"0 到 {n - 1} 的和是 {answer}"},
            ensure_ascii=False)},
    ]}


def _calc_then_write_sample(rng: random.Random, system: str) -> dict:
    """多步轨迹样本：calculator → file_ops → final_answer。

    为什么必须有这个模板（实测教训）：训练数据若全是单步任务，
    模型对「多步任务何时收尾」泛化失败——它会在最后一步把 action 和
    final_answer 同时输出（违反互斥协议）。教它收尾方式的唯一办法
    就是给它看「两次 action 之后，单独一轮只含 final_answer」的示范。
    """
    a, b = rng.randint(2, 99), rng.randint(2, 99)
    expr, answer = f"{a} + {b}", a + b
    name = rng.choice(["result.txt", "answer.txt", "calc.txt"])
    return {"messages": [
        {"role": "system", "content": system},
        {"role": "user", "content": f"任务：计算 {expr} 并把结果写入 {name}"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "先调用 calculator 算出结果",
             "action": {"skill": "calculator", "args": {"expression": expr}}},
            ensure_ascii=False)},
        {"role": "user", "content": f"技能执行结果：{answer}"},
        {"role": "assistant", "content": json.dumps(
            {"thought": "已得到结果，再调用 file_ops 写入文件",
             "action": {"skill": "file_ops",
                        "args": {"op": "write", "path": name, "content": str(answer)}}},
            ensure_ascii=False)},
        {"role": "user", "content": f"技能执行结果：已写入 {name}（{len(str(answer))} 字符）"},
        # 收尾轮：只有 final_answer，绝不再带 action —— 这是本轮数据想教的核心行为
        {"role": "assistant", "content": json.dumps(
            {"thought": "两步都已完成，任务结束",
             "final_answer": f"{expr} = {answer}，已写入 {name}"},
            ensure_ascii=False)},
    ]}


def generate_dataset(n_per_template: int = 50, seed: int = 42) -> list[dict]:
    """生成 SFT 数据集。seed 固定 → 数据可复现（论文级好习惯）。"""
    rng = random.Random(seed)
    registry = SkillLoader(BUILTIN_SKILLS_DIR).load_all()
    system = SYSTEM_PROMPT_TEMPLATE.format(skills=registry.describe_for_prompt())
    templates = [
        lambda: _calculator_sample(rng, system, "请计算："),
        lambda: _calculator_sample(rng, system, "帮我算一下 "),
        lambda: _file_write_sample(rng, system),
        lambda: _web_search_sample(rng, system),
        lambda: _python_exec_sample(rng, system),
        lambda: _calc_then_write_sample(rng, system),
    ]
    data = [t() for t in templates for _ in range(n_per_template)]
    rng.shuffle(data)
    return data


def main() -> None:
    parser = argparse.ArgumentParser(description="合成工具调用 SFT 数据")
    parser.add_argument("--n", type=int, default=50, help="每个模板的样本数")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out", type=Path, default=Path("data"))
    args = parser.parse_args()

    data = generate_dataset(args.n, args.seed)
    split = int(len(data) * 0.9)
    args.out.mkdir(parents=True, exist_ok=True)
    for name, chunk in [("sft_train.jsonl", data[:split]), ("sft_test.jsonl", data[split:])]:
        path = args.out / name
        path.write_text("\n".join(json.dumps(d, ensure_ascii=False) for d in chunk) + "\n",
                        encoding="utf-8")
        print(f"写出 {path}（{len(chunk)} 条）")


if __name__ == "__main__":
    main()
