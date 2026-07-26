"""Replay recorded workflows using ``pyautogui``.

The player walks the event list, honouring (capped) inter-event timing so the
replay feels natural, and exposes a small status object so the UI can show
progress. Playback runs on a background thread and can be stopped early.
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Optional

import config

try:
    import pyautogui

    pyautogui.FAILSAFE = True  # slam mouse to a corner to abort.
    pyautogui.PAUSE = config.PLAYBACK_PAUSE
    _PLAY_AVAILABLE = True
    _PLAY_ERROR = None
except Exception as exc:  # pragma: no cover - environment dependent
    pyautogui = None  # type: ignore
    _PLAY_AVAILABLE = False
    _PLAY_ERROR = str(exc)


# Map recorder key tokens (see recorder._key_to_str) to pyautogui key names.
_SPECIAL_KEYS = {
    "<enter>": "enter",
    "<space>": "space",
    "<tab>": "tab",
    "<backspace>": "backspace",
    "<delete>": "delete",
    "<esc>": "esc",
    "<up>": "up",
    "<down>": "down",
    "<left>": "left",
    "<right>": "right",
    "<home>": "home",
    "<end>": "end",
    "<page_up>": "pageup",
    "<page_down>": "pagedown",
    "<shift>": "shift",
    "<shift_r>": "shift",
    "<ctrl>": "ctrl",
    "<ctrl_l>": "ctrl",
    "<ctrl_r>": "ctrl",
    "<alt>": "alt",
    "<alt_l>": "alt",
    "<alt_r>": "alt",
    "<alt_gr>": "altright",
    "<cmd>": "winleft",
    "<cmd_r>": "winright",
    "<caps_lock>": "capslock",
}


class Player:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._playing = False
        self._stop_flag = False
        self._current = 0
        self._total = 0
        self._workflow_name = ""

    @property
    def available(self) -> bool:
        return _PLAY_AVAILABLE

    @property
    def import_error(self) -> Optional[str]:
        return _PLAY_ERROR

    def is_playing(self) -> bool:
        with self._lock:
            return self._playing

    def status(self) -> Dict[str, Any]:
        with self._lock:
            return {
                "playing": self._playing,
                "available": _PLAY_AVAILABLE,
                "current": self._current,
                "total": self._total,
                "workflow": self._workflow_name,
            }

    def stop(self) -> None:
        with self._lock:
            self._stop_flag = True

    # ---------------------------------------------------------------- execution
    def _run_event(self, event: Dict[str, Any]) -> None:
        etype = event.get("type")
        if etype == "click":
            pyautogui.click(x=event["x"], y=event["y"], button=event.get("button", "left"))
        elif etype == "scroll":
            pyautogui.scroll(int(event.get("dy", 0)) * 100, x=event.get("x"), y=event.get("y"))
        elif etype == "key":
            token = event.get("key", "")
            if token in _SPECIAL_KEYS:
                pyautogui.press(_SPECIAL_KEYS[token])
            elif token.startswith("<") and token.endswith(">"):
                # Unknown special key: best-effort strip and press.
                pyautogui.press(token.strip("<>"))
            elif len(token) == 1:
                pyautogui.typewrite(token)
        elif etype == "move":
            pyautogui.moveTo(event["x"], event["y"])
        elif etype == "type":
            pyautogui.typewrite(event.get("text", ""), interval=0.02)

    def _play_loop(
        self,
        events: List[Dict[str, Any]],
        speed: float,
        on_done: Optional[Callable[[], None]],
    ) -> None:
        try:
            # Lead time so the user can bring their target window to the front.
            time.sleep(2.0)
            prev_t = 0.0
            for idx, event in enumerate(events):
                with self._lock:
                    if self._stop_flag:
                        break
                    self._current = idx + 1

                gap = event.get("t", prev_t) - prev_t
                prev_t = event.get("t", prev_t)
                gap = max(0.0, min(gap, config.MAX_EVENT_GAP)) / max(speed, 0.1)
                if gap:
                    time.sleep(gap)

                try:
                    self._run_event(event)
                except Exception:
                    # Never let a single bad event kill the whole replay.
                    continue
        finally:
            with self._lock:
                self._playing = False
                self._stop_flag = False
            if on_done:
                on_done()

    def play(
        self,
        workflow: Dict[str, Any],
        speed: float = 1.0,
        on_done: Optional[Callable[[], None]] = None,
    ) -> Dict[str, Any]:
        if not _PLAY_AVAILABLE:
            return {"ok": False, "error": f"Playback unavailable: {_PLAY_ERROR}"}
        with self._lock:
            if self._playing:
                return {"ok": False, "error": "Already playing a workflow"}
            events = workflow.get("events", [])
            if not events:
                return {"ok": False, "error": "Workflow has no events"}
            self._playing = True
            self._stop_flag = False
            self._current = 0
            self._total = len(events)
            self._workflow_name = workflow.get("name", "")

        thread = threading.Thread(
            target=self._play_loop, args=(events, speed, on_done), daemon=True
        )
        thread.start()
        return {"ok": True, "total": self._total}


player = Player()