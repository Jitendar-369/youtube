"""Voice every line of a video: text-to-speech, a speech-recognition check, and word timings.

Run with the voice environment:  .venv-tts/bin/python tools/voice.py output/short_NAME
Reads  <dir>/lines.json  (written by the engine):
    [{"key": "...", "who": "B" | "V", "text": "spoken text", "emotion": "funny"}, ...]
Writes takes to cache/voices/<key>.wav plus <key>.json (duration, check score, words with times in seconds
relative to the take's start). Takes are reused across videos when key, voice and settings match.
"""
import difflib
import hashlib
import json
import os
import re
import sys
import time

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CACHE = os.path.join(ROOT, "cache", "voices")
VOICES = os.path.join(ROOT, "assets", "voices", "voices.json")
os.environ.setdefault("HF_HOME", os.path.join(ROOT, "cache", "hf"))

# Chatterbox settings per emotion: (exaggeration, cfg_weight, temperature)
EMOTIONS = {
    "calm": (.40, .50, .75), "happy": (.55, .50, .80), "curious": (.50, .50, .80),
    "excited": (.75, .38, .85), "funny": (.65, .42, .85), "mystery": (.45, .45, .75),
    "scared": (.80, .35, .85), "sad": (.40, .50, .75), "worried": (.60, .45, .80),
    "surprised": (.80, .35, .85),
}
GOOD = .98          # a take the recognizer hears (almost) word for word is kept at once
PASS = .90          # below this the best take is flagged for a listen
TRIES = 4           # otherwise up to this many takes, keeping the best
MODEL_TAG = "chatterbox-0.1.7"


ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen").split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
SPELL = {"colour": "color", "colours": "colors", "grey": "gray", "favourite": "favorite", "okay": "ok",
         "vapour": "vapor", "behaviour": "behavior", "neighbour": "neighbor", "neighbours": "neighbors"}


def num_words(n):
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("" if n % 10 == 0 else " " + ONES[n % 10])
    if n < 1000:
        return ONES[n // 100] + " hundred" + ("" if n % 100 == 0 else " " + num_words(n % 100))
    for div, name in ((10 ** 12, "trillion"), (10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= div:
            return num_words(n // div) + " " + name + ("" if n % div == 0 else " " + num_words(n % div))


def norm_words(s):
    """Words for comparing the script with what the recognizer heard: "4" = "four", "1,670" = "one thousand six
    hundred seventy", "centimetres" = "centimeters", so only real differences count."""
    s = s.lower().replace("’", "'").replace("-", " ").replace("%", " percent")
    s = re.sub(r"(?<=\d),(?=\d{3})", "", s)
    s = re.sub(r"(\d+)\.(\d+)", lambda m: f"{m.group(1)} point {' '.join(m.group(2))}", s)
    s = re.sub(r"\d+", lambda m: " " + num_words(int(m.group())) + " ", s)
    s = re.sub(r"\band\b", " ", s)          # "one hundred and seventy" vs "one hundred seventy"
    s = re.sub(r"[^a-z0-9' ]+", " ", s)
    words = [w.strip("'") for w in s.split() if w.strip("'")]
    return [SPELL.get(w, re.sub(r"tre(s?)$", r"ter\1", w)) for w in words]


def similarity(a, b):
    return difflib.SequenceMatcher(None, norm_words(a), norm_words(b)).ratio()


def voice_profiles():
    if os.path.exists(VOICES):
        with open(VOICES) as f:
            return json.load(f)
    return {"B": {"ref": None, "pitch": 0}, "V": {"ref": None, "pitch": 3}}


def file_hash(path):
    if not path:
        return "default"
    with open(os.path.join(ROOT, path), "rb") as f:
        return hashlib.sha1(f.read()).hexdigest()[:12]


def take_key(line, prof):
    ex, cfg, temp = EMOTIONS.get(line.get("emotion", "calm"), EMOTIONS["calm"])
    raw = json.dumps([MODEL_TAG, line["who"], line["text"], ex, cfg, temp, file_hash(prof.get("ref")),
                      prof.get("pitch", 0)])
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


def trim(x, sr, th_db=-42, pad=.04):
    """Cut leading/trailing silence."""
    if len(x) == 0:
        return x
    hop = int(sr * .01)
    frames = [np.sqrt(np.mean(x[i:i + hop] ** 2) + 1e-12) for i in range(0, len(x), hop)]
    db = 20 * np.log10(np.array(frames))
    on = np.where(db > db.max() + th_db)[0]
    if len(on) == 0:
        return x
    a = max(0, on[0] * hop - int(pad * sr))
    b = min(len(x), (on[-1] + 1) * hop + int(pad * sr))
    return x[a:b]


def main(vdir):
    with open(os.path.join(vdir, "lines.json")) as f:
        lines = json.load(f)
    os.makedirs(CACHE, exist_ok=True)
    profs = voice_profiles()
    todo = []
    for ln in lines:
        prof = profs.get(ln["who"], {"ref": None, "pitch": 0})
        ln["take"] = take_key(ln, prof)
        if not os.path.exists(os.path.join(CACHE, ln["take"] + ".json")):
            todo.append((ln, prof))
    print(f"{len(lines)} lines, {len(todo)} to voice", flush=True)
    if todo:
        import torch
        import soundfile as sf
        import librosa
        from chatterbox.tts import ChatterboxTTS
        from faster_whisper import WhisperModel
        torch.set_num_threads(os.cpu_count() or 4)
        tts = ChatterboxTTS.from_pretrained(device="cpu")
        asr = WhisperModel(os.environ.get("QA_MODEL", "small.en"), device="cpu", compute_type="int8")
        for ln, prof in todo:
            ex, cfg, temp = EMOTIONS.get(ln.get("emotion", "calm"), EMOTIONS["calm"])
            best = None
            for k in range(TRIES):
                t0 = time.time()
                torch.manual_seed(1000 + k)
                kw = dict(exaggeration=ex, cfg_weight=cfg, temperature=temp)
                if prof.get("ref"):
                    kw["audio_prompt_path"] = os.path.join(ROOT, prof["ref"])
                wav = tts.generate(ln["text"], **kw).squeeze(0).numpy().astype(np.float32)
                sr = tts.sr
                if prof.get("pitch"):
                    wav = librosa.effects.pitch_shift(wav, sr=sr, n_steps=prof["pitch"])
                wav = trim(wav, sr)
                segs, _ = asr.transcribe(wav.astype(np.float32) if sr == 16000 else
                                         librosa.resample(wav, orig_sr=sr, target_sr=16000),
                                         language="en", word_timestamps=True, beam_size=5)
                words = [(w.word.strip(), round(w.start, 3), round(w.end, 3)) for s in segs for w in s.words]
                heard = " ".join(w[0] for w in words)
                score = similarity(ln["text"], heard)
                print(f"  {ln['key']:>10} try {k + 1}: {score:.2f} ({time.time() - t0:.0f}s) | {heard}", flush=True)
                if best is None or score > best[0]:
                    best = (score, wav, sr, words, heard)
                if score >= GOOD:
                    break
            score, wav, sr, words, heard = best
            sf.write(os.path.join(CACHE, ln["take"] + ".wav"), wav, sr)
            with open(os.path.join(CACHE, ln["take"] + ".json"), "w") as f:
                json.dump(dict(text=ln["text"], who=ln["who"], emotion=ln.get("emotion"), score=round(score, 3),
                               heard=heard, dur=round(len(wav) / sr, 3), sr=sr, words=words), f, indent=1)
            if score < PASS:
                print(f"  !! {ln['key']}: best take only {score:.2f}. Listen to it or reword the line.", flush=True)
    with open(os.path.join(vdir, "takes.json"), "w") as f:
        json.dump([dict(key=ln["key"], take=ln["take"]) for ln in lines], f, indent=1)
    print("done", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
