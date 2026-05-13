from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Optional, Protocol

from .llm_client import LLMClient
from .models import Outline

logger = logging.getLogger(__name__)


class OutlineRepo(Protocol):
    def upsert_outline(self, record: dict[str, Any]) -> Any: ...

    def insert_outline_notes(self, title_input_id: int, notes: str) -> Any: ...


def process_title_input(title_row: dict, repo: OutlineRepo, llm: LLMClient) -> Optional[Outline]:
    """Generate outline only when `notes_on_outline_before` is non-empty."""
    notes_before = title_row.get("notes_on_outline_before")
    if not notes_before or str(notes_before).strip() == "":
        logger.info("Skipping outline generation — missing notes_on_outline_before")
        return None

    title = title_row.get("title")
    notes_after = title_row.get("notes_on_outline_after")

    outline_text = llm.generate_outline(title, str(notes_before), str(notes_after) if notes_after else None)

    ts = datetime.now(timezone.utc)
    outline_record = {
        "title_input_id": title_row.get("id"),
        "outline_text": outline_text,
        "generated_at": ts.isoformat(),
    }

    repo.upsert_outline(outline_record)

    return Outline(
        id=None,
        title_input_id=title_row.get("id"),
        outline_text=outline_text,
        generated_at=outline_record["generated_at"],
    )
