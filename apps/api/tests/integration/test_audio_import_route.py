import io
import wave

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from starlette.datastructures import UploadFile

from sonicforge.api import audio
from sonicforge.config import settings
from sonicforge.database import Base
from sonicforge.models.project import ProjectModel


@pytest.mark.asyncio
async def test_import_audio_saves_valid_upload(tmp_path, monkeypatch):
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)

    source = io.BytesIO()
    with wave.open(source, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(44100)
        file.writeframes(b"\0\0" * 4410)
    source.seek(0)
    monkeypatch.setattr(settings, "projects_root", tmp_path)

    try:
        async with maker() as session:
            session.add(ProjectModel(id="project-1", name="Import Test"))
            await session.commit()
            result = await audio.import_audio(
                project_id="project-1",
                file=UploadFile(filename="source.wav", file=source),
                session=session,
            )

        assert result["duration_seconds"] > 0
        assert result["asset_path"].endswith(".wav")
        assert (tmp_path / "project-1" / "assets" / "imported").is_dir()
    finally:
        await engine.dispose()
