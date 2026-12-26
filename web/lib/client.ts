/** Calls one of this site's own API routes. Throws an Error with a message that can be shown to the user. */
export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      method,
      headers: body ? { "Content-Type": "application/json" } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new Error("You seem to be offline. Check your connection and try again.");
  }
  if (response.status === 401 && !path.startsWith("/api/auth/")) window.location.assign("/login");
  const data = response.status === 204 ? null : await response.json().catch(() => null);
  if (!response.ok) throw new Error(errorText(data));
  return data as T;
}

function errorText(data: unknown): string {
  const { error, detail } = (data ?? {}) as { error?: { message?: string }; detail?: { loc: string[]; msg: string }[] };
  if (error?.message) return error.message;
  if (Array.isArray(detail) && detail[0]) return `Check the ${detail[0].loc.at(-1)}: ${detail[0].msg}.`;
  return "That didn't work. Try again.";
}

export const rupees = (amount: number) => `₹${amount.toLocaleString("en-IN")}`;
