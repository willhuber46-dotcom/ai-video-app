"""Render a 9:16 YouTube Short: two blocky avatar characters explain how AI works.
Original characters (blocky, game-avatar style). Pure Python: PIL frames + espeak-ng voices + ffmpeg.
"""
import math, os, subprocess, wave, random
import numpy as np
from PIL import Image, ImageDraw, ImageFont

OUT = os.path.dirname(os.path.abspath(__file__))
W, H, FPS = 1080, 1920, 30
SR = 22050
FONT = "/usr/share/fonts/opentype/inter/Inter-Black.otf"
FONT_B = "/usr/share/fonts/opentype/inter/Inter-ExtraBold.otf"

# speaker: N = Noob (curious kid), B = Byte (the AI bot)
# prop: optional on-screen visual for that line
SCRIPT = [
    ("N", "Wait. How does A I actually know stuff?", "Wait... how does AI actually KNOW stuff?!", None),
    ("B", "Okay. Secret time. A I doesn't know anything.", "Okay. Secret time. AI doesn't KNOW anything.", "secret"),
    ("N", "WHAT?!", "WHAT?!", "shock"),
    ("B", "It's a guessing machine. A really, really good one.", "It's a GUESSING machine. A really, really good one.", "guess"),
    ("B", "It read billions of sentences, and learned which word usually comes next.", "It read BILLIONS of sentences and learned which word usually comes NEXT.", "books"),
    ("N", "So, like. Peanut butter and...", "So like... peanut butter and...", "pbj"),
    ("B", "Jelly! See? Your brain just did A I.", "JELLY! See? Your brain just did AI.", "jelly"),
    ("B", "It guesses one word, then the next, then the next. Super fast.", "It guesses one word... then the next... then the next. SUPER fast.", "chain"),
    ("N", "So that's why it's sometimes confidently wrong?", "So that's why it's sometimes CONFIDENTLY wrong?", "wrong"),
    ("B", "Exactly. Great guesser. Not a fact checker. Always double check!", "EXACTLY. Great guesser. NOT a fact checker. Always double-check!", "check"),
    ("N", "Follow for more brain upgrades!", "FOLLOW for more brain upgrades!", "follow"),
]
VOICE = {"N": ["-v", "en-us+f3", "-p", "70", "-s", "175"], "B": ["-v", "en-us+m4", "-p", "35", "-s", "160"]}
GAP = 0.25


def tts(text, who, path):
    subprocess.run(["espeak-ng", *VOICE[who], "-w", path, text], check=True)
    with wave.open(path) as w:
        sr = w.getframerate()
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    if sr != SR:
        a = np.interp(np.linspace(0, len(a), int(len(a) * SR / sr), endpoint=False), np.arange(len(a)), a)
    return a


# ---------- audio ----------
lines, t = [], 0.6
voice_track = []
for i, (who, say, cap, prop) in enumerate(SCRIPT):
    a = tts(say, who, f"{OUT}/l{i}.wav")
    lines.append(dict(who=who, cap=cap, prop=prop, start=t, end=t + len(a) / SR, audio=a))
    t += len(a) / SR + GAP
TOTAL = t + 1.0
NF = int(TOTAL * FPS)
voice = np.zeros(int(TOTAL * SR) + SR)
for L in lines:
    s = int(L["start"] * SR)
    voice[s:s + len(L["audio"])] += L["audio"] * 0.9

# simple upbeat background loop (kick + hat + bass), synthesized
bpm = 120; beat = 60 / bpm
music = np.zeros_like(voice)
tt = np.arange(int(0.25 * SR)) / SR
kick = np.sin(2 * np.pi * (50 + 80 * np.exp(-tt * 30)) * tt) * np.exp(-tt * 12)
hat = np.random.default_rng(1).standard_normal(int(0.05 * SR)) * np.exp(-np.arange(int(0.05 * SR)) / SR * 80) * 0.25
bass_notes = [55, 55, 65.4, 49]
for k in range(int(TOTAL / beat) + 1):
    s = int(k * beat * SR)
    music[s:s + len(kick)] += kick[: len(music) - s] * 0.5
    hs = int((k + 0.5) * beat * SR)
    music[hs:hs + len(hat)] += hat[: max(0, len(music) - hs)]
    f = bass_notes[(k // 4) % 4]
    bt = np.arange(int(beat * 0.9 * SR)) / SR
    bass = np.sign(np.sin(2 * np.pi * f * bt)) * np.exp(-bt * 4) * 0.08
    music[s:s + len(bass)] += bass[: max(0, len(music) - s)]
mix = voice + music * 0.35
mix = mix / max(1e-6, np.abs(mix).max()) * 0.9
with wave.open(f"{OUT}/mix.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())

# per-frame mouth openness from voice energy
env = np.zeros(NF)
for f in range(NF):
    s = int(f / FPS * SR)
    seg = voice[s:s + SR // FPS]
    env[f] = min(1.0, np.sqrt(np.mean(seg ** 2)) * 6) if len(seg) else 0


def line_at(tsec):
    for L in lines:
        if L["start"] <= tsec <= L["end"] + GAP:
            return L
    return None


# ---------- drawing helpers ----------
fonts = {}
def font(size, bold=False):
    k = (size, bold)
    if k not in fonts:
        fonts[k] = ImageFont.truetype(FONT_B if bold else FONT, size)
    return fonts[k]


def ease_out_back(x):
    x = max(0.0, min(1.0, x)); c1 = 1.70158; c3 = c1 + 1
    return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2


def block(d, x, y, w, h, fill, shade=0.75):
    """3D-ish block: front face + darker right side + lighter top."""
    dep = int(min(w, h) * 0.12)
    dark = tuple(int(c * shade) for c in fill)
    light = tuple(min(255, int(c * 1.15)) for c in fill)
    d.polygon([(x + w, y), (x + w + dep, y - dep), (x + w + dep, y + h - dep), (x + w, y + h)], fill=dark)
    d.polygon([(x, y), (x + dep, y - dep), (x + w + dep, y - dep), (x + w, y)], fill=light)
    d.rectangle([x, y, x + w, y + h], fill=fill, outline=(20, 20, 30), width=4)


def character(img, cx, ground, who, talk, mouth, tsec, facing, emotion=None):
    d = ImageDraw.Draw(img)
    bob = math.sin(tsec * 4 + (0 if who == "N" else 1.5)) * 6
    hop = -abs(math.sin(tsec * 14)) * 22 * talk
    s = 1.0
    if who == "N":
        head, shirt, pants, skin = (255, 214, 64), (40, 150, 255), (30, 160, 70), (255, 214, 64)
    else:
        head, shirt, pants, skin = (170, 180, 200), (130, 60, 230), (50, 50, 70), (170, 180, 200)
    base = ground + hop
    lw, lh = 70, 190
    tw, th = 180, 200
    hw = 160
    # legs
    block(d, cx - lw - 5, base - lh, lw, lh, pants)
    block(d, cx + 5, base - lh, lw, lh, pants)
    # torso
    ty = base - lh - th + bob * 0.3
    block(d, cx - tw // 2, ty, tw, th, shirt)
    # arms (swing when talking)
    swing = math.sin(tsec * 10) * 20 * talk
    if emotion == "shock":
        block(d, cx - tw // 2 - 75, ty - 120, 70, 190, skin)
        block(d, cx + tw // 2 + 5, ty - 120, 70, 190, skin)
    else:
        block(d, cx - tw // 2 - 75, ty + swing, 70, 190, skin)
        block(d, cx + tw // 2 + 5, ty - swing, 70, 190, skin)
    # head
    hy = ty - hw - 10 + bob
    hx = cx - hw // 2
    block(d, hx, hy, hw, hw, head)
    if who == "B":
        # antenna + visor
        d.rectangle([cx - 4, hy - 55, cx + 4, hy], fill=(60, 60, 70))
        glow = 150 + int(100 * abs(math.sin(tsec * 6)))
        d.ellipse([cx - 16, hy - 80, cx + 16, hy - 48], fill=(0, glow, 255), outline=(20, 20, 30), width=3)
        d.rounded_rectangle([hx + 15, hy + 35, hx + hw - 15, hy + 85], 14, fill=(20, 25, 40))
        ex = 8 * facing
        for ox in (-35, 35):
            d.rounded_rectangle([cx + ox - 16 + ex, hy + 48, cx + ox + 16 + ex, hy + 72], 8, fill=(0, 230, 255))
    else:
        ex = 8 * facing
        eh = 34 if emotion == "shock" else 26
        for ox in (-35, 35):
            d.ellipse([cx + ox - 14 + ex, hy + 50 - eh // 2, cx + ox + 14 + ex, hy + 50 + eh // 2], fill=(20, 20, 30))
            d.ellipse([cx + ox - 6 + ex, hy + 44 - eh // 4, cx + ox + 2 + ex, hy + 52 - eh // 4], fill=(255, 255, 255))
    # mouth
    mo = 6 + int(mouth * 46)
    if emotion == "shock" and who == "N":
        mo = max(mo, 40)
    mw = 60 if who == "N" else 70
    my = hy + (110 if who == "N" else 105)
    if mo <= 8 and who == "N":
        d.arc([cx - 35 + 8 * facing, my - 30, cx + 35 + 8 * facing, my + 10], 20, 160, fill=(20, 20, 30), width=7)
    else:
        col = (20, 20, 30) if who == "N" else (0, 230, 255)
        d.rounded_rectangle([cx - mw // 2 + 8 * facing, my - mo // 2, cx + mw // 2 + 8 * facing, my + mo // 2], 10, fill=col)
    # name tag
    name = "NOOB" if who == "N" else "BYTE (the AI)"
    f = font(34, True)
    tw_ = d.textlength(name, font=f)
    d.rounded_rectangle([cx - tw_ / 2 - 16, hy - (130 if who == "B" else 70), cx + tw_ / 2 + 16, hy - (130 if who == "B" else 70) + 50], 12, fill=(0, 0, 0, 160))
    d.text((cx - tw_ / 2, hy - (130 if who == "B" else 70) + 6), name, font=f, fill=(255, 255, 255))


def outlined(d, xy, text, f, fill, stroke=10, anchor="mm"):
    d.text(xy, text, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


def captions(img, L, tsec):
    """Word-by-word pop captions, 3-4 words per chunk."""
    d = ImageDraw.Draw(img)
    words = L["cap"].split()
    chunks = [words[i:i + 3] for i in range(0, len(words), 3)]
    dur = L["end"] - L["start"]
    p = max(0, min(0.999, (tsec - L["start"]) / dur))
    total_w = len(words)
    widx = int(p * total_w)
    ci, acc = 0, 0
    for i, c in enumerate(chunks):
        if widx < acc + len(c):
            ci = i; break
        acc += len(c)
    else:
        ci = len(chunks) - 1; acc = total_w - len(chunks[-1])
    chunk = chunks[ci]
    chunk_start = L["start"] + dur * acc / total_w
    pop = ease_out_back((tsec - chunk_start) / 0.15)
    f = font(int(96 * (0.8 + 0.2 * pop)))
    text = " ".join(chunk)
    # wrap if too wide
    if d.textlength(text, font=f) > W - 120:
        f = font(int(f.size * (W - 120) / d.textlength(text, font=f)))
    x = W / 2 - d.textlength(text, font=f) / 2
    y = 470
    for j, wd in enumerate(chunk):
        active = acc + j == widx
        loud = wd.isupper() and len(wd.strip("?!.,")) > 1
        col = (255, 230, 0) if active else ((255, 90, 90) if loud else (255, 255, 255))
        outlined(d, (x, y), wd, f, col, stroke=12, anchor="lm")
        x += d.textlength(wd + " ", font=f)


WORDS_CHAIN = ["The", "cat", "sat", "on", "the", "mat"]


def props(img, L, tsec):
    if not L or not L["prop"]:
        return
    d = ImageDraw.Draw(img)
    k = (tsec - L["start"])
    p = ease_out_back(k / 0.35)
    cx, cy = W // 2, 820
    pr = L["prop"]
    if pr == "secret":
        f = font(int(140 * p))
        outlined(d, (cx, cy), "🤫" if False else "SHHH...", f, (180, 120, 255), stroke=12)
    elif pr == "shock":
        f = font(int(220 * p))
        outlined(d, (cx, cy), "?!?!", f, (255, 70, 70), stroke=14)
    elif pr == "guess":
        f = font(int(110 * p))
        outlined(d, (cx, cy - 40), "GUESSING", f, (255, 230, 0), stroke=12)
        outlined(d, (cx, cy + 80), "MACHINE 🎲" if False else "MACHINE", f, (255, 230, 0), stroke=12)
    elif pr == "books":
        # stack of blocky books flying in
        rng = random.Random(3)
        n = min(8, int(k * 8) + 1)
        for i in range(n):
            col = rng.choice([(230, 80, 80), (80, 160, 240), (90, 200, 120), (250, 190, 60), (180, 110, 230)])
            bx = cx - 200 + rng.randint(-60, 60)
            by = cy + 120 - i * 38
            block(d, bx, by, 400 - rng.randint(0, 80), 34, col)
        outlined(d, (cx, cy - 250), "BILLIONS of sentences", font(64), (255, 255, 255), stroke=8)
    elif pr in ("pbj", "jelly"):
        f = font(80)
        outlined(d, (cx, cy - 60), "peanut butter and ___ ?", f, (255, 255, 255), stroke=10)
        if pr == "jelly":
            bars = [("jelly", 0.92), ("toast", 0.05), ("socks", 0.01)]
            for i, (w_, pct) in enumerate(bars):
                y = cy + 40 + i * 80
                grow = max(0, min(1, (k - i * 0.15) / 0.5))
                d.rounded_rectangle([cx - 330, y, cx - 330 + int(500 * pct * grow) + 10, y + 60], 12,
                                    fill=(60, 220, 120) if i == 0 else (120, 120, 140), outline=(0, 0, 0), width=4)
                outlined(d, (cx + 260, y + 30), f"{w_} {int(pct * 100 * grow)}%", font(46), (255, 255, 255), stroke=6)
    elif pr == "chain":
        n = min(len(WORDS_CHAIN), int(k / 0.45) + 1)
        x = 90
        for i in range(n):
            wd = WORDS_CHAIN[i]
            f = font(58)
            ww = d.textlength(wd, font=f) + 40
            if x + ww > W - 60:
                break
            pi = ease_out_back((k - i * 0.45) / 0.25)
            yy = cy - int(40 * (1 - pi))
            block(d, x, yy - 45, ww, 90, (255, 200, 40) if i == n - 1 else (90, 170, 255))
            outlined(d, (x + ww / 2, yy), wd, f, (255, 255, 255), stroke=6)
            x += ww + 20
        outlined(d, (cx, cy + 120), "→ next word → next word →", font(54), (255, 230, 0), stroke=8)
    elif pr == "wrong":
        outlined(d, (cx, cy - 40), "100% sure", font(int(90 * p)), (90, 220, 120), stroke=10)
        outlined(d, (cx, cy + 70), "0% correct", font(int(90 * p)), (255, 70, 70), stroke=10)
    elif pr == "check":
        f = font(int(120 * p))
        outlined(d, (cx, cy), "✔ DOUBLE-CHECK" if False else "DOUBLE-CHECK!", f, (90, 220, 120), stroke=12)
    elif pr == "follow":
        sc = 1 + 0.06 * math.sin(tsec * 10)
        bw, bh = int(560 * sc * p), int(150 * sc * p)
        if bw > 10:
            d.rounded_rectangle([cx - bw // 2, cy - bh // 2, cx + bw // 2, cy + bh // 2], 40, fill=(255, 40, 60), outline=(0, 0, 0), width=8)
            outlined(d, (cx, cy), "FOLLOW", font(max(10, int(90 * sc * p))), (255, 255, 255), stroke=6)


# static background: sky + clouds + studded baseplate
bg = Image.new("RGB", (W, H))
bd = ImageDraw.Draw(bg)
for y in range(H):
    tcol = y / H
    bd.line([(0, y), (W, y)], fill=(int(90 + 80 * tcol), int(170 + 50 * tcol), 255))
GROUND = 1650
bd.rectangle([0, GROUND - 40, W, H], fill=(70, 180, 80))
for gx in range(0, W + 80, 80):
    for gy in range(GROUND - 20, H, 80):
        bd.ellipse([gx - 22, gy - 12, gx + 22, gy + 12], fill=(90, 205, 100), outline=(50, 140, 60), width=3)
bd.line([(0, GROUND - 40), (W, GROUND - 40)], fill=(40, 120, 50), width=8)

frames_dir = f"{OUT}/frames"
os.makedirs(frames_dir, exist_ok=True)
for fi in range(NF):
    tsec = fi / FPS
    img = bg.copy()
    d = ImageDraw.Draw(img)
    # drifting blocky clouds
    for i, (cx0, cy0, sp) in enumerate([(100, 250, 20), (700, 380, 14), (400, 150, 26)]):
        x = (cx0 + tsec * sp) % (W + 400) - 200
        for dx, dy, w_ in [(0, 0, 160), (60, -50, 140), (130, 0, 160)]:
            d.rectangle([x + dx, cy0 + dy, x + dx + w_, cy0 + dy + 70], fill=(255, 255, 255))
    L = line_at(tsec)
    speaker = L["who"] if L and tsec <= L["end"] else None
    m = env[fi]
    emo = "shock" if L and L["prop"] in ("shock",) else None
    character(img, 290, GROUND - 30, "N", 1.0 if speaker == "N" else 0.0, m if speaker == "N" else 0, tsec, 1, emo)
    character(img, 790, GROUND - 30, "B", 1.0 if speaker == "B" else 0.0, m if speaker == "B" else 0, tsec, -1)
    props(img, L, tsec)
    # top hook banner
    d.rounded_rectangle([60, 150, W - 60, 330], 30, fill=(15, 15, 25), outline=(255, 230, 0), width=6)
    outlined(d, (W / 2, 240), "HOW AI ACTUALLY WORKS", font(58), (255, 230, 0), stroke=0)
    if L:
        captions(img, L, tsec)
    # progress bar
    d.rectangle([0, H - 14, int(W * tsec / TOTAL), H], fill=(255, 40, 60))
    img.save(f"{frames_dir}/{fi:05d}.jpg", quality=90)

subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", f"{frames_dir}/%05d.jpg",
                "-i", f"{OUT}/mix.wav", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
                "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart",
                f"{OUT}/how_ai_works_short.mp4"], check=True)
print("done", TOTAL, "s", NF, "frames")
