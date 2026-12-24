#!/usr/bin/env python3
"""ينشر تحديث أسعار الذهب على الموقع كخبر، بأرقام مقروءة من المصدر وقت النشر.

القاعدة: الرقم اللي بيتكتب هو اللي المصدر رجّعه في لحظة النشر، مش رقم مكتوب بالإيد.
لو الرقم المتوقع (من الـworkflow input) اختلف عن قراءة المصدر بأكتر من 2 جنيه، السكربت
بيفشل من غير أي كتابة — عشان مايتنشرش رقم مش مطابق للمصدر.
"""
import json
import os
import random
import sys
import time
import urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (compatible; MirsadBot/1.0; +https://elsayedabosama1-cmyk.github.io/mirsad-news/)"
NEWS = "data/news.json"
BULLION = "https://goldbullioneg.com/wp-json/gbs/prices"
BULLION_PAGE = "https://goldbullioneg.com/gold-prices/"
SPOT = "https://api.gold-api.com/price/XAU"
TOLERANCE = 2.0


def get_json(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def bullion():
    out = {}
    for r in get_json(BULLION):
        desc = (r.get("description") or "").strip()
        for k in ("24", "22", "21", "18", "14"):
            if desc.startswith("عيار " + k):
                out[k] = {"ask": r.get("askValue"), "bid": r.get("bidValue"),
                          "change": r.get("changeValue"), "pct": r.get("percentage"),
                          "up": r.get("isUp")}
    return out


def main():
    expected = json.loads(os.environ.get("EXPECTED_JSON") or "{}")
    b = bullion()
    missing = [k for k in ("24", "22", "21", "18", "14") if k not in b]
    if missing:
        sys.exit("::error::ناقص عيارات من المصدر: " + ",".join(missing))
    for k, v in expected.items():
        got = b.get(k, {}).get("ask")
        if got is None or abs(float(got) - float(v)) > TOLERANCE:
            sys.exit(f"::error::عيار {k}: المتوقع {v} والمصدر {got} — مفيش نشر")

    try:
        spot = get_json(SPOT).get("price")
    except Exception:
        spot = None

    now = datetime.now(timezone.utc)
    cairo = now.astimezone()  # توقيت الـrunner UTC؛ الوقت المعروض بتوقيت القاهرة في النص
    k21 = b["21"]["ask"]
    pct = b["21"].get("pct")
    pound = int(round(float(k21) * 8))

    drop = "يهبط" if not b["21"].get("up") else "يرتفع"
    pct_txt = f"{abs(float(pct)):.1f}%" if pct is not None else ""
    title = f"الذهب {drop} {pct_txt} في مصر.. عيار 21 يسجل {int(k21):,} جنيهًا"

    body = (
        f"سجّل الذهب في السوق المصري {int(b['21']['ask']):,} جنيهًا لعيار 21، "
        f"و{int(b['24']['ask']):,} جنيهًا لعيار 24، و{int(b['18']['ask']):,} جنيهًا لعيار 18، "
        f"و{int(b['14']['ask']):,} جنيهًا لعيار 14، و{int(b['22']['ask']):,} جنيهًا لعيار 22.\n"
        f"وجاء التغير بنسبة {pct_txt} عن افتتاح تعاملات اليوم، وفق بيانات جولد بيليون.\n"
        f"والجنيه الذهب يُحسب 8 جرامات من عيار 21 = {pound:,} جنيهًا (رقم محسوب وليس سعرًا متداولًا).\n"
        + (f"وسجلت الأونصة عالميًا {spot:,.0f} دولارًا.\n" if spot else "")
        + "الأسعار المذكورة دون مصنعية، وتتغير على مدار اليوم بحسب حركة السوق."
    )

    doc = json.load(open(NEWS, encoding="utf-8"))
    items = doc["news"] if isinstance(doc, dict) and isinstance(doc.get("news"), list) else doc
    item_id = "%013x" % random.getrandbits(52)
    item = {
        "id": item_id, "t": title, "b": body, "cat": "أسعار الذهب",
        "src": "جولد بيليون", "srcUrl": BULLION_PAGE, "au": "", "gov": "", "kw": "الذهب,أسعار الذهب,عيار 21",
        "vid": "", "note": "", "brand": "", "an": None, "img": "", "imgs": [], "byRef": "",
        "rn": "", "at": int(time.time() * 1000), "later": 0, "fb": [], "origin": "manual",
        "sourceId": "", "mode": "now", "imported": int(time.time() * 1000),
        "st": "published", "by": "مِرصد", "auto": 0, "autoPublished": 0,
    }
    items.insert(0, item)
    json.dump(doc, open(NEWS, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print(f"published {item_id} | {title}")
    print(f"24={b['24']['ask']} 22={b['22']['ask']} 21={b['21']['ask']} 18={b['18']['ask']} 14={b['14']['ask']} | spot={spot}")
    with open("/tmp/published_id.txt", "w") as f:
        f.write(item_id)


if __name__ == "__main__":
    main()
