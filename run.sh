#!/bin/zsh
# Recession tracker server — tailnet-only bind. LaunchAgent keeps this alive;
# if Tailscale isn't up yet the bind fails and launchd retries.
cd "$(dirname "$0")"
exec ./venv/bin/uvicorn app.web:app --host "${RT_BIND:-100.89.15.83}" --port "${RT_PORT:-8330}"
