"""内置技能 calculator / file_ops 单元测试。"""
from pyt_plus.skills import BUILTIN_SKILLS_DIR
from pyt_plus.skills.loader import SkillLoader


def _registry():
    return SkillLoader(BUILTIN_SKILLS_DIR).load_all()


def test_calculator_basic():
    reg = _registry()
    result = reg.execute("calculator", {"expression": "2 + 3 * 4"})
    assert result.ok and result.output == "14"


def test_calculator_rejects_arbitrary_code():
    """ast 白名单求值：__import__('os') 这类必须被拒绝。"""
    reg = _registry()
    result = reg.execute("calculator", {"expression": "__import__('os').system('id')"})
    assert not result.ok


def test_file_ops_write_then_read(tmp_path, monkeypatch):
    """file_ops 限定在工作目录内，测试时用 tmp_path 当工作目录。"""
    monkeypatch.setenv("PYT_PLUS_WORKDIR", str(tmp_path))
    reg = _registry()
    w = reg.execute("file_ops", {"op": "write", "path": "a.txt", "content": "你好"})
    assert w.ok
    r = reg.execute("file_ops", {"op": "read", "path": "a.txt"})
    assert r.ok and r.output == "你好"


def test_file_ops_path_escape_blocked(tmp_path, monkeypatch):
    monkeypatch.setenv("PYT_PLUS_WORKDIR", str(tmp_path))
    reg = _registry()
    result = reg.execute("file_ops", {"op": "read", "path": "../../etc/passwd"})
    assert not result.ok and "工作目录" in result.error


def test_file_ops_sibling_prefix_collision_blocked(tmp_path, monkeypatch):
    """兄弟目录前缀碰撞：workdir=/.../wp，构造 /.../wp-evil/secret，
    旧的 startswith 检查会被骗过（/.../wp-evil 以 /.../wp 开头），
    is_relative_to 必须能正确拒绝。"""
    workdir = tmp_path / "wp"
    workdir.mkdir()
    evil = tmp_path / "wp-evil"
    evil.mkdir()
    (evil / "secret").write_text("stolen", encoding="utf-8")
    monkeypatch.setenv("PYT_PLUS_WORKDIR", str(workdir))
    reg = _registry()
    result = reg.execute("file_ops", {"op": "read", "path": "../wp-evil/secret"})
    assert not result.ok and "工作目录" in result.error
