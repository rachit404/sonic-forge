"""AI generation endpoints."""
from __future__ import annotations

import logging
import uuid
from pathlib import Path

from pydantic import BaseModel

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sonicforge.ai.registry import ProviderRegistry, setup_providers
from sonicforge.ai.model_service import model_install_service
from sonicforge.config import settings
from sonicforge.database import get_session
from sonicforge.models.generation_job import GenerationJobModel
from sonicforge.models.project import ProjectModel
from sonicforge.schemas.generation import (
    CreateJobRequest,
    GenerationJobSchema,
    ProviderCapabilitiesSchema,
    ProviderSchema,
)
from sonicforge.services.audio_service import AudioService

router = APIRouter()
logger = logging.getLogger(__name__)
audio_service = AudioService()

setup_providers()


class ModelSettingsRequest(BaseModel):
    projects_root: str | None = None
    models_cache_dir: str | None = None
    huggingface_api_key: str | None = None


def _write_env_setting(key: str, value: str) -> None:
    env_path = Path.cwd() / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    prefix = f"{key}="
    lines = [line for line in lines if not line.startswith(prefix)]
    if value:
        lines.append(f"{prefix}{value}")
    env_path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")


@router.get("/models")
async def list_model_status() -> list[dict]:
    return [
        model_install_service.get_state(provider.provider_id)
        for provider in ProviderRegistry.list_all()
    ]


@router.get("/models/{provider_id}")
async def get_model_status(provider_id: str) -> dict:
    if ProviderRegistry.get(provider_id) is None:
        raise HTTPException(status_code=404, detail="Provider not found")
    return model_install_service.get_state(provider_id)


@router.post("/models/{provider_id}/install")
async def install_model(provider_id: str) -> dict:
    try:
        return model_install_service.start_install(provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/models/{provider_id}/retry")
async def retry_model_install(provider_id: str) -> dict:
    try:
        return model_install_service.retry_install(provider_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/settings")
async def get_generation_settings() -> dict:
    return {
        "projects_root": str(settings.projects_root),
        "models_cache_dir": str(settings.models_cache_dir),
        "huggingface_api_key_configured": bool(settings.huggingface_api_key),
        "remote_providers_external": True,
    }


@router.patch("/settings")
async def update_generation_settings(req: ModelSettingsRequest) -> dict:
    if req.projects_root is not None:
        projects_root = Path(req.projects_root).expanduser().resolve()
        projects_root.mkdir(parents=True, exist_ok=True)
        settings.projects_root = projects_root
        _write_env_setting("PROJECTS_ROOT", str(projects_root))

    if req.models_cache_dir is not None:
        models_cache_dir = Path(req.models_cache_dir).expanduser().resolve()
        models_cache_dir.mkdir(parents=True, exist_ok=True)
        settings.models_cache_dir = models_cache_dir
        _write_env_setting("MODELS_CACHE_DIR", str(models_cache_dir))

    if req.huggingface_api_key is not None:
        settings.huggingface_api_key = req.huggingface_api_key.strip()
        _write_env_setting("HUGGINGFACE_API_KEY", settings.huggingface_api_key)

    return await get_generation_settings()


@router.get("/providers", response_model=list[ProviderSchema])
async def list_providers() -> list[ProviderSchema]:
    return [
        ProviderSchema(
            id=p.provider_id,
            display_name=p.display_name,
            is_available=p.is_available(),
            is_local=p.is_local,
            capabilities=ProviderCapabilitiesSchema(**p.get_capabilities().__dict__),
        )
        for p in ProviderRegistry.list_all()
    ]


@router.post("/jobs", response_model=GenerationJobSchema, status_code=201)
async def create_generation_job(
    req: CreateJobRequest,
    session: AsyncSession = Depends(get_session),
) -> GenerationJobSchema:
    project = await session.execute(
        select(ProjectModel).where(ProjectModel.id == req.project_id)
    )
    if project.scalar_one_or_none() is None:
        raise HTTPException(status_code=404, detail="Project not found")

    provider = ProviderRegistry.get(req.provider_id)
    if not provider:
        raise HTTPException(status_code=400, detail=f"Unknown provider: {req.provider_id}")
    if not provider.is_available():
        raise HTTPException(status_code=503, detail=f"Provider {req.provider_id} is not available")

    job_id = str(uuid.uuid4())
    output_path = str(audio_service.get_generated_path(req.project_id, job_id))

    job = GenerationJobModel(
        id=job_id,
        project_id=req.project_id,
        prompt=req.prompt,
        provider_id=req.provider_id,
        duration_seconds=req.duration_seconds,
        status="queued",
        progress=0.0,
    )
    session.add(job)
    await session.flush()

    try:
        from sonicforge.jobs.generation_tasks import generate_music_task
        generate_music_task.apply_async(
            kwargs={
                "job_id": job_id,
                "project_id": req.project_id,
                "prompt": req.prompt,
                "provider_id": req.provider_id,
                "duration_seconds": req.duration_seconds,
                "output_path": output_path,
            },
            task_id=job_id,
        )
    except Exception as e:
        logger.exception("Could not dispatch Celery generation task")
        job.status = "failed"
        job.progress = 0.0
        job.error = f"Job queue unavailable: {e}"
        await session.commit()
        await session.refresh(job)
        raise HTTPException(
            status_code=503,
            detail="Generation job could not be queued. The job was marked failed.",
        )

    await session.refresh(job)
    return GenerationJobSchema(
        id=job.id,
        prompt=job.prompt,
        provider_id=job.provider_id,
        status=job.status,
        progress=job.progress,
        result_path=job.result_path,
        error=job.error,
        created_at=job.created_at,
    )


@router.get("/jobs/{job_id}", response_model=GenerationJobSchema)
async def get_job(job_id: str, session: AsyncSession = Depends(get_session)) -> GenerationJobSchema:
    result = await session.execute(
        select(GenerationJobModel).where(GenerationJobModel.id == job_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return GenerationJobSchema(
        id=job.id, prompt=job.prompt, provider_id=job.provider_id,
        status=job.status, progress=job.progress, result_path=job.result_path,
        error=job.error, created_at=job.created_at,
    )


@router.post("/jobs/{job_id}/cancel", response_model=GenerationJobSchema)
async def cancel_job(job_id: str, session: AsyncSession = Depends(get_session)) -> GenerationJobSchema:
    result = await session.execute(
        select(GenerationJobModel).where(GenerationJobModel.id == job_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status in ("done", "failed", "cancelled"):
        return GenerationJobSchema(
            id=job.id,
            prompt=job.prompt,
            provider_id=job.provider_id,
            status=job.status,
            progress=job.progress,
            result_path=job.result_path,
            error=job.error,
            created_at=job.created_at,
        )

    try:
        from sonicforge.jobs.celery_app import celery_app
        celery_app.control.revoke(job_id, terminate=True)
    except Exception as exc:
        logger.warning("Could not revoke Celery task %s: %s", job_id, exc)

    job.status = "cancelled"
    job.progress = 0.0
    job.error = "Cancelled by user"
    await session.commit()
    await session.refresh(job)
    return GenerationJobSchema(
        id=job.id,
        prompt=job.prompt,
        provider_id=job.provider_id,
        status=job.status,
        progress=job.progress,
        result_path=job.result_path,
        error=job.error,
        created_at=job.created_at,
    )


@router.post("/jobs/{job_id}/retry", response_model=GenerationJobSchema)
async def retry_job(job_id: str, session: AsyncSession = Depends(get_session)) -> GenerationJobSchema:
    result = await session.execute(
        select(GenerationJobModel).where(GenerationJobModel.id == job_id)
    )
    job = result.scalar_one_or_none()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    if job.status not in ("failed", "cancelled"):
        raise HTTPException(status_code=409, detail="Only failed or cancelled jobs can be retried")

    provider = ProviderRegistry.get(job.provider_id)
    if provider is None or not provider.is_available():
        raise HTTPException(status_code=503, detail="Provider is not available")

    job.status = "queued"
    job.progress = 0.0
    job.result_path = None
    job.error = None
    await session.commit()

    output_path = str(audio_service.get_generated_path(job.project_id, job.id))
    try:
        from sonicforge.jobs.generation_tasks import generate_music_task
        generate_music_task.apply_async(
            kwargs={
                "job_id": job.id,
                "project_id": job.project_id,
                "prompt": job.prompt,
                "provider_id": job.provider_id,
                "duration_seconds": job.duration_seconds,
                "output_path": output_path,
            },
            task_id=job.id,
        )
    except Exception as exc:
        logger.exception("Could not retry generation job")
        job.status = "failed"
        job.error = f"Job queue unavailable: {exc}"
        await session.commit()
        raise HTTPException(status_code=503, detail="Retry could not be queued")

    await session.refresh(job)
    return GenerationJobSchema(
        id=job.id,
        prompt=job.prompt,
        provider_id=job.provider_id,
        status=job.status,
        progress=job.progress,
        result_path=job.result_path,
        error=job.error,
        created_at=job.created_at,
    )


@router.get("/jobs/{job_id}/stream")
async def stream_job_progress(job_id: str, session: AsyncSession = Depends(get_session)):
    import asyncio
    import json

    async def event_generator():
        while True:
            result = await session.execute(
                select(GenerationJobModel).where(GenerationJobModel.id == job_id)
            )
            job = result.scalar_one_or_none()
            if not job:
                yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
                break

            data = {
                "status": job.status,
                "progress": job.progress,
                "result_path": job.result_path,
                "error": job.error,
            }
            yield f"data: {json.dumps(data)}\n\n"

            if job.status in ("done", "failed", "cancelled"):
                break

            await asyncio.sleep(2)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/jobs", response_model=list[GenerationJobSchema])
async def list_jobs(
    project_id: str,
    session: AsyncSession = Depends(get_session),
) -> list[GenerationJobSchema]:
    result = await session.execute(
        select(GenerationJobModel)
        .where(GenerationJobModel.project_id == project_id)
        .order_by(GenerationJobModel.created_at.desc())
    )
    jobs = result.scalars().all()
    return [
        GenerationJobSchema(
            id=j.id, prompt=j.prompt, provider_id=j.provider_id,
            status=j.status, progress=j.progress, result_path=j.result_path,
            error=j.error, created_at=j.created_at,
        )
        for j in jobs
    ]
