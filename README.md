# AI • Tech • Education News Bot

This bot runs a faceless **AI, tech and education news** channel. It's set up for **2 Shorts a day with a free AI voice, on a $6/month budget**. You can turn on a 3rd daily Short and a weekly ~7-minute recap later. Each video shares fresh news, teaches one thing, walks through a real-world example and makes a comparison. You approve each one from your phone, and it posts to **YouTube** (Shorts and long-form) and **Instagram Reels**.

```
 2× daily (≈6 AM and 4 PM PT)  · optional Saturday recap
   │
   ├─ 1. News ────── TechCrunch · The Verge · Ars Technica · MIT Tech Review · EdSurge
   │                 + Google News searches · Reddit · Hacker News · Google Trends  (last 36 h only)
   ├─ 1b. Learn ──── studies this week's most-viewed AI/tech Shorts (views/hour, like and comment
   │                 rates) and our own videos' results, so picks and hooks follow what's working
   ├─ 2. Pick ────── Claude picks the story most likely to get views and a format for it,
   │                 rotating formats so the channel never looks template-made:
   │                 news_flash · versus · real_world · how_it_works · myth_vs_fact · before_after
   ├─ 3. Research ── reads the actual article + Wikipedia background
   ├─ 4. Script ──── energetic but realistic, with a hook, a real-world scenario,
   │                 a comparison card, a comment question and a follow CTA
   ├─ 5. Fact-check ─ a second Claude pass removes unsupported claims and hype
   ├─ 6. Voice ───── ElevenLabs (word timestamps) → falls back to free Edge TTS
   ├─ 7. Footage ─── Pexels stock clips, one per beat (portrait for Shorts, landscape for the recap)
   ├─ 8. Render ──── headline banner · yellow comparison cards · word-highlight captions · music
   │                 recap also gets chapters + a clickable thumbnail
   └─ 9. Review ──── GitHub issue on your phone → comment /approve → posts → links come back
```

### Example of what a Short looks like
> **[AI NEWS: TUTORS]** *(red banner, whole video)*
> 🎙️ "Your next teacher might never sleep." — 🟨 **AI TUTORS ARE HERE**
> 🎙️ "Imagine you're a nursing student stuck at midnight before an exam…" — 🟨 **OLD: WAIT FOR CLASS → NEW: ASK NOW**
> 🎙️ "Would you trust an AI to grade your homework? Yes or no?"
> 🎙️ "Follow for daily AI & tech news."

---

## Setup (about 1 hour, done once, on a laptop)

### 1. Make the GitHub repo
1. Create a **private** repo on github.com, for example `ai-news-shorts`.
2. Upload every file from this folder, including the hidden `.github/` folder.
3. Go to **Settings → Actions → General → Workflow permissions** and choose **Read and write**.
4. Install the **GitHub mobile app** and turn on notifications. That's where you'll review videos.

### 2. Get the content API keys
| Secret name | Where to get it |
|---|---|
| *(Claude)* | **Keyless (recommended):** Console → Workload identity rule for `Common-SI/ai-news-shorts`, then add **secrets** `ANTHROPIC_ORGANIZATION_ID` and `ANTHROPIC_SERVICE_ACCOUNT_ID` (secrets are hidden in public logs). *Or* add an `ANTHROPIC_API_KEY` secret. |
| `PIXABAY_API_KEY` | pixabay.com → sign up → open pixabay.com/api/docs, your key is shown there (free, commercial use OK). *(Or `PEXELS_API_KEY` if you have one.)* |
| `ELEVENLABS_API_KEY` | **Skip for now.** The bot uses a free voice. Add it later together with `voice.provider: elevenlabs` |
| `YT_API_KEY` | Google Cloud (same project as step 3) → Credentials → **Create API key**, restricted to YouTube Data API v3. Turns on "learn from viral videos" |

Add each one under **repo → Settings → Secrets and variables → Actions → New repository secret**.

### 3. Connect YouTube
1. In console.cloud.google.com, create a project and enable **YouTube Data API v3**.
2. Under **OAuth consent screen**, choose External, add your own email as a test user, then click **Publish app** to switch it to *In production*. ⚠️ If the app stays in *Testing*, the refresh token expires after 7 days.
3. Go to **Credentials → Create OAuth client ID → Desktop app** and download the JSON file.
4. On your laptop, run:
   ```
   pip install google-auth-oauthlib
   python tools/get_youtube_token.py client_secret_XXXX.json
   ```
   Save the printed `YT_CLIENT_ID`, `YT_CLIENT_SECRET` and `YT_REFRESH_TOKEN` as secrets.
5. **Important:** YouTube locks uploads from unverified API projects to **private** until the project passes a compliance audit. Submit the *YouTube API Services – Audit and Quota Extension Form* on day one. Until it's approved, set `youtube.privacy: private` in `config.yaml` and flip each video to Public in the YouTube Studio app.
6. In YouTube Studio, **verify your phone number** so the weekly video's custom thumbnail can upload.

### 4. Connect Instagram
1. In the Instagram app, switch your account to **Professional** (Creator or Business) and link it to a **Facebook Page**.
2. At developers.facebook.com, create an app of type **Business** and add the **Instagram** product, using *Facebook Login for Business*.
3. In business.facebook.com → **Settings → Users → System users**, add an Admin system user. Assign it your Page, your Instagram account and the app.
4. Click **Generate token** for that system user. Set expiry to **Never** and grant: `instagram_basic`, `instagram_content_publish`, `pages_show_list`, `pages_read_engagement`, `business_management`. Save it as `IG_ACCESS_TOKEN`.
5. To find `IG_USER_ID`, open Graph API Explorer and run `GET me/accounts?fields=instagram_business_account`. Copy the `instagram_business_account.id` value.

### 5. Test it
1. Open **Actions → Check setup → Run workflow**. Each service should show ✅.
2. Open **Actions → Generate video → Run workflow** with format `short`.
3. After about 10 minutes, a **🎬 Review** issue appears. Watch the video, then comment `/approve`.

The first weekly recap runs on the Saturday after you have at least 3 Shorts.

---

## Daily use (from your phone)
- `/approve`: post (Shorts → YouTube + Instagram; weekly recap → YouTube)
- `/approve youtube` or `/approve instagram`: post to one only
- `/reject`: delete the video
- **Want a specific story?** Go to **Actions → Generate video → Run workflow**, then type the topic.
- **Want less effort?** Set `review.auto_approve_after_hours: 6` in `config.yaml`. Anything you haven't answered in 6 hours then posts by itself. You still get a window to `/reject`.

## What the bot learned from viral Shorts (built into every script)
- **Hook in under 3 seconds**, max 10 words, with the payoff shown in an on-screen card in the very first frame. Claude writes 3 hooks and keeps the strongest; the other two show in the review issue so you can swap one in.
- **35 seconds by default.** Shorter Shorts get watched to the end and replayed more often, and those are the signals YouTube rewards.
- **Core news inside 8 seconds**: no intro, no "hey guys".
- **Last line loops back to the hook** so the video replays naturally, and it never sends viewers away from the video.
- **Titles start with the searched keyword** (ChatGPT, AI tutor…). Descriptions repeat it. Tags mix exact names with broad terms. Hashtags lead with #Shorts. Instagram gets 8–12 broad and specific hashtags.
- **Pinned comment**: each review issue includes one ready to paste.
- **Every day** it re-checks the top AI/tech Shorts of the week and your own view counts, then leans toward whatever is working.

## Growth playbook (built into the scripts, plus what you can add)
- **Consistency beats virality.** 3 Shorts a day plus 1 long video a week, every day. The long video is what turns viewers into subscribers and earns real ad money.
- **The comment question** near the end of every Short drives comments, and comments drive reach. Reply to the first few comments on each video.
- **Pin a comment** on the weekly video linking your best Short (the API can't do this; it takes 10 seconds in the YouTube app).
- **Check YouTube Studio weekly.** See which `format` gets the best "viewed vs swiped away" rate. Then delete weak formats from `config.yaml → formats` or add your own.
- **Later:** add affiliate links to AI tools you mention (edit `youtube_description` in `bot/brain.py`). These often earn more than ads in this niche.

## Customize (`config.yaml`)
- **Schedule:** edit the `cron` lines in `.github/workflows/generate.yml` (UTC). Want 4 a day? Add a line.
- **Sources:** add or remove RSS feeds and Google News searches under `trends`.
- **Tone:** edit `content.style`. **Formats:** edit or add entries under `formats`.
- **Voice:** set `voice.elevenlabs_voice_id` to an energetic voice from your ElevenLabs Voice Library.
- **Music:** drop royalty-free `.mp3` files into `assets/music/` (YouTube Audio Library is a good source).
- **Font:** drop a bold `.ttf` (for example Montserrat ExtraBold) into `assets/fonts/` and set `captions.font` to its name.

## 💰 Budget guard (on by default: $6/month)
- Every Claude call's real token count is priced and added to `data/spend.json`.
- At **80%** of the budget you get a **⚠️ Budget alert** issue on your phone.
- At **100%** you get a **⛔ Budget reached** issue and the bot **pauses until the 1st of next month**.
- Change it in `config.yaml → budget.monthly_usd`.
- **Also set a hard cap:** in console.anthropic.com go to **Settings → Limits** and set a monthly spend limit of about $8. That way you can never be charged more, even if something goes wrong.

Typical cost: about **$0.07 per Short** (Claude Haiku picks the story, Sonnet writes and fact-checks it), so roughly **$4–5/month** at 2 a day.

## Monthly cost (approximate)
- **Claude API:** about 4 calls per Short and a few for the weekly video. Usually under $10 a month at 3 a day; watch usage in the Anthropic console.
- **ElevenLabs:** 3 Shorts a day plus a weekly recap is about **100k characters a month**. Check which plan covers that, or set `voice.provider: edge` for a free voice.
- **Pexels:** free.
- **GitHub Actions:** about 1,000–1,500 of the 2,000 free minutes a private repo gets each month.

## Keep the channel healthy
- Review before posting. YouTube demonetizes generic, repetitive, template-style channels. The rotating formats, real articles and your review are what keep this channel original.
- The bot skips tragedies, politics, medical/financial advice, minors and rumors. You can add more under `content.banned_topics`.
- Every description lists its sources and credits Pexels.

## Files
```
generate.py            make one video (--format short|long, --topic "...")
publish.py             post a folder to YouTube/Instagram
bot/trends.py          RSS, Google News, Reddit, HN, Google Trends + article/Wikipedia grounding
bot/brain.py           Claude: pick story + format, write script, fact-check, weekly recap
bot/voice.py           ElevenLabs / Edge TTS with word timings
bot/footage.py         Pexels clip search (portrait/landscape)
bot/captions.py        banner, comparison cards, word-highlight captions
bot/render.py          ffmpeg assembly + thumbnail
bot/youtube.py         YouTube upload (+ thumbnail)
bot/instagram.py       Instagram Reels resumable upload
tools/                 review issue, approval handler, auto-approve, token helper, setup checker
tests/                 offline render test for both formats (no keys needed)
```
