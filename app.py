"""O2A - Observability for AI Flask entry point."""

from __future__ import annotations

import threading
from datetime import datetime
from flask import Flask, jsonify, render_template, request

import config
from core import storage
from core.agent import Agent
from core.ollama_client import OllamaClient
from core.player import player
from core.recorder import recorder
from flask_cors import CORS
app = Flask(__name__)
app.config.from_object(config.Config)
ollama = OllamaClient()
agent = Agent(ollama)
CORS(app, resources={r"/api/*": {"origins": "*"}})
_agent_run = {"active": False, "queue": [], "current": 0, "log": []}
_run_lock = threading.Lock()


# ============================================================== Page Routes
@app.route("/")
def index():
    return render_template("index.html", active="dashboard")


@app.route("/record")
def record_page():
    return render_template("record.html", active="record")


@app.route("/workflows")
def workflows_page():
    return render_template("workflows.html", active="workflows")


@app.route("/agent")
def agent_page():
    return render_template("agent.html", active="agent")


# ============================================================ system status
@app.route("/api/status")
def api_status():
    return jsonify(
        {
            "ollama": {
                "up": ollama.is_up(),
                "host": ollama.host,
                "model": ollama.model,
                "models": ollama.list_models(),
            },
            "recorder": recorder.status(),
            "player": player.status(),
            "workflow_count": len(storage.list_workflows()),
        }
    )


# ============================================================ recording
@app.route("/api/record/start", methods=["POST"])
def api_record_start():
    return jsonify(recorder.start())


@app.route("/api/record/event", methods=["POST"])
def api_record_event():
    """Receives DOM events recorded from client-side JavaScript."""
    body = request.get_json(silent=True) or {}
    if not body:
        return jsonify({"error": "No event data"}), 400
    return jsonify(recorder.add_event(body))


@app.route("/api/record/status")
def api_record_status():
    return jsonify(recorder.status())


# @app.route("/api/record/stop", methods=["POST"])
# def api_record_stop():
#     result = recorder.stop()
#     if not result.get("ok"):
#         return jsonify(result), 400

#     body = request.get_json(silent=True) or {}
#     name = body.get("name") or f"Recording {datetime.now():%Y-%m-%d %H:%M}"
#     description = body.get("description", "")
#     tags = body.get("tags", [])

#     if not description and result["events"]:
#         description = agent.summarise_recording(result["events"])

#     workflow = storage.save_workflow(
#         {
#             "name": name,
#             "description": description,
#             "tags": tags,
#             "duration": result["duration"],
#             "events": result["events"],
#         }
#     )
#     return jsonify(
#         {"ok": True, "workflow": {"id": workflow["id"], "name": workflow["name"]}}
#     )
@app.route("/api/record/stop", methods=["POST"])
def api_record_stop():
    result = recorder.stop()
    if not result.get("ok"):
        return jsonify(result), 400
    return jsonify(result) 

@app.route("/api/record/save", methods=["POST"])
def api_record_save():
    body = request.get_json(silent=True) or {}
    events = body.get("events", [])
    if not events:
        return jsonify({"error": "no events to save"}), 400

    name = body.get("name") or f"Recording {datetime.now():%Y-%m-%d %H:%M}"
    description = body.get("description", "")
    tags = body.get("tags", [])

    if not description:
        description = agent.summarise_recording(events)

    workflow = storage.save_workflow(
        {
            "name": name,
            "description": description,
            "tags": tags,
            "duration": body.get("duration", 0),
            "events": events,
        }
    )
    return jsonify(
        {"ok": True, "workflow": {"id": workflow["id"], "name": workflow["name"]}}
    )

# =========================================================== workflows
@app.route("/api/workflows")
def api_workflows():
    return jsonify(storage.list_workflows())


@app.route("/api/workflows/<workflow_id>")
def api_workflow(workflow_id):
    wf = storage.get_workflow(workflow_id)
    if wf is None:
        return jsonify({"error": "not found"}), 404
    return jsonify(wf)


@app.route("/api/workflows/<workflow_id>", methods=["PATCH"])
def api_workflow_update(workflow_id):
    body = request.get_json(silent=True) or {}
    wf = storage.update_meta(
        workflow_id,
        name=body.get("name"),
        description=body.get("description"),
        tags=body.get("tags"),
    )
    if wf is None:
        return jsonify({"error": "not found"}), 404
    return jsonify({"ok": True})


@app.route("/api/workflows/<workflow_id>", methods=["DELETE"])
def api_workflow_delete(workflow_id):
    if player.is_playing():
        return jsonify({"error": "stop playback first"}), 409
    ok = storage.delete_workflow(workflow_id)
    return jsonify({"ok": ok})


@app.route("/api/workflows/<workflow_id>/play", methods=["POST"])
def api_workflow_play(workflow_id):
    wf = storage.get_workflow(workflow_id)
    if wf is None:
        return jsonify({"error": "not found"}), 404
    body = request.get_json(silent=True) or {}
    speed = float(body.get("speed", 1.0))
    return jsonify(player.play(wf, speed=speed))


@app.route("/api/play/status")
def api_play_status():
    return jsonify(player.status())


@app.route("/api/play/stop", methods=["POST"])
def api_play_stop():
    player.stop()
    return jsonify({"ok": True})


# ========================================================== agent
@app.route("/api/agent/plan", methods=["POST"])
def api_agent_plan():
    body = request.get_json(silent=True) or {}
    demand = (body.get("demand") or "").strip()
    if not demand:
        return jsonify({"error": "demand required"}), 400
    model = body.get("model")
    return jsonify(agent.plan(demand, model=model))


def _run_plan(steps):
    with _run_lock:
        _agent_run.update({"active": True, "queue": steps, "current": 0, "log": []})

    for idx, step in enumerate(steps):
        with _run_lock:
            _agent_run["current"] = idx + 1
        wf = storage.get_workflow(step.get("workflow_id", ""))
        if wf is None:
            with _run_lock:
                _agent_run["log"].append(
                    {
                        "step": idx + 1,
                        "status": "skipped",
                        "name": step.get("workflow_id"),
                    }
                )
            continue
        done = threading.Event()
        result = player.play(
            wf, speed=float(step.get("speed", 1.0)),
            params=step.get("params", {}), on_done=done.set,
        )
        with _run_lock:
            _agent_run["log"].append(
                {
                    "step": idx + 1,
                    "status": "running" if result.get("ok") else "error",
                    "name": wf.get("name"),
                    "error": result.get("error", ""),
                }
            )
        if result.get("ok"):
            done.wait(timeout=600)
            with _run_lock:
                _agent_run["log"][-1]["status"] = "done"

    with _run_lock:
        _agent_run["active"] = False


@app.route("/api/agent/run", methods=["POST"])
def api_agent_run():
    body = request.get_json(silent=True) or {}
    steps = body.get("steps", [])
    if not steps:
        return jsonify({"error": "no steps to run"}), 400
    with _run_lock:
        if _agent_run["active"]:
            return jsonify({"error": "agent run already in progress"}), 409
    threading.Thread(target=_run_plan, args=(steps,), daemon=True).start()
    return jsonify({"ok": True, "steps": len(steps)})


@app.route("/api/agent/run/status")
def api_agent_run_status():
    with _run_lock:
        return jsonify(_agent_run)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=True)