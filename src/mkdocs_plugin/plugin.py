"""Custom MkDocs plugin: attaches repo_name metadata to staged pages.

Files are pre-staged into docs/ by src/builder/stage.py before mkdocs build runs.
This plugin's only job is to attach repo_name context to pages for search attribution
and breadcrumb rendering.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from mkdocs.config import config_options
from mkdocs.config.base import Config
from mkdocs.plugins import BasePlugin

from src.config.logging_config import get_logger

logger = get_logger(__name__)


class ElegantDocsPluginConfig(Config):
    repos_config = config_options.Type(str, default="repos.yaml")
    work_dir = config_options.Type(str, default=".repos")


class ElegantDocsPlugin(BasePlugin[ElegantDocsPluginConfig]):
    """Attaches repo_name to page context for search attribution and breadcrumbs."""

    def on_page_context(
        self,
        context: dict[str, Any],
        page: Any,
        config: dict[str, Any],
        nav: Any,
    ) -> dict[str, Any]:
        """Infer repo_name from the page's file path and attach to template context."""
        # Pages staged by stage.py land at docs/{repo_name}/...
        # Extract the repo_name from the first path segment after docs/
        try:
            docs_dir = Path(config["docs_dir"])
            page_path = Path(page.file.src_path)
            parts = page_path.parts
            if parts:
                context["repo_name"] = parts[0]
            else:
                context["repo_name"] = ""
        except Exception:
            context["repo_name"] = ""
        return context
