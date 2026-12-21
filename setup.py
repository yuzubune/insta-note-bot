"""One-time interactive setup: log in, choose the song source, write config.json.

Your Instagram password is used once to log in and is never saved. Only the
resulting session (session.json) is kept.
"""
import getpass
import sys

from instagrapi.exceptions import TwoFactorRequired

import argparse
import time

import listenbrainz
import music
import stats
from common import (CONFIG, SESSION, STATE, fmt_ms, new_client, read_json,
                    save_session, write_json)

NOTE_MAX_CHARS = 60


def ask(prompt, default=""):
    val = input(f"{prompt}{f' [{default}]' if default else ''}: ").strip()
    return val or default


def yes(prompt, default=True):
    val = input(f"{prompt} [{'Y/n' if default else 'y/N'}]: ").strip().lower()
    return default if not val else val.startswith("y")


def login():
    cl = new_client()
    if SESSION.exists():
        cl.load_settings(SESSION)
        try:
            me = cl.account_info()
            print(f"Using saved Instagram login for @{me.username}.")
            return cl
        except Exception:
            print("Saved login no longer works; signing in again.")
            uuids = cl.get_settings().get("uuids")
            cl = new_client()
            if uuids:
                cl.set_uuids(uuids)  # keep looking like the same device

    username = ask("Instagram username").lstrip("@")
    password = getpass.getpass("Instagram password (used once, not saved): ")
    try:
        cl.login(username, password)
    except TwoFactorRequired:
        code = ask("Two-factor code (from your authenticator app or SMS)")
        cl.login(username, password, verification_code=code)
    # If Instagram sends a security check code by email/SMS, instagrapi asks for it here.
    save_session(cl)
    print(f"Logged in as @{username}. Session saved.")
    return cl


def pick_song(cl):
    while True:
        query = ask("Search Instagram's music (title and/or artist)")
        if not query:
            continue
        results = music.search(cl, query, verbose=True)
        if not results:
            print("No results; try different words.")
            continue
        for i, t in enumerate(results, 1):
            length = fmt_ms(t["duration_in_ms"]) if t.get("duration_in_ms") else "?"
            print(f"  {i:2}. {t['title']} - {t['display_artist']} ({length})")
        choice = ask("Pick a number (or press Enter to search again)")
        if choice.isdigit() and 1 <= int(choice) <= len(results):
            return results[int(choice) - 1]


def parse_time(text):
    """'1:23' or '83' -> milliseconds."""
    if ":" in text:
        m, s = text.split(":", 1)
        return (int(m) * 60 + int(s)) * 1000
    return int(text) * 1000


def pick_start(track):
    default = fmt_ms(music.highlight_start(track))
    print("Notes play a 30-second clip. Instagram's suggested start (usually the chorus) is "
          f"{default}.")
    while True:
        try:
            ms = parse_time(ask("Start the clip at (m:ss)", default))
        except ValueError:
            print("Use m:ss, like 1:05.")
            continue
        total = track.get("duration_in_ms") or 0
        if total and ms > max(total - 30000, 0):
            print(f"That's too close to the end (song is {fmt_ms(total)}).")
            continue
        return ms


def setup_listenbrainz(existing):
    old = (existing or {}).get("listenbrainz_user")
    if old and yes(f"Keep using ListenBrainz account {old}?"):
        return old
    print("""
ListenBrainz setup (one time, free, no API key needed):
  1. Make an account:        https://listenbrainz.org/login/
  2. Connect Spotify:        https://listenbrainz.org/settings/music-services/details/
                             -> Spotify -> choose the option that records your listening history
  It only sees plays from after you connect, and Spotify plays can show up a few hours late.
""")
    while True:
        user = ask("ListenBrainz username")
        try:
            total = listenbrainz.check_user(user)
            print(f"Found {user} ({total} plays recorded so far).")
            return user
        except listenbrainz.ListenBrainzError as e:
            print(f"ListenBrainz said: {e}. Check the username and try again.")


def pick_stats(week, cfg, current=None):
    """Interactive picker with a live preview from this week's real numbers.
    Sets cfg["stats_style"] and returns the picked stat keys."""
    vals = stats.raw(week, cfg)
    print("\nNote text style:\n"
          f"  1. emoji, up to {stats.STYLES['emoji']} stats   e.g. 🔁47 · 🎧31/168h · 🎤Röyksopp · 📈+12%\n"
          f"  2. words, up to {stats.STYLES['words']} stats   e.g. 47 plays this week · top artist: Röyksopp")
    style = "words" if ask("Choose 1 or 2", "2" if stats.style_of(cfg) == "words" else "1") == "2" else "emoji"
    cfg["stats_style"] = style
    limit = stats.STYLES[style]

    print(f"\nPick up to {limit} stats, in the order you want them shown.")
    for i, (k, e, desc) in enumerate(stats.CATALOG, 1):
        it = stats.item(k, vals.get(k), style)
        now = it[0] + it[1] if it else "(no data yet)"
        print(f"  {i:2}. {e}  {desc:<37} now: {now}")
    print("   0. no text, just the song")
    keys = [k for k, _, _ in stats.CATALOG]
    start = (current if current is not None else stats.DEFAULT)[:limit]
    default = ",".join(str(keys.index(k) + 1) for k in start if k in keys) or "0"
    while True:
        ans = ask(f"Your picks, e.g. {'1,2,3,10' if limit >= 4 else '1,3'}", default).replace(" ", "")
        if ans == "0":
            print("No text: the note will just show the song.")
            return []
        try:
            nums = [int(x) for x in ans.split(",") if x]
            assert nums and all(n >= 1 for n in nums)
            picks = [keys[n - 1] for n in nums]
        except (ValueError, IndexError, AssertionError):
            print(f"Use numbers from 1 to {len(keys)}, separated by commas.")
            continue
        picks = list(dict.fromkeys(picks))  # drop repeats, keep order
        if len(picks) > limit:
            print(f"That's {len(picks)}; the {style} style fits at most {limit}.")
            continue
        preview = stats.compose(picks, vals, style)
        print(f"Preview: {preview or '(nothing to show yet; fills in as plays come in)'}"
              f"   [{stats.utf16_len(preview)}/{stats.NOTE_LIMIT} chars]")
        if "vs_last_week" in picks and vals.get("vs_last_week") is None:
            print("  (📈 shows up once ListenBrainz has two full weeks of your plays.)")
        if yes("Use these?"):
            return picks


def configure_history(cl, existing):
    user = setup_listenbrainz(existing)
    cfg = {"source": "listenbrainz", "listenbrainz_user": user, "text": ""}
    week = listenbrainz.week_summary(user)
    top = week["top"][:5]
    if top:
        cfg.update(top_key=top[0]["key"], top_since=time.time())
        print("\nYour most-played songs of the past 7 days:")
        for i, t in enumerate(top, 1):
            print(f"  {i}. {t['name']} - {t['artist']} ({t['plays']} plays)")
        found = music.match(cl, top[0]["name"], top[0]["artist"])
        if found:
            print(f'Found #1 on Instagram: "{found["title"]}" by {found["display_artist"]} '
                  f"(clip from {fmt_ms(music.highlight_start(found))}).")
            cfg.update(track=found, start_time_ms=music.highlight_start(found), current_key=top[0]["key"])
            cfg["stats"] = pick_stats(week, cfg, (existing or {}).get("stats"))
            return cfg
        print(f"Couldn't find \"{top[0]['name']}\" in Instagram's music library.")
    else:
        print("\nNo plays from the past 7 days on ListenBrainz yet. If you just connected Spotify, "
              "give it a few hours of listening and it'll catch up.")
    print("Pick a starting song to use until your top song can be matched:")
    track = pick_song(cl)
    cfg.update(track=track, start_time_ms=pick_start(track))
    cfg["stats"] = pick_stats(week, cfg, (existing or {}).get("stats"))
    return cfg


def change_stats():
    """./notebot.sh stats: change just the stats (no Instagram login needed)."""
    cfg = read_json(CONFIG, None)
    if not cfg or cfg.get("source") != "listenbrainz":
        print("Stats need the ListenBrainz song source. Run ./notebot.sh setup and choose option 1.")
        return 1
    week = listenbrainz.week_summary(cfg["listenbrainz_user"])
    cfg["stats"] = pick_stats(week, cfg, stats.keys_for(cfg))
    cfg.pop("text_mode", None)
    write_json(CONFIG, cfg, private=True)
    print("Saved. It shows on the next repost; run ./notebot.sh now to update the note right away.")
    return 0


def configure_fixed(cl):
    track = pick_song(cl)
    start_ms = pick_start(track)
    while True:
        text = input(f"Note text, optional, max {NOTE_MAX_CHARS} chars (Enter for none): ").strip()
        if len(text) <= NOTE_MAX_CHARS:
            break
        print(f"That's {len(text)} characters; the limit is {NOTE_MAX_CHARS}.")
    return {"source": "fixed", "track": track, "start_time_ms": start_ms, "text": text}


def configure(cl, existing):
    was_history = (existing or {}).get("source") == "listenbrainz"
    print("\nWhere should the song come from?\n"
          "  1. Your most-played song of the past week, via ListenBrainz (updates itself)\n"
          "  2. One song you pick (always the same)")
    choice = ask("Choose 1 or 2", "1" if was_history or not existing else "2")
    cfg = configure_history(cl, existing) if choice != "2" else configure_fixed(cl)

    close = yes("Share with Close Friends only? (No = followers you follow back)", default=False)
    hours = float(ask("Repost every how many hours (must be under 24)", "22"))
    if not 1 <= hours < 24:
        print("Using 22 hours.")
        hours = 22.0
    cfg.update(duration_ms=30000, audience="close_friends" if close else "mutual_followers",
               repost_after_hours=hours)
    write_json(CONFIG, cfg, private=True)
    print(f"Saved. Current song: {cfg['track']['title']} - {cfg['track']['display_artist']}.")
    return cfg


def main():
    print("== Instagram music-note bot setup ==\n")
    cl = login()

    existing = read_json(CONFIG, None)
    if not existing or yes("Change the song settings?", default=False):
        configure(cl, existing)

    state = read_json(STATE, {})
    state.pop("needs_setup", None)
    state.pop("last_failure", None)
    write_json(STATE, state)

    if yes("\nPost the note now as a test? (replaces your current note)"):
        import post_note
        if post_note.run(force=True) == 0:
            print("\nDone. Check your Instagram notes in the DMs tab and make sure the song plays.")
        else:
            print("\nThe test post failed; see the message above.")
            return 1
    print("Next: ./notebot.sh start   (turns on the automatic reposting)")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", action="store_true", help="only change the note's stats")
    args = ap.parse_args()
    try:
        sys.exit(change_stats() if args.stats else main())
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(1)
