#!/bin/bash
# Launch the MIDI controller with the virtual environment
DIR="$(cd "$(dirname "$0")" && pwd)"
exec "$DIR/.venv/bin/python3" "$DIR/midi_controller.py" "$@"
