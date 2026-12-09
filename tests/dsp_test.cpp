// DSP tests for src/warp_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
//
// Measures the core effect (pitch at every PITCH step and SPEED value, reverse is a true reverse, loop stretch ratio,
// hold level over 10 s, click-free sweep through zero, tape-stop ramp, CPU), checks bypass and Bend Off, renders every
// factory program and stresses every mode with random parameters.
#include "warp_map.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <algorithm>
#include <functional>
#include <vector>

using namespace wrp;
using wp::kDef;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 48000.0f;
static const int B = 128;

struct Run
{
    Engine e;
    std::vector<float> L, R;
    Run() { e.prepare(FS); }
    void feed(int n, const std::function<float(int)>& f, const std::function<Settings(int)>& g)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a(B), oa(B), ob(B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) a[k] = f(i + k);
            e.set(g(i));
            e.process(a.data(), a.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[i + k] = oa[k]; R[i + k] = ob[k]; }
        }
    }
    void feed(int n, const std::function<float(int)>& f, const Settings& s) { feed(n, f, [&](int) { return s; }); }
    float rms(int from, int to) const
    {
        double s = 0; int c = 0;
        for (int i = from; i < to && i < (int)L.size(); ++i) { s += (double)L[i] * L[i]; ++c; }
        return (float)std::sqrt(s / std::max(1, c));
    }
    bool finite(float lim = 1.0001f) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static Settings base()
{
    Settings s = wp::toSettings(kDef);
    s.blend = 127;           // wet only, so the measurement sees the warp alone
    s.level = 64;
    return s;
}

static std::function<float(int)> sine(float hz, float amp) { return [=](int i) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }; }
static float noise(int i) { uint32_t x = (uint32_t)i * 2654435761u; x ^= x >> 15; x *= 2246822519u; x ^= x >> 13; x *= 3266489917u; x ^= x >> 16; return ((float)(x & 0xFFFF) / 32768.0f - 1.0f); }
// a plucked saw, decaying (the level-match signal)
static std::function<float(int)> pluckSaw(float hz)
{
    return [=](int i) {
        const int period = (int)(FS / 8.0f);       // a note every 0.125 s... slow enough to decay
        const int t = i % (period * 4);
        const float ph = std::fmod(hz * (float)t / FS, 1.0f);
        return 0.4f * (2.0f * ph - 1.0f) * std::exp(-(float)t / (0.25f * FS));
    };
}

// frequency of the strongest spectral line within +-1 octave-fraction of the guess (Hann-windowed DFT, 0.5 cent steps)
static float peakHz(const std::vector<float>& y, int from, int to, float guess)
{
    const int n = to - from;
    std::vector<float> w((size_t)n);
    for (int i = 0; i < n; ++i) w[i] = y[from + i] * (0.5f - 0.5f * std::cos(2.0f * kPi * (float)i / (float)n));
    auto mag = [&](double f) {
        double re = 0, im = 0; const double d = 2.0 * 3.14159265358979 * f / FS;
        double c = 1, s = 0; const double cd = std::cos(d), sd = std::sin(d);
        for (int i = 0; i < n; ++i) { re += w[i] * c; im += w[i] * s; const double c2 = c * cd - s * sd; s = c * sd + s * cd; c = c2; }
        return std::sqrt(re * re + im * im);
    };
    double best = 0, bf = 0;
    for (int k = -100; k <= 100; ++k)
    {
        const double f = guess * std::pow(2.0, (double)k * 0.5 / 1200.0 * 2.0);
        const double m = mag(f);
        if (m > best) { best = m; bf = f; }
    }
    return (float)bf;
}
static float cents(float a, float b) { return 1200.0f * std::log2(a / b); }

static void testBypass()
{
    std::printf("-- bypass / blend 0\n");
    Run r;
    Settings s = base(); s.on = false;
    r.feed(20000, [](int i) { return 0.5f * noise(i); }, s);
    bool same = true;
    for (int i = 5000; i < 20000; ++i) if (r.L[i] != 0.5f * noise(i) || r.R[i] != r.L[i]) same = false;
    CHECK(same, "bypass is not bit-exact");
    Run r2;
    Settings t = base(); t.blend = 0;
    r2.feed(20000, [](int i) { return 0.5f * noise(i); }, t);
    same = true;
    for (int i = 0; i < 20000; ++i) if (r2.L[i] != 0.5f * noise(i)) same = false;
    CHECK(same, "blend 0 is not bit-exact dry");
}

static void testPitch()
{
    std::printf("-- pitch (cents) at every PITCH step, live, speed +100 %%\n");
    double worst = 0;
    for (int k = 0; k < kPitchN; ++k)
    {
        Run r;
        Settings s = base(); s.speed = 127; s.pitch = std::round((float)k * 127.0f / 14.0f);
        CHECK(pitchIndex(s.pitch) == k, "pitch index map %d", k);
        const float f0 = 330.0f;
        r.feed((int)(2.5f * FS), sine(f0, 0.5f), s);
        const float want = f0 * std::pow(2.0f, (float)kPitchSemis[k] / 12.0f);
        const float got = peakHz(r.L, (int)(1.2f * FS), (int)(2.4f * FS), want);
        const float c = got > 0 ? cents(got, want) : 9999.0f;
        if (std::fabs(c) > worst) worst = std::fabs(c);
        std::printf("   %+3d st: want %.1f Hz got %.1f Hz (%+.1f cents)\n", kPitchSemis[k], want, got, c);
        CHECK(std::fabs(c) < 12.0f, "pitch step %d off by %.1f cents", kPitchSemis[k], c);
    }
    std::printf("   worst %.1f cents\n", worst);
    std::printf("-- tape speed: pitch follows SPEED\n");
    for (float knob : { 96.0f, 80.0f, 112.0f })
    {
        Run r;
        Settings s = base(); s.speed = knob;
        r.feed((int)(2.5f * FS), sine(440.0f, 0.5f), s);
        const float want = 440.0f * speedOf(knob);
        const float got = peakHz(r.L, (int)(1.2f * FS), (int)(2.4f * FS), want);
        std::printf("   speed %.0f: want %.1f Hz got %.1f Hz (%+.1f cents)\n", knob, want, got, cents(got, want));
        CHECK(std::fabs(cents(got, want)) < (knob < 90.0f ? 30.0f : 12.0f), "speed pitch off");
    }
}

static void testReverse()
{
    std::printf("-- reverse is a true reverse\n");
    Run r;
    Settings s = base(); s.speed = 0; s.spliceSec = 0.25f;
    const int N = (int)(3.0f * FS);
    r.feed(N, [](int i) { return 0.5f * noise(i); }, s);
    // take a window of output from the middle of a reversed segment and find it, reversed, in the input
    double best = 0; int bestStart = -1;
    const int segLen = 3000;
    for (int w0 : { (int)(1.6f * FS), (int)(2.0f * FS) })
    {
        double e = 0; for (int j = 0; j < segLen; ++j) e += (double)r.L[w0 + j] * r.L[w0 + j];
        for (int c = w0 - (int)(1.2f * FS); c < w0 + 2000; ++c)
        {
            if (c - segLen < 0) continue;
            double dot = 0, ex = 0;
            for (int j = 0; j < segLen; ++j) { const float x = 0.5f * noise(c - j); dot += (double)r.L[w0 + j] * x; ex += (double)x * x; }
            const double cc = dot / std::sqrt(e * ex + 1e-12);
            if (cc > best) { best = cc; bestStart = c; }
        }
    }
    std::printf("   best correlation with the reversed input: %.4f (at %d)\n", best, bestStart);
    CHECK(best > 0.97, "reverse playback is not a true reverse (%.3f)", best);
}

// record a loop with the HOLD key (pedal style), then play it with s
static void recordLoop(Run& r, const std::function<float(int)>& f, float recSec, int& pos, Settings& s)
{
    const int n = (int)(recSec * FS);
    { Settings z = s; z.gate = false; z.hold = false; r.feed(2 * B, [](int) { return 0.0f; }, z); }
    Settings a = s; a.gate = false; a.holdMode = 1; a.hold = true;
    r.feed(n, [&](int i) { return f(pos + i); }, a);
    pos += n;
    Settings b = a; b.hold = false;
    r.feed(2 * B, [&](int i) { return f(pos + i); }, b);
    pos += 2 * B;
    s.gate = false;
}

static void testStretch()
{
    std::printf("-- loop: stretch ratio, pitch kept\n");
    // a loop of 0.5 s of 440 Hz then 0.5 s of silence
    auto burst = [](int i) { return (i % (int)FS) < (int)(0.5f * FS) ? 0.5f * std::sin(2.0f * kPi * 440.0f * (float)i / FS) : 0.0f; };
    for (float timeKnob : { 32.0f, 0.0f })
    {
        Run r;
        Settings s = base(); s.speed = 127; s.time = timeKnob; s.holdMode = 1;
        int pos = 0;
        recordLoop(r, burst, 1.0f, pos, s);
        const double want = 1.0 / std::pow(4.0, -(double)timeExp(timeKnob) * -1.0);   // unused
        (void)want;
        const double c = std::pow(4.0, (double)timeExp(timeKnob));   // time rate (0.5 or 0.25)
        Settings p = s; p.hold = false;
        const int n = (int)(24.0f * FS);
        r.feed(n, [](int) { return 0.0f; }, p);
        // envelope on-time: windows of 20 ms
        const int hop = (int)(0.02f * FS);
        std::vector<int> on;
        const int from = (int)(6.0f * FS), to = n;
        double sumOn = 0; int cnt = 0; bool prev = false; int runStart = 0;
        std::vector<double> runs;
        for (int i = from; i + hop < to; i += hop)
        {
            const bool o = r.rms(i, i + hop) > 0.05f;
            if (o && !prev) runStart = i;
            if (!o && prev) runs.push_back((double)(i - runStart) / FS);
            prev = o;
        }
        for (double q : runs) std::printf("      run %.3f\n", q);
        std::vector<double> full;
        for (size_t k = 1; k + 1 < runs.size(); ++k) if (runs[k] > 0.3) full.push_back(runs[k]);
        std::sort(full.begin(), full.end());
        if (!full.empty()) { sumOn = full[full.size() / 2]; cnt = 1; }
        const double meas = cnt ? sumOn : 0.0;
        const double wantOn = 0.5 / c;
        int pw = from; while (pw + (int)(0.3f * FS) < n && r.rms(pw, pw + (int)(0.3f * FS)) < 0.3f) pw += hop;
        pw += (int)(0.2f * FS);
        const float hz = peakHz(r.L, pw, pw + (int)(0.3f * FS), 440.0f);
        std::printf("   time knob %.0f (x%.2f): burst %.3f s, expected %.3f s, tone %.1f Hz\n", timeKnob, c, meas, wantOn, hz);
        CHECK(cnt > 0 && std::fabs(meas - wantOn) < 0.08 * wantOn + 0.06, "stretch ratio off");
        CHECK(std::fabs(cents(hz > 0 ? hz : 1.0f, 440.0f)) < 40.0f, "stretch changed the pitch (%.1f Hz)", hz);
    }
}

static void testHold()
{
    std::printf("-- hold: level over 10 s, loop is windowed (no clicks), tape stop\n");
    Run r;
    Settings s = base(); s.speed = 127;
    int pos = 0;
    auto tone = sine(220.0f, 0.4f);
    recordLoop(r, tone, 1.3f, pos, s);
    Settings p = s; p.hold = false;
    r.feed((int)(10.5f * FS), [](int) { return 0.0f; }, p);
    float lo = 9, hi = 0;
    for (int sec = 1; sec < 10; ++sec) { const float v = r.rms(sec * (int)FS, (sec + 1) * (int)FS); lo = std::min(lo, v); hi = std::max(hi, v); }
    const double dB = 20.0 * std::log10(hi / lo);
    std::printf("   hold RMS %.4f .. %.4f over 9 s: %.2f dB spread\n", lo, hi, dB);
    CHECK(dB < 0.5, "hold level drifts by %.2f dB", dB);
    // click check on the loop seam: second difference of a 220 Hz tone
    float mx = 0;
    for (int i = (int)FS + 2; i < (int)(10.0f * FS); ++i) mx = std::max(mx, std::fabs(r.L[i] - 2.0f * r.L[i - 1] + r.L[i - 2]));
    const float ideal = 0.4f * std::pow(2.0f * kPi * 220.0f / FS, 2.0f);
    std::printf("   loop 2nd difference peak %.5f (a clean 220 Hz tone: %.5f)\n", mx, ideal);
    CHECK(mx < ideal * 3.0f + 0.002f, "click in the loop (%.5f)", mx);

    std::printf("-- hold in every mode / direction stays finite\n");
    for (int mode = 0; mode < 3; ++mode)
        for (int dir = 0; dir < 3; ++dir)
        {
            Run q;
            Settings t = base(); t.speed = 127; t.holdMode = mode; t.dir = dir; t.gate = false;
            int ps = 0;
            q.feed(2000, [](int) { return 0.0f; }, t);
            // tap pattern: hold edges every 0.4 s
            q.feed((int)(6.0f * FS), [&](int i) { return 0.4f * noise(i); },
                   [&](int i) { Settings u = t; u.hold = ((i / (int)(0.4f * FS)) % 2) == 0; return u; });
            (void)ps;
            CHECK(q.finite(8.0f), "hold mode %d dir %d not finite", mode, dir);
        }
}

static void testSweep()
{
    std::printf("-- click-free speed sweep through zero (reverse <-> forward)\n");
    Run r;
    Settings s = base();
    const int N = (int)(4.0f * FS);
    r.feed(N, sine(440.0f, 0.5f), [&](int i) {
        Settings u = s;
        const float t = (float)i / (float)N;              // 0..1: speed knob 127 -> 0 -> 127
        u.speed = 127.0f * std::fabs(1.0f - 2.0f * t);
        return u;
    });
    float mx = 0;
    for (int i = (int)(0.3f * FS); i < N; ++i) mx = std::max(mx, std::fabs(r.L[i] - 2.0f * r.L[i - 1] + r.L[i - 2]));
    const float ideal = 0.5f * std::pow(2.0f * kPi * 440.0f / FS, 2.0f);
    std::printf("   peak 2nd difference %.5f (a clean 440 Hz tone of the same level: %.5f)\n", mx, ideal);
    CHECK(mx < 0.012f, "click in the sweep: %.5f", mx);
    CHECK(r.finite(), "sweep not finite");
}

static void testTapeStop()
{
    std::printf("-- tape stop: ON engages with SPEED stopped\n");
    for (float rampKnob : { 40.0f, 90.0f })
    {
        Run r;
        Settings s = base(); s.speed = 64; s.rampSec = rampSecOf(rampKnob);
        s.on = false; s.blend = 127;
        const int n = (int)(5.0f * FS);
        r.feed(n, sine(300.0f, 0.5f), [&](int i) { Settings u = s; u.on = i >= (int)(1.0f * FS); return u; });
        // time from the engage until the level falls under -20 dB of the dry level
        const int hop = (int)(0.01f * FS);
        double t20 = -1;
        for (int i = (int)(1.0f * FS); i + hop < n; i += hop)
            if (r.rms(i, i + hop) < 0.35f * 0.1f) { t20 = (double)(i - (int)(1.0f * FS)) / FS; break; }
        std::printf("   ramp %.2f s: level -20 dB after %.2f s\n", s.rampSec, t20);
        CHECK(t20 > 0.15 * s.rampSec && t20 <= s.rampSec * 1.2 + 0.05, "tape-stop timing off (%.2f s for %.2f s)", t20, s.rampSec);
    }
}

static float levelDb(const std::vector<float>& a, const std::vector<float>& b, int from, int to)
{
    double sa = 0, sb = 0;
    for (int i = from; i < to; ++i) { sa += (double)a[i] * a[i]; sb += (double)b[i] * b[i]; }
    return (float)(10.0 * std::log10((sb + 1e-12) / (sa + 1e-12)));
}

static void testPrograms()
{
    std::printf("-- every factory program: finite, under full scale, not silent; Init level\n");
    int idx = 0;
    for (const wp::ProgDef& pd : wp::programs())
    {
        float v[wp::kNumParams];
        for (int i = 0; i < wp::kNumParams; ++i) v[i] = kDef[i];
        for (const wp::KV& x : pd.kv) v[x.p] = x.v;
        Run r;
        Settings s = wp::toSettings(v, 120.0);
        const int N = (int)(8.0f * FS);
        auto sig = pluckSaw(196.0f);
        r.feed(N, sig, s);
        const float rm = r.rms((int)(2.0f * FS), N);
        const bool silentOk = false;
        std::printf("   %2d %-24s rms %.4f%s\n", idx, pd.name, rm, r.finite() ? "" : "  NOT FINITE");
        CHECK(r.finite(), "program %s not finite / over full scale", pd.name);
        CHECK(rm > 0.002f || silentOk, "program %s is silent", pd.name);
        if (idx == 0)
        {
            std::vector<float> dry((size_t)N);
            for (int i = 0; i < N; ++i) dry[i] = sig(i);
            const float d = levelDb(dry, r.L, (int)(2.0f * FS), N);
            std::printf("      Init vs bypass: %+.2f dB (plucked saw)\n", d);
            CHECK(std::fabs(d) <= 1.0f, "Init is not level matched: %+.2f dB", d);
        }
        ++idx;
    }
}

static void testBend()
{
    std::printf("-- Bend Off bit-identical, Bend On at rest == stock, each bend changes the sound, all bounded\n");
    for (int mode = 0; mode < 3; ++mode)
    {
        Settings s = base(); s.speed = mode == 0 ? 0 : 127; s.pitch = mode == 2 ? 118 : 64; s.blend = 100;
        Settings off = s; off.bend = false; off.bCapstan = off.bPinch = off.bAzimuth = off.bBias = off.bSand = off.bLeak = 127; off.bRails = 2;
        Settings rest = s; rest.bend = true;
        Run a, b, c;
        auto sig = [](int i) { return 0.5f * noise(i); };
        a.feed((int)(2.0f * FS), sig, s); b.feed((int)(2.0f * FS), sig, off); c.feed((int)(2.0f * FS), sig, rest);
        bool sameOff = true, sameRest = true;
        for (size_t i = 0; i < a.L.size(); ++i) { if (a.L[i] != b.L[i] || a.R[i] != b.R[i]) sameOff = false; if (a.L[i] != c.L[i]) sameRest = false; }
        CHECK(sameOff, "Bend Off is not bit-identical (mode %d)", mode);
        CHECK(sameRest, "Bend On with the bends at rest is not stock (mode %d)", mode);
    }
    const char* names[7] = { "capstan", "pinch", "azimuth", "bias", "sand", "leak", "rails" };
    for (int k = 0; k < 7; ++k)
    {
        Settings s = base(); s.speed = 127; s.blend = 120; s.bend = false;
        Settings t = s; t.bend = true;
        float* f[6] = { &t.bCapstan, &t.bPinch, &t.bAzimuth, &t.bBias, &t.bSand, &t.bLeak };
        if (k < 6) *f[k] = 127.0f; else t.bRails = 2;
        Run a, b;
        auto sig = [](int i) { return 0.5f * noise(i); };
        a.feed((int)(3.0f * FS), sig, s); b.feed((int)(3.0f * FS), sig, t);
        double diff = 0; for (size_t i = 0; i < a.L.size(); ++i) diff += std::fabs(a.L[i] - b.L[i]);
        std::printf("   bend %-8s change %.1f\n", names[k], diff);
        CHECK(diff > 1.0, "bend %s changes nothing", names[k]);
        CHECK(b.finite(), "bend %s unbounded", names[k]);
    }
    Settings all = base(); all.bend = true; all.bCapstan = all.bPinch = all.bAzimuth = all.bBias = all.bSand = all.bLeak = 127; all.bRails = 2; all.speed = 0;
    Run r; r.feed((int)(20.0f * FS), [](int i) { return 0.9f * noise(i); }, all);
    CHECK(r.finite(), "all bends together are unbounded");
    // leak decays: input stops, tail dies
    Settings lk = base(); lk.bend = true; lk.bLeak = 127; lk.speed = 0;
    Run q; q.feed((int)(10.0f * FS), [](int i) { return i < (int)FS ? 0.9f * noise(i) : 0.0f; }, lk);
    CHECK(q.rms((int)(9.0f * FS), (int)(10.0f * FS)) < 0.01f, "leak tail does not die (%.4f)", q.rms((int)(9.0f * FS), (int)(10.0f * FS)));
}

static void testStress()
{
    std::printf("-- stress: 25 s of random parameters per mode\n");
    for (int mode = 0; mode < 6; ++mode)
    {
        Run r;
        uint32_t x = 0xC0FFEEu + (uint32_t)mode;
        auto rnd = [&]() { x ^= x << 13; x ^= x >> 17; x ^= x << 5; return (float)(x >> 8) / 16777216.0f; };
        const int N = (int)(25.0f * FS);
        r.feed(N, [](int i) { return 0.5f * noise(i) * std::sin(0.0003f * (float)i); }, [&](int i) {
            Settings s = base();
            if ((i / B) % 7 == 0 || i == 0) {}
            s.speed = rnd() * 127; s.time = rnd() * 127; s.pitch = rnd() * 127; s.rand = rnd() * 127; s.blend = 40 + rnd() * 87;
            s.spliceSec = 0.03f + rnd() * 1.5f; s.drift = rnd() < 0.3f; s.on = rnd() < 0.9f; s.expr = rnd() * 127; s.decay = rnd() * 127;
            s.useSemi = rnd() < 0.3f; s.semi = 40 + rnd() * 48; s.glide = rnd() * 127; s.dir = (int)(rnd() * 2.99f);
            s.holdMode = mode < 3 ? mode : (int)(rnd() * 2.99f);
            s.gate = mode >= 3 && rnd() < 0.5f;
            s.hold = rnd() < 0.35f; s.onMomentary = rnd() < 0.3f; s.level = 30 + rnd() * 97;
            s.bend = mode == 5;
            if (s.bend) { s.bCapstan = rnd() * 127; s.bPinch = rnd() * 127; s.bAzimuth = rnd() * 127; s.bBias = rnd() * 127; s.bSand = rnd() * 127; s.bLeak = rnd() * 127; s.bRails = (int)(rnd() * 2.99f); }
            return s;
        });
        bool ok = true; float peak = 0;
        for (size_t i = 0; i < r.L.size(); ++i) { if (!std::isfinite(r.L[i]) || !std::isfinite(r.R[i])) ok = false; peak = std::max(peak, std::max(std::fabs(r.L[i]), std::fabs(r.R[i]))); }
        std::printf("   mode %d: finite=%d peak %.2f\n", mode, ok, peak);
        CHECK(ok && peak < 8.0f, "stress mode %d broke (peak %.2f)", mode, peak);
    }
}

static void testCpu()
{
    std::printf("-- CPU (this PC)\n");
    Run r;
    Settings s = base(); s.speed = 0; s.pitch = 100; s.time = 40; s.rand = 60; s.blend = 100;
    const int N = (int)(30.0f * FS);
    const auto t0 = std::chrono::steady_clock::now();
    r.feed(N, [](int i) { return 0.5f * noise(i); }, s);
    const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("   worst case (pitch + stretch + random): 30 s in %.3f s: %.2f %% of one core (PC), %.0fx real time\n", sec, sec / 30.0 * 100.0, 30.0 / sec);
    Run q;
    const Settings init = wp::toSettings(kDef);
    const auto u0 = std::chrono::steady_clock::now();
    q.feed(N, [](int i) { return 0.5f * noise(i); }, init);
    const double s2 = std::chrono::duration<double>(std::chrono::steady_clock::now() - u0).count();
    std::printf("   Init (reverse): %.2f %% of one core (PC), %.0fx real time\n", s2 / 30.0 * 100.0, 30.0 / s2);
}

int main()
{
    testBypass();
    testPitch();
    testReverse();
    testStretch();
    testHold();
    testSweep();
    testTapeStop();
    testPrograms();
    testBend();
    testStress();
    testCpu();
    if (fails) { std::printf("\n%d FAILURES\n", fails); return 1; }
    std::printf("\nall DSP tests passed\n");
    return 0;
}
