#!/usr/bin/env python3
"""اختبارات نشر الطابور المجدول، تعمل داخل مجلد مؤقت ومن دون شبكة."""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().with_name('publish_scheduled.py')


class PublishScheduledTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='mirsad-schedule-test-'))
        (self.root / 'data').mkdir()
        self.sched_path = self.root / 'data' / 'scheduled.json'
        self.news_path = self.root / 'data' / 'news.json'
        self.now = int(time.time() * 1000) - 1_000
        self.item = {'at': self.now, 't': 'خبر اختبار مجدول', 'b': 'تفاصيل الخبر',
                     'cat': 'أخبار مصر', 'srcUrl': 'https://example.test/story/1'}
        self.write_json(self.sched_path, {'items': [dict(self.item)]})
        self.write_json(self.news_path, {'version': 1, 'news': []})

    @staticmethod
    def write_json(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def read_json(self, path):
        return json.loads(path.read_text(encoding='utf-8'))

    def run_script(self):
        return subprocess.run([sys.executable, str(SCRIPT)], cwd=self.root,
                              capture_output=True, text=True)

    def test_due_item_publishes_once_and_rerun_is_idempotent(self):
        first = self.run_script()
        self.assertEqual(first.returncode, 0, first.stderr)
        news = self.read_json(self.news_path)
        sched = self.read_json(self.sched_path)
        self.assertEqual(len(news['news']), 1)
        self.assertEqual(news['news'][0]['st'], 'published')
        self.assertEqual(sched['items'][0]['status'], 'published')
        stable_id = sched['items'][0]['id']
        self.assertEqual(news['news'][0]['id'], stable_id)
        self.assertEqual(news['version'], 2)

        second = self.run_script()
        self.assertEqual(second.returncode, 0, second.stderr)
        news2 = self.read_json(self.news_path)
        self.assertEqual(len(news2['news']), 1)
        self.assertEqual(news2['version'], 2)

    def test_recovers_when_news_was_written_before_schedule_status(self):
        stable_id = 'stable-item-001'
        item = dict(self.item, id=stable_id)
        self.write_json(self.sched_path, {'items': [item]})
        self.write_json(self.news_path, {'version': 2, 'news': [{
            'id': stable_id, 't': item['t'], 'srcUrl': item['srcUrl'],
            'st': 'published', 'at': self.now
        }]})
        proc = self.run_script()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(self.read_json(self.news_path)['news']), 1)
        sched_item = self.read_json(self.sched_path)['items'][0]
        self.assertEqual(sched_item['status'], 'published')
        self.assertEqual(sched_item['id'], stable_id)

    def test_existing_id_for_different_story_is_blocked_not_duplicated(self):
        item = dict(self.item, id='occupied-id')
        self.write_json(self.sched_path, {'items': [item]})
        self.write_json(self.news_path, {'version': 4, 'news': [{
            'id': 'occupied-id', 't': 'عنوان مختلف', 'srcUrl': 'https://example.test/other',
            'st': 'published', 'at': self.now
        }]})
        proc = self.run_script()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        news = self.read_json(self.news_path)
        scheduled = self.read_json(self.sched_path)['items'][0]
        self.assertEqual(len(news['news']), 1)
        self.assertEqual(scheduled['status'], 'blocked')
        self.assertIn('معرّف الخبر مستخدم', scheduled['reason'])

    def test_future_item_stays_queued_and_missing_fields_are_blocked(self):
        future = dict(self.item, at=self.now + 86_400_000, t='خبر لاحق')
        missing = {'at': self.now, 't': 'خبر ناقص'}
        self.write_json(self.sched_path, {'items': [future, missing]})
        proc = self.run_script()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        items = self.read_json(self.sched_path)['items']
        self.assertEqual(items[0].get('status', 'queued'), 'queued')
        self.assertEqual(items[1]['status'], 'blocked')
        self.assertEqual(len(self.read_json(self.news_path)['news']), 0)

    def test_paused_queue_does_not_change_files(self):
        original = {'paused': True, 'items': [dict(self.item)]}
        self.write_json(self.sched_path, original)
        before_news = self.news_path.read_text(encoding='utf-8')
        proc = self.run_script()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.read_json(self.sched_path), original)
        self.assertEqual(self.news_path.read_text(encoding='utf-8'), before_news)


if __name__ == '__main__':
    unittest.main()
