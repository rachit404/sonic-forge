"""Persistent studio identity and workflow defaults."""
from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from sonicforge.database import Base


class StudioProfileModel(Base):
    __tablename__ = "studio_profile"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default="local")
    data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
