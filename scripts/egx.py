#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
egx_indices.py — مصدر أرقام البورصة المصرية الوحيد لمرصد الاقتصادية.

بيسحب EGX30 و EGX70 و EGX100 من خدمة البورصة المصرية الرسمية ويكتبهم في
data/egx.json في ريبو mirsad. مابيكتبش في data/market.json — السوق ليه كاتب
واحد وهو وكيل لقطة السوق، وده بيقرا egx.json وينقل منه.

المصدر: https://www.egx.com.eg/WebService.asmx/getIndexChartData
  (رسمي، مجاني، من غير مفتاح ولا تسجيل. الموقع ورا F5 فمحتاج كوكي جلسة،
   والسكربت بيتعامل معاها.)
فحص متقاطع: TradingView scanner (متأخر ~١٥ دقيقة، للتحقق بس مش للكتابة).

الاستخدام:
  python3 egx_indices.py --print
  python3 egx_indices.py --out data/egx.json
  GITHUB_TOKEN="$(cat <ملف الخزنة>)" python3 egx_indices.py --write

التوكن: من متغير البيئة GITHUB_TOKEN بس. ممنوع يتخزن في السكربت أو في أي ملف
على الساندبوكس. جيبه من الخزنة في نفس التشغيل:
  tools vault write-file --name "GitHub token - mirsad repo"
  GITHUB_TOKEN="$(cat <المسار>)" python3 egx_indices.py --write
  rm -f <المسار>
"""

import argparse
import base64
import datetime as dt
import http.cookiejar
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CAIRO = dt.timezone(dt.timedelta(hours=2))  # مصر مابتعملش توقيت صيفي من ٢٠١٥
OFFICIAL = "https://www.egx.com.eg/WebService.asmx/getIndexChartData"
TV_URL = "https://scanner.tradingview.com/egypt/scan"
REPO = "elsayedabosama1-cmyk/mirsad"
OUT_PATH = "data/egx.json"
SCHEMA = 1

INDICES = [
    ("egx30", "EGX30", "EGX:EGX30", "EGX30"),
    ("egx70", "EGX70_EWI", "EGX:EGX70EWI", "EGX70"),
    ("egx100", "EGX100_EWI", "EGX:EGX100EWI", "EGX100"),
]

AR_DAYS = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
AR_MONTHS = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/138.0.0.0 Safari/537.36")


def now_iso():
    return dt.datetime.now(CAIRO).replace(microsecond=0).isoformat()


def session_label(d):
    return "جلسة %s %d %s %d" % (AR_DAYS[d.weekday()], d.day, AR_MONTHS[d.month - 1], d.year)


def http_get(url, timeout=30, tries=5, referer="https://www.google.com/"):
    jar = http.cookiejar.CookieJar()
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    last = None
    for attempt in range(tries):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": UA,
                "Referer": referer,
                "Accept": "application/json, text/plain, */*",
                "Accept-Language": "en-US,en;q=0.9",
                "Accept-Encoding": "identity",
                "Connection": "close",
                "Cache-Control": "no-cache",
                "Pragma": "no-cache",
            })
            with opener.open(req, timeout=timeout) as r:
                body = r.read().decode("utf-8", "replace")
                if body.strip():
                    return body
                last = "empty body (http %s)" % r.status
        except urllib.error.HTTPError as e:
            last = "http %s: %s" % (e.code, e.read()[:200].decode("utf-8", "replace"))
        except Exception as e:  # noqa: BLE001
            last = "%s: %s" % (type(e).__name__, e)
        time.sleep(min(20, 2 ** (attempt + 1)))
    raise RuntimeError("فشل الطلب %s — %s" % (url, last))


def official_series(index, period):
    q = urllib.parse.urlencode({"index": index, "period": period, "gtk": 0})
    try:
        body = http_get("%s?%s" % (OFFICIAL, q))
    except Exception:  # noqa: BLE001 - جرّب نفس الخدمة على http
        body = http_get("%s?%s" % (OFFICIAL.replace("https://", "http://"), q), tries=3)
    try:
        rows = json.loads(body)
    except ValueError:
        raise RuntimeError("رد مش JSON من خدمة البورصة لـ %s: %r" % (index, body[:200]))
    out = []
    for r in rows:
        try:
            out.append({"t": dt.datetime.fromisoformat(str(r["CDAY"])),
                        "v": float(r["INDEX_VALUE"])})
        except (KeyError, TypeError, ValueError):
            continue
    out.sort(key=lambda x: x["t"])
    return out


def tv_snapshot():
    payload = {
        "symbols": {"tickers": [s for _, _, s, _ in INDICES], "query": {"types": []}},
        "columns": ["name", "close", "change", "update_mode"],
    }
    req = urllib.request.Request(TV_URL, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    out = {}
    for row in data.get("data", []):
        sym, d = row.get("s"), row.get("d") or []
        if len(d) >= 3 and d[1] is not None:
            out[sym] = {"close": float(d[1]),
                        "changePct": float(d[2]) if d[2] is not None else None}
    return out


def build_index(official_name, tv_symbol, label, daily, intraday, tv):
    if not daily:
        raise RuntimeError("%s: سلسلة الأيام فاضية" % official_name)
    last = daily[-1]
    prev = daily[-2] if len(daily) > 1 else None
    last_close, session_date = last["v"], last["t"].date()
    if last_close <= 0:
        raise RuntimeError("%s: قيمة غير منطقية %s" % (official_name, last_close))

    live = False
    value = last_close
    if intraday:
        iv = intraday[-1]["v"]
        if iv > 0 and abs(iv - last_close) > 0.005:
            live = True
            value = iv
            session_date = dt.datetime.now(CAIRO).date()

    # إقفال الجلسة اللي قبل الجلسة المعروضة: لو سلسلة الأيام فيها الجلسة الحالية
    # (بيحصل وسط السوق) يبقى اللي قبلها، وإلا آخر صف هو نفسه الجلسة السابقة.
    if last["t"].date() == session_date:
        base = prev["v"] if prev else None
    else:
        base = last["v"]
    change = round((value - base) / base * 100, 2) if base else None

    curve = [p["v"] for p in intraday] if intraday else [last_close]
    blk = {
        "name": label,
        "value": round(value, 2),
        "changePct": change,
        "prevClose": round(base, 2) if base else None,
        "open": round(curve[0], 2) if curve else None,
        "high": round(max(curve), 2) if curve else None,
        "low": round(min(curve), 2) if curve else None,
        "asOf": session_date.isoformat(),
        "session": session_label(session_date),
        "live": live,
        "readAt": now_iso(),
        "source": "%s?index=%s&period=0&gtk=0" % (OFFICIAL, official_name),
    }
    t = tv.get(tv_symbol)
    if t and t.get("close"):
        diff = abs(t["close"] - blk["value"]) / blk["value"] * 100
        blk["crossCheck"] = {"source": "tradingview", "value": t["close"], "diffPct": round(diff, 2)}
        if diff > 2:
            raise RuntimeError("%s: فرق %.2f%% بين البورصة وTradingView (%s مقابل %s)"
                               % (official_name, diff, blk["value"], t["close"]))
    return blk


def collect(use_tv=True):
    tv = {}
    if use_tv:
        try:
            tv = tv_snapshot()
        except Exception as e:  # noqa: BLE001
            print("تنبيه: TradingView مش متاح (%s) — بنكمل بالمصدر الرسمي" % e, file=sys.stderr)
    blocks, errors, egx30 = {}, [], None
    for key, oname, sym, label in INDICES:
        try:
            daily = official_series(oname, 10)
            intraday = official_series(oname, 0)
            series = [p["v"] for p in daily][-5:]
            if egx30 is None:
                egx30 = series
            elif series == egx30:
                raise RuntimeError("%s بيرجع نفس أرقام EGX30 — الاسم مش مدعوم" % oname)
            blocks[key] = build_index(oname, sym, label, daily, intraday, tv)
        except Exception as e:  # noqa: BLE001
            errors.append("%s: %s" % (oname, e))
        time.sleep(3)
    return blocks, errors


def build_document(blocks):
    first = next(iter(blocks.values()))
    return {
        "schema": SCHEMA,
        "updatedAt": now_iso(),
        "currency": "EGP",
        "source": {
            "name": "البورصة المصرية (خدمة getIndexChartData الرسمية)",
            "url": OFFICIAL,
            "note": "قراءة مباشرة من خدمة البورصة، مع مقارنة TradingView للتأكد. "
                    "أي رقم مش متاح بيتكتب null، ومفيش أرقام مقدّرة.",
        },
        "session": {
            "asOf": first["asOf"],
            "label": first["session"],
            "live": first["live"],
            "state": "open" if first["live"] else "closed",
        },
        "indices": {k: blocks[k] for k in sorted(blocks)},
    }


def github_put(doc, token, path=OUT_PATH):
    api = "https://api.github.com/repos/%s/contents/%s" % (REPO, path)
    hdrs = {"Authorization": "Bearer " + token, "User-Agent": UA,
            "Accept": "application/vnd.github+json"}
    sha = None
    try:
        req = urllib.request.Request(api + "?ref=main", headers=hdrs)
        with urllib.request.urlopen(req, timeout=30) as r:
            sha = json.loads(r.read().decode()).get("sha")
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    body = json.dumps(doc, ensure_ascii=False, indent=2).encode("utf-8")
    payload = {"message": "تحديث مؤشرات البورصة EGX30/EGX70/EGX100",
               "content": base64.b64encode(body).decode(), "branch": "main"}
    if sha:
        payload["sha"] = sha
    req = urllib.request.Request(api, data=json.dumps(payload).encode(), headers=hdrs, method="PUT")
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode())["commit"]["sha"]


def same_reading(a, b):
    """هل نفس الأرقام؟ (بيتجاهل updatedAt/readAt عشان الـAction مايكومتش كل مرة)"""
    def key(d):
        idx = d.get("indices") or {}
        rows = tuple(sorted((k, v.get("value"), v.get("changePct"), v.get("asOf"), v.get("live"))
                            for k, v in idx.items()))
        session = d.get("session") or {}
        return rows, session.get("asOf"), session.get("state")
    return key(a) == key(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=None, help="اكتب الملف في المسار ده (مثلاً data/egx.json)")
    ap.add_argument("--print", dest="show", action="store_true")
    ap.add_argument("--write", action="store_true", help="كوميت data/egx.json على mirsad")
    ap.add_argument("--no-tv", action="store_true")
    ap.add_argument("--only-if-changed", action="store_true",
                    help="متكتبش الملف لو الأرقام زي اللي موجودة")
    args = ap.parse_args()

    blocks, errors = collect(use_tv=not args.no_tv)
    if errors:
        print("أخطاء في السحب: " + " | ".join(errors), file=sys.stderr)
    missing = [k for k, _, _, _ in INDICES if k not in blocks]
    if missing:
        print("ناقص: %s — مفيش كتابة خالص (الملف مايتكتبش ببيانات جزئية)."
              % ", ".join(missing), file=sys.stderr)
        return 2

    doc = build_document(blocks)
    if args.show or not (args.out or args.write):
        print(json.dumps(doc, ensure_ascii=False, indent=2))
    if args.out:
        if args.only_if_changed and os.path.exists(args.out):
            try:
                with open(args.out, encoding="utf-8") as f:
                    old = json.load(f)
            except Exception:  # noqa: BLE001
                old = None
            if old and same_reading(old, doc):
                print("مفيش تغيير في الأرقام — الملف زي ما هو", file=sys.stderr)
                return 0
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(doc, f, ensure_ascii=False, indent=2)
        print("اتكتب: %s" % args.out, file=sys.stderr)
    if args.write:
        token = os.environ.get("GITHUB_TOKEN", "").strip()
        if not token:
            print("GITHUB_TOKEN مش في البيئة — مفيش كتابة.", file=sys.stderr)
            return 3
        print("اتكوميت: %s" % github_put(doc, token), file=sys.stderr)
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())

