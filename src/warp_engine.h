// warp_engine.h - Warpz DSP: tape-style time warping of a live buffer, with hold loops. No framework dependencies.
//
// SPDX-License-Identifier: MIT
//
// SIGNAL FLOW (per channel, one shared control state):
//
//   input --+--> live history (2.7 s ring, always recording) --> LIVE READER --+
//           |                                                                   +--> wet --> level --> BLEND --> out
//           +--> hold loop (REC / OVR / NXT, up to 4.8 s) ----> LOOP READER ----+
//   dry ------------------------------------------------------------------------------------------------^
//
// A READER is a two-tap granular resampler (Hann windows, the taps half a grain apart, grain 60 ms):
//   S  = the tape position (where the tape "is"), moving a samples per output sample   (a = time rate)
//   R  = each tap's read position inside its grain, moving b samples per output sample (b = tape speed = pitch ratio)
// When a == b the two taps read the very same continuous signal, so plain tape playback (forward, reverse, slow, fast)
// is exact. When a != b (time stretch, pitch shift) the grains re-anchor on S every half grain. This one scheme is
// speed, reverse, stretch and pitch shift, in live mode and in loop mode.
//
// LIVE mode can never hear the future: grain read positions are clamped behind the write head. When the tape falls
// behind by more than the splice length it snaps back to "now" at the next grain start (windowed, so no click).
// Reverse is therefore a stream of reversed segments. DRIFT lets the tape fall behind up to 2.3 s, then it stops.
//
// LOOP mode plays a recorded loop whose seam is already crossfaded, so loop playback needs no extra windowing. Pitch
// changes the loop speed (a = b), TIME changes the loop length on its own (a != b), as the manual describes.
//
// Everything is allocated once (constructor, for up to 96 kHz); nothing allocates in process().

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace wrp {

constexpr float kPi = 3.14159265358979f;
constexpr int kPitchN = 15;
constexpr int kPitchSemis[kPitchN] = { -24, -12, -10, -7, -5, -3, -2, 0, 2, 3, 5, 7, 10, 12, 24 };

inline int pitchIndex(float v) { return std::clamp((int)std::lround(v / 127.0f * 14.0f), 0, kPitchN - 1); }
inline float pitchSemis(float v) { return (float)kPitchSemis[pitchIndex(v)]; }
// SPEED knob: 0 = -100 % (reverse), 64 = stopped, 127 = +100 %
inline float speedOf(float v) { return v >= 64.0f ? std::min(1.0f, (v - 64.0f) / 63.0f) : std::max(-1.0f, (v - 64.0f) / 64.0f); }
// TIME knob as an exponent of 4: 0 -> -1 (1:4 stretch), 64 -> 0, 127 -> +1 (4:1 compress)
inline float timeExp(float v) { return v >= 64.0f ? std::min(1.0f, (v - 64.0f) / 63.0f) : std::max(-1.0f, (v - 64.0f) / 64.0f); }
inline float levelGain(float v)
{
    if (v <= 0.0f) return 0.0f;
    const float db = v < 64.0f ? (v - 64.0f) / 64.0f * 48.0f : (v - 64.0f) / 63.0f * 12.0f;
    return std::pow(10.0f, db / 20.0f);
}
// Decay per overdub pass in dB (CC 25: 0 = 0 dB, 126 = -31.5 dB in 0.25 dB steps, 127 = the old sound is muted)
inline float decayGain(float v)
{
    const int c = (int)std::lround(v);
    if (c <= 0) return 1.0f;
    if (c >= 127) return 0.0f;
    return std::pow(10.0f, -0.25f * (float)c / 20.0f);
}
inline float glideSec(float v) { const float x = v / 127.0f; return x * x * 2.0f; }   // seconds per octave (our reading)
inline float rampSecOf(float v) { return 0.05f + (v / 127.0f) * (v / 127.0f) * 2.95f; }   // 0.05 .. 3 s

struct Settings
{
    float level = 64, speed = 0, time = 64, pitch = 64, blend = 64, rand = 0;
    float semi = 64, glide = 0, decay = 0, expr = 127;
    bool useSemi = false;                 // CC 30 (semitones) was moved after the PITCH knob
    int holdMode = 1;                     // 0 next, 1 replace, 2 overdub
    int dir = 2;                          // 0 reverse, 1 alternate, 2 forward
    bool hold = false, on = true, onMomentary = false, drift = false, gate = true;
    float spliceSec = 0.2f;               // segment length (live) / gate loop length
    float rampSec = 0.5f;                 // ON engage ramp
    // BENT
    bool bend = false;
    float bCapstan = 0, bPinch = 0, bAzimuth = 0, bBias = 0, bSand = 0, bLeak = 0;
    int bRails = 0;
};

class Engine
{
public:
    Engine()
    {
        constexpr int kMaxFs = 96000;
        hCap_ = 1; while (hCap_ < (int)(2.5 * kMaxFs) + 16384) hCap_ <<= 1;
        for (auto& b : live_) b.assign((size_t)hCap_, 0.0f);
        loopCap_ = (int)(4.8 * kMaxFs) + 8;
        for (auto& b : loop_) b.assign((size_t)loopCap_, 0.0f);
        for (int i = 0; i <= 1024; ++i) { const float s = std::sin(kPi * (float)i / 1024.0f); win_[i] = s * s; }
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = std::clamp(fs, 8000.0f, 96000.0f);
        W_ = std::max(256, (int)(0.060 * fs_));
        invW_ = 1.0f / (float)W_;
        H_ = 1; while (H_ < (int)(2.5 * fs_) + 8192) H_ <<= 1;
        mask_ = H_ - 1;
        loopMax_ = std::min(loopCap_ - 8, (int)(4.8 * fs_));
        halfMax_ = loopMax_ / 2;
        reset();
    }

    void reset()
    {
        for (auto& b : live_) std::fill(b.begin(), b.begin() + H_, 0.0f);
        wc_ = 4096;
        recording_ = playing_ = od_ = nxt_ = false;
        recPos_ = 0; loopLen_ = 0; playBase_ = 0; recBase_ = 0;
        wLoop_ = 0.0f; gEng_ = s_.on ? 1.0f : 0.0f; gdCur_ = gEng_ * 0.0f + 1.0f; gwCur_ = 0.0f; morph_ = 1.0f; stopMul_ = 1.0f;
        first_ = true;
        initReader(lr_, true);
        initReader(pr_, false);
        semiCur_ = 0.0f;
        sliceCnt_ = 1;
        fSpeed_ = fSemi_ = 1.0f;
        rng_ = 0x9E3779B9u; brng_ = 0x1234567u;
        wow_ = 0.0f; env_ = 0.0f; bendMul_ = 1.0f; sandT_ = 1.0f; sandG_ = 1.0f; sandCnt_ = 0; lpL_ = lpR_ = 0.0f;
        std::memset(azR_, 0, sizeof azR_); azW_ = 0;
        prevWet_[0] = prevWet_[1] = 0.0f;
    }

    void set(const Settings& s) { s_ = s; }

    int latencySamples() const { return kGuard + 1; }
    bool isLooping() const { return playing_; }
    bool isRecording() const { return recording_; }
    int loopLength() const { return loopLen_; }
    float grainSamples() const { return (float)W_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        edges();
        const Settings& s = s_;
        const float m = std::clamp(s.blend / 127.0f, 0.0f, 1.0f);
        const float lvl = levelGain(s.level);
        const bool engagedNow = s.on || recording_ || playing_;
        const float gEngStep = 1.0f / (0.004f * fs_);
        const float wLoopStep = 1.0f / (0.012f * fs_);
        const double sm = 1.0 - std::exp(-1.0 / (0.006 * (double)fs_));

        // ---- block-rate targets ------------------------------------------------------------------------------------
        {
            const float rstep = (float)n / (std::max(0.02f, s.rampSec) * fs_);
            morph_ = std::min(1.0f, morph_ + rstep);
        }
        const float mo = std::clamp(s.expr / 127.0f, 0.0f, 1.0f) * morph_;
        const float vKnob = speedOf(s.speed);
        const float expC = timeExp(s.time);
        const float semiKnob = s.useSemi ? std::clamp(s.semi - 64.0f, -24.0f, 24.0f) : pitchSemis(s.pitch);
        const bool driftOn = (s.drift || s.onMomentary) && !playing_;
        const float randAmt = std::clamp(s.rand / 127.0f, 0.0f, 1.0f);
        const float dirS = s.dir == 0 ? -1.0f : 1.0f;
        const int sliceLen = std::max((int)(0.04f * fs_), (int)(0.5f * s.spliceSec * fs_));
        const double dmaxBase = std::clamp((double)s.spliceSec, 0.03, 2.3) * fs_;
        const double dDrift = 2.3 * fs_;
        const float glideStep = s.glide <= 0.0f ? 12.0f / (0.01f * fs_) : 12.0f / (std::max(0.01f, glideSec(s.glide)) * fs_);
        const float decay = decayGain(s.decay);

        // equal-power BLEND, gains computed once per block and ramped across it (no per-sample transcendentals)
        const float tgtEng = engagedNow ? 1.0f : 0.0f;
        const float gdPrev = gdCur_, gwPrev = gwCur_;
        gEng_ = gEng_ < tgtEng ? std::min(tgtEng, gEng_ + gEngStep * (float)n) : std::max(tgtEng, gEng_ - gEngStep * (float)n);
        const float mm = m * gEng_;
        gdCur_ = mm <= 0.0f ? 1.0f : std::cos(mm * 0.5f * kPi);
        gwCur_ = mm <= 0.0f ? 0.0f : std::sin(mm * 0.5f * kPi);
        const float gd0 = gdPrev, gw0 = gwPrev, gdStep = (gdCur_ - gdPrev) / (float)n, gwStep = (gwCur_ - gwPrev) / (float)n;

        for (int i = 0; i < n; ++i)
        {
            const float xl = inL[i], xr = inR[i];
            float wl = xl, wr = xr;
            if (s.bend && s.bLeak > 0.0f)
            {
                const float lg = s.bLeak / 127.0f * 0.55f;
                wl += lg * soft(prevWet_[0]); wr += lg * soft(prevWet_[1]);
            }
            const int idx = (int)(wc_ & mask_);
            live_[0][(size_t)idx] = wl; live_[1][(size_t)idx] = wr;

            // ---- bends: speed multipliers (control rate 32) ------------------------------------------------------
            if (s.bend && (i & 31) == 0)
            {
                wow_ += (bnoise() - wow_) * 0.03f;
                const float a = std::fabs(xl) + std::fabs(xr);
                env_ = a * 0.5f > env_ ? a * 0.5f : env_ * 0.9985f;
                bendMul_ = 1.0f + s.bCapstan / 127.0f * 0.12f * wow_ * 3.0f;
                bendMul_ *= 1.0f - s.bPinch / 127.0f * 0.6f * std::min(1.0f, env_ * 2.0f);
                bendMul_ *= s.bRails == 1 ? 0.75f : (s.bRails == 2 ? 0.5f : 1.0f);
                if (s.bSand > 0.0f)
                {
                    if (--sandCnt_ <= 0)
                    {
                        const float p = s.bSand / 127.0f * 0.04f;
                        if (brand() < p) { sandCnt_ = 2 + (int)(brand() * 0.03f * fs_ / 32.0f); sandT_ = 0.1f; }
                        else { sandCnt_ = 1; sandT_ = 1.0f; }
                    }
                }
            }
            const float bm = s.bend ? bendMul_ : 1.0f;

            // ---- randomisation clock ------------------------------------------------------------------------------
            if (randAmt > 0.003f && --sliceCnt_ <= 0)
            {
                sliceCnt_ = sliceLen;
                randEvent(randAmt, sliceLen, playing_);
            }
            else if (randAmt <= 0.003f) { fSpeed_ = fSemi_ = 1.0f; }

            // ---- smoothed pitch (glide: constant time per octave) ------------------------------------------------
            const float semiT = mo * semiKnob * fSemi_;
            if (semiCur_ < semiT) semiCur_ = std::min(semiT, semiCur_ + glideStep); else if (semiCur_ > semiT) semiCur_ = std::max(semiT, semiCur_ - glideStep);
            const float r = std::exp2(semiCur_ * (1.0f / 12.0f));
            const float vT = (1.0f + (vKnob * fSpeed_ - 1.0f) * mo) * bm;
            const float c = std::exp2(2.0f * expC * mo);   // 4^(x*mo)

            // ---- LIVE reader -------------------------------------------------------------------------------------
            float lL = 0.0f, lR = 0.0f;
            if (wLoop_ < 1.0f || !playing_)
            {
                double limit = std::min(dDrift, std::max(dmaxBase * (lr_.aCur < 0 ? 1.0 + std::fabs(lr_.aCur) : 1.0), (double)sliceLen * (2.0 + 6.0 * randAmt) * (randAmt > 0.003f ? 1.0 : 0.0)));
                if (driftOn) limit = dDrift * 1.06;
                liveLimit_ = limit;
                const double D = (double)wc_ - lr_.S;
                if (driftOn && D > dDrift * 0.97) stopMul_ = std::max(0.0f, stopMul_ - 1.0f / (0.3f * fs_));
                else stopMul_ = std::min(1.0f, stopMul_ + 1.0f / (0.02f * fs_));
                const double aT = (double)vT * std::min(1.0f, c) * stopMul_;
                const double bT = (double)vT * r * stopMul_;
                lr_.aCur += (aT - lr_.aCur) * sm; lr_.bCur += (bT - lr_.bCur) * sm;
                step(lr_, true, lL, lR);
                const float g = std::min(1.0f, (float)std::fabs(lr_.bCur) * 8.0f);
                lL *= g; lR *= g;
            }
            // ---- LOOP reader -------------------------------------------------------------------------------------
            float pL = 0.0f, pR = 0.0f;
            if (playing_ && loopLen_ > 0)
            {
                const double aT = (double)(vT * dirS * c * r);
                const double bT = (double)(vT * dirS * r);
                pr_.aCur += (aT - pr_.aCur) * sm; pr_.bCur += (bT - pr_.bCur) * sm;
                step(pr_, false, pL, pR);
                const float g = std::min(1.0f, (float)std::fabs(pr_.bCur) * 8.0f);
                pL *= g; pR *= g;
                if (od_) overdub(xl, xr, decay);
            }
            wLoop_ = playing_ ? std::min(1.0f, wLoop_ + wLoopStep) : std::max(0.0f, wLoop_ - wLoopStep);

            // ---- recording into the loop ------------------------------------------------------------------------
            if (recording_)
            {
                loop_[0][(size_t)(recBase_ + recPos_)] = xl; loop_[1][(size_t)(recBase_ + recPos_)] = xr;
                if (++recPos_ >= recLimit_) { if (nxt_) swapNxt(recPos_); else finishRec(); }
            }

            // ---- wet -> bends -> mix -----------------------------------------------------------------------------
            float yl = lL * (1.0f - wLoop_) + pL * wLoop_;
            float yr = lR * (1.0f - wLoop_) + pR * wLoop_;
            if (s.bend && (s.bCapstan > 0.0f || s.bPinch > 0.0f || s.bAzimuth > 0.0f || s.bBias > 0.0f || s.bSand > 0.0f || s.bLeak > 0.0f || s.bRails > 0)) bendWet(yl, yr, s);
            prevWet_[0] = yl; prevWet_[1] = yr;
            yl *= lvl; yr *= lvl;
            const float gd = gd0 + gdStep * (float)i, gw = gw0 + gwStep * (float)i;
            outL[i] = xl * gd + yl * gw;
            outR[i] = xr * gd + yr * gw;
            ++wc_;
        }
    }

private:
    static constexpr int kGuard = 3;

    struct Reader
    {
        double S = 0.0, R[2] = { 0.0, 0.0 };
        float ph[2] = { 0.0f, 0.5f };
        double aCur = 1.0, bCur = 1.0;
        bool warm = false;
    };

    static float soft(float x) { return x / (1.0f + std::fabs(x)); }
    static float cubic(float ym1, float y0, float y1, float y2, float f)
    {
        const float c1 = 0.5f * (y1 - ym1), c2 = ym1 - 2.5f * y0 + 2.0f * y1 - 0.5f * y2, c3 = 0.5f * (y2 - ym1) + 1.5f * (y0 - y1);
        return ((c3 * f + c2) * f + c1) * f + y0;
    }
    float win(float ph) const { const float x = ph * 1024.0f; const int i = (int)x; const float f = x - (float)i; return win_[i] + (win_[i + 1] - win_[i]) * f; }
    uint32_t nextRand() { rng_ ^= rng_ << 13; rng_ ^= rng_ >> 17; rng_ ^= rng_ << 5; return rng_; }
    float rand01() { return (float)(nextRand() >> 8) * (1.0f / 16777216.0f); }
    uint32_t nextB() { brng_ ^= brng_ << 13; brng_ ^= brng_ >> 17; brng_ ^= brng_ << 5; return brng_; }
    float brand() { return (float)(nextB() >> 8) * (1.0f / 16777216.0f); }
    float bnoise() { return brand() * 2.0f - 1.0f; }

    void initReader(Reader& rd, bool live)
    {
        rd.aCur = rd.bCur = 1.0; rd.warm = false;
        rd.ph[0] = 0.0f; rd.ph[1] = 0.5f;
        if (live) { rd.S = (double)wc_ - kGuard - 1; rd.R[0] = rd.R[1] = rd.S; }
        else { rd.S = 0.0; rd.R[0] = rd.R[1] = 0.0; }
    }

    // loop position -> index in [0, loopLen) (forward wrap, or ping-pong for ALT)
    double fold(double u) const
    {
        const double L = (double)loopLen_;
        if (s_.dir == 1)
        {
            double m = std::fmod(u, 2.0 * L); if (m < 0) m += 2.0 * L;
            return m < L ? m : (2.0 * L - 1.0 - m);
        }
        double m = std::fmod(u, L); if (m < 0) m += L;
        return m;
    }

    void fetchLive(double R, float& oL, float& oR) const
    {
        const int64_t i0 = (int64_t)std::floor(R);
        const float f = (float)(R - (double)i0);
        const size_t a = (size_t)((i0 - 1) & mask_), b = (size_t)(i0 & mask_), c = (size_t)((i0 + 1) & mask_), d = (size_t)((i0 + 2) & mask_);
        oL = cubic(live_[0][a], live_[0][b], live_[0][c], live_[0][d], f);
        oR = cubic(live_[1][a], live_[1][b], live_[1][c], live_[1][d], f);
    }
    void fetchLoop(double R, float& oL, float& oR) const
    {
        const double u = fold(R);
        const int L = loopLen_;
        int i0 = (int)u; const float f = (float)(u - (double)i0);
        if (i0 >= L) i0 = L - 1;
        int a = i0 - 1, c = i0 + 1, d = i0 + 2;
        if (a < 0) a += L;
        if (c >= L) c -= L;
        if (d >= L) d -= L;
        const float* l0 = loop_[0].data() + playBase_; const float* l1 = loop_[1].data() + playBase_;
        oL = cubic(l0[a], l0[i0], l0[c], l0[d], f);
        oR = cubic(l1[a], l1[i0], l1[c], l1[d], f);
    }

    float monoAt(double R, bool live) const
    {
        if (live)
        {
            const int64_t i0 = (int64_t)std::floor(R);
            const float f = (float)(R - (double)i0);
            const size_t a = (size_t)(i0 & mask_), b = (size_t)((i0 + 1) & mask_);
            return 0.5f * ((live_[0][a] + live_[1][a]) * (1.0f - f) + (live_[0][b] + live_[1][b]) * f);
        }
        const double u = fold(R);
        const int L = loopLen_;
        int i0 = (int)u; const float f = (float)(u - (double)i0);
        if (i0 >= L) i0 = L - 1;
        const int i1 = i0 + 1 >= L ? 0 : i0 + 1;
        const float* l0 = loop_[0].data() + playBase_; const float* l1 = loop_[1].data() + playBase_;
        return 0.5f * ((l0[i0] + l1[i0]) * (1.0f - f) + (l0[i1] + l1[i1]) * f);
    }

    // Re-anchor tap k. When the time rate and the tape speed differ (stretch, pitch shift) the new grain is slid by up
    // to +-7.5 ms to the offset where it best continues the other, still sounding grain (a waveform-similarity search,
    // WSOLA / SOLA style). Without it a pure tone comes out up to ~8 Hz off pitch and the overlaps comb.
    void anchor(Reader& rd, int k, bool live)
    {
        const double a = rd.aCur, b = rd.bCur, W = (double)W_;
        double lo = -1e300, hi = 1e300;
        if (live)
        {
            const double now = (double)wc_;
            const double D = now - rd.S;
            if (D > liveLimit_ || D < (double)kGuard) rd.S = now - kGuard - 1;
            hi = now - kGuard - std::max(0.0, b - 1.0) * W;
            lo = now + W - (double)H_ + 64.0 + std::max(0.0, -b) * W;
        }
        double R0 = rd.S + (a - b) * 0.5 * W;
        if (live) { R0 = std::min(R0, hi); R0 = std::max(R0, lo); }
        if (rd.warm && std::fabs(a - b) > 1e-3 && std::fabs(b) > 0.02)
        {
            constexpr int kMaxLc = 160;
            const int Lc = std::min(kMaxLc, std::max(64, (int)(0.003f * fs_)));
            float ref[kMaxLc];
            const double Rj = rd.R[1 - k] + b;
            for (int i = 0; i < Lc; ++i) ref[i] = monoAt(Rj + b * (double)i, live);
            const int Dl = (int)(0.0075f * fs_);
            const int dmin = (int)std::max((double)-Dl, std::ceil(lo - R0)), dmax = (int)std::min((double)Dl, std::floor(hi - R0));
            auto score = [&](int d) {
                const double Rc = R0 + (double)d;
                float dot = 0.0f, en = 1e-9f;
                for (int i = 0; i < Lc; ++i) { const float q = monoAt(Rc + b * (double)i, live); dot += ref[i] * q; en += q * q; }
                return dot / std::sqrt(en);
            };
            if (dmax > dmin)
            {
                int bestD = 0; float bestS = -1e30f;
                for (int d = dmin; d <= dmax; d += 3) { const float sc = score(d); if (sc > bestS) { bestS = sc; bestD = d; } }
                for (int d = bestD - 2; d <= bestD + 2; ++d) if (d != bestD) if (d >= dmin && d <= dmax) { const float sc = score(d); if (sc > bestS) { bestS = sc; bestD = d; } }
                R0 += (double)bestD;
            }
        }
        rd.R[k] = R0;
        rd.warm = true;
    }

    void step(Reader& rd, bool live, float& oL, float& oR)
    {
        rd.S += rd.aCur;
        if (!live)
        {
            const double big = 8.0 * (double)std::max(1, loopLen_);
            if (rd.S > big || rd.S < -big)
            {
                const double sh = 2.0 * (double)loopLen_ * std::floor(rd.S / (2.0 * (double)loopLen_));
                rd.S -= sh; rd.R[0] -= sh; rd.R[1] -= sh;
            }
        }
        oL = oR = 0.0f;
        for (int k = 0; k < 2; ++k)
        {
            rd.ph[k] += invW_;
            if (rd.ph[k] >= 1.0f) { rd.ph[k] -= 1.0f; anchor(rd, k, live); }
            rd.R[k] += rd.bCur;
            const float w = win(rd.ph[k]);
            float a, b;
            if (live) fetchLive(rd.R[k], a, b); else fetchLoop(rd.R[k], a, b);
            oL += a * w; oR += b * w;
        }
    }

    void randEvent(float r, int sliceLen, bool loopMode)
    {
        const float p = 0.08f + 0.8f * r;
        if (rand01() >= p) { fSpeed_ = fSemi_ = 1.0f; return; }
        fSpeed_ = rand01();
        const float t = rand01();
        // random pitch: a step between unison and the knob's interval
        fSemi_ = t;
        if (rand01() < 1.0f - r * 0.85f)
        {
            if (loopMode) pr_.S -= (pr_.aCur >= 0 ? 1.0 : -1.0) * (double)sliceLen;
            else lr_.S -= (double)sliceLen;
        }
        else
        {
            if (loopMode && loopLen_ > 0) pr_.S = std::floor((double)rand01() * (double)loopLen_ / (double)sliceLen) * (double)sliceLen;
            else
            {
                const double span = std::min(2.2 * (double)fs_, std::max((double)sliceLen * 6.0, (double)s_.spliceSec * fs_ * 3.0));
                lr_.S = (double)wc_ - kGuard - 1 - std::floor((double)rand01() * span / (double)sliceLen) * (double)sliceLen;
            }
        }
    }

    // ---- hold / ON logic (block rate) -----------------------------------------------------------------------------
    void stopLoop() { recording_ = playing_ = od_ = nxt_ = false; }
    void startRec(int limit)
    {
        playing_ = false; od_ = false; nxt_ = false;
        recording_ = true; recPos_ = 0; recBase_ = 0; recLimit_ = std::clamp(limit, 1, loopMax_);
    }
    void finalize(int base, int len)
    {
        const int X = std::min(len / 4, (int)(0.02f * fs_));
        for (int ch = 0; ch < 2; ++ch)
        {
            float* b = loop_[ch].data() + base;
            for (int i = 0; i < X; ++i)
            {
                const float t = (float)i / (float)X;
                b[i] = t * b[i] + (1.0f - t) * b[len - X + i];
            }
        }
        loopLen_ = len - X;
        playBase_ = base;
    }
    void startPlay() { playing_ = true; initReader(pr_, false); pr_.aCur = pr_.bCur = 0.0; }
    void finishRec()
    {
        recording_ = false;
        if (recPos_ < (int)(0.03f * fs_)) return;
        finalize(0, recPos_);
        startPlay();
    }
    void swapNxt(int len)
    {
        if (len < (int)(0.03f * fs_)) return;
        finalize(recBase_, len);
        startPlay();
        recBase_ = recBase_ == 0 ? halfMax_ : 0;
        recPos_ = 0;
        recLimit_ = std::min(halfMax_, len);
    }
    void startNxt(int limit)
    {
        playing_ = false; od_ = false;
        nxt_ = true; recording_ = true; recPos_ = 0; recBase_ = 0; recLimit_ = std::clamp(limit, 1, halfMax_);
    }
    void leaveNxt()
    {
        recording_ = false; nxt_ = false;
        if (playing_ && playBase_ != 0)
        {
            for (int ch = 0; ch < 2; ++ch) std::memmove(loop_[ch].data(), loop_[ch].data() + playBase_, sizeof(float) * (size_t)loopLen_);
            playBase_ = 0;
        }
    }

    void edges()
    {
        if (first_) { first_ = false; prevHold_ = s_.hold; prevOn_ = s_.on; gEng_ = (s_.on) ? 1.0f : 0.0f; morph_ = 1.0f; return; }
        if (nxt_ && s_.holdMode != 0) leaveNxt();
        if (s_.on != prevOn_)
        {
            if (s_.on) morph_ = 0.0f;
            stopLoop();
        }
        if (s_.hold != prevHold_)
        {
            const bool rising = s_.hold;
            if (s_.gate)
            {
                if (rising)
                {
                    const int len = std::max((int)(0.03f * fs_), (int)(std::clamp(s_.spliceSec, 0.03f, 2.4f) * fs_));
                    if (s_.holdMode == 0) startNxt(len); else startRec(len);
                }
                else stopLoop();
            }
            else if (s_.holdMode == 0) { if (!nxt_) startNxt(halfMax_); else swapNxt(recPos_); }
            else if (rising) { if (s_.holdMode == 2 && playing_ && loopLen_ > 0 && !recording_) od_ = true; else startRec(loopMax_); }
            else { if (od_) od_ = false; else if (recording_) finishRec(); }
        }
        prevHold_ = s_.hold; prevOn_ = s_.on;
    }

    void overdub(float xl, float xr, float decay)
    {
        const int ix = (int)fold(pr_.S);
        float* l0 = loop_[0].data() + playBase_; float* l1 = loop_[1].data() + playBase_;
        auto wr = [&](int j) { l0[j] = l0[j] * decay + xl; l1[j] = l1[j] * decay + xr; };
        const int L = loopLen_;
        int d = ix - odPrev_;
        if (d > L / 2) d -= L; else if (d < -L / 2) d += L;
        if (std::abs(d) > 1 && std::abs(d) <= 6) { const int sg = d > 0 ? 1 : -1; for (int k = 1; k < std::abs(d); ++k) { int j = odPrev_ + sg * k; if (j < 0) j += L; if (j >= L) j -= L; wr(j); } }
        wr(ix);
        odPrev_ = ix;
    }

    void bendWet(float& yl, float& yr, const Settings& s)
    {
        if (s.bAzimuth > 0.0f)
        {
            const float amt = s.bAzimuth / 127.0f;
            const int dly = (int)(amt * 0.0008f * fs_);
            azR_[azW_ & 127] = yr;
            yr = azR_[(azW_ - dly) & 127];
            ++azW_;
            const float k = 1.0f - std::exp(-2.0f * kPi * (20000.0f - 17000.0f * amt) / fs_);
            lpL_ += (yl - lpL_) * k; lpR_ += (yr - lpR_) * k;
            yl = lpL_; yr = lpR_;
        }
        if (s.bBias > 0.0f)
        {
            const float d = s.bBias / 127.0f, g = 1.0f + 5.0f * d;
            yl = yl * g / (1.0f + g * std::fabs(yl) * 0.8f) + 0.01f * d * bnoise();
            yr = yr * g / (1.0f + g * std::fabs(yr) * 0.8f) + 0.01f * d * bnoise();
        }
        if (s.bSand > 0.0f)
        {
            sandG_ += (sandT_ - sandG_) * 0.01f;
            yl *= sandG_; yr *= sandG_;
        }
        yl = soft(yl * 0.5f) * 2.0f * 0.98f; yr = soft(yr * 0.5f) * 2.0f * 0.98f;   // keeps every bend bounded
    }

    float fs_ = 48000.0f;
    int W_ = 2880, H_ = 131072, mask_ = 131071, hCap_ = 262144, loopCap_ = 0, loopMax_ = 0, halfMax_ = 0;
    float invW_ = 0.0f;
    std::vector<float> live_[2], loop_[2];
    float win_[1026] = {};
    int64_t wc_ = 4096;
    Settings s_;
    bool first_ = true, prevHold_ = false, prevOn_ = true;
    bool recording_ = false, playing_ = false, od_ = false, nxt_ = false;
    int recPos_ = 0, recLimit_ = 0, loopLen_ = 0, playBase_ = 0, recBase_ = 0, odPrev_ = 0;
    float gdCur_ = 1.0f, gwCur_ = 0.0f;
    float wLoop_ = 0.0f, gEng_ = 1.0f, morph_ = 1.0f, stopMul_ = 1.0f, semiCur_ = 0.0f;
    float fSpeed_ = 1.0f, fSemi_ = 1.0f;
    int sliceCnt_ = 1;
    double liveLimit_ = 12000.0;
    Reader lr_, pr_;
    uint32_t rng_ = 0x9E3779B9u, brng_ = 0x1234567u;
    float wow_ = 0.0f, env_ = 0.0f, bendMul_ = 1.0f, sandG_ = 1.0f, sandT_ = 1.0f, lpL_ = 0.0f, lpR_ = 0.0f;
    int sandCnt_ = 0;
    float azR_[128] = {};
    int azW_ = 0;
    float prevWet_[2] = { 0.0f, 0.0f };
};

}  // namespace wrp
