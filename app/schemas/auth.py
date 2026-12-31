from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator


class RegisterRequest(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    business_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: SecretStr = Field(min_length=12, max_length=128)
    business_timezone: str = Field(default="Africa/Lagos", min_length=1, max_length=64)

    @field_validator("business_name")
    @classmethod
    def normalize_business_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("Business name must contain at least two non-space characters")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> EmailStr:
        return str(value).strip().casefold()

    @field_validator("business_timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Business timezone must be a valid IANA timezone") from exc
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True, extra="forbid")

    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> EmailStr:
        return str(value).strip().casefold()


class WorkspaceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    business_name: str = Field(min_length=2, max_length=160)
    business_timezone: str = Field(default="Africa/Lagos", min_length=1, max_length=64)

    @field_validator("business_name")
    @classmethod
    def normalize_workspace_name(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if len(normalized) < 2:
            raise ValueError("Business name must contain at least two non-space characters")
        return normalized

    @field_validator("business_timezone")
    @classmethod
    def validate_workspace_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Business timezone must be a valid IANA timezone") from exc
        return value


class WorkspaceSelectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tenant_id: str = Field(min_length=36, max_length=36)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    scope: str


class WorkspaceResponse(BaseModel):
    tenant_id: str
    business_id: str | None
    business_name: str
    status: str
    role: str


class CurrentUserResponse(BaseModel):
    id: str
    tenant_id: str
    business_id: str | None
    business_name: str
    email: EmailStr
    role: str
