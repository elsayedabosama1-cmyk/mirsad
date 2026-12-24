#!/usr/bin/env python3
"""يضيف موافقًا معتمدًا لقائمة data/approvers.json — بالمرجع المجزّأ، من غير بريد.

بيتكتب مرة واحدة على جهاز المالك:

    python3 scripts/add_approver.py --email editor@example.com --name "رئيس التحرير" --role editor_in_chief
    python3 scripts/add_approver.py --list

الملف الناتج فيه ref = أول ١٢ حرف من sha256 للبريد (نفس صيغة review_gate.actor_ref)،
فمافيش أي بريد في الريبو العام. بعد كده approve_publish.py بيرفض أي إيميل مش في
القائمة، وبياخد الدور من القائمة مش من سطر الأوامر.
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import review_gate as g

ROLES = g.APPROVER_ROLES


def main(argv=None):
    p = argparse.ArgumentParser(description='إدارة قائمة الموافقين المعتمدين')
    p.add_argument('--email', help='بريد الموافق (بيتحول لمرجع ومش بيتخزن)')
    p.add_argument('--name', help='اسم الموافق كما يظهر في سجل التدقيق')
    p.add_argument('--role', help='الدور: ' + ' / '.join(ROLES.values()))
    p.add_argument('--list', action='store_true', help='اعرض القائمة الحالية')
    p.add_argument('--path', default=g.APPROVERS_PATH, help='مسار الملف (افتراضي data/approvers.json)')
    args = p.parse_args(argv)

    rows = g.load_approvers(args.path) or []
    if args.list:
        if not rows:
            print('القائمة فاضية أو الملف مش موجود: ' + args.path)
            return 0
        for r in rows:
            print('- %s | %s | %s' % (r.get('ref', ''), r.get('name', ''), r.get('role', '')))
        return 0

    if not (args.email and args.name and args.role):
        p.error('محتاج --email و--name و--role (أو --list)')
    if args.role not in ROLES:
        print('الدور لازم يكون واحد من: ' + ' / '.join(ROLES.values()))
        return 2

    ref = g.actor_ref(args.email)
    rows = [r for r in rows if str(r.get('ref') or '') != ref]
    rows.append({'ref': ref, 'name': args.name.strip(), 'role': args.role})
    folder = os.path.dirname(args.path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(args.path, 'w', encoding='utf-8') as f:
        json.dump({'version': 1, 'approvers': rows}, f, ensure_ascii=False, indent=1)
    print('اتضاف: %s | %s | %s' % (ref, args.name.strip(), args.role))
    print('الملف: ' + args.path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
