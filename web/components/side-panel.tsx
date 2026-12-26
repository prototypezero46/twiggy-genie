"use client";

import { rupees } from "@/lib/client";
import type { Cart, Order, OrderStatus } from "@/lib/types";
import { Rating } from "./rating";

const STEPS: OrderStatus[] = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"];
const LABELS: Record<OrderStatus, string> = {
  PLACED: "Order placed",
  ACCEPTED: "Accepted by the restaurant",
  PREPARING: "Being cooked",
  OUT_FOR_DELIVERY: "Out for delivery",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};

export function SidePanel({ cart, order, error, busy, onQuantity, onCancel }: {
  cart: Cart | null;
  order: Order | null;
  error: string;
  busy: boolean;
  onQuantity: (dishId: string, quantity: number) => void;
  onCancel: (orderId: string) => void;
}) {
  return (
    <div className="space-y-8">
      {error && <p role="alert" className="rounded-lg bg-alarm-soft px-3 py-2 text-sm text-alarm">{error}</p>}
      <section aria-label="Cart">
        <h2 className="font-display text-xl font-bold">Your cart</h2>
        {!cart?.items.length ? (
          <p className="mt-2 text-quiet">Nothing here yet. Food that Genie picks shows up here.</p>
        ) : (
          <>
            <p className="text-sm text-quiet">{cart.restaurant_name}{cart.restaurant_rating != null && <> <Rating value={cart.restaurant_rating} /></>}, about {cart.eta_minutes} min</p>
            <ul className="mt-3 divide-y divide-line">
              {cart.items.map((item) => (
                <li key={item.dish_id} className="flex items-center gap-3 py-3">
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">{item.name}</p>
                    <p className="text-sm text-quiet tabular-nums">{rupees(item.line_total)}</p>
                  </div>
                  <div className="flex items-center rounded-lg border border-line bg-card">
                    <button className="size-9 cursor-pointer disabled:opacity-40" disabled={busy} aria-label={item.quantity === 1 ? `Remove ${item.name}` : `One less ${item.name}`} onClick={() => onQuantity(item.dish_id, item.quantity - 1)}>−</button>
                    <span className="min-w-5 text-center tabular-nums">{item.quantity}</span>
                    <button className="size-9 cursor-pointer disabled:opacity-40" disabled={busy || item.quantity >= 50} aria-label={`One more ${item.name}`} onClick={() => onQuantity(item.dish_id, item.quantity + 1)}>+</button>
                  </div>
                </li>
              ))}
            </ul>
            <p className="flex justify-between border-t border-line pt-3 text-lg font-semibold">
              <span>Total</span><span className="tabular-nums">{rupees(cart.total)}</span>
            </p>
            {cart.over_budget && <p className="mt-1 text-sm text-alarm">Above your usual {rupees(cart.budget!)}.</p>}
          </>
        )}
      </section>
      {order && (
        <section aria-label="Latest order">
          <h2 className="font-display text-xl font-bold">Latest order</h2>
          <p className="text-sm text-quiet">{order.restaurant_name}, {rupees(order.total)}</p>
          <p className="mt-3 font-semibold" role="status">{LABELS[order.status]}</p>
          {order.status !== "CANCELLED" && (
            <div className="mt-2 flex gap-1" aria-hidden>
              {STEPS.map((step, i) => (
                <span key={step} className={`h-1.5 flex-1 rounded-full ${i <= STEPS.indexOf(order.status) ? "bg-leaf" : "bg-line"}`} />
              ))}
            </div>
          )}
          {order.minutes_remaining > 0 && <p className="mt-2 text-sm text-quiet">About {order.minutes_remaining} min to go</p>}
          {order.can_cancel && <button className="button-quiet mt-3 text-sm" disabled={busy} onClick={() => onCancel(order.order_id)}>Cancel order</button>}
        </section>
      )}
    </div>
  );
}
