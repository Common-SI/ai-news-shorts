#!/usr/bin/env python3
"""Publish review issues you haven't answered within `review.auto_approve_after_hours` (0 = off)."""
import datetime as dt
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from bot import load_config  # noqa: E402
from handle_review import gh, process  # noqa: E402

review = load_config().get("review", {})
hours = float(review.get("auto_approve_after_hours", 0) or 0)
if review.get("mode", "manual") != "delayed" or hours <= 0:
    print("auto-approve is off (review.mode is not 'delayed')")
    sys.exit(0)

issues = json.loads(gh("issue", "list", "--label", "pending-review", "--state", "open",
                       "--json", "number,body,createdAt,labels", "--limit", "50"))
now = dt.datetime.now(dt.timezone.utc)
for it in issues:
    if any(lb["name"] == "needs-fix" for lb in it["labels"]):
        continue  # a previous attempt failed — wait for a human
    age = (now - dt.datetime.fromisoformat(it["createdAt"].replace("Z", "+00:00"))).total_seconds() / 3600
    if age >= hours:
        print(f"auto-approving #{it['number']} ({age:.1f}h old)")
        process(it["number"], it["body"], "/approve", note=f"No review after {hours:g}h — auto-approved. ")
