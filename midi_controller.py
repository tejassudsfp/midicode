#!/usr/bin/env python3
"""
MIDICode — Map Akai MPK Mini 3 to macOS actions.

Drum pads:
  Pad 1: Previous tab       Pad 2: Next tab
  Pad 3: Cmd+Tab switcher   Pad 4: Wispr Flow
  Pad 5: Play/pause         Pad 6: Open Spotify
  Pad 7: Delete (repeat)    Pad 8: Return/Enter

Knobs:
  Knob 2: Next/prev track   Knob 3: System volume

Joystick:
  Up/Down: Arrow up/down    Left/Right: Arrow left/right
  (Only fires at absolute extremes. Repeats while held.)

Piano keys: White keys C3-D4 → tabs 1-9 (Cmd+1 through Cmd+9)

Usage:
  python3 midi_controller.py          # Run with default config
  python3 midi_controller.py --list   # List available MIDI devices
  python3 midi_controller.py --scan   # Scan all inputs

Created by Tejas Sudarshan — tejas@fandesk.ai — tejassuds.com
MIT License — Copyright (c) 2026 Tejas Sudarshan
"""

import json
import subprocess
import sys
import time
import threading
from pathlib import Path

import mido
import Quartz


# --- macOS Key Simulation via CGEvents ---

CGEventFlagMaskCommand = 1 << 20
CGEventFlagMaskShift = 1 << 17
CGEventFlagMaskControl = 1 << 18
CGEventFlagMaskAlternate = 1 << 19

KEY_CODES = {
    "left_bracket": 0x21,   # [
    "right_bracket": 0x1E,  # ]
    "right_option": 0x3D,   # Right Option (61)
    "return": 0x24,         # Return/Enter
    "delete": 0x33,         # Delete/Backspace
    "tab": 0x30,            # Tab
    "arrow_up": 0x7E,
    "arrow_down": 0x7D,
    "arrow_left": 0x7B,
    "arrow_right": 0x7C,
    "1": 0x12, "2": 0x13, "3": 0x14, "4": 0x15, "5": 0x17,
    "6": 0x16, "7": 0x1A, "8": 0x1C, "9": 0x19,
}


def press_key(key_code, flags=0):
    """Simulate a key press + release. ALWAYS sets flags explicitly to prevent
    modifier leaking from system state (e.g. Cmd leaking into arrow keys)."""
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)

    event_down = Quartz.CGEventCreateKeyboardEvent(source, key_code, True)
    Quartz.CGEventSetFlags(event_down, flags)  # Always set, even if 0
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event_down)

    event_up = Quartz.CGEventCreateKeyboardEvent(source, key_code, False)
    Quartz.CGEventSetFlags(event_up, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event_up)


def hold_key_down(key_code, flags=0):
    """Simulate pressing a key down (without releasing)."""
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)
    event = Quartz.CGEventCreateKeyboardEvent(source, key_code, True)
    Quartz.CGEventSetFlags(event, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


def release_key(key_code, flags=0):
    """Simulate releasing a key."""
    source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStatePrivate)
    event = Quartz.CGEventCreateKeyboardEvent(source, key_code, False)
    Quartz.CGEventSetFlags(event, flags)
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)


# --- Action Handlers ---

def action_previous_tab():
    print("  -> Previous tab")
    press_key(KEY_CODES["left_bracket"], CGEventFlagMaskCommand | CGEventFlagMaskShift)


def action_next_tab():
    print("  -> Next tab")
    press_key(KEY_CODES["right_bracket"], CGEventFlagMaskCommand | CGEventFlagMaskShift)


def action_go_to_tab(tab_number):
    if 1 <= tab_number <= 9:
        print(f"  -> Tab {tab_number}")
        press_key(KEY_CODES[str(tab_number)], CGEventFlagMaskCommand)


def action_return_key():
    print("  -> Return/Enter")
    press_key(KEY_CODES["return"])


class RepeatKeyHandler:
    """Repeats a key while the pad is held down."""

    def __init__(self, key_code, name, initial_delay=0.3, repeat_interval=0.05):
        self.key_code = key_code
        self.name = name
        self.initial_delay = initial_delay
        self.repeat_interval = repeat_interval
        self._held = False
        self._timer = None

    def on_note_on(self):
        self._held = True
        press_key(self.key_code)
        print(f"  -> {self.name} (holding)")
        self._timer = threading.Timer(self.initial_delay, self._repeat)
        self._timer.start()

    def on_note_off(self):
        self._held = False
        if self._timer:
            self._timer.cancel()
            self._timer = None

    def _repeat(self):
        if self._held:
            press_key(self.key_code)
            self._timer = threading.Timer(self.repeat_interval, self._repeat)
            self._timer.start()


def action_open_app(app_name):
    print(f"  -> Open {app_name}")
    subprocess.Popen(["open", "-a", app_name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def action_play_pause():
    _post_media_key(16)
    print("  -> Play/Pause")


def action_next_track():
    _post_media_key(17)
    print("  -> Next track")


def action_previous_track():
    _post_media_key(18)
    print("  -> Previous track")


def _post_media_key(key_type):
    """Post a system-defined media key event (play, next, prev)."""
    event = Quartz.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
        14, (0, 0), 0xa00, 0, 0, 0, 8, (key_type << 16) | (0xa << 8), -1,
    )
    Quartz.CGEventPost(0, event.CGEvent())
    event = Quartz.NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(
        14, (0, 0), 0xb00, 0, 0, 0, 8, (key_type << 16) | (0xb << 8), -1,
    )
    Quartz.CGEventPost(0, event.CGEvent())


def action_set_volume(midi_value):
    """Set system volume. 0-127 maps directly to 0-100%."""
    volume = round(midi_value / 127 * 100)
    subprocess.run(
        ["osascript", "-e", f"set volume output volume {volume}"],
        capture_output=True,
    )
    bar = "#" * (volume // 5) + "-" * (20 - volume // 5)
    print(f"  -> Volume: {volume}% [{bar}]")


# --- Handlers for complex inputs ---

class TrackSwitchHandler:
    """Knob-based track switching with cooldown."""

    def __init__(self, config):
        self.cooldown = config.get("cooldown_ms", 150) / 1000.0
        self.threshold = config.get("threshold", 64)
        self._last_action_time = 0

    def on_cc(self, value):
        now = time.time()
        if now - self._last_action_time < self.cooldown:
            return
        self._last_action_time = now
        if value > self.threshold:
            action_next_track()
        elif value < self.threshold:
            action_previous_track()


class JoystickHandler:
    """
    MPK Mini 3 joystick:
      Y-axis = CC 1 (0=down, 64=center, 127=up)
      X-axis = pitchwheel (-8192=left, 0=center, +8191=right)

    ONLY fires at absolute extremes (within 3 of min/max).
    Repeats while held at the extreme, like holding a real arrow key.
    Must return to center before firing again.
    """

    # Y-axis: only fire at the very ends
    Y_UP_MIN = 124      # 124-127 = up
    Y_DOWN_MAX = 3       # 0-3 = down
    Y_CENTER_MIN = 50    # 50-78 = "at rest"
    Y_CENTER_MAX = 78

    # X-axis: only fire near the rails
    X_RIGHT_MIN = 7000   # 7000-8191 = right
    X_LEFT_MAX = -7000   # -8192 to -7000 = left
    X_CENTER = 2000      # -2000 to 2000 = "at rest"

    REPEAT_DELAY = 0.35   # Initial delay before repeating
    REPEAT_RATE = 0.1     # Repeat interval

    STALE_TIMEOUT = 0.5   # Stop repeating if no fresh MIDI message in 500ms

    def __init__(self, config):
        self._y_direction = None
        self._x_direction = None
        self._y_timer = None
        self._x_timer = None
        self._x_callback = None

        self._last_y_message_time = 0
        self._last_x_message_time = 0
        self._last_pitchwheel_time = 0
        self._pitchwheel_window = 0.3

    def is_joystick_active(self):
        return (time.time() - self._last_pitchwheel_time) < self._pitchwheel_window

    def on_y_axis(self, value):
        """Handle joystick Y-axis (CC 1). value: 0-127."""
        self._last_y_message_time = time.time()

        # Determine direction — only at absolute extremes
        if value >= self.Y_UP_MIN:
            new_dir = "up"
        elif value <= self.Y_DOWN_MAX:
            new_dir = "down"
        elif self.Y_CENTER_MIN <= value <= self.Y_CENTER_MAX:
            # Back at center — stop repeating, allow re-trigger
            if self._y_direction:
                self._cancel_y()
                self._y_direction = None
            return
        else:
            # In transit (between center and extreme) — do nothing
            return

        # New direction or first push
        if new_dir != self._y_direction:
            self._cancel_y()
            self._y_direction = new_dir
            self._fire_y()

    def on_x_axis(self, pitch):
        """Handle joystick X-axis (pitchwheel). pitch: -8192 to 8191."""
        self._last_pitchwheel_time = time.time()
        self._last_x_message_time = time.time()

        if pitch >= self.X_RIGHT_MIN:
            new_dir = "right"
        elif pitch <= self.X_LEFT_MAX:
            new_dir = "left"
        elif abs(pitch) <= self.X_CENTER:
            if self._x_direction:
                self._cancel_x()
                self._x_direction = None
            return
        else:
            return

        if new_dir != self._x_direction:
            self._cancel_x()
            self._x_direction = new_dir
            self._fire_x()

    def _fire_y(self):
        """Fire one arrow key press, then schedule repeat."""
        if not self._y_direction:
            return
        if self._y_direction == "up":
            press_key(KEY_CODES["arrow_up"])
        elif self._y_direction == "down":
            press_key(KEY_CODES["arrow_down"])
        self._y_timer = threading.Timer(
            self.REPEAT_DELAY if not self._y_timer else self.REPEAT_RATE,
            self._repeat_y,
        )
        self._y_timer.start()

    def _repeat_y(self):
        if not self._y_direction:
            return
        # Stop repeating if no fresh MIDI message confirms the extreme position
        if time.time() - self._last_y_message_time > self.STALE_TIMEOUT:
            self._y_direction = None
            self._y_timer = None
            return
        if self._y_direction == "up":
            press_key(KEY_CODES["arrow_up"])
        elif self._y_direction == "down":
            press_key(KEY_CODES["arrow_down"])
        self._y_timer = threading.Timer(self.REPEAT_RATE, self._repeat_y)
        self._y_timer.start()

    def _fire_x(self):
        """Fire one arrow/app-switcher key press, then schedule repeat."""
        if not self._x_direction:
            return
        if self._x_callback:
            self._x_callback(self._x_direction)
        else:
            if self._x_direction == "right":
                press_key(KEY_CODES["arrow_right"])
            elif self._x_direction == "left":
                press_key(KEY_CODES["arrow_left"])
        self._x_timer = threading.Timer(
            self.REPEAT_DELAY if not self._x_timer else self.REPEAT_RATE,
            self._repeat_x,
        )
        self._x_timer.start()

    def _repeat_x(self):
        if not self._x_direction:
            return
        # Stop repeating if no fresh MIDI message confirms the extreme position
        if time.time() - self._last_x_message_time > self.STALE_TIMEOUT:
            self._x_direction = None
            self._x_timer = None
            return
        if self._x_callback:
            self._x_callback(self._x_direction)
        else:
            if self._x_direction == "right":
                press_key(KEY_CODES["arrow_right"])
            elif self._x_direction == "left":
                press_key(KEY_CODES["arrow_left"])
        self._x_timer = threading.Timer(self.REPEAT_RATE, self._repeat_x)
        self._x_timer.start()

    def _cancel_y(self):
        if self._y_timer:
            self._y_timer.cancel()
            self._y_timer = None

    def _cancel_x(self):
        if self._x_timer:
            self._x_timer.cancel()
            self._x_timer = None

    def cleanup(self):
        self._cancel_y()
        self._cancel_x()


class WisprFlowHandler:
    """
    Wispr Flow drum pad:
    - Press and hold: Hold Right Option (record mode — push to talk)
    - Double-tap: Clean two-tap Right Option (audio/dictation mode)
    """

    def __init__(self, config):
        self.key_code = config.get("right_option_key_code", 61)
        self.double_tap_threshold = config.get("double_tap_threshold_ms", 400) / 1000.0

        self._recording = False
        self._last_release_time = 0
        self._double_tap_fired = False

    def _hold_option(self):
        """Hold Right Option using CombinedSessionState so Wispr Flow can see it."""
        source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateCombinedSessionState)
        event = Quartz.CGEventCreateKeyboardEvent(source, self.key_code, True)
        Quartz.CGEventSetFlags(event, CGEventFlagMaskAlternate)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def _release_option(self):
        """Release Right Option using CombinedSessionState."""
        source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateCombinedSessionState)
        event = Quartz.CGEventCreateKeyboardEvent(source, self.key_code, False)
        Quartz.CGEventSetFlags(event, 0)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)

    def on_note_on(self):
        now = time.time()
        time_since_release = now - self._last_release_time

        # Double-tap: second press came quickly after first release
        if time_since_release < self.double_tap_threshold:
            self._double_tap_fired = True
            # Run in a thread so the 0.5s of sleeps don't block MIDI processing
            threading.Thread(target=self._trigger_audio_mode, daemon=True).start()
            return

        # Normal press: hold Right Option for push-to-talk
        self._double_tap_fired = False
        self._recording = True
        self._hold_option()
        print("  -> Wispr Flow: RECORDING (holding Right Option)")

    def on_note_off(self):
        if self._double_tap_fired:
            self._double_tap_fired = False
            self._last_release_time = 0
            return

        if self._recording:
            self._recording = False
            self._release_option()
            print("  -> Wispr Flow: STOPPED")

        self._last_release_time = time.time()

    def _trigger_audio_mode(self):
        """Send two clean tap-releases of Right Option for Wispr hands-free mode.
        Uses CombinedSessionState so Wispr Flow sees system-level events.
        Includes a settling delay so the first tap's push-to-talk doesn't interfere."""
        print("  -> Wispr Flow: AUDIO MODE (double-tap Right Option)")
        source = Quartz.CGEventSourceCreate(Quartz.kCGEventSourceStateCombinedSessionState)

        # Wait for Wispr to finish processing the push-to-talk from the first tap
        time.sleep(0.3)

        # First clean tap
        down = Quartz.CGEventCreateKeyboardEvent(source, self.key_code, True)
        Quartz.CGEventSetFlags(down, CGEventFlagMaskAlternate)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, down)
        time.sleep(0.05)
        up = Quartz.CGEventCreateKeyboardEvent(source, self.key_code, False)
        Quartz.CGEventSetFlags(up, 0)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, up)

        # Gap between taps — matches natural double-tap
        time.sleep(0.2)

        # Second clean tap
        down2 = Quartz.CGEventCreateKeyboardEvent(source, self.key_code, True)
        Quartz.CGEventSetFlags(down2, CGEventFlagMaskAlternate)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, down2)
        time.sleep(0.05)
        up2 = Quartz.CGEventCreateKeyboardEvent(source, self.key_code, False)
        Quartz.CGEventSetFlags(up2, 0)
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, up2)


class AppSwitcherHandler:
    """
    Cmd+Tab app switcher with joystick navigation.
    - Press Pad 3: Opens app switcher (holds Cmd, presses Tab)
    - While held: joystick left/right cycles through apps
    - Release Pad 3: Selects the highlighted app (releases Cmd)
    """

    def __init__(self):
        self.active = False

    def on_note_on(self):
        self.active = True
        hold_key_down(KEY_CODES["tab"], CGEventFlagMaskCommand)
        time.sleep(0.05)
        release_key(KEY_CODES["tab"], CGEventFlagMaskCommand)
        hold_key_down(0x37)  # Left Command key code
        print("  -> App Switcher: OPEN (Cmd held, use joystick L/R)")

    def on_note_off(self):
        if self.active:
            self.active = False
            release_key(0x37)
            print("  -> App Switcher: SELECTED (Cmd released)")

    def on_joystick_right(self):
        if self.active:
            press_key(KEY_CODES["tab"], CGEventFlagMaskCommand)

    def on_joystick_left(self):
        if self.active:
            press_key(KEY_CODES["tab"], CGEventFlagMaskCommand | CGEventFlagMaskShift)


# --- MIDI Controller ---

class MIDIController:
    def __init__(self, config_path="config.json"):
        self.config = self._load_config(config_path)
        self.wispr = WisprFlowHandler(self.config.get("wispr_flow", {}))
        self.track_switcher = TrackSwitchHandler(self.config.get("track_switch", {}))
        self.joystick = JoystickHandler(self.config.get("joystick", {}))
        self.app_switcher = AppSwitcherHandler()
        self.delete_key = RepeatKeyHandler(KEY_CODES["delete"], "Delete")

        # Wire joystick X-axis through app switcher when active
        def on_joystick_x(direction):
            if self.app_switcher.active:
                if direction == "right":
                    self.app_switcher.on_joystick_right()
                elif direction == "left":
                    self.app_switcher.on_joystick_left()
            else:
                if direction == "right":
                    press_key(KEY_CODES["arrow_right"])
                elif direction == "left":
                    press_key(KEY_CODES["arrow_left"])
        self.joystick._x_callback = on_joystick_x

        joystick_cfg = self.config.get("joystick", {})
        self.joystick_enabled = joystick_cfg.get("enabled", False)
        self.joystick_y_cc = joystick_cfg.get("y_axis_cc", 1)

        # Build note -> action mapping
        self.pad_actions = {}
        self.pad_configs = {}
        for pad_name, pad_cfg in self.config.get("drum_pads", {}).items():
            self.pad_actions[pad_cfg["note"]] = pad_cfg["action"]
            self.pad_configs[pad_cfg["note"]] = pad_cfg

        # Build CC -> action mapping
        self.knob_actions = {}
        for knob_name, knob_cfg in self.config.get("knobs", {}).items():
            cc = knob_cfg["cc"]
            action = knob_cfg["action"]
            if action != "none":
                self.knob_actions[cc] = action

        # Build piano key -> tab number mapping
        self.key_tab_map = {}
        piano_cfg = self.config.get("piano_keys", {})
        if piano_cfg.get("enabled", False):
            for note_str, tab_num in piano_cfg.get("tab_mapping", {}).items():
                self.key_tab_map[int(note_str)] = tab_num

    def _load_config(self, path):
        config_file = Path(__file__).parent / path
        if config_file.exists():
            with open(config_file) as f:
                return json.load(f)
        print(f"Warning: {path} not found, using defaults")
        return {}

    def list_devices(self):
        inputs = mido.get_input_names()
        if not inputs:
            print("No MIDI devices found.")
            print("Make sure your Akai MPK Mini is connected via USB.")
            return
        print("Available MIDI input devices:")
        for i, name in enumerate(inputs):
            print(f"  [{i}] {name}")

    def scan_pads(self):
        device_name = self._find_device()
        if not device_name:
            return
        print(f"\nConnected to: {device_name}")
        print("Press pads, keys, turn knobs, move joystick.")
        print("Press Ctrl+C to stop.\n")
        with mido.open_input(device_name) as port:
            try:
                for msg in port:
                    if msg.type == "note_on" and msg.velocity > 0:
                        print(f"  NOTE ON  -> note={msg.note}, vel={msg.velocity}, ch={msg.channel}")
                    elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
                        print(f"  NOTE OFF -> note={msg.note}")
                    elif msg.type == "control_change":
                        print(f"  CC       -> control={msg.control}, value={msg.value}, ch={msg.channel}")
                    elif msg.type == "pitchwheel":
                        print(f"  PITCH    -> pitch={msg.pitch}, ch={msg.channel}")
            except KeyboardInterrupt:
                print("\nScan stopped.")

    def _find_device(self):
        target = self.config.get("midi_device_name", "MPK mini")
        inputs = mido.get_input_names()
        for name in inputs:
            if target.lower() in name.lower():
                return name
        print(f"Could not find '{target}' in MIDI devices.")
        print("Available devices:")
        for name in inputs:
            print(f"  - {name}")
        return None

    def run(self):
        device_name = self._find_device()
        if not device_name:
            sys.exit(1)

        print(f"Connected to: {device_name}")

        print("\n--- Drum Pads ---")
        for pad_name, pad_cfg in self.config.get("drum_pads", {}).items():
            if pad_cfg["action"] != "none":
                print(f"  Note {pad_cfg['note']:3d}  {pad_cfg['description']}")

        print("\n--- Knobs ---")
        for knob_name, knob_cfg in self.config.get("knobs", {}).items():
            if knob_cfg["action"] != "none":
                print(f"  CC {knob_cfg['cc']:3d}    {knob_cfg['description']}")

        if self.joystick_enabled:
            print("\n--- Joystick ---")
            print("  Y-axis   Up/Down arrow (extremes only, with repeat)")
            print("  X-axis   Left/Right arrow (extremes only, with repeat)")

        if self.key_tab_map:
            print("\n--- Piano Keys ---")
            for note, tab in sorted(self.key_tab_map.items()):
                print(f"  Note {note:3d}  Tab {tab}")

        print("\nListening... (Ctrl+C to stop)\n")

        with mido.open_input(device_name) as port:
            try:
                for msg in port:
                    self._handle_message(msg)
            except KeyboardInterrupt:
                if self.wispr._recording:
                    release_key(self.wispr.key_code)
                self.joystick.cleanup()
                print("\nStopped.")

    def _handle_message(self, msg):
        # --- Note On ---
        if msg.type == "note_on" and msg.velocity > 0:
            note = msg.note
            action = self.pad_actions.get(note)
            if action:
                if action == "previous_tab":
                    action_previous_tab()
                elif action == "next_tab":
                    action_next_tab()
                elif action == "wispr_flow":
                    self.wispr.on_note_on()
                elif action == "cmd_tab":
                    self.app_switcher.on_note_on()
                elif action == "play_pause":
                    action_play_pause()
                elif action == "return_key":
                    action_return_key()
                elif action == "delete_key":
                    self.delete_key.on_note_on()
                elif action == "open_app":
                    app_name = self.pad_configs[note].get("app", "")
                    action_open_app(app_name)
                elif action != "none":
                    print(f"  Unknown action: {action}")
                return

            tab = self.key_tab_map.get(note)
            if tab is not None:
                action_go_to_tab(tab)
                return

        # --- Note Off ---
        elif msg.type == "note_off" or (msg.type == "note_on" and msg.velocity == 0):
            action = self.pad_actions.get(msg.note)
            if action == "wispr_flow":
                self.wispr.on_note_off()
            elif action == "cmd_tab":
                self.app_switcher.on_note_off()
            elif action == "delete_key":
                self.delete_key.on_note_off()

        # --- Control Change (knobs + joystick Y-axis) ---
        elif msg.type == "control_change":
            cc = msg.control

            # CC 1 = joystick Y-axis (also knob 1, but knob 1 is unassigned)
            if self.joystick_enabled and cc == self.joystick_y_cc:
                self.joystick.on_y_axis(msg.value)
                return

            knob_action = self.knob_actions.get(cc)
            if knob_action == "volume":
                action_set_volume(msg.value)
            elif knob_action == "track_switch":
                self.track_switcher.on_cc(msg.value)

        # --- Pitchwheel (joystick X-axis) ---
        elif msg.type == "pitchwheel":
            if self.joystick_enabled:
                self.joystick.on_x_axis(msg.pitch)


# --- Entry Point ---

def main():
    controller = MIDIController()

    if "--list" in sys.argv:
        controller.list_devices()
    elif "--scan" in sys.argv:
        controller.scan_pads()
    else:
        controller.run()


if __name__ == "__main__":
    main()
