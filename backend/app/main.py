import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api import articles, config_api, dashboard, ideas, jobs, setup, topics
from .config import get_settings
from .db import Base, SessionLocal, engine
from .scheduler import scheduler_service
from .seed import seed_all

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s %(levelname)-7s %(name)s — %(message)s"
)

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)

    db = SessionLocal()
    try:
        seed_all(db)
    finally:
        db.close()

    scheduler_service.start()
    yield
    scheduler_service.shutdown()


app = FastAPI(
    title="AI Cybersecurity Content Intelligence & Publishing Platform",
    description=(
        "自動發掘資安趨勢、驗證證據、生成 SEO/GEO 最佳化分析，"
        "並跨網站與社群渠道發布內容。"
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)
app.include_router(topics.router)
app.include_router(articles.router)
app.include_router(jobs.router)
app.include_router(ideas.router)
app.include_router(config_api.router)
app.include_router(setup.router)


@app.get("/api/health")
def health():
    from .ai import get_provider

    return {
        "status": "ok",
        "ai_provider": get_provider().name,
        "scheduler_enabled": settings.scheduler_enabled,
    }
