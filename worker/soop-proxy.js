// Cloudflare Worker: proxy chỉ-đọc cho API lịch/tỷ số SOOP Billiards, thêm CORS cho SportsH.
// Triển khai: Cloudflare Dashboard → Workers → Create → dán file này → Deploy.
// Sau đó đặt SOOP_API_BASE trong index.html = URL worker (vd. https://soop-proxy.<tên>.workers.dev).
const ALLOW_ORIGIN = "https://thamtu1986.github.io";

export default {
  async fetch(request) {
    const cors = { "Access-Control-Allow-Origin": ALLOW_ORIGIN, "Vary": "Origin" };
    if (request.method === "OPTIONS") {
      return new Response(null, { headers: { ...cors, "Access-Control-Allow-Methods": "GET" } });
    }
    if (request.method !== "GET") return new Response("method not allowed", { status: 405, headers: cors });
    const m = new URL(request.url).pathname.match(/^\/api\/game\/(\d{1,6})\/matches$/);
    if (!m) return new Response("not found", { status: 404, headers: cors });
    const r = await fetch(`https://billiards.sooplive.com/api/game/${m[1]}/matches`, {
      cf: { cacheTtl: 20, cacheEverything: true },
    });
    return new Response(r.body, {
      status: r.status,
      headers: { ...cors, "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=20" },
    });
  },
};
