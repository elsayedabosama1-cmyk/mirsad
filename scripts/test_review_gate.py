#!/usr/bin/env python3
"""اختبارات بوابة النشر الموثّقة (دفعة ١ — مِرصد).

بدون شبكة: المصدر ملف RSS محلي (file://)، وسجل التدقيق في مجلد مؤقت.

بتغطي:
  1) النشر التلقائي: مصدر موثوق + سياسة مفعّلة ⇒ ينشر على الموقع والتطبيق بس.
  2) مصدر غير موثوق أو سياسة مقفولة أو ملف سياسة ناقص ⇒ طابور المراجعة.
  3) الحجز التحريري (الشأن الإسرائيلي) بيمنع التلقائي حتى لو المصدر موثوق.
  4) الوجهات الاجتماعية (صفحات فيسبوك) عمرها ما بتتنشر من الاستيراد.
  5) الاعتماد البشري: قرار موثّق (اسم/دور/سبب) وبيسجّل في التدقيق، والرفض مبيتنشرش.
  6) سجل التدقيق: مين/إمتى/إيه، من غير أي إيميل (معرّف مجزّأ بس)، وبره الريبو.

    python3 scripts/test_review_gate.py
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from email.utils import formatdate
from pathlib import Path

HERE = Path(__file__).resolve().parent
IMPORT = HERE / 'import_rss.py'
APPROVE = HERE / 'approve_publish.py'
GEN = HERE / 'gen_pages.py'

TITLE = 'خبر اختبار عن الأسعار في السوق المحلي'
TITLE2 = TITLE + ' 2'
SUMMARY = 'ملخص تجريبي طويل بما يكفي لتجاوز حد الثلاثين حرفًا في سكربت الاستيراد.'
APPROVER = ['--actor-email', 'chief@mirsad.news', '--actor-name', 'رئيس التحرير',
            '--actor-role', 'editor_in_chief']
REASON = 'راجعته وتأكدت من المصدر'

FAILS = []
TOTAL = [0]


def check(name, cond, detail=''):
    TOTAL[0] += 1
    if cond:
        print('PASS  ' + name)
    else:
        print('FAIL  ' + name + ('  <- ' + detail if detail else ''))
        FAILS.append(name)


def feed_xml(titles):
    now = formatdate(time.time(), usegmt=True)
    items = ''.join(
        '<item><title>%s</title><link>https://example.com/a%d</link>'
        '<description>%s</description><pubDate>%s</pubDate></item>' % (t, i, SUMMARY, now)
        for i, t in enumerate(titles))
    return ('<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>'
            '<title>feed</title>%s</channel></rss>' % items)


def policy(enabled=True, trusted_ids=None, trusted_names=None, destinations=None):
    return {
        'version': 1,
        'autoPublish': {'enabled': enabled,
                        'destinations': destinations if destinations is not None else ['website', 'android_app'],
                        'reason': 'قرار تجريبي للنشر التلقائي على الموقع والتطبيق',
                        'approvedBy': 'رئيس مجلس الإدارة', 'approvedAt': '2026-12-16'},
        'trustedSources': {'ids': trusted_ids or [], 'names': trusted_names or []},
    }


def make_repo(titles=None, mode='auto', allow_auto=True, pol=None, rules=None, raw_policy=None):
    root = Path(tempfile.mkdtemp(prefix='mirsad-review-'))
    (root / 'data').mkdir()
    src = {'id': 's1', 'name': 'مصدر اختبار', 'cat': 'أخبار مصر', 'active': True,
           'url': 'file://' + str(root / 'feed.xml'), 'mode': mode}
    if allow_auto is not None:
        src['allowAutoPublish'] = allow_auto
    (root / 'data' / 'sources.json').write_text(
        json.dumps({'sources': [src]}, ensure_ascii=False), encoding='utf-8')
    (root / 'data' / 'news.json').write_text(
        json.dumps({'version': 1, 'news': []}, ensure_ascii=False), encoding='utf-8')
    if raw_policy is not None:
        (root / 'data' / 'publish_policy.json').write_text(raw_policy, encoding='utf-8')
    elif pol is not None:
        (root / 'data' / 'publish_policy.json').write_text(
            json.dumps(pol, ensure_ascii=False), encoding='utf-8')
    if rules is not None:
        (root / 'data' / 'editorial_rules.json').write_text(
            json.dumps(rules, ensure_ascii=False), encoding='utf-8')
    (root / 'feed.xml').write_text(feed_xml(titles or [TITLE, TITLE2]), encoding='utf-8')
    (root / 'robots.txt').write_text('User-agent: *\nAllow: /\n', encoding='utf-8')
    return root


def _ref(email):
    import hashlib
    return hashlib.sha256(email.strip().lower().encode('utf-8')).hexdigest()[:12]


def run(script, root, *args, audit=None, approvers=None):
    env = {k: v for k, v in os.environ.items()
           if k not in ('PUBLISHING_ENABLED', 'MIRSAD_AUDIT_PATH', 'MIRSAD_POLICY_PATH',
                        'MIRSAD_APPROVERS_PATH')}
    env['MIRSAD_AUDIT_PATH'] = audit or str(root / 'audit' / 'publish_audit.jsonl')
    env['MIRSAD_ALLOW_FILE_SOURCES'] = '1'   # خلاصة الاختبار محلية (file://) — للاختبارات بس
    if approvers is not None:
        env['MIRSAD_APPROVERS_PATH'] = str(approvers)
    return subprocess.run([sys.executable, str(script)] + list(args), cwd=str(root),
                          env=env, capture_output=True, text=True)


def news_of(root):
    return json.loads((root / 'data' / 'news.json').read_text(encoding='utf-8'))['news']


def audit_of(root):
    p = Path(root / 'audit' / 'publish_audit.jsonl')
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding='utf-8').splitlines() if ln.strip()]


def main():
    # ===== 1) مصدر موثوق + سياسة مفعّلة ⇒ نشر تلقائي للموقع والتطبيق =====
    root = make_repo(pol=policy())
    proc = run(IMPORT, root)
    news = news_of(root)
    audit = audit_of(root)
    auto = [r for r in audit if r['action'] == 'auto_published']
    check('الاستيراد خلص بنجاح', proc.returncode == 0, proc.stderr[-400:])
    check('مصدر موثوق + سياسة مفعّلة بينشر تلقائي', len([n for n in news if n.get('st') == 'published']) == 2,
          json.dumps([(n.get('id'), n.get('st')) for n in news], ensure_ascii=False))
    check('الخبر التلقائي متعلّم by=auto و autoPublished=1',
          all(n.get('by') == 'auto' and n.get('autoPublished') == 1 for n in news))
    check('التدقيق فيه سطر auto_published لكل خبر', len(auto) == 2, 'rows=%d' % len(auto))
    check('سطر التلقائي فيه المصدر ووقت القراءة وسبب الأهلية',
          bool(auto) and auto[0].get('source') and auto[0].get('readAt') and auto[0].get('eligibility')
          and auto[0].get('policyReason'), json.dumps(auto[:1], ensure_ascii=False))
    check('التلقائي بيكتب على الموقع والتطبيق بس',
          bool(auto) and auto[0].get('destinations') == ['website', 'android_app'],
          json.dumps(auto[:1], ensure_ascii=False))

    # ===== 2) الوجهات الاجتماعية ممنوعة دايمًا =====
    check('مفيش أي عنصر منشور على فيسبوك من الاستيراد',
          all(not n.get('fb') for n in news), json.dumps([n.get('fb') for n in news], ensure_ascii=False))
    check('مفيش سطر تدقيق بوجهة اجتماعية',
          all('facebook_pages' not in (r.get('destinations') or []) for r in audit))
    root_soc = make_repo(pol=policy(destinations=['website', 'android_app', 'facebook_pages']))
    run(IMPORT, root_soc)
    soc_audit = audit_of(root_soc)
    check('محاولة إضافة فيسبوك للسياسة بتتشال',
          all('facebook_pages' not in (r.get('destinations') or []) for r in soc_audit),
          json.dumps([r.get('destinations') for r in soc_audit], ensure_ascii=False))

    # ===== 3) سياسة مقفولة أو ملف ناقص ⇒ مراجعة =====
    for label, kw in (('سياسة مقفولة', dict(pol=policy(enabled=False))),
                      ('ملف سياسة ناقص', dict(pol=None))):
        r = make_repo(**kw)
        run(IMPORT, r)
        n = news_of(r)
        check(label + ': مفيش نشر تلقائي', not [x for x in n if x.get('st') == 'published'],
              json.dumps([x.get('st') for x in n], ensure_ascii=False))
        check(label + ': العناصر في المراجعة', len([x for x in n if x.get('st') == 'review']) == 2,
              json.dumps([x.get('st') for x in n], ensure_ascii=False))

    # ===== 4) مصدر غير موثوق ⇒ مراجعة =====
    r = make_repo(allow_auto=False, pol=policy())
    run(IMPORT, r)
    n = news_of(r)
    check('مصدر غير موثوق مينشرش تلقائي', not [x for x in n if x.get('st') == 'published'],
          json.dumps([x.get('st') for x in n], ensure_ascii=False))
    check('مصدر غير موثوق بيروح المراجعة', len([x for x in n if x.get('st') == 'review']) == 2)

    r = make_repo(pol=policy(trusted_ids=['s9']))
    run(IMPORT, r)
    n = news_of(r)
    check('قائمة المصادر الموثوقة بتحصر التلقائي', not [x for x in n if x.get('st') == 'published'],
          json.dumps([x.get('st') for x in n], ensure_ascii=False))

    # ===== 5) الحجز التحريري بيمنع التلقائي =====
    r = make_repo(titles=['نتنياهو يبحث ترتيبات أمنية جديدة'], pol=policy())
    run(IMPORT, r)
    n = news_of(r)
    check('الحجز التحريري بيمنع التلقائي', len(n) == 1 and n[0].get('st') == 'review',
          json.dumps(n[:1], ensure_ascii=False)[:200])
    check('سبب الحجز مسجّل على العنصر وفي التدقيق',
          bool(n) and n[0].get('holdReason') and any(x.get('holdReason') for x in audit_of(r)))

    # ===== 6) الاعتماد البشري =====
    r = make_repo(allow_auto=False, pol=policy())
    run(IMPORT, r)
    news = news_of(r)
    item_id = news[0]['id']

    proc = run(APPROVE, r, '--approve', item_id, '--actor-name', 'رئيس التحرير',
               '--actor-role', 'editor_in_chief', '--reason', REASON)
    check('اعتماد من غير إيميل مرفوض', proc.returncode == 2, proc.stdout[-200:])
    proc = run(APPROVE, r, '--approve', item_id, '--actor-email', 'rep@mirsad.news',
               '--actor-name', 'مراسل', '--actor-role', 'reporter', '--reason', REASON)
    check('اعتماد بدور مش من الأدوار العليا مرفوض', proc.returncode == 2, proc.stdout[-200:])
    proc = run(APPROVE, r, '--approve', item_id, *APPROVER, '--reason', '')
    check('اعتماد من غير سبب مكتوب مرفوض', proc.returncode == 2, proc.stdout[-200:])
    check('العنصر فضل قيد المراجعة بعد المحاولات المرفوضة',
          all(x.get('st') == 'review' for x in news_of(r)))
    check('مفيش سطر approved اتكتب من المحاولات المرفوضة',
          not [x for x in audit_of(r) if x['action'] == 'approved'])

    proc = run(APPROVE, r, '--approve', item_id, *APPROVER, '--reason', REASON)
    news = news_of(r)
    item = next((x for x in news if x.get('id') == item_id), None)
    check('الاعتماد الموثّق نجح', proc.returncode == 0, (proc.stdout + proc.stderr)[-300:])
    check('العنصر المعتمد بقى published', bool(item) and item.get('st') == 'published')
    check('العنصر المعتمد عليه موافقة موثّقة',
          bool(item) and item.get('approval', {}).get('byRef') == _ref('chief@mirsad.news')
          and item['approval'].get('reason') == REASON)
    check('بريد الموافق مش مكتوب في news.json العام',
          bool(item) and 'byE' not in item and 'byE' not in (item.get('approval') or {})
          and 'chief@mirsad.news' not in json.dumps(item, ensure_ascii=False))
    approved = [x for x in audit_of(r) if x['action'] == 'approved']
    check('التدقيق سجّل الاعتماد بسطر واحد', len(approved) == 1, 'rows=%d' % len(approved))
    check('سطر الاعتماد فيه مين/إمتى/إيه والعنصر',
          bool(approved) and approved[0]['itemId'] == item_id and approved[0]['title'] == TITLE
          and approved[0]['at'] > 0 and approved[0]['reason'] == REASON,
          json.dumps(approved[:1], ensure_ascii=False))

    gen = subprocess.run([sys.executable, str(GEN)], cwd=str(r), capture_output=True, text=True)
    pages = list((r / 'n').glob('*.html')) if (r / 'n').exists() else []
    check('بعد الاعتماد الصفحة اتولدت للموقع', gen.returncode == 0 and len(pages) == 1,
          'pages=%s %s' % ([p.name for p in pages], gen.stderr[-200:]))

    proc = run(APPROVE, r, '--approve', item_id, *APPROVER, '--reason', REASON)
    check('اعتماد نفس العنصر تاني مرفوض', proc.returncode == 2, proc.stdout[-200:])

    other_id = news[1]['id'] if len(news) > 1 else None
    proc = run(APPROVE, r, '--reject', other_id, *APPROVER, '--reason', 'المصدر غير موثوق')
    other = next((x for x in news_of(r) if x.get('id') == other_id), None)
    check('الرفض نجح والعنصر مش منشور',
          proc.returncode == 0 and bool(other) and other.get('st') == 'rejected',
          (proc.stdout + proc.stderr)[-200:])
    rejected = [x for x in audit_of(r) if x['action'] == 'rejected']
    check('التدقيق سجّل الرفض بالسبب',
          len(rejected) == 1 and rejected[0]['itemId'] == other_id
          and rejected[0]['reason'] == 'المصدر غير موثوق', json.dumps(rejected[:1], ensure_ascii=False))

    # ===== 7) السجل: من غير إيميلات وبره الريبو =====
    rows = audit_of(r)
    blob = json.dumps(rows, ensure_ascii=False)
    check('سجل التدقيق مفيهوش أي إيميل', '@' not in blob, blob[:200])
    check('المعرّف المجزّأ موجود في السجل',
          all(x['actor'].get('ref') for x in rows if x['action'] == 'approved'))
    want = hashlib.sha256(b'chief@mirsad.news').hexdigest()[:12]
    check('المعرّف المجزّأ صح', any(x['actor'].get('ref') == want for x in rows))
    default_path = str(Path.home() / '.mirsad' / 'publish_audit.jsonl')
    sys.path.insert(0, str(HERE))
    os.environ.pop('MIRSAD_AUDIT_PATH', None)
    import review_gate
    check('المسار الافتراضي للسجل بره الريبو', review_gate.AUDIT_PATH == default_path,
          review_gate.AUDIT_PATH)
    check('التدقيق ملف JSONL سليم ومتسلسل',
          [x['at'] for x in rows] == sorted(x['at'] for x in rows) and len(rows) >= 4,
          'rows=%d' % len(rows))

    # ===== 8) هوية الموافق: قائمة الموافقين المعتمدين =====
    def write_approvers(root, rows):
        p = Path(root) / 'data' / 'approvers.json'
        p.write_text(json.dumps({'version': 1, 'approvers': rows}, ensure_ascii=False), encoding='utf-8')
        return str(p)

    r2 = make_repo(allow_auto=False, pol=policy())
    run(IMPORT, r2)
    i2 = news_of(r2)[0]['id']
    ap2 = write_approvers(r2, [{'ref': _ref('chief@mirsad.news'), 'name': 'رئيس التحرير',
                                'role': 'editor_in_chief'}])
    proc = run(APPROVE, r2, '--approve', i2, '--actor-email', 'chief@mirsad.news',
               '--actor-name', 'رئيس التحرير', '--actor-role', 'chairman', '--reason', REASON,
               approvers=ap2)
    check('دور مخالف للقائمة مرفوض (الدور من الملف مش الـCLI)', proc.returncode == 2,
          (proc.stdout + proc.stderr)[-200:])
    proc = run(APPROVE, r2, '--approve', i2, '--actor-email', 'stranger@example.com',
               '--actor-name', 'حد تاني', '--actor-role', 'editor_in_chief', '--reason', REASON,
               approvers=ap2)
    check('إيميل مش في قائمة الموافقين مرفوض', proc.returncode == 2,
          (proc.stdout + proc.stderr)[-200:])
    check('العنصر فضل قيد المراجعة بعد المحاولتين المرفوضتين',
          all(x.get('st') == 'review' for x in news_of(r2)))
    proc = run(APPROVE, r2, '--approve', i2, '--actor-email', 'chief@mirsad.news',
               '--actor-name', 'رئيس التحرير', '--actor-role', 'editor_in_chief',
               '--reason', REASON, approvers=ap2)
    check('الاعتماد من موافق معتمد نجح', proc.returncode == 0, (proc.stdout + proc.stderr)[-300:])
    rows2 = [x for x in audit_of(r2) if x['action'] == 'approved']
    check('التدقيق سجّل إن هوية الموافق اتحققت',
          bool(rows2) and rows2[0]['actor'].get('verified') is True,
          json.dumps(rows2[:1], ensure_ascii=False))
    check('سجل التدقيق في الحالتين مفيهوش أي إيميل', '@' not in json.dumps(rows2, ensure_ascii=False))

    r3 = make_repo(allow_auto=False, pol=policy())
    run(IMPORT, r3)
    i3 = news_of(r3)[0]['id']
    missing = str(Path(r3) / 'data' / 'approvers.json')
    proc = run(APPROVE, r3, '--approve', i3, *APPROVER, '--reason', REASON, approvers=missing)
    rows3 = [x for x in audit_of(r3) if x['action'] == 'approved']
    check('غياب قائمة الموافقين ميكسرش النشر', proc.returncode == 0, (proc.stdout + proc.stderr)[-300:])
    check('غياب القائمة بيتسجل verified=false في التدقيق',
          bool(rows3) and rows3[0]['actor'].get('verified') is False,
          json.dumps(rows3[:1], ensure_ascii=False))

    # ===== 9) سجل التدقيق: لصق ذري وقفل بين العمليات =====
    adir = Path(tempfile.mkdtemp(prefix='mirsad-audit-'))
    apath = adir / 'audit.jsonl'
    code = ("import sys;sys.path.insert(0, %r);import review_gate as g;"
            "g.append_audit('probe', {'id': sys.argv[1]}, "
            "{'email': 'chief@mirsad.news', 'name': 'n', 'role': 'chairman'}, path=sys.argv[2])"
            % str(HERE))
    procs = [subprocess.Popen([sys.executable, '-c', code, 'x%d' % i, str(apath)],
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) for i in range(10)]
    for pr in procs:
        pr.communicate(timeout=60)
    got = [ln for ln in apath.read_text(encoding='utf-8').splitlines() if ln.strip()]
    parsed = []
    for ln in got:
        try:
            parsed.append(json.loads(ln))
        except Exception:
            pass
    check('١٠ عمليات بتكتب في نفس السجل: مفيش سطر ضايع', len(got) == 10, 'lines=%d' % len(got))
    check('كل سطر في السجل JSON سليم', len(parsed) == len(got), 'ok=%d/%d' % (len(parsed), len(got)))
    check('السجل مفيهوش أي إيميل بعد الكتابة المتوازية',
          '@' not in apath.read_text(encoding='utf-8'))

    # ملف من غير سطر أخير: اللصق ما يدمجش السطرين في سطر واحد
    apath2 = adir / 'audit2.jsonl'
    apath2.write_text('{"at":1}', encoding='utf-8')
    subprocess.run([sys.executable, '-c', code, 'y1', str(apath2)], capture_output=True, timeout=60)
    lines2 = [ln for ln in apath2.read_text(encoding='utf-8').splitlines() if ln.strip()]
    ok2 = True
    for ln in lines2:
        try:
            json.loads(ln)
        except Exception:
            ok2 = False
    check('ملف بدون سطر أخير: كل سطر يفضل JSON لوحده', ok2 and len(lines2) == 2, 'lines=%r' % lines2)

    # ===== 10) فشل سجل التدقيق = فشل القرار =====
    r6 = make_repo(allow_auto=False, pol=policy())
    run(IMPORT, r6)
    i6 = news_of(r6)[0]['id']
    bad = Path(r6) / 'audit_is_a_dir'
    bad.mkdir(parents=True, exist_ok=True)
    proc = run(APPROVE, r6, '--approve', i6, *APPROVER, '--reason', REASON, audit=str(bad))
    out = proc.stdout + proc.stderr
    check('فشل سجل التدقيق بيرجع رسالة عربية واضحة',
          proc.returncode == 2 and 'مقدرتش أسجل القرار في سجل التدقيق' in out, out[-200:])
    check('فشل السجل بيمنع حفظ القرار',
          all(x.get('st') == 'review' for x in news_of(r6)))

    print()
    if FAILS:
        print('فشل %d اختبار من أصل %d' % (len(FAILS), TOTAL[0]))
        return 1
    print('كل الاختبارات نجحت (%d)' % TOTAL[0])
    return 0


if __name__ == '__main__':
    sys.exit(main())
