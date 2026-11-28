from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr
from app.modules.users.models import Role


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    full_name: str
    role: Role
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime


class UserCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=200)
    role: Role = Role.SALES
    password: SecretStr = Field(min_length=12, max_length=1024)


class UserPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    email: EmailStr | None = None
    full_name: str | None = Field(default=None, min_length=1, max_length=200)


class RolePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Role


class StatusPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    is_active: bool


class UserList(BaseModel):
    items: list[UserResponse]
    total: int
    page: int
    page_size: int
