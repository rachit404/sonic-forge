"""AI provider registry and model availability tests."""
from pathlib import Path

import pytest
import sys
from types import SimpleNamespace

from sonicforge.ai.model_service import ModelInstallService
from sonicforge.ai.registry import ProviderRegistry, setup_providers
from sonicforge.config import settings


@pytest.fixture(autouse=True)
def reset_registry():
    ProviderRegistry._providers = {}
    setup_providers()
    yield
    ProviderRegistry._providers = {}


def test_registry_has_all_v1_providers():
    providers = ProviderRegistry.list_all()
    assert {provider.provider_id for provider in providers} == {
        "musicgen-small-local",
        "magnet-small-local",
        "huggingface-api",
    }


def test_local_provider_requires_installed_model(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "models_cache_dir", tmp_path)
    provider = ProviderRegistry.get("musicgen-small-local")
    assert provider is not None
    assert provider.get_model_metadata().model_id == "facebook/musicgen-small"
    assert provider.is_available() is False


def test_local_provider_is_available_with_cached_weights(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "models_cache_dir", tmp_path)
    monkeypatch.setitem(sys.modules, "transformers", SimpleNamespace())
    monkeypatch.setitem(sys.modules, "torch", SimpleNamespace())
    cache_dir = tmp_path / "musicgen-small"
    cache_dir.mkdir()
    (cache_dir / "model.safetensors").write_bytes(b"test")

    provider = ProviderRegistry.get("musicgen-small-local")
    assert provider is not None
    assert provider.is_available() is True


def test_model_status_reports_resources(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "models_cache_dir", tmp_path)
    service = ModelInstallService()

    status = service.get_state("musicgen-small-local")
    assert status["provider_id"] == "musicgen-small-local"
    assert status["status"] in {"not_installed", "installed"}
    assert status["minimum_ram_gb"] >= 4.0
    assert status["minimum_disk_gb"] >= 3.0
    assert isinstance(status["available_disk_gb"], float)


def test_remote_provider_is_external_and_requires_key(monkeypatch):
    monkeypatch.setattr(settings, "huggingface_api_key", "")
    provider = ProviderRegistry.get("huggingface-api")
    assert provider is not None
    assert provider.is_local is False
    assert provider.is_available() is False


def test_remote_provider_available_with_key(monkeypatch):
    monkeypatch.setattr(settings, "huggingface_api_key", "hf_test")
    provider = ProviderRegistry.get("huggingface-api")
    assert provider is not None
    assert provider.is_available() is True
