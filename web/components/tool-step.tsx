import { rupees } from "@/lib/client";
import type { Cart, DishMatch, Order, OrderPreview, RestaurantMatch, ToolPart, ToolResult } from "@/lib/types";
import { RestaurantList } from "./restaurant-list";

/** One plain sentence about what Genie did, for example "Searched for paneer under ₹300: 5 restaurants". */
function describe(name: string, args: Record<string, unknown>, result?: ToolResult): string {
  const data = result?.ok ? result.data : undefined;
  switch (name) {
    case "search_restaurants": {
      const filters = [
        args.query ? `for “${args.query}”` : "for dishes",
        args.cuisine ? `in ${args.cuisine}` : "",
        args.max_price ? `up to ${rupees(Number(args.max_price))}` : "",
        args.max_eta_minutes ? `within ${args.max_eta_minutes} min` : "",
        Number(args.min_spice) > 0 && "spicy",
        args.max_spice !== undefined && args.max_spice !== null && Number(args.max_spice) <= 2 && "mild",
      ].filter(Boolean).join(", ");
      const count = data?.total_restaurants as number | undefined;
      return `Searched ${filters}${count === undefined ? "" : `: ${count || "no"} restaurant${count === 1 ? "" : "s"}`}`;
    }
    case "get_menu":
      return data ? `Read the menu of ${(data.restaurant as { name: string }).name}` : "Reading a menu";
    case "add_to_cart":
      return args.quantity === 0 ? "Removed a dish from the cart" : data ? `Updated the cart: ${rupees((data as Cart).total)}` : "Updating the cart";
    case "view_cart":
      return "Looked at the cart";
    case "preview_order":
      return data ? `Checked the order: ${rupees((data as OrderPreview).total)}` : "Checking the order";
    case "place_order":
      return data ? (data.placed ? "Placed the order" : "Needs a second yes") : "Placing the order";
    case "track_order":
      return data ? `Checked the order from ${(data as Order).restaurant_name}` : "Checking the order status";
    case "cancel_order":
      return data ? "Cancelled the order" : "Cancelling the order";
    default:
      return name;
  }
}

export function ToolStep({ part, active, cart, busy, onChoose }: {
  part: ToolPart;
  active: boolean;
  cart: Cart | null;
  busy: boolean;
  onChoose: (dish: DishMatch, place: RestaurantMatch) => void;
}) {
  const { name, args, result } = part;
  const failed = result ? !result.ok : false;
  const running = active && !result;
  const found = name === "search_restaurants" && result?.ok ? (result.data?.restaurants as RestaurantMatch[]) : [];
  const details = (
    <div className="my-1 space-y-2 rounded-lg border border-line bg-card p-3 text-xs">
      {result?.error && <p className="text-alarm">{result.error}</p>}
      <p className="font-mono">{name}</p>
      <pre className="max-h-60 overflow-auto font-mono whitespace-pre-wrap">
        {JSON.stringify(args, null, 2)}
        {result?.data && `\n\n${JSON.stringify(result.data, null, 2)}`}
      </pre>
    </div>
  );
  return (
    <details className="group text-sm text-quiet">
      <summary className="flex cursor-pointer list-none items-start gap-2 py-0.5 hover:text-ink [&::-webkit-details-marker]:hidden">
        <span aria-hidden className={running ? "working" : failed ? "text-alarm" : "text-leaf"}>{running ? "●" : failed ? "!" : "✓"}</span>
        <span>
          {describe(name, args, result ?? undefined)}
          {failed && <span className="text-alarm"> (not allowed or not possible)</span>}
          {found.length > 0 && <span aria-hidden className="ml-1.5 inline-block text-leaf transition-transform group-open:rotate-180">▾</span>}
        </span>
      </summary>
      <div className="ml-5">
        {found.length > 0 ? (
          <div className="my-1 space-y-2">
            <RestaurantList restaurants={found} total={result!.data!.total_restaurants as number} cart={cart} busy={busy} onChoose={onChoose} />
            <details>
              <summary className="cursor-pointer text-xs hover:text-ink">Technical details</summary>
              {details}
            </details>
          </div>
        ) : details}
      </div>
    </details>
  );
}
