"""Request and response models (the API contract)."""

from datetime import datetime
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, EmailStr, Field, computed_field, field_validator, model_validator

from app.models import ReservationStatus, RideStatus

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


# ---- Users & auth ---------------------------------------------------------


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, v: str) -> str:
        return v.lower()

    @field_validator("password")
    @classmethod
    def bcrypt_byte_limit(cls, v: str) -> str:
        if len(v.encode()) > 72:
            raise ValueError("password must be at most 72 bytes")
        return v


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    is_admin: bool
    created_at: datetime


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


# ---- Stations --------------------------------------------------------------


class StationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)
    capacity: int = Field(gt=0, le=200)
    bikes_available: int = Field(ge=0)

    @model_validator(mode="after")
    def bikes_fit(self):
        if self.bikes_available > self.capacity:
            raise ValueError("bikes_available cannot exceed capacity")
        return self


class StationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    capacity: int | None = Field(default=None, gt=0, le=200)
    bikes_available: int | None = Field(default=None, ge=0)


class StationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    lat: float
    lon: float
    capacity: int
    bikes_available: int
    bikes_reserved: int
    updated_at: datetime

    @computed_field
    @property
    def docks_available(self) -> int:
        return self.capacity - self.bikes_available - self.bikes_reserved


# ---- Reservations ------------------------------------------------------------


class ReservationCreate(BaseModel):
    station_id: int


class ReservationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    station_id: int
    status: ReservationStatus
    created_at: datetime
    expires_at: datetime


# ---- Rides -------------------------------------------------------------------


class RideStart(BaseModel):
    station_id: int | None = Field(
        default=None,
        description="Required unless you have an active reservation, which is used automatically.",
    )


class RideEnd(BaseModel):
    station_id: int


class RideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status: RideStatus
    start_station_id: int
    end_station_id: int | None
    reservation_id: int | None
    started_at: datetime
    ended_at: datetime | None
    duration_seconds: int | None
    cost_cents: int | None
