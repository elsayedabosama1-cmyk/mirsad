# وسيط مِرصد (Cloudflare Worker)

بيخلّي الدخول بإيميل وباسورد وأدوار حقيقية، وبيكتب في GitHub بدل ما التطبيق يشيل أي مفتاح.

## الإعداد (مرة واحدة، مجاني ومن غير كارت)
1. اعمل حساب على cloudflare.com.
2. Workers & Pages ← Create ← Create Worker ← سمّيه `mirsad-api` ← Deploy.
3. Edit code ← امسح كل اللي فيه والصق محتوى `worker.js` ← Deploy.
4. Storage & Databases ← KV ← Create ← اسمه `mirsad-users`.
5. رجوع للـ Worker ← Settings ← Bindings ← Add ← KV namespace: اسم المتغير `USERS` والمخزن `mirsad-users` ← Deploy.
6. Settings ← Variables and Secrets ← Add (نوع Secret):
   - `GITHUB_TOKEN`: مفتاح GitHub (Contents: Read and write، و Actions: Read and write) على المستودع.
   - `JWT_SECRET`: أي كلام عشوائي طويل (40 حرف أو أكتر).
   - `BOOTSTRAP_KEY`: كلمة سر مؤقتة ليك لإنشاء أول حساب.
   - (اختياري) متغير عادي `REPO` لو اسم المستودع غير `elsayedabosama1-cmyk/mirsad`.
7. انسخ رابط الـ Worker (https://mirsad-api.xxxx.workers.dev).
8. في التطبيق: أيقونة الإدارة ← الصق الرابط ← حفظ ← "إنشاء حساب رئيس المجلس" ← ادخل بالإيميل.
9. من تبويب "المستخدمين" اعمل حسابات رئيس التحرير والمحررين.

## الأدوار
- رئيس مجلس الإدارة: كل حاجة + المستخدمين.
- رئيس التحرير: كل حاجة ما عدا المستخدمين (اعتماد، نشر، أرشفة، مصادر، علامات).
- محرر/صحفي ومراسل: إنشاء خبر وإرسال للمراجعة وتعديل أخبارهم قبل النشر ورفع الصور.

## حد محاولات الدخول — D1 باسم `mirsad-auth`

من ٢٤ ديسمبر ٢٠٢٦ عدّاد محاولات الدخول بقى على D1 مش KV (KV مش ذرية: قراءة‑تعديل‑كتابة
متزامنة بتضيّع محاولات). القاعدة منفصلة عن `mirsad_readings` بقصد — قاعدة القراءات
عندها سقف قراءات، ومحاولات الدخول كتابات متكررة مالهاش لازمة هناك.

**الخطوات على حساب Cloudflare:**
```bash
npx wrangler d1 create mirsad-auth
# حط database_id اللي بيطلع في ربط AUTH_DB
npx wrangler d1 migrations apply mirsad-auth --remote   # بيطبّق worker/migrations/0003_login_rate_limit.sql
```

**الربط المطلوب في الوركر (غير موجود في `wrangler.toml` لأنه ملف الوركر التاني):**
```toml
[[d1_databases]]
binding = "AUTH_DB"
database_name = "mirsad-auth"
database_id = "<من wrangler d1 create>"
```

لو الربط ناقص، مسار `/login` بيرجع 503 برسالة واضحة بدل ما يعدّي من غير حد محاولات.

الجدول: `login_attempts(key TEXT PRIMARY KEY, n INTEGER, expires_at INTEGER)` —
كل محاولة بتزيد العدّاد في جملة واحدة `INSERT … ON CONFLICT DO UPDATE … RETURNING`
(ذرية)، والصفوف المنتهية بتتشال بنسبة صغيرة من الطلبات.
