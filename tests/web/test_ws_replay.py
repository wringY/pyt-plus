"""回归测试：覆盖 WebSocket 「先订阅后回放」的去重 / 不丢两条语义路径。

用 create_app + 临时库，事件全部经 runner._publish 真实链路产生（落库 →
编号 → 广播），不再手写 seq，避免测试退化成同义反复。

- 去重路径：连接前已落库 2 条历史 → ws 连接（端点内 subscribe 先于 get）
  → 断言收到 2 条历史 + _status，无重复。
- 不丢路径：连接后再 _publish 第 3 条事件 → 断言收到 2 历史 + 1 实时(seq=3)
  + _status，无重复无丢失。

事件循环坑：TestClient 的 WebSocket handler 在 portal 线程的应用循环里跑，
handler 调 runner.subscribe 创建的 asyncio.Queue 绑定到那个循环。测试线程
调 _publish 时 put_nowait 入的是同一个队列对象——CPython 下 put_nowait 对
asyncio.Queue 非严格线程安全，但教学单循环场景可用；为保证消费者可见，
不丢路径里通过 client.portal.call 把 _publish 调度进应用循环执行。
"""
import json

from fastapi.testclient import TestClient

from pyt_plus.web.app import create_app


def _drain(ws, n):
    """收 n 条消息并解析为 dict 列表。"""
    return [json.loads(ws.receive_text()) for _ in range(n)]


def test_dedup_path_replay_history_no_dup(tmp_path):
    """去重路径：连接前已有 2 条历史事件，连接后只回放历史 + _status，无重复。"""
    app = create_app(db_url=f"sqlite:///{tmp_path}/dedup.db")
    store = app.state.store
    runner = app.state.runner

    with TestClient(app) as client:
        rec = store.create(task="去重", llm_spec="mock")
        task_id = rec.id
        rec.status = "running"
        store.update(rec)
        # 连接前经真实链路落库 2 条历史事件（自动带 seq=1、2）。
        runner._publish(task_id, {"kind": "plan", "data": {"steps": ["a"]}})
        runner._publish(task_id, {"kind": "tool_call", "data": {"name": "calc"}})

        with client.websocket_connect(f"/ws/tasks/{task_id}") as ws:
            # 任务仍 running：handler 进实时分支，靠队列里的 None 哨兵收尾，
            # 否则会阻塞 300s。这里手动塞哨兵让循环退出。
            q = runner._subscribers[task_id][-1]
            client.portal.call(lambda: q.put_nowait(None))
            msgs = _drain(ws, 3)  # 2 历史 + 1 _status

    kinds = [m["kind"] for m in msgs]
    assert kinds == ["plan", "tool_call", "_status"]
    seqs = [m["seq"] for m in msgs if m["kind"] != "_status"]
    assert seqs == [1, 2]
    assert len(seqs) == len(set(seqs))  # 无重复
    assert msgs[-1]["seq"] is None  # 控制消息 seq 为 None


def test_no_loss_path_realtime_event_reaches_client(tmp_path):
    """不丢路径：连接后再产生 1 条实时事件，客户端应收到 2 历史 + 1 实时 + _status。"""
    app = create_app(db_url=f"sqlite:///{tmp_path}/noloss.db")
    store = app.state.store
    runner = app.state.runner

    with TestClient(app) as client:
        rec = store.create(task="不丢", llm_spec="mock")
        task_id = rec.id
        rec.status = "running"
        store.update(rec)
        runner._publish(task_id, {"kind": "plan", "data": {"steps": ["a"]}})
        runner._publish(task_id, {"kind": "tool_call", "data": {"name": "calc"}})

        with client.websocket_connect(f"/ws/tasks/{task_id}") as ws:
            q = runner._subscribers[task_id][-1]
            # 连接已建立（subscribe 先于 get 已完成）：此刻产生的事件必然入队，
            # 不会被回放吞掉，也不会因订阅间隙丢失。
            client.portal.call(
                lambda: runner._publish(
                    task_id, {"kind": "final_answer", "data": {"text": "ok"}}))
            client.portal.call(lambda: q.put_nowait(None))  # 哨兵收尾
            msgs = _drain(ws, 4)  # 2 历史 + 1 实时 + 1 _status

    kinds = [m["kind"] for m in msgs]
    assert kinds == ["plan", "tool_call", "final_answer", "_status"]
    seqs = [m["seq"] for m in msgs if m["kind"] != "_status"]
    assert seqs == [1, 2, 3]  # 实时事件 seq=3，无丢失
    assert len(seqs) == len(set(seqs))  # 无重复
    assert msgs[-1]["seq"] is None
