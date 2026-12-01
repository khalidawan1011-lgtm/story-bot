# Feature prompts for other bots

Each section is one prompt for an AI coding assistant working in another bot's
codebase. Copy the text under a heading as it is. Every prompt asks the assistant
to read the codebase first and adapt the idea to it; none assumes this bot's file
names. Do them one at a time, in this order where they depend on each other:
1 → 2 → 3, then any of the rest.

---

## 1. Video Quality Assurance gate (nothing publishes without passing)

```
Add a mandatory Video QA step between "video rendered" and "video published".
First read how this bot writes scripts, renders, builds metadata and uploads, and
tell me where the gate will sit before you write code.

Build real automated checks (not a cosmetic checklist), each returning issues with
severity (critical / review / major / minor), scene number, time in the video,
evidence and the fix:
- Script: stock filler sentences reused across videos, the same sentence narrated in
  more than one scene, near-duplicate scenes, an ending that trails off.
- Facts (for history / documentary / true-crime content): the script must come from a
  traceable source (e.g. a Wikipedia article) and every dated or named claim is checked
  against it; no source = critical; unsupported claims = human review (critical if more
  than 30% of scenes); a future year in history and impossible dates (Feb 30) = critical.
- Storyboard: record each scene's start time, narration and the footage actually on
  screen; flag footage whose description shares nothing with its narration; more than
  half unrelated = critical.
- Render (ffprobe/ffmpeg): video and audio streams present, audio not silent
  (volumedetect), orientation, 16:9 or 9:16, at least 1080p, H.264/AAC, video not
  shorter than the narration, Shorts at most 3 minutes.
- Subtitles: text matches the final narration (difflib ratio >= 0.85).
- Metadata: no filler or repeated sentences, at most 15 hashtags, chapters start at
  0:00, are >= 10 s apart and match real scene starts, stock footage is credited,
  history videos carry their source link.

Verdict: any critical, or 4+ majors = blocked (never published anywhere, including
cross-posting); any review item = held for a human (approve / reject); else pass.
Save the full report as JSON next to the video and in a database table. Add a
dashboard page listing reports with their issues and the storyboard, with Approve /
Reject for held videos; a blocked video can never be approved.

Also fix the causes, not only detect them: remove any code that pads scripts with
stock sentences, and build YouTube chapters from the real scene timings written at
render time (not fixed intervals).

Test: run every check on real past scripts and synthetic renders (silent audio,
640x360, filler sentence, Feb 30, 28 hashtags, unrelated footage) and show me the
verdicts. Calibrate so good videos pass; report false positives you find.
```

## 2. Re-edit instead of discarding a failed video

```
Depends on the Video QA gate. When a video is blocked ONLY because stock footage
does not match its narration, do not drop it: make the flagged scenes again with a
picture generated from that scene's own line (no stock), keep every other scene and
the narration, re-join, and run QA again. At most 2 re-edits, then it stays blocked.
Anything else (facts, script, render problems) is not re-edited. Keep a small state
file in the run folder (attempts, scenes excluded from stock) so a resumed render
honours it. Test with a real blocked report: show which scenes it would remake and
that passing videos are untouched.
```

## 3. Bot-to-bot API with keys, permissions and per-channel access

```
Give this bot an HTTP API so other bots can read and manage it, and let it connect to
other bots' APIs.
- Dashboard tab "Bot API": create keys with a name, permissions (read / write) and the
  channels the key may use (tick boxes + "All channels, new ones too"). Requests are
  checked against a SHA-256 hash; also keep the key so a Copy button can fetch it on
  demand (never put it in the HTML or the session cookie). Revoke and Delete buttons.
- Endpoints under /api/v1 with "Authorization: Bearer <key>": GET /api/v1 (no key:
  name, version, endpoint list), /status, /channels (only the key's channels), a
  channel's videos and topics, POST topics (optionally build the video), POST generate,
  POST a video's title/description/tags (check the video belongs to that channel and
  respect YouTube limits), GET job status. A channel the key was not given is neither
  listed nor reachable (404).
- "Connected bots": add another bot by name, URL and key, Test (calls /api/v1 and
  /api/v1/status), Remove, and a helper call(name, method, path, body).
- Never return tokens or passwords of any platform. Write docs/BOT_API.md with the
  contract so another bot can implement the same endpoints.
Test with a real server: no key 401, read key on write 403, other channel 404, revoked
401, connect the bot to itself and call it.
```

## 4. AI SEO Expert (on real data)

```
Add an "SEO Expert" tab, per channel.
Data it must use: the channel's latest uploads (YouTube Data API: titles, tags,
descriptions, views), YouTube Analytics when the channel has connected it (per video
views, minutes watched, average view duration and % watched, retention curve and where
viewers drop, the search terms viewers used, traffic sources; try impressions/CTR and
say clearly if the API refuses), YouTube search suggestions as free keyword demand
(suggestqueries.google.com, client=firefox, ds=yt; it shows demand, not volume), and
competitors' best recent videos if the bot tracks competitors.
Features: a channel audit (score, strengths, problems with evidence and fix, keywords
with intent, title formulas, next topics with a first-line hook, each addable to the
topic bank) and per-video optimisation (3 titles under 70 chars, description whose
first 150 chars carry the keyword, 10-15 tags under 480 chars, 3 hashtags). Apply only
the ticked parts on YouTube; always keep source and credit lines; strip stock filler
sentences. Use the stronger model available for this. Every applied change is recorded
with the video's views, and 7 days later views per day after vs before is shown
(better / worse / same). The model must name videos by title and say when data is
missing instead of guessing; hooks and topics must be truthful (no conspiracy framing,
speculation as a question).
```

## 5. Autopilot: SEO, thumbnails and cleanup without clicking

```
Run once a day per channel inside the scheduled job (and from a "Run now" button):
pick public videos at least 3 days old that do worse than the channel's median views
per day and were not changed in the last 30 days; give the 2 weakest new SEO (from the
SEO Expert), 1 a new thumbnail (from the thumbnail designer, only if it passes the
thumbnail check and its shape fits the video), clean stock filler sentences out of up
to 10 descriptions (no AI), and measure changes that are a week old. Log everything;
show the log on the SEO tab; one daily summary notification. Switch off with an env
setting (all, SEO only, thumbnails only, skip channels). Before enabling, run it on ONE
video live and show me the before/after on YouTube.
```

## 6. Thumbnail Studio + thumbnail verification

```
Thumbnail Studio tab: pick a video, design 1-3 cards in the channel's own style from
its title and an optional direction, "Redraw with my text" (same picture, edited
headline, no new AI image), "Set on YouTube" (refuse if the card fails the check or a
16:9 card would go on a Short or the reverse).
Verification: store every card the bot sets, as made (do NOT resize a 9:16 card to
16:9). Once the video is public, compare what YouTube shows with the stored card: for
Shorts use i.ytimg.com/vi/<id>/sardefault.jpg (what the Shorts shelf shows), for long
videos mqdefault.jpg; if different, set the stored card again after confirming it was
made for this channel and the video is on this login's channel; max 4 tries per video.
A card with no picture (image service down) must never be uploaded: hold the video and
retry later.
```

## 7. Competitor hook analysis

```
From the competitors' best videos of the last 30 days (views per day vs their usual,
title, start of description, tags, all public data) produce: hook patterns and why they
work, title formulas, thumbnail text styles, gaps nobody covers, what underperforms,
and 8 original hooks + titles for us, each addable to the topic bank. Never copy a
title, line or thumbnail; hooks must be true. Store and show the latest analysis.
```

## 8. Sound design

```
Add hits, transitions and an ambient bed under the narration, synthesised with ffmpeg
(lavfi noise, sine sweeps, envelopes) so there is nothing to download or license. A
palette per channel style (e.g. boom + whoosh + machine hum; boom + deep whoosh + wind;
sparkle + pop for cartoons), placed from the real scene timings: a hit on the first
frame, a transition 0.35 s before each cut, a bed at about -32 dB with fades. Mix before
the background music; the narration level must not change by more than ~1 dB. Test on a
synthetic video and show the levels and a waveform.
```

## 9. Motion graphics with Remotion

```
Add a remotion/ project (React) rendering transparent overlays (VP8 WebM,
yuva420p) from JSON props: HookTitle (the hook's words pop in, key word in the
channel's accent colour, top of frame), YearCounter (counts to the year a scene is
about, for future/science channels), Timeline (a marker travelling to a past year,
for history). Choose at most 3 overlays per video, lay them over the scene clips with
ffmpeg before the scenes are joined, and skip silently if Node/Remotion fails. Pin
exact versions, bundle OFL fonts with their licences, add Node + npm ci + `npx remotion
browser ensure` to the CI workflow. Note Remotion's licence (free for individuals and
companies up to 3 people). Show me a frame of each overlay.
```

## 10. Cartoon channels: animate, never stock

```
If a channel is a cartoon/doodle channel, it must never receive real stock footage
(check any "stock footage for all channels" setting) and its scenes should be animated
in layers: cut the character from the picture, move background and character
separately (camera drift, breathing, bob, a squash on landing) with themed floating
sprites. Render one test scene and show me 4 frames.
```

## 11. Phone notifications with Approve / Reject

```
Send Telegram messages (bot token + chat id in .env; dashboard card: save token,
"Connect & test" finds the chat from getUpdates and sends a test message, "Send to
CI"): video uploaded (link), held for review (top issues + Approve / Reject inline
buttons), blocked (reason), daily autopilot summary, /status on request. The scheduled
job reads button presses with getUpdates at its start (offset saved with the bot's
state) so an approval uploads in the same run. Obey only the owner's chat id; a
blocked video cannot be approved. Test with a fake Telegram API: owner approve works,
stranger ignored, blocked refused, /status answers.
```

## 12. Small guards worth copying

```
- Duplicate guard: before every upload read the channel's own upload list once per run
  (private and scheduled included) and block a title that matches an existing one
  (ignore the "| Channel" suffix, hashtags, emoji; same words in another order count).
- Never lose a waiting long video: keep every file name the uploader needs in the CI
  artifact list, and treat a missing thumbnail as "make it again", not "files lost".
- Free image allowance: when a free AI image service charges per request, use the
  cheaper model for scene pictures and the better one for thumbnails; remove retired
  models from the fallback list; send each model only the parameters it accepts.
- Dashboard: tabs in a left sidebar on wide screens; on top of each channel show its
  Gmail, quota project, uploads today / limit, connection and other platforms.
```
