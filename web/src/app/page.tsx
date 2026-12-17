import { AskDesk } from "@/components/ask-desk";

export default function AskPage() {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold">Ask about your vendors</h1>
        <p className="mt-1 text-muted">
          Every fact links to the exact sentence on a captured vendor page. Anything that can&apos;t be sourced is
          flagged.
        </p>
      </div>
      <AskDesk />
    </div>
  );
}
