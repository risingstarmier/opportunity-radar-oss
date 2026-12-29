export function BrandMark({ size = 24 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      fill="none"
      aria-hidden="true"
      className="brand-mark-svg"
    >
      <rect width="64" height="64" rx="16" fill="var(--accent)" />
      <circle
        cx="32"
        cy="32"
        r="20"
        stroke="#FAF8F4"
        strokeOpacity="0.32"
        strokeWidth="1.8"
        strokeDasharray="3 4"
      />
      <path
        d="M32 13L35.6 26.4L49 30L35.6 33.6L32 47L28.4 33.6L15 30L28.4 26.4L32 13Z"
        fill="#FAF8F4"
      />
      <circle cx="47" cy="18" r="4.4" fill="#F59E0B" />
      <circle cx="19" cy="46" r="2.6" fill="#99F6E4" />
    </svg>
  );
}
