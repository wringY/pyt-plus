"""SkillRegistry 单元测试。"""
from pyt_plus.skills.registry import SkillRegistry, SkillSpec
from pyt_plus.skills.result import SkillResult


def _ok_handler(args: dict) -> SkillResult:
    return SkillResult(ok=True, output=f"echo:{args['text']}")


def _spec(name="echo"):
    return SkillSpec(
        name=name,
        description="原样回显 text 参数",
        args_schema={"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
        handler=_ok_handler,
    )


def test_register_and_execute():
    reg = SkillRegistry()
    reg.register(_spec())
    result = reg.execute("echo", {"text": "hi"})
    assert result.ok and result.output == "echo:hi"


def test_execute_unknown_skill_returns_error_not_raise():
    """未注册技能不抛异常 —— 错误要作为 observation 喂回 LLM 让它自我纠正。"""
    reg = SkillRegistry()
    result = reg.execute("nope", {})
    assert not result.ok and "nope" in result.error


def test_handler_exception_is_caught():
    def boom(args):
        raise ValueError("炸了")

    reg = SkillRegistry()
    reg.register(SkillSpec("boom", "会炸", {}, boom))
    result = reg.execute("boom", {})
    assert not result.ok and "炸了" in result.error


def test_describe_for_prompt_contains_name_and_desc():
    reg = SkillRegistry()
    reg.register(_spec())
    text = reg.describe_for_prompt()
    assert "echo" in text and "原样回显" in text
