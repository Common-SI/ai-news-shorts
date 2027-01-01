"""Collect fresh AI / tech / education news candidates from free, keyless sources."""
import datetime as dt
import email.utils
import html
import re
import urllib.parse
import xml.etree.ElementTree as ET

import requests

from . import log

UA = {"User-Agent": "Mozilla/5.0 (compatible; tech-news-shorts-bot/2.0)"}
TIMEOUT = 20


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _clean(text, n=500):
    text = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    return re.sub(r"\s+", " ", text).strip()[:n]


def _age_hours(pub):
    try:
        t = email.utils.parsedate_to_datetime(pub)
        if t.tzinfo is None:
            t = t.replace(tzinfo=dt.timezone.utc)
        return (dt.datetime.now(dt.timezone.utc) - t).total_seconds() / 3600
    except Exception:
        return None


def rss(url, source, max_age_hours=36, limit=25):
    r = requests.get(url, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    root = ET.fromstring(r.content)
    out = []
    items = list(root.iter("item")) or [e for e in root.iter() if _local(e.tag) == "entry"]  # RSS or Atom
    for it in items[:limit]:
        f = {_local(c.tag): c for c in it}
        title = _clean(f["title"].text if "title" in f else "", 300)
        link = (f["link"].text or f["link"].get("href", "")) if "link" in f else ""
        pub = next((f[k].text for k in ("pubDate", "published", "updated", "date") if k in f), None)
        desc = next((f[k].text for k in ("description", "summary", "content") if k in f), "")
        age = _age_hours(pub) if pub else None
        if age is not None and age > max_age_hours:
            continue
        out.append({"source": source, "title": title, "signal": f"{age:.0f}h old" if age is not None else "recent",
                    "context": [_clean(desc)] if desc else [], "urls": [link] if link else []})
    return out


def google_news(query, max_age_hours=36):
    import time
    time.sleep(2)  # Google News rate-limits bursts from cloud servers
    q = urllib.parse.quote(f"{query} when:2d")
    return rss(f"https://news.google.com/rss/search?q={q}&hl=en-US&gl=US&ceid=US:en",
               f"google_news:{query}", max_age_hours, limit=10)


def google_trends(geo="US"):
    r = requests.get(f"https://trends.google.com/trending/rss?geo={geo}", headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    out = []
    for item in ET.fromstring(r.content).iter("item"):
        traffic, ctx, urls = None, [], []
        for ch in item:
            name = _local(ch.tag)
            if name == "approx_traffic":
                traffic = ch.text
            elif name == "news_item":
                d = {_local(c.tag): (c.text or "") for c in ch}
                ctx.append(_clean(d.get("news_item_title")) + " — " + _clean(d.get("news_item_snippet")))
                if d.get("news_item_url"):
                    urls.append(d["news_item_url"])
        out.append({"source": "google_trends", "title": _clean(item.findtext("title")),
                    "signal": f"{traffic} searches", "context": ctx[:4], "urls": urls[:3]})
    return out


def reddit_top(subs, n=8):
    out = []
    for sub in subs:
        try:
            r = requests.get(f"https://www.reddit.com/r/{sub}/top.json", params={"t": "day", "limit": n},
                             headers=UA, timeout=TIMEOUT)
            r.raise_for_status()
            for c in r.json()["data"]["children"]:
                p = c["data"]
                if p.get("over_18") or p.get("stickied"):
                    continue
                url = p.get("url_overridden_by_dest") or f"https://www.reddit.com{p['permalink']}"
                out.append({"source": f"reddit/r/{sub}", "title": _clean(p["title"], 300),
                            "signal": f"{p.get('score', 0)} upvotes",
                            "context": [_clean(p.get("selftext"))] if p.get("selftext") else [], "urls": [url]})
        except Exception as e:  # Reddit often rate-limits CI runners — not fatal
            log(f"reddit r/{sub} skipped: {e}")
    return out


def hackernews_top(n=20):
    ids = requests.get("https://hacker-news.firebaseio.com/v0/topstories.json", timeout=TIMEOUT).json()[:n]
    out = []
    for i in ids:
        it = requests.get(f"https://hacker-news.firebaseio.com/v0/item/{i}.json", timeout=TIMEOUT).json() or {}
        if it.get("title"):
            out.append({"source": "hackernews", "title": it["title"], "signal": f"{it.get('score', 0)} points",
                        "context": [], "urls": [it.get("url") or f"https://news.ycombinator.com/item?id={i}"]})
    return out


def collect_candidates(cfg):
    t = cfg["trends"]
    age = t.get("max_age_hours", 36)
    jobs = [(name, (lambda u=url, n=name: rss(u, n, age))) for name, url in (t.get("feeds") or {}).items()]
    jobs += [(f"news:{q}", (lambda q=q: google_news(q, age))) for q in t.get("google_news_queries", [])]
    if t.get("reddit_subs"):
        jobs.append(("reddit", lambda: reddit_top(t["reddit_subs"])))
    if t.get("use_hackernews"):
        jobs.append(("hackernews", hackernews_top))
    if t.get("use_google_trends"):
        jobs.append(("google_trends", google_trends))

    cands, seen = [], set()
    for name, fn in jobs:
        try:
            got = fn()
            for c in got:
                key = re.sub(r"\W+", " ", c["title"].lower())[:60]
                if c["title"] and key not in seen:
                    seen.add(key)
                    cands.append(c)
            log(f"{name}: {len(got)}")
        except Exception as e:
            log(f"{name} failed: {e}")
    if not cands:
        raise RuntimeError("No news sources returned anything")
    log(f"{len(cands)} unique candidates")
    return cands[:180]


def fetch_article(url, max_chars=5000):
    """Best-effort plain text of a news article (used to keep scripts factual)."""
    if not url or "news.google.com" in url or "reddit.com" in url:
        return ""
    try:
        r = requests.get(url, headers=UA, timeout=TIMEOUT)
        r.raise_for_status()
        paras = re.findall(r"<p[^>]*>(.*?)</p>", r.text, flags=re.S | re.I)
        text = " ".join(_clean(p, 2000) for p in paras)
        return text[:max_chars]
    except Exception as e:
        log(f"article fetch failed ({url[:60]}): {e}")
        return ""


def wikipedia_grounding(query, max_chars=1500):
    """Background facts on the concept/company/technology."""
    try:
        s = requests.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=TIMEOUT, params={
            "action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": 1}).json()
        hits = s.get("query", {}).get("search", [])
        if not hits:
            return "", None
        title = hits[0]["title"]
        r = requests.get("https://en.wikipedia.org/w/api.php", headers=UA, timeout=TIMEOUT, params={
            "action": "query", "prop": "extracts", "explaintext": 1, "exintro": 1, "titles": title,
            "format": "json"})
        page = next(iter(r.json()["query"]["pages"].values()))
        return page.get("extract", "")[:max_chars], f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
    except Exception as e:
        log(f"wikipedia failed: {e}")
        return "", None


def grounding_for(candidate, background_query):
    parts, sources = [], list(candidate["urls"])
    for u in candidate["urls"][:2]:
        art = fetch_article(u)
        if art:
            parts.append(f"ARTICLE ({u}):\n{art}")
    wiki, wiki_url = wikipedia_grounding(background_query)
    if wiki:
        parts.append(f"BACKGROUND (Wikipedia):\n{wiki}")
        sources.append(wiki_url)
    return "\n\n".join(parts), [s for s in sources if s and "news.google.com" not in s] or sources
