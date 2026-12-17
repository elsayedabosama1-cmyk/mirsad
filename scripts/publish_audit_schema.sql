-- جدول سجل تدقيق النشر في D1 (مخزن خاص، مش في الريبو العام).
-- الاستيراد بيكتب فيه لو الأسرار MIRSAD_D1_ACCOUNT_ID و MIRSAD_D1_DATABASE_ID
-- و MIRSAD_D1_TOKEN متظبطة؛ غير كده بيكتب في ملف بره الريبو (~/.mirsad/publish_audit.jsonl).
CREATE TABLE IF NOT EXISTS publish_audit (
  at          INTEGER NOT NULL,   -- مللي ثانية
  at_iso      TEXT    NOT NULL,   -- وقت مقروء
  action      TEXT    NOT NULL,   -- auto_published | staged_for_review | approved | rejected | expired_pending
  item_id     TEXT    NOT NULL,
  title       TEXT,
  source      TEXT,
  actor_ref   TEXT,               -- معرّف مجزّأ (sha256 أول 12) — مفيش إيميلات
  actor_name  TEXT,
  actor_role  TEXT,
  reason      TEXT,
  destinations TEXT,              -- JSON array: website / android_app (الاجتماعي مش هنا)
  news_id     TEXT
);
CREATE INDEX IF NOT EXISTS publish_audit_at ON publish_audit (at);
