"""Request and response bodies of the API (Pydantic)."""

import re
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.services.security import MAX_PASSWORD_LENGTH, MIN_PASSWORD_LENGTH
from domain.firms import normalize_firms
from domain.types import Format, Gpa, Track

HSG_DOMAIN = "@student.unisg.ch"  # FR-1
_LOCAL_PART = re.compile(r"^[a-z0-9._%+-]+$")

Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Firm = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Language = Annotated[str, StringConstraints(pattern=r"^[a-z]{2}$")]  # ISO 639-1, e.g. "de"
Count = Annotated[int, Field(ge=0, le=20)]


def normalize_hsg_email(value: str) -> str:
    """FR-1: only @student.unisg.ch, in any capitalisation; stored in lower case (CHECK in DB)."""
    email = value.strip().lower()
    local, _, domain = email.rpartition("@")
    if "@" + domain != HSG_DOMAIN or not local or not _LOCAL_PART.match(local):
        raise ValueError(f"Use your HSG address ending in {HSG_DOMAIN}.")
    return email


HsgEmail = Annotated[str, Field(max_length=254)]
Password = Annotated[str, Field(min_length=MIN_PASSWORD_LENGTH, max_length=MAX_PASSWORD_LENGTH)]


class ProfileIn(BaseModel):
    """FR-3, FR-3a, FR-3b and the optional target firms. Confirmed by the student (FR-21)."""

    model_config = ConfigDict(extra="forbid")

    name: Text120
    programme: Text120
    semester: int = Field(ge=1, le=20)
    tracks: list[Track] = Field(min_length=1)
    formats: list[Format] = Field(min_length=1)
    languages: list[Language] = Field(min_length=1, max_length=10)
    gpa: Gpa | None = None
    internships_tier1: Count = 0
    internships_tier2: Count = 0
    internships_tier3: Count = 0
    target_firms: list[Firm] = Field(default_factory=list, max_length=10)

    @field_validator("tracks", "formats", "languages")
    @classmethod
    def _unique(cls, values: list) -> list:
        return list(dict.fromkeys(values))

    @field_validator("target_firms")
    @classmethod
    def _normalise_firms(cls, values: list[str]) -> list[str]:
        return normalize_firms(values)


class ProfileOut(ProfileIn):
    model_config = ConfigDict(extra="ignore", from_attributes=True)


class RegisterIn(BaseModel):
    email: HsgEmail
    password: Password
    profile: ProfileIn

    @field_validator("email")
    @classmethod
    def _hsg_only(cls, value: str) -> str:
        return normalize_hsg_email(value)


class ConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class LoginIn(BaseModel):
    email: str = Field(max_length=254)
    password: str = Field(max_length=MAX_PASSWORD_LENGTH)


class ResetRequestIn(BaseModel):
    email: str = Field(max_length=254)


class ResetConfirmIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    password: Password


class MeOut(BaseModel):
    id: int
    email: str
    profile: ProfileOut | None


class Accepted(BaseModel):
    status: str = "accepted"
