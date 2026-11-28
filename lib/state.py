"""Tiny JSON state, committed back to the repo by the workflow.

Holds only non-personal data: the last digest date and links already sent,
so the digest never repeats an item. The daily commit also keeps the public
repo "active", so GitHub does not pause the schedule after 60 days.
"""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "state.json"
MAX_SEEN = 600


def load() -> dict:
    if PATH.exists():
        return json.loads(PATH.read_text())
    return {"last_digest": "", "seen_links": []}


def save(state: dict) -> None:
    state["seen_links"] = state.get("seen_links", [])[-MAX_SEEN:]
    PATH.write_text(json.dumps(state, indent=2, ensure_ascii=False) + "\n")
