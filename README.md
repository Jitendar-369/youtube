# Bolt Universe

Everything that makes the Bolt Universe YouTube channel: the channel rules, analytics notes, upload text,
and the code that draws Bolt and builds the videos and Shorts.

- `CLAUDE.md`: channel rules, joke manual, comedy timing, endings, workflow.
- `docs/analytics.md`: analytics history and what we learned.
- `docs/posting.md`: what to post and when.
- `docs/upload_notes/`: titles, descriptions and pinned comments.

The pipeline was rebuilt from scratch on Dec 12, 2026, after the original code was lost with the cloud machine
it lived on. Everything now lives in this repo; push after every finished piece of work.

## Setup

Cloud sessions on the **youtube** environment install everything automatically (its setup script). By hand:

```bash
uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -r requirements.txt
uv venv --python 3.11 .venv-tts
uv pip install --python .venv-tts/bin/python --index-url https://download.pytorch.org/whl/cpu torch==2.6.0 torchaudio==2.6.0
uv pip install --python .venv-tts/bin/python -r requirements-tts.txt
```

- Needs `ffmpeg` and the Inter font (`fonts-inter`); both come with the cloud image.
- Behind the cloud proxy, uv and the model downloads need `SSL_CERT_FILE=/root/.ccr/ca-bundle.crt`.
- The voice models (~3 GB) download from Hugging Face into `cache/hf/` the first time a video is voiced.
- Network hosts the environment must allow: huggingface.co and its CDNs (voice models),
  download.pytorch.org and download-r2.pytorch.org (CPU-only PyTorch).

## Making a video

A Short is one Python file in `shorts/`, a long video one file in `videos/`. Each defines `SPEC` (see
`shorts/test_saturn.py` and `videos/test_long.py`, both internal tests that are not for posting):

```python
from boltkit.engine import B, V, Line

SPEC = dict(
    file="saturn_bathtub.mp4",
    mood="fun",                                   # music: fun, wonder, dark, tense
    title=[("SATURN COULD", R.WHITE, 84), ("FLOAT IN A BATHTUB", R.YEL, 80)],
    lines=[
        Line("hook", B, "Saturn could float in a bathtub.", emotion="excited", expr="surprised", emote="!"),
        Line("borrow", V, "Cool. Can I borrow the bathtub?", emotion="curious", expr="thinking"),
        Line("ring", B, "Sure. Just don't leave a ring.", emotion="funny", expr="laugh", punch=True),
        ...
    ],
    ending=dict(kind="sub"),                      # or full (+thumb), comment (+prompt), next, endscreen (long), None
)

def scene(ctx, t, T, L):                          # draws the background each frame
    ...                                           # T.st("ring"), T.at("ring", "ring") = when a line / word starts
```

- `B` is Bolt, `V` is YOU. `punch=True` applies the comedy timing from CLAUDE.md automatically: a 0.75 s beat
  before the punchline, 1.4 s of laugh room after it, a rimshot, Bolt laughing, and no whoosh before it.
- `spoken=` when the voice should say something different from the caption (e.g. caption "1,670 km/h").
- Pick-one Shorts: `sticker="cue"` shows "COMMENT YOUR PICK" on screen from that line until the ending (not
  spoken). The teaser ending previews the next pick-one Short in its last line, cue `"next"` ("Next: Moon or
  Mars? Subscribe so you don't miss it!"):
  `ending=dict(kind="next", short="moon_or_mars", a=dict(label="MOON", art=fn), b=dict(label="MARS", art=fn))`,
  where `fn(ctx, x, y, r, t)` draws the picture in a circle of radius r (or give just `a="MOON"`). The cards pop
  in as Bolt says "Moon" and "Mars", the subscribe button at "subscribe". See `shorts/test_teaser.py`.
- Long videos: `scenes=[(cue, fn), ...]` (crossfades between them), `chapter=` on lines (YouTube chapters),
  `music=[(cue, mood), ...]`, `promise=` the cue where the title's promise is shown (must be within 30 s),
  `ending=dict(kind="endscreen", hold=15)`, and `thumbnails=[fn, ...]` for A/B/C thumbnail tests.

Then, from the repo root:

```bash
.venv/bin/python -m boltkit.cli short NAME voice      # record new or changed lines (~8x real time on CPU)
.venv/bin/python -m boltkit.cli short NAME assemble   # timeline, voice track, channel-rules check
.venv/bin/python -m boltkit.cli short NAME preview 0 4.5 8   # PNG frames to look at
.venv/bin/python -m boltkit.cli short NAME build      # the MP4, at -14 LUFS
.venv/bin/python -m boltkit.cli long NAME thumb       # thumbnails + a phone-size preview sheet
.venv/bin/python -m boltkit.cli long NAME info        # timings, chapters to paste, end-screen layout
```

Output goes to `output/<kind>_<name>/` (not committed). Voice takes are cached in `cache/voices/` by text and
settings, so changing one line re-records only that line.

## What's where

- `boltkit/render.py`: drawing helpers (colours, easing, text in Inter, shapes, arrows, labels, pins, space
  background, vignette, images).
- `boltkit/bolt.py`: Bolt the robot, drawn to match the old Shorts: 13 expressions, emotes (! ? zzz ...),
  talking mouth light, blinking, jet.
- `boltkit/space.py`: spinning Earth with continents, Moon, Sun, generic planets.
- `boltkit/audio.py`: synthesized sound effects (boom, whoosh, pop, rimshot, ...), music beds, mixing,
  loudness to -14 LUFS with true peak under -1 dBTP.
- `boltkit/engine.py`: lines, comedy timing, captions, narrator, YOU, endings, rules check, render + encode.
- `boltkit/thumb.py`: thumbnail helpers (headline text, starburst, backlit Bolt) and the preview sheet.
- `tools/voice.py`: text-to-speech (Chatterbox) with a speech-recognition check (faster-whisper): retries until
  the words match, then stores word timings for the captions.
- `assets/voices/`: Bolt's and YOU's voices, copied from the old Shorts (`bolt_ref.wav`, `you_ref.wav`;
  `voices.json` says which clip each speaker uses).
- `tools/voice_refs.py`: rebuilds those clips from old videos (finds who says what, cuts the clips, scores
  how close the copied voice is). `--dry-run` only shows who says what.
