#!/bin/bash
# Control script for the Instagram music-note bot.
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
PY="$DIR/.venv/bin/python"
LABEL="local.instanotebot"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

loaded() { launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; }
# True only if the running job is this copy (not another clone on the same Mac).
loaded_here() { loaded && grep -q "<string>$DIR/post_note.py</string>" "$PLIST" 2>/dev/null; }

# Every command except install/help needs the virtualenv.
case "${1:-}" in
  install|""|help|-h|--help) ;;
  *) [ -x "$PY" ] || { echo "Run ./notebot.sh install first."; exit 1; } ;;
esac

case "${1:-}" in
  install)
    PYTHON="${PYTHON:-python3}"
    "$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null || {
      echo "Needs Python 3.11 or newer (found: $("$PYTHON" --version 2>&1))."
      echo "Install it from https://www.python.org/downloads/ or with: brew install python@3.12"
      exit 1
    }
    "$PYTHON" -m venv "$DIR/.venv"
    "$PY" -m pip install -q --upgrade pip
    "$PY" -m pip install -q -r "$DIR/requirements.txt"
    echo "Installed. Next: ./notebot.sh setup"
    ;;
  setup)
    "$PY" "$DIR/setup.py"
    ;;
  stats)
    "$PY" "$DIR/setup.py" --stats
    ;;
  start)
    [ -f "$DIR/config.json" ] || { echo "Run ./notebot.sh setup first."; exit 1; }
    mkdir -p "$HOME/Library/LaunchAgents"
    cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PY</string>
    <string>$DIR/post_note.py</string>
  </array>
  <key>WorkingDirectory</key><string>$DIR</string>
  <!-- Check hourly (and at login); the script only posts when the note is due. -->
  <key>StartInterval</key><integer>3600</integer>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>$DIR/launchd.log</string>
  <key>StandardErrorPath</key><string>$DIR/launchd.log</string>
</dict>
</plist>
EOF
    loaded && launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
    launchctl bootstrap "$DOMAIN" "$PLIST"
    echo "Started. Checks every hour; reposts when due. ./notebot.sh status to see the schedule."
    ;;
  stop)
    loaded && launchctl bootout "$DOMAIN/$LABEL" || true
    rm -f "$PLIST"
    echo "Stopped. Your current note will expire normally."
    ;;
  now)
    "$PY" "$DIR/post_note.py" --force
    ;;
  status)
    "$PY" "$DIR/post_note.py" --status
    if loaded_here; then echo "Auto-repost: ON"
    elif loaded; then echo "Auto-repost: OFF here (another copy of the bot is running on this Mac)"
    else echo "Auto-repost: OFF (./notebot.sh start)"; fi
    ;;
  log)
    tail -n "${2:-30}" "$DIR/bot.log" 2>/dev/null || echo "No log yet."
    ;;
  *)
    cat <<USAGE
Usage: ./notebot.sh <command>
  install  one time: create the Python environment and install dependencies
  setup    log in, pick the song and note text, optionally test-post
  stats    choose which weekly stats show as the note text
  start    turn on automatic reposting (survives restarts)
  stop     turn it off
  now      repost immediately
  status   show song, last/next post, on/off
  log      show recent activity
USAGE
    ;;
esac
