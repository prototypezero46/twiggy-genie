import type { UIMessage } from "ai";
import type { ToolResult } from "./types";

const YES = new Set(
  "yes yeah yep yup yess ya sure ok okay confirm confirmed proceed haan han haa ha ji हाँ हां जी".split(" "),
);
const YES_PHRASES = /\b(go ahead|do it|order it|place it|place (the|my|this) order|kar do|theek hai|thik hai)\b/;
const FILLER = new Set(
  ("please pls the my this that it order place now go ahead do for me genie thanks thank you all looks sounds good great " +
    "perfect fine and i again so just kar do karo theek thik hai de dena bhai").split(" "),
);

/**
 * Whether a message is a plain yes. Every word must be on the lists above, so "yes, but make it two" or
 * "yes to my office" is not a yes to the preview. When unsure this says no, and Genie asks again.
 */
export function isPlainYes(text: string): boolean {
  if (text.includes("?")) return false;
  const words = text.toLowerCase().match(/[\p{L}\p{M}\p{N}']+/gu) ?? [];
  if (!words.length || !words.every((w) => YES.has(w) || FILLER.has(w))) return false;
  return words.some((w) => YES.has(w)) || YES_PHRASES.test(words.join(" "));
}

export function messageText(message: UIMessage | undefined): string {
  return (message?.parts ?? []).map((p) => (p.type === "text" ? p.text : "")).join(" ").trim();
}

/** Finished tool calls in a message, oldest first. */
export function toolResults(message: UIMessage | undefined): { name: string; result: ToolResult }[] {
  return (message?.parts ?? []).flatMap((p) =>
    p.type === "dynamic-tool" && p.state === "output-available"
      ? [{ name: p.toolName, result: (p.output ?? {}) as ToolResult }]
      : [],
  );
}

/**
 * The confirmation id the user has just said yes to, or null.
 *
 * It must have been shown in the reply directly before their message, so a "yes" to some other question can't
 * place an order, and neither can a preview made in the same turn. The second id for orders above ₹2,000 follows
 * the same rule, which is what makes the user say yes twice.
 */
export function confirmedId(messages: UIMessage[]): string | null {
  const last = messages.at(-1);
  const reply = messages.at(-2);
  if (last?.role !== "user" || reply?.role !== "assistant" || !isPlainYes(messageText(last))) return null;
  let id: string | null = null;
  for (const { name, result } of toolResults(reply)) {
    const data = result.isError ? undefined : result.structuredContent;
    if (name === "preview_order" && data) id = String(data.confirmation_id);
    else if (name === "place_order" && data) id = data.second_confirmation_id ? String(data.second_confirmation_id) : null;
    else if (name === "add_to_cart" && data) id = null;
  }
  return id;
}
