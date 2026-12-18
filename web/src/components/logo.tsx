/** Proofline mark: a "P" monogram with a proof dot, in the app's accent color. */
export function LogoMark({ size = 28, className }: { size?: number; className?: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" aria-hidden="true" className={className}>
      <rect width="32" height="32" rx="8" fill="#2f5d50" />
      <path
        d="M11.5 24.5V8.5h5.75a5.25 5.25 0 0 1 0 10.5H11.5"
        fill="none"
        stroke="#fff"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="22.75" cy="24" r="2.1" fill="#9fd4bd" />
    </svg>
  );
}
