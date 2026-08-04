"""SkillLoader 单元测试：从目录发现技能。"""
from pathlib import Path

import pytest

from pyt_plus.skills.loader import SkillLoader

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_skill_from_directory():
    registry = SkillLoader(FIXTURES).load_all()
    spec = registry.get("demo")
    assert spec.description == "演示技能"
    result = registry.execute("demo", {})
    assert result.ok and result.output == "demo-ok"


def test_malformed_skill_md_is_skipped(tmp_path):
    """坏技能不拖垮整个加载过程，跳过即可。"""
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "SKILL.md").write_text("没有 frontmatter 的文件", encoding="utf-8")
    registry = SkillLoader(tmp_path).load_all()
    with pytest.raises(KeyError):
        registry.get("bad")
