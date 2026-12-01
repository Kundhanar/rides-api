from fastapi import APIRouter

from app.deps import CurrentUser, SessionDep
from app.schemas import ReservationCreate, ReservationOut
from app.services import reservations

router = APIRouter(prefix="/reservations", tags=["reservations"])


@router.post("", response_model=ReservationOut, status_code=201)
async def create_reservation(body: ReservationCreate, user: CurrentUser, session: SessionDep):
    """Hold a bike at a station for a few minutes."""
    return await reservations.create_reservation(session, user, body.station_id)


@router.get("/active", response_model=ReservationOut | None)
async def active_reservation(user: CurrentUser, session: SessionDep):
    return await reservations.get_active_reservation(session, user)


@router.delete("/{reservation_id}", response_model=ReservationOut)
async def cancel_reservation(reservation_id: int, user: CurrentUser, session: SessionDep):
    return await reservations.cancel_reservation(session, user, reservation_id)
