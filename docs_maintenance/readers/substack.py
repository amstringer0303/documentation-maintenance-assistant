from __future__ import annotations

import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from html import unescape
from pathlib import Path

import requests

from docs_maintenance.models import Passage, SourceDocument


class SubstackBodyParser(HTMLParser):
    BLOCK_TAGS = {"p", "h1", "h2", "h3", "blockquote", "li"}
    NOISE_TAGS = {"script", "style", "nav", "footer", "form", "button"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.passages = []
        self.section = ""
        self._block_tag = None
        self._block_parts = []
        self._noise_depth = 0
        self._stop = False

    def handle_starttag(self, tag, attrs):
        if tag in self.NOISE_TAGS:
            self._noise_depth += 1
            return
        if self._noise_depth:
            return
        if tag in self.BLOCK_TAGS:
            self._finish_block()
            self._block_tag = tag
            self._block_parts = []

    def handle_endtag(self, tag):
        if tag in self.NOISE_TAGS:
            if self._noise_depth:
                self._noise_depth -= 1
            return
        if self._noise_depth:
            return
        if tag == self._block_tag:
            self._finish_block()

    def handle_data(self, data):
        if self._noise_depth or self._stop:
            return
        if self._block_tag:
            text = data.strip()
            if text:
                self._block_parts.append(text)

    def _finish_block(self):
        if not self._block_tag:
            return
        text = re.sub(r"\s+", " ", " ".join(self._block_parts)).strip()
        tag = self._block_tag
        self._block_tag = None
        self._block_parts = []
        if not text:
            return
        if text.lower().startswith(("discussion about this post", "ready for more")):
            self._stop = True
            return
        if self._stop:
            return
        if tag in {"h1", "h2", "h3"}:
            self.section = text
            return
        if len(text) >= 20:
            self.passages.append(text)


class SubstackReader:
    def __init__(self, fixture_dir: str | Path | None = None):
        self.fixture_dir = Path(fixture_dir) if fixture_dir else None

    def read_url(self, url: str) -> SourceDocument:
        if self.fixture_dir:
            filename = url.rstrip("/").split("/")[-1].replace(".", "_") + ".json"
            path = self.fixture_dir / "substack" / filename
            if not path.exists():
                return SourceDocument("substack", url, "Unreadable fixture", url, [], False,
                                      "Fixture not found")
            data = json.loads(path.read_text())
            passages = [Passage("substack", url, data["title"], url, "Article",
                               item.get("section", ""), item["quotation"],
                               item.get("location", f"Article / {item.get('section', '')}"))
                        for item in data["passages"]]
            return SourceDocument("substack", url, data["title"], url, passages,
                                  data.get("complete", True), data.get("limitation", ""))

        response = requests.get(url, timeout=30)
        if response.status_code in (401, 403, 404):
            return SourceDocument("substack", url, "Inaccessible article", url, [], False,
                                  f"HTTP {response.status_code}; full article could not be retrieved")
        response.raise_for_status()
        html = response.text
        title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        title = unescape(re.sub(r"<[^>]+>", "", title_match.group(1))).strip() if title_match else url
        parser = SubstackBodyParser()
        parser.feed(html)
        lines = parser.passages
        if not lines:
            return SourceDocument("substack", url, title, url, [], False,
                                  "Article body could not be extracted")
        passages = [Passage("substack", url, title, url, "Article", "", line,
                            f"Article paragraph {index}") for index, line in enumerate(lines, 1)]
        return SourceDocument("substack", url, title, url, passages)

    def discover_feed(self, feed_url: str) -> list[str]:
        if self.fixture_dir:
            path = self.fixture_dir / "substack/feed.xml"
            xml = path.read_text() if path.exists() else ""
        else:
            response = requests.get(feed_url, timeout=30)
            response.raise_for_status()
            xml = response.text
        if not xml:
            return []
        root = ET.fromstring(xml)
        urls = []
        for link in root.findall(".//item/link"):
            if link.text:
                urls.append(link.text.strip())
        for link in root.findall(".//{http://www.w3.org/2005/Atom}entry/{http://www.w3.org/2005/Atom}link"):
            href = link.attrib.get("href")
            if href:
                urls.append(href)
        return list(dict.fromkeys(urls))


class PublicArticleReader:
    def read_url(self, url: str) -> SourceDocument:
        response = requests.get(url, timeout=30)
        if response.status_code in (401, 403, 404):
            return SourceDocument("article", url, "Inaccessible article", url, [], False,
                                  f"HTTP {response.status_code}; full article could not be retrieved")
        response.raise_for_status()
        html = response.text
        title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        title = unescape(re.sub(r"<[^>]+>", "", title_match.group(1))).strip() if title_match else url
        parser = SubstackBodyParser()
        parser.feed(html)
        lines = parser.passages
        if not lines:
            return SourceDocument("article", url, title, url, [], False,
                                  "Article body could not be extracted")
        passages = [
            Passage("article", url, title, url, "Article", "", line,
                    f"Article paragraph {index}")
            for index, line in enumerate(lines, 1)
        ]
        return SourceDocument("article", url, title, url, passages)
