// split-news.mjs — تقسيم data/news.json لملف فهرس + ملفات يومية.
// الفهرس: ملخّصات خفيفة (بدون نص الخبر) عشان القائمة والبحث يشتغلوا من غير تحميل كل الأخبار.
// ملفات الأيام: الأخبار كاملة، ملف لكل يوم.
import { readFileSync, writeFileSync, mkdirSync, rmSync } from 'node:fs';
import { resolve, dirname } from 'node:path';

const TZ = 'Africa/Cairo';
const SUMMARY_FIELDS = ['id', 't', 'cat', 'src', 'brand', 'img', 'st', 'at', 'by', 'auto'];

export function dayKey(at, tz = TZ) {
  const ms = Number(at);
  const d = new Date(ms);
  if (!Number.isFinite(ms) || Number.isNaN(d.getTime())) return null;
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: tz, year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(d);
  const get = (t) => parts.find((p) => p.type === t)?.value;
  return `${get('year')}-${get('month')}-${get('day')}`;
}

export function splitNews(db, { tz = TZ } = {}) {
  const items = Array.isArray(db.news) ? db.news : [];
  const byDay = new Map();
  const summaries = [];
  for (const it of items) {
    const key = dayKey(it.at, tz) || 'unknown';
    if (!byDay.has(key)) byDay.set(key, []);
    byDay.get(key).push(it);
    const s = {};
    for (const f of SUMMARY_FIELDS) if (it[f] !== undefined) s[f] = it[f];
    summaries.push(s);
  }
  const days = [...byDay.keys()].sort().reverse();
  const index = {
    version: db.version ?? null,
    generated_at: new Date().toISOString(),
    timezone: tz,
    counts: { total: items.length, days: days.length },
    days: days.map((d) => ({ date: d, file: `days/${d}.json`, count: byDay.get(d).length })),
    meta: { brands: db.brands, pages: db.pages, plan: db.plan, log: db.log, home: db.home, texts: db.texts },
    items: summaries,
  };
  const dayFiles = new Map(days.map((d) => [`days/${d}.json`, { date: d, items: byDay.get(d) }]));
  return { index, dayFiles };
}

export function writeSplit(db, outDir, opts = {}) {
  const { index, dayFiles } = splitNews(db, opts);
  const dir = resolve(outDir, 'news');
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(resolve(dir, 'days'), { recursive: true });
  const write = (p, obj) => writeFileSync(resolve(dir, p), JSON.stringify(obj), 'utf8');
  write('index.json', index);
  for (const [p, obj] of dayFiles) write(p, obj);
  return { index, dayFiles, dir };
}

const isMain = process.argv[1] && process.argv[1].endsWith('split-news.mjs');
if (isMain) {
  const root = process.argv[2] || process.cwd();
  const db = JSON.parse(readFileSync(resolve(root, 'data/news.json'), 'utf8'));
  const { index, dir } = writeSplit(db, resolve(root, 'data'));
  console.log(`index: ${index.items.length} ملخّص، ${index.counts.days} يوم، مكتوب في ${dir}`);
}
