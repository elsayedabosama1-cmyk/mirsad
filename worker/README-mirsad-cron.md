# mirsad-cron (Cloudflare Worker)

النسخة اللي في `mirsad-cron.js` هي **نص الكود المنشور فعليًا** على Cloudflare، مسحوبة من الـAPI
في 2026-12-22. قبل كده مكانش فيه أي نسخة تحت git، فأي نشر جديد كان بيستبدل الكود نهائيًا.

## المكان

- الوركر: `mirsad-cron`
- حساب Cloudflare: `e4f656a59c1a3a202978a47f955b15b4` (Elsayedabosama1@gmail.com)
- حالة عامة: `https://mirsad-cron.elsayedabosama1.workers.dev/status`

## الجدولة

- cron trigger على الوركر: `*/30 * * * *` (كل نص ساعة)، متسجّل من 2026-12-15.
- كل tick بيعدّي على الـworkflows اللي في `WFS` ويبعت لكل واحد `workflow_dispatch`
  لو كان جوه نافذة الساعات المسموحة ومفيش له run شغال.

## اللي بيبعته

| workflow | النافذة |
|---|---|
| `import-news.yml` | كل ساعات اليوم (0–23) |
| `gold.yml` | 7–19 UTC |
| `gold-reel.yml` | الساعة 7 UTC عند الدقيقة 30، مرة واحدة في اليوم |

- الـdispatch: `POST https://api.github.com/repos/elsayedabosama1-cmyk/mirsad/actions/workflows/{file}/dispatches`
  بجسم `{"ref":"main"}`. (الاسم في الكود لسه `mirsad` القديم؛ شغال لأن GitHub بيعمل redirect.)
- قبل الإرسال بيسأل GitHub: لو فيه run بحالة `in_progress`/`queued`/`waiting` بيعدّيها.
- كمان بينادي `POST /v1/readings/collect` على وركر `mirsad-readings` في كل tick.

## الأسرار (أسماء فقط — القيم مش موجودة في المستودع)

- `GITHUB_TOKEN` — secret_text في إعدادات الوركر، بيستخدمه للـdispatch على GitHub.
- `READINGS_TOKEN` — secret_text، بيحمي نداء جمع القراءات.
- `READINGS` — service binding على وركر `mirsad-readings`.

## ملاحظات قبل أي تعديل

- `wrangler.toml` اللي في المجلد ده بتاع وركر تاني (`mirsad-readings`)، مش بتاع `mirsad-cron`.
- أي تغيير في `WFS` أو `tickOne` لازم يتحفظ هنا الأول، وبعدين ينشر بـ`npx wrangler deploy`
  أو `PUT /accounts/{account_id}/workers/scripts/mirsad-cron` (صلاحية Workers Scripts:Edit).
- متغيّرش الـcron نفسه لتقليل تكرار `import-news`: نفس الـtick بيشغّل `gold.yml` وجمع القراءات،
  والاتنين محتاجين نص ساعة. التغيير الصح هو بوابة ساعات لـ`import-news` بس.
