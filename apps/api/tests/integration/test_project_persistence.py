"""Project and track persistence integration tests."""
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sonicforge.database import Base
from sonicforge.models.project import ProjectModel
from sonicforge.models.track import TrackModel
from sonicforge.schemas.project import CreateProjectRequest, UpdateProjectRequest
from sonicforge.services.project_service import ProjectService


@pytest.fixture
async def session(tmp_path, monkeypatch):
    from sonicforge.config import settings

    monkeypatch.setattr(settings, "projects_root", tmp_path)
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


@pytest.mark.asyncio
async def test_create_update_and_sync_project(session):
    service = ProjectService(session)
    project = await service.create_project(CreateProjectRequest(name="Persistence Test", bpm=96))

    assert project["name"] == "Persistence Test"
    assert project["bpm"] == 96
    assert (service.storage.get_project_root(project["id"]) / "project.json").exists()

    updated = await service.update_project(
        project["id"],
        UpdateProjectRequest(name="Renamed", bpm=128, master_volume=0.65),
    )
    assert updated is not None
    assert updated["name"] == "Renamed"
    assert updated["bpm"] == 128
    assert updated["masterVolume"] == 0.65


@pytest.mark.asyncio
async def test_delete_project_removes_database_record_and_assets(session, tmp_path):
    service = ProjectService(session)
    project = await service.create_project(CreateProjectRequest(name="Delete Me"))
    asset_dir = service.storage.get_project_root(project["id"]) / "assets" / "imported"
    asset_dir.mkdir(parents=True, exist_ok=True)
    (asset_dir / "source.wav").write_text("test")

    assert await service.delete_project(project["id"]) is True
    assert await service.get_project(project["id"]) is None
    assert not service.storage.get_project_root(project["id"]).exists()


@pytest.mark.asyncio
async def test_track_clip_sync_updates_project_json(session):
    service = ProjectService(session)
    project = await service.create_project(CreateProjectRequest(name="Timeline Test", bpm=120))

    track = TrackModel(
        id="track-1",
        project_id=project["id"],
        name="Imported",
        volume=0.8,
        pan=-0.25,
        clips=[{
            "id": "clip-1",
            "asset_path": "assets/imported/source.wav",
            "assetPath": "assets/imported/source.wav",
            "start_beat": 2,
            "startBeat": 2,
            "duration_beats": 8,
            "durationBeats": 8,
            "trim_start": 0.5,
            "trimStart": 0.5,
            "trim_end": 1,
            "trimEnd": 1,
            "fade_in": 0,
            "fadeOut": 0,
            "volume": 1,
            "volumeEnvelope": [{"beat": 0, "value": 1}, {"beat": 4, "value": 0.5}],
            "volume_envelope": [{"beat": 0, "value": 1}, {"beat": 4, "value": 0.5}],
            "peaks": [0.2, 0.8],
        }],
    )
    session.add(track)
    await session.commit()
    await service.sync_project_file(project["id"])

    project_json = service.storage.get_project_root(project["id"]) / "project.json"
    assert project_json.exists()
    import json
    saved = json.loads(project_json.read_text(encoding="utf-8"))
    assert saved["tracks"][0]["id"] == "track-1"
    assert saved["tracks"][0]["clips"][0]["trimStart"] == 0.5
    assert saved["tracks"][0]["clips"][0]["volumeEnvelope"][1]["value"] == 0.5
