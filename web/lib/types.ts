// The shapes the Twiggy backend returns. See backend/app/models.py.

export type Diet = "veg" | "jain" | "eggetarian" | "nonveg";

export type Me = {
  id: string;
  email: string | null;
  name: string;
  city: string;
  address: string;
  diet: Diet;
  allergens: string[];
  budget: number | null;
};

export type CartLine = { dish_id: string; name: string; quantity: number; price: number; line_total: number };

export type Cart = {
  restaurant_id: string | null;
  restaurant_name: string | null;
  /** Missing in chats saved before ratings were added. */
  restaurant_rating?: number | null;
  items: CartLine[];
  total: number;
  eta_minutes: number | null;
  budget: number | null;
  over_budget: boolean;
};

export type OrderPreview = {
  confirmation_id: string;
  expires_at: string;
  cart: Cart;
  total: number;
  eta_minutes: number;
  delivery_address: string;
  needs_second_confirmation: boolean;
  warnings: string[];
};

export type OrderStatus = "PLACED" | "ACCEPTED" | "PREPARING" | "OUT_FOR_DELIVERY" | "DELIVERED" | "CANCELLED";

export type Order = {
  order_id: string;
  status: OrderStatus;
  restaurant_name: string;
  items: CartLine[];
  total: number;
  placed_at: string;
  minutes_remaining: number;
  can_cancel: boolean;
};

export type DishMatch = { id: string; name: string; price: number; rating: number; eta_minutes: number };

/** One restaurant that a search found, with its best matching dishes. */
export type RestaurantMatch = {
  id: string;
  name: string;
  cuisine: string;
  rating: number;
  matching_dish_count: number;
  dishes: DishMatch[];
};

/** What a search found: some of the restaurants, and how many there are in all. */
export type SearchResult = { restaurants: RestaurantMatch[]; total_restaurants: number };

/** What came back from one tool call. */
export type ToolResult = { ok: boolean; data: Record<string, unknown> | null; error: string | null };

/** One MCP tool that Genie used. `result` is empty while the tool is still running. */
export type ToolPart = {
  type: "tool";
  id: string;
  name: string;
  args: Record<string, unknown>;
  result?: ToolResult | null;
};

export type Message = {
  role: "user" | "assistant";
  parts: ({ type: "text"; text: string } | ToolPart)[];
  /** Set on the answer to a click on a dish while it is on its way. */
  choice?: boolean;
};

/** One saved chat in the list. The title is the first message the user sent in it. */
export type Chat = { id: string; title: string; updated_at: string };

/** What POST /api/chat streams back, one at a time. See backend/app/genie/agent.py. */
export type ChatEvent =
  | { type: "text"; text: string }
  | { type: "tool"; id: string; name: string; args: Record<string, unknown> }
  | ({ type: "tool_result"; id: string } & ToolResult)
  | { type: "error"; message: string }
  | { type: "done" };

export const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];

export const DIETS: { value: Diet; label: string }[] = [
  { value: "veg", label: "Vegetarian" },
  { value: "eggetarian", label: "Veg + egg" },
  { value: "jain", label: "Jain" },
  { value: "nonveg", label: "Non-veg" },
];

export const ALLERGENS = [
  { value: "peanut", label: "Peanut" },
  { value: "tree_nut", label: "Tree nuts" },
  { value: "dairy", label: "Dairy" },
  { value: "egg", label: "Egg" },
  { value: "gluten", label: "Gluten" },
  { value: "soy", label: "Soy" },
  { value: "shellfish", label: "Shellfish" },
];
