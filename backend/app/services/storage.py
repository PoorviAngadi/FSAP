"""Write-once evidence storage with SHA-256 integrity (SRS FR-EVD-02/03)."""

import hashlib
import io
import os
import uuid
from pathlib import Path

from app.core.config import get_settings


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class StorageError(RuntimeError):
    pass


class LocalStorage:
    def __init__(self, root: str):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def put(self, data: bytes, filename: str) -> str:
        ext = Path(filename).suffix.lower()[:10]
        key = f"{uuid.uuid4().hex}{ext}"
        path = self.root / key[:2] / key
        path.parent.mkdir(parents=True, exist_ok=True)
        # 'xb' = fail if exists -> write-once
        with open(path, "xb") as fh:
            fh.write(data)
        os.chmod(path, 0o440)
        return key

    def get(self, key: str) -> bytes:
        path = self.root / key[:2] / key
        if not path.exists():
            raise StorageError(f"missing object {key}")
        return path.read_bytes()


class MinioStorage:
    def __init__(self, endpoint, access_key, secret_key, bucket):
        from minio import Minio

        self.client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=False)
        self.bucket = bucket
        if not self.client.bucket_exists(bucket):
            self.client.make_bucket(bucket)

    def put(self, data: bytes, filename: str) -> str:
        key = f"{uuid.uuid4().hex}{Path(filename).suffix.lower()[:10]}"
        self.client.put_object(self.bucket, key, io.BytesIO(data), len(data))
        return key

    def get(self, key: str) -> bytes:
        resp = self.client.get_object(self.bucket, key)
        try:
            return resp.read()
        finally:
            resp.close()
            resp.release_conn()


_storage = None


def get_storage():
    global _storage
    if _storage is None:
        s = get_settings()
        if s.storage_backend == "minio":
            _storage = MinioStorage(s.minio_endpoint, s.minio_access_key, s.minio_secret_key, s.minio_bucket)
        else:
            _storage = LocalStorage(s.evidence_dir)
    return _storage


def verify(key: str, expected_sha256: str) -> bool:
    return sha256_bytes(get_storage().get(key)) == expected_sha256
