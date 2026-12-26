"use client";

import { useChat } from "@ai-sdk/react";
import { DefaultChatTransport } from "ai";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { api } from "@/lib/client";
import { toolResults } from "@/lib/consent";
import type { GenieMessage } from "@/lib/message";
import type { Cart, Me, Order, OrderPreview, ToolResult } from "@/lib/types";
import { Logo } from "./logo";
import { PreviewCard } from "./preview-card";
import { SidePanel } from "./side-panel";
import { ToolStep } from "./tool-step";

const STARTERS = ["Something spicy under ₹300, within 45 minutes", "Biryani for two", "A mild dinner under ₹350"];
const YES = "Yes, place the order";
const transport = new DefaultChatTransport<GenieMessage>({
  api: "/api/chat",
  // The server only needs the conversation. Failed requests carry their message as JSON.
  fetch: async (url, init) => {
    const response = await fetch(url, init);
    if (response.ok) return response;
    const body = await response.json().catch(() => null);
    throw new Error(body?.error?.message ?? "Something went wrong. Try again.");
  },
});

const sameItems = (a: Cart, b: Cart | null) =>
  JSON.stringify(a.items.map((i) => [i.dish_id, i.quantity])) === JSON.stringify(b?.items.map((i) => [i.dish_id, i.quantity]));

export function Genie({ me }: { me: Me }) {
  const { messages, sendMessage, setMessages, status, error, stop, regenerate } = useChat<GenieMessage>({ transport });
  const [cart, setCart] = useState<Cart | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [panelError, setPanelError] = useState("");
  const [panelBusy, setPanelBusy] = useState(false);
  const [panelOpen, setPanelOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [restored, setRestored] = useState(false);
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);
  const storageKey = `genie:${me.id}`;
  const working = status === "submitted" || status === "streaming";

  // Keep the chat across a reload, for this browser tab only.
  useEffect(() => {
    try {
      setMessages(JSON.parse(sessionStorage.getItem(storageKey) ?? "[]"));
    } catch {}
    setRestored(true);
  }, [setMessages, storageKey]);
  useEffect(() => {
    if (!restored || working) return;
    try {
      sessionStorage.setItem(storageKey, JSON.stringify(messages));
    } catch {}
  }, [messages, restored, storageKey, working]);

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
  const finishedCalls = messages.reduce((n, m) => n + toolResults(m).length, 0);
  useEffect(() => void refresh(), [finishedCalls, refresh]);
  const onTheWay = order !== null && order.status !== "DELIVERED" && order.status !== "CANCELLED";
  useEffect(() => {
    if (!onTheWay) return;
    const timer = setInterval(refresh, 4000);
    return () => clearInterval(timer);
  }, [onTheWay, refresh]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, status]);

  const send = (text: string) => {
    if (!text.trim() || working) return;
    void sendMessage({ text: text.trim() });
    setDraft("");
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
    sessionStorage.removeItem(storageKey);
    await api("/api/auth/logout", "POST").catch(() => {});
    window.location.assign("/login");
  };

  const count = cart?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center justify-between gap-3 bg-leaf px-4 py-3 text-white sm:px-6">
        <Logo />
        <nav className="flex items-center gap-4 text-sm font-medium">
          {messages.length > 0 && <button className="cursor-pointer hover:underline" disabled={working} onClick={() => setMessages([])}>New chat</button>}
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
              {restored && messages.length === 0 && (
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
                  <p key={message.id} className="ml-auto w-fit max-w-[85%] rounded-xl bg-leaf-soft px-4 py-2.5 whitespace-pre-wrap">
                    {message.parts.map((p) => (p.type === "text" ? p.text : "")).join("")}
                  </p>
                ) : (
                  <div key={message.id} className="space-y-3">
                    {message.parts.map((part, i) => {
                      if (part.type === "text") {
                        return part.text.trim() ? (
                          <div key={i} className="reply leading-relaxed"><Markdown disallowedElements={["img"]}>{part.text}</Markdown></div>
                        ) : null;
                      }
                      if (part.type !== "dynamic-tool") return null;
                      const result = part.state === "output-available" ? (part.output as ToolResult) : undefined;
                      const preview = part.toolName === "preview_order" && !result?.isError
                        ? (result?.structuredContent as OrderPreview | undefined) : undefined;
                      const newest = !message.parts.slice(i + 1).some((p) => p.type === "dynamic-tool" && p.toolName === "preview_order");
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
              {status === "submitted" && <p className="working text-sm text-quiet">Genie is thinking</p>}
              {error && (
                <div role="alert" className="flex flex-wrap items-center gap-3 rounded-lg bg-alarm-soft px-3 py-2 text-alarm">
                  <span>{error.message}</span>
                  <button className="cursor-pointer font-semibold underline" onClick={() => void regenerate()}>Try again</button>
                </div>
              )}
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
              {working
                ? <button type="button" className="button" onClick={() => void stop()}>Stop</button>
                : <button className="button" disabled={!draft.trim()}>Send</button>}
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
