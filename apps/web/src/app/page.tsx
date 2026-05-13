import Link from "next/link";

export default function HomePage() {
  return (
    <main>
      <h1>BookGen</h1>
      <p className="card">
        Editor UI for the automated book pipeline: outline gating, per-chapter context chaining, and final compile.
      </p>
      <Link className="card" href="/books" style={{ display: "inline-block" }}>
        Open books dashboard →
      </Link>
    </main>
  );
}
