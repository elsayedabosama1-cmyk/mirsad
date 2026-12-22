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

globalThis.fetch = realFetch;
console.log(results.join('\n'));
console.log(`\n${pass} passed, ${fail} failed`);
process.exit(fail ? 1 : 0);
