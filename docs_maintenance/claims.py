from __future__ import annotations

import hashlib
import re
from collections import defaultdict

from docs_maintenance.models import Claim, Passage, SourceDocument

MAINTENANCE_PATTERNS = [
    r"\b(?:is|are|remains|continues to be)\s+(?:currently\s+|now\s+|still\s+)?(?:active|maintained|supported|available|deprecated|discontinued)\b",
    r"\b(?:is|are)\s+(?:the\s+)?latest\s+(?:release|version|model)\b",
    r"\b(?:works?|runs?|operates?)\s+(?:fully\s+)?offline\b",
    r"\b(?:requires?|needs?)\s+(?:an?\s+)?(?:internet|cloud|network)\b",
    r"\b(?:does not|doesn't)\s+(?:upload|send|transmit|store)\b",
    r"\b(?:licensed?|licensing)\b.{0,30}\b(?:open source|open-source|commercial|proprietary|permissive)\b",
    r"\b(?:memory|RAM|hardware)\s+(?:requirements?|compatibility|support)\b",
]

EDITORIAL_PATTERNS = [
    r"^(?:should|could|we should|consider|todo|tbd|question|open question|this isn't|this is not)\b",
    r"\b(in (?:my|our) opinion|I think|we believe|we should|we hope|we will|will be)\b",
    r"\b(our values|our team|our work|fieldnotes|reflections|wonders|considers|writes about)\b",
]

HISTORICAL_PATTERNS = [
    r"\b(?:in|during|as of)\b.*\b(?:202\d|19\d\d)\b",
    r"\b(?:we tested|we used|we observed|was released|was launched|previously)\b",
]


def extract_claims(documents: list[SourceDocument]) -> list[Claim]:
    occurrences: dict[str, Claim] = {}
    for document in documents:
        for passage in document.passages:
            text = _clean(passage.quotation)
            if not _looks_like_claim(text):
                continue
            project = _guess_project(text)
            key = project.lower() + ":" + _normalized_claim(text)
            claim_id = hashlib.sha256(key.encode()).hexdigest()[:16]
            if claim_id not in occurrences:
                occurrences[claim_id] = Claim(claim_id, project, text, text,
                                              _claim_type(text), [])
            occurrences[claim_id].occurrences.append(passage)
    return list(occurrences.values())


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _looks_like_claim(text: str) -> bool:
    low = text.lower()
    if len(text) < 25:
        return False
    if re.search(r"\b(?:promotional|subscriber|subscribe|newsletter|discussion|comment)\b", low):
        return False
    if any(re.search(pattern, low, re.I) for pattern in EDITORIAL_PATTERNS):
        return False
    if any(re.search(pattern, low, re.I) for pattern in HISTORICAL_PATTERNS):
        if re.search(r"\b(latest|current|active|maintained|available|supported)\b", low):
            pass
        else:
            return False
    return any(re.search(pattern, low, re.I) for pattern in MAINTENANCE_PATTERNS)


def _normalized_claim(text: str) -> str:
    low = text.lower()
    low = re.sub(r"[^a-z0-9]+", " ", low)
    return " ".join(sorted(set(low.split())))


def _guess_project(text: str) -> str:
    words = re.findall(r"\b(?:[A-Z][A-Za-z0-9]*(?:[ -][A-Z][A-Za-z0-9]*)*)\b", text)
    blocked = {"The", "This", "Latest", "We", "Our", "In", "At", "It"}
    names = [word for word in words if word not in blocked]
    return names[0] if names else "Unspecified project"


def _claim_type(text: str) -> str:
    low = text.lower()
    if "offline" in low or "internet" in low or "cloud" in low:
        return "connectivity"
    if "memory" in low or "ram" in low or "hardware" in low:
        return "hardware"
    if "license" in low or "open source" in low:
        return "licensing"
    if "maintain" in low or "active" in low or "prototype" in low:
        return "maintenance"
    return "availability_or_release"
