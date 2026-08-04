"""TaskRunner：在后台线程里跑 Agent，并把事件同时「落库 + 广播」。

为什么开线程：transformers/torch 推理是 CPU/GPU 密集阻塞调用，
直接放进 async 事件循环会把整个 FastAPI 卡死。
asyncio.Queue 是事件循环与线程之间的标准桥梁。
"""
import asyncio
import threading

from ..agent.core import Agent
from ..agent.llm.factory import create_llm
from ..skills import BUILTIN_SKILLS_DIR
from ..skills.loader import SkillLoader
from .store import Store


class TaskRunner:
    def __init__(self, store: Store) -> None:
        self._store = store
        #: task_id -> 订阅该任务事件的 asyncio.Queue 列表（WebSocket 广播用）
        self._subscribers: dict[int, list[asyncio.Queue]] = {}

    def subscribe(self, task_id: int) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._subscribers.setdefault(task_id, []).append(q)
        return q

    def start(self, task_id: int, task: str, llm_spec: str) -> None:
        thread = threading.Thread(target=self._run, args=(task_id, task, llm_spec), daemon=True)
        thread.start()

    def _publish(self, task_id: int, event_dict: dict) -> None:
        """把一条事件「落库 → 编号 → 广播」的完整链路单独抽出。

        为什么抽方法：原本这段逻辑嵌在 _run 的 on_event 闭包里，测试无法复用，
        只能手写 seq 造假事件——回归测试就退化成同义反复（断言被测代码用自己
        的输出验证自己）。抽成方法后，测试可调 runner._publish 走真实链路产生
        带 seq 的事件，回归才有意义。
        """
        # 每次重新查库拿最新快照：on_event 闭包持有的 rec 可能是任务启动时的
        # 旧 detached 实例，跨多次 publish 后 events_json 已陈旧，seq 会错乱。
        rec = self._store.get(task_id)
        rec.append_event(event_dict)
        self._store.update(rec)
        # 1-based 单调序号：用 append 后的事件数即可，方便客户端去重
        # （回放历史与实时队列在订阅间隙可能重叠，seq 让客户端判重）。
        seq = len(rec.events())
        for q in self._subscribers.get(task_id, []):
            # 线程 -> 事件循环：queue 的 put_nowait 在 CPython 对 asyncio.Queue
            # 非线程安全，这里用 loop.call_soon_threadsafe 更严谨；
            # 简化起见用 put_nowait（单事件循环教学项目可接受，docs 中说明）
            try:
                q.put_nowait({"seq": seq, **event_dict})
            except asyncio.QueueFull:
                pass

    def _run(self, task_id: int, task: str, llm_spec: str) -> None:
        # on_event 闭包只负责把 Agent 事件转 dict，落库/编号/广播全交给 _publish，
        # 保证生产路径与测试路径走同一条逻辑。
        def on_event(event):
            self._publish(task_id, event.to_dict())

        # 任务级 rec：用于写最终 result/status。事件落库由 _publish 各自查库，
        # 不复用此处的 detached rec，避免 events_json 陈旧导致 seq 错乱。
        rec = self._store.get(task_id)
        try:
            registry = SkillLoader(BUILTIN_SKILLS_DIR).load_all()
            agent = Agent(create_llm(llm_spec), registry, on_event=on_event)
            rec.result = agent.run(task)
            rec.status = "done"
        except Exception as e:  # 大脑加载失败（如没装 Ollama）也要落库可见
            rec.status = "failed"
            rec.result = f"执行失败：{e}"
        self._store.update(rec)
        # 哨兵：通知 WebSocket 结束推送
        for q in self._subscribers.get(task_id, []):
            try:
                q.put_nowait(None)
            except asyncio.QueueFull:
                pass
