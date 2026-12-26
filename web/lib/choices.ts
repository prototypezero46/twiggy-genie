import type { Message, RestaurantMatch, ToolPart } from "./types";

/** What a search found: the restaurants to choose from, and how many there are in all. */
export type Options = { restaurants: RestaurantMatch[]; total: number };

const isTool = (part: Message["parts"][number], name: string): part is ToolPart => part.type === "tool" && part.name === name;

/** This answer comes from a click on a dish. The backend starts the ids of those tool calls with "choice_". */
const isChoice = (message: Message) => message.choice || message.parts.some((p) => p.type === "tool" && p.id.startsWith("choice_"));

const hasPreview = (message: Message) => message.parts.some((p) => isTool(p, "preview_order") && p.result?.ok);

/**
 * The chat as the page shows it. The backend saves each click on a dish as a turn of its own, but the user sees the same
 * order change in place: the click is hidden, and its preview replaces the one it came from.
 */
export function foldChoices(messages: Message[]): Message[] {
  const shown: Message[] = [];
  for (let i = 0; i < messages.length; i++) {
    const answer = messages[i + 1];
    const before = shown.at(-1);
    const changesOrder = before?.role === "assistant" && hasPreview(before) && !before.parts.some((p) => isTool(p, "place_order"));
    if (messages[i].role !== "user" || !answer || !isChoice(answer) || !changesOrder) {
      shown.push(messages[i]);
    } else if (hasPreview(answer)) {
      const preview = before.parts.findIndex((p) => isTool(p, "preview_order"));
      const kept = before.parts.filter((p, n) => (p.type === "text" ? n < preview : p.name !== "add_to_cart" && p.name !== "preview_order"));
      shown[shown.length - 1] = { ...before, parts: [...kept, ...answer.parts] };
      i++;
    } else if (!answer.parts.some((p) => p.type === "text")) {
      i++; // still on its way, so the old preview stays until the new one is here
    } else {
      shown.push(messages[i]); // refused: the answer that comes next says why
    }
  }
  return shown;
}

/** The restaurants from the newest search in the chat that found any. */
export function latestOptions(messages: Message[]): Options | undefined {
  for (const part of messages.flatMap((m) => m.parts).reverse()) {
    const found = isTool(part, "search_restaurants") && part.result?.ok ? part.result.data : null;
    const restaurants = (found?.restaurants ?? []) as RestaurantMatch[];
    if (restaurants.length) return { restaurants, total: found!.total_restaurants as number };
  }
}
