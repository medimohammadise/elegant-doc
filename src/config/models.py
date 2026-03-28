"""Pydantic models for the repository registry and portal configuration."""

from __future__ import annotations

import re
from typing import Annotated

from pydantic import BaseModel, Field, field_validator, model_validator


_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]*[a-z0-9]$|^[a-z0-9]$")
_TRAVERSAL_RE = re.compile(r"\.\.")


class RepositoryConfig(BaseModel):
    """A single registered Git repository."""

    name: Annotated[str, Field(description="Unique display name (lowercase, hyphens only)")]
    git_url: Annotated[str, Field(description="Remote Git URL (HTTPS or SSH)")]
    docs_path: Annotated[
        str,
        Field(default=".", description="Path within repo where .md files live"),
    ]
    webhook_secret_env: Annotated[
        str,
        Field(description="Name of env var holding this repo's webhook signing secret"),
    ]
    default_branch: Annotated[str, Field(default="main", description="Branch to track")]
    enabled: Annotated[bool, Field(default=True, description="Whether monitoring is active")]

    @field_validator("name")
    @classmethod
    def name_must_be_slug(cls, v: str) -> str:
        if not _SLUG_RE.match(v):
            raise ValueError(
                f"Repository name '{v}' must contain only lowercase letters, digits, "
                "and hyphens, and must not start or end with a hyphen."
            )
        return v

    @field_validator("docs_path")
    @classmethod
    def docs_path_no_traversal(cls, v: str) -> str:
        if _TRAVERSAL_RE.search(v):
            raise ValueError(
                f"docs_path '{v}' must not contain path traversal sequences ('..')."
            )
        return v

    @field_validator("git_url")
    @classmethod
    def git_url_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("git_url must not be empty.")
        return v


class PortalConfig(BaseModel):
    """Top-level portal configuration loaded from repos.yaml."""

    repos: Annotated[
        list[RepositoryConfig],
        Field(default_factory=list, description="List of registered repositories"),
    ]

    @model_validator(mode="after")
    def repo_names_unique(self) -> "PortalConfig":
        names = [r.name for r in self.repos]
        duplicates = {n for n in names if names.count(n) > 1}
        if duplicates:
            raise ValueError(
                f"Repository names must be unique. Duplicates found: {duplicates}"
            )
        return self

    def enabled_repos(self) -> list[RepositoryConfig]:
        """Return only repositories with enabled=True."""
        return [r for r in self.repos if r.enabled]

    def get_repo(self, name: str) -> RepositoryConfig | None:
        """Look up a repository by name."""
        return next((r for r in self.repos if r.name == name), None)
