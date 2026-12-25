"""Storage lokal fallback: PUT/GET bertanda tangan HMAC.

Hanya aktif bila S3_ENDPOINT kosong/local; di mode S3 endpoint ini 404.
"""

from fastapi import APIRouter, Request
from fastapi.responses import FileResponse

from app.config import get_settings
from app.errors import ApiError, not_found
from app.services import storage

router = APIRouter(prefix="/api/v1/storage", tags=["storage"])


def _check_active(method: str, key: str, expires: int, sig: str) -> None:
    if not get_settings().use_local_storage:
        raise not_found("Storage")
    if not storage.verify_local_signature(method, key, expires, sig):
        raise ApiError(403, "invalid_signature", "Tautan storage tidak valid.")


@router.put("/{key:path}")
async def put_object(key: str, request: Request, expires: int = 0, sig: str = ""):
    _check_active("PUT", key, expires, sig)
    data = await request.body()
    if len(data) > get_settings().max_upload_bytes:
        raise ApiError(413, "file_too_large", "File terlalu besar.")
    try:
        storage.write_local_stream(key, data)
    except FileExistsError as exc:
        raise ApiError(412, "upload_already_written", "File sudah diunggah.") from exc
    return {"ok": True, "bytes": len(data)}


@router.get("/{key:path}")
def get_object(key: str, expires: int = 0, sig: str = ""):
    _check_active("GET", key, expires, sig)
    path = storage.local_file_path(key)
    if not path.is_file():
        raise not_found("File")
    return FileResponse(path)
