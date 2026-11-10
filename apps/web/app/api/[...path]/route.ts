// A fixed upstream and explicit read routes keep the browser on one origin.
export async function GET(
  request: Request,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  const allowed =
    path.length === 2 && path[0] === "v1" &&
    ["indicators", "overview"].includes(path[1]);
  const series =
    path.length === 3 && path[0] === "v1" && path[1] === "series" &&
    /^[A-Z0-9]+$/.test(path[2]);
  if (!allowed && !series) {
    return Response.json({ detail: "Unknown endpoint" }, { status: 404 });
  }
  const incoming = new URL(request.url);
  const upstream = new URL(
    "/api/" + path.join("/"),
    process.env.API_INTERNAL_URL || "http://127.0.0.1:8000",
  );
  upstream.search = incoming.search;
  try {
    const response = await fetch(upstream, {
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
