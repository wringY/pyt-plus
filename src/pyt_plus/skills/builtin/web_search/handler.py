"""web_search 技能：DuckDuckGo 搜索。

把搜索结果格式化成紧凑文本喂回 LLM —— LLM 的上下文很贵，
只保留标题/链接/摘要三样，不要整页 HTML。
"""
from ddgs import DDGS

from pyt_plus.skills.result import SkillResult


def run(args: dict) -> SkillResult:
    query = str(args.get("query", ""))
    max_results = int(args.get("max_results", 5))
    try:
        with DDGS() as ddgs:
            hits = list(ddgs.text(query, max_results=max_results))
        if not hits:
            return SkillResult(ok=True, output="没有找到结果")
        lines = [f"{i}. {h['title']}\n   {h['href']}\n   {h['body']}"
                 for i, h in enumerate(hits, 1)]
        return SkillResult(ok=True, output="\n".join(lines))
    except Exception as e:
        return SkillResult(ok=False, output="", error=f"搜索失败: {e}")
