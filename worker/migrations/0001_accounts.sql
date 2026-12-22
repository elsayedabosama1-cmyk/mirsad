-- 0001_accounts.sql — حسابات مستخدمي مرصد (جوجل) + الجلسات + المحفوظات + تفضيلات الإشعارات
-- نفس قاعدة mirsad_readings اللي بيستخدمها وركر mirsad-readings.
-- جداول جديدة بس: مفيش أي تغيير على جدول readings.

CREATE TABLE IF NOT EXISTS users (
  id             TEXT PRIMARY KEY,              -- u_<uuid> من السيرفر
  google_sub     TEXT NOT NULL UNIQUE,          -- معرّف جوجل الثابت (sub)
  email          TEXT NOT NULL DEFAULT '',
  email_verified INTEGER NOT NULL DEFAULT 0,
  name           TEXT NOT NULL DEFAULT '',
  picture        TEXT NOT NULL DEFAULT '',
  created_at     TEXT NOT NULL,
  updated_at     TEXT NOT NULL,
  last_login_at  TEXT
);
CREATE INDEX IF NOT EXISTS idx_users_email ON users (email);

CREATE TABLE IF NOT EXISTS sessions (
  token_hash   TEXT PRIMARY KEY,                -- SHA-256 للتوكين الخام (التوكين نفسه مش مخزّن)
  user_id      TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at   TEXT NOT NULL,
  expires_at   TEXT NOT NULL,
  last_seen_at TEXT,
  user_agent   TEXT,
  revoked_at   TEXT
);
CREATE INDEX IF NOT EXISTS idx_sessions_user ON sessions (user_id);
CREATE INDEX IF NOT EXISTS idx_sessions_expires ON sessions (expires_at);

-- المحفوظات مربوطة بالمستخدم، مش بالجهاز.
CREATE TABLE IF NOT EXISTS favorites (
  user_id    TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  article_id TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY (user_id, article_id)
);
CREATE INDEX IF NOT EXISTS idx_favorites_user_created ON favorites (user_id, created_at DESC);

-- التفضيلات: enabled عمود ثابت، وباقي الاختيارات JSON مرن (topics/sections/sources/extra)
-- فإضافة نوع تفضيل جديد مش محتاجة migration.
CREATE TABLE IF NOT EXISTS notification_prefs (
  user_id    TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  enabled    INTEGER NOT NULL DEFAULT 1,
  prefs_json TEXT NOT NULL DEFAULT '{}',
  updated_at TEXT NOT NULL
);
