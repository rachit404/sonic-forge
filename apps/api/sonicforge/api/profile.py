"""Local studio profile and default workflow preferences."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sonicforge.database import get_session
from sonicforge.models.studio_profile import StudioProfileModel

router = APIRouter()
PROFILE_ID = "local"
DEFAULT_PROFILE = {
    "display_name": "",
    "pronouns": "",
    "role": "",
    "bio": "",
    "genres": [],
    "default_bpm": 120,
}
ShortText = Annotated[str, StringConstraints(max_length=64)]
GenreText = Annotated[str, StringConstraints(min_length=1, max_length=32)]


class StudioProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: ShortText | None = None
    pronouns: ShortText | None = None
    role: ShortText | None = None
    bio: Annotated[str, StringConstraints(max_length=240)] | None = None
    genres: list[GenreText] | None = Field(default=None, max_length=5)
    default_bpm: int | None = Field(default=None, ge=20, le=300)

    @field_validator("genres")
    @classmethod
    def normalize_genres(cls, genres: list[str] | None) -> list[str] | None:
        if genres is None:
            return None
        normalized = [genre.strip() for genre in genres]
        if any(not genre for genre in normalized):
            raise ValueError("Genres cannot be blank")
        return list(dict.fromkeys(normalized))


def _profile_response(data: dict) -> dict:
    return {**DEFAULT_PROFILE, **data}


async def _get_profile(session: AsyncSession) -> StudioProfileModel | None:
    result = await session.execute(
        select(StudioProfileModel).where(StudioProfileModel.id == PROFILE_ID)
    )
    return result.scalar_one_or_none()


@router.get("")
async def get_studio_profile(
    session: AsyncSession = Depends(get_session),
) -> dict:
    profile = await _get_profile(session)
    return _profile_response(profile.data if profile else {})


@router.patch("")
async def update_studio_profile(
    req: StudioProfileUpdate,
    session: AsyncSession = Depends(get_session),
) -> dict:
    updates = req.model_dump(exclude_unset=True)
    if "display_name" in updates and updates["display_name"] is not None:
        updates["display_name"] = updates["display_name"].strip()
    for key in ("pronouns", "role", "bio"):
        if key in updates and updates[key] is not None:
            updates[key] = updates[key].strip()

    profile = await _get_profile(session)
    if profile is None:
        profile = StudioProfileModel(id=PROFILE_ID, data=dict(DEFAULT_PROFILE))
        session.add(profile)
    profile.data = {**DEFAULT_PROFILE, **profile.data, **updates}
    await session.flush()
    return _profile_response(profile.data)
