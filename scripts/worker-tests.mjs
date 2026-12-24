// اختبارات محلية للـWorker: node scripts/worker-tests.mjs
// بتشغّل worker.js كوحدة من غير نشر، ببيئة وهمية وبـstub لـGitHub API.
import { readFile } from 'node:fs/promises';
const source = await readFile(new URL('../worker/worker.js', import.meta.url), 'utf8');
const worker = (await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'))).default;

const store = new Map();

// Stub لـD1 (جدول login_attempts): الحدّ بقى fail-closed على AUTH_DB، فمن غير
// الـstub ده كل دخول بيرجع 503 في الاختبار. بيتصرف زي الجدول الحقيقي:
// عدّاد لكل مفتاح بنافذة زمنية، والكتابة الذرية بترجع الصف بعد التحديث.
const attempts = new Map();
const AUTH_DB = {
  prepare(sql) {
    const st = { params: [] };
    st.bind = (...p) => { st.params = p; return st; };
    st.first = async () => {
      if (/INSERT INTO login_attempts/i.test(sql)) {
        const [key, resetAt, now] = st.params;
        let cur = attempts.get(key);
        if (!cur || cur.expires_at <= now) cur = { n: 1, expires_at: resetAt };
        else cur = { n: cur.n + 1, expires_at: cur.expires_at };
        attempts.set(key, cur);
        return { n: cur.n, expires_at: cur.expires_at };
      }
      return null;
    };
    st.run = async () => {
      if (/DELETE FROM login_attempts WHERE expires_at <=/i.test(sql)) {
        const now = st.params[0];
        for (const [k, v] of attempts) if (v.expires_at <= now) attempts.delete(k);
      } else if (/DELETE FROM login_attempts WHERE key =/i.test(sql)) {
        attempts.delete(st.params[0]);
      }
      return { success: true };
    };
    return st;
  },
};

const env = {
  AUTH_DB,
  JWT_SECRET: 'test-secret', GITHUB_TOKEN: 'test-token', BOOTSTRAP_KEY: 'bk-123',
  USERS: {
    async get(k) { return store.has(k) ? store.get(k) : null; },
    async put(k, v) { store.set(k, v); },
    async list(o = {}) {
      const prefix = o.prefix || '', limit = o.limit || 1000;
      return { keys: [...store.keys()].filter((k) => k.startsWith(prefix)).sort().slice(0, limit).map((name) => ({ name })) };
    },
  },
};

// GitHub API stub
const ghCalls = [];
const ghBodies = [];
globalThis.fetch = async (url, init = {}) => {
  ghCalls.push(init.method + ' ' + String(url).replace('https://api.github.com', ''));
  if (init.body) { try { ghBodies.push({ url: String(url), method: init.method, body: JSON.parse(init.body) }); } catch (e) {} }
  if (init.method === 'GET') {
    const body = JSON.stringify({ version: 1, news: [] });
    return new Response(JSON.stringify({ sha: 'sha-news', content: Buffer.from(body).toString('base64') }), { status: 200 });
  }
  return new Response(JSON.stringify({ content: { sha: 'new-sha' } }), { status: 201 });
};

let pass = 0, fail = 0;
const ok = (name, cond, extra = '') => { if (cond) { pass++; console.log('PASS  ' + name); } else { fail++; console.log('FAIL  ' + name + '  ' + extra); } };
const call = (path, { method = 'GET', origin, token, body } = {}) => {
  const headers = {};
  if (origin) headers.Origin = origin;
  if (token) headers.Authorization = 'Bearer ' + token;
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  return worker.fetch(new Request('https://api.example.workers.dev' + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) }), env);
};
const GH = 'https://elsayedabosama1-cmyk.github.io';

// 1 CORS
let r = await call('/', { method: 'OPTIONS', origin: GH });
ok('preflight من النطاق المسموح يرجّع 204', r.status === 204, 'status=' + r.status);
ok('preflight يرجّع نفس الأصل في ACAO', r.headers.get('access-control-allow-origin') === GH, 'acao=' + r.headers.get('access-control-allow-origin'));
r = await call('/', { method: 'OPTIONS', origin: 'https://evil.example' });
ok('preflight من أصل غريب يترفض 403', r.status === 403, 'status=' + r.status);
r = await call('/', { origin: 'https://evil.example' });
ok('طلب من أصل غريب يترفض 403', r.status === 403, 'status=' + r.status);
r = await call('/', { origin: GH });
ok('طلب من النطاق المسموح يعدي', r.status === 200 && r.headers.get('access-control-allow-origin') === GH, 'status=' + r.status);
r = await call('/');
ok('طلب من غير Origin (curl) يعدي من غير ACAO', r.status === 200 && !r.headers.get('access-control-allow-origin'));
ok('ردود JSON فيها nosniff و no-store', r.headers.get('x-content-type-options') === 'nosniff' && r.headers.get('cache-control') === 'no-store');

// 2 bootstrap
r = await call('/bootstrap', { method: 'POST', origin: GH, body: { key: 'wrong', email: 'a@b.co', name: 'أ', password: '12345678' } });
ok('bootstrap بمفتاح غلط 403', r.status === 403, 'status=' + r.status);
r = await call('/bootstrap', { method: 'POST', origin: GH, body: { key: 'bk-123', email: 'chair@b.co', name: 'رئيس المجلس', password: 'pass12345' } });
ok('bootstrap بمفتاح صح ينشئ رئيس المجلس', r.status === 201, 'status=' + r.status);

// 2ب حد معدّل على bootstrap: المحاولات الغلط المتكررة ما تعملش سجلات KV بلا حد
const auditKeys = () => [...store.keys()].filter((k) => k.startsWith('a:')).length;
let saw429 = false, before = 0, after = 0;
for (let i = 0; i < 8; i++) {
  before = auditKeys();
  r = await call('/bootstrap', { method: 'POST', origin: GH, body: { key: 'wrong', email: 'spam' + i + '@b.co', name: 'س', password: '12345678' } });
  after = auditKeys();
  if (r.status === 429) { saw429 = true; if (after !== before) ok('محاولة مرفوضة بالحد ما بضافتش سطر تدقيق', false, before + '->' + after); break; }
}
ok('bootstrap بمفتاح غلط متكرر بيترفض بحد المعدل 429', saw429, 'status=' + r.status);
ok('محاولات الإعداد المرفوضة بالحد ما بتكتبش سجلات', after === before, before + '->' + after);

// 3 login
r = await call('/login', { method: 'POST', origin: GH, body: { email: 'chair@b.co', password: 'wrongpass' } });
ok('دخول بكلمة سر غلط 401', r.status === 401, 'status=' + r.status);
r = await call('/login', { method: 'POST', origin: GH, body: { email: 'nobody@b.co', password: 'x' } });
ok('دخول بحساب مش موجود 401', r.status === 401);
for (let i = 0; i < 9; i++) r = await call('/login', { method: 'POST', origin: GH, body: { email: 'unknown-rate@b.co', password: 'x' } });
ok('حد محاولات الدخول لكل بريد يرجّع 429', r.status === 429, 'status=' + r.status);
r = await call('/login', { method: 'POST', origin: GH, body: { email: 'chair@b.co', password: 'pass12345' } });
const chair = await r.json();
ok('دخول صحيح 200 + توكن', r.status === 200 && !!chair.token, 'status=' + r.status);
r = await call('/users', { method: 'PATCH', token: chair.token, origin: GH, body: { email: 'chair@b.co', active: false } });
ok('حماية آخر رئيس مجلس إدارة نشط من التعطيل', r.status === 409, 'status=' + r.status);

// audit contains failed logins
r = await call('/audit', { token: chair.token, origin: GH });
const auditLog = (await r.json()).log || [];
ok('سجل التدقيق فيه محاولات الدخول الفاشلة', auditLog.some((x) => String(x.act).includes('كلمة سر غلط')) && auditLog.some((x) => String(x.act).includes('الحساب مش موجود')), JSON.stringify(auditLog.slice(0, 3)));
ok('سجل التدقيق فيه مفتاح الإعداد الغلط', auditLog.some((x) => String(x.act).includes('مفتاح إعداد غلط')));

// 4 users
r = await call('/users', { method: 'POST', token: chair.token, origin: GH, body: { email: 'rep@b.co', name: 'مراسل', role: 'reporter', password: 'pass12345' } });
ok('رئيس المجلس ينشئ مراسل', r.status === 201, 'status=' + r.status);
r = await call('/login', { method: 'POST', origin: GH, body: { email: 'rep@b.co', password: 'pass12345' } });
const rep = await r.json();
ok('المراسل يدخل', r.status === 200 && !!rep.token);
r = await call('/users', { token: rep.token, origin: GH });
ok('المراسل ما يقدرش يشوف المستخدمين 403', r.status === 403, 'status=' + r.status);

// 5 uploads
const b64 = (s) => Buffer.from(s).toString('base64');
r = await call('/gh/photos/x.html', { method: 'PUT', token: chair.token, origin: GH, body: { content: b64('<!doctype html><script>alert(1)</script>'), message: 'up' } });
ok('رفع ملف .html مرفوض 415', r.status === 415, 'status=' + r.status);
r = await call('/gh/files/x.svg', { method: 'PUT', token: chair.token, origin: GH, body: { content: b64('<svg onload=alert(1)>'), message: 'up' } });
ok('رفع ملف .svg مرفوض 415', r.status === 415, 'status=' + r.status);
r = await call('/gh/photos/ok.jpg', { method: 'PUT', token: chair.token, origin: GH, body: { content: b64('<html><script>x</script></html>'), message: 'up' } });
ok('محتوى HTML بامتداد .jpg مرفوض 415', r.status === 415, 'status=' + r.status);
const jpeg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 0x00, 0x10, 0x4a, 0x46, 0x49, 0x46]).toString('base64');
r = await call('/gh/photos/ok.jpg', { method: 'PUT', token: chair.token, origin: GH, body: { content: jpeg, message: 'up' } });
ok('صورة jpg حقيقية تعدي', r.status === 201, 'status=' + r.status);
r = await call('/gh/photos/ok.jpg', { method: 'PUT', token: rep.token, origin: GH, body: { content: jpeg, message: 'up' } });
ok('المراسل يقدر يرفع صورة جديدة', r.status === 201, 'status=' + r.status);
r = await call('/gh/photos/ok.jpg', { method: 'PUT', token: rep.token, origin: GH, body: { content: jpeg, message: 'up', sha: 'abc' } });
ok('المراسل ما يستبدلش ملف موجود 403', r.status === 403, 'status=' + r.status);

// 6 data access
r = await call('/gh/data/inbox.json', { token: rep.token, origin: GH });
ok('المراسل ما يقرأش data/inbox.json 403', r.status === 403, 'status=' + r.status);
r = await call('/gh/data/news.json', { origin: GH });
ok('data/news.json من غير توكن محتاج دخول (401) زي الأصل', r.status === 401, 'status=' + r.status);
r = await call('/gh/data/inbox.json', { token: chair.token, origin: GH });
ok('رئيس المجلس يقرأ data/inbox.json', r.status === 200, 'status=' + r.status);
r = await call('/gh/data/../etc/passwd', { token: chair.token, origin: GH });
ok('مسار فيه .. مرفوض', r.status === 403 || r.status === 404, 'status=' + r.status);

// 7 news.json role check
const newsDb = { version: 2, news: [{ id: 'n1', t: 'خبر', st: 'published', byE: 'rep@b.co', by: 'مراسل' }] };
r = await call('/gh/data/news.json', { method: 'PUT', token: rep.token, origin: GH, body: { content: b64(JSON.stringify(newsDb)), message: 'نشر' } });
ok('المراسل ما ينشرش خبر من غير اعتماد 403', r.status === 403, 'status=' + r.status);
const okDb = { version: 2, news: [{ id: 'n1', t: 'خبر', st: 'review', byE: 'rep@b.co', by: 'مراسل' }] };
r = await call('/gh/data/news.json', { method: 'PUT', token: rep.token, origin: GH, body: { content: b64(JSON.stringify(okDb)), message: 'مراجعة' } });
ok('المراسل يبعت خبر للمراجعة', r.status === 201, 'status=' + r.status);

// 8 نشر خبر مستورد من RSS: قرار موثّق + سطر في السجل
const rssDb = { version: 3, news: [{ id: 'r1', t: 'خبر مستورد من مصدر', st: 'published', origin: 'rss' }] };
r = await call('/gh/data/news.json', { method: 'PUT', token: chair.token, origin: GH, body: { content: b64(JSON.stringify(rssDb)), message: 'نشر' } });
ok('رئيس التحرير ينشر خبر مستورد', r.status === 201, 'status=' + r.status);
const lastPut = ghBodies.filter((b) => b.method === 'PUT' && b.url.includes('news.json')).pop();
const sent = lastPut ? JSON.parse(Buffer.from(lastPut.body.content, 'base64').toString('utf8')) : { news: [{}] };
ok('القرار الموثّق اتسجّل على الخبر المستورد', !!(sent.news[0].approval && sent.news[0].approval.byE === 'chair@b.co'), JSON.stringify(sent.news[0]));
ok('سجل الأخبار فيه سطر اعتماد خبر مستورد', (sent.log || []).some((x) => String(x.act).includes('اعتماد نشر خبر مستورد')), JSON.stringify((sent.log || []).slice(0, 2)));

// 9 validation: duplicate IDs and invalid status must be rejected before GitHub write
const duplicateDb = { version: 2, news: [{ id: 'dup', t: 'عنوان أول', st: 'review' }, { id: 'dup', t: 'عنوان ثان', st: 'review' }] };
r = await call('/gh/data/news.json', { method: 'PUT', token: rep.token, origin: GH, body: { content: b64(JSON.stringify(duplicateDb)), message: 'اختبار تكرار' } });
ok('رفض معرّفات الأخبار المكررة', r.status === 403, 'status=' + r.status);
const invalidStatusDb = { version: 2, news: [{ id: 'bad-status', t: 'عنوان', st: 'unexpected' }] };
r = await call('/gh/data/news.json', { method: 'PUT', token: rep.token, origin: GH, body: { content: b64(JSON.stringify(invalidStatusDb)), message: 'اختبار حالة' } });
ok('رفض حالة خبر غير معروفة', r.status === 403, 'status=' + r.status);

// 10 audit read by reporter
r = await call('/audit', { token: rep.token, origin: GH });
ok('المراسل ما يقرأش سجل التدقيق 403', r.status === 403, 'status=' + r.status);

console.log('\n' + pass + ' نجح، ' + fail + ' فشل');
process.exit(fail ? 1 : 0);
