"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/client-api";
import type { DemoAccount, SessionUser } from "@/lib/types";

/** Where to go after signing in: only same-site paths, never another origin. */
function nextPath() {
  const next = new URLSearchParams(window.location.search).get("next") ?? "/";
  return next.startsWith("/") && !next.startsWith("//") ? next : "/";
}

export function LoginForm() {
  const [accounts, setAccounts] = useState<DemoAccount[]>([]);
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<DemoAccount[]>("/api/auth/demo-accounts").then(setAccounts).catch(() => {});
  }, []);

  async function signIn(e: string, p: string) {
    setBusy(true);
    setError(null);
    try {
      await api<SessionUser>("/api/auth/login", { body: { email: e, password: p } });
      window.location.assign(nextPath());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not sign in.");
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <section aria-labelledby="demo-heading" className="space-y-3">
        <h2 id="demo-heading" className="text-sm font-medium text-muted">
          Demo accounts
        </h2>
        <div className="grid gap-3 sm:grid-cols-2">
          {accounts.map((a) => (
            <button
              key={a.email}
              type="button"
              disabled={busy}
              onClick={() => signIn(a.email, a.password)}
              className="rounded-xl border border-line bg-surface p-4 text-left transition-colors hover:border-accent disabled:opacity-50"
            >
              <div className="font-medium">{a.name}</div>
              <div className="text-sm text-muted">
                {a.team_name} team · {a.team_focus}
              </div>
              <div className="mt-2 font-mono text-[11px] text-muted">
                {a.email} / {a.password}
              </div>
            </button>
          ))}
          {accounts.length === 0 && (
            <div className="h-24 animate-pulse rounded-xl border border-line bg-surface sm:col-span-2" />
          )}
        </div>
      </section>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          signIn(email, password);
        }}
        className="space-y-3 rounded-xl border border-line bg-surface p-4"
      >
        <h2 className="text-sm font-medium text-muted">Or sign in with email</h2>
        <label className="block text-sm">
          Email
          <input
            type="email"
            required
            autoComplete="username"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-background px-3 py-2 outline-none focus:border-accent"
          />
        </label>
        <label className="block text-sm">
          Password
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-lg border border-line bg-background px-3 py-2 outline-none focus:border-accent"
          />
        </label>
        {error && (
          <p role="alert" className="text-sm text-red-700">
            {error}
          </p>
        )}
        <button
          type="submit"
          disabled={busy}
          className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
        >
          {busy ? "Signing in…" : "Sign in"}
        </button>
      </form>

      <p className="text-xs text-muted">
        Demo sign-in: these accounts are public so anyone with the link can try the app. It shows how team
        workspaces work; it is not real security.
      </p>
    </div>
  );
}
