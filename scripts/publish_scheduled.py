#!/usr/bin/env python3
"""بيحوّل العناصر المستحقة من طابور الجدولة إلى أخبار منشورة بأمان عند إعادة التشغيل.

يُحفظ معرّف ثابت في scheduled.json قبل كتابة الخبر. لو توقفت العملية بعد كتابة
news.json وقبل تحديث حالة الجدولة، تعثر التشغيلة التالية على نفس المعرّف وتكمل
من غير إنشاء خبر مكرر أو فقد الخبر.
"""
import json
import os
import re
import secrets
import tempfile
import time
from datetime import datetime, timezone

SCHED = 'data/scheduled.json'
NEWS = 'data/news.json'
REQUIRED = ('at', 't', 'b', 'cat')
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


def write_json_atomic(path, data, *, indent=None):
    """استبدال ذري للملف: لا تترك JSON مبتورًا عند انقطاع الكتابة."""
    folder = os.path.dirname(path) or '.'
    fd, tmp_path = tempfile.mkstemp(prefix='.mirsad-', suffix='.tmp', dir=folder)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False,
                      indent=indent, separators=None if indent else (',', ':'))
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)


def make_news_row(it, nid, at):
    return {
        'id': nid, 'h': [], 't': str(it['t']).strip(), 'b': str(it['b']),
        'cat': str(it['cat']).strip(), 'src': str(it.get('src') or '').strip(),
        'au': '', 'gov': '', 'kw': '', 'vid': '',
        'srcUrl': str(it.get('srcUrl') or '').strip(), 'note': '', 'brand': '',
        'an': '', 'img': str(it.get('img') or '').strip(), 'imgs': it.get('imgs') or [],
        'st': 'published', 'by': str(it.get('by') or it.get('src') or ''),
        'auto': '0', 'byE': '', 'rn': '', 'at': at, 'later': 0, 'fb': [],
    }


def same_scheduled_item(existing, it):
    if str(existing.get('t') or '').strip() != str(it.get('t') or '').strip():
        return False
    scheduled_url = str(it.get('srcUrl') or '').strip()
    existing_url = str(existing.get('srcUrl') or '').strip()
    return not (scheduled_url and existing_url and scheduled_url != existing_url)


def main():
    with open(SCHED, encoding='utf-8') as f:
        sched = json.load(f)
    if sched.get('paused'):
        print('الطابور موقوف (paused=true): مفيش أي نشر.')
        return
    with open(NEWS, encoding='utf-8') as f:
        news = json.load(f)

    items = sched.get('items') or []
    rows = news.setdefault('news', [])
    by_id = {str(n.get('id')): n for n in rows if n.get('id') is not None}
    taken = set(by_id)
    t = now_ms()
    due = []
    changed_schedule = False

    for it in items:
        if it.get('status', 'queued') != 'queued':
            continue
        missing = [k for k in REQUIRED if not str(it.get(k) or '').strip()]
        if missing:
            it['status'] = 'blocked'
            it['reason'] = 'حقول ناقصة: ' + ', '.join(missing)
            changed_schedule = True
            continue
        at = parse_at(it['at'])
        if at > t + MARGIN_MS:
            continue

        nid = str(it.get('id') or '').strip()
        if not nid:
            nid = new_id(taken)
            it['id'] = nid
            changed_schedule = True

        existing = by_id.get(nid)
        if existing is not None:
            if not same_scheduled_item(existing, it):
                it['status'] = 'blocked'
                it['reason'] = 'معرّف الخبر مستخدم لعنصر مختلف؛ راجع الطابور يدويًا'
                changed_schedule = True
                continue
            it['status'] = 'published'
            it['published_at'] = existing.get('at') or at
            changed_schedule = True
            continue

        due.append((it, nid, at))
        # حجز المعرّف يمنع تكراره في عنصر آخر من نفس الطابور.
        taken.add(nid)

    # نقطة استعادة: ثبّت المعرّفات قبل كتابة الأخبار، مع بقاء الحالة queued.
    if changed_schedule or due:
        write_json_atomic(SCHED, sched, indent=1)

    inserted = []
    for it, nid, at in due:
        # في حالة تكرار معرّف داخل الطابور، لا ننشئ خبرًا ثانيًا.
        if nid in by_id:
            continue
        row = make_news_row(it, nid, at)
        rows.insert(0, row)
        by_id[nid] = row
        inserted.append((it, nid, at))

    if inserted:
        news['version'] = int(news.get('version') or 0) + 1
        write_json_atomic(NEWS, news)

    # تُغلق عناصر الجدولة بعد ضمان وجود الخبر في news.json.
    for it, nid, at in inserted:
        it['status'] = 'published'
        it['id'] = nid
        it['published_at'] = at
    if inserted or changed_schedule:
        write_json_atomic(SCHED, sched, indent=1)

    print('published:', len(inserted))
    print('reconciled:', sum(1 for it in items if it.get('status') == 'published') - len(inserted))
    for it, nid, at in inserted:
        print(' ', nid, str(it['t'])[:60],
              datetime.fromtimestamp(at / 1000, timezone.utc).isoformat())


if __name__ == '__main__':
    main()
