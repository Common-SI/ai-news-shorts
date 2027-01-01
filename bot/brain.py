"""Claude: pick the best news story + format, write the script, fact-check it, and write the weekly recap."""
import json

import anthropic

from . import budget, log

_client = None


def _parse_json(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        raise ValueError(f"No JSON in model reply: {text[:200]!r}")
    chunk = text[start:end + 1]
    try:
        return json.loads(chunk)
    except json.JSONDecodeError:
        from json_repair import repair_json  # fixes unescaped quotes, trailing commas, etc.
        fixed = repair_json(chunk, return_objects=True)
        if not isinstance(fixed, dict) or not fixed:
            raise
        log("repaired malformed JSON from model")
        return fixed


def _ask_json(cfg, system, user, max_tokens=4000, model=None, attempts=3, required=()):
    global _client
    _client = _client or anthropic.Anthropic()
    model = model or cfg["llm"]["model"]
    last_err = None
    for attempt in range(attempts):
        prompt = user if attempt == 0 else (user + "\n\nIMPORTANT: your previous reply was not valid JSON "
                                            f"({last_err}). Reply with ONLY one valid JSON object, escaping any quotes.")
        msg = _client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                      messages=[{"role": "user", "content": prompt}])
        budget.record_call(model, msg.usage)
        text = "".join(b.text for b in msg.content if b.type == "text")
        try:
            if msg.stop_reason == "max_tokens":
                raise ValueError("reply was cut off (too long)")
            data = _parse_json(text)
            missing = [k for k in required if not data.get(k)]
            if missing:
                raise ValueError(f"reply is missing {missing}")
            return data
        except Exception as e:
            last_err = str(e)[:150]
            log(f"JSON attempt {attempt + 1} failed: {last_err}")
            if attempt == attempts - 2 and model != cfg["llm"]["model"]:
                model = cfg["llm"]["model"]  # last try with the stronger model
    raise ValueError(f"Model did not return valid JSON after {attempts} attempts: {last_err}")


SYSTEM_STRATEGIST = (
    "You run a fast-growing faceless Shorts/Reels channel about {niche}. Your videos feel like an exciting "
    "news anchor who is also a great teacher: every video shares real news, teaches one thing, uses a concrete "
    "real-world example, and compares something. You never invent facts and you never hype beyond the sources."
)


def pick_topics(cfg, candidates, recent_topics, recent_formats, k=3, refs_text=""):
    lines = []
    for i, c in enumerate(candidates):
        ctx = " | ".join(c["context"])[:220]
        lines.append(f"[{i}] ({c['source']}, {c['signal']}) {c['title']}" + (f" — {ctx}" if ctx else ""))
    formats = "\n".join(f"- {k}: {v}" for k, v in cfg["formats"].items() if k != "ai_challenge")
    user = f"""Audience: {cfg['channel']['audience']}

Fresh news candidates:
{chr(10).join(lines)}

Recently covered (do NOT repeat or cover the same story): {json.dumps(recent_topics) or "none"}
Formats used in the last videos (avoid repeating the most recent two): {json.dumps(recent_formats) or "none"}

Available formats:
{formats}

{refs_text}

Rules:
- Only AI, technology or education stories. Skip celebrity, sports, entertainment and general news.
- STRONGLY prefer stories about products that hundreds of millions of people use every day: ChatGPT, Google
  (Search, Gmail, Gemini, Android), Apple (iPhone, Siri), Samsung, WhatsApp, Instagram, TikTok, YouTube,
  Netflix, Windows, Amazon, Tesla. Best angles: saves you money or time, a free tool, a hidden feature, a scam
  or privacy warning, jobs and school. AVOID government regulation, court cases, enterprise software, security
  research and foreign-country policy unless it clearly changes an ordinary viewer's day.
- Skip anything touching: {"; ".join(cfg['content']['banned_topics'])}.
- Prefer stories that affect ordinary people (students, workers, parents, teachers, phone users) and that
  you can explain with generic stock footage (no specific person's face or brand logo needed).
- Prefer official launches, studies and announcements over rumors.
- Use the viral references above (if any) to judge which kinds of stories and angles this audience
  is clicking on right now, and which of our own formats perform best.

Pick the best {k} stories, best first. For each, choose the format that would make it most exciting
and educational. Return JSON only:
{{"picks": [{{"index": <int>, "topic": "<short topic>", "format": "<format key>",
"angle": "<the specific hook + what the viewer learns>", "background_query": "<Wikipedia search for the underlying tech/company>",
"why": "<one line: why this will get views>"}}]}}"""
    picks = _ask_json(cfg, SYSTEM_STRATEGIST.format(niche=cfg["channel"]["niche"]), user, 3000,
                      model=cfg["llm"].get("pick_model"), required=("picks",))["picks"]
    log("picks:", [(p["topic"], p.get("format")) for p in picks])
    return picks


SCRIPT_RULES = """Writing rules (built from what keeps Shorts viewers from swiping away):
- {style}
- HOOK = segment 1, max 10 words, spoken in under 3 seconds. Use one trigger: a surprising true fact,
  a bold but sourced claim, a direct "you" question, or "X just happened". Write 3 options, use the
  strongest, and return the other two in "hook_options".
- Segment 1 MUST have an "onscreen" card that shows the payoff in the very first frame.
- Deliver the core news within the first 8 seconds — no slow intro, no "hey guys", no "in this video".
- Include at least ONE concrete real-world scenario (a role like "a high-school teacher" or "a freelance
  designer", never a real private person) showing exactly what changes for them.
- Include at least ONE comparison (before vs after, old vs new, A vs B) shown in an on-screen card.
- A new idea every 1–2 sentences; simple words; explain jargon in five words or fewer.
- Every fact, number, date, name and quote must come from the SOURCE MATERIAL. No number that isn't in
  the sources. Hypothetical scenarios must be clearly framed ("Imagine you're…").
- Second-to-last segment: an easy comment question (e.g. "Would you let AI grade your homework? Yes or no?").
- Last segment: one short line that loops back to the hook so the video replays naturally. {cta}
- Never tell viewers to go watch something else (it kills retention)."""


def write_script(cfg, pick, candidate, grounding, refs_text=""):
    c = cfg["content"]
    words = int(c["target_seconds"] * c["words_per_second"])
    fmt = pick.get("format") or "news_flash"
    user = f"""TOPIC: {pick['topic']}
FORMAT: {fmt} — {cfg['formats'].get(fmt, '')}
ANGLE: {pick['angle']}

SOURCE MATERIAL:
Headline: {candidate['title']}
Feed summary: {json.dumps(candidate['context'])}
{grounding or "(no article text available — stay strictly within the headline and summary)"}

{refs_text}

Write a ~{words}-word voiceover for a {c['target_seconds']}-second vertical Short.
{SCRIPT_RULES.format(style=c['style'].strip(), cta=cfg['channel'].get('cta') or '')}

Structure: 6–9 segments of 1–2 short sentences each. For each segment give:
- "text": the voiceover
- "broll": 2–4 concrete visual words for a stock-video search (e.g. "student laptop library",
  "robot arm factory", "phone screen scrolling"). No real people's names, brands or logos.
- "onscreen": big on-screen text, max 6 words, for the hook, key numbers or comparisons
  (e.g. "OLD: 3 hours → NEW: 10 min", "HUMAN vs AI"). Required on segment 1; use on 3–5 segments total.

Return JSON only:
{{
 "topic": "...",
 "format": "{fmt}",
 "headline": "<top-of-screen banner, max 4 words, e.g. 'AI NEWS: TUTORS'>",
 "segments": [{{"text": "...", "broll": "...", "onscreen": "..."}}],
 "hook_options": ["<alternative hook 1>", "<alternative hook 2>"],
 "youtube_title": "<max 50 chars, written like the top viral Shorts, not a news headline: curiosity or emotion
   first ('AI Just Made Homework Useless? 🤯', 'Never Ask ChatGPT This 😬', 'Google Quietly Changed This'),
   the keyword people search (AI, ChatGPT, iPhone, Google...) but only brands the video is really about,
   at most 1 emoji at the end, no colons, must be honest to what the video shows>",
 "youtube_description": "<line 1 repeats the main keyword + what happened; line 2 why it matters to you;
   line 3 the comment question; line 4 'Follow for daily AI & tech news in under a minute.'>",
 "tags": ["12-15 lowercase tags: exact product/company names, the topic, 'ai news', 'tech news', 'ai tools',
   'artificial intelligence', plus 2-3 long-tail phrases people search"],
 "instagram_caption": "<hook line + 2 lines of value + the question + 'Follow for daily AI news' +
   8-12 hashtags mixing broad (#ai #technology) and specific (#chatgpt #edtech)>",
 "hashtags": ["#Shorts first, then #AI and 2-3 specific ones like #ChatGPT #iPhone #TechTips; YouTube shows the first 3 above the title"],
 "pinned_comment": "<a comment to pin: the question again + one extra fact from the sources>"
}}"""
    return _ask_json(cfg, SYSTEM_STRATEGIST.format(niche=cfg["channel"]["niche"]), user, 6000,
                     required=("segments", "youtube_title", "youtube_description", "tags"))


def fact_check(cfg, script, source_text):
    user = f"""SOURCE MATERIAL:
{source_text}

SCRIPT JSON:
{json.dumps(script, indent=1)}

Check every factual claim (segments, on-screen text, title, captions) against the SOURCE MATERIAL.
Hypothetical scenarios clearly framed as "imagine…" are fine. Also flag hype that the sources don't
support, defamation, medical/financial advice, or likely YouTube/Instagram policy problems.
Fix problems by softening or removing claims, keeping the same JSON shape and the energetic tone.
Return JSON only: {{"ok": true|false, "issues": ["..."], "script": <corrected script JSON, or the original>}}
Set ok=false only if the video cannot be made accurate and safe at all."""
    res = _ask_json(cfg, "You are a strict, fair fact-checker for a tech news channel.", user, 12000,
                    required=("script",))
    if res.get("issues"):
        log("fact-check notes:", res["issues"])
    if res.get("ok") is False:
        raise ValueError(f"Fact-check rejected script: {res.get('issues')}")
    fixed = res.get("script") or {}
    # keep any field the checker dropped from the original script
    merged = {**script, **{k: v for k, v in fixed.items() if v}}
    missing = [k for k in ("segments", "youtube_title", "youtube_description", "tags") if not merged.get(k)]
    if missing:
        raise ValueError(f"Script missing {missing} after fact-check")
    return merged


def write_weekly_recap(cfg, stories):
    """stories: list of {topic, angle, summary, sources} from this week's videos + fresh news."""
    c = cfg["content"]
    words = int(c["long_target_minutes"] * 60 * c["words_per_second"] * 0.92)
    user = f"""This week's stories (with source material):
{json.dumps(stories, indent=1)[:60000]}

Write a ~{words}-word voiceover for a {c['long_target_minutes']}-minute horizontal YouTube video:
"This Week in AI & Tech" — the 5–7 biggest stories of the week, most exciting first.

For each story: what happened → a real-world scenario of who it affects → a comparison (before/after or
vs. a competitor/older approach) → "what this means for you". Add quick transitions that build excitement
("But the next one is even bigger…"). Open with a 15-second cold open teasing the top 3 stories.
{SCRIPT_RULES.format(style=c['style'].strip(), cta="Subscribe for a new AI & tech recap every week.")}

Segments: 30–45 segments of 1–3 sentences. Each segment: "text", "broll" (2–4 visual words for
landscape stock video), optional "onscreen" (max 6 words), and on the FIRST segment of each story a
"chapter" (max 5 words). The cold open's first segment has chapter "Intro".

Return JSON only:
{{
 "topic": "This Week in AI & Tech — <date range>",
 "format": "weekly_recap",
 "headline": "THIS WEEK IN AI",
 "thumbnail_text": "<max 4 punchy words>",
 "segments": [{{"text": "...", "broll": "...", "onscreen": "...", "chapter": "..."}}],
 "youtube_title": "<max 70 chars, name the biggest story>",
 "youtube_description": "<4-6 lines summarising the stories>",
 "tags": ["15 lowercase tags"],
 "instagram_caption": "",
 "hashtags": ["#3-5"]
}}"""
    script = _ask_json(cfg, SYSTEM_STRATEGIST.format(niche=cfg["channel"]["niche"]), user, 16000,
                       required=("segments", "youtube_title", "youtube_description", "tags"))
    if len(script.get("segments", [])) < 10:
        raise ValueError("Weekly recap script too short")
    return script


def pick_challenge(cfg, recent_topics):
    """'I asked AI…' video: pick a relatable task, really run it, return the real answer as source material."""
    user = f"""Pick ONE everyday task to give an AI assistant for a viral "I asked AI to…" Short.
Audience: {cfg['channel']['audience']}
It must be relatable, visual to describe, and give a satisfying result in one reply, e.g.: plan a $50 weekly
grocery list, rewrite a rude text politely, explain taxes like I'm 10, plan a 3-day trip on $300, prep me for a
job interview question, make a study plan for finals, write a funny excuse to skip a meeting.
No medical, legal or financial-investment advice. Don't repeat: {json.dumps(recent_topics[-30:])}
Return JSON only: {{"task": "<short task name>", "prompt": "<the exact prompt to send, max 60 words>",
"hook": "<a scroll-stopping first line for the video>"}}"""
    c = _ask_json(cfg, "You plan viral, genuine AI-demo Shorts.", user, 800,
                  model=cfg["llm"].get("pick_model"), required=("task", "prompt"))
    global _client
    _client = _client or anthropic.Anthropic()
    model = cfg["llm"]["model"]
    answer = ""
    for attempt in range(2):
        msg = _client.messages.create(model=model, max_tokens=2500,
                                      system="Answer directly and concretely. Keep it under 250 words.",
                                      messages=[{"role": "user", "content": c["prompt"]}])
        budget.record_call(model, msg.usage)
        answer = "".join(b.text for b in msg.content if b.type == "text").strip()
        if len(answer) > 80:
            break
        log(f"AI answer was empty/too short (stop_reason={msg.stop_reason}); retrying")
    if len(answer) <= 80:
        raise RuntimeError("AI challenge produced no usable answer")
    log(f"AI challenge: {c['task']}")
    pick = {"topic": f"I asked AI to {c['task']}", "format": "ai_challenge", "angle": c.get("hook", c["task"]),
            "background_query": None, "why": "relatable 'I asked AI' format (matches viral pattern)"}
    cand = {"source": "ai_challenge", "title": c["task"], "signal": "live AI test", "context": [c["prompt"]], "urls": []}
    grounding = (f"THE EXACT PROMPT WE GAVE THE AI (Claude by Anthropic):\n{c['prompt']}\n\n"
                 f"THE AI'S REAL, UNEDITED ANSWER:\n{answer}")
    return pick, cand, grounding
