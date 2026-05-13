from __future__ import annotations

import io
import os
import re
from enum import Enum
from pathlib import Path
from typing import Any, Literal

from docx import Document
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, StreamingResponse
from pydantic import BaseModel

from app.config import cfg
from app.llm_client import LLMClient
from app.notifications import notify
from app.postgres_repo import PostgresRepo
from app.research import fetch_research_context

app = FastAPI(
    title="BookGen API",
    version="0.2.0",
    description=(
        "**Docker Compose — quick links**\n\n"
        "- **API docs (Swagger):** http://localhost:8000/docs\n"
        "- **Editor UI (Next.js):** http://localhost:3000\n"
        "- **Database GUI (Adminer):** http://localhost:8080\n\n"
        "**Adminer:** choose *PostgreSQL*, Server `db`, Username `postgres`, Password `postgres`, Database `books`.\n\n"
        "Postgres files live in Docker volume `db_data` (only `docker compose down -v` deletes that data)."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ALLOW_ORIGINS", "*").split(","),
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

repo: PostgresRepo | None = None
llm: LLMClient | None = None


def _post_note_gate(status: str | None) -> Literal["wait", "proceed", "pause"]:
    s = (status or "").strip().lower()
    if s == "yes":
        return "wait"
    if s == "no_notes_needed":
        return "proceed"
    if s in ("no", ""):
        return "pause"
    return "pause"


@app.on_event("startup")
def startup() -> None:
    global repo, llm
    repo = PostgresRepo(
        cfg.postgres_host,
        cfg.postgres_port,
        cfg.postgres_user,
        cfg.postgres_password,
        cfg.postgres_db,
    )
    llm = LLMClient()


class TitleIn(BaseModel):
    title: str
    notes_on_outline_before: str | None = None
    notes_on_outline_after: str | None = None
    status_outline_notes: str | None = None
    final_review_notes_status: str | None = None
    final_review_notes: str | None = None
    book_output_status: str | None = None


class TitlePatch(BaseModel):
    title: str | None = None
    notes_on_outline_before: str | None = None
    notes_on_outline_after: str | None = None
    status_outline_notes: str | None = None
    final_review_notes_status: str | None = None
    final_review_notes: str | None = None
    book_output_status: str | None = None


class ChapterNotesIn(BaseModel):
    chapter_notes_status: str | None = None
    chapter_notes: str | None = None


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/titles")
def list_titles() -> dict[str, Any]:
    assert repo is not None
    return {"titles": repo.list_title_inputs()}


@app.post("/titles")
def create_title(payload: TitleIn) -> dict[str, Any]:
    assert repo is not None
    rec = payload.model_dump()
    res = repo.insert_title_input(rec)
    tid = res["data"][0]["id"]
    if not (rec.get("notes_on_outline_before") or "").strip():
        notify(
            "Book workflow — paused",
            f"Title #{tid} created without notes_on_outline_before; outline generation is blocked until notes exist.",
        )
    return {"id": tid}


@app.patch("/titles/{title_id}")
def patch_title(title_id: int, payload: TitlePatch) -> dict[str, str]:
    assert repo is not None
    row = repo.get_title_input(title_id)
    if not row:
        raise HTTPException(status_code=404, detail="Title not found")
    data = payload.model_dump(exclude_unset=True)
    if not data:
        return {"status": "ok"}
    repo.update_title_input(title_id, data)
    return {"status": "ok"}


@app.post("/titles/{title_id}/generate_outline")
def generate_outline(title_id: int) -> dict[str, Any]:
    assert repo is not None and llm is not None
    row = repo.get_title_input(title_id)
    if not row:
        raise HTTPException(status_code=404, detail="Title not found")

    if not (row.get("notes_on_outline_before") or "").strip():
        notify("Book workflow — paused", f"Title #{title_id}: cannot generate outline without notes_on_outline_before.")
        raise HTTPException(status_code=400, detail="notes_on_outline_before is required before outline generation")

    research = ""
    if cfg.enable_research:
        research = fetch_research_context(f"{row.get('title')} book outline")

    try:
        outline_text = llm.generate_outline(
            row["title"],
            row["notes_on_outline_before"],
            row.get("notes_on_outline_after"),
            research_context=research,
        )
    except RuntimeError as e:
        notify("Book workflow — error", f"Title #{title_id}: outline failed — {e}")
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        notify("Book workflow — error", f"Title #{title_id}: outline generation failed — {e}")
        raise HTTPException(status_code=503, detail="Outline generation failed") from e
    repo.upsert_outline({"title_input_id": title_id, "outline_text": outline_text, "generated_at": None})

    gate = _post_note_gate(row.get("status_outline_notes"))
    if gate == "wait":
        notify(
            "Outline ready for review",
            f"Title #{title_id} ({row.get('title')}): outline generated; status_outline_notes=yes — waiting for editor notes.",
        )
    elif gate == "pause":
        notify(
            "Book workflow — paused",
            f"Title #{title_id}: outline generated but status_outline_notes is empty/no — workflow paused until status is set.",
        )
    else:
        notify(
            "Outline generated",
            f"Title #{title_id} ({row.get('title')}): outline ready; status_outline_notes=no_notes_needed — you may proceed to chapters.",
        )

    return {"outline": outline_text, "post_outline_gate": gate}


@app.post("/titles/{title_id}/regenerate_outline")
def regenerate_outline(title_id: int) -> dict[str, Any]:
    """Regenerate using optional notes_on_outline_after + log to outline_notes."""
    assert repo is not None and llm is not None
    row = repo.get_title_input(title_id)
    if not row:
        raise HTTPException(status_code=404, detail="Title not found")
    if not (row.get("notes_on_outline_before") or "").strip():
        raise HTTPException(status_code=400, detail="notes_on_outline_before is required")

    after = row.get("notes_on_outline_after")
    if after:
        repo.insert_outline_notes(title_id, str(after))

    research = ""
    if cfg.enable_research:
        research = fetch_research_context(f"{row.get('title')} book outline revision")

    try:
        outline_text = llm.generate_outline(
            row["title"],
            row["notes_on_outline_before"],
            str(after) if after else None,
            research_context=research,
        )
    except RuntimeError as e:
        notify("Book workflow — error", f"Title #{title_id}: outline regeneration failed — {e}")
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        notify("Book workflow — error", f"Title #{title_id}: outline regeneration failed — {e}")
        raise HTTPException(status_code=503, detail="Outline regeneration failed") from e
    repo.upsert_outline({"title_input_id": title_id, "outline_text": outline_text, "generated_at": None})
    notify("Outline regenerated", f"Title #{title_id} ({row.get('title')}): outline was regenerated using latest editor notes.")
    return {"outline": outline_text}


@app.get("/titles/{title_id}/outline")
def get_outline(title_id: int) -> dict[str, Any]:
    assert repo is not None
    if not repo.get_title_input(title_id):
        raise HTTPException(status_code=404, detail="Title not found")
    o = repo.get_outline_row(title_id)
    if not o:
        raise HTTPException(status_code=404, detail="Outline not found")
    return {"outline": dict(o)}


@app.post("/titles/{title_id}/create_chapters")
def create_chapters(title_id: int) -> dict[str, Any]:
    assert repo is not None and llm is not None
    row = repo.get_title_input(title_id)
    if not row:
        raise HTTPException(status_code=404, detail="Title not found")

    gate = _post_note_gate(row.get("status_outline_notes"))
    if gate == "wait":
        raise HTTPException(status_code=400, detail="Waiting for outline notes (status_outline_notes=yes)")
    if gate == "pause":
        raise HTTPException(status_code=400, detail="Paused: set status_outline_notes to no_notes_needed or yes")

    o = repo.get_outline_row(title_id)
    if not o or not o.get("outline_text"):
        raise HTTPException(status_code=404, detail="Outline not found")

    try:
        chapters = llm.extract_chapters_from_outline(o["outline_text"], row["title"])
    except RuntimeError as e:
        notify("Book workflow — error", f"Title #{title_id}: chapter list extraction failed — {e}")
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        notify("Book workflow — error", f"Title #{title_id}: chapter list extraction failed — {e}")
        raise HTTPException(status_code=503, detail="Chapter list extraction failed") from e

    if not chapters:
        notify(
            "Book workflow — error",
            f"Title #{title_id}: could not parse chapters from outline; try regenerating the outline.",
        )
        raise HTTPException(status_code=500, detail="Could not parse chapters from outline; try regenerating outline")

    payload = [
        {"chapter_number": c["chapter_number"], "chapter_title": c["chapter_title"], "chapter_notes_status": ""}
        for c in chapters
    ]
    repo.create_chapters_from_outline(title_id, payload)
    return {"status": "created", "chapters": payload}


@app.get("/titles/{title_id}/chapters")
def list_chapters(title_id: int) -> dict[str, Any]:
    assert repo is not None
    return {"chapters": repo.list_chapters(title_id)}


@app.get("/titles/{title_id}/chapters/{chapter_number}")
def get_chapter(title_id: int, chapter_number: int) -> dict[str, Any]:
    assert repo is not None
    ch = repo.get_chapter(title_id, chapter_number)
    if not ch:
        raise HTTPException(status_code=404, detail="Chapter not found")
    return ch


@app.post("/titles/{title_id}/chapters/{chapter_number}/notes")
def add_chapter_notes(title_id: int, chapter_number: int, payload: ChapterNotesIn) -> dict[str, str]:
    assert repo is not None
    ch = repo.get_chapter(title_id, chapter_number)
    if not ch:
        raise HTTPException(status_code=404, detail="Chapter not found")
    repo.set_chapter_notes(ch["id"], payload.chapter_notes_status, payload.chapter_notes)
    return {"status": "ok"}


@app.post("/titles/{title_id}/chapters/{chapter_number}/generate")
def generate_chapter(title_id: int, chapter_number: int) -> dict[str, Any]:
    assert repo is not None and llm is not None
    ch = repo.get_chapter(title_id, chapter_number)
    if not ch:
        raise HTTPException(status_code=404, detail="Chapter not found")

    cgate = _post_note_gate(ch.get("chapter_notes_status"))
    if cgate == "wait":
        notify(
            "Waiting for chapter notes",
            f"Title #{title_id} chapter {chapter_number}: generation blocked (chapter_notes_status=yes).",
        )
        raise HTTPException(status_code=400, detail="Waiting for chapter notes (chapter_notes_status=yes)")
    if cgate == "pause":
        notify(
            "Book workflow — paused",
            f"Title #{title_id} chapter {chapter_number}: paused until chapter_notes_status is set.",
        )
        raise HTTPException(status_code=400, detail="Paused: set chapter_notes_status to no_notes_needed or yes")

    row = repo.get_title_input(title_id)
    assert row is not None

    prev_texts = repo.get_summaries_for_previous(title_id, chapter_number)
    prev_combined = "\n\n".join(prev_texts) if prev_texts else ""

    research = ""
    if cfg.enable_research:
        research = fetch_research_context(f"{row.get('title')} {ch.get('chapter_title')}")

    try:
        chapter_text = llm.generate_chapter(
            row["title"],
            ch["chapter_title"],
            prev_combined,
            ch.get("chapter_notes"),
            research_context=research,
        )
        summary = llm.summarize_chapter(chapter_text)
    except RuntimeError as e:
        notify("Book workflow — error", f"Title #{title_id} chapter {chapter_number}: generation failed — {e}")
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        notify("Book workflow — error", f"Title #{title_id} chapter {chapter_number}: generation failed — {e}")
        raise HTTPException(status_code=503, detail="Chapter generation failed") from e

    repo.upsert_chapter_text(ch["id"], chapter_text)
    repo.insert_chapter_summary(ch["id"], chapter_number, title_id, summary)

    return {"chapter_text": chapter_text, "summary": summary}


def _can_compile(title_row: dict) -> bool:
    frs = (title_row.get("final_review_notes_status") or "").strip().lower()
    frn = (title_row.get("final_review_notes") or "").strip()
    return frs == "no_notes_needed" or bool(frn)


class ExportFormat(str, Enum):
    docx = "docx"
    txt = "txt"


@app.get("/titles/{title_id}")
def get_title(title_id: int) -> dict[str, Any]:
    assert repo is not None
    row = repo.get_title_input(title_id)
    if not row:
        raise HTTPException(status_code=404, detail="Title not found")
    return {"title": row}


@app.get("/titles/{title_id}/compile", response_model=None)
def compile_book(title_id: int, fmt: ExportFormat = Query(ExportFormat.docx)) -> Any:
    assert repo is not None
    t = repo.get_title_input(title_id)
    if not t:
        raise HTTPException(status_code=404, detail="Title not found")

    if not _can_compile(t):
        repo.update_title_input(title_id, {"book_output_status": "paused"})
        notify(
            "Book workflow — paused",
            f"Title #{title_id}: compile blocked — set final_review_notes_status=no_notes_needed or add final_review_notes.",
        )
        raise HTTPException(
            status_code=400,
            detail="Compile only allowed when final_review_notes_status=no_notes_needed OR final_review_notes is non-empty",
        )

    chapters = repo.list_chapters(title_id)
    if not chapters:
        repo.update_title_input(title_id, {"book_output_status": "paused"})
        notify(
            "Book workflow — paused",
            f"Title #{title_id}: compile blocked — no chapter rows. Run create_chapters after the outline is ready.",
        )
        raise HTTPException(
            status_code=400,
            detail="No chapters to compile: create chapters from the outline first",
        )

    for ch in chapters:
        if not ch.get("has_text"):
            repo.update_title_input(title_id, {"book_output_status": "paused"})
            notify("Book workflow — paused", f"Title #{title_id}: missing chapter body for chapter {ch.get('chapter_number')}.")
            raise HTTPException(status_code=400, detail="All chapters must be generated before compile")

    full_text_parts: list[str] = [t.get("title") or "", "", ""]
    doc = Document()
    doc.add_heading(t.get("title") or "Untitled", level=0)

    for ch in chapters:
        c = repo.get_chapter(title_id, ch["chapter_number"])
        assert c is not None
        text_body = c.get("chapter_text") or ""
        heading = f"Chapter {ch['chapter_number']}: {ch['chapter_title']}"
        full_text_parts.extend([heading, "", text_body, "", ""])
        doc.add_heading(heading, level=1)
        for p in re.split(r"\n{2,}", text_body.strip()):
            doc.add_paragraph(p)

    fmt_l = fmt.value
    if fmt_l == "txt":
        buf = "\n".join(full_text_parts)
        repo.update_title_input(title_id, {"book_output_status": "ready"})
        notify("Final draft compiled", f"Title #{title_id} ({t.get('title')}): .txt export ready.")
        return PlainTextResponse(buf, media_type="text/plain")

    buf = io.BytesIO()
    try:
        doc.save(buf)
    except Exception as e:
        repo.update_title_input(title_id, {"book_output_status": "paused"})
        notify("Book workflow — error", f"Title #{title_id}: failed to build .docx: {e}")
        raise HTTPException(status_code=500, detail="Failed to build document") from e
    buf.seek(0)
    repo.update_title_input(title_id, {"book_output_status": "ready"})
    notify("Final draft compiled", f"Title #{title_id} ({t.get('title')}): .docx export ready.")
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f'attachment; filename="book_{title_id}.docx"'},
    )


@app.get("/", response_model=None)
def index() -> FileResponse | HTMLResponse:
    """Legacy static UI (optional); primary UI is Next.js (`apps/web`)."""
    base = Path(__file__).resolve().parent.parent / "frontend" / "index.html"
    if base.exists():
        return FileResponse(base)
    return HTMLResponse("<p>API is running. Open the Next.js app (port 3000) for the editor UI.</p>")
