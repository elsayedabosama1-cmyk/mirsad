// Mirsad account API: Google ID-token verification, opaque sessions, bookmarks and preferences.
// Deploy as a dedicated Worker. Required bindings/secrets are documented in docs/GOOGLE-ACCOUNTS.md.
const te = new TextEncoder();
const SESSION_TTL = 30 * 24 * 60 * 60;
const COOKIE = "__Host-mirsad_session";
const MAX_BODY = 16 * 1024;

const json = (data, status = 200, headers = {}) => new Response(JSON.stringify(data), {
  status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store", "x-content-type-options": "nosniff", "referrer-policy": "no-referrer", ...headers }
});
const fail = (message, status = 400) => json({ error: message }, status);
const b64u = (bytes) => btoa(String.fromCharCode(...new Uint8Array(bytes))).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
const fromB64u = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), c => c.charCodeAt(0));
const sha256 = async (s) => b64u(await crypto.subtle.digest("SHA-256", te.encode(s)));
const randomToken = () => b64u(crypto.getRandomValues(new Uint8Array(32)));
const cleanText = (v, max) => typeof v === "string" ? v.trim().slice(0, max) : "";
const allowedOrigins = (env) => String(env.ALLOWED_ORIGINS || "").split(",").map(x => x.trim().replace(/\/$/, "")).filter(Boolean);
function cors(req, env) {
  const origin = (req.headers.get("Origin") || "").replace(/\/$/, "");
  if (!origin) return {};
  if (!allowedOrigins(env).includes(origin)) return null;
  return { "access-control-allow-origin": origin, "access-control-allow-credentials": "true", "access-control-allow-methods": "GET, POST, PUT, DELETE, OPTIONS", "access-control-allow-headers": "Authorization, Content-Type", "access-control-max-age": "600", "vary": "Origin" };
}
async function bodyJson(req) {
  const length = Number(req.headers.get("content-length") || 0);
  if (length > MAX_BODY) throw new Error("حجم الطلب أكبر من المسموح");
  const raw = await req.text();
  if (te.encode(raw).length > MAX_BODY) throw new Error("حجم الطلب أكبر من المسموح");
  return JSON.parse(raw || "{}");
}
function cookieValue(req, name) {
  const header = req.headers.get("Cookie") || "";
  for (const part of header.split(";")) {
    const i = part.indexOf("=");
    if (i > 0 && part.slice(0, i).trim() === name) return part.slice(i + 1).trim();
  }
  return "";
}
async function googleKeys() {
  const r = await fetch("https://www.googleapis.com/oauth2/v3/certs", { cf: { cacheTtl: 300, cacheEverything: true } });
  if (!r.ok) throw new Error("تعذر التحقق من مفاتيح Google");
  return (await r.json()).keys || [];
}
async function verifyGoogleIdToken(token, audience, expectedNonce) {
  if (typeof token !== "string" || token.length > 10000) return null;
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  let header, claims;
  try { header = JSON.parse(new TextDecoder().decode(fromB64u(parts[0]))); claims = JSON.parse(new TextDecoder().decode(fromB64u(parts[1]))); } catch { return null; }
  if (header.alg !== "RS256" || !header.kid || claims.iss !== "https://accounts.google.com" && claims.iss !== "accounts.google.com") return null;
  const now = Math.floor(Date.now() / 1000);
  if (claims.aud !== audience || !claims.sub || !claims.exp || claims.exp <= now || claims.iat > now + 60 || claims.email_verified !== true || typeof claims.nonce !== "string" || claims.nonce !== expectedNonce) return null;
  const key = (await googleKeys()).find(k => k.kid === header.kid && k.kty === "RSA" && k.alg === "RS256");
  if (!key) return null;
  try {
    const publicKey = await crypto.subtle.importKey("jwk", key, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
    const valid = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", publicKey, fromB64u(parts[2]), te.encode(parts[0] + "." + parts[1]));
    if (!valid) return null;
  } catch { return null; }
  const email = cleanText(claims.email, 254).toLowerCase();
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) return null;
  return { googleSub: String(claims.sub).slice(0, 255), email, name: cleanText(claims.name, 160) || email.split("@")[0], picture: /^https:\/\//i.test(claims.picture || "") ? cleanText(claims.picture, 2048) : "" };
}
async function rateAllowed(env, key, limit, windowSeconds) {\n  const now = Math.floor(Date.now() / 1000), start = now - windowSeconds;\n  const row = await env.DB.prepare(`INSERT INTO account_rate_limits (rate_key,window_start,hit_count) VALUES (?1,?2,1)\n    ON CONFLICT(rate_key) DO UPDATE SET hit_count=CASE WHEN account_rate_limits.window_start<=?3 THEN 1 ELSE account_rate_limits.hit_count+1 END,\n    window_start=CASE WHEN account_rate_limits.window_start<=?3 THEN ?2 ELSE account_rate_limits.window_start END\n    RETURNING hit_count`).bind(key, now, start).first();\n  return !!row && row.hit_count <= limit;\n}\nasync function issueSession(env, userId) {
  const token = randomToken(), hash = await sha256(token), now = Math.floor(Date.now() / 1000);
  await env.DB.prepare("INSERT INTO account_sessions (token_hash,user_id,created_at,expires_at) VALUES (?1,?2,?3,?4)")
    .bind(hash, userId, now, now + SESSION_TTL).run();
  return token;
}
async function getSession(req, env) {
  const auth = req.headers.get("Authorization") || "";
  const bearer = auth.startsWith("Bearer ") ? auth.slice(7) : "";
  const token = bearer || cookieValue(req, COOKIE);
  if (!token || token.length > 256) return null;
  const hash = await sha256(token), now = Math.floor(Date.now() / 1000);
  const row = await env.DB.prepare("SELECT s.user_id,u.google_sub,u.email,u.name,u.picture FROM account_sessions s JOIN account_users u ON u.id=s.user_id WHERE s.token_hash=?1 AND s.expires_at>?2 AND u.status='active'").bind(hash, now).first();
  return row ? { ...row, token, tokenHash: hash, isBearer: !!bearer } : null;
}
const publicUser = u => ({ id: u.id || u.user_id, name: u.name, email: u.email, picture: u.picture || "" });
function sessionCookie(token) { return `${COOKIE}=${token}; Path=/; Max-Age=${SESSION_TTL}; Secure; HttpOnly; SameSite=None`; }
function clearCookie() { return `${COOKIE}=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=None`; }
async function requireSession(req, env) { return getSession(req, env); }

async function handle(req, env) {
  const url = new URL(req.url), path = url.pathname.replace(/\/+$/, "") || "/";
  if (path === "/" && req.method === "GET") return json({ ok: true, service: "mirsad-account-api", version: 1 });
  if (path === "/v1/auth/google" && req.method === "POST") {
    const b = await bodyJson(req);\n    const nonce = cleanText(b.nonce, 256);\n    if (nonce.length < 16) return fail("بيانات التحقق الإضافية غير صالحة");\n    const ipHash = await sha256(req.headers.get("cf-connecting-ip") || "unknown");\n    if (!(await rateAllowed(env, "google:" + ipHash, 30, 900))) return fail("محاولات كثيرة. انتظر قليلًا ثم أعد المحاولة.", 429);\n    const identity = await verifyGoogleIdToken(b.idToken, env.GOOGLE_WEB_CLIENT_ID, nonce);
    if (!identity) return fail("تعذر التحقق من حساب Google. راجع إعداد OAuth وحاول مجددًا.", 401);
    const now = Math.floor(Date.now() / 1000);
    await env.DB.prepare(`INSERT INTO account_users (id,google_sub,email,name,picture,status,created_at,updated_at)
      VALUES (lower(hex(randomblob(16))),?1,?2,?3,?4,'active',?5,?5)
      ON CONFLICT(google_sub) DO UPDATE SET email=excluded.email,name=excluded.name,picture=excluded.picture,updated_at=excluded.updated_at`)
      .bind(identity.googleSub, identity.email, identity.name, identity.picture, now).run();
    const user = await env.DB.prepare("SELECT id,name,email,picture FROM account_users WHERE google_sub=?1").bind(identity.googleSub).first();
    const token = await issueSession(env, user.id);
    const headers = b.client === "web" ? { "set-cookie": sessionCookie(token) } : {};
    return json({ user: publicUser(user), ...(b.client === "android" ? { token, tokenType: "Bearer", expiresIn: SESSION_TTL } : {}) }, 200, headers);
  }
  if (path === "/v1/auth/logout" && req.method === "POST") {
    const session = await requireSession(req, env);
    if (session) await env.DB.prepare("DELETE FROM account_sessions WHERE token_hash=?1").bind(session.tokenHash).run();
    return json({ ok: true }, 200, { "set-cookie": clearCookie() });
  }
  if (path === "/v1/me" && req.method === "GET") {
    const session = await requireSession(req, env);
    if (!session) return fail("تسجيل الدخول مطلوب", 401);
    return json({ user: publicUser(session) });
  }
  const session = await requireSession(req, env);
  if (!session) return fail("تسجيل الدخول مطلوب", 401);
  if (path === "/v1/bookmarks" && req.method === "GET") {
    const rows = await env.DB.prepare("SELECT article_id,created_at FROM account_bookmarks WHERE user_id=?1 ORDER BY created_at DESC LIMIT 1000").bind(session.user_id).all();
    return json({ bookmarks: rows.results || [] });
  }
  if (path === "/v1/bookmarks" && req.method === "POST") {
    const b = await bodyJson(req), id = cleanText(b.articleId, 128);
    if (!id) return fail("معرّف الخبر مطلوب");
    await env.DB.prepare("INSERT INTO account_bookmarks (user_id,article_id,created_at) VALUES (?1,?2,?3) ON CONFLICT(user_id,article_id) DO NOTHING").bind(session.user_id, id, Math.floor(Date.now()/1000)).run();
    return json({ ok: true }, 201);
  }
  if (path.startsWith("/v1/bookmarks/") && req.method === "DELETE") {
    const id = decodeURIComponent(path.slice("/v1/bookmarks/".length));
    if (!id || id.length > 128 || id.includes("/")) return fail("معرّف الخبر غير صالح");
    await env.DB.prepare("DELETE FROM account_bookmarks WHERE user_id=?1 AND article_id=?2").bind(session.user_id, id).run();
    return json({ ok: true });
  }
  if (path === "/v1/preferences" && req.method === "GET") {
    const row = await env.DB.prepare("SELECT categories_json,sources_json,notifications_enabled,updated_at FROM account_preferences WHERE user_id=?1").bind(session.user_id).first();
    return json({ preferences: row ? { categories: JSON.parse(row.categories_json), sources: JSON.parse(row.sources_json), notificationsEnabled: !!row.notifications_enabled, updatedAt: row.updated_at } : { categories: [], sources: [], notificationsEnabled: true } });
  }
  if (path === "/v1/preferences" && req.method === "PUT") {
    const b = await bodyJson(req);
    const validList = v => Array.isArray(v) && v.length <= 100 && v.every(x => typeof x === "string" && x.trim() && x.length <= 120);
    if (!validList(b.categories) || !validList(b.sources) || typeof b.notificationsEnabled !== "boolean") return fail("التفضيلات غير صالحة");
    const categories = [...new Set(b.categories.map(x => x.trim()))], sources = [...new Set(b.sources.map(x => x.trim()))], now = Math.floor(Date.now()/1000);
    await env.DB.prepare(`INSERT INTO account_preferences (user_id,categories_json,sources_json,notifications_enabled,updated_at)
      VALUES (?1,?2,?3,?4,?5) ON CONFLICT(user_id) DO UPDATE SET categories_json=excluded.categories_json,sources_json=excluded.sources_json,notifications_enabled=excluded.notifications_enabled,updated_at=excluded.updated_at`)
      .bind(session.user_id, JSON.stringify(categories), JSON.stringify(sources), b.notificationsEnabled ? 1 : 0, now).run();
    return json({ preferences: { categories, sources, notificationsEnabled: b.notificationsEnabled, updatedAt: now } });
  }
  return fail("المسار غير موجود", 404);
}

export default {
  async fetch(req, env) {
    const headers = cors(req, env);
    if (headers === null) return fail("الأصل غير مسموح", 403);
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers });
    if (!env.DB || !env.GOOGLE_WEB_CLIENT_ID) return fail("إعدادات الحسابات غير مكتملة على الخادم", 503);
    try {
      const response = await handle(req, env);
      const out = new Response(response.body, response);
      for (const [k,v] of Object.entries(headers)) out.headers.set(k,v);
      return out;
    } catch (e) {
      return fail("حدث خطأ داخلي. حاول لاحقًا.", 500);
    }
  }
};
