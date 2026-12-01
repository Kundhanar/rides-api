"""Background job: expire overdue reservations and return their bikes."""

import asyncio
import logging

from app.config import settings
from app.db import SessionLocal
from app.services.reservations import expire_reservations

log = logging.getLogger(__name__)


async def run_expiry_once() -> int:
    async with SessionLocal() as session:
        count = await expire_reservations(session)
        await session.commit()
    if count:
        log.info("Expired %s reservations", count)
    return count


async def expiry_loop() -> None:
    while True:
        try:
            await run_expiry_once()
        except Exception:  # keep the loop alive through transient DB errors
            log.exception("Reservation expiry job failed")
        await asyncio.sleep(settings.expiry_job_interval_seconds)
