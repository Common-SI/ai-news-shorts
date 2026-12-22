"""Study what's going viral in the niche right now, and how our own videos performed.

1. Niche references: the most-viewed AI/tech Shorts of the past 7 days (YouTube Data API search, needs
   the YT_API_KEY secret). Claude studies their hooks and title patterns — never copies them.
2. Our own results: views/likes/comments of our recent uploads, so Claude can lean into the formats that work.

Results are cached once per day in data/viral_refs.json to stay well inside the free API quota.
"""
import datetime as dt
import json
import os

import requests

from . import ROOT, log

CACHE = ROOT / "data" / "viral_refs.json"
API = "https://www.googleapis.com/youtube/v3"


def _search(key, query, after):
    r = requests.get(f"{API}/search", timeout=20, params={
        "key": key, "part": "id", "q": query, "type": "video", "videoDuration": "short",
        "order": "viewCount", "publishedAfter": after, "maxResults": 15, "relevanceLanguage": "en",
        "regionCode": "US"})
    r.raise_for_status()
    return [i["id"]["videoId"] for i in r.json().get("items", [])]


def _stats(key, ids):
    out = []
    for i in range(0, len(ids), 50):
        r = requests.get(f"{API}/videos", timeout=20, params={
            "key": key, "part": "snippet,statistics,contentDetails", "id": ",".join(ids[i:i + 50])})
        r.raise_for_status()
        out += r.json().get("items", [])
    return out


def niche_references(cfg, top=12):
    key = os.environ.get("YT_API_KEY")
    if not key:
        return []
    today = dt.date.today().isoformat()
    try:
        cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    except Exception:
        cache = {}
    if cache.get("date") == today and cache.get("niche"):
        return cache["niche"]
    try:
        after = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
        ids = []
        for q in cfg.get("viral_refs", {}).get("queries", ["AI news", "new AI tool", "tech news"]):
            ids += [i for i in _search(key, q, after) if i not in ids]
        refs = []
        for v in _stats(key, ids):
            s, sn = v.get("statistics", {}), v["snippet"]
            views = int(s.get("viewCount", 0))
            likes, comments = int(s.get("likeCount", 0)), int(s.get("commentCount", 0))
            hours = max((dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(
                sn["publishedAt"].replace("Z", "+00:00"))).total_seconds() / 3600, 1)
            refs.append({"title": sn["title"], "channel": sn["channelTitle"], "views": views,
                         "views_per_hour": round(views / hours), "like_rate": round(likes / views, 4) if views else 0,
                         "comment_rate": round(comments / views, 5) if views else 0,
                         "hook_hint": (sn.get("description") or "")[:140],
                         "tags": sn.get("tags", [])[:8], "url": f"https://youtube.com/shorts/{v['id']}"})
        refs.sort(key=lambda r: r["views_per_hour"], reverse=True)
        refs = refs[:top]
        cache.update({"date": today, "niche": refs})
        CACHE.write_text(json.dumps(cache, indent=1))
        log(f"viral refs: {len(refs)} (top: {refs[0]['title'][:60] if refs else '-'})")
        return refs
    except Exception as e:
        log(f"viral refs skipped: {e}")
        return cache.get("niche", [])


def own_performance(history, limit=30):
    """Stats for our own recent YouTube uploads (IDs are saved by the publish step)."""
    key = os.environ.get("YT_API_KEY")
    vids = [h for h in history if h.get("youtube_id")][-limit:]
    if not key or not vids:
        return []
    try:
        stats = {v["id"]: v.get("statistics", {}) for v in _stats(key, [h["youtube_id"] for h in vids])}
        out = []
        for h in vids:
            s = stats.get(h["youtube_id"], {})
            views = int(s.get("viewCount", 0))
            out.append({"topic": h["topic"], "format": h.get("format"), "title": h.get("title"),
                        "views": views, "likes": int(s.get("likeCount", 0)),
                        "comments": int(s.get("commentCount", 0))})
        return sorted(out, key=lambda x: x["views"], reverse=True)
    except Exception as e:
        log(f"own stats skipped: {e}")
        return []


def summary_for_prompt(niche, own):
    parts = []
    if niche:
        parts.append("WHAT'S GOING VIRAL IN THIS NICHE THIS WEEK (study the hook and title patterns; never copy "
                     "titles or claim their stories as yours):\n" + "\n".join(
                         f"- \"{r['title']}\" — {r['views']:,} views ({r['views_per_hour']:,}/h), "
                         f"likes {r['like_rate']:.1%}, comments {r['comment_rate']:.2%}" for r in niche))
    if own:
        parts.append("OUR OWN RECENT RESULTS (best first — lean into what works, drop what doesn't):\n" + "\n".join(
            f"- [{o['format']}] \"{o['title']}\" — {o['views']:,} views, {o['likes']} likes, {o['comments']} comments"
            for o in own[:15]))
    return "\n\n".join(parts)
