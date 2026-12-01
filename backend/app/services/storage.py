import httpx
from fastapi import HTTPException, status

from app.core.config import get_settings
from app.services.video import _safe_storage_path


async def create_signed_storage_url(object_path: str, expires_in: int = 900, *, job_id: str, kind: str) -> str:
    # The API has already checked row ownership. Also bind the persisted object
    # path to that job before using the server's privileged Storage credential.
    try:
        if kind not in {"video", "subtitles", "notes"}:
            raise ValueError("Invalid artifact kind")
        object_path = _safe_storage_path(job_id, object_path, kind=kind)
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Stored artifact path is invalid") from exc
    settings = get_settings()
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase Storage is not configured")

    url = (
        f"{settings.supabase_url.rstrip('/')}/storage/v1/object/sign/"
        f"{settings.supabase_storage_bucket}/{object_path.lstrip('/')}"
    )
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.post(
                url,
                headers={
                    "apikey": settings.supabase_service_role_key,
                    "Authorization": f"Bearer {settings.supabase_service_role_key}",
                    "Content-Type": "application/json",
                },
                json={"expiresIn": expires_in},
            )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Unable to create signed storage URL") from exc

    signed_path = response.json().get("signedURL") or response.json().get("signedUrl")
    if not signed_path:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Storage did not return a signed URL")
    if signed_path.startswith("http://") or signed_path.startswith("https://"):
        return signed_path
    return f"{settings.supabase_url.rstrip('/')}/storage/v1{signed_path if signed_path.startswith('/') else '/' + signed_path}"
