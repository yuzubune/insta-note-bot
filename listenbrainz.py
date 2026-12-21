"""ListenBrainz client: your most-played tracks over the past 7 days.

Uses the public listens endpoint (no token or API key needed) and counts plays
over a rolling 7-day window.
"""
import re
import time
from collections import Counter
from urllib.parse import quote

import requests

API = "https://api.listenbrainz.org"
PAGE = 1000      # API maximum per request
MAX_PAGES = 5    # up to 5000 plays/week before we stop counting


class ListenBrainzError(Exception):
    pass


def _get(path, params=None):
    try:
        r = requests.get(API + path, params=params, headers={"User-Agent": "InstaNoteBot/1.0"}, timeout=20)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise ListenBrainzError(f"couldn't reach ListenBrainz ({type(e).__name__})") from e
    if r.status_code != 200:
        raise ListenBrainzError(data.get("error") or f"HTTP {r.status_code}")
    return data


def check_user(user):
    """Return the user's total listen count, or raise ListenBrainzError (e.g. unknown user)."""
    return _get(f"/1/user/{quote(user)}/listen-count")["payload"]["count"]


def recent_listens(user, days=7):
    """(listens newer than `days` ago newest first, timestamp of the user's oldest listen ever)."""
    cutoff = time.time() - days * 86400
    out, max_ts, oldest = [], None, None
    for _ in range(MAX_PAGES):
        params = {"count": PAGE}
        if max_ts:
            params["max_ts"] = max_ts
        payload = _get(f"/1/user/{quote(user)}/listens", params)["payload"]
        oldest = oldest or payload.get("oldest_listen_ts")
        listens = payload["listens"]
        for listen in listens:
            if listen["listened_at"] <= cutoff:
                return out, oldest
            out.append(listen)
        if len(listens) < PAGE:
            return out, oldest
        max_ts = listens[-1]["listened_at"]
    return out, oldest


def _duration_ms(m):
    info = m.get("additional_info") or {}
    return info.get("duration_ms") or (info.get("duration") or 0) * 1000


def _listen_time(listens):
    """Total listening time; plays with no recorded length get the average of the rest."""
    known = [d for d in (_duration_ms(l.get("track_metadata") or {}) for l in listens) if d]
    return int(sum(known) / len(known) * len(listens)) if known else 0


def primary_artist(m):
    """Main credited artist: 'Röyksopp feat. Susanne Sundfør' -> 'Röyksopp'."""
    names = (m.get("additional_info") or {}).get("artist_names")
    if names:
        return names[0]
    # Only strip "feat." credits: splitting on "&" or "," would break "Simon & Garfunkel"
    # and "Tyler, The Creator".
    return re.split(r"\s+(?:feat\.?|ft\.?|featuring)\s+", m.get("artist_name") or "", flags=re.I)[0].strip()


def week_summary(user):
    """Stats for the past 7 days (plus last week's listening time, for comparison).

    Returns {"top": [{"name", "artist", "plays", "key"}, ...] most played first,
             "plays": {key: count}, "total_ms", "top_artist", "top_album", "total_plays",
             "unique_songs", "unique_artists", "peak_hour" (0-23),
             "prev_total_ms" (None if history doesn't cover the whole previous week)}
    """
    from music import norm  # same normalization as the Instagram matcher
    now = time.time()
    listens, oldest = recent_listens(user, days=14)
    week_cut = now - 7 * 86400
    valid = [l for l in listens
             if (l.get("track_metadata") or {}).get("track_name") and (l.get("track_metadata") or {}).get("artist_name")]
    this_week = [l for l in valid if l["listened_at"] > week_cut]
    last_week = [l for l in valid if l["listened_at"] <= week_cut]

    counts, display, artists, albums, hours = Counter(), {}, Counter(), Counter(), Counter()
    album_names = {}
    for listen in this_week:
        m = listen["track_metadata"]
        name, artist = m["track_name"], m["artist_name"]
        k = f"{artist.lower()}\t{norm(name)}"  # "Song" and "Song - Remastered" count together
        counts[k] += 1
        display.setdefault(k, (name, artist))
        artists[primary_artist(m)] += 1
        album = (m.get("release_name") or "").strip()
        if album:
            albums[album.lower()] += 1
            album_names.setdefault(album.lower(), album)
        hours[time.localtime(listen["listened_at"]).tm_hour] += 1  # this Mac's time zone

    # Only compare weeks once ListenBrainz has your plays from the whole previous week.
    full_prev_week = oldest is not None and oldest <= now - 14 * 86400
    return {
        "top": [{"name": display[k][0], "artist": display[k][1], "plays": n, "key": k}
                for k, n in counts.most_common()],
        "plays": dict(counts),
        "total_ms": _listen_time(this_week),
        "top_artist": artists.most_common(1)[0][0] if artists else None,
        "top_album": album_names[albums.most_common(1)[0][0]] if albums else None,
        "total_plays": len(this_week),
        "unique_songs": len(counts),
        "unique_artists": len(artists),
        "peak_hour": hours.most_common(1)[0][0] if hours else None,
        "prev_total_ms": _listen_time(last_week) if full_prev_week else None,
    }


def top_tracks(user, limit=5):
    return week_summary(user)["top"][:limit]
