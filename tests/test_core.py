from docs_maintenance.claims import extract_claims
from docs_maintenance.config import Settings
from docs_maintenance.evidence import evaluate_claim
from docs_maintenance.models import RetrievedSource
from docs_maintenance.monitor import Monitor
from docs_maintenance.readers.google_docs import GoogleDocsReader
from docs_maintenance.readers.substack import SubstackReader
from docs_maintenance.state import StateStore, finding_fingerprint


def test_google_fixture_reads_multiple_tabs():
    reader = GoogleDocsReader(fixture_dir="tests/fixtures")
    doc = reader.read("doc-1")
    assert doc.complete
    tabs = {passage.tab for passage in doc.passages}
    assert tabs == {"Overview", "Offline", "History"}


def test_claims_distinguish_historical_statement():
    reader = GoogleDocsReader(fixture_dir="tests/fixtures")
    claims = extract_claims([reader.read("doc-1")])
    quotations = {claim.quotation for claim in claims}
    assert "We tested Model X in December 2026." not in quotations


def test_identical_claim_tracks_each_occurrence():
    google = GoogleDocsReader(fixture_dir="tests/fixtures").read("doc-1")
    substack = SubstackReader(fixture_dir="tests/fixtures").read_url(
        "https://fixture.example/p/article-one"
    )
    claims = extract_claims([google, substack])
    aurora = next(claim for claim in claims
                  if "currently active" in claim.quotation)
    assert len(aurora.occurrences) == 2


def test_budget_exhaustion_is_reported():
    settings = Settings.load("config.example.toml")
    settings.google_doc_ids = ["doc-1"]
    settings.substack_article_urls = ["https://fixture.example/p/article-one"]
    settings.search_query_budget = 0
    report = Monitor(settings, fixture_dir="tests/fixtures", dry_run=True).run()
    assert report.partial
    assert report.activity.unreviewed


def test_state_duplicate_fingerprint_changes_with_evidence():
    claim_source = {
        "claim_id": "a",
        "evidence_url": "https://example.com/a",
        "changed": "changed",
        "evidence_passage": "passage",
        "classification": "Evidence supports a correction",
    }
    finding = type("Finding", (), claim_source)()
    first = finding_fingerprint(finding)
    finding.evidence_url = "https://example.com/b"
    second = finding_fingerprint(finding)
    assert first != second


def test_state_persists_article_urls(tmp_path):
    store = StateStore(str(tmp_path / "state.json"))
    state = store.load()
    state["article_urls"].append("https://example.com/article")
    store.save(state)
    assert store.load()["article_urls"] == ["https://example.com/article"]


def test_unsupported_finding_is_not_treated_as_correction():
    reader = GoogleDocsReader(fixture_dir="tests/fixtures")
    claims = extract_claims([reader.read("doc-1")])
    claim = next(claim for claim in claims
                 if "currently active" in claim.quotation)
    finding = evaluate_claim(claim, [RetrievedSource(
        url="https://example.com/status",
        title="Status",
        text="A product may have no information about status.",
        retrieved_at="2026-12-01T00:00:00Z",
    )])
    assert finding is not None
    assert finding.classification != "Evidence supports a correction"


def test_discontinuation_is_actionable(tmp_path):
    reader = GoogleDocsReader(fixture_dir="tests/fixtures")
    claims = extract_claims([reader.read("doc-1")])
    claim = next(claim for claim in claims
                 if "currently active" in claim.quotation)
    finding = evaluate_claim(claim, [RetrievedSource(
        url="https://example.com/discontinued",
        title="Official archive",
        text="Project Aurora was discontinued and is no longer maintained.",
        retrieved_at="2026-12-01T00:00:00Z",
    )])
    assert finding.classification == "Evidence supports a correction"
    assert finding.suggested_wording == "Project Aurora was discontinued and is no longer maintained."


def test_email_digest_says_what_passage_to_update_and_what_to_replace_it_with():
    from docs_maintenance.email import build_digest
    from docs_maintenance.models import Finding, RunActivity, RunReport

    finding = Finding(
        classification="Evidence supports a correction",
        claim_id="claim-1",
        quotation="Project Aurora is currently active and maintained.",
        project="Project Aurora",
        changed="The retrieved source specifically reports a changed or ended status.",
        evidence_url="https://example.com/official-status",
        evidence_passage="Project Aurora was discontinued and is no longer maintained.",
        source_date="2026-12-01",
        retrieval_date="2026-12-02",
        suggested_action="Update this passage; the retrieved evidence contradicts its current status.",
        suggested_wording="Project Aurora was discontinued and is no longer maintained.",
        uncertainty="Quoted directly from retrieved evidence.",
        affected_locations=[{
            "source_type": "article",
            "source_id": "article",
            "title": "Project guide",
            "url": "https://example.com/article",
            "location": "Article paragraph 4",
            "tab": "Article",
            "section": "",
        }],
    )
    report = RunReport(
        run_id="test-run",
        run_time="2026-12-02T00:00:00Z",
        documents_read=[],
        articles_read=[],
        claims=[],
        projects=["Project Aurora"],
        activity=RunActivity(),
        findings=[finding],
        completion_status="complete",
        partial=False,
    )

    digest = build_digest(report)
    assert "UPDATE THIS PASSAGE" in digest
    assert "the available evidence indicates it is out of date" in digest
    assert finding.quotation in digest
    assert f"Suggested replacement (quoted from evidence): “{finding.suggested_wording}”" in digest
    assert "Update the published article" in digest


def test_wrong_product_evidence_requires_manual_verification():
    reader = GoogleDocsReader(fixture_dir="tests/fixtures")
    claims = extract_claims([reader.read("doc-1")])
    claim = next(claim for claim in claims
                 if "currently active" in claim.quotation)
    source = RetrievedSource(
        url="https://example.com/aurora-lite",
        title="Aurora Lite",
        text="Aurora Lite is a separate mobile application.",
        retrieved_at="2026-12-01T00:00:00Z",
    )
    finding = evaluate_claim(claim, [source])
    assert finding.classification == "Conflicting evidence or unable to verify"


def test_substack_parser_excludes_promotional_and_comment_text(tmp_path):
    from docs_maintenance.readers.substack import SubstackBodyParser

    html = """
    <html><body>
    <h1>Article title</h1>
    <p>Project Aurora remains active and maintained.</p>
    <p>We tested Model X in December 2026.</p>
    <h2>Discussion about this post</h2>
    <p>This Substack is reader-supported. Consider becoming a subscriber.</p>
    </body></html>
    """
    parser = SubstackBodyParser()
    parser.feed(html)
    assert parser.passages == ["Project Aurora remains active and maintained.", "We tested Model X in December 2026."]


def test_substack_article_style_content_has_no_maintenance_claim():
    from docs_maintenance.claims import extract_claims
    from docs_maintenance.models import Passage, SourceDocument

    article = SourceDocument(
        "substack",
        "fixture",
        "Project introduction",
        "https://fixture.example/article",
        [
            Passage("substack", "fixture", "Project introduction",
                    "https://fixture.example/article", "Article", "",
                    "The loudest conversations praise speed or warn about scale.",
                    "Article paragraph 1"),
            Passage("substack", "fixture", "Project introduction",
                    "https://fixture.example/article", "Article", "",
                    "This Substack is reader-supported. To receive new posts and support our work, consider becoming a free or paid subscriber.",
                    "Article paragraph 2"),
        ],
    )
    assert extract_claims([article]) == []


def test_postmark_error_includes_provider_reason_without_token(monkeypatch):
    from docs_maintenance.email import PostmarkEmail

    class Response:
        ok = False
        status_code = 422

        def json(self):
            return {"ErrorCode": 300, "Message": "Sender signature is not verified"}

    monkeypatch.setattr("docs_maintenance.email.requests.post", lambda *args, **kwargs: Response())
    try:
        PostmarkEmail("private-token").send(
            "sender@example.com", ["recipient@example.com"], "subject", "body"
        )
    except RuntimeError as error:
        assert "Sender signature is not verified" in str(error)
        assert "private-token" not in str(error)
    else:
        raise AssertionError("Expected Postmark rejection to be surfaced")


def test_gmail_smtp_sends_to_configured_recipient(monkeypatch):
    from docs_maintenance.email import GmailSMTPEmail

    body = (
        "# Review\n\nfirst line\nsecond line\n\n"
        "| Post | Result |\n| --- | --- |\n"
        "| [Project](https://example.org/post) | **Checked** |\n\n"
        "Evidence: https://example.org/evidence\n\n"
        "<img src=\"https://example.org/tracker\">\n"
    )

    class FakeSMTP:
        def __init__(self, host, port, timeout):
            assert (host, port) == ("smtp.gmail.com", 587)
            self.sent = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def starttls(self, context):
            assert context is not None

        def login(self, username, password):
            assert username == "sender@gmail.com"
            assert password == "app-password"

        def send_message(self, message):
            self.sent.append(message)
            assert message["To"] == "work@example.org"
            assert message.get_content_type() == "multipart/alternative"
            plain_body = message.get_body(preferencelist=("plain",)).get_content()
            html_body = message.get_body(preferencelist=("html",)).get_content()
            assert plain_body == body
            assert "<h1>Review</h1>" in html_body
            assert "<p>first line<br />\nsecond line</p>" in html_body
            assert "<table>" in html_body
            assert '<a href="https://example.org/post">Project</a>' in html_body
            assert '<a href="https://example.org/evidence">' in html_body
            assert "<strong>Checked</strong>" in html_body
            assert "<img " not in html_body
            assert "&lt;img " in html_body

    monkeypatch.setattr("docs_maintenance.email.smtplib.SMTP", FakeSMTP)
    result = GmailSMTPEmail("app-password").send(
        "sender@gmail.com", ["work@example.org"], "test", body
    )
    assert result == "accepted by Gmail SMTP"


def test_email_digest_explains_partial_coverage():
    from docs_maintenance.email import build_digest
    from docs_maintenance.models import RunActivity, RunReport

    report = RunReport(
        run_id="test-run",
        run_time="2026-12-03T00:00:00Z",
        documents_read=[{
            "title": "Draft",
            "url": "https://docs.example/draft",
            "complete": False,
            "limitation": "Google credentials are missing",
        }],
        articles_read=[{
            "title": "Article",
            "url": "https://blog.example/article",
            "complete": False,
            "limitation": "HTTP 403",
        }],
        claims=[],
        projects=[],
        activity=RunActivity(
            failed_sources=[{"url": "Brave Search", "error": "API key is missing"}],
            unreviewed=[{"claim_id": "claim-1", "reason": "Search failed"}],
            budgets={
                "search_queries": {"used": 1, "limit": 40},
                "pages_read": {"used": 0, "limit": 30},
            },
        ),
        findings=[],
        completion_status="partial",
        partial=True,
    )

    digest = build_digest(report)
    assert "Sources fully read: 0/1 Google Doc(s), 0/1 article(s)" in digest
    assert "Google credentials are missing" in digest
    assert "Brave Search: API key is missing" in digest
    assert "HTTP 403" in digest
    assert "Claims/topics not adequately checked: 1" in digest
    assert "coverage was incomplete" in digest
