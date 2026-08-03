"""任务持久化：SQLModel + SQLite。

为什么存数据库：Web 面板刷新后任务列表还在；事件流落库后，
WebSocket 断线重连可以直接回放历史事件，不用重跑任务。
"""
import json
from datetime import datetime, timezone

from sqlmodel import Field, Session, SQLModel, create_engine


class TaskRecord(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    task: str
    llm_spec: str
    status: str = "running"          # running / done / failed
    result: str | None = None
    events_json: str = "[]"          # AgentEvent.to_dict() 列表的 JSON 串
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    def events(self) -> list[dict]:
        return json.loads(self.events_json)

    def append_event(self, event_dict: dict) -> None:
        self.events_json = json.dumps(self.events() + [event_dict], ensure_ascii=False)


class Store:
    """对 TaskRecord 的最小封装：路由层不直接碰 SQL 细节。"""

    def __init__(self, db_url: str) -> None:
        # check_same_thread=False：后台线程写、请求线程读，共用一个 engine
        self._engine = create_engine(db_url, connect_args={"check_same_thread": False})
        SQLModel.metadata.create_all(self._engine)

    def _session(self) -> Session:
        # expire_on_commit=False：commit 后对象属性不过期，后台线程才能在
        # Session 关闭后继续读写 rec.events_json 并回写（详见 runner._run）
        return Session(self._engine, expire_on_commit=False)

    def create(self, task: str, llm_spec: str) -> TaskRecord:
        with self._session() as s:
            rec = TaskRecord(task=task, llm_spec=llm_spec)
            s.add(rec)
            s.commit()
            s.refresh(rec)
            s.expunge(rec)
            return rec

    def get(self, task_id: int) -> TaskRecord | None:
        # expunge 让对象脱离 Session 仍可读写（后台线程要边跑边改字段再 update 回写）
        with self._session() as s:
            rec = s.get(TaskRecord, task_id)
            if rec is not None:
                s.expunge(rec)
            return rec

    def list(self) -> list[TaskRecord]:
        from sqlmodel import select
        with self._session() as s:
            rows = list(s.exec(select(TaskRecord).order_by(TaskRecord.id.desc())))
            for r in rows:
                s.expunge(r)
            return rows

    def update(self, rec: TaskRecord) -> None:
        with self._session() as s:
            s.add(rec)
            s.commit()
