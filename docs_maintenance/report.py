from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from docs_maintenance.models import RunReport


def report_json(report: RunReport) -> str:
    return json.dumps(dataclasses.asdict(report), indent=2, ensure_ascii=False)


def report_markdown(report: RunReport) -> str:
    lines = [
        f"# Documentation maintenance report",
        f"",
        f"- Run ID: `{report.run_id}`",
        f"- Run time: {report.run_time}",
        f"- Completion: {report.completion_status}",
        f"",
        "## Documents and articles successfully read",
    ]
    for item in report.documents_read + report.articles_read:
        lines.append(f"- {item['title']} ({item['url'] or item['source_id']})")
    if not (report.documents_read or report.articles_read):
        lines.append("- None")

    lines += ["", "## Claims and projects considered"]
    lines.append(f"- Projects: {', '.join(report.projects) or 'None'}")
    lines.append(f"- Claims: {len(report.claims)}")

    lines += ["", "## Queries performed"]
    if report.activity.queries:
        for query in report.activity.queries:
            lines.append(f"- `{query['query']}`")
    else:
        lines.append("- None")

    lines += ["", "## Sources actually opened"]
    if report.activity.sources_opened:
        for source in report.activity.sources_opened:
            lines.append(f"- {source['url']}")
    else:
        lines.append("- None")

    lines += ["", "## Findings"]
    if report.findings:
        for finding in report.findings:
            lines += [
                f"### {finding.classification}",
                f"**Quotation:** {finding.quotation}",
                f"**What changed:** {finding.changed}",
                f"**Evidence:** {finding.evidence_url}",
                f"**Supporting passage:** {finding.evidence_passage}",
                f"**Suggested action:** {finding.suggested_action}",
                f"**Affected locations:**",
            ]
            for location in finding.affected_locations:
                kind = "Update the Google Doc" if location["source_type"] == "google_doc" else "Update the published article"
                lines.append(f"- {kind}: {location['title']} — {location['location']} — {location['url']}")
            if finding.suggested_wording:
                lines.append(f"**Suggested replacement (quoted from evidence):** {finding.suggested_wording}")
            else:
                lines.append("**Suggested replacement:** None; evidence does not establish safe replacement wording.")
    else:
        lines.append("- No actionable changes found in the checked sources")

    lines += ["", "## Failed sources"]
    for failure in report.activity.failed_sources:
        lines.append(f"- {failure['url']}: {failure['error']}")
    if not report.activity.failed_sources:
        lines.append("- None")

    lines += ["", "## Claims/topics not adequately checked"]
    for item in report.activity.unreviewed:
        lines.append(f"- {item['claim_id']}: {item['reason']}")
    if not report.activity.unreviewed:
        lines.append("- None")

    lines += ["", "## Budget usage"]
    for name, values in report.activity.budgets.items():
        lines.append(f"- {name}: {values}")
    return "\n".join(lines)
