"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { apiJson } from "@/lib/api";

export default function NewBookPage() {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [notesBefore, setNotesBefore] = useState("");
  const [notesAfter, setNotesAfter] = useState("");
  const [outlineStatus, setOutlineStatus] = useState("no_notes_needed");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await apiJson<{ id: number }>("/titles", {
        method: "POST",
        body: JSON.stringify({
          title,
          notes_on_outline_before: notesBefore,
          notes_on_outline_after: notesAfter || null,
          status_outline_notes: outlineStatus,
        }),
      });
      router.push(`/books/${res.id}`);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <main>
      <h1>New title</h1>
      <form className="card" onSubmit={submit}>
        {error && <p className="error">{error}</p>}
        <label>Title (mandatory)</label>
        <input value={title} onChange={(e) => setTitle(e.target.value)} required />

        <label>Notes before outline (mandatory for generation)</label>
        <textarea value={notesBefore} onChange={(e) => setNotesBefore(e.target.value)} required />

        <label>Notes after outline (optional, for regeneration)</label>
        <textarea value={notesAfter} onChange={(e) => setNotesAfter(e.target.value)} />

        <label>status_outline_notes</label>
        <select value={outlineStatus} onChange={(e) => setOutlineStatus(e.target.value)}>
          <option value="yes">yes — wait for notes after outline</option>
          <option value="no">no — pause until you change status</option>
          <option value="no_notes_needed">no_notes_needed — proceed</option>
        </select>

        <button className="primary" type="submit" disabled={busy}>
          {busy ? "Saving…" : "Create title"}
        </button>
      </form>
      <p>
        <Link href="/books">← Back</Link>
      </p>
    </main>
  );
}
