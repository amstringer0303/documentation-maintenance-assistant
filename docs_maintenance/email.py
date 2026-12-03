from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage

import requests
from markdown_it import MarkdownIt

from docs_maintenance.models import RunReport


EMAIL_MARKDOWN = MarkdownIt("gfm-like", {"html": False, "breaks": True})


class PostmarkEmail:
    def __init__(self, server_token: str):
        self.server_token = server_token

    def send(self, sender: str, recipients: list[str], subject: str, body: str) -> str:
        if not self.server_token:
            raise RuntimeError("POSTMARK_SERVER_TOKEN is not configured")
        response = requests.post(
            "https://api.postmarkapp.com/email",
            headers={"Accept": "application/json", "Content-Type": "application/json",
                     "X-Postmark-Server-Token": self.server_token},
            json={"From": sender, "To": ", ".join(recipients),
                  "Subject": subject, "TextBody": body},
            timeout=30,
        )
        try:
            response_data = response.json()
        except ValueError:
            response_data = {}
        if not response.ok:
            error_code = response_data.get("ErrorCode", "unknown")
            message = response_data.get("Message", "Postmark returned an unreadable error response")
            raise RuntimeError(
                f"Postmark rejected the email (HTTP {response.status_code}, "
                f"ErrorCode {error_code}): {message}"
            )
        return str(response_data.get("MessageID", ""))


class GmailSMTPEmail:
    def __init__(self, app_password: str):
        self.app_password = "".join(app_password.split())

    def send(self, sender: str, recipients: list[str], subject: str, body: str) -> str:
        if not self.app_password:
            raise RuntimeError("GMAIL_APP_PASSWORD is not configured")
        message = EmailMessage()
        message["From"] = sender
        message["To"] = ", ".join(recipients)
        message["Subject"] = subject
        message.set_content(body)
        html_body = EMAIL_MARKDOWN.render(body)
        message.add_alternative(
            "<html><head><style>"
            "table { border-collapse: collapse; }"
            "th, td { border: 1px solid #dadce0; padding: 6px 8px; }"
            f"</style></head><body>{html_body}</body></html>",
            subtype="html",
        )
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=30) as server:
            server.starttls(context=ssl.create_default_context())
            server.login(sender, self.app_password)
            server.send_message(message)
        return "accepted by Gmail SMTP"


def email_provider(provider: str):
    if provider == "gmail":
        return GmailSMTPEmail(os.getenv("GMAIL_APP_PASSWORD", ""))
    if provider == "postmark":
        return PostmarkEmail(os.getenv("POSTMARK_SERVER_TOKEN", ""))
    raise RuntimeError(f"Unsupported email provider: {provider}")


def build_digest(report: RunReport) -> str:
    actionable = [finding for finding in report.findings
                  if finding.classification in (
                      "Evidence supports a correction",
                      "Potential update worth reviewing",
                      "Conflicting evidence or unable to verify",
                  )]
    query_budget = report.activity.budgets.get("search_queries", {})
    page_budget = report.activity.budgets.get("pages_read", {})
    documents_read = sum(bool(source.get("complete", True)) for source in report.documents_read)
    articles_read = sum(bool(source.get("complete", True)) for source in report.articles_read)
    lines = [
        f"Documentation maintenance run {report.run_id}",
        f"Completion: {report.completion_status}",
        f"Sources fully read: {documents_read}/{len(report.documents_read)} Google Doc(s), "
        f"{articles_read}/{len(report.articles_read)} article(s)",
        f"Research: {query_budget.get('used', len(report.activity.queries))} search queries, "
        f"{page_budget.get('used', len(report.activity.sources_opened))} source pages opened",
        f"Actionable findings: {len(actionable)}",
        "",
    ]
    coverage_issues = {}
    for failure in report.activity.failed_sources:
        coverage_issues[failure["url"]] = failure["error"]
    for source in report.documents_read + report.articles_read:
        if not source.get("complete", True):
            coverage_issues.setdefault(
                source.get("url") or source.get("source_id", "Source"),
                source.get("limitation") or "Source could not be read completely",
            )
    if report.activity.unreviewed:
        lines.append(
            f"Claims/topics not adequately checked: {len(report.activity.unreviewed)}"
        )
    if coverage_issues:
        lines.extend(["Coverage issues:"])
        lines.extend(f"- {url}: {error}" for url, error in coverage_issues.items())
    if report.activity.unreviewed:
        lines.extend(["Unreviewed claims/topics:"])
        lines.extend(
            f"- {item['claim_id']}: {item['reason']}"
            for item in report.activity.unreviewed
        )
    if coverage_issues or report.activity.unreviewed:
        lines.append("")

    for finding in actionable:
        if finding.classification == "Evidence supports a correction":
            action_text = "UPDATE THIS PASSAGE — the available evidence indicates it is out of date."
        else:
            action_text = "REVIEW THIS PASSAGE — the evidence is uncertain or conflicting."
        lines.extend([
            action_text,
            f"Passage to review: “{finding.quotation}”",
            f"Why: {finding.changed}",
            f"Evidence passage: “{finding.evidence_passage}”",
            f"Evidence source: {finding.evidence_url}",
        ])
        for location in finding.affected_locations:
            if location["source_type"] == "google_doc":
                action = "Update the Google Doc"
            else:
                action = "Update the published article"
            lines.append(f"{action}: {location['title']} — {location['location']} — {location['url']}")
        if finding.suggested_wording:
            lines.append(f"Suggested replacement (quoted from evidence): “{finding.suggested_wording}”")
        else:
            lines.append("Suggested replacement: None; the evidence does not establish safe replacement wording.")
        lines.append(f"Next step: {finding.suggested_action}")
        lines.append(f"Uncertainty: {finding.uncertainty}")
        lines.append("")
    if not actionable:
        if report.partial:
            lines.append("No actionable findings were identified; coverage was incomplete.")
        else:
            lines.append("No actionable changes found in the checked sources")
    return "\n".join(lines)
