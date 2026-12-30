"""The Warpz face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the texture)

A charcoal powder-coat box covered in shards of fine hatching, after the real pedal's layout (briefs/Warpz-ref, never
shipped). Our spin: the sheet the shards are cut from is TWISTED around the reel between the two footswitches, so every
crease and hatch line bends like tape pulled round a capstan; the yellow shards along the top ridge are the leader tape.
White print, a wide WARPZ wordmark, and our Greasy.wtf mark in red where the maker's signature stands on the real box.
Everything is drawn from code with fixed seeds. Nothing is traced or copied. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import gc_mark  # noqa: E402

K = 5                                                # texture pixels per face unit
FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_WORD = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

BASE = (74, 74, 78)                                  # the powder coat (the 3D box uses the same colour)
INK = (14, 14, 16)
LIGHT = (116, 116, 120)
YELLOW = (226, 200, 52)
WHITE = (242, 242, 238)
EDGE = (12, 12, 14)
RED = (208, 36, 34)
NSEED = 96


def font(path, size, weight=None):
    f = ImageFont.truetype(path, int(round(size * K)))
    if weight:
        f.set_variation_by_name(weight)
    return f


def value_noise(w, h, cell, rng):
    small = rng.random((h // cell + 3, w // cell + 3)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8), "L").resize((w + 2 * cell, h + 2 * cell), Image.BICUBIC)
    return np.asarray(im.crop((cell, cell, cell + w, cell + h)), np.float32) / 255.0


def twisted(X, Y):
    """Face-unit coordinates -> the sheet's coordinates: twisted about the reel, the twist dying away with distance."""
    fx, fy = G.TWIST
    dx, dy = X - fx, Y - fy
    r = np.hypot(dx, dy)
    a = 1.35 * np.exp(-r / 150.0)
    c, s = np.cos(a), np.sin(a)
    return fx + dx * c - dy * s, fy + dx * s + dy * c


def hatch_layers(w, h):
    """Returns (dark hatch strength, light hatch strength, yellow hatch strength, crease strength), each w x h in 0..1."""
    rng = np.random.default_rng(20261214)
    sw, sh = w // 2, h // 2                                    # the shards are found at half size
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    X, Y = (xx + 0.5) * 2.0 / K, (yy + 0.5) * 2.0 / K          # face units
    TX, TY = twisted(X, Y)
    seeds = np.stack([rng.random(NSEED) * G.FW, rng.random(NSEED) * G.FH], 1).astype(np.float32)
    d1 = np.full((sh, sw), 1e9, np.float32)
    d2 = np.full((sh, sw), 1e9, np.float32)
    idx = np.zeros((sh, sw), np.int32)
    for i, (sx_, sy_) in enumerate(seeds):
        d = np.hypot(TX - sx_, TY - sy_)
        better = d < d1
        d2 = np.where(better, d1, np.minimum(d2, d))
        idx = np.where(better, i, idx)
        d1 = np.where(better, d, d1)
    crease = np.clip(1.0 - (d2 - d1) / 1.4, 0.0, 1.0)         # near a boundary between two shards
    ang = rng.random(NSEED) * math.pi
    pitch = 1.5 + rng.random(NSEED) * 1.5                       # face units between hatch lines
    kind = rng.random(NSEED)
    sv = seeds[:, 1]
    # shard type: 0 plain, 1 dark hatch, 2 light hatch; yellow on the top ridge
    typ = np.where(kind < 0.24, 0, np.where(kind < 0.70, 1, 2))
    yellow = (sv > 40) & (sv < 112) & (kind > 0.30)
    typ = np.where(yellow, 3, typ)
    a_i, p_i, t_i = ang[idx], pitch[idx], typ[idx]
    phase = (TX * np.cos(a_i) + TY * np.sin(a_i)) / p_i
    line = np.clip((0.5 - np.abs((phase % 1.0) - 0.5) * 2.0 + 0.30) * 3.0, 0.0, 1.0)   # a thin bright line per period
    dark = line * (t_i == 1) + 0.35 * line * (t_i == 2)
    light = line * (t_i == 2)
    yel = line * (t_i == 3) + 0.18 * (t_i == 3)
    def up(a):
        return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8), "L").resize((w, h), Image.BILINEAR), np.float32) / 255.0
    return up(dark), up(light), up(yel), up(crease)


def reel(layer):
    """A small wound reel of tape on the twist point: wound rings, three spokes, a hub."""
    d = ImageDraw.Draw(layer)
    cx, cy = G.TWIST[0] * K, G.TWIST[1] * K
    for i, r in enumerate(range(15, 5, -1)):
        d.ellipse([cx - r * K, cy - r * K, cx + r * K, cy + r * K], outline=(18, 18, 20, 255) if i % 2 == 0 else (110, 110, 114, 255),
                  width=max(1, int(0.8 * K)))
    d.ellipse([cx - 6 * K, cy - 6 * K, cx + 6 * K, cy + 6 * K], fill=(26, 26, 28, 255), outline=(150, 150, 154, 255), width=int(0.8 * K))
    for k in range(3):
        a = math.radians(90 + 120 * k)
        d.line([(cx, cy), (cx + 5 * K * math.cos(a), cy + 5 * K * math.sin(a))], fill=(150, 150, 154, 255), width=int(1.2 * K))
    d.ellipse([cx - 2.2 * K, cy - 2.2 * K, cx + 2.2 * K, cy + 2.2 * K], fill=(210, 210, 206, 255))


def lettering(layer):
    d = ImageDraw.Draw(layer)
    edge = max(1, int(0.55 * K))

    def put(xy, s, fnt, anchor="mm", track=0.0, fill=WHITE):
        if track:
            ws = [d.textlength(ch, font=fnt) for ch in s]
            total = sum(ws) + track * K * (len(s) - 1)
            x = xy[0] * K - (total / 2 if anchor[0] == "m" else (total if anchor[0] == "r" else 0))
            for ch, w_ in zip(s, ws):
                d.text((x, xy[1] * K), ch, font=fnt, fill=fill + (255,), anchor="l" + anchor[1], stroke_width=edge, stroke_fill=EDGE + (255,))
                x += w_ + track * K
        else:
            d.text((xy[0] * K, xy[1] * K), s, font=fnt, fill=fill + (255,), anchor=anchor, stroke_width=edge, stroke_fill=EDGE + (255,))

    big = font(FONT_SEMI, 21)
    small = font(FONT_SEMI, 15)
    for name, (u, v) in (("SPEED", G.KNOBS["Speed"]), ("TIME", G.KNOBS["Time"]), ("PITCH", G.KNOBS["Pitch"])):
        put((u, 134), name, big, track=1.6)
    put((G.KNOBS["Blend"][0], 158), "BLEND", big, track=1.6)
    put((G.KNOBS["Rand"][0], 158), "RAND", big, track=1.6)
    hx, hy = G.TOGGLES["Hold Mode"][:2]
    dx, dy = G.TOGGLES["Direction"][:2]
    put((hx, hy - 41), "HOLD", small, track=1.2)
    put((dx, dy - 41), "DIR", small, track=1.2)
    for k, t in enumerate(("OVR", "REC", "NXT")):
        put((hx - 17, hy - 16 + 16 * k), t, small, anchor="rm", track=0.6)
    for k, t in enumerate(("FWD", "ALT", "REV")):
        put((dx + 17, dy - 16 + 16 * k), t, small, anchor="lm", track=0.6)
    for key in ("Hold M/L", "On M/L"):
        u, v, _, _ = G.TOGGLES[key]
        put((u - 27, v + 1), "M", small, anchor="rm")
        put((u + 27, v + 1), "L", small, anchor="lm")
    put((G.FS["Hold"][0] + 52, G.FS["Hold"][1]), "HOLD", font(FONT_SEMI, 17), anchor="lm", track=0.8)
    put((G.FS["On"][0] - 52, G.FS["On"][1]), "ON", font(FONT_SEMI, 17), anchor="rm", track=0.8)
    # the control strip at the top
    put((G.FW / 2.0, 30), "CTRL", small, track=1.4)
    for sx_, up in ((G.FW / 2.0 - 62, True), (G.FW / 2.0 + 62, False)):
        t = [(sx_, 24), (sx_ - 8, 37), (sx_ + 8, 37)] if up else [(sx_, 37), (sx_ - 8, 24), (sx_ + 8, 24)]
        d.polygon([(x * K, y * K) for x, y in t], fill=WHITE + (255,))
    # the wordmark: a wide geometric sans, spaced out
    wf = font(FONT_WORD, 56, "Bold")
    put((G.FW / 2.0 + 2, 372), "WARPZ", wf, track=7.0)


def paint():
    w, h = G.FW * K, G.FH * K
    rng = np.random.default_rng(31)
    dark, light, yel, crease = hatch_layers(w, h)
    cloud = value_noise(w, h, 40 * K // 5, rng) - 0.5
    grain = value_noise(w, h, 2, rng) - 0.5                    # the powder coat's fine texture
    col = np.array(BASE, np.float32)[None, None, :] * (1.0 + 0.10 * cloud + 0.10 * grain)[..., None]
    for layer, rgb, amt in ((dark, INK, 0.80), (light, LIGHT, 0.45), (yel, YELLOW, 0.95)):
        m = (layer * amt)[..., None]
        col = col * (1 - m) + np.array(rgb, np.float32)[None, None, :] * m
    m = (crease * 0.55)[..., None]
    col = col * (1 - m) + np.array((20, 20, 22), np.float32)[None, None, :] * m
    base = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    reel(layer)
    lettering(layer)
    # our Greasy.wtf mark, in red, where the maker's signature stands
    mw = 118
    m = gc_mark.mask(int(mw * K))
    ink = Image.new("RGBA", m.size, RED + (255,))
    ink.putalpha(m)
    plate = Image.new("RGBA", (int((mw + 14) * K), int((mw / gc_mark.ASPECT + 12) * K)), (0, 0, 0, 0))
    ImageDraw.Draw(plate).rounded_rectangle([0, 0, plate.width - 1, plate.height - 1], radius=6 * K, fill=(16, 16, 18, 235))
    layer.alpha_composite(plate, (int(17 * K), int(472 * K)))
    layer.alpha_composite(ink, (int(24 * K), int(478 * K)))
    base.alpha_composite(layer)
    return base.convert("RGB")


if __name__ == "__main__":
    out_dir = os.path.join(HERE, "chassis")
    os.makedirs(out_dir, exist_ok=True)
    im = paint()
    im.save(os.path.join(out_dir, "face.png"), optimize=True)
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(out_dir, "face.png")))
