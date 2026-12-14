import uuid
from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class UserOut(BaseModel):
    id: uuid.UUID
    email: str | None
    phone: str | None = None
    full_name: str
    role: str
    account_type: str = "staff"
    verification_status: str = "none"
    org_id: uuid.UUID | None
    status: str
    personal_quota: int | None = None
    org_name: str | None = None
    has_api_key: bool = False

    model_config = {"from_attributes": True}
