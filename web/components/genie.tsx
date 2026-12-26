"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { addEvent, askGenie } from "@/lib/chat";
import { api } from "@/lib/client";
import type { Cart, Me, Message, Order, OrderPreview } from "@/lib/types";
import { Logo } from "./logo";
import { PreviewCard } from "./preview-card";
import { SidePanel } from "./side-panel";
import { ToolStep } from "./tool-step";

const STARTERS = ["Something spicy under ₹300, within 45 minutes", "Biryani for two", "A mild dinner under ₹350"];
const YES = "Yes, place the order";

/** The preview still matches the cart, so it can be ordered. */
const sameItems = (a: Cart, b: Cart | null) =>
  JSON.stringify(a.items.map((i) => [i.dish_id, i.quantity])) === JSON.stringify(b?.items.map((i) => [i.dish_id, i.quantity]));

export function Genie({ me }: { me: Me }) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [cart, setCart] = useState<Cart | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [panelError, setPanelError] = useState("");
  const [panelBusy, setPanelBusy] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);

  // The chat is saved by the backend. Load it when the page opens.
  useEffect(() => {
    api<Message[]>("/api/twiggy/chat")
      .then(setMessages)
      .catch((cause: Error) => setError(cause.message))
      .finally(() => setLoaded(true));
  }, []);

  const refresh = useCallback(async () => {
    try {
      const [nextCart, orders] = await Promise.all([api<Cart>("/api/twiggy/cart"), api<Order[]>("/api/twiggy/orders")]);
      setCart(nextCart);
      setOrder(orders[0] ?? null);
      setPanelError("");
    } catch (cause) {
      setPanelError((cause as Error).message);
    }
  }, []);

  // The cart follows each tool call as it finishes, not just the end of the reply.
  const finishedCalls = messages.flatMap((m) => m.parts).filter((p) => p.type === "tool" && p.result).length;
  useEffect(() => void refresh(), [finishedCalls, refresh]);
  const onTheWay = order !== null && order.status !== "DELIVERED" && order.status !== "CANCELLED";
  useEffect(() => {
    if (!onTheWay) return;
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, [onTheWay, refresh]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages]);

  const send = async (text: string) => {
    // Wait for the saved chat: if it arrived after this message was sent, it would overwrite it.
    if (!text.trim() || working || !loaded) return;
    setDraft("");
    setError("");
    setWorking(true);
    // Show the user's message, and an empty reply that fills up as events arrive.
    setMessages((old) => [...old, { role: "user", parts: [{ type: "text", text: text.trim() }] }, { role: "assistant", parts: [] }]);
    try {
      await askGenie(text.trim(), (event) => setMessages((old) => [...old.slice(0, -1), addEvent(old.at(-1)!, event)]));
    } catch (cause) {
      setError((cause as Error).message);
    }
    setWorking(false);
  };

  const newChat = async () => {
    try {
      await api("/api/twiggy/chat", "DELETE");
      setMessages([]);
      setError("");
    } catch (cause) {
      setError((cause as Error).message);
    }
  };

  const change = async (request: () => Promise<unknown>) => {
    setPanelBusy(true);
    try {
      await request();
      await refresh();
    } catch (cause) {
      setPanelError((cause as Error).message);
    }
    setPanelBusy(false);
  };

  const logOut = async () => {
    await api("/api/auth/logout", "POST").catch(() => {});
    window.location.assign("/login");
  };

  const count = cart?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center justify-between gap-3 bg-leaf px-4 py-3 text-white sm:px-6">
        <Logo />
        <nav className="flex items-center gap-4 text-sm font-medium">
          {messages.length > 0 && <button className="cursor-pointer hover:underline" disabled={working} onClick={newChat}>New chat</button>}
          <Link className="hover:underline" href="/profile">Profile</Link>
          <button className="hidden cursor-pointer hover:underline sm:block" onClick={logOut}>Log out</button>
          <button className="cursor-pointer rounded-lg bg-lime px-3 py-1.5 text-leaf lg:hidden" aria-expanded={panelOpen} onClick={() => setPanelOpen(!panelOpen)}>
            {panelOpen ? "Chat" : `Cart${count ? ` ${count}` : ""}`}
          </button>
        </nav>
      </header>

      <div className="flex min-h-0 flex-1">
        <main className={`min-w-0 flex-1 flex-col ${panelOpen ? "hidden lg:flex" : "flex"}`}>
          <div className="flex-1 overflow-y-auto px-4 sm:px-6">
            <div className="mx-auto max-w-2xl space-y-6 py-6" aria-live="polite">
              {loaded && messages.length === 0 && (
                <div className="pt-[12vh]">
                  <h1 className="font-display text-4xl font-bold tracking-tight text-balance">What do you feel like eating, {me.name.split(" ")[0]}?</h1>
                  <p className="mt-3 max-w-prose text-quiet">
                    Genie picks the food, checks it against your diet and allergies, and asks before ordering.
                  </p>
                  <div className="mt-6 flex flex-col items-start gap-2">
                    {STARTERS.map((text) => <button key={text} className="button-quiet text-left" onClick={() => send(text)}>{text}</button>)}
                  </div>
                </div>
              )}
              {messages.map((message, index) => {
                const last = index === messages.length - 1;
                return message.role === "user" ? (
                  <p key={index} className="ml-auto w-fit max-w-[85%] rounded-xl bg-leaf-soft px-4 py-2.5 whitespace-pre-wrap">
                    {message.parts.map((p) => (p.type === "text" ? p.text : "")).join("")}
                  </p>
                ) : (
                  <div key={index} className="space-y-3">
                    {message.parts.map((part, i) => {
                      if (part.type === "text") {
                        return part.text.trim() ? (
                          <div key={i} className="reply leading-relaxed"><Markdown disallowedElements={["img"]}>{part.text}</Markdown></div>
                        ) : null;
                      }
                      const preview = part.name === "preview_order" && part.result?.ok
                        ? (part.result.data as OrderPreview) : undefined;
                      const newest = !message.parts.slice(i + 1).some((p) => p.type === "tool" && p.name === "preview_order");
                      const orderable = last && newest && !working && preview && sameItems(preview.cart, cart);
                      return (
                        <div key={i} className="space-y-3">
                          <ToolStep part={part} active={last && working} />
                          {preview && newest && (
                            <PreviewCard preview={preview} onYes={orderable ? () => send(YES) : undefined} onChange={() => input.current?.focus()} />
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
              {working && messages.at(-1)?.parts.length === 0 && <p className="working text-sm text-quiet">Genie is thinking</p>}
              {error && <p role="alert" className="rounded-lg bg-alarm-soft px-3 py-2 text-alarm">{error}</p>}
              <div ref={end} />
            </div>
          </div>
          <form
            className="border-t border-line bg-card px-4 py-3 sm:px-6"
            onSubmit={(event) => {
              event.preventDefault();
              send(draft);
            }}
          >
            <div className="mx-auto flex max-w-2xl items-end gap-2">
              <textarea
                ref={input} className="field max-h-32 resize-none field-sizing-content" rows={1} maxLength={1000} value={draft}
                aria-label="Message Genie" placeholder="Paneer tikka, not too spicy"
                onChange={(event) => setDraft(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) {
                    event.preventDefault();
                    send(draft);
                  }
                }}
              />
              <button className="button" disabled={working || !loaded || !draft.trim()}>Send</button>
            </div>
          </form>
        </main>
        <aside className={`w-full overflow-y-auto border-line p-5 lg:block lg:w-88 lg:border-l ${panelOpen ? "block" : "hidden"}`}>
          <SidePanel
            cart={cart} order={order} error={panelError} busy={panelBusy || working}
            onQuantity={(dish_id, quantity) => change(() => api("/api/twiggy/cart/items", "POST", { dish_id, quantity, mode: "set" }))}
            onCancel={(id) => change(() => api(`/api/twiggy/orders/${id}/cancel`, "POST"))}
          />
          <button className="mt-8 cursor-pointer font-medium underline sm:hidden" onClick={logOut}>Log out</button>
        </aside>
      </div>
    </div>
  );
}
