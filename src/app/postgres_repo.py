from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class PostgresRepo:
    def __init__(self, host: str, port: int, user: str, password: str, db: str):
        self.url = f"postgresql+psycopg2://{user}:{password}@{host}:{port}/{db}"
        self.engine: Engine = create_engine(self.url, future=True)
        self._ensure_schema()

    def _ensure_schema(self) -> None:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    """
                CREATE TABLE IF NOT EXISTS title_inputs (
                    id SERIAL PRIMARY KEY,
                    title TEXT NOT NULL,
                    notes_on_outline_before TEXT,
                    notes_on_outline_after TEXT,
                    status_outline_notes TEXT,
                    final_review_notes_status TEXT,
                    final_review_notes TEXT,
                    book_output_status TEXT DEFAULT 'paused',
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS outlines (
                    id SERIAL PRIMARY KEY,
                    title_input_id INTEGER REFERENCES title_inputs(id) ON DELETE CASCADE,
                    outline_text TEXT,
                    generated_at TIMESTAMPTZ,
                    UNIQUE (title_input_id)
                );
                CREATE TABLE IF NOT EXISTS outline_notes (
                    id SERIAL PRIMARY KEY,
                    title_input_id INTEGER REFERENCES title_inputs(id) ON DELETE CASCADE,
                    notes TEXT,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );
                CREATE TABLE IF NOT EXISTS chapters (
                    id SERIAL PRIMARY KEY,
                    title_input_id INTEGER REFERENCES title_inputs(id) ON DELETE CASCADE,
                    chapter_number INTEGER,
                    chapter_title TEXT,
                    chapter_text TEXT,
                    chapter_notes_status TEXT,
                    chapter_notes TEXT,
                    created_at TIMESTAMPTZ DEFAULT NOW(),
                    updated_at TIMESTAMPTZ DEFAULT NOW(),
                    UNIQUE (title_input_id, chapter_number)
                );
                CREATE TABLE IF NOT EXISTS chapter_summaries (
                    id SERIAL PRIMARY KEY,
                    chapter_id INTEGER REFERENCES chapters(id) ON DELETE CASCADE,
                    chapter_number INTEGER,
                    title_input_id INTEGER NOT NULL REFERENCES title_inputs(id) ON DELETE CASCADE,
                    summary_text TEXT,
                    created_at TIMESTAMPTZ DEFAULT NOW()
                );
                """
                )
            )
            # Legacy column renames (if upgrading from older scaffold)
            conn.execute(
                text(
                    """
                DO $$ BEGIN
                    IF EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name='chapters' AND column_name='notes_status'
                    ) AND NOT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name='chapters' AND column_name='chapter_notes_status'
                    ) THEN
                        ALTER TABLE chapters RENAME COLUMN notes_status TO chapter_notes_status;
                    END IF;
                    IF EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name='chapters' AND column_name='notes'
                    ) AND NOT EXISTS (
                        SELECT 1 FROM information_schema.columns
                        WHERE table_name='chapters' AND column_name='chapter_notes'
                    ) THEN
                        ALTER TABLE chapters RENAME COLUMN notes TO chapter_notes;
                    END IF;
                END $$;
                """
                )
            )
            for stmt in (
                "ALTER TABLE title_inputs ADD COLUMN IF NOT EXISTS final_review_notes_status TEXT;",
                "ALTER TABLE title_inputs ADD COLUMN IF NOT EXISTS final_review_notes TEXT;",
                "ALTER TABLE title_inputs ADD COLUMN IF NOT EXISTS book_output_status TEXT DEFAULT 'paused';",
                "ALTER TABLE title_inputs ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();",
                "ALTER TABLE chapters ADD COLUMN IF NOT EXISTS chapter_notes_status TEXT;",
                "ALTER TABLE chapters ADD COLUMN IF NOT EXISTS chapter_notes TEXT;",
                "ALTER TABLE chapters ADD COLUMN IF NOT EXISTS updated_at TIMESTAMPTZ DEFAULT NOW();",
            ):
                conn.execute(text(stmt))
            conn.execute(
                text(
                    """
                DO $$
                BEGIN
                    ALTER TABLE chapter_summaries
                    ADD CONSTRAINT chapter_summaries_title_input_id_fkey
                    FOREIGN KEY (title_input_id) REFERENCES title_inputs(id) ON DELETE CASCADE;
                EXCEPTION
                    WHEN duplicate_object THEN NULL;
                    WHEN invalid_foreign_key THEN NULL;
                    WHEN undefined_column THEN NULL;
                END $$;
                """
                )
            )

    def insert_title_input(self, record: dict) -> dict:
        sql = text(
            """
            INSERT INTO title_inputs (
              title, notes_on_outline_before, notes_on_outline_after, status_outline_notes,
              final_review_notes_status, final_review_notes, book_output_status
            ) VALUES (
              :title, :nob, :noa, :status,
              :frs, :frn, COALESCE(:bos, 'paused')
            ) RETURNING id
            """
        )
        with self.engine.begin() as conn:
            res = conn.execute(
                sql,
                {
                    "title": record.get("title"),
                    "nob": record.get("notes_on_outline_before"),
                    "noa": record.get("notes_on_outline_after"),
                    "status": record.get("status_outline_notes"),
                    "frs": record.get("final_review_notes_status"),
                    "frn": record.get("final_review_notes"),
                    "bos": record.get("book_output_status"),
                },
            )
            inserted_id = res.scalar()
            return {"data": [{"id": inserted_id}]}

    def update_title_input(self, title_id: int, fields: dict) -> None:
        allowed = {
            "title",
            "notes_on_outline_before",
            "notes_on_outline_after",
            "status_outline_notes",
            "final_review_notes_status",
            "final_review_notes",
            "book_output_status",
        }
        sets = []
        params: dict[str, Any] = {"id": title_id}
        for k, v in fields.items():
            if k in allowed:
                sets.append(f"{k} = :{k}")
                params[k] = v
        if not sets:
            return
        sets.append("updated_at = :updated_at")
        params["updated_at"] = _utcnow()
        sql = text(f"UPDATE title_inputs SET {', '.join(sets)} WHERE id = :id")
        with self.engine.begin() as conn:
            conn.execute(sql, params)

    def upsert_outline(self, record: dict) -> dict:
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM outlines WHERE title_input_id = :tid"), {"tid": record["title_input_id"]})
            conn.execute(
                text(
                    "INSERT INTO outlines (title_input_id, outline_text, generated_at) VALUES (:tid, :text, :gen)"
                ),
                {
                    "tid": record["title_input_id"],
                    "text": record.get("outline_text"),
                    "gen": record.get("generated_at") or _utcnow(),
                },
            )
        return {"status": "ok"}

    def get_outline_row(self, title_input_id: int) -> Optional[dict]:
        with self.engine.connect() as conn:
            res = conn.execute(
                text("SELECT * FROM outlines WHERE title_input_id = :id"),
                {"id": title_input_id},
            )
            r = res.mappings().fetchone()
            return dict(r) if r else None

    def delete_chapters_for_title(self, title_input_id: int) -> None:
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM chapters WHERE title_input_id = :tid"), {"tid": title_input_id})

    def create_chapters_from_outline(self, title_input_id: int, chapters: list[dict]) -> dict:
        with self.engine.begin() as conn:
            for ch in chapters:
                conn.execute(
                    text(
                        """
                    INSERT INTO chapters (title_input_id, chapter_number, chapter_title, chapter_notes_status)
                    VALUES (:tid, :num, :title, :cns)
                    ON CONFLICT (title_input_id, chapter_number) DO UPDATE SET
                      chapter_title = EXCLUDED.chapter_title,
                      chapter_notes_status = EXCLUDED.chapter_notes_status,
                      updated_at = NOW()
                    """
                    ),
                    {
                        "tid": title_input_id,
                        "num": ch["chapter_number"],
                        "title": ch["chapter_title"],
                        "cns": ch.get("chapter_notes_status") or "",
                    },
                )
        return {"status": "ok"}

    def list_chapters(self, title_input_id: int) -> list[dict]:
        with self.engine.connect() as conn:
            res = conn.execute(
                text(
                    """
                SELECT id, chapter_number, chapter_title, chapter_notes_status, chapter_notes,
                       CASE WHEN chapter_text IS NOT NULL AND length(trim(chapter_text)) > 0 THEN true ELSE false END AS has_text
                FROM chapters WHERE title_input_id = :tid ORDER BY chapter_number
                """
                ),
                {"tid": title_input_id},
            )
            return [dict(r) for r in res.mappings().fetchall()]

    def get_chapter(self, title_input_id: int, chapter_number: int) -> Optional[dict]:
        with self.engine.connect() as conn:
            res = conn.execute(
                text("SELECT * FROM chapters WHERE title_input_id = :tid AND chapter_number = :num"),
                {"tid": title_input_id, "num": chapter_number},
            )
            r = res.mappings().fetchone()
            return dict(r) if r else None

    def upsert_chapter_text(self, chapter_id: int, body: str) -> dict:
        with self.engine.begin() as conn:
            conn.execute(
                text("UPDATE chapters SET chapter_text = :text, updated_at = NOW() WHERE id = :id"),
                {"text": body, "id": chapter_id},
            )
        return {"status": "ok"}

    def insert_chapter_summary(self, chapter_id: int, chapter_number: int, title_input_id: int, summary_text: str) -> dict:
        with self.engine.begin() as conn:
            conn.execute(text("DELETE FROM chapter_summaries WHERE chapter_id = :cid"), {"cid": chapter_id})
            conn.execute(
                text(
                    """
                INSERT INTO chapter_summaries (chapter_id, chapter_number, title_input_id, summary_text)
                VALUES (:cid, :num, :tid, :summary)
                """
                ),
                {
                    "cid": chapter_id,
                    "num": chapter_number,
                    "tid": title_input_id,
                    "summary": summary_text,
                },
            )
        return {"status": "ok"}

    def get_summaries_for_previous(self, title_input_id: int, upto_chapter_number: int) -> list[str]:
        with self.engine.connect() as conn:
            res = conn.execute(
                text(
                    """
                SELECT summary_text FROM chapter_summaries
                WHERE title_input_id = :tid AND chapter_number < :num
                ORDER BY chapter_number
                """
                ),
                {"tid": title_input_id, "num": upto_chapter_number},
            )
            return [r[0] for r in res.fetchall()]

    def set_chapter_notes(self, chapter_id: int, notes_status: str | None, notes: str | None = None) -> dict:
        with self.engine.begin() as conn:
            conn.execute(
                text(
                    "UPDATE chapters SET chapter_notes_status = :status, chapter_notes = :notes, updated_at = NOW() WHERE id = :id"
                ),
                {"status": notes_status, "notes": notes, "id": chapter_id},
            )
        return {"status": "ok"}

    def get_title_input(self, row_id: int) -> Optional[dict]:
        with self.engine.connect() as conn:
            res = conn.execute(text("SELECT * FROM title_inputs WHERE id = :id"), {"id": row_id})
            r = res.mappings().fetchone()
            return dict(r) if r else None

    def list_title_inputs(self, limit: int = 50) -> list[dict]:
        with self.engine.connect() as conn:
            res = conn.execute(
                text("SELECT * FROM title_inputs ORDER BY id DESC LIMIT :lim"),
                {"lim": limit},
            )
            return [dict(r) for r in res.mappings().fetchall()]

    def insert_outline_notes(self, title_input_id: int, notes: str) -> dict:
        with self.engine.begin() as conn:
            conn.execute(
                text("INSERT INTO outline_notes (title_input_id, notes) VALUES (:tid, :notes)"),
                {"tid": title_input_id, "notes": notes},
            )
        return {"status": "ok"}
