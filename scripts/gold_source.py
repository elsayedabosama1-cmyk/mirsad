#!/usr/bin/env python3
"""سلسلة مصادر أسعار الذهب لكروت الذهب اليومية.

قرار المالك (٢٦ ديسمبر ٢٠٢٦): مصدر واحد للأسعار + مصدر تأكيد.
  • جولد بيليون: https://goldbullioneg.com/wp-json/gbs/prices  — المصدر الأساسي
    الوحيد لعيارات ٢٤ و٢١ و١٨ والجنيه.
  • جراماتي: https://api.gramaty.app/v1/latest.json  — مصدر تأكيد مستقل، مش بديل.

قرار المالك (٢٤ ديسمبر ٢٠٢٦): العيارات المطلوبة ٢٤ و٢١ و١٨ والجنيه الذهب بس —
عيار ٢٢ و١٤ مش مطلوبين ومش بيتقرأوا خالص.

المخرَج JSON:
  source       اسم المصدر اللي اتاخدت منه الأرقام (goldbullioneg.com)
  read_at      وقت القراءة (الكارت بيكتب الساعة دي)
  values       24/21/18/pound
  field_sources  مصدر كل عيار
  confirmed    true لو جولد بيليون وجراماتي اتفقوا في حدود السقف على كل العيارات
  gaps         الفرق بين المصدرين لكل عيار
  note / errors / alert

لو جولد بيليون نفسه مش مقروء: السكربت يخرج بكود 2، وممنوع نشر أي كارت، وبنبلّغ Main.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

CAIRO = timezone(timedelta(hours=2))
BULLION = 'https://goldbullioneg.com/wp-json/gbs/prices'
GRAMATY = 'https://api.gramaty.app/v1/latest.json'
TOLERANCE_PCT = 0.5
# جولد بيليون بيرد على UA بيعرّف نفسه بوت ببيانات قديمة (اتأكد ٢٦ ديسمبر: 6395
# بدل 6434 على نفس اللحظة). بنستخدم UA متصفح كامل زي gold.py — نفس الـAPI،
# وطلب عادي من غير أي تخطي مصادقة.
UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')


def _get(url, timeout=20):
    req = urllib.request.Request(url, headers={
        'User-Agent': UA,
        'Accept': 'application/json, text/plain, */*',
        'Accept-Language': 'ar,en;q=0.9',
        'Cache-Control': 'no-cache',
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode('utf-8')


def _int(v):
    try:
        n = int(round(float(v)))
    except (TypeError, ValueError):
        return None
    return n if n > 0 else None


def from_bullion():
    """عيارات ٢٤/٢١/١٨ والجنيه من جولد بيليون — askValue = سعر البيع للعميل."""
    rows = json.loads(_get(BULLION + '?cb=%d' % int(time.time())))
    want = {'عيار 24': '24', 'عيار 21': '21', 'عيار 18': '18', 'جنيه ذهب': 'pound'}
    vals, buys = {}, {}
    for r in rows:
        k = want.get((r.get('description') or '').strip())
        if not k:
            continue
        sell = _int(r.get('askValue'))
        if sell:
            vals[k] = sell
            buys[k] = _int(r.get('bidValue'))
    missing = [k for k in ('24', '21', '18', 'pound') if k not in vals]
    if missing:
        raise ValueError('جولد بيليون ناقص: %s' % ','.join(missing))
    return {'values': vals, 'buys': buys, 'read_at': datetime.now(CAIRO)}


def from_gramaty():
    """أسعار جراماتي — مصدر تأكيد مستقل (مش بديل)."""
    data = json.loads(_get(GRAMATY))
    prices = data.get('prices') or {}
    out = {'karats': {}, 'pound': None, 'checked_at': data.get('checked_at')}
    for k in ('24', '21', '18'):
        row = prices.get(k) or {}
        v = _int(row.get('buy')) or _int(row.get('sell'))
        if v:
            out['karats'][k] = v
    pd = prices.get('gold_pound') or {}
    pv = _int(pd.get('buy')) or _int(pd.get('sell'))
    if pv:
        out['pound'] = pv
    if not out['karats']:
        raise ValueError('جراماتي مش راجع عيارات')
    return out


def resolve():
    errors, gb, gm = [], None, None
    try:
        gb = from_bullion()
    except Exception as e:  # noqa: BLE001
        errors.append('goldbullioneg: %s' % e)
    try:
        gm = from_gramaty()
    except Exception as e:  # noqa: BLE001
        errors.append('gramaty: %s' % e)

    if not gb:
        return {'source': None, 'errors': errors}

    vals = gb['values']
    read_at = gb['read_at']
    gaps, confirmed_fields = {}, []
    for k in ('24', '21', '18', 'pound'):
        g = (gm or {}).get('pound') if k == 'pound' else ((gm or {}).get('karats') or {}).get(k)
        if g and vals.get(k):
            gap = round(abs(vals[k] - g) / g * 100, 3)
            gaps[k] = gap
            if gap <= TOLERANCE_PCT:
                confirmed_fields.append(k)

    confirmed = bool(gm) and len(confirmed_fields) == 4
    if not gm:
        note = 'جولد بيليون قراءة مباشرة %s — جراماتي مش متاح، فالأرقام من مصدر واحد.' % read_at.strftime('%H:%M')
    elif confirmed:
        note = ('جولد بيليون قراءة %s، وأكده جراماتي على كل العيارات (أقصى فرق %s٪).'
                % (read_at.strftime('%H:%M'), max(gaps.values()) if gaps else 0))
    else:
        bad = [k for k in ('24', '21', '18', 'pound') if k not in confirmed_fields]
        note = ('جولد بيليون قراءة %s — جراماتي خالف في: %s (الفرق في gaps).'
                % (read_at.strftime('%H:%M'), ','.join(bad)))

    return {
        'source': 'goldbullioneg.com',
        'read_at': read_at.isoformat(timespec='seconds'),
        'values': vals,
        'buys': gb.get('buys') or {},
        'field_sources': {k: 'goldbullioneg' for k in vals},
        'confirmed': confirmed,
        'confirmed_by': (['goldbullioneg', 'gramaty'] if confirmed else ['goldbullioneg']),
        'confirmed_fields': confirmed_fields,
        'gaps': gaps,
        'note': note,
        'errors': errors,
    }


STATE = '/downloads/gold_designs/primary_state.json'
ALERT_AFTER_HOURS = 12


def track_outage(res, now=None):
    """تنبيه واحد لـMain لو المصدر الأساسي (جولد بيليون) واقف أكتر من ١٢ ساعة.

    الحالة بتتخزن في STATE: بداية الانقطاع، وهل اتبعت تنبيه للانقطاع ده.
    أول ما المصدر يرجع، الحالة بتتمسح — فالانقطاع الجاي له تنبيه جديد.
    """
    now = now or datetime.now(CAIRO)
    try:
        st = json.load(open(STATE, encoding='utf-8'))
    except Exception:  # noqa: BLE001
        st = {}
    if res.get('source'):
        if st:
            try:
                os.remove(STATE)
            except OSError:
                pass
        res['alert'] = {'needed': False, 'hours_down': 0}
        return res
    start = st.get('outage_start')
    if not start:
        start = now.replace(microsecond=0).isoformat()
        st = {'outage_start': start}
    hours = (now - datetime.fromisoformat(start)).total_seconds() / 3600
    needed = hours >= ALERT_AFTER_HOURS and not st.get('alerted')
    if needed:
        st['alerted'] = now.replace(microsecond=0).isoformat()
    st['last_check'] = now.replace(microsecond=0).isoformat()
    with open(STATE, 'w', encoding='utf-8') as fh:
        json.dump(st, fh, ensure_ascii=False, indent=2)
    res['alert'] = {'needed': needed, 'hours_down': round(hours, 1), 'outage_start': start}
    return res


def main():
    res = track_outage(resolve())
    with open('/tmp/gold_source.json', 'w', encoding='utf-8') as fh:
        json.dump(res, fh, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=False))
    if not res.get('source'):
        print('STOP: مفيش مصدر متاح — ممنوع نشر أي كارت، بلّغ Main.', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
