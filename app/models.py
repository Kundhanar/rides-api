"""Database models.

Inventory invariant, enforced by a CHECK constraint in the database:
    bikes_available + bikes_reserved <= capacity
A reserved bike is still physically docked, so it occupies a dock.
"""

import enum
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


class ReservationStatus(enum.StrEnum):
    active = "active"
    used = "used"
    expired = "expired"
    cancelled = "cancelled"


class RideStatus(enum.StrEnum):
    in_progress = "in_progress"
    completed = "completed"


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(100))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Station(Base):
    __tablename__ = "stations"
    __table_args__ = (
        CheckConstraint("capacity > 0", name="ck_stations_capacity_positive"),
        CheckConstraint(
            "bikes_available >= 0 AND bikes_reserved >= 0 AND bikes_available + bikes_reserved <= capacity",
            name="ck_stations_inventory",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    lat: Mapped[float] = mapped_column(Float)
    lon: Mapped[float] = mapped_column(Float)
    capacity: Mapped[int] = mapped_column(Integer)
    bikes_available: Mapped[int] = mapped_column(Integer)
    bikes_reserved: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        # A user can hold at most one active reservation. The database enforces it,
        # so two simultaneous requests can't both succeed.
        Index(
            "uq_reservations_one_active_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'active'"),
        ),
        Index(
            "ix_reservations_active_expiry",
            "expires_at",
            postgresql_where=text("status = 'active'"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"), index=True)
    status: Mapped[ReservationStatus] = mapped_column(
        Enum(ReservationStatus, name="reservation_status"), default=ReservationStatus.active
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Ride(Base):
    __tablename__ = "rides"
    __table_args__ = (
        Index(
            "uq_rides_one_in_progress_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("status = 'in_progress'"),
        ),
        Index("ix_rides_user_started", "user_id", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    start_station_id: Mapped[int] = mapped_column(ForeignKey("stations.id"))
    end_station_id: Mapped[int | None] = mapped_column(ForeignKey("stations.id"))
    reservation_id: Mapped[int | None] = mapped_column(ForeignKey("reservations.id"))
    status: Mapped[RideStatus] = mapped_column(
        Enum(RideStatus, name="ride_status"), default=RideStatus.in_progress
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_seconds: Mapped[int | None] = mapped_column(Integer)
    cost_cents: Mapped[int | None] = mapped_column(Integer)  # money as integer cents
