"""Export route integration tests."""
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sonicforge.api import export_routes
from sonicforge.database import Base
from sonicforge.models.project import ProjectModel
from sonicforge.models.track import TrackModel
from sonicforge.api.export_routes import ExportRequest


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_export_route_passes_project_tracks_to_renderer(session, monkeypatch):
    session.add(ProjectModel(
        id="project-1",
        name="Route Test",
        bpm=100,
        master_volume=0.75,
    ))
    session.add(TrackModel(
        id="track-1",
        project_id="project-1",
        name="Track 1",
        volume=0.8,
        pan=-0.25,
        clips=[{
            "id": "clip-1",
            "asset_path": "assets/imported/source.wav",
            "start_beat": 4,
            "duration_beats": 8,
        }],
    ))
    await session.commit()

    captured = {}

    def start_export(**kwargs):
        captured.update(kwargs)
        return "export-job-1"

    monkeypatch.setattr(export_routes.export_service, "start_export", start_export)
    result = await export_routes.export_project(
        "project-1",
        ExportRequest(format="flac", sample_rate=48000, bit_depth=24),
        session,
    )

    assert result["id"] == "export-job-1"
    assert captured["tracks_data"][0]["id"] == "track-1"
    assert captured["tracks_data"][0]["clips"][0]["id"] == "clip-1"
    assert captured["bpm"] == 100
    assert captured["master_volume"] == 0.75
    assert captured["format"] == "flac"
