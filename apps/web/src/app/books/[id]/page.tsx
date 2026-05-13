"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { apiJson, apiUrl } from "@/lib/api";

type Title = Record<string, unknown> & {
  id: number;
  title: string;
  notes_on_outline_before?: string | null;
  notes_on_outline_after?: string | null;
  status_outline_notes?: string | null;
  final_review_notes_status?: string | null;
  final_review_notes?: string | null;
  book_output_status?: string | null;
};

type ChapterRow = {
  id: number;
  chapter_number: number;
  chapter_title: string;
  chapter_notes_status?: string | null;
  chapter_notes?: string | null;
  has_text?: boolean;
};

export default function BookDetailPage() {
  const params = useParams();
  const id = Number(params.id);
  const [title, setTitle] = useState<Title | null>(null);
  const [outline, setOutline] = useState<string | null>(null);
  const [chapters, setChapters] = useState<ChapterRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError(null);
    try {
      const res = await apiJson<{ title: Title }>(`/titles/${id}`);
      setTitle(res.title);
      try {
        const o = await apiJson<{ outline: { outline_text?: string } }>(`/titles/${id}/outline`);
        setOutline(o.outline?.outline_text || null);
      } catch {
        setOutline(null);
      }
      const ch = await apiJson<{ chapters: ChapterRow[] }>(`/titles/${id}/chapters`);
      setChapters(ch.chapters);
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    }
  }, [id]);

  useEffect(() => {
    if (!Number.isFinite(id)) return;
    load();
  }, [id, load]);

  async function run(path: string, method = "POST") {
    setBusy(true);
    setError(null);
    try {
      await apiJson(path, { method });
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function patchTitle(body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      await apiJson(`/titles/${id}`, { method: "PATCH", body: JSON.stringify(body) });
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  async function patchChapter(chapterNumber: number, body: Record<string, unknown>) {
    setBusy(true);
    setError(null);
    try {
      await apiJson(`/titles/${id}/chapters/${chapterNumber}/notes`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      await load();
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  if (!Number.isFinite(id)) {
    return (
      <main>
        <p>Invalid id</p>
      </main>
    );
  }

  return (
    <main>
      <p>
        <Link href="/books">← Books</Link>
      </p>
      <h1>{title?.title || `Book #${id}`}</h1>
      {error && <p className="error">{error}</p>}

      <section className="card">
        <h2>Outline stage</h2>
        <div className="row">
          <button className="primary" disabled={busy} onClick={() => run(`/titles/${id}/generate_outline`)}>
            Generate outline
          </button>
          <button disabled={busy} onClick={() => run(`/titles/${id}/regenerate_outline`)}>
            Regenerate outline
          </button>
        </div>
        <label>status_outline_notes</label>
        <select
          value={title?.status_outline_notes || ""}
          onChange={(e) => patchTitle({ status_outline_notes: e.target.value })}
        >
          <option value="">(empty — pause)</option>
          <option value="yes">yes</option>
          <option value="no">no</option>
          <option value="no_notes_needed">no_notes_needed</option>
        </select>
        {outline ? <pre className="outline">{outline}</pre> : <p style={{ color: "var(--muted)" }}>No outline yet.</p>}
      </section>

      <section className="card">
        <h2>Chapters</h2>
        <div className="row">
          <button className="primary" disabled={busy} onClick={() => run(`/titles/${id}/create_chapters`)}>
            Create chapters from outline
          </button>
        </div>
        <ul style={{ listStyle: "none", padding: 0 }}>
          {chapters.map((ch) => (
            <li key={ch.id} style={{ borderTop: "1px solid var(--border)", padding: "0.75rem 0" }}>
              <strong>
                #{ch.chapter_number} {ch.chapter_title}
              </strong>{" "}
              <span style={{ color: "var(--muted)", fontSize: "0.85rem" }}>
                notes: {ch.chapter_notes_status || "(empty — pause)"} {ch.has_text ? "· drafted" : ""}
              </span>
              <div className="row" style={{ marginTop: "0.5rem" }}>
                <select
                  value={ch.chapter_notes_status || ""}
                  onChange={(e) =>
                    patchChapter(ch.chapter_number, {
                      chapter_notes_status: e.target.value,
                      chapter_notes: ch.chapter_notes,
                    })
                  }
                >
                  <option value="">(empty — pause)</option>
                  <option value="yes">yes</option>
                  <option value="no">no</option>
                  <option value="no_notes_needed">no_notes_needed</option>
                </select>
                <button
                  disabled={busy}
                  onClick={() => run(`/titles/${id}/chapters/${ch.chapter_number}/generate`)}
                >
                  Generate chapter
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>

      <section className="card">
        <h2>Final compile</h2>
        <label>final_review_notes_status</label>
        <select
          value={title?.final_review_notes_status || ""}
          onChange={(e) => patchTitle({ final_review_notes_status: e.target.value })}
        >
          <option value="">(empty)</option>
          <option value="yes">yes</option>
          <option value="no">no</option>
          <option value="no_notes_needed">no_notes_needed</option>
        </select>
        <label>final_review_notes (non-empty also allows compile)</label>
        <textarea
          defaultValue={(title?.final_review_notes as string) || ""}
          onBlur={(e) => {
            const v = e.target.value;
            if (v !== (title?.final_review_notes || "")) patchTitle({ final_review_notes: v });
          }}
        />
        <div className="row">
          <button
            className="primary"
            disabled={busy}
            onClick={() => {
              window.open(apiUrl(`/titles/${id}/compile?fmt=docx`), "_blank");
            }}
          >
            Download .docx
          </button>
          <button
            disabled={busy}
            onClick={() => {
              window.open(apiUrl(`/titles/${id}/compile?fmt=txt`), "_blank");
            }}
          >
            Download .txt
          </button>
        </div>
        <p style={{ color: "var(--muted)", fontSize: "0.9rem" }}>
          Compile runs only when final_review_notes_status is <code>no_notes_needed</code> or final_review_notes is
          filled, and every chapter has body text. book_output_status: {title?.book_output_status || "paused"}
        </p>
      </section>
    </main>
  );
}
