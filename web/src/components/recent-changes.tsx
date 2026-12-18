import { redirect } from "next/navigation";
import { SignedOutError, getChanges } from "@/lib/backend";
import { docTypeLabel } from "@/lib/format";
import type { PageChange } from "@/lib/types";

/** Pages whose content changed when they were re-captured, newest first. */
export async function RecentChanges() {
  let changes: PageChange[];
  try {
    changes = await getChanges(10);
  } catch (e) {
    if (e instanceof SignedOutError) redirect("/login?next=/vendors");
    return null; // the vendor list already shows the backend error
  }

  return (
    <section aria-labelledby="changes-heading" className="space-y-3">
      <h2 id="changes-heading" className="text-lg font-semibold">
        Recent changes
      </h2>
      {changes.length === 0 ? (
        <p className="rounded-xl border border-line bg-surface p-4 text-sm text-muted">
          No changes detected yet. Use <strong>Re-check all pages</strong> to look for price or term changes.
        </p>
      ) : (
        <ol className="space-y-3">
          {changes.map((c) => (
            <li key={`${c.doc_id}-${c.ts}`} className="rounded-xl border border-line bg-surface p-4 text-sm">
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <span className="font-medium">{c.vendor}</span>
                <span className="text-muted">· {docTypeLabel(c.doc_type)}</span>
                <span className="rounded-full bg-background px-2 py-0.5 text-[11px] text-muted">
                  changed on capture {c.captured}
                </span>
              </div>
              <ul className="space-y-1">
                {c.removed.map((s) => (
                  <li key={`-${s}`} className="rounded bg-red-50 px-2 py-1 text-red-800 line-through decoration-red-300">
                    <span className="sr-only">Removed: </span>
                    {s}
                  </li>
                ))}
                {c.added.map((s) => (
                  <li key={`+${s}`} className="rounded bg-accent-soft px-2 py-1 text-accent">
                    <span className="sr-only">Added: </span>
                    {s}
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
