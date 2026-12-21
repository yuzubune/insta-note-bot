# Insta Note Bot

Keeps an Instagram **music note** up permanently by reposting it before it expires after 24 hours.
It can also pick the song for you: your **most-played song of the past 7 days** (from Spotify, through
ListenBrainz), with weekly listening stats as the note text.

```
🎵 Midnight City · M83
🔁14 · 🎧15/168h · 🎤M83 · 📈+12%
```

Runs on a **Mac** in the background (it checks once an hour and reposts when the note is due).

> [!WARNING]
> This uses [instagrapi](https://github.com/subzeroid/instagrapi), an **unofficial** Instagram API.
> Automating your account is against Instagram's terms. Instagram may ask for a security check,
> lock the account temporarily, or worse. Posting a note about once every 12–22 hours is low volume, but
> the risk isn't zero. Use it at your own risk. Instagram also changes its private API often, so this
> can stop working until instagrapi is updated.

## Requirements

- macOS
- Python 3.11 or newer (`python3 --version`; if it's older, run `brew install python@3.12` or get it from python.org)
- For the auto-picked song: a free [ListenBrainz](https://listenbrainz.org) account connected to your Spotify

## Install

```sh
git clone <this repo's URL> ~/InstaNoteBot
cd ~/InstaNoteBot
./notebot.sh install
```

## Set up

### 1. (Optional) Connect Spotify to ListenBrainz

Skip this step if you just want one fixed song.

1. Make an account: https://listenbrainz.org/login/
2. Connect Spotify: https://listenbrainz.org/settings/music-services/details/, then **Spotify**, then pick the
   option that records your listening history.

ListenBrainz only sees plays from after you connect, and Spotify plays can show up a few hours late.
No API key is needed. The bot reads your public listening history.

### 2. Run setup

Run this in the **Terminal app**, because it asks for your password:

```sh
./notebot.sh setup
```

It walks you through:

- **Instagram login.** Your password is used once and **never saved**. Only the login session is kept,
  in `session.json`, which only your user account can read. If Instagram texts or emails you a code, type it in.
- **Song source.**
  - Option 1: your top song of the week, via ListenBrainz.
  - Option 2: one song you choose.
- **Note text.** Pick the weekly stats to show (see below), or no text.
- **Who sees it.** Followers you follow back, or Close Friends only.
- **How often to repost.** Must be under 24 hours. 12 to 22 works well.
- **A test post.** Open your notes in the Instagram DMs tab and check that the song plays.

### 3. Turn it on

```sh
./notebot.sh start
```

That's it. It keeps running after restarts. Your Mac needs to be on or asleep (not shut down) for it to repost.
If the Mac was asleep when the note was due, the bot reposts within an hour of it waking up.

## Commands

| Command | What it does |
|---|---|
| `./notebot.sh install` | One time: set up Python and install dependencies |
| `./notebot.sh setup` | Log in, choose the song source, stats and timing, and optionally test-post |
| `./notebot.sh stats` | Change which stats show as the note text (no login needed) |
| `./notebot.sh start` | Turn on automatic reposting |
| `./notebot.sh stop` | Turn it off (your current note then expires normally) |
| `./notebot.sh now` | Repost right now |
| `./notebot.sh status` | Show this week's top songs, what's on your note, and the next repost time |
| `./notebot.sh log` | Show recent activity |

## Stats

Choose a style, then pick stats in the order you want them shown:

- **emoji**: up to 4 stats, e.g. `🔁14 · 🎧15/168h · 🎤M83 · 📈+12%`
- **words**: up to 2 stats, e.g. `14 plays this week · listened 15 of 168 hours`

| # | Stat | Emoji | Words |
|---|---|---|---|
| 1 | Plays of the song on your note | 🔁14 | 14 plays this week |
| 2 | Hours listened (out of 168 in a week) | 🎧15/168h | listened 15 of 168 hours |
| 3 | Most-played artist | 🎤M83 | top artist: M83 |
| 4 | Most-played album | 💿Hurry Up, We're Dreaming | top album: … |
| 5 | Total songs played | ▶️412 | 412 songs played |
| 6 | Different songs played | 🎶138 | 138 different songs |
| 7 | Different artists played | 👥52 | 52 different artists |
| 8 | Days this song has been your #1 | 👑3d | #1 for 3 days |
| 9 | Hour you listen most | 🕐11pm | most active at 11pm |
| 10 | Listening time vs last week | 📈+12% / 📉-8% | listening up 12% vs last week |

- Everything covers a rolling 7 days.
- Long artist and album names are trimmed with "…" so the text fits Instagram's 60-character limit.
- A stat with no data yet is left out. For example, 📈 needs two full weeks of ListenBrainz history.

## How it works

- Every hour, macOS runs `post_note.py` (a LaunchAgent). It does nothing until the note is due.
- When the note is due, the bot fetches your last two weeks of plays from ListenBrainz. It then finds your most-played song of
  the last 7 days in Instagram's music library and posts it, starting at Instagram's suggested clip
  (usually the chorus), with the stats as text.
- The matcher prefers the original recording. It only picks a remix, live or sped-up version if that's what
  you actually played.
- **Fallbacks:** the note is never left to expire.
  - Your top song isn't on Instagram: it keeps reposting the current song.
  - You have no plays this week: same.
  - ListenBrainz is down: same.
- If Instagram logs the bot out, you get a Mac notification. Run `./notebot.sh setup` again.
- If a post fails for any other reason, it retries every 2 hours.

## Files

| File | |
|---|---|
| `notebot.sh` | The command you run |
| `setup.py` | Interactive setup and the stats picker |
| `post_note.py` | The hourly repost job |
| `listenbrainz.py` | Reads your listening history |
| `music.py` | Searches Instagram's music and matches songs |
| `stats.py` | Note text stats and formatting |
| `session.json`, `config.json`, `state.json`, `*.log` | **Your personal data.** Created by setup, git-ignored. Never share `session.json`: it's your Instagram login. |

## Uninstall

```sh
./notebot.sh stop
rm -rf ~/InstaNoteBot
```

## License

MIT. See [LICENSE](LICENSE). Not affiliated with Instagram, Meta, Spotify or ListenBrainz.
