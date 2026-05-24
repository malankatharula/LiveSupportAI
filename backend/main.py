import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from core.config import settings
from core.database import engine, Base
from core.redis import init_redis, close_redis
import models  # noqa: F401 — ensures all models registered with Base

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("Starting LiveSupportAI backend...")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        logger.info("Database tables created/verified")
    await init_redis()
    logger.info("Redis connected")
    yield
    # Shutdown
    await close_redis()
    await engine.dispose()
    logger.info("LiveSupportAI backend shutdown complete")


app = FastAPI(
    title="LiveSupportAI",
    description="AI-powered real-time customer support system",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

from routers import auth, chat, ws  # noqa: E402

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(ws.router)


@app.get("/")
async def root():
    return {"status": "ok", "service": "LiveSupportAI", "version": "1.0.0"}


@app.get("/health")
async def health():
    return {"status": "healthy"}
