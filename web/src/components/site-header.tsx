import Link from "next/link";
import { NavLink } from "./nav-link";

export function SiteHeader() {
  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-accent text-sm text-white">VE</span>
          Vendor Evidence Desk
        </Link>
        <nav className="flex gap-1 text-sm">
          <NavLink href="/">Ask</NavLink>
          <NavLink href="/vendors">Vendors</NavLink>
        </nav>
      </div>
    </header>
  );
}
