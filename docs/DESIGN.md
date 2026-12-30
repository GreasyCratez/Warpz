# Warpz design notes

Modelled on the Red Panda Tensor (current manual: v1.2, April 2018, firmware 1.0.3+; the one on sale; no newer manual was
found). Numbers and behaviour only: no text, artwork or code copied. Reference: `briefs/Warpz-ref/` (the manual's text and
its control-overview page, reference only, never shipped). Source: redpandalab.com Tensor owner's manual.

## What the pedal does (from the manual)

- Realtime tape stop / slowdown / reverse, time stretch and pitch shift; hold loops up to 4.8 s; both footswitches can be
  momentary or latching; always listening, so bypass to effect has no gap; "intelligent randomization".
- Face: SPEED (-100 % .. +100 %, stopped at 12:00), TIME (1:4 .. 4:1, 1:1 at 12:00; compression only works on loops,
  live it plays at normal speed), PITCH (-2 .. +2 octaves, quantized to intervals), BLEND (dry .. wet), RAND; HOLD toggle
  (OVR overdub / REC replace / NXT next), DIR toggle (FWD / ALT / REV), two M / L toggles, HOLD and ON footswitches, a hold
  LED (red recording, green playing) and a bypass LED, expression input.
- ON: engage. With SPEED stopped, engaging ramps the speed down (turntable stop). Holding ON while engaged = DRIFT: the
  tape keeps playing at the set speed without splicing back to the present; release snaps back; if it falls too far behind
  (about 2.4 s) it stops. With ON momentary, drift is always on.
- HOLD: REC replaces the loop; OVR sets the length with the first recording, then overdubs (sound on sound, at the
  current control settings); NXT is two buffers, up to 2.4 s each: records one while playing the other, swapped at each
  press ("tap tempo"). Momentary: down records, up plays. Latching: press records, press plays. Pressing ON stops the loop
  and returns to live or bypass, whichever was active before.
- Loop direction: SPEED and DIR combine (both reverse = forward). In a loop PITCH changes the loop's playback speed;
  PITCH and TIME together set pitch and length separately.
- MIDI only: CC 25 loop decay, CC 30 / 31 pitch in semitones and glide, CC 90 drift. Expression: heel = normal playback,
  toe = the knobs. The pedal has 31 programs, reachable only over MIDI: no preset slots on the face, so Warpz has none.

## What we built, and where it is our reading

- **Engine** (`src/warp_engine.h`): one two-tap granular reader (60 ms Hann grains, half a grain apart) used twice, on the
  2.7 s live history and on the hold loop. S = tape position (rate `a`), R = grain read position (rate `b`). a == b is plain
  tape playback and is exact (reverse measured as a true reverse); a != b is stretch / pitch shift, and each new grain is
  slid up to 7.5 ms to continue the other grain (a waveform-similarity search), which keeps a held tone at its pitch.
  Live mode cannot hear the future: grain reads are clamped behind the write head; when the tape has fallen behind the
  splice length it snaps back to now at the next grain start. Reverse is therefore a stream of reversed segments.
- **Splice** (ours) is that segment length (note divisions of the MPC tempo with SYNC, else 40 ms .. 1.2 s). The pedal
  analyses your playing to size its segments; we do not (the manual gives no rule).
- **Pitch**: the manual (p.7, knob marks; PITCH -2 to +2 octaves, quantized to intervals) fixes the range and the quantizing; the exact marks are read from the printed panel. Our reading: 15 positions, semitones -24 -12 -10 -7 -5 -3 -2 0
  +2 +3 +5 +7 +10 +12 +24. CC 30 gives every semitone from -24 to +24.
- **Loop**: the recorded loop's seam is crossfaded (20 ms, folded into the loop so it stays seamless at any speed). Loop decay
  is applied once per visited sample per pass. NXT uses the two halves of the 4.8 s buffer (2.4 s each).
- **Touch keys**: each footswitch is two stacked touch keys picked by its M / L slide switch (0.1.1). Latching (default) is a
  toggle. Momentary uses the skin's `ResetOnGestureEnd` (unverified on hardware): the key springs back when the finger lifts.
  HOLD momentary = held while touched (record, release plays the loop, manual p.8 "M"). ON momentary = engaged only while
  touched ("the Tensor listens in bypass", manual p.8); the spring-back goes to the parameter default (1), so in momentary
  mode the stored On value is inverted (0 = touched = engaged) and the key and LED images are swapped to match. Momentary ON
  also keeps drift always on (manual p.8). Touching ON while a loop plays stops it (any ON edge) and the effect follows the
  key: the pedal would return to what was active before the loop, we do not.
- **Hold Style** (ours): *Pedal* is the behaviour above. *Gate* (our default) records one Splice length when HOLD goes down,
  plays it, and returns to live when HOLD goes up; OVR behaves as REC and NEXT swaps by itself every Splice. It exists so a
  single latched key, or one SHIFT knob on the MPC Sample, is a complete hold gesture.
- **Ramp** (ours): the engage ramp time, 0.05 .. 3 s. The pedal gives no number. It applies to any engage, not only to a
  stopped SPEED: the settings morph in from normal playback, so a reverse engages as a wind-down and wind-up.
- **Rand**: at each slice boundary (half a splice) a random event may fire: a stutter (repeat the last slice) or a shuffle
  (jump to a random slice), with speed and pitch scaled by a random fraction of how far the knobs are from normal. The
  manual describes the feel, not the algorithm.
- **Expression**: our reading of the direction is 127 = toe = the knobs, 0 = heel = normal.
- **Mono / stereo**: the pedal is mono; Warpz runs both channels through the same control state and is mono-compatible.
- **Level / blend**: equal-power BLEND; at the default program the plugin sits within 1 dB of bypass on a plucked saw.
  BLEND 0 and ON off are bit-exact dry.
- **Latency**: 4 samples (forward, speed +100 %, no pitch) up to a grain for pitch up; the dry path is not delayed.

## BENT (GC-43, acid yellow, hourglass)

Capstan (tape speed wanders), Pinch (loud notes drag the speed down), Azimuth (one channel late, highs rolled off), Bias
(saturation and hiss), Sand (drop-outs), Leak (output re-recorded: loop gain at most 0.55 through a soft clip), Rails (9 V /
6 V / starved motor: speed x 1 / 0.75 / 0.5). Bend Off is bit-identical (tested). Own RNG. Sources: circuitbenders.co.uk
style tape mods; DAFx papers on tape wow and flutter.

## Sources

Red Panda Tensor Owner's Manual v1.2 (April 2018), redpandalab.com (a copy was read from a retailer's download; Red Panda's
own download page is the reference). Granular / WSOLA-style overlap-add: Verhelst and Roelands 1993 (WSOLA), Zolzer (DAFx).

## 0.1.1: photo vs 0.1.0 (written before redrawing; `briefs/Warpz-ref/photo_front.jpg`)

| 0.1.0 | Real Tensor |
|---|---|
| Cream face, black print | Dark charcoal (~60,60,64) powder coat, white print |
| Large grey shard polygons, no hatch colour | Fine black / grey hatched shards, low contrast; yellow hatching band behind the top three knobs |
| Knobs 92 px, names above | Black knurled knobs with a thick white pointer bar; white bold names directly below (SPEED over BLEND, PITCH over RAND) |
| HOLD / DIR as three-way horizontal levers, legends NEXT / REPLACE / OVERDUB | Two vertical mini toggles between the row-2 knobs, legends OVR / REC / NXT (left) and FWD / ALT / REV (right) |
| LED and M-L toggle stored only | LED under BLEND and RAND, slide toggle M - L under each LED |
| Wordmark mid-face | Big spaced wordmark above the footswitches |
| Footswitches centred in the strips | Two chrome footswitches with captions HOLD (right of the left key) and ON (left of the right key) |
| No top edge | Power icon, up triangle, CTRL, down triangle; three jacks on the top edge |
| Logo as small crate mark | Red script logo at the bottom: ours is the Greasy.wtf logo in red (tools/greasy_wtf.png) |

Behaviour changes in 0.1.1: M / L touch keys work (above); the HOLD legend order follows the manual (OVR top, NXT bottom).
Kept as readings: segment length (Splice), glide time, ramp time, loop-decay mapping, random-event rules, Expression direction.

## Reskin 2026-12-08

Skin only (0.1.2). Real face (photo `briefs/Warpz-ref/photo_front.jpg`) against ours:

- **Enclosure**: charcoal sand powder coat, rounded die-cast corners, jacks on the top edge. Ours: same, sampled colours, edge bevel and drop shadow, knurled jack nuts.
- **Facets**: crumpled shards, each filled with fine hatching at its own angle and spacing, bare paint and solid black shards mixed in, running nearly to the bottom edge. Ours: a random shatter of a flat sheet, each shard with its own angle, pitch and duty (and a pitch drift across it), then the whole sheet twisted around a point between the footswitches so creases and lines bend like tape round a capstan (our spin). A wound-tape reel sits on that point.
- **Yellow band**: thin yellow hatching in the shards along the top ridge behind the knob row (finer than the 0.1.2 first draft, which read as chunky stripes).
- **Knobs**: matte black flat skirt, smaller knurled cap, long white bar from the cap to the skirt edge. Ours: height-map lit, 30-flute knurl on the cap, bar 0.2R..0.9R; pointer exact over all 127 frames.
- **Toggles**: chrome hex nut, dark glossy lever tip; tiny M / L toggles with a lever lying sideways. Footswitches: chrome nut, washer, domed button, all lit with a chrome environment.
- **Lettering**: Barlow Semi Condensed for legends, Montserrat ExtraBold wide-tracked for the wordmark, dark edge round white print as on the real face. Red script signature: ours is the Greasy.wtf logo in red.
- **Outboard box** (ours): the far field of the same twisted sheet, much quieter; notes in the same lettering.

Still differs: the real print is a laser-etched relief with real depth and grain (ours is an emboss approximation); the real wordmark letters are a custom slab, ours Montserrat; knob cap knurl is finer on the photo; the reel and crate mark are ours, deliberately.

Review round (same day): columns moved to 64 / 210 / 356 and the Q-Link frames now enclose the real component cells (validator 0 warnings), so the wordmark is fitted (cap 48 px, squeezed to 160 px, never shortened) wholly between banks A and C; HOLD and ON sit in that field too. Footswitches are round chrome bezels with washer rings; knobs have a visible ticked skirt around a smaller cap; the yellow hatching is one sweep across the whole width of the top ridge.

## Reskin 2026-12-14 (0.2.0): the real pedal, in 3D

Asked for by the user (the 3D house style of Howlz 0.2.0 / Junkz 0.2.0, handbook `references/pedal-3d-process.md`). Skin
art only: no DSP, parameter or Q-Link change (`skins/Q-Links.json` is byte-identical to 0.1.4, checked with `cmp`). The
MIDI and BENT pages are untouched.

Files: `tools/face_geom.py` (positions, measured off `briefs/Warpz-ref/photo_front.jpg`, never shipped),
`tools/face_paint.py` (the flat print: charcoal powder coat, shards of hatching twisted about the reel, yellow ridge,
white print, WARPZ wordmark, the Greasy.wtf mark in red), `tools/render_pedal.py` (Blender 5.1, own model; the plate
`tools/chassis/pedal.png`, `anchors.json` and the toggle patches are checked in), `tools/pedal3d.py` (live parts and the
control deck), `tools/make_skin.py`.

- The box and hardware are modelled: five matte black ten-flute knobs, four chrome mini toggles (HOLD and DIR in three
  positions, the two M / L in two, leaning sideways), two status LEDs (red HOLD, blue ON), two chrome footswitches.
- Live on the pedal: the five knob pointers (film strips in the plate's own perspective), the four toggles (rendered
  positions, dragged vertically or horizontally), both LEDs and both footswitches (clear touch keys; the M / L logic of
  0.1.1 is unchanged, including the inverted momentary ON).
- The control deck on the right keeps the four Q-Link columns in order: Speed, Blend, Hold M/L, Hold | Time, Hold Mode,
  Direction | Pitch, Rand, On M/L, On | Level, Splice, Sync, Hold Style (ours). Values print in the deck's slots; Hold,
  On and Sync show their state in the slot.
- Our spin kept: the twisted-tape hatching and the reel between the footswitches.

