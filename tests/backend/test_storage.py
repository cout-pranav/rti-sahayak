"""Unit tests for the storage service abstraction."""

from pathlib import Path

import pytest

from app.core.config import get_settings
from app.services.storage import LocalStorageBackend, StorageBackend, get_storage_backend


@pytest.mark.unit
async def test_local_storage_put_get_delete_round_trip(tmp_path: Path) -> None:
    """LocalStorageBackend supports put, get, signed URL, and idempotent delete."""
    backend = LocalStorageBackend(base_dir=tmp_path)
    assert isinstance(backend, StorageBackend)

    key = "drafts/123/rti.pdf"
    payload = b"%PDF-1.4 test content"
    uri = await backend.put(key, payload, content_type="application/pdf")
    assert uri == "local://drafts/123/rti.pdf"

    fetched = await backend.get(key)
    assert fetched == payload

    url = await backend.get_signed_url(key)
    assert url.startswith("file://")

    await backend.delete(key)
    await backend.delete(key)  # idempotent
    with pytest.raises(FileNotFoundError):
        await backend.get(key)


@pytest.mark.unit
async def test_local_storage_rejects_path_traversal(tmp_path: Path) -> None:
    """Keys attempting to escape base_dir are rejected."""
    backend = LocalStorageBackend(base_dir=tmp_path)
    with pytest.raises(ValueError, match="path traversal"):
        await backend.put("../escape.txt", b"bad")


@pytest.mark.unit
def test_get_storage_backend_selects_local_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_storage_backend() returns LocalStorageBackend when STORAGE_BACKEND=local."""
    monkeypatch.setenv("STORAGE_BACKEND", "local")
    get_settings.cache_clear()
    try:
        backend = get_storage_backend()
        assert isinstance(backend, LocalStorageBackend)
    finally:
        get_settings.cache_clear()
