from __future__ import annotations

import os
import smtplib
import ssl
from email.message import EmailMessage

import requests

from docs_maintenance.models import RunReport
from docs_maintenance.report import report_markdown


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
    lines = [
        f"Documentation maintenance run {report.run_id}",
        f"Completion: {report.completion_status}",
        f"Actionable findings: {len(actionable)}",
        "",
    ]
    for finding in actionable:
        lines.extend([
            f"Finding: {finding.classification}",
            f"Quotation: {finding.quotation}",
            f"What changed: {finding.changed}",
            f"Evidence: {finding.evidence_url}",
        ])
        for location in finding.affected_locations:
            if location["source_type"] == "substack":
                action = "Update the published Substack article"
            else:
                action = "Update the Google Doc"
            lines.append(f"{action}: {location['title']} — {location['location']} — {location['url']}")
        lines.append(f"Suggested next step: {finding.suggested_action}")
        lines.append("")
    if not actionable:
        lines.append("No actionable changes found in the checked sources")
    return "\n".join(lines)
