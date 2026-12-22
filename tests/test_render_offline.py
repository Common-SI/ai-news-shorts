"""Offline smoke test: fake footage + fake voice → full render of a Short and a weekly recap. No API keys.
Run: python tests/test_render_offline.py
"""
import pathlib
import subprocess
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from bot import captions, load_config, render, voice  # noqa: E402
from generate import chapters  # noqa: E402

cfg = load_config()


def fake_voice(text, path):
    words, t = [], 0.2
    for w in text.split():
        d = 0.25 + 0.025 * len(w)
        words.append({"word": w, "start": t, "end": t + d})
        t += d + 0.04
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"sine=f=220:d={t + 0.2:.2f}", "-c:a", "libmp3lame",
                    str(path)], check=True, capture_output=True)
    return words


def fake_clip(path, landscape):
    size = "1280x720" if landscape else "720x1280"
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:d=2:r=25", "-c:v", "libx264",
                    "-preset", "ultrafast", str(path)], check=True, capture_output=True)
    return {"path": path}


def run_case(name, kind, segments, headline):
    work = pathlib.Path("out") / name
    work.mkdir(parents=True, exist_ok=True)
    layout = cfg["video"][kind]
    text = " ".join(s["text"] for s in segments)
    words = fake_voice(text, work / "voice.mp3")
    voice.attach_positions(words, text)
    seg_times = voice.segment_times(segments, words, render.duration(work / "voice.mp3"))
    clips = [None if i == 2 else fake_clip(work / f"src_{i}.mp4", kind == "long") for i in range(len(segments))]
    cards = [(s, e, seg.get("onscreen")) for seg, (s, e) in zip(segments, seg_times) if seg.get("onscreen")]
    captions.build_ass(words, work / "captions.ass", cfg, layout, headline=headline, cards=cards,
                       total=seg_times[-1][1])
    render.render(work, clips, seg_times, work / "voice.mp3", work / "captions.ass", cfg, work / "video.mp4", layout)
    info = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
                           "-of", "compact", str(work / "video.mp4")], capture_output=True, text=True).stdout
    assert f"width={layout['width']}" in info and f"height={layout['height']}" in info and "aac" in info, info
    return work, segments, seg_times


short = [
    {"text": "Your next teacher might never sleep.", "onscreen": "AI TUTORS ARE HERE"},
    {"text": "A new AI tutor just launched for students."},
    {"text": "Imagine you're stuck on algebra at midnight.", "onscreen": "OLD: WAIT FOR CLASS → NEW: ASK NOW"},
    {"text": "Would you trust it with your homework? Yes or no?"},
    {"text": "Follow for daily AI and tech news."},
]
run_case("test-short", "short", short, "AI NEWS: TUTORS")

long = [{"text": f"Story {i + 1}. Here is what happened this week and why it matters to you, explained simply.",
         "chapter": ("Intro" if i == 0 else f"Story {i}") if i % 2 == 0 else None,
         "onscreen": "BEFORE vs AFTER" if i == 3 else None} for i in range(9)]
work, segs, times = run_case("test-long", "long", long, "THIS WEEK IN AI")
render.thumbnail(work / "base.mp4", "AI TUTORS EVERYWHERE", work / "thumbnail.jpg", at=1.0)
print(chapters(segs, times))
print("OK")
