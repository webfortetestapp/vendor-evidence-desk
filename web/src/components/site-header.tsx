import Link from "next/link";
import { HeaderNav } from "./user-menu";

export function SiteHeader() {
  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <span className="grid h-7 w-7 place-items-center rounded-md bg-accent text-sm text-white">VE</span>
          Vendor Evidence Desk
        </Link>
        <HeaderNav />
      </div>
    </header>
  );
}
