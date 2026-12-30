#!/usr/bin/env python3
"""Warpz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The PEDAL page is the real pedal's face, upright and at its own proportions (reskin 2026-12-08, 0.1.2): a charcoal
powder-coat box covered in facets of fine hatching, a band of yellow hatching behind the top knob row, six matte black
knobs (a wide skirt, a ten-sided cap, a fat white pointer bar), two chrome mini toggles, two tiny M / L toggles, frosted
LEDs, a wide white wordmark, two chrome footswitches and a red signature. Everything solid is a height map lit
from the top left (the matte parts) or mapped through a chrome environment (the metal), supersampled 4x.

Our spin: the hatching is ours and it WARPS. The facets are cut on a flat sheet (a random shatter), then the sheet is
twisted around a point between the two footswitches, so every crease and every hatch line bends like tape pulled round
a capstan; a small reel of wound tape sits on that point. The yellow facets along the top ridge are the leader tape.
Our Greasy.wtf logo in red stands where the maker's signature stands. No brand, logo, product name or
artwork of the real pedal anywhere. The outboard box (ours: LEVEL, SPLICE, SYNC, HOLD STYLE and the notes) carries the
far field of the same twisted sheet, much quieter.

Three tabs (function keys):
  PEDAL   the face as three vertical strips, each one Q-Link bank (a column: knobs, then toggle, then footswitch),
          plus the outboard column D.
  MIDI    the pedal's MIDI-only functions as touch controls (EXPRESSION, LOOP DECAY, SEMITONE, GLIDE, DRIFT) and our
          RAMP, beside the CC chart. Same materials.
  BENT    the circuit-bent tape board (tools/bent_board.py, shared by the family; tools/bent_spec.py), two Q-Link
          columns: Capstan, Pinch, Azimuth, Bias | Sand, Leak, Rails, BEND. Not touched by the reskin.

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws values in Titillium Web). Deterministic: every random choice has a fixed seed.

Needs Pillow and numpy.

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys
import textwrap

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import pedal3d as P3  # noqa: E402  the PEDAL page: a 3D plate with live parts and a control deck
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")    # OFL (OFL.txt)
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_WORD = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")                   # OFL (OFL-Montserrat.txt), the wordmark

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/warp_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Speed", "Time", "Pitch", "Blend", "Rand", "Hold Mode", "Direction", "Hold M/L", "On M/L", "Hold", "On",
          "Drift", "Loop Decay", "Semitone", "Glide", "Expression", "Splice", "Sync", "Hold Style", "Ramp",
          "Capstan", "Pinch", "Azimuth", "Bias", "Sand", "Leak", "Rails", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Hold Mode": ["Next", "Replace", "Overdub"], "Direction": ["Reverse", "Alternate", "Forward"],
           "Hold M/L": ["Momentary", "Latching"], "On M/L": ["Momentary", "Latching"], "Hold Style": ["Pedal", "Gate"],
           "Rails": ["9V", "6V", "Starve"]}
BOOLS = ["Hold", "On", "Drift", "Sync", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the photo of the real face) and geometry
# ------------------------------------------------------------------------------------------------------------------
BODY_TOP = (112, 112, 116)    # charcoal powder coat where the light hits it (top of the photo)
BODY_BOT = (54, 54, 58)       # and where it falls off (bottom)
OUT_TOP = (88, 88, 92)        # the outboard box: the same paint, a stop darker and flatter
OUT_BOT = (50, 50, 54)
INK = (15, 15, 17)            # the black print
YELLOW = (232, 206, 58)       # the yellow hatching (mustard, not acid)
YELLOW_DK = (120, 100, 14)
LAB = (244, 244, 240)         # white print
LAB_SOFT = (190, 190, 186)
EDGE = (10, 10, 12)           # the dark edge the real print has round every letter
RED = (208, 36, 34)           # the signature
RED_DK = (96, 10, 12)
RED_HI = (255, 138, 120)
VAL_TEXT = (244, 240, 222)    # live values (drawn by the MPC) in their engraved slots
GREEN_LED = (80, 230, 110)
RED_LED = (255, 80, 60)
BLUE_LED = (60, 180, 255)
BG_TOP, BG_BOT = (26, 26, 27), (10, 10, 11)
W, HT = 1280, 628
SS = 4                        # hardware supersampling
AS = 3                        # artwork supersampling

# The pedal: 420 x 594 (the real face is about 0.67 wide for its height; three Q-Link frames need 0.71)
FACE_X, FACE_Y, FACE_W, FACE_H = 16, 30, 420, 594
COL = (FACE_X + 64, FACE_X + 210, FACE_X + 356)         # the three strips: SPEED / TIME / PITCH
OUT_X, OUT_W = 456, 810                                 # the outboard box (ours)
COL_D = OUT_X + 92
KNOB, KNOB_VIS = 104, 84      # film-strip cell and the skirt's diameter inside it (the rest is its shadow)
MIDI_KNOB, MIDI_VIS = 94, 74
ICON_Y = 57
K1Y, K2Y = 124, 284           # knob rows
NAME1_Y, NAME2_Y = 207, 229   # SPEED / TIME / PITCH, then BLEND / RAND above their knobs
CAP_Y = 247                   # HOLD / DIR captions
TOG_Y = K2Y
LED_Y = 373
ML_Y = 409
WORD_Y = 436
FS_Y = 526
SIG_Y = 598
FS, FS_VIS = 100, 86
TOG = 46
VAL_H, VAL_GAP = 22, 5        # the value slot under a knob
VAL_W = 92
SYNC_Y = 402
STYLE_Y = 504
WARP_F = (FACE_X + FACE_W / 2.0, float(FS_Y))            # the point the sheet is twisted around
WARP_A, WARP_R = 1.4, 190.0                              # twist at the point (radians) and how fast it dies away (px)
REEL_R = 31.0


def font(path, size, weight=None):
    f = ImageFont.truetype(path, size)
    if weight is not None:
        f.set_variation_by_axes([weight])
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm", stroke=0, dx=0.0, dy=0.0):
    """Text with letter spacing. anchor 'mm' = centred on xy; 'lm' / 'rm' = left / right edge at xy, vertically centred."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        if stroke:
            d.text((x + dx, y + dy), ch, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=fill)
        else:
            d.text((x + dx, y + dy), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def printed(d, xy, text, fnt, fill=LAB, track=1.5, anchor="mm", edge=1, a=255):
    """White print the way the real face has it: every letter sits in a dark edge, a little heavier to the lower right."""
    if edge:
        tracked(d, xy, text, fnt, rgba(EDGE, 150), track, anchor, stroke=edge, dx=1.0, dy=1.0)
        tracked(d, xy, text, fnt, rgba(EDGE, 215), track, anchor, stroke=edge)
    return tracked(d, xy, text, fnt, rgba(fill, a), track, anchor)


# ------------------------------------------------------------------------------------------------------------------
# Rendering core: signed distances, height maps, one top-left light, a chrome environment
# ------------------------------------------------------------------------------------------------------------------
_L = np.array([-0.46, -0.62, 0.64])
_L /= np.linalg.norm(_L)
_HV = _L + np.array([0.0, 0.0, 1.0])
_HV /= np.linalg.norm(_HV)
F32 = np.float32


def grid(w, h, cx=None, cy=None):
    """Pixel-centre coordinates relative to (cx, cy)."""
    yy, xx = np.mgrid[0:h, 0:w].astype(F32)
    return xx + 0.5 - (w / 2.0 if cx is None else cx), yy + 0.5 - (h / 2.0 if cy is None else cy)


def cov(d):
    """Antialiased coverage of a shape from its signed distance in pixels (negative inside)."""
    return np.clip(0.5 - d, 0.0, 1.0)


def soft(d, width, power=1.7):
    """A soft shadow's alpha from the distance to the shape that casts it."""
    return np.clip(1.0 - d / width, 0.0, 1.0) ** power


def sd_box(x, y, hw, hh, r=0.0):
    qx, qy = np.abs(x) - (hw - r), np.abs(y) - (hh - r)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - r


def sd_hex(x, y, apothem, rot=0.0):
    d = None
    for k in range(3):
        a = rot + k * math.pi / 3
        e = np.abs(x * math.cos(a) + y * math.sin(a)) - apothem
        d = e if d is None else np.maximum(d, e)
    return d


def sd_capsule(x, y, x0, y0, x1, y1, r0, r1):
    """Distance to a tapered capsule (a lever seen from the front); also returns the position along it, 0..1."""
    vx, vy = x1 - x0, y1 - y0
    ln = vx * vx + vy * vy
    t = np.clip(((x - x0) * vx + (y - y0) * vy) / ln, 0.0, 1.0) if ln > 1e-9 else np.zeros_like(x)
    rad = r0 + (r1 - r0) * t
    dist = np.hypot(x - (x0 + vx * t), y - (y0 + vy * t))
    return dist - rad, dist, rad, t


def dome(d, bevel, height, rounded=True):
    """Height of a raised shape: 0 at its edge (d = 0), `height` once `bevel` inside."""
    t = np.clip(-d / max(bevel, 1e-6), 0.0, 1.0)
    return height * (np.sqrt(1.0 - (1.0 - t) ** 2) if rounded else t)


def shade(Hm, amb=0.55, gloss=0.12, shin=16):
    """(diffuse factor, specular add) of a height map under the top-left light; a flat surface gets (1, 0)."""
    gy, gx = np.gradient(Hm.astype(F32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    nx, ny, nz = -gx * inv, -gy * inv, inv
    diff = np.clip(nx * _L[0] + ny * _L[1] + nz * _L[2], 0.0, None)
    sh = (amb + (1.0 - amb) * diff) / (amb + (1.0 - amb) * _L[2])
    sp = np.clip(nx * _HV[0] + ny * _HV[1] + nz * _HV[2], 0.0, 1.0) ** shin - _HV[2] ** shin
    return sh.astype(F32), (255.0 * gloss * np.clip(sp, 0.0, None)).astype(F32)


_CH_C = [-1.0, -0.66, -0.34, -0.10, 0.0, 0.09, 0.22, 0.40, 0.62, 0.82, 1.0]
_CH_V = [222, 255, 236, 212, 202, 168, 84, 34, 92, 150, 176]


def chrome(Hm):
    """Chrome: the surface normal looks up a studio environment (white above and left, a dark band, floor bounce)."""
    gy, gx = np.gradient(Hm.astype(F32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    c = (-0.80 * gy - 0.44 * gx) * inv          # < 0 faces the light, > 0 faces away
    return np.interp(c, _CH_C, _CH_V).astype(F32)


def g3(v, tint=(1.0, 1.0, 1.015)):
    return np.stack([v * tint[0], v * tint[1], v * tint[2]], axis=-1)


def over(dst_rgb, dst_a, src_rgb, src_a):
    """src over dst, straight alpha."""
    a = src_a + dst_a * (1.0 - src_a)
    rgb = (src_rgb * src_a[..., None] + dst_rgb * (dst_a * (1.0 - src_a))[..., None]) / np.maximum(a, 1e-6)[..., None]
    return rgb, a


def pool(a, s):
    """Box-filter downsample by s."""
    h, w = a.shape[0] // s, a.shape[1] // s
    if a.ndim == 2:
        return a[:h * s, :w * s].reshape(h, s, w, s).mean(axis=(1, 3))
    return a[:h * s, :w * s].reshape(h, s, w, s, a.shape[2]).mean(axis=(1, 3))


def sprite(rgb, alpha, s=SS):
    """Supersampled straight-alpha float layers -> an RGBA image (pooled premultiplied, so no dark fringes)."""
    a = pool(alpha, s)
    pm = pool(rgb * alpha[..., None], s) / np.maximum(a, 1e-6)[..., None]
    out = np.zeros(a.shape + (4,), np.uint8)
    out[..., :3] = np.clip(pm + 0.5, 0, 255)
    out[..., 3] = np.clip(a * 255.0 + 0.5, 0, 255)
    return Image.fromarray(out, "RGBA")


def blur3(a):
    """A light 5-tap blur (sigma about 0.8) for float arrays."""
    for ax in (0, 1):
        a = 0.40 * a + 0.24 * (np.roll(a, 1, ax) + np.roll(a, -1, ax)) + 0.06 * (np.roll(a, 2, ax) + np.roll(a, -2, ax))
    return a


# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, vis, frames=127, sweep=300.0):
    """The pedal's knob from above: a wide matte skirt, a ten-sided cap with a flat top, a fat white pointer bar that
    runs from the middle of the cap out over its edge. The whole cap turns; the light does not."""
    big = size * SS
    R = vis * SS / 2.0
    x, y = grid(big, big)
    dx, dy = x / R, y / R
    r = np.hypot(dx, dy)
    th = np.arctan2(dy, dx)
    rng = np.random.default_rng(7)
    grain = blur3(rng.normal(0.0, 1.0, (big, big)).astype(F32)) * 2.2
    # the skirt: a low flange with a rounded lip, rising a little toward the cap
    Hs = dome(r - 1.0, 0.15, 0.15) + 0.06 * np.clip(1.0 - r, 0.0, 1.0)
    body_a = cov((r - 1.0) * R)
    # its shadow on the face: a tight contact ring and a soft one thrown down and to the right
    sh_a = np.maximum(0.62 * soft((np.hypot(dx - 0.09, dy - 0.15) - 0.98) * R, 0.30 * R),
                      0.55 * soft((r - 1.0) * R, 0.07 * R, 1.2))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    seg = 2 * math.pi / 10
    for fi in range(frames):
        a = math.radians(-90 - sweep / 2 + sweep * fi / (frames - 1))
        tt = np.mod(th - a + seg / 2, seg) - seg / 2
        rc = 0.62 * math.cos(math.pi / 10) / np.cos(tt)          # a decagon, one flat under the pointer
        dcap = r - rc
        tc = np.clip(-dcap / 0.105, 0.0, 1.0)
        Hc = 0.46 * tc + 0.03 * np.clip((0.47 - r) / 0.03, 0.0, 1.0)   # the draft of the sides, then the raised top disc
        sh, sp = shade((Hs + Hc) * R * 1.15, amb=0.46, gloss=0.16, shin=9)
        side = cov(dcap * R) * (1.0 - np.clip((tc - 0.86) / 0.14, 0.0, 1.0))
        top = np.clip((tc - 0.86) / 0.14, 0.0, 1.0)
        knurl = 0.5 + 0.5 * np.cos(th * 30.0)
        alb = 27.0 + 20.0 * side * (0.55 + 0.45 * knurl) + 20.0 * top + grain
        v = alb * sh + sp
        tick = np.clip(np.cos(th * 44.0), 0.0, 1.0) ** 2.5
        band = np.clip((r - 0.66) / 0.05, 0.0, 1.0) * np.clip((0.985 - r) / 0.04, 0.0, 1.0)
        lit_ = 0.35 + 0.65 * np.clip(0.5 + 0.5 * np.cos(th + 2.2), 0.0, 1.0) ** 1.5      # ticks facing the top-left glint
        v = v + band * (22.0 + 95.0 * tick * lit_) - band * 10.0 * (1.0 - tick)
        v *= 1.0 - 0.42 * np.clip(1.0 - dcap / 0.11, 0.0, 1.0) * (dcap > 0)      # the cap's shade on the skirt
        v *= 1.0 - 0.10 * np.clip((r - 0.86) / 0.14, 0.0, 1.0)
        # the pointer bar
        u = dx * math.cos(a) + dy * math.sin(a)
        w_ = -dx * math.sin(a) + dy * math.cos(a)
        pd = sd_box(u - 0.56, w_, 0.345, 0.105, 0.03) * R
        us = (dx - 0.03) * math.cos(a) + (dy - 0.05) * math.sin(a)
        ws = -(dx - 0.03) * math.sin(a) + (dy - 0.05) * math.cos(a)
        v *= 1.0 - 0.55 * soft(sd_box(us - 0.56, ws, 0.345, 0.105, 0.03) * R, 0.05 * R)
        pm = cov(pd)
        pv = 247.0 - 14.0 * np.clip((dx * 0.46 + dy * 0.62 + 0.3), 0.0, 1.0) + 6.0 * np.clip(-pd / (0.05 * R), 0.0, 1.0)
        v = v * (1.0 - pm) + pv * pm
        rgb, al = over(np.zeros((big, big, 3), F32), sh_a, g3(v), body_a)
        strip.paste(sprite(rgb, al), (0, fi * size))
    return strip


def pill_button(text, on, w, h):
    """SYNC / DRIFT: a lit key in a dark bezel (yellow lens when on)."""
    bw, bh = w * SS, h * SS
    x, y = grid(bw, bh)
    d_out = sd_box(x, y, bw / 2 - SS, bh / 2 - SS, 7 * SS)
    d_in = d_out + 3 * SS
    Hm = dome(d_in, 4 * SS, 3.0 * SS)
    sh, sp = shade(Hm, amb=0.6, gloss=0.35, shin=14)
    if on:
        c = np.array(YELLOW, F32)
        lens = c[None, None, :] * (0.86 + 0.20 * np.clip(1.0 - np.abs(y) / (bh * 0.5), 0.0, 1.0))[..., None] * sh[..., None] + sp[..., None]
    else:
        lens = g3(46.0 * sh + sp * 0.6)
    rgb, al = over(g3(np.full((bh, bw), 9.0, F32)), cov(d_out), lens, cov(d_in))
    im = sprite(rgb, al)
    d = ImageDraw.Draw(im, "RGBA")
    fnt = font(FONT_SEMI, int(h * 0.46))
    if on:
        tracked(d, (w / 2, h / 2), text, fnt, rgba((26, 24, 8)), track=1.4)
    else:
        tracked(d, (w / 2, h / 2), text, fnt, rgba(mix(YELLOW, LAB_SOFT, 0.55)), track=1.4)
    return im


# ------------------------------------------------------------------------------------------------------------------
# The artwork: a shattered sheet of hatching, twisted round WARP_F
# ------------------------------------------------------------------------------------------------------------------
def unwarp(X, Y):
    """Screen -> the flat sheet: undo the twist (a rotation round WARP_F that dies away with distance)."""
    dx, dy = X - WARP_F[0], Y - WARP_F[1]
    r = np.hypot(dx, dy)
    phi = WARP_A * np.exp(-r / WARP_R)
    c, s = np.cos(phi), np.sin(phi)
    return WARP_F[0] + c * dx - s * dy, WARP_F[1] + s * dx + c * dy, r


def warp_pt(qx, qy):
    """The flat sheet -> screen (one point)."""
    dx, dy = qx - WARP_F[0], qy - WARP_F[1]
    phi = -WARP_A * math.exp(-math.hypot(dx, dy) / WARP_R)
    c, s = math.cos(phi), math.sin(phi)
    return WARP_F[0] + c * dx - s * dy, WARP_F[1] + s * dx + c * dy


def _area(p):
    return 0.5 * abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p))))


def _split(poly, px, py, nx, ny):
    a, b = [], []
    n = len(poly)
    for i in range(n):
        p0, p1 = poly[i], poly[(i + 1) % n]
        d0 = (p0[0] - px) * nx + (p0[1] - py) * ny
        d1 = (p1[0] - px) * nx + (p1[1] - py) * ny
        if d0 >= 0:
            a.append(p0)
        if d0 <= 0:
            b.append(p0)
        if d0 * d1 < 0:
            t = d0 / (d0 - d1)
            q = (p0[0] + t * (p1[0] - p0[0]), p0[1] + t * (p1[1] - p0[1]))
            a.append(q)
            b.append(q)
    return a, b


def shatter(bbox, seed, target):
    """Cut a rectangle into convex shards with random straight creases (a crumpled sheet, flattened)."""
    rnd = random.Random(seed)
    x0, y0, x1, y1 = bbox
    out = []
    stack = [([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], 0)]
    while stack:
        poly, depth = stack.pop()
        a = _area(poly)
        if depth >= 16 or a < target * rnd.uniform(0.40, 2.6):
            out.append(poly)
            continue
        xs, ys = [p[0] for p in poly], [p[1] for p in poly]
        cx, cy = sum(xs) / len(xs), sum(ys) / len(ys)
        bw, bh = max(xs) - min(xs), max(ys) - min(ys)
        for _ in range(10):
            ang = rnd.uniform(0, math.pi)
            px, py = cx + rnd.uniform(-0.24, 0.24) * bw, cy + rnd.uniform(-0.24, 0.24) * bh
            A, B = _split(poly, px, py, math.cos(ang), math.sin(ang))
            if len(A) >= 3 and len(B) >= 3 and min(_area(A), _area(B)) > 0.13 * a:
                stack.append((A, depth + 1))
                stack.append((B, depth + 1))
                break
        else:
            out.append(poly)
    return out


RIDGE = [(0.0, 0.205), (0.25, 0.185), (0.5, 0.165), (0.75, 0.15), (1.0, 0.135)]
FLOOR = [(0.0, 0.95), (0.12, 0.965), (0.33, 0.96), (0.5, 0.975), (0.67, 0.96), (0.88, 0.965), (1.0, 0.95)]


def _interp(pts, x):
    return float(np.interp(x, [p[0] for p in pts], [p[1] for p in pts]))


def face_classify(cx, cy, verts, rnd):
    """What a shard of the face is, from where it lands on screen: bare paint (None), yellow leader, black hatch, solid."""
    fx, fy = (cx - FACE_X) / FACE_W, (cy - FACE_Y) / FACE_H
    vf = [((vx - FACE_X) / FACE_W, (vy - FACE_Y) / FACE_H) for vx, vy in verts]
    ridge, floor = _interp(RIDGE, fx), _interp(FLOOR, fx)
    roll = rnd.random()
    if fy < ridge or fy > floor or any(v[0] < 0.022 or v[0] > 0.978 for v in vf):
        return None
    if any(v[1] < 0.100 or v[1] > 0.975 for v in vf):
        return None
    if fy < ridge + 0.085:
        return "yellow"
    if roll < 0.04:
        return None
    if roll < 0.10:
        return "solid"
    return "hatch"


def hatch_art(sx0, sy0, w, h, seed, target, classify, gain=1.0, reel=False):
    """The hatching inside the screen rectangle (sx0, sy0, w, h): returns black-ink coverage, yellow-ink coverage and an
    emboss term (the print stands a little proud of the paint), all at 1x.

    Every output pixel is carried back to the flat sheet, where the shards are straight-edged polygons and the hatch
    lines are straight and parallel; so on screen both bend with the twist. Inside a shard the pitch of the lines also
    drifts from one side to the other (a chirp), like a plane seen at an angle."""
    S = AS
    xs = (np.arange(w * S, dtype=F32) + 0.5) / S + sx0
    ys = (np.arange(h * S, dtype=F32) + 0.5) / S + sy0
    X, Y = np.meshgrid(xs, ys)
    qx, qy, r = unwarp(X, Y)
    bx0, by0, bx1, by1 = float(qx.min()) - 4, float(qy.min()) - 4, float(qx.max()) + 4, float(qy.max()) + 4
    shards = shatter((bx0, by0, bx1, by1), seed, target)
    rnd = random.Random(seed * 7 + 1)
    IDS = 2
    idw, idh = int((bx1 - bx0) * IDS) + 2, int((by1 - by0) * IDS) + 2
    idim = Image.new("I", (idw, idh), 0)
    idd = ImageDraw.Draw(idim)
    n = len(shards) + 1
    p_cos, p_sin, p_sp, p_duty, p_k, p_cx, p_cy, p_ph = (np.zeros(n, F32) for _ in range(8))
    p_kind = np.zeros(n, np.int8)
    p_sp[0] = 4.0
    for i, poly in enumerate(shards, 1):
        cx = sum(p[0] for p in poly) / len(poly)
        cy = sum(p[1] for p in poly) / len(poly)
        kind = classify(*warp_pt(cx, cy), [warp_pt(*p) for p in poly], rnd)
        ang = rnd.uniform(0, math.pi)
        rad = max(math.hypot(p[0] - cx, p[1] - cy) for p in poly)
        dist = math.hypot(cx - WARP_F[0], cy - WARP_F[1])
        near = math.exp(-dist / 260.0)                 # the lines pack tighter toward the point
        sp = rnd.choice((2.4, 2.7, 3.0, 3.3, 3.8, 4.4)) * (1.0 - 0.12 * near)
        duty = rnd.choice((0.44, 0.50, 0.56, 0.62, 0.68))
        if kind == "yellow":
            sp = rnd.choice((4.2, 4.8, 5.6, 6.6))
            duty = rnd.choice((0.42, 0.48, 0.54))
        p_cos[i], p_sin[i], p_sp[i], p_duty[i] = math.cos(ang), math.sin(ang), sp, duty
        p_k[i] = rnd.uniform(-0.55, 0.55) / max(rad, 8.0) if rnd.random() < 0.75 else 0.0
        p_cx[i], p_cy[i], p_ph[i] = cx, cy, rnd.random()
        p_kind[i] = {None: 0, "hatch": 1, "yellow": 2, "solid": 3}[kind]
        idd.polygon([((p[0] - bx0) * IDS, (p[1] - by0) * IDS) for p in poly], fill=i)
    idmap = np.asarray(idim, dtype=np.int32)
    ix = np.clip(((qx - bx0) * IDS).astype(np.int32), 0, idw - 1)
    iy = np.clip(((qy - by0) * IDS).astype(np.int32), 0, idh - 1)
    ids = idmap[iy, ix]
    del ix, iy
    u = (qx - p_cx[ids]) * p_cos[ids] + (qy - p_cy[ids]) * p_sin[ids]
    k = p_k[ids]
    z = np.clip(1.0 + k * u, 0.4, 2.2)
    ksafe = np.where(np.abs(k) > 1e-6, k, 1.0)
    t = np.where(np.abs(k) > 1e-6, np.log(z) / ksafe, u) / p_sp[ids] + p_ph[ids]
    sloc = p_sp[ids] * z
    dd = np.abs(t - np.floor(t) - 0.5) * sloc
    line = np.clip((0.5 * p_duty[ids] * sloc - dd) * S + 0.5, 0.0, 1.0)
    kind = p_kind[ids]
    black = np.where(kind == 1, line, 0.0) + (kind == 3)
    yellow = np.where(kind == 2, line, 0.0)
    if reel:
        # the reel of wound tape on the point: a hub, then fine turns
        turns = np.clip((0.30 * 2.9 - np.abs(np.mod(r / 2.9, 1.0) - 0.5) * 2.9) * S + 0.5, 0.0, 1.0)
        disc = np.where(r < 4.0, 0.0, np.where(r < 10.5, 1.0, 1.0 - turns))
        m = np.clip((REEL_R - r) * S + 0.5, 0.0, 1.0)
        black = black * (1.0 - m) + disc * m
        yellow = yellow * (1.0 - m)
        ringm = np.clip((1.3 - np.abs(r - REEL_R - 1.6)) * S + 0.5, 0.0, 1.0)
        black = np.maximum(black, ringm)
    if callable(gain):
        gain = gain(X, Y)
    black = black.astype(F32) * gain
    yellow = yellow.astype(F32) * gain
    both = np.maximum(black, yellow)
    emb = both - np.roll(np.roll(both, 2, 0), 2, 1)       # > 0 on the lit edge of the print, < 0 in its shade
    return pool(black, S), pool(yellow, S), pool(emb, S)


def powder_box(w, h, radius, top, bot, seed, bevel=7.0):
    """A die-cast box in sand-texture powder coat, seen from the front: (rgb, alpha, edge shading) as float arrays."""
    x, y = grid(w, h)
    d = sd_box(x, y, w / 2.0, h / 2.0, radius)
    ty = (y / h + 0.5) ** 0.9
    base = np.array(top, F32)[None, None, :] + (np.array(bot, F32) - np.array(top, F32))[None, None, :] * ty[..., None]
    base *= (1.0 - 0.05 * (x / w + 0.5))[..., None]
    rng = np.random.default_rng(seed)
    n = rng.normal(0.0, 1.0, (h, w)).astype(F32)
    gy, gx = np.gradient(n)
    rel = -(gx * 0.46 + gy * 0.62)
    rel /= rel.std() + 1e-6
    tex = 0.040 * rel + 0.022 * n
    spark = (rng.random((h, w)) > 0.985) * rng.uniform(0.08, 0.40, (h, w))
    rgb = base * (1.0 + tex + spark)[..., None]
    sh, sp = shade(dome(d, bevel, bevel * 0.9), amb=0.52, gloss=0.25, shin=10)
    return rgb, cov(d), sh, sp


def box_to_page(im, x0, y0, rgb, alpha, sh, sp, radius):
    """Light the box's edge, give it a drop shadow and put it on the page."""
    h, w = alpha.shape
    rgb = np.clip(rgb * sh[..., None] + sp[..., None] * 0.6, 0, 255)
    shd = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(shd).rounded_rectangle([x0 + 4, y0 + 8, x0 + w + 4, y0 + h + 6], radius=radius, fill=(0, 0, 0, 170))
    im.alpha_composite(shd.filter(ImageFilter.GaussianBlur(8)))
    out = np.zeros((h, w, 4), np.uint8)
    out[..., :3] = rgb + 0.5
    out[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255)
    im.alpha_composite(Image.fromarray(out, "RGBA"), (x0, y0))


def ink_on(rgb, black, yellow, emb, texture_keep=0.10):
    """Print the hatching on the paint: black, then yellow, then the light on the raised edges."""
    ink = np.array(INK, F32)[None, None, :] + texture_keep * (rgb - rgb.mean(axis=(0, 1), keepdims=True))
    rgb = rgb * (1.0 - black[..., None] * 0.86) + ink * (black[..., None] * 0.86)
    rgb = rgb * (1.0 - yellow[..., None]) + np.array(YELLOW, F32)[None, None, :] * yellow[..., None]
    rgb = rgb + 34.0 * np.clip(emb, 0.0, 1.0)[..., None] - 0.30 * rgb * np.clip(-emb, 0.0, 1.0)[..., None]
    return np.clip(rgb, 0, 255)


def value_slot(d, cx, top, w=VAL_W, h=VAL_H):
    """The engraved slot a live value sits in (the MPC draws the value itself)."""
    x0, x1 = cx - w // 2, cx - w // 2 + w
    d.rounded_rectangle([x0, top, x1 - 1, top + h - 1], radius=6, fill=(9, 9, 11, 228))
    d.line([(x0 + 6, top + 1), (x1 - 7, top + 1)], fill=(0, 0, 0, 150), width=1)
    d.line([(x0 + 6, top + h), (x1 - 7, top + h)], fill=(255, 255, 255, 46), width=1)


_GREASY = None


def greasy_alpha(w=None, h=None):
    """The Greasy.wtf logo (dripping Greasy script and the .wtf crate) as an L mask, w pixels wide or h tall. It comes
    from greasy_wtf.png beside this file, so the panel shows through the crate's lattice."""
    global _GREASY
    if _GREASY is None:
        _GREASY = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "greasy_wtf.png")).convert("L")
    if h is None:
        h = w * _GREASY.height / _GREASY.width
    h = max(1, int(round(h)))
    w = max(1, int(round(_GREASY.width * h / _GREASY.height)))
    return _GREASY.resize((w, h), Image.LANCZOS)


def signature(im, x, y, size=34, with_crate=True):
    """Our mark where the maker's signature sits: the Greasy.wtf logo in red, printed thick, with a dark edge and a
    light one. Left edge at x, centred on y + 2; `size` is the old script size, about the logo's height."""
    S = 3
    lg = greasy_alpha(h=int(size * 0.98) * S)
    pad = 4 * S
    m = Image.new("L", (lg.width + 2 * pad, lg.height + 2 * pad), 0)
    m.paste(lg, (pad, pad))
    a = np.asarray(m, F32) / 255.0
    hi = np.clip(a - np.roll(np.roll(a, S, 0), S, 1), 0, 1)
    lo = np.clip(np.roll(np.roll(a, -S, 0), -S, 1) - a, 0, 1)
    rgb = np.array(RED, F32)[None, None, :] * np.ones(a.shape + (1,), F32)
    rgb = rgb + (np.array(RED_HI, F32) - np.array(RED, F32))[None, None, :] * (hi * a * 0.75)[..., None]
    drop = np.roll(np.roll(a, int(1.6 * S), 0), int(1.2 * S), 1)
    out_rgb, out_a = over(np.array(RED_DK, F32)[None, None, :] * np.ones(a.shape + (1,), F32), np.maximum(drop, lo) * 0.95, rgb, a)
    spr = sprite(out_rgb, out_a, S)
    im.alpha_composite(spr, (int(x - pad // S), int(y + 2 - spr.height / 2)))


def wordmark(im, cx, y, cap_h=48, width=160, track=1.0):
    """WARPZ: white, heavy, geometric, wide-tracked like the real face's wordmark; centred on cx, fitted to `width` px
    (the letters are squeezed sideways, never shortened, so the word stays the hero of the face)."""
    S = 3
    size = int(round(cap_h / 0.70))
    fnt = font(FONT_WORD, size * S, 800)
    txt = "WARPZ"
    tmp = ImageDraw.Draw(Image.new("L", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in txt]
    total = int(sum(widths) + track * S * (len(txt) - 1)) + 12 * S
    hh = int(size * S * 1.4)
    m = Image.new("L", (total, hh), 0)
    md = ImageDraw.Draw(m)
    xx = 6 * S
    for ch, w_ in zip(txt, widths):
        md.text((xx, hh // 2), ch, font=fnt, fill=255, anchor="ls")
        xx += w_ + track * S
    bbox = m.getbbox()
    m = m.crop((bbox[0] - 6 * S, bbox[1] - 4 * S, bbox[2] + 6 * S, bbox[3] + 6 * S))
    ink_w = bbox[2] - bbox[0]
    squeeze = width * S / ink_w
    m = m.resize((int(m.width * squeeze), m.height), Image.LANCZOS)
    a = np.asarray(m, F32) / 255.0
    rng = np.random.default_rng(11)
    tex = blur3(rng.normal(0.0, 1.0, a.shape).astype(F32))
    rows = np.sin(np.arange(a.shape[0], dtype=F32)[:, None] / S * 2.2) * 2.0        # the faint grain of thick white print
    rgb = g3(238.0 + tex * 5.0 + rows, (1.0, 1.0, 1.0))
    drop = np.maximum(np.roll(np.roll(a, 2 * S, 0), int(1.4 * S), 1), blur3(blur3(a)))
    out_rgb, out_a = over(g3(np.full(a.shape, 8.0, F32)), np.clip(drop * 0.85, 0, 1), rgb, a)
    spr = sprite(out_rgb, out_a, S)
    cap_mid = ((bbox[3] + bbox[1]) / 2.0 - (bbox[1] - 4 * S)) / S
    im.alpha_composite(spr, (int(round(cx - spr.width / 2)), int(round(y - cap_mid))))
    return spr.width


JACK_X = (FACE_X + 157, FACE_X + 244, FACE_X + 331)


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def quiet_classify(x0, w):
    """Our own boxes: the same shattered sheet from edge to edge (a margin left bare), with no solids and no yellow."""
    def f(cx, cy, verts, rnd):
        if any(vx < x0 + 14 or vx > x0 + w - 14 or vy < FACE_Y + 14 or vy > FACE_Y + FACE_H - 14 for vx, vy in verts):
            return None
        return None if rnd.random() < 0.10 else "hatch"
    return f


def quiet_gain(x0, near, far, reach):
    """How strongly the hatching prints on our own boxes: `near` at the box's left edge, falling to `far`."""
    return lambda X, Y: far + (near - far) * np.exp(-(X - x0) / reach)


def rule(d, x0, x1, y):
    d.line([(x0, y), (x1, y)], fill=rgba(EDGE, 200), width=2)
    d.line([(x0, y + 2), (x1, y + 2)], fill=(255, 255, 255, 40), width=1)


def page_bg():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    x, y = grid(W, HT)
    v = np.clip(1.0 - np.hypot(x / W, (y + HT * 0.2) / HT) * 1.1, 0.0, 1.0)
    rgb = np.array(BG_BOT, F32)[None, None, :] + (np.array(BG_TOP, F32) - np.array(BG_BOT, F32))[None, None, :] * v[..., None]
    out = np.dstack([np.clip(rgb + 0.5, 0, 255).astype(np.uint8), np.full((HT, W), 255, np.uint8)])
    im.alpha_composite(Image.fromarray(out, "RGBA"))
    return im


# --- MIDI ---------------------------------------------------------------------------------------------------------
MIDI_BOX = (16, 484)            # the controls box: x, width
CC_BOX = (516, 750)             # the chart box
MIDI_X = [MIDI_BOX[0] + 92, MIDI_BOX[0] + 330]
MIDI_Y = [92, 230, 368, 506]
CC_ROWS = [("4", "EXPRESSION"), ("20", "SPEED"), ("21", "TIME"), ("22", "PITCH (knob steps)"), ("23", "BLEND"), ("24", "RAND"),
           ("25", "LOOP DECAY"), ("28", "HOLD MODE  N / R / O"), ("29", "DIRECTION  REV / ALT / FWD"), ("30", "PITCH SEMITONES 40-88"),
           ("31", "PITCH GLIDE"), ("85", "HOLD  MOMENTARY / LATCH"), ("86", "ON  MOMENTARY / LATCH"), ("87", "HOLD  REC / PLAY / STOP"),
           ("88", "BYPASS  OFF / ON"), ("90", "DRIFT  OFF / ON")]


def draw_midi_tab():
    im = page_bg()
    x0, w0 = MIDI_BOX
    x1, w1 = CC_BOX
    rgb, alpha, sh, sp = powder_box(w0, FACE_H, 26, BODY_TOP, BODY_BOT, 51)
    black, yellow, emb = hatch_art(x0, FACE_Y, w0, FACE_H, 20261210, 2200.0, quiet_classify(x0, w0), gain=0.50)
    box_to_page(im, x0, FACE_Y, ink_on(rgb, black, yellow, emb * 0.6), alpha, sh, sp, 26)
    rgb, alpha, sh, sp = powder_box(w1, FACE_H, 26, OUT_TOP, OUT_BOT, 52)
    black, yellow, emb = hatch_art(x1, FACE_Y, w1, FACE_H, 20261211, 2600.0, quiet_classify(x1, w1),
                                   gain=quiet_gain(x1, 0.40, 0.15, 260.0))
    box_to_page(im, x1, FACE_Y, ink_on(rgb, black, yellow, emb * 0.5), alpha, sh, sp, 26)
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 16)
    tiny = font(FONT_SEMI, 15)
    for y, n, sub in zip(MIDI_Y, ("EXPRESSION", "LOOP DECAY", "SEMITONE", "GLIDE"),
                         (("CC 4", "heel = normal", "toe = your knobs"), ("CC 25", "overdub fades", "the old loop"), ("CC 30", "beats PITCH", "if moved last"),
                          ("CC 31", "time per octave", ""))):
        printed(d, (MIDI_X[0], y + MIDI_VIS // 2 + VAL_GAP + VAL_H + 14), n, lab, track=0.2)
        for k, line in enumerate(sub):
            if line:
                printed(d, (MIDI_X[0] + 62, y - 20 + k * 19), line, tiny, YELLOW if k == 0 else LAB, track=0.6, anchor="lm")
    printed(d, (MIDI_X[1], MIDI_Y[0] + MIDI_VIS // 2 + VAL_GAP + VAL_H + 14), "RAMP", lab, track=1.4)
    printed(d, (MIDI_X[1], MIDI_Y[1] - 12), "DRIFT   CC 90", tiny, YELLOW, track=0.8)
    printed(d, (MIDI_X[1], MIDI_Y[2] - 10), "RAMP is ours:", tiny, YELLOW, track=0.6)
    printed(d, (MIDI_X[1], MIDI_Y[2] + 9), "how long ON takes", tiny, LAB, track=0.6)
    printed(d, (MIDI_X[1], MIDI_Y[2] + 28), "to wind the tape down.", tiny, LAB, track=0.6)
    signature(im, x0 + 236, FACE_Y + FACE_H - 34, size=27)
    d = ImageDraw.Draw(im, "RGBA")
    printed(d, (x1 + 30, ICON_Y), "WARPZ  CC MAP", font(FONT_SEMI, 20), YELLOW, track=3.0, anchor="lm")
    printed(d, (x1 + w1 - 30, ICON_Y), "VALUE = PLUGIN VALUE   •   SEE docs/CC-MAP.md", tiny, LAB_SOFT, track=1.0, anchor="rm")
    rule(d, x1 + 30, x1 + w1 - 30, ICON_Y + 19)
    cf, nf = font(FONT_SEMI, 16), font(FONT_MED, 17)
    for i, (cc, n) in enumerate(CC_ROWS):
        col, row = i // 8, i % 8
        x = x1 + 30 + col * 356
        y = 104 + row * 60
        value_slot(d, x + 26, y, 52, 28)
        tracked(d, (x + 26, y + 14), cc, cf, rgba(YELLOW), track=0.3)
        d.text((x + 65, y + 4), n, font=nf, fill=rgba(EDGE, 210))
        d.text((x + 64, y + 3), n, font=nf, fill=rgba(LAB, 240))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
TOG_DX = 28          # the two mini toggles sit this far either side of the middle strip's centre
LEG_W, LEG_H = 30, 22


def knob_w(p, cx, cy, size=KNOB, vis=KNOB_VIS, strip="knob_face.png"):
    return dict(kind="knob", param=p, cx=cx, cy=cy, size=size, vis=vis, strip=strip, pw=VAL_W, vcol=VAL_TEXT)


def midi_widgets():
    wg = []
    for y, p in zip(MIDI_Y, ("Expression", "Loop Decay", "Semitone", "Glide")):
        wg.append(knob_w(p, MIDI_X[0], y, size=MIDI_KNOB, vis=MIDI_VIS, strip="knob_mid.png"))
    wg.append(knob_w("Ramp", MIDI_X[1], MIDI_Y[0], size=MIDI_KNOB, vis=MIDI_VIS, strip="knob_mid.png"))
    wg.append(dict(kind="pill", param="Drift", idx=1, n=1, x=MIDI_X[1] - 60, y=MIDI_Y[1] + 6, w=120, h=44, img="pill_drift", text="DRIFT"))
    return wg


def value_top(wd):
    """Top edge of a knob's value slot."""
    return wd["cy"] + wd["vis"] // 2 + VAL_GAP


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_size(size, vis):
    """The knob cell: the film strip, then the value slot under the skirt (inside the strip's shadow margin)."""
    return size, size // 2 + vis // 2 + VAL_GAP + VAL_H


def knob_cell_def(strip, size, vis, vcol, pw):
    """Knob + value readout (the printed name and the slot are in the background)."""
    w, h = knob_cell_size(size, vis)
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "0 0 %d %d" % (size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(vcol), 21.0), "%d %d %d %d" % ((w - pw) // 2, h - VAL_H - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def cell_name(wd):
    return "knob_%s_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["vis"])


def deck_cell_name(wd):
    return "deck_knob_menu" if wd["param"] in CHOICES else "deck_knob"


def deck_cell_def(wd):
    """A deck knob cell: the knob, and its value in the slot printed in the background."""
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d %d %d %d" % (wd["kx"], wd["ky"], wd["size"], wd["size"]),
                      "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(P3.VALUE), 18.0),
                      "%d %d %d %d" % ((w - P3.VAL_W) // 2, P3.VAL_Y - 1, P3.VAL_W, P3.VAL_H), "No", "Show", "Always")]
    return component_definition(acts("menu overlay" if wd["param"] in CHOICES else "knob overlay"), children, "00000000")


def face_def(wd):
    """A live knob on the pedal itself: the pointer film strip only (its value shows on the deck)."""
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h), entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "0 0 %d %d" % (w, h), "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def lever_def(wd):
    """A rendered mini toggle: its positions as a film strip, dragged along the toggle's own direction."""
    w, h = wd["cw"], wd["ch"]
    children = [focus_child(w, h),
                entry("lever", "Knob", knob_filmstrip_data(wd["strip"], wd["frames"], drag=wd["drag"]), "0 0 %d %d" % (w, h),
                      "No", "Show", "Always")]
    return component_definition(acts("menu overlay"), children, "00000000")


def build_tui(widgets_by_tab, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff1c1816"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            if k == "knob":
                cw, chh = knob_cell_size(wd["size"], wd["vis"])
                ch.append(entry(p, cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
            elif k == "dknob":
                ch.append(entry(p, deck_cell_name(wd), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"]), "Yes", "Hide", "Always", remap=remap))
            elif k == "face":
                ch.append(entry(p + " pedal", "face_" + wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"]), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                ch.append(entry(p + " lever", "lever_" + wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"]), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "stomp":
                ml = wd.get("ml")
                # one key per M/L position, stacked: the momentary one springs back when the finger lifts
                for step in ((0, 1) if ml else (1,)):
                    mom = step == 0
                    handle = ("ResetOnGestureEnd/" + H(p)) if mom else H(p)
                    on_i, off_i = wd["on"], wd["off"]
                    if mom and wd.get("inv"):
                        on_i, off_i = off_i, on_i
                    inval = ["IndexedEnabling/%d/2/%s" % (step, H(ml))] if ml else None
                    ch.append(entry("%s %s%s" % (p, wd["tag"], " momentary" if mom else ""), "Button", button_data(on_i, off_i, 1, 1),
                                    "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"]), "No", "Hide", "Always",
                                    remap=[("Data", handle)], invalidating=inval))
            elif k == "led":
                ml = wd.get("ml")
                for step in ((0, 1) if ml else (1,)):
                    img = wd["strip"]
                    if step == 0 and wd.get("inv"):
                        img = wd["strip"].replace(".png", "_inv.png")
                    strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", img),
                                ("numFrames", 2), ("handleName", "Data"))
                    ch.append(entry(p + " led" + (" m" if step == 0 else ""), "Image", strip,
                                    "%d %d %d %d" % (wd["x"], wd["y"], wd["cw"], wd["ch"]), "No", "Hide", "Always",
                                    remap=remap, invalidating=(["IndexedEnabling/%d/2/%s" % (step, H(ml))] if ml else None)))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"] + P3.deck_widgets(), pedal_qrects()),
             ("MIDI", 1, "bg_midi.png", widgets_by_tab["midi"], midi_qrects())]
    for name, fk, bg, widgets, rects in specs:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), "ff1c1816", bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, "ff1c1816", bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def widget_box(wd):
    """What the player sees of a control."""
    if wd["kind"] == "knob":
        cw, chh = knob_cell_size(wd["size"], wd["vis"])
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh
    if "cw" in wd:
        return wd["x"], wd["y"], wd["cw"], wd["ch"]
    return wd["x"], wd["y"], wd["w"], wd["h"]


def rect_of(boxes, gap=3):
    l = min(b[0] for b in boxes) - gap
    t = min(b[1] for b in boxes) - gap
    r = max(b[0] + b[2] for b in boxes) + gap
    btm = max(b[1] + b[3] for b in boxes) + gap
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def group_qrect(widgets, params):
    """The frame round one Q-Link column: every widget of its parameters, the same gap on every side."""
    return rect_of([widget_box(wd) for wd in widgets if wd["param"] in params])


FACE_COLS = P3.FACE_COLS
MIDI_COLS = [["Expression", "Loop Decay", "Semitone", "Glide"], ["Ramp", "Drift"]]


def pedal_qrects():
    return P3.column_rects(P3.deck_widgets())


def midi_qrects():
    wg = midi_widgets()
    return [group_qrect(wg, col) for col in MIDI_COLS]


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(FACE_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(MIDI_COLS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([["Speed", "Time", "Pitch", "Blend"], ["Rand", "Level", "Splice", "Ramp"], ["Hold Mode", "Direction", "Expression", "Glide"],
                 ["Loop Decay", "Semitone", "Drift", "Sync"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Level": 64, "Speed": 0, "Time": 64, "Pitch": 64, "Blend": 64, "Rand": 0, "Hold Mode": 1, "Direction": 2, "Hold M/L": 0,
        "On M/L": 1, "Hold": 0, "On": 1, "Drift": 0, "Loop Decay": 0, "Semitone": 64, "Glide": 0, "Expression": 127,
        "Splice": 60, "Sync": 1, "Hold Style": 1, "Ramp": 64}
KNOB_RANGE = {"Semitone": (40, 88)}
DEMO_TEXT = {"Level": "+0.0 dB", "Speed": "Rev 100 %", "Time": "1:1", "Pitch": "Unison", "Blend": "50 %", "Rand": "Off",
             "Loop Decay": "0 dB", "Semitone": "+0 st", "Glide": "Off", "Expression": "100 %", "Splice": "1/8", "Ramp": "0.55 s"}


def norm_of(p, demo=DEMO):
    v = demo.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrect=None, demo=DEMO, demo_text=DEMO_TEXT):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p, demo) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], value_top(wd) + VAL_H / 2), demo_text.get(p, str(demo.get(p, ""))), vf, rgba(wd["vcol"]), track=0.5)
        elif k == "face":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p, demo) * 126)), 127), (wd["x"], wd["y"]))
        elif k == "dknob":
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p, demo) * 126)), 127), (wd["x"] + wd["kx"], wd["y"] + wd["ky"]))
            txt = CHOICES[p][demo.get(p, 0)] if p in CHOICES else demo_text.get(p, str(demo.get(p, "")))
            tracked(d, (wd["x"] + wd["cw"] / 2.0, wd["y"] + P3.VAL_Y + P3.VAL_H / 2.0), txt, vf, rgba(P3.VALUE), track=0.3)
        elif k == "lever":
            n = wd["frames"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p, demo) * (n - 1))), n), (wd["x"], wd["y"]))
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p, demo) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p, demo) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "stomp":
            on = norm_of(p, demo) >= 0.5
            if wd.get("inv") and demo.get(wd["ml"], 1) == 0:
                on = not on
            im.alpha_composite(assets[wd["on"] if on else wd["off"]], (wd["x"], wd["y"]))
        elif k == "led":
            lit = int(demo.get(p, 0))
            if wd.get("inv") and demo.get(wd["ml"], 1) == 0:
                lit = 1 - lit
            im.alpha_composite(frame(assets[wd["strip"]], lit, 2), (wd["x"], wd["y"]))
    if qrect:
        for qr in (qrect if isinstance(qrect, list) else [qrect]):
            x, y, w, h = map(int, qr.split())
            d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    # PEDAL: the 3D plate's live parts, the deck
    for p in P3.FACE_KNOBS:
        save("face_%s.png" % p.lower(), P3.face_pointer_strip(p))
    for name in ("Hold Mode", "Direction", "Hold M/L", "On M/L"):
        save("tog_%s.png" % P3.slug(name), P3.toggle_strip(name))
    save("led_hold.png", P3.led_strip_img("Hold", P3.LED_COLOUR["Hold"]))
    save("led_on.png", P3.led_strip_img("On", P3.LED_COLOUR["On"]))
    save("led_on_inv.png", P3.led_strip_img("On", P3.LED_COLOUR["On"], inverted=True))
    x, y, w, h = P3.fs_box("Hold")
    save("stomp_clear.png", Image.new("RGBA", (w, h), (0, 0, 0, 0)))
    save("knob_deck.png", P3.knob_strip(P3.KNOB, P3.KNOB_BASE, P3.KNOB_LIT))
    for p in P3.SWITCHES:
        save("deck_%s_on.png" % p.lower(), P3.switch_img(p, True))
        save("deck_%s_off.png" % p.lower(), P3.switch_img(p, False))
    # MIDI page
    save("knob_mid.png", knob_strip(MIDI_KNOB, MIDI_VIS))
    for wd in midi_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"]))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"]))

    bg_pedal, bg_midi = P3.draw_page(), draw_midi_tab()
    # Value slots are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    d = ImageDraw.Draw(bg_midi, "RGBA")
    for wd in midi_widgets():
        if wd["kind"] == "knob":
            value_slot(d, wd["cx"], value_top(wd), wd["pw"])
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in midi_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = knob_cell_def(wd["strip"], wd["size"], wd["vis"], wd["vcol"], wd["pw"])
    for wd in P3.face_widgets() + P3.deck_widgets():
        if wd["kind"] == "lever":
            cell_defs["lever_" + wd["strip"].split(".")[0]] = lever_def(wd)
        elif wd["kind"] == "face":
            cell_defs["face_" + wd["strip"].split(".")[0]] = face_def(wd)
        elif wd["kind"] == "dknob":
            cell_defs[deck_cell_name(wd)] = deck_cell_def(wd)
    tui = build_tui({"face": P3.face_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        pedal_all = P3.face_widgets() + P3.deck_widgets()
        for name, bg, wg, qr in (("PEDAL", bg_pedal, pedal_all, pedal_qrects()), ("MIDI", bg_midi, midi_widgets(), midi_qrects())):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Warpz - %s.png" % name))
        # The catalog screenshot's source: the PEDAL page without the Q-Link rectangles.
        render_preview(bg_pedal, pedal_all, assets, None).convert("RGB").save(os.path.join(a.preview, "Warpz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Warpz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
