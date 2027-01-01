"""Text-to-speech with word-level timestamps (needed for animated captions)."""
import asyncio
import base64
import os

import requests

from . import log


def _words_from_chars(chars, starts, ends):
    words, cur, s, e = [], "", None, None
    for ch, st, en in zip(chars, starts, ends):
        if ch.isspace():
            if cur:
                words.append({"word": cur, "start": s, "end": e})
            cur, s = "", None
            continue
        if not cur:
            s = st
        cur += ch
        e = en
    if cur:
        words.append({"word": cur, "start": s, "end": e})
    return words


def elevenlabs(text, out_path, cfg):
    v = cfg["voice"]
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{v['elevenlabs_voice_id']}/with-timestamps",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": os.environ["ELEVENLABS_API_KEY"], "Content-Type": "application/json"},
        json={"text": text, "model_id": v.get("elevenlabs_model", "eleven_flash_v2_5"),
              "voice_settings": {"stability": 0.45, "similarity_boost": 0.8, "style": 0.3, "speed": 1.08}},
        timeout=300)
    r.raise_for_status()
    d = r.json()
    with open(out_path, "wb") as f:
        f.write(base64.b64decode(d["audio_base64"]))
    a = d.get("normalized_alignment") or d["alignment"]
    return _words_from_chars(a["characters"], a["character_start_times_seconds"], a["character_end_times_seconds"])


async def _edge(text, out_path, voice, rate):
    import edge_tts
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # older edge-tts versions emit word boundaries by default
        comm = edge_tts.Communicate(text, voice, rate=rate)
    words = []
    with open(out_path, "wb") as f:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                s = chunk["offset"] / 1e7
                words.append({"word": chunk["text"], "start": s, "end": s + chunk["duration"] / 1e7})
    return words


def edge(text, out_path, cfg, attempts=4):
    import time
    v = cfg["voice"]
    for i in range(attempts):
        try:
            words = asyncio.run(_edge(text, out_path, v["edge_voice"], v.get("edge_rate", "+0%")))
            if words:
                return words
            raise RuntimeError("no word timings returned")
        except Exception as e:
            if i == attempts - 1:
                raise
            log(f"Edge TTS attempt {i + 1} failed ({type(e).__name__}); retrying")
            time.sleep(5 * (i + 1))


def synthesize(text, out_path, cfg):
    provider = cfg["voice"]["provider"]
    if provider == "elevenlabs" and os.environ.get("ELEVENLABS_API_KEY"):
        try:
            return elevenlabs(text, out_path, cfg)
        except Exception as e:
            log(f"ElevenLabs failed ({e}); falling back to Edge TTS")
    return edge(text, out_path, cfg)


def attach_positions(words, text):
    """Give each timed word its character offset in the original text."""
    cursor = 0
    for w in words:
        token = w["word"].strip()
        idx = text.find(token, cursor) if token else -1
        if idx < 0:
            idx = cursor
        w["pos"] = idx
        cursor = idx + max(len(token), 1)
    return words


def segment_times(segments, words, audio_dur, tail=0.35):
    """Start/end time for each script segment, based on where its first word is spoken."""
    starts, pos = [], 0
    for seg in segments:
        first = next((w for w in words if w["pos"] >= pos), None)
        starts.append(first["start"] if first else audio_dur)
        pos += len(seg["text"]) + 1
    starts[0] = 0.0
    total = audio_dur + tail
    ends = starts[1:] + [total]
    return [(s, max(e, s + 0.5)) for s, e in zip(starts, ends)]
