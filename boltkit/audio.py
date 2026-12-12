"""Sound for Bolt Universe videos: synthesized sound effects, generated music beds, mixing and loudness.

Everything is mono float32 at SR until the final mix. No sample files are needed.
"""
import math

import numpy as np
from scipy import signal

SR = 48000
TARGET_LUFS = -14.0
PEAK_DB = -2.0          # true-peak ceiling before encoding; AAC adds up to ~1 dB, the build checks the final file


def _t(dur):
    return np.arange(int(SR * dur)) / SR


def _norm(x, peak=.9):
    m = np.max(np.abs(x)) if len(x) else 0
    return (x / m * peak).astype(np.float32) if m > 0 else x.astype(np.float32)


def _noise(n, seed=0):
    return np.random.default_rng(seed).standard_normal(n).astype(np.float32)


def _band(x, lo, hi, order=2):
    sos = signal.butter(order, [lo, hi], btype="band", fs=SR, output="sos")
    return signal.sosfilt(sos, x).astype(np.float32)


def _hp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, btype="high", fs=SR, output="sos"), x).astype(np.float32)


def _lp(x, f, order=2):
    return signal.sosfilt(signal.butter(order, f, btype="low", fs=SR, output="sos"), x).astype(np.float32)


def _fade(x, fi=.003, fo=.01):
    x = x.copy()
    a, b = int(SR * fi), int(SR * fo)
    if a:
        x[:a] *= np.linspace(0, 1, a)
    if b:
        x[-b:] *= np.linspace(1, 0, b)
    return x


def _sweep(f0, f1, dur, curve=3.0):
    t = _t(dur)
    f = f1 + (f0 - f1) * np.exp(-t * curve)
    return np.sin(2 * np.pi * np.cumsum(f) / SR), t


# ---------------------------------------------------------------- sound effects
def boom():
    tone, t = _sweep(70, 30, 1.6, 2.5)
    body = tone * np.exp(-t * 2.4)
    hit = _lp(_noise(len(t), 1), 400) * np.exp(-t * 9) * .6
    return _fade(_norm(np.tanh((body + hit) * 1.8)), fo=.2)


def whoosh(dur=.75):
    t = _t(dur)
    n = _noise(len(t), 2)
    half = len(t) // 2
    lo = _band(n, 300, 1400)
    hi = _band(n, 900, 4200)
    mix = np.concatenate([np.linspace(0, 1, half), np.linspace(1, .2, len(t) - half)])
    x = lo * (1 - mix) + hi * mix
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 2.2
    return _fade(_norm(x * env))


def swell(dur=1.4):
    t = _t(dur)
    n = _hp(_noise(len(t), 3), 2500) * (np.exp(t * 3.2) - 1) / (math.exp(dur * 3.2) - 1)
    tone = np.sin(2 * np.pi * np.cumsum(60 + 40 * t / dur) / SR) * (t / dur) ** 2 * .6
    return _fade(_norm(n + tone), fi=.05, fo=.03)


def pop():
    tone, t = _sweep(1500, 520, .12, 28)
    return _fade(_norm(tone * np.exp(-t * 38)), fi=.001, fo=.02)


def tick():
    t = _t(.05)
    x = _hp(_noise(len(t), 4), 2000) * np.exp(-t * 140) + np.sin(2 * np.pi * 3200 * t) * np.exp(-t * 90) * .5
    return _fade(_norm(x, .8), fi=.0005)


def chime(f=1046.5):
    t = _t(1.8)
    x = sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * d)
            for r, a, d in ((1, 1, 2.6), (2.0, .45, 4), (3.01, .25, 6), (4.2, .12, 8)))
    return _fade(_norm(x, .7), fi=.002, fo=.1)


def rimshot():
    """Ba-dum-tss."""
    out = np.zeros(int(SR * 1.4), np.float32)
    for at, f0, f1 in ((0.0, 190, 120), (.17, 150, 92)):
        tone, t = _sweep(f0, f1, .35, 9)
        hit = tone * np.exp(-t * 11) + _band(_noise(len(t), 5), 1500, 5000) * np.exp(-t * 60) * .4
        i = int(at * SR)
        out[i:i + len(hit)] += hit
    t = _t(1.05)
    cym = _hp(_noise(len(t), 6), 5000) * np.exp(-t * 3.6)
    cym += sum(np.sin(2 * np.pi * f * t) for f in (5400, 7130, 8870)) * np.exp(-t * 4) * .05
    i = int(.34 * SR)
    out[i:i + len(cym)] += cym * .9
    return _fade(_norm(out), fo=.1)


def zap():
    t = _t(.32)
    f = 1900 * np.exp(-t * 9) + 140
    ph = 2 * np.pi * np.cumsum(f) / SR
    x = np.sign(np.sin(ph)) * .5 + np.sin(ph * 2) * .3
    return _fade(_norm(_lp(x, 5000) * np.exp(-t * 7)))


def thud():
    tone, t = _sweep(85, 40, .4, 9)
    x = tone * np.exp(-t * 9) + _lp(_noise(len(t), 7), 300) * np.exp(-t * 25) * .5
    return _fade(_norm(x))


def splash():
    t = _t(.9)
    x = _band(_noise(len(t), 8), 400, 6000) * np.exp(-t * 5) * (1 - np.exp(-t * 60))
    return _fade(_norm(x))


SFX = dict(boom=boom, whoosh=whoosh, swell=swell, pop=pop, tick=tick, chime=chime, rimshot=rimshot,
           zap=zap, thud=thud, splash=splash)
_cache = {}


def sfx(name):
    if name not in _cache:
        _cache[name] = SFX[name]()
    return _cache[name]


# ---------------------------------------------------------------- music
NOTE = {n: i for i, n in enumerate(["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"])}


def _hz(name, octave):
    return 440.0 * 2 ** ((NOTE[name] + 12 * (octave + 1) - 69) / 12)


MOODS = {
    #        bpm  chords (root, quality)                                      pad oct, pluck, kick
    "dark": (84, [("A", "m"), ("F", ""), ("C", ""), ("G", "")], 3, .45, False),
    "fun": (104, [("C", ""), ("G", ""), ("A", "m"), ("F", "")], 3, .7, True),
    "wonder": (92, [("D", ""), ("A", ""), ("B", "m"), ("G", "")], 3, .6, False),
    "tense": (96, [("E", "m"), ("C", ""), ("E", "m"), ("B", "")], 3, .55, True),
}


def _chord(root, q, octave):
    third = 3 if q == "m" else 4
    base = NOTE[root] + 12 * (octave + 1)
    return [440.0 * 2 ** ((base + k - 69) / 12) for k in (0, third, 7, 12)]


def _pad(freqs, dur, seed):
    t = _t(dur)
    rng = np.random.default_rng(seed)
    x = np.zeros(len(t), np.float32)
    for f in freqs:
        for det in (-.12, .12):
            ff = f * 2 ** (det / 12)
            ph = rng.uniform(0, 2 * np.pi)
            for h in range(1, 7):
                x += np.sin(2 * np.pi * ff * h * t + ph * h) / h ** 1.6 * .25
    env = np.minimum(1, t / .6) * np.minimum(1, (dur - t) / .6)
    return x * env * (1 + .08 * np.sin(2 * np.pi * .25 * t))


def _pluck(f, dur=.6):
    t = _t(dur)
    return (np.sin(2 * np.pi * f * t) + .3 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 6) * np.minimum(1, t / .004)


def _add(out, i, x):
    """out[i:] += x, clipped to out's length."""
    if i >= len(out) or len(x) == 0:
        return
    if i < 0:
        x, i = x[-i:], 0
    m = min(len(x), len(out) - i)
    out[i:i + m] += x[:m]


def _kick():
    tone, t = _sweep(120, 45, .3, 25)
    return tone * np.exp(-t * 14)


def music(dur, mood="fun", seed=1, level=.25):
    """A music bed `dur` seconds long. Moods: dark, fun, wonder, tense ("" means fun)."""
    bpm, chords, pad_oct, pluck_gain, kick = MOODS.get(mood or "fun", MOODS["fun"])
    beat = 60.0 / bpm
    bar = beat * 4
    n = int(SR * (dur + 2))
    out = np.zeros(n, np.float32)
    rng = np.random.default_rng(seed)
    k, start = 0, 0.0
    kick_s = _kick() * .5
    while start < dur + 1:
        root, q = chords[k % len(chords)]
        freqs = _chord(root, q, pad_oct)
        p = _pad(freqs[:3], bar + .6, seed + k) * .5
        i = int(start * SR)
        _add(out, i, p)
        bass = _hz(root, 2)
        b = _pluck(bass, bar) * .5
        _add(out, i, b)
        arp = [freqs[j] * 2 for j in (0, 1, 2, 3, 2, 1, 0, 2)]
        for s in range(8):
            if mood == "dark" and rng.random() < .35:
                continue
            pl = _pluck(arp[s], .5) * pluck_gain * .35
            j = int((start + s * beat / 2) * SR)
            _add(out, j, pl)
        if kick:
            for s in range(4):
                j = int((start + s * beat) * SR)
                _add(out, j, kick_s)
        start += bar
        k += 1
    out = out[:int(SR * dur)]
    t = _t(dur)
    out *= np.minimum(1, t / 1.0) * np.minimum(1, (dur - t) / 1.5).clip(0, 1)
    rms = np.sqrt(np.mean(out ** 2)) or 1
    return (out / rms * level * .3).astype(np.float32)


# ---------------------------------------------------------------- mixing and loudness
def envelope(x, fps, smooth=.08):
    """Per-frame level 0..1 of a voice track (drives Bolt's mouth light)."""
    hop = SR / fps
    n = int(len(x) / hop) + 1
    out = np.zeros(n, np.float32)
    for k in range(n):
        a, b = int(k * hop), int((k + 1) * hop)
        seg_ = x[a:b]
        out[k] = np.sqrt(np.mean(seg_ ** 2)) if len(seg_) else 0
    m = np.percentile(out[out > 0], 95) if np.any(out > 0) else 1
    out = np.clip(out / (m or 1), 0, 1)
    if smooth:
        a = math.exp(-1 / (smooth * fps))
        out = signal.lfilter([1 - a], [1, -a], out).astype(np.float32)
    return out


def true_peak_env(x, over=4):
    """Per-sample true-peak estimate (ITU BS.1770 style): the largest |value| between samples, found by
    oversampling. Peaks between samples are what overshoot after AAC encoding."""
    up = signal.resample_poly(x.astype(np.float32), over, 1)
    n = len(x)
    return np.abs(up[:n * over]).reshape(n, over).max(axis=1)


def limiter(x, peak_db=PEAK_DB, look=.005, release=.08):
    """True-peak limiter: instant attack (with lookahead), smooth release."""
    th = 10 ** (peak_db / 20)
    from scipy.ndimage import maximum_filter1d
    pk = maximum_filter1d(true_peak_env(x), size=max(1, int(look * SR)) * 2 + 1)
    g = np.minimum(1.0, th / np.maximum(pk, 1e-9))
    a = math.exp(-1 / (release * SR))
    gr = 1 - g
    sm = signal.lfilter([1 - a], [1, -a], gr)
    gr = np.maximum(gr, sm)
    return (x * (1 - gr)).astype(np.float32)


def loudness(x):
    import pyloudnorm as pyln
    return pyln.Meter(SR).integrated_loudness(x.astype(np.float64))


def master(x, target=TARGET_LUFS, peak_db=PEAK_DB):
    """Normalize integrated loudness to `target` LUFS and keep true peaks under `peak_db`."""
    for _ in range(3):
        lu = loudness(x)
        if not np.isfinite(lu):
            break
        x = x * 10 ** ((target - lu) / 20)
        x = limiter(x, peak_db)
        if abs(loudness(x) - target) < .2:
            break
    return x.astype(np.float32)


def mix(total, voice=None, events=(), music_track=None, duck=.5, sfx_level=.35, peak_db=PEAK_DB):
    """Mix a voice track, sound-effect events [(time, name, gain)] and a music bed, then master."""
    n = int(SR * total)
    out = np.zeros(n, np.float32)
    if voice is not None:
        v = voice[:n]
        out[:len(v)] += v
    for at, name, gain in events:
        if at is None or at >= total or at < -1:
            continue
        s = sfx(name) * gain * sfx_level
        i = int(max(0.0, at) * SR)
        cut = s[int(max(0.0, -at) * SR):][:n - i]
        out[i:i + len(cut)] += cut
    if music_track is not None:
        m = np.zeros(n, np.float32)
        mm = music_track[:n]
        m[:len(mm)] = mm
        if voice is not None and duck:
            env = np.abs(np.pad(voice[:n], (0, max(0, n - len(voice)))))
            env = signal.lfilter([1 - math.exp(-1 / (.12 * SR))], [1, -math.exp(-1 / (.12 * SR))], env)
            env = np.clip(env / (np.percentile(env, 90) or 1), 0, 1)
            m *= 1 - duck * env
        out += m
    return master(out, peak_db=peak_db)


def resample(x, sr_from, sr_to=SR):
    if sr_from == sr_to:
        return x.astype(np.float32)
    g = math.gcd(int(sr_from), int(sr_to))
    return signal.resample_poly(x, sr_to // g, sr_from // g).astype(np.float32)


def write_wav(path, x, sr=SR):
    import soundfile as sf
    sf.write(path, x, sr, subtype="PCM_16")


def read_wav(path):
    import soundfile as sf
    x, sr = sf.read(path, dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    return resample(x, sr)
