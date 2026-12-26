"use client";

import Link from "next/link";
import type { ReactNode } from "react";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="app-shell">
      <header className="site-header">
        <Link href="/" className="brand">
          Zomato AI
        </Link>
        <span className="beta-badge">
          <SparkIcon />
          Beta
        </span>
      </header>
      <div className="site-main">{children}</div>
      <footer className="site-footer">
        <p>© 2025 Zomato AI. All rights reserved.</p>
        <nav className="footer-links" aria-label="Footer">
          <Link href="/about">About</Link>
          <Link href="/privacy">Privacy</Link>
          <Link href="/terms">Terms</Link>
          <Link href="/help">Help</Link>
        </nav>
      </footer>
    </div>
  );
}

function SparkIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true">
      <path
        d="M6 0.6 6.9 4.1 10.4 5 6.9 5.9 6 9.4 5.1 5.9 1.6 5 5.1 4.1 6 0.6Z"
        fill="currentColor"
      />
    </svg>
  );
}
