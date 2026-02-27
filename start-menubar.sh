#!/bin/bash
# Launch the MIDI Controller menu bar app
DIR="$(cd "$(dirname "$0")" && pwd)"
exec "$DIR/.venv/bin/python3" "$DIR/menubar.py" &
