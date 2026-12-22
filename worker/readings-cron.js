// جمع قراءات الأسعار كل ١٥ دقيقة من غير الاعتماد على كرون جيت هاب.
// بيشتغل على Cloudflare Worker: cron trigger بيكتب في D1، و GET /v1/readings/latest
// بيرجع آخر قراءة لكل أداة مع CORS لموقع مرصد.
// المصادر: جولد بيليون (سوق، العيارات الخمسة) + دهب اليوم (تحقق) + gold-api (أونصة/فضة).

const UA = 'Mozilla/5.0 (compatible; MirsadBot/1.0; +https://elsayedabosama1-cmyk.github.io/mirsad-news/)';
const SITE = 'https://elsayedabosama1-cmyk.github.io';
const KARATS = ['24', '22', '21', '18', '14'];
const PURITY = { '24': 1.0, '22': 0.916, '21': 0.875, '18': 0.75, '14': 0.585 };

async function getJson(url) {
  const r = await fetch(url, { headers: { 'User-Agent': UA } });
  if (!r.ok) throw new Error(url + ' ' + r.status);
  return r.json();
}

function nowIso() { return new Date().toISOString().replace(/\.\d+Z$/, 'Z'); }

async function bullion() {
  const out = {};
  for (const r of await getJson('https://goldbullioneg.com/wp-json/gbs/prices')) {
    if (r.is_hidden) continue;
    const d = String(r.description || '').trim();
    for (const k of KARATS) if (d === 'عيار ' + k && r.askValue != null) out[k] = Number(r.askValue);
  }
  return out;
}

async function dahab() {
  const d = await getJson('https://dahabalyoum.com/wp-json/pm/v1/prices/current?country=EG');
  const rows = ((d.data || {}).gold || {}).rows || [];
  const out = {};
  for (const r of rows) {
    if (r.is_fallback) continue;
    const k = String(r.key);
    if (k === '24') { out.k24 = Number(r.sell); out.k24At = r.timestamp_utc || r.updated_at; }
    if (k === 'ounce') { out.ounce = Number(r.sell); out.ounceAt = r.timestamp_utc || r.updated_at; }
  }
  return out;
}

async function collect() {
  const fetched = nowIso();
  const rows = [];
  const errors = [];
  let bull = {};
  try { bull = await bullion(); } catch (e) { errors.push('bullion: ' + e.message); }
  const missing = KARATS.filter((k) => bull[k] == null);

  if (!missing.length) {
    for (const k of KARATS) {
      rows.push([`GOLD${k}K-EGP`, fetched, bull[k], 'EGP', 'goldbullioneg', 'market', 'quoted', 'سعر السوق — جولد بيليون، وقت الرصد']);
    }
    rows.push(['GOLDPOUND-EGP', fetched, Math.round(bull['21'] * 8 * 100) / 100, 'EGP', 'goldbullioneg', 'market', 'derived', '٨ جرام × عيار ٢١ (محسوب)']);
  }

  try {
    const d = await dahab();
    if (d.k24) rows.push(['DAHAB24K-EGP', d.k24At || fetched, d.k24, 'EGP', 'dahabalyoum-api', 'check', 'quoted', 'تحقق — دهب اليوم']);
    if (d.ounce) rows.push(['XAU-EGP-OZ', d.ounceAt || fetched, d.ounce, 'EGP', 'dahabalyoum-api', 'market', 'quoted', 'أونصة الذهب بالجنيه']);
    if (missing.length && d.k24) {
      // احتياطي: دهب اليوم عيار ٢٤ مقروء والباقي محسوب
      for (const k of KARATS) {
        if (k === '24') { rows.push(['GOLD24K-EGP', d.k24At || fetched, d.k24, 'EGP', 'dahabalyoum-api', 'market', 'quoted', 'سعر السوق المقروء (احتياطي)']); continue; }
        rows.push([`GOLD${k}K-EGP`, d.k24At || fetched, Math.round(d.k24 * PURITY[k] * 100) / 100, 'EGP', 'dahabalyoum-api', 'market', 'derived', `محسوبة من عيار ٢٤ × النقاء ${PURITY[k]}`]);
      }
    }
  } catch (e) { errors.push('dahab: ' + e.message); }

  for (const [sym, inst] of [['XAU', 'XAU-USD-OZ'], ['XAG', 'XAG-USD-OZ']]) {
    try {
      const p = await getJson(`https://api.gold-api.com/price/${sym}`);
      rows.push([inst, p.updatedAt || fetched, Number(p.price), 'USD', 'gold-api', 'spot', 'quoted', '']);
    } catch (e) { errors.push(`gold-api ${sym}: ` + e.message); }
  }
  return { rows, errors, fetched };
}

async function store(env, rows) {
  const stmt = env.DB.prepare(
    `INSERT INTO readings (instrument_id, observed_at, value, unit, source_id, source_kind, reliability, note, fetched_at)
     VALUES (?,?,?,?,?,?,?,?,?)
     ON CONFLICT(instrument_id, observed_at, source_id) DO UPDATE SET value=excluded.value, note=excluded.note, fetched_at=excluded.fetched_at`
  );
  const fetched = nowIso();
  await env.DB.batch(rows.map((r) => stmt.bind(r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7], fetched)));
}

async function latest(env) {
  const { results } = await env.DB.prepare(
    `SELECT instrument_id, observed_at, value, unit, source_id, source_kind, reliability, note
     FROM readings r
     WHERE observed_at = (SELECT MAX(observed_at) FROM readings WHERE instrument_id = r.instrument_id)
     ORDER BY instrument_id`
  ).all();
  return results || [];
}

export default {
  async scheduled(event, env, ctx) {
    const { rows, errors } = await collect();
    if (!rows.length) { console.error('readings: مفيش صفوف — ' + errors.join(' | ')); return; }
    await store(env, rows);
    console.log(`readings: ${rows.length} rows, errors: ${errors.length}`);
  },

  async fetch(request, env) {
    const url = new URL(request.url);
    const cors = {
      'Access-Control-Allow-Origin': SITE,
      'Access-Control-Allow-Methods': 'GET, OPTIONS',
      'Content-Type': 'application/json; charset=utf-8',
      'Cache-Control': 'public, max-age=60',
    };
    if (request.method === 'OPTIONS') return new Response(null, { headers: cors });
    if (url.pathname === '/v1/readings/latest') {
      const latestRows = await latest(env);
      return new Response(JSON.stringify({ generated_at: nowIso(), latest: latestRows }), { headers: cors });
    }
    if (url.pathname === '/v1/readings/collect' && request.method === 'POST') {
      // مشغّل يدوي محمي بالتوكن (لو المفتاح متظبط)
      const tok = request.headers.get('authorization') || '';
      if (!env.READINGS_TOKEN || tok !== 'Bearer ' + env.READINGS_TOKEN) {
        return new Response(JSON.stringify({ error: 'unauthorized' }), { status: 401, headers: cors });
      }
      const { rows, errors } = await collect();
      if (rows.length) await store(env, rows);
      return new Response(JSON.stringify({ stored: rows.length, errors }), { headers: cors });
    }
    return new Response(JSON.stringify({ error: 'not found' }), { status: 404, headers: cors });
  },
};
