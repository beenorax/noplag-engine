from types import ModuleType, SimpleNamespace

import pytest

from noplag_engine.ingestion.storage import (
    LocalFilesystemStorage,
    SupabaseStorage,
)


def test_local_storage_round_trip_and_delete(tmp_path):
    storage = LocalFilesystemStorage(tmp_path)
    key = "tenant/user/document"

    uri = storage.put(key, b"original document")
    assert uri.startswith("file://")
    assert storage.get(key) == b"original document"

    storage.delete(key)
    storage.delete(key)
    with pytest.raises(FileNotFoundError):
        storage.get(key)


def test_local_storage_rejects_path_traversal(tmp_path):
    storage = LocalFilesystemStorage(tmp_path)
    with pytest.raises(ValueError):
        storage.put("../outside.txt", b"unsafe")


def test_supabase_storage_operations(monkeypatch):
    calls = []
    fake_bucket = SimpleNamespace(
        upload=lambda *args, **kwargs: calls.append(("upload", args, kwargs)),
        download=lambda key: b"stored bytes",
        remove=lambda keys: calls.append(("remove", keys)),
    )

    fake_module = ModuleType("supabase")
    fake_module.create_client = lambda url, key: SimpleNamespace(
        storage=SimpleNamespace(from_=lambda bucket: fake_bucket)
    )
    monkeypatch.setitem(__import__("sys").modules, "supabase", fake_module)

    storage = SupabaseStorage("https://example.supabase.co", "server-key", "noplag-documents")

    uri = storage.put("tenant/user/document", b"original")
    assert uri == "supabase://noplag-documents/tenant/user/document"
    assert calls[0][0] == "upload"

    assert storage.get("tenant/user/document") == b"stored bytes"

    storage.delete("tenant/user/document")
    assert calls[-1] == ("remove", ["tenant/user/document"])
