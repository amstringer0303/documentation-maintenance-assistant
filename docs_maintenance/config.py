from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    google_doc_ids: list[str]
    substack_article_urls: list[str]
    blog_article_urls: list[str]
    substack_rss_feed: str
    series_topics: list[str]
    email_enabled: bool
    email_provider: str
    sender: str
    recipients: list[str]
    send_no_findings: bool
    openai_model: str
    search_query_budget: int
    page_budget: int
    model_budget: int
    runtime_budget: int
    state_path: str
    state_branch: str

    @classmethod
    def load(cls, path: str | Path = "config.toml") -> "Settings":
        data = {}
        config_path = Path(path)
        if config_path.exists():
            with config_path.open("rb") as handle:
                data = tomllib.load(handle)

        sources = data.get("sources", {})
        email = data.get("email", {})
        models = data.get("models", {})
        budgets = data.get("budgets", {})
        state = data.get("state", {})

        return cls(
            google_doc_ids=sources.get("google_doc_ids", []),
            substack_article_urls=sources.get("substack_article_urls", []),
            blog_article_urls=sources.get("blog_article_urls", []),
            substack_rss_feed=sources.get("substack_rss_feed", ""),
            series_topics=sources.get("series_topics", []),
            email_enabled=email.get("enabled", False),
            email_provider=email.get("provider", "gmail"),
            sender=email.get("sender", ""),
            recipients=email.get("recipients", []),
            send_no_findings=email.get("send_no_findings", False),
            openai_model=models.get("openai_model", "gpt-4o-mini"),
            search_query_budget=int(budgets.get("search_queries", 40)),
            page_budget=int(budgets.get("pages_read", 30)),
            model_budget=int(budgets.get("model_calls", 20)),
            runtime_budget=int(budgets.get("runtime_seconds", 900)),
            state_path=state.get("path", "review_state.json"),
            state_branch=state.get("branch", "docs-maintenance-state"),
        )
