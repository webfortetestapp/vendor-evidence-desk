/** Captures older than this many days are flagged as possibly stale. */
export const STALE_AFTER_DAYS = 90;

export function daysSince(isoDate?: string): number | null {
  if (!isoDate) return null;
  const then = Date.parse(`${isoDate}T00:00:00`);
  if (Number.isNaN(then)) return null;
  return Math.max(0, Math.floor((Date.now() - then) / 86_400_000));
}

export function ageLabel(days: number | null): string {
  if (days === null) return "capture date unknown";
  if (days === 0) return "captured today";
  if (days === 1) return "captured yesterday";
  return `captured ${days} days ago`;
}

export function docTypeLabel(docType?: string): string {
  if (!docType) return "Page";
  return docType.charAt(0).toUpperCase() + docType.slice(1);
}
