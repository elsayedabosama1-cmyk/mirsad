#!/usr/bin/env python3
"""يضيف سطر لنص خبر موجود في data/news.json (بالـid) — بيتخطى لو السطر موجود أصلًا."""
import json
import os
import sys

NOTE_ID = (os.environ.get("NOTE_ID") or "").strip()
ADD = (os.environ.get("ADD_TEXT") or "").strip()
if not NOTE_ID or not ADD:
    sys.exit("::error::NOTE_ID و ADD_TEXT مطلوبين")

doc = json.load(open("data/news.json", encoding="utf-8"))
items = doc.get("news") if isinstance(doc, dict) else doc
hit = [x for x in items if str(x.get("id")) == NOTE_ID]
if not hit:
    sys.exit(f"::error::مفيش خبر بالـid {NOTE_ID}")
it = hit[0]
body = it.get("b") or ""
if ADD in body:
    print("السطر موجود بالفعل — مفيش تغيير")
    sys.exit(0)
it["b"] = body.rstrip() + "\n" + ADD
json.dump(doc, open("data/news.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
print(f"patched {NOTE_ID} | len {len(it['b'])}")
