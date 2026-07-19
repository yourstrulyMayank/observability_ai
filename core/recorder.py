"""Screen / mouse / keyboard recorder built on top of ``pynput`` + ``mss``.

A single global :class:`Recorder` instance is used by the Flask layer. The
recorder runs listeners on background threads and stores a normalised list of
timestamped events that the :mod:`core.player` module can replay and that the
agent can reason about.
"""
from __future__ import annotations

import os
import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import config

# pynput / mss touch the OS input + display layer, which may be unavailable in
# headless environments. Import defensively so the web server still boots.
try:
    from pynput import keyboard, mouse

    _INPUT_AVAILABLE = True
    _IMPORT_ERROR = None
except Exception as exc:  # pragma: no cover - environment dependent
    keyboard = mouse = None  # type: ignore
    _INPUT_AVAILABLE = False
    _IMPORT_ERROR = str(exc)

try:
    import mss

    _SCREEN_AVAILABLE = True
except Exception:  # pragma: no cover - environment dependent
    mss = None  # type: ignore
    _SCREEN_AVAILABLE = False

def _key_to_str(key: Any) -> str:
    """Serialise a pynput key into a stable string token."""
    try:
        # Printable character keys expose ``.char``.
        if hasattr(key, "char") and key.char is not None:
            return key.char
    except Exception:
        pass
    # Special keys expose ``.name`` (e.g. Key.enter -> "enter").
    name = getattr(key, "name", None)
    if name:
        return f"<{name}>"
    return str(key)

class Recorder:
    """Thread-safe recorder for a single capture session."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._recording = False
        self._events: List[Dict[str, Any]] = []
        self._start_time = 0.0
        self._mouse_listener = None
        self._keyboard_listener = None
        self._screen_size = {"width": 0, "height": 0}
        self._session_id = ""

    # -------------------------------------------------------- utils
    @property
    def available(self) -> bool:
        return _INPUT_AVAILABLE

    @property
    def import_error(self) -> Optional[str]:
        return _IMPORT_ERROR

    def is_recording(self) -> bool:
        with self._lock:
            return self._recording

    def _now(self) -> float:
        return round(time.time() - self._start_time, 3)

    def _append(self, event: Dict[str, Any]) -> None:
        with self._lock:
            if self._recording:
                self._events.append(event)

    def _capture_screenshot(self) -> Optional[str]:
        if not (config.CAPTURE_SCREENSHOTS and _SCREEN_AVAILABLE):
            return None
        try:
            fname = f"{self._session_id}_{int(time.time()*1000)}.png"
            fpath = os.path.join(config.SCREENSHOTS_DIR, fname)
            with mss.mss() as sct:
                monitor = sct.monitors[0]
                shot = sct.grab(monitor)
                mss.tools.to_png(shot.rgb, shot.size, output=fpath)
            return fname
        except Exception:
            return None

    # -------------------------------------------------------- callbacks
    def _on_click(self, x, y, button, pressed) -> None:
        if not pressed:
            return
        event = {
            "type": "click",
            "x": int(x),
            "y": int(y),
            "button": getattr(button, "name", str(button)),
            "t": self._now(),
        }
        shot = self._capture_screenshot()
        if shot:
            event["screenshot"] = shot
        self._append(event)

    def _on_scroll(self, x, y, dx, dy) -> None:
        self._append(
            {
                "type": "scroll",
                "x": int(x),
                "y": int(y),
                "dx": int(dx),
                "dy": int(dy),
                "t": self._now(),
            }
        )

    def _on_press(self, key) -> None:
        self._append({"type": "key", "key": _key_to_str(key), "t": self._now()})

    # -------------------------------------------------------- public
    def start(self) -> Dict[str, Any]:
        if not _INPUT_AVAILABLE:
            return {"ok": False, "error": f"Input capture unavailable: {_IMPORT_ERROR}"}
        with self._lock:
            if self._recording:
                return {"ok": False, "error": "Already recording"}
            self._recording = True
            self._events = []
            self._start_time = time.time()
            self._session_id = f"rec_{int(self._start_time)}"

        try:
            with mss.mss() as sct:  # type: ignore
                mon = sct.monitors[0]
                self._screen_size = {"width": mon["width"], "height": mon["height"]}
        except Exception:
            pass

        self._mouse_listener = mouse.Listener(
            on_click=self._on_click, on_scroll=self._on_scroll
        )
        self._keyboard_listener = keyboard.Listener(on_press=self._on_press)
        self._mouse_listener.start()
        self._keyboard_listener.start()
        return {"ok": True, "started_at": datetime.now().isoformat(timespec="seconds")}

    def stop(self) -> Dict[str, Any]:
        with self._lock:
            if not self._recording:
                return {"ok": False, "error": "Not recording"}
            self._recording = False
            duration = round(time.time() - self._start_time, 3)
            events = list(self._events)

        if self._mouse_listener:
            self._mouse_listener.stop()
            self._mouse_listener = None
        if self._keyboard_listener:
            self._keyboard_listener.stop()
            self._keyboard_listener = None
        
        return {
            "ok": True,
            "duration": duration,
            "events": events,
            "screen": self._screen_size,
        }
    
    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "recording": self._recording,
                "available": _INPUT_AVAILABLE,
                "event_count": len(self._events),
                "elapsed": round(time.time() - self._start_time, 1) if self._recording else 0,
            }
        
#Global singleton used by the web layer
recorder = Recorder()