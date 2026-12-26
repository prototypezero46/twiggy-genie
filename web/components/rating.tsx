/** A rating out of 5, for example ★ 4.3. */
export function Rating({ value }: { value: number }) {
  return (
    <span className="whitespace-nowrap tabular-nums">
      <span aria-hidden>★ </span><span className="sr-only">Rated </span>{value.toFixed(1)}
    </span>
  );
}
