# Influencer pipeline

Plans, makes, checks and posts content for one openly AI-generated influencer (Mara Vance, an American living in Lisbon,
fashion and lifestyle with weekend travel). Every post carries Instagram's AI label and `#aigenerated`.

**New here? Follow [SETUP.md](SETUP.md).** It's about 10 steps, all in a browser.

## How it runs

| When | GitHub workflow | What it does |
|---|---|---|
| Once | 0 - Character board | Invents 4 face options, then builds her 1920x1080 board from the one you pick |
| Once | 1 - Background and portfolio | Claude writes her life story; Gemini makes ~42 reference photos (every angle, full body, expressions, light, outfits), each checked against the board. Saved to `persona/<id>/portfolio/` plus a one-click zip of her full rebuild kit (profile, story, creation log, every prompt, faces, board, photos). About $3 (half-price batch); stops at $6 |
| Once | Load the 30-day calendar | Puts the first 30 posts (`content/calendar.md`) into the queue |
| Daily | 2 - Make images and videos | Makes images (Nano Banana 2.1) and Veo reels (1 a week) for the next 48 hours, checks each against the board, retries up to 3 times |
| Laptop, 9 AM/PM | Laptop helper (`tools/windows`) + Reel Maker (`tools/reelmaker`, Blender) | Syncs model kits, keeps the laptop tools up to date by itself, checks in with the hub (Today page), and turns the stills of every other reel into a free photo reel (3D camera moves, captions, music), uploads it and attaches it to the post. Setup: `tools/reelmaker/README.txt` |
| You | Model Hub (`docs/index.html`, iPhone home screen or Windows app) | Review posts, TikTok queue, manage several models, run workflows, stats and setup checklists |
| Hourly | 3 - Post approved posts | Posts approved posts to Instagram when their time comes. With Autopilot on, posts that passed every check go without your tap (never sponsored or flagged ones) |
| You | Model Hub, TikTok tab | Each post goes to her TikTok drafts through TikTok's official API (or you download and post by hand); you switch on TikTok's AI label and tap Post |
| Daily | 4 - Pull Instagram stats | Saves reach, likes, saves, shares, views; refreshes the Instagram token on Mondays |
| Weekly | 1 - Plan next week | When fewer than 10 days are queued, Claude plans 7 more days using last month's stats |

## Files

- `persona/mara.yaml`: who she is, her locked look, voice, bio, hashtags, posting times. Edit freely, but don't change `look` after the board is approved.
- `content/calendar.json` / `calendar.md`: the first 30 posts with captions and image/video prompts.
- `supabase/schema.sql`: the database (paste into Supabase once).
- `pipeline/`: the code. `docs/index.html`: the phone approval page.
- `tests/`: a full run with every service faked: `python -m unittest`.

## Settings you can change without code

Repo secrets or `.env`: `CLAUDE_MODEL`, `IMAGE_MODEL`, `CHECK_MODEL`, `VIDEO_MODEL`, `GRAPH_HOST`, `MAX_ATTEMPTS`.
Approval page > Settings: Pause all posting, Autopilot, check score needed.

## Things to know

- Model names in `pipeline/config.py` were current in November 2026. If Google renames one, set the matching secret (for example `IMAGE_MODEL`) instead of editing code.
- TikTok: the pipeline sends posts to each model's TikTok **drafts** through the official Content Posting API, and you tap Post in the app. Fully automatic TikTok posting (Direct Post) needs TikTok's audit, and TikTok's rules exclude tools for your own accounts, so it stays off. See [docs/TIKTOK.md](docs/TIKTOK.md).
- AI disclosure is low-key but always on: the platform's own AI label, and `#aigenerated` as the very last word of the caption. No banners or watermarks on the media.
- Rules the code keeps: invented face only, AI label on every post, no real people or brand logos, no diet, medical or political content.
