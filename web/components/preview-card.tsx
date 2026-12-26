import { rupees } from "@/lib/client";
import type { OrderPreview } from "@/lib/types";
import { Rating } from "./rating";

export function PreviewCard({ preview, onYes, onChange }: {
  preview: OrderPreview;
  /** Left out when this preview can no longer be ordered. */
  onYes?: () => void;
  onChange: () => void;
}) {
  return (
    <section aria-label="Order preview" className="max-w-md overflow-hidden rounded-xl border border-line bg-card">
      <header className="flex items-baseline justify-between gap-3 bg-leaf px-4 py-3 text-white">
        <h3 className="font-display text-lg font-semibold">{preview.cart.restaurant_name}</h3>
        <span className="flex shrink-0 gap-3 text-lime">
          {preview.cart.restaurant_rating != null && <Rating value={preview.cart.restaurant_rating} />}
          <span>{preview.eta_minutes} min</span>
        </span>
      </header>
      <ul className="px-4 pt-3">
        {preview.cart.items.map((item) => (
          <li key={item.dish_id} className="flex justify-between gap-4 py-1">
            <span>{item.quantity} × {item.name}</span>
            <span className="tabular-nums">{rupees(item.line_total)}</span>
          </li>
        ))}
      </ul>
      <div className="mx-4 mt-2 flex justify-between border-t border-line py-2 font-semibold">
        <span>Total</span>
        <span className="tabular-nums">{rupees(preview.total)}</span>
      </div>
      <p className="px-4 pb-3 text-sm text-quiet">To {preview.delivery_address}</p>
      {preview.warnings.length > 0 && (
        <ul className="space-y-1 bg-alarm-soft px-4 py-2 text-sm text-alarm">
          {preview.warnings.map((w) => <li key={w}>{w}</li>)}
        </ul>
      )}
      {onYes && (
        <div className="flex gap-2 border-t border-line p-3">
          <button className="button flex-1" onClick={onYes}>Yes, place the order</button>
          <button className="button-quiet" onClick={onChange}>Change it</button>
        </div>
      )}
    </section>
  );
}
