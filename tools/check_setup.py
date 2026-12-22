#!/usr/bin/env python3
"""Ping every service with your secrets and report what works. Run via the 'Check setup' workflow."""
import os

import requests

for _k in [k for k, v in os.environ.items() if v == "" and k.startswith(("ANTHROPIC_", "ELEVENLABS_", "YT_", "IG_"))]:
    del os.environ[_k]

ok = True


def check(name, fn):
    global ok
    try:
        print(f"✅ {name}: {fn()}")
    except Exception as e:
        ok = False
        print(f"❌ {name}: {e}")


def need(var):
    v = os.environ.get(var)
    if not v:
        raise RuntimeError(f"secret {var} is missing")
    return v


def anthropic_():
    import anthropic
    mode = "keyless sign-in" if os.environ.get("ANTHROPIC_IDENTITY_TOKEN_FILE") else "API key"
    if mode == "API key":
        need("ANTHROPIC_API_KEY")
    msg = anthropic.Anthropic().messages.create(model="claude-haiku-5-5", max_tokens=5,
                                                messages=[{"role": "user", "content": "Say OK"}])
    return f"{mode} works (reply: {msg.content[0].text.strip()!r})"


def pexels():
    if os.environ.get("PIXABAY_API_KEY"):
        r = requests.get("https://pixabay.com/api/videos/", timeout=20,
                         params={"key": os.environ["PIXABAY_API_KEY"], "q": "technology", "per_page": 3})
        r.raise_for_status()
        return f"Pixabay works ({r.json().get('totalHits', 0)} 'technology' videos)"
    r = requests.get("https://api.pexels.com/videos/search", params={"query": "ocean", "per_page": 1},
                     headers={"Authorization": need("PEXELS_API_KEY")}, timeout=20)
    r.raise_for_status()
    return "Pexels works"


def eleven():
    if not os.environ.get("ELEVENLABS_API_KEY"):
        return "not set — will use free Edge TTS voice"
    r = requests.get("https://api.elevenlabs.io/v1/user/subscription", timeout=20,
                     headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"]})
    r.raise_for_status()
    d = r.json()
    return f"{d.get('tier')} plan, {d.get('character_count')}/{d.get('character_limit')} credits used"


def yt_api_key():
    if not os.environ.get("YT_API_KEY"):
        return "not set — viral-reference learning is off"
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=20,
                     params={"key": os.environ["YT_API_KEY"], "part": "id", "chart": "mostPopular", "maxResults": 1})
    r.raise_for_status()
    return "works"


def youtube():
    r = requests.post("https://oauth2.googleapis.com/token", timeout=20, data={
        "client_id": need("YT_CLIENT_ID").strip(), "client_secret": need("YT_CLIENT_SECRET").strip(),
        "refresh_token": need("YT_REFRESH_TOKEN").strip(), "grant_type": "refresh_token"})
    if r.status_code != 200:
        err = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        hints = {"invalid_client": "YT_CLIENT_ID or YT_CLIENT_SECRET is wrong (or the secret was deleted/rotated)",
                 "invalid_grant": "YT_REFRESH_TOKEN is wrong/incomplete, or was made with a different client ID",
                 "unauthorized_client": "the refresh token was created with a different client ID/secret"}
        raise RuntimeError(f"{err.get('error')}: {hints.get(err.get('error'), err.get('error_description', r.text[:200]))}")
    return "refresh token valid"


def instagram():
    r = requests.get(f"https://graph.facebook.com/v25.0/{need('IG_USER_ID')}", timeout=20,
                     params={"fields": "username", "access_token": need("IG_ACCESS_TOKEN")})
    r.raise_for_status()
    lim = requests.get(f"https://graph.facebook.com/v25.0/{os.environ['IG_USER_ID']}/content_publishing_limit",
                       params={"access_token": os.environ["IG_ACCESS_TOKEN"]}, timeout=20).json()
    return f"@{r.json()['username']} · publishing limit {lim.get('data', lim)}"


for n, f in [("Anthropic (Claude)", anthropic_), ("Stock footage", pexels), ("ElevenLabs", eleven),
             ("YouTube upload", youtube), ("YouTube API key (viral refs)", yt_api_key), ("Instagram", instagram)]:
    check(n, f)
raise SystemExit(0 if ok else 1)
