// قراءات الأسعار لموقع مرصد — جمع كل ١٥ دقيقة على Cloudflare Worker + D1.
// الذهب: جولد بيليون (سوق، العيارات الخمسة) + دهب اليوم (تحقق) + gold-api (أونصة/فضة).
// العملات: exchangerate-api (v4) واحتياطي jsdelivr currency-api، بتاريخ المصدر.
// GET /v1/readings/latest — عام بـ CORS، بيرجع آخر قراءة لكل أداة بوقتها.

const UA = 'Mozilla/5.0 (compatible; MirsadBot/1.0; +https://elsayedabosama1-cmyk.github.io/mirsad/)';
const SITE = 'https://elsayedabosama1-cmyk.github.io';
const KARATS = ['24', '22', '21', '18', '14'];
const PURITY = { '24': 1.0, '22': 0.916, '21': 0.875, '18': 0.75, '14': 0.585 };
const FX = ['USD', 'EUR', 'GBP', 'SAR', 'AED', 'KWD'];

async function getJson(url) {
  const r = await fetch(url, { headers: { 'User-Agent': UA, 'Accept': 'application/json' } });
  if (!r.ok) throw new Error(url + ' ' + r.status);
  return r.json();
}
function nowIso() { return new Date().toISOString().replace(/\.\d+Z$/, 'Z'); }

async function bullion() {
  const out = {};
  for (const r of await getJson('https://goldbullioneg.com/wp-json/gbs/prices')) {
    if (r.is_hidden) continue;
    const d = String(r.description || '').trim();
    for (const k of KARATS) if (d === 'عيار ' + k && r.askValue != null) out[k] = Number(r.askValue);
  }
  return out;
}

async function dahab() {
  const d = await getJson('https://dahabalyoum.com/wp-json/pm/v1/prices/current?country=EG');
  const rows = ((d.data || {}).gold || {}).rows || [];
  const out = {};
  for (const r of rows) {
    if (r.is_fallback) continue;
    const k = String(r.key);
    if (k === '24') { out.k24 = Number(r.sell); out.k24At = r.timestamp_utc || r.updated_at; }
    if (k === 'ounce') { out.ounce = Number(r.sell); out.ounceAt = r.timestamp_utc || r.updated_at; }
  }
  return out;
}

// العملات: بيرجع { 'USD-EGP': {v, at, src}, ... }
async function fx() {
  const out = {};
  try {
    const j = await getJson('https://api.exchangerate-api.com/v4/latest/EGP');
    const at = j.date ? j.date + 'T00:00:00Z' : nowIso();
    for (const c of FX) if (j.rates && j.rates[c]) out[c + '-EGP'] = { v: 1 / Number(j.rates[c]), at, src: 'exchangerate-api' };
    if (Object.keys(out).length) return out;
  } catch (e) { /* احتياطي تحت */ }
  const j = await getJson('https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@latest/v1/currencies/egp.json');
  const at = j.date ? j.date + 'T00:00:00Z' : nowIso();
  for (const c of FX) {
    const k = c.toLowerCase();
    if (j.egp && j.egp[k]) out[c + '-EGP'] = { v: 1 / Number(j.egp[k]), at, src: 'currency-api' };
  }
  return out;
}

async function collect() {
  const fetched = nowIso();
  const rows = [];
  const errors = [];

  let bull = {};
  try { bull = await bullion(); } catch (e) { errors.push('bullion: ' + e.message); }
  const missing = KARATS.filter((k) => bull[k] == null);

  if (!missing.length) {
    for (const k of KARATS) rows.push([`GOLD${k}K-EGP`, fetched, bull[k], 'EGP', 'goldbullioneg', 'market', 'quoted', 'سعر السوق — جولد بيليون، وقت الرصد']);
    rows.push(['GOLDPOUND-EGP', fetched, Math.round(bull['21'] * 8 * 100) / 100, 'EGP', 'goldbullioneg', 'market', 'derived', '٨ جرام × عيار ٢١ (محسوب)']);
  }

  try {
    const d = await dahab();
    if (d.k24) rows.push(['DAHAB24K-EGP', d.k24At || fetched, d.k24, 'EGP', 'dahabalyoum-api', 'check', 'quoted', 'تحقق — دهب اليوم']);
    if (d.ounce) rows.push(['XAU-EGP-OZ', d.ounceAt || fetched, d.ounce, 'EGP', 'dahabalyoum-api', 'market', 'quoted', 'أونصة الذهب بالجنيه']);
    if (missing.length && d.k24) {
      for (const k of KARATS) {
        if (k === '24') { rows.push(['GOLD24K-EGP', d.k24At || fetched, d.k24, 'EGP', 'dahabalyoum-api', 'market', 'quoted', 'سعر السوق المقروء (احتياطي)']); continue; }
        rows.push([`GOLD${k}K-EGP`, d.k24At || fetched, Math.round(d.k24 * PURITY[k] * 100) / 100, 'EGP', 'dahabalyoum-api', 'market', 'derived', `محسوبة من عيار ٢٤ × النقاء ${PURITY[k]}`]);
      }
    }
  } catch (e) { errors.push('dahab: ' + e.message); }

  for (const [sym, inst] of [['XAU', 'XAU-USD-OZ'], ['XAG', 'XAG-USD-OZ']]) {
    try {
      const p = await getJson(`https://api.gold-api.com/price/${sym}`);
      rows.push([inst, p.updatedAt || fetched, Number(p.price), 'USD', 'gold-api', 'spot', 'quoted', '']);
    } catch (e) { errors.push(`gold-api ${sym}: ` + e.message); }
  }

  try {
    const f = await fx();
    for (const [inst, v] of Object.entries(f)) {
      rows.push([inst, v.at, Math.round(v.v * 10000) / 10000, 'EGP', v.src, 'official', 'quoted', 'سعر العملة مقابل الجنيه']);
    }
    if (!Object.keys(f).length) errors.push('fx: مفيش عملات');
  } catch (e) { errors.push('fx: ' + e.message); }

  return { rows, errors, fetched };
}

async function store(env, rows) {
  const stmt = env.DB.prepare(
    `INSERT INTO readings (instrument_id, observed_at, value, unit, source_id, source_kind, reliability, note, fetched_at)
     VALUES (?,?,?,?,?,?,?,?,?)
     ON CONFLICT(instrument_id, observed_at, source_id) DO UPDATE SET value=excluded.value, note=excluded.note, fetched_at=excluded.fetched_at`
  );
  const fetched = nowIso();
  await env.DB.batch(rows.map((r) => stmt.bind(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], fetched)));
}

// كاش الـedge لآخر القراءات: المسار ده كان أغلى مستهلك لقراءات D1 (استعلام
// على كل صفوف readings لكل طلب، والموقع بيطلبه مع كل زيارة). الكاش بيقلل
// القراءات لغاية قراءة واحدة كل دقيقتين لكل نقطة edge، ومعاه نسخة في الذاكرة
// بتتقدّم لو D1 وقع بدل ما الصفحة تطلع فاضية.
const LATEST_CACHE_KEY = 'https://mirsad-cache.internal/v1/readings/latest';
// نسخة «آخر قراءة ناجحة» بتعيش أطول من كاش الـ٣٠٠ ثانية: لما D1 تقع (سقف أو خطأ)
// بنقدّمها بعلامة stale بدل ٥٠٣، لأن الواجهة بتحكم على الطزاجة من observed_at نفسه.
const LAST_GOOD_KEY = 'https://mirsad-cache.internal/v1/readings/latest.lastgood';
const LAST_GOOD_TTL = 86400;          // ثانية — يوم كامل نسخة احتياطية للعرض
// رفعنا الكاش من ١٢٠ لـ٣٠٠ ثانية: جمع القراءات نفسه كل ٣٠ دقيقة، فالتأخير
// الأقصى اللي المستخدم شايفه لسه أقل من دورة التحديث، والقراءات على D1 بتنزل للنص.
const LATEST_MAX_AGE = 300;           // ثانية
const LATEST_SWR = 1800;              // stale-while-revalidate
let latestMemo = null;                // { body, at } — آخر استجابة ناجحة في الـisolate

function latestHeaders(cors, extra) {
  return Object.assign({}, cors, {
    'Cache-Control': 'public, max-age=' + LATEST_MAX_AGE + ', stale-while-revalidate=' + LATEST_SWR,
  }, extra || {});
}

async function readingsLatest(request, env, cors) {
  const cache = caches.default;
  const key = new Request(LATEST_CACHE_KEY, { method: 'GET' });
  const hit = await cache.match(key);
  if (hit) {
    const body = await hit.text();
    return new Response(body, { headers: latestHeaders(cors) });
  }
  try {
    const rows = await latest(env);
    const body = JSON.stringify({ generated_at: nowIso(), latest: rows });
    latestMemo = { body, at: Date.now() };
    const stored = new Response(body, {
      headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'public, max-age=' + LATEST_MAX_AGE },
    });
    try { await cache.put(key, stored.clone()); } catch (e) { /* الكاش مش حرج */ }
    // نفس الرد محفوظ كـ«آخر نسخة ناجحة» بعمر أطول.
    try {
      await cache.put(new Request(LAST_GOOD_KEY), new Response(body, {
        headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'public, max-age=' + LAST_GOOD_TTL },
      }));
    } catch (e) { /* الكاش مش حرج */ }
    return new Response(body, { headers: latestHeaders(cors) });
  } catch (e) {
    console.error('readings/latest D1 error: ' + (e && e.message ? e.message : e));
    // D1 واقع: أول حاجة بنجرّب آخر نسخة ناجحة من كاش الحافة (بتفضل عبر الـisolates)،
    // وبعدها من ذاكرة الـisolate. الاتنين بيتقدّموا بعلامة stale صريحة.
    try {
      const lg = await cache.match(new Request(LAST_GOOD_KEY));
      if (lg) {
        const body = (await lg.text()).replace(/^\{/, '{"stale":true,');
        return new Response(body, {
          headers: latestHeaders(cors, { 'X-Mirsad-Stale': '1', 'Cache-Control': 'no-store' }),
        });
      }
    } catch (e2) { /* نكمّل على الذاكرة */ }
    if (latestMemo && Date.now() - latestMemo.at < 24 * 3600 * 1000) {
      const body = latestMemo.body.replace(/^\{/, '{"stale":true,');
      return new Response(body, { headers: latestHeaders(cors, { 'X-Mirsad-Stale': '1' }) });
    }
    return new Response(JSON.stringify({ error: 'readings_unavailable', message: 'القراءات مش متاحة دلوقتي.' }),
      { status: 503, headers: latestHeaders(cors) });
  }
}

async function latest(env) {
  // نفس النتيجة بالظبط، بس بـJOIN على تجميع واحد بدل subquery مرتبط بيتنفّذ
  // لكل صف: مع فهرس (instrument_id, observed_at DESC) ده lookup مش مسح جدول.
  // (قبل كده كل طلب كان بيقرأ كل صفوف readings — سبب استهلاك حد D1.)
  const { results } = await env.DB.prepare(
    `SELECT r.instrument_id, r.observed_at, r.value, r.unit, r.source_id, r.source_kind, r.reliability, r.note
       FROM readings r
       JOIN (SELECT instrument_id, MAX(observed_at) AS mx FROM readings GROUP BY instrument_id) m
         ON m.instrument_id = r.instrument_id AND m.mx = r.observed_at
      ORDER BY r.instrument_id`
  ).all();
  return results || [];
}

// =====================================================================================
// حسابات مرصد: تسجيل الدخول بجوجل + جلسات في D1 + محفوظات المستخدم + تفضيلات الإشعارات
// المسارات: /v1/auth/google, /v1/auth/logout, /v1/auth/logout-all, /v1/me,
//           /v1/favorites, /v1/prefs
// كل مسار بيشتغل بجلسة السيرفر بس، ومقصور على صاحب الجلسة.
// =====================================================================================

const SITE_ORIGIN = 'https://elsayedabosama1-cmyk.github.io';
const SESSION_COOKIE = 'mirsad_session';
const SESSION_TTL_DAYS = 90;
const GOOGLE_JWKS_URL = 'https://www.googleapis.com/oauth2/v3/certs';
const GOOGLE_ISSUERS = ['accounts.google.com', 'https://accounts.google.com'];
const BODY_LIMIT = 16 * 1024;
const MAX_FAVORITES = 500;

const te = new TextEncoder();
const td = new TextDecoder();

function isoNow() { return new Date().toISOString().replace(/\.\d+Z$/, 'Z'); }

function b64uEncode(bytes) {
  let s = '';
  const a = new Uint8Array(bytes);
  for (let i = 0; i < a.length; i += 0x8000) s += String.fromCharCode.apply(null, a.subarray(i, i + 0x8000));
  return btoa(s).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

function b64uDecode(s) {
  let t = String(s).replace(/-/g, '+').replace(/_/g, '/');
  while (t.length % 4) t += '=';
  const bin = atob(t);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function sha256hex(s) {
  const d = await crypto.subtle.digest('SHA-256', te.encode(s));
  return Array.from(new Uint8Array(d)).map((b) => b.toString(16).padStart(2, '0')).join('');
}

// ---------- CORS للمسارات الجديدة (الموقع + التطبيق) ----------
function authOrigins(env) {
  const base = [SITE_ORIGIN, 'null'];
  const extra = env && env.ALLOWED_ORIGINS
    ? String(env.ALLOWED_ORIGINS).split(',').map((s) => s.trim().replace(/\/+$/, '')).filter(Boolean)
    : [];
  return base.concat(extra);
}

function originAllowed(origin, env) {
  if (!origin) return false;
  if (authOrigins(env).includes(origin)) return true;
  // تطبيق أندرويد محلي / WebView احتياطي
  return /^(https?:\/\/localhost(:\d+)?|https?:\/\/127\.0\.0\.1(:\d+)?|capacitor:\/\/localhost)$/.test(origin);
}

function corsFor(request, env) {
  const origin = (request.headers.get('Origin') || '').trim().replace(/\/+$/, '');
  const h = { Vary: 'Origin' };
  if (!originAllowed(origin, env)) return h;
  h['Access-Control-Allow-Origin'] = origin;
  h['Access-Control-Allow-Credentials'] = 'true';
  h['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS';
  h['Access-Control-Allow-Headers'] = 'authorization, content-type, x-requested-with';
  h['Access-Control-Max-Age'] = '86400';
  return h;
}

function apiJson(body, status, extra) {
  return new Response(JSON.stringify(body), {
    status: status || 200,
    headers: {
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
      'Referrer-Policy': 'no-referrer',
      ...(extra || {}),
    },
  });
}

function apiError(code, message, status, extra) {
  return apiJson({ error: { code, message } }, status, extra);
}

async function readJsonBody(request, limit) {
  const raw = await request.text();
  if (raw.length > (limit || BODY_LIMIT)) return { error: 'too_large' };
  if (!raw.trim()) return { value: {} };
  try { return { value: JSON.parse(raw) }; } catch (e) { return { error: 'bad_json' }; }
}

// ---------- التحقق من Google ID token ----------
let jwksCache = { keys: [], fetchedAt: 0, ttl: 3600 };

async function googleKeys(force) {
  const now = Math.floor(Date.now() / 1000);
  if (!force && jwksCache.keys.length && now - jwksCache.fetchedAt < jwksCache.ttl) return jwksCache.keys;
  const r = await fetch(GOOGLE_JWKS_URL, { headers: { Accept: 'application/json' } });
  if (!r.ok) throw new Error('jwks_http_' + r.status);
  const j = await r.json();
  const keys = Array.isArray(j && j.keys) ? j.keys : [];
  if (!keys.length) throw new Error('jwks_empty');
  const cc = (r.headers && r.headers.get && r.headers.get('cache-control')) || '';
  const m = /max-age=(\d+)/.exec(cc);
  const ttl = m ? Math.max(60, Math.min(21600, parseInt(m[1], 10))) : 3600;
  jwksCache = { keys, fetchedAt: now, ttl };
  return keys;
}

async function findGoogleKey(kid) {
  let keys = await googleKeys(false);
  let jwk = keys.find((k) => k && (!kid || k.kid === kid));
  if (!jwk) {
    keys = await googleKeys(true); // مفتاح جديد عند جوجل: تحديث مرة واحدة
    jwk = keys.find((k) => k && (!kid || k.kid === kid));
  }
  return jwk || null;
}

// بيرجع {ok:true, claims} أو {ok:false, status, code, message}
async function verifyGoogleIdToken(token, clientId) {
  if (!clientId) {
    return { ok: false, status: 503, code: 'auth_not_configured', message: 'تسجيل الدخول بجوجل مش متفعّل على السيرفر: GOOGLE_CLIENT_ID مش متظبط.' };
  }
  const parts = String(token || '').split('.');
  if (parts.length !== 3 || !parts[0] || !parts[1] || !parts[2]) {
    return { ok: false, status: 401, code: 'invalid_token', message: 'التوكن مش JWT صالح.' };
  }
  let header, claims;
  try {
    header = JSON.parse(td.decode(b64uDecode(parts[0])));
    claims = JSON.parse(td.decode(b64uDecode(parts[1])));
  } catch (e) {
    return { ok: false, status: 401, code: 'invalid_token', message: 'التوكن مش مقروء.' };
  }
  if (!header || header.alg !== 'RS256') {
    return { ok: false, status: 401, code: 'invalid_token', message: 'خوارزمية التوكن غير مدعومة.' };
  }
  let jwk;
  try { jwk = await findGoogleKey(header.kid); } catch (e) {
    return { ok: false, status: 503, code: 'jwks_unavailable', message: 'تعذّر قراءة مفاتيح جوجل دلوقتي. جرّب تاني.' };
  }
  if (!jwk) return { ok: false, status: 401, code: 'invalid_token', message: 'مفتاح توقيع التوكن مش معروف.' };
  let key;
  try {
    key = await crypto.subtle.importKey(
      'jwk',
      { kty: jwk.kty, n: jwk.n, e: jwk.e, alg: 'RS256', ext: true },
      { name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
      false,
      ['verify'],
    );
  } catch (e) {
    return { ok: false, status: 401, code: 'invalid_token', message: 'مفتاح توقيع جوجل مش صالح.' };
  }
  let sigOk = false;
  try {
    sigOk = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, b64uDecode(parts[2]), te.encode(parts[0] + '.' + parts[1]));
  } catch (e) { sigOk = false; }
  if (!sigOk) return { ok: false, status: 401, code: 'invalid_token', message: 'توقيع التوكن مش صحيح.' };

  const now = Math.floor(Date.now() / 1000);
  if (typeof claims.exp !== 'number' || claims.exp <= now) {
    return { ok: false, status: 401, code: 'token_expired', message: 'التوكن منتهي.' };
  }
  if (typeof claims.iat === 'number' && claims.iat > now + 300) {
    return { ok: false, status: 401, code: 'invalid_token', message: 'وقت إصدار التوكن في المستقبل.' };
  }
  if (typeof claims.nbf === 'number' && claims.nbf > now + 60) {
    return { ok: false, status: 401, code: 'invalid_token', message: 'التوكن لسه مش ساري.' };
  }
  if (!GOOGLE_ISSUERS.includes(String(claims.iss || ''))) {
    return { ok: false, status: 401, code: 'invalid_token', message: 'مصدر التوكن مش جوجل.' };
  }
  const aud = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (!aud.includes(clientId)) {
    return { ok: false, status: 401, code: 'invalid_token', message: 'التوكن مش صادر لتطبيق مرصد.' };
  }
  if (!claims.sub || typeof claims.sub !== 'string') {
    return { ok: false, status: 401, code: 'invalid_token', message: 'التوكن مفيهوش معرّف مستخدم.' };
  }
  if (claims.email_verified === false || claims.email_verified === 'false') {
    return { ok: false, status: 403, code: 'email_not_verified', message: 'إيميل حساب جوجل مش متأكد.' };
  }
  return { ok: true, claims };
}

// ---------- الجلسات ----------
function bearerToken(request) {
  const h = request.headers.get('Authorization') || '';
  const m = /^Bearer\s+(.+)$/i.exec(h.trim());
  return m ? m[1].trim() : '';
}

function cookieToken(request) {
  const raw = request.headers.get('Cookie') || '';
  for (const part of raw.split(';')) {
    const i = part.indexOf('=');
    if (i < 0) continue;
    if (part.slice(0, i).trim() === SESSION_COOKIE) {
      try { return decodeURIComponent(part.slice(i + 1).trim()); } catch (e) { return ''; }
    }
  }
  return '';
}

function requestToken(request) {
  return bearerToken(request) || cookieToken(request);
}

async function createSession(env, userId, request) {
  const token = b64uEncode(crypto.getRandomValues(new Uint8Array(32)));
  const hash = await sha256hex(token);
  const createdAt = isoNow();
  const expiresAt = new Date(Date.now() + SESSION_TTL_DAYS * 86400000).toISOString().replace(/\.\d+Z$/, 'Z');
  const ua = String(request.headers.get('User-Agent') || '').slice(0, 200);
  await env.DB.prepare(
    'INSERT INTO sessions (token_hash, user_id, created_at, expires_at, last_seen_at, user_agent) VALUES (?,?,?,?,?,?)',
  ).bind(hash, userId, createdAt, expiresAt, createdAt, ua).run();
  return { token, hash, expiresAt };
}

// بيرجع {user, tokenHash} أو {error:{status,code,message}}
async function requireUser(env, request) {
  const token = requestToken(request);
  if (!token) return { error: { status: 401, code: 'unauthorized', message: 'محتاج تسجيل دخول.' } };
  const hash = await sha256hex(token);
  const row = await env.DB.prepare(
    `SELECT s.expires_at, s.revoked_at, s.last_seen_at,
            u.id AS user_id, u.email, u.name, u.picture, u.created_at AS user_created_at
       FROM sessions s JOIN users u ON u.id = s.user_id
      WHERE s.token_hash = ?`,
  ).bind(hash).first();
  if (!row) return { error: { status: 401, code: 'unauthorized', message: 'الجلسة مش موجودة.' } };
  if (row.revoked_at) return { error: { status: 401, code: 'session_revoked', message: 'الجلسة اتلغت.' } };
  const exp = Date.parse(row.expires_at);
  if (!exp || exp <= Date.now()) return { error: { status: 401, code: 'session_expired', message: 'الجلسة انتهت.' } };
  if (!row.last_seen_at || Date.parse(row.last_seen_at) < Date.now() - 3600000) {
    await env.DB.prepare('UPDATE sessions SET last_seen_at = ? WHERE token_hash = ?').bind(isoNow(), hash).run();
  }
  return {
    tokenHash: hash,
    user: { id: row.user_id, email: row.email, name: row.name, picture: row.picture, created_at: row.user_created_at },
  };
}

function publicUser(u) {
  return { id: u.id, email: u.email, name: u.name, picture: u.picture, created_at: u.created_at };
}

// ---------- تفضيلات الإشعارات ----------
function defaultPrefs() {
  return { enabled: true, topics: [], sections: [], sources: [], extra: {} };
}

function cleanList(v, maxItems, maxLen) {
  if (!Array.isArray(v)) return null;
  const out = [];
  for (const x of v) {
    if (typeof x !== 'string') return null;
    const s = x.trim();
    if (!s) continue;
    if (s.length > maxLen) continue;
    if (!out.includes(s)) out.push(s);
    if (out.length >= maxItems) break;
  }
  return out;
}

function prefsResponse(row) {
  const base = defaultPrefs();
  if (!row) return { ...base, updated_at: null };
  let stored = {};
  try { stored = JSON.parse(row.prefs_json || '{}') || {}; } catch (e) { stored = {}; }
  return {
    enabled: Number(row.enabled) ? true : false,
    topics: Array.isArray(stored.topics) ? stored.topics : [],
    sections: Array.isArray(stored.sections) ? stored.sections : [],
    sources: Array.isArray(stored.sources) ? stored.sources : [],
    extra: stored.extra && typeof stored.extra === 'object' && !Array.isArray(stored.extra) ? stored.extra : {},
    updated_at: row.updated_at || null,
  };
}

const PREFS_KEYS = ['enabled', 'topics', 'sections', 'sources', 'extra'];

// ---------- المسارات ----------
function isAuthPath(pathname) {
  return pathname === '/v1/me'
    || pathname === '/v1/prefs'
    || pathname.indexOf('/v1/favorites') === 0
    || pathname.indexOf('/v1/auth/') === 0;
}

function wantsCookie(request, url) {
  return url.searchParams.get('cookie') === '1' || request.headers.get('X-Session-Mode') === 'cookie';
}


// ---------- حد المحاولات (rate limiting) على تسجيل الدخول ----------
function clientIp(request) {
  const cf = request.headers.get('CF-Connecting-IP');
  if (cf) return cf.trim();
  const xff = request.headers.get('X-Forwarded-For');
  if (xff) return String(xff).split(',')[0].trim();
  return '';
}

function safeEqualStr(a, b) {
  a = String(a || ''); b = String(b || '');
  if (a.length !== b.length || !a.length) return false;
  let r = 0;
  for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
}

function numEnv(env, name, fallback) {
  const v = env ? env[name] : undefined;
  if (v === undefined || v === null || v === '') return fallback;
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
}

// نافذة منزلقة مخزّنة في D1: {allowed:true} أو {allowed:false, retryAfter}
async function rateLimit(env, bucket, client, max, windowSec) {
  if (!env || !env.DB || !client || !max || max <= 0 || !windowSec || windowSec <= 0) return { allowed: true };
  const nowMs = Date.now();
  const since = new Date(nowMs - windowSec * 1000).toISOString().replace(/\.\d+Z$/, 'Z');
  let used = 0;
  const stale = new Date(nowMs - 3600000).toISOString().replace(/\.\d+Z$/, 'Z');
  try {
    const res = await env.DB.batch([
      env.DB.prepare('DELETE FROM auth_attempts WHERE at < ?').bind(stale),
      env.DB.prepare('DELETE FROM auth_attempts WHERE bucket = ? AND client = ? AND at < ?').bind(bucket, client, since),
      env.DB.prepare('SELECT COUNT(*) AS c FROM auth_attempts WHERE bucket = ? AND client = ?').bind(bucket, client),
    ]);
    const cnt = Array.isArray(res) ? res[2] : null;
    const rows = cnt && cnt.results ? cnt.results : [];
    used = rows.length ? Number(rows[0].c) : 0;
  } catch (e) {
    // fail-closed: لو D1 واقع مش بنعدّي. قبل كده كان بيرجع allowed:true،
    // فحد المحاولات كان بيتقفل بصمت أول ما القاعدة تتعب (حصل فعلًا ٢٤ ديسمبر).
    console.error('ratelimit (fail-closed): ' + (e && e.message ? e.message : e));
    return { allowed: false, retryAfter: windowSec, used: max, max, degraded: true };
  }
  if (used >= max) {
    const row = await env.DB.prepare('SELECT MIN(at) AS m FROM auth_attempts WHERE bucket = ? AND client = ?').bind(bucket, client).first();
    const oldest = row && row.m ? Date.parse(row.m) : 0;
    const retry = oldest ? Math.max(1, Math.ceil((oldest + windowSec * 1000 - nowMs) / 1000)) : windowSec;
    return { allowed: false, retryAfter: Math.min(retry, windowSec), used, max };
  }
  try {
    await env.DB.prepare('INSERT INTO auth_attempts (bucket, client, at) VALUES (?,?,?)').bind(bucket, client, isoNow()).run();
  } catch (e) {
    // لو المحاولة ماتسجلتش، العدّاد مش موثوق → نرفض بدل ما نعدّي بلا حد.
    console.error('ratelimit insert (fail-closed): ' + (e && e.message ? e.message : e));
    return { allowed: false, retryAfter: windowSec, used, max, degraded: true };
  }
  return { allowed: true, used: used + 1, max };
}

function rateLimited(result, cors) {
  const retry = Math.max(1, Math.ceil(result.retryAfter || 60));
  return apiJson({
    error: {
      code: 'rate_limited',
      message: 'محاولات كتير من نفس المصدر. جرّب تاني بعد ' + retry + ' ثانية.',
      retry_after: retry,
    },
  }, 429, { ...cors, 'Retry-After': String(retry) });
}

// ---------- nonce (منع إعادة استخدام توكن جوجل) ----------
const NONCE_RE = /^[A-Za-z0-9_-]{16,128}$/;

// بيرجع null لو تمام، أو {code, status, message}
function nonceProblem(claims, provided, required) {
  const claimNonce = claims && claims.nonce ? String(claims.nonce) : '';
  const given = provided == null ? '' : String(provided).trim();
  if (given && !NONCE_RE.test(given)) {
    return { code: 'invalid_request', status: 400, message: 'nonce لازم يكون من 16 لـ128 حرف (A-Z a-z 0-9 - _).' };
  }
  if (!claimNonce && !given) {
    return required
      ? { code: 'nonce_required', status: 401, message: 'لازم تبعت nonce في الطلب، ونفس القيمة تكون جوه توكن جوجل.' }
      : null;
  }
  if (!claimNonce || !given || !safeEqualStr(claimNonce, given)) {
    return { code: 'nonce_mismatch', status: 401, message: 'nonce اللي في الطلب مش مطابق لللي في توكن جوجل.' };
  }
  return null;
}

async function authGoogle(request, env, url, cors) {
  const body = await readJsonBody(request, 8 * 1024);
  if (body.error === 'bad_json') return apiError('invalid_request', 'الجسم لازم يكون JSON.', 400, cors);
  if (body.error === 'too_large') return apiError('invalid_request', 'الجسم أكبر من اللازم.', 413, cors);
  const b = body.value || {};

  // ١) حد المحاولات لكل IP — قبل أي تحقق أو كتابة
  const ip = clientIp(request);
  const ipLimit = await rateLimit(env, 'google_ip', ip, numEnv(env, 'AUTH_RL_IP_MAX', 30), numEnv(env, 'AUTH_RL_IP_WINDOW', 600));
  if (!ipLimit.allowed) return rateLimited(ipLimit, cors);

  const idToken = b.id_token || b.credential || b.idToken;
  if (!idToken || typeof idToken !== 'string') {
    return apiError('invalid_request', 'ابعت id_token (أو credential) في الجسم.', 400, cors);
  }
  if (!env.GOOGLE_CLIENT_ID) {
    return apiError('auth_not_configured', 'تسجيل الدخول بجوجل مش متفعّل على السيرفر: GOOGLE_CLIENT_ID مش متظبط على الوركر.', 503, cors);
  }
  const v = await verifyGoogleIdToken(idToken, String(env.GOOGLE_CLIENT_ID));
  if (!v.ok) return apiError(v.code, v.message, v.status, cors);

  const c = v.claims;

  // ٢) فحص nonce: لازم يطابق اللي جوه التوكن
  const nonceRequired = String(env.AUTH_NONCE_OPTIONAL || '') !== '1';
  const nonceIssue = nonceProblem(c, b.nonce, nonceRequired);
  if (nonceIssue) return apiError(nonceIssue.code, nonceIssue.message, nonceIssue.status, cors);

  const sub = String(c.sub);

  // ٣) حد المحاولات لكل حساب جوجل
  const subLimit = await rateLimit(env, 'google_sub', sub, numEnv(env, 'AUTH_RL_SUB_MAX', 20), numEnv(env, 'AUTH_RL_SUB_WINDOW', 3600));
  if (!subLimit.allowed) return rateLimited(subLimit, cors);

  const now = isoNow();
  const email = String(c.email || '').trim().toLowerCase().slice(0, 320);
  const name = String(c.name || '').trim().slice(0, 200);
  const picture = String(c.picture || '').trim().slice(0, 1000);
  const verified = c.email_verified === true || c.email_verified === 'true' ? 1 : 0;

  let row = await env.DB.prepare('SELECT id, email, name, picture, created_at FROM users WHERE google_sub = ?').bind(sub).first();
  let isNew = false;
  if (!row) {
    const id = 'u_' + crypto.randomUUID().replace(/-/g, '');
    await env.DB.prepare(
      'INSERT INTO users (id, google_sub, email, email_verified, name, picture, created_at, updated_at, last_login_at) VALUES (?,?,?,?,?,?,?,?,?)',
    ).bind(id, sub, email, verified, name, picture, now, now, now).run();
    row = { id, email, name, picture, created_at: now };
    isNew = true;
  } else {
    await env.DB.prepare(
      'UPDATE users SET email = ?, email_verified = ?, name = ?, picture = ?, updated_at = ?, last_login_at = ? WHERE id = ?',
    ).bind(email || row.email, verified, name || row.name, picture || row.picture, now, now, row.id).run();
    row = { ...row, email: email || row.email, name: name || row.name, picture: picture || row.picture };
  }

  const s = await createSession(env, row.id, request);
  const extra = { ...cors };
  if (wantsCookie(request, url)) {
    extra['Set-Cookie'] = `${SESSION_COOKIE}=${s.token}; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=${SESSION_TTL_DAYS * 86400}`;
  }
  return apiJson({
    token: s.token,
    token_type: 'Bearer',
    expires_at: s.expiresAt,
    user: publicUser(row),
    is_new: isNew,
  }, 200, extra);
}

async function authLogout(request, env, cors, all) {
  const token = requestToken(request);
  if (!token) return apiError('unauthorized', 'محتاج تسجيل دخول.', 401, cors);
  const hash = await sha256hex(token);
  const now = isoNow();
  if (all) {
    const session = await env.DB.prepare('SELECT user_id FROM sessions WHERE token_hash = ?').bind(hash).first();
    if (!session) return apiError('unauthorized', 'الجلسة مش موجودة.', 401, cors);
    await env.DB.prepare('UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL').bind(now, session.user_id).run();
  } else {
    await env.DB.prepare('UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL').bind(now, hash).run();
  }
  const extra = { ...cors };
  extra['Set-Cookie'] = `${SESSION_COOKIE}=; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=0`;
  return apiJson({ revoked: true, all: !!all }, 200, extra);
}

async function meRoute(request, env, cors) {
  const auth = await requireUser(env, request);
  if (auth.error) return apiError(auth.error.code, auth.error.message, auth.error.status, cors);
  const cnt = await env.DB.prepare('SELECT COUNT(*) AS c FROM favorites WHERE user_id = ?').bind(auth.user.id).first();
  return apiJson({ user: publicUser(auth.user), favorites_count: cnt ? Number(cnt.c) : 0 }, 200, cors);
}

// حذف الحساب نهائيًا: المستخدم وكل صفوفه (محفوظات، تفضيلات، جلسات) — حذف فعلي مش تعطيل.
async function deleteMe(request, env, cors) {
  const auth = await requireUser(env, request);
  if (auth.error) return apiError(auth.error.code, auth.error.message, auth.error.status, cors);
  const userId = auth.user.id;

  const subRow = await env.DB.prepare('SELECT google_sub FROM users WHERE id = ?').bind(userId).first();
  const sub = subRow && subRow.google_sub ? String(subRow.google_sub) : '';

  const before = await env.DB.prepare(
    `SELECT (SELECT COUNT(*) FROM favorites WHERE user_id = ?) AS favorites,
            (SELECT COUNT(*) FROM notification_prefs WHERE user_id = ?) AS prefs,
            (SELECT COUNT(*) FROM sessions WHERE user_id = ?) AS sessions`,
  ).bind(userId, userId, userId).first();

  // الأبناء الأول وبعدين المستخدم — بيشتغل سواء الـCASCADE مفعّل أو لأ.
  const stmts = [
    env.DB.prepare('DELETE FROM favorites WHERE user_id = ?').bind(userId),
    env.DB.prepare('DELETE FROM notification_prefs WHERE user_id = ?').bind(userId),
    env.DB.prepare('DELETE FROM sessions WHERE user_id = ?').bind(userId),
    env.DB.prepare('DELETE FROM users WHERE id = ?').bind(userId),
  ];
  if (sub) stmts.push(env.DB.prepare("DELETE FROM auth_attempts WHERE bucket = 'google_sub' AND client = ?").bind(sub));
  await env.DB.batch(stmts);

  const after = await env.DB.prepare(
    `SELECT (SELECT COUNT(*) FROM users WHERE id = ?) AS users,
            (SELECT COUNT(*) FROM favorites WHERE user_id = ?) AS favorites,
            (SELECT COUNT(*) FROM notification_prefs WHERE user_id = ?) AS prefs,
            (SELECT COUNT(*) FROM sessions WHERE user_id = ?) AS sessions`,
  ).bind(userId, userId, userId, userId).first();

  const leftover = after
    ? Number(after.users) + Number(after.favorites) + Number(after.prefs) + Number(after.sessions)
    : 0;
  if (leftover > 0) {
    console.error('deleteMe: leftover rows ' + JSON.stringify(after));
    return apiError('delete_incomplete', 'الحذف ما اكتملش. جرّب تاني، ولو تكرر بلّغ الدعم.', 500, cors);
  }

  const extra = { ...cors };
  extra['Set-Cookie'] = `${SESSION_COOKIE}=; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=0`;
  return apiJson({
    deleted: true,
    user_id: userId,
    removed: {
      favorites: before ? Number(before.favorites) : 0,
      prefs: before ? Number(before.prefs) : 0,
      sessions: before ? Number(before.sessions) : 0,
    },
    at: isoNow(),
  }, 200, extra);
}

async function favoritesList(request, env, cors) {
  const auth = await requireUser(env, request);
  if (auth.error) return apiError(auth.error.code, auth.error.message, auth.error.status, cors);
  const { results } = await env.DB.prepare(
    'SELECT article_id, created_at FROM favorites WHERE user_id = ? ORDER BY created_at DESC, rowid DESC LIMIT ?',
  ).bind(auth.user.id, MAX_FAVORITES).all();
  const favorites = (results || []).map((r) => ({ article_id: r.article_id, created_at: r.created_at }));
  return apiJson({ count: favorites.length, favorites }, 200, cors);
}

function cleanArticleId(v) {
  const s = String(v == null ? '' : v).trim();
  if (!s || s.length > 128) return '';
  if (!/^[A-Za-z0-9_.:-]+$/.test(s)) return '';
  return s;
}

async function favoritesAdd(request, env, cors) {
  const auth = await requireUser(env, request);
  if (auth.error) return apiError(auth.error.code, auth.error.message, auth.error.status, cors);
  const body = await readJsonBody(request, 4 * 1024);
  if (body.error) return apiError('invalid_request', 'الجسم لازم يكون JSON صغير.', 400, cors);
  const b = body.value || {};
  const articleId = cleanArticleId(b.article_id || b.id);
  if (!articleId) return apiError('invalid_request', 'article_id مطلوب (حروف وأرقام و - _ . : بس).', 400, cors);
  const now = isoNow();
  const res = await env.DB.prepare(
    'INSERT OR IGNORE INTO favorites (user_id, article_id, created_at) VALUES (?,?,?)',
  ).bind(auth.user.id, articleId, now).run();
  const created = !!(res && res.meta && res.meta.changes);
  const row = await env.DB.prepare(
    'SELECT article_id, created_at FROM favorites WHERE user_id = ? AND article_id = ?',
  ).bind(auth.user.id, articleId).first();
  return apiJson({
    favorite: { article_id: articleId, created_at: row ? row.created_at : now },
    created,
  }, created ? 201 : 200, cors);
}

async function favoritesDelete(request, env, cors, articleIdRaw) {
  const auth = await requireUser(env, request);
  if (auth.error) return apiError(auth.error.code, auth.error.message, auth.error.status, cors);
  const articleId = cleanArticleId(articleIdRaw);
  if (!articleId) return apiError('invalid_request', 'article_id مطلوب.', 400, cors);
  const res = await env.DB.prepare(
    'DELETE FROM favorites WHERE user_id = ? AND article_id = ?',
  ).bind(auth.user.id, articleId).run();
  const deleted = !!(res && res.meta && res.meta.changes);
  return apiJson({ deleted, article_id: articleId }, 200, cors);
}

async function prefsGet(request, env, cors) {
  const auth = await requireUser(env, request);
  if (auth.error) return apiError(auth.error.code, auth.error.message, auth.error.status, cors);
  const row = await env.DB.prepare(
    'SELECT enabled, prefs_json, updated_at FROM notification_prefs WHERE user_id = ?',
  ).bind(auth.user.id).first();
  return apiJson(prefsResponse(row), 200, cors);
}

async function prefsPut(request, env, cors) {
  const auth = await requireUser(env, request);
  if (auth.error) return apiError(auth.error.code, auth.error.message, auth.error.status, cors);
  const body = await readJsonBody(request, BODY_LIMIT);
  if (body.error === 'bad_json') return apiError('invalid_request', 'الجسم لازم يكون JSON.', 400, cors);
  if (body.error === 'too_large') return apiError('invalid_request', 'الجسم أكبر من 16 كيلو.', 413, cors);
  const b = body.value || {};
  if (typeof b !== 'object' || Array.isArray(b)) return apiError('invalid_request', 'الجسم لازم يكون كائن JSON.', 400, cors);
  const unknown = Object.keys(b).filter((k) => PREFS_KEYS.indexOf(k) < 0);
  if (unknown.length) {
    return apiError('invalid_request', 'مفاتيح غير معروفة: ' + unknown.join(', ') + '. المسموح: ' + PREFS_KEYS.join(', ') + '.', 400, cors);
  }

  const row = await env.DB.prepare(
    'SELECT enabled, prefs_json, updated_at FROM notification_prefs WHERE user_id = ?',
  ).bind(auth.user.id).first();
  const current = prefsResponse(row);

  let enabled = current.enabled;
  if (Object.prototype.hasOwnProperty.call(b, 'enabled')) {
    if (typeof b.enabled !== 'boolean') return apiError('invalid_request', 'enabled لازم يكون true أو false.', 400, cors);
    enabled = b.enabled;
  }
  const next = { topics: current.topics, sections: current.sections, sources: current.sources, extra: current.extra };
  for (const key of ['topics', 'sections', 'sources']) {
    if (!Object.prototype.hasOwnProperty.call(b, key)) continue;
    const list = cleanList(b[key], 200, 120);
    if (list === null) return apiError('invalid_request', key + ' لازم يكون مصفوفة نصوص.', 400, cors);
    next[key] = list;
  }
  if (Object.prototype.hasOwnProperty.call(b, 'extra')) {
    if (!b.extra || typeof b.extra !== 'object' || Array.isArray(b.extra)) {
      return apiError('invalid_request', 'extra لازم يكون كائن JSON.', 400, cors);
    }
    next.extra = { ...current.extra, ...b.extra };
  }
  const prefsJson = JSON.stringify(next);
  if (prefsJson.length > BODY_LIMIT) return apiError('invalid_request', 'التفضيلات أكبر من 16 كيلو.', 413, cors);

  const now = isoNow();
  await env.DB.prepare(
    `INSERT INTO notification_prefs (user_id, enabled, prefs_json, updated_at) VALUES (?,?,?,?)
     ON CONFLICT(user_id) DO UPDATE SET enabled = excluded.enabled, prefs_json = excluded.prefs_json, updated_at = excluded.updated_at`,
  ).bind(auth.user.id, enabled ? 1 : 0, prefsJson, now).run();

  return apiJson({ enabled, ...next, updated_at: now }, 200, cors);
}

async function handleAuth(request, env, url) {
  const path = url.pathname.replace(/\/+$/, '') || '/';
  const method = request.method.toUpperCase();
  const cors = corsFor(request, env);

  if (method === 'OPTIONS') {
    return new Response(null, {
      status: 204,
      headers: {
        ...cors,
        'Access-Control-Allow-Methods': 'GET, POST, PUT, DELETE, OPTIONS',
        'Access-Control-Allow-Headers': 'authorization, content-type, x-requested-with',
        'Access-Control-Max-Age': '86400',
      },
    });
  }

  if (path === '/v1/auth/google' && method === 'POST') return authGoogle(request, env, url, cors);
  if (path === '/v1/auth/logout' && method === 'POST') return authLogout(request, env, cors, false);
  if (path === '/v1/auth/logout-all' && method === 'POST') return authLogout(request, env, cors, true);

  if (path === '/v1/me') {
    if (method === 'GET') return meRoute(request, env, cors);
    if (method === 'DELETE') return deleteMe(request, env, cors);
    return apiError('method_not_allowed', 'الطريقة مش مدعومة.', 405, cors);
  }

  if (path === '/v1/favorites') {
    if (method === 'GET') return favoritesList(request, env, cors);
    if (method === 'POST') return favoritesAdd(request, env, cors);
    if (method === 'DELETE') return favoritesDelete(request, env, cors, url.searchParams.get('article_id'));
    return apiError('method_not_allowed', 'الطريقة مش مدعومة.', 405, cors);
  }
  const favMatch = /^\/v1\/favorites\/([^/]+)$/.exec(path);
  if (favMatch) {
    if (method === 'DELETE') {
      let id = favMatch[1];
      try { id = decodeURIComponent(id); } catch (e) { /* سيبها زي ما هي */ }
      return favoritesDelete(request, env, cors, id);
    }
    return apiError('method_not_allowed', 'الطريقة مش مدعومة.', 405, cors);
  }

  if (path === '/v1/prefs') {
    if (method === 'GET') return prefsGet(request, env, cors);
    if (method === 'PUT' || method === 'POST') return prefsPut(request, env, cors);
    return apiError('method_not_allowed', 'الطريقة مش مدعومة.', 405, cors);
  }

  return apiError('not_found', 'المسار مش موجود.', 404, cors);
}

export default {
  async scheduled(event, env, ctx) {
    const { rows, errors } = await collect();
    if (!rows.length) { console.error('readings: مفيش صفوف — ' + errors.join(' | ')); return; }
    await store(env, rows);
    console.log(`readings: ${rows.length} rows | errors: ${errors.length} | ${errors.join(' | ')}`);
  },

  async fetch(request, env) {
    const url = new URL(request.url);

    // مسارات الحسابات — معزولة تمامًا عن مسارات القراءات اللي تحت.
    if (isAuthPath(url.pathname)) {
      try {
        return await handleAuth(request, env, url);
      } catch (e) {
        console.error('auth: ' + (e && e.stack ? e.stack : e));
        return apiError('internal', 'حصل خطأ غير متوقع.', 500, corsFor(request, env));
      }
    }

    const cors = {
      'Access-Control-Allow-Origin': SITE,
      'Access-Control-Allow-Methods': 'GET, OPTIONS',
      'Access-Control-Allow-Headers': 'content-type, authorization',
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'public, max-age=60',
    };
    if (request.method === 'OPTIONS') return new Response(null, { headers: cors });
    if (url.pathname === '/v1/readings/latest') {
      return readingsLatest(request, env, cors);
    }
    if (url.pathname === '/v1/readings/collect' && request.method === 'POST') {
      const tok = request.headers.get('authorization') || '';
      if (!env.READINGS_TOKEN || tok !== 'Bearer ' + env.READINGS_TOKEN) {
        return new Response(JSON.stringify({ error: 'unauthorized' }), { status: 401, headers: cors });
      }
      const { rows, errors } = await collect();
      if (rows.length) await store(env, rows);
      return new Response(JSON.stringify({ stored: rows.length, errors }), { headers: cors });
    }
    return new Response(JSON.stringify({ ok: true, service: 'mirsad-readings', endpoint: '/v1/readings/latest' }), { headers: cors });
  },
};

// للاختبارات فقط — الـruntime بيتجاهل التصديرات الإضافية دي.
export const __test = { verifyGoogleIdToken, corsFor, isAuthPath, prefsResponse, cleanArticleId, rateLimit, nonceProblem, clientIp, authGoogle, deleteMe, readingsLatest };
