-- 0003_login_rate_limit.sql — عدّاد محاولات الدخول الذري على D1 (قاعدة mirsad-auth)
--
-- قاعدة منفصلة عن mirsad_readings بقصد: قاعدة القراءات عندها سقف قراءات،
-- ومحاولات الدخول كتابات متكررة مالهاش لازمة هناك.
--
-- صف واحد لكل مفتاح (ip:<addr> أو email:<addr>) بعدّاد ونافذة زمنية.
-- التحديث بيحصل في جملة واحدة (INSERT … ON CONFLICT DO UPDATE … RETURNING)
-- فمفيش قراءة-تعديل-كتابة تقدر تتزامن وتضيّع محاولات زي KV.

CREATE TABLE IF NOT EXISTS login_attempts (
  key        TEXT PRIMARY KEY,   -- 'ip:1.2.3.4' أو 'email:user@example.com'
  n          INTEGER NOT NULL,   -- عدد المحاولات داخل النافذة الحالية
  expires_at INTEGER NOT NULL    -- نهاية النافذة، ms epoch
);

CREATE INDEX IF NOT EXISTS idx_login_attempts_expires ON login_attempts (expires_at);
