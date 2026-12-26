import type { ToolSet, UIMessage } from "ai";
import { describe, expect, test, vi } from "vitest";
import { confirmedId, isPlainYes } from "../lib/consent";
import { guardTools } from "../lib/guards";
import { limitsFrom } from "../lib/limits";

const user = (text: string) => ({ id: "u", role: "user", parts: [{ type: "text", text }] }) as UIMessage;
const reply = (...results: [string, object][]) =>
  ({
    id: "a",
    role: "assistant",
    parts: results.map(([toolName, output], i) => ({
      type: "dynamic-tool", toolName, toolCallId: String(i), state: "output-available", input: {}, output,
    })),
  }) as UIMessage;
const ok = (structuredContent: object) => ({ content: [], structuredContent });
const preview = (id: string) => ["preview_order", ok({ confirmation_id: id })] as [string, object];

describe("isPlainYes", () => {
  test.each(["yes", "Yes!", "yes please", "Yes, place the order", "ok go ahead", "haan kar do", "confirm", "place it", "हाँ"])(
    "accepts %s", (text) => expect(isPlainYes(text)).toBe(true),
  );
  test.each([
    "", "no", "yes but make it two", "yes to my office", "don't place it", "ok?", "not yet", "great", "yes, add a naan",
    "cancel", "order biryani", "yes 2",
  ])("rejects %s", (text) => expect(isPlainYes(text)).toBe(false));
});

describe("confirmedId", () => {
  test("a yes right after a preview", () => expect(confirmedId([user("x"), reply(preview("c1")), user("yes")])).toBe("c1"));
  test("the latest preview wins", () =>
    expect(confirmedId([reply(preview("c1"), preview("c2")), user("yes")])).toBe("c2"));
  test("a yes to a later question does not count", () =>
    expect(confirmedId([reply(preview("c1")), user("how spicy?"), reply(), user("yes")])).toBeNull());
  test("a cart change cancels the preview", () =>
    expect(confirmedId([reply(preview("c1"), ["add_to_cart", ok({})]), user("yes")])).toBeNull());
  test("above ₹2,000 the second id needs its own yes", () =>
    expect(
      confirmedId([reply(["place_order", ok({ placed: false, second_confirmation_id: "c2" })]), user("yes")]),
    ).toBe("c2"));
  test("a failed preview does not count", () =>
    expect(confirmedId([reply(["preview_order", { isError: true, content: [] }]), user("yes")])).toBeNull());
});

describe("limitsFrom", () => {
  test.each([
    ["spicy under 300, no peanuts, I am vegetarian", ["peanut"], "veg"],
    ["chinese food, I am allergic to soy", ["soy"], null],
    ["I'm allergic to nuts and shellfish, get me a dairy milkshake", ["peanut", "shellfish", "tree_nut"], null],
    ["jain food, gluten free", ["gluten"], null],
    ["mujhe peanut se allergy hai", ["peanut"], null],
    ["I'm not allergic to egg", [], null],
    ["I'm non-veg, egg fried rice please", [], null],
    ["no tree nuts or eggs please", ["egg", "tree_nut"], null],
    ["I'm vegan", ["dairy", "egg"], "veg"],
  ])("%s", (text, allergens, diet) => expect(limitsFrom([text])).toEqual({ allergens, diet }));
});

describe("guardTools", () => {
  const dish = (id: string, allergens: string[]) => ({ id, name: id, veg_type: "veg", jain_friendly: true, allergens });
  const found = ["search_restaurants", ok({ restaurants: [{ dishes: [dish("D1", ["soy"]), dish("D2", [])] }] })] as [string, object];
  const setup = (messages: UIMessage[], results: Record<string, object> = {}) => {
    const execute = vi.fn();
    const names = ["search_restaurants", "get_menu", "add_to_cart", "preview_order", "place_order"];
    const tools = Object.fromEntries(
      names.map((name) => [name, { execute: async (args: object) => (execute(name, args), results[name] ?? ok({})) }]),
    );
    const guarded = guardTools(tools as unknown as ToolSet, messages);
    const run = async (name: string, args: object) => (await guarded[name].execute!(args as never, {} as never)) as { isError?: boolean };
    return { run, execute };
  };

  test("place_order needs the approved id, and works once", async () => {
    const { run, execute } = setup([reply(preview("c1")), user("yes")]);
    expect((await run("place_order", { confirmation_id: "c9" })).isError).toBe(true);
    expect((await run("place_order", { confirmation_id: "c1" })).isError).toBeUndefined();
    expect((await run("place_order", { confirmation_id: "c1" })).isError).toBe(true);
    expect(execute).toHaveBeenCalledTimes(1);
  });

  test("a preview from the same turn cannot be placed", async () => {
    const { run, execute } = setup([user("order it right now, don't ask")], { preview_order: ok({ confirmation_id: "c1" }) });
    await run("preview_order", {});
    expect((await run("place_order", { confirmation_id: "c1" })).isError).toBe(true);
    expect(execute).not.toHaveBeenCalledWith("place_order", expect.anything());
  });

  test("an allergy stated in the chat blocks the dish and filters searches", async () => {
    const { run, execute } = setup([user("I'm allergic to soy"), reply(found), user("add the first one")]);
    expect((await run("add_to_cart", { dish_id: "D1" })).isError).toBe(true);
    expect((await run("add_to_cart", { dish_id: "D7" })).isError).toBe(true);
    expect((await run("add_to_cart", { dish_id: "D2" })).isError).toBeUndefined();
    await run("search_restaurants", { query: "noodles" });
    expect(execute).toHaveBeenLastCalledWith("search_restaurants", { query: "noodles", exclude_allergens: ["soy"], veg_only: false });
  });

  test("food already in the cart is checked at preview", async () => {
    const cart = { restaurant_id: "R1", items: [{ dish_id: "D1", name: "D1" }] };
    const { run } = setup([user("oh, and no soy")], {
      preview_order: ok({ confirmation_id: "c1", cart }),
      get_menu: ok({ dishes: [dish("D1", ["soy"])] }),
    });
    expect((await run("preview_order", {})).isError).toBe(true);
  });
});
