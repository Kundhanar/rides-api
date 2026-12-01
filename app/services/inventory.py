"""Atomic bike/dock inventory changes.

Every change is a single conditional UPDATE, e.g.
    UPDATE stations SET bikes_available = bikes_available - 1
    WHERE id = :id AND bikes_available > 0
The check and the change happen in one statement under a row lock, so two
concurrent requests can never both take the last bike. If no row matches,
the station either doesn't exist (404) or the condition failed (409).
"""

from sqlalchemy import ColumnElement, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import Conflict, NotFound
from app.models import Station


async def _adjust(
    session: AsyncSession,
    station_id: int,
    *,
    condition: ColumnElement[bool],
    values: dict,
    conflict_detail: str,
) -> None:
    stmt = (
        update(Station)
        .where(Station.id == station_id, condition)
        .values(**values)
        .returning(Station.id)
        .execution_options(synchronize_session=False)
    )
    if (await session.execute(stmt)).scalar_one_or_none() is not None:
        return
    if await session.scalar(select(Station.id).where(Station.id == station_id)) is None:
        raise NotFound(f"Station {station_id} not found")
    raise Conflict(conflict_detail)


async def reserve_bike(session: AsyncSession, station_id: int) -> None:
    await _adjust(
        session,
        station_id,
        condition=Station.bikes_available > 0,
        values={
            "bikes_available": Station.bikes_available - 1,
            "bikes_reserved": Station.bikes_reserved + 1,
        },
        conflict_detail="No bikes available at this station",
    )


async def release_reservation(session: AsyncSession, station_id: int) -> None:
    await _adjust(
        session,
        station_id,
        condition=Station.bikes_reserved > 0,
        values={
            "bikes_available": Station.bikes_available + 1,
            "bikes_reserved": Station.bikes_reserved - 1,
        },
        conflict_detail="Station has no reserved bikes to release",
    )


async def unlock_reserved_bike(session: AsyncSession, station_id: int) -> None:
    await _adjust(
        session,
        station_id,
        condition=Station.bikes_reserved > 0,
        values={"bikes_reserved": Station.bikes_reserved - 1},
        conflict_detail="Reserved bike is no longer at this station",
    )


async def unlock_bike(session: AsyncSession, station_id: int) -> None:
    await _adjust(
        session,
        station_id,
        condition=Station.bikes_available > 0,
        values={"bikes_available": Station.bikes_available - 1},
        conflict_detail="No bikes available at this station",
    )


async def dock_bike(session: AsyncSession, station_id: int) -> None:
    await _adjust(
        session,
        station_id,
        condition=Station.bikes_available + Station.bikes_reserved < Station.capacity,
        values={"bikes_available": Station.bikes_available + 1},
        conflict_detail="Station is full; no free docks",
    )
