#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
gold_reel_job.py — يشغّل ريل الذهب اليومي من نفس الأرقام المؤكدة اللي الموقع بيعرضها.

القاعدة: الأرقام بتيجي من data/gold.json (اللي gold.py بيكتبه بعد ما المصدرين يتفقوا)،
مش من قراءة تانية مستقلة ممكن تختلف عن اللي على الصفحة. لو الملف مش مؤكد
(confirmed=false) أو مش بتاع النهارده، الريل مايتعملش خالص، وبنكتب حالة fallback
عشان الصفحات تاخد الكارت الثابت القديم بدل ما تاخد ولا حاجة.

المخرجات:
  data/gold-reel.json     حالة اليوم: ok أو fallback + الأرقام + مسار الفيديو والكابشن
  out/gold_reel_<date>.mp4  الفيديو (لو الحالة ok)

الاستخدام:
  python3 scripts/gold_reel_job.py                 # يستخدم data/gold.json
  python3 scripts/gold_reel_job.py --force-page btw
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


def load_gold(path):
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
        raw = str(iso or '')
        stamp = dt.datetime.fromisoformat(raw)
    except ValueError:
        return False
    if stamp.tzinfo is None:
        stamp = stamp.replace(tzinfo=CAIRO)
    return stamp.astimezone(CAIRO).date() == today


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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--gold', default=GOLD_PATH)
    ap.add_argument('--page', default='mahalla')
    ap.add_argument('--out-dir', default='out')
    ap.add_argument('--renderer', default=os.path.join('scripts', 'gold_reel.py'))
    args = ap.parse_args()

    now = dt.datetime.now(CAIRO)
    today = now.date().isoformat()

    try:
        doc = load_gold(args.gold)
    except (OSError, ValueError) as exc:
        # مفيش ملف أو تالف: fallback صريح، مفيش ريل
        state = {'date': today, 'status': 'fallback', 'reason': 'gold_json_unreadable: %s' % exc,
                 'at': now.isoformat()}
        write_state(state)
        set_output('status', 'fallback')
        set_output('date', today)
        print('fallback: %s' % state['reason'])
        return 0

    numbers = numbers_from(doc)
    if doc.get('confirmed') is not True:
        state = {'date': today, 'status': 'fallback',
                 'reason': 'sources_disagree_or_partial',
                 'mismatches': doc.get('mismatches') or [],
                 'errors': doc.get('errors') or [],
                 'numbers': numbers, 'at': now.isoformat()}
        write_state(state)
        set_output('status', 'fallback')
        set_output('date', today)
        print('fallback: المصدرين مش متفقين — مفيش ريل، الصفحة تاخد الكارت الثابت')
        return 0

    if not same_day_cairo(doc.get('updatedAt'), now.date()):
        state = {'date': today, 'status': 'fallback', 'reason': 'stale_numbers',
                 'updatedAt': doc.get('updatedAt'), 'numbers': numbers, 'at': now.isoformat()}
        write_state(state)
        set_output('status', 'fallback')
        set_output('date', today)
        print('fallback: الأرقام مش بتاعة النهارده (%s)' % doc.get('updatedAt'))
        return 0

    if not numbers.get('21'):
        state = {'date': today, 'status': 'fallback', 'reason': 'no_usable_numbers',
                 'numbers': numbers, 'at': now.isoformat()}
        write_state(state)
        set_output('status', 'fallback')
        set_output('date', today)
        print('fallback: مفيش أرقام صالحة في الملف')
        return 0

    if not os.path.exists(args.renderer):
        state = {'date': today, 'status': 'fallback', 'reason': 'renderer_missing',
                 'renderer': args.renderer, 'numbers': numbers, 'at': now.isoformat()}
        write_state(state)
        set_output('status', 'fallback')
        set_output('date', today)
        print('fallback: ملف الرندر مش موجود (%s) — الصفحة تاخد الكارت الثابت' % args.renderer)
        return 0

    os.makedirs(args.out_dir, exist_ok=True)
    video = os.path.join(args.out_dir, 'gold_reel_%s.mp4' % today)
    caption = os.path.join(args.out_dir, 'gold_reel_%s.txt' % today)
    cmd = [sys.executable, args.renderer, '--page', args.page, '--numbers', args.gold,
           '--out', video, '--caption-out', caption]
    print('rendering: ' + ' '.join(cmd))
    res = subprocess.run(cmd)
    if res.returncode != 0 or not os.path.exists(video):
        state = {'date': today, 'status': 'fallback', 'reason': 'render_failed',
                 'renderer_exit': res.returncode, 'numbers': numbers, 'at': now.isoformat()}
        write_state(state)
        set_output('status', 'fallback')
        set_output('date', today)
        print('fallback: الرندر فشل (exit %s) — الصفحة تاخد الكارت الثابت' % res.returncode)
        return 0

    cap_text = ''
    if os.path.exists(caption):
        with open(caption, encoding='utf-8') as fh:
            cap_text = fh.read().strip()
    state = {'date': today, 'status': 'ok', 'page': args.page, 'numbers': numbers,
             'updatedAt': doc.get('updatedAt'), 'video': os.path.basename(video),
             'caption': cap_text, 'at': now.isoformat()}
    write_state(state)
    set_output('status', 'ok')
    set_output('date', today)
    set_output('video', video)
    set_output('caption', caption)
    print('ok: %s' % video)
    return 0


if __name__ == '__main__':
    sys.exit(main())
