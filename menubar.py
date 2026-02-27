#!/usr/bin/env python3
"""
MIDI Controller menu bar app.
Shows in the top menu bar — click to start/stop/quit.
Stop it before using Logic Pro X or other MIDI apps.
"""

import subprocess
import signal
import sys
import os
import rumps


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PYTHON = os.path.join(SCRIPT_DIR, ".venv", "bin", "python3")
CONTROLLER = os.path.join(SCRIPT_DIR, "midi_controller.py")


class MIDIMenuBar(rumps.App):
    def __init__(self):
        super().__init__(
            "MIDI",
            title="🎹",
            quit_button=None,  # We'll add our own
        )
        self.process = None

        self.start_stop_button = rumps.MenuItem("Start", callback=self.toggle)
        self.status_item = rumps.MenuItem("Status: Stopped")
        self.status_item.set_callback(None)

        self.menu = [
            self.status_item,
            None,  # separator
            self.start_stop_button,
            None,
            rumps.MenuItem("Quit", callback=self.quit_app),
        ]

    def toggle(self, _):
        if self.process and self.process.poll() is None:
            self.stop_controller()
        else:
            self.start_controller()

    def start_controller(self):
        try:
            self.process = subprocess.Popen(
                [PYTHON, CONTROLLER],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            self.title = "🎹"
            self.status_item.title = "Status: Running"
            self.start_stop_button.title = "Stop"
            rumps.notification(
                "MIDI Controller",
                "Started",
                "Listening for MPK Mini input",
            )
        except Exception as e:
            rumps.notification("MIDI Controller", "Error", str(e))

    def stop_controller(self):
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None
        self.title = "🎹"
        self.status_item.title = "Status: Stopped"
        self.start_stop_button.title = "Start"
        rumps.notification(
            "MIDI Controller",
            "Stopped",
            "MIDI is free for Logic Pro X",
        )

    def quit_app(self, _):
        self.stop_controller()
        rumps.quit_application()


if __name__ == "__main__":
    MIDIMenuBar().run()
