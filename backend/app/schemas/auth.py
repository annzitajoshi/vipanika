from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class UserRegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(min_length=1, max_length=200)
    business_name: Optional[str] = Field(default=None, max_length=200)
    sector: str = Field(default="grocery", max_length=100)
    location: Optional[str] = Field(default=None, max_length=200)
    region: Optional[str] = Field(default="Kerala", max_length=100)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    currency: str = Field(default="INR", max_length=10)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    business_id: Optional[str] = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: str
    email: str
    full_name: str
    business_id: Optional[str] = None
    role: str


class BusinessCreate(BaseModel):
    code: Optional[str] = Field(default=None, max_length=64)
    name: str = Field(min_length=1, max_length=200)
    sector: str = Field(default="grocery", max_length=100)
    location: Optional[str] = Field(default=None, max_length=200)
    region: Optional[str] = Field(default="Kerala", max_length=100)
    timezone: str = Field(default="Asia/Kolkata", max_length=64)
    currency: str = Field(default="INR", max_length=10)
    opening_days: str = Field(default="Mon,Tue,Wed,Thu,Fri,Sat,Sun", max_length=100)
    opening_hours: Optional[str] = Field(default=None, max_length=120)
    sales_channels: Optional[list[str]] = Field(default_factory=lambda: ["in_store"])


class BusinessUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    sector: Optional[str] = Field(default=None, max_length=100)
    location: Optional[str] = Field(default=None, max_length=200)
    region: Optional[str] = Field(default=None, max_length=100)
    timezone: Optional[str] = Field(default=None, max_length=64)
    currency: Optional[str] = Field(default=None, max_length=10)
    opening_days: Optional[str] = Field(default=None, max_length=100)
    opening_hours: Optional[str] = Field(default=None, max_length=120)
    sales_channels: Optional[list[str]] = None
    settings_json: Optional[dict] = None


class BusinessResponse(ORMModel):
    id: str
    code: Optional[str] = None
    name: str
    sector: str
    location: Optional[str] = None
    region: Optional[str] = None
    timezone: str
    currency: str
    opening_days: str
    opening_hours: Optional[str] = None
    sales_channels: Optional[list[str]] = None
    forecasts_stale: bool
    active: bool
    created_at: datetime
    updated_at: datetime


class BusinessSwitchResponse(TokenResponse):
    business: BusinessResponse


class MembershipResponse(ORMModel):
    id: str
    user_id: str
    business_id: str
    role: str
    created_at: datetime
