// اختبارات التحقق من Google ID token ومسارات الحسابات — من غير أي سر حقيقي.
// التشغيل: node worker/test/auth.test.mjs
import { copyFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = fileURLToPath(new URL('.', import.meta.url));
const src = join(here, '..', 'readings-cron.js');
const copy = join(tmpdir(), 'mirsad-worker-under-test-' + process.pid + '.mjs');
copyFileSync(src, copy);
const worker = await import(pathToFileURL(copy).href);

const enc = new TextEncoder();
const b64u = (buf) => Buffer.from(new Uint8Array(buf)).toString('base64url');
const CLIENT_ID = 'test-client-id.apps.googleusercontent.com';
let pass = 0, fail = 0;
const results = [];
function check(name, cond, detail) {
  if (cond) { pass++; results.push('PASS  ' + name); }
  else { fail++; results.push('FAIL  ' + name + (detail ? '  -> ' + detail : '')); }
}

// مفتاح RSA محلي بيحاكي مفاتيح جوجل
const kp = await crypto.subtle.generateKey(
  { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' },
  true, ['sign', 'verify'],
);
const pubJwk = { ...(await crypto.subtle.exportKey('jwk', kp.publicKey)), kid: 'test-kid-1', alg: 'RS256', use: 'sig' };
const otherKp = await crypto.subtle.generateKey(
  { name: 'RSASSA-PKCS1-v1_5', modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: 'SHA-256' },
  true, ['sign', 'verify'],
);

const now = () => Math.floor(Date.now() / 1000);
function claims(over = {}) {
  return {
    iss: 'https://accounts.google.com',
    aud: CLIENT_ID,
    sub: '1234567890',
    email: 'user@example.com',
    email_verified: true,
    name: 'مستخدم تجريبي',
    picture: 'https://example.com/a.png',
    iat: now() - 10,
    exp: now() + 3600,
    ...over,
  };
}
async function token(header, payload, key) {
  const h = b64u(enc.encode(JSON.stringify(header)));
  const p = b64u(enc.encode(JSON.stringify(payload)));
  const sig = await crypto.subtle.sign('RSASSA-PKCS1-v1_5', (key || kp).privateKey, enc.encode(h + '.' + p));
  return h + '.' + p + '.' + b64u(sig);
}
const goodHeader = { alg: 'RS256', typ: 'JWT', kid: 'test-kid-1' };

// شبكة مزيفة: JWKS محلي
const realFetch = globalThis.fetch;
globalThis.fetch = async (url) => {
  const u = String(url);
  if (u.includes('googleapis.com/oauth2/v3/certs')) {
    return { ok: true, json: async () => ({ keys: [pubJwk] }), headers: { get: () => 'public, max-age=3600' } };
  }
  throw new Error('unexpected fetch ' + u);
};

const verify = worker.__test.verifyGoogleIdToken;

// 1) توكن صحيح
let r = await verify(await token(goodHeader, claims()), CLIENT_ID);
check('valid token accepted', r.ok === true, JSON.stringify(r));

// 2) توقيع بمفتاح تاني
r = await verify(await token(goodHeader, claims(), otherKp), CLIENT_ID);
check('wrong signature rejected', !r.ok && r.code === 'invalid_token', JSON.stringify(r));

// 3) جسم متلاعب بيه بعد التوقيع
let t = await token(goodHeader, claims());
let [h, p, s] = t.split('.');
let tampered = JSON.parse(Buffer.from(p, 'base64url').toString());
tampered.sub = 'attacker';
r = await verify(h + '.' + b64u(enc.encode(JSON.stringify(tampered))) + '.' + s, CLIENT_ID);
check('tampered payload rejected', !r.ok && r.code === 'invalid_token', JSON.stringify(r));

// 4) audience غلط
r = await verify(await token(goodHeader, claims({ aud: 'someone-else.apps.googleusercontent.com' })), CLIENT_ID);
check('wrong audience rejected', !r.ok && r.code === 'invalid_token', JSON.stringify(r));

// 5) issuer غلط
r = await verify(await token(goodHeader, claims({ iss: 'https://evil.example.com' })), CLIENT_ID);
check('wrong issuer rejected', !r.ok && r.code === 'invalid_token', JSON.stringify(r));

// 6) منتهي
r = await verify(await token(goodHeader, claims({ exp: now() - 60, iat: now() - 3600 })), CLIENT_ID);
check('expired token rejected', !r.ok && r.code === 'token_expired', JSON.stringify(r));

// 7) alg=none
const noneTok = b64u(enc.encode(JSON.stringify({ alg: 'none', typ: 'JWT' }))) + '.' + b64u(enc.encode(JSON.stringify(claims()))) + '.';
r = await verify(noneTok, CLIENT_ID);
check('alg=none rejected', !r.ok && r.code === 'invalid_token', JSON.stringify(r));

// 8) خلط HS256
const hsTok = b64u(enc.encode(JSON.stringify({ alg: 'HS256', typ: 'JWT', kid: 'test-kid-1' }))) + '.' + b64u(enc.encode(JSON.stringify(claims()))) + '.' + b64u(enc.encode('x'));
r = await verify(hsTok, CLIENT_ID);
check('HS256 rejected', !r.ok && r.code === 'invalid_token', JSON.stringify(r));

// 9) مفتاح غير معروف
r = await verify(await token({ ...goodHeader, kid: 'unknown-kid' }, claims()), CLIENT_ID);
check('unknown kid rejected', !r.ok && r.code === 'invalid_token', JSON.stringify(r));

// 10) إيميل مش متأكد
r = await verify(await token(goodHeader, claims({ email_verified: false })), CLIENT_ID);
check('unverified email rejected', !r.ok && r.code === 'email_not_verified', JSON.stringify(r));

// 11) بدون client id => يفشل مقفول
r = await verify(await token(goodHeader, claims()), '');
check('missing client id fails closed', !r.ok && r.code === 'auth_not_configured' && r.status === 503, JSON.stringify(r));

// 12) مسار /v1/auth/google من غير GOOGLE_CLIENT_ID => 503 واضح
let res = await worker.default.fetch(new Request('https://w.example/v1/auth/google', {
  method: 'POST', headers: { 'Content-Type': 'application/json', Origin: 'https://elsayedabosama1-cmyk.github.io' },
  body: JSON.stringify({ id_token: 'a.b.c' }),
}), {});
let body = await res.json();
check('auth endpoint 503 without client id', res.status === 503 && body.error.code === 'auth_not_configured', res.status + ' ' + JSON.stringify(body));

// 13) جسم غلط => 400
res = await worker.default.fetch(new Request('https://w.example/v1/auth/google', { method: 'POST', body: 'nope' }), {});
check('bad json body -> 400', res.status === 400, String(res.status));

// 14) preflight
res = await worker.default.fetch(new Request('https://w.example/v1/me', {
  method: 'OPTIONS', headers: { Origin: 'https://elsayedabosama1-cmyk.github.io' },
}), {});
check('preflight 204 + CORS', res.status === 204 && res.headers.get('Access-Control-Allow-Origin') === 'https://elsayedabosama1-cmyk.github.io', res.status + ' ' + res.headers.get('Access-Control-Allow-Origin'));

// 15) أصل غير مسموح ما بياخدش CORS
res = await worker.default.fetch(new Request('https://w.example/v1/me', {
  method: 'OPTIONS', headers: { Origin: 'https://evil.example.com' },
}), {});
check('foreign origin gets no CORS header', res.headers.get('Access-Control-Allow-Origin') === null, String(res.headers.get('Access-Control-Allow-Origin')));

// 16) من غير جلسة => 401 على /v1/me
res = await worker.default.fetch(new Request('https://w.example/v1/me'), { DB: {} });
body = await res.json();
check('no session -> 401', res.status === 401 && body.error.code === 'unauthorized', res.status + ' ' + JSON.stringify(body));

// 17) مسار مش موجود جوه مسارات الحسابات
res = await worker.default.fetch(new Request('https://w.example/v1/auth/nope'), {});
check('unknown auth path -> 404', res.status === 404, String(res.status));

// 17b) المسارات القديمة ما اتغيرتش: الجذر بيرجع نفس الرد القديم
res = await worker.default.fetch(new Request('https://w.example/'), {});
body = await res.json();
check('legacy root response unchanged', res.status === 200 && body.ok === true && body.service === 'mirsad-readings' && body.endpoint === '/v1/readings/latest', JSON.stringify(body));

// 18) article id غير صالح
check('bad article id rejected', worker.__test.cleanArticleId('a b/c') === '' && worker.__test.cleanArticleId('a1b2c3') === 'a1b2c3');


// ---------- nonce ----------
const nonceProblem = worker.__test.nonceProblem;
const n1 = 'Zm9vYmFyYmF6cXV4MTIzNDU2';
check('nonce match ok', nonceProblem({ nonce: n1 }, n1, true) === null);
check('nonce mismatch rejected', (nonceProblem({ nonce: n1 }, 'Xm9vYmFyYmF6cXV4MTIzNDU2', true) || {}).code === 'nonce_mismatch');
check('nonce missing in body rejected', (nonceProblem({ nonce: n1 }, '', true) || {}).code === 'nonce_mismatch');
check('nonce missing in token rejected', (nonceProblem({}, n1, true) || {}).code === 'nonce_mismatch');
check('nonce required when absent both', (nonceProblem({}, '', true) || {}).code === 'nonce_required');
check('nonce optional when configured', nonceProblem({}, '', false) === null);
check('nonce bad shape 400', (nonceProblem({ nonce: 'short' }, 'short', true) || {}).code === 'invalid_request');

// ---------- rate limit (D1 مزيّف في الذاكرة) ----------
function fakeDb() {
  const rows = [];
  async function dispatch(sql, args) {
    if (/^DELETE FROM auth_attempts WHERE bucket = \? AND client = \? AND at < \?/.test(sql)) {
      const [bucket, client, since] = args;
      for (let i = rows.length - 1; i >= 0; i--) if (rows[i].bucket === bucket && rows[i].client === client && rows[i].at < since) rows.splice(i, 1);
      return { results: [], meta: { changes: 1 } };
    }
    if (/^DELETE FROM auth_attempts WHERE at < \?/.test(sql)) {
      for (let i = rows.length - 1; i >= 0; i--) if (rows[i].at < args[0]) rows.splice(i, 1);
      return { results: [], meta: { changes: 1 } };
    }
    if (/^SELECT COUNT\(\*\) AS c FROM auth_attempts/.test(sql)) {
      const [bucket, client] = args;
      return { results: [{ c: rows.filter((r) => r.bucket === bucket && r.client === client).length }] };
    }
    if (/^SELECT MIN\(at\) AS m FROM auth_attempts/.test(sql)) {
      const [bucket, client] = args;
      const mine = rows.filter((r) => r.bucket === bucket && r.client === client).map((r) => r.at).sort();
      return { results: [{ m: mine.length ? mine[0] : null }] };
    }
    if (/^INSERT INTO auth_attempts/.test(sql)) {
      rows.push({ bucket: args[0], client: args[1], at: args[2] });
      return { results: [], meta: { changes: 1 } };
    }
    throw new Error('fake db: unsupported sql ' + sql);
  }
  return {
    rows,
    prepare(sql) {
      const mk = (a) => ({
        sql, args: a,
        first: async () => ((await dispatch(sql, a)).results || [])[0] || null,
        run: async () => dispatch(sql, a),
        all: async () => ({ results: (await dispatch(sql, a)).results || [] }),
      });
      const st = mk([]);
      st.bind = (...a) => mk(a);
      return st;
    },
    async batch(list) {
      const out = [];
      for (const s2 of list) out.push(await dispatch(s2.sql, s2.args));
      return out;
    },
  };
}

const db = fakeDb();
const rateLimit = worker.__test.rateLimit;
const a1 = await rateLimit({ DB: db }, 'google_ip', '9.9.9.9', 3, 600);
const a2 = await rateLimit({ DB: db }, 'google_ip', '9.9.9.9', 3, 600);
const a3 = await rateLimit({ DB: db }, 'google_ip', '9.9.9.9', 3, 600);
const a4 = await rateLimit({ DB: db }, 'google_ip', '9.9.9.9', 3, 600);
check('rate limit allows first 3', a1.allowed && a2.allowed && a3.allowed);
check('rate limit blocks 4th', a4.allowed === false && a4.retryAfter > 0 && a4.retryAfter <= 600, JSON.stringify(a4));
check('rate limit is per client', (await rateLimit({ DB: db }, 'google_ip', '8.8.8.8', 3, 600)).allowed === true);
check('rate limit buckets are separate', (await rateLimit({ DB: db }, 'google_sub', '9.9.9.9', 3, 3600)).allowed === true);
db.rows.length = 0;
db.rows.push({ bucket: 'google_ip', client: '7.7.7.7', at: new Date(Date.now() - 3600 * 1000).toISOString().replace(/\.\d+Z$/, 'Z') });
check('expired window allows again', (await rateLimit({ DB: db }, 'google_ip', '7.7.7.7', 3, 600)).allowed === true);
check('rate limit disabled when max is 0', (await rateLimit({ DB: db }, 'google_ip', '7.7.7.7', 0, 600)).allowed === true);

// ---------- 429 من المسار نفسه ----------
const db2 = fakeDb();
for (let i = 0; i < 3; i++) db2.rows.push({ bucket: 'google_ip', client: '5.5.5.5', at: new Date().toISOString().replace(/\.\d+Z$/, 'Z') });
res = await worker.default.fetch(new Request('https://w.example/v1/auth/google', {
  method: 'POST',
  headers: { 'Content-Type': 'application/json', 'CF-Connecting-IP': '5.5.5.5', Origin: 'https://elsayedabosama1-cmyk.github.io' },
  body: JSON.stringify({ id_token: 'a.b.c' }),
}), { DB: db2, AUTH_RL_IP_MAX: '3' });
body = await res.json();
check('endpoint 429 when IP bucket full', res.status === 429 && body.error.code === 'rate_limited', res.status + ' ' + JSON.stringify(body));
check('429 carries Retry-After', Number(res.headers.get('Retry-After')) > 0, String(res.headers.get('Retry-After')));
check('429 keeps CORS', res.headers.get('Access-Control-Allow-Origin') === 'https://elsayedabosama1-cmyk.github.io');


// ---------- حذف الحساب: المسار محمي ----------
res = await worker.default.fetch(new Request('https://w.example/v1/me', { method: 'DELETE' }), { DB: {} });
body = await res.json();
check('DELETE /v1/me without session 401', res.status === 401 && body.error.code === 'unauthorized', res.status + ' ' + JSON.stringify(body));
const emptyDb = { DB: { prepare: () => ({ bind: () => ({ first: async () => null, run: async () => ({ meta: { changes: 0 } }), all: async () => ({ results: [] }) }) }) } };
res = await worker.default.fetch(new Request('https://w.example/v1/me', { method: 'DELETE', headers: { Authorization: 'Bearer nonsense' } }), emptyDb);
check('DELETE /v1/me with unknown token 401', res.status === 401, String(res.status));
res = await worker.default.fetch(new Request('https://w.example/v1/me', { method: 'PATCH' }), { DB: {} });
check('PATCH /v1/me 405', res.status === 405, String(res.status));

globalThis.fetch = realFetch;
console.log(results.join('\n'));
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
