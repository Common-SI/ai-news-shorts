import os

for _k in [k for k, v in os.environ.items() if k.startswith(("ANTHROPIC_", "ELEVENLABS_", "YT_", "IG_")) and v == ""]:
    del os.environ[_k]  # GitHub passes unset secrets/variables as empty strings
import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_config(path=None):
    with open(path or ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


def log(*args):
    print("[bot]", *args, flush=True)
