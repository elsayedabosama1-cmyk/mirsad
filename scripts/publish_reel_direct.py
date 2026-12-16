#!/usr/bin/env python3
"""نشر ريل مباشر على Graph API بتوكن المستخدم (FB_TOKEN) من غير أي قراءة من D1.

mode=check  : بيطبع الصفحات والصلاحيات (أسماء بس، من غير أي توكن) ويتأكد إن الصفحة المستهدفة متاحة.
mode=publish: يرفع الملف على video_reels بثلاث مراحل وينشر، وبعدها يطبع id + لينك + وقت النشر.
"""
import json, os, sys, urllib.parse, urllib.request

API = 'https://graph.facebook.com/v21.0'
TOKEN = os.environ.get('FB_TOKEN', '').strip()
MODE = (os.environ.get('MODE') or 'check').strip()
PAGE_ID = (os.environ.get('PAGE_ID') or '').strip()
CAPTION = os.environ.get('CAPTION') or ''
FILE = (os.environ.get('FILE') or '').strip()

if not TOKEN:
    raise SystemExit('FB_TOKEN مش موجود')


def call(path, params, method='GET', timeout=120):
    if method == 'GET':
        url = API + path + '?' + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.load(r)
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(API + path, data=data, method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def accounts():
    return call('/me/accounts', {'fields': 'id,name,access_token,tasks', 'limit': 100, 'access_token': TOKEN})


def main():
    acc = accounts()
    pages = acc.get('data') or []
    print('pages:', len(pages))
    for p in pages:
        print(' -', p.get('id'), '|', p.get('name'), '| tasks=', ','.join(p.get('tasks') or []), '| token=', 'yes' if p.get('access_token') else 'no')
    try:
        perms = call('/me/permissions', {'access_token': TOKEN})
        granted = [x.get('permission') for x in (perms.get('data') or []) if x.get('status') == 'granted']
        print('granted_permissions:', ','.join(granted))
    except Exception as e:
        print('permissions_error:', str(e)[:200])
    target = [p for p in pages if str(p.get('id')) == PAGE_ID]
    if not target:
        print('target_page:', PAGE_ID, 'NOT FOUND in /me/accounts')
        return 2
    page = target[0]
    print('target_page:', PAGE_ID, page.get('name'), 'token=', 'yes' if page.get('access_token') else 'no')
    if MODE != 'publish':
        print('mode=check only')
        return 0
    if not page.get('access_token'):
        print('ERROR: مفيش توكن للصفحة المستهدفة')
        return 3
    if not os.path.exists(FILE):
        print('ERROR: الملف مش موجود:', FILE)
        return 4
    size = os.path.getsize(FILE)
    print('file:', FILE, 'bytes:', size)
    if size > 95 * 1024 * 1024:
        print('ERROR: الملف أكبر من ٩٥ ميجا')
        return 5
    pt = page['access_token']
    start = call('/' + PAGE_ID + '/video_reels', {'upload_phase': 'start', 'access_token': pt}, 'POST')
    vid = start.get('video_id')
    up = start.get('upload_url')
    print('video_id:', vid)
    with open(FILE, 'rb') as f:
        body = f.read()
    req = urllib.request.Request(up, data=body, method='POST', headers={
        'Authorization': 'OAuth ' + pt,
        'offset': '0',
        'file_size': str(size),
        'Content-Type': 'application/octet-stream',
    })
    with urllib.request.urlopen(req, timeout=600) as r:
        up_res = json.load(r)
    print('upload:', json.dumps(up_res)[:200])
    fin = call('/' + PAGE_ID + '/video_reels', {
        'upload_phase': 'finish', 'video_id': vid, 'video_state': 'PUBLISHED',
        'description': CAPTION[:2200], 'access_token': pt}, 'POST')
    print('finish:', json.dumps(fin)[:300])
    info = call('/' + str(vid), {'fields': 'id,permalink_url,created_time,published,description', 'access_token': pt})
    print('RESULT_ID:', info.get('id'))
    print('RESULT_URL:', info.get('permalink_url') or ('https://www.facebook.com/reel/' + str(vid)))
    print('RESULT_TIME:', info.get('created_time'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
