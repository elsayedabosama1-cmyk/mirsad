#!/usr/bin/env python3
"""جامع قراءات الأسعار — يكتب صفوف القراءة اللي الموقع بيقرا منها.

قواعد الأرقام (قرار المالك، ٢١ ديسمبر — بعد ما اتأكد إن دهب اليوم بيفضل واقف على
سناب شوت قديم ساعة وأكتر، بينما جولد بيليون بيتحرك):
- جولد بيليون هو مصدر السوق الأساسي: بيعرض العيارات ٢٤/٢٢/٢١/١٨/١٤ بسعر السوق
  ونوقّع كل صف «مقروء» بوقت الرصد (لحظة السحب — الـAPI مابيبعتش وقت).
- دهب اليوم مصدر تحقق: بنقارن عيار ٢٤ بتاعه ببتاع جولد بيليون ونطلع فرق.
- لو جولد بيليون وقع، بنرجع لدهب اليوم: عيار ٢٤ مقروء والباقي محسوب من النقاء.
- جنيه الذهب = ٨ جرام × عيار ٢١ (مش ٢٤) — محسوب ومكتوب عليه كده.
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
KARATS = ("24", "22", "21", "18", "14")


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


def bullion_karats():
    """جولد بيليون: كل العيارات بسعر السوق. بيرجع dict عيار -> askValue."""
    out = {}
    for r in get_json("https://goldbullioneg.com/wp-json/gbs/prices"):
        if r.get("is_hidden"):
            continue
        desc = (r.get("description") or "").strip()
        for k in KARATS:
            if desc == "عيار " + k:
                v = r.get("askValue")
                if v not in (None, ""):
                    out[k] = float(v)
    return out


def dahab_24():
    """دهب اليوم: عيار ٢٤ (سوقي) + الأونصة بالجنيه، بوقت المصدر."""
    d = get_json("https://dahabalyoum.com/wp-json/pm/v1/prices/current?country=EG")
    gold = (d.get("data") or {}).get("gold") or {}
    k24 = ounce = None
    t24 = tou = None
    for r in gold.get("rows") or []:
        if r.get("is_fallback"):
            continue
        key = str(r.get("key"))
        observed = r.get("timestamp_utc") or r.get("updated_at")
        if key == "24":
            k24, t24 = float(r["sell"]), observed
        elif key == "ounce":
            ounce, tou = float(r["sell"]), observed
    return k24, t24, ounce, tou


def collect():
    rows, errors = [], []
    fetched = now_utc()

    # ١) المصدر الأساسي: جولد بيليون
    bull = {}
    try:
        bull = bullion_karats()
    except Exception as e:
        errors.append(f"bullion: {e}")
    missing = [k for k in KARATS if k not in bull]

    if not missing:
        for k in KARATS:
            rows.append(dict(instrument_id=f"GOLD{k}K-EGP", observed_at=fetched,
                             value=bull[k], unit="EGP", source_id="goldbullioneg",
                             source_kind="market", reliability="quoted",
                             note="سعر السوق — جولد بيليون، وقت الرصد"))
        base21 = bull["21"]
    else:
        # ٢) احتياطي: دهب اليوم — عيار ٢٤ مقروء والباقي محسوب
        errors.append("bullion ناقص عيارات: " + ",".join(missing))
        try:
            k24, t24, ounce, tou = dahab_24()
            if k24 is None:
                raise ValueError("مفيش عيار ٢٤ في رد دهب اليوم")
            rows.append(dict(instrument_id="GOLD24K-EGP", observed_at=t24,
                             value=k24, unit="EGP", source_id="dahabalyoum-api",
                             source_kind="market", reliability="quoted",
                             note="سعر السوق المقروء (احتياطي) — البيع للعميل"))
            for k in KARATS:
                if k == "24":
                    continue
                rows.append(dict(instrument_id=f"GOLD{k}K-EGP", observed_at=t24,
                                 value=round(k24 * PURITY[k], 2), unit="EGP",
                                 source_id="dahabalyoum-api", source_kind="market",
                                 reliability="derived",
                                 note=f"محسوبة من عيار ٢٤ × النقاء {PURITY[k]}"))
            base21 = round(k24 * PURITY["21"], 2)
            if ounce:
                rows.append(dict(instrument_id="XAU-EGP-OZ", observed_at=tou,
                                 value=ounce, unit="EGP", source_id="dahabalyoum-api",
                                 source_kind="market", reliability="quoted",
                                 note="أونصة الذهب بالجنيه"))
        except Exception as e:
            errors.append(f"dahab: {e}")
            base21 = None

    # ٣) جنيه الذهب = ٨ جرام × عيار ٢١
    if base21 is not None:
        rows.append(dict(instrument_id="GOLDPOUND-EGP", observed_at=fetched,
                         value=round(base21 * 8, 2), unit="EGP",
                         source_id="goldbullioneg" if not missing else "dahabalyoum-api",
                         source_kind="market", reliability="derived",
                         note="٨ جرام × عيار ٢١ (محسوب)"))

    # ٤) تحقق: عيار ٢٤ عند دهب اليوم مقابل جولد بيليون
    if not missing:
        try:
            k24d, t24d, ounce, tou = dahab_24()
            if k24d is not None:
                rows.append(dict(instrument_id="DAHAB24K-EGP", observed_at=t24d or fetched,
                                 value=k24d, unit="EGP", source_id="dahabalyoum-api",
                                 source_kind="check", reliability="quoted",
                                 note="تحقق — دهب اليوم"))
            if ounce:
                rows.append(dict(instrument_id="XAU-EGP-OZ", observed_at=tou or fetched,
                                 value=ounce, unit="EGP", source_id="dahabalyoum-api",
                                 source_kind="market", reliability="quoted",
                                 note="أونصة الذهب بالجنيه"))
        except Exception as e:
            errors.append(f"dahab check: {e}")

    # ٥) العملات مقابل الجنيه — رسمي يومي من خدمة الأسعار بتاعتنا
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

    # ٦) الأونصة والفضة عالميًا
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
    check24 = lat.get("DAHAB24K-EGP") or lat.get("BULLION24K-EGP")
    warning = None
    if main24 and check24:
        diff = check24["value"] - main24["value"]
        pct = diff / main24["value"] * 100 if main24["value"] else 0
        warning = dict(diff=round(diff, 2), pct=round(pct, 2),
                       label=("تحقق دهب اليوم" if check24["source_id"] == "dahabalyoum-api"
                              else "تحقق جولد بيليون"),
                       check_at=check24["observed_at"],
                       over_limit=abs(diff) > 25 or abs(pct) > 1)
    total = con.execute("SELECT COUNT(*) FROM readings").fetchone()[0]
    return {
        "generated_at": now_utc(),
        "source_of_truth": "goldbullioneg (كل العيارات، وقت الرصد) — احتياطي: dahabalyoum عيار ٢٤ × النقاء",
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
        print(f"  {c['label']}: فرق {c['diff']} جنيه ({c['pct']}%) — "
              f"{'فوق الحد' if c['over_limit'] else 'داخل الحد'}")
    for e in errors:
        print("  ERR", e)


if __name__ == "__main__":
    main()
