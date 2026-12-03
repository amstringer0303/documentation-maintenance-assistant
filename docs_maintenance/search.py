from __future__ import annotations

import html
import re
import time
from pathlib import Path

import requests

from docs_maintenance.models import RetrievedSource


class BraveSearch:
    def __init__(self, api_key: str, fixture_dir: str | Path | None = None):
        self.api_key = api_key
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None

    def search(self, query: str, count: int = 5) -> list[dict]:
        if self.fixture_dir:
            import json
            path = self.fixture_dir / "brave" / ("_".join(query.lower().split())[:80] + ".json")
            if path.exists():
                return json.loads(path.read_text())
            return []
        if not self.api_key:
            raise RuntimeError("BRAVE_SEARCH_API_KEY is not configured")
        response = requests.get(
            "https://api.search.brave.com/res/v1/web/search",
            headers={"X-Subscription-Token": self.api_key, "Accept": "application/json"},
            params={"q": query, "count": count},
            timeout=30,
        )
        response.raise_for_status()
        return response.json().get("web", {}).get("results", [])


def read_page(url: str, timeout: int = 30,
              fixture_dir: str | Path | None = None) -> RetrievedSource:
    if fixture_dir:
        fixture_dir = Path(fixture_dir)
        import json
        fixture_path = fixture_dir / "pages.json"
        if fixture_path.exists():
            pages = json.loads(fixture_path.read_text())
            page = pages.get(url)
            if page:
                return RetrievedSource(
                    url=url,
                    title=page.get("title", url),
                    text=page.get("text", ""),
                    publication_date=page.get("publication_date", ""),
                    retrieved_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                )
    response = requests.get(url, timeout=timeout)
    if response.status_code == 429:
        raise RuntimeError(f"Rate limited while retrieving {url}")
    if response.status_code in (401, 403):
        raise RuntimeError(f"Inaccessible source: HTTP {response.status_code}")
    response.raise_for_status()
    content_type = response.headers.get("content-type", "")
    if "pdf" in content_type:
        raise RuntimeError("PDF retrieval is not fully supported; source text could not be examined")
    text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", response.text, flags=re.I | re.S)
    text = re.sub(r"<[^>]+>", "\n", text)
    text = html.unescape(text)
    lines = [re.sub(r"\s+", " ", line).strip() for line in text.splitlines()]
    clean = "\n".join(line for line in lines if line)
    title_match = re.search(r"<title[^>]*>(.*?)</title>", response.text, re.I | re.S)
    title = re.sub(r"<[^>]+>", "", title_match.group(1)).strip() if title_match else url
    return RetrievedSource(url=url, title=title, text=clean[:100000],
                           retrieved_at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
