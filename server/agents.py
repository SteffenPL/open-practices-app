"""Optional harnesses used with a contribution, independent of author identity."""
import json
from pathlib import Path

AGENTS = json.loads(Path(__file__).with_suffix(".json").read_text())


def encode_agents(value):
    if not isinstance(value, list) or any(not isinstance(key, str) or key not in AGENTS for key in value):
        raise ValueError("Choose supported agents from the list.")
    return json.dumps(list(dict.fromkeys(value)))
