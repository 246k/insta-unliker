#!/usr/bin/env python3
"""Unlike Instagram posts via Meta's official Instagram API.

Endpoint (Meta changelog, 22 Apr 2026): POST and DELETE on
/{ig-user-id}/likes, with the `instagram_manage_engagement` permission.
DELETE unlikes a Feed post or Reel. Stories and private-account content
are not supported.

IMPORTANT - verify before a bulk run: Meta's changelog documents the
edge, but double-check the parameter name against the IG User likes
reference in Meta's docs before your first real run. This script sends
the media id as the `media_id` query parameter (see MEDIA_PARAM below).
Use --test-one first, then confirm in the Instagram app that the like
is actually gone before running the rest.

There is NO official endpoint that lists the posts you liked, so the
target list has to come from elsewhere. This script reads a CSV with a
`media_id` column (plus `author`, `permalink` for logging). The CSV for
@246kate's most recent 200 liked posts is unlike_targets.csv; the full
list is built separately by paginating the liked-posts history.

Auth: a long-lived user access token from Facebook Login, for a
Business/Creator account linked to a Facebook Page. Pass it via the
IG_ACCESS_TOKEN env var (never commit it). IG_USER_ID is the Instagram
user id the token belongs to.

Rate limit: 200 calls per user per hour. Default pace here is 150/hour
(24s between calls). The job is resumable: completed ids are recorded
in state.json, so re-running picks up where it stopped.

Usage:
  pip install -r requirements.txt
  export IG_ACCESS_TOKEN=... IG_USER_ID=...
  python unlike.py --targets unlike_targets.csv --test-one
  python unlike.py --targets unlike_targets.csv --dry-run
  python unlike.py --targets unlike_targets.csv
"""
import argparse
import csv
import json
import os
import sys
import time

import requests

# Parameter carrying the media id on the likes edge. If Meta's reference
# shows a different name, change this one constant.
MEDIA_PARAM = "media_id"

DEFAULT_HOST = "graph.facebook.com"
DEFAULT_VERSION = "v25.0"


def load_state(path):
    try:
        with open(path) as f:
            s = json.load(f)
        return set(s.get("done", [])), s.get("skipped", {}), s.get("failed", {})
    except FileNotFoundError:
        return set(), {}, {}


def save_state(path, done, skipped, failed):
    with open(path, "w") as f:
        json.dump(
            {"done": sorted(done), "skipped": skipped, "failed": failed},
            f,
            indent=2,
        )


def load_targets(path):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    targets = []
    for r in rows:
        mid = (r.get("media_id") or "").strip()
        if mid:
            targets.append(
                {
                    "media_id": mid,
                    "author": r.get("author", ""),
                    "permalink": r.get("permalink", ""),
                }
            )
    return targets


def unlike(session, host, version, ig_user_id, media_id):
    url = f"https://{host}/{version}/{ig_user_id}/likes"
    r = session.delete(url, params={MEDIA_PARAM: media_id}, timeout=30)
    return r


def main():
    ap = argparse.ArgumentParser(description="Unlike Instagram posts via the official API.")
    ap.add_argument("--targets", required=True, help="CSV with a media_id column")
    ap.add_argument("--state", default="state.json", help="Resume state file")
    ap.add_argument("--per-hour", type=int, default=150,
                    help="Max unlike calls per hour (limit is 200)")
    ap.add_argument("--max-per-run", type=int, default=0,
                    help="Stop after N unlikes (0 = no cap)")
    ap.add_argument("--dry-run", action="store_true",
                    help="List what would be unliked, call nothing")
    ap.add_argument("--test-one", action="store_true",
                    help="Unlike exactly one post, then stop")
    args = ap.parse_args()

    targets = load_targets(args.targets)
    done, skipped, failed = load_state(args.state)
    todo = [t for t in targets if t["media_id"] not in done
            and t["media_id"] not in skipped
            and t["media_id"] not in failed]
    print(f"{len(targets)} targets, {len(done)} already done, "
          f"{len(skipped)} skipped, {len(failed)} failed, "
          f"{len(todo)} remaining.")

    if args.dry_run:
        for t in todo[:10]:
            print(f"  would unlike {t['media_id']} (@{t['author']})")
        if len(todo) > 10:
            print(f"  ... and {len(todo) - 10} more")
        return 0

    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    ig_user_id = os.environ.get("IG_USER_ID", "").strip()
    host = os.environ.get("IG_API_HOST", DEFAULT_HOST).strip()
    version = os.environ.get("IG_API_VERSION", DEFAULT_VERSION).strip()
    if not token or not ig_user_id:
        print("Set IG_ACCESS_TOKEN and IG_USER_ID env vars first.", file=sys.stderr)
        return 1

    if args.test_one:
        todo = todo[:1]

    session = requests.Session()
    session.headers.update({"Authorization": f"Bearer {token}"})
    interval = 3600.0 / max(args.per_hour, 1)
    attempted = 0

    with open("results.jsonl", "a") as log:
        for t in todo:
            if args.max_per_run and attempted >= args.max_per_run:
                break
            mid = t["media_id"]
            try:
                r = unlike(session, host, version, ig_user_id, mid)
            except requests.RequestException as e:
                print(f"[{mid}] network error: {e} -- stopping")
                break
            attempted += 1
            entry = {"media_id": mid, "author": t["author"],
                     "status": r.status_code}
            try:
                body = r.json()
            except ValueError:
                body = {"raw": r.text[:200]}
            entry["response"] = body

            if r.status_code == 200 and body.get("success", True):
                done.add(mid)
                print(f"[{attempted}] unliked {mid} (@{t['author']})")
            elif r.status_code == 429:
                print(f"[{mid}] RATE LIMITED (429) -- stopping. "
                      f"Wait an hour and re-run to resume.")
                log.write(json.dumps(entry) + "\n")
                save_state(args.state, done, skipped, failed)
                return 2
            elif r.status_code in (401, 403):
                print(f"[{mid}] AUTH ERROR {r.status_code}: {body} -- stopping. "
                      f"Check the token and the instagram_manage_engagement "
                      f"permission.")
                log.write(json.dumps(entry) + "\n")
                save_state(args.state, done, skipped, failed)
                return 3
            else:
                # e.g. already unliked, private/deleted media: record and move on
                failed[mid] = {"status": r.status_code, "response": body}
                print(f"[{mid}] failed {r.status_code}: {body} -- recorded, moving on")
            log.write(json.dumps(entry) + "\n")
            log.flush()
            save_state(args.state, done, skipped, failed)
            if t is not todo[-1]:
                time.sleep(interval)

    print(f"Done this run: {attempted} attempted, {len(done)} total unliked, "
          f"{len(skipped)} skipped, {len(failed)} failed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
