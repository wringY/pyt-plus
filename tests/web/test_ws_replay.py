"""回归测试：覆盖 WebSocket 回放/订阅竞态窗口。

构造场景：store 里有 2 条历史事件；订阅后、回放前向队列塞入
  - 一条 seq<=last 的重复事件（应被丢弃）
  - 一条 seq>last 的新事件（应被推送）
  - None 哨兵（结束）
断言客户端依次收到：2 条历史 + 1 条新事件 + _status，且无重复。

事件循环坑：TestClient 的 WebSocket 处理在 portal 线程的应用循环里跑，
ws handler 调 runner.subscribe 时创建的 asyncio.Queue 绑定到那个循环。
测试要往这个队列塞事件，必须在同一个循环里操作——用 client.portal.call
调度入队；并用 threading.Event 让测试在 handler 完成订阅后再喂事件。
"""
import json
import threading

from fastapi import FastAPI
from fastapi.testclient import TestClient

from pyt_plus.web.routes import build_router
from pyt_plus.web.runner import TaskRunner
from pyt_plus.web.store import Store
from pyt_plus.web.ws import build_ws_router


def test_replay_then_realtime_no_dup(tmp_path):
    db_url = f"sqlite:///{tmp_path}/test.db"
    store = Store(db_url)
    runner = TaskRunner(store)
    app = FastAPI()
    app.include_router(build_router(store, runner))
    app.include_router(build_ws_router(store, runner))

    # 包一层 subscribe：记录 handler 创建的队列 + 通知测试「已订阅」。
    subscribed = threading.Event()
    captured: dict = {}

    real_subscribe = runner.subscribe

    def spying_subscribe(task_id):
        q = real_subscribe(task_id)
        captured["q"] = q
        subscribed.set()
        return q

    runner.subscribe = spying_subscribe

    with TestClient(app) as client:
        # 建一个 running 任务，手动塞 2 条历史事件
        rec = store.create(task="竞态", llm_spec="mock")
        task_id = rec.id
        rec.append_event({"kind": "plan", "data": {"steps": ["a"]}})
        rec.append_event({"kind": "tool_call", "data": {"name": "calc"}})
        rec.status = "running"
        store.update(rec)

        # rec.status 仍是 running：ws 进实时分支，靠 None 哨兵收尾，不会 300s 阻塞。
        with client.websocket_connect(f"/ws/tasks/{task_id}") as ws:
            # 等 handler 完成订阅，拿到它绑在应用循环上的队列。
            assert subscribed.wait(timeout=5)
            q = captured["q"]

            # 模拟订阅后、回放前到达的事件：seq=1/2 与回放重复，seq=3 新事件，None 哨兵。
            items = [
                {"seq": 1, "kind": "plan", "data": {"steps": ["a"]}},
                {"seq": 2, "kind": "tool_call", "data": {"name": "calc"}},
                {"seq": 3, "kind": "final_answer", "data": {"text": "ok"}},
                None,
            ]

            def feed():
                for d in items:
                    q.put_nowait(d)

            # 在应用循环线程里入队，确保消费者能看到。
            client.portal.call(feed)

            msgs = []
            for _ in range(4):  # 2 历史 + 1 新 + 1 _status
                msgs.append(json.loads(ws.receive_text()))

        kinds = [m["kind"] for m in msgs]
        assert kinds == ["plan", "tool_call", "final_answer", "_status"]
        seqs = [m["seq"] for m in msgs if m["kind"] != "_status"]
        assert seqs == [1, 2, 3]
        assert len(seqs) == len(set(seqs))  # 无重复
