"""Reservation business logic: hold a bike for a few minutes."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import Conflict, NotFound
from app.models import Reservation, ReservationStatus, Ride, RideStatus, User
from app.services import inventory


def utcnow() -> datetime:
    return datetime.now(UTC)


async def create_reservation(session: AsyncSession, user: User, station_id: int) -> Reservation:
    user_id = user.id
    in_ride = await session.scalar(
        select(Ride.id).where(Ride.user_id == user_id, Ride.status == RideStatus.in_progress)
    )
    if in_ride:
        raise Conflict("You can't reserve a bike during a ride")

    await inventory.reserve_bike(session, station_id)
    reservation = Reservation(
        user_id=user_id,
        station_id=station_id,
        status=ReservationStatus.active,
        expires_at=utcnow() + timedelta(minutes=settings.reservation_minutes),
    )
    session.add(reservation)
    try:
        await session.commit()
    except IntegrityError:
        # The partial unique index caught a second active reservation.
        # Rolling back also undoes the bike we just took.
        await session.rollback()
        raise Conflict("You already have an active reservation") from None
    await session.refresh(reservation)
    return reservation


async def get_active_reservation(session: AsyncSession, user: User) -> Reservation | None:
    return await session.scalar(
        select(Reservation).where(
            Reservation.user_id == user.id,
            Reservation.status == ReservationStatus.active,
            Reservation.expires_at > utcnow(),
        )
    )


async def cancel_reservation(session: AsyncSession, user: User, reservation_id: int) -> Reservation:
    reservation = await session.scalar(
        select(Reservation)
        .where(Reservation.id == reservation_id, Reservation.user_id == user.id)
        .with_for_update()
    )
    if reservation is None:
        raise NotFound("Reservation not found")
    if reservation.status != ReservationStatus.active:
        raise Conflict(f"Reservation is already {reservation.status.value}")

    reservation.status = ReservationStatus.cancelled
    await inventory.release_reservation(session, reservation.station_id)
    await session.commit()
    await session.refresh(reservation)
    return reservation


# One statement: expire overdue reservations and put their bikes back.
# Safe to run from several app instances at once; each row is updated exactly once.
_EXPIRE_SQL = text(
    """
    WITH expired AS (
        UPDATE reservations
        SET status = 'expired'
        WHERE status = 'active' AND expires_at <= now()
        RETURNING station_id
    ),
    per_station AS (
        SELECT station_id, count(*) AS n FROM expired GROUP BY station_id
    ),
    released AS (
        UPDATE stations s
        SET bikes_available = s.bikes_available + p.n,
            bikes_reserved  = s.bikes_reserved - p.n,
            updated_at      = now()
        FROM per_station p
        WHERE s.id = p.station_id
        RETURNING s.id
    )
    SELECT count(*) FROM expired
    """
)


async def expire_reservations(session: AsyncSession) -> int:
    """Expire overdue reservations. The caller commits."""
    return (await session.execute(_EXPIRE_SQL)).scalar_one()
