/** The FinRisk seal: a green roundel with a rising line through a level baseline. */
export function BrandMark() {
  return (
    <svg className="brand-mark" viewBox="0 0 32 32" aria-hidden="true" focusable="false">
      <circle cx="16" cy="16" r="15" fill="#2e5b45" />
      <circle cx="16" cy="16" r="12.5" fill="none" stroke="#fbf8ee" strokeOpacity="0.55" strokeWidth="0.8" />
      <path d="M8 20.5 13 15l3.5 3.5L24 10.5" fill="none" stroke="#fbf8ee" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M8.5 23.5h15" stroke="#fbf8ee" strokeOpacity="0.7" strokeWidth="1.2" strokeLinecap="round" />
    </svg>
  );
}
