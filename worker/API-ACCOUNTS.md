# Mirsad accounts API — عقود المسارات (نسخة ٢٢ ديسمبر ٢٠٢٦)

واجهة الحسابات لمستخدمي مرصد: تسجيل دخول بجوجل، جلسة، محفوظات، وتفضيلات إشعارات.
مستضافة على نفس الوركر الموجود `mirsad-readings` (مش وركر جديد) وعلى نفس قاعدة D1
`mirsad_readings` — ومسارات القراءات القديمة زي ما هي.

- **Base URL:** `https://mirsad-readings.elsayedabosama1.workers.dev`
- **قاعدة البيانات:** D1 `mirsad_readings` (`510fd986-8038-4aeb-b43c-c4fefbba7300`)
- **ملفات المخطط:** `worker/migrations/0001_accounts.sql` و`0002_auth_attempts.sql` (مطبَّقين على القاعدة)
- **كود الوركر:** `worker/readings-cron.js`

> **الحالة:** السر `GOOGLE_CLIENT_ID` متظبط على الوركر (٢٢ ديسمبر ٢٠٢٦) بالقيمة
> `841131873887-1a9b1ujdtj7ftn3q0196cr5lbhvqikoi.apps.googleusercontent.com`،
> فـ`POST /v1/auth/google` بقى بيدخل مسار التحقق بدل ما يرجّع `503 auth_not_configured`.
> لو السر اتشال أو فضي، الرد بيرجع `503 auth_not_configured` (فشل مقفول).

---

## 1) مسار الدخول

1. الواجهة (الموقع أو التطبيق) بتولّد **nonce** عشوائي جديد (تفاصيل في القسم اللي تحت)،
   وبتعرض زرار جوجل من **Google Identity Services (GIS)** ممرّرة الـnonce ده، وبتحصل على
   `credential` وهو **Google ID token** (JWT).
2. الواجهة بتبعت التوكن + نفس الـnonce لـ `POST /v1/auth/google` وبتستلم **session token**.
3. كل طلب بعد كده على مسارات الحساب بيتبعت فيه
   `Authorization: Bearer <session token>`.
4. الجلسة صالحة ٩٠ يوم من تاريخ الإنشاء، وممكن تُلغى في أي وقت
   (`/v1/auth/logout` أو `/v1/auth/logout-all`).

التوكن بيتخزّن في D1 **مُهشَّر** (SHA-256)؛ التوكن الخام مبيتخزنش ومش ممكن يتقرأ تاني.

### إعداد الـ Web Client ID

السر اسمه `GOOGLE_CLIENT_ID` على الوركر `mirsad-readings`، وقيمته هي
**Web Client ID** من Google Cloud Console (شكلها `1234567890-abc.apps.googleusercontent.com`)،
**مش** Android Client ID.

من الطرفية:

```bash
cd worker
npx wrangler secret put GOOGLE_CLIENT_ID --name mirsad-readings
# الصق القيمة، إنتر
```

(أو عبر الـAPI: `PUT /accounts/{account_id}/workers/scripts/mirsad-readings/secrets`
بجسم `{"name":"GOOGLE_CLIENT_ID","text":"<القيمة>","type":"secret_text"}` — ده اللي استُخدم
في التطبيق، ومحتاج توكن بصلاحية Workers Scripts:Edit.)

أو من لوحة Cloudflare: Workers & Pages ← `mirsad-readings` ← Settings ←
Variables and Secrets ← Add ← نوع **Secret** ← الاسم `GOOGLE_CLIENT_ID`.

في Google Cloud Console لازم كمان: Authorized JavaScript origins فيها
`https://elsayedabosama1-cmyk.github.io`، و OAuth consent screen منشورة على Production.
السر متغيرش منه حاجة تانية، ومحتاجش client secret.

---

## 1ب) الـnonce — إجباري في كل محاولة دخول

جوجل بتدعم nonce في Google Identity Services: الواجهة بتولّده، جوجل بتحطه جوه التوكن،
والسيرفر بيقارنه.

1. **الواجهة تولّد** قيمة عشوائية جديدة لكل محاولة: ٣٢ بايت عشوائي بترميز base64url
   (مثلًا `crypto.getRandomValues(new Uint8Array(32))` ثم base64url)، أو `crypto.randomUUID()`
   مع طابع وقت. الطول من ١٦ لـ١٢٨ حرف، والحروف المسموحة `A-Z a-z 0-9 - _`.
   خزّنها مؤقتًا (sessionStorage) لحد ما ترجع من جوجل.
2. **تمرّرها لجوجل**:
   - ويب: `google.accounts.id.initialize({ client_id, nonce, callback })`
   - أندرويد: `GetGoogleIdOption.Builder().setNonce(nonce)` (Credential Manager)
   جوجل بتحطها جوه التوكن في الحقل `nonce`.
3. **تبعت نفس القيمة** في جسم `POST /v1/auth/google` في المفتاح `nonce`.

السيرفر: التوكن بيتحقق منه الأول (توقيع/issuer/audience/صلاحية)، وبعدين الـnonce بيتقارن.

| الحالة | الرد |
|---|---|
| الـnonce في الطلب = اللي في التوكن | تمام |
| مش متطابقين | `401 nonce_mismatch` |
| مفيش nonce في الطلب ولا في التوكن | `401 nonce_required` |
| في واحد بس من الاتنين | `401 nonce_mismatch` |
| صيغة غلط (أقل من ١٦ حرف أو حروف ممنوعة) | `400 invalid_request` |

الـnonce مش سر ومش بيتبعت لجوجل لوحده: وظيفته يربط التوكن بمحاولة الدخول دي، فتوكن
اتسرق أو اتعاد استخدامه من غير nonce نفس المحاولة بيترفض. **ولّد واحد جديد كل محاولة**،
ومتعيدش استخدام نفس القيمة.

استثناء: لو الواجهة مضطرة تشتغل من غير nonce (نسخة قديمة من Credential Manager مثلًا)،
متغير الوركر `AUTH_NONCE_OPTIONAL=1` بيوقف الإجبار (وبيفضل يتحقق لو القيمة موجودة).

---

## 1ج) حد المحاولات (rate limiting)

| المفتاح | الافتراضي | متغيرات التعديل |
|---|---|---|
| لكل عنوان IP | ٣٠ محاولة / ١٠ دقايق | `AUTH_RL_IP_MAX` / `AUTH_RL_IP_WINDOW` (ثواني) |
| لكل حساب جوجل (`sub`) | ٢٠ محاولة / ساعة | `AUTH_RL_SUB_MAX` / `AUTH_RL_SUB_WINDOW` (ثواني) |

- نافذة منزلقة مخزّنة في D1 (جدول `auth_attempts`)، وبتتحسب كل محاولة من نفس المصدر،
  ناجحة أو فاشلة.
- الحد بيرجع لوحده بعد ما النافذة تعدّي؛ مفيش قفل دائم.
- الرد عند التجاوز:

```json
{ "error": { "code": "rate_limited", "message": "محاولات كتير من نفس المصدر. جرّب تاني بعد 590 ثانية.", "retry_after": 590 } }
```

  مع هيدر `Retry-After` بالثواني، و`429`.
- الIP بيتقرأ من `CF-Connecting-IP`.
- الاحتفاظ: أي صف في `auth_attempts` أقدم من ساعة بيتشال حتميًا مع أول محاولة دخول جديدة
  (مفيش IP متخزن للأبد)، وصفوف المفتاح نفسه بتتشال مع كل فحص. حذف الحساب بيشيل كمان
  صفوف `google_sub` بتاعته.
- الواجهة: عند `429` تعرض "جرّب بعد شوية" وتستنى `retry_after`، ومتعملش retry تلقائي سريع.
- طلبات `OPTIONS` (preflight) مش بتتحسب. متغير بصفر أو فاضي = الحد متوقف.
- الحد بيتطبق على `/v1/auth/google` بس؛ باقي مسارات الحساب محمية بالجلسة.

---

## 2) المسارات

كل الردود JSON بـ `Content-Type: application/json; charset=utf-8` و`Cache-Control: no-store`.
كل مسارات الحساب ما عدا `/v1/auth/google` محتاجة جلسة صالحة، ومقصورة على صاحب الجلسة
بس (مفيش أي طريقة تقرا أو تكتب صفوف مستخدم تاني).

### `POST /v1/auth/google`

```json
{ "id_token": "<Google ID token>", "nonce": "<نفس الـnonce اللي اتبعت لجوجل>" }
```

بيتقبل كمان المفتاح `credential` (ده الاسم اللي GIS بيرجّعه) أو `idToken`. و`nonce` إجباري
إلا لو الوركر متظبط `AUTH_NONCE_OPTIONAL=1`.

**200**

```json
{
  "token": "3Yk...43 chars",
  "token_type": "Bearer",
  "expires_at": "2027-03-22T07:00:00Z",
  "user": {
    "id": "u_9f2c...",
    "email": "user@gmail.com",
    "name": "الاسم من جوجل",
    "picture": "https://lh3.googleusercontent.com/...",
    "created_at": "2026-12-22T07:00:00Z"
  },
  "is_new": true
}
```

- أول دخول بيعمل حساب تلقائيًا (`is_new: true`)، وبعدها نفس الحساب بيترجع على أي جهاز.
- **وضع الكوكي (اختياري):** لو الطلب فيه `?cookie=1` أو هيدر `X-Session-Mode: cookie`،
  الرد بيضيف كمان
  `Set-Cookie: mirsad_session=<token>; HttpOnly; Secure; SameSite=None; Path=/; Max-Age=7776000`.
  أي طلب بعده بيتقبل الجلسة من الكوكي `mirsad_session` أو من هيدر Authorization (الاتنين شغالين).

**أخطاء:** `400 invalid_request` · `401 invalid_token` · `401 token_expired` ·
`401 nonce_required` · `401 nonce_mismatch` · `403 email_not_verified` ·
`429 rate_limited` · `503 auth_not_configured` · `503 jwks_unavailable`

### `POST /v1/auth/logout`

بيلغي الجلسة الحالية. **200** `{ "revoked": true, "all": false }` + بيمسح الكوكي.
بعد كده نفس التوكن بيرجع `401 session_revoked`.

### `POST /v1/auth/logout-all`

بيلغي كل جلسات المستخدم (كل الأجهزة). **200** `{ "revoked": true, "all": true }`.

### `GET /v1/me`

**200**

```json
{
  "user": { "id": "u_...", "email": "...", "name": "...", "picture": "...", "created_at": "..." },
  "favorites_count": 3
}
```

### `DELETE /v1/me`

حذف الحساب نهائيًا (حذف فعلي، مش تعطيل). بيمسح المستخدم وكل صفوفه: المحفوظات، تفضيلات
الإشعارات، وكل الجلسات على كل الأجهزة. الجلسة اللي بعتت الطلب بتتلغي في نفس اللحظة، وأي
جلسة تانية لنفس المستخدم بترجع `401 unauthorized` بعد كده.

**200**

```json
{
  "deleted": true,
  "user_id": "u_9f2c...",
  "removed": { "favorites": 12, "prefs": 1, "sessions": 3 },
  "at": "2026-12-22T10:15:00Z"
}
```

- الكود بيمسح الأبناء صراحةً (محفوظات ← تفضيلات ← جلسات ← المستخدم) في عملية واحدة، وبيعيد
  العدّ بعدها للتأكد إن مفيش أي صف فاضل. لو فيه صف فاضل بيرجع `500 delete_incomplete`
  بدل ما يدّعي النجاح.
- بيتمسح كمان عدّاد المحاولات الخاص بالحساب (`auth_attempts` bucket `google_sub`).
- بيبعت `Set-Cookie` بيمسح كوكي الجلسة.
- الحذف مبيرجعش: نفس حساب جوجل لو دخل تاني بيعمل حساب جديد من الصفر.

**أخطاء:** `401 unauthorized` / `session_expired` / `session_revoked` لو الجلسة مش صالحة ·
`500 delete_incomplete` لو الحذف ما اكتملش.

### `GET /v1/favorites`

**200** — الأحدث الأول، بحد أقصى ٥٠٠ عنصر.

```json
{
  "count": 2,
  "favorites": [
    { "article_id": "a1b2c3d4e5f6", "created_at": "2026-12-22T07:10:00Z" },
    { "article_id": "a99f0e1d2c3b", "created_at": "2026-12-21T19:02:11Z" }
  ]
}
```

`article_id` هو نفسه `id` بتاع الخبر في `data/news.json` (شكل `a` + ١٢ حرف hex).
الواجهة هي اللي بتحوّل الـ id لعنصر كامل من الأخبار المحمّلة.

### `POST /v1/favorites`

```json
{ "article_id": "a1b2c3d4e5f6" }
```

- **201** أول مرة: `{ "favorite": { "article_id": "...", "created_at": "..." }, "created": true }`
- **200** لو محفوظ قبل كده: نفس الشكل بـ `created: false` (الطلب آمن يتكرر).
- **400** لو `article_id` فاضي أو فيه حروف غير مسموحة (المسموح: `A-Za-z0-9_.:-` بحد ١٢٨ حرف).

### `DELETE /v1/favorites/{article_id}`

أو `DELETE /v1/favorites?article_id=...` — **200** `{ "deleted": true, "article_id": "..." }`.
لو مش موجود: `deleted: false` وبرضه 200.

### `GET /v1/prefs`

**200**

```json
{
  "enabled": true,
  "topics": ["الذهب", "البورصة"],
  "sections": ["أخبار عالمية"],
  "sources": ["يورونيوز عربي"],
  "extra": {},
  "updated_at": "2026-12-22T07:20:00Z"
}
```

لو المستخدم لسه مفتحش التفضيلات: نفس الشكل بالقيم الافتراضية (`enabled: true`،
مصفوفات فاضية) و`updated_at: null`.

### `PUT /v1/prefs` (وكمان `POST`)

دمج جزئي: ابعت اللي عايز تغيّره بس.

```json
{ "enabled": false, "topics": ["الذهب"], "sources": [] }
```

- المفاتيح المسموحة: `enabled` (boolean) · `topics` · `sections` · `sources`
  (مصفوفات نصوص، كل عنصر لحد ١٢٠ حرف، بحد ٢٠٠ عنصر، بيتشال المكرر والفاضي) ·
  `extra` (كائن JSON حر).
- `extra` هو باب التوسّع: أي تفضيل جديد يتخزن جواه من غير migration
  (مثال: `{"extra": {"quiet_hours": "22-07"}}`)، والدمج فيه سطحي.
- **400** لأي مفتاح غير معروف، أو نوع غلط. **413** لو الجسم أكبر من ١٦ كيلو.
- **200** بنفس شكل `GET /v1/prefs` بعد الحفظ.

---

## 3) شكل الأخطاء

```json
{ "error": { "code": "unauthorized", "message": "محتاج تسجيل دخول." } }
```

| code | status | معناه |
|---|---|---|
| `invalid_request` | 400 | جسم/حقل غلط أو ناقص |
| `unauthorized` | 401 | مفيش توكن، أو التوكن مش معروف |
| `session_expired` | 401 | الجلسة عدّت ٩٠ يوم |
| `session_revoked` | 401 | الجلسة اتلغت (خروج) |
| `token_expired` | 401 | Google ID token منتهي |
| `invalid_token` | 401 | توقيع/issuer/audience غلط، أو خوارزمية غير مدعومة |
| `email_not_verified` | 403 | إيميل حساب جوجل مش متأكد |
| `nonce_required` | 401 | مفيش nonce في الطلب ولا في التوكن |
| `nonce_mismatch` | 401 | الـnonce مش مطابق |
| `rate_limited` | 429 | تعدّيت حد المحاولات (شوف `retry_after` و`Retry-After`) |
| `delete_incomplete` | 500 | حذف الحساب ما اكتملش (صفوف فاضلة) — إعادة المحاولة أو بلاغ للدعم |
| `method_not_allowed` | 405 | طريقة غير مدعومة على المسار |
| `not_found` | 404 | مسار غير موجود جوه `/v1/auth`, `/v1/me`, `/v1/favorites`, `/v1/prefs` |
| `auth_not_configured` | 503 | `GOOGLE_CLIENT_ID` مش متظبط |
| `jwks_unavailable` | 503 | تعذّر قراءة مفاتيح جوجل مؤقتًا |
| `internal` | 500 | خطأ غير متوقع |

---

## 4) CORS

الأصول المسموحة: `https://elsayedabosama1-cmyk.github.io` (الموقع والتطبيق — الـ WebView
بيحمّل نفس الموقع)، وأي `localhost`/`127.0.0.1` بأي بورت، و`capacitor://localhost`،
و`Origin: null` (أصول محلية). المتغير `ALLOWED_ORIGINS` (مفصول بفواصل) بيضيف أصول تانية.

- `Access-Control-Allow-Credentials: true`
- `Access-Control-Allow-Methods: GET, POST, PUT, DELETE, OPTIONS`
- `Access-Control-Allow-Headers: authorization, content-type, x-requested-with`
- `Access-Control-Max-Age: 86400`
- أي أصل تاني مبياخدش هيدر CORS خالص (المتصفح هو اللي بيمنع).

### ملاحظة مهمة عن الكوكي

الـ API على `*.workers.dev` والموقع على `github.io`، يعني كوكي `HttpOnly` من الـ API
بيبقى **third-party cookie** والمتصفحات بتمنعه افتراضيًا. فالمسار العملي للويب هو
**هيدر Authorization**؛ وضع الكوكي موجود لويب فيو التطبيق أو لو الـ API اتحرك على
دومين تابع للموقع بعدين.

---

## 5) المخطط (D1)

| جدول | الأعمدة المهمة |
|---|---|
| `users` | `id` (u_…), `google_sub` (UNIQUE), `email`, `email_verified`, `name`, `picture`, `created_at`, `updated_at`, `last_login_at` |
| `sessions` | `token_hash` (PK, SHA-256), `user_id` → users, `created_at`, `expires_at`, `last_seen_at`, `user_agent` (أول ٢٠٠ حرف، للأمان والتشخيص)، `revoked_at` |
| `favorites` | PK (`user_id`, `article_id`), `created_at` — مربوطة بالمستخدم مش بالجهاز |
| `notification_prefs` | `user_id` (PK), `enabled`, `prefs_json`, `updated_at` |
| `auth_attempts` | `bucket` (`google_ip` / `google_sub`), `client`, `at` — عدّاد حد المحاولات |

كل الجداول `ON DELETE CASCADE` على `user_id`.

---

## 5ب) حذف الحساب من برّه التطبيق (شرط Google Play)

Google Play بيلزم إن أي تطبيق فيه حسابات يوفّر مسار حذف من غير ما المستخدم يدخل التطبيق.
الصفحة موجودة في الريبو:

- الملف: `delete-account.html`
- الرابط بعد النشر: https://elsayedabosama1-cmyk.github.io/mirsad-news/delete-account.html

بتشرح: الحذف من داخل التطبيق (الإعدادات ← الحساب ← حذف الحساب)، والمسار البديل بالبريد
لمين مش قادر يدخل، وإيه اللي بيتمسح بالظبط وإيه اللي مش عندنا أصلًا.

لازم كمان:

1. رابط الصفحة يتحط في **Play Console ← App content ← Data deletion**.
2. الصفحة تتشارك من سياسة الخصوصية أو من شاشة الحساب في التطبيق (الواجهة عندها الرابط).
3. بريد الدعم `elsayed.app.support@gmail.com` يكون متابَع، لأن الطلبات بتيجي عليه.

### دين معلّق — يتنفّذ يوم نزول واجهة الحسابات

- الروابط في صفحة الحذف كلها بقت على دومين `policies` (٢٢ ديسمبر ٢٠٢٦)، ومفيش أي لينك على
  النسخ المحلية.
- `legal/privacy.html` و`legal/terms.html` و`legal/index.html` جوه `mirsad-news` نص قديم
  بيقول إن «مرصد» بدون حسابات. يوم نزول الواجهة: تتشال أو تتحوّل لتحويل (redirect) على
  https://elsayedabosama1-cmyk.github.io/policies/mirsad.html — ممنوع تفضل نسختين مختلفتين
  من نفس السياسة.
- دومين `policies` مافيهوش صفحة شروط استخدام لحد الآن؛ زر «شروط الاستخدام» في صفحة الحذف
  بيوصل على فهرس `policies/` مؤقتًا. لما تتعمل صفحة شروط، يتغيّر اللينك ليها.
- نص `policies/mirsad.html` نفسه لسه بيقول «بدون حسابات ولا تتبّع»، وبيتحدّث يوم نزول
  الواجهة عند صاحب المستودع.

---

## 6) المسارات القديمة — زي ما هي

- `GET /v1/readings/latest` (نفس الرد ونفس CORS `https://elsayedabosama1-cmyk.github.io`)
- `POST /v1/readings/collect` (نفس `READINGS_TOKEN`)
- `GET /` (نفس رد التعريف)

مفيش أي تغيير في سلوكهم، والاختبارات بتتأكد من كده بعد كل نشر.

---

## 7) الاختبارات

```bash
node worker/test/auth.test.mjs   # ٣٨ اختبار: التوكن، CORS، الـnonce، وحد المحاولات، وحماية مسار الحذف — من غير أي سر حقيقي
```

### اختبار الدخول بتوكن جوجل حقيقي

`worker/test/signin-flow.mjs` بيمشي الـflow كامل بتوكن حقيقي: دخول → إنشاء/قراءة الحساب →
`/v1/me` → إضافة محفوظ وقراءته وحذفه → حفظ التفضيلات ورجوعها → خروج → تأكيد إن الجلسة اتلغت.
مبيطبعش التوكن ولا الجلسة، وبيرجّع كود خروج 1 لو أي خطوة فشلت.

```bash
# الأفضل: ملف بيتشال بعد كده، ومش بيحط التوكن في history الطرفية
cat > /tmp/signin.json <<'JSON'
{"id_token":"<Google ID token>","nonce":"<نفس الnonce اللي اتبعت لجوجل>"}
JSON
node worker/test/signin-flow.mjs --payload /tmp/signin.json
rm -f /tmp/signin.json
```

خيارات: `--base <url>` (افتراضيًا الوركر المنشور)، `--keep` (يسيب المحفوظ اللي اتضاف)،
`--delete-account` (بيحذف الحساب نهائيًا في آخر الاختبار ويتأكد إن الجلسة ماتت — مفيش رجوع)،
`--prefs-keep` (ميرجّعش التفضيلات زي ما كانت). أو من متغيرات البيئة
`GOOGLE_ID_TOKEN` و`GOOGLE_ID_NONCE`.

الاختبارات الحية (٥٣ فحص: جلسات ومحفوظات وتفضيلات وعزل بين مستخدمين وCORS) بتتم على
الوركر المنشور بجلسات مؤقتة بتتزرع في D1 وبتتمسح بعد الاختبار. مسار القراءات والكرون
بيتأكد بعد كل نشر إنه لسه شغال.
