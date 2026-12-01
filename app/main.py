"""FastAPI application entry point."""

import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI

from app.config import settings
from app.db import engine
from app.errors import AppError, app_error_handler
from app.jobs import expiry_loop
from app.middleware import RequestContextMiddleware
from app.routers import auth, health, reservations, rides, stations

logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(expiry_loop()) if settings.run_background_jobs else None
    yield
    if task:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    await engine.dispose()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Bike-share Rides API",
        version="1.0.0",
        description="Reserve bikes, start and end rides, and see ride history.",
        lifespan=lifespan,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_exception_handler(AppError, app_error_handler)
    for router in (health.router, auth.router, stations.router, reservations.router, rides.router):
        app.include_router(router)
    return app


app = create_app()
