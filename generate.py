#!/usr/bin/env python3
"""Make one video.

  python generate.py                          # Short: auto-pick the best fresh AI/tech/education story
  python generate.py --topic "Google's new AI tutor for students"   # Short on a topic you choose
  python generate.py --format long            # weekly ~7-minute horizontal recap of the week's stories

Pipeline: news → pick story + format → article grounding → script → fact-check → voice → footage →
captions/cards → render → meta.json (+ thumbnail for long videos)
"""
import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys

from bot import ROOT, brain, budget, captions, footage, load_config, log, render, trends, viral_refs, voice

HISTORY = ROOT / "data" / "history.json"


def slugify(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:40].strip("-") or "video"


def load_history():
    return json.loads(HISTORY.read_text()) if HISTORY.exists() else []


def since(history, days):
    cutoff = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    return [h for h in history if h["date"] >= cutoff]


# ── Shorts ────────────────────────────────────────────────────────────────
def script_short(cfg, args, history):
    refs_text = viral_refs.summary_for_prompt(viral_refs.niche_references(cfg), viral_refs.own_performance(history))
    if args.topic:
        cand = {"source": "manual", "title": args.topic, "signal": "manual", "context": [], "urls": []}
        recent_fmts = [h.get("format") for h in history[-2:]]
        fmt = next((f for f in cfg["formats"] if f not in recent_fmts and f != "ai_challenge"), "news_flash")
        return run_attempts(cfg, [({"topic": args.topic, "angle": args.topic, "format": fmt,
                                    "background_query": args.topic, "why": "chosen by you"}, cand)], refs_text)
    last_fmt = history[-1].get("format") if history else ""
    if "ai_challenge" in cfg.get("mix", []) and last_fmt != "ai_challenge":
        try:
            recent = [h["topic"] for h in history if h.get("format") == "ai_challenge"]
            pick, cand, grounding = brain.pick_challenge(cfg, recent)
            script = brain.write_script(cfg, pick, cand, grounding, refs_text)
            if cfg["llm"].get("fact_check", True):
                script = brain.fact_check(cfg, script, grounding)
            return pick, cand, script, []
        except Exception as e:
            log(f"AI challenge failed ({e}); making a news Short instead")
    cands = trends.collect_candidates(cfg)
    recent = since(history, cfg["trends"]["avoid_repeat_days"])
    picks = brain.pick_topics(cfg, cands, [h["topic"] for h in recent],
                              [h.get("format") for h in history[-4:] if h.get("format")], refs_text=refs_text)
    return run_attempts(cfg, [(p, cands[p["index"]]) for p in picks if 0 <= p.get("index", -1) < len(cands)], refs_text)


def run_attempts(cfg, attempts, refs_text):
    for pick, cand in attempts:
        try:
            grounding, sources = trends.grounding_for(cand, pick.get("background_query") or pick["topic"])
            script = brain.write_script(cfg, pick, cand, grounding, refs_text)
            if cfg["llm"].get("fact_check", True):
                src_text = f"Headline: {cand['title']}\nSummary: {json.dumps(cand['context'])}\n{grounding}"
                script = brain.fact_check(cfg, script, src_text)
            return pick, cand, script, sources
        except Exception as e:
            log(f"story '{pick['topic']}' dropped: {e}")
    raise RuntimeError("Every candidate story failed scripting/fact-check")


# ── Weekly long-form ──────────────────────────────────────────────────────
def script_long(cfg, history):
    week = [h for h in since(history, 7) if h.get("format") != "weekly_recap"]
    if len(week) < 3:
        raise RuntimeError("Need at least 3 Shorts from this week to build the recap")
    stories = [{"topic": h["topic"], "angle": h.get("angle"), "fact_checked_script": h.get("narration", ""),
                "sources": h.get("sources", [])} for h in week]
    script = brain.write_weekly_recap(cfg, stories)
    if cfg["llm"].get("fact_check", True):
        script = brain.fact_check(cfg, script, json.dumps(stories, indent=1)[:60000])
    sources = sorted({u for h in week for u in h.get("sources", [])})
    pick = {"topic": script["topic"], "angle": "weekly recap", "format": "weekly_recap", "why": "weekly recap"}
    cand = {"source": "this week's videos", "signal": f"{len(week)} stories"}
    return pick, cand, script, sources


def chapters(segments, seg_times):
    out = [(s, seg["chapter"]) for seg, (s, _) in zip(segments, seg_times) if seg.get("chapter")]
    if not out:
        return ""
    out[0] = (0.0, out[0][1])
    out = [c for i, c in enumerate(out) if i == 0 or c[0] - out[i - 1][0] >= 10]
    if len(out) < 3:
        return ""
    return "Chapters:\n" + "\n".join(f"{int(t // 60)}:{int(t % 60):02d} {name}" for t, name in out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--topic", default=os.environ.get("TOPIC") or None)
    ap.add_argument("--format", choices=["short", "long"], default=os.environ.get("VIDEO_FORMAT") or "short")
    ap.add_argument("--out", default="out")
    args = ap.parse_args()

    cfg = load_config()
    if not budget.guard(cfg):
        return 0
    made = False
    try:
        made = make_video(cfg, args)
    finally:
        budget.commit_spend(cfg, made)
    return 0


def make_video(cfg, args):
    history = load_history()
    is_long = args.format == "long"
    layout = cfg["video"]["long" if is_long else "short"]
    pick, cand, script, sources = script_long(cfg, history) if is_long else script_short(cfg, args, history)
    log("topic:", script.get("topic", pick["topic"]), "| format:", script.get("format", pick.get("format")))

    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M")
    vid_id = f"{stamp}-{'weekly-' if is_long else ''}{slugify(script.get('topic', pick['topic']))}"
    work = pathlib.Path(args.out) / vid_id
    work.mkdir(parents=True, exist_ok=True)

    # 1) Voice
    segments = script["segments"]
    narration = " ".join(s["text"].strip() for s in segments)
    words = voice.synthesize(narration, work / "voice.mp3", cfg)
    voice.attach_positions(words, narration)
    audio_dur = render.duration(work / "voice.mp3")
    seg_times = voice.segment_times(segments, words, audio_dur)

    # 2) Footage — a new clip every ~3 s (fast cuts keep viewers watching), no repeats
    import math
    used, clips, credits, cut_times = set(), [], [], []
    max_shot = 4.0 if is_long else 3.0
    for i, (seg, (s0, e0)) in enumerate(zip(segments, seg_times)):
        n = max(1, math.ceil((e0 - s0) / max_shot))
        step = (e0 - s0) / n
        for j in range(n):
            a, b = s0 + j * step, s0 + (j + 1) * step
            broll = seg.get("broll") or script.get("topic")
            queries = [broll, f"{broll} close up" if j else None, script.get("topic"), cfg["footage"]["fallback_query"]]
            clip = footage.get_clip(queries, work / f"src_{i:02d}_{j}.mp4", used, b - a, portrait=not is_long)
            clips.append(clip)
            cut_times.append((a, b))
            if clip:
                credits.append(f"{clip['by']} ({clip['url']})")

    # 3) Captions, banner, comparison cards → render
    cards = [(s, e, seg.get("onscreen")) for seg, (s, e) in zip(segments, seg_times) if seg.get("onscreen")]
    captions.build_ass(words, work / "captions.ass", cfg, layout, headline=script.get("headline"),
                       cards=cards, total=seg_times[-1][1])
    render.render(work, clips, cut_times, work / "voice.mp3", work / "captions.ass", cfg, work / "video.mp4", layout)
    if is_long:
        render.thumbnail(work / "base.mp4", script.get("thumbnail_text") or script.get("headline", "AI NEWS"),
                         work / "thumbnail.jpg")

    # 4) Metadata for publishing
    title = script["youtube_title"].strip()
    if not is_long and cfg["youtube"].get("add_shorts_tag") and "#shorts" not in title.lower() and len(title) <= 92:
        title += " #Shorts"
    desc = script["youtube_description"].strip()
    if is_long:
        ch = chapters(segments, seg_times)
        desc += f"\n\n{ch}" if ch else ""
    tags_line = " ".join(script.get("hashtags", []))
    if not is_long and "#shorts" not in tags_line.lower():
        tags_line = "#Shorts " + tags_line
    desc += "\n\n" + tags_line
    if sources:
        desc += "\n\nSources:\n" + "\n".join(sources[:12 if is_long else 4])
    if credits:
        desc += "\n\nStock footage: " + "; ".join(sorted(set(c.split(' (')[0] for c in credits)))[:600]
    fmt = script.get("format") or pick.get("format")
    meta = {
        "id": vid_id, "kind": "long" if is_long else "short", "format": fmt,
        "topic": script.get("topic", pick["topic"]), "angle": pick.get("angle"), "why": pick.get("why"),
        "trend_source": cand["source"], "trend_signal": cand["signal"],
        "narration": narration, "segments": segments, "duration": render.duration(work / "video.mp4"),
        "youtube": {"title": title[:100], "description": desc[:4900], "tags": script.get("tags", [])[:15],
                    "thumbnail": "thumbnail.jpg" if is_long else None},
        "instagram": {"caption": (script.get("instagram_caption") or "")[:2100]},
        "platforms": ["youtube"] if is_long else ["youtube", "instagram"],
        "sources": sources, "footage_credits": credits,
        "hook_options": script.get("hook_options", []), "pinned_comment": script.get("pinned_comment", ""),
    }
    (work / "meta.json").write_text(json.dumps(meta, indent=2))

    history.append({"date": dt.date.today().isoformat(), "id": vid_id, "topic": meta["topic"], "format": fmt,
                    "angle": pick.get("angle"), "narration": narration[:1500], "sources": sources[:4]})
    HISTORY.write_text(json.dumps(history[-400:], indent=2))

    log(f"DONE → {work / 'video.mp4'}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            f.write(f"video_dir={work}\nvideo_id={vid_id}\n")
    return True


if __name__ == "__main__":
    sys.exit(main())
