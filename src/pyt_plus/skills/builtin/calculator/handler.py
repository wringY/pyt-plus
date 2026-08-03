"""calculator 技能：AST 白名单安全求值。

为什么不用 eval：eval 能执行任意 Python 代码。这里把表达式解析成 AST，
只放行白名单节点类型，从根上杜绝代码注入。
"""
import ast
import math
import operator

from pyt_plus.skills.result import SkillResult

_BIN_OPS = {ast.Add: operator.add, ast.Sub: operator.sub,
            ast.Mult: operator.mul, ast.Div: operator.truediv,
            ast.Pow: operator.pow, ast.Mod: operator.mod}
_UNARY_OPS = {ast.UAdd: operator.pos, ast.USub: operator.neg}
_FUNCS = {"sqrt": math.sqrt, "sin": math.sin, "cos": math.cos, "log": math.log, "abs": abs}
_CONSTS = {"pi": math.pi, "e": math.e}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN_OPS:
        return _BIN_OPS[type(node.op)](_eval(node.left), _eval(node.right))
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UNARY_OPS:
        return _UNARY_OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Name) and node.id in _CONSTS:
        return _CONSTS[node.id]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS:
        return _FUNCS[node.func.id](*[_eval(a) for a in node.args])
    raise ValueError(f"不允许的表达式节点: {ast.dump(node)}")


def run(args: dict) -> SkillResult:
    expression = str(args.get("expression", ""))
    try:
        value = _eval(ast.parse(expression, mode="eval"))
        return SkillResult(ok=True, output=str(value))
    except Exception as e:
        return SkillResult(ok=False, output="", error=f"表达式无法计算: {e}")
