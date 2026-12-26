# Twiggy Genie

**Live:** [Genie website](https://twiggy-genie-tan-eight.vercel.app) ·
[API](https://twiggy-genie-api-liart.vercel.app/docs) · MCP server at `https://twiggy-genie-api-liart.vercel.app/mcp`

Order food by talking to an AI. This repository holds:

- **Twiggy Commerce API** (FastAPI, Postgres): accounts, restaurants, carts, orders and an order simulator.
- **Twiggy MCP server** at `/mcp`: the same features as eight tools for Claude, Cursor or any MCP client.
- **Genie**, the chat agent, in `backend/app/genie/`: Python, LangChain and Gemini, using those same MCP tools.
- **Genie web app** in `web/`: a small Next.js site with the chat, cart, login and profile screens.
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
# put your DATABASE_URL and GEMINI_API_KEY in .env, which git ignores
uvicorn app.main:app --env-file .env --port 8000
```

The Gemini key is only needed for Genie. Create one in [Google AI Studio](https://aistudio.google.com/apikey). Its free
tier allowed 15 requests a minute for the default model when this was written. One chat message uses two to five, so
sending messages quickly can reach that limit.

The first start creates the tables and loads the 120 restaurants and 3,000 dishes. The REST API is documented at
http://localhost:8000/docs.

### The Genie website

You also need Node.js 22 or newer. Keep the backend running and open a second terminal:

```sh
cd web
npm install
copy .env.example .env.local    # macOS and Linux: cp .env.example .env.local
npm run dev
```

Open http://localhost:3000 and create an account.

## Put it online

These free plans were enough when this was written (December 2026).

| Part | Host | Limits of the free plan |
| --- | --- | --- |
| Database | [Neon](https://neon.com/docs/introduction/plans) | 1 GB, and about 400 hours awake a month. Sleeps after 5 idle minutes and wakes by itself |
| Backend and website | [Vercel Hobby](https://vercel.com/docs/plans/hobby) | Personal use only, and 4 hours of processor time a month. One reply can last up to 5 minutes |

1. **Neon:** create a project in the Singapore region, press **Connect** and copy the connection string.
2. **Backend on Vercel:** import this repository, set **Root Directory** to `backend`, and add two environment variables:
   `DATABASE_URL` (the connection string) and `GEMINI_API_KEY`. Then deploy. The first start creates the tables and loads
   the dataset. `/health` on the new address answers `{"status":"ok"}` when it is ready.
3. **Website on Vercel:** import this repository a second time, set **Root Directory** to `web`, and add the environment
   variable `TWIGGY_API_URL` with the backend's address. Then deploy.

Keys are typed into Vercel's own settings and never go in this repository. Everything runs in Singapore, so the parts are
close to each other. `backend/Dockerfile` runs the backend on any host that takes a container.

Vercel pauses the backend when nobody is using it, and may run several copies when many people are. The code allows for
both:

- An order's status is worked out from the time it was placed, each time someone looks at it. So the background part of
  the simulator is switched off on Vercel, where a pause could stop it halfway through a query.
- After a quiet minute the backend opens new database connections (`FreshConnections` in `db.py`), because the old ones
  may have died during the pause.
- Genie hands its MCP requests straight to the app it is part of, so it doesn't need to know its own public address.

## Get a test token

```sh
curl -X POST https://twiggy-genie-api-liart.vercel.app/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}'
```

For a backend on your own computer, use `http://localhost:8000` here and below.

This creates a new user with that profile and returns `{"token": "..."}`. Send it as `Authorization: Bearer <token>`
to `/mcp` or to the REST API. A token from `/api/auth/signup` or `/api/auth/login` works the same way.

## Connect an MCP client

MCP Inspector:

```sh
npx @modelcontextprotocol/inspector --cli https://twiggy-genie-api-liart.vercel.app/mcp --transport http \
  --header "Authorization: Bearer <token>" --method tools/list
```

Cursor, in `.cursor/mcp.json`:

```json
{
  "mcpServers": {
    "twiggy": { "url": "https://twiggy-genie-api-liart.vercel.app/mcp", "headers": { "Authorization": "Bearer <token>" } }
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
is that assistant's job. In Genie, code in `backend/app/genie` checks it:

- **A real yes** (`consent.py`): `place_order` is refused unless the user's message is a plain yes and the confirmation id
  was in the reply just before it. "Yes, but make it two" is not a plain yes. A preview made in the same turn can't be
  ordered, and above ₹2,000 the second id needs its own yes.
- **Limits said in the chat** (`limits.py`, `tools.py`): "I'm allergic to soy" or "no peanuts" is added to every search,
  and dishes that break it are refused at `add_to_cart` and `preview_order`, even if the saved profile allows them. It
  recognises the dataset's allergens and common names for them, in English and simple Hinglish.

## How Genie works

1. The browser sends the message to the Next.js server, which adds the user's token and passes it to `POST /api/chat`.
   The token is in a cookie that page scripts can't read, and the Gemini key stays in the backend.
2. `agent.py` loads the saved chat and connects to `/mcp` as that user. `tools.py` turns the eight MCP tools into
   LangChain tools with the checks above.
3. `agent.py` runs the loop: Gemini asks for a tool, the tool runs, and the result goes back to Gemini, until it answers
   with text.
4. Each piece of text and each tool call is streamed to the page as it happens, and the turn is saved in `chat_turns`.

The loop uses `langchain-core` and `langchain-google-genai`. It does not use LangGraph. The full `langchain` package is
left out because it installs LangGraph.

Scripts can call `POST /api/chat` with a bearer token and `{"message": "..."}`. The last event has the model, time,
number of tool calls and tokens used.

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

The tests start the real server and call it through the official MCP client. They wipe the database they are given,
and its name must contain `test`.

```sh
pip install -r requirements-dev.txt
set TEST_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/twiggy_test   # macOS and Linux: export
python -m pytest
```

Genie's tests use a scripted model in place of Gemini, so they need no key.
