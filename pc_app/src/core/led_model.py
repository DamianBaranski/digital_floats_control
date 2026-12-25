"""Calculates colors of the device LEDs from the received data.

It follows Application::animateLeds() and Application::animateErrorsAndWarnings()
from application/app/application.cpp and has to be updated together with them.
"""
import json
import os
import time
from typing import Dict, List, Optional

NO_CHANNELS = 6
GEAR_LEDS = ("FL", "FR", "RL", "RR")

BLACK = 0x000000
RED = 0xFF0000
GREEN = 0x00FF00
BLUE = 0x0000FF
YELLOW = 0xFFFF00
ORANGE = 0xFF7F00


class ErrorBlinker:
    """Shows errors and warnings when the test button is pressed.

    Every item is shown as a number of blinks (bit number + 1), red for errors and yellow for warnings.
    """
    STEP_S = 0.5

    def __init__(self):
        self.reset(0.0)

    def reset(self, now):
        self._channel = 0
        self._warnings = False
        self._bit = 0
        self._blinks = 0
        self._state = 'idle'
        self._updated = now - self.STEP_S

    def update(self, now, errors, warnings, colors):
        if now - self._updated < self.STEP_S:
            return
        # Find the next active item, all of them are checked at most once
        for _ in range(2 * NO_CHANNELS + 1):
            items = (warnings if self._warnings else errors)[self._channel]
            while self._bit < 8 and not items & (1 << self._bit):
                self._bit += 1
            if self._bit < 8:
                break
            self._bit = 0
            self._state = 'idle'
            if self._warnings:
                self._channel = (self._channel + 1) % NO_CHANNELS
            self._warnings = not self._warnings
        else:
            return  # Nothing to show, the device keeps the last colors

        self._updated = now
        color = BLACK
        if self._state == 'idle':
            self._blinks = self._bit + 1
            self._state = 'on'
            color = YELLOW if self._warnings else RED
        elif self._state == 'on':
            self._state = 'off'
        elif self._state == 'off':
            self._blinks -= 1
            self._state = 'on' if self._blinks else 'delay'
            if self._blinks:
                color = YELLOW if self._warnings else RED
        else:
            self._state = 'idle'
            self._bit += 1
        colors[:] = [BLACK] * NO_CHANNELS
        colors[self._channel] = color


class LedModel:
    BLINK_PERIOD_MS = 500
    MAX_DATA_AGE_S = 2.0

    def __init__(self):
        self.rudder: List[Optional[bool]] = [None] * NO_CHANNELS
        self.clear()

    def clear(self):
        """Forgets the state of the device, all LEDs are off until new data are received."""
        self.rudder[:] = [None] * NO_CHANNELS
        self._states = [None] * NO_CHANNELS
        self._errors = [0] * NO_CHANNELS
        self._warnings = [0] * NO_CHANNELS
        self._gear_switch = self._rudder_switch = self._test = False
        self._uptime_offset = 0.0
        self._updated = None
        self._colors = [BLACK] * NO_CHANNELS
        self._blinker = ErrorBlinker()

    def update_status(self, status, now=None):
        now = time.monotonic() if now is None else now
        self._updated = now
        self._gear_switch = bool(status.get_ldg_gear_switch())
        self._rudder_switch = bool(status.get_rudder_switch())
        test = bool(status.get_test_button())
        if test and not self._test:
            self._blinker.reset(now)
        self._test = test
        # Blinking is synchronous with the uptime of the device
        self._uptime_offset = (status.get_uptime() or 0) / 1000.0 - now

    def update_errors(self, error_status):
        def mask(items):
            return sum(1 << item.value for item in items)
        self._errors = [mask(items) for items in error_status.values["errors"]]
        self._warnings = [mask(items) for items in error_status.values["warnings"]]

    def update_state(self, channel, state):
        self._states[channel] = state

    def colors(self, now=None) -> List[int]:
        """Returns the current color (0xRRGGBB) of every channel."""
        now = time.monotonic() if now is None else now
        if self._updated is None or now - self._updated > self.MAX_DATA_AGE_S:
            return [BLACK] * NO_CHANNELS
        if self._test:
            self._blinker.update(now, self._errors, self._warnings, self._colors)
        else:
            uptime_ms = int((now + self._uptime_offset) * 1000)
            first_half = uptime_ms % self.BLINK_PERIOD_MS < self.BLINK_PERIOD_MS // 2
            self._colors = [self._channel_color(channel, first_half) for channel in range(NO_CHANNELS)]
        return list(self._colors)

    def _channel_color(self, channel, first_half):
        state, rudder = self._states[channel], self.rudder[channel]
        if state is None or rudder is None:
            return BLACK
        if self._errors[channel]:
            return RED if first_half else BLACK

        rudder_down = YELLOW if self._gear_switch else BLUE
        up, down = (GREEN, rudder_down) if rudder else (BLUE, GREEN)
        if state == 'UP':
            return up
        if state == 'DOWN':
            return down
        if first_half:
            return ORANGE if self._warnings[channel] else BLACK
        return down if (self._rudder_switch if rudder else self._gear_switch) else up


class LedAssignment:
    """Assigns channels to the LEDs on the panel.

    Rudder channels are known from the settings. The wiring of the gear channels isn't known
    by the device, so they are used in the ascending order until the user selects them.
    """
    DEFAULT_PATH = os.path.join(os.path.expanduser("~"), ".digital_floats_control.json")

    def __init__(self, path=DEFAULT_PATH):
        self._path = path
        self.selected: Optional[Dict[str, Optional[int]]] = None
        try:
            with open(path, encoding="utf-8") as file:
                self.selected = self._check(json.load(file)["led_channels"])
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass  # Not selected yet

    @staticmethod
    def _check(selected):
        result = {led: selected.get(led) for led in GEAR_LEDS}
        used = [channel for channel in result.values() if channel is not None]
        if any(type(channel) is not int or not 0 <= channel < NO_CHANNELS for channel in used):
            raise ValueError("Wrong channel number")
        if len(used) != len(set(used)):
            raise ValueError("The same channel is selected more than once")
        return result

    def select(self, selected: Optional[Dict[str, Optional[int]]]):
        """Stores the selection, None restores the default order."""
        selected = self._check(selected) if selected is not None else None
        with open(self._path, "w", encoding="utf-8") as file:
            json.dump({"led_channels": selected}, file, indent=2)
        self.selected = selected

    def channels(self, rudder: List[Optional[bool]]) -> Dict[str, List[int]]:
        """Returns the list of channels for every LED."""
        result = {"RUDDER": [i for i, value in enumerate(rudder) if value]}
        if self.selected is not None:
            result.update({led: [] if channel is None else [channel] for led, channel in self.selected.items()})
        else:
            gear = [i for i, value in enumerate(rudder) if value is False]
            result.update({led: gear[i:i + 1] for i, led in enumerate(GEAR_LEDS)})
        return result
