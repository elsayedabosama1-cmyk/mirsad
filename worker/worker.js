// مِرصد – وسيط الدخول والصلاحيات (Cloudflare Worker)
// يخزّن الحسابات في KV (الربط: USERS)، ويكتب في GitHub بالسر GITHUB_TOKEN بدل ما التطبيق يشيل أي مفتاح.
const REPO_DEFAULT = 'elsayedabosama1-cmyk/mirsad', BR_DEFAULT = 'main';
const ROLES = { chairman: 'رئيس مجلس الإدارة', editor_in_chief: 'رئيس التحرير', editor: 'محرر / صحفي', reporter: 'مراسل' };
const SENIOR = ['chairman', 'editor_in_chief'];
const te = new TextEncoder(), td = new TextDecoder();

// النطاقات المسموح لها تكلّم الـWorker. التعديل من متغير البيئة ALLOWED_ORIGINS (مفصول بفواصل).
const DEFAULT_ORIGINS = ['https://elsayedabosama1-cmyk.github.io', 'https://media-command-center.elsayedabosama1.workers.dev'];
const CORS_METHODS = 'GET, POST, PUT, PATCH, DELETE, OPTIONS';
const CORS_HEADERS = 'Authorization, Content-Type';
const origins = (env) => (env.ALLOWED_ORIGINS ? String(env.ALLOWED_ORIGINS).split(',') : DEFAULT_ORIGINS).map((s) => s.trim().replace(/\/+$/, '')).filter(Boolean);
function corsFor(req, env) {
  const origin = (req.headers.get('Origin') || '').trim().replace(/\/+$/, '');
  if (!origin) return { Vary: 'Origin' }; // نفس الأصل، أو curl، أو طلب من غير متصفح
  if (origins(env).includes(origin)) {
    return {
      'Access-Control-Allow-Origin': origin,
      'Access-Control-Allow-Headers': CORS_HEADERS,
      'Access-Control-Allow-Methods': CORS_METHODS,
      'Access-Control-Max-Age': '86400',
      Vary: 'Origin',
    };
  }
  return null; // أصل غير مسموح
}

const b64 = (buf) => { let s = ''; const a = new Uint8Array(buf); for (let i = 0; i < a.length; i += 0x8000) s += String.fromCharCode.apply(null, a.subarray(i, i + 0x8000)); return btoa(s); };
const unb64 = (s) => Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
const b64u = (buf) => b64(buf).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const unb64u = (s) => unb64(s.replace(/-/g, '+').replace(/_/g, '/') + '==='.slice((s.length + 3) % 4));

const J = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer' } });
const ERR = (m, s = 400) => J({ message: m }, s);

async function hmac(secret, data) {
  const k = await crypto.subtle.importKey('raw', te.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign', 'verify']);
  return k;
}
async function signJWT(p, secret) {
  const h = b64u(te.encode(JSON.stringify({ alg: 'HS256', typ: 'JWT' }))), b = b64u(te.encode(JSON.stringify(p)));
  const k = await hmac(secret);
  return h + '.' + b + '.' + b64u(await crypto.subtle.sign('HMAC', k, te.encode(h + '.' + b)));
}
async function verifyJWT(t, secret) {
  try {
    const [h, b, s] = t.split('.'); if (!h || !b || !s) return null;
    const k = await hmac(secret);
    if (!(await crypto.subtle.verify('HMAC', k, unb64u(s), te.encode(h + '.' + b)))) return null;
    const p = JSON.parse(td.decode(unb64u(b)));
    return p.exp > Date.now() / 1000 ? p : null;
  } catch (e) { return null; }
}
async function pbkdf2(pw, salt) {
  const k = await crypto.subtle.importKey('raw', te.encode(pw), 'PBKDF2', false, ['deriveBits']);
  return b64(await crypto.subtle.deriveBits({ name: 'PBKDF2', salt, iterations: 100000, hash: 'SHA-256' }, k, 256));
}
const ukey = (e) => 'u:' + String(e).trim().toLowerCase();
const okEmail = (e) => /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(e);
const pub = (u) => ({ email: u.email, name: u.name, role: u.role, roleName: ROLES[u.role], active: u.active, created: u.created });
const safeEq = (a, b) => {
  a = String(a || ''); b = String(b || '');
  if (a.length !== b.length || !a.length) return false;
  let r = 0; for (let i = 0; i < a.length; i++) r |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return r === 0;
};

async function mkUser(env, { email, name, role, password }) {
  email = String(email || '').trim().toLowerCase();
  if (!okEmail(email)) throw new Error('الإيميل مش صحيح');
  if (!ROLES[role]) throw new Error('الدور مش معروف');
  // لازم نص صريح: القيمة الرقمية مالهاش length فكانت بتعدي الفحص
  if (typeof password !== 'string' || password.length < 8) throw new Error('كلمة السر لازم 8 حروف أو أكتر');
  if (!String(name || '').trim()) throw new Error('اكتب الاسم');
  if (await env.USERS.get(ukey(email))) throw new Error('الإيميل ده موجود قبل كده');
  const salt = crypto.getRandomValues(new Uint8Array(16));
  const u = { email, name: String(name).trim(), role, salt: b64(salt), hash: await pbkdf2(password, salt), active: true, created: Date.now(), fails: 0, lock: 0 };
  await env.USERS.put(ukey(email), JSON.stringify(u));
  return u;
}
// سجل التدقيق: كل محاولة دخول (ناجحة أو فاشلة)، وكل محاولة مرفوضة، وكل كتابة أو حذف.
async function audit(env, user, act, ip) {
  const id = 'a:' + String(9e15 - Date.now()).padStart(16, '0') + Math.random().toString(36).slice(2, 6);
  const row = { at: Date.now(), by: (user && user.email) || '', name: (user && user.name) || '', role: (user && user.role) || '', act: String(act || '').slice(0, 300) };
  if (ip) row.ip = String(ip).slice(0, 60);
  await env.USERS.put(id, JSON.stringify(row), { expirationTtl: 60 * 60 * 24 * 365 });
}
const deny = async (env, user, msg, act, ip) => { await audit(env, user, act || ('مرفوض: ' + msg), ip); return ERR(msg, 403); };

// حدّ محاولات الدخول على D1 (قاعدة mirsad-auth، جدول login_attempts).
// كل محاولة بتزيد العدّاد في جملة SQL واحدة ذرية — مفيش قراءة-تعديل-كتابة،
// فمحاولات متوازية مابتضيّعش (ده اللي كان بيحصل على KV).
async function loginRateHit(env, key, limit, windowSeconds) {
  const now = Date.now(), resetAt = now + windowSeconds * 1000;
  const row = await env.AUTH_DB.prepare(
    `INSERT INTO login_attempts (key, n, expires_at) VALUES (?1, 1, ?2)
     ON CONFLICT(key) DO UPDATE SET
       n = CASE WHEN login_attempts.expires_at <= ?3 THEN 1 ELSE login_attempts.n + 1 END,
       expires_at = CASE WHEN login_attempts.expires_at <= ?3 THEN excluded.expires_at ELSE login_attempts.expires_at END
     RETURNING n, expires_at`
  ).bind(key, resetAt, now).first();
  const n = row ? Number(row.n) : 0;
  // تنظيف كسول: نسبة صغيرة من الطلبات بتمسح الصفوف المنتهية بدل ما الجدول يكبر.
  if (Math.random() < 0.01) {
    try { await env.AUTH_DB.prepare('DELETE FROM login_attempts WHERE expires_at <= ?1').bind(now).run(); } catch (e) { /* مش حرج */ }
  }
  return { allowed: n <= limit, n };
}

async function loginRateReset(env, key) {
  try { await env.AUTH_DB.prepare('DELETE FROM login_attempts WHERE key = ?1').bind(key).run(); } catch (e) { /* مش حرج */ }
}

async function hasOtherActiveChairman(env, excludedEmail) {
  const list = await env.USERS.list({ prefix: 'u:' });
  for (const key of list.keys) {
    const raw = await env.USERS.get(key.name);
    if (!raw) continue;
    const candidate = JSON.parse(raw);
    if (candidate.email !== excludedEmail && candidate.role === 'chairman' && candidate.active) return true;
  }
  return false;
}

// ===== التحقق من تعديلات news.json حسب الدور =====
const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
function checkNews(user, oldDb, newDb, msg) {
  if (!newDb || !Array.isArray(newDb.news) || newDb.news.length > 20000) throw new Error('بيانات الأخبار غير صالحة أو تجاوزت الحد المسموح');
  const ids = new Set();
  for (const item of newDb.news) {
    if (!item || typeof item !== 'object' || Array.isArray(item)) throw new Error('سجل خبر غير صالح');
    if (typeof item.id !== 'string' || !item.id.trim() || item.id.length > 128 || ids.has(item.id)) throw new Error('معرّف خبر مفقود أو مكرر أو غير صالح');
    ids.add(item.id);
    if (typeof item.t !== 'string' || !item.t.trim() || item.t.length > 1000) throw new Error('عنوان خبر مفقود أو غير صالح');
    if (!['review', 'draft', 'returned', 'rejected', 'published', 'scheduled'].includes(item.st)) throw new Error('حالة خبر غير معروفة');
    if (item.b != null && (typeof item.b !== 'string' || item.b.length > 200000)) throw new Error('محتوى خبر غير صالح');
  }
  if (new TextEncoder().encode(JSON.stringify(newDb)).length > 12 * 1024 * 1024) throw new Error('حجم قاعدة الأخبار تجاوز الحد المسموح');
  const senior = SENIOR.includes(user.role), olds = new Map((oldDb.news || []).map((n) => [n.id, n])), news = newDb.news;
  const approvals = [];
  if (!senior) {
    for (const k of new Set([...Object.keys(oldDb), ...Object.keys(newDb)])) {
      if (['news', 'log', 'version'].includes(k)) continue;
      if (!same(oldDb[k], newDb[k])) throw new Error('مش من صلاحيتك تعدّل (' + k + ')');
    }
    const ids = new Set(news.map((n) => n.id));
    for (const id of olds.keys()) if (!ids.has(id)) throw new Error('مش من صلاحيتك تحذف أخبار');
    for (const n of news) {
      const o = olds.get(n.id);
      if (!o) {
        if (!['review', 'draft'].includes(n.st)) throw new Error('الخبر الجديد لازم يتبعت للمراجعة، النشر لرئيس التحرير');
        n.by = user.name; n.byE = user.email; n.rn = '';
      } else if (!same(o, n)) {
        if (o.byE !== user.email) throw new Error('تقدر تعدّل أخبارك بس');
        if (!['review', 'returned', 'rejected', 'draft'].includes(o.st)) throw new Error('الخبر ده اتنشر، التعديل لرئيس التحرير');
        if (n.st !== 'review' && n.st !== 'draft') throw new Error('بعد التعديل ابعته للمراجعة');
        n.by = o.by; n.byE = o.byE; n.rn = o.rn;
      }
    }
  } else {
    for (const n of news) {
      const o = olds.get(n.id);
      if (!o) { n.byE = n.byE || user.email; n.by = n.by || user.name } else if (!same(o, n) && n.st !== o.st) { n.rb = user.name; n.rbE = user.email; n.rbAt = Date.now() }
      // خبر مستورد من RSS: أول نشر لازم يتحمّل قرار موثّق (مين/إمتى) على الخبر وفي السجل
      if (n.st === 'published' && (n.origin === 'rss' || n.auto === 1 || n.inboxId) && !n.autoPublished && (!o || o.st !== 'published')) {
        if (!n.approval || !n.approval.byE) n.approval = { by: user.name, byE: user.email, role: user.role, at: Date.now(), via: 'platform' };
        approvals.push({ at: Date.now(), by: user.name, role: user.role, act: 'اعتماد نشر خبر مستورد: ' + String(n.t || '').slice(0, 120) });
      }
    }
  }
  newDb.log = approvals.concat([{ at: Date.now(), by: user.name, role: user.role, act: msg }], oldDb.log || []).slice(0, 300);
  return newDb;
}

// ===== الملفات: مسارات مسموحة وأنواع مسموحة =====
const PATH_OK = /^(data|photos|files)(\/[^\/\\\0]+)*$/;
const EXT_OK = /\.(jpe?g|png|webp|gif|avif|mp4|webm|mov|m4v|mp3|m4a|wav|pdf|docx?|xlsx?|pptx?|txt|csv|json)$/i;
function headOf(b64str) { try { return td.decode(unb64(String(b64str || '').slice(0, 400))).replace(/^\uFEFF/, '').trimStart().toLowerCase(); } catch (e) { return ''; } }
function uploadProblem(sub, content) {
  if (!EXT_OK.test(sub)) return 'نوع الملف غير مسموح (صور، فيديو، صوت، PDF، مستندات، نص فقط)';
  const head = headOf(content);
  if (head.startsWith('<!doctype html') || head.startsWith('<html') || head.startsWith('<script') || head.startsWith('<svg') || head.startsWith('<?php')) return 'محتوى صفحة أو سكربت مرفوض';
  return '';
}

async function ghFetch(env, method, path, body) {
  const repo = env.REPO || REPO_DEFAULT;
  return fetch('https://api.github.com/repos/' + repo + path, { method, headers: { Authorization: 'Bearer ' + env.GITHUB_TOKEN, Accept: 'application/vnd.github+json', 'User-Agent': 'mirsad-worker', 'Content-Type': 'application/json' }, body: body ? JSON.stringify(body) : undefined });
}
const relay = async (r) => new Response([204, 205, 304].includes(r.status) ? null : await r.text(), { status: r.status, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' } });

async function proxy(env, user, req, sub, ip) {
  const BR = env.BRANCH || BR_DEFAULT, senior = SENIOR.includes(user.role), m = req.method;
  if (sub === 'actions/import') {
    if (!senior || m !== 'POST') return deny(env, user, 'مش من صلاحيتك', 'مرفوض: تشغيل الاستيراد', ip);
    const r = await ghFetch(env, 'POST', '/actions/workflows/import-news.yml/dispatches', { ref: BR });
    await audit(env, user, 'تشغيل الاستيراد', ip); return relay(r);
  }
  if (!PATH_OK.test(sub) || sub.includes('..')) return deny(env, user, 'مسار غير مسموح', 'مرفوض: مسار ' + sub, ip);
  if (m === 'GET') {
    const open = sub === 'data' || sub === 'data/news.json';
    if (!open && !(senior && sub.startsWith('data/'))) return deny(env, user, 'مش من صلاحيتك', 'مرفوض: قراءة ' + sub, ip);
    return relay(await ghFetch(env, 'GET', '/contents/' + sub + '?ref=' + BR));
  }
  const body = await req.json().catch(() => null);
  if (!body) return ERR('طلب غير صالح');
  const msg = String(body.message || 'Update').slice(0, 200);
  if (m === 'PUT') {
    if (sub === 'data/news.json') {
      const cur = await ghFetch(env, 'GET', '/contents/data/news.json?ref=' + BR);
      if (cur.status !== 200) return relay(cur);
      const cj = await cur.json();
      if (body.sha && body.sha !== cj.sha) return ERR('تعارض في الحفظ', 409);
      const oldDb = JSON.parse(td.decode(unb64(cj.content.replace(/\n/g, '')))); let newDb;
      try { newDb = JSON.parse(td.decode(unb64(body.content))); newDb = checkNews(user, oldDb, newDb, msg) } catch (e) { await audit(env, user, 'مرفوض: ' + e.message, ip); return ERR(e.message, 403) }
      const w = await ghFetch(env, 'PUT', '/contents/data/news.json', { message: msg + ' [' + user.email + ']', content: b64(te.encode(JSON.stringify(newDb))), branch: BR, sha: cj.sha });
      await audit(env, user, msg, ip); return relay(w);
    }
    if (sub.startsWith('data/')) {
      if (!senior) return deny(env, user, 'مش من صلاحيتك', 'مرفوض: كتابة ' + sub, ip);
    } else {
      if (body.sha && !senior) return deny(env, user, 'مش من صلاحيتك تستبدل ملف موجود', 'مرفوض: استبدال ' + sub, ip);
      if (typeof body.content !== 'string') return ERR('الملف غير صالح', 400);
      const bad = uploadProblem(sub, body.content);
      if (bad) { await audit(env, user, 'مرفوض: رفع ' + sub + ' (' + bad + ')', ip); return ERR(bad, 415); }
    }
    if (typeof body.content !== 'string' || body.content.length > 14e6) return ERR('الملف كبير أو غير صالح', 413);
    const w = await ghFetch(env, 'PUT', '/contents/' + sub, { message: msg + ' [' + user.email + ']', content: body.content, branch: BR, ...(body.sha ? { sha: body.sha } : {}) });
    await audit(env, user, msg + ' ← ' + sub, ip); return relay(w);
  }
  if (m === 'DELETE') {
    if (!senior || sub.startsWith('data/')) return deny(env, user, 'مش من صلاحيتك', 'مرفوض: حذف ' + sub, ip);
    const w = await ghFetch(env, 'DELETE', '/contents/' + sub, { message: msg, branch: BR, sha: body.sha });
    await audit(env, user, 'حذف ' + sub, ip); return relay(w);
  }
  return ERR('غير مسموح', 405);
}

async function auth(req, env) {
  const h = req.headers.get('Authorization') || '', t = h.startsWith('Bearer ') ? h.slice(7) : '';
  const p = t && await verifyJWT(t, env.JWT_SECRET); if (!p) return null;
  const raw = await env.USERS.get(ukey(p.email)); if (!raw) return null;
  const u = JSON.parse(raw); return u.active ? u : null;
}

async function route(req, env) {
  if (!env.JWT_SECRET || !env.GITHUB_TOKEN || !env.USERS) return ERR('الخادم مش متظبط: ناقص JWT_SECRET أو GITHUB_TOKEN أو USERS', 500);
  const ip = req.headers.get('cf-connecting-ip') || '';
  const url = new URL(req.url), path = url.pathname.replace(/\/+$/, '') || '/';
  try {
    if (path === '/' && req.method === 'GET') return J({ ok: true, app: 'mirsad-api' });
    if (path === '/login' && req.method === 'POST') {
      const { email, password } = await req.json().catch(() => ({}));
      const normalizedEmail = String(email || '').trim().toLowerCase();
      if (!env.AUTH_DB) {
        // مفيش ربط AUTH_DB: الحد مش شغال، فبنرفض بدل ما نعدّي من غير حماية.
        return ERR('خدمة حد المحاولات مش مضبوطة على السيرفر', 503);
      }
      const ipHit = await loginRateHit(env, 'ip:' + (ip || 'unknown'), 20, 300);
      const emailHit = await loginRateHit(env, 'email:' + normalizedEmail, 8, 900);
      if (!ipHit.allowed || !emailHit.allowed) {
        await audit(env, { email: normalizedEmail }, 'رفض تسجيل الدخول: تجاوز حد المحاولات', ip);
        return ERR('محاولات دخول كثيرة. انتظر قليلًا ثم أعد المحاولة.', 429);
      }
      const raw = normalizedEmail && await env.USERS.get(ukey(normalizedEmail));
      if (!raw) { await audit(env, { email: String(email || '').trim().toLowerCase() }, 'محاولة دخول فاشلة: الحساب مش موجود', ip); return ERR('الإيميل أو كلمة السر غلط', 401); }
      const u = JSON.parse(raw);
      if (u.lock > Date.now()) { await audit(env, u, 'محاولة دخول على حساب مقفول', ip); return ERR('الحساب مقفول مؤقتًا بعد محاولات غلط، جرّب بعد شوية', 429); }
      if (!u.active) { await audit(env, u, 'محاولة دخول على حساب مجمّد', ip); return ERR('الحساب مجمّد، كلّم رئيس المجلس', 403); }
      if (typeof password !== 'string' || !password
          || await pbkdf2(password, unb64(u.salt)) !== u.hash) {
        u.fails = (u.fails || 0) + 1; if (u.fails >= 5) { u.lock = Date.now() + 10 * 60e3; u.fails = 0 }
        await env.USERS.put(ukey(email), JSON.stringify(u));
        await audit(env, u, 'محاولة دخول فاشلة: كلمة سر غلط', ip);
        return ERR('الإيميل أو كلمة السر غلط', 401);
      }
      if (u.fails) { u.fails = 0; await env.USERS.put(ukey(email), JSON.stringify(u)) }
      const token = await signJWT({ email: u.email, iat: Math.floor(Date.now() / 1000), exp: Math.floor(Date.now() / 1000) + 12 * 3600 }, env.JWT_SECRET);
      await loginRateReset(env, 'email:' + normalizedEmail);
      await audit(env, u, 'تسجيل دخول', ip); return J({ token, user: pub(u) });
    }
    if (path === '/bootstrap' && req.method === 'POST') {
      const b = await req.json().catch(() => ({}));
      // حد معدّل قبل أي سجل تدقيق: محاولات بمفتاح غلط كانت بتكتب سجل KV لكل
      // محاولة بمدة سنة، فأي حد خارجي يقدر ينفخ مساحة KV بالتكرار.
      if (!env.AUTH_DB) return ERR('خدمة حد المحاولات مش مضبوطة على السيرفر', 503);
      const bootIp = await loginRateHit(env, 'boot:ip:' + (ip || 'unknown'), 5, 900);
      const bootAll = await loginRateHit(env, 'boot:all', 30, 900);
      if (!bootIp.allowed || !bootAll.allowed) {
        return ERR('محاولات إعداد كثيرة. انتظر ربع ساعة ثم أعد المحاولة.', 429);
      }
      if (!env.BOOTSTRAP_KEY || !safeEq(b.key, env.BOOTSTRAP_KEY)) { await audit(env, { email: String(b.email || '').trim().toLowerCase() }, 'مرفوض: مفتاح إعداد غلط', ip); return ERR('مفتاح الإعداد غلط', 403); }
      const list = await env.USERS.list({ prefix: 'u:' });
      for (const k of list.keys) { const u = JSON.parse(await env.USERS.get(k.name)); if (u.role === 'chairman') return ERR('حساب رئيس المجلس موجود بالفعل', 409) }
      const u = await mkUser(env, { ...b, role: 'chairman' }); await audit(env, u, 'إنشاء حساب رئيس المجلس', ip); return J({ user: pub(u) }, 201);
    }
    const user = await auth(req, env);
    if (!user) return ERR('سجّل دخول تاني', 401);
    if (path === '/me') return J({ user: pub(user) });
    if (path === '/users') {
      if (user.role !== 'chairman') return deny(env, user, 'لرئيس المجلس بس', 'مرفوض: إدارة المستخدمين', ip);
      if (req.method === 'GET') { const l = await env.USERS.list({ prefix: 'u:' }); return J({ users: (await Promise.all(l.keys.map(async (k) => pub(JSON.parse(await env.USERS.get(k.name)))))), roles: ROLES }) }
      if (req.method === 'POST') { const u = await mkUser(env, await req.json()); await audit(env, user, 'إنشاء حساب ' + u.email + ' (' + ROLES[u.role] + ')', ip); return J({ user: pub(u) }, 201) }
      if (req.method === 'PATCH') {
        const b = await req.json(), raw = await env.USERS.get(ukey(b.email)); if (!raw) return ERR('الحساب مش موجود', 404);
        const u = JSON.parse(raw);
        const removesChairman = u.role === 'chairman' && (b.active === false || (b.role && b.role !== 'chairman'));
        if (removesChairman && !(await hasOtherActiveChairman(env, u.email))) return ERR('لا يمكن تعطيل أو تخفيض صلاحية آخر حساب رئيس مجلس إدارة نشط', 409);
        if (u.email === user.email && (b.active === false || (b.role && b.role !== 'chairman'))) return ERR('ماينفعش تجمّد أو تنزّل دور حسابك', 400);
        if (b.role) { if (!ROLES[b.role]) return ERR('الدور مش معروف'); u.role = b.role }
        if (typeof b.active === 'boolean') u.active = b.active;
        if (b.name) u.name = String(b.name).trim();
        if (b.password !== undefined) {
          if (typeof b.password !== 'string' || b.password.length < 8) return ERR('كلمة السر لازم 8 حروف أو أكتر');
          const s = crypto.getRandomValues(new Uint8Array(16)); u.salt = b64(s); u.hash = await pbkdf2(b.password, s); u.fails = 0; u.lock = 0
        }
        await env.USERS.put(ukey(u.email), JSON.stringify(u)); await audit(env, user, 'تعديل حساب ' + u.email, ip); return J({ user: pub(u) });
      }
    }
    if (path === '/audit') {
      if (!SENIOR.includes(user.role)) return deny(env, user, 'مش من صلاحيتك', 'مرفوض: قراءة سجل التدقيق', ip);
      const l = await env.USERS.list({ prefix: 'a:', limit: 200 });
      return J({ log: await Promise.all(l.keys.map(async (k) => JSON.parse(await env.USERS.get(k.name)))) });
    }
    if (path.startsWith('/gh/')) return proxy(env, user, req, decodeURIComponent(path.slice(4)), ip);
    return ERR('مش موجود', 404);
  } catch (e) { return ERR(e.message || 'خطأ', 500) }
}

export default {
  async fetch(req, env) {
    const H = corsFor(req, env);
    if (H === null) return new Response(JSON.stringify({ message: 'الأصل غير مسموح' }), { status: 403, headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'no-store' } });
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: H });
    const res = await route(req, env);
    const out = new Response(res.body, res);
    for (const [k, v] of Object.entries(H)) out.headers.set(k, v);
    return out;
  },
};
