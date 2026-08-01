"""The autonomous planning agent.

Given a natural-language request (a "demand") and the catalogue of recorded
workflows, the agent asks the local Ollama model to choose which workflow(s)
to run and in what order. It can also summarise a raw recording into a
human-readable description so users understand what each capture does.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from core import storage
from core.ollama_client import OllamaClient


PLANNER_SYSTEM = """You are O2A, an autonomous desktop-automation planner.
You help an employee by deciding which pre-recorded workflows to run to satisfy
a request. You NEVER invent workflows that are not in the provided catalogue.

Each workflow may declare named parameters (e.g. "amount", "account"). When a
workflow is used, extract concrete values for its parameters from the
employee's request and include them in "params". If a parameter's value isn't
mentioned in the request, omit it (the recorded default will be used instead).

Respond ONLY with a JSON object of this exact shape:
{
  "reasoning": "short explanation of your plan",
  "steps": [
    {"workflow_id": "<id from catalogue>", "why": "why this step is needed",
     "params": {"<param_name>": "<extracted value>"}}
  ],
  "confidence": 0.0-1.0,
  "needs_clarification": false,
  "clarifying_question": ""
}
If no workflow fits, return an empty steps array and set needs_clarification
to true with a helpful clarifying_question."""


class Agent:
    def __init__(self, client: Optional[OllamaClient] = None) -> None:
        self.client = client or OllamaClient()

    # -------------------------------------------------------- catalogue
    def _catalogue_text(self) -> str:
        workflows = storage.list_workflows()
        if not workflows:
            return "(no workflows recorded yet)"
        lines = []
        for wf in workflows:
            tags = ", ".join(wf.get("tags", [])) or "none"
            params = ", ".join(wf.get("parameters", [])) or "none"
            lines.append(
                f"- id={wf['id']} | name=\"{wf['name']}\" | "
                f"steps={wf['event_count']} | tags=[{tags}] | "
                f"params=[{params}] | desc=\"{wf.get('description', '')}\""
            )
        return "\n".join(lines)

    # -------------------------------------------------------- planning
    def plan(self, demand: str, model: Optional[str] = None) -> Dict[str, Any]:
        catalogue = self._catalogue_text()
        user_msg = (
            f"Available workflows:\n{catalogue}\n\n"
            f"Employee request:\n\"{demand}\"\n\n"
            "Decide the plan. Respond with JSON only."
        )
        try:
            raw = self.client.chat(
                messages=[
                    {"role": "system", "content": PLANNER_SYSTEM},
                    {"role": "user", "content": user_msg},
                ],
                model=model,
                json_mode=True,
            )
        except Exception as exc:
            return {
                "ok": False,
                "error": f"Could not reach Ollama: {exc}",
                "steps": [],
            }
            
        parsed = OllamaClient.parse_json(raw) or {}
        steps = parsed.get("steps", []) if isinstance(parsed, dict) else []
        
        # Enrich each step with the workflow name for the UI, and drop any
        # hallucinated ids that are not in storage.
        enriched: List[Dict[str, Any]] = []
        for step in steps:
            wf = storage.get_workflow(step.get("workflow_id", ""))
            if wf is None:
                continue
            allowed = set(wf.get("parameters", []))
            raw_params = step.get("params", {}) if isinstance(step.get("params"), dict) else {}
            params = {k: v for k, v in raw_params.items() if k in allowed}
            enriched.append(
                {
                    "workflow_id": wf["id"],
                    "name": wf.get("name", "Untitled"),
                    "why": step.get("why", ""),
                    "event_count": len(wf.get("events", [])),
                    "parameters": wf.get("parameters", []),
                    "params": params,
                }
            )
            
        return {
            "ok": True,
            "demand": demand,
            "reasoning": parsed.get("reasoning", "") if isinstance(parsed, dict) else "",
            "steps": enriched,
            "confidence": parsed.get("confidence", 0) if isinstance(parsed, dict) else 0,
            "needs_clarification": parsed.get("needs_clarification", False)
            if isinstance(parsed, dict)
            else False,
            "clarifying_question": parsed.get("clarifying_question", "")
            if isinstance(parsed, dict)
            else "",
            "raw": raw,
        }

    # -------------------------------------------------------- summarise
    def summarise_recording(
        self, events: List[Dict[str, Any]], model: Optional[str] = None
    ) -> str:
        """Produce a short natural-language description of a raw recording."""
        clicks = sum(1 for e in events if e.get("type") == "click")
        keys = [e.get("key", "") for e in events if e.get("type") == "key"]
        typed = "".join(k for k in keys if len(k) == 1)
        summary_input = (
            f"A desktop recording has {len(events)} events: {clicks} clicks and "
            f"{len(keys)} keystrokes. Text typed by the user (approx): "
            f"\"{typed[:400]}\"."
        )
        prompt = (
            "Summarise, in ONE concise sentence, what task this desktop "
            "recording most likely automates. Be specific and practical.\n\n"
            f"{summary_input}"
        )
        try:
            return self.client.generate(prompt, model=model).strip()
        except Exception:
            return f"Recorded task with {clicks} clicks and {len(keys)} keystrokes."

agent = Agent()