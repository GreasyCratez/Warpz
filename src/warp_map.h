// warp_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "warp_engine.h"
#include "warp_params.h"

#include <cmath>
#include <initializer_list>

namespace wp {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1).
constexpr float kDef[kNumParams] = {
    64,                          // Level
    0, 64, 64, 64, 0,            // Speed (-100 %: reverse), Time (1:1), Pitch (unison), Blend (half), Rand (off)
    1, 2,                        // Hold mode (replace), Direction (forward)
    0, 1,                        // Hold M/L (momentary), ON M/L (latching)
    0, 1,                        // Hold key up, ON key down (engaged)
    0,                           // Drift
    0, 64, 0, 127,               // Decay, Semitone (unison), Glide, Expression (toe down = the knobs)
    60, 1, 1, 64,                // Splice, Sync, Style (gate), Ramp
    0, 0, 0, 0, 0, 0, 0, 0,      // BENT
};

// Splice length: note values of the MPC tempo (bpm > 0), else free milliseconds.
constexpr int kSubN = 10;
constexpr float kSubBeats[kSubN] = { 0.125f, 1.0f / 6.0f, 0.25f, 1.0f / 3.0f, 0.5f, 2.0f / 3.0f, 1.0f, 4.0f / 3.0f, 2.0f, 4.0f };
inline const char* const* subNames()
{
    static const char* const n[kSubN] = { "1/32", "1/16T", "1/16", "1/8T", "1/8", "1/4T", "1/4", "1/2T", "1/2", "1 bar" };
    return n;
}
inline int subIndex(float v) { return std::clamp((int)(v / 128.0f * (float)kSubN), 0, kSubN - 1); }
inline float freeSpliceSec(float v) { return 0.04f * std::pow(30.0f, std::clamp(v, 0.0f, 127.0f) / 127.0f); }
inline float spliceSecOf(float v, double bpm)
{
    float s = bpm > 0.0 ? (float)(kSubBeats[subIndex(v)] * 60.0 / bpm) : freeSpliceSec(v);
    return std::clamp(s, 0.03f, 2.3f);
}

// The engine's settings from plain parameter values. useSemi: CC 30 was moved after the PITCH knob.
inline wrp::Settings toSettings(const float* v, double bpm = 0.0, bool useSemi = false)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    wrp::Settings s;
    s.level = v[kLevel]; s.speed = v[kSpeed]; s.time = v[kTime]; s.pitch = v[kPitch]; s.blend = v[kBlend]; s.rand = v[kRand];
    s.holdMode = std::clamp(i(kHoldMode), 0, 2); s.dir = std::clamp(i(kDir), 0, 2);
    s.hold = b(kHold); s.onMomentary = i(kOnML) == 0;
    // Momentary ON: the key is bypassed at rest and engaged while held (manual p.8). The touch key springs back to the
    // parameter's default (1), so in this mode the stored value is inverted: 0 = held = engaged.
    s.on = s.onMomentary ? !b(kOn) : b(kOn); s.drift = b(kDrift);
    s.decay = v[kDecay]; s.semi = v[kSemi]; s.glide = v[kGlide]; s.expr = v[kExpr]; s.useSemi = useSemi;
    s.spliceSec = spliceSecOf(v[kSplice], b(kSync) ? bpm : 0.0);
    s.gate = i(kStyle) == 1;
    s.rampSec = wrp::rampSecOf(v[kRamp]);
    s.bend = b(kBend);
    s.bCapstan = v[kBCapstan]; s.bPinch = v[kBPinch]; s.bAzimuth = v[kBAzimuth]; s.bBias = v[kBBias]; s.bSand = v[kBSand];
    s.bLeak = v[kBLeak]; s.bRails = std::clamp(i(kBRails), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Factory programs: each is built around a different part of the pedal. The last five carry bends.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Reverse Solo", { { kBlend, 127 }, { kSplice, 72 }, { kDrift, 0 } } },
        { "Tape Rewind", { { kBlend, 127 }, { kDrift, 1 }, { kSplice, 90 } } },
        { "Turntable Stop", { { kOn, 0 }, { kSpeed, 64 }, { kBlend, 127 }, { kRamp, 70 } } },
        { "Octave Down", { { kSpeed, 127 }, { kPitch, 9 }, { kBlend, 100 } } },
        { "Octave Up", { { kSpeed, 127 }, { kPitch, 118 }, { kBlend, 90 } } },
        { "Voice Doubler", { { kSpeed, 120 }, { kPitch, 82 }, { kTime, 56 }, { kBlend, 80 } } },
        { "Tape Flanger", { { kSpeed, 120 }, { kBlend, 64 }, { kSplice, 80 } } },
        { "Slow Motion", { { kSpeed, 127 }, { kTime, 8 }, { kBlend, 120 }, { kSplice, 84 } } },
        { "Sub Drift", { { kSpeed, 127 }, { kPitch, 0 }, { kBlend, 80 } } },
        { "Stutter Slicer", { { kSpeed, 127 }, { kRand, 40 }, { kSplice, 28 }, { kBlend, 110 } } },
        { "Random Shuffle", { { kSpeed, 127 }, { kRand, 118 }, { kPitch, 88 }, { kSplice, 40 }, { kBlend, 120 } } },
        { "Fifths Reverse", { { kSpeed, 0 }, { kPitch, 100 }, { kBlend, 90 } } },
        { "Gate Looper", { { kSpeed, 127 }, { kSplice, 44 }, { kDir, 1 }, { kBlend, 127 } } },
        { "Bent: Wobbly Capstan", { { kSpeed, 127 }, { kBlend, 110 }, { kBend, 1 }, { kBCapstan, 96 } } },
        { "Bent: Squeezed Pinch", { { kSpeed, 127 }, { kBlend, 110 }, { kBend, 1 }, { kBPinch, 100 } } },
        { "Bent: Sandstorm", { { kSpeed, 0 }, { kBlend, 100 }, { kBend, 1 }, { kBSand, 110 }, { kBBias, 40 } } },
        { "Bent: Leaky Hourglass", { { kSpeed, 0 }, { kBlend, 90 }, { kBend, 1 }, { kBLeak, 100 }, { kBRails, 1 } } },
        { "Bent: Starved Motor", { { kSpeed, 127 }, { kBlend, 100 }, { kBend, 1 }, { kBRails, 2 }, { kBAzimuth, 80 }, { kBBias, 70 } } },
    };
    return p;
}

}  // namespace wp
