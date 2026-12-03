"""Application factory."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import sessionmaker

from app import routes, ui
from app.db import init_db, make_engine
from app.service import Clock, system_clock


def create_app(
    database_url: str = "sqlite:///ordertrack.db", clock: Clock = system_clock
) -> FastAPI:
    engine = make_engine(database_url)
    init_db(engine)
    app = FastAPI(title="OrderTrack")
    app.state.engine = engine
    app.state.sessionmaker = sessionmaker(engine, expire_on_commit=False)
    app.state.clock = clock
    app.include_router(routes.router)
    app.include_router(ui.router)
    static_dir = Path(__file__).parent / "static"
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    return app
