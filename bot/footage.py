"""Free stock footage from Pexels (portrait for Shorts, landscape for the weekly video)."""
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


def get_clip(queries, out_path, used_ids, min_seconds, portrait=True):
    for q in queries:
        if not q:
            continue
        try:
            got = search_and_download(q, out_path, used_ids, min_seconds, portrait)
            if got:
                log(f"clip '{q}' ← {got['url']}")
                return got
        except Exception as e:
            log(f"pexels '{q}' failed: {e}")
    return None  # renderer will use an animated gradient background
