# Mara Vance: how she was made

A record of every decision, so Mara can be rebuilt exactly the same. Newer steps are also logged,
with exact prompts and settings, in `creation-log.jsonl` (written automatically by the pipeline).

## 1. Concept (2026-11-10 to 2026-11-23)
- Goal: a fictional, clearly adult AI fashion and lifestyle creator, posted with AI disclosure on every platform.
- Niche: affordable everyday outfits plus weekend travel around Portugal and Spain, based in Lisbon.
- Profile written by Claude in `persona/mara.yaml` (look, voice, bio, hashtags, schedule, things she never talks about).
- First 30-day content calendar: `content/calendar.md` and `content/calendar.json`, starting 2026-12-01.

## 2. Her face (2026-11-29, workflow "0 - Character board")
- Four face options generated from the `look` section of her profile (prompt in `Creation/prompts.md`), saved as face-1 to face-4.
- Face 3 was the favourite but had more than one mole. AI touch-ups ("keep only one mole") did not work reliably (face-5).
- Face 6 = face 3 with the extra mole removed by hand (commit cea64bb). **Face 6 is Mara.** It is saved as `face.jpg`.
- Her look was then locked: one small mole on the cheek under her right eye (left side of the picture when she faces
  the camera), light freckles across the nose, hazel green eyes, shoulder-length wavy chestnut hair with a middle part,
  thin gold chain necklace. (The profile first said "left eye"; corrected 2026-11-30 to match the approved photo.)
- Character board built from face 6: front, left and right profile, smiling, eyes and skin, full body (`board.jpg`).

## 3. Accounts (2026-11-29 to 2026-11-30)
- Instagram: @Mara.Vance42, created 2026-11-29 and warmed up by hand before any automation.
- Rule for every model: never risk a ban. Official Meta API only, AI label on, modest posting, no bots or bought followers.

## 4. Repositioned as an American in Lisbon (2026-11-30)
- Mara is from coastal California and moved to Lisbon. US English, prices in $ only, outfits US shoppers can buy online,
  outfit totals near $50. Lisbon stays the backdrop.
- Instagram bio: "american in lisbon 🇺🇸→🇵🇹 / outfits under $50, every day / ai creator ✨".
- Base hashtags: #aigenerated #americaninlisbon #outfitideas. Sponsored posts start with #ad and use the Paid partnership label.

## 5. Background story and portfolio (2026-11-30, workflow "1 - Background and portfolio")
- Claude wrote her life story (`Profile/background.md`) from her profile.
- Gemini made her reference portfolio from `face.jpg` + `board.jpg`: every head angle, full-body turnaround,
  expressions, hands and skin close-ups, and her in real light, outfits and places. Each photo was checked against
  her board and retried up to 3 times. Scores and the exact prompt for each photo are in `Portfolio/portfolio.json`.
