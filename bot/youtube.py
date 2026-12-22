"""Upload a Short with the YouTube Data API v3 (OAuth refresh token, no browser needed in CI)."""
import os

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from . import log

SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]


def _client():
    creds = Credentials(
        token=None,
        refresh_token=os.environ["YT_REFRESH_TOKEN"].strip(),
        client_id=os.environ["YT_CLIENT_ID"].strip(),
        client_secret=os.environ["YT_CLIENT_SECRET"].strip(),
        token_uri="https://oauth2.googleapis.com/token",
        scopes=SCOPES,
    )
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def upload(video_path, meta, cfg):
    y = cfg["youtube"]
    body = {
        "snippet": {
            "title": meta["youtube"]["title"],
            "description": meta["youtube"]["description"],
            "tags": meta["youtube"]["tags"],
            "categoryId": str(y.get("category_id", "24")),
        },
        "status": {
            "privacyStatus": y.get("privacy", "public"),
            "selfDeclaredMadeForKids": bool(y.get("made_for_kids", False)),
            "containsSyntheticMedia": bool(y.get("synthetic_media", False)),
        },
    }
    media = MediaFileUpload(str(video_path), mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    yt = _client()
    req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    resp = None
    while resp is None:
        status, resp = req.next_chunk()
        if status:
            log(f"youtube upload {int(status.progress() * 100)}%")
    is_long = meta.get("kind") == "long"
    url = f"https://youtube.com/watch?v={resp['id']}" if is_long else f"https://youtube.com/shorts/{resp['id']}"

    thumb = meta["youtube"].get("thumbnail")
    if thumb:
        thumb_path = os.path.join(os.path.dirname(str(video_path)), thumb)
        if os.path.exists(thumb_path):
            try:  # needs a phone-verified channel; not fatal if it fails
                yt.thumbnails().set(videoId=resp["id"], media_body=MediaFileUpload(thumb_path, mimetype="image/jpeg")).execute()
                log("thumbnail set")
            except Exception as e:
                log(f"thumbnail skipped (verify your channel's phone number to enable): {e}")
    log(f"YouTube ✓ {url}")
    return {"platform": "youtube", "id": resp["id"], "url": url}
