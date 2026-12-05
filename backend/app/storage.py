"""File storage abstraction. LocalStorage is used for development; add an object-storage backend
(e.g. S3-compatible) by implementing the same four methods and returning it from get_storage()."""
from __future__ import annotations

import abc
import re
import uuid
from pathlib import Path

from . import config


class StorageBackend(abc.ABC):
    @abc.abstractmethod
    def save(self, key: str, data: bytes) -> None: ...
    @abc.abstractmethod
    def read(self, key: str) -> bytes: ...
    @abc.abstractmethod
    def delete(self, key: str) -> None: ...
    @abc.abstractmethod
    def exists(self, key: str) -> bool: ...


class LocalStorage(StorageBackend):
    def __init__(self, root: Path):
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_\-]+/[A-Za-z0-9_\-]+\.[a-z0-9]{2,5}", key):
            raise ValueError("invalid storage key")
        p = (self.root / key).resolve()
        if self.root.resolve() not in p.parents:
            raise ValueError("invalid storage key")
        return p

    def save(self, key: str, data: bytes) -> None:
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)

    def read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def delete(self, key: str) -> None:
        self._path(key).unlink(missing_ok=True)

    def exists(self, key: str) -> bool:
        return self._path(key).exists()


def get_storage() -> StorageBackend:
    return LocalStorage(config.UPLOAD_DIR)


# ---- upload validation: allow-list by *content* (magic bytes), never by the client's claim alone ----
ALLOWED = {
    "image/jpeg": ("jpg", [b"\xff\xd8\xff"]),
    "image/png": ("png", [b"\x89PNG\r\n\x1a\n"]),
    "image/gif": ("gif", [b"GIF87a", b"GIF89a"]),
    "image/webp": ("webp", [b"RIFF"]),
    "application/pdf": ("pdf", [b"%PDF-"]),
}
EXT_TO_TYPE = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "gif": "image/gif", "webp": "image/webp",
               "pdf": "application/pdf"}


class UploadRejected(ValueError):
    pass


def sniff(data: bytes, filename: str) -> str:
    """Return the verified content type or raise UploadRejected."""
    if not data:
        raise UploadRejected("The file is empty")
    if len(data) > config.MAX_UPLOAD_BYTES:
        raise UploadRejected(f"The file is larger than {config.MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    claimed = EXT_TO_TYPE.get(ext)
    if claimed is None:
        raise UploadRejected("Only JPG, PNG, GIF, WebP images and PDF documents are allowed")
    _, magics = ALLOWED[claimed]
    if not any(data.startswith(m) for m in magics):
        raise UploadRejected("The file contents do not match its extension")
    if claimed == "image/webp" and data[8:12] != b"WEBP":
        raise UploadRejected("The file contents do not match its extension")
    return claimed


def safe_filename(name: str) -> str:
    name = name.replace("\\", "/").split("/")[-1]
    name = re.sub(r"[^\w.\- ]", "_", name).strip(" .")[:150]
    return name or "file"


def new_key(org_id: int, content_type: str) -> str:
    return f"org{org_id}/{uuid.uuid4().hex}.{ALLOWED[content_type][0]}"
