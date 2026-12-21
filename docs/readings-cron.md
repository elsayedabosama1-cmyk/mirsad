# جمع القراءات على Cloudflare (جدولة مضمونة)

كرون جيت هاب في المستودع ده بيتأخر أو مابيشتغلش، فقراءات الأسعار بتقف. الحل: Worker على
Cloudflare بيكتب في D1 كل ١٥ دقيقة، والموقع يقرا منه.

## اللي جاهز في المستودع
- `worker/readings-cron.js` — بيجمع (جولد بيليون سوق + دهب اليوم تحقق + gold-api أونصة/فضة)،
  بيكتب في جدول `readings`، وبيرجع `GET /v1/readings/latest` بـ CORS لموقع مرصد.
- `worker/wrangler.toml` — ربط D1 (`mirsad_db`) و cron كل ١٥ دقيقة.

## الخطوات اللي محتاجة المالك (حساب Cloudflare elsayedabosama4)
الحساب ده مش متاح من جلسة المساعد، فلازم تتنفذ من عنده:

1. `cd worker && npx wrangler login` (أو `CLOUDFLARE_API_TOKEN` بصلاحية Workers Scripts:Edit + D1:Edit).
2. `npx wrangler secret put READINGS_TOKEN` — أي نص طويل عشوائي (بيحمي التشغيل اليدوي بس).
3. `npx wrangler deploy` — بيرفع الـWorker ويسجّل الكرون.
4. يتأكد إن جدول `readings` موجود في `mirsad_db` (موجود بالفعل من ٢١ ديسمبر).
5. بعد أول تشغيل: `curl https://mirsad-readings.<account>.workers.dev/v1/readings/latest`
   لازم يرجع ١٥ صف تقريبًا وفيهم `GOLD21K-EGP` بوقت جديد.

## بعد ما يشتغل
- الموقع يتحول من `data/gold-readings.json` لـ `/v1/readings/latest` (تعديل في
  `js/market-strip.js` و`market.html`: تغيير `LOCAL` لمصدرين بالتتابع).
- ووركفلو `gold-readings.yml` يتوقف (أو يفضل احتياطي).
- حارس الطزاجة (ساعتين) موجود بالفعل في الشاشة والشريط، فهيشتغل صح لو الكرون وقف.
