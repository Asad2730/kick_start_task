from __future__ import annotations

import logging
from typing import Any, Dict, Optional

try:
    from supabase import create_client
except Exception:  # pragma: no cover
    create_client = None

logger = logging.getLogger(__name__)


class SupabaseRepo:
    """Supabase REST client — use the same tables as `supabase/migrations`."""

    def __init__(self, url: str, key: str):
        if not create_client:
            raise RuntimeError("supabase package not installed or importable")
        from .config import normalize_supabase_url

        self.client = create_client(normalize_supabase_url(url), key)

    def insert_title_input(self, record: Dict[str, Any]) -> Any:
        payload = {k: v for k, v in record.items() if k in (
            "title", "notes_on_outline_before", "notes_on_outline_after", "status_outline_notes",
            "final_review_notes_status", "final_review_notes", "book_output_status",
        )}
        return self.client.table("title_inputs").insert(payload).execute()

    def upsert_outline(self, record: Dict[str, Any]) -> Any:
        return self.client.table("outlines").upsert(record).execute()

    def get_title_input(self, row_id: int) -> Optional[Dict]:
        res = self.client.table("title_inputs").select("*").eq("id", row_id).execute()
        data = getattr(res, "data", None) or res.get("data") if isinstance(res, dict) else None
        return data[0] if data else None

    def insert_outline_notes(self, title_input_id: int, notes: str) -> Any:
        rec = {"title_input_id": title_input_id, "notes": notes}
        return self.client.table("outline_notes").insert(rec).execute()
