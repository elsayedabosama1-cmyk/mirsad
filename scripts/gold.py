#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gold.py — مصدر أسعار الذهب والفضة المحلي لمنصة مِرصد.

المصادر (بعد قرار المالك ٢٦ ديسمبر ٢٠٢٦ — مصدر واحد للأسعار + مصدر تأكيد):
  1) جولد بيليون: https://goldbullioneg.com/wp-json/gbs/prices  (JSON رسمي للصفحة)
     — المصدر الأساسي الوحيد للعيارات ٢٤ و٢١ و١٨ والجنيه والفضة.
  2) جراماتي: https://api.gramaty.app/v1/latest.json  — مصدر تأكيد مستقل، مش بديل.
  3) BTC (منتجات السبائك والعملات) من جدول مقارنة الشركات على جولد بيليون.

القاعدة: كل رقم مكتوب هو رقم منشور من مصدره — مفيش أي رقم محسوب. الرقم بيتأكد لما
جولد بيليون وجراماتي يتفقوا في حدود CONFIRM_TOLERANCE_PCT (٠.٥٪) على كل العيارات؛
لو خالفوا أو جراماتي مش متاح confirmed=false مع سبب في unconfirmed_reason والفرق في
mismatches. ممنوع متوسط صامت.

الاستخدام:
  python3 scripts/gold.py --print
  python3 scripts/gold.py --out data/gold.json
"""

import argparse
import datetime as dt
import html
import json
import time
import os
import re
import sys
import urllib.request

TZ = dt.timezone(dt.timedelta(hours=2))
BULLION_URL = 'https://goldbullioneg.com/wp-json/gbs/prices'
# مصدر تأكيد مستقل (مش بديل): جراماتي — أسعار سوق الصاغة المصري، مجاني بدون مفتاح.
# بيستخدم لتأكيد أرقام جولد بيليون — هو مصدر التأكيد الوحيد.
GRAMATY_URL = 'https://api.gramaty.app/v1/latest.json'
# جولد بيليون بقى بيرد ٢٠٤ بجسم فاضي على أي UA بيعرّف نفسه بوت (٢٤ ديسمبر)،
# والـUA ده متصفح عادي كامل — قرار المالك بعد ما الحجب وقف الأسعار. الطلبات
# لسه عادية: Accept و Accept-Language زي المتصفح، ومفيش أي تخطي لمصادقة.
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')

# سقف فرق المصدرين اللي بنعتبره فرق محلات طبيعي مش خلاف: نسبة مئوية من سعر
# جولد بيليون. لحد السقف ده الرقم confirmed=true؛ فوقه confirmed=false والسبب
# بيتكتب في unconfirmed_reason والفرق في mismatches — والملف بيتكتب في الحالتين.
CONFIRM_TOLERANCE_PCT = 0.5
# أقصى عمر لـcheckedAt قبل ما نكتب الملف من غير تغيير في الأرقام (يخلي طابع
# الفحص حديث من غير كوميت كل نص ساعة).
CHECKED_AT_MAX_AGE_MIN = 45


# مفاتيح العيارات في المخرجات، ووصف المصدر لكل واحد
# قرار المالك ٢٤ ديسمبر: العيارات المعروضة ٢٤ و٢١ و١٨ بس (مصر مش بتتعامل بعيار ٢٢)،
# و٢٢ و١٤ بيتقروا من المصدر ويتشالوا قبل الكتابة — مش بيتكتبوا في gold.json خالص.
KARATS = ['24', '21', '18']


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


def gramaty():
    """أسعار سوق الصاغة المصري من جراماتي — مصدر تأكيد مستقل.

    بيرجّع buy (اللي المشتري بيدفعه = نفس معنى ask عند جولد بيليون) وsell لكل عيار،
    ومعاه checked_at وprice_changed_at. ممنوع يتقدم على إنه مصدر أساسي: الأرقام
    المعروضة بتفضل من جولد بيليون، وجراماتي بيأكدها أو يخالفها.
    """
    data = json.loads(fetch(GRAMATY_URL))
    prices = data.get('prices') or {}
    out = {'karats': {}, 'pound': None,
           'checked_at': data.get('checked_at'), 'price_changed_at': data.get('price_changed_at')}
    for k in KARATS:
        row = prices.get(k) or {}
        buy, sell = to_int(row.get('buy')), to_int(row.get('sell'))
        if buy or sell:
            out['karats'][k] = {'buy': buy, 'sell': sell}
    pd = prices.get('gold_pound') or {}
    if pd.get('buy') or pd.get('sell'):
        out['pound'] = {'buy': to_int(pd.get('buy')), 'sell': to_int(pd.get('sell'))}
    return out


BULLION_HOME = 'https://goldbullioneg.com/'
BULLION_HALF = 'https://goldbullioneg.com/gold-half-pound/'
BULLION_QUARTER = 'https://goldbullioneg.com/gold-quarter-pound/'


def _num(txt):
    """أول رقم في نص عربي فيه فواصل — None لو مفيش."""
    m = re.search(r'(\d[\d,]{1,})', txt or '')
    if not m:
        return None
    try:
        return int(m.group(1).replace(',', ''))
    except ValueError:
        return None


def bullion_extra():
    """المنشور على صفحات جولد بيليون: دولار/جرام لعيار ٢١، سبيكة ١٠ جرام، نص وربع الجنيه.

    كل رقم هنا منشور على الصفحة نفسها — مفيش أي حساب عندنا.
    """
    now = dt.datetime.now(TZ).replace(microsecond=0).isoformat()
    out = {'readAt': now, 'usdPerGram21': None, 'bar10g': None, 'half': None, 'quarter': None}
    try:
        flat = _flat(fetch(BULLION_HOME))
        m = re.search(r'الدولار الأمريكي[\s|]*(\d[\d,]*(?:\.\d+)?)', flat)
        if m:
            out['usdPerGram21'] = float(m.group(1).replace(',', ''))
        m = re.search(r'سبيكة ١٠ جرام[\s|]*من[\s|]*(\d[\d,]*)', flat)
        if m:
            out['bar10g'] = _num(m.group(1))
    except Exception:  # noqa: BLE001
        pass
    for key, url in (('half', BULLION_HALF), ('quarter', BULLION_QUARTER)):
        try:
            flat = _flat(fetch(url))
            sell = re.search(r'قيمة المعدن[\s|]*\(بيع\)[\s|]*(\d[\d,]*)', flat)
            buy = re.search(r'قيمة المعدن[\s|]*\(شراء\)[\s|]*(\d[\d,]*)', flat)
            upd = re.search(r'آخر تحديث:[\s|]*(\d{4})/(\d{2})/(\d{2})[\s|]*(\d{2}:\d{2})', flat)
            # على جولد بيليون: «شراء» = اللي المشتري بيدفعه (سعر البيع للعميل)، و«بيع» = اللي المحل بيدفعه.
            if sell and buy:
                stamp = now
                if upd:
                    y, mo, d, hm = upd.groups()
                    stamp = '%s-%s-%sT%s:00+02:00' % (y, mo, d, hm)
                out[key] = {'sell': _num(buy.group(1)), 'buy': _num(sell.group(1)),
                            'readAt': stamp, 'source': url}
        except Exception:  # noqa: BLE001
            pass
    return out


SILVER_URL = 'https://goldbullioneg.com/wp-json/gbs/silverPrices?country=EG'
SILVER_LABELS = {'999_masri': 'فضة ٩٩٩ مصري — سعر منشور على جولد بيليون (جرام)',
                 '999_swissri': 'فضة ٩٩٩ سويسري — سعر منشور على جولد بيليون (جرام)',
                 '925': 'فضة عيار ٩٢٥ — سعر منشور على جولد بيليون (جرام)',
                 '800': 'فضة عيار ٨٠٠ — سعر منشور على جولد بيليون (جرام)',
                 'ounceUsd': 'أونصة الفضة بالدولار — منشورة على جولد بيليون'}


def silver_prices():
    """أسعار الفضة المنشورة على جولد بيليون من /wp-json/gbs/silverPrices.

    askValue = سعر البيع للعميل، bidValue = سعر شراء المحل — نفس اتفاق الذهب.
    ربع ونصف الكيلو مش منشورين كسعر سوق، فبيفضلوا «—».
    """
    now = dt.datetime.now(TZ).replace(microsecond=0).isoformat()
    out = {'readAt': now, 'source': SILVER_URL, 'items': {}, 'error': None}
    # نقطة الفضة بترفض (401) لو اتقرت كتير في وقت قصير — بنعيد بعد شوية.
    data = None
    last = None
    for attempt in range(3):
        try:
            data = json.loads(fetch(SILVER_URL))
            break
        except Exception as exc:  # noqa: BLE001
            last = exc
            data = None
            if attempt < 2:
                time.sleep(8 if attempt == 0 else 20)
    if data is None:
        out['error'] = 'fetch: %s' % last
        return out
    if not isinstance(data, list):
        out['error'] = 'shape: مش قايمة'
        return out
    for row in data:
        desc = (row.get('description') or '').strip()
        if '999' in desc and 'سويسر' in desc:
            key = '999_swissri'
        elif '999' in desc:
            key = '999_masri'
        elif '925' in desc:
            key = '925'
        elif '800' in desc:
            key = '800'
        elif 'ونص' in desc or 'أونص' in desc or 'اونص' in desc:
            key = 'ounceUsd'
        else:
            continue
        sell, buy = row.get('askValue'), row.get('bidValue')
        if sell is None and buy is None:
            continue
        out['items'][key] = {'sell': sell, 'buy': buy, 'readAt': now, 'source': SILVER_URL,
                             'label': SILVER_LABELS.get(key, desc), 'published_as': desc}
    return out


CMP_URL = 'https://goldbullioneg.com/%d8%a3%d8%b3%d8%b9%d8%a7%d8%b1-%d8%a7%d9%84%d8%b3%d8%a8%d8%a7%d8%a6%d9%83-%d9%88%d8%a7%d9%84%d8%b9%d9%85%d9%84%d8%a7%d8%aa/'
CMP_URL_AR = 'https://goldbullioneg.com/أسعار-السبائك-والعملات/'
BTC_SLUG = '/bullion-company/btc/'
BTC_BAR_WEIGHTS = ['1g', '2.5g', '5g', '10g', '20g', '31.1g', '50g', '100g', '250g', '500g', '1000g']
BTC_COIN_WEIGHTS = ['2g', '4g', '8g', '20g', '40g', '80g']
BTC_BAR_NAMES = {'1g': 'سبيكة ١ جم', '2.5g': 'سبيكة ٢٫٥ جم', '5g': 'سبيكة ٥ جم', '10g': 'سبيكة ١٠ جم',
                 '20g': 'سبيكة ٢٠ جم', '31.1g': 'سبيكة أونصة ٣١٫١ جم', '50g': 'سبيكة ٥٠ جم',
                 '100g': 'سبيكة ١٠٠ جم', '250g': 'ربع كيلو ٢٥٠ جم', '500g': 'نصف كيلو ٥٠٠ جم',
                 '1000g': 'كيلو ١٠٠٠ جم'}
BTC_COIN_NAMES = {'2g': 'ربع جنيه ٢ جم', '4g': 'نصف جنيه ٤ جم', '8g': 'جنيه ذهب ٨ جم',
                  '20g': 'جنيهين ونصف ٢٠ جم', '40g': 'خمسة جنيهات ٤٠ جم', '80g': 'عشرة جنيهات ٨٠ جم'}


def _fnum(txt):
    """رقم من نص فيه فواصل عشرية وآلاف — None لو مفيش."""
    m = re.search(r'(\d[\d,]*(?:\.\d+)?)', txt or '')
    if not m:
        return None
    try:
        return float(m.group(1).replace(',', ''))
    except ValueError:
        return None


def _wkey(weight):
    """٣١٫١ -> '31.1g' و ١٠ -> '10g'."""
    return ('%g' % float(weight)) + 'g'


def btc_products(gram=None):
    """منتجات سبائك وعملات BTC من جدول مقارنة الشركات على جولد بيليون.

    كل رقم هنا منشور على الصفحة: المصنعية، الإجمالي، إعادة البيع، الكاش باك/جرام، الفرق.
    مفيش أي رقم محسوب عندنا.
    """
    now = dt.datetime.now(TZ).replace(microsecond=0).isoformat()
    out = {'readAt': now, 'source': CMP_URL_AR, 'products': [], 'bars': {}, 'coins': {},
           'weights_missing': [], 'coins_missing': [], 'error': None}
    try:
        h = fetch(CMP_URL)
    except Exception as exc:  # noqa: BLE001
        out['error'] = 'fetch: %s' % exc
        return out
    # ترتيب الشرائح (عيار + وزن) من أزرار الأوزان
    order = []
    parts = re.split(r'gbs-bc__famname', h)
    for seg in parts[1:]:
        m = re.search(r'^[^>]*>([^<]*)<', seg)
        fam = (m.group(1) if m else '').strip()
        karat = 21 if '21' in fam else 24
        for lab in re.findall(r'<label[^>]*for="gbsbc-\d+"[^>]*>([^<]*)</label>', seg):
            lab = lab.strip()
            if 'أونصة' in lab:
                w = 31.1
            else:
                w = _fnum(lab)
            if w:
                order.append((karat, w, lab))
    if not order:
        out['error'] = 'chips: مفيش أوزان'
        return out
    panels = re.split(r'<div class="gbs-bc__p gbs-bc__p--\d+"', h)
    gram = gram or {}
    for idx, seg in enumerate(panels[1:]):
        if idx >= len(order):
            break
        karat, weight, lab = order[idx]
        rows = re.findall(r'<tr([^>]*)>(.*?)</tr>', seg, flags=re.S)
        for attrs, body in rows:
            if BTC_SLUG not in body:
                continue
            def attr(name):
                m = re.search(name + r'="([^"]*)"', attrs)
                return _fnum(m.group(1)) if m else None
            mk, total, resale = attr('data-mc'), attr('data-total'), attr('data-resale')
            cb, spread = attr('data-cb'), attr('data-spread')
            if total is None:
                continue
            key = _wkey(weight)
            name = (BTC_BAR_NAMES if karat == 24 else BTC_COIN_NAMES).get(key, lab)
            item = {'name': name, 'weight_g': weight, 'karat': karat,
                    'gram_price': (gram or {}).get(karat), 'currency': 'EGP',
                    'making_total': mk, 'price': total, 'price_type': 'final',
                    'resale': resale, 'cashback_per_gram': cb, 'difference_vs_market': spread,
                    'source': CMP_URL_AR, 'readAt': now,
                    'label': '%s — عيار %d — سعر منتج شركة BTC (سعر الجرام + مصنعية الشركة) مش سعر سوق عام للوزن' % (name, karat)}
            out['products'].append(item)
            if karat == 24:
                out['bars'][key] = {'price': total, 'price_type': 'final', 'karat': 24,
                                    'making_total': mk, 'cashback_per_gram': cb, 'resale': resale,
                                    'source': CMP_URL_AR, 'readAt': now, 'currency': 'EGP'}
            else:
                out['coins'][key] = {'price': total, 'price_type': 'final', 'karat': 21,
                                     'making_total': mk, 'cashback_per_gram': cb, 'resale': resale,
                                     'source': CMP_URL_AR, 'readAt': now, 'currency': 'EGP'}
            break
    for key in BTC_BAR_WEIGHTS:
        if key not in out['bars']:
            out['bars'][key] = '—'
            out['weights_missing'].append(key)
    for key in BTC_COIN_WEIGHTS:
        if key not in out['coins']:
            out['coins'][key] = '—'
            out['coins_missing'].append(key)
    if not out['products']:
        out['error'] = 'rows: مفيش صف BTC'
    return out


def _flat(page):
    t = re.sub(r'<script.*?</script>', ' ', page, flags=re.S)
    t = re.sub(r'<style.*?</style>', ' ', t, flags=re.S)
    t = re.sub(r'<[^>]+>', '|', t)
    t = html.unescape(t)
    t = re.sub(r'[ \t\r\n]+', ' ', t)
    t = re.sub(r'\s*\|\s*', '|', t)
    return re.sub(r'\|+', '|', t)


def build():
    now = dt.datetime.now(TZ)
    read_at = now.replace(microsecond=0).isoformat()
    errors, notes = [], []

    # المصدر الأساسي الوحيد للأسعار: جولد بيليون. جراماتي مصدر تأكيد مستقل.
    # (قرار المالك ٢٦ ديسمبر ٢٠٢٦: مصدر واحد للأسعار ومصدر تأكيد مستقل.)
    gb = None
    try:
        gb = bullion()
    except Exception as e:  # noqa: BLE001
        errors.append('bullion: %s: %s' % (type(e).__name__, e))
    gm = None
    try:
        gm = gramaty()
    except Exception as e:  # noqa: BLE001
        notes.append('جراماتي (مصدر التأكيد) مش مقروء: %s: %s' % (type(e).__name__, e))

    price_source = 'bullion-live'
    karats, mismatches, single_source, source_lag, gaps, reasons = {}, [], [], [], [], []
    confirmed_fields, field_sources = [], {}
    for k in KARATS:
        b = (gb or {}).get('karats', {}).get(k)
        if b is None:
            karats[k] = None
            field_sources[k] = None
            continue
        g = ((gm or {}).get('karats') or {}).get(k)
        gv = (g or {}).get('buy')
        if gv and b.get('sell'):
            gap_egp = b['sell'] - gv
            gap_pct = abs(gap_egp) / gv * 100
            ok = gap_pct <= CONFIRM_TOLERANCE_PCT
            row = {'field': 'karat ' + k, 'goldbullioneg': b.get('sell'), 'gramaty': gv,
                   'gap_egp': gap_egp, 'gap_pct': round(gap_pct, 3), 'confirmed_by': 'gramaty'}
            gaps.append(row)
            if ok:
                confirmed_fields.append(row['field'])
                if gap_egp:
                    source_lag.append(dict(row))
                notes.append('عيار %s: جولد بيليون أكده جراماتي بفرق %.2f٪' % (k, gap_pct))
            else:
                mismatches.append(dict(row))
                reasons.append('عيار %s: فرق %.2f٪ بين جولد بيليون وجراماتي (أكبر من %.1f٪)'
                               % (k, gap_pct, CONFIRM_TOLERANCE_PCT))
            karats[k] = {'sell': b.get('sell'), 'buy': b.get('buy'), 'confirmed': ok,
                         'confirmed_by': 'gramaty' if ok else None}
        else:
            karats[k] = {'sell': b.get('sell'), 'buy': b.get('buy'), 'confirmed': False}
            single_source.append({'field': 'karat ' + k, 'source': 'goldbullioneg',
                                  'value': {'sell': b.get('sell'), 'buy': b.get('buy')}})
            reasons.append('عيار %s: مصدر واحد بس (جولد بيليون) — جراماتي مش متاح' % k)
        field_sources[k] = 'bullion'

    pa = (gb or {}).get('pound')
    if pa:
        gpo = ((gm or {}).get('pound') or {}).get('buy')
        ok_p = bool(gpo and pa.get('sell')
                    and abs(pa['sell'] - gpo) / gpo * 100 <= CONFIRM_TOLERANCE_PCT)
        pound = {'sell': pa['sell'], 'buy': pa.get('buy'), 'confirmed': ok_p,
                 'confirmed_by': 'gramaty' if ok_p else None}
        field_sources['pound'] = 'bullion'
        if ok_p:
            confirmed_fields.append('pound')
            notes.append('الجنيه الذهب: جولد بيليون أكده جراماتي')
        else:
            single_source.append({'field': 'pound', 'source': 'goldbullioneg',
                                  'value': {'sell': pa.get('sell'), 'buy': pa.get('buy')}})
    else:
        pound = None
        field_sources['pound'] = None
        reasons.append('الجنيه الذهب: مش متاح من جولد بيليون')

    if not gb:
        reasons.append('جولد بيليون مش مقروء — مفيش أرقام')
    if errors:
        reasons.append('خطأ في القراءة: ' + '; '.join(errors))

    # confirmed=true لما المصدرين الشغالين (جولد بيليون + جراماتي) يتفقوا في حدود
    # CONFIRM_TOLERANCE_PCT على كل العيارات. مفيش مصدر تالت بيتحسب في التأكيد.
    is_confirmed = (bool(gb) and gm is not None and not mismatches and not errors
                    and all((karats.get(k) or {}).get('confirmed') for k in KARATS))
    stamp = now
    doc = {
        'updated': int(stamp.timestamp() * 1000),
        'updatedAt': stamp.astimezone(TZ).replace(microsecond=0).isoformat(),
        'checkedAt': read_at,
        'price_source': price_source,
        'currency': 'EGP',
        'gold24': (karats.get('24') or {}).get('sell'),
        'gold21': (karats.get('21') or {}).get('sell'),
        'gold18': (karats.get('18') or {}).get('sell'),
        'goldPound': (pound or {}).get('sell'),
        'ounceUsd': (gb or {}).get('ounce', {}).get('sell') if gb else None,
        'usdGoldDollar': (gb or {}).get('usd', {}).get('sell') if gb else None,
        'confirmed': is_confirmed,
        'unconfirmed_reason': ((' · '.join(reasons) if reasons else 'الأسعار مش مؤكدة')
                               if not is_confirmed else None),
        'check': ('fresh' if gb else 'primary_unavailable'),
        # مصادر التأكيد بأسمائها — عشان الملف يقول مين أكد الرقم، مش بس true/false.
        'confirmed_by': ([n for n in ('goldbullioneg' if gb else None,
                                      'gramaty' if gm is not None else None) if n]
                         if is_confirmed else []),
        'confirmation': {
            'rule': ('مصدرين مستقلين شغالين بيتفقوا في حدود CONFIRM_TOLERANCE_PCT: '
                     'جولد بيليون (الأسعار) + جراماتي (المطابقة). مفيش متوسط.'),
            'tolerance_pct': CONFIRM_TOLERANCE_PCT,
            'sources': [s for s in (
                {'name': 'goldbullioneg', 'url': BULLION_URL, 'read_at': read_at, 'ok': bool(gb),
                 'role': 'المصدر الأساسي للأسعار'},
                {'name': 'gramaty', 'url': GRAMATY_URL, 'checked_at': (gm or {}).get('checked_at'),
                 'ok': gm is not None, 'role': 'مصدر التأكيد'},
                {'name': 'BTC', 'url': CMP_URL_AR, 'read_at': read_at, 'ok': True,
                 'role': 'منتجات السبائك والعملات'},
            ) if s['ok']],
            'confirmed_fields': confirmed_fields,
            'stale_sources': [],
        },
        'primary_age_minutes': None,
        'field_sources': field_sources,
        'stale_check': [],
        'single_source': single_source,
        'gaps': gaps,
        'source_lag': source_lag,
        'sources': {
            'price_source': price_source,
            'primary': {'name': 'goldbullioneg', 'url': BULLION_URL, 'readAt': read_at,
                        'ok': bool(gb)},
            'confirmation': {'name': 'gramaty', 'url': GRAMATY_URL, 'ok': gm is not None,
                             'checked_at': (gm or {}).get('checked_at'),
                             'price_changed_at': (gm or {}).get('price_changed_at'),
                             'confirmed_fields': confirmed_fields},
            'bullion_products': {'name': 'BTC', 'url': CMP_URL_AR, 'readAt': read_at},
            'confirmed_by_secondary': bool(is_confirmed),
        },
        'details': {k: karats.get(k) for k in KARATS},
        'pound': pound,
        'mismatches': mismatches,
        'notes': notes,
        'errors': errors,
        'rule': ('جولد بيليون هو المصدر الأساسي الوحيد للأسعار (عيارات ٢٤ و٢١ و١٨ + الجنيه). '
                 'جراماتي مصدر تأكيد مستقل: لو اتفق مع جولد بيليون في حدود CONFIRM_TOLERANCE_PCT '
                 '(٠.٥٪) على كل العيارات confirmed=true وconfirmed_by=[goldbullioneg, gramaty]. '
                 'لو خالف أو مش متاح confirmed=false والسبب في unconfirmed_reason والفرق في '
                 'mismatches/gaps. ممنوع متوسط، ومفيش رقم محسوب.'),
    }
    # ---- الشكل النهائي: أسعار منشورة بس، مفيش حساب ----
    try:
        extra = bullion_extra()
    except Exception:  # noqa: BLE001
        extra = {}
    bull_read = read_at
    sv = silver_prices()
    sv_items = sv.get('items') or {}
    def _sv(key, field):
        item = sv_items.get(key) or {}
        return item.get(field)
    doc['silver999'] = _sv('999_masri', 'sell')
    doc['silver925'] = _sv('925', 'sell')
    doc['silverQuarterKilo'] = '—'
    doc['silverHalfKilo'] = '—'
    doc['silverUpdatedAt'] = sv.get('readAt')
    doc['silverStale'] = not bool(sv_items)
    doc['silverSource'] = SILVER_URL if sv_items else None
    doc['silver'] = {'readAt': sv.get('readAt'), 'source': SILVER_URL,
                     'note': ('أسعار الفضة المنشورة على جولد بيليون. ربع ونصف الكيلو مش منشورين كسعر سوق فمكانهم «—». '
                              'مفيش أي رقم محسوب.'),
                     'items': sv_items,
                     'error': sv.get('error')}
    half, quarter = extra.get('half'), extra.get('quarter')
    doc['goldHalfPound'] = (half or {}).get('sell')
    doc['goldQuarterPound'] = (quarter or {}).get('sell')
    doc['usdPerGram21'] = extra.get('usdPerGram21')
    doc['usdGoldDollarMeaning'] = ('سعر الدولار مقابل الجنيه عند الصاغة (جنيه لكل ١ دولار) — '
                                   'منشور على جولد بيليون باسم «دولار الذهب والصاغة». مش دولار للجرام.')
    btc = btc_products({24: doc.get('gold24'), 21: doc.get('gold21')})
    doc['bullion_products'] = {
        'company': 'BTC',
        'company_ar': 'بي تي سي — Bullion Trading Center',
        'note': ('السعر هنا سعر منتج شركة BTC نفسه: سعر جرام العيار المنشور + مصنعية الشركة + الكاش باك المنشور. '
                 'مش سعر سوق عام للوزن، ومش سعر سبيكة مجهولة المصدر. «—» يعني الشركة مش ناشرة سعر للوزن ده.'),
        'readAt': btc['readAt'], 'source': btc['source'],
        'source_note': ('الصفحة دي بتحسب من سعر الجرام المنشور على جولد بيليون نفسه، فالأرقام متوافقة مع gold24/gold21. '
                        'كتالوج الشركات (bullion-company/btc) بيعرض أسعار أعلى على نفس المنتجات، فمش مستخدم.'),
        'products': btc['products'], 'bars': btc['bars'], 'coins': btc['coins'],
        'coverage': {'bar_weights_expected': len(BTC_BAR_WEIGHTS),
                     'bar_weights_published': len(BTC_BAR_WEIGHTS) - len(btc['weights_missing']),
                     'bar_weights_missing': btc['weights_missing'],
                     'coin_weights_expected': len(BTC_COIN_WEIGHTS),
                     'coin_weights_published': len(BTC_COIN_WEIGHTS) - len(btc['coins_missing']),
                     'coin_weights_missing': btc['coins_missing']},
    }
    doc['bars'] = btc['bars']
    doc['published_only'] = True
    doc['omitted'] = {
        'bars': {'weights_omitted': btc['weights_missing'],
                 'reason': ('الوزنات اللي BTC مش ناشرلها سعر في جدول السبائك والعملات بتتكتب «—». '
                            'الأوزان المنشورة: ١ و٢٫٥ و٥ و١٠ و٢٠ وأونصة و٥٠ و١٠٠ جم. '
                            'ربع/نصف/كيلو موجودين في كتالوج الشركات بس بأسعار على أساس جرام مختلف، فمتحسبوش.')},
        'karat22_14': {'reason': 'قرار المالك: العيارات المطلوبة ٢٤ و٢١ و١٨ بس.'},
        'silver': {'fields_omitted': ['silverQuarterKilo', 'silverHalfKilo'],
                   'reason': 'جولد بيليون بينشر فضة ٩٩٩ و٩٢٥ و٨٠٠ والأونصة لكل جرام، بس مفيش سعر منشور لربع أو نصف كيلو فضة، فمكانهم «—».'},
    }
    doc['details'] = {
        k: {'sell': (karats.get(k) or {}).get('sell'), 'buy': (karats.get(k) or {}).get('buy'),
            'readAt': bull_read, 'source': 'goldbullioneg.com',
            'confirmed': (karats.get(k) or {}).get('confirmed'),
            'confirmed_by': (karats.get(k) or {}).get('confirmed_by'),
            'label': 'سعر السوق للجرام، بدون مصنعية'} for k in KARATS}
    if pound:
        doc['details']['pound'] = {'sell': pound.get('sell'), 'buy': pound.get('buy'), 'readAt': bull_read,
                                   'source': 'goldbullioneg.com', 'confirmed': pound.get('confirmed'),
                                   'label': 'الجنيه الذهب — سعر منشور (قيمة المعدن)'}
    if half:
        doc['details']['halfPound'] = {'sell': half['sell'], 'buy': half['buy'], 'readAt': half['readAt'],
                                       'source': BULLION_HALF, 'label': 'نص الجنيه — قيمة المعدن المنشورة'}
    if quarter:
        doc['details']['quarterPound'] = {'sell': quarter['sell'], 'buy': quarter['buy'], 'readAt': quarter['readAt'],
                                          'source': BULLION_QUARTER, 'label': 'ربع الجنيه — قيمة المعدن المنشورة'}
    if extra.get('usdPerGram21') is not None:
        doc['details']['usdPerGram21'] = {'value': extra['usdPerGram21'], 'unit': 'USD/gram', 'karat': 21,
                                          'readAt': extra.get('readAt'), 'source': BULLION_HOME,
                                          'label': 'سعر جرام عيار ٢١ بالدولار كما ينشره الموقع (جدول «مقيم بالخارج»)'}
    doc['labels'] = {'usdGoldDollar': 'جنيه لكل دولار — دولار الصاغة المنشور على جولد بيليون',
                     'usdPerGram21': 'دولار لكل جرام عيار ٢١ — منشور في جدول «مقيم بالخارج»',
                     'goldPound': 'الجنيه الذهب — سعر منشور (قيمة المعدن)',
                     'goldHalfPound': 'نص الجنيه — قيمة المعدن المنشورة',
                     'goldQuarterPound': 'ربع الجنيه — قيمة المعدن المنشورة',
                     'ounceUsd': 'سعر الأونصة بالدولار — منشور على جولد بيليون',
                     'bullion_products': 'منتجات سبائك وعملات BTC — سعر منتج الشركة (جرام + مصنعية + كاش باك) مش سعر سوق عام',
                     'bars': 'سعر السبيكة لكل وزن من جدول سبائك BTC — «—» يعني الوزن مش منشور',
                     'silver999': 'فضة ٩٩٩ مصري — سعر جرام منشور (سعر البيع للعميل)',
                     'silver925': 'فضة عيار ٩٢٥ — سعر جرام منشور (سعر البيع للعميل)',
                     'silverQuarterKilo': 'ربع كيلو فضة — «—» لأن السعر مش منشور',
                     'silverHalfKilo': 'نصف كيلو فضة — «—» لأن السعر مش منشور'}
    doc['field_sources'].update({'halfPound': 'bullion', 'quarterPound': 'bullion',
                                 'usdPerGram21': 'bullion', 'bullion_products': 'bullion',
                                 'bars': 'bullion', 'goldHalfPound': 'bullion',
                                 'goldQuarterPound': 'bullion', 'silver999': 'silver',
                                 'silver925': 'silver', 'silver': 'silver'})
    doc['notes'] = [n for n in (doc.get('notes') or []) if 'الفضة' not in n] + [
        'كل رقم منشور من مصدره — مفيش أي رقم محسوب.',
        'usdGoldDollar = جنيه لكل دولار (دولار الصاغة) مش دولار للجرام.',
        'usdPerGram21 = دولار/جرام عيار ٢١ كما ينشره جولد بيليون في جدول «مقيم بالخارج».',
        'سبائك وعملات BTC: المصنعية والكاش باك والإجمالي وإعادة البيع منشورة كلها على جولد بيليون في جدول مقارنة الشركات.',
        'سعر سبيكة BTC سعر منتج الشركة (جرام + مصنعية) مش سعر سوق عام للوزن.',
        'الفضة: ٩٩٩ و٩٢٥ و٨٠٠ والأونصة منشورة لكل جرام على جولد بيليون. ربع ونصف الكيلو مش منشورين كسعر سوق فمكانهم «—».',
    ]
    return doc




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
                       ('gold24', 'gold21', 'gold18', 'goldPound', 'confirmed',
                        'silver999', 'silver925', 'silverQuarterKilo', 'silverHalfKilo'))
            # ملف قديم لسه فيه عيارات اتشالت (٢٢ و١٤) بيتكتب مرة عشان يتنضف.
            same = same and not any(k in old_doc for k in ('gold22', 'gold14'))
            if same:
                # الأرقام زي ما هي. updatedAt بتفضل على آخر مرة الأرقام اتغيرت،
                # وبنكتب الملف مرة واحدة بس في اليوم عشان checkedAt يبقى من
                # النهارده — مش كوميت كل نص ساعة.
                if True:
                    # الأرقام زي ما هي، بس checkedAt لازم يفضل حديث: صفحة السوق
                    # بتعتبر أي قراءة أقدم من ساعتين «قديم». فبنكتب لما الفحص
                    # يبقى أقدم من CHECKED_AT_MAX_AGE_MIN (٤٥ دقيقة) — كوميت
                    # واحد في الساعة على الأكثر وقت السوق الواقف، مش كل نص ساعة.
                    old_age = _stamp_age(old_doc.get('checkedAt'), dt.datetime.now(TZ))
                    if not is_new_day(old_doc.get('checkedAt')) and (old_age is None or old_age <= CHECKED_AT_MAX_AGE_MIN):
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
