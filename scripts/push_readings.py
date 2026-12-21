#!/usr/bin/env python3
"""يدفع القراءات لجدول readings في D1 عبر العامل، لو السيكريت متظبط.

لو MIRSAD_READINGS_URL أو MIRSAD_READINGS_TOKEN مش موجودين، بيخرج بنجاح:
الموقع بيقرا من data/gold-readings.json على أي حال، فمفيش تعطيل.
"""
import json
import os
import sys
import urllib.request

SRC = os.environ.get('MIRSAD_READINGS_FILE', 'data/gold-readings.json')
ENDPOINT = '/api/readings'


def main():
    url = os.environ.get('MIRSAD_READINGS_URL', '').rstrip('/')
    token = os.environ.get('MIRSAD_READINGS_TOKEN', '')
    if not url or not token:
        print('مفيش MIRSAD_READINGS_URL/TOKEN: القراءات في الملف بس، وD1 مش بيتحدّث من هنا')
        return 0
    try:
        doc = json.load(open(SRC, encoding='utf-8'))
    except Exception as e:
        print('تعذّر قراءة الملف: ' + str(e))
        return 0
    rows = doc.get('latest') or []
    if not rows:
        print('مفيش صفوف')
        return 0
    body = json.dumps({'rows': rows}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        url + ENDPOINT, data=body, method='POST',
        headers={'content-type': 'application/json', 'x-import-token': token,
                 'user-agent': 'MirsadReadingsBot/1.0 (+https://elsayedabosama1-cmyk.github.io)'},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.loads(r.read().decode('utf-8') or '{}')
        print('اتدفع للـD1: ' + str(payload.get('stored')) + ' من ' + str(len(rows)))
    except Exception as e:
        print('تحذير: تعذّر دفع القراءات (' + str(e) + ') — الملف محدّث والموقع شغال')
    return 0


if __name__ == '__main__':
    sys.exit(main())
