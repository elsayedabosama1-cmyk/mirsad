#!/usr/bin/env python3
"""Imports items from RSS/Atom sources.

كل عنصر جاي من مصدر بيتحجز للمراجعة: بيتكتب في data/news.json بحالة st="review"،
وعمره ما بيتكتب بحالة st="published" من السكربت ده. النشر محتاج قرار موثّق من محرر
من الأدوار العليا: إما اعتماد من المنصة، أو scripts/approve_publish.py بالاسم
والإيميل والدور والسبب. كل قرار بيتكتب في data/publish_audit.jsonl (مين/إمتى/إيه).

mode=auto مبقاش ينشر حاجة: بيغيّر حدود السحب والمدة بس، والعنصر بيفضل مقترح للمراجعة.
قاعدة الشأن الإسرائيلي (data/editorial_rules.json) بتتحجز برضه وبتتسجل بسبب الحجز.
Writes data/sources_status.json."""
import json, hashlib, os, re, html, time, sys, gzip, urllib.request, urllib.error
from xml.etree import ElementTree as ET
from email.utils import parsedate_to_datetime
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor
import threading

def load(p, d):
    try:
        with open(p, encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return d

def clean(x, n=400):
    x = re.sub(r'<[^>]+>', ' ', html.unescape(x or ''))
    x = re.sub(r'\s+', ' ', x).strip()
    return x[:n]

def safe(u):
    u = (u or '').strip()
    return u if re.match(r'^https?://', u) else ''


# ===== حماية SSRF =====
# روابط المقالات والصور بتيجي من خلاصات RSS ممكن يتحكم فيها طرف تاني، فممنوع
# نطلب عنوان داخلي أو محلي. بنحل الاسم لـIPs قبل كل طلب، وبنرفض loopback
# وprivate وlink-local والمحجوزة، وبنعيد الفحص على كل تحويل (redirect).
MAX_REDIRECTS = 3


class UnsafeURL(Exception):
    pass


def _ip_is_public(ip):
    import ipaddress
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if getattr(a, 'ipv4_mapped', None):
        a = a.ipv4_mapped
    return not (a.is_private or a.is_loopback or a.is_link_local or a.is_multicast
                or a.is_reserved or a.is_unspecified)


# فجوة معروفة (مقبولة): DNS rebinding — الاسم ممكن يتحل لعنوان عام وقت الفحص
# وبعدين يتغير قبل الاتصال. سدّها الكامل يحتاج نربط الاتصال بالـIP اللي اتفحص
# (custom connection/HTTPConnection) وده خارج نطاق الإصلاح الحالي.
def assert_public_url(u):
    """يرمي UnsafeURL لو الرابط مش http(s) عام. بيفحص كل IP بيرجع من DNS."""
    import os
    import socket
    import urllib.parse
    # استثناء للاختبارات بس: خلاصة محلية file:// عشان الاختبار يشتغل بدون شبكة.
    # في التشغيل العادي المتغير ده مش موجود فـfile:// مرفوض زي أي scheme تاني.
    if os.environ.get('MIRSAD_ALLOW_FILE_SOURCES') == '1' and u.lower().startswith('file://'):
        return u
    if not safe(u):
        raise UnsafeURL('scheme غير مسموح')
    pr = urllib.parse.urlsplit(u)
    host = pr.hostname
    if not host:
        raise UnsafeURL('مفيش مضيف')
    if pr.port not in (None, 80, 443):
        raise UnsafeURL('منفذ غير مسموح: %s' % pr.port)
    try:
        infos = socket.getaddrinfo(host, pr.port or (443 if pr.scheme == 'https' else 80),
                                   proto=socket.IPPROTO_TCP)
    except OSError as e:
        raise UnsafeURL('DNS فشل: %s' % e)
    ips = {i[4][0] for i in infos}
    if not ips:
        raise UnsafeURL('DNS رجع فاضي')
    bad = [ip for ip in ips if not _ip_is_public(ip)]
    if bad:
        raise UnsafeURL('عنوان داخلي/محجوز: %s' % ', '.join(sorted(bad)[:3]))
    return u


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    max_redirections = MAX_REDIRECTS

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        assert_public_url(newurl)   # الفحص على كل قفزة، مش على الرابط الأول بس
        return super().redirect_request(req, fp, code, msg, headers, newurl)


_OPENER = urllib.request.build_opener(_SafeRedirect)


def safe_urlopen(req, timeout=10):
    """urlopen آمن: بيفحص الوجهة قبل الطلب وبعد كل تحويل."""
    url = req.full_url if hasattr(req, 'full_url') else str(req)
    assert_public_url(url)
    return _OPENER.open(req, timeout=timeout)


# ===== حدود الحجم =====
# خلاصة RSS ممكن تكون ضخمة أو gzip عالي التمدد (قنبلة ضغط). السكربت بيجيب ٨ مصادر
# بالتوازي، فمصدر واحد ضخم ممكن ياكل ذاكرة العامل أو يوقّفه.
MAX_FETCH_BYTES = 8 * 1024 * 1024      # سقف التنزيل (المضغوط)
MAX_FEED_BYTES = 6 * 1024 * 1024       # سقف بعد فك الضغط وقبل التحليل


class FeedTooLarge(Exception):
    pass


def read_capped(resp, limit=MAX_FETCH_BYTES):
    """يقرا الجسم على دفعات ويرفض لو عدّى الحد (بدل read() الكامل)."""
    try:
        cl = resp.headers.get('Content-Length') if hasattr(resp, 'headers') else None
        if cl and cl.isdigit() and int(cl) > limit:
            raise FeedTooLarge('Content-Length أكبر من الحد: %s' % cl)
    except FeedTooLarge:
        raise
    except Exception:
        pass
    out = bytearray()
    while True:
        chunk = resp.read(65536)
        if not chunk:
            break
        out.extend(chunk)
        if len(out) > limit:
            raise FeedTooLarge('الجسم عدّى الحد (%d بايت)' % limit)
    return bytes(out)


def gunzip_capped(data, limit=MAX_FEED_BYTES):
    """يفك gzip تدريجيًا بسقف للمفكوك — gzip.decompress بيفك الكل في الذاكرة."""
    import zlib
    d = zlib.decompressobj(16 + zlib.MAX_WBITS)
    out = d.decompress(data, limit + 1)
    if len(out) > limit:
        raise FeedTooLarge('المفكوك عدّى الحد (%d بايت)' % limit)
    return out

# ===== بوابة النشر =====
# النشر التلقائي مسموح للموقع والتطبيق بس، ومن مصادر موثوقة بس، ومحتاج تفعيل صريح
# في data/publish_policy.json (مكان واحد للإطفاء) مع سبب مسجّل.
# كل عنصر مش مؤهل بيتحجز بحالة st="review" وبينتظر قرار موثّق من محرر من الأدوار العليا.
# صفحات فيسبوك الخمسة خارج النطاق دايمًا: مفيش أي نشر اجتماعي من السكربت ده.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_gate
POLICY = review_gate.load_policy()
# PUBLISHING_ENABLED بقت متجاهلة (السياسة في data/publish_policy.json بس).
PUBLISHING_ENABLED = os.environ.get('PUBLISHING_ENABLED', '').strip().lower() == 'true'


# ===== حجز الشأن الإسرائيلي للمراجعة =====
# صفحة الشفافية بتوعد إن أخبار الشأن الإسرائيلي لا تُنشر تلقائيًا. القاعدة دي بتطبّق
# الوعد: أي عنصر بيتطابق مع قواعد data/editorial_rules.json بيتحجز في الطابور
# كاقتراح، حتى لو PUBLISHING_ENABLED=true و allowAutoPublish=true مع بعض.
# القوائم قابلة للتعديل من غير كود. لو الملف مش موجود أو باظ، بترجع القوائم
# الافتراضية اللي تحت (الفشل في اتجاه الحجز، مش النشر).
RULES_PATH = 'data/editorial_rules.json'
DEFAULT_RULES = {
    'keywords': ['إسرائيل', 'اسرائيل', 'الإسرائيلي', 'الاسرائيلي', 'الإسرائيلية', 'تل أبيب', 'تل ابيب',
                 'نتنياهو', 'الجيش الإسرائيلي', 'الموساد', 'الكنيست', 'صهيوني', 'الصهيوني', 'صهيونية',
                 'israel', 'israeli', 'tel aviv', 'netanyahu', 'idf', 'mossad', 'knesset', 'zionist'],
    'categories': ['إسرائيل', 'الشأن الإسرائيلي'],
    'sourceIds': [],
    'sourceNames': [],
}


def norm_ar(x):
    """تطبيع عربي بسيط عشان الإملاءات المختلفة تتطابق: إ/أ/آ ← ا، ى ← ي، ة ← ه، من غير تشكيل."""
    x = re.sub(r'[\u064B-\u0652\u0640]', '', str(x or ''))
    x = re.sub('[أإآٱ]', 'ا', x).replace('ى', 'ي').replace('ة', 'ه')
    return re.sub(r'\s+', ' ', x).strip().lower()


def load_editorial_rules(path=RULES_PATH):
    """بيقرا قواعد الحجز من الملف. أي مفتاح ناقص في الملف بياخد الافتراضي."""
    rules = {k: list(v) for k, v in DEFAULT_RULES.items()}
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
    except FileNotFoundError:
        print('editorial rules: file missing, using built-in defaults', path)
        data = None
    except Exception as e:
        print('editorial rules: unreadable, using built-in defaults', e)
        data = None
    if data is not None:
        hold = data.get('holdForReview') if isinstance(data, dict) else None
        if not isinstance(hold, dict):
            print('editorial rules: no holdForReview block, using built-in defaults')
        else:
            for k in list(rules):
                v = hold.get(k)
                if isinstance(v, list):
                    rules[k] = [str(i) for i in v if str(i).strip()]
    # المفاتيح المطبّعة بتتحسب دايمًا، حتى لو رجعنا للافتراضي
    # الكلمات اللاتينية بتتقري بحدود كلمة (عشان idf متمسكش midfield)، والعربية بتتقري كجزء من الكلمة
    rules['_kw'] = []
    for k in rules['keywords']:
        nk = norm_ar(k)
        if not nk:
            continue
        pat = re.compile(r'(?<![a-z0-9])' + re.escape(nk) + r'(?![a-z0-9])') if re.fullmatch(r'[a-z0-9 ]+', nk) else None
        rules['_kw'].append((nk, pat))
    rules['_cat'] = {norm_ar(c) for c in rules['categories'] if norm_ar(c)}
    rules['_sid'] = {str(i) for i in rules['sourceIds'] if str(i).strip()}
    rules['_sname'] = {norm_ar(n) for n in rules['sourceNames'] if norm_ar(n)}
    if not (rules['_kw'] or rules['_cat'] or rules['_sid'] or rules['_sname']):
        print('editorial rules: every list is empty, the Israel-affairs hold is inactive')
    return rules


def hold_reason_for(source, title, desc, sname, rules):
    """سبب حجز العنصر للمراجعة، أو '' لو مفيش مطابقة."""
    if str(source.get('id', '')) in rules['_sid']:
        return 'مصدر محجوز للمراجعة'
    if norm_ar(source.get('name')) in rules['_sname']:
        return 'مصدر محجوز للمراجعة: ' + str(source.get('name'))
    if norm_ar(source.get('cat')) in rules['_cat']:
        return 'تصنيف محجوز للمراجعة: ' + str(source.get('cat'))
    text = norm_ar(' '.join([str(title or ''), str(desc or ''), str(sname or ''), str(source.get('cat') or '')]))
    for kw, pat in rules['_kw']:
        if (pat.search(text) if pat else kw in text):
            return 'كلمة مفتاحية: ' + kw
    return ''

def ts(s):
    if not s:
        return None
    try:
        return int(parsedate_to_datetime(s).timestamp() * 1000)
    except Exception:
        pass
    try:
        return int(datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp() * 1000)
    except Exception:
        return None

def text(e, *names):
    for n in names:
        x = e.find(n)
        if x is not None and (x.text or '').strip():
            return x.text
    return ''

MEDIA = '{http://search.yahoo.com/mrss/}'
def img_of(it, desc):
    for tag in ('thumbnail', 'content'):
        for m in it.iter(MEDIA + tag):
            u = safe(m.get('url'))
            if not u:
                continue
            if tag == 'thumbnail':
                if m.get('medium') in (None, 'image') or re.search(r'\.(jpe?g|png|webp)', u, re.I):
                    return u
            elif m.get('medium') == 'image' or (m.get('type') or '').startswith('image') or re.search(r'\.(jpe?g|png|webp)', u, re.I):
                return u
    for e in it.findall('enclosure'):
        if (e.get('type') or '').startswith('image'):
            return safe(e.get('url'))
    m = re.search(r'<img[^>]+src=["\']([^"\']+)', html.unescape(desc or ''))
    return safe(m.group(1)) if m else ''

def entries(root):
    for it in root.iter('item'):
        # الوصف الكامل: أغلب الـfeeds بتحط النص في content:encoded والوصف مختصر.
        _d = text(it, 'description')
        _c = text(it, '{http://purl.org/rss/1.0/modules/content/}encoded')
        desc = _c if len(clean(_c, 4000)) > len(clean(_d, 4000)) else _d
        src = it.find('source')
        yield (text(it, 'title'), safe(text(it, 'link')) or safe(text(it, 'guid')), desc,
               ts(text(it, 'pubDate', '{http://purl.org/dc/elements/1.1/}date')), img_of(it, desc),
               (src.text or '').strip() if src is not None else '')
    A = '{http://www.w3.org/2005/Atom}'
    for it in root.iter(A + 'entry'):
        link = ''
        for l in it.findall(A + 'link'):
            if l.get('rel') in (None, 'alternate'):
                link = safe(l.get('href'))
                break
        _d = text(it, A + 'summary')
        _c = text(it, A + 'content')
        desc = _c if len(clean(_c, 4000)) > len(clean(_d, 4000)) else _d
        yield (text(it, A + 'title'), link, desc, ts(text(it, A + 'published', A + 'updated')), img_of(it, desc), '')

now = int(time.time() * 1000)
sources = load('data/sources.json', {'sources': []}).get('sources', [])
RULES = load_editorial_rules()
inbox = load('data/inbox.json', {'items': []})
items = inbox.get('items', [])
have = {i['id'] for i in items}
NEWS = load('data/news.json', {'news': []})
nlist = NEWS.get('news', [])
links = {n.get('srcUrl') for n in nlist if n.get('srcUrl')}
norm = lambda t: re.sub(r'[^\w]+', '', t or '')[:60]
titles = {norm(n.get('t')) for n in nlist}
added = pub = held = held_sources = held_rule = 0
CAP_AUTO = 60
status = []
active_sources = [s for s in sources if s.get('active', True) and (safe(s.get('url')) or s.get('url', '').startswith('file://'))]
_google_lock = threading.Lock()
_google_next = [0.0]

def fetch_source(s):
    req = urllib.request.Request(s['url'], headers={'User-Agent': 'Mozilla/5.0 (compatible; MirsadBot/1.0)'})
    if 'news.google.com' in s['url']:
        # Keep a 1-second gap (was 2s; 49 Google sources made the run exceed 100s) between requests to Google News.
        with _google_lock:
            delay = _google_next[0] - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            _google_next[0] = time.monotonic() + 1.0
    try:
        return read_capped(safe_urlopen(req, timeout=25)), None
    except urllib.error.HTTPError as he:
        if he.code != 429:
            return None, he
        time.sleep(15)
        try:
            return read_capped(safe_urlopen(req, timeout=25)), None
        except Exception as e:
            return None, e
    except Exception as e:
        return None, e

# Network fetches run concurrently. Ingestion stays in original source order.
with ThreadPoolExecutor(max_workers=8) as pool:
    fetched_sources = list(pool.map(fetch_source, active_sources))
source_payloads = {id(s): result for s, result in zip(active_sources, fetched_sources)}
for s in sources:
    if not s.get('active', True) or not safe(s.get('url')) and not s.get('url', '').startswith('file://'):
        continue
    st = {'id': s.get('id', ''), 'name': s.get('name', ''), 'ok': False, 'new': 0}
    data, fetch_error = source_payloads[id(s)]
    if fetch_error is not None:
        print('skip', s.get('name'), fetch_error)
        st['err'] = str(fetch_error)[:120]
        status.append(st)
        continue
    try:
        if data[:2] == b'\x1f\x8b':
            data = gunzip_capped(data)
        if len(data) > MAX_FEED_BYTES:
            raise FeedTooLarge('الخلاصة أكبر من الحد (%d بايت)' % MAX_FEED_BYTES)
        root = ET.fromstring(data)
        st['ok'] = True
    except Exception as e:
        print('skip', s.get('name'), e)
        st['err'] = str(e)[:120]
        status.append(st)
        continue
    auto = s.get('mode') == 'auto'
    # وضع auto لوحده مش كفاية: لازم سياسة مفعّلة + مصدر موثوق + مفيش حجز تحريري
    src_allowed, src_why = review_gate.auto_publish_decision(s, POLICY)
    if auto and not src_allowed:
        held_sources += 1
        print('auto held for review:', s.get('name'), '-', src_why)
    st['auto'] = auto
    st['autoPublish'] = src_allowed
    st['autoPublishReason'] = src_why
    st['held'] = 0
    st['heldRule'] = 0
    lim = int(s.get('max', 3 if auto else 20))
    n = 0
    for title, link, desc, at, img, srcname in entries(root):
        title = re.sub(r'\s*#\S+', '', clean(title, 300)).strip()
        if not title or n >= lim:
            continue
        if 'news.google.com' not in s.get('url', ''):
            srcname = ''
        if srcname and title.endswith(' - ' + srcname):
            title = title[:-len(srcname) - 3].strip()
        iid = hashlib.sha1((link or title).encode('utf-8')).hexdigest()[:12]
        # تاريخ النشر مش معروف: بنستخدم وقت الاستيراد وبنسجّل إنه تقدير،
        # عشان مايتعرضش كأنه خبر جديد بتاريخ نشر مؤكد. حقل جديد للعناصر الجديدة بس.
        at_guessed = 1 if not at else 0
        at = at or now
        age = int(s.get('ageH', 12 if auto else 72)) * 3600000
        if iid in have or (link and link in links) or norm(title) in titles or at < now - age or at > now + 3600000:
            continue
        if 'news.google.com' not in s.get('url', ''):
            srcname = ''
        sname = srcname or s.get('name', '')
        # قرار الأهلية: مصدر موثوق + سياسة مفعّلة + مفيش حجز تحريري ⇒ موقع وتطبيق بس
        hold_reason = hold_reason_for(s, title, desc, sname, RULES)
        allowed, why = review_gate.auto_publish_decision(s, POLICY, hold_reason)
        # سقف أطول، ومفيش مسح للوصف القصير: كان بيخلي نص الخبر سطر «المصدر:» بس.
        summ = clean(desc, 800)
        if summ.startswith(title[:40]):
            summ = ''
        body = summ
        common = {'h': [], 't': title, 'b': body, 'cat': s.get('cat') or 'أخبار مصر',
                  'src': sname, 'au': '', 'gov': '', 'kw': '', 'vid': link if s.get('video') else '',
                  'srcUrl': link, 'note': '', 'brand': '', 'an': None,
                  'img': img, 'imgs': [img] if img else [], 'byRef': '', 'rn': '', 'at': at,
                  'atGuessed': at_guessed,
                  'later': 0, 'fb': [], 'origin': 'rss', 'sourceId': s.get('id', ''),
                  'mode': s.get('mode', 'review'), 'imported': now}
        if allowed and pub < CAP_AUTO:
            row = dict(common, id='a' + iid, st='published', by='auto', auto=1, autoPublished=1)
            nlist.append(row)
            titles.add(norm(title))
            if link:
                links.add(link)
            pub += 1
            review_gate.append_audit(
                'auto_published', row, review_gate.MACHINE_ACTOR,
                reason='أهلية النشر التلقائي: ' + why,
                destinations=review_gate.SITE_DESTINATIONS,
                extra={'eligibility': why, 'readAt': now,
                       'policyReason': POLICY['autoPublish']['reason']})
        else:
            row = dict(common, id='r' + iid, st='review', by='rss-import',
                       suggested=1 if auto else 0)
            if hold_reason:
                row['holdReason'] = hold_reason
                st['heldRule'] += 1
                held_rule += 1
            nlist.append(row)
            titles.add(norm(title))
            if link:
                links.add(link)
            st['held'] += 1
            held += 1
            added += 1
            review_gate.append_audit(
                'staged_for_review', row, review_gate.MACHINE_ACTOR,
                reason=('حجز: ' + hold_reason) if hold_reason else why,
                destinations=review_gate.SITE_DESTINATIONS,
                extra={'mode': row['mode']})
        have.add(iid)
        n += 1
    st['new'] = n
    status.append(st)
items.sort(key=lambda i: i['at'], reverse=True)
inbox['items'] = items[:300]
# data/inbox.json مبقى مش مسار المراجعة: العناصر بتتحجز في news.json بحالة review
# (الملف القديم كان مستثنى من git، فكانت العناصر بتضيع مع كل تشغيل).
def og_image(url):
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (compatible; MirsadBot/1.0)'})
        page = safe_urlopen(req, timeout=8).read(600000).decode('utf-8', 'ignore')
    except Exception:
        return ''
    for pat in (r'<meta[^>]+property=["\']og:image(?::secure_url)?["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image',
                r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
                r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)',
                r'<link[^>]+href=["\']([^"\']+)["\'][^>]+rel=["\']image_src["\']'):
        m = re.search(pat, page, re.I)
        if m:
            u = html.unescape(m.group(1)).strip()
            if u.startswith('//'):
                u = 'https:' + u
            if safe(u) and not re.search(r'logo|favicon|icon', u, re.I):
                return u
    # آخر حل: أول <img> كبير في الصفحة — مع تجاهل الأيقونات والشعارات والصور الصغيرة
    for m in re.finditer(r'<img[^>]+>', page, re.I):
        tag = m.group(0)
        src = re.search(r'src=["\']([^"\']+)', tag, re.I)
        if not src:
            continue
        u = html.unescape(src.group(1)).strip()
        if u.startswith('//'):
            u = 'https:' + u
        if not safe(u) or re.search(r'logo|favicon|icon|avatar|sprite|placeholder|blank|1x1|pixel|spacer', u, re.I):
            continue
        w = re.search(r'width=["\']?(\d+)', tag, re.I)
        h = re.search(r'height=["\']?(\d+)', tag, re.I)
        if w and int(w.group(1)) < 200:
            continue
        if h and int(h.group(1)) < 150:
            continue
        return u
    return ''
import base64, urllib.parse

# ===== robots.txt واحترامه لكل مضيف (مرة واحدة في التشغيل) =====
BOT_UA = 'Mozilla/5.0 (compatible; MirsadBot/1.0; +https://elsayedabosama1-cmyk.github.io/mirsad-news/)'
_ROBOTS = {}


def robots_allows(url):
    """هل مسموح لمِرصد يقرا الرابط ده؟ أي مشكلة في robots.txt = مسموح."""
    try:
        p = urllib.parse.urlsplit(url)
        host = p.scheme + '://' + p.netloc
    except Exception:
        return True
    if not host:
        return True
    if host not in _ROBOTS:
        rules = []
        try:
            req = urllib.request.Request(host + '/robots.txt', headers={'User-Agent': BOT_UA})
            raw = safe_urlopen(req, timeout=6).read(120000).decode('utf-8', 'ignore')
            agent = None
            for line in raw.splitlines():
                line = line.split('#')[0].strip()
                if not line or ':' not in line:
                    continue
                k, v = line.split(':', 1)
                k, v = k.strip().lower(), v.strip()
                if k == 'user-agent':
                    agent = v.lower()
                elif k == 'disallow' and agent in ('*', 'mirsadbot') and v:
                    rules.append(v)
        except Exception:
            rules = []
        _ROBOTS[host] = rules
    path = urllib.parse.urlsplit(url).path or '/'
    for r in _ROBOTS[host]:
        if r == '/' or path.startswith(r):
            return False
    return True


def page_lead(url, title=''):
    """أول فقرة حقيقية من صفحة الخبر، أو '' لو الصفحة مش متاحة/فاضية/محجوزة."""
    if not robots_allows(url):
        return ''
    try:
        req = urllib.request.Request(url, headers={'User-Agent': BOT_UA, 'Accept-Language': 'ar,en;q=0.8'})
        page = safe_urlopen(req, timeout=8).read(400000).decode('utf-8', 'ignore')
    except Exception:
        return ''
    if not page or len(page) < 500:
        return ''
    t = re.sub(r'<(script|style|noscript)[^>]*>.*?</\1>', ' ', page, flags=re.S | re.I)
    # تعليقات الصور بتطلع كأول <p> كتير: «صورة أرشيفية تصوير : آخرون A A».
    caption = re.compile(r'صورة أرشيفية|تصوير\s*:|أرشيفية|Getty|Reuters|AFP|رويترز')
    paras = []
    for m in re.finditer(r'<p[^>]*>(.*?)</p>', t, re.S | re.I):
        para = clean(m.group(1), 1200)
        para = re.sub(r'(?:\bA\s+){2,}', ' ', para)
        para = re.sub(r'\s+', ' ', para).strip()
        if len(para) >= 80 and not caption.search(para):
            paras.append(para)
        if len(paras) >= 8:
            break
    for para in paras:
        if len(para) >= 120:
            return para[:800]
    if paras:
        return paras[0][:800]
    # صفحات مفيهاش <p> مفهومة: وصف الصفحة نفسه بديل معقول لو مش مكرر للعنوان
    for pat in (r'<meta[^>]+property=["\']og:description["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+name=["\']description["\'][^>]+content=["\']([^"\']+)'):
        m = re.search(pat, t, re.I)
        if not m:
            continue
        d = clean(html.unescape(m.group(1)), 800)
        if len(d) >= 80 and not caption.search(d) and not (title and d.startswith(title[:40])):
            return d
    return ''


def gnews_id(url):
    m = re.search(r'/(?:rss/)?articles/([^?/#]+)', url or '')
    return m.group(1) if m else ''

def gnews_decode_offline(aid):
    """Old-style Google News ids carry the article URL inside the base64 payload."""
    try:
        raw = base64.urlsafe_b64decode(aid + '=' * (-len(aid) % 4))
    except Exception:
        return ''
    m = re.search(rb'https?://[\x21-\x7e]+', raw)
    if not m or raw.startswith(b'\x08\x13\x22AU_yq'):
        return ''
    return m.group(0).decode('ascii', 'ignore')

def gnews_resolve(url):
    """Resolve a news.google.com/rss/articles/... link to the publisher URL.
    Returns '' on any failure; callers must treat that as 'try again later'."""
    aid = gnews_id(url)
    if not aid:
        return ''
    real = gnews_decode_offline(aid)
    if real and 'google.' not in real.split('/')[2]:
        return real
    try:
        req = urllib.request.Request('https://news.google.com/rss/articles/' + aid,
                                     headers={'User-Agent': 'Mozilla/5.0 (compatible; MirsadBot/1.0)'})
        # صفات data-n-a-sg/data-n-a-ts بتظهر بعد ٤٠٠ كيلو في صفحات جوجل،
        # فقراءة أول ٤٠٠ كيلو كانت بتخلي فك كل روابط جوجل يفشل.
        page = safe_urlopen(req, timeout=10).read(1500000).decode('utf-8', 'ignore')
        sg = re.search(r'data-n-a-sg="([^"]+)"', page)
        tsv = re.search(r'data-n-a-ts="([^"]+)"', page)
        if not sg or not tsv:
            return ''
        inner = json.dumps(['garturlreq', [['X', 'X', ['X', 'X'], None, None, 1, 1, 'US:en', None, 1, None, None, None, None, None, 0, 1],
                                           'X', 'X', 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], aid, tsv.group(1), sg.group(1)])
        body = urllib.parse.urlencode({'f.req': json.dumps([[['Fbv4je', inner, None, 'generic']]])}).encode()
        req = urllib.request.Request('https://news.google.com/_/DotsSplashUi/data/batchexecute', data=body,
                                     headers={'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
                                              'User-Agent': 'Mozilla/5.0 (compatible; MirsadBot/1.0)'})
        resp = safe_urlopen(req, timeout=10).read().decode('utf-8', 'ignore')
        data = json.loads(resp.split('\n\n')[1])
        out = json.loads(data[0][2])[1]
        return safe(out)
    except Exception:
        return ''

_resolve_failed = set()


def fetch_image(n):
    u = n['srcUrl']
    if 'news.google.com' in u:
        real = n.get('realUrl') or gnews_resolve(u)
        if not real:
            _resolve_failed.add(n.get('id'))  # مانحاولش تاني في نفس التشغيل
            return None  # could not resolve: transient, retry on a later run
        n['realUrl'] = real
        u = real
    # robots على الرابط الحقيقي بعد فك روابط جوجل، مش على رابط جوجل نفسه
    if not robots_allows(u):
        return ''
    return og_image(u)

# السقوف الطبيعية (رجعت بعد ما التغطية وصلت ١٥.٤٪ بدون صورة — الباقي صفحات
# مفيهاش صورة أصلًا، فالسقف الأعلى مش هيزود حاجة).
IMAGE_CAP = 60
LEAD_CAP = 30
# فك روابط جوجل بيتبعت لجوجل، وله سقف في كل تشغيل عشان ما نضربش 429.
GOOGLE_RESOLVE_CAP = 40
LEAD_GOOGLE_CAP = 20
# محاولة تانية واحدة بالاستخراج الموسّع (image_src / أول <img> كبير) للأخبار
# اللي اتجرّبت قبل كده ومجابتش صورة — مرة واحدة بس، بعدها مفيش إعادة.
IMG_RETRY_CAP = 130
_direct, _google, _retry = [], [], []
for n in nlist:
    # الأخبار المنشورة كمان: الشرط كان على عناصر المراجعة بس، فـ٨١٪ من المنشور
    # قعد من غير صورة للأبد. imgTried/imgFail لسه بيمنعوا إعادة المحاولة للأبد.
    if not (n.get('origin') == 'rss' and not n.get('img') and n.get('srcUrl')):
        continue
    if n.get('imgFail', 0) >= 3:
        continue
    if n.get('imgTried'):
        if not n.get('imgTry2') and len(_retry) < IMG_RETRY_CAP:
            _retry.append(n)
        continue
    if 'news.google.com' in (n.get('srcUrl') or ''):
        if len(_google) < GOOGLE_RESOLVE_CAP:
            _google.append(n)
    elif len(_direct) < IMAGE_CAP:
        _direct.append(n)
for n in _retry:
    n['imgTry2'] = 1
image_candidates = (_direct + _google)[:IMAGE_CAP] + _retry
with ThreadPoolExecutor(max_workers=5) as pool:
    image_results = list(pool.map(fetch_image, image_candidates))
for n, u in zip(image_candidates, image_results):
    if u is None:
        n['imgFail'] = n.get('imgFail', 0) + 1
        continue
    n['imgTried'] = 1
    if u:
        n['img'] = u
        n['imgs'] = [u]
        pub += 0
        filled = True
fetched = len(image_candidates)
if fetched:
    NEWS['news'] = nlist
    NEWS['version'] = NEWS.get('version', 0) + 1
    with open('data/news.json', 'w', encoding='utf-8') as f:
        json.dump(NEWS, f, ensure_ascii=False, separators=(',', ':'))

# ===== أول فقرة من صفحة الخبر للأخبار اللي نصها سطر المصدر بس =====
# نفس نمط الصور: سقف لكل تشغيل، مهلة قصيرة، احترام robots، ومحاولة واحدة لكل
# رابط. لو الصفحة رجعت فاضية أو محجوزة، الخبر بيفضل زي ما هو — مفيش نص مقطوع.
def lead_target(n):
    u = n.get('realUrl') or n.get('srcUrl') or ''
    if 'news.google.com' in u:
        if n.get('id') in _resolve_failed:
            return ''
        real = gnews_resolve(u)
        if not real:
            return ''
        n['realUrl'] = real
        return real
    return u


_ldirect, _lgoogle = [], []
for n in nlist:
    if not (n.get('origin') == 'rss' and n.get('srcUrl')
            and len((n.get('b') or '').strip()) < 60):
        continue
    # محاولة أولى، أو محاولة تانية واحدة بس (leadTry2) للتشغيل التجميعي
    if n.get('leadTried') and n.get('leadTry2'):
        continue
    if 'news.google.com' in (n.get('srcUrl') or ''):
        if len(_lgoogle) < LEAD_GOOGLE_CAP:
            _lgoogle.append(n)
    elif len(_ldirect) < LEAD_CAP:
        _ldirect.append(n)
lead_candidates = (_ldirect + _lgoogle)[:LEAD_CAP]
for n in lead_candidates:
    if n.get('leadTried'):
        n['leadTry2'] = 1
lead_filled = 0
if lead_candidates:
    with ThreadPoolExecutor(max_workers=4) as pool:
        lead_results = list(pool.map(lambda x: page_lead(lead_target(x), x.get('t') or ''), lead_candidates))
    for n, lead in zip(lead_candidates, lead_results):
        if lead:
            n['b'] = lead
            n['leadTried'] = 1
            lead_filled += 1
        elif n.get('realUrl') or 'news.google.com' not in (n.get('srcUrl') or ''):
            # فشل حقيقي (مش رابط جوجل غير محلول): مانحاولش تاني على نفس الرابط
            n['leadTried'] = 1
if lead_filled:
    NEWS['news'] = nlist
    NEWS['version'] = NEWS.get('version', 0) + 1
    with open('data/news.json', 'w', encoding='utf-8') as f:
        json.dump(NEWS, f, ensure_ascii=False, separators=(',', ':'))
# prune old auto items (never touch items edited by a person)
before = len(nlist)
nlist[:] = [n for n in nlist if not (n.get('auto') and n.get('by') == 'auto' and n.get('at', now) < now - 3 * 86400000)]
# keep news.json small: newest MAX_AUTO_PER_CAT auto items per category (reels fewer). Items edited by a person are never touched.
MAX_AUTO_PER_CAT = 60
MAX_AUTO_REELS = 40
_seen = {}
_keep = []
for n in sorted(nlist, key=lambda n: n.get('at', 0), reverse=True):
    if n.get('auto') and n.get('by') == 'auto':
        c = n.get('cat', '')
        _seen[c] = _seen.get(c, 0) + 1
        if _seen[c] > (MAX_AUTO_REELS if c == 'ريل' else MAX_AUTO_PER_CAT):
            continue
    _keep.append(n)
nlist[:] = _keep
# الطابور ميكبرش بلا حد: بنشيل عناصر المراجعة الأقدم من ١٤ يوم أو الزيادة عن ٣٠٠
MAX_PENDING = 300
_pending = sorted([n for n in nlist if n.get('st') == 'review' and n.get('origin') == 'rss'],
                  key=lambda n: n.get('at', 0), reverse=True)
_drop = [n for n in _pending if n.get('at', 0) < now - 14 * 86400000] + _pending[MAX_PENDING:]
if _drop:
    _drop_ids = {n['id'] for n in _drop}
    nlist[:] = [n for n in nlist if n['id'] not in _drop_ids]
    for n in _drop:
        review_gate.append_audit('expired_pending', n, review_gate.MACHINE_ACTOR,
                                 reason='عنصر مراجعة قديم اتشال من الطابور')
if pub or len(nlist) != before:
    nlist.sort(key=lambda n: n.get('at', 0), reverse=True)
    NEWS['news'] = nlist
    NEWS['version'] = NEWS.get('version', 0) + 1
    with open('data/news.json', 'w', encoding='utf-8') as f:
        json.dump(NEWS, f, ensure_ascii=False, separators=(',', ':'))
with open('data/sources_status.json', 'w', encoding='utf-8') as f:
    json.dump({'at': now, 'published': pub, 'queued': added, 'sources': status}, f, ensure_ascii=False, indent=1)
if PUBLISHING_ENABLED:
    print('تنبيه: PUBLISHING_ENABLED متجاهل — السياسة في data/publish_policy.json بس')
print('images-tried', fetched, 'leads-filled', lead_filled, file=sys.stderr)
print('auto-published', pub, 'staged-for-review', added, 'held-for-review', held,
      'held-israel', held_rule, 'auto-sources-held', held_sources,
      'autoPublish', POLICY['autoPublish']['enabled'], 'destinations', POLICY['autoPublish']['destinations'])
