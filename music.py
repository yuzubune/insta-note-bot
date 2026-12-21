"""Instagram music search, and matching a song by title/artist to an Instagram track."""
import re

TRACK_KEYS = ("id", "audio_asset_id", "audio_cluster_id", "title", "display_artist",
              "highlight_start_times_in_ms", "duration_in_ms")
STOPWORDS = {"the", "and", "a", "feat", "ft", "with", "x"}
# Alternate versions we shouldn't pick unless the song you played is one of them.
VERSION_WORDS = ("remix", "live", "sped up", "slowed", "acoustic", "instrumental", "karaoke",
                 "cover", "reverb", "nightcore", "edit", "version")


def find_tracks(obj, out):
    """Collect track-like dicts from a raw API response (fallback search path)."""
    if isinstance(obj, dict):
        if obj.get("audio_cluster_id") and obj.get("title") and (obj.get("audio_asset_id") or obj.get("id")):
            out.append(obj)
        for v in obj.values():
            find_tracks(v, out)
    elif isinstance(obj, list):
        for v in obj:
            find_tracks(v, out)
    return out


def search(cl, query, verbose=False):
    try:
        tracks = [t.model_dump() if hasattr(t, "model_dump") else t.dict() for t in cl.search_music(query)]
    except Exception as e:
        if verbose:
            print(f"(main search failed: {type(e).__name__}; trying the other search endpoint)")
        tracks = find_tracks(cl.music_search_v2(query), [])
    seen, unique = set(), []
    for t in tracks:
        k = str(t.get("audio_asset_id") or t.get("id"))
        if k not in seen:
            seen.add(k)
            unique.append({k2: t.get(k2) for k2 in TRACK_KEYS})
    return unique[:10]


def highlight_start(track):
    """Instagram's suggested clip start (usually the chorus), in ms."""
    h = track.get("highlight_start_times_in_ms") or []
    return int(h[0]) if h else 0


def norm(s):
    """'Song (feat. X) - Remastered 2011' -> 'song'."""
    s = (s or "").lower()
    s = re.sub(r"\s*[\(\[].*?[\)\]]", "", s)  # (feat. ...), [Live], (Remastered)
    s = re.sub(r"\s+-\s+.*$", "", s)          # " - Remastered 2011", " - Radio Edit"
    s = re.sub(r"\s+(feat|ft|featuring)\b.*$", "", s)  # bare "LOVE. FEAT. ZACARI."
    s = re.sub(r"[^\w\s]", "", s)
    return " ".join(s.split())


def _artist_overlap(a, b):
    if not a or not b:
        return False
    if a in b or b in a:
        return True
    return bool((set(a.split()) - STOPWORDS) & (set(b.split()) - STOPWORDS))


def _version_words(text):
    text = (text or "").lower()
    return {w for w in VERSION_WORDS if re.search(rf"\b{w}\b", text)}


def match(cl, title, artist):
    """Best Instagram track for a title/artist, or None if nothing plausibly matches.

    Candidates must share the title and an artist name. Among those, exact title and
    exact artist score higher, and alternate versions (remix, live, sped up...) score
    lower unless the played title is that version too."""
    nt, na = norm(title), norm(artist)
    played_versions = _version_words(title)
    scored = []
    for i, t in enumerate(search(cl, f"{nt} {na}")):
        tt, ta = norm(t["title"]), norm(t["display_artist"])
        title_ok = tt == nt or tt.startswith(nt + " ") or nt.startswith(tt + " ")
        if not (title_ok and _artist_overlap(na, ta)):
            continue
        score = (4 if tt == nt else 0) + (2 if ta == na else 0)
        versions = _version_words(t["title"])
        if versions - played_versions:
            score -= 5  # a remix/live/sped-up version you didn't play
        elif played_versions and versions == played_versions:
            score += 3  # the same alternate version you did play
        scored.append((score, -i, t))  # ties go to Instagram's own ranking
    return max(scored, key=lambda x: x[:2])[2] if scored else None
