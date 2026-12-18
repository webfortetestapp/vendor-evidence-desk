"use client";

import { usePathname } from "next/navigation";
import { NavLink } from "./nav-link";
import { signOut, useSession } from "./session";

/** Navigation plus who is signed in; hidden on the sign-in page. */
export function HeaderNav() {
  const user = useSession();
  if (usePathname() === "/login") return null;

  return (
    <div className="flex items-center gap-3">
      <nav className="flex gap-1 text-sm">
        <NavLink href="/">Ask</NavLink>
        <NavLink href="/vendors">Vendors</NavLink>
      </nav>
      {user && (
        <div className="flex items-center gap-3 border-l border-line pl-3 text-sm">
          <div className="hidden text-right leading-tight sm:block">
            <div className="font-medium">{user.name}</div>
            <div className="text-xs text-muted">{user.team_name} team</div>
          </div>
          <button
            type="button"
            onClick={signOut}
            className="rounded-md border border-line px-2.5 py-1 text-xs text-muted hover:border-accent hover:text-accent"
          >
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
