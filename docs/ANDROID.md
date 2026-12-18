# تطبيق Android

## التقنيات والإعداد

- لغة التطبيق: Java.
- Android Gradle Plugin: `8.5.2`.
- Gradle المستخدم في Workflow: `8.7`.
- Java في Workflow: Temurin 17.
- `compileSdk` و`targetSdk`: 34.
- `minSdk`: 24.
- `applicationId`: `org.mirsad.app`.
- إصدار التطبيق الحالي في Gradle: `versionCode 8` و`versionName 1.4.0`.
- الاعتماديات المباشرة: AndroidX WorkManager وAndroidX Core.

## سلوك التطبيق

- `MainActivity` يفتح واجهة مِرصد الحية داخل WebView.
- أصول الويب المضمّنة داخل APK تُستخدم كخيار احتياطي عند انقطاع الاتصال.
- يطلب التطبيق إذن الإشعارات على Android 13 وما بعده.
- يسجل مهمة WorkManager دورية بفاصل لا يقل عن 15 دقيقة مع اشتراط اتصال الشبكة.
- `CheckWorker` يفحص `data/news.json` ويقارن الأخبار المنشورة/المستحقة بآخر فحص، ويراعي الموضوعات التي اختارها المستخدم.

## البناء المحلي

من مجلد `android/`:

```bash
gradle assembleDebug --no-daemon
```

لبناء إصدار Release موقّع، جهّز قيم التوقيع الأربع عبر ملف محلي `android/keystore.properties` (وهو ملف مستثنى من Git) أو متغيرات البيئة التالية:

- `MIRSAD_KEYSTORE_FILE`
- `MIRSAD_KEYSTORE_PASSWORD`
- `MIRSAD_KEY_ALIAS`
- `MIRSAD_KEY_PASSWORD`

ثم نفّذ:

```bash
gradle assembleRelease --no-daemon
```

يمكن استخدام `android/keystore.properties.example` كقالب، مع استبدال القيم التجريبية محليًا. لا ترفع ملف keystore أو كلمات المرور إلى المستودع.

## بناء APK عبر GitHub Actions

Workflow `build-apk.yml` يستخدم Java 17 وGradle 8.7، وينسخ ملفات الويب الأساسية إلى Android assets، ثم يبني Release. يتطلب Secret باسم `MIRSAD_KEYSTORE_BASE64` إلى جانب أسرار كلمات المرور واسم المفتاح الموضحة في [دليل الأسرار](SECRETS.md).

يتحقق Workflow من توقيع APK ومن عدم كونه debuggable، ثم ينشئ/يحدّث إصدار GitHub باسم `mirsad-apk` عند تحقق شرط النشر على `main`.

## نقاط تحقق قبل إصدار جديد

1. تحقق من أن عنوان النسخة الحية يعمل.
2. تحقق من تحديث ملفات الأصول المضمّنة عند الحاجة.
3. راجع صلاحيات الإشعارات وسلوك WorkManager على إصدارات Android المستهدفة.
4. تأكد من وجود أسرار التوقيع دون كشف قيمها.
5. راجع Artifact وسجل التحقق قبل اعتبار APK صالحًا للتوزيع.
