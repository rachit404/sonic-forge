"""SQLAlchemy model for persisted music projects."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from sonicforge.database import Base


class ProjectModel(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    bpm: Mapped[int] = mapped_column(Integer, nullable=False, default=120, server_default="120")
    master_volume: Mapped[float] = mapped_column(
        Float, nullable=False, default=1.0, server_default="1.0"
    )
    time_signature_num: Mapped[int] = mapped_column(
        Integer, nullable=False, default=4, server_default="4"
    )
    time_signature_den: Mapped[int] = mapped_column(
        Integer, nullable=False, default=4, server_default="4"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    tracks: Mapped[list[TrackModel]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
    generation_jobs: Mapped[list[GenerationJobModel]] = relationship(
        back_populates="project", cascade="all, delete-orphan", passive_deletes=True
    )
