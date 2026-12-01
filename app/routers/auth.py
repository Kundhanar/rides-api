from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.config import settings
from app.deps import CurrentUser, SessionDep
from app.errors import Conflict, Unauthorized
from app.models import User
from app.schemas import Token, UserCreate, UserOut
from app.security import DUMMY_HASH, create_access_token, hash_password, verify_password

router = APIRouter(tags=["auth"])


@router.post("/auth/register", response_model=UserOut, status_code=201)
async def register(body: UserCreate, session: SessionDep):
    user = User(email=body.email, hashed_password=hash_password(body.password))
    session.add(user)
    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        raise Conflict("Email is already registered") from None
    await session.refresh(user)
    return user


@router.post("/auth/token", response_model=Token)
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], session: SessionDep):
    """OAuth2 password flow. Send the email as `username`."""
    user = await session.scalar(select(User).where(User.email == form.username.lower()))
    if user is None:
        verify_password(form.password, DUMMY_HASH)  # same timing as a real check
        raise Unauthorized("Incorrect email or password")
    if not verify_password(form.password, user.hashed_password):
        raise Unauthorized("Incorrect email or password")
    return Token(
        access_token=create_access_token(user.id),
        expires_in=settings.access_token_minutes * 60,
    )


@router.get("/users/me", response_model=UserOut)
async def me(user: CurrentUser):
    return user
