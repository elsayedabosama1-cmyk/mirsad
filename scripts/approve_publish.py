#!/usr/bin/env python3
"""يعتمد أو يرفض عناصر RSS المحجوزة للمراجعة، بقرار موثّق (مين/إمتى/إيه).

    python3 scripts/approve_publish.py --list
    python3 scripts/approve_publish.py --approve r1a2b3c4d5e6 \
        --actor-email editor@mirsad.news --actor-name "اسم المحرر" \
        --actor-role editor_in_chief --reason "راجعته ونشر"
    python3 scripts/approve_publish.py --reject r1a2b3c4d5e6 ... \
        --actor-email editor@mirsad.news --actor-name "اسم المحرر" \
        --actor-role editor_in_chief --reason "المصدر غير موثوق"

النشر من هنا بيوصل الموقع والتطبيق بس، ومحتاج قرار موثّق من دور عليا.
صفحات فيسبوك مش بتتنشر من السكربت ده. كل قرار بيتكتب في سجل التدقيق الخاص.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_gate as g


def show_pending():
    news = g.load(g.NEWS_PATH, {'news': []}).get('news', [])
    items = g.pending_items(news)
    if not items:
        print('مفيش عناصر في انتظار المراجعة.')
        return 0
    print('في انتظار المراجعة: %d' % len(items))
    for n in items:
        print('- %s | %s | %s%s' % (n.get('id'), n.get('src', ''), n.get('t', ''),
                                    (' | ' + n['holdReason']) if n.get('holdReason') else ''))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description='اعتماد أو رفض عناصر RSS المحجوزة للمراجعة')
    p.add_argument('--list', action='store_true', help='اعرض العناصر اللي في انتظار المراجعة')
    p.add_argument('--approve', nargs='+', metavar='ID', help='معرّفات العناصر اللي هتتعتمد وتتنشر')
    p.add_argument('--reject', nargs='+', metavar='ID', help='معرّفات العناصر اللي هترفض')
    p.add_argument('--actor-email', help='إيميل المحرر اللي بياخد القرار')
    p.add_argument('--actor-name', help='اسم المحرر اللي بياخد القرار')
    p.add_argument('--actor-role', help='دور المحرر: chairman أو editor_in_chief')
    p.add_argument('--reason', help='سبب القرار (مطلوب، بيتسجل في التدقيق)')
    args = p.parse_args(argv)

    if args.list:
        return show_pending()
    if bool(args.approve) == bool(args.reject):
        p.error('اختار --list أو --approve أو --reject (واحد بس)')

    actor = {'email': args.actor_email, 'name': args.actor_name, 'role': args.actor_role}
    ids = args.approve or args.reject

    try:
        actor = g.validate_approver(actor)
        reason = g.check_reason(args.reason)
        news_db = g.load(g.NEWS_PATH, {'news': []})
        news = news_db.get('news', [])
        # التحقق من كل العناصر قبل أي كتابة: القرار كله يمشي أو يترفض كله
        for item_id in ids:
            g._find(news, item_id)
    except g.GateError as e:
        print('مرفوض: %s' % e)
        return 2

    rows = []
    try:
        for item_id in ids:
            if args.approve:
                item, row = g.promote(news, item_id, actor, reason)
            else:
                item, row = g.reject(news, item_id, actor, reason)
            rows.append(row)
    except g.GateError as e:
        print('مرفوض: %s' % e)
        return 2
    except Exception:
        # فشل تسجيل القرار = فشل القرار: مفيش حفظ لـnews.json. التفاصيل في اللوج بس.
        import traceback
        traceback.print_exc()
        print('مقدرتش أسجل القرار في سجل التدقيق، فالقرار ماتحفظش. جرّب تاني.')
        return 2

    news_db['news'] = news
    news_db['version'] = int(news_db.get('version', 0)) + 1
    g.save(g.NEWS_PATH, news_db)

    verb = 'اعتُمد واتنشر' if args.approve else 'اترفض'
    for row in rows:
        print('%s: %s | %s' % (verb, row['itemId'], row['title'][:80]))
    print('القرار مسجّل باسم %s (%s) في %s' % (actor['name'], actor['email'], g.AUDIT_PATH))
    print('الوجهات المتأثرة: %s (صفحات فيسبوك بموافقة صريحة منفصلة)' % ', '.join(g.SITE_DESTINATIONS))
    return 0


if __name__ == '__main__':
    sys.exit(main())
