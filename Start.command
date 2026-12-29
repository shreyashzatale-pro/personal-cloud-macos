#!/bin/bash
set -euo pipefail
P="$HOME/Library/LaunchAgents/local.personalcloud.server.plist"
L="gui/$(id -u)/local.personalcloud.server"
if ! launchctl print "$L" >/dev/null 2>&1; then launchctl bootstrap "gui/$(id -u)" "$P"; fi
open 'http://127.0.0.1:8765/'
