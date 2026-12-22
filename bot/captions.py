"""On-screen text: word-by-word highlighted captions, a headline banner, and comparison cards."""


def _ts(t):
    t = max(0.0, t)
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _esc(s):
    return s.replace("\\", "").replace("{", "(").replace("}", ")").replace("\n", " ")


def group_words(words, max_words=3):
    groups, cur = [], []
    for w in words:
        cur.append(w)
        if len(cur) >= max_words or w["word"].rstrip()[-1:] in ".,!?;:":
            groups.append(cur)
            cur = []
    if cur:
        groups.append(cur)
    return groups


def build_ass(words, path, cfg, layout, headline=None, cards=None, total=None):
    """cards: list of (start, end, text) shown as a bright box (for comparisons and key numbers)."""
    c = cfg["captions"]
    W, H = layout["width"], layout["height"]
    vertical = H > W
    font, size = c.get("font", "DejaVu Sans"), layout.get("caption_size", 88)
    hl = c.get("highlight_color", "&H0000E5FF&")
    y = int(H * layout.get("caption_y", 0.62))
    upper = c.get("uppercase", True)
    banner_bg = c.get("banner_color", "&H002A2AE0&")
    card_bg = c.get("card_color", "&H0000E5FF&")
    bsize = int(size * 0.62)
    csize = int(size * (0.8 if vertical else 0.95))

    style_fmt = ("Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, "
                 "Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
                 "Alignment, MarginL, MarginR, MarginV, Encoding")
    lines = [
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}",
        "WrapStyle: 0", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]", style_fmt,
        f"Style: Cap,{font},{size},&H00FFFFFF,&H000000FF,&H00000000,&H90000000,-1,0,0,0,100,100,0,0,1,7,3,5,60,60,0,1",
        # BorderStyle 3 = opaque box; the box colour comes from OutlineColour
        f"Style: Banner,{font},{bsize},&H00FFFFFF,&H000000FF,{banner_bg},&H00000000,-1,0,0,0,100,100,1,0,3,14,0,8,40,40,0,1",
        f"Style: Card,{font},{csize},&H00101010,&H000000FF,{card_bg},&H00000000,-1,0,0,0,100,100,0,0,3,18,0,8,60,60,0,1",
        "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]

    end_all = total or (words[-1]["end"] + 0.5 if words else 1)
    if headline:
        hy = int(H * (0.11 if vertical else 0.05))
        pos = f"\\an8\\pos({W // 2},{hy})" if vertical else f"\\an7\\pos(50,{hy})"
        lines.append(f"Dialogue: 2,{_ts(0)},{_ts(end_all)},Banner,,0,0,0,,{{{pos}\\fad(200,0)}}"
                     f"{_esc(headline.upper())}")

    for start, end, text in cards or []:
        if not text:
            continue
        cy = int(H * (0.20 if vertical else 0.16))
        lines.append(f"Dialogue: 1,{_ts(start + 0.1)},{_ts(end - 0.05)},Card,,0,0,0,,"
                     f"{{\\an8\\pos({W // 2},{cy})\\fad(120,120)\\t(0,150,\\fscx104\\fscy104)\\t(150,260,\\fscx100\\fscy100)}}"
                     f"{_esc(text.upper())}")

    groups = group_words(words, layout.get("caption_words", 3))
    for gi, g in enumerate(groups):
        next_start = groups[gi + 1][0]["start"] if gi + 1 < len(groups) else g[-1]["end"] + 0.4
        for j, w in enumerate(g):
            start = w["start"]
            end = g[j + 1]["start"] if j + 1 < len(g) else min(max(w["end"], start + 0.15), next_start)
            if j + 1 == len(g) and next_start - end < 0.35:  # close small gaps so captions don't flicker
                end = next_start
            parts = []
            for k, ww in enumerate(g):
                t = _esc(ww["word"].strip())
                t = t.upper() if upper else t
                parts.append(f"{{\\c{hl}\\fscx112\\fscy112}}{t}{{\\r}}" if k == j else t)
            pop = "{\\t(0,80,\\fscx104\\fscy104)}" if j == 0 else ""
            lines.append(f"Dialogue: 0,{_ts(start)},{_ts(end)},Cap,,0,0,0,,"
                         f"{{\\an5\\pos({W // 2},{y})}}{pop}{' '.join(parts)}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return path
