#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gold_reel_job.py — يشغّل ريل الذهب اليومي من نفس الأرقام المؤكدة اللي الموقع بيعرضها.

القاعدة: الأرقام بتيجي من data/gold.json (اللي gold.py بيكتبه بعد ما المصدرين يتفقوا)،
عن طريق gold_reel.py --gold-json، مش من قراءة تانية مستقلة ممكن تختلف عن اللي على
الصفحة. لو الملف مش مؤكد (confirmed=false) أو مش بتاع النهارده، الريل مايتعملش خالص،
وبنكتب حالة fallback عشان الصفحات تاخد الكارت الثابت القديم بدل ما تاخد ولا حاجة.

خطوات التشغيل:
  1. gold_reel.py --gold-json data/gold.json --check-only   (فحص الأول، نتيجته في اللوج)
  2. gold_reel.py --gold-json data/gold.json --deltas ... --time ... --out out/...
  3. كتابة data/gold-reel.json (حالة اليوم + الكابشن + اسم الفيديو)

المخرجات:
  data/gold-reel.json       حالة اليوم: ok أو fallback + السبب + الأرقام + الفيديو والكابشن
  out/gold_reel_<date>.mp4  الفيديو (لو الحالة ok)
  out/gold_reel_<date>.txt  الكابشن (لو الحالة ok)

الاستخدام:
  python3 scripts/gold_reel_job.py                 # يستخدم data/gold.json
  python3 scripts/gold_reel_job.py --page btw
"""
import argparse
import datetime as dt
import json
import os
import subprocess
import sys

CAIRO = dt.timezone(dt.timedelta(hours=2))
STATE_PATH = os.path.join('data', 'gold-reel.json')
GOLD_PATH = os.path.join('data', 'gold.json')
TEMPLATES_PATH = os.path.join('data', 'caption_templates.json')

# سطر الوقت على الكارت لازم يكون وقت الرصد الحقيقي (checkedAt في gold.json)،
# مش وقت الرندر. الثابت ده بقى احتياطي أخير بس لو الملف مفيهوش أي طابع وقت.
TIME_LINE = ''

# وضع الاختبار: يرندر ويتحقق، وميكتبش data/gold-reel.json ولا يعلن حالة ok،
# فمفيش release asset ومفيش كوميت. عشان تجربة الوركفلو من غير ما تلمس حالة اليوم.
DRY_RUN = False

# نفس صيغة --deltas في gold_reel.py
DELTA_KEYS = ('24', '21', '18', '14', 'pound')
DELTA_ORDER = ('24', '21', '18', '14', 'pound')


def load_json(path):
    with open(path, encoding='utf-8') as fh:
        return json.load(fh)


def numbers_from(doc):
    """أرقام الريل من الملف المؤكد نفسه، مش من قراءة جديدة."""
    details = doc.get('details') or {}
    out = {}
    for k in ('24', '21', '18', '14'):
        row = details.get(k) or {}
        if isinstance(row.get('sell'), int):
            out[k] = row['sell']
    pound = doc.get('pound') or {}
    if isinstance(pound.get('sell'), int):
        out['pound'] = pound['sell']
    return out


def same_day_cairo(iso, today):
    try:
        stamp = dt.datetime.fromisoformat(str(iso or ''))
    except ValueError:
        return False
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=CAIRO)
    return stamp.astimezone(CAIRO).date() == today


MONTHS_AR = ('يناير', 'فبراير', 'مارس', 'أبريل', 'مايو', 'يونيو', 'يوليو',
             'أغسطس', 'سبتمبر', 'أكتوبر', 'نوفمبر', 'ديسمبر')


def time_line_from(iso, today=None):
    """سطر الوقت على الكارت من طابع قراءة حقيقي في gold.json.

    بنستخدم checkedAt (آخر فحص ناجح) لأن ده وقت الرصد الفعلي، مش وقت الرندر.
    ولو الطابع مش من نفس يوم النشر، بنكتب التاريخ معاه عشان السطر ما يوحّدش
    قراءة قديمة بقراءة الصبح.
    """
    try:
        stamp = dt.datetime.fromisoformat(str(iso or ''))
    except ValueError:
        return None
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=CAIRO)
    stamp = stamp.astimezone(CAIRO)
    line = 'وقت الرصد %d:%02d %s' % ((stamp.hour % 12) or 12, stamp.minute,
                                     'ص' if stamp.hour < 12 else 'م')
    if today and stamp.date() != today:
        line += ' %d %s' % (stamp.day, MONTHS_AR[stamp.month - 1])
    return line


def load_state():
    try:
        return load_json(STATE_PATH)
    except (OSError, ValueError):
        return {}


def previous_numbers(old, today):
    """أرقام آخر يوم ناجح، عشان نحسب الحركة من غير قراءة تانية.

    الحركة دايمًا مقابل يوم تاني، مش مقابل تشغيل تاني في نفس اليوم: لو
    الحالة بتاعة النهارده، بناخد الأساس المحفوظ فيها (prev)، فإعادة التشغيل
    في نفس اليوم بتطلع نفس الفيديو بالظبط. ولو آخر يوم كان fallback، الأساس
    بيفضل آخر أرقام مؤكدة، فالحركة بتتحسب عليها مش على يوم ناقص.
    """
    if not old:
        return {}
    if old.get('date') == today:
        nums = old.get('prev') or {}
    elif old.get('status') in ('ok', 'proof_only'):
        # proof_only = تشغيل إثبات، أرقامه مؤكدة واتنشرت كارت في يومها، فبتتحسب
        # كأساس للحركة برضه.
        nums = old.get('numbers') or {}
    else:
        nums = old.get('prev') or {}
    return {k: v for k, v in nums.items() if isinstance(v, int)}


def deltas_vs(prev, today_numbers):
    parts = []
    for k in DELTA_ORDER:
        if k in prev and k in today_numbers:
            d = today_numbers[k] - prev[k]
            if d:
                parts.append('%s:%d' % (k, d))
    return ','.join(parts), {p.split(':')[0]: int(p.split(':')[1]) for p in parts}


def delta_sentence(deltas):
    """جملة الحركة بكلمات الكابشن المعتمد، من غير أي وصف مش محسوب."""
    if not deltas:
        return ''
    names = {'24': 'عيار 24', '21': 'عيار 21', '18': 'عيار 18', '14': 'عيار 14'}
    chunks = []
    for k in DELTA_ORDER:
        if k not in deltas:
            continue
        v = deltas[k]
        sign = '+' if v > 0 else '−'
        if k == 'pound':
            chunks.append('والجنيه الذهب %s%d' % (sign, abs(v)))
        else:
            chunks.append('%s%s في %s' % (sign, abs(v), names[k]))
    return 'الحركة عن آخر رصد: %s.' % '، '.join(chunks)


SINGLE_SOURCE_NOTE_KEYS = ('14', 'pound')

# المصادر اللي بتظهر على آخر كارت: الاسم زي ما المصدر نفسه بيسمي نفسه + اللوجو من الريبو
SOURCE_LOGOS = (
    ('جولد بيليون', os.path.join('brand', 'sources', 'goldbullioneg.png')),
    ('الذهب اليوم', os.path.join('brand', 'sources', 'dahabalyoum.png')),
)


def single_source_keys(doc):
    """مفاتيح الأرقام اللي مصدرها واحد بس، من confirmed في gold.json.

    الرقم بيبقى «مصدر واحد» لما تفاصيله confirmed=false ومش موجود في mismatches
    (يعني المصدر التاني مش بينشره، مش إنهم اختلفوا). بناخد اللي على الكارت بس.
    """
    keys = set()
    details = doc.get('details') or {}
    for k in ('24', '21', '18', '14'):
        if (details.get(k) or {}).get('confirmed') is False:
            keys.add(k)
    if (doc.get('pound') or {}).get('confirmed') is False:
        keys.add('pound')
    for row in (doc.get('single_source') or []):
        field = str((row or {}).get('field') or '')
        if field.startswith('karat '):
            keys.add(field.split(' ', 1)[1].strip())
        elif field == 'pound':
            keys.add('pound')
    # اللي المصدرين اختلفوا فيه مش «مصدر واحد»
    mism = {str((m or {}).get('field') or '') for m in (doc.get('mismatches') or [])}
    for k in list(keys):
        if ('karat ' + k) in mism or (k == 'pound' and 'pound' in mism):
            keys.discard(k)
    return tuple(k for k in SINGLE_SOURCE_NOTE_KEYS if k in keys)


def single_source_sentence(keys):
    names = {'24': 'عيار 24', '21': 'عيار 21', '18': 'عيار 18', '14': 'عيار 14',
             'pound': 'الجنيه الذهب'}
    picked = [names[k] for k in SINGLE_SOURCE_NOTE_KEYS if k in keys]
    if not picked:
        return ''
    if len(picked) == 1:
        return '%s من مصدر واحد.' % picked[0]
    return '%s من مصدر واحد.' % ' و'.join([', '.join(picked[:-1]), picked[-1]])


def build_caption(page, numbers, deltas, ss_keys=()):
    """الكابشن من القالب المعتمد للصفحة (data/caption_templates.json)."""
    try:
        templates = load_json(TEMPLATES_PATH)
    except (OSError, ValueError):
        return ''
    tpl = (templates.get('pages') or {}).get(page)
    if not tpl:
        return ''
    body = tpl['body']
    body = body.replace('{24}', str(numbers.get('24', '')))
    body = body.replace('{21}', str(numbers.get('21', '')))
    body = body.replace('{18}', str(numbers.get('18', '')))
    body = body.replace('{14}', str(numbers.get('14', '')))
    body = body.replace('{pound}', str(numbers.get('pound', '')))
    move = delta_sentence(deltas)
    # السطر بيتشال خالص لو مفيش حركة محسوبة — مفيش جملة فاضية ولا رقم مخترع
    body = body.replace('{delta_block}', (move + '\n\n') if move else '')
    note = single_source_sentence(ss_keys)
    if note:
        # سطر واحد صغير بعد سطر الأسعار، قبل سؤال التعليقات
        body = body.replace('\n\n', '\n' + note + '\n\n', 1)
    return body.strip()


def write_state(state):
    os.makedirs('data', exist_ok=True)
    with open(STATE_PATH + '.tmp', 'w', encoding='utf-8') as fh:
        fh.write(json.dumps(state, ensure_ascii=False, indent=2) + '\n')
        fh.flush()
        os.fsync(fh.fileno())
    os.replace(STATE_PATH + '.tmp', STATE_PATH)


def set_output(name, value):
    path = os.environ.get('GITHUB_OUTPUT')
    if path:
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write('%s=%s\n' % (name, value))


def fallback(now, today, reason, baseline=None, **extra):
    if DRY_RUN:
        # اختبار: بنقول السبب في اللوج بس، من غير ما نلمس data/gold-reel.json
        set_output('status', 'dry_run')
        set_output('date', today)
        print('dry-run fallback: %s' % reason)
        # اختبار بيفشل بفشل: تشغيل تجريبي أخضر ورندر فاشل أسوأ من مفيش اختبار
        return 1
    state = {'date': today, 'status': 'fallback', 'publishable': False,
             'reason': reason, 'at': now.isoformat()}
    if baseline is not None:
        state['prev'] = baseline
    state.update(extra)
    write_state(state)
    set_output('status', 'fallback')
    set_output('date', today)
    print('fallback: %s' % reason)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gold', default=GOLD_PATH)
    ap.add_argument('--page', default='mahalla')
    ap.add_argument('--out-dir', default='out')
    ap.add_argument('--renderer', default=os.path.join('scripts', 'gold_reel.py'))
    ap.add_argument('--time', dest='time_line', default=None,
                    help='override يدوي؛ الافتراضي وقت الرصد من gold.json')
    ap.add_argument('--deltas', default=None,
                    help='override, e.g. "24:6,21:5": للتشغيل اليدوي بس')
    ap.add_argument('--dry-run', action='store_true',
                    help='رندر وتحقق من غير كتابة الحالة أو إنشاء أصل (اختبار)')
    args = ap.parse_args()

    global DRY_RUN
    DRY_RUN = bool(args.dry_run)

    now = dt.datetime.now(CAIRO)
    today = now.date().isoformat()
    old = load_state()
    baseline = previous_numbers(old, today)

    try:
        doc = load_json(args.gold)
    except (OSError, ValueError) as exc:
        return fallback(now, today, 'gold_json_unreadable: %s' % exc, baseline=baseline)

    numbers = numbers_from(doc)

    if doc.get('confirmed') is not True:
        return fallback(now, today, 'sources_disagree_or_partial', baseline=baseline,
                        numbers=numbers,
                        mismatches=doc.get('mismatches') or [],
                        errors=doc.get('errors') or [])

    # الطازة على checkedAt (آخر فحص ناجح)، مش على updatedAt (آخر تغيير في الأرقام).
    checked_at = doc.get('checkedAt') or doc.get('updatedAt')
    if not same_day_cairo(checked_at, now.date()):
        return fallback(now, today, 'stale_numbers', baseline=baseline,
                        checkedAt=checked_at, updatedAt=doc.get('updatedAt'), numbers=numbers)

    if not numbers.get('21'):
        return fallback(now, today, 'no_usable_numbers', baseline=baseline, numbers=numbers)

    if not os.path.exists(args.renderer):
        return fallback(now, today, 'renderer_missing', baseline=baseline,
                        renderer=args.renderer, numbers=numbers)

    os.makedirs(args.out_dir, exist_ok=True)
    video = os.path.join(args.out_dir, 'gold_reel_%s.mp4' % today)
    caption_path = os.path.join(args.out_dir, 'gold_reel_%s.txt' % today)

    if args.deltas is not None:
        deltas_arg = args.deltas
        deltas = {}
        for part in args.deltas.split(','):
            if ':' in part:
                k, v = part.split(':', 1)
                try:
                    deltas[k.strip()] = int(v)
                except ValueError:
                    pass
    else:
        deltas_arg, deltas = deltas_vs(baseline, numbers)
    ss_keys = single_source_keys(doc)
    time_line = args.time_line
    if not time_line:
        time_line = (time_line_from(doc.get('checkedAt'), today)
                     or time_line_from(doc.get('updatedAt'), today))
        if not time_line:
            time_line = TIME_LINE
    print('time_line: ' + repr(time_line) + ' (من checkedAt=' + str(doc.get('checkedAt')) + ')', flush=True)

    base = [sys.executable, args.renderer, '--page', args.page, '--gold-json', args.gold]

    # 1) الفحص الأول: نتيجته في اللوج قبل أي رندر، عشان الرفض يبان لوحده
    check_cmd = base + ['--check-only']
    print('check: ' + ' '.join(check_cmd), flush=True)
    chk = subprocess.run(check_cmd)
    if chk.returncode != 0:
        return fallback(now, today, 'check_refused', baseline=baseline,
                        renderer_exit=chk.returncode, numbers=numbers)

    # 2) الرندر من نفس الملف
    render_cmd = base + ['--out', video]
    if deltas_arg:
        render_cmd += ['--deltas', deltas_arg]
    if time_line:
        render_cmd += ['--time', time_line]
    if ss_keys:
        render_cmd += ['--single-source', ','.join(ss_keys)]
        print('single_source: ' + ','.join(ss_keys), flush=True)
    for nm, path in SOURCE_LOGOS:
        if os.path.exists(path):
            render_cmd += ['--source', '%s=%s' % (nm, path)]
        else:
            print('logo missing: ' + path, flush=True)
    print('render: ' + ' '.join(render_cmd), flush=True)
    res = subprocess.run(render_cmd)
    if res.returncode != 0 or not os.path.exists(video):
        return fallback(now, today, 'render_failed', baseline=baseline,
                        renderer_exit=res.returncode, numbers=numbers)

    # 3) الكابشن من القالب المعتمد للصفحة
    cap_text = build_caption(args.page, numbers, deltas, ss_keys)
    if not cap_text:
        return fallback(now, today, 'caption_missing', baseline=baseline, numbers=numbers)
    with open(caption_path, 'w', encoding='utf-8') as fh:
        fh.write(cap_text + '\n')

    if DRY_RUN:
        set_output('status', 'dry_run')
        set_output('date', today)
        set_output('video', video)
        set_output('caption', caption_path)
        print('dry-run ok: %s (الحالة مااتكتبتش)' % video)
        return 0

    state = {'date': today, 'status': 'ok', 'publishable': True, 'page': args.page,
             'numbers': numbers,
             'deltas': deltas, 'updatedAt': doc.get('updatedAt'),
             'checkedAt': checked_at, 'prev': baseline,
             'video': os.path.basename(video),
             'caption_file': os.path.basename(caption_path),
             'caption': cap_text, 'at': now.isoformat()}
    write_state(state)
    set_output('status', 'ok')
    set_output('date', today)
    set_output('video', video)
    set_output('caption', caption_path)
    print('ok: %s' % video)
    return 0


if __name__ == '__main__':
    sys.exit(main())
