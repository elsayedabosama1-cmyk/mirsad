#!/usr/bin/env python3
"""بيحوّل عناصر data/scheduled.json اللي معادها جه لخبر منشور في data/news.json.

- العنصر اللي معاده لسه مجاش بيفضل زي ما هو في scheduled.json.
- العنصر المستحق بيتحول لخبر بحالة published وبيتعلّم في scheduled.json
  (status = published + id + published_at) عشان ميتنشرش مرتين.
- مفيش أي توكن خارجي ومفيش أي شبكة: قراءة وكتابة ملفين بس.
- العنصر اللي معاده خلال MARGIN_MS (١٨٠ ثانية) بيتنشر مع التشغيلة الحالية.
"""
import json, re, secrets, time
from datetime import datetime, timezone

SCHED = 'data/scheduled.json'
NEWS = 'data/news.json'
REQUIRED = ('at', 't', 'b', 'cat')

# هامش استباقي ثابت 180 ثانية (٣ دقايق): العنصر اللي معاده خلال التلات دقايق
# الجايين بيتنشر برضه. السبب: التشغيلة المجدولة بتاخد وقت قبل ما توصل للسكربت،
# فتشغيلة 09:57 بتلاقي بوست 10:00 لسه "مش مستحق" وتسيبه لللي بعدها فيتأخر.
MARGIN_MS = 180_000


def now_ms():
    return int(time.time() * 1000)


def parse_at(v):
    """ISO 8601 بمنطقة زمنية، أو مللي ثانية كرقم. أي حاجة تانية = خطأ واضح."""
    if isinstance(v, (int, float)):
        return int(v)
    s = str(v or '').strip()
    if re.fullmatch(r'\d{10,}', s):
        return int(s)
    d = datetime.fromisoformat(s.replace('Z', '+00:00'))
    if d.tzinfo is None:
        raise SystemExit('at لازم يكون معاه منطقة زمنية (مثال: 2026-12-09T10:00:00+02:00): ' + s)
    return int(d.timestamp() * 1000)


def new_id(taken):
    while True:
        i = secrets.token_hex(7)[:13]
        if i not in taken:
            return i


def main():
    sched = json.load(open(SCHED, encoding='utf-8'))
    # مفتاح إيقاف عام: لو paused=true مفيش أي نشر خالص، مهما كانت حالة العناصر.
    if sched.get('paused'):
        print('الطابور موقوف (paused=true): مفيش أي نشر.')
        return
    news = json.load(open(NEWS, encoding='utf-8'))
    items = sched.get('items') or []
    rows = news.setdefault('news', [])
    taken = {str(n.get('id')) for n in rows}
    t = now_ms()
    done = []
    for it in items:
        if it.get('status', 'queued') != 'queued':
            continue
        missing = [k for k in REQUIRED if not str(it.get(k) or '').strip()]
        if missing:
            it['status'] = 'blocked'
            it['reason'] = 'حقول ناقصة: ' + ', '.join(missing)
            continue
        at = parse_at(it['at'])
        if at > t + MARGIN_MS:
            continue
        nid = str(it.get('id') or '').strip() or new_id(taken)
        while nid in taken:
            nid = new_id(taken)
        rows.insert(0, {
            'id': nid,
            'h': [],
            't': str(it['t']).strip(),
            'b': str(it['b']),
            'cat': str(it['cat']).strip(),
            'src': str(it.get('src') or '').strip(),
            'au': '',
            'gov': '',
            'kw': '',
            'vid': '',
            'srcUrl': str(it.get('srcUrl') or '').strip(),
            'note': '',
            'brand': '',
            'an': '',
            'img': str(it.get('img') or '').strip(),
            'imgs': it.get('imgs') or [],
            'st': 'published',
            'by': str(it.get('by') or it.get('src') or ''),
            'auto': '0',
            'byE': '',
            'rn': '',
            'at': at,
            'later': 0,
            'fb': [],
        })
        taken.add(nid)
        it['status'] = 'published'
        it['id'] = nid
        it['published_at'] = at
        done.append({'id': nid, 't': it['t'], 'at': at})
    if done:
        news['version'] = int(news.get('version') or 0) + 1
    json.dump(sched, open(SCHED, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(news, open(NEWS, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('published:', len(done))
    for d in done:
        print(' ', d['id'], d['t'][:60], datetime.fromtimestamp(d['at'] / 1000, timezone.utc).isoformat())


if __name__ == '__main__':
    main()
