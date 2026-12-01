"""Object storage for original corpus upload bytes.

Extracted text remains in Postgres. Original bytes can be stored locally
for tests or in a private Supabase Storage bucket for deployment.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path, PurePosixPath
from typing import Protocol


class ObjectStorage(Protocol):
    """Minimal blob store interface."""

    def put(self, key: str, data: bytes) -> str:
        """Store bytes and return the source URI."""
        ...

    def get(self, key: str) -> bytes:
        """Read previously stored bytes."""
        ...

    def delete(self, key: str) -> None:
        """Delete an object; a missing object is acceptable."""
        ...


def _validate_key(key: str) -> str:
    """Reject absolute paths and traversal attempts."""
    if not key or "\\" in key:
        raise ValueError("invalid storage key")

    path = PurePosixPath(key)
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError("invalid storage key")

    return path.as_posix()


class LocalFilesystemStorage:
    """ObjectStorage backed by a directory tree."""

    def __init__(self, root: Path | str) -> None:
        self.root = Path(root).resolve()

    def _path(self, key: str) -> Path:
        path = (self.root / _validate_key(key)).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError(f"key {key!r} escapes storage root")
        return path

    def put(self, key: str, data: bytes) -> str:
        path = self._path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path.as_uri()

    def get(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)


class SupabaseStorage:
    """ObjectStorage backed by a private Supabase Storage bucket."""

    def __init__(self, url: str, key: str, bucket: str) -> None:
        from supabase import create_client

        self.bucket_name = bucket
        self.client = create_client(url, key)
        self.bucket = self.client.storage.from_(bucket)

    def put(self, key: str, data: bytes) -> str:
        key = _validate_key(key)
        try:
            self.bucket.upload(
                key,
                data,
                file_options={
                    "content-type": "application/octet-stream",
                    "upsert": "false",
                },
            )
        except Exception as exc:
            raise OSError(f"Supabase Storage upload failed: {exc}") from exc

        return f"supabase://{self.bucket_name}/{key}"

    def get(self, key: str) -> bytes:
        key = _validate_key(key)
        try:
            return self.bucket.download(key)
        except Exception as exc:
            raise OSError(f"Supabase Storage download failed: {exc}") from exc

    def delete(self, key: str) -> None:
        key = _validate_key(key)
        try:
            self.bucket.remove([key])
        except Exception as exc:
            raise OSError(f"Supabase Storage delete failed: {exc}") from exc


def _default_root() -> str:
    configured = os.environ.get("CORPUS_STORAGE_DIR")
    if configured:
        return configured
    return str(Path(tempfile.gettempdir()) / "noplag-corpus")


def get_object_storage() -> ObjectStorage:
    """Return Supabase storage when configured; otherwise use local storage."""
    url = os.environ.get("SUPABASE_URL")
    key = (
        os.environ.get("SUPABASE_SERVICE_ROLE_KEY")
        or os.environ.get("SUPABASE_SECRET_KEY")
    )

    if url or key:
        if not url or not key:
            raise RuntimeError(
                "Both SUPABASE_URL and a Supabase server-side key are required"
            )
        bucket = os.environ.get("SUPABASE_STORAGE_BUCKET", "noplag-documents")
        return SupabaseStorage(url, key, bucket)

    return LocalFilesystemStorage(_default_root())
