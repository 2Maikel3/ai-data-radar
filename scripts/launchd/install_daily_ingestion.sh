#!/bin/zsh
# Render the launchd plist for this checkout and load it for the current user.
# Usage: scripts/launchd/install_daily_ingestion.sh [HOUR] [MINUTE]
# Runs at HOUR:MINUTE, on the first wake after it if the Mac was asleep, and at
# login/boot; the job itself skips if today's run already finished.
# Uninstall: launchctl bootout gui/$(id -u)/com.aidataradar.daily-ingestion
set -euo pipefail

HOUR="${1:-7}"
MINUTE="${2:-30}"
LABEL="com.aidataradar.daily-ingestion"
SCRIPT_DIR="${0:A:h}"
PROJECT_ROOT="${SCRIPT_DIR:h:h}"
TARGET="$HOME/Library/LaunchAgents/$LABEL.plist"

mkdir -p "$PROJECT_ROOT/storage/logs" "$HOME/Library/LaunchAgents"

escaped_root="${PROJECT_ROOT//&/&amp;}"
sed -e "s|__PROJECT_ROOT__|${escaped_root//&/\\&}|g" \
    -e "s|__HOUR__|$HOUR|" \
    -e "s|__MINUTE__|$MINUTE|" \
    "$SCRIPT_DIR/$LABEL.plist.template" > "$TARGET"

plutil -lint "$TARGET"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$TARGET"
echo "Installed $TARGET (daily at $HOUR:$MINUTE, or at login/wake if missed)"
