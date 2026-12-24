-- 0004_readings_latest_index.sql — فهرس يخلّي "آخر قراءة لكل أداة" رخيص على D1
--
-- المشكلة: /v1/readings/latest كان بيستخدم استعلام مرتبط (correlated subquery)
-- على جدول readings كله، فكل طلب كان بيقرأ كل صفوف الجدول. D1 بيحسب الصفوف
-- المقروءة، والجدول بيكبر ~960 صف/يوم، فالطلب الواحد بقى يستهلك آلاف الصفوف
-- والموقع بيطلبه مع كل زيارة — وده اللي فوّت حد الخطة المجانية.
--
-- الفهرسين دول بيخلّوا MAX(observed_at) لكل instrument_id lookup على الفهرس
-- بدل مسح الجدول. آمن ومضاف (IF NOT EXISTS) ومش بيلمس أي بيانات.

CREATE INDEX IF NOT EXISTS idx_readings_instrument_observed
  ON readings (instrument_id, observed_at DESC);

CREATE INDEX IF NOT EXISTS idx_readings_observed
  ON readings (observed_at DESC);
