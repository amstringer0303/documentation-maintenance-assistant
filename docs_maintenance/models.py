from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable


@dataclass
class Passage:
    source_type: str
    source_id: str
    title: str
    url: str
    tab: str
    section: str
    quotation: str
    location: str


@dataclass
class SourceDocument:
    source_type: str
    source_id: str
    title: str
    url: str
    passages: list[Passage]
    complete: bool = True
    limitation: str = ""


@dataclass
class Claim:
    claim_id: str
    project: str
    quotation: str
    context: str
    claim_type: str
    occurrences: list[Passage]


@dataclass
class RetrievedSource:
    url: str
    title: str
    text: str
    snippet: str = ""
    publication_date: str = ""
    retrieved_at: str = ""


@dataclass
class Finding:
    classification: str
    claim_id: str
    quotation: str
    project: str
    changed: str
    evidence_url: str
    evidence_passage: str
    source_date: str
    retrieval_date: str
    suggested_action: str
    suggested_wording: str
    uncertainty: str
    affected_locations: list[dict]


@dataclass
class RunActivity:
    queries: list[dict] = field(default_factory=list)
    sources_opened: list[dict] = field(default_factory=list)
    failed_sources: list[dict] = field(default_factory=list)
    model_calls: int = 0
    unreviewed: list[dict] = field(default_factory=list)
    budgets: dict = field(default_factory=dict)


@dataclass
class RunReport:
    run_id: str
    run_time: str
    documents_read: list[dict]
    articles_read: list[dict]
    claims: list[dict]
    projects: list[str]
    activity: RunActivity
    findings: list[Finding]
    completion_status: str
    partial: bool
