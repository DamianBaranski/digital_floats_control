"""Creates the history of movements from the periodically read channel states."""
from datetime import datetime
from typing import List, NamedTuple, Optional

from core.datatypes.error_status import ChannelError


class Movement(NamedTuple):
    component: str
    action: str
    start: str
    end: str
    duration: float  # Seconds
    status: str      # Success, Warning, Timeout or Failure


class MovementTracker:
    TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
    ACTION_BY_START = {'UP': 'Deploy', 'DOWN': 'Retract'}
    ACTION_BY_END = {'DOWN': 'Deploy', 'UP': 'Retract'}

    def __init__(self, channels: int = 6):
        self._channels = channels
        self.reset()

    def reset(self):
        """Forgets ongoing movements, has to be called after a new connection."""
        self._previous: List[Optional[str]] = [None] * self._channels
        self._started = [None] * self._channels  # (action, start time)
        self._warning = [False] * self._channels

    def update(self, channel, state, errors=(), warnings=(), now=None) -> Optional[Movement]:
        """Processes the current state of a channel and returns a movement when it has ended."""
        now = now or datetime.now()
        previous, self._previous[channel] = self._previous[channel], state

        if state == 'MOVING':
            # A movement already ongoing at the first reading has an unknown start, so skip it
            if previous in self.ACTION_BY_START:
                self._started[channel] = (self.ACTION_BY_START[previous], now)
                self._warning[channel] = False
            self._warning[channel] = self._warning[channel] or bool(warnings)
            if errors:
                status = 'Timeout' if ChannelError.MOVEMENT_TIMEOUT_ERROR in errors else 'Failure'
                return self._finish(channel, None, status, now)
            return None

        return self._finish(channel, state, 'Warning' if self._warning[channel] else 'Success', now)

    def _finish(self, channel, state, status, now) -> Optional[Movement]:
        if self._started[channel] is None:
            return None
        action, start = self._started[channel]
        self._started[channel] = None
        return Movement(f"Channel {channel}", self.ACTION_BY_END.get(state, action),
                        start.strftime(self.TIME_FORMAT), now.strftime(self.TIME_FORMAT),
                        round((now - start).total_seconds(), 1), status)
