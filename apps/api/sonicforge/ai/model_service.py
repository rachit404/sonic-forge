"""Model installation and availability checks."""
from __future__ import annotations

import ctypes
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from sonicforge.ai.registry import ProviderRegistry
from sonicforge.config import settings


class ModelInstallService:
    def __init__(self) -> None:
        self._states: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def get_cache_dir(self, provider_id: str) -> Path:
        return settings.models_cache_dir / {
            "musicgen-small-local": "musicgen-small",
            "magnet-small-local": "magnet-small",
        }.get(provider_id, provider_id)

    def is_installed(self, provider_id: str) -> bool:
        provider = ProviderRegistry.get(provider_id)
        if provider is not None and provider.is_local:
            cache_dir = self.get_cache_dir(provider_id)
            if not cache_dir.exists():
                return False
            weights = list(cache_dir.rglob("*.safetensors")) + list(cache_dir.rglob("*.bin"))
            return bool(weights)
        return provider is not None

    def get_available_ram_gb(self) -> float:
        if hasattr(__import__("os"), "sysconf"):
            try:
                import os
                page_size = os.sysconf("SC_PAGE_SIZE")
                pages = os.sysconf("SC_AVPHYS_PAGES")
                return round((page_size * pages) / (1024 ** 3), 2)
            except (AttributeError, OSError, ValueError):
                pass
        try:
            class MemoryStatus(ctypes.Structure):
                _fields_ = [
                    ("length", ctypes.c_ulong),
                    ("memoryLoad", ctypes.c_ulong),
                    ("totalPhys", ctypes.c_ulonglong),
                    ("availPhys", ctypes.c_ulonglong),
                    ("totalPageFile", ctypes.c_ulonglong),
                    ("availPageFile", ctypes.c_ulonglong),
                    ("totalVirtual", ctypes.c_ulonglong),
                    ("availVirtual", ctypes.c_ulonglong),
                    ("availExtendedVirtual", ctypes.c_ulonglong),
                ]
            status = MemoryStatus()
            status.length = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return round(status.availPhys / (1024 ** 3), 2)
        except (AttributeError, OSError):
            pass
        return 0.0

    def get_available_disk_gb(self, provider_id: str) -> float:
        cache_dir = self.get_cache_dir(provider_id)
        try:
            return round(shutil.disk_usage(cache_dir.parent).free / (1024 ** 3), 2)
        except OSError:
            return 0.0

    def get_state(self, provider_id: str) -> dict[str, Any]:
        provider = ProviderRegistry.get(provider_id)
        if provider is None:
            return {"provider_id": provider_id, "status": "not_found", "progress": 0.0, "error": None}

        with self._lock:
            state = dict(self._states.get(provider_id, {}))

        metadata = provider.get_model_metadata()
        if not state or state.get("status") not in ("downloading", "failed"):
            status = "installed" if provider.is_local and self.is_installed(provider_id) else (
                "available" if not provider.is_local and provider.is_available() else "not_installed"
            )
            state = {
                "provider_id": provider_id,
                "status": status,
                "progress": 100.0 if status in ("installed", "available") else 0.0,
                "error": None,
            }

        cache_dir = self.get_cache_dir(provider_id)
        cache_size_gb = self._directory_size_gb(cache_dir)
        return {
            **state,
            "model_id": metadata.model_id if metadata else None,
            "estimated_size_gb": metadata.estimated_size_gb if metadata else 0.0,
            "minimum_ram_gb": metadata.minimum_ram_gb if metadata else 0.0,
            "minimum_disk_gb": metadata.minimum_disk_gb if metadata else 0.0,
            "license_name": metadata.license_name if metadata else "",
            "cache_dir": str(cache_dir),
            "cache_size_gb": cache_size_gb,
            "available_ram_gb": self.get_available_ram_gb(),
            "available_disk_gb": self.get_available_disk_gb(provider_id),
            "can_download": provider.is_local,
        }

    def start_install(self, provider_id: str) -> dict[str, Any]:
        provider = ProviderRegistry.get(provider_id)
        if provider is None:
            raise ValueError("Unknown provider")
        if not provider.is_local:
            raise ValueError("Remote providers do not require model installation")
        if not provider.get_model_metadata():
            raise ValueError("Provider does not describe a downloadable model")
        try:
            import transformers  # noqa: F401
            import torch  # noqa: F401
        except ImportError as exc:
            raise ValueError(
                "Local AI dependencies are missing. Install the optional 'ai' dependencies."
            ) from exc

        metadata = provider.get_model_metadata()
        available_ram = self.get_available_ram_gb()
        available_disk = self.get_available_disk_gb(provider_id)
        if available_ram > 0 and available_ram < metadata.minimum_ram_gb:
            raise ValueError(
                f"Insufficient RAM: {available_ram:.1f} GB available, "
                f"{metadata.minimum_ram_gb:.1f} GB required"
            )
        if available_disk > 0 and available_disk < metadata.minimum_disk_gb:
            raise ValueError(
                f"Insufficient disk space: {available_disk:.1f} GB available, "
                f"{metadata.minimum_disk_gb:.1f} GB required"
            )

        with self._lock:
            if self._states.get(provider_id, {}).get("status") == "downloading":
                return self.get_state(provider_id)
            self._states[provider_id] = {
                "provider_id": provider_id,
                "status": "downloading",
                "progress": 0.0,
                "error": None,
            }

        thread = threading.Thread(
            target=self._download_model,
            args=(provider_id,),
            daemon=True,
            name=f"sonicforge-model-{provider_id}",
        )
        thread.start()
        return self.get_state(provider_id)

    def retry_install(self, provider_id: str) -> dict[str, Any]:
        with self._lock:
            self._states.pop(provider_id, None)
        return self.start_install(provider_id)

    def _download_model(self, provider_id: str) -> None:
        provider = ProviderRegistry.get(provider_id)
        if provider is None:
            return
        metadata = provider.get_model_metadata()
        cache_dir = self.get_cache_dir(provider_id)
        cache_dir.mkdir(parents=True, exist_ok=True)

        try:
            from huggingface_hub import snapshot_download

            estimate_gb = metadata.estimated_size_gb if metadata else 1.0
            monitor_stop = threading.Event()

            def monitor_progress() -> None:
                while not monitor_stop.wait(1.0):
                    size_gb = self._directory_size_gb(cache_dir)
                    progress = min(95.0, round((size_gb / estimate_gb) * 100.0, 1))
                    with self._lock:
                        current = self._states.get(provider_id)
                        if current and current.get("status") == "downloading":
                            current["progress"] = progress

            monitor = threading.Thread(
                target=monitor_progress,
                daemon=True,
                name=f"sonicforge-model-progress-{provider_id}",
            )
            monitor.start()
            try:
                snapshot_download(
                    repo_id=metadata.model_id if metadata else provider_id,
                    cache_dir=str(cache_dir),
                    local_dir=str(cache_dir),
                    resume_download=True,
                )
            finally:
                monitor_stop.set()

            progress = min(
                100.0,
                round((self._directory_size_gb(cache_dir) / estimate_gb) * 100.0, 1),
            )
            if not self.is_installed(provider_id):
                raise RuntimeError("Download completed but no compatible model weights were found")

            with self._lock:
                self._states[provider_id] = {
                    "provider_id": provider_id,
                    "status": "installed",
                    "progress": 100.0,
                    "error": None,
                }
        except Exception as exc:
            with self._lock:
                self._states[provider_id] = {
                    "provider_id": provider_id,
                    "status": "failed",
                    "progress": progress if "progress" in locals() else 0.0,
                    "error": str(exc),
                }

    def _directory_size_gb(self, path: Path) -> float:
        if not path.exists():
            return 0.0
        total = 0
        for item in path.rglob("*"):
            if item.is_file():
                try:
                    total += item.stat().st_size
                except OSError:
                    pass
        return total / (1024 ** 3)


model_install_service = ModelInstallService()
