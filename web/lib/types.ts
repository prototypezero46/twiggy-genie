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

export type Dish = {
  id: string;
  name: string;
  veg_type: "veg" | "egg" | "nonveg";
  jain_friendly: boolean;
  allergens: string[];
};

export type CartLine = { dish_id: string; name: string; quantity: number; price: number; line_total: number };

export type Cart = {
  restaurant_id: string | null;
  restaurant_name: string | null;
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

/** What an MCP tool call returns. */
export type ToolResult = {
  content?: { type: string; text?: string }[];
  structuredContent?: Record<string, unknown>;
  isError?: boolean;
};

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
