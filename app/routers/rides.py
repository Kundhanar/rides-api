from typing import Annotated

from fastapi import APIRouter, Query

from app.deps import CurrentUser, SessionDep
from app.schemas import Page, RideEnd, RideOut, RideStart
from app.services import rides

router = APIRouter(prefix="/rides", tags=["rides"])


@router.post("", response_model=RideOut, status_code=201)
async def start_ride(body: RideStart, user: CurrentUser, session: SessionDep):
    """Unlock a bike. Uses your active reservation if you have one."""
    return await rides.start_ride(session, user, body.station_id)


@router.post("/{ride_id}/end", response_model=RideOut)
async def end_ride(ride_id: int, body: RideEnd, user: CurrentUser, session: SessionDep):
    """Dock the bike and get charged. Safe to retry."""
    return await rides.end_ride(session, user, ride_id, body.station_id)


@router.get("", response_model=Page[RideOut])
async def ride_history(
    user: CurrentUser,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = await rides.list_rides(session, user, limit, offset)
    return Page[RideOut](
        items=[RideOut.model_validate(r) for r in items], total=total, limit=limit, offset=offset
    )


@router.get("/{ride_id}", response_model=RideOut)
async def get_ride(ride_id: int, user: CurrentUser, session: SessionDep):
    return await rides.get_ride(session, user, ride_id)
