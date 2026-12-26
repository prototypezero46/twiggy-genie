# Twiggy Genie

Order food by talking to an AI. This repository holds:

- **Twiggy Commerce API** (FastAPI, Postgres): accounts, restaurants, carts, orders and an order simulator.
- **Twiggy MCP server** at `/mcp`: the same features as eight tools for Claude, Cursor or any MCP client.
- **Genie web app** (Next.js, Vercel AI SDK, Gemini) in `web/`: chat ordering on those same MCP tools.
- The **eval script**: not built yet.

## Run it

You need Python 3.12 or newer and a Postgres database. Use a free [Neon](https://neon.tech) database, or run
`docker compose up -d` for a local one.

```sh
cd backend
python -m venv .venv
.venv\Scripts\activate          # macOS and Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS and Linux: cp .env.example .env
# put your DATABASE_URL in .env
uvicorn app.main:app --env-file .env --port 8000
```

The first start creates the tables and loads the 120 restaurants and 3,000 dishes. The REST API is documented at
http://localhost:8000/docs.

### The Genie website

You also need Node.js 22 or newer and a Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey).
Keep the backend running and open a second terminal:

```sh
cd web
npm install
copy .env.example .env.local    # macOS and Linux: cp .env.example .env.local
# put your GEMINI_API_KEY in .env.local, which git ignores
npm run dev
```

Open http://localhost:3000 and create an account. Gemini's free tier allowed 15 requests a minute for the default model
when this was written. One chat message uses two to five, so sending messages quickly can reach that limit.

## Get a test token

```sh
curl -X POST http://localhost:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

This creates a new user with that profile and returns `{"token": "..."}`. Send it as `Authorization: Bearer <token>`
to `/mcp` or to the REST API. A token from `/api/auth/signup` or `/api/auth/login` works the same way.

## Connect an MCP client

MCP Inspector:

```sh
npx @modelcontextprotocol/inspector --cli http://localhost:8000/mcp --transport http \
  --header "Authorization: Bearer <token>" --method tools/list
```

Cursor, in `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "twiggy": { "url": "http://localhost:8000/mcp", "headers": { "Authorization": "Bearer <token>" } }
  }
}
```

## MCP tools

| Tool | What it does |
| --- | --- |
| `search_restaurants` | Finds safe dishes in the user's city by words, cuisine, price, rating, spice and arrival time |
| `get_menu` | Full menu, with each dish marked `allowed` or not for this user |
| `add_to_cart` | Adds a dish, sets its quantity, or removes it (`mode: "set"`, `quantity: 0`) |
| `view_cart` | Shows the cart |
| `preview_order` | Checks the cart and returns a `confirmation_id` |
| `place_order` | Places the order. Needs that `confirmation_id` |
| `track_order` | Status and history. Without an id, the latest order |
| `cancel_order` | Cancels, until the restaurant starts cooking |

## Guardrails

These are enforced in code, in `backend/app/guardrails.py`, `cart.py` and `orders.py`. The REST API and the MCP tools
share that code, so neither can go around it.

- **Diet and allergens** are checked when a dish is added, again at preview, and again when the order is placed.
- **Confirmation ids** belong to one user, work once, expire after 10 minutes, and stop working if the cart, a price or
  the address changes, or if a newer preview is made.
- **Above ₹2,000**, the first `place_order` places nothing. It returns a second id to use after the user says yes again.
- **Prompt injection:** restaurant descriptions are never returned by any endpoint or tool. No tool can change the
  address or the profile, and no text can stand in for a confirmation id.
- **Closed restaurants** and restaurants in another city are refused.

The server can prove that a preview happened, but not that a person said yes. In another assistant, waiting for the yes
is that assistant's job. In Genie, code in `web/lib` checks it:

- **A real yes** (`consent.ts`): `place_order` is refused unless the user's message is a plain yes and the confirmation id
  was in the reply just before it. "Yes, but make it two" is not a plain yes. A preview made in the same turn can't be
  ordered, and above ₹2,000 the second id needs its own yes.
- **Limits said in the chat** (`limits.ts`, `guards.ts`): "I'm allergic to soy" or "no peanuts" is added to every search,
  and dishes that break it are refused at `add_to_cart` and `preview_order`, even if the saved profile allows them. It
  recognises the dataset's allergens and common names for them, in English and simple Hinglish.

## How Genie works

The browser talks only to the Next.js server. For each message, `web/app/api/chat/route.ts` connects to `/mcp` as the
signed-in user, gives Gemini the eight tools wrapped in the checks above, and streams the reply and each tool call back.
The Twiggy token is in a cookie that page scripts can't read, and the Gemini key never leaves the server.

Scripts can call `POST /api/chat` with `Authorization: Bearer <token>` and `{"messages": [...]}`. Each reply carries the
model, time taken and tokens used.

## Choices worth knowing

- **ETA** is the slowest dish's `prep_minutes` plus travel: straight-line distance × 1.3 for roads, at 25 km/h.
- **Location:** test users, and users who send no coordinates, are placed at their city's centre.
- **Open or closed** follows `is_open`. `open_hours` is shown but not enforced, so tests behave the same at any hour.
- **Budget** is a preference. Going over it gives a warning and does not block the order.
- **Fees:** there are none, so the total is the sum of the dishes.
- **Unknown allergens:** the dataset covers dairy, egg, gluten, peanut, shellfish, soy and tree_nut. Any other allergen
  is matched against dish names only, and the preview warns about it.
- **Simulator:** ten simulated minutes pass per real minute (`SIM_SPEED`). An order can be cancelled for the first 30
  seconds or so.

## Tests

The backend tests start the real server and call it through the official MCP client. They wipe the database they are given,
and its name must contain `test`.

```sh
pip install -r requirements-dev.txt
set TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/twiggy_test   # macOS and Linux: export
python -m pytest
```

The website's tests cover the yes check and the chat limits, and need no server or key:

```sh
cd web
npm test
```
