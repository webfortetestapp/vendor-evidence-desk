"use client";

import { createContext, useContext, useEffect, useState } from "react";
import { usePathname } from "next/navigation";
import type { SessionUser } from "@/lib/types";

const SessionContext = createContext<SessionUser | null>(null);

/** Loads the signed-in user once per page load (sign-in and sign-out do a full reload). */
export function SessionProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<SessionUser | null>(null);
  const onLogin = usePathname() === "/login";

  useEffect(() => {
    if (onLogin) return;
    let cancelled = false;
    fetch("/api/auth/me")
      .then((r) => (r.ok ? r.json() : null))
      .then((u) => !cancelled && setUser(u))
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [onLogin]);

  return <SessionContext value={user}>{children}</SessionContext>;
}

export const useSession = () => useContext(SessionContext);

export async function signOut() {
  await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
  // Full reload on purpose: the session (and the user shown in the header) must reset.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign("/login");
}
