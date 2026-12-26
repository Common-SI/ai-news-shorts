#!/usr/bin/env python3
"""After generation: store the video as a GitHub Release and open a review issue you approve from your phone."""
import json
import os
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from bot import load_config  # noqa: E402


def gh(*args, check=True):
    p = subprocess.run(["gh", *args], capture_output=True, text=True)
    if check and p.returncode:
        raise RuntimeError(f"gh {args[0]} {args[1] if len(args) > 1 else ''} failed: {p.stderr.strip()[:500]}")
    return p.stdout.strip()


def main(folder):
    folder = pathlib.Path(folder)
    meta = json.loads((folder / "meta.json").read_text())
    repo = os.environ["GITHUB_REPOSITORY"]
    owner = os.environ.get("REPO_OWNER", "")
    tag = f"video-{meta['id']}".rstrip("-.")
    is_long = meta.get("kind") == "long"

    files = [str(folder / "video.mp4"), str(folder / "meta.json")]
    if (folder / "thumbnail.jpg").exists():
        files.append(str(folder / "thumbnail.jpg"))
    gh("release", "create", tag, *files, "--title", meta["youtube"]["title"], "--notes", "Pending review",
       "--prerelease")
    base = f"https://github.com/{repo}/releases/download/{tag}"

    script = "\n".join(
        f"{i + 1}. {('**[' + s['chapter'] + ']** ') if s.get('chapter') else ''}{s['text']}"
        f"{('  🟨 `' + s['onscreen'] + '`') if s.get('onscreen') else ''}"
        for i, s in enumerate(meta["segments"]))
    sources = "\n".join(f"- {u}" for u in meta["sources"][:12]) or "- none"
    hooks = "\n".join(f"- {h}" for h in meta.get("hook_options", [])) or "- none"
    review = load_config().get("review", {})
    mode, auto = review.get("mode", "manual"), review.get("auto_approve_after_hours", 0)
    auto_line = {"delayed": f"\n⏱️ Auto-publishes in about **{auto}h** unless you comment /reject.",
                 "instant": "\n⚡ Instant mode: this video is being published automatically."}.get(mode, "")
    kind = "📺 Weekly recap (YouTube only)" if is_long else f"📱 Short · format: `{meta.get('format')}`"
    thumb = f"\n![thumbnail]({base}/thumbnail.jpg)\n" if (folder / "thumbnail.jpg").exists() else ""
    platforms_help = ("- `/approve` → post to YouTube" if is_long else
                      "- `/approve` → post to YouTube + Instagram\n- `/approve youtube` or `/approve instagram` → post to one")

    body = f"""<!-- tag:{tag} -->
### ▶️ [Watch the video]({base}/video.mp4) · [release page](https://github.com/{repo}/releases/tag/{tag})
{kind} · **{meta['duration']:.0f}s** · from `{meta['trend_source']}` ({meta['trend_signal']})
**Why this will get views:** {meta.get('why') or '-'}
{thumb}
#### 📋 Upload kit (tap the copy icon on each box)
**Title**
```
{meta['youtube']['title']}
```
**Description**
```
{meta['youtube']['description']}
```
**Tags** (YouTube Studio → Show more → Tags)
```
{', '.join(meta['youtube']['tags'])}
```
**Pinned comment**
```
{meta.get('pinned_comment') or '-'}
```
**Instagram caption**
```
{meta['instagram']['caption'] or '(not posted to Instagram)'}
```

#### Script  (🟨 = on-screen card)
{script}

#### Other hooks considered
{hooks}

#### Sources
{sources}

---
**Reply with a comment:**
{platforms_help}
- `/reject` → discard{auto_line}
"""
    gh("label", "create", "pending-review", "--color", "FBCA04", "--force", check=False)
    args = ["issue", "create", "--title", f"🎬 Review: {meta['youtube']['title']}", "--body", body[:65000],
            "--label", "pending-review"]
    if owner:
        args += ["--assignee", owner]
    print(gh(*args))


if __name__ == "__main__":
    main(sys.argv[1])
