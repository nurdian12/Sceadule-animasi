#!/usr/bin/env python3
"""Seri 'tangga' (gaya video referensi 'ok yaaaa'): SATU adegan layar penuh 720x1280, 20 detik.
Tokoh kecil jatuh ke lubang di tengah kerumunan siluet yang melempar kertas; tiap hal buruk (tulisan di kertas)
menjadi satu balok di bawah kakinya -> menara naik sampai melewati kerumunan menuju pintu bercahaya.
Lalu dua kartu teks besar (kata kunci disorot merah/kuning). Teks diambil dari STORIES di make_video_cerita.py.

Pakai: python3 make_video_tangga.py <kunci> [out.mp4]   (PREVIEW=3,8,12,15,18 untuk PNG)
"""
import math, os, re, subprocess, sys, tempfile, wave
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
_argv = sys.argv; sys.argv = [sys.argv[0]]
import importlib.util
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
spec = importlib.util.spec_from_file_location("mc", HERE + "/make_video_cerita.py"); mc = importlib.util.module_from_spec(spec); spec.loader.exec_module(mc)
sys.argv = _argv
STORIES = mc.STORIES

W, H, S, FPS, DUR = 720, 1280, 2, 24, 20.0
GY, PX0, PX1, BOT = 800, 262, 478, 1232           # tanah, tepi lubang, dasar lubang
CX = (PX0 + PX1) // 2
DOOR = (CX, 130)
FD = "/usr/share/fonts/opentype/inter/"
MONO = "/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-Bold.ttf"
def FI(sz, w="InterDisplay-Black"): return ImageFont.truetype(FD + w + ".otf", int(sz * S))
def FM(sz): return ImageFont.truetype(MONO, int(sz * S))
def clamp(x, a=0.0, b=1.0): return max(a, min(b, x))
def ease(x): x = clamp(x); return x * x * (3 - 2 * x)
def lerp(a, b, u): return a + (b - a) * u
WHITE, RED, YEL = (246, 246, 250), (226, 28, 36), (255, 224, 40)

# ------------------------------------------------------------------ data cerita
def derive(key):
    st = STORIES[key]
    obs = [t for _, t in st["at"][2:] if t]
    short = [o for o in obs if len(o) <= 22]
    obs = (short if len(short) >= 4 else obs)[:5]
    obs = [o.rstrip(".?!").upper() for o in obs]
    hook = st["title1"]
    punch = [w for w, _ in st["p1"] + st["p2"]]
    s1, s2 = st["s1"].strip(), st["s2"].strip()
    tag = obs[min(1, len(obs) - 1)]
    return dict(hook=hook, obs=obs, punch=" ".join(punch).rstrip(".").upper(), tag=tag,
                q1=st["title1"].rstrip(".").capitalize() + ".", q2=(st["title2"].rstrip(",").capitalize() + ", " + " ".join(punch).lower().rstrip(".") + "."),
                body=(s1.capitalize() + " " + s2.lower()), gold=" ".join(punch).lower().rstrip("."))

# ------------------------------------------------------------------ latar statis
def build_bg():
    img = Image.new("RGB", (W * S, H * S)); d = ImageDraw.Draw(img)
    for y in range(0, GY * S):
        u = y / (GY * S); d.line([0, y, W * S, y], fill=(int(lerp(10, 78, u ** 1.6)), int(lerp(16, 96, u ** 1.6)), int(lerp(40, 158, u ** 1.6))))
    rng = np.random.RandomState(5)
    for _ in range(46): x, y = rng.randint(0, W), rng.randint(0, 520); d.ellipse([x * S, y * S, (x + 1.4) * S, (y + 1.4) * S], fill=(210, 220, 255))   # bintang
    # gedung
    x = 0
    while x < W:
        bw = rng.randint(34, 70); bh = rng.randint(70, 170)
        d.rectangle([x * S, (GY - bh) * S, (x + bw) * S, GY * S], fill=(26, 32, 66))
        for wy in range(GY - bh + 12, GY - 8, 18):
            for wx in range(x + 8, x + bw - 8, 14):
                if rng.rand() < 0.28: d.rectangle([wx * S, wy * S, (wx + 5) * S, (wy + 7) * S], fill=(236, 190, 90))
        x += bw + rng.randint(2, 10)
    d.rectangle([0, GY * S, W * S, H * S], fill=(12, 15, 34))
    d.line([0, GY * S, PX0 * S, GY * S], fill=(48, 58, 92), width=3 * S); d.line([PX1 * S, GY * S, W * S, GY * S], fill=(48, 58, 92), width=3 * S)
    d.rectangle([PX0 * S, GY * S, PX1 * S, BOT * S], fill=(5, 7, 18))          # lubang
    d.line([PX0 * S, GY * S, PX0 * S, BOT * S], fill=(34, 42, 70), width=2 * S); d.line([PX1 * S, GY * S, PX1 * S, BOT * S], fill=(34, 42, 70), width=2 * S)
    d.rectangle([PX0 * S, BOT * S, PX1 * S, (BOT + 12) * S], fill=(70, 52, 38))   # papan dasar
    return img
BG = build_bg()
def glow_sprite(r, col, k=1.0):
    n = int(r * 2 * S); yy, xx = np.mgrid[0:n, 0:n]; a = np.clip(1 - np.hypot(xx - n / 2, yy - n / 2) / (n / 2), 0, 1) ** 2 * k
    arr = np.zeros((n, n, 4), np.uint8); arr[..., 0], arr[..., 1], arr[..., 2] = col; arr[..., 3] = (a * 255).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")
GL_SMALL, GL_BIG = glow_sprite(90, (255, 214, 120), 0.9), glow_sprite(220, (255, 214, 120), 0.7)

# ------------------------------------------------------------------ figur
def stick(d, x, fy, col, sc=1.0, walk=None, arm_up=0.0, face=1, fall=0.0, head_up=0.0, lean=0.0):
    u = sc * S; lw = max(2, int(3.2 * sc * S))
    hip = (x, fy - 26 * sc); neck = (x + face * lean * 8 * sc, fy - 56 * sc); hd = (neck[0] + face * head_up * 3 * sc, neck[1] - 9 * sc - head_up * 2 * sc)
    sw = math.sin(walk) * 11 * sc if walk is not None else 0
    def L(a, b): d.line([(a[0] * S, a[1] * S), (b[0] * S, b[1] * S)], fill=col, width=lw)
    L(hip, (x - 6 * sc + sw, fy)); L(hip, (x + 6 * sc - sw, fy)); L(hip, neck)
    L(neck, (neck[0] + face * (10 + 6 * arm_up) * sc, neck[1] + (12 - 26 * arm_up) * sc))
    L(neck, (neck[0] - face * (9 - 4 * arm_up) * sc, neck[1] + (14 - 28 * arm_up) * sc))
    d.ellipse([(hd[0] - 8.5 * sc) * S, (hd[1] - 8.5 * sc) * S, (hd[0] + 8.5 * sc) * S, (hd[1] + 8.5 * sc) * S], fill=col)
    return hd

def crowd(d, t, throwing, surprised):
    for i in range(8):
        x = 26 + i * 29 + (i % 2) * 3
        a = (0.5 + 0.5 * math.sin(t * 9 + i * 1.3)) if throwing else 0.0
        hd = stick(d, x, GY, (0, 0, 0), sc=1.75, arm_up=0.35 + 0.65 * a, face=1)
        if surprised and i % 2 == 0:
            d.text((hd[0] * S + 8 * S, (hd[1] - 26) * S), "!", font=FI(22), fill=(240, 240, 250), anchor="mm")

def paper(d, x, y, ang, a=1.0):
    ca, sa = math.cos(ang), math.sin(ang); pts = [(-8, -5), (8, -5), (8, 5), (-8, 5)]
    d.polygon([((x + px * ca - py * sa) * S, (y + px * sa + py * ca) * S) for px, py in pts], fill=(int(246 * a + 20 * (1 - a)), int(246 * a + 25 * (1 - a)), int(250 * a + 40 * (1 - a))))

def block(d, i, n, bh, text, hl=0.0, wide=156):
    y1 = BOT - i * bh; y0 = y1 - bh; x0, x1 = CX - wide // 2, CX + wide // 2
    d.rectangle([x0 * S, y0 * S, x1 * S, y1 * S], fill=(196, 158, 108), outline=(120, 90, 58), width=2 * S)
    d.rectangle([x0 * S, y0 * S, x1 * S, (y0 + 4) * S], fill=(224, 188, 138))
    fs = 14
    f = FM(fs)
    while d.textlength(text, font=f) > (wide - 12) * S and fs > 6: fs -= 0.5; f = FM(fs)
    d.text((CX * S, ((y0 + y1) / 2) * S), text, font=f, fill=(84, 58, 36), anchor="mm")

# ------------------------------------------------------------------ adegan
def scene(st, t):
    img = BG.copy(); d = ImageDraw.Draw(img, "RGBA")
    n = len(st["obs"]); bh = (BOT - GY) / n
    TB = [4.0 + i * (6.6 / n) for i in range(n)]                 # waktu tiap hal buruk
    t_roof = TB[-1] + 6.6 / n + 0.2
    layers = sum(ease((t - tb - 0.3) / 0.4) for tb in TB)         # jumlah balok yang sudah tampak (kontinu)
    roof = ease((t - t_roof) / 1.4)
    top_y = BOT - layers * bh - 112 * roof
    # pintu + cahaya
    glow = ease((t - 1.0) / 2.0) * 0.5 + ease((t - t_roof) / 1.6) * 0.9
    img_rgba = img.convert("RGBA")
    if glow > 0.02:
        g = GL_BIG.copy(); g.putalpha(g.getchannel("A").point(lambda v: int(v * clamp(glow))))
        img_rgba.paste(g, (int((DOOR[0] - 220) * S), int((DOOR[1] - 220) * S)), g)
    img = img_rgba.convert("RGB"); d = ImageDraw.Draw(img, "RGBA")
    d.rectangle([(DOOR[0] - 27) * S, (DOOR[1] - 38) * S, (DOOR[0] + 27) * S, (DOOR[1] + 38) * S], fill=(236, 214, 150) if glow > 0.3 else (120, 100, 70), outline=(150, 120, 70), width=2 * S)
    d.line([DOOR[0] * S, (DOOR[1] - 38) * S, DOOR[0] * S, (DOOR[1] + 38) * S], fill=(150, 120, 70), width=2 * S)
    d.rectangle([(DOOR[0] - 6) * S, (DOOR[1] + 38) * S, (DOOR[0] + 6) * S, (DOOR[1] + 44) * S], fill=(150, 120, 70))
    # berkas cahaya dari pintu ke tokoh
    if roof > 0.4:
        a = int(70 * ease((t - t_roof - 0.5) / 1.0))
        d.polygon([((DOOR[0] - 16) * S, (DOOR[1] + 44) * S), ((DOOR[0] + 16) * S, (DOOR[1] + 44) * S), ((CX + 40) * S, (top_y - 6) * S), ((CX - 40) * S, (top_y - 6) * S)], fill=(255, 224, 150, a))
    # kerumunan
    throwing = 2.2 < t < t_roof + 0.2
    crowd(d, t, throwing, surprised=t > t_roof + 0.6)
    # balok-balok
    for i, (tb, txt) in enumerate(zip(TB, st["obs"])):
        if t >= tb + 0.3:
            appear = ease((t - tb - 0.3) / 0.4)
            block(d, i, n, bh, txt)
            if appear < 1: d.rectangle([(CX - 80) * S, (BOT - i * bh - bh) * S, (CX + 80) * S, (BOT - i * bh) * S], fill=(5, 7, 18, int(255 * (1 - appear))))
    if roof > 0:   # atap melebar di atas tumpukan
        yb = BOT - layers * bh; yt = yb - 112 * roof
        d.polygon([((CX - 78) * S, yb * S), ((CX + 78) * S, yb * S), ((CX + 78 + 60 * roof) * S, yt * S), ((CX - 78 - 60 * roof) * S, yt * S)], fill=(200, 164, 114), outline=(120, 90, 58))
    # tokoh utama
    sc = 2.1
    if t < 1.0: hx, hy, walk, au, hup = 650, GY, t * 9, 0, 0
    elif t < 2.8: u = ease((t - 1.0) / 1.8); hx, hy, walk, au, hup = lerp(650, PX1 + 14, u), GY, t * 9, 0, 0
    elif t < 3.0: hx, hy, walk, au, hup = PX1 + 14, GY, None, 0.3, 0
    elif t < 3.8: u = (t - 3.0) / 0.8; hx = lerp(PX1 + 14, CX, ease(u)); hy = lerp(GY, BOT, u * u); walk, au, hup = None, 0.9, 0
    else:
        hx = CX; hy = top_y if layers > 0.0 else BOT
        if layers < 0.001: hy = BOT
        walk, au, hup = None, 0.0, 0
        if t > t_roof + 0.6: hup, au = 1.0, 0.5 + 0.5 * math.sin(t * 5)
    hit = sum(max(0.0, 1 - abs(t - (tb + 0.0)) / 0.3) for tb in TB) if 3.8 <= t < t_roof else 0.0
    stick(d, hx + 2.5 * hit * math.sin(t * 90), hy, WHITE, sc=sc, walk=walk, arm_up=au, face=-1, head_up=hup, lean=0.3 * hit)
    # kertas yang dilempar
    for ti in [1.6, 2.2, 2.7] + TB:
        for k in range(8):
            u = (t - ti - 0.07 * k) / 0.8
            if 0 <= u < 1:
                sx, sy = 236 + 8 * (k % 3), GY - 80 - 8 * (k % 4)
                tx, ty = (hx if t > 3.0 else PX1 + 30), (hy - 70 if t > 3.0 else GY - 60)
                x = lerp(sx, tx, u); y = lerp(sy, ty, u) - 110 * math.sin(math.pi * u)
                paper(d, x, y, u * 9 + k)
            elif 1 <= u < 1.8 and ti in TB:
                x = lerp(250, hx, 1.0) + 12 * math.sin(k * 2 + u * 6) + (k - 4) * 3; y = lerp(hy - 50, hy + 10, (u - 1) / 0.8); paper(d, x, y, k + u * 5, a=1 - (u - 1) / 0.8)
    return img

# ------------------------------------------------------------------ kartu teks
def bg_card():
    rng = np.random.RandomState(9)
    img = Image.new("RGB", (W * S, H * S)); d = ImageDraw.Draw(img)
    for y in range(H * S): u = y / (H * S); d.line([0, y, W * S, y], fill=(int(lerp(40, 10, u)), int(lerp(52, 14, u)), int(lerp(96, 30, u))))
    ov = Image.new("RGBA", img.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    cols = [(255, 190, 90), (255, 120, 110), (110, 150, 255), (240, 240, 250)]
    for _ in range(42):
        x, y, r = rng.randint(0, W), rng.randint(0, 760), rng.randint(16, 60)
        c = cols[rng.randint(0, 4)]; od.ellipse([(x - r) * S, (y - r) * S, (x + r) * S, (y + r) * S], fill=c + (rng.randint(40, 110),))
    ov = ov.filter(ImageFilter.GaussianBlur(14 * S)); img = Image.alpha_composite(img.convert("RGBA"), ov).convert("RGB")
    sil = ImageDraw.Draw(img)
    for i in range(30):                                 # siluet orang buram di bawah
        x = rng.randint(0, W); y0 = 620 + rng.randint(0, 80); sil.ellipse([(x - 12) * S, y0 * S, (x + 12) * S, (y0 + 30 + rng.randint(0, 40)) * S], fill=(6, 8, 16))
    img = img.filter(ImageFilter.GaussianBlur(3 * S))
    shade = Image.new("L", img.size, 0); sd = ImageDraw.Draw(shade)
    for y in range(int(H * S * 0.45), H * S): sd.line([0, y, W * S, y], fill=int(235 * clamp((y - H * S * 0.45) / (H * S * 0.25))))
    img.paste(Image.new("RGB", img.size, (4, 5, 12)), (0, 0), shade)
    return img
BGC = bg_card()

def wrap(d, text, f, maxw):
    words, lines, cur = text.split(" "), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) > maxw * S and cur: lines.append(cur); cur = w
        else: cur = t
    return lines + [cur]

def rich_lines(d, text, f, maxw, hl, hlcol, y, x=36, lh=64, boxed=True, alpha=1.0, stroke=True):
    """Gambar teks bergaya kartu; kata di 'hl' diberi kotak merah (boxed) atau warna kuning."""
    hlw = set(w.lower().strip(".,?!") for w in hl.split())
    lines = wrap(d, text, f, maxw)
    for li, ln in enumerate(lines):
        cx = x * S
        for w in ln.split(" "):
            wl = w.lower().strip(".,?!"); ww = d.textlength(w, font=f)
            if wl in hlw and boxed:
                d.rectangle([cx - 5 * S, (y + li * lh - lh * 0.5 + 3) * S, cx + ww + 5 * S, (y + li * lh + lh * 0.5 + 3) * S], fill=hlcol)
                d.text((cx, (y + li * lh) * S), w, font=f, fill=(255, 255, 255), anchor="lm")
            else:
                col = hlcol if (wl in hlw and not boxed) else (255, 255, 255)
                d.text((cx, (y + li * lh) * S), w, font=f, fill=col, anchor="lm")
            cx += ww + d.textlength(" ", font=f)
    return y + len(lines) * lh

def card1(st, t0):
    img = BGC.copy(); d = ImageDraw.Draw(img)
    y = rich_lines(d, st["q1"] + " " + st["q2"], FI(40), 650, st["gold"], RED, 700, lh=56)
    y = rich_lines(d, st["body"], FI(24, "Inter-Bold"), 650, " ".join(st["body"].split()[-3:]), YEL, y + 40, lh=34, boxed=False)
    brush(d, 40, y + 24, 210)
    return img

def card2(st, t0):
    img = BGC.copy(); d = ImageDraw.Draw(img)
    f = FI(36); wt = d.textlength(st["tag"], font=f) / S + 18
    d.rectangle([36 * S, 640 * S, (36 + wt) * S, 690 * S], fill=RED); d.text(((36 + 9) * S, 665 * S), st["tag"], font=f, fill=(255, 255, 255), anchor="lm")
    y = rich_lines(d, st["punch"], FI(40), 650, "", RED, 740, lh=52)
    y = rich_lines(d, st["body"], FI(23, "Inter-Bold"), 650, st["gold"], YEL, y + 26, lh=33, boxed=False)
    brush(d, 40, y + 20, 200)
    return img

def brush(d, x, y, w):
    for k in range(3):
        d.line([(x + k * 8) * S, (y + k * 2) * S, (x + w - k * 20) * S, (y - 4 + k * 3) * S], fill=(250, 250, 250), width=int((5 - k) * S))

def render(st, t, c1, c2):
    if t < 12.8: img = scene(st, t)
    elif t < 16.4: img = c1
    else: img = c2
    if 12.4 <= t < 12.8:   # menyatu ke kartu 1
        img = Image.blend(scene(st, t), c1, ease((t - 12.4) / 0.4))
    if 16.4 <= t < 16.8: img = Image.blend(c1, c2, ease((t - 16.4) / 0.4))
    out = img.resize((W, H), Image.LANCZOS)
    d = ImageDraw.Draw(out)
    if t < 12.8:   # hook besar sejak frame pertama (zona atas)
        a = 1 - ease((t - 11.8) / 0.8)
        hf = FI(30) if len(st["hook"]) <= 22 else FI(26)
        d2 = ImageDraw.Draw(out)
        f = ImageFont.truetype(FD + "InterDisplay-Black.otf", int(40 if len(st["hook"]) <= 20 else 34 if len(st["hook"]) <= 26 else 28))
        txt = st["hook"]
        tw = d2.textlength(txt, font=f)
        for dx, dy in ((2, 2),):
            d2.text((W / 2 - tw / 2 + dx, 262 + dy), txt, font=f, fill=(0, 0, 0))
        d2.text((W / 2 - tw / 2, 262), txt, font=f, fill=tuple(int(255 * a) for _ in range(3)) if a < 1 else (255, 255, 255))
    if t < 0.12: out = Image.blend(out, Image.new("RGB", (W, H), (0, 0, 0)), 1 - t / 0.12)
    if t > DUR - 0.4: out = Image.blend(out, Image.new("RGB", (W, H), (0, 0, 0)), (t - (DUR - 0.4)) / 0.4)
    return out

# ------------------------------------------------------------------ audio
def make_audio(path, st, seed):
    sr = 44100; n = int(sr * DUR); tt = np.arange(n) / sr; rs = np.random.RandomState(seed)
    out = 0.03 * np.sin(2 * np.pi * 55 * tt) + 0.008 * np.convolve(rs.randn(n), np.ones(40) / 40, mode="same")
    def add(t0, sig):
        i = int(t0 * sr); j = min(n, i + len(sig))
        if i < n: out[i:j] += sig[:j - i]
    def tone(f, dur, amp, decay=3.0, attack=0.0):
        m = int(sr * dur); x = np.arange(m) / sr; env = np.exp(-x * decay)
        if attack: env *= np.minimum(1, x / attack)
        return amp * np.sin(2 * np.pi * f * x) * env
    def burst(dur, amp): m = int(sr * dur); return amp * np.diff(rs.randn(m), prepend=0) * np.exp(-np.linspace(0, 6, m))
    def lp(dur, amp, k=40): return amp * np.convolve(rs.randn(int(sr * dur)), np.ones(k) / k, mode="same")
    nobs = len(st["obs"]); TB = [4.0 + i * (6.6 / nobs) for i in range(nobs)]
    for tt_ in np.arange(1.0, 2.8, 0.36): add(tt_, tone(95, 0.09, 0.05, 40))
    for tb in [1.6, 2.2, 2.7] + TB:
        add(tb, lp(0.6, 0.07, 14) * np.sin(np.linspace(0, np.pi, int(sr * 0.6))))           # desir kertas
    add(3.0, tone(70, 0.5, 0.5, 8)); add(3.7, burst(0.25, 0.3)); add(3.7, tone(52, 0.7, 0.7, 6))   # jatuh ke lubang
    for i, tb in enumerate(TB):
        add(tb + 0.8, burst(0.12, 0.25)); add(tb + 0.3, tone(200 + 30 * i, 0.18, 0.35, 18))         # tok kayu
        add(tb + 0.3, tone(60, 0.4, 0.4, 10))
    m = int(sr * 1.4); x = np.arange(m) / sr; tr = TB[-1] + 6.6 / nobs + 0.2
    add(tr, 0.07 * np.sin(2 * np.pi * np.cumsum(220 + 500 * (x / 1.4) ** 1.5) / sr) * np.linspace(0, 1, m))
    for i, fq in enumerate((1046.5, 1318.5, 1568.0, 2093.0)): add(tr + 1.4 + i * 0.08, tone(fq, 1.1, 0.04, 4))
    for fq in (261.6, 329.6, 392.0): add(tr + 1.4, tone(fq, 5.0, 0.05, 0.6, attack=0.4))
    add(12.6, tone(50, 1.0, 0.45, 4)); add(12.6, burst(0.2, 0.15)); add(16.5, tone(440, 0.8, 0.05, 4)); add(16.5, tone(554.4, 0.8, 0.04, 4))
    out *= np.clip((DUR - tt) / 0.5, 0, 1); out = out / max(1e-6, np.abs(out).max()) * 0.8
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(sr); wf.writeframes((out * 32767).astype(np.int16).tobytes())

def main():
    key = sys.argv[1]; st = derive(key)
    out = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HERE, f"cerita-{key}.mp4")
    c1, c2 = card1(st, 0), card2(st, 0)
    pv = os.environ.get("PREVIEW")
    if pv:
        for t in pv.split(","): render(st, float(t), c1, c2).save(f"{out}_{t}.png")
        return
    tmp = tempfile.mkdtemp(); wav = os.path.join(tmp, "a.wav"); make_audio(wav, st, sum(map(ord, key)) % 1000)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", wav,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-b:a", "128k", "-shortest", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(int(DUR * FPS)): p.stdin.write(render(st, i / FPS, c1, c2).tobytes())
    p.stdin.close(); p.wait(); print("selesai:", out)

if __name__ == "__main__":
    main()
