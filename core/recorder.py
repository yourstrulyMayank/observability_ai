"""Web DOM Event Recorder.

Accepts DOM events (CSS selectors, input values, clicks) sent from client-side JS over HTTP.
"""

from __future__ import annotations

import threading
import time
from datetime import datetime
from typing import Any, Dict, List


class Recorder:

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recording = False
        self._events: List[Dict[str, Any]] = []
        self._start_time = 0.0
        self._session_id = ""

    @property
    def available(self) -> bool:
        return True

    @property
    def import_error(self) -> None:
        return None

    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def start(self) -> Dict[str, Any]:
        with self._lock:
            if self._recording:
                return {"ok": False, "error": "Already recording"}
            self._recording = True
            self._events = []
            self._start_time = time.time()
            self._session_id = f"rec_{int(self._start_time)}"
        return {
            "ok": True,
            "started_at": datetime.now().isoformat(timespec="seconds"),
            "session_id": self._session_id,
        }

    def add_event(self, event: Dict[str, Any]) -> Dict[str, Any]:
        """Appends a new DOM event captured from client-side JS."""
        with self._lock:
            if not self._recording:
                return {"ok": False, "error": "Not currently recording"}
            event.setdefault("t", round(time.time() - self._start_time, 3))
            self._events.append(event)
            return {"ok": True, "count": len(self._events)}

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            if not self._recording:
                return {"ok": False, "error": "Not recording"}
            self._recording = False
            duration = round(time.time() - self._start_time, 3)
            events = list(self._events)

        return {
            "ok": True,
            "duration": duration,
            "events": events,
        }

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "recording": self._recording,
                "available": True,
                "event_count": len(self._events),
                "elapsed": (
                    round(time.time() - self._start_time, 1)
                    if self._recording
                    else 0
                ),
            }


recorder = Recorder()