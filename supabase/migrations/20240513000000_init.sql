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
    title_input_id INTEGER NOT NULL REFERENCES title_inputs(id) ON DELETE CASCADE,
    outline_text TEXT,
    generated_at TIMESTAMPTZ,
    UNIQUE (title_input_id)
);

CREATE TABLE IF NOT EXISTS outline_notes (
    id SERIAL PRIMARY KEY,
    title_input_id INTEGER NOT NULL REFERENCES title_inputs(id) ON DELETE CASCADE,
    notes TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS chapters (
    id SERIAL PRIMARY KEY,
    title_input_id INTEGER NOT NULL REFERENCES title_inputs(id) ON DELETE CASCADE,
    chapter_number INTEGER NOT NULL,
    chapter_title TEXT NOT NULL,
    chapter_text TEXT,
    chapter_notes_status TEXT,
    chapter_notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE (title_input_id, chapter_number)
);

CREATE TABLE IF NOT EXISTS chapter_summaries (
    id SERIAL PRIMARY KEY,
    chapter_id INTEGER NOT NULL REFERENCES chapters(id) ON DELETE CASCADE,
    chapter_number INTEGER NOT NULL,
    title_input_id INTEGER NOT NULL REFERENCES title_inputs(id) ON DELETE CASCADE,
    summary_text TEXT NOT NULL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_chapters_title ON chapters(title_input_id);
CREATE INDEX IF NOT EXISTS idx_summaries_title ON chapter_summaries(title_input_id);
