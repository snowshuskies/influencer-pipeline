# Wren Hollis: rebuild kit

Everything it took to create Wren Hollis, so she can be rebuilt exactly the same if anything is lost.
All images are AI-generated; she is a fictional adult character. Keep the AI label on anything posted.

| Folder | What's in it |
|---|---|
| Profile | `wren.yaml`: her locked look, voice, bio, hashtags, schedule. `background.md`: her life story. `plan.json`: her growth and money plan |
| Creation | `CREATION.md`: how she was made, step by step. `COSTS.md` + `costs.jsonl`: what every step cost. `creation-log.jsonl`: every step with exact prompts and settings. `prompts.md`: every prompt. `settings.md`: AI models used |
| Face options | Every face generated while choosing hers, including touch-ups |
| Character board | `face.jpg`: the approved face every image starts from. `board.jpg`: the 6-view board |
| Pictures | Her portfolio photos (every angle, expressions, light, outfits). Reference set for video tools |
| Pictures/No background | The same photos as transparent PNG cutouts, for 3D model tools (copied by the laptop sync, not in this zip: too big; also in `persona/wren/portfolio/no-background/`) |
| Portfolio | `contact-sheet.jpg` overview, `portfolio.json` score and prompt for each photo |
| Content | Her content calendars |

## Rebuild her
1. Put `Profile/wren.yaml` back at `persona/wren.yaml` in the influencer-pipeline repo.
2. Put `Character board/face.jpg` and `board.jpg` in her board folder (`persona/wren/board`).
   Never regenerate her face: the board is what keeps her the same person.
3. Put `Profile/background.md`, `Pictures/` and `Portfolio/` files in `persona/wren/portfolio/` (photos go in `pictures/`).
4. Add her in the Model Hub (Models). To remake any photo, use her Portfolio page; the prompts are in `Creation/prompts.md`.
