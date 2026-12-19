#!/usr/bin/env python3
"""اختبارات فصل المسودات عن الملف العام (scripts/split_drafts.py)."""
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import split_drafts  # noqa: E402


class SplitDraftsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        self.news = os.path.join(self.root, 'news.json')
        self.queue = os.path.join(self.root, 'review.json')
        self._old = (split_drafts.NEWS, split_drafts.QUEUE)
        split_drafts.NEWS = self.news
        split_drafts.QUEUE = self.queue

    def tearDown(self):
        split_drafts.NEWS, split_drafts.QUEUE = self._old
        self.tmp.cleanup()

    def write(self, items, extra=None):
        doc = {'version': 1, 'news': items}
        doc.update(extra or {})
        with open(self.news, 'w', encoding='utf-8') as f:
            json.dump(doc, f, ensure_ascii=False)

    def read(self, path):
        with open(path, encoding='utf-8') as f:
            return json.load(f)

    def test_published_only_remains_and_nothing_is_lost(self):
        items = [
            {'id': 'p1', 'st': 'published', 't': 'منشور'},
            {'id': 'r1', 'st': 'review', 't': 'مسودة'},
            {'id': 'r2', 'st': 'returned', 't': 'مرتجع'},
        ]
        self.write(items)
        split_drafts.main()
        news = self.read(self.news)
        queue = self.read(self.queue)
        self.assertEqual([i['id'] for i in news['news']], ['p1'], 'الملف العام يبقى منشور بس')
        self.assertEqual({i['id'] for i in queue['items']}, {'r1', 'r2'}, 'كل غير المنشور اتنقل')
        self.assertEqual(len(queue['items']), 2)
        original = {i['id']: i for i in items}
        for item in queue['items']:
            self.assertEqual(item, original[item['id']], 'العنصر اتنقل بكل حقوله زي ما هو')

    def test_top_level_keys_survive(self):
        self.write([{'id': 'p1', 'st': 'published'}], extra={'log': [{'act': 'x'}], 'tasks': []})
        split_drafts.main()
        news = self.read(self.news)
        self.assertEqual(news['version'], 1)
        self.assertEqual(news['log'], [{'act': 'x'}], 'مفاتيح الملف التانية ما بتتمسحش')
        self.assertIn('tasks', news)

    def test_idempotent(self):
        self.write([{'id': 'p1', 'st': 'published'}, {'id': 'r1', 'st': 'review'}])
        split_drafts.main()
        first_queue = self.read(self.queue)
        first_news = self.read(self.news)
        split_drafts.main()
        self.assertEqual(self.read(self.queue), first_queue, 'تشغيل تاني مش بيغيّر الطابور')
        self.assertEqual(self.read(self.news), first_news, 'تشغيل تاني مش بيغيّر الملف العام')

    def test_queue_accumulates_across_runs(self):
        self.write([{'id': 'r1', 'st': 'review', 't': 'أول'}])
        split_drafts.main()
        self.write([{'id': 'r2', 'st': 'review', 't': 'تاني'}])
        split_drafts.main()
        queue = self.read(self.queue)
        self.assertEqual({i['id'] for i in queue['items']}, {'r1', 'r2'}, 'الطابور بيتجمّع بين التشغيلات')

    def test_same_id_updates_in_place(self):
        self.write([{'id': 'r1', 'st': 'review', 't': 'قديم'}])
        split_drafts.main()
        self.write([{'id': 'r1', 'st': 'review', 't': 'جديد'}])
        split_drafts.main()
        queue = self.read(self.queue)
        self.assertEqual(len(queue['items']), 1, 'مفيش تكرار بنفس المعرّف')
        self.assertEqual(queue['items'][0]['t'], 'جديد', 'الأحدث بيحل محل الأقدم')

    def test_public_file_never_holds_drafts(self):
        self.write([{'id': 'r1', 'st': 'review'}, {'id': 'p1', 'st': 'published'}])
        split_drafts.main()
        text = open(self.news, encoding='utf-8').read()
        self.assertNotIn('"review"', text, 'مفيش أي حالة review في الملف العام')
        self.assertIn('"published"', text)


if __name__ == '__main__':
    unittest.main(verbosity=2)
