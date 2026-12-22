import os

for _k, _v in list(os.environ.items()):
    if _k.startswith(("ANTHROPIC_", "ELEVENLABS_", "YT_", "IG_", "PIXABAY_", "PEXELS_")):
        _v = _v.strip().strip('"').strip("'").strip()  # stray spaces/quotes from copy-paste
        if _v:
            os.environ[_k] = _v
        else:
            del os.environ[_k]  # GitHub passes unset secrets/variables as empty strings
import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_config(path=None):
    with open(path or ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


def log(*args):
    print("[bot]", *args, flush=True)
