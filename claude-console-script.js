/*
  Instagram: unlike posts from accounts you don't follow
  -------------------------------------------------------
  HOW TO RUN (desktop browser, Chrome/Edge/Firefox/Safari):
    1. Log in at https://www.instagram.com
    2. Open the developer console (Cmd+Option+J on Mac, Ctrl+Shift+J on Windows)
    3. Paste this whole file and press Enter.
    4. First run is a DRY RUN: it only lists what it would unlike.
       To actually unlike, change DRY_RUN to false below and run again.

  NOTES:
    - Uses Instagram's private web endpoints (the same ones the site uses).
      They are undocumented and can change without warning.
    - Instagram limits automated activity. Defaults are slow on purpose.
      If you get rate limited (HTTP 429 or "Please wait a few minutes"),
      the script stops. Wait a day and run again.
    - Posts liked from your own account are never touched.
*/

(async () => {
  // ===== SETTINGS =====
  const DRY_RUN = true;            // true = preview only, false = actually unlike
  const MAX_UNLIKES_PER_RUN = 150; // keep this modest; run again tomorrow for more
  const MIN_DELAY_SEC = 20;        // random pause between unlikes (min)
  const MAX_DELAY_SEC = 45;        // random pause between unlikes (max)
  const MAX_LIKED_PAGES = 50;      // how many pages of your liked feed to scan
  const KEEP_USERNAMES = [];       // accounts to never unlike, e.g. ["natgeo", "nasa"]
  // ====================

  const APP_ID = "936619743392459";
  const cookie = (name) =>
    (document.cookie.match(new RegExp("(?:^|; )" + name + "=([^;]*)")) || [])[1];
  const csrf = cookie("csrftoken");
  const myId = cookie("ds_user_id");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const rand = (a, b) => Math.floor((a + Math.random() * (b - a)) * 1000);

  if (!csrf || !myId) {
    console.error("Not logged in (missing cookies). Log in at instagram.com and try again.");
    return;
  }

  const headers = {
    "X-CSRFToken": csrf,
    "X-IG-App-ID": APP_ID,
    "X-Requested-With": "XMLHttpRequest",
  };

  async function getJSON(url) {
    const res = await fetch(url, { headers, credentials: "include" });
    if (res.status === 429) throw new Error("RATE_LIMITED");
    if (!res.ok) throw new Error("HTTP " + res.status + " for " + url);
    return res.json();
  }

  // 1) Who you follow
  console.log("Loading the accounts you follow...");
  const following = new Set();
  let maxId = "";
  do {
    const url =
      `https://www.instagram.com/api/v1/friendships/${myId}/following/?count=200` +
      (maxId ? `&max_id=${encodeURIComponent(maxId)}` : "");
    const data = await getJSON(url);
    (data.users || []).forEach((u) => following.add(String(u.pk || u.pk_id || u.id)));
    maxId = data.next_max_id || "";
    await sleep(rand(1, 2.5));
  } while (maxId);
  console.log(`You follow ${following.size} accounts.`);

  const keep = new Set(KEEP_USERNAMES.map((u) => u.toLowerCase()));

  // 2) Your liked posts
  console.log("Scanning your liked posts...");
  const toUnlike = [];
  let likedMax = "";
  let pages = 0;
  let scanned = 0;
  do {
    const url =
      "https://www.instagram.com/api/v1/feed/liked/" +
      (likedMax ? `?max_id=${encodeURIComponent(likedMax)}` : "");
    const data = await getJSON(url);
    for (const item of data.items || []) {
      scanned++;
      const owner = item.user || item.owner || {};
      const ownerId = String(owner.pk || owner.pk_id || owner.id || "");
      const username = (owner.username || "").toLowerCase();
      if (!ownerId || ownerId === myId) continue;
      if (following.has(ownerId) || keep.has(username)) continue;
      toUnlike.push({
        mediaId: String(item.pk || String(item.id).split("_")[0]),
        username: owner.username,
        url: item.code ? `https://www.instagram.com/p/${item.code}/` : "",
      });
    }
    likedMax = data.more_available ? data.next_max_id : "";
    pages++;
    await sleep(rand(1.5, 3));
  } while (likedMax && pages < MAX_LIKED_PAGES);

  console.log(`Scanned ${scanned} liked posts. ${toUnlike.length} are from accounts you don't follow.`);
  console.table(toUnlike.map(({ username, url }) => ({ username, url })));

  if (DRY_RUN) {
    console.log("DRY RUN: nothing was unliked. Set DRY_RUN = false and run again to unlike.");
    window.__igUnlikeList = toUnlike;
    return;
  }

  // 3) Unlike, slowly
  async function unlike(mediaId) {
    const endpoints = [
      `https://www.instagram.com/api/v1/web/likes/${mediaId}/unlike/`,
      `https://www.instagram.com/web/likes/${mediaId}/unlike/`,
    ];
    for (const ep of endpoints) {
      const res = await fetch(ep, { method: "POST", headers, credentials: "include" });
      if (res.status === 429) throw new Error("RATE_LIMITED");
      if (res.ok) {
        const body = await res.json().catch(() => ({}));
        if (body.status === "fail") throw new Error(body.message || "Instagram refused the request");
        return true;
      }
      if (res.status !== 404) throw new Error("HTTP " + res.status);
    }
    return false;
  }

  const batch = toUnlike.slice(0, MAX_UNLIKES_PER_RUN);
  let done = 0;
  for (const p of batch) {
    try {
      const ok = await unlike(p.mediaId);
      done += ok ? 1 : 0;
      console.log(`${ok ? "Unliked" : "Skipped"} ${done}/${batch.length}: @${p.username} ${p.url}`);
    } catch (e) {
      console.warn(`Stopped at @${p.username}: ${e.message}`);
      console.warn("Instagram is likely limiting you. Wait a day, then run again.");
      break;
    }
    await sleep(rand(MIN_DELAY_SEC, MAX_DELAY_SEC));
  }
  console.log(`Finished. Unliked ${done} posts this run.` +
    (toUnlike.length > batch.length ? ` ${toUnlike.length - batch.length} remain; run again tomorrow.` : ""));
})();
