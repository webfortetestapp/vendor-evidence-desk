import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { Suspense } from "react";
import { CaptureControls, RecheckButton } from "@/components/capture-controls";
import { RecentChanges } from "@/components/recent-changes";
import { SignedOutError, getVendors } from "@/lib/backend";
import { STALE_AFTER_DAYS, ageLabel, docTypeLabel } from "@/lib/format";
import type { Vendor } from "@/lib/types";

export const metadata: Metadata = { title: "Vendors · Vendor Evidence Desk" };

export default function VendorsPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Captured vendor pages</h1>
        <p className="mt-1 text-muted">
          This is everything the desk can answer from. If a page is missing or stale, answers about it will be too.
        </p>
      </div>
      <CaptureControls />
      <Suspense fallback={<div className="h-20 animate-pulse rounded-xl border border-line bg-surface" />}>
        <RecentChanges />
      </Suspense>
      <Suspense fallback={<VendorsSkeleton />}>
        <VendorList />
      </Suspense>
    </div>
  );
}

async function VendorList() {
  let vendors: Vendor[];
  try {
    vendors = await getVendors();
  } catch (e) {
    if (e instanceof SignedOutError) redirect("/login?next=/vendors");
    return (
      <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
        Could not load vendors. Is the backend running on BACKEND_URL?
      </div>
    );
  }

  const pageCount = vendors.reduce((n, v) => n + v.pages.length, 0);
  const staleCount = vendors.reduce(
    (n, v) => n + v.pages.filter((p) => p.days_old !== null && p.days_old > STALE_AFTER_DAYS).length,
    0,
  );

  return (
    <div className="space-y-6">
      <dl className="grid grid-cols-3 gap-3 sm:max-w-md">
        <Stat label="Vendors" value={vendors.length} />
        <Stat label="Pages" value={pageCount} />
        <Stat label="Stale" value={staleCount} warn={staleCount > 0} />
      </dl>

      {vendors.map((v) => (
        <section key={v.vendor} className="rounded-xl border border-line bg-surface">
          <h2 className="border-b border-line px-5 py-3 text-lg font-semibold">{v.vendor}</h2>
          <div className="grid divide-y divide-line md:grid-cols-2 md:divide-x md:divide-y-0">
            {v.pages.map((p) => {
              const stale = p.days_old !== null && p.days_old > STALE_AFTER_DAYS;
              return (
                <article key={p.doc_id} className="space-y-3 p-5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-accent-soft px-2 py-0.5 text-xs font-medium text-accent">
                      {docTypeLabel(p.doc_type)}
                    </span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] ${
                        stale ? "bg-warn-soft text-warn" : "bg-background text-muted"
                      }`}
                      title={`Captured ${p.captured}`}
                    >
                      {stale ? "Stale: " : ""}
                      {ageLabel(p.days_old)} · {p.captured}
                    </span>
                  </div>
                  <ul className="list-disc space-y-1.5 pl-5 text-sm leading-6">
                    {p.sentences.map((s, i) => (
                      <li key={i}>{s}</li>
                    ))}
                  </ul>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    {p.source_url && (
                      <a
                        href={p.source_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-block text-xs text-accent hover:underline"
                      >
                        {p.source_url} ↗
                      </a>
                    )}
                    <RecheckButton docId={p.doc_id} />
                  </div>
                </article>
              );
            })}
          </div>
        </section>
      ))}
    </div>
  );
}

function Stat({ label, value, warn = false }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className={`rounded-xl border p-3 ${warn ? "border-warn/30 bg-warn-soft" : "border-line bg-surface"}`}>
      <dt className="text-xs text-muted">{label}</dt>
      <dd className={`text-2xl font-semibold tabular-nums ${warn ? "text-warn" : ""}`}>{value}</dd>
    </div>
  );
}

function VendorsSkeleton() {
  return (
    <div className="space-y-4" aria-busy="true">
      {[0, 1, 2].map((i) => (
        <div key={i} className="h-48 animate-pulse rounded-xl border border-line bg-surface" />
      ))}
    </div>
  );
}
