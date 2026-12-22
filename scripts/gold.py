#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gold.py — مصدر أسعار الذهب المحلي لمنصة مِرصد.

بيسحب نفس الأرقام من مصدرين مستقلين:
  1) جولد بيليون: https://goldbullioneg.com/wp-json/gbs/prices  (JSON رسمي للصفحة)
  2) الذهب اليوم: https://dahabalyoum.com/prices/gold/eg/  (صفحة مصر، تحديث كل ساعة)

القاعدة: الرقم بيتكتب في data/gold.json بس لما المصدرين يتفقوا، أو يختلفوا بفرق
صغير (لحد LAG_TOLERANCE = ٢ جنيه) بيتحسب تأخير تحديث وبيتسجل في source_lag. الفرق
الأكبر من كده خلاف حقيقي: بنكتب رقم جولد بيليون مع confirmed=false وبنكتب الفرق
والرقم التاني في mismatches — ممنوع متوسط صامت، وممنوع رقم من مصدر واحد يتقدم على
إنه مؤكد من اتنين.

الاستخدام:
  python3 scripts/gold.py --print
  python3 scripts/gold.py --out data/gold.json
  python3 scripts/gold.py --out data/gold.json --only-if-changed
"""

import argparse
import datetime as dt
import html
import json
import os
import re
import sys
import urllib.request

TZ = dt.timezone(dt.timedelta(hours=2))
BULLION_URL = 'https://goldbullioneg.com/wp-json/gbs/prices'
DAHAB_URL = 'https://dahabalyoum.com/prices/gold/eg/'
# الـAPI بيرجّع JSON نضيف بدل قراءة جدول الصفحة. بيفضل قراءة الصفحة كاحتياطي.
DAHAB_API = 'https://dahabalyoum.com/wp-json/pm/v1/prices/current?country=EG'
UA = 'Mozilla/5.0 (compatible; MirsadBot/1.0; +https://elsayedabosama1-cmyk.github.io/mirsad-news/)'

# سقف فرق المصدرين اللي بنعتبره تأخير تحديث مش خلاف: نفس السقف اللي
# scripts/publish_gold_note.py بيستخدمه في نشر الكروت (٢ جنيه). الفرق الأكبر
# من كده بيفضل خلاف حقيقي: الرقم يبقى confirmed=false والملف مايتكتبش مع
# --require-confirmed.
LAG_TOLERANCE = 2

# مفاتيح العيارات في المخرجات، ووصف المصدر لكل واحد
KARATS = ['24', '22', '21', '18', '14']


def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Accept': 'application/json, text/html;q=0.9, */*;q=0.8',
        'Accept-Language': 'ar,en;q=0.8',
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return raw.decode('utf-8', 'replace')


def to_int(v):
    if v is None:
        return None
    if isinstance(v, str):
        v = v.translate(str.maketrans('٠١٢٣٤٥٦٧٨٩٫٬', '0123456789..'))
        v = re.sub(r'[^0-9.\-]', '', v)
        if not v or v in ('.', '-'):
            return None
    try:
        return int(round(float(v)))
    except (TypeError, ValueError):
        return None


def bullion():
    """أسعار جولد بيليون من الـJSON بتاع الصفحة نفسها."""
    data = json.loads(fetch(BULLION_URL))
    out = {'karats': {}, 'pound': None, 'usd': None, 'ounce': None}
    for row in data:
        if not isinstance(row, dict):
            continue
        desc = (row.get('description') or '').strip()
        ask, bid = to_int(row.get('askValue')), to_int(row.get('bidValue'))
        if not desc or ask is None:
            continue
        m = re.search(r'(\d{2})', desc)
        # جولد بيليون بقى بيسمي الجنيه «جنيه ذهب» من غير رقم، فوصف من غير رقمين
        # لازم يتعرف إنه الجنيه مش صف مجهول.
        if 'جنيه' in desc and ('ذهب' in desc or (m and m.group(1) in KARATS)):
            out['pound'] = {'sell': ask, 'buy': bid}
        elif m and m.group(1) in KARATS:
            out['karats'][m.group(1)] = {'sell': ask, 'buy': bid}
        elif 'دولار' in desc:
            out['usd'] = {'sell': row.get('askValue'), 'buy': row.get('bidValue')}
        elif 'أونصة' in desc or 'اونصة' in desc:
            out['ounce'] = {'sell': row.get('askValue'), 'buy': row.get('bidValue')}
    return out


def _flat(page):
    t = re.sub(r'<script.*?</script>', ' ', page, flags=re.S)
    t = re.sub(r'<style.*?</style>', ' ', t, flags=re.S)
    t = re.sub(r'<[^>]+>', '|', t)
    t = html.unescape(t)
    t = re.sub(r'[ \t\r\n]+', ' ', t)
    t = re.sub(r'\s*\|\s*', '|', t)
    return re.sub(r'\|+', '|', t)


def dahabalyoum():
    """أسعار الذهب اليوم من جدول صفحة مصر: العمود الأول شراء والتاني بيع."""
    page = fetch(DAHAB_URL)
    flat = _flat(page)
    # جدول الأعيرة بس: بنقطع عند قسم السبائك عشان ما نقراش صفوف تانية بنفس الاسم
    cut = flat.find('سبائك الذهب')
    table = flat[:cut] if cut > 0 else flat
    out = {'karats': {}, 'pound': None, 'updated': None}
    m = re.search(r'آخر تحديث:?\s*\|?\s*(20\d\d-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?)', flat)
    if m:
        out['updated'] = m.group(1).replace(' ', 'T')
    for k in KARATS:
        mm = re.search(r'سعر الذهب عيار\s*' + k + r'\s*اليوم[^|]*\|([^|]*)\|([^|]*)', table)
        if not mm:
            continue
        nums = [to_int(x) for x in re.findall(r'[\d,\.]+', mm.group(1) + ' ' + mm.group(2))]
        nums = [n for n in nums if n]
        if len(nums) >= 2:
            out['karats'][k] = {'buy': nums[0], 'sell': nums[1]}
    mp = re.search(r'سعر الجنيه الذهب اليوم في مصر\|([^|]*)\|([^|]*)', table)
    if mp:
        nums = [to_int(x) for x in re.findall(r'[\d,\.]+', mp.group(1) + ' ' + mp.group(2))]
        nums = [n for n in nums if n]
        if len(nums) >= 2:
            out['pound'] = {'buy': nums[0], 'sell': nums[1]}
    return out


def dahabalyoum_api():
    """أسعار الذهب اليوم من الـAPI: rows فيها 24 و21 و18 بـbuy/sell.

    أي صف is_fallback=true بيتشال: الرقم مش متأكد، فما نبناش عليه تأكيد.
    بيرجع None لو الشكل مش متوقع، عشان المسار الاحتياطي (الصفحة) يشتغل.
    """
    try:
        data = json.loads(fetch(DAHAB_API))
    except Exception:  # noqa: BLE001
        return None
    gold = ((data or {}).get('data') or {}).get('gold') or {}
    rows = gold.get('rows')
    if not isinstance(rows, list) or not rows:
        return None
    out = {'karats': {}, 'pound': None, 'updated': None, 'fallback_rows': [], 'source': 'api'}
    for row in rows:
        if not isinstance(row, dict):
            continue
        key = str(row.get('key') or '').strip()
        if key in KARATS:
            if row.get('is_fallback'):
                out['fallback_rows'].append(key)
                continue
            sell, buy = to_int(row.get('sell')), to_int(row.get('buy'))
            if sell is None:
                continue
            out['karats'][key] = {'sell': sell, 'buy': buy}
            upd = str(row.get('updated_at') or '').strip()
            if upd and not out['updated']:
                out['updated'] = upd.replace(' ', 'T')
    if not out['karats']:
        return None
    return out


def build():
    now = dt.datetime.now(TZ)
    read_at = now.replace(microsecond=0).isoformat()
    errors, gb, dh = [], None, None
    try:
        gb = bullion()
    except Exception as e:  # noqa: BLE001
        errors.append('bullion: %s: %s' % (type(e).__name__, e))
    dh = None
    dh_via = None
    try:
        dh = dahabalyoum_api()
        if dh is not None:
            dh_via = 'api'
    except Exception as e:  # noqa: BLE001
        errors.append('dahabalyoum api: %s: %s' % (type(e).__name__, e))
    if dh is None:
        # الـAPI وقع أو رجع شكل مختلف: بنرجع لقراءة الصفحة ونقول إننا رجعنا
        try:
            dh = dahabalyoum()
            dh_via = 'page'
            notes.append('الذهب اليوم: قراءة الصفحة (الـAPI مش متاح أو شكله اتغير)')
        except Exception as e:  # noqa: BLE001
            errors.append('dahabalyoum: %s: %s' % (type(e).__name__, e))
    if dh and dh.get('fallback_rows'):
        notes.append('الذهب اليوم: صفوف is_fallback اتشالت (%s) — الرقم مش متأكد'
                     % ', '.join(dh['fallback_rows']))

    karats, mismatches, notes, single_source, source_lag = {}, [], [], [], []
    for k in KARATS:
        a = (gb or {}).get('karats', {}).get(k)
        b = (dh or {}).get('karats', {}).get(k)
        # حرس على القراءة: فرق أكبر من ١٥٪ معناه خطأ في التحليل مش خلاف سوقي
        if a and b and b.get('sell') and abs(a['sell'] - b['sell']) / a['sell'] > 0.15:
            notes.append('dahabalyoum: قراءة عيار %s مش منطقية (%s) — اتجاهلت' % (k, b['sell']))
            b = None
        if a is None and b is None:
            karats[k] = None
            continue
        if a is not None and b is not None:
            gap = abs(a['sell'] - b['sell'])
            if gap == 0 and a.get('buy') == b.get('buy'):
                karats[k] = {'sell': a['sell'], 'buy': a['buy'], 'confirmed': True}
            elif gap <= LAG_TOLERANCE:
                # فرق صغير = تأخير تحديث بين المصدرين مش خلاف. بناخد رقم
                # جولد بيليون وبنكتب الفرق في source_lag للمراجعة.
                karats[k] = {'sell': a['sell'], 'buy': a['buy'], 'confirmed': True}
                source_lag.append({
                    'field': 'karat ' + k,
                    'bullion': a,
                    'dahabalyoum': b,
                    'gap_egp': a['sell'] - b['sell'],
                    'gap_pct': round((a['sell'] - b['sell']) / b['sell'] * 100, 3) if b.get('sell') else None,
                })
            else:
                karats[k] = {'sell': a['sell'], 'buy': a['buy'], 'confirmed': False}
                mismatches.append({
                    'field': 'karat ' + k,
                    'bullion': a,
                    'dahabalyoum': b,
                    'gap_egp': a['sell'] - b['sell'],
                    'gap_pct': round((a['sell'] - b['sell']) / b['sell'] * 100, 3) if b.get('sell') else None,
                })
        else:
            only = a or b
            karats[k] = {'sell': only.get('sell'), 'buy': only.get('buy'), 'confirmed': False}
            who = 'bullion' if a else 'dahabalyoum'
            if who == 'bullion':
                notes.append('عيار %s: الذهب اليوم مش بينشره، فالرقم من جولد بيليون لوحده' % k)
            single_source.append({'field': 'karat ' + k, 'source': who, 'value': only})

    pa, pb = (gb or {}).get('pound'), (dh or {}).get('pound')
    if pa and pb and abs(pa['sell'] - pb['sell']) <= LAG_TOLERANCE:
        pound = {'sell': pa['sell'], 'buy': pa.get('buy'), 'confirmed': True}
        if pa['sell'] != pb['sell']:
            source_lag.append({'field': 'pound', 'bullion': pa, 'dahabalyoum': pb,
                               'gap_egp': pa['sell'] - pb['sell']})
    elif pa:
        pound = {'sell': pa['sell'], 'buy': pa.get('buy'), 'confirmed': False}
        if pb and abs(pb['sell'] - pa['sell']) > LAG_TOLERANCE:
            mismatches.append({'field': 'pound', 'bullion': pa, 'dahabalyoum': pb,
                               'gap_egp': pa['sell'] - pb['sell']})
    elif pb:
        pound = {'sell': pb['sell'], 'buy': pb.get('buy'), 'confirmed': False}
    if pound and not (pa and pb):
        single_source.append({'field': 'pound', 'source': 'bullion' if pa else 'dahabalyoum',
                              'value': {'sell': pound.get('sell'), 'buy': pound.get('buy')}})
    else:
        pound = None

    doc = {
        'updated': int(now.timestamp() * 1000),
        # updatedAt = آخر مرة الأرقام نفسها اتغيرت. checkedAt = آخر مرة المصدرين
        # اتقروا بنجاح، حتى لو الأرقام زي ما هي. الريل بيقرا checkedAt عشان يعرف
        # إن فيه فحص حصل النهارده، والموقع بيفضل يقرا updatedAt زي ما هي.
        'updatedAt': read_at,
        'checkedAt': read_at,
        'currency': 'EGP',
        'gold24': (karats.get('24') or {}).get('sell'),
        'gold22': (karats.get('22') or {}).get('sell'),
        'gold21': (karats.get('21') or {}).get('sell'),
        'gold18': (karats.get('18') or {}).get('sell'),
        'gold14': (karats.get('14') or {}).get('sell'),
        'goldPound': (pound or {}).get('sell'),
        'ounceUsd': (gb or {}).get('ounce', {}).get('sell') if gb else None,
        'usdGoldDollar': (gb or {}).get('usd', {}).get('sell') if gb else None,
        'confirmed': not mismatches and not errors and bool(gb) and bool(dh),
        'single_source': single_source,
        'source_lag': source_lag,
        'sources': {
            'bullion': {'url': BULLION_URL, 'readAt': read_at, 'ok': bool(gb)},
            'dahabalyoum': {'url': DAHAB_API if dh_via == 'api' else DAHAB_URL, 'via': dh_via,
                            'updated': (dh or {}).get('updated'), 'ok': bool(dh)},
        },
        'details': {k: karats.get(k) for k in KARATS},
        'pound': pound,
        'mismatches': mismatches,
        'notes': notes,
        'errors': errors,
        'rule': 'الرقم مؤكد لما المصدرين يتفقوا، أو يختلفوا بفرق لحد LAG_TOLERANCE جنيه (تأخير تحديث) وبيتسجل في source_lag. الفرق الأكبر خلاف حقيقي: المكتوب رقم جولد بيليون ومعه confirmed=false والفرق في mismatches.',
    }
    return doc


def is_new_day(stamp):
    """True لو الختم مش من النهارده (القاهرة)، أو مش موجود/مش مفهوم."""
    try:
        t = dt.datetime.fromisoformat(str(stamp or '').replace('Z', '+00:00'))
    except ValueError:
        return True
    if t.tzinfo is None:
        t = t.replace(tzinfo=TZ)
    return t.astimezone(TZ).date() != dt.datetime.now(TZ).date()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--print', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--only-if-changed', action='store_true')
    ap.add_argument('--require-confirmed', action='store_true',
                    help='مايكتبش الملف خالص لو المصدرين اختلفوا أو واحد منهم فشل')
    args = ap.parse_args()

    doc = build()
    # قاعدة صارمة: الملف مايتكتبش من قراءة ناقصة أو مصدر واحد. لو المصدرين
    # اختلفوا أو واحد منهم فشل، بنفشل بصوت عالي ونسيب آخر ملف سليم زي ما هو.
    if args.require_confirmed and not doc['confirmed']:
        print('مرفوض: الأسعار مش مؤكدة من المصدرين — الملف القديم اتساب زي ما هو', file=sys.stderr)
        print(json.dumps({'mismatches': doc['mismatches'], 'errors': doc['errors'],
                          'single_source': doc['single_source']}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    if args.print or not args.out:
        print(json.dumps(doc, ensure_ascii=False, indent=2))
    if args.out:
        payload = json.dumps(doc, ensure_ascii=False, indent=2) + '\n'
        if args.only_if_changed and os.path.exists(args.out):
            with open(args.out, encoding='utf-8') as fh:
                old = fh.read()
            try:
                old_doc = json.loads(old)
            except ValueError:
                old_doc = {}
            same = all(old_doc.get(k) == doc.get(k) for k in
                       ('gold24', 'gold22', 'gold21', 'gold18', 'gold14', 'goldPound', 'confirmed'))
            if same:
                # الأرقام زي ما هي. updatedAt بتفضل على آخر مرة الأرقام اتغيرت،
                # وبنكتب الملف مرة واحدة بس في اليوم عشان checkedAt يبقى من
                # النهارده — مش كوميت كل نص ساعة.
                if not is_new_day(old_doc.get('checkedAt')):
                    print('مفيش تغيير في الأرقام — مفيش كتابة')
                    return 0
                if isinstance(old_doc.get('updated'), int):
                    doc['updated'] = old_doc['updated']
                if old_doc.get('updatedAt'):
                    doc['updatedAt'] = old_doc['updatedAt']
                payload = json.dumps(doc, ensure_ascii=False, indent=2) + '\n'
                print('نفس الأرقام، فحص جديد النهارده: بيتكتب checkedAt بس (updatedAt زي ما هي)')
        # كتابة ذرية: الملف القديم مايتلمسش لو حصل عطل في نص الكتابة
        tmp = args.out + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, args.out)
        print('اتكتب: ' + args.out)
    if doc['mismatches'] or doc['errors']:
        print('تحذير: الأسعار مش مؤكدة من المصدرين', file=sys.stderr)
        print(json.dumps({'mismatches': doc['mismatches'], 'errors': doc['errors']},
                         ensure_ascii=False, indent=2), file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
