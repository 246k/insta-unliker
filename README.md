# instagram-unlike

Unlike Instagram posts from accounts you don't follow, using Meta's
official Instagram API — no browser automation, no private-API libraries.

## How it works

Meta added an official like/unlike endpoint on 22 April 2026: `POST` and
`DELETE` on `/{ig-user-id}/likes`, with the `instagram_manage_engagement`
permission. `DELETE` unlikes a Feed post or Reel. Stories and
private-account content are not supported.

**Verified 2026-12-04:** the endpoint works — a test post was unliked
via the API and confirmed gone from the liked list. The correct IG user
id is `17841400759270608` for @246kate. (`38937309` is a legacy short
Instagram ID that the Graph API cannot load at all — every early test
failed because the DELETE was aimed at a node that doesn't exist.)

There is **no official endpoint that lists the posts you liked**, so the
target list comes from a CSV with a `media_id` column, built by
paginating the liked-posts history and filtering against the following
list.

## Targets: encrypted blob, never plaintext in the repo

The full like list is sensitive — it is every post you ever liked — so
it never lives in the repo as plaintext, not even in git history. The
repo holds only an encrypted blob, `targets.csv.age`.

Build the blob (once the full targets CSV exists locally as
`unlike_targets_all.csv`):

```bash
openssl enc -aes-256-cbc -salt -pbkdf2 -md sha256 \
  -in unlike_targets_all.csv -out targets.csv.age \
  -pass env:TARGETS_PASSPHRASE
```

Upload `targets.csv.age` to the repo root via the GitHub web UI
(Add file → Upload files). The passphrase itself is stored only as
the `TARGETS_PASSPHRASE` repo secret — never in the repo, never in
chat. Use the exact flags above on both ends; `-md sha256` pins the
key-derivation digest so encrypting on one machine and decrypting on
another always agrees.

How a run uses it: the workflow decrypts the blob to `targets.csv`,
runs the unliker, rewrites `targets.csv` to drop every row already in
`state.json` (done / skipped / failed), and commits `state.json` plus
the blob. The blob itself is only re-encrypted when at least 10% of
its rows were pruned in that run — otherwise it stays as-is and
`state.json` drives resume (the script skips done rows anyway). That
keeps the repo from growing by ~12 MB on every run. `targets.csv` is
gitignored and deleted from the runner at the end of the run, so
plaintext never reaches the repo. `results.jsonl` is a local run
artifact only and is not committed either — the Actions run log is
the audit trail.

Note: the old plaintext files (`unlike_targets.csv`, `test_target.csv`)
were removed from the repo, and the repo history was rewritten with
`git filter-repo` to purge them (plus the old `results.jsonl` and
`state.json`) from all past commits, so no like list survives in any
commit.

## The honest math

- Rate limit: **200 calls per user per hour**. This script defaults to
  **150/hour** to stay under it.
- 542 unlikes are already done (541 in the browser, 1 via the API).
  About 118,950 likes remain.
- 118,950 at 150/hour ≈ **790 hours ≈ 33 days** of continuous
  running. At the 200/hour ceiling it's ~25 days.
- "Everything" is therefore a multi-week background job, not an
  afternoon. The script is resumable (`state.json`), so it runs in
  chunks and picks up where it stopped.

## Prerequisites

1. A Meta developer app at developers.facebook.com, with the Instagram
   product added.
2. **Facebook Login** (not Instagram Login): the likes endpoint is on
   the Facebook Login path, so the Instagram account must be a
   Business/Creator account linked to a Facebook Page.
3. The `instagram_manage_engagement` permission granted to the app.
   For your own account in development mode, no App Review is needed;
   serving other users would require it. The token also carries
   `instagram_basic`.
4. A user access token: run the Facebook Login OAuth flow with the
   `instagram_manage_engagement` scope, exchange the code for a
   short-lived token, then exchange that for a long-lived token
   (60 days, refresh before it expires). Current token expires
   ~3 Feb 2027.

## Setup

```bash
pip install -r requirements.txt
cp .env.example .env   # then fill in your token and IG user id
# or: export IG_ACCESS_TOKEN=... IG_USER_ID=...
```

Never commit `.env` or a real token. `.env`, `state.json`,
`results.jsonl` and `targets.csv` are gitignored.

## Secrets

All in the repo: Settings → Secrets and variables → Actions.

| Secret | Value |
| --- | --- |
| `IG_ACCESS_TOKEN` | Long-lived user token (see Prerequisites). |
| `IG_USER_ID` | `17841400759270608` for @246kate. |
| `TARGETS_PASSPHRASE` | Passphrase for the `targets.csv.age` blob. |
| `MAIL_USERNAME` | Gmail address the milestone email is sent from. |
| `MAIL_PASSWORD` | Gmail **app password** for that address (Google Account → Security → 2-Step Verification → App passwords). A normal Gmail password does not work for SMTP. |
| `NOTIFY_EMAIL` | Where the milestone email goes: `katekraynak@gmail.com`. |

## Usage

Local runs need the plaintext targets file — decrypt the blob first:

```bash
openssl enc -d -aes-256-cbc -salt -pbkdf2 -md sha256 \
  -in targets.csv.age -out targets.csv -pass env:TARGETS_PASSPHRASE
```

```bash
# See what a run would do without calling anything.
python unlike.py --targets targets.csv --dry-run

# Run it, paced at 150/hour. Stop it any time with Ctrl-C;
# re-running resumes from state.json.
python unlike.py --targets targets.csv

# Cap a run, or slow it down further:
python unlike.py --targets targets.csv --max-per-run 100 --per-hour 100
```

Before the first bulk run, confirm the request shape against Meta's
IG User likes reference — the changelog documents the edge, and the
parameter carrying the media id is `media_id` in this script
(`MEDIA_PARAM` in `unlike.py`). If the reference shows a different
name, change that one constant.

## GitHub Actions (run it in the cloud)

`.github/workflows/unlike.yml` runs the script on a GitHub-hosted
runner. Runs are manual (`workflow_dispatch`) for now.

1. Add the six secrets above.
2. Make sure `targets.csv.age` is in the repo (see "Targets" above).
3. Go to Actions → "Unlike Instagram posts" → Run workflow.
4. Mode `run`, set `max-per-run` (default 100, ~40 minutes at
   150/hour). Each run commits `state.json` and the pruned
   `targets.csv.age` back to the repo, so the next run resumes where
   the last one stopped — re-running never repeats work. `dry-run`
   lists what a run would do without calling anything.

Notes:
- The token lasts 60 days. When a run starts failing with auth
  errors, generate a fresh long-lived token and update the secret.
- Once the flow is proven, a schedule can be added to the workflow
  (e.g. an hourly run) — or keep triggering it by hand.
- **The workflow file itself can only be updated via the GitHub web
  UI.** The connected GitHub App cannot write `.github/workflows/`
  files, so edits to `unlike.yml` (adding a schedule, changing modes)
  have to be pasted/uploaded at github.com, not pushed from here.

## Milestone email

When total unlikes reach **10,000** (541 done in the browser +
everything in `state.json` "done"), the workflow sends one email to
`NOTIFY_EMAIL` (subject "Instagram unlike: 10,000 done", with the
total and the date) and records `milestone_10000_emailed` in
`state.json`, so it is never sent twice. If the send fails, no marker
is recorded and the next run tries again. Sending uses Gmail SMTP
(`dawidd6/action-send-mail`), which is why `MAIL_USERNAME` and
`MAIL_PASSWORD` (app password) are needed.

## Files

- `unlike.py` — the unliker. Reads a targets CSV, calls
  `DELETE /{ig-user-id}/likes` per media id, paces itself, stops on
  rate limits (429) and auth errors, records everything in
  `state.json` / `results.jsonl` (local only).
- `targets.csv.age` — the encrypted targets blob (in the repo). The
  plaintext `targets.csv` / `unlike_targets_all.csv` are never in the
  repo.
- `.env.example`, `requirements.txt` (`requests` only).
