#!/usr/bin/env python3
"""بوابة النشر الموثّقة لمنصة مِرصد.

- النشر التلقائي مسموح للموقع والتطبيق بس، ومن مصادر موثوقة بس، ومحتاج تفعيل صريح
  في data/publish_policy.json (مكان واحد للإطفاء) مع سبب مسجّل.
- الوجهات الاجتماعية (صفحات فيسبوك الخمسة) مش بتتنشر من الاستيراد أبدًا؛ كل نشر
  عليها بموافقة صريحة منفصلة.
- أي عنصر مش مؤهل للتلقائي (مصدر غير موثوق، حجز تحريري، أو التلقائي مقفول) بيتحجز
  في طابور المراجعة بحالة st="review"، ومبيتنشرش غير بقرار موثّق.
- كل قرار بيتسجّل في سجل تدقيق (مين/إمتى/إيه) في مخزن خاص: D1 لو متظبّط، وإلا ملف
  بره الريبو. مفيش إيميلات في السجل: بيتخزن معرّف مجزّأ (actor.ref).
"""
import hashlib
import json
import os
import time
import urllib.request
from datetime import datetime, timezone

# سجل التدقيق بره الريبو افتراضيًا (مفيش إيميلات ولا بيانات تحريرية في ريبو عام).
AUDIT_PATH = os.environ.get('MIRSAD_AUDIT_PATH') or os.path.join(
    os.path.expanduser('~'), '.mirsad', 'publish_audit.jsonl')
NEWS_PATH = os.environ.get('MIRSAD_NEWS_PATH', 'data/news.json')
POLICY_PATH = os.environ.get('MIRSAD_POLICY_PATH', 'data/publish_policy.json')
AUDIT_MAX_LINES = 5000
AUDIT_MAX_BYTES = 2 * 1024 * 1024   # تقليم بالسطر لما الملف يعدي السقف ده

APPROVER_ROLES = {'chairman': 'رئيس مجلس الإدارة', 'editor_in_chief': 'رئيس التحرير'}

# الوجهات اللي النشر التلقائي مسموح بيها. الاجتماعية مش هنا ومالهاش استثناء.
SITE_DESTINATIONS = ['website', 'android_app']
SOCIAL_DESTINATIONS = ['facebook_pages']

POLICY_DEFAULT = {
    'version': 1,
    'autoPublish': {'enabled': False, 'destinations': list(SITE_DESTINATIONS),
                    'reason': '', 'approvedBy': '', 'approvedAt': ''},
    'trustedSources': {'ids': [], 'names': []},
}

PENDING_STATES = ('review', 'returned', 'pending_review')
MACHINE_ACTOR = {'email': 'rss-import@mirsad.local', 'name': 'استيراد RSS', 'role': 'system'}


class GateError(Exception):
    """قرار مرفوض. الرسالة بتتعرض للمستخدم زي ما هي."""


def now_ms():
    return int(time.time() * 1000)


def iso(ms):
    return datetime.fromtimestamp(ms / 1000, timezone.utc).astimezone().isoformat(timespec='seconds')


def load(path, default):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


# حقول خاصة ممنوع تطلع في ملف الأخبار العام: بريد الموافق واسمه في الرفض.
# الاتنين بيتسجلوا في سجل التدقيق بمرجع مجزّأ (actor_ref) بس.
PRIVATE_ITEM_KEYS = ('byE', 'rbE')


def strip_private(item):
    """يشيل بيانات الهوية الخاصة من عنصر قبل أي كتابة في news.json العام."""
    if not isinstance(item, dict):
        return item
    for k in PRIVATE_ITEM_KEYS:
        item.pop(k, None)
    ap = item.get('approval')
    if isinstance(ap, dict):
        ap.pop('byE', None)
    return item


def strip_private_fields(doc):
    """ينضّف كل عناصر مستند الأخبار — بيتنادى من save() فمافيش كتابة بتفوّت."""
    if isinstance(doc, dict):
        items = doc.get('news')
        if isinstance(items, list):
            for it in items:
                strip_private(it)
    return doc


def save(path, data):
    strip_private_fields(data)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, separators=(',', ':'))


def actor_ref(email):
    """معرّف مجزّأ بدل الإيميل: أول ١٢ حرف من sha256. الإيميل نفسه مش بيتخزن."""
    e = str(email or '').strip().lower()
    return hashlib.sha256(e.encode('utf-8')).hexdigest()[:12] if e else ''


# ===== سياسة النشر: مكان واحد للتفعيل والإطفاء =====
def load_policy(path=None):
    """بيقرا سياسة النشر. أي نقص أو خطأ في الملف = النشر التلقائي مقفول."""
    data = load(path or POLICY_PATH, {})
    p = json.loads(json.dumps(POLICY_DEFAULT))
    if not isinstance(data, dict):
        return p
    ap = data.get('autoPublish')
    if isinstance(ap, dict):
        p['autoPublish']['enabled'] = ap.get('enabled') is True
        dest = ap.get('destinations')
        if isinstance(dest, list):
            # ممنوع تخرج عن الموقع والتطبيق، والاجتماعية مالهاش طريق من هنا
            p['autoPublish']['destinations'] = [d for d in dest if d in SITE_DESTINATIONS]
        for k in ('reason', 'approvedBy', 'approvedAt'):
            if isinstance(ap.get(k), str):
                p['autoPublish'][k] = ap[k]
    ts = data.get('trustedSources')
    if isinstance(ts, dict):
        for k in ('ids', 'names'):
            if isinstance(ts.get(k), list):
                p['trustedSources'][k] = [str(x) for x in ts[k] if str(x).strip()]
    return p


def auto_publish_decision(source, policy, hold_reason=''):
    """(مسموح؟، السبب) للنشر التلقائي لعنصر واحد من مصدر واحد."""
    if source.get('mode') != 'auto':
        return False, 'المصدر مش في وضع auto'
    if not policy['autoPublish']['enabled']:
        return False, 'النشر التلقائي مقفول في ' + POLICY_PATH
    if not policy['autoPublish']['destinations']:
        return False, 'مفيش وجهات مفعّلة للنشر التلقائي'
    if source.get('allowAutoPublish') is not True:
        return False, 'المصدر مش موثوق (allowAutoPublish مش مفعّل)'
    if hold_reason:
        return False, 'حجز تحريري: ' + hold_reason
    ids = policy['trustedSources']['ids']
    names = policy['trustedSources']['names']
    if ids or names:
        sid = str(source.get('id') or '')
        sname = str(source.get('name') or '')
        if sid not in ids and sname not in names:
            return False, 'المصدر مش في قائمة المصادر الموثوقة'
    return True, 'مصدر موثوق + النشر التلقائي مفعّل للموقع والتطبيق'


# ===== سجل التدقيق =====
def _d1_config():
    acc = os.environ.get('MIRSAD_D1_ACCOUNT_ID')
    db = os.environ.get('MIRSAD_D1_DATABASE_ID')
    tok = os.environ.get('MIRSAD_D1_TOKEN')
    return (acc, db, tok) if (acc and db and tok) else None


def _d1_insert(row):
    """بيكتب السطر في D1. بيرجّع True لو نجح."""
    cfg = _d1_config()
    if not cfg:
        return False
    acc, db, tok = cfg
    base = os.environ.get('MIRSAD_D1_BASE_URL', 'https://api.cloudflare.com/client/v4').rstrip('/')
    url = '%s/accounts/%s/d1/database/%s/execute' % (base, acc, db)
    sql = ('INSERT INTO publish_audit (at, at_iso, action, item_id, title, source, actor_ref, '
           'actor_name, actor_role, reason, destinations, news_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)')
    params = [row['at'], row['atIso'], row['action'], row['itemId'], row['title'], row['source'],
              row['actor']['ref'], row['actor']['name'], row['actor']['role'], row['reason'],
              json.dumps(row['destinations'], ensure_ascii=False), row.get('newsId', '')]
    body = json.dumps({'sql': sql, 'params': params}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(url, data=body, method='POST', headers={
        'Authorization': 'Bearer ' + tok, 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return 200 <= r.status < 300
    except Exception as e:
        print('تحذير: تعذّر تسجيل التدقيق في D1 (%s) — السطر محفوظ في %s' % (e, AUDIT_PATH))
        return False


def append_audit(action, item, actor, reason='', news_id='', destinations=None, path=None, extra=None):
    """سطر تدقيق واحد: مين/إمتى/إيه + العنصر + الوجهات. من غير إيميلات."""
    at = now_ms()
    actor = actor or {}
    row = {
        'at': at,
        'atIso': iso(at),
        'action': str(action),
        'itemId': str(item.get('id', '')),
        'title': str(item.get('t') or item.get('title') or '')[:300],
        'source': str(item.get('src') or item.get('source') or '')[:200],
        'actor': {
            'ref': actor_ref(actor.get('email')),
            'name': str(actor.get('name') or ''),
            'role': str(actor.get('role') or ''),
            'verified': bool(actor.get('identityVerified')),
        },
        'reason': str(reason or '')[:500],
        'destinations': list(destinations if destinations is not None else SITE_DESTINATIONS),
    }
    if news_id:
        row['newsId'] = str(news_id)
    if item.get('holdReason'):
        row['holdReason'] = str(item['holdReason'])[:300]
    if extra:
        row.update(extra)
    path = path or AUDIT_PATH
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    _append_line_atomic(path, json.dumps(row, ensure_ascii=False))
    _d1_insert(row)
    return row


def _append_line_atomic(path, line):
    """يلصق سطر تدقيق واحد بلصق ذري وقفل حصري.

    قبل كده كان بيقرا الملف كله ويعيد كتابته، فاستدعاءين متزامنين ممكن يضيعوا
    سطر، وانقطاع الكتابة ممكن يسيب الملف مبتور. اللصق في وضع 'a' ذري على مستوى
    النظام، والقفل بيمنع التداخل بين العمليات. التقليم بيحصل بعد كده بإعادة كتابة
    ذرية (ملف مؤقت + os.replace) لما الملف يعدّي السقف.
    """
    try:
        import fcntl
    except ImportError:      # ويندوز: مفيش fcntl، بنكمل باللصق الذري بس
        fcntl = None
    with open(path, 'a+', encoding='utf-8') as f:
        if fcntl:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            end = f.seek(0, os.SEEK_END)
            if end > 0:
                f.seek(end - 1)
                if f.read(1) != '\n':      # ملف مقطوع أو من غير سطر أخير
                    f.write('\n')
            f.write(line + '\n')
            f.flush()
            os.fsync(f.fileno())
            if f.tell() > AUDIT_MAX_BYTES:
                _rotate_locked(f, path)
        finally:
            if fcntl:
                fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def _rotate_locked(f, path):
    """يقلّم السجل لآخر AUDIT_MAX_LINES سطر — بإعادة كتابة ذرية تحت نفس القفل."""
    f.seek(0)
    lines = [ln for ln in f.read().splitlines() if ln.strip()]
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as t:
        t.write('\n'.join(lines[-AUDIT_MAX_LINES:]) + '\n')
        t.flush()
        os.fsync(t.fileno())
    os.replace(tmp, path)


# ===== قرارات الاعتماد =====
APPROVERS_PATH = os.environ.get('MIRSAD_APPROVERS_PATH', 'data/approvers.json')


def load_approvers(path=None):
    """قائمة الموافقين المعتمدين: مرجع مجزّأ + اسم + دور. مفيش أي بريد فيها.

    بترجع None لو الملف مش موجود (يعني التحقق المتشدد مش مفعّل)، أو قائمة.
    """
    p = path or APPROVERS_PATH
    if not os.path.exists(p):
        return None
    doc = load(p, {})
    rows = doc.get('approvers') if isinstance(doc, dict) else doc
    return rows if isinstance(rows, list) else []


def validate_approver(actor, approvers=None):
    """يتحقق من شكل القرار، ولو فيه قائمة موافقين بيتحقق من الهوية والدور منها."""
    a = {k: str((actor or {}).get(k) or '').strip() for k in ('email', 'name', 'role')}
    if not a['email'] or '@' not in a['email']:
        raise GateError('الموافقة محتاجة إيميل المحرر اللي وافق')
    if not a['name']:
        raise GateError('الموافقة محتاجة اسم المحرر اللي وافق')
    if a['role'] not in APPROVER_ROLES:
        raise GateError('الدور "' + (a['role'] or 'فاضي') + '" مش من صلاحيات الاعتماد ('
                        + ' / '.join(APPROVER_ROLES.values()) + ')')
    rows = load_approvers() if approvers is None else approvers
    if rows is None:
        # مفيش قائمة موافقين: القرار بيمشي زي الأول، بس التدقيق بيسجّل إن الهوية
        # ما اتحققتش من قائمة معتمدة.
        a['identityVerified'] = False
        return a
    ref = actor_ref(a['email'])
    match = next((r for r in rows if str((r or {}).get('ref') or '') == ref), None)
    if match is None:
        raise GateError('الإيميل ده مش في قائمة الموافقين المعتمدين (data/approvers.json)')
    want_role = str(match.get('role') or '').strip()
    if want_role and want_role != a['role']:
        raise GateError('دور الإيميل ده في القائمة "' + want_role + '" مش "' + a['role'] + '"')
    if not a['name'] and match.get('name'):
        a['name'] = str(match['name']).strip()
    a['identityVerified'] = True
    return a


def check_reason(reason):
    reason = str(reason or '').strip()
    if len(reason) < 5:
        raise GateError('القرار محتاج سبب مكتوب (5 حروف على الأقل)')
    return reason


def pending_items(news_list):
    return sorted([n for n in news_list if n.get('st') in PENDING_STATES],
                  key=lambda n: n.get('at', 0), reverse=True)


def _find(news_list, item_id):
    item = next((n for n in news_list if str(n.get('id')) == str(item_id)), None)
    if item is None:
        raise GateError('مفيش عنصر بالمعرّف ده: ' + str(item_id))
    if item.get('st') not in PENDING_STATES:
        raise GateError('العنصر "' + str(item_id) + '" حالته ' + str(item.get('st'))
                        + ' — مش في انتظار المراجعة')
    return item


def promote(news_list, item_id, actor, reason, at=None, path=None):
    """اعتماد ونشر عنصر واحد على الموقع والتطبيق (مش على صفحات فيسبوك)."""
    actor = validate_approver(actor)
    reason = check_reason(reason)
    item = _find(news_list, item_id)
    at = at or now_ms()
    item['sourceAt'] = item.get('sourceAt') or item.get('at')
    item['st'] = 'published'
    item['at'] = at
    item['by'] = actor['name']
    # byRef = مرجع مجزّأ (أول ١٢ من sha256) بدل البريد: الملف ده عام، والبريد
    # بيتسجل في سجل التدقيق بس. صاحب القرار يقدر يطابق المرجع مع التدقيق.
    item['byRef'] = actor_ref(actor['email'])
    item['rn'] = ''
    item['approval'] = {'by': actor['name'], 'byRef': actor_ref(actor['email']), 'role': actor['role'],
                        'at': at, 'reason': reason, 'via': 'approve_publish'}
    row = append_audit('approved', item, actor, reason=reason, news_id=item['id'],
                       destinations=SITE_DESTINATIONS, path=path)
    return item, row


def reject(news_list, item_id, actor, reason, at=None, path=None):
    """رفض عنصر: مبيتنشرش، والسبب بيتسجل عليه وفي التدقيق."""
    actor = validate_approver(actor)
    reason = check_reason(reason)
    item = _find(news_list, item_id)
    at = at or now_ms()
    item['st'] = 'rejected'
    item['rn'] = reason
    item['by'] = actor['name']
    item['byRef'] = actor_ref(actor['email'])
    item['approval'] = {'by': actor['name'], 'byRef': actor_ref(actor['email']), 'role': actor['role'],
                        'at': at, 'reason': reason, 'decision': 'rejected', 'via': 'approve_publish'}
    row = append_audit('rejected', item, actor, reason=reason, news_id=item['id'],
                       destinations=SITE_DESTINATIONS, path=path)
    return item, row
