#!/usr/bin/env python3
"""اختبارات دفع طابور المراجعة للـD1 (scripts/push_review_queue.py)."""
import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import push_review_queue  # noqa: E402


class Handler(BaseHTTPRequestHandler):
    received = []

    def do_POST(self):
        length = int(self.headers.get('content-length') or 0)
        body = self.rfile.read(length)
        Handler.received.append({'path': self.path, 'token': self.headers.get('x-import-token'), 'body': body})
        self.send_response(200)
        self.send_header('content-type', 'application/json')
        self.end_headers()
        self.wfile.write(json.dumps({'ok': True, 'stored': 2}).encode())

    def log_message(self, *a):
        pass


class PushQueueTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.queue = os.path.join(self.tmp.name, 'review.json')
        with open(self.queue, 'w', encoding='utf-8') as f:
            json.dump({'version': 1, 'items': [{'id': 'r1', 'st': 'review'}, {'id': 'r2', 'st': 'returned'}]}, f)
        self.old = (push_review_queue.QUEUE, os.environ.get('MIRSAD_QUEUE_URL'), os.environ.get('MIRSAD_QUEUE_TOKEN'))
        push_review_queue.QUEUE = self.queue
        Handler.received = []

    def tearDown(self):
        push_review_queue.QUEUE = self.old[0]
        for k, v in (('MIRSAD_QUEUE_URL', self.old[1]), ('MIRSAD_QUEUE_TOKEN', self.old[2])):
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_without_secret_it_does_nothing_and_succeeds(self):
        os.environ.pop('MIRSAD_QUEUE_URL', None)
        os.environ.pop('MIRSAD_QUEUE_TOKEN', None)
        self.assertEqual(push_review_queue.main(), 0, 'الاستيراد ما بيفشلش من غير سيكريت')
        self.assertEqual(Handler.received, [], 'مفيش أي طلب اتبعت')

    def test_posts_items_with_token(self):
        server = HTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            os.environ['MIRSAD_QUEUE_URL'] = f'http://127.0.0.1:{server.server_port}'
            os.environ['MIRSAD_QUEUE_TOKEN'] = 'tok'
            self.assertEqual(push_review_queue.main(), 0)
        finally:
            server.shutdown()
        self.assertEqual(len(Handler.received), 1)
        sent = Handler.received[0]
        self.assertEqual(sent['path'], '/api/review-queue')
        self.assertEqual(sent['token'], 'tok')
        body = json.loads(sent['body'].decode('utf-8'))
        self.assertEqual([i['id'] for i in body['items']], ['r1', 'r2'], 'كل عناصر الطابور اتبعتت')

    def test_server_error_does_not_fail_the_import(self):
        os.environ['MIRSAD_QUEUE_URL'] = 'http://127.0.0.1:9'  # مفيش خدمة هنا
        os.environ['MIRSAD_QUEUE_TOKEN'] = 'tok'
        self.assertEqual(push_review_queue.main(), 0, 'فشل الدفع ما بيفشّلش الاستيراد')


if __name__ == '__main__':
    unittest.main(verbosity=2)
