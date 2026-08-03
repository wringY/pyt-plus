"""REST 路由。"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .runner import TaskRunner
from .store import Store


class CreateTaskReq(BaseModel):
    task: str
    llm: str = "mock"


def build_router(store: Store, runner: TaskRunner) -> APIRouter:
    router = APIRouter(prefix="/api")

    @router.post("/tasks")
    def create_task(req: CreateTaskReq):
        rec = store.create(req.task, req.llm)
        runner.start(rec.id, req.task, req.llm)
        return {"id": rec.id}

    @router.get("/tasks")
    def list_tasks():
        return [{"id": r.id, "task": r.task, "status": r.status,
                 "llm": r.llm_spec, "created_at": r.created_at.isoformat()}
                for r in store.list()]

    @router.get("/tasks/{task_id}")
    def get_task(task_id: int):
        rec = store.get(task_id)
        if rec is None:
            raise HTTPException(status_code=404, detail="任务不存在")
        return {"id": rec.id, "task": rec.task, "status": rec.status,
                "llm": rec.llm_spec, "result": rec.result, "events": rec.events()}

    @router.get("/llms")
    def list_llms():
        """给前端大脑切换器的建议清单（可用性取决于本机环境）。"""
        return [
            {"spec": "mock", "label": "Mock 演示大脑（离线）"},
            {"spec": "openai:deepseek-chat", "label": "DeepSeek API"},
            {"spec": "ollama:qwen2.5:1.5b", "label": "Ollama 本地 Qwen2.5-1.5B"},
            {"spec": "local:data/adapter", "label": "微调模型（需先训练）"},
        ]

    return router
