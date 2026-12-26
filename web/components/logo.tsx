export function Logo() {
  return (
    <span className="flex items-center gap-2 font-display text-xl font-bold tracking-tight">
      <svg viewBox="0 0 24 24" className="size-6" aria-hidden>
        <path d="M12 22V9" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
        <path d="M12 12C12 6 8 3 2.5 3 2.5 9 6 12 12 12Z" fill="var(--color-lime)" />
        <path d="M12 16c0-5 3.5-7.5 9.5-7.5C21.5 13.5 17.5 16 12 16Z" fill="currentColor" />
      </svg>
      Twiggy Genie
    </span>
  );
}
