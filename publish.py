#!/usr/bin/env python3
"""Publish a generated video folder to YouTube and/or Instagram.

Usage: python publish.py out/<video_id> [--platforms youtube,instagram]
"""
import argparse
import json
import pathlib
import sys

from bot import load_config, log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--platforms", default="youtube,instagram")
    args = ap.parse_args()

    cfg = load_config()
    folder = pathlib.Path(args.folder)
    meta = json.loads((folder / "meta.json").read_text())
    video = folder / "video.mp4"
    wanted = {p.strip() for p in args.platforms.split(",") if p.strip()}
    wanted &= set(meta.get("platforms", ["youtube", "instagram"]))  # weekly recap → YouTube only

    results, errors = [], []
    if "youtube" in wanted and cfg["youtube"].get("enabled"):
        try:
            from bot import youtube
            results.append(youtube.upload(video, meta, cfg))
        except Exception as e:
            errors.append(f"YouTube: {e}")
    if "instagram" in wanted and cfg["instagram"].get("enabled"):
        try:
            from bot import instagram
            results.append(instagram.publish(video, meta, cfg))
        except Exception as e:
            errors.append(f"Instagram: {e}")

    out = {"results": results, "errors": errors}
    (folder / "results.json").write_text(json.dumps(out, indent=2))
    print(json.dumps(out, indent=2))
    for e in errors:
        log("ERROR", e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
