import type { UIMessage } from "ai";

export type GenieMessage = UIMessage<{ model: string; ms: number; inputTokens?: number; outputTokens?: number }>;
