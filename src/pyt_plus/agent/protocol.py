"""Agent 通信协议：LLM 每轮输出的 schema、解析器与系统提示模板。

协议设计（ReAct 的 JSON 化变体）：
- 每轮必须输出且只输出一个 JSON 对象
- 要么 {"thought", "action": {"skill", "args"}} —— 想调用工具
- 要么 {"thought", "final_answer"} —— 认为任务完成
二者互斥，保证每轮语义唯一。
"""
import json

from pydantic import BaseModel, ValidationError, model_validator

#: 系统提示模板：{skills} 处填入技能说明书。它是微调数据与线上推理必须一致的「协议课本」。
SYSTEM_PROMPT_TEMPLATE = """你是一个通用任务执行 Agent。你可以使用以下技能：

{skills}

规则：
1. 每轮只输出一个 JSON 对象，不要输出其他内容。
2. 需要调用技能时输出：{{"thought": "你的思考", "action": {{"skill": "技能名", "args": {{...}}}}}}
3. 任务完成时输出：{{"thought": "你的思考", "final_answer": "最终回答"}}
4. action 与 final_answer 每轮只能出现一个。
"""


class Action(BaseModel):
    skill: str
    args: dict = {}


class AgentTurn(BaseModel):
    thought: str = ""
    action: Action | None = None
    final_answer: str | None = None

    @model_validator(mode="after")
    def _exactly_one_branch(self):
        """action 与 final_answer 必须且只能出现一个。"""
        if (self.action is None) == (self.final_answer is None):
            raise ValueError("action 与 final_answer 必须且只能出现一个")
        return self


class ProtocolError(Exception):
    """协议解析失败。携带原始输出，方便回喂给 LLM 让它修正。"""

    def __init__(self, reason: str, raw: str) -> None:
        super().__init__(reason)
        self.reason = reason
        self.raw = raw


def _extract_json(text: str) -> str:
    """从模型输出里挖出第一个完整 JSON 对象。

    小模型常犯的毛病：套 ```json 围栏、前后加废话。
    用括号配对扫描找到第一个平衡的 {...}，比正则更可靠。
    """
    start = text.find("{")
    if start == -1:
        raise ProtocolError("输出中没有 JSON 对象", text)
    depth = 0
    in_string = False
    escape = False
    for i, ch in enumerate(text[start:], start):
        if escape:
            escape = False
            continue
        if ch == "\\" and in_string:
            escape = True
            continue
        if ch == '"':
            in_string = not in_string
        elif not in_string:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
    raise ProtocolError("JSON 对象不完整（括号未闭合）", text)


def parse_turn(text: str) -> AgentTurn:
    """把 LLM 的原始输出解析成 AgentTurn，失败抛 ProtocolError。"""
    raw_json = _extract_json(text)
    try:
        data = json.loads(raw_json)
    except json.JSONDecodeError as e:
        raise ProtocolError(f"JSON 语法错误: {e}", text) from e
    try:
        return AgentTurn.model_validate(data)
    except ValidationError as e:
        raise ProtocolError(f"协议字段校验失败: {e}", text) from e
