"""Agent 事件流。

为什么不直接 print / return：Agent 的执行过程本身就是产品（Manus 的核心体验
就是看着 Agent 一步步干活）。把每一步抽象成事件后，
CLI 打印、WebSocket 推送、测试断言，都只是「订阅事件」的不同姿势。
"""
from dataclasses import dataclass, field
from typing import Callable

#: 所有合法事件类型（与 spec 全局约束一致，改动需同步 spec）
EVENT_KINDS = ("plan", "thought", "action", "observation", "final_answer", "error")


@dataclass
class AgentEvent:
    kind: str           # EVENT_KINDS 之一
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """序列化为可 JSON 化的字典（WebSocket 推送用）。"""
        return {"kind": self.kind, "data": self.data}


#: 事件订阅回调的类型签名
EventCallback = Callable[[AgentEvent], None]
