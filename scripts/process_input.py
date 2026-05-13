"""Process CSV/Excel rows and run the outline stage (gated)."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

load_dotenv()

from typing import Union

from app.config import cfg
from app.llm_client import LLMClient
from app.outline_service import process_title_input
from app.postgres_repo import PostgresRepo
from app.repos import SupabaseRepo

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _extract_insert_id(insert_res: object) -> int | None:
    if isinstance(insert_res, dict):
        data = insert_res.get("data")
        if data and isinstance(data[0], dict):
            return data[0].get("id")
    data = getattr(insert_res, "data", None)
    if data and len(data):
        row0 = data[0]
        if isinstance(row0, dict):
            return row0.get("id")
        return getattr(row0, "id", None)
    return None


def main(path: str) -> None:
    p = Path(path)
    if not p.exists():
        logger.error("Input file not found: %s", path)
        return

    df = pd.read_csv(p) if p.suffix.lower() == ".csv" else pd.read_excel(p)

    required = {"title", "notes_on_outline_before"}
    if not required.issubset(set(df.columns)):
        logger.error("Input file must include columns: %s", ",".join(sorted(required)))
        return

    llm = LLMClient()
    if cfg.supabase_url and cfg.supabase_key:
        repo: Union[PostgresRepo, SupabaseRepo] = SupabaseRepo(cfg.supabase_url, cfg.supabase_key)
    else:
        repo = PostgresRepo(cfg.postgres_host, cfg.postgres_port, cfg.postgres_user, cfg.postgres_password, cfg.postgres_db)

    for _, row in df.iterrows():
        rec = {
            "title": row["title"],
            "notes_on_outline_before": row.get("notes_on_outline_before"),
            "notes_on_outline_after": row.get("notes_on_outline_after") if "notes_on_outline_after" in df.columns else None,
            "status_outline_notes": row.get("status_outline_notes") if "status_outline_notes" in df.columns else None,
            "final_review_notes_status": row.get("final_review_notes_status") if "final_review_notes_status" in df.columns else None,
            "final_review_notes": row.get("final_review_notes") if "final_review_notes" in df.columns else None,
            "book_output_status": row.get("book_output_status") if "book_output_status" in df.columns else None,
        }
        insert_res = repo.insert_title_input(rec)
        inserted_id = _extract_insert_id(insert_res)
        if not inserted_id and isinstance(insert_res, dict):
            try:
                inserted_id = insert_res["data"][0]["id"]
            except Exception:
                inserted_id = None

        if inserted_id:
            rec["id"] = inserted_id
        else:
            logger.error("Could not determine inserted id for row: %s", rec.get("title"))
            continue

        outline = process_title_input(rec, repo, llm)
        if outline:
            logger.info("Outline generated for title: %s", rec["title"])
        else:
            logger.info("Outline not generated for title: %s (gating)", rec["title"])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/process_input.py path/to/input.csv")
    else:
        main(sys.argv[1])
