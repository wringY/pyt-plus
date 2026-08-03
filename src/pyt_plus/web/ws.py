"""WebSocket 路由：把任务事件实时推给前端。

推送策略：先回放落库的历史事件（新连接不错过已发生的步骤），
再订阅实时队列直到收到 None 哨兵。
"""
import asyncio
import json

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from .runner import TaskRunner
from .store import Store


def build_ws_router(store: Store, runner: TaskRunner) -> APIRouter:
    router = APIRouter()

    @router.websocket("/ws/tasks/{task_id}")
    async def task_events(ws: WebSocket, task_id: int):
        await ws.accept()
        rec = store.get(task_id)
        if rec is None:
            await ws.close(code=4404)
            return
        try:
            for e in rec.events():  # 历史回放
                await ws.send_text(json.dumps(e, ensure_ascii=False))
            if rec.status == "running":
                q = runner.subscribe(task_id)
                while True:
                    item = await asyncio.wait_for(q.get(), timeout=300)
                    if item is None:  # 哨兵：任务结束
                        break
                    await ws.send_text(json.dumps(item, ensure_ascii=False))
            await ws.send_text(json.dumps(
                {"kind": "_status", "data": {"status": rec.status}}, ensure_ascii=False))
        except (WebSocketDisconnect, asyncio.TimeoutError):
            pass

    return router
