#!/bin/bash
set -euo pipefail
umask 077
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
APP="$HOME/Library/Application Support/PersonalCloud"
if [[ ! -f "$APP/Backup.command" ]]; then echo "Install Personal Cloud first."; exit 1; fi
LABEL=local.personalcloud.backup
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
read -r -p "Full path of folder to back up every day (no surrounding quotes): " FOLDER
if [[ ! -d "$FOLDER" ]]; then echo "Choose an existing folder."; exit 1; fi
FOLDER="$(cd "$FOLDER" && pwd -P)"
case "$FOLDER" in /|"$HOME"|"$APP"|"$APP/"*) echo "Choose a specific data folder."; exit 1;; esac
read -r -p "Schedule daily at 8:00 PM and run the first backup now? [y/N] " ANSWER
[[ "$ANSWER" == y || "$ANSWER" == Y ]] || exit 0
python3 - "$APP" "$PLIST" "$LABEL" "$FOLDER" <<'PY'
import plistlib,sys
app,plist,label,folder=sys.argv[1:]
with open(plist,'wb') as f:
    plistlib.dump({'Label':label,'ProgramArguments':['/bin/bash',app+'/Backup.command',folder],'StartCalendarInterval':{'Hour':20,'Minute':0},'StandardOutPath':app+'/backup.log','StandardErrorPath':app+'/backup-error.log'},f)
PY
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
launchctl kickstart "gui/$(id -u)/$LABEL"
echo "Scheduled daily backup at 8:00 PM (Mac's local time, while logged in). See $APP/backup.log."
