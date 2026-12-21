export function BrandMark({ size = 22 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      aria-hidden="true"
      className="shrink-0"
    >
      <rect x="4" y="4" width="3.5" height="16" rx="0.75" fill="#F0F3FA" />
      <rect x="16.5" y="4" width="3.5" height="16" rx="0.75" fill="#F0F3FA" />
      <rect x="7.5" y="10.25" width="9" height="3.5" fill="#2962FF" />
    </svg>
  );
}
