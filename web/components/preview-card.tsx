import { useEffect, useRef, useState } from "react";
import { rupees } from "@/lib/client";
import type { Cart, DishMatch, OrderPreview, RestaurantMatch, SearchResult } from "@/lib/types";
import { Rating } from "./rating";
import { RestaurantList } from "./restaurant-list";

export function PreviewCard({ preview, cart, busy, onYes, onChoose, getOptions }: {
  preview: OrderPreview;
  cart: Cart | null;
  busy: boolean;
  /** Left out when the cart is no longer what this preview shows. */
  onYes?: () => void;
  /** Left out when the chat has moved on from this preview. */
  onChoose?: (dish: DishMatch, place: RestaurantMatch) => void;
  /** The dishes that Change it offers. */
  getOptions: () => Promise<SearchResult>;
}) {
  const [changing, setChanging] = useState(false);
  const [options, setOptions] = useState<SearchResult | null>(null);
  const [error, setError] = useState("");
  const list = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (changing) list.current?.scrollIntoView({ block: "nearest" });
  }, [changing, options]);

  const change = async () => {
    setChanging(!changing);
    if (changing) return;
    setOptions(null);
    setError("");
    try {
      setOptions(await getOptions());
    } catch (cause) {
      setError((cause as Error).message);
    }
  };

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
      {onChoose && (
        <div className="flex gap-2 border-t border-line p-3">
          {onYes && <button className="button flex-1" disabled={busy} onClick={onYes}>Yes, place the order</button>}
          <button className="button-quiet" disabled={busy} aria-expanded={changing} onClick={change}>Change it</button>
        </div>
      )}
      {onChoose && changing && (
        <div ref={list} className="scroll-mb-4 space-y-2 border-t border-line p-3 text-sm">
          <p className="text-quiet">Choose another dish, or type what you want instead.</p>
          {error && <p role="alert" className="text-alarm">{error}</p>}
          {!options && !error && <p className="working text-quiet">Finding dishes</p>}
          {options && <div className="max-h-[50dvh] overflow-y-auto">
            <RestaurantList
              restaurants={options.restaurants} total={options.total_restaurants} cart={cart} busy={busy}
              onChoose={(dish, place) => {
                setChanging(false);
                onChoose(dish, place);
              }}
            />
          </div>}
        </div>
      )}
    </section>
  );
}
