"""Publish a Reel with the Instagram Graph API resumable upload (uploads the local file, no public URL needed).

Requires an Instagram Professional (Business/Creator) account linked to a Facebook Page, and a token from
Facebook Login for Business (ideally a non-expiring System User token) with instagram_basic +
instagram_content_publish permissions.
"""
import os
import time

import requests

from . import log


def publish(video_path, meta, cfg):
    ig = cfg["instagram"]
    ver = ig.get("api_version", "v25.0")
    token = os.environ["IG_ACCESS_TOKEN"]
    user_id = os.environ["IG_USER_ID"]
    graph = f"https://graph.facebook.com/{ver}"

    # 1) create a resumable Reels container
    r = requests.post(f"{graph}/{user_id}/media", timeout=60, data={
        "media_type": "REELS", "upload_type": "resumable", "caption": meta["instagram"]["caption"],
        "share_to_feed": str(ig.get("share_to_feed", True)).lower(), "thumb_offset": 1000,
        "access_token": token})
    _check(r)
    container = r.json()["id"]
    upload_uri = r.json().get("uri") or f"https://rupload.facebook.com/ig-api-upload/{ver}/{container}"

    # 2) upload the bytes
    size = os.path.getsize(video_path)
    with open(video_path, "rb") as f:
        r = requests.post(upload_uri, data=f, timeout=600, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size)})
    _check(r)
    log("instagram upload complete, waiting for processing…")

    # 3) wait until Instagram finishes processing
    for _ in range(60):
        st = requests.get(f"{graph}/{container}", timeout=30,
                          params={"fields": "status_code,status", "access_token": token}).json()
        code = st.get("status_code")
        if code == "FINISHED":
            break
        if code in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {st}")
        time.sleep(10)
    else:
        raise RuntimeError("Instagram processing timed out")

    # 4) publish
    r = requests.post(f"{graph}/{user_id}/media_publish", timeout=60,
                      data={"creation_id": container, "access_token": token})
    _check(r)
    media_id = r.json()["id"]
    link = requests.get(f"{graph}/{media_id}", timeout=30,
                        params={"fields": "permalink", "access_token": token}).json().get("permalink")
    log(f"Instagram ✓ {link}")
    return {"platform": "instagram", "id": media_id, "url": link}


def _check(r):
    if r.status_code >= 400:
        raise RuntimeError(f"Instagram API {r.status_code}: {r.text[:600]}")
