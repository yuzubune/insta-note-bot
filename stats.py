"""Weekly listening stats for the note text.

Two styles:
  emoji  up to 4 stats   🔁47 · 🎧31/168h · 🎤Röyksopp · 📈+12%
  words  up to 2 stats   47 plays this week · top artist: Röyksopp
Stats are shown in the order picked and trimmed to fit Instagram's 60-character limit.
"""
import time

NOTE_LIMIT = 60
SEP = " · "
STYLES = {"emoji": 4, "words": 2}  # style -> max stats
WEEK_HOURS = 168

# key, emoji, description (shown in the picker)
CATALOG = [
    ("song_plays",     "🔁", "plays of the song on your note"),
    ("listen_time",    "🎧", "hours listened, out of 168 in a week"),
    ("top_artist",     "🎤", "your most-played artist"),
    ("top_album",      "💿", "your most-played album"),
    ("total_plays",    "▶️", "total songs played"),
    ("unique_songs",   "🎶", "different songs played"),
    ("unique_artists", "👥", "different artists played"),
    ("streak",         "👑", "days this song has been your #1"),
    ("peak_hour",      "🕐", "the hour you listen most"),
    ("vs_last_week",   "📈", "listening time vs last week"),
]
EMOJI = {k: e for k, e, _ in CATALOG}
DEFAULT = ["song_plays", "listen_time", "top_artist"]


def utf16_len(text):
    return len(text.encode("utf-16-le")) // 2  # emoji count as 2, like most apps count them


def _hours(ms):
    """Under 10 hours gets one decimal so a light week doesn't read as 0."""
    h = ms / 3_600_000
    return f"{h:.1f}".rstrip("0").rstrip(".") if h < 10 else str(round(h))


def _clock(h):
    return f"{h % 12 or 12}{'am' if h < 12 else 'pm'}"


def _s(n, word):
    return f"{n} {word}" + ("" if n == 1 else "s")


def raw(week, cfg, now=None):
    """Each stat's underlying value, or None when there's no data for it."""
    now = now or time.time()
    top = week["top"][0]["key"] if week["top"] else None
    streak = None
    if top and top == cfg.get("current_key") == cfg.get("top_key") and cfg.get("top_since"):
        streak = int((now - cfg["top_since"]) // 86400) + 1
    change = None
    if week.get("prev_total_ms") and week["total_ms"]:
        change = round((week["total_ms"] - week["prev_total_ms"]) / week["prev_total_ms"] * 100)
    return {
        "song_plays": week["plays"].get(cfg.get("current_key")) or None,
        "listen_time": week["total_ms"] or None,
        "top_artist": week["top_artist"],
        "top_album": week["top_album"],
        "total_plays": week["total_plays"] or None,
        "unique_songs": week["unique_songs"] or None,
        "unique_artists": week["unique_artists"] or None,
        "streak": streak,
        "peak_hour": week["peak_hour"],
        "vs_last_week": change,
    }


EMOJI_FORMAT = {
    "song_plays":     lambda v: ("🔁", str(v), False),
    "listen_time":    lambda v: ("🎧", f"{_hours(v)}/{WEEK_HOURS}h", False),
    "top_artist":     lambda v: ("🎤", v, True),
    "top_album":      lambda v: ("💿", v, True),
    "total_plays":    lambda v: ("▶️", str(v), False),
    "unique_songs":   lambda v: ("🎶", str(v), False),
    "unique_artists": lambda v: ("👥", str(v), False),
    "streak":         lambda v: ("👑", f"{v}d", False),
    "peak_hour":      lambda v: ("🕐", _clock(v), False),
    "vs_last_week":   lambda v: ("📉" if v < 0 else "📈", f"{v:+d}%", False),
}
WORDS_FORMAT = {
    "song_plays":     lambda v: ("", f"{_s(v, 'play')} this week", False),
    "listen_time":    lambda v: ("", f"listened {_hours(v)} of {WEEK_HOURS} hours", False),
    "top_artist":     lambda v: ("top artist: ", v, True),
    "top_album":      lambda v: ("top album: ", v, True),
    "total_plays":    lambda v: ("", f"{_s(v, 'song')} played", False),
    "unique_songs":   lambda v: ("", _s(v, "different song"), False),
    "unique_artists": lambda v: ("", _s(v, "different artist"), False),
    "streak":         lambda v: ("", f"#1 for {_s(v, 'day')}", False),
    "peak_hour":      lambda v: ("", f"most active at {_clock(v)}", False),
    "vs_last_week":   lambda v: ("", "same listening as last week" if v == 0 else
                                 f"listening {'up' if v > 0 else 'down'} {abs(v)}% vs last week", False),
}


def item(key, v, style):
    """(prefix, text, trimmable) for one stat. Only the text of names gets trimmed."""
    if v is None:
        return None
    return (WORDS_FORMAT if style == "words" else EMOJI_FORMAT)[key](v)


def _join(items):
    return SEP.join(p + t for p, t, _ in items)


def compose(keys, vals, style="emoji", limit=NOTE_LIMIT):
    """Join the picked stats; trim the longest name with '…' until it fits."""
    items = [list(it) for it in (item(k, vals.get(k), style) for k in keys) if it]
    while utf16_len(_join(items)) > limit:
        names = [it for it in items if it[2] and len(it[1].rstrip("…")) > 3]
        if not names:
            items.pop()  # nothing left to trim: drop the last stat
            continue
        longest = max(names, key=lambda it: utf16_len(it[1]))
        longest[1] = longest[1].rstrip("…")[:-1].rstrip() + "…"
    return _join(items)


def style_of(cfg):
    return cfg.get("stats_style", "emoji")


def render(keys, week, cfg, now=None):
    return compose(keys, raw(week, cfg, now), style_of(cfg))


def keys_for(cfg):
    """Stats configured for this note ([] = no text). Handles the older text_mode setting."""
    if "stats" in cfg:
        return cfg["stats"]
    return DEFAULT if cfg.get("text_mode") == "stats" else []
