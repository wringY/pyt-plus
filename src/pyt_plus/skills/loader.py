"""技能加载器：扫描目录，把「SKILL.md + handler.py」的技能目录注册进注册表。

设计仿 Claude skills：技能 = 一个自包含目录。新增技能只需丢一个目录进来，
不改任何已有代码（开放-封闭原则的最小实现）。
"""
import importlib.util
from pathlib import Path

import yaml

from .registry import SkillRegistry, SkillSpec
from .result import SkillResult  # noqa: F401  （handler.py 里会 import 它）


class SkillLoader:
    def __init__(self, *dirs: Path) -> None:
        self._dirs = [Path(d) for d in dirs]

    def load_all(self) -> SkillRegistry:
        registry = SkillRegistry()
        for d in self._dirs:
            if not d.is_dir():
                continue
            for skill_dir in sorted(d.iterdir()):
                if (skill_dir / "SKILL.md").exists():
                    self._load_one(skill_dir, registry)
        return registry

    def _load_one(self, skill_dir: Path, registry: SkillRegistry) -> None:
        try:
            meta = self._parse_skill_md(skill_dir / "SKILL.md")
            handler = self._import_handler(skill_dir / "handler.py")
            registry.register(SkillSpec(
                name=meta["name"],
                description=meta["description"],
                args_schema=meta.get("args", {}),
                handler=handler,
            ))
        except Exception as e:
            # 坏技能只警告不中断：一个目录写错不应该拖垮整个 Agent
            print(f"[skills] 跳过损坏的技能 {skill_dir}: {e}")

    @staticmethod
    def _parse_skill_md(path: Path) -> dict:
        """解析 YAML frontmatter（--- 之间的部分）。"""
        text = path.read_text(encoding="utf-8")
        parts = text.split("---", 2)
        if len(parts) < 3:
            raise ValueError("SKILL.md 缺少 YAML frontmatter")
        return yaml.safe_load(parts[1])

    @staticmethod
    def _import_handler(path: Path):
        """动态 import handler.py 并取出 run 函数。"""
        spec = importlib.util.spec_from_file_location(path.parent.name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module.run
