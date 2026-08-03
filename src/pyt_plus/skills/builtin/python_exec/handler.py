"""python_exec 技能：子进程执行 Python 代码。

为什么用子进程而不是 exec()：子进程超时可以强杀（kill），
exec 一旦死循环整个 Agent 进程就跟着卡死。
"""
import subprocess
import sys

from pyt_plus.skills.result import SkillResult


def run(args: dict) -> SkillResult:
    code = str(args.get("code", ""))
    timeout = int(args.get("timeout", 5))
    try:
        proc = subprocess.run([sys.executable, "-c", code],
                              capture_output=True, text=True, timeout=timeout)
        out = (proc.stdout + proc.stderr).strip()
        return SkillResult(ok=proc.returncode == 0, output=out,
                           error=None if proc.returncode == 0 else f"退出码 {proc.returncode}")
    except subprocess.TimeoutExpired:
        return SkillResult(ok=False, output="", error=f"执行超时（{timeout} 秒上限）")
