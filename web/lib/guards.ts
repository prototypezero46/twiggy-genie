import type { ToolSet, UIMessage } from "ai";
import { confirmedId, messageText, toolResults } from "./consent";
import { conflict, hasLimits, limitsFrom } from "./limits";
import type { Dish, OrderPreview, ToolResult } from "./types";

const refuse = (code: string, message: string): ToolResult => ({
  isError: true,
  content: [{ type: "text", text: `${code}: ${message}` }],
});

function dishesIn(data: Record<string, unknown> | undefined): Dish[] {
  const restaurants = (data?.restaurants as { dishes: Dish[] }[] | undefined) ?? [];
  return [...((data?.dishes as Dish[] | undefined) ?? []), ...restaurants.flatMap((r) => r.dishes)];
}

/**
 * Wraps the Twiggy MCP tools with the rules only the chat can check. The backend enforces the saved diet and
 * allergens, but it cannot see whether the user really said yes, or that they said "no peanuts" a minute ago.
 */
export function guardTools(tools: ToolSet, messages: UIMessage[]): ToolSet {
  const limits = limitsFrom(messages.filter((m) => m.role === "user").map(messageText));
  const known = new Map<string, Dish>();
  const learn = (result: ToolResult) => dishesIn(result.structuredContent).forEach((d) => known.set(d.id, d));
  messages.forEach((m) => toolResults(m).forEach(({ result }) => learn(result)));
  let approved = confirmedId(messages);

  type Options = Parameters<NonNullable<ToolSet[string]["execute"]>>[1];
  type Args = Record<string, unknown>;
  const call = async (name: string, args: Args, options: Options): Promise<ToolResult> => {
    const result = (await tools[name].execute!(args as never, options as never)) as ToolResult;
    learn(result);
    return result;
  };

  const rules: Record<string, (args: Args, options: Options) => Promise<ToolResult>> = {
    async search_restaurants(args, options) {
      const asked = (args.exclude_allergens as string[] | null | undefined) ?? [];
      return call("search_restaurants", {
        ...args,
        exclude_allergens: [...new Set([...asked, ...limits.allergens])],
        veg_only: Boolean(args.veg_only) || limits.diet === "veg" || limits.diet === "jain",
      }, options);
    },

    async add_to_cart(args, options) {
      if (args.quantity !== 0 && hasLimits(limits)) {
        const dish = known.get(String(args.dish_id));
        if (!dish) return refuse("LOOK_UP_FIRST", "Find this dish with search_restaurants or get_menu before adding it.");
        const problem = conflict(dish, limits);
        if (problem) return refuse("CHAT_LIMIT", problem);
      }
      return call("add_to_cart", args, options);
    },

    async preview_order(args, options) {
      const result = await call("preview_order", args, options);
      if (result.isError || !hasLimits(limits)) return result;
      // Food may have been in the cart before the user mentioned the limit.
      const { cart } = result.structuredContent as OrderPreview;
      if (cart.items.some((i) => !known.has(i.dish_id))) {
        await call("get_menu", { restaurant_id: cart.restaurant_id }, options);
      }
      const problems = cart.items.flatMap((i) => {
        const dish = known.get(i.dish_id);
        return dish ? (conflict(dish, limits) ?? []) : `${i.name} could not be checked.`;
      });
      return problems.length ? refuse("CHAT_LIMIT", `${problems.join(" ")} Remove it and preview again.`) : result;
    },

    async place_order(args, options) {
      if (!approved || args.confirmation_id !== approved) {
        return refuse(
          "NEEDS_YES",
          "Nothing was ordered. The user has not said a plain yes to the latest preview. Call preview_order, show it, and wait for their next message.",
        );
      }
      approved = null;
      return call("place_order", args, options);
    },
  };

  return Object.fromEntries(
    Object.entries(tools).map(([name, tool]) => [
      name,
      { ...tool, execute: (args: Args, options: Options) => (rules[name] ?? ((a, o) => call(name, a, o)))(args, options) },
    ]),
  ) as ToolSet;
}
