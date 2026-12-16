#!/usr/bin/env python3
"""نشر ريل على Graph API مباشرة (بدون D1).

MODE=publish : يرفع الملف على video_reels بثلاث مراحل. لو SCHEDULE_TS موجود ومستقبلي
               بينشر مجدول (SCHEDULED) على فيسبوك، وإلا بينشر فورًا (PUBLISHED).
MODE=verify  : يقرأ حالة الفيديو VIDEO_ID ويتأكد إنه اتنشر.
"""
import json, os, sys, time, urllib.parse, urllib.request

API = 'https://graph.facebook.com/v21.0'
TOKEN = os.environ.get('FB_TOKEN', '').strip()
MODE = (os.environ.get('MODE') or 'publish').strip()
PAGE_ID = (os.environ.get('PAGE_ID') or '').strip()
CAPTION = os.environ.get('CAPTION') or ''
FILE = (os.environ.get('FILE') or '').strip()
SCHED = (os.environ.get('SCHEDULE_TS') or '').strip()
VIDEO_ID = (os.environ.get('VIDEO_ID') or '').strip()

if not TOKEN:
    raise SystemExit('FB_TOKEN مش موجود')


def call(path, params, method='GET', timeout=180):
    if method == 'GET':
        url = API + path + '?' + urllib.parse.urlencode(params)
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.load(r)
    data = urllib.parse.urlencode(params).encode()
    req = urllib.request.Request(API + path, data=data, method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def page_token():
    acc = call('/me/accounts', {'fields': 'id,name,access_token', 'limit': 100, 'access_token': TOKEN})
    for p in acc.get('data') or []:
        if str(p.get('id')) == PAGE_ID and p.get('access_token'):
            return p['access_token'], p.get('name')
    raise SystemExit('الصفحة المستهدفة مش متاحة بالتوكن: ' + PAGE_ID)


def main():
    pt, pname = page_token()
    print('page:', PAGE_ID, pname)

    if MODE == 'verify':
        if not VIDEO_ID:
            raise SystemExit('VIDEO_ID مطلوب')
        info = call('/' + VIDEO_ID, {'fields': 'id,permalink_url,created_time,published,description,length', 'access_token': pt})
        print('VERIFY_ID:', info.get('id'))
        print('VERIFY_URL:', info.get('permalink_url'))
        print('VERIFY_TIME:', info.get('created_time'))
        print('VERIFY_PUBLISHED:', info.get('published'))
        return 0

    if not os.path.exists(FILE):
        raise SystemExit('الملف مش موجود: ' + FILE)
    size = os.path.getsize(FILE)
    print('file bytes:', size)
    if size > 95 * 1024 * 1024:
        raise SystemExit('الملف أكبر من ٩٥ ميجا')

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
    with urllib.request.urlopen(req, timeout=900) as r:
        print('upload:', json.dumps(json.load(r))[:200])

    fin = {'upload_phase': 'finish', 'video_id': vid, 'description': CAPTION[:2200], 'access_token': pt}
    when = int(SCHED) if SCHED.isdigit() else 0
    if when and when > int(time.time()) + 60:
        fin['video_state'] = 'SCHEDULED'
        fin['scheduled_publish_time'] = str(when)
        print('scheduling for unix', when, time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(when)))
    else:
        fin['video_state'] = 'PUBLISHED'
        print('publishing now')
    res = call('/' + PAGE_ID + '/video_reels', fin, 'POST')
    print('finish:', json.dumps(res)[:300])

    info = call('/' + str(vid), {'fields': 'id,permalink_url,created_time,published,scheduled_publish_time', 'access_token': pt})
    print('RESULT_ID:', info.get('id') or vid)
    print('RESULT_URL:', info.get('permalink_url') or ('https://www.facebook.com/reel/' + str(vid)))
    print('RESULT_TIME:', info.get('created_time'))
    print('RESULT_SCHEDULED_FOR:', info.get('scheduled_publish_time'))
    print('RESULT_PUBLISHED:', info.get('published'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
