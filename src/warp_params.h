// warp_params.h - Warpz parameter list and its map onto the Tensor's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN (saved projects, the skin, the Q-Links and the Knob FX mapping depend on it). Only ever append.
//
// Every knob parameter holds the pedal's own MIDI value (0..127) and every switch the pedal's step, so a plugin value is
// the CC value the real pedal wants (Tensor owner's manual, "MIDI Continuous Controller Messages"). kCC below is that
// map; it is also printed in docs/CC-MAP.md and drawn on the skin's MIDI tab.

#pragma once

namespace wp {

enum P
{
    kLevel,                                            // ours: wet level trim (parameter 0 is nudged by the host on load)
    // --- pedal face, strip by strip (the Q-Link banks of the PEDAL tab) ---------------------------------------------
    kSpeed, kTime, kPitch, kBlend, kRand,              // SPEED, TIME, PITCH, BLEND, RAND knobs
    kHoldMode, kDir,                                   // HOLD toggle (next / replace / overdub), DIR toggle (rev / alt / fwd)
    kHoldML, kOnML,                                    // the two M / L toggles (hold footswitch, ON footswitch)
    kHold, kOn,                                        // HOLD and ON footswitches (latching touch keys here)
    // --- MIDI-only and hidden functions of the pedal -----------------------------------------------------------------
    kDrift,                                            // "hold the ON footswitch": playback keeps going, no snap back
    kDecay, kSemi, kGlide, kExpr,                      // loop decay (CC 25), pitch in semitones (CC 30), pitch glide (CC 31), expression (CC 4)
    // --- ours (the outboard column) ----------------------------------------------------------------------------------
    kSplice,                                           // segment / gate-loop length: MPC tempo divisions or free ms
    kSync,                                             // follow the MPC tempo
    kStyle,                                            // HOLD key style: Pedal (REC / OVR / NXT as the pedal) or Gate
    kRamp,                                             // ON engage ramp time (turntable stop)
    // --- BENT page (appended): tape-machine bends, all inert while Bend is down -------------------------------------
    kBCapstan, kBPinch, kBAzimuth, kBBias, kBSand, kBLeak, kBRails, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    -1,
    20, 21, 22, 23, 24,
    28, 29,
    85, 86,
    87, 88,
    90,
    25, 30, 31, 4,
    -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace wp
