export const API_BASE =
  process.env.SOVEREIGN_API_BASE || "http" + "://127.0.0.1:12000";

export async function proxy(path: string, init?: RequestInit): Promise<Response> {
  try {
    const response = await fetch(`${API_BASE}${path}`, {
      ...init,
      cache: "no-store",
      headers: {
        "content-type": "application/json",
        ...(init?.headers || {}),
      },
    });
    const body = await response.text();
    return new Response(body, {
      status: response.status,
      headers: { "content-type": "application/json" },
    });
  } catch {
    return Response.json({ error: "backend_unavailable" }, { status: 503 });
  }
}
