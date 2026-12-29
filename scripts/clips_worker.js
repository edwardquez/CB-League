// The only door to the Wrapped clips on Cloudflare. The bucket itself stays private, and this small Worker hands the clips out.
//
// Why not just make the bucket public: a public bucket has no limit, and every view past the free 10 million a month is billed.
// The free Workers plan stops at 100,000 requests a day. Each request here reads the bucket once at most, so the most it can ever
// read is 3.1 million a month: well inside what's free. If something goes wrong the clips stop for the day, and there's no bill.
//
// Keep the account on the free Workers plan, and leave the bucket's own public address off, or that limit is gone.
//
// Paste this whole file into the Worker's code, and give the Worker an R2 binding called BUCKET (see upload_wrapped.py).

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, HEAD",
  "Access-Control-Allow-Headers": "Range",
  "Access-Control-Expose-Headers": "Content-Length, Content-Range",
  "Access-Control-Max-Age": "86400",
};
const say = (status, words, more) => new Response(words, { status, headers: { ...CORS, "Cache-Control": "no-store", ...more } });

export default {
  async fetch(request, env) {
    if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    if (request.method !== "GET" && request.method !== "HEAD") return say(405, "Not allowed", { Allow: "GET, HEAD" });
    if (!env.BUCKET) return say(500, "This Worker has no R2 binding called BUCKET yet.");

    // only what a clip's address can look like, so a robot trying random pages never reaches the bucket
    const key = new URL(request.url).pathname.slice(1);
    if (!/^[a-z0-9]+\/[A-Za-z0-9_\/-]+\.(mp4|m4a|jpg|webp|json)$/.test(key)) return say(404, "Not found");

    let file;
    try {
      file = request.method === "HEAD" ? await env.BUCKET.head(key) : await env.BUCKET.get(key, { range: request.headers, onlyIf: request.headers });
    } catch (e) {
      // a player asking for a part past the end of the clip
      if (String(e).includes("10039")) return say(416, "That part of the clip isn't there");
      return say(502, "Couldn't read the clip");
    }
    if (!file) return say(404, "Not found");

    const headers = new Headers(CORS);
    file.writeHttpMetadata(headers);
    headers.set("ETag", file.httpEtag);
    headers.set("Accept-Ranges", "bytes");
    headers.set("X-Content-Type-Options", "nosniff");
    if (request.method === "HEAD") { headers.set("Content-Length", String(file.size)); return new Response(null, { headers }); }
    if (!file.body) return new Response(null, { status: 304, headers });        // the browser's own copy is still good

    // video players ask for a clip in parts, and Safari won't play one without this
    if (/^bytes=(\d+-\d*|-\d+)$/.test(request.headers.get("Range") || "") && file.range) {
      const { offset, length, suffix } = file.range;
      const from = suffix !== undefined ? Math.max(0, file.size - suffix) : offset || 0;
      const many = suffix !== undefined ? file.size - from : length === undefined ? file.size - from : length;
      headers.set("Content-Range", `bytes ${from}-${from + many - 1}/${file.size}`);
      headers.set("Content-Length", String(many));
      return new Response(file.body, { status: 206, headers });
    }
    headers.set("Content-Length", String(file.size));
    return new Response(file.body, { headers });
  },
};
