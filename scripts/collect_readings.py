#!/usr/bin/env python3
"""جامع قراءات الأسعار — يكتب صفوف القراءة اللي الموقع بيقرا منها.

قواعد الأرقام (قرار المالك، ٢١ ديسمبر):
- عيار ٢٤ هو الرقم السوقي الوحيد المقروء من دهب اليوم، بوقت المصدر.
- باقي العيارات = عيار ٢٤ × النقاء، ومكتوب عليها «محسوبة من عيار ٢٤» ومش سعر سوق مستقل.
- جنيه الذهب = ٨ جرام × عيار ٢١ (مش ٢٤).
- جولد بيليون تحقق تحذيري بس.
- أي تقدير محوّل من spot × الدولار مرفوض ومش بيتكتب.
"""
import json
import os
import sqlite3
import sys
import urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (compatible; Mirsad/1.0)"
PURITY = {"24": 1.0, "22": 0.916, "21": 0.875, "18": 0.75, "14": 0.585}


def get_json(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


SCHEMA = """
CREATE TABLE IF NOT EXISTS readings (
  instrument_id TEXT NOT NULL,
  observed_at   TEXT NOT NULL,
  value         REAL NOT NULL,
  unit          TEXT NOT NULL,
  source_id     TEXT NOT NULL,
  source_kind   TEXT NOT NULL,   -- market | check | spot | official
  reliability   TEXT NOT NULL,   -- quoted | derived
  note          TEXT,
  fetched_at    TEXT NOT NULL,
  PRIMARY KEY (instrument_id, observed_at, source_id)
);
CREATE INDEX IF NOT EXISTS idx_readings_instrument ON readings (instrument_id, observed_at DESC);
"""


def collect():
    rows, errors = [], []

    # ١) دهب اليوم — عيار ٢٤ سوقي + الأونصة بالجنيه
    base24 = None
    base_time = None
    try:
        d = get_json("https://dahabalyoum.com/wp-json/pm/v1/prices/current?country=EG")
        gold = (d.get("data") or {}).get("gold") or {}
        for r in gold.get("rows") or []:
            key = str(r.get("key"))
            if r.get("is_fallback"):
                continue
            observed = r.get("timestamp_utc") or r.get("updated_at")
            if key == "24":
                base24 = float(r["sell"])
                base_time = observed
                rows.append(dict(instrument_id="GOLD24K-EGP", observed_at=observed,
                                 value=base24, unit="EGP", source_id="dahabalyoum-api",
                                 source_kind="market", reliability="quoted",
                                 note="سعر السوق المقروء — البيع للعميل"))
            elif key == "ounce":
                rows.append(dict(instrument_id="XAU-EGP-OZ", observed_at=observed,
                                 value=float(r["sell"]), unit="EGP",
                                 source_id="dahabalyoum-api", source_kind="market",
                                 reliability="quoted", note="أونصة الذهب بالجنيه"))
    except Exception as e:
        errors.append(f"dahab: {e}")

    # ٢) باقي العيارات = ٢٤ × النقاء
    if base24 is not None:
        for karat, purity in PURITY.items():
            if karat == "24":
                continue
            rows.append(dict(instrument_id=f"GOLD{karat}K-EGP", observed_at=base_time,
                             value=round(base24 * purity, 2), unit="EGP",
                             source_id="dahabalyoum-api", source_kind="market",
                             reliability="derived",
                             note=f"محسوبة من عيار ٢٤ × النقاء {purity}"))
        rows.append(dict(instrument_id="GOLDPOUND-EGP", observed_at=base_time,
                         value=round(base24 * PURITY["21"] * 8, 2), unit="EGP",
                         source_id="dahabalyoum-api", source_kind="market",
                         reliability="derived",
                         note="٨ جرام × عيار ٢١ (محسوبة من عيار ٢٤)"))

    # ٣) جولد بيليون — تحقق تحذيري
    try:
        for r in get_json("https://goldbullioneg.com/wp-json/gbs/prices"):
            desc = (r.get("description") or "").strip()
            if desc.startswith("عيار 24"):
                rows.append(dict(instrument_id="BULLION24K-EGP", observed_at=now_utc(),
                                 value=float(r["askValue"]), unit="EGP",
                                 source_id="goldbullioneg", source_kind="check",
                                 reliability="quoted",
                                 note="تحقق تحذيري — مش مصدر العرض"))
                break
    except Exception as e:
        errors.append(f"bullion: {e}")

    # ٤) العملات مقابل الجنيه — من خدمة الأسعار بتاعتنا (رسمي يومي، بيتجاب من السيرفر عشان CORS)
    try:
        d = get_json("https://mersad-api.elsayedabosama4.workers.dev/v1/prices/latest")
        for p in d.get("prices") or []:
            iid = p.get("instrumentId") or ""
            if iid.endswith("-EGP") and len(iid) == 7 and p.get("available"):
                rows.append(dict(instrument_id=iid, observed_at=p.get("observedAt"),
                                 value=float(p["value"]), unit="EGP",
                                 source_id=p.get("sourceId") or "mersad-api",
                                 source_kind="official", reliability="quoted",
                                 note=f"سعر رسمي — {p.get('providerName') or ''}".strip()))
    except Exception as e:
        errors.append(f"mersad-api fx: {e}")

    # ٥) الأونصة والفضة عالميًا
    for sym, inst in (("XAU", "XAU-USD-OZ"), ("XAG", "XAG-USD-OZ")):
        try:
            d = get_json(f"https://api.gold-api.com/price/{sym}")
            rows.append(dict(instrument_id=inst, observed_at=d.get("updatedAt"),
                             value=float(d["price"]), unit="USD", source_id="gold-api",
                             source_kind="spot", reliability="quoted", note=""))
        except Exception as e:
            errors.append(f"gold-api {sym}: {e}")

    return rows, errors


def store(db_path, rows):
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    fetched = now_utc()
    for r in rows:
        con.execute(
            """INSERT INTO readings (instrument_id, observed_at, value, unit, source_id,
                                     source_kind, reliability, note, fetched_at)
               VALUES (?,?,?,?,?,?,?,?,?)
               ON CONFLICT(instrument_id, observed_at, source_id) DO UPDATE SET
                 value=excluded.value, note=excluded.note, fetched_at=excluded.fetched_at""",
            (r["instrument_id"], r["observed_at"], r["value"], r["unit"], r["source_id"],
             r["source_kind"], r["reliability"], r["note"], fetched))
    con.commit()
    return con


def latest(con):
    """آخر قراءة لكل أداة + تحقق جولد بيليون مقارنة بعيار ٢٤."""
    out = {}
    for inst, obs, val, unit, src, kind, rel, note in con.execute(
            """SELECT instrument_id, observed_at, value, unit, source_id, source_kind,
                      reliability, note
               FROM readings r
               WHERE observed_at = (SELECT MAX(observed_at) FROM readings
                                    WHERE instrument_id = r.instrument_id)
               ORDER BY instrument_id"""):
        out[inst] = dict(instrument_id=inst, observed_at=obs, value=val, unit=unit,
                         source_id=src, source_kind=kind, reliability=rel, note=note)
    return out


def build_doc(con, errors):
    lat = latest(con)
    main24 = lat.get("GOLD24K-EGP")
    check = lat.get("BULLION24K-EGP")
    warning = None
    if main24 and check:
        diff = check["value"] - main24["value"]
        pct = diff / main24["value"] * 100 if main24["value"] else 0
        warning = dict(diff=round(diff, 2), pct=round(pct, 2),
                       over_limit=abs(diff) > 25 or abs(pct) > 1)
    total = con.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
    return {
        "generated_at": now_utc(),
        "source_of_truth": "dahabalyoum-api (عيار ٢٤) — الباقي محسوب من النقاء",
        "rows_total": total,
        "latest": sorted(lat.values(), key=lambda r: r["instrument_id"]),
        "check": warning,
        "errors": errors,
    }


def main():
    db = sys.argv[1] if len(sys.argv) > 1 else "/tmp/readings.db"
    out_path = sys.argv[2] if len(sys.argv) > 2 else "data/gold-readings.json"
    rows, errors = collect()
    con = store(db, rows)
    doc = build_doc(con, errors)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    print(f"stored {len(rows)} rows | total in db: {doc['rows_total']} | errors: {len(errors)}")
    for r in doc["latest"]:
        print(f"  {r['instrument_id']:<16} {r['value']:>12} {r['unit']:<4} "
              f"{r['observed_at']:<22} {r['source_id']:<18} {r['reliability']:<8} {r['note'][:38]}")
    if doc["check"]:
        c = doc["check"]
        print(f"  تحقق جولد بيليون: فرق {c['diff']} جنيه ({c['pct']}%) — "
              f"{'فوق الحد' if c['over_limit'] else 'داخل الحد'}")
    for e in errors:
        print("  ERR", e)


if __name__ == "__main__":
    main()
