"""Best-effort Supabase Storage cleanup for deleted jobs.

Storage deletion failures are recorded, never raised: the authoritative
database deletion must complete regardless of object storage state. The
caller decides whether to surface partial cleanup in its response.
"""
from __future__ import annotations

import logging
from typing import Any

import httpx

from app.core.config import Settings, get_settings

logger = logging.getLogger(__name__)


class StorageCleanupService:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _require_settings(self) -> None:
        if not self.settings.supabase_url or not self.settings.supabase_service_role_key:
            raise RuntimeError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY are required for cleanup")

    async def delete_prefix(self, prefix: str, *, transport: httpx.AsyncBaseTransport | None = None) -> dict[str, Any]:
        """Delete every object under a job-scoped prefix. Returns a summary."""
        self._require_settings()
        base = self.settings.supabase_url.rstrip("/")
        bucket = self.settings.supabase_storage_bucket
        headers = {
            "apikey": self.settings.supabase_service_role_key or "",
            "Authorization": f"Bearer {self.settings.supabase_service_role_key}",
        }
        deleted = 0
        errors: list[str] = []
        offset = 0
        async with httpx.AsyncClient(timeout=30.0, transport=transport) as client:
            while True:
                try:
                    response = await client.post(
                        f"{base}/storage/v1/object/{bucket}",
                        headers=headers,
                        json={"prefix": prefix, "limit": 100, "offset": offset},
                    )
                    response.raise_for_status()
                    payload = response.json()
                except httpx.HTTPError as exc:
                    errors.append(f"list failed for {prefix}: {exc}")
                    break
                items = payload.get("data") or []
                if not items:
                    break
                for item in items:
                    name = str(item.get("name") or "").strip()
                    if not name:
                        continue
                    try:
                        delete_response = await client.delete(
                            f"{base}/storage/v1/object/{bucket}/{name}", headers=headers
                        )
                        delete_response.raise_for_status()
                        deleted += 1
                    except httpx.HTTPError as exc:
                        errors.append(f"delete failed for {name}: {exc}")
                if len(items) < 100:
                    break
                offset += len(items)
        return {"prefix": prefix, "deleted": deleted, "errors": errors}
