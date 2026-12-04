# Review of `claude-console-script.js`

Reviewed 2026-12-04 by Muse, against the script as pasted by Kate.
The script itself is saved verbatim in `claude-console-script.js`.

## Verdict

Solid. It uses the right private web endpoints, filters correctly, and is
safe to run in your own browser console: every request goes to
`instagram.com` only — nothing exfiltrates cookies, tokens or data to a
third party. Run the dry run first, as it defaults to.

## How it works

1. Loads who you follow via `GET /api/v1/friendships/{id}/following/`
   (paginated, 200 per page).
2. Scans your liked posts via `GET /api/v1/feed/liked/` (paginated),
   keeping posts whose author is not you and not in your following set
   (plus a `KEEP_USERNAMES` allowlist).
3. Unlikes with `POST /api/v1/web/likes/{mediaId}/unlike/`
   (falls back to `/web/likes/{mediaId}/unlike/` on 404), 20–45s apart.

## Things to know

- **Scan cap:** `MAX_LIKED_PAGES = 50` limits each run's scan. That's
  fine for repeated runs — unliked posts drop off the liked feed, so
  each re-run picks up where the last one left off.
- **Pace:** 150 unlikes at 20–45s apart is ~80 minutes per run. The
  recent-200 scope is a couple of runs; all ~119k liked posts is not
  realistic at this pace.
- **Don't race the browser batches:** Muse's browser batch 1 is
  unliking the first 50 of the same list right now. Wait for it to
  finish before running this, or the script may hit a post the browser
  already unliked and stop early on the error.
- **No resume within a run:** if a fetch fails mid-scan (e.g. a 429
  while loading the following list), the script throws and the scan is
  lost — just re-run it; the dry run rebuilds the list.
- **Undocumented endpoints:** these are Instagram's private web
  endpoints, so they can change or start requiring extra headers
  without warning. If a run suddenly fails on every request, that is
  the likely cause, not your account.
