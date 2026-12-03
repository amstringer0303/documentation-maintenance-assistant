from __future__ import annotations

import re
from docs_maintenance.models import Claim, Finding, RetrievedSource

NEGATIVE_TERMS = ("discontinued", "deprecated", "no longer", "not supported", "shut down")
POSITIVE_TERMS = ("released", "launch", "available", "supported", "maintained", "active")


def evaluate_claim(claim: Claim, sources: list[RetrievedSource]) -> Finding | None:
    if not sources:
        return None
    source = sources[0]
    low_text = source.text.lower()
    low_claim = claim.quotation.lower()
    negative = any(term in low_text for term in NEGATIVE_TERMS)
    positive = any(term in low_text for term in POSITIVE_TERMS)

    if negative:
        classification = "Evidence supports a correction"
        changed = "The source describes a discontinuation, deprecation, or loss of support."
        action = "Update or flag the quotation for review"
    elif positive and claim.claim_type in ("maintenance", "availability_or_release"):
        classification = "No actionable change found in the sources checked"
        changed = "The retrieved evidence did not identify a specific contradiction."
        action = "No immediate rewrite; retain for the next scheduled check"
    else:
        classification = "Conflicting evidence or unable to verify"
        changed = "The retrieved evidence is not specific enough to confirm or contradict the quotation."
        action = "Review manually"

    evidence_line = _supporting_passage(source.text, claim.quotation)
    locations = [
        {
            "source_type": occurrence.source_type,
            "source_id": occurrence.source_id,
            "title": occurrence.title,
            "url": occurrence.url,
            "location": occurrence.location,
            "tab": occurrence.tab,
            "section": occurrence.section,
        }
        for occurrence in claim.occurrences
    ]
    if evidence_line:
        evidence_passage = evidence_line
    else:
        evidence_passage = " ".join(source.text.split())[:500]
    return Finding(
        classification=classification,
        claim_id=claim.claim_id,
        quotation=claim.quotation,
        project=claim.project,
        changed=changed,
        evidence_url=source.url,
        evidence_passage=evidence_passage,
        source_date=source.publication_date,
        retrieval_date=source.retrieved_at,
        suggested_action=action,
        suggested_wording="",
        uncertainty="Verify the retrieved evidence and exact subject before editing.",
        affected_locations=locations,
    )


def _supporting_passage(text: str, quotation: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text)
    quotation_terms = set(re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", quotation.lower()))
    scored = []
    for sentence in sentences:
        words = set(re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", sentence.lower()))
        score = len(quotation_terms & words)
        if score:
            scored.append((score, sentence.strip()))
    return max(scored, default=(0, ""))[1][:1000] if scored else ""
