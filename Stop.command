#!/bin/bash
launchctl bootout "gui/$(id -u)/local.personalcloud.server" 2>/dev/null || true
echo "Cloud server stopped. Run Start.command to restart."
echo "You can also disable the Tailscale proxy with: tailscale serve --https=443 off"
