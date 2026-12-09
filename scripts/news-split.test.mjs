import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, statSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { splitNews, writeSplit, dayKey } from './split-news.mjs';

const SRC = process.env.NEWS_JSON || '/tmp/mirsad/data/news.json';
const db = JSON.parse(readFileSync(SRC, 'utf8'));
const original = db.news;

test('كل خبر في الأصل موجود مرة واحدة بالظبط بعد التقسيم', () => {
  const { index, dayFiles } = splitNews(db);
  const all = [...dayFiles.values()].flatMap((f) => f.items);
  assert.equal(all.length, original.length);
  const ids = new Set(all.map((x) => x.id));
  assert.equal(ids.size, original.length);
  for (const it of original) assert.ok(ids.has(it.id), 'خبر ضايع: ' + it.id);
  assert.equal(index.items.length, original.length);
});

test('الفهرس فيه نفس الترتيب ونفس الحقول الأساسية', () => {
  const { index } = splitNews(db);
  index.items.forEach((s, i) => {
    assert.equal(s.id, original[i].id);
    assert.equal(s.t, original[i].t);
    assert.equal(s.at, original[i].at);
  });
});

test('كل خبر في ملف اليوم الصح (توقيت القاهرة)', () => {
  const { dayFiles } = splitNews(db);
  for (const [path, f] of dayFiles) {
    assert.equal(path, `days/${f.date}.json`);
    for (const it of f.items) assert.equal(dayKey(it.at), f.date);
  }
  const sum = [...dayFiles.values()].reduce((n, f) => n + f.items.length, 0);
  assert.equal(sum, original.length);
});

test('البيانات الوصفية محفوظة زي ما هي', () => {
  const { index } = splitNews(db);
  for (const k of ['brands', 'pages', 'plan', 'log', 'home', 'texts']) {
    assert.deepEqual(index.meta[k], db[k], 'meta ناقص: ' + k);
  }
  assert.equal(index.version ?? null, db.version ?? null);
});

test('الحجم: الفهرس صغير وأكبر ملف يوم معقول', () => {
  const out = writeSplit(db, '/tmp/newssplit/out');
  const idxBytes = statSync(resolve(out.dir, 'index.json')).size;
  const daySizes = readdirSync(resolve(out.dir, 'days')).map((f) => statSync(resolve(out.dir, 'days', f)).size);
  const maxDay = Math.max(...daySizes);
  console.log('index bytes', idxBytes, 'days', daySizes.length, 'max day', maxDay);
  assert.ok(idxBytes < 320 * 1024, 'الفهرس كبير: ' + idxBytes);
  assert.ok(maxDay < 600 * 1024, 'ملف يوم كبير: ' + maxDay);
});
