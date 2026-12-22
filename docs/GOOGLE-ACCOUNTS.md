# حسابات مِرصد الموحدة (Google OAuth)

## النطاق
Worker مستقل لحسابات الموقع وAndroid. لا يغيّر Worker إدارة التحرير الحالي ولا يضع Google/Firebase secrets داخل التطبيق. الحساب يُعرّف بواسطة Google `sub`، والبيانات الأساسية المخزنة: الاسم والبريد والصورة ومعرّف Google الداخلي. لا تُخزّن كلمة مرور Google أو ID Token.

## موارد Cloudflare
1. أنشئ D1 مخصصًا باسم `mirsad-accounts` (لا تستخدم قاعدة القراءات `mirsad_readings` أو قاعدة تحرير أخرى).
2. طبّق `worker/migrations/0001_google_accounts.sql` على قاعدة D1.
3. أنشئ Worker مستقلًا باسم `mirsad-account-api` وانشر `worker/mirsad-auth.js`.
4. اربط D1 بالاسم `DB`.
5. أضف متغيرًا عامًا `ALLOWED_ORIGINS` بقائمة origins الدقيقة للموقع والتطبيق عند الحاجة (Origins للويب فقط؛ لا تستخدم wildcard).
6. أضف Secret باسم `GOOGLE_WEB_CLIENT_ID`؟ لا، هذا Client ID عام وليس سرًا؛ ضعه كمتغير نصي عادي. لا تضع Client Secret في التطبيق أو Worker لهذا تدفق ID-token.
7. اربط Worker بنطاق API مخصص تحت نطاق الموقع عند تهيئة كوكي الموقع. موقع GitHub Pages الحالي وworkers.dev نطاقان مختلفان؛ كوكي `SameSite=None; Secure` قد تمنعه إعدادات حظر third-party cookies. قبل اعتماد جلسة الكوكي للموقع، اربط API بنطاق مخصص من نفس الموقع أو استخدم BFF same-site. Android يستخدم Bearer token.
8. لا تنشر قبل ضبط القيم واختبار Origins وD1.

## التحقق الأمني
- يتحقق الخادم من توقيع Google ID Token باستخدام مفاتيح Google العامة RS256، ثم يتحقق من `iss`, `aud`, `exp`, `iat`, `sub`, و`email_verified`، وكذلك `nonce` عشوائي يرسله العميل ويطابقه الخادم لمنع إعادة استخدام التوكن في جلسة أخرى.
- توجد حصة محاولات لإنشاء الجلسات لكل عنوان IP، وتُخزّن عداداتها في D1.
- `aud` يجب أن يساوي Web Client ID الذي يرسله التطبيق في `serverClientId`.
- لا يُقبل البريد غير الموثّق، ولا يُستخدم البريد وحده لربط هوية Google؛ المفتاح هو `sub`.
- جلسات عشوائية عالية entropy؛ قاعدة البيانات تحتفظ ببصمة SHA-256 فقط. جلسة الموقع HttpOnly/Secure، والتطبيق يستلم Bearer token.
- كل الاستعلامات مرتبطة بـuser_id المستخرج من الجلسة، ولا يقبل API user_id من العميل.
- لا يوجد مسار تسجيل دخول بكلمة مرور في هذا الـWorker.
- تنظيف الجلسات المنتهية دوريًا مطلوب تشغيليًا (يمكن إضافته إلى cron لاحقًا).

## API
- `POST /v1/auth/google` body: `{ "idToken": "...", "nonce": "...", "client": "web" | "android" }`
- `POST /v1/auth/logout`
- `GET /v1/me`
- `GET /v1/bookmarks`
- `POST /v1/bookmarks` body: `{ "articleId": "..." }`
- `DELETE /v1/bookmarks/{articleId}`
- `GET /v1/preferences`
- `PUT /v1/preferences` body: `{ "categories": [], "sources": [], "notificationsEnabled": true }`

## تكامل دورة الفحص كل 10 دقائق
الـWorker يحفظ تفضيلات الأقسام والمصادر ومفتاح إيقاف التنبيهات، لكنه لا يغيّر جدولة Android الحالية ولا يرسل إشعارات بنفسه. يجب أن يولّد العميل nonce عشوائيًا قويًا لكل محاولة، ويمرّره إلى Google وإلى API مع ID Token. ويجب أن يمرّر تطبيق Android بيانات الحساب/التفضيلات إلى منطق الفلترة المحلي بعد مزامنتها؛ لن تتغير دورة الفحص الدورية في هذا الجزء من الباك إند.

## ملاحظات الإطلاق
- لا يمكن اختبار Google token حقيقي أو تسجيل الدخول حتى إنشاء OAuth clients وضبط Web Client ID.
- لا يوجد نشر Cloudflare في هذا التغيير؛ هذا كود ومخطط قاعدة بيانات فقط.
- لا تضف OAuth Client Secret أو مفاتيح توقيع Android إلى Git.
