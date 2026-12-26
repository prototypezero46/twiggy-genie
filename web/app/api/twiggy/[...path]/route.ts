import { sessionToken, twiggy, unavailable } from "@/lib/twiggy";

// Only what the page needs. Placing an order goes through the chat, where the user's yes is checked.
const ALLOWED = [
  /^GET (me|cart|orders)$/,
  /^PATCH me$/,
  /^POST cart\/items$/,
  /^DELETE cart$/,
  /^POST orders\/ord_[0-9a-f]+\/cancel$/,
];

async function forward(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const path = (await params).path.join("/");
  if (!ALLOWED.some((rule) => rule.test(`${request.method} ${path}`))) return new Response(null, { status: 404 });
  try {
    const body = request.method === "GET" ? undefined : (await request.text()) || undefined;
    const response = await twiggy(`/api/${path}`, await sessionToken(), { method: request.method, body });
    return new Response(await response.text(), {
      status: response.status,
      headers: { "Content-Type": response.headers.get("Content-Type") ?? "application/json" },
    });
  } catch (error) {
    console.error(`${request.method} ${path} failed`, error);
    return unavailable();
  }
}

export { forward as GET, forward as PATCH, forward as POST, forward as DELETE };
