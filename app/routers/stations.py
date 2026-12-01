from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.deps import AdminUser, SessionDep
from app.errors import Conflict, NotFound
from app.models import Station
from app.schemas import Page, StationCreate, StationOut, StationUpdate

router = APIRouter(prefix="/stations", tags=["stations"])


@router.get("", response_model=Page[StationOut])
async def list_stations(
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    min_bikes: Annotated[int, Query(ge=0, description="Only stations with at least this many bikes")] = 0,
):
    base = select(Station).where(Station.bikes_available >= min_bikes)
    total = await session.scalar(select(func.count()).select_from(base.subquery()))
    rows = await session.scalars(base.order_by(Station.id).limit(limit).offset(offset))
    return Page[StationOut](
        items=[StationOut.model_validate(s) for s in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )


@router.get("/{station_id}", response_model=StationOut)
async def get_station(station_id: int, session: SessionDep):
    station = await session.get(Station, station_id)
    if station is None:
        raise NotFound(f"Station {station_id} not found")
    return station


@router.post("", response_model=StationOut, status_code=201)
async def create_station(body: StationCreate, session: SessionDep, _: AdminUser):
    station = Station(**body.model_dump(), bikes_reserved=0)
    session.add(station)
    await session.commit()
    await session.refresh(station)
    return station


@router.patch("/{station_id}", response_model=StationOut)
async def update_station(station_id: int, body: StationUpdate, session: SessionDep, _: AdminUser):
    # Lock the row so this edit can't overwrite a concurrent reservation.
    station = await session.scalar(select(Station).where(Station.id == station_id).with_for_update())
    if station is None:
        raise NotFound(f"Station {station_id} not found")
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(station, field, value)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise Conflict("Update would put more bikes at the station than it has docks") from None
    await session.refresh(station)
    return station
