#!/usr/bin/env python3
"""يدفع طابور المراجعة لمخزن D1 عبر العامل، لو السيكريت متظبط.

لو MIRSAD_QUEUE_URL أو MIRSAD_QUEUE_TOKEN مش موجودين، بيخرج بنجاح من غير ما
يفشّل الاستيراد: الطابور بيفضل في كاش الـActions والأرتيفاكت زي ما هو.
ونفس السلوك لو العامل رفض أو الشبكة وقعت: تحذير بس، والاستيراد بيكمل.
"""
import json
import os
import sys
import urllib.request

QUEUE = os.environ.get('MIRSAD_REVIEW_QUEUE', 'data/review.json')
ENDPOINT = '/api/review-queue'


def main():
    url = os.environ.get('MIRSAD_QUEUE_URL', '').rstrip('/')
    token = os.environ.get('MIRSAD_QUEUE_TOKEN', '')
    if not url or not token:
        print('مفيش MIRSAD_QUEUE_URL/TOKEN: الطابور بيفضل في الكاش والأرتيفاكت')
        return 0
    if not os.path.exists(QUEUE):
        print('مفيش ملف طابور في التشغيل ده')
        return 0
    try:
        with open(QUEUE, encoding='utf-8') as f:
            items = json.load(f).get('items') or []
    except Exception as e:
        print('تعذّر قراءة الطابور: ' + str(e))
        return 0
    if not items:
        print('الطابور فاضي')
        return 0
    body = json.dumps({'items': items}, ensure_ascii=False).encode('utf-8')
    req = urllib.request.Request(
        url + ENDPOINT, data=body, method='POST',
        # Cloudflare بيحجب User-Agent بتاع urllib الافتراضي (خطأ 1010) قبل ما الطلب يوصل
        # للعامل، فبنبعت UA واضح بدل الافتراضي. من غيره الدفع بيرجع 403 من الحافة.
        headers={'content-type': 'application/json', 'x-import-token': token,
                 'user-agent': 'MirsadImportBot/1.0 (+https://elsayedabosama1-cmyk.github.io)'},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            payload = json.loads(r.read().decode('utf-8') or '{}')
        print('اتدفع للـD1: ' + str(payload.get('stored')) + ' من ' + str(len(items)))
    except Exception as e:
        print('تحذير: تعذّر دفع الطابور (' + str(e) + ') — النسخة في الكاش والأرتيفاكت')
    return 0


if __name__ == '__main__':
    sys.exit(main())
