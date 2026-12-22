# Mirsad accounts API — عقود المسارات (نسخة ٢٢ ديسمبر ٢٠٢٦)

واجهة الحسابات لمستخدمي مرصد: تسجيل دخول بجوجل، جلسة، محفوظات، وتفضيلات إشعارات.
مستضافة على نفس الوركر الموجود `mirsad-readings` (مش وركر جديد) وعلى نفس قاعدة D1
`mirsad_readings` — ومسارات القراءات القديمة زي ما هي.

- **Base URL:** `https://mirsad-readings.elsayedabosama1.workers.dev`
- **قاعدة البيانات:** D1 `mirsad_readings` (`510fd986-8038-4aeb-b43c-c4fefbba7300`)
- **ملف المخطط:** `worker/migrations/0001_accounts.sql` (مطبَّق على القاعدة)
- **كود الوركر:** `worker/readings-cron.js`

> **مهم:** تسجيل الدخول مقفول حاليًا عن قصد. كل `POST /v1/auth/google` بيرجع
> `503 auth_not_configured` لحد ما يتظبط السر `GOOGLE_CLIENT_ID` (تفاصيل تحت).

---

## 1) مسار الدخول

1. الواجهة (الموقع أو التطبيق) بتعرض زرار جوجل من **Google Identity Services (GIS)**،
   وبتحصل على `credential` وهو **Google ID token** (JWT).
2. الواجهة بتبعت التوكن لـ `POST /v1/auth/google` وبتستلم **session token**.
3. كل طلب بعد كده على مسارات الحساب بيتبعت فيه
   `Authorization: Bearer <session token>`.
4. الجلسة صالحة ٩٠ يوم من تاريخ الإنشاء، وممكن تُلغى في أي وقت
   (`/v1/auth/logout` أو `/v1/auth/logout-all`).

التوكن بيتخزّن في D1 **مُهشَّر** (SHA-256)؛ التوكن الخام مبيتخزنش ومش ممكن يتقرأ تاني.

### إعداد الـ Web Client ID (الخطوة اللي موقّفة الدخول)

السر اسمه `GOOGLE_CLIENT_ID` على الوركر `mirsad-readings`، وقيمته هي
**Web Client ID** من Google Cloud Console (شكلها `1234567890-abc.apps.googleusercontent.com`)،
**مش** Android Client ID.

من الطرفية:

```bash
cd worker
npx wrangler secret put GOOGLE_CLIENT_ID --name mirsad-readings
# الصق القيمة، إنتر
```

أو من لوحة Cloudflare: Workers & Pages ← `mirsad-readings` ← Settings ←
Variables and Secrets ← Add ← نوع **Secret** ← الاسم `GOOGLE_CLIENT_ID`.

في Google Cloud Console لازم كمان: Authorized JavaScript origins فيها
`https://elsayedabosama1-cmyk.github.io`، و OAuth consent screen منشورة على Production.
السر متغيرش منه حاجة تانية، ومحتاجش client secret.

---

## 2) المسارات

كل الردود JSON بـ `Content-Type: application/json; charset=utf-8` و`Cache-Control: no-store`.
كل مسارات الحساب ما عدا `/v1/auth/google` محتاجة جلسة صالحة، ومقصورة على صاحب الجلسة
بس (مفيش أي طريقة تقرا أو تكتب صفوف مستخدم تاني).

### `POST /v1/auth/google`

```json
{ "id_token": "<Google ID token>" }
```

بيتقبل كمان المفتاح `credential` (ده الاسم اللي GIS بيرجّعه) أو `idToken`.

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
`403 email_not_verified` · `503 auth_not_configured` · `503 jwks_unavailable`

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
| `sessions` | `token_hash` (PK, SHA-256), `user_id` → users, `created_at`, `expires_at`, `last_seen_at`, `user_agent`, `revoked_at` |
| `favorites` | PK (`user_id`, `article_id`), `created_at` — مربوطة بالمستخدم مش بالجهاز |
| `notification_prefs` | `user_id` (PK), `enabled`, `prefs_json`, `updated_at` |

كل الجداول `ON DELETE CASCADE` على `user_id`.

---

## 6) المسارات القديمة — زي ما هي

- `GET /v1/readings/latest` (نفس الرد ونفس CORS `https://elsayedabosama1-cmyk.github.io`)
- `POST /v1/readings/collect` (نفس `READINGS_TOKEN`)
- `GET /` (نفس رد التعريف)

مفيش أي تغيير في سلوكهم، والاختبارات بتتأكد من كده بعد كل نشر.

---

## 7) الاختبارات

```bash
node worker/test/auth.test.mjs   # ١٩ اختبار للتحقق من التوكن وCORS، من غير أي سر حقيقي
```

الاختبارات الحية (جلسات ومحفوظات وتفضيلات وعزل بين مستخدمين) بتتم على الوركر المنشور
بجلسات مؤقتة بتتزرع في D1 وبتتمسح بعد الاختبار.
