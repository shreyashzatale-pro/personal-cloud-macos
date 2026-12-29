#!/bin/bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
SOURCE="$PWD"
APP="$HOME/Library/Application Support/PersonalCloud"
CONF="$APP/rclone.conf"
LABEL="local.personalcloud.server"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if [[ "$(uname -s)" != Darwin ]]; then echo "This installer is for macOS."; exit 1; fi
printf '\nPersonal Cloud · Install on your Mac\n\n'
if ! command -v brew >/dev/null; then
  echo "First install Homebrew from https://brew.sh/ then run this installer again."
  exit 1
fi
if ! command -v rclone >/dev/null || ! command -v python3 >/dev/null; then
  echo "Installing required tools via Homebrew (Python and rclone)…"
  brew install python rclone
fi
PY="$(command -v python3)"
RC="$(command -v rclone)"
mkdir -p "$APP" "$HOME/Library/LaunchAgents"
chmod 700 "$APP"
for f in cloud.py index.html app.js style.css Backup.command ScheduleBackup.command Stop.command Start.command README.md; do
  if [[ "$SOURCE" != "$APP" ]]; then cp "$SOURCE/$f" "$APP/$f"; fi
done
chmod 700 "$APP/"*.command
if ! "$RC" --config "$CONF" listremotes | grep -Fxq 'vault:'; then
  cat <<'TXT'
Set up two rclone remotes in the interactive menu:
  1. New remote: gdrive     Type: drive (Google Drive)
     Use your Google account. For a dedicated new cloud, choose drive.file
     scope (rclone-created files only); follow the browser sign-in.
  2. New remote: vault      Type: crypt
     Remote to encrypt: gdrive:PersonalCloudEncrypted
     Filename encryption: standard. Directory encryption: true.
     Choose strong encryption password + optional salt, and keep both safe.
  3. Quit the rclone menu (q).
See README.md for full setup guidance. Never send your passwords to ChatGPT.
TXT
  "$RC" --config "$CONF" config
fi
if ! "$RC" --config "$CONF" listremotes | grep -Fxq 'vault:'; then
  echo "Encrypted vault remote not found. Run the installer again to complete setup."; exit 1
fi
chmod 600 "$CONF"
echo "Checking encrypted online storage…"
"$RC" --config "$CONF" mkdir 'vault:'
"$RC" --config "$CONF" lsf 'vault:' --max-depth 1 >/dev/null
if [[ ! -f "$APP/settings.json" ]]; then
  "$PY" "$APP/cloud.py" --settings "$APP/settings.json" init --rclone-config "$CONF" --remote 'vault:'
fi
echo "Creating login startup service…"
"$PY" - "$APP" "$PY" "$PLIST" "$LABEL" <<'PY'
import plistlib,sys,pathlib
app,python,plist,label=sys.argv[1:]
dest=pathlib.Path(plist)
obj={'Label':label,'ProgramArguments':[python,app+'/cloud.py','--settings',app+'/settings.json','serve'],'WorkingDirectory':app,'RunAtLoad':True,'KeepAlive':True,'ThrottleInterval':10,'StandardOutPath':app+'/server.log','StandardErrorPath':app+'/server-error.log'}
with dest.open('wb') as f: plistlib.dump(obj,f)
PY
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST"
sleep 2
if ! curl -fsS http://127.0.0.1:8765/api/session >/dev/null; then
  echo "Server did not respond. See $APP/server-error.log"; exit 1
fi
open 'http://127.0.0.1:8765/'
cat <<'TXT'

Installed! Your cloud opens locally at http://127.0.0.1:8765/
For access from Android and elsewhere:
  Install and sign in to Tailscale on Mac and Android.
  Enable MagicDNS and HTTPS certificates if prompted.
  In Terminal, run: tailscale serve --bg 8765
  Open the HTTPS URL it prints on your phone while Tailscale is connected.
  Do not use Funnel or router port forwarding.
See README.md for the macOS CLI alternative, sleep settings and backup.
TXT
