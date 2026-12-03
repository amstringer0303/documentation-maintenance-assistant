from __future__ import annotations

import argparse
import os
from pathlib import Path

from docs_maintenance.config import Settings
from docs_maintenance.monitor import Monitor
from docs_maintenance.report import report_markdown


def main() -> None:
    parser = argparse.ArgumentParser(description="Documentation maintenance assistant")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("demo")
    sub.add_parser("dry-run")
    sub.add_parser("run")
    sub.add_parser("test-email")
    args = parser.parse_args()

    config_path = os.getenv("DOCS_MAINTENANCE_CONFIG", "config.toml")
    settings = Settings.load(config_path)

    if args.command == "demo":
        if not settings.google_doc_ids:
            settings.google_doc_ids = ["doc-1"]
        if not settings.substack_article_urls:
            settings.substack_article_urls = ["https://fixture.example/p/article-one"]
        report = Monitor(settings, fixture_dir="tests/fixtures", dry_run=True).run()
        print(report_markdown(report))
    elif args.command == "dry-run":
        report = Monitor(settings, dry_run=True).run()
        print(report_markdown(report))
    elif args.command == "run":
        report = Monitor(settings, dry_run=False).run()
        print(report_markdown(report))
    elif args.command == "test-email":
        if not settings.email_enabled:
            raise SystemExit("Email is disabled. Set email.enabled=true before test-email.")
        from docs_maintenance.email import email_provider
        provider = email_provider(settings.email_provider)
        message_id = provider.send(
            settings.sender,
            settings.recipients,
            "Documentation maintenance test email",
            "This is a deliberate test from the documentation maintenance assistant.",
        )
        print(f"Test email accepted by {settings.email_provider}; reference: {message_id}")


if __name__ == "__main__":
    main()
