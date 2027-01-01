"""pedal3d.py - the PEDAL page of Warpz 0.2.0: a 3D plate (tools/chassis/pedal.png from render_pedal.py) with live parts
on it, and a control deck beside it that holds the Q-Link columns. Ported from Howlz 0.2.0 (same route as Junkz).
Needs only Pillow and numpy; the plate and its anchors.json are checked in. MIT, (c) 2026 GreasyCratez.
"""
import json
import math
import os

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

import gc_mark

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_ARCHIVO = os.path.join(HERE, "fonts", "ArchivoBlack-Regular.ttf")

W, HT = 1280, 628
SS = 4
PS = 3
INK = (20, 20, 22)
SILVER = (220, 222, 226)
SILVER_DIM = (150, 152, 158)
RED = (232, 54, 46)
VALUE = (236, 238, 242)
KNOB_BASE, KNOB_LIT = (30, 30, 32), (112, 112, 118)



def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


def glaze(im, shape, box_or_pts, fill, width=0):
    """Composite a translucent ellipse / line / polygon over an RGBA image; returns the new image."""
    ov = Image.new("RGBA", im.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(ov)
    if shape == "ellipse":
        od.ellipse(box_or_pts, fill=fill)
    elif shape == "line":
        od.line(box_or_pts, fill=fill, width=width)
    else:
        od.polygon(box_or_pts, fill=fill)
    return Image.alpha_composite(im, ov)


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def metal(big, cx, cy, r, base=168, amp=70, lobes=2, rot=-35.0, spin=True, seed=1, tint=(1.0, 1.0, 1.02)):
    """Polished or spun metal disc (RGBA, big x big): brightness swings round the angle (the room reflected in it),
    a lit top-left, fine concentric spin lines."""
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - cx, yy - cy
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    b = base + amp * np.cos(lobes * (ang - math.radians(rot)))
    b += 22 * np.cos(ang - math.radians(-135))                         # top-left light
    if spin:
        rng = np.random.default_rng(seed)
        rings = rng.normal(0, 1, 4096).astype(np.float32)
        idx = np.clip((rr / max(r, 1) * 4000).astype(np.int32), 0, 4095)
        b += 7 * rings[idx]
    b = np.clip(b, 0, 255)
    rgb = np.stack([b * tint[0], b * tint[1], b * tint[2]], -1)
    a = np.clip((r - rr) * 1.5, 0, 1) * 255
    arr = np.concatenate([np.clip(rgb, 0, 255), a[..., None]], -1).astype(np.uint8)
    return Image.fromarray(arr, "RGBA")




def knob_strip(size, base, lit, frames=127, sweep=300.0, pointer=(252, 252, 250)):
    """The pedal's anodised-aluminium knob from above, lit from the top left: a knurled skirt (a fine diamond knurl with
    bright ticks on the lit side), a bevel, a smooth spun top with a concentric sheen and a white line pointer from the
    centre across the rim (the pointer's colour is a parameter: dark on the cream knobs, cream on the dark ones). Height map style: every pixel gets a shade from the light, then a colour from the shade."""
    big = size * SS
    c = big / 2
    R = big * 0.455
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - c, yy - c
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    rn = rr / R
    L = np.cos(ang - math.radians(-135))                       # +1 towards the light (top left)
    # skirt
    n_k = 54
    pat = 0.5 * (np.cos(n_k * ang + 24 * rn) + np.cos(n_k * ang - 24 * rn))
    lit_w = np.clip(L * 0.5 + 0.55, 0, 1.2)
    s_sk = 0.78 + 0.26 * L + 0.17 * pat * (0.55 + 0.45 * lit_w)
    s_sk += 0.34 * np.clip(pat - 0.50, 0, 1) * lit_w                       # bright ticks catch the light
    s_sk -= 0.30 * np.clip((rn - 0.93) / 0.07, 0, 1) * (1.15 - 0.6 * lit_w)    # rolled-off outer edge
    # top face
    t = np.clip(rn / 0.80, 0, 1)
    rng = np.random.default_rng(7)
    rings = rng.normal(0, 1, 2048).astype(np.float32)
    ridx = np.clip((rn * 2000).astype(np.int32), 0, 2047)
    s_top = 1.0 + 0.20 * L * t + 0.11 * np.cos(2 * (ang + math.radians(38))) * t ** 2 + 0.018 * rings[ridx]
    s_top += 0.018 * np.cos(rn * 60)
    bevel = np.clip((rn - 0.725) / 0.075, 0, 1)                           # the chamfer between top and skirt
    s_top += bevel * (0.46 * L - 0.04)
    shade = np.where(rn > 0.80, s_sk, s_top)
    shade = np.where(np.abs(rn - 0.80) < 0.012, 0.50, shade)               # the gap line between top and skirt
    base_a = np.array(base, np.float32)
    lit_a = np.array(lit, np.float32)
    dark_a = base_a * 0.18
    sh = shade[..., None]
    col = np.where(sh < 1.0, dark_a + (base_a - dark_a) * np.clip((sh - 0.2) / 0.8, 0, 1),
                   base_a + (lit_a - base_a) * np.clip((sh - 1.0) / 0.45, 0, 1))
    col += np.clip(sh - 1.45, 0, 1) * 160                                  # specular
    a = np.clip((R - rr) * 1.4, 0, 1) * 255
    body = Image.fromarray(np.concatenate([np.clip(col, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA")
    shadow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(shadow).ellipse([c - R + big * 0.025, c - R + big * 0.06, c + R + big * 0.045, c + R + big * 0.085],
                                   fill=(30, 24, 16, 120))
    shadow = shadow.filter(ImageFilter.GaussianBlur(big * 0.03))
    ground = Image.alpha_composite(shadow, body)
    d0 = ImageDraw.Draw(ground)
    d0.ellipse([c - R, c - R, c + R, c + R], outline=tuple(int(v * 0.35) for v in base) + (200,), width=max(1, int(SS * 0.8)))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = ground.copy()
        ux, uy = math.cos(an), math.sin(an)
        px, py = -uy, ux
        half = big * 0.036

        def quad(r0, r1, hw, ox=0.0, oy=0.0):
            return [(c + ux * r0 + px * hw + ox, c + uy * r0 + py * hw + oy), (c + ux * r1 + px * hw + ox, c + uy * r1 + py * hw + oy),
                    (c + ux * r1 - px * hw + ox, c + uy * r1 - py * hw + oy), (c + ux * r0 - px * hw + ox, c + uy * r0 - py * hw + oy)]
        dd = ImageDraw.Draw(im)
        dd.polygon(quad(R * 0.02, R * 0.90, half + SS * 0.9, SS * 0.7, SS * 0.9), fill=tuple(int(v * 0.30) for v in base) + (150,))   # slot shade
        dd.polygon(quad(R * 0.02, R * 0.90, half), fill=tuple(pointer) + (255,))                                                    # the white pointer
        dd.line([(c + ux * R * 0.04 + px * half * 0.55, c + uy * R * 0.04 + py * half * 0.55),
                 (c + ux * R * 0.88 + px * half * 0.55, c + uy * R * 0.88 + py * half * 0.55)], fill=tuple(min(255, v + 30) for v in pointer) + (255,), width=max(1, SS // 2))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip



def stomp(size, pressed=False):
    """A round chrome footswitch from above, as on the pedal: a washer, a knurled collar, a dark gap, a polished bezel and a
    brushed, slightly domed cap. (The real pedal's collar is a hex nut; the brief asks for round.)"""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.47 + SS * 2, c - big * 0.47 + SS * 5, c + big * 0.47 + SS * 2, c + big * 0.47 + SS * 5],
                               fill=(40, 32, 20, 130))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.485, base=160, amp=54, lobes=2, rot=-40, spin=False))   # washer
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.485, c - big * 0.485, c + big * 0.485, c + big * 0.485], outline=(96, 94, 92, 255), width=SS)
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.43, base=196, amp=60, lobes=3, rot=-30, spin=False))     # collar
    d = ImageDraw.Draw(im)
    for k in range(72):                                                                                              # its knurl
        a = 2 * math.pi * k / 72
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(40 + 90 * max(0.0, lit))) if k % 2 == 0 else (60, 60, 64, int(60 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * big * 0.395, c + math.sin(a) * big * 0.395), (c + math.cos(a) * big * 0.428, c + math.sin(a) * big * 0.428)],
               fill=col, width=max(1, int(SS * 0.7)))
    d.ellipse([c - big * 0.43, c - big * 0.43, c + big * 0.43, c + big * 0.43], outline=(90, 90, 94, 255), width=SS)
    d.ellipse([c - big * 0.375, c - big * 0.375, c + big * 0.375, c + big * 0.375], fill=(44, 44, 48, 255))          # the gap
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.355, base=158, amp=74, lobes=2, rot=140, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.355, c - big * 0.355, c + big * 0.355, c + big * 0.355], outline=(84, 84, 90, 255), width=SS)
    dy = SS * 2 if pressed else 0
    capr = big * (0.285 if not pressed else 0.27)
    d.ellipse([c - capr - SS * 2, c - capr - SS * 2 + dy, c + capr + SS * 2, c + capr + SS * 2 + dy], fill=(80, 80, 86, 255))
    im = Image.alpha_composite(im, metal(big, c, c + dy, capr, base=216, amp=30, lobes=2, rot=-40, spin=True, seed=3))
    sheen = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([c - capr * 0.62, c - capr * 0.70 + dy, c + capr * 0.05, c - capr * 0.10 + dy], fill=(255, 255, 255, 70))
    im = Image.alpha_composite(im, sheen.filter(ImageFilter.GaussianBlur(capr * 0.12)))
    return downsample(im, size, size)




def toggle_disc(big, c, pos, cy=None, vertical=False):
    """Mini toggle from above: knurled ring nut, hex nut, bushing, chrome bat (pos -1 / 0 / 1; vertical: +1 = up)."""
    cy = c if cy is None else cy
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([c - big * 0.44 + SS * 2, cy - big * 0.44 + SS * 4, c + big * 0.44 + SS * 2, cy + big * 0.44 + SS * 4],
                               fill=(30, 24, 16, 110))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    ring_r = big * 0.44
    im = Image.alpha_composite(im, metal(big, c, cy, ring_r, base=150, amp=45, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    for k in range(64):                                   # the knurl
        a = 2 * math.pi * k / 64
        lit = math.cos(a + math.radians(135))
        col = (255, 255, 255, int(50 + 70 * max(0.0, lit))) if k % 2 == 0 else (30, 30, 34, int(80 + 60 * max(0.0, -lit)))
        d.line([(c + math.cos(a) * ring_r * 0.78, cy + math.sin(a) * ring_r * 0.78),
                (c + math.cos(a) * ring_r * 0.99, cy + math.sin(a) * ring_r * 0.99)], fill=col, width=max(1, int(SS * 0.9)))
    d.ellipse([c - ring_r, cy - ring_r, c + ring_r, cy + ring_r], outline=(40, 40, 44, 220), width=SS)
    hx = hex_points(c, cy, big * 0.34, 0)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hx, fill=255)
    nut = metal(big, c, cy, big * 0.34, base=180, amp=55, lobes=1, rot=-135, spin=False)
    nut.putalpha(ImageChops.multiply(nut.getchannel("A"), m))
    im = Image.alpha_composite(im, nut)
    d = ImageDraw.Draw(im)
    d.polygon(hx, outline=(70, 70, 76, 255))
    im = Image.alpha_composite(im, metal(big, c, cy, big * 0.20, base=170, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.12, cy - big * 0.12, c + big * 0.12, cy + big * 0.12], fill=(34, 32, 36, 255))
    tip = (c, cy - pos * big * 0.27) if vertical else (c + pos * big * 0.27, cy)
    if pos:
        for k in range(16, 0, -1):
            t = k / 16
            w_ = big * (0.06 + 0.035 * (1 - t))
            px_ = c + (tip[0] - c) * t
            py_ = cy + (tip[1] - cy) * t
            col = mix((252, 252, 252), (120, 120, 128), 0.2 + 0.55 * (1 - t))
            d.ellipse([px_ - w_, py_ - w_, px_ + w_, py_ + w_], fill=rgba(col))
    ball = metal(big, tip[0], tip[1], big * (0.095 if pos else 0.125), base=200, amp=50, lobes=1, rot=-135, spin=False)
    im = Image.alpha_composite(im, ball)
    return glaze(im, "ellipse", [tip[0] - big * 0.05, tip[1] - big * 0.065, tip[0] + big * 0.0, tip[1] - big * 0.02], (255, 255, 255, 210))


def font(path, size):
    return ImageFont.truetype(path, int(round(size)))


def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def grid(w, h):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    return xx + 0.5, yy + 0.5


def to_img(rgb, alpha=None):
    a = np.clip(rgb, 0, 255).astype(np.uint8)
    if alpha is None:
        return Image.fromarray(a, "RGB")
    return Image.fromarray(np.dstack([a, (np.clip(alpha, 0, 1) * 255).astype(np.uint8)]), "RGBA")


def value_noise(w, h, cell, rng, sx=1.0):
    cw = max(1, int(cell * sx))
    small = rng.random((h // cell + 3, w // cw + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cw, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cw, cell, cw + w, cell + h)), np.float32) / 255.0



class Print:
    """Everything printed on the deck, drawn at 3x and reduced."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.im = Image.new("RGBA", (w * PS, h * PS), (255, 255, 255, 0))
        self.d = ImageDraw.Draw(self.im)

    def text(self, xy, s, size, fill=SILVER, track=1.0, anchor="mm", path=FONT_SEMI):
        return tracked(self.d, (xy[0] * PS, xy[1] * PS), s, font(path, size * PS), rgba(fill), track * PS, anchor) / PS

    def line(self, pts, width=2.0, fill=SILVER):
        self.d.line([(x * PS, y * PS) for x, y in pts], fill=rgba(fill), width=max(1, int(round(width * PS))))

    def rect(self, box, fill=SILVER, radius=0.0, outline=None, width=1.0):
        b = [v * PS for v in box]
        if outline is not None:
            self.d.rounded_rectangle(b, radius=radius * PS, outline=rgba(outline), width=max(1, int(round(width * PS))))
        else:
            self.d.rounded_rectangle(b, radius=radius * PS, fill=rgba(fill))

    def flat(self):
        return downsample(self.im, self.w, self.h)


def deck_panel(w, h, seed=9):
    """The deck: a black screen-printed plate like the pedal's black fields, a faint brush in the paint, a silver
    double frame and four screws."""
    rng = np.random.default_rng(seed)
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.10 * (value_noise(w, h, 1, rng, sx=60.0) - 0.5) + 0.12 * (value_noise(w, h, 80, rng) - 0.5) - 0.18 * v
    col = np.array(INK, np.float32)[None, None, :] * lum[..., None] + np.array([6.0, 6.0, 7.0])
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=16, fill=255)
    im = to_img(col).convert("RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([1, 1, w - 2, h - 2], radius=15, outline=(70, 72, 76, 255), width=2)
    d.rounded_rectangle([9, 9, w - 10, h - 10], radius=11, outline=rgba(SILVER_DIM), width=2)
    d.rounded_rectangle([14, 14, w - 15, h - 15], radius=8, outline=rgba(SILVER_DIM, 120), width=1)
    return im


def screw(size):
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    im = Image.alpha_composite(im, metal(big, c, c, big * 0.46, base=150, amp=60, lobes=1, rot=-135, spin=False))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.46, c - big * 0.46, c + big * 0.46, c + big * 0.46], outline=(40, 40, 44, 255), width=SS)
    for a in (35, 125):
        t = math.radians(a)
        d.line([(c - math.cos(t) * big * 0.30, c - math.sin(t) * big * 0.30), (c + math.cos(t) * big * 0.30, c + math.sin(t) * big * 0.30)],
               fill=(36, 36, 40, 255), width=int(big * 0.09))
    return downsample(im, size, size)


def alu_card(w, h, seed=31):
    """A brushed aluminium card (the pedal's metal) with a black hairline frame."""
    rng = np.random.default_rng(seed)
    s = value_noise(w, h, 1, rng, sx=70.0) - 0.5
    v = np.linspace(0, 1, h, dtype=np.float32)[:, None]
    lum = 1.0 + 0.09 * s + 0.06 * (value_noise(w, h, 60, rng) - 0.5) - 0.06 * v
    col = np.array(ALU, np.float32)[None, None, :] * lum[..., None]
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=10, fill=255)
    im = to_img(col).convert("RGBA")
    im.putalpha(m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([6, 6, w - 7, h - 7], radius=7, outline=rgba(INK), width=2)
    return im


def value_slot(w, h):
    """The window a live value sits in: a recessed black slot with a silver lower lip."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, w * SS - 1, h * SS - 1], radius=5 * SS, fill=(6, 6, 7, 255), outline=(90, 92, 98, 255), width=SS)
    d.line([(6 * SS, h * SS - 2 * SS), (w * SS - 6 * SS, h * SS - 2 * SS)], fill=(150, 152, 158, 120), width=SS)
    d.line([(6 * SS, 2 * SS), (w * SS - 6 * SS, 2 * SS)], fill=(0, 0, 0, 200), width=SS * 2)
    return downsample(big, w, h)



# ------------------------------------------------------------------------------------------------------------------
# The plate, its anchors and the live parts that sit on it
# ------------------------------------------------------------------------------------------------------------------
CHASSIS = os.path.join(HERE, "chassis")
with open(os.path.join(CHASSIS, "anchors.json"), encoding="utf-8") as _f:
    ANCH = json.load(_f)
FACE_S = 80                               # a face knob's film strip cell (pointer only)
# the pointer: where it starts and ends on the cap's top (share of the anchor radius), how far down the side it runs
POINTER = (0.10, 0.92, 1.25)
FACE_KNOBS = ("Speed", "Time", "Pitch", "Blend", "Rand")
LED_S = 48


def slug(name):
    return name.lower().replace("/", "").replace(" ", "_")


def face_origin(name):
    c = ANCH["knobs"][name]["c"]
    return int(round(c[0] - FACE_S / 2.0)), int(round(c[1] - FACE_S / 2.0 + 6))


def face_pointer_strip(name, frames=127, sweep=300.0):
    """The white bar on a rendered knob: along its top, then down its side where that side faces the camera. The knob's
    plane comes from projected points, so the bar turns in the plate's own perspective."""
    a_ = ANCH["knobs"][name]
    c = np.array(a_["c"])
    ex, ey, ez = np.array(a_["ex"]) - c, np.array(a_["ey"]) - c, np.array(a_["ez"]) - c
    ox, oy = face_origin(name)
    r0, r1, drop = POINTER
    strip = Image.new("RGBA", (FACE_S, FACE_S * frames), (0, 0, 0, 0))
    white = (248, 248, 246, 255)

    def px(rho, ang, down=0.0):
        v = c + ex * (rho * math.sin(ang)) + ey * (rho * math.cos(ang)) + ez * down
        return ((v[0] - ox) * SS, (v[1] - oy) * SS)

    wd = 4.2 * SS
    for fi in range(frames):
        ang = math.radians(-sweep / 2 + sweep * fi / (frames - 1))
        im = Image.new("RGBA", (FACE_S * SS, FACE_S * SS), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        top = [px(r0, ang), px(r1, ang)]
        d.line(top, fill=white, width=int(wd))
        for q in top:
            d.ellipse([q[0] - wd / 2, q[1] - wd / 2, q[0] + wd / 2, q[1] + wd / 2], fill=white)
        facing = -math.cos(ang)
        if facing > 0.02:
            al = int(255 * min(1.0, facing / 0.30))
            side = [px(r1, ang, 0.04), px(1.0, ang, drop * 0.4), px(1.0, ang, drop)]
            lay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            ImageDraw.Draw(lay).line(side, fill=(206, 206, 204, al), width=int(wd * 0.85), joint="curve")
            im.alpha_composite(lay)
        strip.paste(downsample(im, FACE_S, FACE_S), (0, fi * FACE_S))
    return strip


def toggle_patch(name, pos):
    """One rendered toggle position, feathered into the plate at its edges."""
    x0, y0, w, h = ANCH["toggles"][name]["patch"]
    im = Image.open(os.path.join(CHASSIS, "tog_%s_%d.png" % (slug(name), pos))).convert("RGBA")
    if im.size != (w, h):
        raise ValueError("tog_%s_%d.png is %s, anchors.json says %s" % (slug(name), pos, im.size, (w, h)))
    xx, yy = grid(w, h)
    edge = np.minimum(np.minimum(xx, w - xx), np.minimum(yy, h - yy))
    im.putalpha(Image.fromarray((np.clip((edge - 1.0) / 6.0, 0, 1) * 255).astype(np.uint8), "L"))
    return im


def toggle_strip(name):
    """All of a toggle's positions stacked: the film strip of the touch control (frame k = choice k)."""
    x0, y0, w, h = ANCH["toggles"][name]["patch"]
    n = ANCH["toggles"][name]["n"]
    strip = Image.new("RGBA", (w, h * n), (0, 0, 0, 0))
    for k in range(n):
        strip.paste(toggle_patch(name, k), (0, k * h))
    return strip


def toggle_box(name):
    return tuple(ANCH["toggles"][name]["patch"])


def led_center(name):
    return ANCH["leds"][name]


def led_box(name):
    cx, cy = led_center(name)
    return int(round(cx - LED_S / 2)), int(round(cy - LED_S / 2)), LED_S, LED_S


def led_strip_img(name, colour, inverted=False):
    """The status LED's film strip, drawn over the plate's own unlit lens: frame 0 dark (nothing drawn), frame 1 lit.
    inverted swaps the two (ON in momentary mode: the key is down when the value is 0)."""
    x0, y0, w, h = led_box(name)
    cx, cy = led_center(name)
    r = ANCH["led_r"] * SS
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    c = ((cx - x0) * SS, (cy - y0) * SS)
    glow = Image.new("RGBA", big.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse([c[0] - r * 1.5, c[1] - r * 1.5, c[0] + r * 1.5, c[1] + r * 1.5], fill=tuple(colour) + (120,))
    big.alpha_composite(glow.filter(ImageFilter.GaussianBlur(r * 0.5)))
    d = ImageDraw.Draw(big)
    d.ellipse([c[0] - r, c[1] - r * 0.92, c[0] + r, c[1] + r * 0.92], fill=rgba(mix(colour, (255, 255, 255), 0.15)))
    d.ellipse([c[0] - r * 0.55, c[1] - r * 0.5, c[0] + r * 0.55, c[1] + r * 0.5], fill=rgba(mix(colour, (255, 255, 255), 0.7)))
    d.ellipse([c[0] - r * 0.55, c[1] - r * 0.62, c[0] - r * 0.05, c[1] - r * 0.22], fill=(255, 255, 255, 150))
    lit = downsample(big, w, h)
    dark = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    strip = Image.new("RGBA", (w, h * 2), (0, 0, 0, 0))
    strip.paste(lit if inverted else dark, (0, 0))
    strip.paste(dark if inverted else lit, (0, h))
    return strip


def fs_box(name):
    f = ANCH["footswitches"][name]
    x0, x1 = int(f["left"][0]) - 2, int(f["right"][0]) + 3
    y0, y1 = int(f["top"][1]) - 2, int(f["bottom"][1]) + 3
    return x0, y0, x1 - x0, y1 - y0


# ------------------------------------------------------------------------------------------------------------------
# The control deck
# ------------------------------------------------------------------------------------------------------------------
MARGIN = 26                               # wood showing round the deck and the MIDI page's boxes
GAP = 22                                  # wood between the pedal and the deck


def _pedal_right():
    """The pedal's right-most solid pixel on the screen (its side jack), read off the plate."""
    a = np.asarray(Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA"))[..., 3]
    return int(np.where((a > 200).any(axis=0))[0].max())


# the deck: right of the pedal, on the desk
PX, PY = _pedal_right() + GAP, MARGIN
PW, PH = W - MARGIN - PX, HT - 2 * MARGIN
COL_X0, COL_PITCH = PX + 18, (PW - 26) // 4      # Q-Link frames 10 apart
CELL_W = 160
QPAD = 6
ROWS, CELL_H, KNOB = tuple(MARGIN + 78 + 120 * i for i in range(4)), 112, 56
NAME_Y, VAL_Y = 72, 86
VAL_W, VAL_H = 132, 24
STATE = {"Hold": ("HOLDING", "OFF"), "On": ("ENGAGED", "BYPASS"), "Sync": ("MPC TEMPO", "FREE")}


def col_x(c):
    return COL_X0 + c * COL_PITCH + QPAD + (COL_PITCH - 10 - 2 * QPAD - CELL_W) // 2


def switch_img(param, on):
    """A deck switch cell: the hardware seen from above, its state printed in a value slot under the printed name."""
    im = Image.new("RGBA", (CELL_W, CELL_H), (0, 0, 0, 0))
    if param == "Sync":
        big = KNOB * SS
        t = downsample(toggle_disc(big, big / 2, 1 if on else -1, vertical=True), KNOB, KNOB)
        im.alpha_composite(t, ((CELL_W - KNOB) // 2, 2))
    else:
        im.alpha_composite(stomp(KNOB, pressed=on), ((CELL_W - KNOB) // 2, 2))
    im.alpha_composite(value_slot(VAL_W, VAL_H), ((CELL_W - VAL_W) // 2, VAL_Y))
    p = Print(CELL_W, CELL_H)
    word = STATE[param][0 if on else 1]
    col = (255, 96, 80) if (on and param != "Sync") else (VALUE if on else SILVER_DIM)
    p.text((CELL_W / 2, VAL_Y + VAL_H / 2), word, 17, col, track=1.4, path=FONT_SEMI)
    im.alpha_composite(p.flat())
    return im


def deck_notes():
    """The note under the short middle column."""
    return ["SPEED to the middle stops the tape.", "TIME squeezes only on a hold loop.", "M / L: Momentary springs back."]


def desk():
    """Behind everything: the butcher-block desk, lit like the pedal (tools/chassis/desk.png, render_pedal.py --desk)."""
    im = Image.open(os.path.join(CHASSIS, "desk.png")).convert("RGBA")
    if im.size != (W, HT):
        raise ValueError("tools/chassis/desk.png must be %dx%d" % (W, HT))
    return im


def lay_panel(im, pan, x, y):
    """Lay a panel on the desk: a tight contact shadow and a wider soft one, thrown right and down like the pedal's."""
    a = pan.getchannel("A")
    for dx, dy, blur, alpha in ((2, 3, 2.5, 150), (7, 10, 13, 115)):
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        sh.paste((18, 10, 4, alpha), (x + dx, y + dy), a)
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(pan, (x, y))


def draw_deck(im, title, titles, deck, names):
    """The black deck plate with its title, column titles, printed names and value slots (the live values are the MPC's)."""
    lay_panel(im, deck_panel(PW, PH), PX, PY)
    sc = screw(14)
    for sx, sy in ((PX + 20, PY + 20), (PX + PW - 20, PY + 20), (PX + 20, PY + PH - 20), (PX + PW - 20, PY + PH - 20)):
        im.alpha_composite(sc, (sx - 7, sy - 7))
    p = Print(W, HT)
    for wd in deck:
        if wd["kind"] == "dknob":
            im.alpha_composite(value_slot(VAL_W, VAL_H), (wd["x"] + (CELL_W - VAL_W) // 2, wd["y"] + VAL_Y))
        p.text((wd["x"] + CELL_W / 2, wd["y"] + NAME_Y), names[wd["param"]], 16, SILVER, track=1.6, path=FONT_ARCHIVO)
    p.text((COL_X0 + 16, PY + 34), title, 26, SILVER, track=2.0, anchor="lm", path=FONT_ARCHIVO)
    p.line([(COL_X0 + 8, PY + 51), (COL_X0 + 4 * COL_PITCH - 14, PY + 51)], width=1.2, fill=SILVER_DIM)
    for c, t in enumerate(titles):
        p.text((col_x(c) + CELL_W / 2, PY + 63), t, 15, RED, track=1.8, path=FONT_SEMI)
    for i, t in enumerate(deck_notes()):
        p.text((col_x(1) + CELL_W / 2, ROWS[3] + 26 + i * 24), t, 15, SILVER_DIM, track=0.5, path=FONT_SEMI)
    im.alpha_composite(p.flat())
    mw = 74
    gc_mark.stamp(im, PX + PW - 30 - mw, PY + 22, mw, SILVER)
    q = Print(W, HT)
    q.text((PX + PW - 30 - mw - 16, PY + 34), "Q-LINK COLUMNS", 15, SILVER_DIM, track=1.8, anchor="rm", path=FONT_SEMI)
    im.alpha_composite(q.flat())
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
FACE_COLS = [["Speed", "Blend", "Hold M/L", "Hold"], ["Time", "Hold Mode", "Direction"], ["Pitch", "Rand", "On M/L", "On"],
             ["Level", "Splice", "Sync", "Hold Style"]]
TITLES = ("SPEED + HOLD", "TIME + SWITCHES", "PITCH + ON", "OUTBOARD (OURS)")
NAMES = {"Speed": "SPEED", "Time": "TIME", "Pitch": "PITCH", "Blend": "BLEND", "Rand": "RAND", "Hold M/L": "HOLD M / L",
         "On M/L": "ON M / L", "Hold Mode": "HOLD MODE", "Direction": "DIR", "Hold": "HOLD", "On": "ON", "Level": "LEVEL",
         "Splice": "SPLICE", "Sync": "SYNC", "Hold Style": "HOLD STYLE"}
SWITCHES = ("Hold", "On", "Sync")
M_L = {"Hold": "Hold M/L", "On": "On M/L"}        # the M / L switch that picks a footswitch's behaviour
INVERTED = ("On",)                                 # ON momentary: the key is down at value 0, its images swap
LEVER_DRAG = {"Hold M/L": "Horizontal", "On M/L": "Horizontal", "Hold Mode": "Vertical", "Direction": "Vertical"}
LED_COLOUR = {"Hold": (255, 70, 56), "On": (70, 150, 255)}


def face_widgets():
    """The live parts on the 3D pedal: knob pointers, the four mini toggles, the status LEDs, the two footswitches."""
    wg = []
    for name in ("Hold Mode", "Direction", "Hold M/L", "On M/L"):     # first: the patches sit under the knob pointers
        x0, y0, w, h = toggle_box(name)
        wg.append(dict(kind="lever", param=name, x=x0, y=y0, cw=w, ch=h, strip="tog_%s.png" % slug(name),
                       frames=ANCH["toggles"][name]["n"], drag=LEVER_DRAG[name]))
    for p in FACE_KNOBS:
        x, y = face_origin(p)
        wg.append(dict(kind="face", param=p, x=x, y=y, cw=FACE_S, ch=FACE_S, strip="face_%s.png" % p.lower()))
    for p in ("Hold", "On"):
        x, y, w, h = led_box(p)
        wg.append(dict(kind="led", param=p, x=x, y=y, cw=w, ch=h, ml=M_L[p], inv=p in INVERTED, strip="led_%s.png" % p.lower()))
    for p in ("Hold", "On"):
        x, y, w, h = fs_box(p)
        wg.append(dict(kind="stomp", param=p, x=x, y=y, cw=w, ch=h, ml=M_L[p], inv=p in INVERTED, on="stomp_clear.png",
                       off="stomp_clear.png", tag="footswitch"))
    return wg


def deck_widgets():
    wg = []
    for c, params in enumerate(FACE_COLS):
        for r, p in enumerate(params):
            x, y = col_x(c), ROWS[r]
            if p in SWITCHES:
                wg.append(dict(kind="stomp", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, ml=M_L.get(p), inv=p in INVERTED,
                               on="deck_%s_on.png" % p.lower(), off="deck_%s_off.png" % p.lower(), tag="deck", col=c))
            else:
                wg.append(dict(kind="dknob", param=p, x=x, y=y, cw=CELL_W, ch=CELL_H, kx=(CELL_W - KNOB) // 2, ky=2, size=KNOB,
                               strip="knob_deck.png", col=c))
    return wg


def column_rects(deck):
    rects = []
    for c in sorted({wd["col"] for wd in deck}):
        boxes = [(wd["x"], wd["y"], wd["cw"], wd["ch"]) for wd in deck if wd["col"] == c]
        l = min(b[0] for b in boxes) - QPAD
        t = min(b[1] for b in boxes) - QPAD
        r = max(b[0] + b[2] for b in boxes) + QPAD
        btm = max(b[1] + b[3] for b in boxes) + QPAD
        rects.append("%d %d %d %d" % (l, t, r - l, btm - t))
    return rects


def draw_page():
    """The PEDAL background: the desk, the rendered plate, then the deck (so the pedal's shadow never dims its print)."""
    plate = Image.open(os.path.join(CHASSIS, "pedal.png")).convert("RGBA")
    if plate.size != (W, HT):
        raise ValueError("tools/chassis/pedal.png must be %dx%d" % (W, HT))
    im = desk()
    im.alpha_composite(plate)
    return draw_deck(im, "THE PEDAL", TITLES, deck_widgets(), NAMES)
