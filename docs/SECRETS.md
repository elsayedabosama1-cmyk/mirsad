# الأسرار ومتغيرات البيئة

هذه الصفحة توثق أسماء الإعدادات فقط. لا تُدرج قيم الأسرار أو محتوياتها في Git أو السجلات أو لقطات الشاشة.

## GitHub Actions Secrets

| الاسم | الاستخدام |
|---|---|
| `MIRSAD_SOURCES_JSON` | محتوى إعداد مصادر RSS الذي يُكتب مؤقتًا إلى `data/sources.json` أثناء Workflow الاستيراد |
| `MIRSAD_KEYSTORE_BASE64` | ملف keystore الخاص بتوقيع APK، بترميز Base64 |
| `MIRSAD_KEYSTORE_PASSWORD` | كلمة مرور keystore |
| `MIRSAD_KEY_ALIAS` | اسم المفتاح داخل keystore |
| `MIRSAD_KEY_PASSWORD` | كلمة مرور المفتاح |
| `FB_TOKEN` | توكن Facebook لمزامنة الصفحات وعمليات Reels |

قد تستخدم Workflows أخرى إعدادات إضافية عند توسيعها؛ راجع ملفات YAML قبل تغيير إعدادات المستودع.

## Cloudflare Worker Secrets / Variables

وفق `worker/README.md`، يتطلب وسيط الإدارة:

- `GITHUB_TOKEN` كـSecret بصلاحيات Contents وActions اللازمة للمستودع.
- `JWT_SECRET` كـSecret عشوائي طويل (40 حرفًا أو أكثر وفق دليل Worker).
- `BOOTSTRAP_KEY` كـSecret مؤقت لإنشاء أول حساب.
- `REPO` كمتغير اختياري إذا اختلف اسم المستودع عن القيمة الافتراضية.
- `ALLOWED_ORIGINS` كمتغير اختياري لتحديد أصول CORS المسموح بها.

كما يتطلب ربط Cloudflare KV باسم binding هو `USERS`.

## سجل التدقيق عبر Cloudflare D1

يمكن لبوابة النشر استخدام D1 عند توفير:

- `MIRSAD_D1_ACCOUNT_ID`
- `MIRSAD_D1_DATABASE_ID`
- `MIRSAD_D1_TOKEN`
- `MIRSAD_D1_BASE_URL` (اختياري؛ له قيمة افتراضية في السكربت)

عند عدم اكتمال إعداد D1، يستخدم السكربت ملف التدقيق المحلي خارج المستودع.

## قواعد أمنية

1. استخدم GitHub Secrets أو Cloudflare Secrets للقيم الحساسة.
2. لا ترفع `android/keystore.properties` أو ملفات `.jks`.
3. لا تطبع التوكنات أو كلمات المرور في Workflow logs.
4. امنح GitHub token أقل صلاحيات لازمة، وراجع صلاحياته عند تغيير مسارات الإدارة.
5. دوّر السر فورًا إذا ظهر في commit أو log أو مشاركة غير مقصودة.
6. لا تعتبر أسماء الأسرار دليلًا على أن قيمها موجودة أو صالحة؛ تحقق من حالة التشغيل دون كشفها.
