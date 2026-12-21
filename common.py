"""Shared paths and helpers for the Instagram music-note bot."""
import json
import os
import subprocess
import time
from pathlib import Path

from instagrapi import Client

HERE = Path(__file__).resolve().parent
SESSION = HERE / "session.json"  # Instagram login session (secret: treat like a password)
CONFIG = HERE / "config.json"    # the song + note text to keep reposting
STATE = HERE / "state.json"      # when we last posted, failures
LOG = HERE / "bot.log"


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, data, private=False):
    tmp = path.with_suffix(".tmp")
    with open(tmp, "w") as f:
        json.dump(data, f, indent=2)
    if private:
        os.chmod(tmp, 0o600)
    tmp.replace(path)


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {msg}"
    print(line)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def notify(title, msg):
    """macOS notification banner. Args go through argv so quotes can't break the script."""
    subprocess.run(
        ["osascript",
         "-e", "on run argv",
         "-e", "display notification (item 2 of argv) with title (item 1 of argv)",
         "-e", "end run",
         title, msg],
        check=False, capture_output=True,
    )


def new_client():
    cl = Client()
    cl.delay_range = [1, 3]  # small human-ish pauses between requests
    return cl


def save_session(cl):
    cl.dump_settings(SESSION)
    os.chmod(SESSION, 0o600)


def fmt_ms(ms):
    s = int(ms) // 1000
    return f"{s // 60}:{s % 60:02d}"
