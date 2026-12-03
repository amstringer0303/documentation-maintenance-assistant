from __future__ import annotations

import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

from docs_maintenance.claims import extract_claims
from docs_maintenance.config import Settings
from docs_maintenance.email import build_digest, email_provider
from docs_maintenance.evidence import evaluate_claim
from docs_maintenance.models import Finding, RunActivity, RunReport, SourceDocument
from docs_maintenance.readers.google_docs import GoogleDocsReader
from docs_maintenance.readers.substack import SubstackReader
from docs_maintenance.readers.substack import PublicArticleReader
from docs_maintenance.report import report_json, report_markdown
from docs_maintenance.search import BraveSearch, read_page
from docs_maintenance.state import StateStore, finding_fingerprint


class Monitor:
    def __init__(self, settings: Settings, fixture_dir: str | Path | None = None,
                 dry_run: bool = True):
        self.settings = settings
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None
        self.dry_run = dry_run
        self.activity = RunActivity()

    def run(self) -> RunReport:
        started = time.monotonic()
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
        run_time = datetime.now(timezone.utc).isoformat()

        google = GoogleDocsReader(
            fixture_dir=self.fixture_dir,
            service_account_json=os.getenv("GOOGLE_SERVICE_ACCOUNT_JSON"),
        )
        substack = SubstackReader(fixture_dir=self.fixture_dir)
        article_reader = PublicArticleReader()

        documents: list[SourceDocument] = []
        articles: list[SourceDocument] = []
        for doc_id in self.settings.google_doc_ids:
            try:
                documents.append(google.read(doc_id))
            except Exception as exc:
                documents.append(SourceDocument(
                    "google_doc", doc_id,
                    "Google Doc not accessible",
                    f"https://docs.google.com/document/d/{doc_id}/edit",
                    [], False,
                    f"Could not read latest contents: {exc}",
                ))
                self.activity.failed_sources.append({
                    "url": f"https://docs.google.com/document/d/{doc_id}/edit",
                    "error": str(exc),
                })

        for article_url in getattr(self.settings, "blog_article_urls", []):
            articles.append(article_reader.read_url(article_url))

        article_urls = list(self.settings.substack_article_urls)
        if self.settings.substack_rss_feed:
            for url in substack.discover_feed(self.settings.substack_rss_feed):
                if url not in article_urls:
                    article_urls.append(url)
        if self.settings.substack_article_urls or self.settings.substack_rss_feed:
            for url in article_urls:
                articles.append(substack.read_url(url))

        all_sources = documents + articles
        claims = extract_claims(all_sources)
        search = BraveSearch(os.getenv("BRAVE_SEARCH_API_KEY", ""), fixture_dir=self.fixture_dir)
        findings: list[Finding] = []

        for claim in claims:
            if len(self.activity.queries) >= self.settings.search_query_budget:
                self.activity.unreviewed.append({
                    "claim_id": claim.claim_id,
                    "reason": "Search-query budget exhausted",
                })
                continue
            if time.monotonic() - started >= self.settings.runtime_budget:
                self.activity.unreviewed.append({
                    "claim_id": claim.claim_id,
                    "reason": "Runtime budget exhausted",
                })
                continue

            query = f"{claim.project} {claim.claim_type} official documentation"
            self.activity.queries.append({"query": query, "claim_id": claim.claim_id})
            try:
                results = search.search(query)
            except Exception as exc:
                self.activity.failed_sources.append({"url": "Brave Search", "error": str(exc)})
                self.activity.unreviewed.append({
                    "claim_id": claim.claim_id,
                    "reason": f"Search failed: {exc}",
                })
                continue

            retrieved = []
            for result in results[:3]:
                url = result.get("url")
                if not url:
                    continue
                if len(retrieved) + len(self.activity.sources_opened) >= self.settings.page_budget:
                    self.activity.unreviewed.append({
                        "claim_id": claim.claim_id,
                        "reason": "Page-reading budget exhausted",
                    })
                    break
                try:
                    source = read_page(url, fixture_dir=self.fixture_dir)
                    source.snippet = result.get("description", "")
                    source.publication_date = result.get("date", "")
                    retrieved.append(source)
                    self.activity.sources_opened.append({
                        "url": url,
                        "title": result.get("title", ""),
                        "claim_id": claim.claim_id,
                    })
                except Exception as exc:
                    self.activity.failed_sources.append({"url": url, "error": str(exc)})

            finding = evaluate_claim(claim, retrieved)
            if finding:
                findings.append(finding)

        partial = bool(self.activity.unreviewed or self.activity.failed_sources)
        completion = "partial" if partial else "complete"
        self.activity.budgets = {
            "search_queries": {
                "used": len(self.activity.queries),
                "limit": self.settings.search_query_budget,
            },
            "pages_read": {
                "used": len(self.activity.sources_opened),
                "limit": self.settings.page_budget,
            },
            "model_calls": {
                "used": self.activity.model_calls,
                "limit": self.settings.model_budget,
            },
            "runtime_seconds": {
                "used": round(time.monotonic() - started, 2),
                "limit": self.settings.runtime_budget,
            },
        }

        report = RunReport(
            run_id=run_id,
            run_time=run_time,
            documents_read=[
                {"source_id": doc.source_id, "title": doc.title, "url": doc.url,
                 "complete": doc.complete, "limitation": doc.limitation}
                for doc in documents
            ],
            articles_read=[
                {"source_id": doc.source_id, "title": doc.title, "url": doc.url,
                 "complete": doc.complete, "limitation": doc.limitation}
                for doc in articles
            ],
            claims=[{"claim_id": claim.claim_id, "project": claim.project,
                     "quotation": claim.quotation, "occurrences": len(claim.occurrences)}
                    for claim in claims],
            projects=sorted({claim.project for claim in claims}),
            activity=self.activity,
            findings=findings,
            completion_status=completion,
            partial=partial,
        )

        reports_dir = Path("reports")
        reports_dir.mkdir(exist_ok=True)
        (reports_dir / f"{run_id}.json").write_text(report_json(report))
        (reports_dir / f"{run_id}.md").write_text(report_markdown(report))

        state_store = StateStore(self.settings.state_path)
        state = state_store.load()
        for url in article_urls:
            if url not in state["article_urls"]:
                state["article_urls"].append(url)

        should_email = (
            self.settings.email_enabled
            and self.settings.recipients
            and self.settings.sender
            and (findings or partial or self.settings.send_no_findings)
        )
        if should_email and not self.dry_run:
            new_findings = []
            for finding in findings:
                fingerprint = finding_fingerprint(finding)
                if fingerprint not in state["findings"]:
                    new_findings.append(finding)
                    state["findings"][fingerprint] = {
                        "claim_id": finding.claim_id,
                        "evidence_url": finding.evidence_url,
                        "classification": finding.classification,
                    }
            if new_findings or partial:
                provider = email_provider(self.settings.email_provider)
                subject = f"Documentation maintenance: {len(new_findings)} new finding(s)"
                try:
                    message_id = provider.send(
                        self.settings.sender,
                        self.settings.recipients,
                        subject,
                        build_digest(report),
                    )
                    state.setdefault("emails", {})[run_id] = message_id
                except Exception as exc:
                    report.completion_status = "failed"
                    report.partial = True
                    self.activity.failed_sources.append({
                        "url": "Postmark email",
                        "error": str(exc),
                    })
                    (reports_dir / f"{run_id}.json").write_text(report_json(report))
                    (reports_dir / f"{run_id}.md").write_text(report_markdown(report))
                    raise RuntimeError(f"Email provider failed: {exc}") from exc

        if not self.dry_run:
            state_store.save(state)
        return report
