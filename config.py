"""Application configuration for the O2A workflow-automation agent."""
import os
BASE_DIR = os.path.abspath(os.path.dirname(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
WORKFLOWS_DIR = os.path.join(DATA_DIR, "workflows")
SCREENSHOTS_DIR = os.path.join(DATA_DIR, "screenshots")
CAPTURE_SCREENSHOTS = True

#Make sure the storage folders exist on import.
for _d in (DATA_DIR, WORKFLOWS_DIR, SCREENSHOTS_DIR):
    os.makedirs(_d, exist_ok=True)

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY")

    # ---- Ollama ----
    OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
    OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "llama3.2")
    OLLAMA_TIMEOUT = int(os.environ.get("OLLAMA_TIMEOUT", 120))

    # ---- Recorder ----
    #Capture a screenshot on every mouse click (useful as visual context for the agent, but heavier on the disk)
    CAPTURE_SCREENSHOTS = os.environ.get("O2A_CAPTURE_SCREENSHOTS", "1") == "1"

    # --- Player ----
    # Delay (seconds) affed before each executed action as a safety cushion
    PLAYBACK_PAUSE = float(os.environ.get("O2A_PLAYBACK_PAUSE", "0.1"))
    # Cap on how long we honour recorded idle gaps between events
    MAX_EVENT_GAP = float(os.environ.get("O2A_MAX_EVENT_GAP", "3.0"))