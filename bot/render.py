"""Assemble the final video with ffmpeg (vertical Shorts or horizontal weekly recap)."""
import pathlib
import random
import subprocess

from . import ROOT, log

FPS = 30


def run(cmd, cwd=None):
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"ffmpeg failed: {' '.join(map(str, cmd[:6]))}...\n{p.stderr[-2000:]}")
    return p


def duration(path):
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]).stdout
    return float(out.strip())


def prep_clip(src, dur, out, W, H, motion=True, zoom_in=True):
    """Loop/trim a clip to exactly `dur` seconds, crop to the frame, optionally with a slow Ken-Burns zoom."""
    vf = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},setsar=1,fps={FPS},format=yuv420p"
    if motion:
        frames = max(int(dur * FPS), 1)
        z = f"1+0.06*on/{frames}" if zoom_in else f"1.06-0.06*on/{frames}"
        vf += f",zoompan=z='{z}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}"
    if src:
        cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", str(src), "-t", f"{dur:.3f}", "-vf", vf, "-an"]
    else:  # no footage found → moving gradient background
        cmd = ["ffmpeg", "-y", "-f", "lavfi", "-i",
               f"gradients=s={W}x{H}:c0=0x1b1f3b:c1=0x6a2c70:c2=0x0f4c75:speed=0.02:r={FPS}",
               "-t", f"{dur:.3f}", "-vf", "format=yuv420p"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(FPS), str(out)]
    run(cmd)
    return out


def pick_music(cfg):
    d = ROOT / cfg.get("music", {}).get("dir", "assets/music")
    tracks = [p for p in d.glob("*") if p.suffix.lower() in (".mp3", ".m4a", ".wav")] if d.exists() else []
    return random.choice(tracks) if tracks else None


def render(work, clips, seg_times, voice_path, ass_path, cfg, out_path, layout):
    work = pathlib.Path(work)
    W, H, motion = layout["width"], layout["height"], layout.get("motion", True)
    parts = []
    for i, ((s, e), clip) in enumerate(zip(seg_times, clips)):
        p = work / f"part_{i:02d}.mp4"
        prep_clip(clip["path"] if clip else None, e - s, p, W, H, motion, zoom_in=(i % 2 == 0))
        parts.append(p)
    (work / "parts.txt").write_text("".join(f"file '{p.name}'\n" for p in parts))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "parts.txt", "-c", "copy", "base.mp4"], cwd=work)

    total = seg_times[-1][1]
    fonts = ROOT / "assets" / "fonts"
    music = pick_music(cfg)
    cmd = ["ffmpeg", "-y", "-i", "base.mp4", "-i", str(pathlib.Path(voice_path).resolve())]
    vf = f"[0:v]ass={pathlib.Path(ass_path).name}:fontsdir={fonts}[v]"
    if music:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        vol = cfg["music"].get("volume", 0.08)
        af = (f"[2:a]volume={vol},afade=t=out:st={max(total - 1.5, 0):.2f}:d=1.5[m];"
              f"[1:a][m]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1.5:LRA=11[a]")
        log(f"music: {music.name}")
    else:
        af = "[1:a]loudnorm=I=-14:TP=-1.5:LRA=11[a]"
    cmd += ["-filter_complex", f"{vf};{af}", "-map", "[v]", "-map", "[a]", "-t", f"{total:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-profile:v", "high", "-pix_fmt", "yuv420p",
            "-r", str(FPS), "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart",
            str(pathlib.Path(out_path).resolve())]
    run(cmd, cwd=work)
    log(f"rendered {out_path} ({duration(out_path):.1f}s)")
    return out_path


def thumbnail(src_video, text, out_path, at=None):
    """YouTube thumbnail: a darkened frame with huge yellow/white text (1280x720)."""
    font = next((p for p in (ROOT / "assets" / "fonts").glob("*.ttf")), None) or \
        pathlib.Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
    words = text.upper().split()
    mid = (len(words) + 1) // 2
    l1, l2 = " ".join(words[:mid]), " ".join(words[mid:])
    esc = lambda s: s.replace("\\", "").replace(":", "\\:").replace("'", "\u2019").replace("%", "\\%")
    t = at if at is not None else min(duration(src_video) * 0.3, 60)
    draw = (f"drawtext=fontfile={font}:text='{esc(l1)}':fontsize=150:fontcolor=white:borderw=10:bordercolor=black:"
            f"x=(w-text_w)/2:y=h*0.22")
    if l2:
        draw += (f",drawtext=fontfile={font}:text='{esc(l2)}':fontsize=150:fontcolor=0xFFE500:borderw=10:"
                 f"bordercolor=black:x=(w-text_w)/2:y=h*0.52")
    run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(src_video), "-frames:v", "1",
         "-vf", f"scale=1280:720:force_original_aspect_ratio=increase,crop=1280:720,eq=brightness=-0.12:saturation=1.3,"
                f"{draw}", "-q:v", "2", str(out_path)])
    return out_path
