"""Persistence for recorded workflows.

Each workflow is stored as a single JSON file under ``WORKFLOWS_DIR`` and has
the shape::

    {
        "id": "wf_1720000000",
        "name": "Send daily report",
        "description": "...",
        "created_at": "2026-07-01T09:00:00",
        "duration": 42.1,
        "screen": {"width": 1920, "height": 1080},
        "events": [ {"type": "click", "x": 10, "y": 20, ...}, ... ],
        "tags": ["email", "reporting"]
    }
"""
from __future__ import annotations

import json
import os
import time
from datetime import datetime
from typing import Any, Dict, List, Optional

import config


def _path_for(workflow_id: str) -> str:
    safe = "".join(c for c in workflow_id if c.isalnum() or c in ("_", "-"))
    return os.path.join(config.WORKFLOWS_DIR, f"{safe}.json")


def new_id() -> str:
    return f"wf_{int(time.time())}"


def save_workflow(workflow: Dict[str, Any]) -> Dict[str, Any]:
    """Persist a workflow dict, filling in id/created_at when missing."""
    workflow.setdefault("id", new_id())
    workflow.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))
    workflow["parameters"] = sorted({
        e["param"] for e in workflow.get("events", [])
        if e.get("type") == "fill" and e.get("param")
    })
    with open(_path_for(workflow["id"]), "w", encoding="utf-8") as fh:
        json.dump(workflow, fh, indent=2)
    return workflow


def get_workflow(workflow_id: str) -> Optional[Dict[str, Any]]:
    path = _path_for(workflow_id)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def list_workflows() -> List[Dict[str, Any]]:
    """Return lightweight summaries (no event payloads) for every workflow."""
    items: List[Dict[str, Any]] = []
    for name in os.listdir(config.WORKFLOWS_DIR):
        if not name.endswith(".json"):
            continue
        try:
            with open(os.path.join(config.WORKFLOWS_DIR, name), "r", encoding="utf-8") as fh:
                wf = json.load(fh)
        except (OSError, json.JSONDecodeError):
            continue
        items.append(
            {
                "id": wf.get("id"),
                "name": wf.get("name", "Untitled"),
                "description": wf.get("description", ""),
                "created_at": wf.get("created_at"),
                "duration": wf.get("duration", 0),
                "event_count": len(wf.get("events", [])),
                "tags": wf.get("tags", []),
            }
        )
    items.sort(key=lambda i: i.get("created_at") or "", reverse=True)
    return items


def delete_workflow(workflow_id: str) -> bool:
    path = _path_for(workflow_id)
    if os.path.exists(path):
        os.remove(path)
        return True
    return False


def update_meta(workflow_id: str, **fields: Any) -> Optional[Dict[str, Any]]:
    wf = get_workflow(workflow_id)
    if wf is None:
        return None
    for key, value in fields.items():
        if value is not None:
            wf[key] = value
    return save_workflow(wf)