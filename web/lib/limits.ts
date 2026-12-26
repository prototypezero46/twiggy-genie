import type { Dish } from "./types";

/** Limits the user states in the chat, on top of the saved profile that the backend enforces. */
export type ChatLimits = { allergens: string[]; diet: "veg" | "jain" | "eggetarian" | null };

const NAMES: Record<string, string[]> = {
  dairy: ["dairy"], milk: ["dairy"], lactose: ["dairy"],
  gluten: ["gluten"], wheat: ["gluten"],
  soy: ["soy"], soya: ["soy"],
  egg: ["egg"],
  peanut: ["peanut"], groundnut: ["peanut"],
  nut: ["peanut", "tree_nut"], "tree nut": ["tree_nut"], cashew: ["tree_nut"], almond: ["tree_nut"],
  walnut: ["tree_nut"], pistachio: ["tree_nut"], "cashew nut": ["tree_nut"],
  shellfish: ["shellfish"], prawn: ["shellfish"], shrimp: ["shellfish"], crab: ["shellfish"], lobster: ["shellfish"],
};
const JOINERS = new Set([",", "and", "or", "any", "&", "/", "all"]);
const BEFORE =
  /\b(allergic to|allergy to|allergies to|intolerant to|no|without|avoid|exclude|free of|free from|can't eat|cannot eat|can't have|don't eat)\s+/g;

const singular = (w: string) => (w.endsWith("s") && !w.endsWith("ss") ? w.slice(0, -1) : w);

function readList(text: string): string[] {
  const words = (text.match(/[a-z]+|[,&/]|[^\sa-z,&/]/g) ?? []).map(singular);
  const found: string[] = [];
  for (let i = 0; i < words.length; i++) {
    const pair = NAMES[`${words[i]} ${words[i + 1]}`];
    if (pair) {
      found.push(...pair);
      i++;
    } else if (NAMES[words[i]]) found.push(...NAMES[words[i]]);
    else if (!JOINERS.has(words[i])) break;
  }
  return found;
}

export function limitsFrom(userTexts: string[]): ChatLimits {
  const allergens = new Set<string>();
  let diet: ChatLimits["diet"] = null;
  for (const raw of userTexts) {
    const text = raw.toLowerCase().replaceAll("’", "'");
    for (const match of text.matchAll(BEFORE)) {
      const before = text.slice(0, match.index);
      if (match[1].includes("to") && /\b(not|n't|no longer)\s*$/.test(before)) continue;
      readList(text.slice(match.index + match[0].length)).forEach((a) => allergens.add(a));
    }
    // "peanut allergy", "gluten-free", "peanut se allergy hai"
    for (const match of text.matchAll(/\b((?:tree )?[a-z]+)[\s-]+(?:se |ki )?(?:free|allergy|allergies|intolerant)\b/g)) {
      const name = match[1].split(" ").map(singular).join(" ");
      (NAMES[name] ?? NAMES[name.split(" ").at(-1)!] ?? []).forEach((a) => allergens.add(a));
    }
    const said = text.match(/\b(?:i am|i'm|im|we are|we're) (?:an? )?(?:strict |pure )?(vegetarian|veg|vegan|jain|eggetarian)\b/)?.[1];
    if (said === "jain" || said === "eggetarian") diet = said;
    else if (said) diet = "veg";
    if (said === "vegan") allergens.add("dairy").add("egg");
  }
  return { allergens: [...allergens].sort(), diet };
}

export const hasLimits = (limits: ChatLimits) => limits.allergens.length > 0 || limits.diet !== null;

/** Why a dish breaks what the user said in the chat, or null when it is fine. */
export function conflict(dish: Dish, limits: ChatLimits): string | null {
  const bad = dish.allergens.filter((a) => limits.allergens.includes(a));
  if (bad.length) return `${dish.name} contains ${bad.join(", ")}, which the user asked to avoid in this chat.`;
  const allowed =
    limits.diet === null ||
    (limits.diet === "eggetarian" ? dish.veg_type !== "nonveg" : dish.veg_type === "veg") &&
      (limits.diet !== "jain" || dish.jain_friendly);
  return allowed ? null : `${dish.name} does not fit the ${limits.diet} diet the user stated in this chat.`;
}
