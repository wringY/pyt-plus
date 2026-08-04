"""技能包子包：注册表、加载器与内置技能。"""
from pathlib import Path

# 内置技能目录：Agent 默认从这里加载技能
BUILTIN_SKILLS_DIR = Path(__file__).parent / "builtin"
