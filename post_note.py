"""Repost the music note when it's due.

In ListenBrainz mode, the song is your most-played track of the past 7 days,
re-checked at every repost; otherwise it's the fixed song from setup.

launchd runs this every hour. It does nothing (and makes no network calls)
unless the last post is older than `repost_after_hours` from config.json.

  post_note.py           post only if due
  post_note.py --force   post right now
  post_note.py --status  show what the bot is doing
"""
import argparse
import sys
import time

from instagrapi.exceptions import ChallengeError, LoginRequired
from instagrapi.mixins.note import NoteAudience

import listenbrainz
import music
import stats
from common import (CONFIG, HERE, SESSION, STATE, fmt_ms, log, new_client, notify,
                    read_json, save_session, write_json)

FAIL_RETRY_SECONDS = 2 * 3600  # after an error, wait 2h before trying again
AUTH_ERRORS = (LoginRequired, ChallengeError)


def post(cl, cfg):
    audience = (NoteAudience.CLOSE_FRIENDS if cfg.get("audience") == "close_friends"
                else NoteAudience.MUTUAL_FOLLOWERS)
    return cl.create_music_note(
        track=cfg["track"],
        text=cfg.get("text", ""),
        audience=audience,
        start_time=cfg["start_time_ms"],
        duration=cfg.get("duration_ms", 30000),
    )


def update_from_history(cl, cfg):
    """Switch to this week's most-played song if it changed, and refresh the stats text.
    Never fatal: if ListenBrainz or the Instagram match fails, the current song (and its
    last stats text) are reposted instead."""
    try:
        week = listenbrainz.week_summary(cfg["listenbrainz_user"])
    except listenbrainz.ListenBrainzError as e:
        log(f"ListenBrainz unavailable ({e}); reposting the current song.")
        return
    if not week["top"]:
        log("No plays on ListenBrainz in the past 7 days; keeping the current song.")
    else:
        t = week["top"][0]
        if t["key"] != cfg.get("top_key"):  # for the 👑 streak: when this song became #1
            cfg.update(top_key=t["key"], top_since=time.time())
        if t["key"] != cfg.get("current_key"):
            found = music.match(cl, t["name"], t["artist"])
            if found:
                cfg.update(track=found, start_time_ms=music.highlight_start(found), current_key=t["key"])
                log(f'New top song this week ({t["plays"]} plays): {t["name"]} - {t["artist"]} '
                    f'-> Instagram track "{found["title"]}" by {found["display_artist"]}')
            else:
                log(f'This week\'s top song "{t["name"]}" by {t["artist"]} isn\'t in Instagram\'s music library; keeping the current song.')
    keys = stats.keys_for(cfg)
    if keys:
        cfg["text"] = stats.render(keys, week, cfg)
    write_json(CONFIG, cfg, private=True)


def run(force=False):
    cfg = read_json(CONFIG, None)
    if not cfg or not SESSION.exists():
        log("Not set up yet: run ./notebot.sh setup")
        return 1

    state = read_json(STATE, {})
    now = time.time()
    if not force:
        if state.get("needs_setup"):
            return 0  # already notified; wait for the user to re-run setup
        if now < state.get("last_post", 0) + cfg["repost_after_hours"] * 3600:
            return 0
        if now - state.get("last_failure", 0) < FAIL_RETRY_SECONDS:
            return 0

    cl = new_client()
    cl.load_settings(SESSION)
    try:
        if cfg.get("source") == "listenbrainz":
            update_from_history(cl, cfg)
        song = f'{cfg["track"]["title"]} - {cfg["track"]["display_artist"]}'
        note = post(cl, cfg)
    except AUTH_ERRORS as e:
        state.update(needs_setup=True, last_failure=now)
        write_json(STATE, state)
        log(f"Instagram rejected the saved login ({type(e).__name__}: {e}). Run setup again.")
        notify("Insta note bot", f"Instagram logged the bot out. Run: {HERE}/notebot.sh setup")
        return 2
    except Exception as e:
        state["last_failure"] = now
        write_json(STATE, state)
        log(f"Repost failed ({type(e).__name__}: {e}). Will retry in 2h.")
        notify("Insta note bot", "Couldn't repost your note; retrying in 2h. Check bot.log.")
        return 1

    save_session(cl)  # keep refreshed cookies
    write_json(STATE, {"last_post": now, "last_note_id": str(note.id)})
    log(f"Posted music note {note.id}: {song} @ {fmt_ms(cfg['start_time_ms'])} \"{cfg.get('text', '')}\"")
    return 0


def status():
    cfg = read_json(CONFIG, None)
    state = read_json(STATE, {})
    if not cfg:
        print("Not set up yet: run ./notebot.sh setup")
        return
    t = cfg["track"]
    if cfg.get("source") == "listenbrainz":
        print(f'Source:    ListenBrainz ({cfg["listenbrainz_user"]}): most-played song of the past 7 days')
        try:
            top = listenbrainz.top_tracks(cfg["listenbrainz_user"], limit=3)
            for i, x in enumerate(top, 1):
                print(f'           {i}. {x["name"]} - {x["artist"]} ({x["plays"]} plays)')
            if not top:
                print("           (no plays logged this week)")
        except listenbrainz.ListenBrainzError as e:
            print(f"           (couldn't reach ListenBrainz: {e})")
    print(f'On note:   {t["title"]} - {t["display_artist"]} (from {fmt_ms(cfg["start_time_ms"])})')
    keys = stats.keys_for(cfg) if cfg.get("source") == "listenbrainz" else []
    if keys:
        print(f"Stats:     ({stats.style_of(cfg)}) " + ", ".join(f"{stats.EMOJI[k]} {d}" for k in keys for k2, e, d in stats.CATALOG if k2 == k))
    print(f'Note text: "{cfg.get("text", "")}" (as last posted)')
    print(f'Audience:  {cfg.get("audience", "mutual_followers").replace("_", " ")}')
    last = state.get("last_post")
    if last:
        nxt = last + cfg["repost_after_hours"] * 3600
        print(f"Last post: {time.strftime('%a %b %d %H:%M', time.localtime(last))}")
        print(f"Next post: {time.strftime('%a %b %d %H:%M', time.localtime(nxt))} (or the next time the Mac is awake after that)")
    else:
        print("Last post: never; it will post on the next hourly check")
    if state.get("needs_setup"):
        print("!! Instagram logged the bot out. Run ./notebot.sh setup")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args()
    if args.status:
        status()
        sys.exit(0)
    sys.exit(run(force=args.force))
