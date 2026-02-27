# CLAUDE.md — MIDICode

This file helps Claude Code understand the project so users can say "map pad 5 to open Safari" and get working code.

## What this project is
A macOS MIDI controller mapper. It reads MIDI input (notes, CCs, pitchwheel) from an Akai MPK Mini and simulates macOS keyboard/media actions via Quartz CGEvents.

## Files
| File | Purpose |
|------|---------|
| `midi_controller.py` | Main controller — all handlers and MIDI routing |
| `config.json` | All mappings (pads, knobs, joystick, piano keys) |
| `menubar.py` | macOS menu bar app (start/stop via top bar icon) |
| `start.sh` | Direct launcher script |
| `start-menubar.sh` | Menu bar launcher script |
| `requirements.txt` | Python dependencies |

## Architecture

### Key simulation
- `press_key(key_code, flags)` — simulate key press + release
- `hold_key_down(key_code, flags)` — press without releasing
- `release_key(key_code, flags)` — release a held key
- ALL use `kCGEventSourceStatePrivate` to prevent modifier leaking
- Exception: `WisprFlowHandler` uses `kCGEventSourceStateCombinedSessionState` because Wispr Flow needs to see system-level modifier state

### Key codes
Defined in `KEY_CODES` dict. macOS virtual key codes (hex). Common ones:
- `0x7E` arrow_up, `0x7D` arrow_down, `0x7B` arrow_left, `0x7C` arrow_right
- `0x24` return, `0x33` delete, `0x30` tab
- `0x3D` right_option (for Wispr Flow)

### Flag masks
- `CGEventFlagMaskCommand` = `1 << 20`
- `CGEventFlagMaskShift` = `1 << 17`
- `CGEventFlagMaskAlternate` = `1 << 19`

### Handlers
| Handler | What it does |
|---------|-------------|
| `RepeatKeyHandler` | Repeats a key while pad is held (used for Delete) |
| `TrackSwitchHandler` | Knob-based next/prev track with cooldown |
| `JoystickHandler` | Arrow keys at extreme positions, auto-repeats, staleness timeout |
| `WisprFlowHandler` | Hold = push-to-talk, double-tap = hands-free mode |
| `AppSwitcherHandler` | Hold pad = Cmd+Tab, joystick navigates, release = select |

### MIDI routing (MPK Mini 3 defaults)
- Drum pads: channel 9, notes 36-43
- Piano keys: channel 0, notes 48-72
- Knobs: channel 0, CC 1-8
- Joystick Y-axis: CC 1 (conflicts with knob 1 — knob 1 left unassigned)
- Joystick X-axis: pitchwheel (-8192 to 8191)

## How to add a new action

### Simple action (pad fires once)
1. Add action function: `def action_my_thing(): press_key(KEY_CODES["..."], flags)`
2. Add to config.json under `drum_pads`
3. Add to `_handle_message()` in the note_on block

### Hold action (pad held down)
1. Create a handler class with `on_note_on()` / `on_note_off()`
2. Instantiate in `MIDIController.__init__`
3. Wire into `_handle_message()` for both note_on and note_off

### Knob action
1. Add to config.json under `knobs` with a CC number
2. Add handler in the `control_change` section of `_handle_message()`

## Common tasks for Claude
- "Map pad X to do Y" — edit config.json + _handle_message()
- "Add a new knob action" — edit config.json + control_change handler
- "Change joystick sensitivity" — adjust thresholds in JoystickHandler
- "Add a new app shortcut" — use `open_app` action in config.json

## Dependencies
- `mido` + `python-rtmidi` — MIDI input
- `pyobjc-framework-Quartz` — macOS key simulation
- `rumps` — menu bar app (optional, for menubar.py)

## Testing
```bash
python3 midi_controller.py --scan   # See raw MIDI input
python3 midi_controller.py --list   # List MIDI devices
```
