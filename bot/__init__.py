import pathlib
import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_config(path=None):
    with open(path or ROOT / "config.yaml") as f:
        return yaml.safe_load(f)


def log(*args):
    print("[bot]", *args, flush=True)
