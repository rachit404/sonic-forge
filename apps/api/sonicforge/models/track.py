"""SQLAlchemy model for persisted project tracks."""
from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, Float, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sonicforge.database import Base


class TrackModel(Base):
    __tablename__ = "tracks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    project_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False, default="Track")
    volume: Mapped[float] = mapped_column(Float, nullable=False, default=1.0, server_default="1.0")
    pan: Mapped[float] = mapped_column(Float, nullable=False, default=0.0, server_default="0.0")
    muted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    solo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="0")
    color: Mapped[str] = mapped_column(
        String(32), nullable=False, default="#4a9eff", server_default="#4a9eff"
    )
    order_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    clips: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    project: Mapped[ProjectModel] = relationship(back_populates="tracks")
