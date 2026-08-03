"""CLI 入口：pyt-plus run "任务" --llm ollama:qwen2.5:1.5b

CLI 与 Web 共用同一套 Agent 事件机制 ——
这里订阅事件并打印，Web 那里订阅事件推 WebSocket，核心循环无感知。
"""
import argparse
import json
from pathlib import Path

from .agent.core import Agent
from .agent.events import AgentEvent
from .agent.llm.factory import create_llm
from .skills import BUILTIN_SKILLS_DIR
from .skills.loader import SkillLoader


def _print_event(e: AgentEvent) -> None:
    """把事件渲染成终端可读的日志行。"""
    if e.kind == "plan":
        print("📋 计划：" + " → ".join(e.data["steps"]))
    elif e.kind == "thought":
        print(f"💭 [步骤 {e.data.get('step')}] {e.data['text']}")
    elif e.kind == "action":
        print(f"🔧 调用 {e.data['skill']}({json.dumps(e.data['args'], ensure_ascii=False)})")
    elif e.kind == "observation":
        mark = "👁 " if e.data.get("ok") else "⚠️ "
        print(f"{mark}{e.data['text'][:300]}")
    elif e.kind == "final_answer":
        print(f"✅ 最终回答：{e.data['text']}")
    elif e.kind == "error":
        print(f"❌ {e.data['message']}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="pyt-plus", description="手写 Manus 式通用 Agent")
    sub = parser.add_subparsers(dest="cmd", required=True)

    run_p = sub.add_parser("run", help="执行一个任务")
    run_p.add_argument("task", help="任务描述")
    run_p.add_argument("--llm", default="mock",
                       help="大脑 spec：mock / openai:<model> / ollama:<model> / local[:adapter]")
    run_p.add_argument("--skills-dir", type=Path, action="append", default=[],
                       help="额外技能目录（可多次指定）")
    run_p.add_argument("--max-steps", type=int, default=15)

    args = parser.parse_args()
    if args.cmd == "run":
        registry = SkillLoader(BUILTIN_SKILLS_DIR, *args.skills_dir).load_all()
        agent = Agent(create_llm(args.llm), registry,
                      max_steps=args.max_steps, on_event=_print_event)
        agent.run(args.task)


if __name__ == "__main__":
    main()
