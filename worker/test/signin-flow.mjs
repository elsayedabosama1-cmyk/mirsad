// اختبار الدخول الحقيقي: بياخد Google ID token حقيقي ويمشي الـflow كامل على الوركر المنشور.
//
// الاستخدام:
//   node worker/test/signin-flow.mjs --payload /tmp/signin.json
//   (الملف: {"id_token":"<Google ID token>","nonce":"<نفس الnonce اللي اتبعت لجوجل>"})
//   أو: GOOGLE_ID_TOKEN=... GOOGLE_ID_NONCE=... node worker/test/signin-flow.mjs
//
// خيارات: --base <url>     (افتراضي: وركر mirsad-readings المنشور)
//         --keep           (ميمسحش المحفوظ اللي اتضاف في الاختبار)
//         --prefs-keep     (ميرجّعش التفضيلات زي ما كانت)
//         --delete-account (بيحذف الحساب نهائيًا في آخر الاختبار — تحذير: مفيش رجوع)
//
// مبيطبعش التوكن ولا الجلسة في أي مخرجات.

import { readFileSync } from 'node:fs';

const args = process.argv.slice(2);
function flag(name) { return args.includes('--' + name); }
function opt(name, fallback) {
  const i = args.indexOf('--' + name);
  if (i < 0) return fallback;
  return args[i + 1] || fallback;
}

const BASE = (opt('base', 'https://mirsad-readings.elsayedabosama1.workers.dev') || '').replace(/\/+$/, '');
const payloadPath = opt('payload', '');
let idToken = process.env.GOOGLE_ID_TOKEN || '';
let nonce = process.env.GOOGLE_ID_NONCE || '';
if (payloadPath) {
  const raw = JSON.parse(readFileSync(payloadPath, 'utf8'));
  idToken = raw.id_token || raw.credential || raw.idToken || '';
  nonce = raw.nonce || '';
}
if (!idToken) {
  console.error('مفيش Google ID token. استخدم --payload <file> أو GOOGLE_ID_TOKEN.');
  process.exit(2);
}
if (!nonce) {
  console.error('تحذير: مفيش nonce. السيرفر بيرفض الدخول من غيره (401 nonce_required) إلا لو AUTH_NONCE_OPTIONAL=1.');
}

let pass = 0, fail = 0;
const out = [];
function check(name, cond, detail) {
  if (cond) { pass++; out.push('PASS  ' + name); }
  else { fail++; out.push('FAIL  ' + name + (detail ? '  -> ' + detail : '')); }
}
async function call(method, path, body, token) {
  const headers = { 'Content-Type': 'application/json' };
  if (token) headers.Authorization = 'Bearer ' + token;
  const res = await fetch(BASE + path, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  let json = null;
  try { json = await res.json(); } catch (e) { json = null; }
  return { status: res.status, json, headers: res.headers };
}

if (flag('delete-account')) {
  console.log('تحذير: --delete-account هيحذف الحساب صاحبه التوكن ده نهائيًا في آخر الاختبار.');
  console.log('');
}
console.log('BASE: ' + BASE);
console.log('نوع التوكن: ' + (idToken.split('.').length === 3 ? 'JWT بثلاث أجزاء' : 'صيغة غير متوقعة'));
console.log('nonce: ' + (nonce ? 'موجود (' + nonce.length + ' حرف)' : 'مفيش'));
console.log('');

const signIn = await call('POST', '/v1/auth/google', { id_token: idToken, nonce });
check('POST /v1/auth/google 200', signIn.status === 200, signIn.status + ' ' + JSON.stringify(signIn.json));
if (signIn.status !== 200) {
  console.log(out.join('\n'));
  console.log('\nالرسالة من السيرفر: ' + JSON.stringify(signIn.json && signIn.json.error));
  console.log('\nمفاتيح التشخيص:');
  console.log('  auth_not_configured = السر GOOGLE_CLIENT_ID مش متقري.');
  console.log('  invalid_token       = التوكن غلط، أو الaudience مش Web Client ID بتاع مرصد، أو التوقيع مش من جوجل.');
  console.log('  nonce_required / nonce_mismatch = الnonce مش مبعوت أو مش مطابق لللي في التوكن.');
  console.log('  rate_limited        = عدّيت حد المحاولات، استنى retry_after ثانية.');
  process.exit(1);
}
const token = signIn.json.token;
const user = signIn.json.user || {};
check('رجّع session token', typeof token === 'string' && token.length > 20);
check('رجّع بيانات المستخدم', !!user.id && !!user.email, JSON.stringify(user));
check('الجلسة لها نهاية', !!signIn.json.expires_at, String(signIn.json.expires_at));
console.log('\nالحساب: id=' + user.id + '  email=' + user.email + '  is_new=' + signIn.json.is_new);
console.log('');

const me = await call('GET', '/v1/me', undefined, token);
check('GET /v1/me 200', me.status === 200, String(me.status));
check('/v1/me نفس المستخدم', me.json && me.json.user && me.json.user.id === user.id, JSON.stringify(me.json && me.json.user));
const beforeCount = me.json && typeof me.json.favorites_count === 'number' ? me.json.favorites_count : 0;

const articleId = 'atest' + Date.now().toString(36);
const add = await call('POST', '/v1/favorites', { article_id: articleId }, token);
check('POST /v1/favorites 201', add.status === 201 && add.json && add.json.created === true, add.status + ' ' + JSON.stringify(add.json));
const list = await call('GET', '/v1/favorites', undefined, token);
const ids = list.json && Array.isArray(list.json.favorites) ? list.json.favorites.map((f) => f.article_id) : [];
check('GET /v1/favorites فيه المحفوظ', ids.includes(articleId), JSON.stringify(ids.slice(0, 5)));
const me2 = await call('GET', '/v1/me', undefined, token);
check('favorites_count زاد واحد', me2.json && me2.json.favorites_count === beforeCount + 1, String(me2.json && me2.json.favorites_count));

const prefsBefore = await call('GET', '/v1/prefs', undefined, token);
check('GET /v1/prefs 200', prefsBefore.status === 200, String(prefsBefore.status));
const put = await call('PUT', '/v1/prefs', { enabled: false, topics: ['اختبار الدخول'], extra: { source: 'signin-flow.mjs' } }, token);
check('PUT /v1/prefs 200', put.status === 200 && put.json && put.json.enabled === false, put.status + ' ' + JSON.stringify(put.json));
const prefsAfter = await call('GET', '/v1/prefs', undefined, token);
check('التفضيلات اتحفظت', prefsAfter.json && Array.isArray(prefsAfter.json.topics) && prefsAfter.json.topics.includes('اختبار الدخول'), JSON.stringify(prefsAfter.json && prefsAfter.json.topics));

if (!flag('keep')) {
  const del = await call('DELETE', '/v1/favorites/' + encodeURIComponent(articleId), undefined, token);
  check('DELETE /v1/favorites 200', del.status === 200 && del.json && del.json.deleted === true, del.status + ' ' + JSON.stringify(del.json));
  const list2 = await call('GET', '/v1/favorites', undefined, token);
  const ids2 = list2.json && Array.isArray(list2.json.favorites) ? list2.json.favorites.map((f) => f.article_id) : [];
  check('المحفوظ اتشال', !ids2.includes(articleId));
}
if (!flag('prefs-keep') && prefsBefore.json) {
  const restore = { enabled: !!prefsBefore.json.enabled };
  for (const k of ['topics', 'sections', 'sources']) if (Array.isArray(prefsBefore.json[k])) restore[k] = prefsBefore.json[k];
  if (prefsBefore.json.extra && typeof prefsBefore.json.extra === 'object') restore.extra = prefsBefore.json.extra;
  const back = await call('PUT', '/v1/prefs', restore, token);
  check('التفضيلات رجعت زي ما كانت', back.status === 200, String(back.status));
}

if (flag('delete-account')) {
  const del = await call('DELETE', '/v1/me', undefined, token);
  check('DELETE /v1/me 200', del.status === 200 && del.json && del.json.deleted === true, del.status + ' ' + JSON.stringify(del.json));
  check('الحذف رجّع عدّادات', !!del.json && !!del.json.removed && typeof del.json.removed.sessions === 'number', JSON.stringify(del.json && del.json.removed));
  const meGone = await call('GET', '/v1/me', undefined, token);
  check('الجلسة ماتت مع الحذف (401)', meGone.status === 401, meGone.status + ' ' + JSON.stringify(meGone.json && meGone.json.error));
  const again = await call('DELETE', '/v1/me', undefined, token);
  check('حذف تاني بنفس الجلسة 401', again.status === 401, String(again.status));
  console.log('\nالحساب ' + (del.json && del.json.user_id) + ' اتحذف نهائيًا: ' + JSON.stringify(del.json && del.json.removed));
} else {
  const logout = await call('POST', '/v1/auth/logout', undefined, token);
  check('POST /v1/auth/logout 200', logout.status === 200 && logout.json && logout.json.revoked === true, String(logout.status));
  const meAfter = await call('GET', '/v1/me', undefined, token);
  check('الجلسة اتلغت بعد الخروج (401)', meAfter.status === 401 && meAfter.json && meAfter.json.error && meAfter.json.error.code === 'session_revoked', meAfter.status + ' ' + JSON.stringify(meAfter.json && meAfter.json.error));
}

console.log(out.join('\n'));
console.log('\n' + pass + ' passed, ' + fail + ' failed');
process.exit(fail ? 1 : 0);
