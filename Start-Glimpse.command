#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
if ! command -v uv >/dev/null || ! command -v ffmpeg >/dev/null; then
  echo 'Install uv and FFmpeg using Homebrew first: brew install uv ffmpeg'
  exit 1
fi
mode=$(osascript -e 'button returned of (display dialog "Choose how to open Glimpse. Quick scan makes previews without downloading AI weights. AI scan downloads models on first use." buttons {"Open library", "Quick scan", "AI scan"} default button "Quick scan")')
if [ "$mode" != "Open library" ]; then
  folder=$(osascript -e 'POSIX path of (choose folder with prompt "Choose a media folder to index")')
  if [ "$mode" = "Quick scan" ]; then
    uv run --frozen glimpse.py index --quick "$folder"
  else
    uv run --frozen glimpse.py index "$folder"
  fi
fi
port=$(uv run --frozen python -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1",0)); print(s.getsockname()[1])')
( for i in {1..120}; do
    if curl -fs "http://127.0.0.1:$port/api/library" >/dev/null; then
      open "http://127.0.0.1:$port"; exit
    fi
    sleep 1
  done ) &
exec uv run --frozen glimpse.py serve --port "$port"
