"""Playwright-based Web Workflow Player.

Executes recorded DOM events (navigations, fills, clicks) using Playwright.
"""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, List, Optional

try:
    from playwright.sync_api import sync_playwright

    _PLAY_AVAILABLE = True
    _PLAY_ERROR = None
except Exception as exc:
    sync_playwright = None  # type: ignore
    _PLAY_AVAILABLE = False
    _PLAY_ERROR = str(exc)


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

    def _play_loop(
        self,
        events: List[Dict[str, Any]],
        speed: float,
        params: Optional[Dict[str, str]],
        on_done: Optional[Callable[[], None]],
    ) -> None:
        params = params or {}
        try:
            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)
                page = browser.new_page()

                for idx, event in enumerate(events):
                    with self._lock:
                        if self._stop_flag:
                            break
                        self._current = idx + 1

                    etype = event.get("type")
                    selector = event.get("selector")

                    if etype == "navigate":
                        page.goto(event["url"])
                    elif etype == "fill":
                        value = params.get(event.get("param"), event.get("value", ""))
                        page.fill(selector, str(value))
                        page.locator(selector).blur()
                    elif etype == "click":
                        page.click(selector)

                    time.sleep(0.4 / max(speed, 0.1))

                browser.close()
        except Exception as exc:
            print(f"[Player Error] {exc}")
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
        params: Optional[Dict[str, str]] = None,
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
            target=self._play_loop,
            args=(events, speed, params, on_done),
            daemon=True,
        )
        thread.start()
        return {"ok": True, "total": self._total}


player = Player()