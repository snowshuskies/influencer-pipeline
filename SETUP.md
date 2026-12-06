# Setup: what Doc needs to do

About 60 to 90 minutes in total, all in a browser. Never paste a key into chat; keys only go into GitHub's **Secrets** page.

Keep a private note open while you go. You'll collect six values:
`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `IG_USER_ID`, `IG_ACCESS_TOKEN`.

## 1. Google AI Studio key (5 min)
1. Go to https://aistudio.google.com/apikey and click **Create API key**. Save it as `GEMINI_API_KEY`.
2. Turn on billing for that project: https://console.cloud.google.com/billing. Set a budget alert of $50/month.

## 2. Claude key (5 min)
1. Go to https://console.anthropic.com/ > **API keys** > **Create key**. Save it as `ANTHROPIC_API_KEY`.
2. Under **Billing**, add $10 of credit and set a monthly limit.

## 3. Supabase database (10 min)
1. Open https://supabase.com/dashboard. Your project there is paused: open it and click **Restore** (or create a new free project).
2. Go to **SQL Editor** > **New query**, paste all of `supabase/schema.sql`, and click **Run**.
3. Still in SQL Editor, run this with your own email:
   `insert into approvers (email) values ('your@email.com');`
4. **Project Settings > API**: save the Project URL as `SUPABASE_URL` and the **secret** (service_role) key as `SUPABASE_SERVICE_KEY`. Also note the **publishable** (anon) key for the approval page.

## 4. GitHub repo (5 min)
1. Create a new repository at https://github.com/new named `influencer-pipeline`. Leave it empty (no README).
   - **Public** is recommended: GitHub Actions and the approval page (GitHub Pages) are free with no limits. Keys stay hidden in Secrets either way, and no keys are in the code.
   - If you'd rather keep it **private**, that works too, but GitHub Pages needs a paid plan. Instead, drag the `docs` folder onto https://app.netlify.com/drop for a free page link.
2. Tell Claude the repo name. Claude will upload the code. (Or upload the zip yourself with **Add file > Upload files**.)

## 5. Add the secrets (5 min)
Repo > **Settings > Secrets and variables > Actions > New repository secret**. Add the four you have so far:
`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`.

## 6. Make her face (10 min, costs about $0.50)
1. Repo > **Actions** > **0 - Character board** > **Run workflow** (leave the box empty).
2. When it finishes, open `persona/board/candidates/` in the repo and look at the 4 faces.
3. Run the workflow again and type the number of the face you like. It builds her full board at `persona/board/board.jpg`.
4. Model Hub > Models > her > **Her background and portfolio** > **Make her background and portfolio** (or Actions > **1 - Background and portfolio**). About $3 in Gemini (half-price batch) (the run stops at $6 unless you set a budget), 20 to 40 minutes. Download the zip from the same page and unzip it into `C:\Instahoor\Portfolios`.
4. If you don't like any of them, just run step 1 again.

## 7. Approval page (5 min)
1. Repo > **Settings > Pages** > Source: **Deploy from a branch**, branch `main`, folder `/docs` > **Save**. You get a link like `https://YOURNAME.github.io/influencer-pipeline/`.
2. In Supabase > **Authentication > URL Configuration**, add that link under **Redirect URLs**.
3. Open the link in Safari on your iPhone, tap **Share > Add to Home Screen**. It opens as **Model Hub**: review, TikTok queue, models, run buttons, stats and a setup checklist per model. On Windows, open the same link in Edge and choose **Install this site as an app**. The project URL and publishable key are built in; just sign in with your email.

## 8. Instagram (20 to 30 min)
1. Create her account: https://www.instagram.com/accounts/emailsignup/. Use the bio from `persona/mara.yaml` (it says she's AI-generated).
2. Switch it to a **Creator** account: Settings > Account type and tools > Switch to professional account.
3. Go to https://developers.facebook.com/apps/ > **Create app** > use case **Manage messaging & content on Instagram**.
4. In the app: **Instagram > API setup with Instagram login** > **Add account** and log in as her. (If asked, accept the tester invite in Instagram under Settings > Website permissions > Apps and websites.)
5. Click **Generate token** for her account and paste it in the hub (Models > Mara > Connect Instagram > Check and save). The hub checks the token with Instagram and fills in her user ID. Keep the app in Development mode; no App Review is needed for your own accounts.
6. Add both as repo secrets (step 5). The pipeline renews the token by itself every Monday.

## 9. TikTok (5 min, plus 30 min once for the TikTok app)
1. Create her account: https://www.tiktok.com/signup and use the same bio. Warm it up by hand for 7 to 14 days.
2. Simplest: each day, open the Model Hub's **TikTok** tab, download the post, upload it in the TikTok app with **AI-generated content** switched on, then tap **Posted on TikTok**.
3. Less work: set up the TikTok app once and connect her, so posts land in her TikTok drafts by themselves. Screen-by-screen steps: [docs/TIKTOK.md](docs/TIKTOK.md).

## 10. Start
1. Repo > **Actions** > **Load the 30-day calendar** > Run workflow, with the start date (for example `2026-12-01`).
2. Repo > **Actions** > **2 - Make images and videos** > Run workflow, to make the first two days now instead of waiting for tomorrow.
3. Open the approval page and approve. Approved posts go out at their scheduled time.

For the first month, approve every post. When about 9 in 10 need no edits, turn on **Autopilot** in the approval page's Settings.

## Adding more models
1. Run the database update once: paste everything from `-- Several models` to the end of `supabase/schema.sql` into Supabase > SQL Editor and press **Run**.
2. In Model Hub: **Models > Add a model**. Describe her; Claude drafts her profile. Then pick her face, build her board, and make her background and portfolio in the same wizard.
3. Create her Instagram and TikTok by hand (new email and phone number each), warm them up for 7 to 14 days, then paste her Instagram user ID and token in her page's **Connect Instagram** box.
4. Switch **Model on**, run **Plan next week** for her, and approve her posts like Mara's.
Add new models at least a week apart, and never have your models follow or like each other in bulk.
