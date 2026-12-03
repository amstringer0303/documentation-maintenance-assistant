from __future__ import annotations

import hashlib
import json
from pathlib import Path


class StateStore:
    def __init__(self, path: str = "review_state.json"):
        self.path = Path(path)

    def load(self) -> dict:
        if not self.path.exists():
            return {"article_urls": [], "findings": {}, "emails": {}}
        state = json.loads(self.path.read_text())
        state.setdefault("article_urls", [])
        state.setdefault("findings", {})
        state.setdefault("emails", {})
        return state

    def save(self, state: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")


def finding_fingerprint(finding) -> str:
    data = f"{finding.claim_id}|{finding.evidence_url}|{finding.classification}|{finding.changed}|{finding.evidence_passage}"
    return hashlib.sha256(data.encode()).hexdigest()
