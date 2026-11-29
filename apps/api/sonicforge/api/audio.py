"""Audio import, streaming, and waveform endpoints."""
from __future__ import annotations

import logging
from pathlib import Path

import aiofiles
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from sonicforge.database import get_session
from sonicforge.models.project import ProjectModel
from sonicforge.services.audio_service import AudioService

router = APIRouter()
logger = logging.getLogger(__name__)
audio_service = AudioService()


@router.post("/{project_id}/audio/import")
async def import_audio(
    project_id: str,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_session),
) -> dict:
    """Import an audio file into a project and return its metadata and precomputed peaks."""
    result = await session.execute(
        select(ProjectModel).where(ProjectModel.id == project_id)
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")

    if not file.filename:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No filename provided")

    total_size = 0
    max_size = audio_service.MAX_FILE_SIZE_MB * 1024 * 1024
    dest_path = audio_service.get_import_path(project_id, file.filename)
    dest_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        audio_service.validate_audio_file(file.filename, 0)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))

    try:
        async with aiofiles.open(dest_path, "wb") as f:
            while chunk := await file.read(1024 * 1024):
                total_size += len(chunk)
                if total_size > max_size:
                    raise ValueError(f"File too large. Maximum size: {audio_service.MAX_FILE_SIZE_MB}MB")
                await f.write(chunk)
    except ValueError as e:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception:
        dest_path.unlink(missing_ok=True)
        logger.exception("Failed to store imported audio")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to store audio")

    metadata = audio_service.get_audio_metadata(dest_path)
    if metadata["duration_seconds"] <= 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or unsupported audio file")
    peaks = audio_service.generate_waveform_peaks(dest_path, num_peaks=300)
    logger.info(f"Imported audio: {dest_path.name} ({metadata['duration_seconds']}s, {len(peaks)} peaks)")

    return {
        "asset_path": str(dest_path),
        "filename": file.filename,
        "peaks": peaks,
        **metadata,
    }


@router.get("/{project_id}/audio/stream")
async def stream_audio(
    project_id: str,
    asset_path: str = Query(..., description="Full or relative path to the asset within project assets"),
) -> FileResponse:
    """Stream an audio file directly to the frontend player with proper headers."""
    try:
        resolved_path = audio_service.resolve_safe_asset_path(project_id, asset_path)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(e))
    except FileNotFoundError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    media_type = audio_service.get_mime_type(resolved_path)
    return FileResponse(
        path=resolved_path,
        media_type=media_type,
        filename=resolved_path.name,
        headers={"Accept-Ranges": "bytes"},
    )


@router.get("/{project_id}/audio/waveform")
async def get_waveform(
    project_id: str,
    asset_path: str = Query(...),
) -> dict:
    """Get waveform peaks for an audio file."""
    try:
        resolved_path = audio_service.resolve_safe_asset_path(project_id, asset_path)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))

    peaks = audio_service.generate_waveform_peaks(resolved_path)
    metadata = audio_service.get_audio_metadata(resolved_path)
    return {"peaks": peaks, **metadata}
