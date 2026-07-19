"""Thin wrapper around the local Ollama REST API."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Optional

import requests

import config


class OllamaClient:
    def __init__(self, host: Optional[str] = None, model: Optional[str] = None) -> None:
        self.host = (host or config.Config.OLLAMA_HOST).rstrip("/")
        self.model = model or config.Config.OLLAMA_MODEL
        self.timeout = config.Config.OLLAMA_TIMEOUT

    # -------------------------------------------------------- health
    def is_up(self) -> bool:
        try:
            requests.get(f"{self.host}/api/tags", timeout=5)
            return True
        except requests.RequestException:
            return False

    def list_models(self) -> List[str]:
        try:
            resp = requests.get(f"{self.host}/api/tags", timeout=10)
            resp.raise_for_status()
            data = resp.json()
            return [m.get("name") for m in data.get("models", []) if m.get("name")]
        except requests.RequestException:
            return []

    # -------------------------------------------------------- generate
    def chat(
        self,
        messages: List[Dict[str, str]],
        model: Optional[str] = None,
        json_mode: bool = False,
        temperature: float = 0.2,
    ) -> str:
        payload: Dict[str, Any] = {
            "model": model or self.model,
            "messages": messages,
            "stream": False,
            "options": {"temperature": temperature},
        }
        if json_mode:
            payload["format"] = "json"
        resp = requests.post(
            f"{self.host}/api/chat", json=payload, timeout=self.timeout
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("message", {}).get("content", "")

    def generate(
        self, prompt: str, model: Optional[str] = None, json_mode: bool = False
    ) -> str:
        payload: Dict[str, Any] = {
            "model": model or self.model,
            "prompt": prompt,
            "stream": False,
        }
        if json_mode:
            payload["format"] = "json"
        resp = requests.post(
            f"{self.host}/api/generate", json=payload, timeout=self.timeout
        )
        resp.raise_for_status()
        return resp.json().get("response", "")

    @staticmethod
    def parse_json(text: str) -> Optional[Any]:
        """Best-effort extraction of a JSON object/array from model output."""
        text = text.strip()
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass
        # Fall back to slicing the outermost braces/brackets.
        for opener, closer in (("{", "}"), ("[", "]")):
            start = text.find(opener)
            end = text.rfind(closer)
            if start != -1 and end != -1 and end > start:
                try:
                    return json.loads(text[start : end + 1])
                except json.JSONDecodeError:
                    continue
        return None