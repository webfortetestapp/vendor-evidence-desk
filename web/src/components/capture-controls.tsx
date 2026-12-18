"use client";

import { useEffect, useState, useTransition } from "react";
import { useRouter } from "next/navigation";
import { api } from "@/lib/client-api";
import { docTypeLabel } from "@/lib/format";
import type { CapturePolicy, CaptureResult, RecheckAllResult } from "@/lib/types";

type Notice = { tone: "ok" | "change" | "error"; title: string; lines?: string[] };

function describe(r: CaptureResult): Notice {
  const name = `${r.vendor} ${docTypeLabel(r.doc_type).toLowerCase()}`;
  if (r.first_capture) return { tone: "ok", title: `Captured ${name}: ${r.sentences} sentences added.` };
  if (!r.changed) return { tone: "ok", title: `No change on ${name}. Capture date refreshed.` };
  return {
    tone: "change",
    title: `${name} changed since the last capture.`,
    lines: [...r.removed.map((s) => `− ${s}`), ...r.added.map((s) => `+ ${s}`)],
  };
}

function NoticeView({ notice, onClose }: { notice: Notice; onClose: () => void }) {
  const tone = {
    ok: "border-accent/30 bg-accent-soft text-accent",
    change: "border-warn/30 bg-warn-soft text-warn",
    error: "border-red-200 bg-red-50 text-red-800",
  }[notice.tone];
  return (
    <div role="status" className={`rounded-xl border p-3 text-sm ${tone}`}>
      <div className="flex items-start justify-between gap-3">
        <strong>{notice.title}</strong>
        <button type="button" onClick={onClose} className="text-xs opacity-70 hover:opacity-100">
          Dismiss
        </button>
      </div>
      {notice.lines && (
        <ul className="mt-2 space-y-1">
          {notice.lines.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** Add a vendor page by URL and re-check every registered page. */
export function CaptureControls() {
  const router = useRouter();
  const [policy, setPolicy] = useState<CapturePolicy | null>(null);
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState("");
  const [vendor, setVendor] = useState("");
  const [docType, setDocType] = useState("pricing");
  const [busy, setBusy] = useState<"add" | "all" | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [, startTransition] = useTransition();

  useEffect(() => {
    api<CapturePolicy>("/api/capture/policy").then(setPolicy).catch(() => {});
  }, []);

  async function run(kind: "add" | "all", fn: () => Promise<Notice>) {
    setBusy(kind);
    setNotice(null);
    try {
      setNotice(await fn());
      startTransition(() => router.refresh());
    } catch (e) {
      setNotice({ tone: "error", title: e instanceof Error ? e.message : "Something went wrong." });
    } finally {
      setBusy(null);
    }
  }

  const add = () =>
    run("add", async () => {
      const r = await api<CaptureResult>("/api/capture", { body: { url, vendor, doc_type: docType } });
      setUrl("");
      setVendor("");
      setOpen(false);
      return describe(r);
    });

  const recheckAll = () =>
    run("all", async () => {
      const r = await api<RecheckAllResult>("/api/capture/recheck-all", { body: {} });
      const lines = [
        ...r.changed.flatMap((c) => [`${c.vendor} ${c.doc_type}:`, ...describe(c).lines!]),
        ...r.failed.map((f) => `Failed: ${f.vendor} ${f.doc_type}: ${f.error}`),
      ];
      return {
        tone: r.failed.length ? "error" : r.changed.length ? "change" : "ok",
        title: `Re-checked ${r.checked} pages: ${r.changed.length} changed${r.failed.length ? `, ${r.failed.length} failed` : ""}.`,
        lines: lines.length ? lines : undefined,
      };
    });

  return (
    <section aria-label="Capture pages" className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="rounded-lg bg-accent px-3 py-2 text-sm font-medium text-white"
        >
          {open ? "Close" : "Add a vendor page"}
        </button>
        <button
          type="button"
          onClick={recheckAll}
          disabled={busy !== null}
          className="rounded-lg border border-line bg-surface px-3 py-2 text-sm hover:border-accent hover:text-accent disabled:opacity-50"
        >
          {busy === "all" ? "Re-checking…" : "Re-check all pages"}
        </button>
      </div>

      {open && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            add();
          }}
          className="space-y-3 rounded-xl border border-line bg-surface p-4"
        >
          <div className="grid gap-3 sm:grid-cols-[2fr_1fr_1fr]">
            <label className="text-sm">
              Page URL
              <input
                required
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder={policy?.examples[0] ?? "https://vendor.com/pricing"}
                className="mt-1 w-full rounded-lg border border-line bg-background px-3 py-2 outline-none focus:border-accent"
              />
            </label>
            <label className="text-sm">
              Vendor
              <input
                required
                value={vendor}
                onChange={(e) => setVendor(e.target.value)}
                placeholder="Quillstack"
                className="mt-1 w-full rounded-lg border border-line bg-background px-3 py-2 outline-none focus:border-accent"
              />
            </label>
            <label className="text-sm">
              Page type
              <select
                value={docType}
                onChange={(e) => setDocType(e.target.value)}
                className="mt-1 w-full rounded-lg border border-line bg-background px-3 py-2 outline-none focus:border-accent"
              >
                {(policy?.doc_types ?? ["pricing", "terms", "security"]).map((t) => (
                  <option key={t} value={t}>
                    {docTypeLabel(t)}
                  </option>
                ))}
              </select>
            </label>
          </div>
          {policy?.mode === "only" && (
            <p className="text-xs text-muted">
              This public demo only captures its own mock vendor sites, for example{" "}
              {policy.examples.map((ex, i) => (
                <span key={ex}>
                  {i > 0 && " or "}
                  <button type="button" className="font-mono text-accent hover:underline" onClick={() => setUrl(ex)}>
                    {ex}
                  </button>
                </span>
              ))}
              . Run the app yourself to capture any public page.
            </p>
          )}
          <button
            type="submit"
            disabled={busy !== null}
            className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white disabled:opacity-40"
          >
            {busy === "add" ? "Capturing…" : "Capture page"}
          </button>
        </form>
      )}

      {notice && <NoticeView notice={notice} onClose={() => setNotice(null)} />}
      {policy?.ephemeral && (
        <p className="text-xs text-muted">
          Demo deployment: pages you add or re-check here are kept only while the server instance is running.
        </p>
      )}
    </section>
  );
}

/** Re-check one page and show whether it changed. */
export function RecheckButton({ docId }: { docId: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<Notice | null>(null);

  async function recheck() {
    setBusy(true);
    setNotice(null);
    try {
      setNotice(describe(await api<CaptureResult>("/api/capture/recheck", { body: { doc_id: docId } })));
      router.refresh();
    } catch (e) {
      setNotice({ tone: "error", title: e instanceof Error ? e.message : "Re-check failed." });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-2">
      <button
        type="button"
        onClick={recheck}
        disabled={busy}
        className="rounded-md border border-line px-2.5 py-1 text-xs text-muted hover:border-accent hover:text-accent disabled:opacity-50"
      >
        {busy ? "Checking…" : "Re-check now"}
      </button>
      {notice && <NoticeView notice={notice} onClose={() => setNotice(null)} />}
    </div>
  );
}
