from datetime import datetime
import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.auth import HelpdeskStatus, UserRole, UserType


class OtpRequestIn(BaseModel):
    phone: str = Field(..., min_length=8, max_length=20)
    preferred_lang: str = Field(default="en", pattern="^(en|te|hi)$")


class OtpRequestOut(BaseModel):
    phone_e164: str
    expires_at: datetime
    delivery_mode: str
    demo_mode: bool


class OtpVerifyIn(BaseModel):
    phone: str = Field(..., min_length=8, max_length=20)
    code: str = Field(..., min_length=4, max_length=10)
    full_name: str | None = Field(default=None, max_length=200)
    preferred_lang: str = Field(default="en", pattern="^(en|te|hi)$")
    device_id: str | None = Field(default=None, max_length=128)


class StaffLoginIn(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    device_id: str | None = Field(default=None, max_length=128)


class RefreshTokenIn(BaseModel):
    refresh_token: str | None = None


class AssignedHelpdeskSummary(BaseModel):
    helpdesk_id: uuid.UUID
    code: str
    name: str
    zone: str
    assigned_role: UserRole


class UserMeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_type: UserType
    role: UserRole
    full_name: str
    email: str | None = None
    phone_e164: str | None = None
    preferred_lang: str
    is_active: bool
    helpdesks: list[AssignedHelpdeskSummary] = Field(default_factory=list)


class AuthResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    user: UserMeOut


class PublicHelpdeskOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    code: str
    name: str
    zone: str
    location_desc: str
    public_contact: str | None = None
    operating_status: HelpdeskStatus


class HelpdeskCreateIn(BaseModel):
    event_id: uuid.UUID
    code: str = Field(..., min_length=2, max_length=64)
    name: str = Field(..., min_length=2, max_length=200)
    zone: str = Field(..., min_length=2, max_length=120)
    location_desc: str = Field(..., min_length=2, max_length=500)
    public_contact: str | None = Field(default=None, max_length=64)
    operating_status: HelpdeskStatus = HelpdeskStatus.OPEN
    is_public_listed: bool = True


class HelpdeskUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    zone: str | None = Field(default=None, min_length=2, max_length=120)
    location_desc: str | None = Field(default=None, min_length=2, max_length=500)
    public_contact: str | None = Field(default=None, max_length=64)
    operating_status: HelpdeskStatus | None = None
    is_public_listed: bool | None = None
    manager_user_id: uuid.UUID | None = None


class AdminHelpdeskOut(PublicHelpdeskOut):
    event_id: uuid.UUID
    is_public_listed: bool
    manager_user_id: uuid.UUID | None = None


class StaffUserCreateIn(BaseModel):
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=200)
    role: UserRole
    preferred_lang: str = Field(default="en", pattern="^(en|te|hi)$")
    helpdesk_id: uuid.UUID | None = None
    event_id: uuid.UUID | None = None


class StaffUserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_type: UserType
    email: str | None = None
    phone_e164: str | None = None
    role: UserRole
    full_name: str
    preferred_lang: str
    is_active: bool
    created_at: datetime
