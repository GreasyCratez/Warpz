// Warpz.cpp - Warpz: a tape-style time warp insert effect for standalone MPCs, modelled on the Red Panda Tensor, with
// every control on the pedal's own MIDI CC values.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/warp_engine.h, the parameter list and CC map in src/warp_params.h, the defaults / settings map /
// factory programs in src/warp_map.h (all shared with the tests). This file feeds the engine, follows the MPC tempo,
// decides whether the PITCH knob or the semitone parameter is the active pitch, and formats the values for the screen.
//
// Signal flow: input -> live history + hold loop -> two-tap granular reader (speed, reverse, stretch, pitch) -> BLEND.
//
// Threads: built the MoodRing 0.1.3 way. Warpz never calls the host (the one exception: after a preset pick, see gc_preset_report.h), never writes its own parameters and starts no
// threads:
//   * the LEDs are drawn by the skin straight from the HOLD and ON parameters;
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread;
//   * the engine allocates everything in its constructor (for up to 96 kHz); process() allocates nothing.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract), so there is no MIDI code. The
// parameter values are the pedal's CC values; docs/CC-MAP.md shows how to drive the real pedal from an MPC MIDI track.
// The pedal has no preset slots on its face (its 31 programs are MIDI only), so Warpz has none either.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "warp_engine.h"
#include "warp_map.h"
#include "warp_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace wp;

class Warpz : public mpc::Plugin
{
public:
    Warpz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int idx) { addParam(choiceParam(id, name, std::move(c), (int)kDef[idx])); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);
        // pedal face
        knob("speed", "Speed", kSpeed);
        knob("time", "Time", kTime);
        knob("pitch", "Pitch", kPitch);
        knob("blend", "Blend", kBlend);
        knob("rand", "Rand", kRand);
        tri("holdmode", "Hold Mode", { "Next", "Replace", "Overdub" }, kHoldMode);
        tri("dir", "Direction", { "Reverse", "Alternate", "Forward" }, kDir);
        tri("holdml", "Hold M/L", { "Momentary", "Latching" }, kHoldML);
        tri("onml", "On M/L", { "Momentary", "Latching" }, kOnML);
        sw("hold", "Hold", kHold);
        sw("on", "On", kOn);
        // MIDI-only / hidden
        sw("drift", "Drift", kDrift);
        knob("decay", "Loop Decay", kDecay);
        addParam(floatParam("semi", "Semitone", 40.0f, 88.0f, kDef[kSemi], "", 0));
        knob("glide", "Glide", kGlide);
        knob("expr", "Expression", kExpr);
        // ours
        knob("splice", "Splice", kSplice);
        sw("sync", "Sync", kSync);
        tri("style", "Hold Style", { "Pedal", "Gate" }, kStyle);
        knob("ramp", "Ramp", kRamp);
        // BENT
        knob("b_capstan", "Capstan", kBCapstan);   // finger on the capstan: the tape speed wanders (wow and flutter)
        knob("b_pinch", "Pinch", kBPinch);         // a worn pinch roller: loud notes drag the tape speed down
        knob("b_azimuth", "Azimuth", kBAzimuth);   // a skewed head: one channel late, the highs rolled off
        knob("b_bias", "Bias", kBBias);            // bias bodged hot: saturation and hiss
        knob("b_sand", "Sand", kBSand);            // sand in the oxide: random drop-outs
        knob("b_leak", "Leak", kBLeak);            // output bodged back to the record head
        tri("b_rails", "Rails", { "9V", "6V", "Starve" }, kBRails);   // supply to the motor: stock / low / starved
        addParam(boolParam("b_bend", "Bend", false));                  // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Warpz: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();

        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));

        // PITCH knob or the semitone parameter: the one moved last is the active pitch (the manual's rule)
        if (v[kPitch] != lastPitch_) { useSemi_ = false; lastPitch_ = v[kPitch]; }
        if (v[kSemi] != lastSemi_) { useSemi_ = true; lastSemi_ = v[kSemi]; }

        // tempo: the MPC's while it plays, else free milliseconds
        double bpm = 0.0;
        if (v[kSync] >= 0.5f && ctx.transport.playing && ctx.transport.tempoValid) bpm = std::clamp(ctx.transport.bpm, 20.0, 400.0);
        lastBpm_.store((float)bpm, std::memory_order_relaxed);

        engine_.set(toSettings(v, bpm, useSemi_));
        const int n = ctx.numFrames;
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        switch (index)
        {
            case kLevel:
            {
                const float g = wrp::levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kSpeed:
            {
                const float s = wrp::speedOf(v);
                if (iv == 64) { out = "Stop"; return true; }
                std::snprintf(buf, sizeof buf, "%s%d %%", s < 0 ? "Rev " : "", (int)std::lround(std::fabs(s) * 100.0f));
                out = buf; return true;
            }
            case kTime:
            {
                const float x = wrp::timeExp(v);
                if (std::fabs(x) < 0.02f) { out = "1:1"; return true; }
                const float r = std::pow(4.0f, std::fabs(x));
                std::snprintf(buf, sizeof buf, x < 0 ? "1:%.1f" : "%.1f:1", (double)r);
                out = buf; return true;
            }
            case kPitch:
            {
                const int st = (int)wrp::pitchSemis(v);
                if (st == 0) { out = "Unison"; return true; }
                if (st == 12 || st == -12 || st == 24 || st == -24) std::snprintf(buf, sizeof buf, "%+d oct", st / 12);
                else std::snprintf(buf, sizeof buf, "%+d st", st);
                out = buf; return true;
            }
            case kSemi:
                std::snprintf(buf, sizeof buf, "%+d st", iv - 64);
                out = buf; return true;
            case kBlend:
                if (iv <= 0) out = "Dry"; else if (iv >= 127) out = "Wet"; else out = pct(v);
                return true;
            case kRand: case kExpr:
                if (iv <= 0) { out = index == kRand ? "Off" : "Heel"; return true; }
                out = pct(v); return true;
            case kDecay:
                if (iv <= 0) { out = "0 dB"; return true; }
                if (iv >= 127) { out = "Splice"; return true; }
                std::snprintf(buf, sizeof buf, "-%.1f dB", 0.25 * iv);
                out = buf; return true;
            case kGlide:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%.2f s/oct", (double)wrp::glideSec(v));
                out = buf; return true;
            case kSplice:
            {
                const double bpm = lastBpm_.load(std::memory_order_relaxed);
                if (bpm > 0.0) { out = subNames()[subIndex(v)]; return true; }
                std::snprintf(buf, sizeof buf, "%.0f ms", (double)freeSpliceSec(v) * 1000.0);
                out = buf; return true;
            }
            case kRamp:
                std::snprintf(buf, sizeof buf, "%.2f s", (double)wrp::rampSecOf(v));
                out = buf; return true;
            case kBCapstan: case kBPinch: case kBAzimuth: case kBBias: case kBSand: case kBLeak:
                if (iv <= 0) { out = "Off"; return true; }
                out = pct(v); return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Warpz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('W', 'r', 'p', 'z');   // == "uid" in plugin.json
        i.version = 1040;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the MPC drops plugin MIDI output and gives effects no MIDI (host contract)
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void audioReset()
    {
        engine_.reset();
        lastPitch_ = param(kPitch).toPlain(getNormalised(kPitch));
        lastSemi_ = param(kSemi).toPlain(getNormalised(kSemi));
        useSemi_ = false;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    wrp::Engine engine_;
    double fs_ = 48000.0;
    float lastPitch_ = 64.0f, lastSemi_ = 64.0f;
    bool useSemi_ = false;
    std::atomic<float> lastBpm_{ 0.0f };      // the tempo SPLICE is following (screen text only)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Warpz)
