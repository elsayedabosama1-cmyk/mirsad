#!/usr/bin/env python3
"""يحذف بريد الموافق من data/news.json ويحوّله لمرجع مجزّأ (byRef).

الملف ده عام (بيتحط على GitHub Pages)، فممنوع فيه بريد أي شخص. الهوية بتتسجل
كمرجع: أول ١٢ حرف من sha256 للبريد بحروف صغيرة — نفس الصيغة اللي في
review_gate.actor_ref، فسجل التدقيق يقدر يطابق القرار.

بيحوّل: byE → byRef، rbE → rbRef، approval.byE → approval.byRef.
وبيطبع أي بريد لسه موجود في الملف (لو لقى) عشان يتراجع يدويًا.

    python3 scripts/purge_approver_emails.py [path]
"""
import hashlib
import json
import re
import sys
from pathlib import Path

EMAIL_RE = re.compile(r'[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}')


def ref(email):
    e = str(email or '').strip().lower()
    return hashlib.sha256(e.encode('utf-8')).hexdigest()[:12] if e else ''


def convert(item):
    """يحوّل حقول البريد في عنصر واحد. بيرجع True لو اتغيّر حاجة."""
    changed = False
    for old, new in (('byE', 'byRef'), ('rbE', 'rbRef')):
        if old in item:
            e = item.pop(old)
            if e and not item.get(new):
                item[new] = ref(e)
            changed = True
    ap = item.get('approval')
    if isinstance(ap, dict) and 'byE' in ap:
        e = ap.pop('byE')
        if e and not ap.get('byRef'):
            ap['byRef'] = ref(e)
        changed = True
    return changed


def main(path):
    p = Path(path)
    doc = json.loads(p.read_text(encoding='utf-8'))
    items = doc.get('news') or []
    changed = sum(1 for it in items if isinstance(it, dict) and convert(it))
    text = json.dumps(doc, ensure_ascii=False, separators=(',', ':'))
    p.write_text(text, encoding='utf-8')
    left = sorted(set(EMAIL_RE.findall(text)))
    print('items:', len(items))
    print('items_changed:', changed)
    print('emails_left:', len(left))
    for e in left[:20]:
        i = text.find(e)
        print('  context:', text[max(0, i - 60):i + len(e) + 10])
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else 'data/news.json'))
