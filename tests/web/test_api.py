"""Web API 测试：用 TestClient + mock 大脑，离线跑通完整任务。"""
import time

import pytest
from fastapi.testclient import TestClient

from pyt_plus.web.app import create_app


@pytest.fixture()
def client(tmp_path):
    app = create_app(db_url=f"sqlite:///{tmp_path}/test.db")
    with TestClient(app) as c:
        yield c


def test_create_and_get_task(client):
    resp = client.post("/api/tasks", json={"task": "演示", "llm": "mock"})
    assert resp.status_code == 200
    task_id = resp.json()["id"]

    # mock 大脑两步出答案，稍等后台线程跑完
    for _ in range(50):
        detail = client.get(f"/api/tasks/{task_id}").json()
        if detail["status"] == "done":
            break
        time.sleep(0.1)
    detail = client.get(f"/api/tasks/{task_id}").json()
    assert detail["status"] == "done"
    assert "mock 大脑" in detail["result"]
    kinds = [e["kind"] for e in detail["events"]]
    assert "plan" in kinds and "final_answer" in kinds


def test_list_tasks(client):
    client.post("/api/tasks", json={"task": "a", "llm": "mock"})
    client.post("/api/tasks", json={"task": "b", "llm": "mock"})
    tasks = client.get("/api/tasks").json()
    assert len(tasks) == 2


def test_llm_list(client):
    llms = client.get("/api/llms").json()
    assert any(l["spec"] == "mock" for l in llms)


def test_unknown_task_404(client):
    assert client.get("/api/tasks/999").status_code == 404
