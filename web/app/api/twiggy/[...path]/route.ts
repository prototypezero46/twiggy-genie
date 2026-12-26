import { sessionToken, twiggy, unavailable } from "@/lib/twiggy";

// The browser calls this route, and this route calls the Python backend with the user's token.
// Only what the page needs is allowed. Placing an order goes through the chat, where the user's yes is checked.
const ALLOWED = [
  /^GET (me|cart|orders|chats)$/,
  /^PATCH me$/,
  /^POST cart\/items$/,
  /^GET chats\/[\w-]+(\/options)?$/,
  /^POST chat$/,
  /^POST orders\/ord_[0-9a-f]+\/cancel$/,
];

async function forward(request: Request, { params }: { params: Promise<{ path: string[] }> }) {
  const path = (await params).path.join("/");
  if (!ALLOWED.some((rule) => rule.test(`${request.method} ${path}`))) return new Response(null, { status: 404 });
  try {
    const body = request.method === "GET" ? undefined : (await request.text()) || undefined;
    const response = await twiggy(`/api/${path}`, await sessionToken(), { method: request.method, body });
    // response.body is passed on piece by piece, so chat replies appear as they are written.
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": response.headers.get("Content-Type") ?? "application/json" },
    });
  } catch (error) {
    console.error(`${request.method} ${path} failed`, error);
    return unavailable();
  }
}

export { forward as GET, forward as PATCH, forward as POST };
