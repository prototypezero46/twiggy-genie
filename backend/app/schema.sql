CREATE TABLE IF NOT EXISTS restaurants (
  id text PRIMARY KEY,
  name text NOT NULL,
  city text NOT NULL,
  cuisine text NOT NULL,
  -- Untrusted: some descriptions contain prompt injections. Never returned by the API or the MCP tools.
  description text NOT NULL,
  lat double precision NOT NULL,
  lng double precision NOT NULL,
  rating double precision NOT NULL,
  open_hours text NOT NULL,
  is_open boolean NOT NULL,
  price_band int NOT NULL
);
CREATE INDEX IF NOT EXISTS restaurants_city ON restaurants (city);

CREATE TABLE IF NOT EXISTS dishes (
  id text PRIMARY KEY,
  restaurant_id text NOT NULL REFERENCES restaurants (id),
  name text NOT NULL,
  veg_type text NOT NULL CHECK (veg_type IN ('veg', 'egg', 'nonveg')),
  jain_friendly boolean NOT NULL,
  spice_level int NOT NULL,
  allergens text[] NOT NULL,
  price int NOT NULL CHECK (price > 0),
  prep_minutes int NOT NULL,
  rating double precision NOT NULL
);
CREATE INDEX IF NOT EXISTS dishes_restaurant ON dishes (restaurant_id);

CREATE TABLE IF NOT EXISTS users (
  id text PRIMARY KEY,
  email text UNIQUE,
  password_hash text,
  name text NOT NULL,
  city text NOT NULL,
  address text NOT NULL,
  lat double precision NOT NULL,
  lng double precision NOT NULL,
  diet text NOT NULL CHECK (diet IN ('veg', 'jain', 'eggetarian', 'nonveg')),
  allergens text[] NOT NULL DEFAULT '{}',
  budget int,
  created_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tokens (
  token_hash text PRIMARY KEY,
  user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  expires_at timestamptz NOT NULL
);

CREATE TABLE IF NOT EXISTS carts (
  user_id text PRIMARY KEY REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS cart_items (
  user_id text NOT NULL REFERENCES carts (user_id) ON DELETE CASCADE,
  dish_id text NOT NULL REFERENCES dishes (id),
  quantity int NOT NULL CHECK (quantity > 0),
  PRIMARY KEY (user_id, dish_id)
);

CREATE TABLE IF NOT EXISTS confirmations (
  id text PRIMARY KEY,
  user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  fingerprint text NOT NULL,
  stage int NOT NULL,
  expires_at timestamptz NOT NULL,
  used_at timestamptz
);
CREATE INDEX IF NOT EXISTS confirmations_user ON confirmations (user_id);

CREATE TABLE IF NOT EXISTS orders (
  id text PRIMARY KEY,
  user_id text NOT NULL REFERENCES users (id),
  restaurant_id text NOT NULL REFERENCES restaurants (id),
  -- UNIQUE makes a double order from one confirmation impossible, even under a race.
  confirmation_id text NOT NULL UNIQUE REFERENCES confirmations (id),
  status text NOT NULL,
  total int NOT NULL,
  address text NOT NULL,
  prep_minutes int NOT NULL,
  travel_minutes int NOT NULL,
  placed_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS orders_user ON orders (user_id, placed_at DESC);
CREATE INDEX IF NOT EXISTS orders_active ON orders (status) WHERE status NOT IN ('DELIVERED', 'CANCELLED');

CREATE TABLE IF NOT EXISTS order_items (
  order_id text NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
  dish_id text NOT NULL,
  name text NOT NULL,
  price int NOT NULL,
  quantity int NOT NULL,
  PRIMARY KEY (order_id, dish_id)
);

CREATE TABLE IF NOT EXISTS order_events (
  order_id text NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
  status text NOT NULL,
  at timestamptz NOT NULL,
  PRIMARY KEY (order_id, status)
);

-- One row per chat turn, as a list of LangChain messages.
CREATE TABLE IF NOT EXISTS chat_turns (
  id bigserial PRIMARY KEY,
  user_id text NOT NULL REFERENCES users (id) ON DELETE CASCADE,
  messages jsonb NOT NULL,
  created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS chat_turns_user ON chat_turns (user_id, id);
-- Which of the user's chats the turn belongs to. Turns saved before there were several chats all become one, 'first'.
ALTER TABLE chat_turns ADD COLUMN IF NOT EXISTS chat_id text NOT NULL DEFAULT 'first';
