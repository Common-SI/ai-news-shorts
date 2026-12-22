"""Track Claude API spend from real token counts, warn on your phone, and pause when the monthly budget is hit.

Every Claude call reports its token usage; we price it with the rates in config.yaml and keep a running
monthly total in data/spend.json. Notifications are GitHub issues assigned to you (they show up in the
GitHub mobile app). For a hard guarantee, also set a monthly spend limit in the Anthropic Console.
"""
import datetime as dt
import json
import os
import subprocess

from . import ROOT, log

SPEND = ROOT / "data" / "spend.json"
_calls = []  # (model, input_tokens, output_tokens) recorded by brain._ask_json


def record_call(model, usage):
    _calls.append((model, getattr(usage, "input_tokens", 0) or 0, getattr(usage, "output_tokens", 0) or 0))


def _price(cfg, model, tin, tout):
    rates = cfg.get("budget", {}).get("prices_per_mtok", {})
    pin, pout = rates.get(model, [2.0, 10.0])  # unknown model → priced like Sonnet (safe side)
    return tin / 1e6 * pin + tout / 1e6 * pout


def _load():
    try:
        return json.loads(SPEND.read_text())
    except Exception:
        return {}


def _month():
    return dt.date.today().strftime("%Y-%m")


def month_spend():
    return _load().get(_month(), {}).get("usd", 0.0)


def notify(title, body):
    """Open (or comment on) a GitHub issue assigned to the repo owner → phone notification."""
    log(f"NOTIFY: {title}")
    if not os.environ.get("GH_TOKEN"):
        return False
    try:
        subprocess.run(["gh", "label", "create", "budget", "--color", "D93F0B", "--force"], capture_output=True)
        args = ["gh", "issue", "create", "--title", title, "--body", body, "--label", "budget"]
        if os.environ.get("REPO_OWNER"):
            args += ["--assignee", os.environ["REPO_OWNER"]]
        subprocess.run(args, capture_output=True, text=True, check=True)
        return True
    except Exception as e:
        log(f"notify failed: {e}")
        return False


def guard(cfg):
    """Call before generating. Returns False (and notifies once) if this month's budget is used up."""
    b = cfg.get("budget", {})
    limit = float(b.get("monthly_usd", 0) or 0)
    if limit <= 0:
        return True
    data = _load()
    m = data.setdefault(_month(), {"usd": 0.0, "videos": 0})
    if m["usd"] >= limit and b.get("pause_when_over", True):
        if not m.get("paused_notified"):
            sent = notify(f"⛔ Budget reached: ${m['usd']:.2f} of ${limit:.2f} this month — bot paused",
                   f"The bot has spent **${m['usd']:.2f}** on the Claude API this month ({m['videos']} videos), "
                   f"reaching your **${limit:.2f}** budget, so it has **stopped making videos** until the 1st.\n\n"
                   f"To keep going, raise `budget.monthly_usd` in `config.yaml`. Nothing else is needed.")
            m["paused_notified"] = sent
            SPEND.write_text(json.dumps(data, indent=2))
        log(f"budget reached (${m['usd']:.2f}/{limit}) — skipping")
        return False
    return True


def commit_spend(cfg, made_video):
    """Call at the end of a run (even a failed one): add this run's cost and warn if crossing the threshold."""
    cost = sum(_price(cfg, mdl, i, o) for mdl, i, o in _calls)
    _calls.clear()
    data = _load()
    m = data.setdefault(_month(), {"usd": 0.0, "videos": 0})
    m["usd"] = round(m["usd"] + cost, 4)
    m["videos"] += 1 if made_video else 0
    SPEND.write_text(json.dumps(data, indent=2))
    b = cfg.get("budget", {})
    limit = float(b.get("monthly_usd", 0) or 0)
    log(f"this run cost ${cost:.3f} · month so far ${m['usd']:.2f}" + (f" of ${limit:.2f}" if limit else ""))
    if limit and m["usd"] >= limit * float(b.get("warn_at", 0.8)) and not m.get("warned"):
        days_left = (dt.date(dt.date.today().year + (dt.date.today().month == 12),
                             dt.date.today().month % 12 + 1, 1) - dt.date.today()).days
        sent = notify(f"⚠️ Budget alert: ${m['usd']:.2f} of ${limit:.2f} used this month",
               f"The bot has used **{m['usd'] / limit:.0%}** of your monthly budget "
               f"(**${m['usd']:.2f} of ${limit:.2f}**, {m['videos']} videos, {days_left} days left).\n\n"
               f"It will pause automatically at ${limit:.2f}. To allow more, raise `budget.monthly_usd` in "
               f"`config.yaml`; to slow down, remove a `cron` line in `.github/workflows/generate.yml`.")
        m["warned"] = sent
        SPEND.write_text(json.dumps(data, indent=2))
    return cost
