"""shell 技能：白名单命令执行。

教学要点：给 Agent 任意 shell 等于把机器交出去。
折中方案是白名单 —— 只允许一批只读/无害命令的首词。
"""
import shlex
import subprocess

from pyt_plus.skills.result import SkillResult

ALLOWED = {"ls", "cat", "echo", "pwd", "date", "which", "head", "tail", "wc", "grep", "find"}


def run(args: dict) -> SkillResult:
    command = str(args.get("command", ""))
    try:
        argv = shlex.split(command)
    except ValueError as e:
        return SkillResult(ok=False, output="", error=f"命令解析失败: {e}")
    if not argv or argv[0] not in ALLOWED:
        return SkillResult(ok=False, output="",
                           error=f"命令首词不在白名单内。白名单：{sorted(ALLOWED)}")
    try:
        proc = subprocess.run(argv, capture_output=True, text=True, timeout=10)
        out = (proc.stdout + proc.stderr).strip()
        return SkillResult(ok=proc.returncode == 0, output=out,
                           error=None if proc.returncode == 0 else f"退出码 {proc.returncode}")
    except subprocess.TimeoutExpired:
        return SkillResult(ok=False, output="", error="命令执行超时（10 秒上限）")
