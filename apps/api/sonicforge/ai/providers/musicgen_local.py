"""
MusicGen Small — local CPU inference provider.
Model: facebook/musicgen-small (~300MB, MIT license)
"""
from __future__ import annotations

import logging
from pathlib import Path

from sonicforge.ai.base import (
    GenerationRequest,
    MusicGenerationProvider,
    ProviderCapabilities,
    ProviderModelMetadata,
)
from sonicforge.config import settings

logger = logging.getLogger(__name__)

MODEL_ID = "facebook/musicgen-small"


class MusicGenLocalProvider(MusicGenerationProvider):
    @property
    def provider_id(self) -> str:
        return "musicgen-small-local"

    @property
    def display_name(self) -> str:
        return "MusicGen Small (Local CPU)"

    @property
    def is_local(self) -> bool:
        return True

    def is_available(self) -> bool:
        try:
            import transformers  # noqa: F401
            import torch  # noqa: F401
        except ImportError:
            return False
        cache_dir = settings.models_cache_dir / "musicgen-small"
        return cache_dir.exists() and any(cache_dir.rglob("*.safetensors"))

    def get_model_metadata(self) -> ProviderModelMetadata:
        return ProviderModelMetadata(
            model_id=MODEL_ID,
            estimated_size_gb=1.2,
            minimum_ram_gb=4.0,
            minimum_disk_gb=3.0,
            license_name="MIT",
        )

    def get_capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(
            max_duration_seconds=30,
            supports_prompt=True,
            supports_audio_input=False,
            typical_cpu_minutes=3.0,
        )

    def generate(self, request: GenerationRequest) -> None:
        import scipy.io.wavfile
        import torch
        from transformers import AutoProcessor, MusicgenForConditionalGeneration

        logger.info(f"[MusicGen] Starting generation for job {request.job_id}")
        cache_dir = str(settings.models_cache_dir / "musicgen-small")

        processor = AutoProcessor.from_pretrained(MODEL_ID, cache_dir=cache_dir)
        model = MusicgenForConditionalGeneration.from_pretrained(
            MODEL_ID,
            cache_dir=cache_dir,
        )
        model.to("cpu")
        model.eval()

        inputs = processor(text=[request.prompt], padding=True, return_tensors="pt")
        max_new_tokens = request.duration_seconds * 50

        with torch.no_grad():
            audio_values = model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=True,
            )

        sample_rate = model.config.audio_encoder.sampling_rate
        audio_data = audio_values[0, 0].cpu().numpy()

        output_path = Path(request.output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        scipy.io.wavfile.write(str(output_path), rate=sample_rate, data=audio_data)
        logger.info(f"[MusicGen] Saved to {output_path}")
