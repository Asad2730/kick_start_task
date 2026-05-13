from dataclasses import dataclass
from typing import Optional, List


@dataclass
class TitleInput:
    id: Optional[int]
    title: str
    notes_on_outline_before: Optional[str]
    notes_on_outline_after: Optional[str]
    status_outline_notes: Optional[str]


@dataclass
class Outline:
    id: Optional[int]
    title_input_id: int
    outline_text: str
    generated_at: Optional[str]


@dataclass
class ChapterSummary:
    id: Optional[int]
    chapter_number: int
    title_input_id: int
    summary_text: str
