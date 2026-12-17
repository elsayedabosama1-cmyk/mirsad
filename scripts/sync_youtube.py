#!/usr/bin/env python3
"""Refresh the site-only video listing from the public YouTube Atom feed."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import re
import tempfile
from urllib.request import urlopen
import xml.etree.ElementTree as ET

CHANNEL_ID = 'UC_AaGEyOmpe8bmDF1iQDRkg'
CHANNEL_URL = 'https://www.youtube.com/@mirsad.economy'
FEED_URL = f'https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}'
ATOM = '{http://www.w3.org/2005/Atom}'
YT = '{http://www.youtube.com/xml/schemas/2015}'
VIDEO_ID = re.compile(r'[A-Za-z0-9_-]{11}')
MAX_BYTES = 1_000_000


def refresh(xml, prior):
    root = ET.fromstring(xml)
    if root.tag != ATOM + 'feed' or root.findtext(YT + 'channelId') not in (CHANNEL_ID, CHANNEL_ID[2:]):
        raise ValueError('Unexpected YouTube feed or channel')
    incoming = {}
    for entry in root.findall(ATOM + 'entry'):
        vid = entry.findtext(YT + 'videoId', '')
        title = entry.findtext(ATOM + 'title', '').strip()
        stamp = entry.findtext(ATOM + 'published', '')
        if entry.findtext(YT + 'channelId') != CHANNEL_ID or not VIDEO_ID.fullmatch(vid) or not title or not stamp:
            raise ValueError('Malformed video entry; leaving archive untouched')
        at = datetime.fromisoformat(stamp.replace('Z', '+00:00'))
        if at.utcoffset() is None:
            raise ValueError('Unqualified publication time')
        incoming[vid] = {'id': vid, 't': title, 'at': int(at.timestamp() * 1000)}
    if not incoming:
        raise ValueError('Empty YouTube feed; leaving archive untouched')
    archive = {v['id']: v for v in prior['videos']}
    archive.update(incoming)
    return {**prior, 'channel': 'مرصد الاقتصادية', 'url': CHANNEL_URL,
            'videos': sorted(archive.values(), key=lambda v: (-v['at'], v['id']))}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=Path('data/videos.json'))
    parser.add_argument('--feed-file', type=Path, help='Use a local Atom fixture for testing')
    args = parser.parse_args()
    prior = json.loads(args.out.read_text(encoding='utf-8'))
    if args.feed_file:
        xml = args.feed_file.read_bytes()
    else:
        with urlopen(FEED_URL, timeout=20) as response:
            xml = response.read(MAX_BYTES + 1)
    if len(xml) > MAX_BYTES:
        raise ValueError('YouTube feed exceeds size limit')
    new = refresh(xml, prior)
    if new == prior:
        print(f'No changes; {len(new["videos"])} archived video(s)')
        return
    with tempfile.NamedTemporaryFile(dir=args.out.parent, delete=False, mode='w', encoding='utf-8') as tmp:
        try:
            tmp.write(json.dumps(new, ensure_ascii=False, indent=2) + '\n')
            tmp.close()
            Path(tmp.name).replace(args.out)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    print(f'{len(prior["videos"])} -> {len(new["videos"])} archived video(s)')


if __name__ == '__main__':
    main()
