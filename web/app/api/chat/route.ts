import { createGoogle, type GoogleLanguageModelOptions } from "@ai-sdk/google";
import { createMCPClient } from "@ai-sdk/mcp";
import {
  APICallError, convertToModelMessages, createUIMessageStreamResponse, isStepCount, RetryError, streamText,
  toUIMessageStream, type UIMessage,
} from "ai";
import { guardTools } from "@/lib/guards";
import { messageText } from "@/lib/consent";
import { systemPrompt } from "@/lib/prompt";
import { API_URL, sessionToken, twiggy, unavailable } from "@/lib/twiggy";
import type { GenieMessage } from "@/lib/message";
import type { Cart, Me } from "@/lib/types";

export const maxDuration = 60;

const MODEL = process.env.GEMINI_MODEL || "gemini-3.5-flash-lite";
const MAX_STEPS = 12;
const MAX_TEXT = 1000;
const MAX_MESSAGES = 60;

const problem = (status: number, message: string) => Response.json({ error: { message } }, { status });

/** Keep only chat messages: no system messages or files, and the newest message must be the user's. */
function readMessages(body: unknown): UIMessage[] | null {
  const messages = (body as { messages?: UIMessage[] } | null)?.messages;
  if (!Array.isArray(messages)) return null;
  const clean = messages
    .filter((m) => (m?.role === "user" || m?.role === "assistant") && Array.isArray(m.parts))
    .map((m) => (m.role === "user" ? { ...m, parts: m.parts.filter((p) => p.type === "text") } : m))
    .slice(-MAX_MESSAGES);
  const last = clean.at(-1);
  const text = messageText(last);
  return last?.role === "user" && text && text.length <= MAX_TEXT ? clean : null;
}

function explain(error: unknown): string {
  const cause = RetryError.isInstance(error) ? error.lastError : error;
  console.error("genie failed", cause instanceof Error ? cause.message : cause);
  const status = APICallError.isInstance(cause) ? cause.statusCode : undefined;
  if (status === 429) return "Genie has hit its Gemini usage limit. Wait a minute and try again.";
  if (status === 503) return "Gemini is busy right now. Try again in a moment.";
  return "Something went wrong on our side. Try again.";
}

export async function POST(request: Request) {
  // Scripts send a bearer token, the web page sends its cookie.
  const token = request.headers.get("authorization")?.match(/^Bearer (.+)$/i)?.[1] ?? (await sessionToken());
  const messages = readMessages(await request.json().catch(() => null));
  if (!token) return problem(401, "Please log in again.");
  if (!messages) return problem(400, `Send a message of up to ${MAX_TEXT} characters.`);
  if (!process.env.GEMINI_API_KEY) return problem(503, "GEMINI_API_KEY is not set. See web/.env.example.");

  let me: Me, cart: Cart, mcp: Awaited<ReturnType<typeof createMCPClient>>;
  try {
    const [meResponse, cartResponse] = await Promise.all([twiggy("/api/me", token), twiggy("/api/cart", token)]);
    if (meResponse.status === 401) return problem(401, "Please log in again.");
    if (!meResponse.ok || !cartResponse.ok) return unavailable();
    [me, cart] = await Promise.all([meResponse.json(), cartResponse.json()]);
    mcp = await createMCPClient({
      transport: { type: "http", url: `${API_URL}/mcp`, headers: { Authorization: `Bearer ${token}` }, redirect: "error" },
    });
  } catch (error) {
    console.error("twiggy unreachable", error);
    return unavailable();
  }

  const started = Date.now();
  const close = () => mcp.close().catch(() => {});
  try {
    const tools = guardTools(await mcp.tools(), messages);
    const result = streamText({
      model: createGoogle({ apiKey: process.env.GEMINI_API_KEY })(MODEL),
      instructions: systemPrompt(me, cart),
      messages: await convertToModelMessages(messages, { ignoreIncompleteToolCalls: true }),
      tools,
      stopWhen: isStepCount(MAX_STEPS),
      abortSignal: request.signal,
      providerOptions: { google: { thinkingConfig: { thinkingLevel: "low" } } satisfies GoogleLanguageModelOptions },
      onEnd: close,
      onAbort: close,
      onError: close,
    });
    return createUIMessageStreamResponse({
      stream: toUIMessageStream<typeof tools, GenieMessage>({
        stream: result.stream,
        sendReasoning: false,
        onError: explain,
        messageMetadata: ({ part }) =>
          part.type === "finish"
            ? {
                model: MODEL,
                ms: Date.now() - started,
                inputTokens: part.totalUsage.inputTokens,
                outputTokens: part.totalUsage.outputTokens,
              }
            : undefined,
      }),
    });
  } catch (error) {
    await close();
    return problem(500, explain(error));
  }
}
