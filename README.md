# Documentation Maintenance Assistant

A Python 3.12 application that reads explicitly configured Google Docs and public
Substack articles, extracts potentially changing factual claims, researches
authoritative sources, validates findings, and optionally emails a digest.

It never edits documents or articles and never rewrites work automatically.

## Start locally

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e .
pip install pytest
```

No credentials are needed for offline demonstration or tests.

```bash
docs-maintenance demo
pytest -q
```

The fixture demonstration prints Markdown and writes JSON/Markdown reports under
`reports/`.

## First live dry run

1. Copy `config.example.toml` to `config.toml`.
2. Add Google Doc IDs and public Substack URLs in `[sources]`.
3. Configure Codespaces or Actions secrets as described below.
4. Run:

```bash
docs-maintenance dry-run
```

The report is in `reports/<run-id>.md` and `reports/<run-id>.json`.
Dry-run mode does not send email or update alert history.

## Configuration locations

- Google Doc IDs: `config.toml`, `sources.google_doc_ids`.
- Existing article URLs: `config.toml`, `sources.substack_article_urls`.
- Public blog article URLs: `config.toml`, `sources.blog_article_urls`.
- RSS discovery: `config.toml`, `sources.substack_rss_feed`.
- Series/topic filter: `config.toml`, `sources.series_topics`.
- Email sender and recipients: `config.toml`, `[email]`.
- Search and runtime limits: `config.toml`, `[budgets]`.
- State file: `config.toml`, `state.path`.

Keep deployment settings in the local, ignored `config.toml`. Use
`config.example.toml` for a public example.

## Credentials

### Codespaces

Add repository or Codespaces secrets under the repository's GitHub Settings,
then expose them to the Codespace:

- `GOOGLE_SERVICE_ACCOUNT_JSON`: complete service-account JSON, as one secret.
- `BRAVE_SEARCH_API_KEY`
- `OPENAI_API_KEY`
- `GMAIL_APP_PASSWORD` (for the configured Gmail SMTP provider), or
  `POSTMARK_SERVER_TOKEN` (if `[email].provider = "postmark"`).

An Actions secret is not automatically available in Codespaces. This application
does read credentials only from environment variables.

For Google Docs, share only the explicitly listed documents with the service
account. The app requests documents.readonly only. It does not modify
permissions or scan Drive.

### GitHub Actions

Add repository Actions secrets with the same names. The workflow passes them to
the review process. Store the complete local `config.toml` in the
`DOCS_MAINTENANCE_CONFIG_TOML` Actions secret. The runner uses this file
without publishing it or uploading review reports as artifacts.

For Gmail SMTP, the account needs 2-Step Verification and an app password.
Google may disable app passwords for managed accounts or accounts using
security-key-only verification. Use a verified `From` address that belongs to
the authenticated Gmail account. Keep the app password in an environment
secret, not in `config.toml`.

For Postmark, sender identity and recipient addresses must be explicitly
configured and permitted by the account.

## Commands

```bash
docs-maintenance demo       # Fixture-only demonstration
pytest -q                   # Offline tests
docs-maintenance dry-run    # Live sources, no email/history changes
docs-maintenance test-email # Deliberate test email
docs-maintenance run        # Live review and enabled notification
```

The test-email command is disabled unless `[email].enabled = true`, and
recipient/sender values and `POSTMARK_SERVER_TOKEN` must be valid.

## Weekly schedule

The workflow schedules both 13:00 and 14:00 UTC on Thursdays because GitHub
Actions uses UTC. A Los Angeles timezone guard runs only at 6:00 local time,
so daylight-saving changes do not require an ordinary UTC cron edit.

GitHub scheduled execution and email delivery may be delayed. Manual runs are
available under Actions. Default manual execution is dry-run.

Enable live email by setting `[email].enabled = true`, configuring sender and
recipients, and adding `POSTMARK_SERVER_TOKEN`. The workflow sends only when
manual dry-run is false or the schedule runs.

## Persistent state

The workflow restores `review_state.json` from the `docs-maintenance-state`
branch and saves finding fingerprints and email acceptance references.
Source URLs and finding details stay out of the committed state.

State and run reports are not modification evidence: report status is
`No actionable changes found in the checked sources`, never a claim that
everything is up to date.

## Search and provider behavior

- Brave Search returns explicit queries and result URLs.
- Relevant HTML pages are retrieved and read, not just snippets.
- PDF extraction limitations are disclosed.
- Access and rate-limit failures are coverage failures.
- Google and Substack sources are read-only.
- No unpublished document text is sent as a search query.
- Search queries, source pages, model calls, and runtime are budgeted.

OpenAI is optional and receives only claim text plus retrieved evidence, with
retrieved evidence supplied explicitly to comparison logic. Brave Search,
Google, Substack, and Postmark receive only their required request fields.

## Evaluation

Synthetic evaluation cases are in `evaluation/synthetic_cases.json`. They cover
known changes, unchanged claims, historical claims, conflicts, inaccessible
sources, wrong products, and PDF/paywall cases. No real-world event is asserted.

Live evaluation requires manually verified real examples and must record:
known changes missed, false alarms, unsupported findings, exact quotation and
location accuracy, and coverage failures.
