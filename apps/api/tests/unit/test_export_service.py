"""Mixdown tests using generated local WAV assets."""
import math
import subprocess
import struct
import wave

import pytest
from pydub import AudioSegment

from sonicforge.config import settings
from sonicforge.services.export_service import ExportService


@pytest.fixture
def project_audio(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "projects_root", tmp_path)
    project_id = "project-1"
    asset_path = tmp_path / project_id / "assets" / "imported" / "tone.wav"
    asset_path.parent.mkdir(parents=True)

    sample_rate = 44100
    with wave.open(str(asset_path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(sample_rate)
        samples = [
            int(12000 * math.sin(2 * math.pi * 440 * index / sample_rate))
            for index in range(sample_rate)
        ]
        file.writeframes(struct.pack(f"<{len(samples)}h", *samples))

    return project_id, "assets/imported/tone.wav", asset_path


def test_mixdown_places_clips_and_applies_track_master_gain(project_audio):
    project_id, relative_path, _ = project_audio
    service = ExportService()
    progress = []
    output = service.export_project(
        project_id=project_id,
        tracks_data=[{
            "volume": 0.5,
            "pan": 0,
            "clips": [{
                "asset_path": relative_path,
                "start_beat": 2,
                "duration_beats": 2,
                "trim_start": 0,
                "trim_end": 0,
                "fade_in": 0,
                "fade_out": 0,
                "volume": 1,
            }],
        }],
        format="wav",
        sample_rate=44100,
        bit_depth=16,
        bpm=120,
        master_volume=0.5,
        progress_callback=progress.append,
    )

    rendered = AudioSegment.from_file(output)
    assert len(rendered) == 2000
    assert rendered[:900].rms == 0
    assert rendered[1000:1900].rms > 0
    assert progress[-1] == 100
    assert output.suffix == ".wav"


def test_mixdown_skips_muted_and_non_solo_tracks(project_audio):
    project_id, relative_path, _ = project_audio
    output = ExportService().export_project(
        project_id=project_id,
        tracks_data=[
            {
                "muted": True,
                "clips": [{
                    "asset_path": relative_path,
                    "start_beat": 0,
                    "duration_beats": 2,
                }],
            },
            {
                "solo": True,
                "clips": [{
                    "asset_path": relative_path,
                    "start_beat": 0,
                    "duration_beats": 2,
                }],
            },
        ],
        bpm=120,
    )
    rendered = AudioSegment.from_file(output)
    assert rendered.rms > 0


def test_mixdown_rejects_empty_projects():
    with pytest.raises(ValueError, match="no audio clips"):
        ExportService().export_project("project", [], bpm=120)


def test_mixdown_rejects_unsafe_asset_path(project_audio):
    project_id, _, _ = project_audio
    with pytest.raises(ValueError, match="Access denied"):
        ExportService().export_project(
            project_id=project_id,
            tracks_data=[{
                "clips": [{
                    "asset_path": "assets/../../outside.wav",
                    "start_beat": 0,
                    "duration_beats": 1,
                }],
            }],
        )


@pytest.mark.parametrize("audio_format", ["wav", "mp3", "flac", "ogg"])
def test_mixdown_encodes_supported_formats(project_audio, audio_format):
    project_id, relative_path, _ = project_audio
    output = ExportService().export_project(
        project_id=project_id,
        tracks_data=[{
            "clips": [{
                "asset_path": relative_path,
                "start_beat": 0,
                "duration_beats": 2,
            }],
        }],
        format=audio_format,
        sample_rate=22050,
        bit_depth=16,
    )
    assert output.exists()
    assert output.stat().st_size > 0
    if audio_format == "wav":
        assert AudioSegment.from_file(output).sample_width == 2
    assert AudioSegment.from_file(output).frame_rate == 22050


@pytest.mark.parametrize(
    ("audio_format", "bit_depth"),
    [("wav", 24), ("wav", 32), ("flac", 24)],
)
def test_mixdown_encodes_supported_bit_depths(project_audio, audio_format, bit_depth):
    project_id, relative_path, _ = project_audio
    output = ExportService().export_project(
        project_id=project_id,
        tracks_data=[{
            "clips": [{
                "asset_path": relative_path,
                "start_beat": 0,
                "duration_beats": 2,
            }],
        }],
        format=audio_format,
        sample_rate=44100,
        bit_depth=bit_depth,
    )
    assert output.exists()
    assert output.stat().st_size > 0
    result = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=bits_per_raw_sample,bits_per_sample",
            "-of",
            "default=noprint_wrappers=1",
            str(output),
        ],
        capture_output=True,
        check=True,
        text=True,
    )
    bit_fields = dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)
    actual_depth = int(bit_fields.get("bits_per_raw_sample") or bit_fields["bits_per_sample"])
    assert actual_depth == bit_depth


def test_flac_rejects_unsupported_32_bit_depth():
    with pytest.raises(ValueError, match="FLAC supports up to 24-bit"):
        ExportService().export_project(
            project_id="project",
            tracks_data=[{"clips": [{"asset_path": "unused"}]}],
            format="flac",
            bit_depth=32,
        )
