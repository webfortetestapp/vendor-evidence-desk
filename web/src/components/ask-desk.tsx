"use client";

import { useRef, useState } from "react";
import type { AskResult, Citation, Segment } from "@/lib/types";
import { STALE_AFTER_DAYS, ageLabel, daysSince, docTypeLabel } from "@/lib/format";
import { api } from "@/lib/client-api";
import { useSession } from "./session";

// Example questions per team; the last one in each is deliberately not covered by the pages.
const EXAMPLES: Record<string, string[]> = {
  ops: [
    "Which vendors offer Australian data residency and what does it cost?",
    "Compare uptime SLAs and service credits across vendors.",
    "How much cancellation notice does each vendor require before renewal?",
    "Can any vendor raise prices at renewal?",
    "Which vendor is HIPAA compliant?",
  ],
  marketing: [
    "What does each vendor cost for 10,000 contacts?",
    "Which vendor has a SOC 2 report, and where is data hosted?",
    "How much notice do we need to give to cancel?",
    "Is Corvid Campaigns ISO 27001 certified?",
    "Which vendor offers a HIPAA business associate agreement?",
  ],
};

type Status = "idle" | "loading" | "done" | "error";

export function AskDesk() {
  const user = useSession();
  const examples = user ? (EXAMPLES[user.team] ?? []) : [];
  const [question, setQuestion] = useState("");
  const [status, setStatus] = useState<Status>("idle");
  const [result, setResult] = useState<AskResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [activeId, setActiveId] = useState<number | null>(null);
  const [copied, setCopied] = useState(false);
  const sourceRefs = useRef(new Map<number, HTMLLIElement>());

  async function ask(q: string) {
    const trimmed = q.trim();
    if (trimmed.length < 3 || status === "loading") return;
    setQuestion(trimmed);
    setStatus("loading");
    setError(null);
    setResult(null);
    setActiveId(null);
    try {
      setResult(await api<AskResult>("/api/ask", { body: { question: trimmed } }));
      setStatus("done");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
      setStatus("error");
    }
  }

  function focusSource(id: number) {
    setActiveId(id);
    sourceRefs.current.get(id)?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function copyWithSources() {
    if (!result) return;
    const lines = [result.answer, "", "Sources"];
    for (const c of result.citations) {
      lines.push(`[${c.id}] ${c.doc}: "${c.quote}"${c.source_url ? ` (${c.source_url})` : ""}`);
    }
    if (result.warnings?.length) {
      lines.push("", "WARNINGS:", ...result.warnings.map((w) => `- ${w}`));
    }
    if (result.unverified.length) {
      lines.push("", "UNVERIFIED (no source found):", ...result.unverified.map((u) => `- ${u}`));
    }
    await navigator.clipboard.writeText(lines.join("\n"));
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  }

  return (
    <div className="space-y-6">
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
        className="rounded-xl border border-line bg-surface p-4 shadow-sm"
      >
        <label htmlFor="question" className="sr-only">
          Question
        </label>
        <textarea
          id="question"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              ask(question);
            }
          }}
          rows={2}
          placeholder="e.g. Which vendors include API access, and are there daily caps?"
          className="w-full resize-none bg-transparent text-base outline-none placeholder:text-muted/70"
        />
        <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap gap-2">
            {examples.map((ex) => (
              <button
                key={ex}
                type="button"
                onClick={() => ask(ex)}
                disabled={status === "loading"}
                className="rounded-full border border-line px-3 py-1 text-xs text-muted transition-colors hover:border-accent hover:text-accent disabled:opacity-50"
              >
                {ex}
              </button>
            ))}
          </div>
          <button
            type="submit"
            disabled={status === "loading" || question.trim().length < 3}
            className="rounded-lg bg-accent px-4 py-2 text-sm font-medium text-white transition-opacity disabled:opacity-40"
          >
            {status === "loading" ? "Checking sources…" : "Ask"}
          </button>
        </div>
      </form>

      {status === "loading" && <LoadingState />}

      {status === "error" && error && (
        <div role="alert" className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-800">
          {error}
        </div>
      )}

      {status === "done" && result && (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <section aria-label="Answer" className="space-y-4">
            {result.demo && !result.no_evidence && (
              <div className="rounded-xl border border-accent/30 bg-accent-soft p-3 text-sm text-muted">
                <strong className="text-foreground">Demo mode.</strong> No AI model is connected, so this
                answer is the most relevant sentences from the captured pages, quoted with sources.
                With an API key, Claude writes a short answer from the same sources.
              </div>
            )}
            {result.warnings?.map((w) => (
              <div key={w} className="rounded-xl border border-warn/30 bg-warn-soft p-3 text-sm text-warn">
                <strong>Possibly out of date.</strong> {w}
              </div>
            ))}
            {result.unverified.length > 0 && (
              <div className="rounded-xl border border-warn/30 bg-warn-soft p-3 text-sm text-warn">
                <strong>
                  {result.unverified.length} claim{result.unverified.length > 1 ? "s" : ""} could not be sourced.
                </strong>{" "}
                Highlighted below. Check before sending.
              </div>
            )}
            <div className="rounded-xl border border-line bg-surface p-5 leading-7">
              {result.no_evidence ? (
                <p className="text-muted">{result.answer}</p>
              ) : (
                <p className="whitespace-pre-wrap">
                  {result.segments.map((s, i) => (
                    <SegmentView key={i} segment={s} activeId={activeId} onCite={focusSource} />
                  ))}
                </p>
              )}
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
              <span>
                {result.citations.length} citation{result.citations.length === 1 ? "" : "s"} ·{" "}
                {result.retrieved.length} sentences searched
                {result.usage && ` · ${result.usage.latency_s}s · ${result.usage.model}`}
              </span>
              {!result.no_evidence && (
                <button
                  type="button"
                  onClick={copyWithSources}
                  className="rounded-md border border-line px-2.5 py-1 hover:border-accent hover:text-accent"
                >
                  {copied ? "Copied" : "Copy answer with sources"}
                </button>
              )}
            </div>
          </section>

          <aside aria-label="Sources">
            <h2 className="mb-3 text-sm font-semibold uppercase tracking-wide text-muted">Sources</h2>
            {result.citations.length === 0 ? (
              <p className="text-sm text-muted">No sources cited.</p>
            ) : (
              <ol className="space-y-3">
                {result.citations.map((c) => (
                  <SourceCard
                    key={c.id}
                    citation={c}
                    active={activeId === c.id}
                    onSelect={() => setActiveId(c.id)}
                    ref={(el) => {
                      if (el) sourceRefs.current.set(c.id, el);
                      else sourceRefs.current.delete(c.id);
                    }}
                  />
                ))}
              </ol>
            )}
          </aside>
        </div>
      )}
    </div>
  );
}

function SegmentView({
  segment,
  activeId,
  onCite,
}: {
  segment: Segment;
  activeId: number | null;
  onCite: (id: number) => void;
}) {
  const cited = segment.citations.length > 0;
  const highlighted = cited && activeId !== null && segment.citations.includes(activeId);
  return (
    <>
      <span
        className={
          segment.unverified
            ? "rounded bg-warn-soft text-warn underline decoration-warn/50 decoration-dotted underline-offset-4"
            : highlighted
              ? "rounded bg-accent-soft"
              : undefined
        }
        title={segment.unverified ? "No source found for this claim" : undefined}
      >
        <InlineText text={segment.text} />
      </span>
      {segment.citations.map((id) => (
        <button
          key={id}
          type="button"
          onClick={() => onCite(id)}
          aria-label={`Show source ${id}`}
          className={`mx-0.5 inline-grid h-5 min-w-5 place-items-center rounded px-1 align-super text-[10px] font-semibold leading-none transition-colors ${
            activeId === id ? "bg-accent text-white" : "bg-accent-soft text-accent hover:bg-accent hover:text-white"
          }`}
        >
          {id}
        </button>
      ))}
    </>
  );
}

/** Minimal formatting: renders **bold** spans; everything else is plain text. */
function InlineText({ text }: { text: string }) {
  const parts = text.split(/(\*\*[^*]+\*\*)/g);
  return (
    <>
      {parts.map((p, i) =>
        p.startsWith("**") && p.endsWith("**") && p.length > 4 ? <strong key={i}>{p.slice(2, -2)}</strong> : p,
      )}
    </>
  );
}

function SourceCard({
  citation: c,
  active,
  onSelect,
  ref,
}: {
  citation: Citation;
  active: boolean;
  onSelect: () => void;
  ref: React.Ref<HTMLLIElement>;
}) {
  const days = c.days_old ?? daysSince(c.captured);
  const stale = c.stale ?? (days !== null && days > STALE_AFTER_DAYS);
  return (
    <li
      ref={ref}
      onClick={onSelect}
      className={`cursor-pointer rounded-xl border bg-surface p-4 text-sm transition-colors ${
        active ? "border-accent ring-2 ring-accent/20" : "border-line hover:border-accent/50"
      }`}
    >
      <div className="flex items-start gap-3">
        <span className="grid h-6 min-w-6 place-items-center rounded bg-accent-soft text-xs font-semibold text-accent">
          {c.id}
        </span>
        <div className="min-w-0 flex-1 space-y-2">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
            <span className="font-medium">{c.vendor ?? c.doc}</span>
            <span className="text-muted">· {docTypeLabel(c.doc_type)}</span>
            <span
              className={`rounded-full px-2 py-0.5 text-[11px] ${
                stale ? "bg-warn-soft text-warn" : "bg-background text-muted"
              }`}
              title={c.captured ? `Captured ${c.captured}` : undefined}
            >
              {stale ? "Possibly stale: " : ""}
              {ageLabel(days)}
            </span>
          </div>
          <blockquote className="border-l-2 border-accent/40 pl-3 text-foreground/90">“{c.quote}”</blockquote>
          {c.source_url && (
            <a
              href={c.source_url}
              target="_blank"
              rel="noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="inline-block text-xs text-accent hover:underline"
            >
              Open vendor page ↗
            </a>
          )}
        </div>
      </div>
    </li>
  );
}

function LoadingState() {
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]" aria-busy="true">
      <div className="space-y-3 rounded-xl border border-line bg-surface p-5">
        <p className="text-sm text-muted">Searching captured pages and asking Claude to cite every claim…</p>
        {[90, 75, 82].map((w) => (
          <div key={w} className="h-3 animate-pulse rounded bg-line" style={{ width: `${w}%` }} />
        ))}
      </div>
      <div className="space-y-3">
        {[0, 1].map((i) => (
          <div key={i} className="h-24 animate-pulse rounded-xl border border-line bg-surface" />
        ))}
      </div>
    </div>
  );
}
