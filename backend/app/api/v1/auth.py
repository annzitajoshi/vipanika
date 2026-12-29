from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import AuthContext, get_current_auth, get_current_user
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, UnauthorizedError
from app.core.security import create_access_token, hash_password, verify_password
from app.db.session import get_db
from app.models.core import Business, Membership, User
from app.schemas.auth import (
    BusinessCreate,
    BusinessResponse,
    BusinessSwitchResponse,
    BusinessUpdate,
    LoginRequest,
    TokenResponse,
    UserRegisterRequest,
)
from app.services.audit import record_audit_event


router = APIRouter(tags=["Auth & Businesses"])


@router.post("/auth/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: UserRegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    existing = db.scalars(select(User).where(User.email == payload.email.lower())).first()
    if existing:
        raise ConflictError("An account with this email already exists.")

    user = User(
        email=payload.email.lower(),
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()

    business_id: str | None = None
    role = "owner"
    if payload.business_name:
        biz = Business(
            name=payload.business_name,
            sector=payload.sector,
            location=payload.location,
            region=payload.region,
            timezone=payload.timezone,
            currency=payload.currency,
        )
        db.add(biz)
        db.flush()
        membership = Membership(user_id=user.id, business_id=biz.id, role="owner")
        db.add(membership)
        business_id = biz.id
        record_audit_event(
            db,
            business_id=biz.id,
            actor_user_id=user.id,
            action="business_created",
            entity_type="business",
            entity_id=biz.id,
            summary=f"Created business '{biz.name}'",
        )

    db.commit()
    settings = get_settings()
    token = create_access_token(subject=user.id, business_id=business_id, role=role)
    return TokenResponse(
        access_token=token,
        expires_in=settings.access_token_expire_minutes * 60,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        business_id=business_id,
        role=role,
    )


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalars(select(User).where(User.email == payload.email.lower())).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise UnauthorizedError("Invalid email or password.")

    if payload.business_id:
        membership = db.scalars(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.business_id == payload.business_id,
            )
        ).first()
        if membership is None:
            raise ForbiddenError("You do not have access to the requested business.")
    else:
        membership = db.scalars(select(Membership).where(Membership.user_id == user.id)).first()

    settings = get_settings()
    biz_id = membership.business_id if membership else None
    role = membership.role if membership else "owner"
    token = create_access_token(subject=user.id, business_id=biz_id, role=role)
    return TokenResponse(
        access_token=token,
        expires_in=settings.access_token_expire_minutes * 60,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        business_id=biz_id,
        role=role,
    )


@router.get("/auth/me")
def get_me(auth: AuthContext = Depends(get_current_auth)) -> dict:
    return {
        "user_id": auth.user_id,
        "email": auth.user.email,
        "full_name": auth.user.full_name,
        "role": auth.role,
        "business": BusinessResponse.model_validate(auth.business).model_dump(mode="json"),
    }


@router.post("/businesses", response_model=BusinessSwitchResponse, status_code=status.HTTP_201_CREATED)
def create_business(
    payload: BusinessCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessSwitchResponse:
    if payload.code:
        dup = db.scalars(select(Business).where(Business.code == payload.code)).first()
        if dup:
            raise ConflictError(f"Business code '{payload.code}' is already in use.")

    biz = Business(**payload.model_dump())
    db.add(biz)
    db.flush()
    db.add(Membership(user_id=user.id, business_id=biz.id, role="owner"))
    record_audit_event(
        db,
        business_id=biz.id,
        actor_user_id=user.id,
        action="business_created",
        entity_type="business",
        entity_id=biz.id,
        summary=f"Created business '{biz.name}'",
    )
    db.commit()
    db.refresh(biz)

    settings = get_settings()
    token = create_access_token(subject=user.id, business_id=biz.id, role="owner")
    return BusinessSwitchResponse(
        access_token=token,
        expires_in=settings.access_token_expire_minutes * 60,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        business_id=biz.id,
        role="owner",
        business=BusinessResponse.model_validate(biz),
    )


@router.get("/businesses", response_model=list[BusinessResponse])
def list_my_businesses(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[BusinessResponse]:
    biz_ids = db.scalars(select(Membership.business_id).where(Membership.user_id == user.id)).all()
    if not biz_ids:
        return []
    businesses = db.scalars(select(Business).where(Business.id.in_(biz_ids))).all()
    return [BusinessResponse.model_validate(b) for b in businesses]


@router.get("/businesses/current", response_model=BusinessResponse)
def get_current_business(auth: AuthContext = Depends(get_current_auth)) -> BusinessResponse:
    return BusinessResponse.model_validate(auth.business)


@router.patch("/businesses/current", response_model=BusinessResponse)
def update_current_business(
    payload: BusinessUpdate,
    auth: AuthContext = Depends(get_current_auth),
    db: Session = Depends(get_db),
) -> BusinessResponse:
    if auth.role not in {"owner", "manager"}:
        raise ForbiddenError("Only owners or managers can update business settings.")
    biz = db.get(Business, auth.business_id)
    if biz is None:
        raise NotFoundError("Business not found.")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(biz, field, value)
    db.commit()
    db.refresh(biz)
    return BusinessResponse.model_validate(biz)


@router.post("/businesses/{business_id}/switch", response_model=BusinessSwitchResponse)
def switch_business(
    business_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> BusinessSwitchResponse:
    membership = db.scalars(
        select(Membership).where(
            Membership.user_id == user.id,
            Membership.business_id == business_id,
        )
    ).first()
    if membership is None:
        raise ForbiddenError("You do not have access to this business.")
    biz = db.get(Business, business_id)
    if biz is None:
        raise NotFoundError("Business not found.")
    settings = get_settings()
    token = create_access_token(subject=user.id, business_id=biz.id, role=membership.role)
    return BusinessSwitchResponse(
        access_token=token,
        expires_in=settings.access_token_expire_minutes * 60,
        user_id=user.id,
        email=user.email,
        full_name=user.full_name,
        business_id=biz.id,
        role=membership.role,
        business=BusinessResponse.model_validate(biz),
    )
