#!/usr/bin/env python3
"""قراءة فقط: آخر بوستات الصفحة + المجدولة، من غير أي كتابة.

بيطبع JSON خام عشان أي حد يتحقق بنفسه. مفيش أي POST على Graph.
"""
import json, os, sys, urllib.parse, urllib.request

API = 'https://graph.facebook.com/v21.0'
TOKEN = os.environ.get('FB_TOKEN', '').strip()
PAGE_ID = (os.environ.get('PAGE_ID') or '1475210439010063').strip()
if not TOKEN:
    raise SystemExit('FB_TOKEN مش موجود')


def get(path, params):
    params = dict(params, access_token=TOKEN)
    url = API + path + '?' + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def page_token():
    acc = get('/me/accounts', {'fields': 'id,name,access_token', 'limit': 100})
    for p in acc.get('data') or []:
        if str(p.get('id')) == PAGE_ID:
            return p.get('name'), p.get('access_token')
    raise SystemExit('الصفحة مش في الحسابات المتاحة: ' + PAGE_ID)


def main():
    name, tok = page_token()
    print('page:', PAGE_ID, name, 'token=yes')
    for label, path, params in (
        ('scheduled_posts', '/%s/scheduled_posts' % PAGE_ID,
         {'fields': 'id,message,scheduled_publish_time,created_time', 'limit': 50}),
        ('posts_all', '/%s/posts' % PAGE_ID,
         {'fields': 'id,message,created_time,is_published,scheduled_publish_time', 'limit': 25}),
        ('published_posts', '/%s/published_posts' % PAGE_ID,
         {'fields': 'id,message,created_time', 'limit': 15}),
    ):
        try:
            globals()['TOKEN'] = tok
            data = get(path, params)
            rows = data.get('data') or []
            print('== %s: %d' % (label, len(rows)))
            for r in rows:
                print(json.dumps({k: r.get(k) for k in ('id', 'created_time', 'scheduled_publish_time', 'is_published')}, ensure_ascii=False),
                      '|', (r.get('message') or '').replace('\n', ' ')[:90])
        except Exception as e:  # noqa: BLE001
            body = ''
            try:
                body = e.read().decode('utf-8', 'replace')[:400]
            except Exception:  # noqa: BLE001
                pass
            print('== %s: ERROR %s %s' % (label, type(e).__name__, body or e))


main()
