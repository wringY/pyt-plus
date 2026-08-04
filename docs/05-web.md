# 05 · Web 层

## 要解决什么问题

Agent 在终端跑通了，但「看着 Agent 一步步干活」才是 Manus 的核心体验。Web 层要解决三件事：让任务可创建可回看、把执行过程实时推给浏览器、刷新或断线后不丢历史。难点全在并发：torch 推理是阻塞调用，FastAPI 是 async 事件循环，两者怎么共存。

## 设计决策与取舍

### FastAPI 结构

`app.py` 是工厂（`create_app`），组装四个组件：`Store`（SQLite）、`TaskRunner`（后台执行）、REST `routes`、WebSocket `ws`。模块级 `app = create_app()` 供 `uvicorn pyt_plus.web.app:app` 命令行使用；测试用 `create_app(db_url="sqlite:///:memory:")` 传临时库。`Store` 用 SQLModel + SQLite，零配置，`TaskRecord.events_json` 把事件列表序列化成 JSON 串存一列——简单到能看清，对教学项目足够。

### 后台线程 + asyncio.Queue 桥

`TaskRunner._run` 在 daemon 线程里跑 Agent（`runner.py:29`），因为 transformers/torch 推理是 CPU 阻塞调用，直接放进 async 事件循环会把整个 FastAPI 卡死。线程与事件循环之间用 `asyncio.Queue` 桥接：

```
Agent(线程) → on_event → _publish → q.put_nowait({...})  →  WebSocket(事件循环) await q.get()
```

教学简化：`put_nowait` 对 `asyncio.Queue` 在 CPython 上非严格线程安全，严谨做法是 `loop.call_soon_threadsafe`。本项目单事件循环、单写者，可接受；生产环境应换线程安全通道。注释里写明了（`runner.py:51`）。

### WebSocket 回放 + 实时推送 + seq 去重

`ws.py` 的推送顺序是全篇最值得读的地方——**先订阅，再回放**（`ws.py:31`）：

```python
q = runner.subscribe(task_id)        # 1. 先把队列就位
rec = store.get(task_id)             # 2. 再查库拿快照
```

为什么不能反过来：若先 `store.get()` 再 `subscribe()`，两步之间存在竞态窗口——这间隙产生的新事件既不在回放快照里，也没进队列，会丢失；若丢的是 `None` 结束哨兵，客户端会阻塞至 300s 超时。先 subscribe 把队列就位，间隙事件会落入队列，回放后用 `seq` 去重即可，零丢失。

更细一层：subscribe 之后必须**重新** `store.get()` 拿最新快照，不能复用 subscribe 之前的旧 `rec`——否则回放的是过期 `events_json`，间隙事件既不在旧快照也未及时入队，仍会丢。

`seq` 是 1-based 单调整数（`runner.py:47`，用 `len(rec.events())` 即得）。客户端用它判重：回放历史与实时队列在订阅间隙可能重叠，`seq <= last` 的是重复事件直接丢弃（`ws.py:52`）。控制消息（如 `_status`）不对应某条事件，`seq=None`，客户端可据此区分数据流与控制流。

### 前端无构建的取舍

前端是 `static/index.html` 单文件，Vue3 走 CDN，无构建步骤。取舍：

- **好处**：零构建工具链，`uvicorn` 一启动就能用；改前端不用 npm/webpack；学习者打开一个文件就能读懂全部前端。
- **代价**：不能用 SFC、TS、热更新；CDN 依赖网络。

对学习项目，少一层构建复杂度比工程化更重要。生产化时再换 Vite + SFC 不迟。

## 代码导览

| 关切点 | 文件 | 锚点 |
|---|---|---|
| 应用工厂 | `src/pyt_plus/web/app.py:20` | `create_app` |
| REST 端点 | `src/pyt_plus/web/routes.py:14` | `build_router` |
| 后台线程跑 Agent | `src/pyt_plus/web/runner.py:57` | `TaskRunner._run` |
| 事件落库+编号+广播 | `src/pyt_plus/web/runner.py:32` | `TaskRunner._publish` |
| 先订阅后回放 | `src/pyt_plus/web/ws.py:31` | `q = runner.subscribe(...)` |
| seq 去重 | `src/pyt_plus/web/ws.py:52` | `if item.get("seq", 0) <= last` |
| 前端单页 | `src/pyt_plus/web/static/index.html` | Vue3 CDN |

## 动手实验

1. 启服务 `uv run uvicorn pyt_plus.web.app:app --reload`，浏览器开 `http://localhost:8000`。创建一个任务（mock 大脑），观察计划/思考/工具调用卡片如何随事件流出现。
2. 在任务运行中刷新页面——前端会重新连 WebSocket，触发「先订阅后回放」路径，历史事件应全部重现且无重复（验证 seq 去重）。
3. 读 `ws.py:31-35`，把 `q = runner.subscribe(task_id)` 和 `rec = store.get(task_id)` 两行**对调**（先 get 后 subscribe），重启服务。在任务运行到一半时刷新页面——有机会复现事件丢失（窗口小，可能要多试几次）。改回。
4. 在 `runner.py:_publish` 的 `seq = len(rec.events())` 后加 `print("PUBLISH", task_id, seq)`，跑一个多步任务，终端能看到 seq 单调递增。
5. 读 `store.py` 的 `check_same_thread=False` 与 `expire_on_commit=False` 注释——理解为什么这两个参数对「后台线程写、请求线程读」必不可少。把 `expire_on_commit=False` 去掉重跑多步任务，观察 `runner._run` 里 `rec` 跨 Session 使用是否会报错。
6. 打开 `static/index.html`，找到 WebSocket 连接与消息处理逻辑（搜索 `new WebSocket`），理解前端如何用 `seq` 做去重与排序。
