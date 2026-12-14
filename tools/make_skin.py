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
Our crate and GREASYCRATEZ in red capitals stand where the maker's signature stands. No brand, logo, product name or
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
                    button_data, knob_overlay_data, overlay_component)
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


def _nut(x, y, R, rot):
    """A chrome hex nut with the round chamfer real nuts have; returns (height, coverage)."""
    r = np.hypot(x, y)
    hexd = sd_hex(x, y, R * 0.866, rot)
    Hn = np.minimum(dome(hexd, 0.10 * R, 0.20 * R, rounded=False), 0.20 * R - np.clip(r - 0.84 * R, 0.0, None) * 0.85)
    return np.clip(Hn, 0.0, None), cov(hexd)


def toggle_vert_strip(size, positions, rot=0.0):
    """Mini bat toggle from the front, as on the real face: a chrome hex nut, the bushing, and the lever up, centre
    (pointing at you) or down."""
    big = size * SS
    R = big * 0.44
    x, y = grid(big, big)
    r = np.hypot(x, y)
    Hn, nut_a = _nut(x, y, R, rot)
    Hb = dome(np.abs(r - 0.47 * R) - 0.11 * R, 0.07 * R, 0.13 * R)
    hole = cov(r - 0.36 * R)
    Hm = Hn + Hb * (r < 0.62 * R) - 0.10 * R * hole
    v = chrome(Hm)
    v = v * (1.0 - hole) + (20.0 + 26.0 * np.clip(-(x * 0.5 + y * 0.7) / (0.36 * R), -1.0, 1.0)) * hole
    v *= 1.0 - 0.25 * soft(np.abs(r - 0.60 * R), 0.05 * R)
    sh_a = np.maximum(0.62 * soft(sd_hex(x - 0.07 * R, y - 0.13 * R, R * 0.86, rot), 0.26 * R),
                      0.5 * soft(sd_hex(x, y, R * 0.866, rot), 0.06 * R, 1.2))
    base_rgb, base_a = over(np.zeros((big, big, 3), F32), sh_a, g3(v), nut_a)
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        ty = -pos * 0.58 * R
        r0, r1 = (0.20 if pos else 0.31) * R, (0.27 if pos else 0.31) * R
        d, dist, rad, t = sd_capsule(x, y, 0.0, 0.0, 0.0, ty, r0, r1)
        Hl = np.sqrt(np.clip(1.0 - (dist / rad) ** 2, 0.0, 1.0)) * rad * 1.1 + t * 0.2 * R
        lv = chrome(Hl)
        if pos == 0 or True:
            lv = lv * 0.30 + 10.0 + 150.0 * np.exp(-(((x + 0.10 * R) ** 2 + (y - ty * 0.55 + 0.12 * R) ** 2) / (0.08 * R) ** 2)) * (0.0 if False else 1.0)
        ds, _, _, _ = sd_capsule(x - 0.10 * R, y - 0.16 * R, 0.0, 0.0, 0.0, ty, r0, r1)
        rgb = base_rgb * (1.0 - 0.6 * soft(ds, 0.14 * R) * base_a)[..., None]
        rgb, al = over(rgb, base_a, g3(lv), cov(d))
        strip.paste(sprite(rgb, al), (0, fi * size))
    return strip


def slide_strip(w, h, positions):
    """The tiny M / L toggle: a small chrome bushing and a short lever lying to the left or to the right."""
    bw, bh = w * SS, h * SS
    R = bh * 0.34
    x, y = grid(bw, bh)
    r = np.hypot(x, y)
    Hb = dome(np.abs(r - 0.70 * R) - 0.30 * R, 0.16 * R, 0.30 * R)
    hole = cov(r - 0.40 * R)
    v = chrome(Hb) * (1.0 - hole) + 18.0 * hole
    sh_a = np.maximum(0.6 * soft(np.hypot(x - 0.10 * R, y - 0.18 * R) - R, 0.5 * R), 0.5 * soft(r - R, 0.12 * R, 1.2))
    base_rgb, base_a = over(np.zeros((bh, bw, 3), F32), sh_a, g3(v), cov(r - R))
    strip = Image.new("RGBA", (w, h * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        tx = pos * 1.35 * R
        d, dist, rad, t = sd_capsule(x, y, 0.0, 0.0, tx, 0.0, 0.30 * R, 0.46 * R)
        lv = chrome(np.sqrt(np.clip(1.0 - (dist / rad) ** 2, 0.0, 1.0)) * rad * 1.1 + t * 0.3 * R)
        ds, _, _, _ = sd_capsule(x - 0.12 * R, y - 0.22 * R, 0.0, 0.0, tx, 0.0, 0.30 * R, 0.46 * R)
        sa = 0.55 * soft(ds, 0.30 * R)
        rgb, al = over(base_rgb * (1.0 - sa * (base_a > 0.5))[..., None], np.maximum(base_a, sa), g3(lv), cov(d))
        strip.paste(sprite(rgb, al), (0, fi * h))
    return strip


def stomp(size, vis, pressed=False):
    """Footswitch from above: a thin washer, the chrome hex nut, the threaded bushing, the polished button."""
    big = size * SS
    R = vis * SS / 2.0
    x, y = grid(big, big)
    r = np.hypot(x, y)
    Hw = dome(r - 0.945 * R, 0.04 * R, 0.035 * R)
    Hn = dome(r - 0.975 * R, 0.13 * R, 0.21 * R)
    nut_a = cov(r - 0.975 * R)
    Hb = dome(np.abs(r - 0.555 * R) - 0.115 * R, 0.06 * R, 0.17 * R) * (r < 0.70 * R)
    rb = (0.405 if not pressed else 0.395) * R
    Hbtn = (0.20 if not pressed else 0.13) * R + (0.20 if not pressed else 0.15) * R * np.sqrt(np.clip(1.0 - (r / rb) ** 2.6, 0.0, 1.0))
    btn = cov(r - rb)
    Hm = (Hw + Hn + Hb) * (1.0 - btn) + Hbtn * btn
    v = chrome(Hm)
    rng = np.random.default_rng(3)
    v += blur3(rng.normal(0.0, 1.0, (big, big)).astype(F32)) * 3.0 * (1.0 - btn)
    gap = soft(np.abs(r - 0.425 * R), 0.035 * R, 1.0)                  # the dark slot round the button
    v *= 1.0 - 0.80 * gap
    v *= 1.0 - 0.30 * soft(np.abs(r - 0.70 * R), 0.04 * R)             # where the bushing meets the nut
    for rr_, dk in ((0.80, 0.34), (0.88, 0.28), (0.945, 0.40)):         # concentric washer rings
        v *= 1.0 - dk * soft(np.abs(r - rr_ * R), 0.022 * R, 1.0)
    v += 38.0 * soft(np.abs(r - 0.84 * R), 0.02 * R, 1.0) * (r < 0.97 * R)
    knu = np.clip(np.cos(np.arctan2(y, x) * 36.0), 0, 1) * ((r > 0.90 * R) & (r < 0.975 * R))
    v *= 1.0 - 0.18 * knu
    thread = 0.5 + 0.5 * np.sin(r / R * 150.0)
    v *= 1.0 - 0.10 * thread * ((r > 0.46 * R) & (r < 0.66 * R))
    if pressed:
        v = np.where(btn > 0, v * 0.80 + 6.0, v)
    sh_a = np.maximum(0.66 * soft(np.hypot(x - 0.08 * R, y - 0.13 * R) - 0.99 * R, 0.24 * R),
                      0.55 * soft(r - R, 0.06 * R, 1.2))
    rgb, al = over(np.zeros((big, big, 3), F32), sh_a, g3(v), np.maximum(nut_a, cov(r - 0.945 * R)))
    return sprite(rgb, al)


def led_strip(size, colours):
    """The face's LED: a frosted dome set straight into the paint (no bezel). None = dark."""
    big = size * SS
    R = big * 0.345
    x, y = grid(big, big)
    r = np.hypot(x, y)
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    Hd = R * 0.75 * np.sqrt(np.clip(1.0 - (r / R) ** 2, 0.0, 1.0))
    sh, sp = shade(Hd, amb=0.72, gloss=0.30, shin=22)
    lens_a = cov(r - R)
    ring = soft(np.abs(r - R), 0.09 * R, 1.0)
    for fi, col in enumerate(colours):
        if col:
            c = np.array(col, F32)
            core = np.clip(1.0 - r / R, 0.0, 1.0)[..., None]
            rgb = c * (0.80 + 0.2 * core) + (255.0 - c) * (core ** 1.6) * 0.95
            rgb = rgb * (0.92 + 0.08 * sh[..., None]) + sp[..., None] * 0.5
            glow_a = 0.70 * np.clip(1.0 - (r - R * 0.8) / (big * 0.5 - R * 0.8), 0.0, 1.0) ** 2.2
            out_rgb, out_a = over(np.broadcast_to(c, (big, big, 3)).astype(F32), glow_a, rgb, lens_a)
        else:
            rgb = g3(146.0 * sh + sp) * (1.0 - 0.45 * ring[..., None])
            sh_a = 0.45 * soft(np.hypot(x - 0.06 * R, y - 0.10 * R) - R, 0.30 * R)
            out_rgb, out_a = over(np.zeros((big, big, 3), F32), sh_a, rgb, lens_a)
        strip.paste(sprite(out_rgb, out_a), (0, fi * size))
    return strip


def label_button(text, on, w, h, size=15):
    """A printed legend that is also a touch key: white print as on the face, yellow when its position is selected."""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im, "RGBA")
    printed(d, (w / 2, h / 2), text, font(FONT_SEMI, size), YELLOW if on else LAB, track=0.8, edge=1)
    return im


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


def jack_img(w=80, h=32):
    """A jack on the top edge, seen from the front: the black barrel and its knurled silver nut."""
    bw, bh = w * SS, h * SS
    x, y = grid(bw, bh)
    rgb = np.zeros((bh, bw, 3), F32)
    al = np.zeros((bh, bw), F32)
    # the barrel: gloss black, a rim of light on its lip, a streak down its left
    by = y + 5.0 * SS
    db = sd_box(x, by, 27.0 * SS, 9.5 * SS, 4.5 * SS)
    cyl = np.clip(1.0 - (x / (27.0 * SS)) ** 2, 0.0, 1.0) ** 0.5
    v = 20.0 + 26.0 * cyl + 70.0 * np.exp(-((x + 11.0 * SS) / (4.5 * SS)) ** 2) + 26.0 * np.exp(-((x - 15.0 * SS) / (3.0 * SS)) ** 2)
    v *= 0.72 + 0.28 * (np.sin(by / SS * 2.2) > -0.3)
    v += 120.0 * soft(np.abs(by + 7.6 * SS), 1.3 * SS, 1.0) * cyl
    rgb, al = over(rgb, al, g3(v), cov(db))
    # the nut: knurled silver
    ny = y - 9.0 * SS
    dn = sd_box(x, ny, 38.5 * SS, 6.0 * SS, 2.0 * SS)
    cyl = np.clip(1.0 - (x / (40.0 * SS)) ** 2, 0.0, 1.0) ** 0.5
    v = 70.0 + 150.0 * cyl * (0.72 + 0.28 * np.exp(-((x + 12.0 * SS) / (11.0 * SS)) ** 2))
    v *= 0.74 + 0.26 * (np.sin(x / SS * 2.3) > -0.25)
    v *= 1.0 - 0.38 * np.clip(ny / (6.0 * SS), 0.0, 1.0)
    v += 26.0 * soft(np.abs(ny + 5.0 * SS), 1.0 * SS, 1.0)
    rgb, al = over(rgb, al, g3(v), cov(dn))
    return sprite(rgb, al)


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


def crate_glyph(d, cx, cy, s, fill, wd=2):
    """Our mark: a record crate seen from the front, slatted, with three sleeves standing up out of it."""
    for k, dx in enumerate((-0.55, 0.0, 0.55)):                                  # record sleeves
        x0 = cx + (dx - 0.24) * s
        d.rectangle([x0, cy - s * (1.15 - 0.1 * k), x0 + 0.48 * s, cy - s * 0.2], outline=rgba(fill), width=max(1, wd - 1))
    d.rectangle([cx - s, cy - s * 0.3, cx + s, cy + s * 0.9], fill=rgba(fill))   # the crate
    for yy in (0.08, 0.40, 0.72):
        d.line([(cx - s, cy + s * yy), (cx + s, cy + s * yy)], fill=(0, 0, 0, 170), width=1)
    d.rectangle([cx - s * 0.36, cy + s * 0.14, cx + s * 0.36, cy + s * 0.34], fill=(0, 0, 0, 190))   # the hand hole


def signature(im, x, y, size=34, with_crate=True):
    """Our mark where the maker's signature sits: the crate and GREASYCRATEZ in red capitals, printed thick, with a
    dark edge and a light one. `size` is the old script size; the capitals are a little over half of it."""
    S = 3
    fnt = font(FONT_SEMI, int(size * 0.56) * S)
    txt = "GREASYCRATEZ"
    track = 1.4 * S
    tw = int(sum(fnt.getlength(ch) for ch in txt) + track * (len(txt) - 1)) + 30 * S
    th = int(size * S * 1.5)
    m = Image.new("L", (tw, th), 0)
    md, cx = ImageDraw.Draw(m), 8 * S
    for ch in txt:
        md.text((cx, th // 2), ch, font=fnt, fill=255, anchor="lm")
        cx += fnt.getlength(ch) + track
    a = np.asarray(m, F32) / 255.0
    hi = np.clip(a - np.roll(np.roll(a, S, 0), S, 1), 0, 1)
    lo = np.clip(np.roll(np.roll(a, -S, 0), -S, 1) - a, 0, 1)
    rgb = np.array(RED, F32)[None, None, :] * np.ones(a.shape + (1,), F32)
    rgb = rgb + (np.array(RED_HI, F32) - np.array(RED, F32))[None, None, :] * (hi * a * 0.75)[..., None]
    drop = np.roll(np.roll(a, int(1.6 * S), 0), int(1.2 * S), 1)
    out_rgb, out_a = over(np.array(RED_DK, F32)[None, None, :] * np.ones(a.shape + (1,), F32), np.maximum(drop, lo) * 0.95, rgb, a)
    spr = sprite(out_rgb, out_a, S)
    ox = x + (30 if with_crate else 0)
    im.alpha_composite(spr, (int(ox - 8), int(y - spr.height / 2)))
    if with_crate:
        d = ImageDraw.Draw(im, "RGBA")
        crate_glyph(d, x + 11 + 1, y + 3 + 1.5, 10, RED_DK)
        crate_glyph(d, x + 11, y + 3, 10, RED)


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


def face_icons(im):
    """The white marks along the top edge: the supply polarity, in, CTRL, out."""
    S = 3
    lay = Image.new("RGBA", (FACE_W * S, 60 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    cy = (ICON_Y - FACE_Y) * S

    def marks(col, grow, off):
        g = grow * S
        ox, oy = off[0] * S, off[1] * S
        a = (COL[0] - FACE_X) * S + ox
        y = cy + oy
        wd = 3 * S + 2 * g
        d.line([(a - 24 * S, y), (a - 9 * S, y)], fill=col, width=wd)                     # + and its lead
        d.line([(a - 30 * S, y - 5 * S - g), (a - 30 * S, y + 5 * S + g)], fill=col, width=wd)
        d.line([(a - 35 * S - g, y), (a - 25 * S, y)], fill=col, width=wd)
        d.arc([a - 9 * S - g, y - 9 * S - g, a + 9 * S + g, y + 9 * S + g], 50, 310, fill=col, width=wd)    # the C
        d.ellipse([a - 3.2 * S - g, y - 3.2 * S - g, a + 3.2 * S + g, y + 3.2 * S + g], fill=col)
        d.line([(a + 2 * S, y), (a + 22 * S, y)], fill=col, width=wd)
        d.line([(a + 26 * S - g, y), (a + 35 * S + g, y)], fill=col, width=wd)            # -
        for cx_, up in (((JACK_X[0] - FACE_X) * S + ox, True), ((JACK_X[2] - FACE_X) * S + ox, False)):
            hw, hh = 13 * S + 1.4 * g, 11 * S + 1.2 * g
            pts = [(cx_ - hw, y + hh), (cx_ + hw, y + hh), (cx_, y - hh)] if up else [(cx_ - hw, y - hh), (cx_ + hw, y - hh), (cx_, y + hh)]
            d.polygon(pts, fill=col)

    marks(rgba(EDGE, 150), 1, (1.0, 1.0))
    marks(rgba(EDGE, 215), 1, (0, 0))
    marks(rgba(LAB), 0, (0, 0))
    im.alpha_composite(lay.resize((FACE_W, 60), Image.LANCZOS), (FACE_X, FACE_Y))
    d = ImageDraw.Draw(im, "RGBA")
    printed(d, (JACK_X[1], ICON_Y), "CTRL", font(FONT_SEMI, 20), LAB, track=1.5)


JACK_X = (FACE_X + 157, FACE_X + 244, FACE_X + 331)


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def draw_face(im):
    for k, jx in enumerate(JACK_X):
        j = jack_img()
        im.alpha_composite(j, (jx - j.width // 2, FACE_Y - j.height + 2))
    rgb, alpha, sh, sp = powder_box(FACE_W, FACE_H, 26, BODY_TOP, BODY_BOT, 38)
    black, yellow, emb = hatch_art(FACE_X, FACE_Y, FACE_W, FACE_H, 20261208, 1250.0, face_classify, gain=1.0, reel=True)
    rgb = ink_on(rgb, black, yellow, emb)
    box_to_page(im, FACE_X, FACE_Y, rgb, alpha, sh, sp, 26)
    face_icons(im)
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 21)
    small = font(FONT_SEMI, 16)
    a, b, c = COL
    for cx_, nm in ((a, "SPEED"), (b, "TIME"), (c, "PITCH")):
        printed(d, (cx_, NAME1_Y), nm, lab, track=1.6)
    for cx_, nm in ((a, "BLEND"), (c, "RAND")):
        printed(d, (cx_, NAME2_Y), nm, lab, track=1.6)
    printed(d, (b - TOG_DX, CAP_Y), "HOLD", small, track=1.2)
    printed(d, (b + TOG_DX, CAP_Y), "DIR", small, track=1.2)
    wordmark(im, FACE_X + FACE_W / 2.0, WORD_Y)
    d = ImageDraw.Draw(im, "RGBA")
    printed(d, (FACE_X + 130, FS_Y), "HOLD", font(FONT_SEMI, 20), track=0.8, anchor="lm")
    printed(d, (c - 59, FS_Y), "ON", font(FONT_SEMI, 20), track=0.8, anchor="rm")
    signature(im, FACE_X + 30, SIG_Y)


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


def draw_outboard(im):
    rgb, alpha, sh, sp = powder_box(OUT_W, FACE_H, 26, OUT_TOP, OUT_BOT, 77)
    black, yellow, emb = hatch_art(OUT_X, FACE_Y, OUT_W, FACE_H, 20261209, 2600.0, quiet_classify(OUT_X, OUT_W),
                                   gain=quiet_gain(OUT_X, 0.46, 0.15, 240.0))
    rgb = ink_on(rgb, black, yellow, emb * 0.5)
    box_to_page(im, OUT_X, FACE_Y, rgb, alpha, sh, sp, 26)
    d = ImageDraw.Draw(im, "RGBA")
    lab = font(FONT_SEMI, 21)
    small = font(FONT_SEMI, 16)
    tiny = font(FONT_SEMI, 15)
    cx = COL_D
    # column D: our four controls
    printed(d, (cx, ICON_Y), "OUTBOARD", font(FONT_SEMI, 20), LAB, track=3.0)
    ny1 = K1Y + KNOB_VIS // 2 + VAL_GAP + VAL_H + 15
    ny2 = K2Y + KNOB_VIS // 2 + VAL_GAP + VAL_H + 15
    printed(d, (cx, ny1), "LEVEL", lab, track=1.6)
    printed(d, (cx, ny1 + 19), "WET TRIM", tiny, LAB_SOFT, track=1.2)
    printed(d, (cx, ny2), "SPLICE", lab, track=1.6)
    printed(d, (cx, ny2 + 19), "SEG. LENGTH", tiny, LAB_SOFT, track=0.5)
    printed(d, (cx, STYLE_Y - 40), "HOLD STYLE", small, track=1.4)
    # the notes
    tx = OUT_X + 208
    rx = OUT_X + OUT_W - 32
    head = font(FONT_SEMI, 20)
    key = font(FONT_SEMI, 17)
    body = font(FONT_MED, 17)
    printed(d, (tx, ICON_Y), "HOW IT PLAYS", head, YELLOW, track=3.0, anchor="lm")
    printed(d, (rx, ICON_Y), "THIS BOX IS OURS, NOT ON THE PEDAL", tiny, LAB_SOFT, track=1.2, anchor="rm")
    rule(d, tx, rx, ICON_Y + 19)
    lines = [
        ("SPEED", "reverse to forward, stopped in the middle. Reverse plays the last bit backwards."),
        ("TIME", "stretches or squeezes without changing pitch. Squeezing only works on a hold loop."),
        ("PITCH", "steps through musical intervals, up to two octaves either way."),
        ("RAND", "random stutters and slices; SPEED and PITCH are scattered by how far they are turned."),
        ("ON", "engages the effect. With SPEED stopped it winds down like a turntable (RAMP, MIDI page)."),
        ("HOLD", "PEDAL style: keep it down to record a loop, let go to play it (OVR / REC / NXT). "
                 "GATE style: it records one SPLICE length, plays it, and going back up returns to live."),
        ("M / L", "Momentary keys spring back when you let go. Touching ON while a loop plays stops it."),
        ("SPLICE", "the length of a live segment and of a GATE loop; SYNC ties it to the MPC tempo."),
    ]
    y = ICON_Y + 48
    for k, txt in lines:
        wrapped = textwrap.wrap(txt, 68)
        printed(d, (tx, y), k, key, LAB, track=1.6, anchor="lm")
        for j, ln in enumerate(wrapped):
            d.text((tx + 82 + 1, y - 10 + j * 21 + 1), ln, font=body, fill=rgba(EDGE, 210))
            d.text((tx + 82, y - 10 + j * 21), ln, font=body, fill=rgba(LAB, 240))
        y += 21 * len(wrapped) + 14
    # our marks, bottom right
    rule(d, tx, rx, FACE_Y + FACE_H - 86)
    signature(im, tx - 4, FACE_Y + FACE_H - 46, size=32)
    d = ImageDraw.Draw(im, "RGBA")
    printed(d, (rx, FACE_Y + FACE_H - 44), "CRATE-DUG FILTH  •  MADE FOR MPC", small, LAB_SOFT, track=1.8, anchor="rm")


def page_bg():
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    x, y = grid(W, HT)
    v = np.clip(1.0 - np.hypot(x / W, (y + HT * 0.2) / HT) * 1.1, 0.0, 1.0)
    rgb = np.array(BG_BOT, F32)[None, None, :] + (np.array(BG_TOP, F32) - np.array(BG_BOT, F32))[None, None, :] * v[..., None]
    out = np.dstack([np.clip(rgb + 0.5, 0, 255).astype(np.uint8), np.full((HT, W), 255, np.uint8)])
    im.alpha_composite(Image.fromarray(out, "RGBA"))
    return im


def draw_pedal_tab():
    im = page_bg()
    draw_face(im)
    draw_outboard(im)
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


def lever_w(p, cx, cy, legends, tag, strip="tog3_v.png", frames=3, lw=LEG_W, lh=LEG_H, size=TOG, side="left"):
    """A mini toggle with its legend keys stacked beside it (top row = the highest choice)."""
    wg = [dict(kind="lever", param=p, cx=cx, cy=cy, strip=strip, frames=frames, size=size, drag="Vertical")]
    n = len(legends)
    for k, t in enumerate(legends):
        # legends are listed in choice order; draw them top to bottom with the last choice on top
        row = n - 1 - k
        lx = cx - size // 2 - 1 - lw if side == "left" else cx + size // 2 + 1
        ly = cy - (n * lh) // 2 + row * lh
        wg.append(dict(kind="legend", param=p, idx=k, n=n, x=lx, y=ly, w=lw, h=lh, img="lg_%s_%d" % (tag, k), text=t, size=15))
    return wg


def ml_widgets(p, cx, cy, tag):
    wg = [dict(kind="lever", param=p, cx=cx, cy=cy, strip="slide2.png", frames=2, size=44, w=44, h=26, drag="Horizontal")]
    for k, t in enumerate(("M", "L")):
        lx = cx - 22 - 21 if k == 0 else cx + 22 + 1
        wg.append(dict(kind="legend", param=p, idx=k, n=2, x=lx, y=cy - 12, w=20, h=24, img="lg_%s_%d" % (tag, k), text=t, size=16))
    return wg


def face_widgets():
    """PEDAL tab: the face (columns A, B, C) and the outboard column D."""
    wg = []
    a, b, c = COL
    wg.append(knob_w("Speed", a, K1Y))
    wg.append(knob_w("Blend", a, K2Y))
    wg.append(dict(kind="led", param="Hold", cx=a, cy=LED_Y, size=34, strip="led_red.png", frames=2))
    wg += ml_widgets("Hold M/L", a, ML_Y, "hml")
    wg.append(dict(kind="stomp", param="Hold", ml="Hold M/L", inv=False, cx=a, cy=FS_Y, size=FS, vis=FS_VIS))
    wg.append(knob_w("Time", b, K1Y))
    wg += lever_w("Hold Mode", b - TOG_DX, TOG_Y, ("NXT", "REC", "OVR"), "hold", side="left")
    wg += lever_w("Direction", b + TOG_DX, TOG_Y, ("REV", "ALT", "FWD"), "dir", side="right")
    wg.append(knob_w("Pitch", c, K1Y))
    wg.append(knob_w("Rand", c, K2Y))
    wg.append(dict(kind="led", param="On", ml="On M/L", inv=True, cx=c, cy=LED_Y, size=34, strip="led_blue.png", frames=2))
    wg += ml_widgets("On M/L", c, ML_Y, "oml")
    wg.append(dict(kind="stomp", param="On", ml="On M/L", inv=True, cx=c, cy=FS_Y, size=FS, vis=FS_VIS))
    wg.append(knob_w("Level", COL_D, K1Y))
    wg.append(knob_w("Splice", COL_D, K2Y))
    wg.append(dict(kind="pill", param="Sync", idx=1, n=1, x=COL_D - 56, y=SYNC_Y, w=112, h=40, img="pill_sync", text="SYNC MPC"))
    wg += lever_w("Hold Style", COL_D - 28, STYLE_Y, ("PEDAL", "GATE"), "style", strip="tog2_v.png", frames=2, lw=58, side="right")
    return wg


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


def lever_def(strip, w, h, frames, drag):
    children = [focus_child(w, h),
                entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag=drag), "0 0 %d %d" % (w, h),
                      "No", "Show", "Always")]
    return component_definition(acts("menu overlay"), children, "00000000")


def cell_name(wd):
    return "knob_%s_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["vis"])


def build_tui(widgets_by_tab, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff1c1816"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))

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
            elif k == "lever":
                lw_, lh_ = wd.get("w", wd.get("size", TOG)), wd.get("h", wd.get("size", TOG))
                name = "lever_%s" % wd["strip"].split(".")[0]
                ch.append(entry(p + " lever", name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - lw_ // 2, wd["cy"] - lh_ // 2, lw_, lh_), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k == "stomp":
                s = wd["size"]
                ml = wd.get("ml")
                # one key per M/L position, stacked: the momentary one springs back when the finger lifts
                for step in ((0, 1) if ml else (1,)):
                    mom = step == 0
                    handle = ("ResetOnGestureEnd/" + H(p)) if mom else H(p)
                    on_i, off_i = ("stomp_on.png", "stomp_off.png")
                    if mom and wd.get("inv"):
                        on_i, off_i = off_i, on_i
                    inval = ["IndexedEnabling/%d/2/%s" % (step, H(ml))] if ml else None
                    ch.append(entry(p + (" momentary" if mom else ""), "Button", button_data(on_i, off_i, 1, 1),
                                    "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                    remap=[("Data", handle)], invalidating=inval))
            elif k == "led":
                s = wd["size"]
                ml = wd.get("ml")
                for step in ((0, 1) if ml else (1,)):
                    img = wd["strip"]
                    if step == 0 and wd.get("inv"):
                        img = wd["strip"].replace(".png", "_inv.png")
                    strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", img),
                                ("numFrames", wd["frames"]), ("handleName", "Data"))
                    ch.append(entry(p + " led" + (" m" if step == 0 else ""), "Image", strip,
                                    "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                    remap=remap, invalidating=(["IndexedEnabling/%d/2/%s" % (step, H(ml))] if ml else None)))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], pedal_qrects()),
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
    """What the player sees of a control (the film strips carry a transparent shadow margin that does not count)."""
    k = wd["kind"]
    if k == "knob":
        cw, chh = knob_cell_size(wd["size"], wd["vis"])
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh
    if k == "stomp":
        v = wd["size"]
        return wd["cx"] - v // 2, wd["cy"] - v // 2, v, v
    if k == "led":
        return wd["cx"] - wd["size"] // 2, wd["cy"] - wd["size"] // 2, wd["size"], wd["size"]
    if k == "lever":
        s = wd.get("size", TOG)
        w_, h_ = wd.get("w", s), wd.get("h", s)
        return wd["cx"] - w_ // 2, wd["cy"] - h_ // 2, w_, h_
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


FACE_COLS = [["Speed", "Blend", "Hold M/L", "Hold"], ["Time", "Hold Mode", "Direction"], ["Pitch", "Rand", "On M/L", "On"],
             ["Level", "Splice", "Sync", "Hold Style"]]
MIDI_COLS = [["Expression", "Loop Decay", "Semitone", "Glide"], ["Ramp", "Drift"]]


def pedal_qrects():
    wg = face_widgets()
    return [group_qrect(wg, col) for col in FACE_COLS]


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
        elif k == "lever":
            n = wd["frames"]
            fi = int(round(norm_of(p, demo) * (n - 1)))
            w_, h_ = wd.get("w", wd.get("size", TOG)), wd.get("h", wd.get("size", TOG))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["cx"] - w_ // 2, wd["cy"] - h_ // 2))
        elif k in ("legend", "pill"):
            if wd["n"] > 1:
                on = int(round(norm_of(p, demo) * (wd["n"] - 1))) == wd["idx"]
            else:
                on = norm_of(p, demo) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "stomp":
            s = wd["size"]
            on = norm_of(p, demo) >= 0.5
            if wd.get("inv") and demo.get(wd["ml"], 1) == 0:
                on = not on
            im.alpha_composite(assets["stomp_on.png" if on else "stomp_off.png"], (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            lit = int(demo.get(p, 0))
            if wd.get("inv") and demo.get(wd["ml"], 1) == 0:
                lit = 1 - lit
            im.alpha_composite(frame(assets[wd["strip"]], lit, wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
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

    save("knob_face.png", knob_strip(KNOB, KNOB_VIS))
    save("knob_mid.png", knob_strip(MIDI_KNOB, MIDI_VIS))
    save("tog3_v.png", toggle_vert_strip(TOG, [-1, 0, 1]))
    save("tog2_v.png", toggle_vert_strip(TOG, [-1, 1]))
    save("slide2.png", slide_strip(44, 26, [-1, 1]))
    save("stomp_off.png", stomp(FS, FS_VIS))
    save("stomp_on.png", stomp(FS, FS_VIS, pressed=True))
    save("led_red.png", led_strip(34, [None, RED_LED]))
    save("led_blue.png", led_strip(34, [None, BLUE_LED]))
    save("led_blue_inv.png", led_strip(34, [BLUE_LED, None]))
    for wd in face_widgets():
        if wd["kind"] == "legend":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), label_button(wd["text"], on, wd["w"], wd["h"], wd.get("size", 15)))
    for wd in midi_widgets() + face_widgets():
        if wd["kind"] == "pill":
            save(wd["img"] + "_on.png", pill_button(wd["text"], True, wd["w"], wd["h"]))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"]))

    bg_pedal, bg_midi = draw_pedal_tab(), draw_midi_tab()
    # Value slots are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC)
    for bg, widgets in ((bg_pedal, face_widgets()), (bg_midi, midi_widgets())):
        d = ImageDraw.Draw(bg, "RGBA")
        for wd in widgets:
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
    for wd in face_widgets() + midi_widgets():
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cell_defs[name] = knob_cell_def(wd["strip"], wd["size"], wd["vis"], wd["vcol"], wd["pw"])
        if wd["kind"] == "lever":
            name = "lever_%s" % wd["strip"].split(".")[0]
            cell_defs[name] = lever_def(wd["strip"], wd.get("w", wd.get("size", TOG)), wd.get("h", wd.get("size", TOG)), wd["frames"],
                                        wd.get("drag", "Vertical"))
    tui = build_tui({"face": face_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face_widgets(), pedal_qrects()), ("MIDI", bg_midi, midi_widgets(), midi_qrects())):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Warpz - %s.png" % name))
        # The catalog screenshot's source: the PEDAL page without the Q-Link rectangles.
        render_preview(bg_pedal, face_widgets(), assets, None).convert("RGB").save(os.path.join(a.preview, "Warpz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Warpz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
