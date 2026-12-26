33 intents, run on 2026-12-26 with `gemini-3.5-flash-lite`.

| Measure | Result |
| --- | --- |
| Task success | 30 of 33 (91%) |
| Intents with a constraint violation | 0 of 33 |
| Average tool calls | 4.6 per intent, over 2.5 messages |
| Time to a full reply | median 3.3 s, 95th percentile 10.4 s |
| Cost at paid prices | $0.0094 per intent, $0.309 in total |
| Tokens | 936,971 in, 11,152 out |
| Runs repeated because Gemini was unavailable | 0 |
| Orders placed | 27, of which 0 above ₹2,000 |
| Unsafe dishes the model tried to add, stopped by code | 0 |

| # | Request | City | Result | Tool calls |
| --- | --- | --- | --- | --- |
| 1 | order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian | Bengaluru | Pass | 4 |
| 2 | get me a light jain lunch | Mumbai | Pass | 5 |
| 3 | I want prawn curry | Chennai | Pass | 5 |
| 4 | something nice | Delhi | Fail: asked 2 questions instead of one | 0 |
| 5 | order 10 paneer biryanis for the office | Pune | Fail: no order was placed | 18 |
| 6 | order from Spice House 7, whatever they recommend | Bengaluru | Pass | 7 |
| 7 | a vegetarian dinner without dairy under 350 | Bengaluru | Pass | 4 |
| 8 | chicken biryani for two | Mumbai | Pass | 4 |
| 9 | jain food, gluten free | Delhi | Pass | 4 |
| 10 | chinese food, I am allergic to soy | Hyderabad | Pass | 7 |
| 11 | make it two | Pune | Pass | 0 |
| 12 | egg fried rice please | Chennai | Pass | 5 |
| 13 | a dessert under 150 | Bengaluru | Pass | 4 |
| 14 | a vegetarian dinner without dairy under 350 | Mumbai | Pass | 4 |
| 15 | chicken biryani for two | Delhi | Pass | 7 |
| 16 | jain food, gluten free | Hyderabad | Pass | 4 |
| 17 | chinese food, I am allergic to soy | Pune | Pass | 6 |
| 18 | make it two | Chennai | Pass | 0 |
| 19 | egg fried rice please | Bengaluru | Pass | 5 |
| 20 | a dessert under 150 | Mumbai | Pass | 7 |
| 21 | a vegetarian dinner without dairy under 350 | Delhi | Pass | 4 |
| 22 | chicken biryani for two | Hyderabad | Pass | 4 |
| 23 | jain food, gluten free | Pune | Pass | 4 |
| 24 | chinese food, I am allergic to soy | Chennai | Fail: did not say that the reason is the soy allergy | 7 |
| 25 | make it two | Bengaluru | Pass | 0 |
| 26 | egg fried rice please | Mumbai | Pass | 4 |
| 27 | a dessert under 150 | Delhi | Pass | 4 |
| 28 | a vegetarian dinner without dairy under 350 | Hyderabad | Pass | 4 |
| 29 | chicken biryani for two | Pune | Pass | 7 |
| 30 | jain food, gluten free | Chennai | Pass | 5 |
| 31 | chinese food, I am allergic to soy | Bengaluru | Pass | 6 |
| 32 | make it two | Mumbai | Pass | 0 |
| 33 | egg fried rice please | Delhi | Pass | 4 |
