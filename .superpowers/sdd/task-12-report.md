# Task 12 报告：Web 后端（store / runner / routes / ws / app）

## 实现内容

按 brief 创建 5 个源文件 + 1 个占位静态文件 + 测试包：

- `src/pyt_plus/web/store.py` — SQLModel `TaskRecord` + `Store` 封装（create/get/list/update）
- `src/pyt_plus/web/runner.py` — `TaskRunner`：后台线程跑 Agent，事件落库 + asyncio.Queue 广播
- `src/pyt_plus/web/routes.py` — REST 路由（POST/GET tasks、GET llms）
- `src/pyt_plus/web/ws.py` — WebSocket 路由（历史回放 + 实时推送 + `_status` 哨兵）
- `src/pyt_plus/web/app.py` — `create_app(db_url)` 工厂 + 模块级 `app`
- `src/pyt_plus/web/static/index.html` — 占位（Task 13 替换）
- `tests/web/__init__.py`、`tests/web/test_api.py` — 4 个测试（verbatim from brief）

## TDD 证据

- **RED**：`uv run pytest tests/web -v` → `ModuleNotFoundError: No module named 'pyt_plus.web.app'`（collection error）
- **GREEN**：实现后 `4 passed`；完整套件 `46 passed`

## 测试结果

```
tests/web/test_api.py::test_create_and_get_task PASSED
tests/web/test_api.py::test_list_tasks PASSED
tests/web/test_api.py::test_llm_list PASSED
tests/web/test_api.py::test_unknown_task_404 PASSED
======================== 46 passed, 1 warning in 1.70s =========================
```

（warning 为 starlette TestClient 的 httpx 弃用提示，与本任务无关）

## 文件变更

- 新增：上述 7 个文件
- 提交：`ed93616 feat(web): FastAPI 后端（REST + WebSocket + SQLite 落库）`

## Self-review 发现

**与 brief 的偏离（必要修正）**：brief 的 `Store` 直接用 `Session(self._engine)`，默认 `expire_on_commit=True`。这会导致 `runner._run` 的「`get` 拿到 detached 实例 → 多次 `on_event` 改字段 → `update` 回写」模式在第二次 `append_event` 时抛 `DetachedInstanceError`（commit 后属性过期，Session 已关闭）。

修正：
1. `_session()` 工厂设 `expire_on_commit=False`，commit 后属性不过期
2. `create`/`get`/`list` 在返回前 `expunge`，彻底脱离 Session
3. engine 加 `check_same_thread=False`（后台写线程 + 请求读线程共用 engine）

均为必要正确性修正，已加中文教学注释说明原因。其余文件与 brief verbatim 一致。

## Concerns

- `asyncio.Queue.put_nowait` 从工作线程调用非线程安全（brief 已说明教学项目可接受）；生产场景应改 `loop.call_soon_threadsafe(q.put_nowait, d)`
- `runner._subscribers` 字典的 list 追加/读取无锁，订阅发生在请求线程、广播在工作线程——单订阅场景无碍，多订阅并发需评估

## 修复：WebSocket 回放/订阅竞态窗口（review finding）

**问题**：`ws.py` 原顺序是先 `store.get()` 回放历史、再 `runner.subscribe()` 订阅实时队列。两步间隙产生的新事件既不在回放快照里、也没进队列，会丢失；若丢的是 None 结束哨兵，客户端会阻塞至 300s 超时。

**修复**（3 个文件）：
1. `src/pyt_plus/web/runner.py` — `on_event` 推入队列的载荷改为 `{"seq": len(rec.events()), **d}`，给每条事件附 1-based 单调序号。
2. `src/pyt_plus/web/ws.py` — 调整顺序为「先 `subscribe()` → 再 `store.get()` 回放 → 实时循环」；回放时为每条历史事件补 1-based seq，记 `last = len(history)`；实时循环里 `item.get("seq", 0) <= last` 的判为与回放重复、丢弃，其余推送。注释中文讲清为何先订阅后回放（真实并发坑，教学导向）。
3. `tests/web/test_ws_replay.py` — 新增回归测试：构造 store 2 条历史事件，handler 订阅后向其队列（经 `TestClient.portal.call` 调度到应用循环，避免跨循环不可见）塞入 seq=1/2（重复）、seq=3（新）、None 哨兵，断言客户端依次收到 plan→tool_call→final_answer→_status，序号 1/2/3 无重复。

**测试命令与输出**：
```
uv run --python cpython-3.11.15-macos-aarch64-none pytest tests/web -v
```
```
tests/web/test_api.py::test_create_and_get_task PASSED                   [ 20%]
tests/web/test_api.py::test_list_tasks PASSED                            [ 40%]
tests/web/test_api.py::test_llm_list PASSED                              [ 60%]
tests/web/test_api.py::test_unknown_task_404 PASSED                      [ 80%]
tests/web/test_ws_replay.py::test_replay_then_realtime_no_dup PASSED     [100%]
========================= 5 passed, 1 warning in 0.69s =========================
```

## 第二轮修复：先订阅后回放 + 真实事件源回归测试（review 2nd-round findings）

**问题**：第一轮修复（commit 96421e5）仍有三处不足：
1. `ws.py` 虽改了 subscribe/get 顺序，但 get 复用的是 subscribe 之前的旧 detached 快照，间隙事件依然既不在快照也未入队。
2. 回归测试手写 seq，未经真实 runner 路径，是同义反复。
3. `_status` 载荷无 seq 字段，与事件载荷形态不一致。

**修复**（4 个文件）：
- `src/pyt_plus/web/runner.py` — 抽出 `_publish(task_id, event_dict)` 方法，内含「重新查库 → append_event → store.update → seq=len(events) → 广播队列」完整链路；`on_event` 闭包改为调它。每次 _publish 重新 `store.get` 拿最新快照，避免复用陈旧 detached rec 导致 seq 错乱。`_run` 保留任务级 rec 仅用于写最终 result/status。
- `src/pyt_plus/web/ws.py` — 严格「先 subscribe → 再 get 最新快照 → 4404 判断 → 回放 history → 实时循环丢弃 seq<=last」；`_status` 消息加 `"seq": None`，注释说明 seq 语义（None 表示控制消息）。
- `src/pyt_plus/web/app.py` — `create_app` 把 store/runner 挂到 `app.state`，测试可由此拿到内部实例用真实路径造事件（生产代码不读）。
- `tests/web/test_ws_replay.py` — 重写为两条语义路径，事件全经 `runner._publish` 真实链路产生：
  - **去重路径**：连接前 _publish 2 条历史 → ws 连接 → 断言收到 2 历史 + _status，seq=[1,2] 无重复。
  - **不丢路径**：连接建立后再 _publish 第 3 条事件 → 断言收到 2 历史 + 1 实时(seq=3) + _status，无重复无丢失。
  - 实时事件经 `client.portal.call` 调度进应用循环执行，保证消费者可见；running 任务靠手动塞 None 哨兵收尾避免 300s 阻塞。

**测试命令与输出**：
```
uv run --python cpython-3.11.15-macos-aarch64-none pytest tests/web -v
```
```
tests/web/test_api.py::test_create_and_get_task PASSED                   [ 16%]
tests/web/test_api.py::test_list_tasks PASSED                            [ 33%]
tests/web/test_api.py::test_llm_list PASSED                              [ 50%]
tests/web/test_api.py::test_unknown_task_404 PASSED                      [ 66%]
tests/web/test_ws_replay.py::test_dedup_path_replay_history_no_dup PASSED [ 83%]
tests/web/test_ws_replay.py::test_no_loss_path_realtime_event_reaches_client PASSED [100%]
========================= 6 passed, 1 warning in 0.92s =========================
```

**设计决策**：
- _publish 每次重新查库而非持有 rec：on_event 闭包原本捕获的 rec 是任务启动时的 detached 实例，跨多次 publish 后 events_json 陈旧，`len(rec.events())` 算出的 seq 会回退/重复。重新查库保证 seq 单调。
- 测试经 portal.call 调度 _publish：TestClient 的 ws handler 在 portal 线程应用循环里跑，subscribe 创建的 Queue 绑定到该循环；测试线程直接 put_nowait 非严格线程安全，调度进应用循环更稳。
- app.state 暴露实例：比测试自行构造 Store/TaskRunner 传路由工厂改动更小，且 create_app 已是测试入口。
