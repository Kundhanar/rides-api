from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.deps import SessionDep

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def liveness():
    """The process is up."""
    return {"status": "ok"}


@router.get("/readyz")
async def readiness(session: SessionDep):
    """The app can serve traffic: the database answers."""
    try:
        await session.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        return JSONResponse(status_code=503, content={"status": "unavailable"})
    return {"status": "ready"}
