#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gold.py — مصدر أسعار الذهب المحلي لمنصة مِرصد.

بيسحب نفس الأرقام من مصدرين مستقلين:
  1) جولد بيليون: https://goldbullioneg.com/wp-json/gbs/prices  (JSON رسمي للصفحة)
  2) الذهب اليوم: https://dahabalyoum.com/prices/gold/eg/  (صفحة مصر، تحديث كل ساعة)

القاعدة: الرقم المكتوب هو نفس آخر صف محفوظ في نقطة القراءات (READINGS_API) — نفس
الصف اللي صفحة السوق بتقرا منه، فالرقم واحد على الصفحتين بالبناء مش بالتصادف. لو الصف
أقدم من READINGS_MAX_AGE_MIN دقيقة، ساعتها بس بنقرا جولد بيليون قراءة جديدة.
الكتابة بتحصل دايمًا — اختلاف المصدرين مش سبب لوقف الكتابة. الفرق مع الذهب اليوم بيتحسب ويتخزن في gaps، وقرار التأكيد على
النسبة: فرق لحد CONFIRM_TOLERANCE_PCT (٠.٥٪) = فرق محلات طبيعي فـ confirmed=true،
والفرق الأكبر = confirmed=false مع سبب واضح في unconfirmed_reason والفرق في
mismatches. ممنوع متوسط صامت، وممنوع رقم من مصدر واحد يتقدم على إنه مؤكد من اتنين.
الكتابة بتتوقف بس لو المصدر الأساسي نفسه فشل — عشان مايتكتبش ملف بأرقام ناقصة.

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

# سقف فرق المصدرين اللي بنعتبره فرق محلات طبيعي مش خلاف: نسبة مئوية من سعر
# جولد بيليون. لحد السقف ده الرقم confirmed=true؛ فوقه confirmed=false والسبب
# بيتكتب في unconfirmed_reason والفرق في mismatches — والملف بيتكتب في الحالتين.
CONFIRM_TOLERANCE_PCT = 0.5
# مقارنة عادلة: لو قراءة المصدر التاني أقدم من كده، بنعيد قراءتها الأول. الفرق في
# التوقيت مش خلاف سعر، فمابيتحسبش عدم تأكيد — بيتسجل إن المصدر واقف وبيتبلّغ عنه.
SECONDARY_MAX_LAG_MIN = 10

# نقطة القراءات: نفس المصدر اللي market.html بيقرا منه. بناخد آخر صف محفوظ
# منها بدل قراءة مستقلة، عشان رقم الذهب على الرئيسية والسوق يبقى واحد.
READINGS_API = 'https://mirsad-readings.elsayedabosama1.workers.dev/v1/readings/latest'
# لو آخر صف أقدم من كده، بنقرا المصدر قراءة جديدة (الصفوف بتتحدث كل نص ساعة).
READINGS_MAX_AGE_MIN = 45
GOLD_IDS = {'24': 'GOLD24K-EGP', '22': 'GOLD22K-EGP', '21': 'GOLD21K-EGP',
            '18': 'GOLD18K-EGP', '14': 'GOLD14K-EGP'}
POUND_ID = 'GOLDPOUND-EGP'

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


def _stamp(value):
    """وقت من نص ISO (Z أو +02:00 أو من غير منطقة) — None لو مش مفهوم."""
    try:
        t = dt.datetime.fromisoformat(str(value or '').replace('Z', '+00:00'))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=TZ)


def _stamp_age(value, now):
    """عمر قراءة بالدقايق من نص وقت (None لو مش مفهوم)."""
    t = _stamp(value)
    if t is None:
        return None
    return (now - t).total_seconds() / 60.0


def readings_row():
    """آخر صف ذهب محفوظ في نقطة القراءات، بشكل يشبه مخرجات bullion().

    بيرجع (doc, وقت الرصد) أو (None, None) لو الصفوف ناقصة أو الوقت مش مفهوم.
    """
    data = json.loads(fetch(READINGS_API))
    rows = {}
    for r in (data or {}).get('latest') or []:
        if isinstance(r, dict) and r.get('instrument_id'):
            rows[str(r['instrument_id'])] = r
    karats, stamps = {}, []
    for k, iid in GOLD_IDS.items():
        r = rows.get(iid)
        if not r:
            continue
        try:
            val = int(round(float(r.get('value'))))
        except (TypeError, ValueError):
            continue
        if val <= 0:
            continue
        karats[k] = {'sell': val, 'buy': None}
        stamps.append(r.get('observed_at'))
    if len(karats) < len(GOLD_IDS):
        return None, None
    stamp = None
    for s in stamps:
        t = _stamp(s)
        if t and (stamp is None or t > stamp):
            stamp = t
    if stamp is None:
        return None, None
    out = {'karats': karats, 'pound': None, 'usd': None, 'ounce': None}
    pr = rows.get(POUND_ID)
    if pr:
        try:
            out['pound'] = {'sell': int(round(float(pr.get('value')))), 'buy': None}
        except (TypeError, ValueError):
            pass
    if out['pound'] is None and karats.get('21'):
        # نفس طريقة صفحة السوق لما الصف مش موجود: ٨ جرام × عيار ٢١
        out['pound'] = {'sell': karats['21']['sell'] * 8, 'buy': None}
    xu, us = rows.get('XAU-USD-OZ'), rows.get('USD-EGP')
    if xu:
        try:
            out['ounce'] = {'sell': float(xu.get('value')), 'buy': None}
        except (TypeError, ValueError):
            pass
    if us:
        try:
            out['usd'] = {'sell': float(us.get('value')), 'buy': None}
        except (TypeError, ValueError):
            pass
    return out, stamp


def build():
    now = dt.datetime.now(TZ)
    read_at = now.replace(microsecond=0).isoformat()
    errors, gb, dh = [], None, None
    notes = []
    price_source, observed_at, rows_age, rows_note = None, None, None, None
    try:
        rows, rows_stamp = readings_row()
        if rows:
            rows_age = (now - rows_stamp).total_seconds() / 60.0
            if rows_age <= READINGS_MAX_AGE_MIN:
                gb = rows
                price_source = 'readings'
                observed_at = rows_stamp
            else:
                rows_note = ('آخر صف في نقطة القراءات أقدم من %d دقيقة (%s) — قراءة جديدة من المصدر'
                             % (READINGS_MAX_AGE_MIN, rows_stamp.astimezone(TZ).strftime('%H:%M')))
        else:
            rows_note = 'نقطة القراءات مرجعتش صفوف الذهب كاملة — قراءة جديدة من المصدر'
    except Exception as e:  # noqa: BLE001
        rows_note = 'نقطة القراءات مش مقروءة (%s) — قراءة جديدة من المصدر' % type(e).__name__
    if rows_note:
        notes.append(rows_note)
    if gb is None:
        try:
            gb = bullion()
            price_source = 'bullion-live'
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
    # المقارنة لازم تكون بين قراءتين قريبتين في الوقت. لو الذهب اليوم قديم، بنعيد
    # قراءته مرة قبل أي حكم — وبعد كده لو لسه واقف بنقول إنه واقف بدل ما نعلن
    # إن الأسعار مش مؤكدة (تأخير مش خلاف).
    secondary_stale = None
    if dh:
        age = _stamp_age(dh.get('updated'), now)
        if age is not None and age > SECONDARY_MAX_LAG_MIN:
            try:
                again = dahabalyoum_api() if dh_via == 'api' else dahabalyoum()
                again_age = _stamp_age((again or {}).get('updated'), now)
                if again and again_age is not None and again_age < age:
                    dh = again
                    age = again_age
            except Exception:  # noqa: BLE001
                pass
        if age is not None and age > SECONDARY_MAX_LAG_MIN:
            secondary_stale = round(age, 1)
            notes.append('الذهب اليوم واقف من %d دقيقة — المقارنة متأخرة، والرقم من جولد بيليون'
                         % int(age))

    karats, mismatches, single_source, source_lag, gaps, reasons = {}, [], [], [], [], []
    stale_check = []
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
            # الفرق بيتحسب ويتخزن دايمًا، وقرار التأكيد على النسبة مش على التطابق:
            # فرق لحد CONFIRM_TOLERANCE_PCT فرق محلات طبيعي، والأكبر خلاف حقيقي.
            gap_egp = a['sell'] - b['sell']
            gap_pct = abs(gap_egp) / a['sell'] * 100 if a.get('sell') else None
            ok = gap_pct is not None and gap_pct <= CONFIRM_TOLERANCE_PCT
            karats[k] = {'sell': a['sell'], 'buy': a['buy'], 'confirmed': ok}
            row = {'field': 'karat ' + k, 'bullion': a, 'dahabalyoum': b,
                   'gap_egp': gap_egp,
                   'gap_pct': round(gap_pct, 3) if gap_pct is not None else None}
            gaps.append(row)
            if ok:
                if gap_egp or a.get('buy') != b.get('buy'):
                    source_lag.append(dict(row))
            elif secondary_stale is not None:
                # المصدر التاني واقف: مفيش خلاف حقيقي، فمابنعلنش عدم تأكيد
                stale_check.append(dict(row))
            else:
                mismatches.append(dict(row))
                reasons.append('عيار %s: فرق %.2f٪ مع الذهب اليوم (أكبر من %.1f٪)'
                               % (k, gap_pct or 0, CONFIRM_TOLERANCE_PCT))
        else:
            only = a or b
            karats[k] = {'sell': only.get('sell'), 'buy': only.get('buy'), 'confirmed': False}
            who = 'bullion' if a else 'dahabalyoum'
            if who == 'bullion':
                notes.append('عيار %s: الذهب اليوم مش بينشره، فالرقم من جولد بيليون لوحده' % k)
                reasons.append('عيار %s: الذهب اليوم مش ناشره — مفيش تأكيد من مصدر تاني' % k)
            else:
                reasons.append('عيار %s: جولد بيليون مش ناشره — الرقم من الذهب اليوم لوحده' % k)
            single_source.append({'field': 'karat ' + k, 'source': who, 'value': only})

    pa, pb = (gb or {}).get('pound'), (dh or {}).get('pound')
    if pa and pb:
        gap_egp = pa['sell'] - pb['sell']
        gap_pct = abs(gap_egp) / pa['sell'] * 100 if pa.get('sell') else None
        ok = gap_pct is not None and gap_pct <= CONFIRM_TOLERANCE_PCT
        pound = {'sell': pa['sell'], 'buy': pa.get('buy'), 'confirmed': ok}
        row = {'field': 'pound', 'bullion': pa, 'dahabalyoum': pb,
               'gap_egp': gap_egp,
               'gap_pct': round(gap_pct, 3) if gap_pct is not None else None}
        gaps.append(row)
        if ok:
            if gap_egp or pa.get('buy') != pb.get('buy'):
                source_lag.append(dict(row))
        elif secondary_stale is not None:
            stale_check.append(dict(row))
        else:
            mismatches.append(dict(row))
            reasons.append('الجنيه الذهب: فرق %.2f٪ مع الذهب اليوم (أكبر من %.1f٪)'
                           % (gap_pct or 0, CONFIRM_TOLERANCE_PCT))
    elif pa:
        pound = {'sell': pa['sell'], 'buy': pa.get('buy'), 'confirmed': False}
        single_source.append({'field': 'pound', 'source': 'bullion',
                              'value': {'sell': pa.get('sell'), 'buy': pa.get('buy')}})
        reasons.append('الجنيه الذهب: الذهب اليوم مش ناشره — مفيش تأكيد من مصدر تاني')
    elif pb:
        pound = {'sell': pb['sell'], 'buy': pb.get('buy'), 'confirmed': False}
        single_source.append({'field': 'pound', 'source': 'dahabalyoum',
                              'value': {'sell': pb.get('sell'), 'buy': pb.get('buy')}})
        reasons.append('الجنيه الذهب: جولد بيليون مش ناشره — الرقم من الذهب اليوم لوحده')
    else:
        pound = None
        reasons.append('الجنيه الذهب: مش متاح من المصدرين')
    if not gb:
        reasons.append('جولد بيليون مش مقروء')
    if not dh:
        reasons.append('الذهب اليوم مش مقروء — مفيش تأكيد من مصدر تاني')
    if errors:
        reasons.append('خطأ في القراءة: ' + '; '.join(errors))

    is_confirmed = not mismatches and not errors and bool(gb) and bool(dh)
    stamp = observed_at or now
    doc = {
        # في وضع القراءات: وقت الصف نفسه — نفس اللي صفحة السوق بتعرضه.
        'updated': int(stamp.timestamp() * 1000),
        # updatedAt = آخر مرة الأرقام نفسها اتغيرت. checkedAt = آخر مرة المصدرين
        # اتقروا بنجاح، حتى لو الأرقام زي ما هي. الريل بيقرا checkedAt عشان يعرف
        # إن فيه فحص حصل النهارده، والموقع بيفضل يقرا updatedAt زي ما هي.
        # بتوقيت القاهرة: الصفحة بتعرض الساعة من النص ده مباشرة (slice 11..16)
        'updatedAt': stamp.astimezone(TZ).replace(microsecond=0).isoformat(),
        'checkedAt': read_at,
        'price_source': price_source,
        'currency': 'EGP',
        'gold24': (karats.get('24') or {}).get('sell'),
        'gold22': (karats.get('22') or {}).get('sell'),
        'gold21': (karats.get('21') or {}).get('sell'),
        'gold18': (karats.get('18') or {}).get('sell'),
        'gold14': (karats.get('14') or {}).get('sell'),
        'goldPound': (pound or {}).get('sell'),
        'ounceUsd': (gb or {}).get('ounce', {}).get('sell') if gb else None,
        'usdGoldDollar': (gb or {}).get('usd', {}).get('sell') if gb else None,
        'confirmed': is_confirmed,
        # السبب بيتكتب بس لما الرقم مش مؤكد — عشان مايبقاش فيه نص تحذير مع رقم مؤكد.
        'unconfirmed_reason': ((' · '.join(reasons) if reasons else 'الأسعار مش مؤكدة')
                               if not is_confirmed else None),
        # 'fresh' = المقارنة بين قراءتين قريبتين في الوقت، 'stale_secondary' =
        # المصدر التاني واقف فالمقارنة متأخرة (مش خلاف سعر).
        'check': 'stale_secondary' if secondary_stale is not None else 'fresh',
        'secondary_age_minutes': secondary_stale,
        'stale_check': stale_check,
        'single_source': single_source,
        'gaps': gaps,
        'source_lag': source_lag,
        'sources': {
            'price_source': price_source,
            'readings': {'url': READINGS_API, 'ok': bool(observed_at),
                         'observed_at': observed_at.astimezone(TZ).replace(microsecond=0).isoformat() if observed_at else None,
                         'age_minutes': round(rows_age, 1) if rows_age is not None else None},
            'bullion': {'url': BULLION_URL, 'readAt': read_at, 'ok': bool(gb)},
            'dahabalyoum': {'url': DAHAB_API if dh_via == 'api' else DAHAB_URL, 'via': dh_via,
                            'updated': (dh or {}).get('updated'), 'ok': bool(dh)},
        },
        'details': {k: karats.get(k) for k in KARATS},
        'pound': pound,
        'mismatches': mismatches,
        'notes': notes,
        'errors': errors,
        'rule': 'المكتوب هو آخر صف محفوظ في نقطة القراءات (نفس اللي صفحة السوق بتقرا منه) — ولو الصف أقدم من ٤٥ دقيقة قراءة جديدة من جولد بيليون. الفرق مع الذهب اليوم متخزن في gaps. الرقم مؤكد لما الفرق لحد CONFIRM_TOLERANCE_PCT (٠.٥٪) — فرق محلات طبيعي. الفرق الأكبر — لما المصدر التاني يكون قراءته قريبة في الوقت (لحد ١٠ دقايق) — confirmed=false ومعه unconfirmed_reason والفرق في mismatches. لو المصدر التاني نفسه واقف، المقارنة بتتسجل في stale_check والرقم بيفضل مؤكد من المصدر الأساسي، والتقرير بيقول إن المصدر واقف. الكتابة بتتوقف بس لو المصدر الأساسي نفسه فشل.',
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
    # المصدر الأساسي فشل أو مافيش عيار ٢١: مايتكتبش ملف بأرقام ناقصة، وآخر ملف
    # سليم يفضل زي ما هو. اختلاف المصدرين لوحده مش سبب لوقف الكتابة.
    if doc.get('gold21') is None:
        print('مرفوض: مفيش رقم عيار ٢١ من نقطة القراءات ولا من المصدر — مفيش كتابة والملف القديم اتساب زي ما هو', file=sys.stderr)
        print(json.dumps({'errors': doc.get('errors')}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    # --require-confirmed لسه موجودة للتوافق، بس الوركفلو مابيستخدمهاش: الكتابة
    # بتحصل في كل الأحوال، والقرار بيتسجل في confirmed/unconfirmed_reason.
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
                # استثناء وضع القراءات: updatedAt وقته وقت الصف نفسه، ولازم يفضل
                # مطابق للي صفحة السوق بتعرضه — فمابنرجّعوش لقيمة قديمة.
                if doc.get('price_source') == 'readings':
                    payload = json.dumps(doc, ensure_ascii=False, indent=2) + '\n'
                    print('نفس الأرقام — تحديث وقت الصف والفحص عشان يطابق صفحة السوق')
                else:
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
