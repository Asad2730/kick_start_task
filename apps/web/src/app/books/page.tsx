"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiJson } from "@/lib/api";

type TitleRow = {
  id: number;
  title: string;
  book_output_status?: string | null;
  status_outline_notes?: string | null;
};

export default function BooksPage() {
  const [titles, setTitles] = useState<TitleRow[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiJson<{ titles: TitleRow[] }>("/titles")
      .then((r) => setTitles(r.titles))
      .catch((e) => setError(String(e.message || e)));
  }, []);

  return (
    <main>
      <h1>Books</h1>
      {error && <p className="error">{error}</p>}
      <div className="card">
        {titles.length === 0 ? <p>No titles yet.</p> : null}
        <ul style={{ listStyle: "none", padding: 0, margin: 0 }}>
          {titles.map((t) => (
            <li key={t.id} style={{ marginBottom: "0.65rem" }}>
              <Link href={`/books/${t.id}`}>
                #{t.id} — {t.title}
              </Link>
              <span style={{ color: "var(--muted)", marginLeft: "0.5rem", fontSize: "0.85rem" }}>
                [{t.book_output_status || "paused"}]
              </span>
            </li>
          ))}
        </ul>
      </div>
      <p>
        <Link href="/books/new">Create new title →</Link>
      </p>
    </main>
  );
}
