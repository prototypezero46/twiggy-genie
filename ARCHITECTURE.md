# Architecture

How Twiggy Genie is built, how its data is stored, and what we gave up for what we gained. To run it, see the
[README](README.md).

## The big picture

There are two programs: a **website** (Next.js) and a **backend** (Python, FastAPI). The backend holds the REST API, the MCP
server and the Genie agent, and it is the only part that talks to the database and to Gemini.

```mermaid
flowchart TB
    person["Person in a browser"]
    assistant["Another assistant<br/>Cursor, MCP Inspector"]
    subgraph vercel1["Vercel: website"]
        web["Next.js<br/>chat, cart, login, profile"]
    end
    subgraph vercel2["Vercel: backend, one FastAPI app"]
        rest["REST API<br/>/api"]
        genie["Genie agent, LangChain<br/>POST /api/chat"]
        mcp["MCP server, 8 tools<br/>/mcp"]
        core["Shared rules and logic<br/>guardrails, cart, orders, catalog"]
    end
    gemini["Gemini"]
    db[("Postgres on Neon")]

    person --> web
    web -- "bearer token" --> rest
    web -- "chat messages" --> genie
    assistant -- "bearer token" --> mcp
    genie <--> gemini
    genie -- "same token" --> mcp
    rest --> core
    mcp --> core
    core --> db
    genie -- "saved chats" --> db
```

The important part is the box called **shared rules and logic**. The REST API and the MCP server both call it, so neither can
skip a safety rule. Genie has no private way to order food. It uses the same MCP tools as any other assistant.

| Folder or file | Job |
| --- | --- |
| `backend/app/main.py` | The REST endpoints, and starting the app |
| `backend/app/mcp_server.py` | The eight MCP tools |
| `backend/app/auth.py`, `users.py` | Sign-up, login, bearer tokens, profiles |
| `backend/app/catalog.py`, `geo.py` | Search, menus, distance and arrival time |
| `backend/app/guardrails.py` | Allergen and diet checks |
| `backend/app/cart.py`, `orders.py` | Carts, confirmation ids, orders, the simulator |
| `backend/app/genie/` | The agent: the loop, the prompt, and checks only a chat can make |
| `backend/evals/` | Runs the 40 sample requests and scores them |
| `web/` | The website. It shows things and passes requests on. It has no ordering rules of its own |

## What happens when you send a message

```mermaid
sequenceDiagram
    actor U as User
    participant W as Website
    participant G as Genie (agent.py)
    participant M as Gemini
    participant T as MCP tools
    U->>W: "a dessert under 150"
    W->>G: POST /api/chat with the user's token
    loop until Gemini answers with text only
        G->>M: chat so far, and the list of tools
        M-->>G: "call search_restaurants"
        G->>T: the call, after Genie's own checks
        T-->>G: result, or a refusal with the reason
    end
    G-->>W: text and tool steps, streamed as they happen
    W-->>U: a preview and "Shall I place it?"
    U->>W: "yes"
    W->>G: POST /api/chat
    G->>G: is this a plain yes to the last preview?
    G->>M: chat so far, with the "yes"
    M-->>G: "call place_order" with the confirmation id
    G->>T: place_order
    T-->>U: order placed
```

1. The browser sends the message to the Next.js server, which adds the user's token. The token is in a cookie that page
   scripts can't read, and the Gemini key stays in the backend.
2. `agent.py` loads the saved chat and connects to `/mcp` as that user. `tools.py` turns the eight MCP tools into LangChain
   tools with extra checks.
3. `agent.py` runs the loop: Gemini asks for a tool, the tool runs, and the result goes back to Gemini, until it answers
   with text. It stops after 12 steps.
4. Each piece of text and each tool call is streamed to the page (server-sent events), and the turn is saved in
   `chat_turns`.

**Clicking instead of typing.** A search opens into a list of restaurants, and **Choose** puts that dish in the cart in place
of the current one. `choice.py` does this with the same guarded tools and without Gemini, because the click already says
exactly what is wanted. **Change it** on the order preview opens the same list. If the chat has no search results,
`GET /api/chats/{id}/options` finds dishes to offer. The order still needs a yes.

## Where the safety rules are

| Rule | Where | How |
| --- | --- | --- |
| Saved allergens and diet | `guardrails.py` | Checked when adding to the cart, at preview, and when ordering |
| No order without a preview | `orders.py` | `place_order` needs a confirmation id that belongs to this user, is unused, is under 10 minutes old, and matches the cart, prices and address |
| Second yes above ₹2,000 | `orders.py` | The first call orders nothing and returns a second id |
| No double orders | `schema.sql` | `orders.confirmation_id` is unique, so one id can never make two orders |
| A real yes in the chat | `genie/consent.py` | The message must be a plain yes, sent right after the preview |
| "No peanuts" said in the chat | `genie/limits.py`, `tools.py` | Added to every search, and checked at add and preview |
| Hidden instructions in the dataset | `catalog.py` | Restaurant descriptions are never sent to any assistant |

The first four rows and the last one protect every client. The other two need to see the chat, so they only work in Genie.

## Data model

```mermaid
erDiagram
    restaurants ||--|{ dishes : "has"
    users ||--o{ tokens : "logs in with"
    users ||--o| carts : "has one"
    carts ||--o{ cart_items : "holds"
    dishes ||--o{ cart_items : "is in"
    users ||--o{ confirmations : "gets from preview"
    confirmations ||--o| orders : "allows one"
    users ||--o{ orders : "places"
    restaurants ||--o{ orders : "receives"
    orders ||--|{ order_items : "contains"
    orders ||--|{ order_events : "status history"
    users ||--o{ chat_turns : "chats"

    restaurants {
        text id PK
        text city
        text cuisine
        float rating
        bool is_open
        float lat
        float lng
    }
    dishes {
        text id PK
        text restaurant_id FK
        text veg_type
        bool jain_friendly
        text_array allergens
        int spice_level
        int price
        int prep_minutes
    }
    users {
        text id PK
        text email UK
        text password_hash
        text city
        text address
        text diet
        text_array allergens
        int budget
    }
    tokens {
        text token_hash PK
        text user_id FK
        timestamp expires_at
    }
    carts {
        text user_id PK
    }
    cart_items {
        text user_id PK
        text dish_id PK
        int quantity
    }
    confirmations {
        text id PK
        text user_id FK
        text fingerprint
        int stage
        timestamp expires_at
        timestamp used_at
    }
    orders {
        text id PK
        text user_id FK
        text restaurant_id FK
        text confirmation_id UK
        text status
        int total
        timestamp placed_at
    }
    order_items {
        text order_id PK
        text dish_id PK
        text name
        int price
        int quantity
    }
    order_events {
        text order_id PK
        text status PK
        timestamp at
    }
    chat_turns {
        int id PK
        text user_id FK
        text chat_id
        json messages
    }
```

This shows the main columns. All of them are in [`schema.sql`](backend/app/schema.sql).

- **Passwords and tokens are not stored as they are.** Passwords are hashed with Argon2 and tokens with SHA-256, so a copy
  of the database does not show them.
- **`confirmations.fingerprint`** is a hash of the dishes, quantities, prices and address the user saw. If any of them
  changes, the id stops working. `stage` is 1 for the first yes and 2 for the second.
- **`order_items` copies the name and price.** An old order stays the same even if the menu changes.
- **`chat_turns`** has one row for each message and everything Genie did to answer it. `chat_id` says which chat it is in.
  The cart belongs to the user, so all of a user's chats share it.
- The dataset's ids (`R001`, `D0001`) are kept.

**An order's life:** `PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`. It can be `CANCELLED` until
cooking starts. Ten simulated minutes pass in one real minute (`SIM_SPEED`), so that leaves about 30 seconds to cancel.

## Trade-offs

| We chose | Instead of | What we gained | What we gave up |
| --- | --- | --- | --- |
| Safety rules in code | Rules in the prompt only | Gemini can't break them, even by mistake | More code. Some real yeses are not recognised, so Genie asks again |
| One backend app for the API, MCP and agent | Three separate services | Simple to run and deploy, and one copy of the rules | They can't be scaled separately |
| A hand-written loop with LangChain | LangGraph or a ready-made agent | About 20 lines that can be read and explained | We handle errors and step limits ourselves |
| Genie calls its own MCP server | Calling the Python functions directly | Genie uses exactly what other assistants use, so both are tested | A little extra work for each call |
| A small Gemini model (`gemini-3.5-flash-lite`) | A larger model | Fast and cheap: median 2.4 s a reply, about $0.01 a request | Sometimes it forgets a price limit or answers in the wrong language |
| Order status worked out from the time | Only a background job | Works on Vercel, which pauses the server | Status is saved only when someone looks |
| The page asks for order status every 4 seconds | Pushing updates with SSE or WebSocket | Simple, and survives a pause | Up to 4 seconds late, and more requests |
| Filtering dishes in Python | Doing it all in SQL | One place for the allergen rules, easy to test | Reads a whole city's menu for each search. Fine for 3,000 dishes, not for millions |
| Free plans (Vercel, Neon, Gemini) | Paid hosting | Costs nothing | A slow first request after a quiet time, and 500 Gemini calls a day |

### Smaller choices

- **Arrival time** is the slowest dish's `prep_minutes` plus travel: straight-line distance × 1.3 for roads, at 25 km/h.
- **Location:** test users, and users who send no coordinates, are placed at their city's centre.
- **Open or closed** follows `is_open`. `open_hours` is shown but not enforced, so tests behave the same at any hour.
- **Budget** is a preference. Going over it gives a warning and does not block the order.
- **Fees:** there are none, so the total is the sum of the dishes.
- **Unknown allergens:** the dataset covers dairy, egg, gluten, peanut, shellfish, soy and tree_nut. Any other allergen is
  matched against dish names only, and the preview warns about it.
- **LangChain:** only `langchain-core` and `langchain-google-genai` are used, because the full `langchain` package installs
  LangGraph.

### Living with a host that pauses

Vercel pauses the backend when nobody is using it, and may run several copies when many people are.

- The simulator's background loop is off on Vercel, where a pause could stop it halfway through a query. It runs everywhere
  else.
- After a quiet minute the backend opens new database connections (`FreshConnections` in `db.py`), because the old ones may
  have died during the pause.
- Genie hands its MCP requests straight to the app it is part of, so it doesn't need to know its own public address.
- "Genie is still answering your last message" is remembered in one copy's memory only. With two copies, two messages sent
  at the same moment could both run. The order rules are in the database, so this can't cause a double order.

## What we would do next

1. Enforce price limits said in the chat in code, as allergens already are. This caused the one failed eval.
2. Report an order as placed even if Gemini fails straight after it.
3. Push order updates into the chat instead of asking every 4 seconds.
4. Remember a user's usual orders.
