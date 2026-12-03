"""Authentication and admin login API routes."""

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, verify_csrf
from app.auth.service import (
    claim_guest_rtis,
    create_session,
    revoke_session,
)
from app.core.config import Settings, get_settings
from app.core.db import get_db
from app.core.security import (
    SESSION_COOKIE_NAME,
    clear_session_cookie,
    hash_password,
    set_session_cookie,
    verify_password,
)
from app.models.user import User

router = APIRouter(tags=["auth"])


class RegisterRequest(BaseModel):
    """Payload for citizen account registration."""

    email: str | None = Field(default=None, max_length=255)
    phone: str | None = Field(default=None, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    full_name: str | None = Field(default=None, max_length=255)
    preferred_language: str = Field(default="hi", max_length=8)
    guest_token: str | None = None

    @model_validator(mode="after")
    def _require_email_or_phone(self) -> "RegisterRequest":
        if not (self.email or self.phone):
            raise ValueError("Either email or phone is required")
        return self


class LoginRequest(BaseModel):
    """Payload for citizen or admin login."""

    identifier: str = Field(min_length=1, max_length=255)
    password: str = Field(min_length=1, max_length=128)
    guest_token: str | None = None


class UserResponse(BaseModel):
    """Publicly safe user profile representation."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str | None
    phone: str | None
    role: str
    full_name: str | None
    preferred_language: str
    bpl_card_holder: bool


class AuthResponse(BaseModel):
    """Response returned on successful register or login."""

    user: UserResponse
    claimed_drafts: int = 0


async def _find_user_by_identifier(db: AsyncSession, identifier: str) -> User | None:
    stmt = select(User).where(
        or_(User.email == identifier, User.phone == identifier)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


@router.post(
    "/api/auth/register",
    response_model=AuthResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    body: RegisterRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Register a new citizen account, claim any guest drafts, and set session cookie."""
    filters = []
    if body.email:
        filters.append(User.email == body.email)
    if body.phone:
        filters.append(User.phone == body.phone)
    existing = (await db.execute(select(User).where(or_(*filters)))).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Account with this email or phone already exists",
        )

    user = User(
        email=body.email,
        phone=body.phone,
        password_hash=hash_password(body.password),
        role="citizen",
        full_name=body.full_name,
        preferred_language=body.preferred_language,
    )
    db.add(user)
    await db.flush()

    claimed = 0
    if body.guest_token:
        claimed = await claim_guest_rtis(db, user.id, body.guest_token)

    raw_token, _ = await create_session(
        db,
        user.id,
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()
    set_session_cookie(response, raw_token, debug=settings.debug)
    return AuthResponse(user=UserResponse.model_validate(user), claimed_drafts=claimed)


@router.post("/api/auth/login", response_model=AuthResponse)
async def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate a user by email or phone, claim guest drafts, and set session cookie."""
    user = await _find_user_by_identifier(db, body.identifier)
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )

    claimed = 0
    if body.guest_token:
        claimed = await claim_guest_rtis(db, user.id, body.guest_token)

    raw_token, _ = await create_session(
        db,
        user.id,
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()
    set_session_cookie(response, raw_token, debug=settings.debug)
    return AuthResponse(user=UserResponse.model_validate(user), claimed_drafts=claimed)


@router.post("/api/auth/logout", dependencies=[Depends(verify_csrf)])
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    """Revoke the current session token and clear the rti_session cookie."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if token:
        await revoke_session(db, token)
        await db.commit()
    clear_session_cookie(response, debug=settings.debug)
    return {"status": "ok"}


@router.get("/api/auth/me", response_model=UserResponse)
async def me(user: User = Depends(get_current_user)) -> UserResponse:
    """Return the currently authenticated user's profile."""
    return UserResponse.model_validate(user)


@router.post("/api/admin/auth/login", response_model=AuthResponse)
async def admin_login(
    body: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AuthResponse:
    """Authenticate an admin user; strictly rejects non-admin roles with 403."""
    user = await _find_user_by_identifier(db, body.identifier)
    if user is None or not verify_password(body.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
        )
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin privileges required",
        )

    raw_token, _ = await create_session(
        db,
        user.id,
        user_agent=request.headers.get("user-agent"),
    )
    await db.commit()
    set_session_cookie(response, raw_token, debug=settings.debug)
    return AuthResponse(user=UserResponse.model_validate(user), claimed_drafts=0)
