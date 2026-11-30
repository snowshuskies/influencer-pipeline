# TikTok: setup, screen by screen

TikTok posting uses only TikTok's official **Content Posting API**. No logins by bots, no
anti-detect browsers, no watermarked cross-posts. Each model's TikTok shows next to her Instagram
in the Model Hub (Models > her page > **TikTok**).

## The three ways a model's posts can reach TikTok

| Setting on her page | What happens | Needs |
|---|---|---|
| **By hand** (default) | After you approve, the post waits in the hub's **TikTok** tab. Download, post in the TikTok app with **AI-generated content** on, tap **Posted on TikTok**. | Nothing |
| **Send to her TikTok drafts** | At post time the pipeline sends the clean video or photos to her TikTok inbox. You open TikTok, switch on **AI-generated content**, tap **Post** (about 20 seconds). The hub notices by itself. | TikTok app below, her TikTok connected |
| **Post automatically** | The pipeline posts with TikTok's AI-generated label switched on. | TikTok's Direct Post audit (see the warning below) |

**Warning about "Post automatically".** TikTok's Direct Post rules say an app must be for a wide
audience, and list "a utility tool to help upload contents to the account(s) you or your team
manages" as not acceptable. That is exactly what this hub is, so TikTok will very likely refuse the
audit, and describing the app as something else to get through would break TikTok's terms (ban
risk). Stay on **Send to her TikTok drafts**. If you later want TikTok fully hands-off, the safe
route is a paid scheduler that TikTok has already approved (for example Buffer, Later or
Metricool, about $6 to $15 a month); ask Claude to compare them first.

## AI label, kept low-key

- Every caption ends with `#aigenerated` as the very last word, after the other hashtags. On both
  apps the caption is cut off after a line or two, so it sits behind "more".
- No banner, sticker or watermark on any photo or video.
- The platforms' own AI tags stay on, because skipping them is a ban risk: Instagram's "AI info"
  is set by the pipeline; on TikTok, photo drafts and automatic posts carry it from the pipeline, and
  for video drafts you switch on **AI-generated content** under **More options** before **Post**
  (TikTok doesn't let apps set it on video drafts). It shows as a small grey tag.

## One-time: the TikTok app (about 30 minutes, free)

Do this on a computer. Labels on TikTok's site can move a little; look for the same words nearby.

1. Open https://developers.tiktok.com and tap **Log in** (top right). Use **your own** TikTok or
   email, not a model's account.
2. Top right: your name > **Manage apps** > **Connect an app** (or **Create app**). If asked who owns
   it, pick **Individual** (yourself).
3. **App details**:
   - App icon: any 1024 x 1024 image (the Model Hub icon is fine: `docs/icon-512.png` scaled up works).
   - App name: `Instahoor Studio` (TikTok doesn't allow "TikTok" in the name).
   - Category: **Photo & Video** (or the nearest).
   - Description: `Internal studio tool. Sends our creators' finished, AI-generated videos and photos to their own TikTok drafts so they can review, label and post them in the TikTok app.`
   - Terms of Service URL: `https://snowshuskies.github.io/influencer-pipeline/terms.html`
   - Privacy Policy URL: `https://snowshuskies.github.io/influencer-pipeline/privacy.html`
   - Platforms: tick **Web**, website URL `https://snowshuskies.github.io/influencer-pipeline/`
4. **Products** > **Add products**: add **Login Kit** and **Content Posting API**.
5. **Login Kit** > **Redirect URI** > Web: paste exactly
   `https://snowshuskies.github.io/influencer-pipeline/` (with the slash at the end).
6. **Content Posting API**: leave **Direct Post** off. Then **Verify domains / URL properties**
   (needed for photo posts):
   1. **Add** > **URL prefix** > paste
      `https://kzvkqrstxahhdygsxssn.supabase.co/storage/v1/object/public/media/`
   2. **Download** the small `.txt` file TikTok gives you.
   3. In the Model Hub: **Run** tab > **TikTok app** > **Photo posts: TikTok's verification file** >
      pick that file. The hub puts it in the right place.
   4. Back on TikTok, tap **Verify**.
7. **Scopes**: make sure `user.info.basic` and `video.upload` are listed (`video.publish` may show
   too; that's fine).
8. Copy the **Client key** and **Client secret** (on the app's page, under **Credentials** or
   **App details**). In the Model Hub: **Run** tab > **TikTok app** > paste both > **Save keys**.
   The secret is stored where only the pipeline can read it; it never shows in the hub again.
9. Try it before review, in **Sandbox** (switch at the top of the app page):
   1. **Create Sandbox**, then **Target users** > **Add account** and sign in with each model's TikTok.
   2. The sandbox has its own Client key and secret: save those in the hub (step 8) while testing.
   3. Connect one model (next section) and send one test post to her drafts.
10. **Submit for review** (button at the top of the app page). Use the same honest description.
    TikTok asks for a short screen recording: record the hub's Review tab approving a post, then
    TikTok opening it from the inbox. Review usually takes a few days. When it's approved, put the
    **production** Client key and secret in the hub (step 8) and connect each model again.

If TikTok refuses the app, nothing breaks: keep every model on **By hand**.

## Each model: connect her TikTok (2 minutes)

Warm her TikTok up by hand for 7 to 14 days first (her setup checklist has the steps).

1. Model Hub > **Models** > her > **TikTok** card > **Connect TikTok**.
2. TikTok opens. Log in as **her** (or pick her account) and tap **Authorize**.
3. You land back on her page: it says **connected as @her_name**.
4. Set **How posts reach her TikTok** to **Send to her TikTok drafts**.

## Day to day (you or your manager)

1. Approve in the **Review** tab as usual. The **Post on** buttons under each caption choose
   Instagram, TikTok or both.
2. At post time the post lands in her TikTok inbox. Open the TikTok app as her > **Inbox** > the
   notification (or Profile > **Drafts**) > **Next** > **More options** > switch on
   **AI-generated content** > **Post**.
3. The hub's **TikTok** tab shows what is waiting, and ticks it off by itself within the hour.

TikTok allows at most 5 drafts waiting per account per day, and about 15 posts a day per account.
The plan posts 1 or 2 a day, well under both.
