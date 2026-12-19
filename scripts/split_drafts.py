#!/usr/bin/env python3
"""يفصل المسودات عن الملف العام.

data/news.json ملف عام على GitHub Pages، فأي عنصر بحالة غير published كان بيتكشف
لأي زائر مع مصدره ورابطه. السكربت ده بيحوّل العناصر غير المنشورة إلى
data/review.json (مستبعد في .gitignore، ومش بيتنشر) وبيسيب في الملف العام
العناصر المنشورة بس.

آمن للتكرار: تشغيله على ملف فيه منشور بس مش بيغيّر أي حاجة، والطابور بيتجمّع
بالـid من غير تكرار.
"""
import json
import os
import sys

NEWS = os.environ.get('MIRSAD_NEWS_PATH', 'data/news.json')
QUEUE = os.environ.get('MIRSAD_REVIEW_QUEUE', 'data/review.json')
PUBLISHED = 'published'


def split(doc):
    """(المنشور، غير المنشور) من مستند news.json."""
    items = doc.get('news') if isinstance(doc, dict) and isinstance(doc.get('news'), list) else doc
    if not isinstance(items, list):
        raise ValueError('news.json مش بالشكل المتوقع: مفيش قائمة أخبار')
    pub = [i for i in items if isinstance(i, dict) and i.get('st') == PUBLISHED]
    held = [i for i in items if not (isinstance(i, dict) and i.get('st') == PUBLISHED)]
    return pub, held


def load_queue(path):
    try:
        with open(path, encoding='utf-8') as f:
            q = json.load(f)
        if isinstance(q, dict) and isinstance(q.get('items'), list):
            return q
    except Exception:
        pass
    return {'version': 1, 'items': []}


def merge(queue, held):
    """يضيف عناصر الطابور بالـid: العنصر الأحدث بيحل محل الأقدم بنفس المعرّف."""
    by_id = {}
    for item in queue.get('items') or []:
        if isinstance(item, dict) and item.get('id') is not None:
            by_id[str(item['id'])] = item
    for item in held:
        if isinstance(item, dict) and item.get('id') is not None:
            by_id[str(item['id'])] = item
    queue['items'] = list(by_id.values())
    return queue


def write_json(path, data, indent=None):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=indent,
                  separators=None if indent else (',', ':'))
        f.write('\n')
    os.replace(tmp, path)


def main():
    with open(NEWS, encoding='utf-8') as f:
        doc = json.load(f)
    pub, held = split(doc)
    if held:
        queue = merge(load_queue(QUEUE), held)
        write_json(QUEUE, queue, indent=1)
    if isinstance(doc, dict):
        doc['news'] = pub
        write_json(NEWS, doc)
    else:
        write_json(NEWS, pub)
    total = len(load_queue(QUEUE)['items'])
    print('منشور في الملف العام:', len(pub), '| اتحوّل للطابور:', len(held), '| إجمالي الطابور:', total)
    return 0


if __name__ == '__main__':
    sys.exit(main())
