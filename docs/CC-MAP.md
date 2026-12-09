# Warpz CC map

Every plugin value is the Tensor's own MIDI value, so a CC chart written for the real pedal works on this plugin's
parameters (the pedal answers on MIDI channel 1 by default; the MPC gives effects no MIDI, so this is a map to drive the
pedal from an MPC MIDI track, or to automate Warpz's parameters with the same numbers). Source: the Tensor owner's
manual v1.2, "MIDI Continuous Controller Messages" (Red Panda, saved in `briefs/Warpz-ref/`). Parameter index = the
plugin's parameter number.

| CC | Parameter (index) | Values | Notes |
|---|---|---|---|
| 4 | Expression (16) | 0-127 | the pedal's CTRL input. 0 = heel (normal playback), 127 = toe (your knobs). Our reading of the direction |
| 20 | Speed (1) | 0-127 | 0 = reverse 100 %, 64 = stopped, 127 = forward 100 % |
| 21 | Time (2) | 0-127 | 0 = 1:4 stretch, 64 = 1:1, 127 = 4:1 compress |
| 22 | Pitch (3) | 0-127 | -2 oct .. +2 oct, **quantized to 15 intervals** (our reading of the printed marks: -24 -12 -10 -7 -5 -3 -2 0 +2 +3 +5 +7 +10 +12 +24 semitones) |
| 23 | Blend (4) | 0-127 | 0 dry, 127 wet |
| 24 | Rand (5) | 0-127 | |
| 25 | Loop decay (13) | 0-127 | 0 = 0 dB, then -0.25 dB per step per overdub pass, 126 = -31.5 dB, 127 = old sound muted (splice) |
| 28 | Hold mode (6) | 0-42 / 43-85 / 86-127 | Next / Replace / Overdub. **Plugin 0 / 1 / 2** (the pedal's toggle reads OVER, REPL, NEXT top to bottom) |
| 29 | Direction (7) | 0-42 / 43-85 / 86-127 | Reverse / Alternate / Forward. **Plugin 0 / 1 / 2** |
| 30 | Pitch semitones (14) | 40-88 | 64 = unison, +-24. Overrides CC 22: whichever you moved last is active (plugin: the one that changed last) |
| 31 | Pitch glide (15) | 0-127 | time per octave (our scaling: 0 off .. 2 s per octave) |
| 85 | Hold footswitch M / L (8) | 0-63 / 64-127 | Momentary / Latching. **Plugin 0 / 1**. Picks which of the two HOLD touch keys is live; momentary springs back (ResetOnGestureEnd) |
| 86 | ON footswitch M / L (9) | 0-63 / 64-127 | Momentary / Latching. **Plugin 0 / 1**. Momentary: ON is engaged only while touched (stored value inverted, 0 = engaged) and DRIFT is always on, as on the pedal |
| 87 | Hold (10) | 127 record / 64 play / 0 stop | receive-only on the pedal. **Plugin: a key. Down = recording, up = playing the loop** (see README) |
| 88 | ON / bypass (11) | 0-63 bypass / 64-127 effect on | receive-only on the pedal. Plugin 0 / 1 |
| 90 | Drift (12) | 0-63 off / 64-127 on | receive-only on the pedal |

Not mapped: CC 80 / 81 (footswitch polarity, wiring) and the three SysEx messages (maximum input level, bypass mode,
MIDI channel); they configure the hardware, not the sound.

Ours, no CC: Level (0), Splice (17), Sync (18), Hold Style (19), Ramp (20) and the eight BENT parameters (21-28).
