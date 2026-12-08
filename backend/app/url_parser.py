"""Parse a Bitbucket Data Center pull request link into its parts."""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

# Matches both UI links and REST links, with an optional context path (e.g. /bitbucket):
#   https://host/projects/PROJ/repos/my-repo/pull-requests/123/overview
#   https://host/bitbucket/users/jdoe/repos/my-repo/pull-requests/7/diff
#   https://host/rest/api/1.0/projects/PROJ/repos/my-repo/pull-requests/123
_PR_RE = re.compile(
    r"^(?P<context>.*?)"
    r"(?:/rest/api/(?:1\.0|latest))?"
    r"/(?P<kind>projects|users)/(?P<owner>[^/]+)"
    r"/repos/(?P<repo>[^/]+)"
    r"/pull-requests/(?P<id>\d+)"
    r"(?:/.*)?$",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class PrRef:
    base_url: str  # scheme://host[:port][/context]
    project_key: str  # "~USER" for personal repos
    repo_slug: str
    pr_id: int

    @property
    def ui_url(self) -> str:
        if self.project_key.startswith("~"):
            owner = f"users/{self.project_key[1:].lower()}"
        else:
            owner = f"projects/{self.project_key}"
        return f"{self.base_url}/{owner}/repos/{self.repo_slug}/pull-requests/{self.pr_id}"


class InvalidPrUrl(ValueError):
    pass


def parse_pr_url(url: str) -> PrRef:
    url = (url or "").strip()
    if not url:
        raise InvalidPrUrl("Paste a pull request link.")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise InvalidPrUrl("The link must start with http:// or https://")
    m = _PR_RE.match(parsed.path.rstrip("/"))
    if not m:
        raise InvalidPrUrl(
            "This doesn't look like a Bitbucket Data Center PR link. Expected …/projects/KEY/repos/REPO/pull-requests/ID"
        )
    context = m.group("context").rstrip("/")
    base = f"{parsed.scheme}://{parsed.netloc}{context}"
    owner = m.group("owner")
    project_key = f"~{owner.upper()}" if m.group("kind").lower() == "users" else owner
    return PrRef(base_url=base, project_key=project_key, repo_slug=m.group("repo"), pr_id=int(m.group("id")))
