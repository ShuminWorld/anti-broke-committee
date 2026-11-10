// Fixed upstream routes keep internal services off the browser's network boundary.
type RouteContext = { params: Promise<{ path: string[] }> };

async function forward(request: Request, path: string[], body?: string) {
  const upstream = new URL(
    "/api/" + path.join("/"),
    process.env.API_INTERNAL_URL || "http://127.0.0.1:8000",
  );
  upstream.search = new URL(request.url).search;
  try {
    const response = await fetch(upstream, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body,
      cache: "no-store",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(15000)]),
    });
    return new Response(await response.text(), {
      status: response.status,
      headers: {
        "Content-Type": "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch {
    return Response.json(
      { detail: "Data service unavailable" },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }
}

export async function GET(request: Request, context: RouteContext) {
  const { path } = await context.params;
  const allowed =
    path.length === 2 && path[0] === "v1" &&
    ["indicators", "overview", "risks", "backtests"].includes(path[1]);
  const series =
    path.length === 3 && path[0] === "v1" && path[1] === "series" &&
    /^[A-Z0-9]+$/.test(path[2]);
  const savedBacktest =
    path.length === 3 && path[0] === "v1" && path[1] === "backtests" &&
    /^[1-9]\d{0,18}$/.test(path[2]);
  if (!allowed && !series && !savedBacktest) {
    return Response.json({ detail: "Unknown endpoint" }, { status: 404 });
  }
  return forward(request, path);
}

export async function POST(request: Request, context: RouteContext) {
  const { path } = await context.params;
  const allowed = (path.length === 2 && path[0] === "v1" && path[1] === "backtests") ||
    path.length === 3 && path[0] === "v1" && (
    (path[1] === "analysis" && path[2] === "correlation") ||
    (path[1] === "risks" && path[2] === "evaluate")
  );
  if (!allowed) {
    return Response.json({ detail: "Unknown endpoint" }, { status: 404 });
  }
  const body = await request.text();
  if (new TextEncoder().encode(body).length > 4096) {
    return Response.json({ detail: "Request too large" }, { status: 413 });
  }
  return forward(request, path, body);
}
