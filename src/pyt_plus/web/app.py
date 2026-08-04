"""FastAPI 应用工厂。

运行：uv run uvicorn pyt_plus.web.app:app --reload
（模块级 app 供 uvicorn 命令行使用；测试用 create_app() 传临时数据库）
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .routes import build_router
from .runner import TaskRunner
from .store import Store
from .ws import build_ws_router

STATIC_DIR = Path(__file__).parent / "static"


def create_app(db_url: str = "sqlite:///data/pyt_plus.db") -> FastAPI:
    app = FastAPI(title="pyt-plus", description="手写 Manus 式通用 Agent")
    store = Store(db_url)
    runner = TaskRunner(store)
    # 挂到 app.state：测试可由此拿到内部 store/runner 实例，用真实路径
    # 造事件而不必手写 seq（生产代码不读这两个属性）。
    app.state.store = store
    app.state.runner = runner
    app.include_router(build_router(store, runner))
    app.include_router(build_ws_router(store, runner))

    @app.get("/")
    def index():
        return FileResponse(STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
    return app


#: uvicorn pyt_plus.web.app:app 使用
Path("data").mkdir(exist_ok=True)
app = create_app()
