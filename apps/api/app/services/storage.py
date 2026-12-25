"""Object storage S3 (MinIO dev / R2 prod) dengan fallback disk lokal.

Fallback lokal hanya aktif bila S3_ENDPOINT kosong atau "local": presigned
URL menunjuk ke endpoint /api/v1/storage/{key} bertanda tangan HMAC.
"""

import hashlib
import hmac
import os
import shutil
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

from app.config import get_settings
from app.observability import get_logger

log = get_logger("recaps.storage")

_s3_client = None


def _s3():
    global _s3_client
    if _s3_client is None:
        import boto3
        from botocore.config import Config

        s = get_settings()
        _s3_client = boto3.client(
            "s3",
            endpoint_url=s.s3_endpoint,
            region_name=s.s3_region or "auto",
            aws_access_key_id=s.s3_access_key or None,
            aws_secret_access_key=s.s3_secret_key or None,
            config=Config(
                connect_timeout=5,
                read_timeout=60,
                retries={"max_attempts": 3, "mode": "standard"},
                signature_version="s3v4",
            ),
        )
    return _s3_client


def _local_path(key: str) -> Path:
    # Kunci objek selalu dibuat server (u/{user_id}/...); tolak apa pun di
    # luar pola itu sebelum menyentuh filesystem.
    parts = key.split("/")
    if (
        not key
        or key.startswith("/")
        or "\\" in key
        or any(part in ("", ".", "..") for part in parts)
        or not all(
            part.replace("-", "").replace("_", "").replace(".", "").isalnum()
            for part in parts
        )
    ):
        raise ValueError("key storage tidak valid")
    root = os.path.realpath(get_settings().local_storage_dir)
    path = os.path.normpath(os.path.join(root, key))
    if not path.startswith(root + os.sep):
        raise ValueError("key di luar direktori storage")
    return Path(path)


def _sign(method: str, key: str, expires: int) -> str:
    secret = get_settings().storage_signing_secret.encode()
    msg = f"{method}\n{key}\n{expires}".encode()
    return hmac.new(secret, msg, hashlib.sha256).hexdigest()


def verify_local_signature(method: str, key: str, expires: int, sig: str) -> bool:
    if expires < int(time.time()):
        return False
    return hmac.compare_digest(_sign(method, key, expires), sig or "")


def presigned_put_url(
    key: str, content_type: str, size_bytes: int, expires_in: int = 900,
    *, create_only: bool = False,
) -> str:
    s = get_settings()
    if s.use_local_storage:
        expires = int(time.time()) + expires_in
        sig = _sign("PUT", key, expires)
        return f"{s.public_api_origin}/api/v1/storage/{quote(key)}?expires={expires}&sig={sig}"
    return _s3().generate_presigned_url(
        "put_object",
        Params={
            "Bucket": s.s3_bucket,
            "Key": key,
            "ContentType": content_type,
            "ContentLength": size_bytes,
            **({"IfNoneMatch": "*"} if create_only else {}),
        },
        ExpiresIn=expires_in,
    )


def presigned_get_url(key: str, expires_in: int = 900) -> str:
    """URL unduh sementara untuk memutar audio di UI detail rapat."""
    s = get_settings()
    if s.use_local_storage:
        expires = int(time.time()) + expires_in
        sig = _sign("GET", key, expires)
        return f"{s.public_api_origin}/api/v1/storage/{quote(key)}?expires={expires}&sig={sig}"
    return _s3().generate_presigned_url(
        "get_object",
        Params={"Bucket": s.s3_bucket, "Key": key},
        ExpiresIn=expires_in,
    )


def head_size(key: str) -> int | None:
    """Ukuran objek, atau None bila tidak ada."""
    s = get_settings()
    if s.use_local_storage:
        path = _local_path(key)
        return path.stat().st_size if path.is_file() else None
    try:
        resp = _s3().head_object(Bucket=s.s3_bucket, Key=key)
        return int(resp["ContentLength"])
    except Exception:
        return None


def download_to(key: str, dest_path: str, *, limit: int | None = None) -> str:
    s = get_settings()
    if limit is not None:
        if s.use_local_storage:
            body = _local_path(key).open("rb")
        else:
            body = _s3().get_object(Bucket=s.s3_bucket, Key=key)["Body"]
        try:
            remaining = limit
            with open(dest_path, "wb") as target:
                while chunk := body.read(min(1024 * 1024, remaining + 1)):
                    remaining -= len(chunk)
                    if remaining < 0:
                        raise ValueError("object exceeds download limit")
                    target.write(chunk)
        finally:
            body.close()
        return dest_path
    if s.use_local_storage:
        shutil.copyfile(_local_path(key), dest_path)
        return dest_path
    _s3().download_file(s.s3_bucket, key, dest_path)
    return dest_path


def read_bytes(key: str, limit: int | None = None) -> bytes:
    def read(stream) -> bytes:
        data = stream.read() if limit is None else stream.read(limit + 1)
        if limit is not None and len(data) > limit:
            raise ValueError("object exceeds read limit")
        return data

    s = get_settings()
    if s.use_local_storage:
        with _local_path(key).open("rb") as stream:
            return read(stream)
    body = _s3().get_object(Bucket=s.s3_bucket, Key=key)["Body"]
    try:
        return read(body)
    finally:
        body.close()


def put_bytes(key: str, data: bytes, content_type: str = "application/octet-stream") -> None:
    s = get_settings()
    if s.use_local_storage:
        path = _local_path(key)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return
    _s3().put_object(Bucket=s.s3_bucket, Key=key, Body=data, ContentType=content_type)


@contextmanager
def stage_local_upload(key: str):
    path = _local_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError()
    with tempfile.TemporaryDirectory(dir=path.parent, prefix=".upload-") as folder:
        tmp = Path(folder) / "body"
        yield tmp
        os.link(tmp, path)


def local_file_path(key: str) -> Path:
    return _local_path(key)


def delete_object(key: str | None) -> bool:
    if not key:
        return True
    s = get_settings()
    try:
        if s.use_local_storage:
            _local_path(key).unlink(missing_ok=True)
        else:
            _s3().delete_object(Bucket=s.s3_bucket, Key=key)
        return True
    except Exception:
        log.warning("storage_delete_failed")
        return False


def require_deletion(key: str | None) -> None:
    from app.errors import ApiError

    if not delete_object(key):
        raise ApiError(503, "storage_unavailable", "Penghapusan belum selesai. Coba lagi.")


def check_storage() -> bool:
    s = get_settings()
    try:
        if s.use_local_storage:
            root = Path(s.local_storage_dir)
            root.mkdir(parents=True, exist_ok=True)
            return os.access(root, os.W_OK)
        _s3().head_bucket(Bucket=s.s3_bucket)
        return True
    except Exception:
        return False
