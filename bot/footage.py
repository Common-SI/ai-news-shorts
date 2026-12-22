"""Free stock footage: Pixabay (PIXABAY_API_KEY) and/or Pexels (PEXELS_API_KEY), whichever keys are set."""
import os

import requests

from . import log


def search_and_download(query, out_path, used_ids, min_seconds=3, portrait=True):
    r = requests.get("https://api.pexels.com/videos/search",
                     headers={"Authorization": os.environ["PEXELS_API_KEY"]},
                     params={"query": query, "orientation": "portrait" if portrait else "landscape",
                             "size": "medium", "per_page": 15},
                     timeout=30)
    r.raise_for_status()
    videos = [v for v in r.json().get("videos", []) if v["id"] not in used_ids]
    videos.sort(key=lambda v: v.get("duration", 0) < min_seconds)  # long-enough clips first
    target = 1920
    for v in videos:
        files = []
        for f in v.get("video_files", []):
            w, h = f.get("width") or 0, f.get("height") or 0
            long_side, ok_shape = (h, h >= w) if portrait else (w, w >= h)
            if ok_shape and long_side >= 1280 and f.get("file_type") == "video/mp4":
                files.append((abs(long_side - target), f))
        if not files:
            continue
        f = min(files, key=lambda x: x[0])[1]
        with requests.get(f["link"], stream=True, timeout=120) as dl:
            dl.raise_for_status()
            with open(out_path, "wb") as fh:
                for chunk in dl.iter_content(1 << 20):
                    fh.write(chunk)
        used_ids.add(v["id"])
        return {"path": out_path, "by": v.get("user", {}).get("name", "Pexels"), "url": v.get("url")}
    return None


def _download(url, out_path):
    with requests.get(url, stream=True, timeout=120) as dl:
        dl.raise_for_status()
        with open(out_path, "wb") as fh:
            for chunk in dl.iter_content(1 << 20):
                fh.write(chunk)


def pixabay_search_and_download(query, out_path, used_ids, min_seconds=3, portrait=True):
    """Pixabay videos are mostly landscape; the renderer centre-crops them to 9:16 for Shorts."""
    r = requests.get("https://pixabay.com/api/videos/", timeout=30, params={
        "key": os.environ["PIXABAY_API_KEY"], "q": query[:100], "per_page": 20, "safesearch": "true",
        "order": "popular"})
    r.raise_for_status()
    hits = [h for h in r.json().get("hits", []) if f"px{h['id']}" not in used_ids]
    hits.sort(key=lambda h: h.get("duration", 0) < min_seconds)
    for h in hits:
        vids = h.get("videos", {})
        options = [vids[k] for k in ("large", "medium") if vids.get(k, {}).get("url")]
        if portrait:  # prefer a genuinely vertical file if Pixabay has one
            options.sort(key=lambda v: v.get("height", 0) <= v.get("width", 0))
        if not options or (options[0].get("height", 0) < 720 and options[0].get("width", 0) < 1280):
            continue
        _download(options[0]["url"], out_path)
        used_ids.add(f"px{h['id']}")
        return {"path": out_path, "by": f"{h.get('user', 'Pixabay')} (Pixabay)", "url": h.get("pageURL")}
    return None


def get_clip(queries, out_path, used_ids, min_seconds, portrait=True):
    providers = []
    if os.environ.get("PIXABAY_API_KEY"):
        providers.append(("pixabay", pixabay_search_and_download))
    if os.environ.get("PEXELS_API_KEY"):
        providers.append(("pexels", search_and_download))
    if not providers:
        log("no stock footage key set (PIXABAY_API_KEY or PEXELS_API_KEY) — using animated backgrounds")
        return None
    for q in queries:
        if not q:
            continue
        for name, fn in providers:
            try:
                got = fn(q, out_path, used_ids, min_seconds, portrait)
                if got:
                    log(f"clip '{q}' ← {name} {got['url']}")
                    return got
            except Exception as e:
                log(f"{name} '{q}' failed: {e}")
    return None  # renderer will use an animated gradient background
