# Bolt Universe: channel rules and workflow

## Workflow (read first)
- This repo is the only thing that survives between sessions. Cloud machines are wiped, so commit and push
  at the end of every session and after every finished deliverable. On Dec 12 the whole project was lost
  because it had never been pushed.
- Rendered videos and caches (`output/`, `cache/`) are not committed. Send finished videos to the owner.
- Ask the owner before remaking anything or starting a new batch.
- Push-notify the owner when long work finishes.
- Privacy: never put the owner's personal details (email or similar) in the repo or in requests to outside services.
- Analytics history and lessons: `docs/analytics.md`. Posting plan: `docs/posting.md`. Upload text: `docs/upload_notes/`.

## Channel
Bolt Universe. Bolt is the robot narrator; YOU is the viewer's voice.
Playlists: Space · What If? · Mind-Blowing Facts.
Every upload: Audience = "No, it's not made for kids".

## Content rules
- Jokes in every video and Short: YOU asks a silly question, Bolt answers funnily. Write them with the joke manual below.
- Informative. The WHY behind each fact is the coolest part. Always explain it.
- Always improve the graphics. But Bolt keeps the look of the old Shorts (owner, Dec 12): V horns, a visor with
  a chin grille, wing blades angled up with short fins, hanging arms (the right one ends in a light), no legs,
  one jet. Improve scenes and effects around him, not his design.
- Long videos: 0–5 s hook, then "Hey guys, Bolt here! First, thanks for clicking. I promise this will be worth your time".
- Long videos (Dec 12 lesson): show the moment the title and thumbnail promise within the first 30 seconds,
  and explain after it. The Earth remake lost a third of its viewers between 0:25 and 1:00, while its middle
  barely lost anyone (see docs/analytics.md).

## Shorts (from Dec 9 analytics)
- First sentence IS the shocking fact. No question, setup or date first.
- First frame shows the surprise, and it moves.
- YOU's joke within ~5 s. Keep Shorts ~30 s.
- What-if / pick-one formats earn subscribers; prefer them.
- Endings: see "Endings and calls to action" below. No forced subscribe.
- Only related hashtags (never unrelated ones like #suneffect).

## Joke manual (owner request, Dec 9): check every joke against this before recording
Built from: Toastmasters joke anatomy (conciseness, misdirection, punch word last), rule-of-three guides
(Writer's Digest, NoFilmSchool), benign violation theory (McGraw & Warren), and Instructional Humor
Processing Theory (Wanzer, Frymier & Irwin 2010: content-related humor helps learning; unrelated or
offensive humor doesn't).

How a joke SHOULD be
1. Born from the fact on screen. London sinks → "Congrats on your new submarine." Related humor helps people learn and remember; random humor doesn't.
2. A benign violation: something goes wrong for YOU or Bolt, but it's obviously harmless and cartoonish. Too safe = no laugh. Too real or dark = not funny.
3. Misdirection: the setup points one way, the punch flips it ("So I'd be late for work?" → "Early, actually. Very early. In another country.").
4. Short: cut every word the joke doesn't need. In Shorts the setup is one sentence.
5. Punch word LAST, and choose that last word carefully.
6. Specific beats generic ("a flat in London", not "my house").
7. Rule of three: two normal items, the third breaks the pattern.
8. Safe targets: Bolt himself (robot jokes), YOU's naive questions (affectionately), the universe being ridiculous.
9. Timing: see "Comedy timing" below.

How a joke SHOULD NOT be
1. No repeated templates. Never the same joke shape twice in a batch (batch 4 first ended all four Shorts with "Subscribe. It's [-er] than [X]": predictable means no surprise).
2. No forced jokes. If a moment doesn't invite one, skip it. Never attach a joke to a call to action.
3. Never announce the joke ("here's a funny one") or explain it after the punch.
4. No punching down: nothing about nationalities, religions, bodies, intelligence, or real groups of people.
5. No real tragedies (real disasters, victims, deaths) as the joke. Too close to be benign.
6. A joke must never teach a wrong fact. Exaggeration must be obviously exaggeration.
7. One joke at a time. Don't bury the punch mid-sentence. The joke never runs longer than the fact it sits on.

## Comedy timing (owner request, Dec 9): apply to EVERY joke
Sources: arXiv 2605.00143 (pauses before high-surprise punchlines ~36% longer; timing predicted
engagement better than content), MasterClass comedic-timing guide, Wikipedia "Comic timing".
1. **Beat before the punch**: 0.6–0.8 s of silence after the setup line (pause after the setup ≈ 0.75 s).
2. **Punch word last**: the funny word ends the sentence ("...your new SUBMARINE.").
3. **Laugh room after**: 1.2–1.5 s after the punchline (pause ≈ 1.4 s). Fill it with Bolt laughing,
   a rimshot, and a visual payoff (e.g. the joke object pops up on screen at the punch word).
4. No whoosh or info line stacked on top of the punch; silence before it, payoff after it.
5. Don't over-pause: more than 1 s before a punch or 2 s after loses attention.
6. One joke at a time; let it land before the next fact.
Reference: the "London sinks" Short (flat line, 0.75 s beat, "Congrats on your new submarine.",
1.4 s laugh room with a submarine popping up at the London pin and a rimshot).

## Endings and calls to action (owner, Dec 9; teaser ending added Dec 12)
- Never force a subscribe ask. End with ONE ending that fits, or none:
  - Short cut from a long video → send them to the full video ("...it's in the full video, linked below"),
    with a card of that video and an arrow, and set that video as the Short's Related video at upload.
  - Pick-one / YOU-choose Short → one of two endings (we are testing which earns more subscribers):
    - Teaser (owner's idea, Dec 12): a ~3 s preview of the NEXT pick-one Short, e.g. "Next: Moon or Mars?
      Subscribe so you don't miss it!" A split card of the next A vs B pops in as Bolt names them, and the
      subscribe visual pops at "subscribe". In the script: `ending=dict(kind="next", a=..., b=..., short=...)`.
    - Comment: ask for their pick in the comments.
  - Only where it flows → a plain "Want more facts like this? Subscribe." with the subscribe visual. No joke attached.
  - Or end on the last laugh or fact and let the Short loop.
- Pick-one Shorts show "COMMENT YOUR PICK" on screen during the choice (`sticker=` in the script). It is
  never spoken when the Short ends with the teaser: one spoken ask per Short.
- Teaser rules:
  - Only tease a Short that is really coming: make it in the same batch and post it the very next day. Once it
    is live, set it as the teasing Short's Related video. Never tease a Short that won't be made.
  - The teaser is the last line and lasts about 3 s. It names the next A and B, and says "subscribe" early
    enough for the button to be clicked before the end. The rules check warns about all of this.
- Test plan: in the next pick-one batch, half the Shorts end with the teaser and half with the comment ask.
  Compare subscribers per 1,000 views (docs/analytics.md). Later, once comments come in regularly, let the
  viewers' votes choose the next episode.
- Never the same ending line twice.
- Why: every Short up to Dec 9 had the same subscribe gag, yet subs per view differed ~4–5x by format.
  The content earns subscribers, not the ask.

## Pipeline
Rebuilt from scratch on Dec 12 after the old machine's files were lost. README.md has setup, the script format
and the commands. In short: one file per video (`shorts/NAME.py` or `videos/NAME.py`), then
`.venv/bin/python -m boltkit.cli short NAME voice | assemble | preview T.. | build`.
- `punch=True` on a line applies the comedy timing above automatically; `assemble` prints a rules check
  (YOU's joke by ~5 s, Short length, one ending and never a reused ending line, teaser rules, long-video intro,
  promise within 30 s, chapters, end screen). Fix every warning before building.
- Voices: Bolt and YOU are copied from the old Shorts (owner's choice, Dec 12): assets/voices/bolt_ref.wav and
  you_ref.wav. YOU has only 5 s of reference; `tools/voice_refs.py` on more old Shorts makes YOU closer.
- Use the cloud environment named "youtube": its setup script installs both Python environments.
