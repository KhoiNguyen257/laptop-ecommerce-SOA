from typing import Literal
from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class CreateStaffUserRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=72)
    role_id: int = Field(ge=1)


class UpdatePermissionRequest(BaseModel):
    action: Literal["GRANT", "REVOKE"]
    permission_code: int = Field(ge=1000)