"""bent_spec.py - Warpz's BENT page: the tape-machine board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Warpz's board).

The board: U1 the bias oscillator, U2 the head amp, U3 the DSP that warps the tape, Y1 the capstan-speed crystal, a motor
supply trimmer and the 9 V battery. The bends:
  CAPSTAN   brass body contacts near the capstan motor         -> a finger on the capstan: the tape speed wanders
  PINCH     a worn pinch-roller spring                         -> loud notes drag the tape speed down
  AZIMUTH   a skewed head, one channel late                    -> one side late, the highs rolled off
  BIAS      a bodge wire onto the bias oscillator              -> saturation and hiss
  SAND      grit in the oxide                                  -> random drop-outs
  LEAK      a lead from the output back to the record head     -> the wet signal is re-recorded
  RAILS     three jumpers on the motor supply                  -> 9 V / 6 V / starved
  BEND      the toggle that switches all of it in (down = the stock Warpz)
Acid-yellow solder mask, an hourglass in the copper (the sand), REV GC-43.

Q-Links in COLUMNS (the house direction): left column (bank 1) Capstan, Pinch, Azimuth, Bias; right column (bank 2)
Sand, Leak, Rails, BEND. The two-column layout is registered here at import (the Lost Hertz way), so bent_board.py stays
identical to MoodRing's master. The mask and the hourglass are registered here too.
"""

import math

import bent_board as bb

# ---- Warpz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("acid", dict(sub=(56, 54, 6), pour=(184, 180, 16), hi=(208, 204, 30), hi2=(232, 228, 70),
                                 hatch=(228, 224, 60), panel=(30, 29, 4), line=(252, 254, 240),
                                 dim=(244, 240, 190), edge=(36, 34, 4), bevel=(206, 200, 44)))

_mascot_mask = bb.mascot_mask


def _hourglass_mask(kind, x, y, s=1.0):
    """An hourglass: two bulbs on a waist, a frame top and bottom, sand heaped in the lower bulb, a thread of it falling."""
    if kind != "hourglass":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    poly([(20, 0), (140, 0), (140, 16), (20, 16)])                                   # the top frame
    poly([(20, 244), (140, 244), (140, 260), (20, 260)])                             # the bottom frame
    poly([(30, 16), (130, 16), (126, 60), (96, 112), (84, 130), (96, 148), (126, 200), (130, 244), (30, 244), (34, 200),
          (64, 148), (76, 130), (64, 112), (34, 60)])                                # the glass, a waist in the middle
    poly([(44, 36), (116, 36), (112, 62), (88, 104), (80, 118), (72, 104), (48, 62)], 0)       # the empty upper bulb
    poly([(78, 118), (82, 118), (82, 196), (78, 196)], 0)                            # the falling thread, cut out
    poly([(50, 232), (110, 232), (96, 204), (80, 190), (64, 204)], 0)                # the heap of sand, cut out
    poly([(20, 0), (28, 0), (28, 260), (20, 260)])                                   # the frame posts
    poly([(132, 0), (140, 0), (140, 260), (132, 260)])
    for k in range(5):
        dots.append((T(70 + k * 6, 82 + k * 4)[0], T(70 + k * 6, 82 + k * 4)[1], 2.4))                                # a few grains still falling
    return m, extras, dots


bb.mascot_mask = _hourglass_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: gold pads at x = 332, 14 px under each panel
RPAD = -14                        # right column: gold pads at x = 948, 14 px over each panel


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U1 = (470, 112)          # codec
U2 = (790, 112)          # sample RAM
U3 = (790, 214)          # the DSP
Y1 = (480, 300)          # sample-clock crystal
TRIM = (440, 440)        # the supply trimmer (STARVE)
BATT = (770, 462)        # 9 V battery
CONTACTS = ((868, 330), (916, 330))   # body contacts (HUM)
JMP = (700, 330)         # the word-size jumpers (RAM)
CRYSTAL_CONTACTS = ((560, 292), (560, 330))


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 8, 112, 58, ["BIAS", "OSC"], print_size=14)
    bb.silk_text(d, (U1[0] - 90, U1[1] + 20), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 58, ["HEAD", "AMP"], print_size=14)
    bb.silk_text(d, (U2[0] - 110, U2[1] + 20), "U2", 14)
    bb.dip(d, U3[0], U3[1], 8, 112, 58, ["DSP", "WARPER"], print_size=14)
    bb.silk_text(d, (U3[0] - 90, U3[1] + 20), "U3", 14)
    bb.crystal(d, Y1[0], Y1[1], "CAPSTN")
    bb.silk_text(d, (Y1[0] - 10, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, Y1[0] + 50, Y1[1] - 6, 9, "22p")
    for c in CRYSTAL_CONTACTS:
        bb.body_contact(d, c[0], c[1], 10)
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 60)
    bb.silk_text(d, (TRIM[0] - 12, TRIM[1] + 22), "RV1", 13)
    bb.battery_9v(d, BATT[0], BATT[1], 150, 84)
    bb.silk_text(d, (BATT[0] + 40, BATT[1] - 22), "BT1  9V", 14, bold=True)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1])
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 40, JMP[1] + 16), "JP1  9V 6V LO", 12)
    bb.film_box(d, 560, 520, 34, 18, "100n")
    bb.silk_text(d, (556, 544), "C7", 12)
    bb.resistor(d, 440, 520, 520)
    bb.silk_text(d, (470, 496), "R9", 13)
    bb.resistor(d, 380, 450, 300)


SPEC = dict(
    mask="acid",
    title="WARPZ",
    rev="REV GC-43",
    mascot=("hourglass", 560, 170, 0.78),
    seed=43,
    top=[
        dict(kind="knob", param="Capstan", name="Capstan", pad_dx=LPAD, to=(U2[0] - 40, U2[1] - 40),
             path=bb.route_hv(lpad(0), (U2[0] - 40, U2[1] - 40))),
        dict(kind="knob", param="Pinch", name="Pinch", pad_dx=LPAD, to=(U2[0] + 40, U2[1] + 36),
             path=bb.route_hv(lpad(1), (U2[0] + 40, U2[1] + 36))),
        dict(kind="knob", param="Azimuth", name="Azimuth", pad_dx=LPAD, to=(Y1[0] - 30, Y1[1] + 12),
             path=bb.route_hv(lpad(2), (Y1[0] - 30, Y1[1] + 12))),
        dict(kind="knob", param="Bias", name="Bias", pad_dx=LPAD, to=(TRIM[0] + 14, TRIM[1] + 6),
             path=bb.route_hv(lpad(3), (TRIM[0] + 14, TRIM[1] + 6))),
    ],
    bottom=[
        dict(kind="knob", param="Sand", name="Sand", pad_dx=RPAD, to=(U3[0] + 66, U3[1]),
             path=bb.route_hv(rpad(0), (U3[0] + 66, U3[1]))),
        dict(kind="knob", param="Leak", name="Leak", pad_dx=RPAD, to=(CONTACTS[1][0], CONTACTS[1][1] - 12),
             path=bb.route_hv(rpad(1), (CONTACTS[1][0], CONTACTS[1][1] - 12))),
        dict(kind="seg", param="Rails", name="Rails", options=["9V", "6V", "Starve"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 64, U1[1]), (U2[0] - 80, U2[1])],                              # codec -> RAM
        [(U2[0], U2[1] + 36), (U2[0], U3[1] - 36)],                              # RAM -> DSP
        [(U1[0], U1[1] + 36), (U1[0], 250), (Y1[0] + 30, Y1[1])],                # codec <- clock
        [(Y1[0] + 30, Y1[1] + 6), (U3[0] - 64, U3[1])],                          # clock -> DSP
        [(BATT[0] + 70, BATT[1]), (BATT[0] + 70, 400), (TRIM[0], 400), (TRIM[0], TRIM[1] - 14)],   # supply
    ],
    parts=parts,
    tape=[(520, 360, 70, 20, -8, 41)],
    wires=[
        ((U2[0] - 50, U2[1] - 34), (U2[0] - 70, U2[1] - 80), (U2[0] + 10, U2[1] - 80), (U2[0] + 20, U2[1] - 34), (240, 200, 40)),   # BIT FLIP tap
        ((U2[0] + 46, U2[1] + 30), (U2[0] + 80, U2[1] + 80), (U2[0] + 80, U2[1] + 10), (U2[0] + 56, U2[1] - 30), (60, 160, 236)),    # ADDR SKIP jumper
    ],
    leads=[((U3[0] + 70, U3[1] + 4), (U1[0] - 70, U1[1] - 14), -20, 160, (220, 40, 40), 50)],                 # LEAK: out -> in
    glue=[(TRIM[0] + 18, TRIM[1] + 8, 18, 12)],
    kapton=[(JMP[0] + 6, JMP[1] - 30, 56, 14, 8, 21)],
    sticker=(1190, 396),
    notes=[
        (404, 168, "wet back in", 19, -3),
        (610, 160, "skewed head", 19, 3),
        (330, 340, "finger on the capstan", 19, -4),
        (370, 488, "hot bias", 19, 4),
        (860, 290, "grit", 19, -3),
        (712, 372, "starve the motor", 19, 4),
        (560, 60, "time is sand", 19, -3),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250), (944, 500)],
    tag=(840, 395),
    legend=(360, 560),
)

PRODUCT = "Warpz"
TABS = ["PEDAL", "MIDI", "BENT"]
ACTIVE = 2
DEMO = {"Capstan": (0.4, "40 %"), "Pinch": (0.25, "25 %"), "Azimuth": (0.0, "Off"), "Bias": (0.35, "35 %"),
        "Sand": (0.5, "50 %"), "Leak": (0.15, "15 %"), "Rails": (1, ""), "Bend": (1, "")}
