"""Object storage abstraction for local development and Google Cloud Storage."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from pathlib import Path
from typing import Protocol, runtime_checkable

from app.core.config import get_settings


@runtime_checkable
class StorageBackend(Protocol):
    """Protocol for storing, retrieving, and deleting binary artifacts."""

    async def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        """Store bytes under ``key`` and return a storage URI."""
        ...

    async def get(self, key: str) -> bytes:
        """Retrieve bytes for ``key``. Raises ``FileNotFoundError`` if missing."""
        ...

    async def delete(self, key: str) -> None:
        """Delete ``key`` if it exists (idempotent)."""
        ...

    async def get_signed_url(self, key: str, expires_in_seconds: int = 3600) -> str:
        """Return a time-limited download URL (or local file URI in dev)."""
        ...


class LocalStorageBackend:
    """Filesystem-backed storage for local development and tests."""

    def __init__(self, base_dir: Path | str = Path("./storage")) -> None:
        self.base_dir = Path(base_dir).resolve()

    def _resolve_key(self, key: str) -> tuple[str, Path]:
        normalized = key.lstrip("/").replace("\\", "/")
        if not normalized:
            raise ValueError("Storage key must not be empty")
        target = (self.base_dir / normalized).resolve()
        if not target.is_relative_to(self.base_dir):
            raise ValueError(f"Invalid storage key (path traversal): {key}")
        return normalized, target

    async def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        normalized, target = self._resolve_key(key)
        await asyncio.to_thread(target.parent.mkdir, parents=True, exist_ok=True)
        await asyncio.to_thread(target.write_bytes, data)
        return f"local://{normalized}"

    async def get(self, key: str) -> bytes:
        _, target = self._resolve_key(key)
        if not await asyncio.to_thread(target.is_file):
            raise FileNotFoundError(f"Object not found: {key}")
        return await asyncio.to_thread(target.read_bytes)

    async def delete(self, key: str) -> None:
        _, target = self._resolve_key(key)
        await asyncio.to_thread(target.unlink, missing_ok=True)

    async def get_signed_url(self, key: str, expires_in_seconds: int = 3600) -> str:
        _, target = self._resolve_key(key)
        return target.as_uri()


class GCSStorageBackend:
    """Google Cloud Storage backend for Cloud Run deployments."""

    def __init__(self, bucket_name: str) -> None:
        if not bucket_name:
            raise ValueError("GCS_BUCKET_NAME must be configured for GCSStorageBackend")
        try:
            from google.cloud import storage  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "google-cloud-storage is required when STORAGE_BACKEND=gcs"
            ) from exc
        self.bucket_name = bucket_name
        self._client = storage.Client()
        self._bucket = self._client.bucket(bucket_name)

    async def put(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/octet-stream",
    ) -> str:
        blob = self._bucket.blob(key.lstrip("/"))
        await asyncio.to_thread(blob.upload_from_string, data, content_type=content_type)
        return f"gs://{self.bucket_name}/{blob.name}"

    async def get(self, key: str) -> bytes:
        blob = self._bucket.blob(key.lstrip("/"))
        if not await asyncio.to_thread(blob.exists):
            raise FileNotFoundError(f"GCS object not found: {key}")
        return await asyncio.to_thread(blob.download_as_bytes)

    async def delete(self, key: str) -> None:
        blob = self._bucket.blob(key.lstrip("/"))
        if await asyncio.to_thread(blob.exists):
            await asyncio.to_thread(blob.delete)

    async def get_signed_url(self, key: str, expires_in_seconds: int = 3600) -> str:
        blob = self._bucket.blob(key.lstrip("/"))
        return await asyncio.to_thread(
            blob.generate_signed_url,
            version="v4",
            expiration=timedelta(seconds=expires_in_seconds),
            method="GET",
        )


def get_storage_backend() -> StorageBackend:
    """Instantiate the configured ``StorageBackend`` from ``STORAGE_BACKEND``."""
    settings = get_settings()
    backend = settings.storage_backend.strip().lower()
    if backend == "local":
        return LocalStorageBackend(base_dir=settings.local_storage_path)
    if backend == "gcs":
        return GCSStorageBackend(bucket_name=settings.gcs_bucket_name)
    raise ValueError(f"Unsupported STORAGE_BACKEND: {settings.storage_backend}")
