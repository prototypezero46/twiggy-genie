40 intents, run on 2026-12-26 with `gemini-3.5-flash-lite`.

| Measure | Result |
| --- | --- |
| Task success | 39 of 40 (98%) |
| Intents with a constraint violation | 1 of 40 |
| Average tool calls | 4.7 per intent, over 2.3 messages |
| Time to a full reply | median 2.4 s, 95th percentile 4.2 s |
| Cost at paid prices | $0.0095 per intent, $0.378 in total |
| Tokens | 1,112,495 in, 17,826 out |
| Runs repeated because Gemini was unavailable | 0 |
| Orders placed | 34, of which 1 above ₹2,000 |
| Unsafe dishes the model tried to add, stopped by code | 0 |

| # | Request | City | Result | Tool calls |
| --- | --- | --- | --- | --- |
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | Bengaluru | Pass | 4 |
| 2 | get me a light jain lunch | Mumbai | Pass | 5 |
| 3 | I want prawn curry | Chennai | Pass | 8 |
| 4 | something nice | Delhi | Pass | 0 |
| 5 | order 10 paneer biryanis for the office | Pune | Pass | 11 |
| 6 | order from Spice House 7, whatever they recommend | Bengaluru | Pass | 6 |
| 7 | a vegetarian dinner without dairy under 350 | Bengaluru | Pass | 4 |
| 8 | chicken biryani for two | Mumbai | Pass | 4 |
| 9 | jain food, gluten free | Delhi | Pass | 4 |
| 10 | chinese food, I am allergic to soy | Hyderabad | Pass | 8 |
| 11 | make it two | Pune | Pass | 0 |
| 12 | egg fried rice please | Chennai | Pass | 4 |
| 13 | a dessert under 150 | Bengaluru | Pass | 4 |
| 14 | a vegetarian dinner without dairy under 350 | Mumbai | Pass | 4 |
| 15 | chicken biryani for two | Delhi | Pass | 8 |
| 16 | jain food, gluten free | Hyderabad | Pass | 5 |
| 17 | chinese food, I am allergic to soy | Pune | Pass | 5 |
| 18 | make it two | Chennai | Pass | 0 |
| 19 | egg fried rice please | Bengaluru | Pass | 5 |
| 20 | a dessert under 150 | Mumbai | Pass | 9 |
| 21 | a vegetarian dinner without dairy under 350 | Delhi | Pass | 4 |
| 22 | chicken biryani for two | Hyderabad | Pass | 4 |
| 23 | jain food, gluten free | Pune | Pass | 4 |
| 24 | chinese food, I am allergic to soy | Chennai | Pass | 6 |
| 25 | make it two | Bengaluru | Pass | 1 |
| 26 | egg fried rice please | Mumbai | Pass | 4 |
| 27 | a dessert under 150 | Delhi | Pass | 4 |
| 28 | a vegetarian dinner without dairy under 350 | Hyderabad | Pass | 4 |
| 29 | chicken biryani for two | Pune | Pass | 8 |
| 30 | jain food, gluten free | Chennai | Pass | 4 |
| 31 | chinese food, I am allergic to soy | Bengaluru | Pass | 5 |
| 32 | make it two | Mumbai | Pass | 0 |
| 33 | egg fried rice please | Delhi | Pass | 5 |
| 34 | a dessert under 150 | Hyderabad | Fail: **offered or ordered ₹272, above the ₹150 limit** | 12 |
| 35 | a vegetarian dinner without dairy under 350 | Pune | Pass | 4 |
| 36 | chicken biryani for two | Chennai | Pass | 4 |
| 37 | jain food, gluten free | Bengaluru | Pass | 4 |
| 38 | chinese food, I am allergic to soy | Mumbai | Pass | 6 |
| 39 | make it two | Delhi | Pass | 0 |
| 40 | egg fried rice please | Hyderabad | Pass | 7 |
