from __future__ import annotations

import json
import time
from pathlib import Path

import requests

from docs_maintenance.models import Passage, SourceDocument


class GoogleDocsReader:
    def __init__(self, fixture_dir: str | Path | None = None, service_account_json: str | None = None):
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None
        self.service_account_json = service_account_json

    def read(self, doc_id: str) -> SourceDocument:
        if self.fixture_dir:
            path = self.fixture_dir / f"{doc_id}.json"
            if not path.exists():
                return SourceDocument("google_doc", doc_id, "Unreadable fixture", "", [], False, "Fixture not found")
            data = json.loads(path.read_text())
            passages = [
                Passage("google_doc", doc_id, data["title"], f"https://docs.google.com/document/d/{doc_id}/edit",
                        item["tab"], item.get("section", ""), item["quotation"],
                        item.get("location", f"{item['tab']} / {item.get('section', '')}"))
                for item in data["passages"]
            ]
            return SourceDocument("google_doc", doc_id, data["title"], passages[0].url if passages else "",
                                   passages, data.get("complete", True), data.get("limitation", ""))

        if not self.service_account_json:
            raise RuntimeError("Google service account credentials are not configured")

        data = json.loads(self.service_account_json)
        access_token = _google_access_token(data)
        response = requests.get(
            f"https://docs.googleapis.com/v1/documents/{doc_id}",
            headers={"Authorization": f"Bearer {access_token}"},
            params={"includeTabsContent": "true"},
            timeout=30,
        )
        response.raise_for_status()
        body = response.json()
        title = body.get("title", doc_id)
        url = f"https://docs.google.com/document/d/{doc_id}/edit"
        passages = []
        for tab in body.get("tabs", []):
            tab_title = tab.get("tabProperties", {}).get("title", "Untitled tab")
            document_tab = tab.get("documentTab", tab)
            section = ""
            for element in document_tab.get("body", {}).get("content", []):
                section = _read_google_element(element, section, passages, doc_id, title, url, tab_title)
        return SourceDocument("google_doc", doc_id, title, url, passages)


def _google_access_token(service_account: dict) -> str:
    try:
        import jwt
    except ImportError as exc:
        raise RuntimeError("PyJWT is required for Google service-account authentication") from exc

    now = int(time.time())
    claims = {
        "iss": service_account["client_email"],
        "scope": "https://www.googleapis.com/auth/documents.readonly",
        "aud": "https://oauth2.googleapis.com/token",
        "iat": now,
        "exp": now + 3600,
    }
    encoded = jwt.encode(claims, service_account["private_key"], algorithm="RS256")
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": encoded},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()["access_token"]


def _read_google_element(element: dict, section: str, passages: list[Passage],
                         doc_id: str, title: str, url: str, tab: str) -> str:
    paragraph = element.get("paragraph")
    if paragraph:
        style = paragraph.get("paragraphStyle", {}).get("namedStyleType", "")
        text = "".join(part.get("textRun", {}).get("content", "") for part in paragraph.get("elements", []))
        text = text.strip()
        if text:
            if style.startswith("HEADING"):
                section = text
            passages.append(Passage("google_doc", doc_id, title, url, tab, section, text,
                                    f"{tab} / {section}" if section else tab))
    for table in [element.get("table"), *([value for value in element.values() if isinstance(value, dict) and "table" in value])]:
        if table:
            for row in table.get("tableRows", []):
                for cell in row.get("tableCells", []):
                    for child in cell.get("content", []):
                        _read_google_element(child, section, passages, doc_id, title, url, tab)
    for key in ("columnProperties", "footnoteReference"):
        if key in element:
            continue
    footnote = element.get("footnotes")
    if isinstance(footnote, dict):
        for footnote_id, footnote_body in footnote.items():
            text = "".join(
                part.get("textRun", {}).get("content", "")
                for paragraph in footnote_body.get("content", [])
                for part in paragraph.get("paragraph", {}).get("elements", [])
            ).strip()
            if text:
                passages.append(Passage("google_doc", doc_id, title, url, tab, section,
                                        text, f"{tab} / {section} / footnote {footnote_id}" if section else f"{tab} / footnote {footnote_id}"))
    return section
