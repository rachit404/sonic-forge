"""Non-destructive multitrack mixdown and export jobs."""
from __future__ import annotations

import logging
import threading
import uuid
from pathlib import Path
from typing import Any, Callable

from pydub import AudioSegment

from sonicforge.config import settings
from sonicforge.services.audio_service import AudioService

logger = logging.getLogger(__name__)

EXPORT_FORMATS = {"wav", "mp3", "flac", "ogg"}
SAMPLE_RATES = {22050, 44100, 48000, 96000}
BIT_DEPTHS = {16, 24, 32}


class ExportService:
    def __init__(self) -> None:
        self.audio_service = AudioService()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def get_export_path(self, project_id: str, format: str) -> Path:
        filename = f"export_{uuid.uuid4()}.{format}"
        return settings.projects_root / project_id / "assets" / "rendered" / filename

    def export_project(
        self,
        project_id: str,
        tracks_data: list[dict[str, Any]],
        format: str = "wav",
        sample_rate: int = 44100,
        bit_depth: int = 16,
        bpm: int = 120,
        master_volume: float = 1.0,
        progress_callback: Callable[[float], None] | None = None,
    ) -> Path:
        self._validate_options(format, sample_rate, bit_depth, bpm, master_volume)
        if not any(track.get("clips") for track in tracks_data):
            raise ValueError("Project has no audio clips to export")

        clips = [
            clip
            for track in tracks_data
            for clip in (track.get("clips") or [])
        ]
        seconds_per_beat = 60.0 / bpm
        total_duration_ms = max(
            round(
                (
                    float(clip.get("start_beat", clip.get("startBeat", 0)))
                    + float(clip.get("duration_beats", clip.get("durationBeats", 0)))
                )
                * seconds_per_beat
                * 1000
            )
            for clip in clips
        )
        if total_duration_ms <= 0:
            raise ValueError("Project timeline has no positive duration")

        mixed = AudioSegment.silent(duration=total_duration_ms, frame_rate=sample_rate).set_channels(2)
        any_solo = any(bool(track.get("solo")) for track in tracks_data)
        total_clips = sum(
            len(track.get("clips") or [])
            for track in tracks_data
            if not track.get("muted") and (not any_solo or track.get("solo"))
        )
        processed = 0

        for track in tracks_data:
            if track.get("muted") or (any_solo and not track.get("solo")):
                continue
            track_volume = self._bounded_number(track.get("volume", 1.0), 0.0, 2.0, "track volume")
            pan = self._bounded_number(track.get("pan", 0.0), -1.0, 1.0, "track pan")
            for clip in track.get("clips") or []:
                audio = self._render_clip(
                    project_id=project_id,
                    clip=clip,
                    bpm=bpm,
                    sample_rate=sample_rate,
                    bit_depth=bit_depth,
                )
                if len(audio) > 0 and track_volume > 0:
                    audio = audio.apply_gain(self._gain_db(track_volume))
                    audio = audio.pan(pan)
                    start_ms = round(
                        float(clip.get("start_beat", clip.get("startBeat", 0)))
                        * seconds_per_beat
                        * 1000
                    )
                    mixed = mixed.overlay(audio, position=start_ms)
                processed += 1
                if progress_callback:
                    progress_callback(min(90.0, processed / max(1, total_clips) * 90.0))

        if master_volume <= 0:
            mixed = AudioSegment.silent(duration=len(mixed), frame_rate=sample_rate).set_channels(2)
        else:
            mixed = mixed.apply_gain(self._gain_db(master_volume))
        mixed = mixed.set_frame_rate(sample_rate)

        output_path = self.get_export_path(project_id, format)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        if format in {"wav", "flac"}:
            mixed = mixed.set_sample_width(bit_depth // 8)

        export_params: dict[str, Any] = {"format": format}
        if format == "mp3":
            export_params["bitrate"] = "320k"
        elif format == "wav" and bit_depth == 24:
            export_params["codec"] = "pcm_s24le"
        elif format == "flac" and bit_depth == 24:
            export_params["parameters"] = ["-sample_fmt", "s32"]

        try:
            mixed.export(str(output_path), **export_params)
        except Exception:
            output_path.unlink(missing_ok=True)
            raise

        if progress_callback:
            progress_callback(100.0)
        logger.info("Exported project %s to %s", project_id, output_path)
        return output_path

    def start_export(
        self,
        project_id: str,
        tracks_data: list[dict[str, Any]],
        format: str,
        sample_rate: int,
        bit_depth: int,
        bpm: int,
        master_volume: float,
    ) -> str:
        job_id = str(uuid.uuid4())
        with self._lock:
            self._jobs[job_id] = {
                "id": job_id,
                "project_id": project_id,
                "status": "queued",
                "progress": 0.0,
                "format": format,
                "output_path": None,
                "error": None,
            }

        thread = threading.Thread(
            target=self._run_export,
            args=(job_id, project_id, tracks_data, format, sample_rate, bit_depth, bpm, master_volume),
            daemon=True,
            name=f"sonicforge-export-{job_id}",
        )
        thread.start()
        return job_id

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def _run_export(
        self,
        job_id: str,
        project_id: str,
        tracks_data: list[dict[str, Any]],
        format: str,
        sample_rate: int,
        bit_depth: int,
        bpm: int,
        master_volume: float,
    ) -> None:
        self._set_job(job_id, status="running")
        try:
            output_path = self.export_project(
                project_id=project_id,
                tracks_data=tracks_data,
                format=format,
                sample_rate=sample_rate,
                bit_depth=bit_depth,
                bpm=bpm,
                master_volume=master_volume,
                progress_callback=lambda value: self._set_job(job_id, progress=value),
            )
            self._set_job(job_id, status="done", progress=100.0, output_path=str(output_path))
        except Exception as exc:
            logger.exception("Project export failed: job_id=%s", job_id)
            self._set_job(job_id, status="failed", error=str(exc))

    def _set_job(self, job_id: str, **updates: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job:
                job.update(updates)

    def _render_clip(
        self,
        project_id: str,
        clip: dict[str, Any],
        bpm: int,
        sample_rate: int,
        bit_depth: int,
    ) -> AudioSegment:
        asset_path = clip.get("asset_path") or clip.get("assetPath")
        if not asset_path:
            raise ValueError("Clip is missing its source asset path")
        source_path = self.audio_service.resolve_safe_asset_path(project_id, str(asset_path))
        audio = AudioSegment.from_file(str(source_path))

        trim_start_ms = max(0, round(float(clip.get("trim_start", clip.get("trimStart", 0))) * 1000))
        trim_end_ms = max(0, round(float(clip.get("trim_end", clip.get("trimEnd", 0))) * 1000))
        source_end_ms = max(trim_start_ms, len(audio) - trim_end_ms)
        duration_beats = max(
            0.0,
            float(clip.get("duration_beats", clip.get("durationBeats", 0))),
        )
        duration_ms = round(duration_beats * 60.0 / bpm * 1000)
        audio = audio[trim_start_ms:min(source_end_ms, trim_start_ms + duration_ms)]
        if len(audio) == 0:
            raise ValueError(f"Clip source is empty after trimming: {source_path.name}")

        clip_volume = self._bounded_number(clip.get("volume", 1.0), 0.0, 2.0, "clip volume")
        if clip_volume <= 0:
            audio = AudioSegment.silent(duration=len(audio), frame_rate=audio.frame_rate).set_channels(2)
        else:
            audio = audio.apply_gain(self._gain_db(clip_volume))

        audio = self._apply_volume_envelope(
            audio,
            clip.get("volume_envelope", clip.get("volumeEnvelope")) or [],
            bpm,
            duration_beats,
        )
        fade_in_ms = max(0, min(len(audio), round(float(clip.get("fade_in", clip.get("fadeIn", 0))) * 1000)))
        fade_out_ms = max(0, min(len(audio), round(float(clip.get("fade_out", clip.get("fadeOut", 0))) * 1000)))
        if fade_in_ms:
            audio = audio.fade_in(fade_in_ms)
        if fade_out_ms:
            audio = audio.fade_out(fade_out_ms)
        return audio.set_frame_rate(sample_rate).set_sample_width(min(4, max(1, bit_depth // 8))).set_channels(2)

    def _apply_volume_envelope(
        self,
        audio: AudioSegment,
        points: list[dict[str, float]],
        bpm: int,
        duration_beats: float,
    ) -> AudioSegment:
        if not points:
            return audio
        normalized = sorted(
            (
                max(0.0, min(duration_beats, float(point.get("beat", 0)))),
                self._bounded_number(point.get("value", 1.0), 0.0, 2.0, "envelope value"),
            )
            for point in points
        )
        if not normalized:
            return audio
        chunk_ms = 50
        output = AudioSegment.empty()
        for start_ms in range(0, len(audio), chunk_ms):
            end_ms = min(len(audio), start_ms + chunk_ms)
            midpoint_beat = ((start_ms + end_ms) / 2000.0) * bpm / 60.0
            gain = self._envelope_value(normalized, midpoint_beat)
            chunk = audio[start_ms:end_ms]
            output += chunk.apply_gain(self._gain_db(gain)) if gain > 0 else AudioSegment.silent(
                duration=len(chunk), frame_rate=chunk.frame_rate
            ).set_channels(chunk.channels)
        return output

    def _envelope_value(self, points: list[tuple[float, float]], beat: float) -> float:
        if beat <= points[0][0]:
            return points[0][1]
        for (start_beat, start_value), (end_beat, end_value) in zip(points, points[1:]):
            if beat <= end_beat:
                if end_beat == start_beat:
                    return end_value
                progress = (beat - start_beat) / (end_beat - start_beat)
                return start_value + (end_value - start_value) * progress
        return points[-1][1]

    def _validate_options(
        self,
        format: str,
        sample_rate: int,
        bit_depth: int,
        bpm: int,
        master_volume: float,
    ) -> None:
        if format not in EXPORT_FORMATS:
            raise ValueError(f"Unsupported format: {format}")
        if sample_rate not in SAMPLE_RATES:
            raise ValueError(f"Unsupported sample rate: {sample_rate}")
        if bit_depth not in BIT_DEPTHS:
            raise ValueError(f"Unsupported bit depth: {bit_depth}")
        if format == "flac" and bit_depth == 32:
            raise ValueError("FLAC supports up to 24-bit output")
        if not 20 <= bpm <= 300:
            raise ValueError("BPM must be between 20 and 300")
        self._bounded_number(master_volume, 0.0, 2.0, "master volume")

    def _bounded_number(self, value: Any, minimum: float, maximum: float, name: str) -> float:
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid {name}") from exc
        if not minimum <= number <= maximum:
            raise ValueError(f"{name.capitalize()} must be between {minimum} and {maximum}")
        return number

    def _gain_db(self, gain: float) -> float:
        if gain <= 0:
            return -120.0
        from math import log10
        return 20.0 * log10(gain)
