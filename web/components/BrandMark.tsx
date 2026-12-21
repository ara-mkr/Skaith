/** Two strands crossing: a claim and the attempt to disprove it. */
export function BrandMark({ className = "size-6" }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} aria-hidden fill="none" strokeWidth={2.4} strokeLinecap="round">
      <path d="M6 3c0 9 12 9 12 18" stroke="var(--strategy)" />
      <path d="M18 3c0 9-12 9-12 18" stroke="var(--seal)" />
      <path d="M8 6h8M8 18h8" stroke="var(--muted)" strokeWidth={1.6} />
    </svg>
  );
}
