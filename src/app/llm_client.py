from __future__ import annotations

import json
import re
from typing import Any, Optional

from openai import OpenAI

from .config import cfg
from .research import fetch_research_context


class LLMClient:
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or cfg.openai_api_key
        self.model = cfg.openai_model
        self._client = OpenAI(api_key=self.api_key) if self.api_key else None

    def _chat(self, system: str, user: str, max_tokens: int = 2000) -> str:
        if not self._client:
            raise RuntimeError("OPENAI_API_KEY is not set")
        resp = self._client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            max_tokens=max_tokens,
        )
        return (resp.choices[0].message.content or "").strip()

    def generate_outline(
        self,
        title: str,
        notes_before: str,
        notes_after: Optional[str] = None,
        research_context: str = "",
    ) -> str:
        system = "You are an expert nonfiction book editor. Produce structured, practical outlines."
        user = (
            f"Generate a detailed outline for the book titled: \"{title}\".\n\n"
            f"Editor notes (required context before outline): {notes_before}\n"
        )
        if notes_after:
            user += f"\nEditor notes (after prior outline, for revision): {notes_after}\n"
        if research_context:
            user += f"\n{research_context}\n"
        user += "\nReturn a numbered outline with chapter titles and 2-4 bullet points per chapter."
        return self._chat(system, user, max_tokens=1200)

    def generate_chapter(
        self,
        book_title: str,
        chapter_title: str,
        prev_summaries: str,
        chapter_notes: Optional[str] = None,
        research_context: str = "",
    ) -> str:
        system = "You are a skilled author writing a cohesive book chapter."
        user = (
            f"Using the following chapter summaries from earlier in the book, write one chapter.\n\n"
            f"Book title: {book_title}\n"
            f"Chapter title: {chapter_title}\n\n"
            f"Chapter summaries (chapters 1..N-1):\n{prev_summaries or '(none — this is an early chapter)'}\n"
        )
        if chapter_notes:
            user += f"\nEditor notes for this chapter: {chapter_notes}\n"
        if research_context:
            user += f"\n{research_context}\n"
        user += "\nWrite ~700–1200 words with clear sections where helpful."
        return self._chat(system, user, max_tokens=2000)

    def summarize_chapter(self, chapter_text: str) -> str:
        system = "Summarize chapter content for use as context for later chapters. Be concise and factual."
        user = f"Summarize this chapter in 1-2 short paragraphs:\n\n{chapter_text}"
        return self._chat(system, user, max_tokens=500)

    def extract_chapters_from_outline(self, outline: str, book_title: str) -> list[dict[str, Any]]:
        """Return [{'chapter_number': int, 'chapter_title': str}, ...] from outline text."""
        system = (
            "You extract an ordered chapter list from a book outline. "
            "Respond with JSON only: {\"chapters\":[{\"chapter_number\":1,\"chapter_title\":\"...\"}, ...]}."
        )
        user = f'Book title: "{book_title}"\n\nOutline:\n{outline}'
        raw = self._chat(system, user, max_tokens=800)
        m = re.search(r"\{[\s\S]*\}", raw)
        if not m:
            return []
        try:
            data = json.loads(m.group(0))
            chapters = data.get("chapters") or []
            out = []
            for c in chapters:
                out.append(
                    {
                        "chapter_number": int(c["chapter_number"]),
                        "chapter_title": str(c["chapter_title"]),
                    }
                )
            out.sort(key=lambda x: x["chapter_number"])
            return out
        except Exception:
            return []
