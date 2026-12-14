"""Warpz face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 340 wide x 520 tall, origin top left, measured from the reference photo (briefs/Warpz-ref, never shipped):
the tape-style time-warp pedal, seen straight down (about 0.68 face units per photo pixel).
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 340, 520
PED_W = 3.0                          # inches across
PED_L = PED_W * FH / FW              # 4.59 long
PED_H = 1.30                         # box height
UNIT = PED_W / FW                    # inches per face unit

KNOB_R = 31                          # a knob's skirt, face units
KNOBS = {"Speed": (54, 80), "Time": (170, 76), "Pitch": (286, 80), "Blend": (54, 208), "Rand": (286, 208)}
# the toggles: kind "v" leans toward / away from the player (3 positions), "h" leans left / right (M / L, 2 positions)
TOGGLES = {"Hold Mode": (148, 208, "v", 3), "Direction": (192, 208, "v", 3),
           "Hold M/L": (54, 322, "h", 2), "On M/L": (286, 322, "h", 2)}
LEDS = {"Hold": (54, 268), "On": (286, 268)}
LED_R = 7.2
FS = {"Hold": (66, 442), "On": (274, 442)}           # footswitches
TWIST = (170.0, 442.0)               # the point the hatching is twisted around (the reel)
JACK_V = 300                         # the side jacks, face units from the top


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
