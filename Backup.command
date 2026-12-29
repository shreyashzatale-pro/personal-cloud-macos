#!/bin/bash
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
APP="$HOME/Library/Application Support/PersonalCloud"
CONF="$APP/rclone.conf"
if [[ ! -f "$CONF" ]]; then echo "Install and configure Personal Cloud first."; exit 1; fi
printf 'One-way backup: upload a folder, preserving old changed versions. No destination files are deleted.\n'
if [[ $# -eq 1 ]]; then SRC="$1"; else
  read -r -p "Type or paste the full folder path (no surrounding quotes): " SRC
fi
if [[ ! -d "$SRC" ]]; then echo "Not a folder."; exit 1; fi
SRC="$(cd "$SRC" && pwd -P)"
if [[ "$SRC" == "$HOME" || "$SRC" == / || "$SRC" == "$APP" || "$SRC" == "$APP/"* ]]; then echo "Choose a specific data folder, not your home/system/cloud app folder."; exit 1; fi
FOLDER="$(basename "$SRC")"
# Distinguish identically named folders from different source locations.
TAG="$(printf '%s' "$SRC" | shasum -a 256 | cut -c1-10)"
STAMP="$(date -u +%Y%m%d-%H%M%S)-$$"
LOCK="$APP/backup.lock"
if ! mkdir "$LOCK" 2>/dev/null; then echo "Another backup is running (or a previous backup was interrupted)."; exit 1; fi
trap 'rmdir "$LOCK"' EXIT
DEST="vault:Mac Backups/$FOLDER-$TAG"
VERSIONS="vault:Mac Backup Versions/$FOLDER-$TAG/$STAMP"
rclone --config "$CONF" copy "$SRC" "$DEST" --backup-dir "$VERSIONS" --exclude '.DS_Store' --progress --transfers 2 --checkers 4
echo "Backup complete: $DEST"
