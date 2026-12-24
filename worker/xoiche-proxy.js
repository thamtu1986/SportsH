// Cloudflare Worker (kèm /vsc/live cho Vua Sân Cỏ): proxy chỉ-đọc cho API trận của xoiche.live (đi vòng việc Cloudflare chặn IP GitHub Actions
// và thêm CORS cho SportsH). Chỉ cho phép GET /api/matches/ và /api/matches/<id>/.
// Triển khai: Cloudflare Dashboard → Workers → Create → dán file này → Deploy.
// Sau đó: (1) GitHub repo → Settings → Secrets and variables → Actions → tab Variables → XOICHE_PROXY = URL worker;
//         (2) đặt XOICHE_PROXY trong index.html = cùng URL.
const ALLOW_ORIGIN = "https://thamtu1986.github.io";
const UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36";

export default {
  async fetch(request) {
    const cors = { "Access-Control-Allow-Origin": ALLOW_ORIGIN, "Vary": "Origin" };
    if (request.method === "OPTIONS") {
      return new Response(null, { headers: { ...cors, "Access-Control-Allow-Methods": "GET" } });
    }
    if (request.method !== "GET") return new Response("method not allowed", { status: 405, headers: cors });
    const u = new URL(request.url);
    // /vsc/live → trận đang đá kèm link của vscvn.com (API không cho CORS). Địa chỉ đích cố định, không nhận tham số.
    if (u.pathname === "/vsc/live") {
      const v = await fetch("https://vscvn.com/api/livestream/matches/?sortCompetition=desc&statuses=LIVE", {
        headers: { "User-Agent": UA, "Accept": "application/json", "Referer": "https://vscvn.com/", "Accept-Language": "vi-VN,vi;q=0.9" },
        cf: { cacheTtlByStatus: { "200-299": 15, "300-599": 0 } },
      });
      return new Response(v.body, {
        status: v.status,
        headers: { ...cors, "X-SportsH-Proxy": "vsc", "X-Upstream-Status": String(v.status), "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=15" },
      });
    }
    if (!/^\/api\/matches\/(\d{1,9}\/)?$/.test(u.pathname)) return new Response("not found", { status: 404, headers: cors });
    const r = await fetch("https://xoiche.live" + u.pathname + u.search, {
      headers: { "User-Agent": UA, "Accept": "application/json", "Referer": "https://xoiche.live/", "Accept-Language": "vi-VN,vi;q=0.9" },
      cf: { cacheTtl: 30, cacheEverything: true },
    });
    return new Response(r.body, {
      status: r.status,
      headers: { ...cors, "X-SportsH-Proxy": "xoiche", "X-Upstream-Status": String(r.status), "Content-Type": "application/json; charset=utf-8", "Cache-Control": "public, max-age=30" },
    });
  },
};
