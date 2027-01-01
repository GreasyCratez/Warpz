# Warpz

![Warpz](docs/screenshots/warpz.png)

A tape-style time warp for the MPC, by **GreasyCratez**. It listens to what you play all the time and can reverse it,
slow it down, stop it like a turntable, stretch it, squeeze it, shift its pitch and scatter it, then loop it. Modelled on
the Red Panda Tensor (current manual v1.2). Every control sits on the pedal's own MIDI CC values (`docs/CC-MAP.md`).
Stereo in and out, mono-compatible.

**Needs** MPC OS 3.10.1 or later, with External plugins enabled (Preferences > Enhancements (Beta) > Enable Enhancements
and External Plugin Support). It is an effect: it also runs on the **MPC Sample** as Knob FX (firmware 1.4.0 or later;
MIDI Config > Dev Enhancements (Beta) > Custom Plug-In Support; install through the microSD card in SD Card Access mode).

**Status:** 0.2.1 (2027-01-01): skin only: the pedal, deck and MIDI page lie on a wood desk; tested on the MPC Key 61 (MPC OS 3.11.0.12). Before it, 0.2.0 (2026-12-14): new 3D pedal skin, skin only, built and checked offline (validator 0 errors / 0 warnings, host_sim PASS, Q-Links.json unchanged). Before it, 0.1.4 (2026-12-12): picking a preset now moves the on-screen knobs. Earlier, 0.1.3 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

**Earlier status:** 0.1.2 (skin only: new face, hardware and lettering) built and tested offline 2026-12-08; installed on the MPC Key 61 2026-12-08 (app restarted). Tests on the final build 2026-12-08: DSP tests, validator 0 errors / 0 warnings, native + arm32 + arm64, host_sim PASS (20 / 20).

## Look

0.2.0: the pedal as a 3D object, after the real pedal's face: a charcoal powder-coat box covered in shards of fine hatching, which we twist around a wound reel between the two footswitches (our spin: the lines bend like tape round a capstan), with yellow hatching along the top ridge behind five matte black knobs (ten flutes, a fat white pointer bar). Chrome mini toggles for HOLD (OVR / REC / NXT) and DIR (FWD / ALT / REV), red and blue status LEDs, M - L switches, a wide white WARPZ wordmark, two chrome footswitches and our Greasy.wtf mark in red. A black control deck beside it holds the four Q-Link columns with their values (our outboard column included). The MIDI page and the BENT page are as before. The M / L switches work: Momentary keys spring back when you let go (unverified on hardware).

## Pages (MPC Key 61: Q-Links in vertical columns)

| Page | What |
|---|---|
| PEDAL | The 3D pedal on the left; on the right a control deck with the four Q-Link columns (three for the pedal's strips, and our outboard column D) |
| MIDI | The pedal's MIDI-only functions (Expression, Loop Decay, Semitone, Glide, Drift), our Ramp, and the CC chart |
| BENT | The circuit-bent tape board (GC-43, acid yellow, hourglass): six bends, a switch, BEND |

| Q-Links (top to bottom) | A (13 9 5 1) | B (14 10 6 2) | C (15 11 7 3) | D (16 12 8 4, ours) |
|---|---|---|---|---|
| PEDAL | Speed, Blend, Hold M/L, **Hold** key | Time, Hold Mode, Direction | Pitch, Rand, On M/L, **On** key | Level, Splice, Sync, Hold Style |
| MIDI | Expression, Loop Decay, Semitone, Glide | Ramp, Drift | | |
| BENT | Capstan, Pinch, Azimuth, Bias | Sand, Leak, Rails, Bend | | |

## Controls

- **Speed** reverse 100 % .. stopped .. forward 100 %. Tape speed: pitch follows. Live, reverse plays the last bit
  backwards, in segments of the **Splice** length.
- **Time** 1:4 .. 4:1, stretch / squeeze without changing pitch (squeezing only works on a hold loop; live it plays at normal speed).
- **Pitch** -2 .. +2 octaves in 15 musical steps. In a hold loop it changes the loop's speed; Time + Pitch together set pitch and length apart.
- **Blend** dry .. wet (equal power). **Rand** random stutters and slices; Speed and Pitch are scattered by how far they are turned.
- **Hold Mode** Next / Replace / Overdub. **Direction** Reverse / Alternate / Forward (combines with Speed: both reverse = forward).
- **On** key: effect on / off. Engaging with Speed stopped winds the tape down (**Ramp** sets how long). Touching On while a loop plays stops it.
- **Hold** key: down = recording, up = the loop plays. With Hold Style **Pedal**: Replace re-records; Overdub adds sound on sound (Loop Decay fades the old sound);
  Next records one buffer while playing the last, swapping at each touch (tap tempo, up to 2.4 s). With Hold Style **Gate** (our default): down records one
  Splice length and plays it, up returns to live.
- **Drift** (MIDI page): the tape keeps running at the set speed instead of snapping back; it stops after about 2.3 s. With On M/L = Momentary it is always on.
- **Hold M/L**, **On M/L**: stored (CC 85, 86). Touch keys have no hold gesture, so only On = Momentary does something (Drift always on).
- **Splice** (ours): live segment length and Gate loop length: note values of the MPC tempo with **Sync**, else 40 ms .. 1.2 s.
- **Level** (ours): wet trim. **Expression** (CC 4): heel = normal playback, toe = your knobs (127 = toe, our reading).

## Programs (18)

Init (reverse, 50 %), Reverse Solo, Tape Rewind (Drift on), Turntable Stop (ON starts off: touch it), Octave Down, Octave Up, Voice Doubler,
Tape Flanger, Slow Motion, Sub Drift, Stutter Slicer, Random Shuffle, Fifths Reverse, Gate Looper, then Bent: Wobbly Capstan, Squeezed Pinch, Sandstorm,
Leaky Hourglass, Starved Motor.

## MPC Sample (Knob FX)

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Speed | Pitch |
| 2 | Time | Rand |
| 3 | Blend | Hold (a bool: half a turn flips it) |

Program 0 on the MPC Sample: engaged, Speed reverse 100 % (a warp plays at once, no footswitch), Blend 50 %, Hold off, Hold Style Gate, Sync on (Splice
1/8 note at the MPC tempo, 200 ms when the MPC is stopped; the time knob stays Time, which does not depend on Sync). Turn the Hold knob up: it records one Splice
and loops it; turn it down: back to live. Everything else stays at the program 0 values.

## CPU and memory

On the PC (this number is not the MPC's): Init (reverse) 0.2 % of one core, 440x real time; worst case (pitch + stretch + Rand at once) 0.7 %, 140x real time.
Memory per instance: about 5.8 MB, allocated once (live history 2.7 s and loop 4.8 s, stereo float, sized for 96 kHz). No allocation, locks, logging or I/O in `process()`.

## Measured (host_sim and `tests/dsp_test.cpp`)

Pitch at all 15 Pitch steps within 2 cents (live, a held tone); Speed 112 / 96 within 1 cent (slower speeds splice, so they wander up to 21 cents); reverse
correlates 1.000 with the reversed input; loop stretch 1:2 = 1.00 s for a 0.5 s burst, 1:4 = 2.06 s for 0.5 s, pitch kept (440.5 Hz); hold level over 9 s
within 0.06 dB; the loop seam is click-free (second difference at the level of a clean tone); a speed sweep through zero reverse-to-forward peaks at the level
of a clean tone's second difference (no click); tape-stop ramp matches the Ramp time; Blend 0 and On off are bit-exact dry; Bend Off bit-identical; every
program finite and not silent; 25 s random-parameter stress in six modes finite. Init within 1 dB of bypass on a plucked saw.

## Not implemented, or our reading

The pedal's segment sizing (it listens to your playing) is replaced by the Splice length. Pitch intervals, glide time, ramp time, loop-decay mapping of the
Expression direction, and random-event rules are readings (`docs/DESIGN.md`). The pedal's analog / DSP bypass mode and its footswitch gestures are not modelled.
No MIDI is sent or received: the MPC gives effects no MIDI. No preset slots (the pedal has none on its face).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez) and [mpcplug.com](https://mpcplug.com).
The plugins are free. [Leave a tip](https://ko-fi.com/greazy).

## Licence

MIT. Copyright (c) 2026 GreasyCratez. The Barlow fonts are OFL (`tools/fonts/`).

## Changes

* **0.2.1** (2027-01-01): the PEDAL and MIDI pages lie on a butcher-block wood desk with wood showing round; the pedal is a little smaller. Skin only: sound, parameters and Q-Links unchanged.
* **0.2.0** (2026-12-14): new 3D pedal skin (a Blender-rendered box with live knobs, toggles, LEDs and footswitches, and a control deck for the Q-Link columns, the Greasy.wtf mark). Skin only: sound, parameters and Q-Links unchanged.
* **0.1.4** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.3** (2026-12-10): The status LED now glows when the pedal is on and stays dark when it is off, so the
  footswitch's state reads at a glance on the MPC screen. Skin only: sound, parameters and Q-Links unchanged.
* **0.1.2** (2026-12-09): First release: pedal face, MIDI chart page, hold loops, MPC tempo sync, BENT page, 18 programs.
