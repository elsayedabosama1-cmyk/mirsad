import worker from "../worker/mirsad-auth.js";

const env = { DB: {}, GOOGLE_WEB_CLIENT_ID: "test.apps.googleusercontent.com", ALLOWED_ORIGINS: "https://example.com" };
const call = (path, origin, method = "GET") => worker.fetch(new Request("https://api.example.workers.dev" + path, { method, headers: origin ? { Origin: origin } : {} }), env);
let r = await call("/", "https://example.com");
if (r.status !== 200 || (await r.json()).service !== "mirsad-account-api") throw new Error("health endpoint failed");
r = await call("/", "https://evil.example");
if (r.status !== 403) throw new Error("untrusted origin was not blocked");
r = await call("/", "https://example.com", "OPTIONS");
if (r.status !== 204 || r.headers.get("access-control-allow-credentials") !== "true") throw new Error("CORS preflight failed");
r = await worker.fetch(new Request("https://api.example.workers.dev/v1/me"), { ...env, DB: null });
if (r.status !== 503) throw new Error("missing D1 binding was not handled safely");
console.log("Google account Worker smoke tests passed");
