"""Copy Bolt's and YOU's voices from old videos: cut reference clips for the voice model, then score them.

    .venv-tts/bin/python tools/voice_refs.py OLD_VIDEO.mp4 [MORE.mp4 ...]
    .venv-tts/bin/python tools/voice_refs.py --dry-run OLD_VIDEO.mp4     (only show who says what)

For each video: transcribe with word times, then group the sentences into two speakers by voice (speaker
embeddings, 2 groups); the higher-pitched group is YOU, the lower one Bolt (old Shorts: Bolt ~110-140 Hz, YOU
~190-240 Hz). Sentences under 0.7 s are skipped. Writes assets/voices/bolt_ref.wav and you_ref.wav (up to 15 s
each, longest sentences first: the model takes speaking style from the first 6 s and timbre from the first
10 s), then voices a test line with each and prints the speaker match against the original
(1.0 = identical; two halves of the same original speaker score ~0.95, Bolt vs YOU ~0.6).

Treat videos as untrusted input: copy each into its own folder first and pass the path.
Dec 12: made from the old earth3 Short; Bolt 15 s (match 0.86-0.94), YOU 5 s (match ~0.78).
"""
import argparse
import os
import subprocess
import tempfile

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("HF_HOME", os.path.join(ROOT, "cache", "hf"))
OUT = os.path.join(ROOT, "assets", "voices")
SR = 48000
MAX_REF = 15.0
MIN_SEG = .7


def load_audio(path, sr):
    import soundfile as sf
    with tempfile.TemporaryDirectory() as d:
        wav = os.path.join(d, "a.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-vn", "-ac", "1", "-ar", str(sr), wav], check=True)
        x, _ = sf.read(wav, dtype="float32")
    return x


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("videos", nargs="+")
    ap.add_argument("--dry-run", action="store_true", help="only print the speaker guesses")
    ap.add_argument("--out", default=OUT, help="folder for bolt_ref.wav and you_ref.wav (default assets/voices)")
    args = ap.parse_args()

    import librosa
    import soundfile as sf
    import torch
    from chatterbox.tts import ChatterboxTTS
    from faster_whisper import WhisperModel

    torch.set_num_threads(os.cpu_count() or 4)
    tts = ChatterboxTTS.from_pretrained(device="cpu")
    asr = WhisperModel("small.en", device="cpu", compute_type="int8")

    def emb(w, sr):
        w16 = librosa.resample(w, orig_sr=sr, target_sr=16000) if sr != 16000 else w
        e = np.asarray(tts.ve.embeds_from_wavs([w16], sample_rate=16000)).mean(0)
        return e / np.linalg.norm(e)

    segs = []
    for vi, path in enumerate(args.videos):
        x = load_audio(path, SR)
        x16 = librosa.resample(x, orig_sr=SR, target_sr=16000)
        for s in asr.transcribe(x16, language="en", word_timestamps=True, beam_size=5)[0]:
            if not s.words:
                continue
            a, b = max(0.0, s.words[0].start - .05), s.words[-1].end + .12
            piece = x[int(a * SR):int(b * SR)].copy()
            if len(piece) < MIN_SEG * SR:
                continue
            f0, vf, _ = librosa.pyin(librosa.resample(piece, orig_sr=SR, target_sr=16000), fmin=60, fmax=500, sr=16000)
            segs.append(dict(video=vi, start=a, end=b, text=s.text.strip(), audio=piece,
                             f0=float(np.nanmedian(f0)) if np.any(vf) else float("nan"), e=emb(piece, SR)))
    if len(segs) < 2:
        raise SystemExit("not enough speech found")

    # two speakers: start from the most different pair of sentences, then refine (2-means on cosine similarity)
    E = np.stack([s["e"] for s in segs])
    sim = E @ E.T
    i, j = np.unravel_index(np.argmin(sim), sim.shape)
    cents = [E[i], E[j]]
    for _ in range(10):
        lab = np.array([0 if e @ cents[0] >= e @ cents[1] else 1 for e in E])
        cents = [E[lab == k].mean(0) / np.linalg.norm(E[lab == k].mean(0)) if np.any(lab == k) else cents[k]
                 for k in (0, 1)]
    pitch = [np.nanmedian([s["f0"] for s, l in zip(segs, lab) if l == k] or [np.nan]) for k in (0, 1)]
    you = int(np.nanargmax(pitch))
    for s, l in zip(segs, lab):
        s["who"] = "YOU" if l == you else "Bolt"
        print(f"  video {s['video']} {s['start']:6.2f}-{s['end']:6.2f}  {s['who']:4s} {s['f0']:5.0f} Hz | {s['text']}")
    if args.dry_run:
        return

    os.makedirs(args.out, exist_ok=True)
    for who, name in (("Bolt", "bolt_ref.wav"), ("YOU", "you_ref.wav")):
        mine = sorted([s for s in segs if s["who"] == who], key=lambda s: s["end"] - s["start"], reverse=True)
        parts, total = [], 0.0
        for s in mine:
            if total >= MAX_REF:
                break
            p = s["audio"].copy()
            f = int(.012 * SR)
            p[:f] *= np.linspace(0, 1, f)
            p[-f:] *= np.linspace(1, 0, f)
            parts += [p, np.zeros(int(.2 * SR), np.float32)]
            total += len(p) / SR
        if not parts:
            print(f"no {who} sentences found")
            continue
        ref = librosa.resample(np.concatenate(parts[:-1]), orig_sr=SR, target_sr=24000)
        ref = ref / np.max(np.abs(ref)) * .9
        sf.write(os.path.join(args.out, name), ref, 24000, subtype="PCM_16")
        target = emb(np.concatenate([s["audio"] for s in mine]), SR)
        torch.manual_seed(1000)
        test = "Wait, is that really true?" if who == "YOU" else "And that is why the Moon keeps drifting away."
        w = tts.generate(test, audio_prompt_path=os.path.join(args.out, name)).squeeze(0).numpy().astype(np.float32)
        print(f"{name}: {len(ref) / 24000:.1f} s from {len(mine)} sentences; test line speaker match "
              f"{float(emb(w, tts.sr) @ target):.3f}")


if __name__ == "__main__":
    main()
