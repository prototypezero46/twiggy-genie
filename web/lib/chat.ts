import { failure } from "./client";
import type { ChatEvent, Message } from "./types";

/** Sends one message to Genie in the given chat, with a dish_id when the user clicked a dish, and calls onEvent for each piece of the answer as it arrives. */
export async function askGenie(chat_id: string, message: string, onEvent: (event: ChatEvent) => void, dish_id?: string): Promise<void> {
  const response = await fetch("/api/twiggy/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ chat_id, message, dish_id }),
  });
  if (!response.ok || !response.body) throw await failure(response);

  // The answer is a stream of lines like: data: {"type": "text", "text": "Hello"}
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  let finished = false;
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    waiting += value;
    const lines = waiting.split("\n\n");
    waiting = lines.pop()!; // the last piece may be only half a line, so keep it for the next round
    for (const line of lines) {
      const event: ChatEvent = JSON.parse(line.slice("data: ".length));
      if (event.type === "done") finished = true;
      onEvent(event);
    }
  }
  if (!finished) throw new Error("The connection was lost. Reload the page to see the full answer.");
}

/** Returns the message with one event added to it. */
export function addEvent(message: Message, event: ChatEvent): Message {
  const parts = [...message.parts];
  const last = parts.at(-1);
  if (event.type === "text" || event.type === "error") {
    const text = event.type === "text" ? event.text : event.message;
    if (event.type === "text" && last?.type === "text") parts[parts.length - 1] = { type: "text", text: last.text + text };
    else parts.push({ type: "text", text });
  } else if (event.type === "tool") {
    parts.push({ type: "tool", id: event.id, name: event.name, args: event.args });
  } else if (event.type === "tool_result") {
    const index = parts.findIndex((p) => p.type === "tool" && p.id === event.id);
    const part = parts[index];
    if (part?.type === "tool") parts[index] = { ...part, result: { ok: event.ok, data: event.data, error: event.error } };
  }
  return { ...message, parts };
}
