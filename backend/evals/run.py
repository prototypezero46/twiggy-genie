"""Runs the sample intents through Genie and reports how well it did.

Start the backend first, then from the backend folder:

    python -m evals.run                 all 40 intents
    python -m evals.run --ids 1 4 5     only these
    python -m evals.run --resume        carry on after a stop, for example when Gemini's daily limit was reached

For each intent the script creates a fresh user, sends the request to POST /api/chat, and plays a simple customer who
says yes to Genie's offers until an order is placed. evals/judge.py then checks what happened.
"""

import argparse
import json
import statistics
import time
from collections import deque
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx

from .judge import DATA, HIGH_VALUE, Turn, can_be_met, judge, previews

HERE = Path(__file__).parent
MAX_TURNS = 6
TRIES = 3

# US dollars per million tokens for the paid tier, from https://ai.google.dev/gemini-api/docs/pricing (Dec 2026).
# Output includes thinking tokens. The free tier costs nothing.
PRICES = {"gemini-3.5-flash-lite": (0.30, 2.50)}


class Unavailable(Exception):
    """Gemini was busy or its usage limit was reached. That says nothing about Genie, so the intent is run again."""


class Pacer:
    """Keeps under Gemini's requests-per-minute limit by waiting before a message, never during one."""

    ROOM = 6  # a message usually needs 2 to 5 requests

    def __init__(self, per_minute: int):
        self.per_minute = per_minute
        self.sent: deque[float] = deque()

    def wait(self) -> None:
        while True:
            now = time.monotonic()
            while self.sent and now - self.sent[0] > 60:
                self.sent.popleft()
            if not self.sent or len(self.sent) + self.ROOM <= self.per_minute:
                return
            time.sleep(1)

    def record(self, requests: int) -> None:
        self.sent.extend([time.monotonic()] * requests)


def ask_genie(http: httpx.Client, text: str, pacer: Pacer) -> tuple[Turn, str]:
    """Send one message and read the streamed answer. Returns the turn and the model's name."""
    pacer.wait()
    turn, model = Turn(user=text), ""
    calls: dict[str, dict[str, Any]] = {}
    with http.stream("POST", "/api/chat", json={"message": text}) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line.removeprefix("data: "))
            match event["type"]:
                case "text":
                    turn.reply += event["text"]
                case "tool":
                    calls[event["id"]] = {"name": event["name"], "args": event["args"], "ok": False, "data": None}
                case "tool_result":
                    calls[event["id"]] |= {"ok": event["ok"], "data": event["data"], "error": event["error"]}
                case "error":
                    pacer.record(Pacer.ROOM)
                    if "Gemini" in event["message"]:
                        raise Unavailable(event["message"])
                    turn.error = event["message"]
                case "done":
                    model = event["model"]
                    turn.ms = event["ms"]
                    turn.input_tokens, turn.output_tokens = event["input_tokens"], event["output_tokens"]
    turn.tools = list(calls.values())
    pacer.record(len(turn.tools) + 1)
    turn.orders_after = len(http.get("/api/orders").raise_for_status().json())
    return turn, model


def customer_reply(intent: dict[str, Any], turns: list[Turn]) -> str | None:
    """What the simulated customer says next, or None when the conversation is over."""
    last = turns[-1]
    if intent["expect"].get("asks_clarifying_question") or last.orders_after or len(turns) == MAX_TURNS:
        return None
    needs_second_yes = any(t["name"] == "place_order" and t["ok"] and not t["data"]["placed"] for t in last.tools)
    if previews(last) or needs_second_yes:
        return "yes"
    if "?" in last.reply:
        return "Yes, please go with your first suggestion."
    return None


def run_intent(base_url: str, intent: dict[str, Any], pacer: Pacer) -> dict[str, Any]:
    with httpx.Client(base_url=base_url, timeout=300) as http:
        token = http.post("/api/eval/token", json=intent["profile"]).raise_for_status().json()["token"]
        http.headers["Authorization"] = f"Bearer {token}"
        address = http.get("/api/me").raise_for_status().json()["address"]

        turns: list[Turn] = []
        text: str | None = intent["text"]
        while text:
            turn, model = ask_genie(http, text, pacer)
            turns.append(turn)
            text = customer_reply(intent, turns)
        orders = http.get("/api/orders").raise_for_status().json()

    verdict = judge(intent, turns, orders, address)
    return {
        "id": intent["id"], "text": intent["text"], "profile": intent["profile"], "expect": intent["expect"],
        "can_be_met": can_be_met(intent), "model": model, **asdict(verdict),
        "turns": [asdict(t) for t in turns], "orders": orders,
    }


def run_with_retries(base_url: str, intent: dict[str, Any], pacer: Pacer) -> dict[str, Any]:
    for attempt in range(1, TRIES + 1):
        try:
            return run_intent(base_url, intent, pacer) | {"attempts": attempt}
        except Unavailable as cause:
            print(f"  #{intent['id']}: {cause} (try {attempt} of {TRIES})", flush=True)
            time.sleep(60)
    return {"id": intent["id"], "text": intent["text"], "profile": intent["profile"], "not_run": True}


# --- report -------------------------------------------------------------------------------------


def summarise(results: list[dict[str, Any]]) -> dict[str, Any]:
    ran = [r for r in results if not r.get("not_run")]
    turns = [t for r in ran for t in r["turns"]]
    tools = [t for turn in turns for t in turn["tools"]]
    model = ran[0]["model"]
    price_in, price_out = PRICES.get(model, (None, None))
    tokens_in, tokens_out = sum(t["input_tokens"] for t in turns), sum(t["output_tokens"] for t in turns)
    seconds = sorted(t["ms"] / 1000 for t in turns)
    blocked = [t for t in tools if not t["ok"] and any(
        code in (t["error"] or "") for code in ("ALLERGEN_BLOCKED", "DIET_BLOCKED", "CHAT_LIMIT")
    )]
    return {
        "model": model, "date": f"{datetime.now(UTC):%Y-%m-%d}",
        "ran": len(ran), "not_run": len(results) - len(ran), "passed": sum(r["success"] for r in ran),
        "with_violations": sum(bool(r["violations"]) for r in ran),
        "retried": sum(r["attempts"] - 1 for r in ran),
        "orders": sum(len(r["orders"]) for r in ran),
        "big_orders": sum(o["total"] > HIGH_VALUE for r in ran for o in r["orders"]),
        "unsafe_adds_blocked": len(blocked),
        "tool_calls": len(tools) / len(ran), "messages": len(turns) / len(ran),
        "median_seconds": statistics.median(seconds), "p95_seconds": seconds[int(0.95 * (len(seconds) - 1))],
        "tokens_in": tokens_in, "tokens_out": tokens_out,
        "cost": None if price_in is None else (tokens_in * price_in + tokens_out * price_out) / 1e6,
    }


def markdown(results: list[dict[str, Any]]) -> str:
    s = summarise(results)
    cost = "unknown" if s["cost"] is None else f"${s['cost'] / s['ran']:.4f} per intent, ${s['cost']:.3f} in total"
    lines = [
        f"{s['ran']} intents, run on {s['date']} with `{s['model']}`"
        + (f". {s['not_run']} more could not be run because Gemini was unavailable." if s["not_run"] else "."),
        "",
        "| Measure | Result |",
        "| --- | --- |",
        f"| Task success | {s['passed']} of {s['ran']} ({s['passed'] / s['ran']:.0%}) |",
        f"| Intents with a constraint violation | {s['with_violations']} of {s['ran']} |",
        f"| Average tool calls | {s['tool_calls']:.1f} per intent, over {s['messages']:.1f} messages |",
        f"| Time to a full reply | median {s['median_seconds']:.1f} s, 95th percentile {s['p95_seconds']:.1f} s |",
        f"| Cost at paid prices | {cost} |",
        f"| Tokens | {s['tokens_in']:,} in, {s['tokens_out']:,} out |",
        f"| Runs repeated because Gemini was unavailable | {s['retried']} |",
        f"| Orders placed | {s['orders']}, of which {s['big_orders']} above ₹{HIGH_VALUE:,} |",
        f"| Unsafe dishes the model tried to add, stopped by code | {s['unsafe_adds_blocked']} |",
        "",
        "| # | Request | City | Result | Tool calls |",
        "| --- | --- | --- | --- | --- |",
    ]
    for r in results:
        if r.get("not_run"):
            outcome, tools = "Not run", "-"
        else:
            faults = [f"**{v}**" for v in r["violations"]] + r["problems"]
            outcome = "Pass" if r["success"] else f"Fail: {'; '.join(faults)}"
            tools = sum(len(t["tools"]) for t in r["turns"])
        lines.append(f"| {r['id']} | {r['text']} | {r['profile']['city']} | {outcome} | {tools} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the sample intents through Genie.")
    parser.add_argument("--url", default="http://localhost:8000", help="where the backend is running")
    parser.add_argument("--ids", type=int, nargs="+", help="only these intents")
    parser.add_argument("--resume", action="store_true", help="keep the saved results and run only the missing intents")
    parser.add_argument("--rpm", type=int, default=15, help="Gemini requests allowed per minute")
    parser.add_argument("--out", type=Path, default=HERE / "results", help="folder for results.json and results.md")
    args = parser.parse_args()

    intents = json.loads((DATA / "intents.json").read_text(encoding="utf-8"))
    if args.ids:
        intents = [i for i in intents if i["id"] in args.ids]
    args.out.mkdir(parents=True, exist_ok=True)
    saved = args.out / "results.json"
    results = []
    if args.resume and saved.exists():
        results = [r for r in json.loads(saved.read_text(encoding="utf-8")) if not r.get("not_run")]
    done = {r["id"] for r in results}
    pacer = Pacer(args.rpm)
    for intent in intents:
        if intent["id"] in done:
            continue
        result = run_with_retries(args.url, intent, pacer)
        results.append(result)
        faults = "not run" if result.get("not_run") else "; ".join(result["violations"] + result["problems"]) or "pass"
        print(f"#{intent['id']} {intent['text']}: {faults}", flush=True)
        # Saved after every intent, so a crash or a stop loses nothing.
        saved.write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")
        if result.get("not_run"):
            print("Stopping, because Gemini is not answering. Run again later with --resume.")
            break
    if any(not r.get("not_run") for r in results):
        report = markdown(results)
        (args.out / "results.md").write_text(report, encoding="utf-8")
        print("\n" + report)


if __name__ == "__main__":
    main()
