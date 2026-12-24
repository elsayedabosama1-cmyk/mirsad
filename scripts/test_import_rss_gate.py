#!/usr/bin/env python3
"""حارس بوابة النشر في scripts/import_rss.py (بيتشغّل في CI قبل كل استيراد).

بدون شبكة: المصدر ملف RSS محلي (file://)، وسجل التدقيق في مجلد مؤقت.

بيغطي:
  1) النشر التلقائي محتاج سياسة مفعّلة (data/publish_policy.json) + مصدر موثوق
     (allowAutoPublish) + مفيش حجز تحريري. أي نقص ⇒ طابور المراجعة.
  2) التلقائي بيكتب على الموقع والتطبيق بس، وعمره ما بيلمس صفحات فيسبوك.
  3) الحجز التحريري (data/editorial_rules.json) بيمنع التلقائي وسبب الحجز بيتسجل.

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
POLICY_ON = {'version': 1,
             'autoPublish': {'enabled': True, 'destinations': ['website', 'android_app'],
                             'reason': 'قرار تجريبي', 'approvedBy': 'رئيس مجلس الإدارة',
                             'approvedAt': '2026-12-16'},
             'trustedSources': {'ids': [], 'names': []}}


def feed_xml(titles):
    now = formatdate(time.time(), usegmt=True)
    items = ''.join(
        '<item><title>%s</title><link>https://example.com/a%d</link>'
        '<description>%s</description><pubDate>%s</pubDate></item>' % (t, i, SUMMARY, now)
        for i, t in enumerate(titles))
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            '<title>feed</title>%s</channel></rss>' % items)


def run_case(*, mode='auto', allow_auto=None, publishing=None, titles=None, pol=POLICY_ON,
             rules=None, raw_rules=None, source_cat='أخبار مصر', source_name='مصدر اختبار'):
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
    if pol is not None:
        (root / 'data' / 'publish_policy.json').write_text(
            json.dumps(pol, ensure_ascii=False), encoding='utf-8')
    if rules is not None:
        (root / 'data' / 'editorial_rules.json').write_text(
            json.dumps(rules, ensure_ascii=False), encoding='utf-8')
    if raw_rules is not None:
        (root / 'data' / 'editorial_rules.json').write_text(raw_rules, encoding='utf-8')
    (root / 'feed.xml').write_text(feed_xml(titles or [CLEAN_TITLE, CLEAN_TITLE + ' 2']), encoding='utf-8')

    env = {k: v for k, v in os.environ.items() if k not in ('PUBLISHING_ENABLED', 'MIRSAD_AUDIT_PATH')}
    env['MIRSAD_AUDIT_PATH'] = str(root / 'audit' / 'publish_audit.jsonl')
    env['MIRSAD_ALLOW_FILE_SOURCES'] = '1'   # خلاصة الاختبار محلية (file://) — للاختبارات بس
    if publishing is not None:
        env['PUBLISHING_ENABLED'] = publishing

    proc = subprocess.run([sys.executable, str(SCRIPT)], cwd=tmp, env=env,
                          capture_output=True, text=True)
    news = json.loads((root / 'data' / 'news.json').read_text(encoding='utf-8'))['news']
    audit_file = root / 'audit' / 'publish_audit.jsonl'
    audit = [json.loads(ln) for ln in audit_file.read_text(encoding='utf-8').splitlines() if ln.strip()] if audit_file.exists() else []
    status = json.loads((root / 'data' / 'sources_status.json').read_text(encoding='utf-8'))
    return proc, news, audit, status


def staged(news):
    return [n for n in news if n.get('st') == 'review']


def published(news):
    return [n for n in news if n.get('st') == 'published']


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
    trusted = dict(mode='auto', allow_auto=True)

    # ===== 1) مصدر موثوق + سياسة مفعّلة = نشر على الموقع والتطبيق بس =====
    proc, news, audit, status = run_case(**trusted)
    auto = [r for r in audit if r['action'] == 'auto_published']
    check('الاستيراد خلص بنجاح', proc.returncode == 0, proc.stderr[-400:])
    check('مصدر موثوق + سياسة مفعّلة بينشر تلقائي', len(published(news)) == 2,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))
    check('العناصر التلقائية متعلّمة autoPublished', all(n.get('autoPublished') == 1 for n in published(news)))
    check('التدقيق فيه سطر auto_published لكل خبر', len(auto) == 2, 'rows=%d' % len(auto))
    check('التلقائي على الموقع والتطبيق بس',
          bool(auto) and auto[0].get('destinations') == ['website', 'android_app'],
          json.dumps(auto[:1], ensure_ascii=False))
    check('سطر التلقائي فيه المصدر ووقت القراءة وسبب الأهلية',
          bool(auto) and auto[0].get('source') and auto[0].get('readAt') and auto[0].get('eligibility'),
          json.dumps(auto[:1], ensure_ascii=False))
    check('مفيش نشر اجتماعي من الاستيراد', all(not n.get('fb') for n in news)
          and all('facebook_pages' not in (r.get('destinations') or []) for r in audit))
    check('حالة المصدر بتقول autoPublish=true', status['sources'][0].get('autoPublish') is True,
          json.dumps(status['sources'][0], ensure_ascii=False))

    # ===== 2) أي شرط ناقص ⇒ مراجعة =====
    off = json.loads(json.dumps(POLICY_ON))
    off['autoPublish']['enabled'] = False
    cases = [
        ('سياسة مقفولة', dict(mode='auto', allow_auto=True, pol=off)),
        ('ملف سياسة ناقص', dict(mode='auto', allow_auto=True, pol=None)),
        ('مصدر غير موثوق', dict(mode='auto', allow_auto=False)),
        ('مصدر من غير allowAutoPublish', dict(mode='auto')),
        ('وضع review', dict(mode='review', allow_auto=True)),
    ]
    for label, kw in cases:
        proc, news, audit, status = run_case(**kw)
        check(label + ': مفيش نشر', len(published(news)) == 0,
              'pub=%d' % len(published(news)))
        check(label + ': العناصر في المراجعة', len(staged(news)) == 2,
              'review=%d' % len(staged(news)))
    proc, news, audit, status = run_case(mode='auto', allow_auto=True, publishing='true')
    check('PUBLISHING_ENABLED لوحده مبقى بيفتح حاجة', len(published(news)) == 2,
          'pub=%d' % len(published(news)))
    check('PUBLISHING_ENABLED متجاهل وبيطبع تنبيه', 'PUBLISHING_ENABLED متجاهل' in proc.stdout)

    # ===== 3) الحجز التحريري بيمنع التلقائي =====
    proc, news, audit, status = run_case(titles=[ISRAEL_TITLE], **trusted)
    check('إسرائيلي + مصدر موثوق: مفيش نشر تلقائي', len(published(news)) == 0,
          'pub=%d' % len(published(news)))
    check('إسرائيلي: بيتحجز في المراجعة', len(staged(news)) == 1, 'review=%d' % len(staged(news)))
    check('سبب الحجز متسجّل على العنصر', bool(staged(news)) and staged(news)[0].get('holdReason'),
          json.dumps(staged(news)[:1], ensure_ascii=False))
    check('سبب الحجز متسجّل في التدقيق', any(r.get('holdReason') for r in audit))
    check('حالة المصدر بتحسب heldRule', status['sources'][0].get('heldRule') == 1,
          json.dumps(status['sources'][0], ensure_ascii=False))

    proc, news, audit, status = run_case(titles=['قرار اسرائيلى جديد بشأن التصعيد'], **trusted)
    check('إملاء مختلف (اسرائيلى) بيتحجز', len(published(news)) == 0 and len(staged(news)) == 1,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))

    proc, news, audit, status = run_case(titles=[CLEAN_TITLE], source_cat='الشأن الإسرائيلي', **trusted)
    check('تصنيف إسرائيلي على المصدر بيتحجز', len(published(news)) == 0 and len(staged(news)) == 1,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))

    custom = {'holdForReview': {'sourceNames': ['مصدر حساس']}}
    proc, news, audit, status = run_case(titles=[CLEAN_TITLE], source_name='مصدر حساس',
                                         rules=custom, **trusted)
    check('مصدر مذكور بالاسم في editorial_rules بيتحجز',
          len(published(news)) == 0 and len(staged(news)) == 1,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))

    custom = {'holdForReview': {'keywords': ['الكنيست', 'قرار مخصص']}}
    proc, news, audit, status = run_case(titles=['قرار مخصص جديد'], rules=custom, **trusted)
    check('كلمة مفتاحية مخصّصة من editorial_rules بيتحجز',
          len(published(news)) == 0 and len(staged(news)) == 1,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))

    proc, news, audit, status = run_case(titles=[ISRAEL_TITLE], rules=None, **trusted)
    check('من غير ملف قواعد الافتراضي بيحجز برضه', len(published(news)) == 0 and len(staged(news)) == 1,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))

    proc, news, audit, status = run_case(titles=[ISRAEL_TITLE], raw_rules='{not json', **trusted)
    check('ملف قواعد باظ: بيرجع للافتراضي وبيحجز', len(published(news)) == 0 and len(staged(news)) == 1,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))
    check('ملف قواعد باظ: السكربت مبيقعش', proc.returncode == 0, proc.stderr[-300:])

    proc, news, audit, status = run_case(titles=[CLEAN_TITLE, ISRAEL_TITLE], **trusted)
    by_title = {n.get('t'): n for n in news}
    check('خلط: العادي ينشر والمحجوز يتحجز',
          len(published(news)) == 1 and len(staged(news)) == 1
          and by_title.get(CLEAN_TITLE, {}).get('st') == 'published'
          and by_title.get(ISRAEL_TITLE, {}).get('st') == 'review',
          json.dumps([(k, v.get('st')) for k, v in by_title.items()], ensure_ascii=False))
    check('خلط: المحجوز بس عليه سبب حجز',
          bool(by_title.get(ISRAEL_TITLE, {}).get('holdReason'))
          and not by_title.get(CLEAN_TITLE, {}).get('holdReason'))

    proc, news, audit, status = run_case(titles=['midfielder signs a new deal with the club'], **trusted)
    check('midfielder مش بيتحجز بسبب idf', len(published(news)) == 1 and len(staged(news)) == 0,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))
    proc, news, audit, status = run_case(titles=['IDF announces exercises in the north'], **trusted)
    check('IDF كلمة مستقلة بتتحجز', len(published(news)) == 0 and len(staged(news)) == 1,
          'pub=%d review=%d' % (len(published(news)), len(staged(news))))

    # ===== 8) حدود حجم الخلاصة وفك الضغط =====
    # قنبلة gzip: ملف صغير مضغوط بيفك لأكبر من الحد. لازم المصدر يترفض برسالة
    # حد واضحة، والاستيراد يكمل لباقي المصادر بدل ما العامل يقع أو يعلّق.
    import gzip as _gzip
    tmp = tempfile.mkdtemp(prefix='mirsad-bomb-')
    root = Path(tmp)
    (root / 'data').mkdir()
    src = {'id': 's1', 'name': 'قنبلة', 'cat': 'أخبار مصر', 'active': True,
           'url': 'file://' + str(root / 'feed.xml'), 'mode': 'auto', 'allowAutoPublish': True}
    (root / 'data' / 'sources.json').write_text(json.dumps({'sources': [src]}, ensure_ascii=False), encoding='utf-8')
    (root / 'data' / 'news.json').write_text(json.dumps({'version': 1, 'news': []}), encoding='utf-8')
    (root / 'data' / 'publish_policy.json').write_text(json.dumps(POLICY_ON, ensure_ascii=False), encoding='utf-8')
    (root / 'feed.xml').write_bytes(_gzip.compress(b'<rss><channel>' + b'<item><title>x</title></item>' * 400000 + b'</channel></rss>'))
    env = {k: v for k, v in os.environ.items() if k not in ('PUBLISHING_ENABLED', 'MIRSAD_AUDIT_PATH')}
    env['MIRSAD_AUDIT_PATH'] = str(root / 'audit' / 'publish_audit.jsonl')
    env['MIRSAD_ALLOW_FILE_SOURCES'] = '1'
    proc = subprocess.run([sys.executable, str(SCRIPT)], cwd=str(root), env=env,
                          capture_output=True, text=True)
    st = json.loads((root / 'data' / 'sources_status.json').read_text(encoding='utf-8'))['sources'][0]
    check('قنبلة gzip مرفوضة بالحد من غير انهيار',
          proc.returncode == 0 and not st.get('ok') and 'الحد' in (st.get('err') or ''),
          'rc=%s err=%s' % (proc.returncode, st.get('err')))
    bomb_news = json.loads((root / 'data' / 'news.json').read_text(encoding='utf-8'))['news']
    check('القنبلة ما نشرتش ولا حجزت حاجة', bomb_news == [], 'n=%d' % len(bomb_news))

    print()
    if FAILS:
        print('فشل %d اختبار من أصل %d' % (len(FAILS), TOTAL[0]))
        return 1
    print('كل الاختبارات نجحت (%d)' % TOTAL[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
