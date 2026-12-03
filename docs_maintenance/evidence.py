from __future__ import annotations

import re
from docs_maintenance.models import Claim, Finding, RetrievedSource

NEGATIVE_TERMS = ("discontinued", "deprecated", "no longer", "not supported", "shut down")
POSITIVE_TERMS = ("released", "launch", "available", "supported", "maintained", "active")


def evaluate_claim(claim: Claim, sources: list[RetrievedSource]) -> Finding | None:
    if not sources:
        return None
    source = sources[0]
    evidence_line = _supporting_passage(source.text, claim.quotation, claim.project)
    low_evidence = evidence_line.lower()
    low_claim = claim.quotation.lower()
    project_is_named = claim.project.lower() in low_evidence
    correction_is_supported = (
        project_is_named
        and any(term in low_evidence for term in NEGATIVE_TERMS)
        and any(term in low_claim for term in POSITIVE_TERMS)
    )
    positive = project_is_named and any(term in low_evidence for term in POSITIVE_TERMS)

    if correction_is_supported:
        classification = "Evidence supports a correction"
        changed = "The retrieved source specifically reports a changed or ended status."
        action = "Update this passage; the retrieved evidence contradicts its current status."
    elif positive and claim.claim_type in ("maintenance", "availability_or_release"):
        classification = "No actionable change found in the sources checked"
        changed = "The retrieved evidence did not identify a specific contradiction."
        action = "No immediate rewrite; retain for the next scheduled check"
    else:
        classification = "Conflicting evidence or unable to verify"
        changed = "The retrieved evidence is not specific enough to confirm or contradict the quotation."
        action = "Review manually"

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
    evidence_passage = evidence_line or " ".join(source.text.split())[:500]
    suggested_wording = evidence_line if correction_is_supported else ""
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
        suggested_wording=suggested_wording,
        uncertainty=(
            "The replacement wording is quoted directly from retrieved evidence; "
            "review it in context before updating."
            if suggested_wording
            else "The evidence does not support a safe replacement sentence; review manually."
        ),
        affected_locations=locations,
    )


def _supporting_passage(text: str, quotation: str, project: str) -> str:
    sentences = re.split(r"(?<=[.!?])\s+", text)
    quotation_terms = set(re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", quotation.lower()))
    scored = []
    for sentence in sentences:
        low_sentence = sentence.lower()
        if project.lower() not in low_sentence:
            continue
        words = set(re.findall(r"[A-Za-z][A-Za-z0-9_-]{3,}", low_sentence))
        score = len(quotation_terms & words)
        if score:
            scored.append((score, sentence.strip()))
    return max(scored, default=(0, ""))[1][:1000] if scored else ""
