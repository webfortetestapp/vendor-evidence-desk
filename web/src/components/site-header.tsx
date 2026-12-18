import Link from "next/link";
import { LogoMark } from "./logo";
import { HeaderNav } from "./user-menu";

export function SiteHeader() {
  return (
    <header className="border-b border-line bg-surface">
      <div className="mx-auto flex max-w-6xl items-center justify-between px-5 py-3">
        <Link href="/" className="flex items-center gap-2 font-semibold">
          <LogoMark />
          <span className="tracking-tight">Proofline</span>
        </Link>
        <HeaderNav />
      </div>
    </header>
  );
}
