-- 0002_auth_attempts.sql — عدّاد محاولات تسجيل الدخول (rate limiting) على /v1/auth/google
-- نافذة منزلقة بسيطة: صف لكل محاولة، والقديم بيتشال مع كل فحص لنفس المفتاح.

CREATE TABLE IF NOT EXISTS auth_attempts (
  id     INTEGER PRIMARY KEY AUTOINCREMENT,
  bucket TEXT NOT NULL,   -- google_ip أو google_sub
  client TEXT NOT NULL,   -- عنوان IP أو معرّف جوجل (sub)
  at     TEXT NOT NULL    -- ISO-8601 UTC
);
CREATE INDEX IF NOT EXISTS idx_auth_attempts_lookup ON auth_attempts (bucket, client, at);
CREATE INDEX IF NOT EXISTS idx_auth_attempts_at ON auth_attempts (at);
