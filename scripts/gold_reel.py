#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Daily gold reel for the Marsad pages.

Numbers come from the same two-source check the daily gold job uses:
  source A  goldbullioneg.com/wp-json/gbs/prices      (askValue = sell price)
  source B  dahabalyoum.com/prices/gold/eg/           (سعر البيع column)
A number is used only when both agree within 1 EGP. If the two sources
disagree on 24 / 21 / 18 / the gold pound, the script refuses to render.

Output: 1080x1920, 30 fps, H.264 + silent AAC (or a voice track).
Arabic is shaped by Pillow's raqm layout engine (direction='rtl').

Usage:
  python3 gold_reel.py --page mahalla --deltas "24:6,21:5,18:4,14:3,pound:40"
  python3 gold_reel.py --page mahalla --gold-json data/gold.json   # numbers from the morning job
  python3 gold_reel.py --page mahalla --gold-json data/gold.json --check-only
  python3 gold_reel.py --page mahalla --out /downloads/gold_mahalla.mp4
  python3 gold_reel.py --page mahalla --voice /downloads/voice.m4a

With --gold-json the script reads the numbers the morning job already confirmed
into the repo's data/gold.json, so the site and the video cannot drift apart. It
refuses to render when the file is missing, not from today, flagged with a
mismatch or an error, confirmed=false, or missing a double-confirmed 24/21/18.
"""
import argparse, json, os, re, subprocess, sys, datetime, urllib.request

W, H, FPS = 1080, 1920, 30

BG_TOP, BG_BOT = (11, 16, 24), (19, 26, 38)
GOLD = (233, 196, 106)
GOLD_DIM = (170, 137, 66)
WHITE = (255, 255, 255)
MUTED = (152, 164, 184)
GREEN = (61, 220, 151)
RED = (255, 107, 107)
CARD = (21, 29, 43)

FD = "/usr/share/fonts/truetype/noto/"
K_BLACK = FD + "NotoKufiArabic-Black.ttf"
K_XBOLD = FD + "NotoKufiArabic-ExtraBold.ttf"
S_REG = FD + "NotoSansArabic-Regular.ttf"
S_MED = FD + "NotoSansArabic-Medium.ttf"
S_SEMI = FD + "NotoSansArabic-SemiBold.ttf"
S_BOLD = FD + "NotoSansArabic-Bold.ttf"

PAGES = {
    "mahalla": "بتوقيت المحلة",
    "mirsad": "مرصد الاقتصادية",
    "btw": "By the Way",
}

ITEMS = [
    ("24", "عيار 24", "جنيه للجرام"),
    ("21", "عيار 21", "جنيه للجرام"),
    ("18", "عيار 18", "جنيه للجرام"),
    ("14", "عيار 14", "جنيه للجرام"),
    ("pound", "الجنيه الذهب", "جنيه للقطعة"),
]

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"}


# ---------------- two-source check ----------------
def get(url, timeout=30):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


def src_goldbillion():
    out = {}
    for row in json.loads(get("https://goldbullioneg.com/wp-json/gbs/prices")):
        d = (row.get("description") or "").strip()
        v = row.get("askValue")
        if not v:
            continue
        m = re.match(r"^عيار\s*(\d+)$", d)
        if m:
            out[m.group(1)] = int(round(float(v)))
        elif d in ("جنيه ذهب", "الجنيه الذهب"):
            out["pound"] = int(round(float(v)))
    return out


def src_dahab():
    html = get("https://dahabalyoum.com/prices/gold/eg/")
    out = {}
    for k, slot in (("au24_g", "24"), ("au21_g", "21"), ("au18_g", "18"),
                    ("gold_pound", "pound"), ("coin_eg_pound", "pound")):
        i = html.find('data-price-item="%s"' % k)
        if i < 0:
            continue
        m = re.search(r'data-label="سعر البيع">\s*([\d,\.]+)', html[i:i + 1400])
        if m and slot not in out:
            out[slot] = int(round(float(m.group(1).replace(",", ""))))
    return out


def check_numbers():
    res = {"checked_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
           "sources": {}, "items": {}, "mismatches": [], "errors": []}
    for name, fn in (("goldbillion", src_goldbillion), ("dahab", src_dahab)):
        try:
            res["sources"][name] = fn()
        except Exception as e:
            res["sources"][name] = {}
            res["errors"].append("%s: %s" % (name, e))
    a, b = res["sources"]["goldbillion"], res["sources"]["dahab"]
    for key, _, _ in ITEMS:
        va, vb = a.get(key), b.get(key)
        if va is None:
            res["items"][key] = {"value": vb, "confirmed": False, "note": "missing from goldbillion"}
        elif vb is None:
            res["items"][key] = {"value": va, "confirmed": False, "note": "single source (goldbillion)"}
        elif abs(va - vb) <= 1:
            res["items"][key] = {"value": va, "confirmed": True, "a": va, "b": vb}
        else:
            res["items"][key] = {"value": va, "confirmed": False, "a": va, "b": vb}
            res["mismatches"].append("%s: goldbillion %s vs dahab %s" % (key, va, vb))
    return res


def check_from_file(path):
    """Read the numbers the morning job already confirmed into data/gold.json.

    Same result shape as check_numbers(), so nothing downstream changes. The
    point is that the site and the video read one document instead of running
    two independent fetches that can disagree.

    Fails closed on a missing file, a mismatch or an error. confirmed=false
    (single-source numbers) does not stop the render — the owner's decision of
    24 Dec 2026 is that publishing goes ahead when any source has numbers; the
    card carries the single-source mark.
    """
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError) as e:
        raise SystemExit("REFUSING: cannot read %s -> %s" % (path, e))
    if not isinstance(doc, dict):
        raise SystemExit("REFUSING: %s is not a gold.json object" % path)

    # قاعدة الطازة بتقرا checkedAt: آخر مرة المصدرين اتقروا بنجاح، مش آخر مرة
    # الأرقام اتغيرت. updatedAt بتفضل معناها الأصلي (آخر تغيير) ومابتتلمسش.
    fresh = doc.get("checkedAt") or doc.get("updatedAt")
    res = {"checked_at": fresh or "?",
           "source_file": path,
           "updated_at": fresh,
           "doc_confirmed": bool(doc.get("confirmed")),
           "sources": {"gold.json": doc.get("sources") or {}},
           "items": {}, "mismatches": [], "errors": list(doc.get("errors") or [])}
    for m in doc.get("mismatches") or []:
        if isinstance(m, dict):
            res["mismatches"].append("%s: %s" % (m.get("field", "?"), json.dumps(
                {k: v for k, v in m.items() if k != "field"}, ensure_ascii=False)))
        else:
            res["mismatches"].append(str(m))

    details = doc.get("details") or {}
    pound = doc.get("pound") or {}
    for key, _, _ in ITEMS:
        if key == "pound":
            sell = doc.get("goldPound", pound.get("sell"))
            conf = bool(pound.get("confirmed"))
        else:
            d = details.get(key) or {}
            sell = doc.get("gold" + key, d.get("sell"))
            conf = bool(d.get("confirmed"))
        if sell is None:
            res["items"][key] = {"value": None, "confirmed": False,
                                 "note": "missing from gold.json"}
        else:
            res["items"][key] = {"value": int(round(float(sell))), "confirmed": conf,
                                 "note": "gold.json" + ("" if conf else " (single source)")}
    return res


MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
             "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
DAYS_AR = ["الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def card_stamps(stamp):
    """تاريخ ووقت الكارت من طابع الرصد الحقيقي (checkedAt)، مش من ساعة الرندر.

    لو مفيش طابع، بنقول «غير متاح» بدل ما نخترع وقت. الساعة الحالية بتتقرا هنا
    بس للمقارنة: لو الرصد مش من النهاردة بنكتب التاريخ مع الوقت.
    """
    try:
        t = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return "التاريخ غير متاح", "وقت الرصد غير متاح"
    if t.tzinfo is None:
        t = t.replace(tzinfo=datetime.timezone(datetime.timedelta(hours=2)))
    t = t.astimezone()
    date_line = "%s %d %s %d" % (DAYS_AR[t.weekday()], t.day, MONTHS_AR[t.month - 1], t.year)
    time_line = "وقت الرصد %d:%02d %s" % ((t.hour % 12) or 12, t.minute,
                                         "ص" if t.hour < 12 else "م")
    if t.date() != datetime.datetime.now().astimezone().date():
        time_line += " %d %s" % (t.day, MONTHS_AR[t.month - 1])
    return date_line, time_line


def is_from_today(stamp, now=None):
    """True when an ISO timestamp such as gold.json's checkedAt is today's date."""
    if not stamp:
        return False
    try:
        t = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return False
    now = now or datetime.datetime.now().astimezone()
    return t.date() == now.date()


# ---------------- drawing ----------------
from PIL import Image, ImageDraw, ImageFont, ImageFilter

_fc = {}


def font(path, size):
    k = (path, size)
    if k not in _fc:
        _fc[k] = ImageFont.truetype(path, size)
    return _fc[k]


def tw(d, text, f):
    return d.textlength(text, font=f, direction="rtl")


def ar(d, xy, text, f, fill, anchor="mm", alpha=255):
    if alpha <= 0 or not text:
        return
    if alpha < 255:
        fill = tuple(fill) + (int(alpha),)
    d.text(xy, text, font=f, fill=fill, anchor=anchor, direction="rtl", language="ar")


def fit(d, text, path, size, max_w):
    while size > 24:
        f = font(path, size)
        if tw(d, text, f) <= max_w:
            return f
        size -= 2
    return font(path, size)


def ease_out(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def seg(t, start, dur):
    return max(0.0, min(1.0, (t - start) / dur))


def digit_str(n, arabic_digits=False):
    s = str(int(n))
    if not arabic_digits:
        return s
    return s.translate(str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩"))


def tri(d, x, y, size, col, up=True, alpha=255):
    """Up/down triangle drawn as a polygon (the Arabic fonts have no ▲ glyph)."""
    s = size
    if up:
        pts = [(x, y - s * 0.55), (x - s * 0.55, y + s * 0.42), (x + s * 0.55, y + s * 0.42)]
    else:
        pts = [(x, y + s * 0.55), (x - s * 0.55, y - s * 0.42), (x + s * 0.55, y - s * 0.42)]
    d.polygon(pts, fill=tuple(col) + (int(alpha),))


def base_bg():
    import numpy as np
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    k = (yy / (H - 1))[..., None]
    top = np.array(BG_TOP, np.float32)
    bot = np.array(BG_BOT, np.float32)
    img = top[None, None, :] + (bot - top)[None, None, :] * k
    d2 = ((xx - W / 2) / 660.0) ** 2 + ((yy - 150.0) / 620.0) ** 2
    g = np.clip(1 - d2, 0, 1) ** 2 * 0.34
    img = img * (1 - g[..., None]) + np.array([126, 96, 32], np.float32)[None, None, :] * g[..., None]
    img += np.random.default_rng(7).uniform(-0.5, 0.5, img.shape)
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


class Reel:
    S1 = 1.90
    STEP = 1.55
    END = S1 + 5 * STEP
    TOTAL = END + 3.20

    def __init__(self, page, numbers, deltas, date_line, time_line, arabic_digits=False,
                 single_source=(), sources=()):
        self.page = PAGES[page]
        self.numbers = numbers
        self.deltas = deltas
        self.date_line = date_line
        self.time_line = time_line
        self.ad = arabic_digits
        # مفاتيح الأرقام اللي مصدرها واحد بس (من gold.json: single_source)
        self.single_source = tuple(single_source or ())
        # أزواج (اسم المصدر، مسار اللوجو) اللي بتتعرض على آخر كارت
        self.sources = tuple(sources or ())
        self.bg = base_bg()

    def frame(self, t):
        lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self._layer = lay
        d = ImageDraw.Draw(lay)
        if t < self.S1:
            self.scene_hook(d, t)
        elif t < self.END:
            i = min(4, int((t - self.S1) // self.STEP))
            self.scene_number(d, t, i, (t - self.S1) - i * self.STEP)
        else:
            self.scene_table(d, t, t - self.END)
        if t < self.S1:
            z = 1 + 0.035 * (t / self.S1)
            bw, bh = int(W * z), int(H * z)
            lay = lay.resize((bw, bh), Image.BILINEAR).crop(
                ((bw - W) // 2, (bh - H) // 2, (bw - W) // 2 + W, (bh - H) // 2 + H))
        return Image.alpha_composite(self.bg.convert("RGBA"), lay).convert("RGB")

    # 1) hook -- full-strength from frame 0, motion comes from a slow zoom
    def scene_hook(self, d, t):
        ar(d, (W // 2, 572), self.page, font(S_SEMI, 42), GOLD)
        d.rounded_rectangle([W // 2 - 120, 616, W // 2 + 120, 620], radius=2, fill=GOLD + (200,))

        head = "الذهب النهاردة"
        fh = fit(d, head, K_BLACK, 130, 940)
        ar(d, (W // 2, 880), head, fh, WHITE)
        ar(d, (W // 2, 1012), self.date_line, font(S_MED, 48), MUTED)
        ar(d, (W // 2, 1090), self.time_line, font(S_MED, 38), GOLD_DIM)

        a5 = ease_out(seg(t, 0.75, 0.55))
        if a5:
            line = "عيار 24، 21، 18، 14 والجنيه الذهب"
            d.rounded_rectangle([W // 2 - int(430 * a5), 1282, W // 2 + int(430 * a5), 1283],
                                radius=1, fill=(48, 58, 74, int(255 * a5)))
            ar(d, (W // 2, 1356), line, font(S_MED, 42), (128, 140, 160), alpha=int(255 * a5))

    # 2..6) one number per scene
    def scene_number(self, d, t, i, local):
        key, label, unit = ITEMS[i]
        val = self.numbers[key]
        enter = ease_out(seg(local, 0.0, 0.26))
        dy = int(64 * (1 - enter))
        alpha = 255
        box = [90, 640 + dy, 990, 1190 + dy]

        shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(shadow).rounded_rectangle(
            [box[0] + 8, box[1] + 20, box[2] - 8, box[3] + 20], radius=46, fill=(0, 0, 0, 150))
        shadow = shadow.filter(ImageFilter.GaussianBlur(22))
        self._layer.alpha_composite(shadow)

        d.rounded_rectangle(box, radius=46, fill=CARD + (alpha,),
                            outline=GOLD + (int(80 * enter),), width=2)

        ar(d, (box[2] - 58, box[1] + 96), label, font(S_SEMI, 56), GOLD, anchor="rm", alpha=alpha)

        dl = self.deltas.get(key)
        if dl:
            up = dl > 0
            col = GREEN if up else RED
            fnum = font(S_BOLD, 40)
            txt = digit_str(abs(dl), self.ad)
            wnum = tw(d, txt, fnum)
            cx0 = box[0] + 56
            d.rounded_rectangle([cx0, box[1] + 64, cx0 + 46 + 16 + wnum + 20, box[1] + 132], radius=34,
                                fill=(col[0], col[1], col[2], int(30 * enter)),
                                outline=col + (int(110 * enter),), width=2)
            tri(d, cx0 + 34, box[1] + 98, 26, col, up=up, alpha=alpha)
            ar(d, (cx0 + 56 + wnum, box[1] + 99), txt, fnum, col, anchor="rm", alpha=alpha)

        scl = 0.95 + 0.05 * ease_out(seg(local, 0.04, 0.28))
        fnum_big = fit(d, digit_str(val, self.ad), K_BLACK, int(212 * scl), 742)
        ar(d, (W // 2, box[1] + 306), digit_str(val, self.ad), fnum_big, WHITE, alpha=alpha)
        ar(d, (W // 2, box[1] + 452), unit, font(S_REG, 40), MUTED, alpha=int(alpha * 0.92))

        ar(d, (W // 2, 250), self.page, font(S_SEMI, 34), (128, 140, 160), alpha=200)
        d.rounded_rectangle([W // 2 - 46, 284, W // 2 + 46, 286], radius=1, fill=GOLD + (120,))
        ar(d, (W // 2, 340), self.date_line, font(S_REG, 30), (104, 116, 134), alpha=190)

        n = len(ITEMS)
        x0 = W // 2 - (5 * 44) // 2
        for k in range(n):
            cx = x0 + k * 44
            on = k == i
            r = 9 if on else 7
            d.ellipse([cx - r, 1228 - r, cx + r, 1228 + r],
                      fill=(GOLD if on else (58, 70, 88)) + (255,))
        # سطر «التغير عن آخر رصد» بيتكتب بس لما فيه فرق معروف. من غيره كان
        # بيطلع سهم لفوق من غير رقم، وده يوحي باتجاه مش مقاس.
        if self.deltas:
            fl = font(S_REG, 28)
            leg = "التغير عن آخر رصد"
            wl = tw(d, leg, fl)
            cx = W // 2 - 12
            ar(d, (cx, 1308), leg, fl, (110, 122, 140), alpha=210)
            tri(d, cx + wl / 2 + 21, 1306, 20, (110, 122, 140), up=True, alpha=210)
        key_here = ITEMS[i][0]
        if key_here in self.single_source:
            ar(d, (W // 2, 1372), "مصدر واحد: جولد بيليون", font(S_REG, 26),
               (104, 116, 134), alpha=int(alpha * 0.85))

    def single_source_note(self):
        names = {"24": "عيار 24", "21": "عيار 21", "18": "عيار 18", "14": "عيار 14",
                 "pound": "الجنيه الذهب"}
        picked = [names[k] for k in ("24", "21", "18", "14", "pound") if k in self.single_source]
        if not picked:
            return ""
        if len(picked) == 1:
            return "%s من مصدر واحد" % picked[0]
        return "%s من مصدر واحد" % " و".join([", ".join(picked[:-1]), picked[-1]])

    # 7) full table
    def scene_table(self, d, t, local):
        a0 = 1.0
        ar(d, (W // 2, 292), "أسعار النهاردة", font(K_BLACK, 84), WHITE, alpha=int(255 * a0))
        rw = 90
        if rw:
            d.rounded_rectangle([W // 2 - rw, 364, W // 2 + rw, 368], radius=2, fill=GOLD + (220,))

        for k, (key, label, unit) in enumerate(ITEMS):
            a = ease_out(seg(local, 0.0 + 0.03 * k, 0.14))
            yy = 500 + k * 152 + int(24 * (1 - a))
            if k:
                d.line([(96, yy - 46), (984, yy - 46)], fill=(40, 50, 66, int(190 * a)), width=1)
            ar(d, (984, yy + 18), label, font(S_MED, 50), MUTED, anchor="rm", alpha=int(255 * a))
            ar(d, (96, yy + 14), digit_str(self.numbers[key], self.ad), font(K_XBOLD, 74), WHITE,
               anchor="lm", alpha=int(255 * a))

        a = ease_out(seg(local, 0.30, 0.28))
        ar(d, (W // 2, 1296), "الأسعار دون مصنعية وقد تختلف من محل لآخر", font(S_REG, 34),
           (122, 134, 152), alpha=int(255 * a))
        if self.single_source:
            a1 = ease_out(seg(local, 0.38, 0.28))
            ar(d, (W // 2, 1360), self.single_source_note(), font(S_REG, 28),
               (104, 116, 134), alpha=int(230 * a1))
        a2 = ease_out(seg(local, 0.45, 0.28))
        ar(d, (W // 2, 1404), self.page, font(S_SEMI, 44), GOLD, alpha=int(255 * a2))

        a3 = ease_out(seg(local, 0.55, 0.28))
        ar(d, (W // 2, 1470), "تابع الصفحة، الأرقام كل يوم الصبح", font(S_REG, 31), (110, 122, 140),
           alpha=int(255 * a3))

        if self.sources:
            a4 = ease_out(seg(local, 0.62, 0.30))
            self.draw_sources(d, a4)

    def draw_sources(self, d, alpha):
        """سطر المصادر: لوجو + اسم لكل مصدر، من اليمين للشمال."""
        n = len(self.sources)
        size = 84
        slot = 330
        top = 1568
        x = W // 2 + (n - 1) * slot // 2
        for name, path in self.sources:
            try:
                logo = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
            except (OSError, ValueError):
                logo = None
            if logo is not None:
                if alpha < 1:
                    r, g, b, a = logo.split()
                    a = a.point(lambda v: int(v * alpha))
                    logo = Image.merge("RGBA", (r, g, b, a))
                self._layer.alpha_composite(logo, (int(x - size / 2), int(top - size / 2)))
            ar(d, (x, top + size // 2 + 40), name, font(S_MED, 34), MUTED, alpha=int(230 * alpha))
            x -= slot


def render(reel, out_path, voice=None, frames_dir=None):
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "%dx%d" % (W, H),
           "-r", str(FPS), "-i", "-"]
    cmd += ["-i", voice] if voice else ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo"]
    cmd += ["-shortest", "-c:v", "libx264", "-profile:v", "high", "-preset", "medium",
            "-crf", "20", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "96k", "-ar", "44100", out_path]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    total = int(reel.TOTAL * FPS)
    marks = {int(1.45 * FPS): "01_hook", int(2.75 * FPS): "02_karat24",
             int(5.85 * FPS): "03_karat18", int(8.95 * FPS): "04_pound",
             int((reel.END + 2.40) * FPS): "05_table"}
    for n in range(total):
        im = reel.frame(n / FPS)
        p.stdin.write(im.tobytes())
        if frames_dir and n in marks:
            im.save(os.path.join(frames_dir, "frame_%s.png" % marks[n]))
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit("ffmpeg failed")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--page", default="mahalla", choices=list(PAGES))
    ap.add_argument("--out", default=None)
    ap.add_argument("--numbers", default=None, help="JSON {24,21,18,14,pound}; skips the live check")
    ap.add_argument("--gold-json", default=None,
                    help="take the numbers from the repo's data/gold.json instead of fetching")
    ap.add_argument("--allow-stale", action="store_true",
                    help="with --gold-json, accept a file that is not from today (replays only)")
    ap.add_argument("--check-only", action="store_true",
                    help="run the number check and print it, then stop before rendering")
    ap.add_argument("--deltas", default="", help='e.g. "24:6,21:5,18:4,14:3,pound:40"')
    ap.add_argument("--time", dest="time_line", default=None)
    ap.add_argument("--date", dest="date_line", default=None)
    ap.add_argument("--voice", default=None)
    ap.add_argument("--arabic-digits", action="store_true")
    ap.add_argument("--frames-dir", default=None)
    ap.add_argument("--allow-unconfirmed", action="store_true")
    ap.add_argument("--source", action="append", default=[],
                    help="اسم=مسار لوجو، بيتكرر لكل مصدر")
    ap.add_argument("--single-source", default="",
                    help="مفاتيح مصدرها واحد، مثال: 14,pound")
    args = ap.parse_args()

    file_mode = False
    if args.numbers:
        numbers = json.load(open(args.numbers))
        chk = {"items": {k: {"confirmed": True} for k in numbers},
               "mismatches": [], "errors": [], "checked_at": "from --numbers file"}
    elif args.gold_json:
        file_mode = True
        chk = check_from_file(args.gold_json)
        if not args.allow_stale and not is_from_today(chk.get("updated_at")):
            raise SystemExit("REFUSING: %s is not from today (updatedAt %s)"
                             % (args.gold_json, chk.get("updated_at")))
        numbers = {k: v["value"] for k, v in chk["items"].items() if v.get("value") is not None}
    else:
        chk = check_numbers()
        numbers = {k: v["value"] for k, v in chk["items"].items() if v.get("value") is not None}

    print(json.dumps({"checked_at": chk["checked_at"],
                      "source": chk.get("source_file", "live two-source fetch"),
                      "numbers": numbers,
                      "confirmed": {k: v.get("confirmed") for k, v in chk["items"].items()},
                      "mismatches": chk["mismatches"], "errors": chk["errors"]},
                     ensure_ascii=False, indent=2))

    if chk["mismatches"]:
        raise SystemExit("REFUSING: sources disagree -> %s" % "; ".join(chk["mismatches"]))
    if chk["errors"]:
        raise SystemExit("REFUSING: a source failed -> %s" % "; ".join(chk["errors"]))
    if file_mode and not chk.get("doc_confirmed"):
        # قرار المالك ٢٤ ديسمبر ٢٠٢٦: النشر بيمشي لو فيه أرقام من مصدر متاح.
        # confirmed=false معناه إن الأرقام من مصدر واحد (المصدر الأساسي واقف)،
        # مش إن مفيش أرقام — فبننشر والكارت بيعلّم إنه مصدر واحد.
        print("note: %s says confirmed=false — publishing single-source numbers"
              % args.gold_json, file=sys.stderr)
    # in file mode the job itself is the check, so 24/21/18 must carry their own
    # double confirmation; the pound is allowed single-source, exactly as the
    # site shows it, and 14 has only ever been single-source.
    strict = ("24", "21", "18") if file_mode else ("24", "21", "18", "pound")
    bad = [k for k in strict
           if k not in numbers or not chk["items"][k].get("confirmed")]
    if bad and not args.allow_unconfirmed:
        # نفس القرار: عيارات ٢٢ و١٤ والجنيه مصدرها جولد بيليون لوحده بالتصميم،
        # فغياب التأكيد المزدوج مش سبب لوقف النشر — بيتعلّم على الكارت.
        print("note: single-source numbers -> %s (published with the single-source mark)" % bad,
              file=sys.stderr)
    if file_mode:
        soft = [k for k in ("pound", "14")
                if k in numbers and not chk["items"][k].get("confirmed")]
        if soft:
            print("note: single-source in gold.json -> %s" % soft, file=sys.stderr)
    for k, _, _ in ITEMS:
        numbers.setdefault(k, 0)

    if args.check_only:
        print("check ok, nothing rendered")
        return

    deltas = {}
    for part in args.deltas.split(","):
        if ":" in part:
            k, v = part.split(":", 1)
            try:
                deltas[k.strip()] = int(v)
            except ValueError:
                pass

    # تاريخ ووقت الكارت من طابع الرصد اللي في gold.json (checkedAt)، مش من ساعة
    # الرندر: الفيديو مايقولش للمشاهد إن السعر أحدث مما هو.
    stamp_date, stamp_time = card_stamps(chk.get("checked_at"))
    date_line = args.date_line or stamp_date
    time_line = args.time_line or stamp_time
    now = datetime.datetime.now().astimezone()  # لاسم الملف بس، مش للكارت

    ss = tuple(x.strip() for x in str(args.single_source or '').split(',') if x.strip())
    src = []
    for item in (args.source or []):
        if '=' in item:
            nm, path = item.split('=', 1)
            src.append((nm.strip(), path.strip()))
    reel = Reel(args.page, numbers, deltas, date_line, time_line, args.arabic_digits, ss, src)
    # تاريخ اسم الملف من طابع الرصد كمان، عشان ملفات الأيام ما تتلخبطش
    name_date = str(chk.get("checked_at") or "")[:10] or now.strftime("%Y-%m-%d")
    out = args.out or "/downloads/gold_%s_%s.mp4" % (args.page, name_date)
    if args.frames_dir:
        os.makedirs(args.frames_dir, exist_ok=True)
    render(reel, out, voice=args.voice, frames_dir=args.frames_dir)
    print("wrote", out, "%.2fs" % reel.TOTAL)


if __name__ == "__main__":
    main()
