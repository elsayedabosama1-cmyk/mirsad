#!/usr/bin/env python3
"""اختبار بوابة النشر التلقائي وحجز الشأن الإسرائيلي في scripts/import_rss.py

بيتشغّل بدون شبكة: المصدر في الاختبار ملف RSS محلي (file://)، فمفيش أي طلب خارجي.
بيغطي حاجتين:
  1) mode=auto لوحده مبقاش ينشر، والنشر التلقائي محتاج PUBLISHING_ENABLED=true
     + allowAutoPublish: true على المصدر مع بعض.
  2) أخبار الشأن الإسرائيلي بتتحجز للمراجعة حتى لو المفتاحين مفتوحين
     (كلمة مفتاحية، تصنيف، أو مصدر مذكور في data/editorial_rules.json).

    python3 scripts/test_import_rss_gate.py
"""
import json
import os
import subprocess
import sys
import tempfile
import time
from email.utils import formatdate
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / 'import_rss.py'
SUMMARY = 'ملخص تجريبي طويل بما يكفي لتجاوز حد الثلاثين حرفًا في سكربت الاستيراد.'
CLEAN_TITLE = 'خبر اختبار عادي عن الأسعار في السوق'
ISRAEL_TITLE = 'نتنياهو يبحث ترتيبات أمنية جديدة'


def feed_xml(titles):
    now = formatdate(time.time(), usegmt=True)
    items = ''.join(
        '<item><title>%s</title><link>https://example.com/a%d</link>'
        '<description>%s</description><pubDate>%s</pubDate></item>' % (t, i, SUMMARY, now)
        for i, t in enumerate(titles)
    )
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            '<title>feed</title>%s</channel></rss>' % items)


def run_case(*, mode='auto', allow_auto=None, publishing=None, titles=None,
             rules=None, source_cat='أخبار مصر', source_name='مصدر اختبار'):
    """بيشغّل الاستيراد في مجلد مؤقت ويرجّع (النتيجة، news، inbox، status)."""
    titles = titles or [CLEAN_TITLE, CLEAN_TITLE + ' 2']
    tmp = tempfile.mkdtemp(prefix='mirsad-gate-')
    root = Path(tmp)
    (root / 'data').mkdir()
    src = {'id': 's1', 'name': source_name, 'cat': source_cat, 'active': True,
           'url': 'file://' + str(root / 'feed.xml'), 'mode': mode}
    if allow_auto is not None:
        src['allowAutoPublish'] = allow_auto
    (root / 'data' / 'sources.json').write_text(
        json.dumps({'sources': [src]}, ensure_ascii=False), encoding='utf-8')
    (root / 'data' / 'news.json').write_text(
        json.dumps({'version': 1, 'news': []}, ensure_ascii=False), encoding='utf-8')
    if rules is not None:
        (root / 'data' / 'editorial_rules.json').write_text(
            json.dumps(rules, ensure_ascii=False), encoding='utf-8')
    (root / 'feed.xml').write_text(feed_xml(titles), encoding='utf-8')

    env = {k: v for k, v in os.environ.items() if k != 'PUBLISHING_ENABLED'}
    if publishing is not None:
        env['PUBLISHING_ENABLED'] = publishing

    proc = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp, env=env,
                          capture_output=True, text=True)
    news = json.loads((root / 'data' / 'news.json').read_text(encoding='utf-8'))['news']
    inbox_file = root / 'data' / 'inbox.json'
    inbox = json.loads(inbox_file.read_text(encoding='utf-8'))['items'] if inbox_file.exists() else []
    status = json.loads((root / 'data' / 'sources_status.json').read_text(encoding='utf-8'))
    return proc, news, inbox, status


FAILS = []
TOTAL = [0]


def check(name, cond, detail=''):
    TOTAL[0] += 1
    if cond:
        print('PASS  ' + name)
    else:
        print('FAIL  ' + name + ('  <- ' + detail if detail else ''))
        FAILS.append(name)


def main():
    # ===== 1) بوابة النشر التلقائي =====
    proc, news, inbox, status = run_case(mode='auto')
    check('mode=auto لوحده مينشرش أي خبر', len(news) == 0,
          'news.json فيه %d خبر' % len(news))
    check('mode=auto لوحده ميروحش طابور المراجعة كاقتراح', len(inbox) == 2,
          'inbox فيه %d عنصر' % len(inbox))
    check('الاقتراح متعلّم suggested=1', all(i.get('suggested') == 1 for i in inbox),
          str([i.get('suggested') for i in inbox]))
    check('الاقتراح متعلّم mode=auto', all(i.get('mode') == 'auto' for i in inbox))
    check('سكربت الاستيراد خلص بنجاح', proc.returncode == 0, proc.stderr[-400:])
    check('حالة المصدر بتقول autoPublish=false',
          status['sources'][0].get('autoPublish') is False, json.dumps(status['sources'][0], ensure_ascii=False))
    check('حالة المصدر بتحسب العناصر المحتجزة', status['sources'][0].get('held') == 2,
          json.dumps(status['sources'][0], ensure_ascii=False))

    proc, news, inbox, _ = run_case(mode='auto', publishing='true')
    check('PUBLISHING_ENABLED=true من غير allowAutoPublish مينشرش', len(news) == 0,
          'news.json فيه %d خبر' % len(news))

    proc, news, inbox, _ = run_case(mode='auto', allow_auto=True, publishing='false')
    check('allowAutoPublish لوحده والمفتاح مطفأ مينشرش', len(news) == 0,
          'news.json فيه %d خبر' % len(news))

    proc, news, inbox, status = run_case(mode='auto', allow_auto=True, publishing='true')
    check('بالموافقتين الصريحتين بينشر', len(news) == 2, 'news.json فيه %d خبر' % len(news))
    check('الخبر المنشور متعلّم by=auto و st=published',
          all(n.get('by') == 'auto' and n.get('st') == 'published' for n in news))
    check('بالموافقتين مفيش اقتراحات في الطابور', len(inbox) == 0,
          'inbox فيه %d عنصر' % len(inbox))

    proc, news, inbox, _ = run_case(mode='review')
    check('mode=review مينشرش وبيدخل الطابور', len(news) == 0 and len(inbox) == 2,
          'news=%d inbox=%d' % (len(news), len(inbox)))

    # ===== 2) حجز الشأن الإسرائيلي (المفتاحين مفتوحين) =====
    both = dict(allow_auto=True, publishing='true')

    proc, news, inbox, status = run_case(titles=[ISRAEL_TITLE], **both)
    check('إسرائيلي + المفتاحين مفتوحين: مفيش نشر', len(news) == 0,
          'news.json فيه %d خبر' % len(news))
    check('إسرائيلي + المفتاحين مفتوحين: بيتحجز في الطابور', len(inbox) == 1,
          'inbox فيه %d عنصر' % len(inbox))
    check('سبب الحجز متسجّل على العنصر', bool(inbox) and inbox[0].get('holdReason'),
          json.dumps(inbox[0] if inbox else {}, ensure_ascii=False))
    check('العنصر المحجوز متعلّم suggested=1 و mode=auto',
          bool(inbox) and inbox[0].get('suggested') == 1 and inbox[0].get('mode') == 'auto')
    check('حالة المصدر بتحسب heldRule', status['sources'][0].get('heldRule') == 1,
          json.dumps(status['sources'][0], ensure_ascii=False))

    # نفس الخبر بالإملاء الثاني (اسرائيل / الاسرائيلى) لازم يتحجز برضه
    proc, news, inbox, _ = run_case(titles=['قرار اسرائيلى جديد بشأن التصعيد'], **both)
    check('إملاء مختلف (اسرائيلى) بيتحجز', len(news) == 0 and len(inbox) == 1,
          'news=%d inbox=%d' % (len(news), len(inbox)))

    # تصنيف إسرائيلي على المصدر
    proc, news, inbox, _ = run_case(titles=[CLEAN_TITLE], source_cat='الشأن الإسرائيلي', **both)
    check('تصنيف إسرائيلي على المصدر بيتحجز', len(news) == 0 and len(inbox) == 1,
          'news=%d inbox=%d' % (len(news), len(inbox)))

    # مصدر مذكور بالاسم في القواعد
    custom = {'holdForReview': {'sourceNames': ['مصدر حساس']}}
    proc, news, inbox, _ = run_case(titles=[CLEAN_TITLE], source_name='مصدر حساس',
                                    rules=custom, **both)
    check('مصدر مذكور بالاسم في editorial_rules بيتحجز',
          len(news) == 0 and len(inbox) == 1, 'news=%d inbox=%d' % (len(news), len(inbox)))

    # كلمة مفتاحية مخصّصة من الملف (قابلية التعديل من غير كود)
    custom = {'holdForReview': {'keywords': ['الكنيست', 'قرار مخصص']}}
    proc, news, inbox, _ = run_case(titles=['قرار مخصص جديد'], rules=custom, **both)
    check('كلمة مفتاحية مخصّصة من editorial_rules بيتحجز',
          len(news) == 0 and len(inbox) == 1, 'news=%d inbox=%d' % (len(news), len(inbox)))
    proc, news, inbox, _ = run_case(titles=['الكنيست يصوّت الليلة'], rules=custom, **both)
    check('الكلمة المخصّصة بتمنع النشر برضه', len(news) == 0, 'news.json فيه %d خبر' % len(news))

    # ملف القواعد مش موجود: الافتراضي لازم يفضل شغال
    proc, news, inbox, _ = run_case(titles=[ISRAEL_TITLE], rules=None, **both)
    check('من غير ملف قواعد الافتراضي بيحجز برضه', len(news) == 0 and len(inbox) == 1,
          'news=%d inbox=%d' % (len(news), len(inbox)))

    # ملف القواعد باظ (JSON غير صالح): الفشل في اتجاه الحجز مش النشر
    tmp = tempfile.mkdtemp(prefix='mirsad-bad-')
    root = Path(tmp)
    (root / 'data').mkdir()
    (root / 'data' / 'sources.json').write_text(json.dumps({'sources': [
        {'id': 's1', 'name': 'مصدر اختبار', 'cat': 'أخبار مصر', 'active': True,
         'url': 'file://' + str(root / 'feed.xml'), 'mode': 'auto', 'allowAutoPublish': True}]},
        ensure_ascii=False), encoding='utf-8')
    (root / 'data' / 'news.json').write_text(json.dumps({'version': 1, 'news': []}), encoding='utf-8')
    (root / 'data' / 'editorial_rules.json').write_text('{not json', encoding='utf-8')
    (root / 'feed.xml').write_text(feed_xml([ISRAEL_TITLE]), encoding='utf-8')
    proc = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp,
                          env={**os.environ, 'PUBLISHING_ENABLED': 'true'},
                          capture_output=True, text=True)
    news = json.loads((root / 'data' / 'news.json').read_text(encoding='utf-8'))['news']
    check('ملف قواعد باظ: بيرجع للافتراضي وبيحجز', len(news) == 0,
          'news.json فيه %d خبر' % len(news))
    check('ملف قواعد باظ: السكربت مبيقعش', proc.returncode == 0, proc.stderr[-300:])

    # خبر عادي + خبر إسرائيلي مع بعض: العادي ينشر والمحجوز يتحجز
    proc, news, inbox, _ = run_case(titles=[CLEAN_TITLE, ISRAEL_TITLE], **both)
    check('خلط: العادي ينشر والإسرائيلي يتحجز',
          len(news) == 1 and len(inbox) == 1
          and news[0]['t'] == CLEAN_TITLE and ISRAEL_TITLE == inbox[0]['title'],
          'news=%s inbox=%s' % ([n['t'] for n in news], [i['title'] for i in inbox]))

    # دقة المطابقة: كلمة لاتينية قصيرة جوه كلمة تانية متحجزش الخبر
    proc, news, inbox, _ = run_case(titles=['midfielder signs a new deal with the club'], **both)
    check('midfielder مش بيتحجز بسبب idf', len(news) == 1 and len(inbox) == 0,
          'news=%d inbox=%d' % (len(news), len(inbox)))
    proc, news, inbox, _ = run_case(titles=['IDF announces exercises in the north'], **both)
    check('IDF كلمة مستقلة بتتحجز', len(news) == 0 and len(inbox) == 1,
          'news=%d inbox=%d' % (len(news), len(inbox)))

    print()
    if FAILS:
        print('فشل %d اختبار من أصل %d' % (len(FAILS), TOTAL[0]))
        return 1
    print('كل الاختبارات نجحت (%d)' % TOTAL[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
