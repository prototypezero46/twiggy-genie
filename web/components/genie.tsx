"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import Markdown from "react-markdown";
import { addEvent, askGenie } from "@/lib/chat";
import { foldChoices, latestOptions } from "@/lib/choices";
import { api } from "@/lib/client";
import type { Cart, Chat, DishMatch, Me, Message, Order, OrderPreview, RestaurantMatch, SearchResult } from "@/lib/types";
import { ChatList } from "./chat-list";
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
  const [chats, setChats] = useState<Chat[]>([]);
  const [chatId, setChatId] = useState(() => crypto.randomUUID() as string);
  const [messages, setMessages] = useState<Message[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState("");
  const [cart, setCart] = useState<Cart | null>(null);
  const [order, setOrder] = useState<Order | null>(null);
  const [panelError, setPanelError] = useState("");
  const [panelBusy, setPanelBusy] = useState(false);
  /** What a small screen shows. A wide screen shows all three side by side. */
  const [view, setView] = useState<"chats" | "chat" | "cart">("chat");
  const [draft, setDraft] = useState("");
  const input = useRef<HTMLTextAreaElement>(null);
  const end = useRef<HTMLDivElement>(null);

  // The chats are saved by the backend. Continue the last one when the page opens.
  useEffect(() => {
    const open = async () => {
      const saved = await api<Chat[]>("/api/twiggy/chats");
      setChats(saved);
      if (!saved[0]) return;
      setMessages(await api<Message[]>(`/api/twiggy/chats/${saved[0].id}`));
      setChatId(saved[0].id);
    };
    open().catch((cause: Error) => setError(cause.message)).finally(() => setLoaded(true));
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

  const send = async (text: string, dishId?: string) => {
    // Wait for the saved chat: if it arrived after this message was sent, it would overwrite it.
    if (!text.trim() || working || !loaded) return;
    if (!dishId) setDraft("");
    setError("");
    setWorking(true);
    // Show the user's message, and an empty reply that fills up as events arrive.
    setMessages((old) => [...old, { role: "user", parts: [{ type: "text", text: text.trim() }] }, { role: "assistant", parts: [], choice: dishId !== undefined }]);
    try {
      await askGenie(chatId, text.trim(), (event) => setMessages((old) => [...old.slice(0, -1), addEvent(old.at(-1)!, event)]), dishId);
    } catch (cause) {
      setError((cause as Error).message);
    }
    setWorking(false);
    // A new chat joins the list after its first answer, and a continued one moves to the top.
    api<Chat[]>("/api/twiggy/chats").then(setChats).catch(() => {});
  };

  const choose = (dish: DishMatch, place: RestaurantMatch) => send(`I'd like ${dish.name} from ${place.name}`, dish.id);

  // A chat has no search results when the user named a restaurant, or came with a full cart. The backend finds some then.
  const getOptions = async () =>
    latestOptions(messages, cart) ?? (await api<SearchResult>(`/api/twiggy/chats/${chatId}/options`));

  const newChat = () => {
    setChatId(crypto.randomUUID());
    setMessages([]);
    setError("");
    setView("chat");
    input.current?.focus();
  };

  const openChat = async (id: string) => {
    setView("chat");
    if (id === chatId) return;
    // While `loaded` is false nothing can be sent and no other chat can be opened, so two chats never mix.
    setLoaded(false);
    setError("");
    try {
      setMessages(await api<Message[]>(`/api/twiggy/chats/${id}`));
      setChatId(id);
    } catch (cause) {
      setError((cause as Error).message);
    }
    setLoaded(true);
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

  const shown = foldChoices(messages);
  const count = cart?.items.reduce((n, i) => n + i.quantity, 0) ?? 0;

  return (
    <div className="flex h-dvh flex-col">
      <header className="flex items-center justify-between gap-3 bg-leaf px-4 py-3 text-white sm:px-6">
        <Logo />
        <nav className="flex items-center gap-4 text-sm font-medium whitespace-nowrap">
          <button className="cursor-pointer hover:underline lg:hidden" aria-expanded={view === "chats"} onClick={() => setView(view === "chats" ? "chat" : "chats")}>Chats</button>
          {messages.length > 0 && <button className="cursor-pointer hover:underline" disabled={working || !loaded} onClick={newChat}>New chat</button>}
          <Link className="hidden hover:underline sm:block" href="/profile">Profile</Link>
          <button className="hidden cursor-pointer hover:underline sm:block" onClick={logOut}>Log out</button>
          <button className="cursor-pointer rounded-lg bg-lime px-3 py-1.5 text-leaf lg:hidden" aria-expanded={view === "cart"} onClick={() => setView(view === "cart" ? "chat" : "cart")}>
            {view === "cart" ? "Chat" : `Cart${count ? ` ${count}` : ""}`}
          </button>
        </nav>
      </header>

      <div className="flex min-h-0 flex-1">
        <aside className={`w-full overflow-y-auto border-line p-5 lg:block lg:w-64 lg:border-r ${view === "chats" ? "block" : "hidden"}`}>
          <ChatList chats={chats} current={chatId} disabled={working || !loaded} onOpen={openChat} />
        </aside>
        <main className={`min-w-0 flex-1 flex-col ${view === "chat" ? "flex" : "hidden lg:flex"}`}>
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
              {shown.map((message, index) => {
                const last = index === shown.length - 1;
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
                      return (
                        <div key={i} className="space-y-3">
                          <ToolStep
                            part={part} active={last && working} cart={cart} busy={working || !loaded} onChoose={choose}
                          />
                          {preview && newest && (
                            <PreviewCard
                              preview={preview} cart={cart} getOptions={getOptions} busy={working || !loaded}
                              onYes={working || sameItems(preview.cart, cart) ? () => send(YES) : undefined}
                              onChoose={last && !message.parts.some((p) => p.type === "tool" && p.name === "place_order") ? choose : undefined}
                            />
                          )}
                        </div>
                      );
                    })}
                  </div>
                );
              })}
              {working && messages.at(-1)?.parts.length === 0 && <p className="working text-sm text-quiet">{messages.at(-1)?.choice ? "Updating your order" : "Genie is thinking"}</p>}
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
        <aside className={`w-full overflow-y-auto border-line p-5 lg:block lg:w-88 lg:border-l ${view === "cart" ? "block" : "hidden"}`}>
          <SidePanel
            cart={cart} order={order} error={panelError} busy={panelBusy || working}
            onQuantity={(dish_id, quantity) => change(() => api("/api/twiggy/cart/items", "POST", { dish_id, quantity, mode: "set" }))}
            onCancel={(id) => change(() => api(`/api/twiggy/orders/${id}/cancel`, "POST"))}
          />
          <div className="mt-8 flex gap-5 font-medium underline sm:hidden">
            <Link href="/profile">Profile</Link>
            <button className="cursor-pointer underline" onClick={logOut}>Log out</button>
          </div>
        </aside>
      </div>
    </div>
  );
}
