"""Export job endpoints and downloadable rendered assets."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sonicforge.database import get_session
from sonicforge.models.project import ProjectModel
from sonicforge.models.track import TrackModel
from sonicforge.services.audio_service import AudioService
from sonicforge.services.export_service import (
    BIT_DEPTHS,
    EXPORT_FORMATS,
    SAMPLE_RATES,
    ExportService,
)

router = APIRouter()
export_service = ExportService()
audio_service = AudioService()


class ExportRequest(BaseModel):
    format: str = Field(default="wav", pattern="^(wav|mp3|flac|ogg)$")
    sample_rate: int = Field(default=44100, ge=22050, le=96000)
    bit_depth: int = Field(default=16, ge=16, le=32)


@router.post("/{project_id}/export", status_code=status.HTTP_202_ACCEPTED)
async def export_project(
    project_id: str,
    req: ExportRequest,
    session: AsyncSession = Depends(get_session),
) -> dict:
    if req.format not in EXPORT_FORMATS:
        raise HTTPException(status_code=400, detail="Unsupported export format")
    if req.sample_rate not in SAMPLE_RATES:
        raise HTTPException(status_code=400, detail="Unsupported sample rate")
    if req.bit_depth not in BIT_DEPTHS:
        raise HTTPException(status_code=400, detail="Unsupported bit depth")
    if req.format == "flac" and req.bit_depth == 32:
        raise HTTPException(status_code=400, detail="FLAC supports up to 24-bit output")

    result = await session.execute(select(ProjectModel).where(ProjectModel.id == project_id))
    project = result.scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    result = await session.execute(
        select(TrackModel)
        .where(TrackModel.project_id == project_id)
        .order_by(TrackModel.order_index)
    )
    tracks = result.scalars().all()
    tracks_data = [
        {
            "id": track.id,
            "name": track.name,
            "volume": track.volume,
            "pan": track.pan,
            "muted": track.muted,
            "solo": track.solo,
            "clips": track.clips or [],
        }
        for track in tracks
    ]
    if not any(track["clips"] for track in tracks_data):
        raise HTTPException(status_code=400, detail="Project has no audio clips to export")

    try:
        job_id = export_service.start_export(
            project_id=project_id,
            tracks_data=tracks_data,
            format=req.format,
            sample_rate=req.sample_rate,
            bit_depth=req.bit_depth,
            bpm=project.bpm,
            master_volume=project.master_volume,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "id": job_id,
        "status": "queued",
        "progress": 0.0,
        "format": req.format,
        "status_url": f"/api/projects/{project_id}/exports/{job_id}",
        "download_url": f"/api/projects/{project_id}/exports/{job_id}/download",
    }


@router.get("/{project_id}/exports/{job_id}")
async def get_export_status(project_id: str, job_id: str) -> dict:
    job = export_service.get_job(job_id)
    if not job or job["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Export job not found")
    return {
        "id": job["id"],
        "status": job["status"],
        "progress": job["progress"],
        "format": job["format"],
        "error": job["error"],
        "download_url": (
            f"/api/projects/{project_id}/exports/{job_id}/download"
            if job["status"] == "done"
            else None
        ),
    }


@router.get("/{project_id}/exports/{job_id}/download")
async def download_export(project_id: str, job_id: str) -> FileResponse:
    job = export_service.get_job(job_id)
    if not job or job["project_id"] != project_id:
        raise HTTPException(status_code=404, detail="Export job not found")
    if job["status"] != "done" or not job["output_path"]:
        raise HTTPException(status_code=409, detail="Export is not ready for download")
    try:
        safe_path = audio_service.resolve_safe_asset_path(project_id, job["output_path"])
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail="Export file is no longer available") from exc
    if safe_path.parent.name != "rendered":
        raise HTTPException(status_code=403, detail="Invalid export location")
    return FileResponse(
        path=safe_path,
        media_type=audio_service.get_mime_type(safe_path),
        filename=safe_path.name,
    )
