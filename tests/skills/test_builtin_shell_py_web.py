"""内置技能 shell / python_exec / web_search 单元测试。"""
from unittest.mock import patch

from pyt_plus.skills import BUILTIN_SKILLS_DIR
from pyt_plus.skills.loader import SkillLoader


def _registry():
    return SkillLoader(BUILTIN_SKILLS_DIR).load_all()


def test_shell_whitelist_allows_echo():
    reg = _registry()
    result = reg.execute("shell", {"command": "echo hello"})
    assert result.ok and "hello" in result.output


def test_shell_blocks_non_whitelist():
    reg = _registry()
    result = reg.execute("shell", {"command": "rm -rf /"})
    assert not result.ok and "白名单" in result.error


def test_python_exec_prints():
    reg = _registry()
    result = reg.execute("python_exec", {"code": "print(6 * 7)"})
    assert result.ok and "42" in result.output


def test_python_exec_timeout():
    reg = _registry()
    result = reg.execute("python_exec", {"code": "while True: pass", "timeout": 1})
    assert not result.ok and "超时" in result.error


def test_web_search_formats_results():
    """web_search 要联网，测试里 mock 掉 ddgs。"""
    fake = [{"title": "Python 官网", "href": "https://python.org", "body": "Python language"}]
    with patch("ddgs.DDGS") as mock_cls:
        mock_cls.return_value.__enter__.return_value.text.return_value = fake
        reg = _registry()
        result = reg.execute("web_search", {"query": "python", "max_results": 1})
    assert result.ok and "python.org" in result.output
