"""Generation job state and retry/cancellation integration tests."""
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from sonicforge.ai.registry import ProviderRegistry
from sonicforge.database import Base
from sonicforge.models.generation_job import GenerationJobModel
from sonicforge.models.project import ProjectModel
from sonicforge.schemas.generation import CreateJobRequest
from sonicforge.api.generation import cancel_job, create_generation_job, retry_job
from fastapi import HTTPException


@pytest.fixture
async def session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as session:
        yield session
    await engine.dispose()


async def add_project(session):
    project = ProjectModel(id="project-1", name="Generation Test", bpm=120)
    session.add(project)
    await session.commit()
    return project


@pytest.mark.asyncio
async def test_cancelled_job_can_be_retried(session, monkeypatch):
    await add_project(session)
    job = GenerationJobModel(
        id="job-1",
        project_id="project-1",
        prompt="test",
        provider_id="test-provider",
        duration_seconds=10,
        status="cancelled",
    )
    session.add(job)
    await session.commit()

    class Provider:
        def is_available(self):
            return True

    monkeypatch.setitem(ProviderRegistry._providers, "test-provider", Provider())

    from sonicforge.jobs.generation_tasks import generate_music_task
    monkeypatch.setattr(generate_music_task, "apply_async", lambda **kwargs: None)

    retried = await retry_job("job-1", session)
    assert retried.status == "queued"
    assert retried.error is None


@pytest.mark.asyncio
async def test_cancel_job_marks_cancelled(session):
    await add_project(session)
    job = GenerationJobModel(
        id="job-2",
        project_id="project-1",
        prompt="test",
        provider_id="test-provider",
        duration_seconds=10,
        status="running",
    )
    session.add(job)
    await session.commit()

    cancelled = await cancel_job("job-2", session)
    assert cancelled.status == "cancelled"
    assert cancelled.error == "Cancelled by user"


@pytest.mark.asyncio
async def test_dispatch_failure_marks_job_failed(session, monkeypatch):
    await add_project(session)

    class Provider:
        def is_available(self):
            return True

    monkeypatch.setitem(ProviderRegistry._providers, "test-provider", Provider())

    from sonicforge.jobs.generation_tasks import generate_music_task

    def fail_dispatch(**kwargs):
        raise RuntimeError("Redis unavailable")

    monkeypatch.setattr(generate_music_task, "apply_async", fail_dispatch)

    req = CreateJobRequest(
        project_id="project-1",
        prompt="test prompt",
        provider_id="test-provider",
        duration_seconds=10,
    )
    with pytest.raises(HTTPException) as exc:
        await create_generation_job(req, session)

    assert exc.value.status_code == 503
    from sqlalchemy import select
    result = await session.execute(select(GenerationJobModel).where(
        GenerationJobModel.project_id == "project-1"
    ))
    job = result.scalar_one()
    assert job.status == "failed"
    assert "Redis unavailable" in (job.error or "")
