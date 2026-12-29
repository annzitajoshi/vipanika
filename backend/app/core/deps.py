from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.core import Business, Membership, User


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthContext:
    user: User
    business: Business
    membership: Membership

    @property
    def business_id(self) -> str:
        return self.business.id

    @property
    def user_id(self) -> str:
        return self.user.id

    @property
    def role(self) -> str:
        return self.membership.role


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Missing bearer authentication token.")
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise UnauthorizedError(str(exc)) from exc

    user_id = payload.get("sub")
    if not user_id:
        raise UnauthorizedError("Token missing subject claim.")

    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Authenticated user not found or inactive.")
    return user


def get_current_auth(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    """Resolve authenticated user + active tenant business strictly from the verified JWT.

    Never trusts a business_id supplied in the request body or query string.
    """
    if credentials is None or not credentials.credentials:
        raise UnauthorizedError("Missing bearer authentication token.")
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise UnauthorizedError(str(exc)) from exc

    user_id = payload.get("sub")
    business_id = payload.get("business_id")
    if not user_id:
        raise UnauthorizedError("Token missing subject claim.")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("Authenticated user not found or inactive.")

    if not business_id:
        membership = db.scalars(
            select(Membership).where(Membership.user_id == user.id)
        ).first()
        if membership is None:
            raise ForbiddenError("No business membership found. Create a business profile first.")
        business_id = membership.business_id
    else:
        membership = db.scalars(
            select(Membership).where(
                Membership.user_id == user.id,
                Membership.business_id == business_id,
            )
        ).first()
        if membership is None:
            raise ForbiddenError("You do not have access to this business.")

    business = db.get(Business, business_id)
    if business is None or not business.active:
        raise ForbiddenError("Business not found or inactive.")

    return AuthContext(user=user, business=business, membership=membership)


def require_roles(*allowed_roles: str) -> Callable[..., AuthContext]:
    def _checker(auth: AuthContext = Depends(get_current_auth)) -> AuthContext:
        if auth.role not in allowed_roles:
            raise ForbiddenError(
                f"Role '{auth.role}' is not permitted to perform this action.",
                details={"required_roles": list(allowed_roles)},
            )
        return auth

    return _checker
