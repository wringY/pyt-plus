"""file_ops 技能：限定工作目录的文件读写。

教学要点：给 LLM 文件能力时，路径逃逸（../../etc/passwd）是第一大风险。
防御方式是把用户路径 resolve 后检查它仍在工作目录之下。
"""
import os
from pathlib import Path

from pyt_plus.skills.result import SkillResult


def _workdir() -> Path:
    d = Path(os.environ.get("PYT_PLUS_WORKDIR", "workspace")).resolve()
    d.mkdir(parents=True, exist_ok=True)
    return d


def _safe_path(rel: str) -> Path:
    """把相对路径解析为绝对路径，并确认它没有逃出工作目录。

    注意：不能用 str(p).startswith(str(workdir)) 做前缀检查——它会漏过兄弟
    目录前缀碰撞：工作目录为 /tmp/wp 时，../wp-evil/secret resolve 后是
    /tmp/wp-evil/secret，字符串前缀仍是 /tmp/wp，startswith 会错误放行。
    改用 is_relative_to 做路径语义比较，才能真正判定 p 是否落在 workdir 之内。
    """
    workdir = _workdir()
    p = (workdir / rel).resolve()
    if not p.is_relative_to(workdir):
        raise ValueError(f"路径 '{rel}' 越出了工作目录，已拒绝")
    return p


def run(args: dict) -> SkillResult:
    op = args.get("op")
    try:
        path = _safe_path(str(args.get("path", "")))
        if op == "write":
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(str(args.get("content", "")), encoding="utf-8")
            return SkillResult(ok=True, output=f"已写入 {path.name}（{len(args.get('content', ''))} 字符）")
        if op == "read":
            return SkillResult(ok=True, output=path.read_text(encoding="utf-8"))
        return SkillResult(ok=False, output="", error=f"未知 op: {op}，只支持 read/write")
    except Exception as e:
        return SkillResult(ok=False, output="", error=str(e))
