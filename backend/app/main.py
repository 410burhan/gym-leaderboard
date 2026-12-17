import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import (
    profiles, follows, workouts, feed, posts, likes, comments,
    workout_social, templates, stats, challenges, checkins, buddies, push, login,
)

log = logging.getLogger("startup")


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create new tables / add new columns. Failing here shouldn't take the API
    # down (e.g. DB briefly unreachable) - log it and keep serving.
    try:
        from app import migrate
        migrate.run()
    except Exception:
        log.exception("schema migration failed")
    yield


app = FastAPI(title="Gym Social API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins.split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (
    profiles, follows, workouts, feed, posts, likes, comments,
    workout_social, templates, stats, challenges, checkins, buddies, push, login,
):
    app.include_router(r.router)


@app.get("/health")
def health():
    return {"status": "ok"}
