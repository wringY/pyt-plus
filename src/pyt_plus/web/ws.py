"""WebSocket 路由：把任务事件实时推给前端。

推送策略：先订阅实时队列，再回放落库的历史事件，最后消费队列直到 None 哨兵。
为什么顺序是「先订阅、后回放」——这是个真实并发坑，教学价值高：
  若先 store.get() 再 subscribe()，两步之间存在竞态窗口——
  此间隙产生的新事件既不在回放快照里，也没进队列，会丢失；
  若丢的是 None 结束哨兵，客户端会阻塞至 300s 超时。
  先 subscribe 把队列就位，再读库，间隙里的事件会落入队列，
  回放后用 seq 去重即可，零丢失。

更细一层：subscribe 之后必须重新 store.get() 拿最新快照，不能复用 subscribe
之前的旧 detached rec——否则回放的是过期 events_json，间隙事件既不在旧快照
也未（及时）入队的窗口依然存在。本次 get 拿到的快照才是回放基准。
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
        try:
            # 关键：先订阅再 get。subscribe 把队列就位，间隙事件会落入队列。
            q = runner.subscribe(task_id)
            # subscribe 之后重新查库拿最新快照作为回放基准——不能用 subscribe
            # 之前查的旧 rec，否则间隙事件既不在旧快照也未及时入队，仍会丢。
            rec = store.get(task_id)
            if rec is None:
                await ws.close(code=4404)
                return
            # 任务在跑才需要消费实时队列；已 done/failed 直接回放 + 收尾即可。
            if rec.status == "running":
                history = rec.events()
                last = len(history)  # 已回放的最大 seq
                for i, e in enumerate(history, start=1):
                    # 历史事件补上 1-based seq，载荷形态与实时事件一致。
                    await ws.send_text(json.dumps({"seq": i, **e}, ensure_ascii=False))
                while True:
                    item = await asyncio.wait_for(q.get(), timeout=300)
                    if item is None:  # 哨兵：任务结束
                        break
                    # seq <= last 的是与回放重复的事件（订阅间隙产生的），
                    # 直接丢弃；seq > last 才是真正的新事件。
                    if item.get("seq", 0) <= last:
                        continue
                    await ws.send_text(json.dumps(item, ensure_ascii=False))
            else:
                for i, e in enumerate(rec.events(), start=1):
                    await ws.send_text(json.dumps({"seq": i, **e}, ensure_ascii=False))
            # seq 语义：事件消息带 1-based 单调整数 seq；控制消息（如 _status）
            # 不对应某条事件，seq 置 None，客户端可据此区分数据流与控制流。
            await ws.send_text(json.dumps(
                {"seq": None, "kind": "_status", "data": {"status": rec.status}},
                ensure_ascii=False))
        except (WebSocketDisconnect, asyncio.TimeoutError):
            pass

    return router
