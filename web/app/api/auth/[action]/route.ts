import { clearSession, saveSession, sessionToken, twiggy, unavailable } from "@/lib/twiggy";

export async function POST(request: Request, { params }: { params: Promise<{ action: string }> }) {
  const { action } = await params;
  try {
    if (action === "logout") {
      const token = await sessionToken();
      await clearSession();
      if (token) await twiggy("/api/auth/logout", token, { method: "POST" });
      return new Response(null, { status: 204 });
    }
    if (action !== "login" && action !== "signup") return new Response(null, { status: 404 });

    const response = await twiggy(`/api/auth/${action}`, null, { method: "POST", body: await request.text() });
    const body = await response.json();
    if (!response.ok) return Response.json(body, { status: response.status });
    await saveSession(body.token);
    return Response.json({ ok: true });
  } catch (error) {
    console.error(`auth ${action} failed`, error);
    return unavailable();
  }
}
