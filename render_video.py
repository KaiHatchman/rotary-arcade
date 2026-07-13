#!/usr/bin/env python3
"""
ROTARY RUSH - arcade attract-mode video renderer.
Draws a rotary phone dialing a number in a neon arcade cabinet, with CRT
scanlines, glow, marquee and a rising score, then pipes frames to ffmpeg.
"""
import math
import subprocess
import os
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H = 720, 900
FPS = 30
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rotary-rush.mp4")

# ---- fonts -----------------------------------------------------------------
FB = "/System/Library/Fonts/Supplemental/Arial Black.ttf"
FI = "/System/Library/Fonts/Supplemental/Impact.ttf"
def font(path, size):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.load_default()
F_TITLE   = font(FI, 78)
F_SUB     = font(FB, 24)
F_MARQUEE = font(FB, 46)
F_LABEL   = font(FB, 20)
F_SCORE   = font(FB, 40)
F_NUM     = font(FB, 30)
F_BIG     = font(FI, 72)

# ---- palette ---------------------------------------------------------------
CYAN    = (34, 240, 255)
MAGENTA = (255, 46, 160)
YELLOW  = (255, 214, 40)
GREEN   = (60, 255, 120)
DIM     = (16, 20, 40)

# ---- phone geometry --------------------------------------------------------
CX, CY = 360, 560          # dial centre
R_DIAL = 205               # finger-wheel radius
R_HOLE = 30
R_NUMRING = 150            # where numbers/holes sit
DIGITS = ["1","2","3","4","5","6","7","8","9","0"]
THETA_START = math.radians(-138)
THETA_SPAN  = math.radians(276)
THETA_STOP  = math.radians(150)   # finger-stop position (lower right)

def hole_angle(i):
    return THETA_START + THETA_SPAN * (i / 9.0)

def polar(cx, cy, r, theta):
    # theta: 0 = top, clockwise
    return (cx + r * math.sin(theta), cy - r * math.cos(theta))

# ---- glow helper -----------------------------------------------------------
def glow_layer(draw_fn, radius=8, passes=1):
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    draw_fn(d)
    blurred = layer.filter(ImageFilter.GaussianBlur(radius))
    for _ in range(passes - 1):
        blurred = Image.alpha_composite(blurred, layer.filter(ImageFilter.GaussianBlur(radius)))
    return blurred

def lerp(a, b, t):
    return tuple(int(a[i] + (b[i]-a[i])*t) for i in range(3))

# ---- precompute static background ------------------------------------------
def build_background():
    bg = Image.new("RGBA", (W, H), (6, 8, 20, 255))
    d = ImageDraw.Draw(bg)
    # perspective floor grid
    horizon = 640
    for gy in range(0, 14):
        t = gy / 13.0
        y = int(horizon + (H - horizon) * (t*t))
        c = lerp((20, 24, 60), (60, 20, 90), t)
        d.line([(0, y), (W, y)], fill=c + (140,), width=1)
    vpx = W // 2
    for vx in range(-8, 9):
        x_bottom = vpx + vx * 90
        d.line([(vpx, horizon), (x_bottom, H)], fill=(50, 24, 80, 120), width=1)
    # top starfield-ish dots
    import hashlib
    for i in range(70):
        h = int(hashlib.md5(str(i).encode()).hexdigest(), 16)
        x = h % W
        y = (h // W) % horizon
        b = 60 + (h % 120)
        d.ellipse([x, y, x+1, y+1], fill=(b, b, b+30, 200))
    # cabinet frame
    d.rounded_rectangle([16, 16, W-16, H-16], radius=28, outline=(80, 90, 160, 255), width=4)
    d.rounded_rectangle([24, 24, W-24, H-24], radius=22, outline=(30, 36, 80, 255), width=2)
    return bg

BG = build_background()

# ---- CRT overlay (scanlines + vignette) ------------------------------------
def build_crt():
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for y in range(0, H, 3):
        d.line([(0, y), (W, y)], fill=(0, 0, 0, 55), width=1)
    # vignette
    vg = Image.new("L", (W, H), 0)
    vd = ImageDraw.Draw(vg)
    vd.ellipse([-160, -160, W+160, H+160], fill=255)
    vg = vg.filter(ImageFilter.GaussianBlur(120))
    vignette = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    vignette.putalpha(Image.eval(vg, lambda a: 200 - int(a*200/255)))
    ov = Image.alpha_composite(ov, vignette)
    return ov

CRT = build_crt()

# ---- draw the phone --------------------------------------------------------
def draw_phone(img, rot, active_idx, lit):
    d = ImageDraw.Draw(img)
    # base plate glow
    g = glow_layer(lambda dd: dd.ellipse(
        [CX-R_DIAL-14, CY-R_DIAL-14, CX+R_DIAL+14, CY+R_DIAL+14],
        outline=CYAN + (255,), width=6), radius=14, passes=2)
    img.alpha_composite(g)
    # metallic base rings
    for i, rr in enumerate(range(R_DIAL, R_DIAL-40, -8)):
        shade = 40 + i*14
        d.ellipse([CX-rr, CY-rr, CX+rr, CY+rr], outline=(shade, shade, shade+20, 255), width=3)
    d.ellipse([CX-R_DIAL+38, CY-R_DIAL+38, CX+R_DIAL-38, CY+R_DIAL-38],
              fill=(18, 22, 44, 255))
    # fixed number backplate
    for i, dg in enumerate(DIGITS):
        a = hole_angle(i)
        nx, ny = polar(CX, CY, R_NUMRING, a)
        col = YELLOW if i == active_idx else (150, 160, 190)
        tb = d.textbbox((0,0), dg, font=F_NUM)
        d.text((nx-(tb[2]-tb[0])/2, ny-(tb[3]-tb[1])/2 - tb[1]), dg,
               font=F_NUM, fill=col)
    # finger stop
    sx, sy = polar(CX, CY, R_NUMRING+30, THETA_STOP)
    d.line([(CX, CY), (sx, sy)], fill=(90, 100, 140, 0), width=0)
    d.polygon([polar(CX, CY, R_NUMRING+8, THETA_STOP-0.12),
               polar(CX, CY, R_NUMRING+52, THETA_STOP),
               polar(CX, CY, R_NUMRING+8, THETA_STOP+0.12)],
              fill=(180, 190, 220, 255))
    # rotating finger wheel: holes
    for i in range(10):
        a = hole_angle(i) + rot
        hx, hy = polar(CX, CY, R_NUMRING, a)
        is_active = (i == active_idx)
        ring = MAGENTA if is_active and lit else (70, 80, 120)
        d.ellipse([hx-R_HOLE, hy-R_HOLE, hx+R_HOLE, hy+R_HOLE],
                  fill=(10, 12, 26, 255), outline=ring, width=4)
        if is_active and lit:
            gg = glow_layer(lambda dd, x=hx, y=hy: dd.ellipse(
                [x-R_HOLE, y-R_HOLE, x+R_HOLE, y+R_HOLE],
                outline=MAGENTA + (255,), width=5), radius=8, passes=2)
            img.alpha_composite(gg)
            # the "finger" dot
            d.ellipse([hx-9, hy-9, hx+9, hy+9], fill=GREEN + (255,))
    # centre hub
    d.ellipse([CX-52, CY-52, CX+52, CY+52], fill=(24, 28, 54, 255),
              outline=CYAN + (255,), width=3)
    d.ellipse([CX-40, CY-40, CX+40, CY+40], outline=(60, 70, 110, 255), width=2)
    # tiny receiver icon in hub
    d.arc([CX-24, CY-24, CX+24, CY+24], start=210, end=330, fill=CYAN + (255,), width=5)

# ---- neon text helper ------------------------------------------------------
def neon_text(img, xy, text, fnt, color, glow=14, anchor="mm"):
    g = glow_layer(lambda dd: dd.text(xy, text, font=fnt, fill=color + (255,), anchor=anchor),
                   radius=glow, passes=2)
    img.alpha_composite(g)
    d = ImageDraw.Draw(img)
    d.text(xy, text, font=fnt, fill=(255, 255, 255, 255), anchor=anchor)
    d.text(xy, text, font=fnt, fill=color + (120,), anchor=anchor)

# ---- animation timeline ----------------------------------------------------
NUMBER = "8675309"
# per-digit phases (frames): approach/rotate, hold, springback, gap
ROT_F, HOLD_F, BACK_F, GAP_F = 12, 5, 10, 6
INTRO_F = 46
OUTRO_F = 90

frames_plan = []
frames_plan += [("intro", i) for i in range(INTRO_F)]
score = 0
for di, ch in enumerate(NUMBER):
    idx = DIGITS.index(ch)
    for i in range(ROT_F):
        frames_plan.append(("rot", (di, idx, i/ROT_F)))
    for i in range(HOLD_F):
        frames_plan.append(("hold", (di, idx)))
    for i in range(BACK_F):
        frames_plan.append(("back", (di, idx, i/BACK_F)))
    for i in range(GAP_F):
        frames_plan.append(("gap", (di, idx)))
frames_plan += [("outro", i) for i in range(OUTRO_F)]
TOTAL = len(frames_plan)

# ---- ffmpeg pipe -----------------------------------------------------------
ff = subprocess.Popen([
    "ffmpeg", "-y", "-f", "rawvideo", "-pixel_format", "rgb24",
    "-video_size", f"{W}x{H}", "-framerate", str(FPS), "-i", "-",
    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18",
    "-movflags", "+faststart", OUT
], stdin=subprocess.PIPE)

def rotation_for(idx, t):
    """dial rotation to bring hole idx to the finger stop, eased by t (0..1)."""
    target = THETA_STOP - hole_angle(idx)
    return target * ease(t)

def ease(t):
    return t*t*(3-2*t)  # smoothstep

dialed = ""
score = 0
score_shown = 0
for fnum, (kind, data) in enumerate(frames_plan):
    img = BG.copy()
    rot = 0.0
    active = -1
    lit = False
    flash = 0

    if kind == "intro":
        pass
    elif kind == "rot":
        di, idx, t = data
        active, lit = idx, True
        rot = rotation_for(idx, t)
    elif kind == "hold":
        di, idx = data
        active, lit = idx, True
        rot = rotation_for(idx, 1.0)
    elif kind == "back":
        di, idx, t = data
        active, lit = idx, (t < 0.4)
        rot = rotation_for(idx, 1.0 - ease(t))
        if t == 0 or (di, ) not in [(x,) for x in range(len(dialed))]:
            pass
    elif kind == "gap":
        di, idx = data
        need = NUMBER[:di+1]
        dialed = need
        score = (di+1) * 150
    elif kind == "outro":
        dialed = NUMBER
        score = len(NUMBER) * 150 + 500  # connect bonus

    # smooth score counter
    if score_shown < score:
        score_shown = min(score, score_shown + 37)

    draw_phone(img, rot, active, lit)

    # ---- HUD: title marquee ----
    pulse = 0.5 + 0.5*math.sin(fnum*0.15)
    tcol = lerp(CYAN, MAGENTA, pulse)
    neon_text(img, (CX, 96), "ROTARY  RUSH", F_TITLE, tcol, glow=18)
    neon_text(img, (CX, 150), "* INSERT COIN *", F_SUB, YELLOW, glow=8)

    d = ImageDraw.Draw(img)
    # ---- number-to-dial marquee ----
    d.rounded_rectangle([90, 196, W-90, 262], radius=10,
                        fill=(4, 6, 16, 255), outline=CYAN + (255,), width=2)
    disp = "-".join([NUMBER[:3], NUMBER[3:]])
    # highlight already-dialed digits
    full = "8675309"
    x = CX - 150
    shown = 0
    label = "DIAL:  "
    neon_text(img, (150, 229), label, F_LABEL, (150,160,190), glow=4, anchor="lm")
    px = 232
    for i, ch in enumerate(full):
        done = i < len(dialed)
        col = GREEN if done else (90, 100, 130)
        neon_text(img, (px, 229), ch, F_MARQUEE, col if done else (90,100,130),
                  glow=10 if done else 0, anchor="lm")
        px += 46
        if i == 2:
            d.text((px-4, 210), "-", font=F_MARQUEE, fill=(90,100,130,255)); px += 24

    # ---- score board ----
    neon_text(img, (150, 740), "SCORE", F_LABEL, CYAN, glow=4, anchor="lm")
    neon_text(img, (150, 778), f"{score_shown:06d}", F_SCORE, YELLOW, glow=8, anchor="lm")
    neon_text(img, (W-150, 740), "HI-SCORE", F_LABEL, MAGENTA, glow=4, anchor="rm")
    neon_text(img, (W-150, 778), "013370", F_SCORE, MAGENTA, glow=8, anchor="rm")

    # ---- connect flash on outro ----
    if kind == "outro":
        oi = data
        if (oi // 6) % 2 == 0:
            neon_text(img, (CX, 460), "CONNECTED!", F_BIG, GREEN, glow=22)
        neon_text(img, (CX, 835), "+500  BONUS", F_SUB, GREEN, glow=8)
    elif kind == "intro":
        oi = data
        if (oi // 8) % 2 == 0:
            neon_text(img, (CX, 835), "PRESS  START", F_SUB, GREEN, glow=8)

    # ---- CRT overlay + subtle chroma flicker ----
    img = Image.alpha_composite(img, CRT)
    if fnum % 11 == 0:
        img = Image.alpha_composite(img, Image.new("RGBA", (W, H), (0, 0, 0, 18)))

    ff.stdin.write(img.convert("RGB").tobytes())

ff.stdin.close()
ff.wait()
print("wrote", OUT, "frames:", TOTAL, f"({TOTAL/FPS:.1f}s)")
