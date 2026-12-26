import { rupees } from "@/lib/client";
import type { Cart, DishMatch, RestaurantMatch } from "@/lib/types";
import { Rating } from "./rating";

/** Every restaurant a search found, with its rating and the dishes it offers for that search. */
export function RestaurantList({ restaurants, total, cart, busy, onChoose }: {
  restaurants: RestaurantMatch[];
  total: number;
  cart: Cart | null;
  busy: boolean;
  onChoose: (dish: DishMatch, place: RestaurantMatch) => void;
}) {
  const inCart = (dish: DishMatch) => cart?.items.some((item) => item.dish_id === dish.id) ?? false;
  return (
    <div className="overflow-hidden rounded-lg border border-line bg-card text-ink">
      <ul className="divide-y divide-line">
        {restaurants.map((place) => {
          const more = place.matching_dish_count - place.dishes.length;
          return (
            <li key={place.id} className="px-4 py-3">
              <p className="flex items-baseline justify-between gap-3">
                <span className="font-semibold">{place.name}</span>
                <span className="font-semibold text-leaf"><Rating value={place.rating} /></span>
              </p>
              <p className="text-quiet">{place.cuisine}</p>
              <ul className="mt-1.5 space-y-1">
                {place.dishes.map((dish) => (
                  <li key={dish.id} className="flex items-center justify-between gap-3">
                    <span className="min-w-0 flex-1">{dish.name} <span className="whitespace-nowrap text-quiet"><Rating value={dish.rating} />, {dish.eta_minutes} min</span></span>
                    <span className="shrink-0 tabular-nums">{rupees(dish.price)}</span>
                    <button
                      className="button-quiet w-20 shrink-0 px-0 py-1 disabled:opacity-60" disabled={busy || inCart(dish)}
                      aria-label={`${inCart(dish) ? "Chosen" : "Choose"}: ${dish.name}, ${rupees(dish.price)}, ${place.name}`} onClick={() => onChoose(dish, place)}
                    >
                      {inCart(dish) ? "Chosen" : "Choose"}
                    </button>
                  </li>
                ))}
              </ul>
              {more > 0 && <p className="mt-1 text-quiet">and {more} more {more === 1 ? "dish" : "dishes"}</p>}
            </li>
          );
        })}
      </ul>
      {total > restaurants.length && (
        <p className="border-t border-line px-4 py-2 text-quiet">Showing the first {restaurants.length} of {total} restaurants.</p>
      )}
    </div>
  );
}
