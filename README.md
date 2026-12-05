# instagram-unlike

Unlike Instagram posts from accounts you don't follow, using Meta's
official Instagram API — no browser automation, no private-API libraries.

## How it works

Meta added an official like/unlike endpoint on 22 April 2026: `POST` and
`DELETE` on `/{ig-user-id}/likes`, with the `instagram_manage_engagement`
permission. `DELETE` unlikes a Feed post or Reel. Stories and
private-account content are not supported.

There is **no official endpoint that lists the posts you liked**, so the
target list comes from a CSV with a `media_id` column. For @246kate the
first 200 recently liked posts were pulled and filtered against the
following list: 199 of them are from accounts she doesn't follow
(`unlike_targets.csv`). The full list (Instagram reports ~119,493 liked
posts) is being built the same way, in pages.

## The honest math

- Rate limit: **200 calls per user per hour**. This script defaults to
  **150/hour** to stay under it.
- 119,493 likes at 150/hour ≈ **800 hours ≈ 33 days** of continuous
  running. At the 200/hour ceiling it's ~25 days.
- "Everything" is therefore a multi-week background job, not an
  afternoon. The script is resumable (`state.json`), so you run it in
  chunks — e.g. a few hundred a day — and it picks up where it stopped.
- The browser batches are the faster path for the most recent 200; this
  app is the path for the long tail.

## Prerequisites

1. A Meta developer app at developers.facebook.com, with the Instagram
   product added.
2. **Facebook Login** (not Instagram Login): the likes endpoint is on
   the Facebook Login path, so the Instagram account must be a
   Business/Creator account linked to a Facebook Page.
3. The `instagram_manage_engagement` permission granted to the app.
   For your own account in development mode, no App Review is needed;
   serving other users would require it.
4. A user access token: run the Facebook Login OAuth flow with the
   `instagram_manage_engagement` scope, exchange the code for a
   short-lived token, then exchange that for a long-lived token
   (60 days, refresh before it expires).

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in your token and IG user id
# or: export IG_ACCESS_TOKEN=... IG_USER_ID=...
```

Never commit `.env` or a real token. `.env`, `state.json` and
`results.jsonl` are gitignored.

## Usage

```bash
# 1. Verify the endpoint works for you: unlike exactly one post,
#    then check in the Instagram app that the like is actually gone.
python unlike.py --targets unlike_targets.csv --test-one

# 2. See what a run would do without calling anything.
python unlike.py --targets unlike_targets.csv --dry-run

# 3. Run it, paced at 150/hour. Stop it any time with Ctrl-C;
#    re-running resumes from state.json.
python unlike.py --targets unlike_targets.csv

# Cap a run, or slow it down further:
python unlike.py --targets unlike_targets.csv --max-per-run 100 --per-hour 100
```

Before the first bulk run, confirm the request shape against Meta's
IG User likes reference — the changelog documents the edge, and the
parameter carrying the media id is `media_id` in this script
(`MEDIA_PARAM` in `unlike.py`). If the reference shows a different
name, change that one constant.

## GitHub Actions (run it in the cloud)

`.github/workflows/unlike.yml` runs the script on a GitHub-hosted
runner. No cron is configured yet — runs are manual on purpose until
the endpoint is verified.

1. Add two repo secrets (Settings → Secrets and variables → Actions):
   - `IG_ACCESS_TOKEN` — the long-lived user token (see Prerequisites).
   - `IG_USER_ID` — `17841400759270608` for @246kate. (Note: `38937309` is a legacy short Instagram ID that the Graph API cannot load — the 17-digit ID is the one the API expects. Verified 2026-12-04: GET /17841400759270608 returns username 246kate.)
2. Go to Actions → "Unlike Instagram posts" → Run workflow.
3. First run: leave mode on `test-one`. It unlikes exactly one post
   from `test_target.csv` (a single still-liked post by an account
   Kate doesn't follow — the 199 in `unlike_targets.csv` were already
   unliked in the browser, so they are not used for the test). Then
   check in the Instagram app that the like is actually gone.
4. Real runs: mode `run`, pick the targets CSV, set `max-per-run`
   (default 100, ~40 minutes at 150/hour). Each run commits
   `state.json` and `results.jsonl` back to the repo, so the next run
   resumes where the last one stopped — re-running never repeats work.
   `dry-run` lists what a run would do without calling anything.

Notes:
- The token lasts 60 days. When a run starts failing with auth
  errors, generate a fresh long-lived token and update the secret.
- Once `test-one` passes, a schedule can be added to the workflow
  (e.g. a daily run with `max-per-run: 100`) — or keep triggering it
  by hand.
- Before a real bulk run, replace `unlike_targets.csv` with the full
  targets list (all liked posts filtered against the following list);
  the 199 in the file now are already done.

## Files

- `unlike.py` — the unliker. Reads a targets CSV, calls
  `DELETE /{ig-user-id}/likes` per media id, paces itself, stops on
  rate limits (429) and auth errors, records everything in
  `state.json` / `results.jsonl`.
- `unlike_targets.csv` — the first 199 targets (most recent 200 liked
  posts minus the 1 from an account she follows).
- `test_target.csv` — one still-liked post, used only by the
  Actions `test-one` run.
- `.env.example`, `requirements.txt` (`requests` only).
