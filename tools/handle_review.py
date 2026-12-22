#!/usr/bin/env python3
"""Handle /approve or /reject on a review issue (also used by the auto-approve timer)."""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def gh(*args, check=True):
    return subprocess.run(["gh", *args], check=check, capture_output=True, text=True).stdout.strip()


def remember_upload(tag, folder, results):
    """Save the YouTube video ID into data/history.json so the bot can learn from its own view counts."""
    yt = next((r for r in results if r["platform"] == "youtube"), None)
    if not yt:
        return
    try:
        meta = json.load(open(os.path.join(folder, "meta.json")))
        hist_path = os.path.join(ROOT, "data", "history.json")
        subprocess.run(["git", "pull", "-q", "--rebase"], cwd=ROOT, check=False)
        hist = json.load(open(hist_path))
        for h in hist:
            if h.get("id") == meta["id"]:
                h["youtube_id"], h["title"] = yt["id"], meta["youtube"]["title"]
        json.dump(hist, open(hist_path, "w"), indent=2)
        for cmd in (["git", "config", "user.name", "shorts-bot"],
                    ["git", "config", "user.email", "shorts-bot@users.noreply.github.com"],
                    ["git", "commit", "-qam", f"published {tag}"], ["git", "push", "-q"]):
            subprocess.run(cmd, cwd=ROOT, check=False)
    except Exception as e:
        print("could not record upload:", e)


def process(issue, body, comment, note=""):
    comment = comment.strip().lower()
    m = re.search(r"<!-- tag:([\w.-]+) -->", body or "")
    if not m:
        gh("issue", "comment", str(issue), "--body", "⚠️ Couldn't find the video tag in this issue.")
        return 1
    tag, issue = m.group(1), str(issue)

    if comment.startswith("/reject"):
        gh("release", "delete", tag, "--yes", "--cleanup-tag", check=False)
        gh("label", "create", "rejected", "--color", "B60205", "--force", check=False)
        gh("issue", "edit", issue, "--remove-label", "pending-review", "--add-label", "rejected")
        gh("issue", "close", issue, "--comment", "🗑️ Rejected and deleted.")
        return 0

    platforms = "youtube,instagram"
    if "youtube" in comment and "instagram" not in comment:
        platforms = "youtube"
    elif "instagram" in comment and "youtube" not in comment:
        platforms = "instagram"

    gh("issue", "comment", issue, "--body", f"🚀 {note}Publishing to **{platforms}**…")
    folder = os.path.join(ROOT, "out", tag)
    os.makedirs(folder, exist_ok=True)
    gh("release", "download", tag, "-D", folder, "--clobber")
    p = subprocess.run([sys.executable, os.path.join(ROOT, "publish.py"), folder, "--platforms", platforms],
                       capture_output=True, text=True, cwd=ROOT)
    print(p.stdout, p.stderr)
    results_file = os.path.join(folder, "results.json")
    if not os.path.exists(results_file):
        gh("issue", "comment", issue, "--body", f"❌ Publish crashed:\n```\n{p.stderr[-1500:]}\n```")
        return 1
    res = json.loads(open(results_file).read())

    lines = [f"✅ **{r['platform'].title()}**: {r['url']}" for r in res["results"]]
    lines += [f"❌ {e}" for e in res["errors"]]
    if res["errors"]:
        failed = sorted({e.split(":")[0].lower() for e in res["errors"]})
        retry = "`/approve " + " ".join(failed) + "`"
        lines.append(f"\nFix the problem, then comment {retry} to retry only what failed.")
    gh("issue", "comment", issue, "--body", "\n".join(lines) or "Nothing was published (platforms disabled?)")

    remember_upload(tag, folder, res["results"])
    if not res["errors"]:
        gh("label", "create", "published", "--color", "0E8A16", "--force", check=False)
        gh("issue", "edit", issue, "--remove-label", "pending-review", "--add-label", "published")
        gh("release", "edit", tag, "--prerelease=false", "--notes",
           "\n".join(f"{r['platform']}: {r['url']}" for r in res["results"]), check=False)
        gh("issue", "close", issue)
    else:
        gh("label", "create", "needs-fix", "--color", "D93F0B", "--force", check=False)
        gh("issue", "edit", issue, "--add-label", "needs-fix", check=False)
    return 1 if res["errors"] else 0


if __name__ == "__main__":
    sys.exit(process(os.environ["ISSUE_NUMBER"], os.environ["ISSUE_BODY"], os.environ["COMMENT_BODY"]))
