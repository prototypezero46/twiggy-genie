import "server-only";
import { cookies } from "next/headers";
import type { Me } from "./types";

export const API_URL = (process.env.TWIGGY_API_URL ?? "http://localhost:8000").replace(/\/$/, "");
const COOKIE = "twiggy_token";

export async function sessionToken(): Promise<string | null> {
  return (await cookies()).get(COOKIE)?.value ?? null;
}

/** The token stays in a cookie that page scripts cannot read. */
export async function saveSession(token: string): Promise<void> {
  (await cookies()).set(COOKIE, token, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 30 * 24 * 60 * 60,
  });
}

export async function clearSession(): Promise<void> {
  (await cookies()).delete(COOKIE);
}

export function twiggy(path: string, token: string | null, init: RequestInit = {}): Promise<Response> {
  return fetch(`${API_URL}${path}`, {
    ...init,
    cache: "no-store",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
  });
}

/** The signed-in user, or null when there is no valid session. */
export async function currentUser(): Promise<Me | null> {
  const token = await sessionToken();
  if (!token) return null;
  const response = await twiggy("/api/me", token);
  if (response.status === 401) return null;
  if (!response.ok) throw new Error(`Twiggy API answered ${response.status}`);
  return response.json();
}

export const unavailable = () =>
  Response.json({ error: { code: "UNAVAILABLE", message: "Twiggy can't be reached right now. Try again in a minute." } }, { status: 502 });
