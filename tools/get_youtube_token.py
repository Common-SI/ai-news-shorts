#!/usr/bin/env python3
"""Run ONCE on your own computer to get a YouTube refresh token for GitHub Secrets.

  pip install google-auth-oauthlib
  python tools/get_youtube_token.py path/to/client_secret.json

A browser opens → sign in with the Google account that owns your channel → allow access.
Copy the three printed values into GitHub → Settings → Secrets and variables → Actions.
"""
import json
import sys

from google_auth_oauthlib.flow import InstalledAppFlow

secret_file = sys.argv[1] if len(sys.argv) > 1 else "client_secret.json"
flow = InstalledAppFlow.from_client_secrets_file(secret_file, scopes=["https://www.googleapis.com/auth/youtube.upload"])
creds = flow.run_local_server(port=0, access_type="offline", prompt="consent")
info = json.load(open(secret_file))
info = info.get("installed") or info.get("web")
print("\nAdd these as GitHub Actions secrets:\n")
print("YT_CLIENT_ID     =", info["client_id"])
print("YT_CLIENT_SECRET =", info["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)
