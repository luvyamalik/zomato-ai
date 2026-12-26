import type { ReactNode } from "react";

export function InfoPage({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <main className="info-page">
      <article className="info-card">
        <h1>{title}</h1>
        {children}
      </article>
    </main>
  );
}
