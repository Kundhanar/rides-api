"""Ride business logic: unlock a bike, ride, dock it and get charged."""

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.errors import BadRequest, Conflict, NotFound
from app.models import Reservation, ReservationStatus, Ride, RideStatus, User
from app.services import inventory
from app.services.pricing import ride_cost_cents
from app.services.reservations import utcnow


async def start_ride(session: AsyncSession, user: User, station_id: int | None) -> Ride:
    user_id = user.id
    if await session.scalar(
        select(Ride.id).where(Ride.user_id == user_id, Ride.status == RideStatus.in_progress)
    ):
        raise Conflict("You already have a ride in progress")

    # Lock the reservation row so the expiry job can't expire it mid-request.
    reservation = await session.scalar(
        select(Reservation)
        .where(Reservation.user_id == user_id, Reservation.status == ReservationStatus.active)
        .with_for_update()
    )
    now = utcnow()

    if reservation is not None and reservation.expires_at > now:
        if station_id is not None and station_id != reservation.station_id:
            raise Conflict(
                f"Your reservation is at station {reservation.station_id}; "
                "cancel it to ride from another station"
            )
        await inventory.unlock_reserved_bike(session, reservation.station_id)
        reservation.status = ReservationStatus.used
        ride = Ride(
            user_id=user_id,
            start_station_id=reservation.station_id,
            reservation_id=reservation.id,
            status=RideStatus.in_progress,
            started_at=now,
        )
    else:
        if reservation is not None:
            # Overdue but the background job hasn't run yet: expire it now.
            reservation.status = ReservationStatus.expired
            await inventory.release_reservation(session, reservation.station_id)
        if station_id is None:
            raise BadRequest("station_id is required when you have no active reservation")
        await inventory.unlock_bike(session, station_id)
        ride = Ride(
            user_id=user_id,
            start_station_id=station_id,
            status=RideStatus.in_progress,
            started_at=now,
        )

    session.add(ride)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise Conflict("You already have a ride in progress") from None
    await session.refresh(ride)
    return ride


async def end_ride(session: AsyncSession, user: User, ride_id: int, station_id: int) -> Ride:
    ride = await session.scalar(
        select(Ride).where(Ride.id == ride_id, Ride.user_id == user.id).with_for_update()
    )
    if ride is None:
        raise NotFound("Ride not found")

    if ride.status == RideStatus.completed:
        # Idempotent: a client retrying after a timeout gets the same result,
        # instead of an error or a second charge.
        if ride.end_station_id == station_id:
            return ride
        raise Conflict("Ride has already ended at a different station")

    await inventory.dock_bike(session, station_id)
    now = utcnow()
    duration = max(int((now - ride.started_at).total_seconds()), 0)
    ride.status = RideStatus.completed
    ride.end_station_id = station_id
    ride.ended_at = now
    ride.duration_seconds = duration
    ride.cost_cents = ride_cost_cents(duration, settings.unlock_fee_cents, settings.per_minute_cents)
    await session.commit()
    await session.refresh(ride)
    return ride


async def get_ride(session: AsyncSession, user: User, ride_id: int) -> Ride:
    ride = await session.scalar(select(Ride).where(Ride.id == ride_id, Ride.user_id == user.id))
    if ride is None:
        raise NotFound("Ride not found")
    return ride


async def list_rides(session: AsyncSession, user: User, limit: int, offset: int) -> tuple[list[Ride], int]:
    base = select(Ride).where(Ride.user_id == user.id)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = await session.scalars(
        base.order_by(Ride.started_at.desc(), Ride.id.desc()).limit(limit).offset(offset)
    )
    return list(rows), total or 0
