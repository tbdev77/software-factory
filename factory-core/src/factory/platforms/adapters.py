"""SCM & Work-Item platform adapters (Azure DevOps, GitLab, and Local)."""

from __future__ import annotations

import base64
from abc import ABC, abstractmethod
from urllib.parse import quote
from uuid import uuid4

import httpx

from factory.config import PlatformConfig, PlatformType
from factory.models.domain import PullRequest, WorkItem


class PlatformAdapter(ABC):
    """Unified interface for Azure DevOps (Boards/Repos), GitLab (Issues/MRs), and Local mode."""

    platform_name: str = "base"

    @abstractmethod
    async def create_work_item(
        self, title: str, description: str, labels: list[str]
    ) -> WorkItem: ...

    @abstractmethod
    async def add_comment(self, work_item_id: str, comment: str) -> None: ...

    @abstractmethod
    async def close_work_item(self, work_item_id: str, resolution_note: str) -> None: ...

    @abstractmethod
    async def create_pull_request(
        self,
        title: str,
        description: str,
        source_branch: str,
        target_branch: str,
        work_item_id: str | None = None,
        diff: str = "",
        commit_sha: str = "",
    ) -> PullRequest: ...


class LocalPlatformAdapter(PlatformAdapter):
    """Local adapter that creates real Git branches/commits and stores Work Items/PRs locally."""

    platform_name = "local"

    def __init__(self, dashboard_base_url: str = "http://localhost:5188") -> None:
        self.dashboard_base_url = dashboard_base_url.rstrip("/")
        self._counter = 100

    async def create_work_item(self, title: str, description: str, labels: list[str]) -> WorkItem:
        self._counter += 1
        wid = f"STORY-{self._counter}-{uuid4().hex[:4].upper()}"
        return WorkItem(
            id=wid,
            platform=self.platform_name,
            title=title,
            description=description,
            url=f"{self.dashboard_base_url}/#/stories/{wid}",
            status="open",
            labels=labels,
        )

    async def add_comment(self, work_item_id: str, comment: str) -> None:
        # Comments are persisted as LifecycleEvents in the local StateStore
        return None

    async def close_work_item(self, work_item_id: str, resolution_note: str) -> None:
        return None

    async def create_pull_request(
        self,
        title: str,
        description: str,
        source_branch: str,
        target_branch: str,
        work_item_id: str | None = None,
        diff: str = "",
        commit_sha: str = "",
    ) -> PullRequest:
        self._counter += 1
        pr_id = f"PR-{self._counter}"
        return PullRequest(
            id=pr_id,
            platform=self.platform_name,
            title=title,
            description=description,
            source_branch=source_branch,
            target_branch=target_branch,
            url=f"{self.dashboard_base_url}/#/prs/{pr_id}",
            status="open",
            diff=diff,
            commit_sha=commit_sha,
        )


class AzureDevOpsAdapter(PlatformAdapter):
    """Azure DevOps Boards & Repos REST API v7.1 adapter."""

    platform_name = "ado"

    def __init__(
        self,
        org_url: str,
        project: str,
        repo_id: str,
        pat: str,
        work_item_type: str = "User Story",
        timeout: float = 30.0,
    ) -> None:
        self.org_url = org_url.rstrip("/")
        self.project = project
        self.repo_id = repo_id
        self.pat = pat
        self.work_item_type = work_item_type
        self.timeout = timeout

    def _auth_header(self) -> str:
        token = base64.b64encode(f":{self.pat}".encode()).decode("ascii")
        return f"Basic {token}"

    async def create_work_item(self, title: str, description: str, labels: list[str]) -> WorkItem:
        wi_type = quote(self.work_item_type)
        url = f"{self.org_url}/{quote(self.project)}/_apis/wit/workitems/${wi_type}?api-version=7.1"
        ops = [
            {"op": "add", "path": "/fields/System.Title", "value": title},
            {"op": "add", "path": "/fields/System.Description", "value": description},
            {"op": "add", "path": "/fields/System.Tags", "value": "; ".join(labels)},
        ]
        headers = {
            "Authorization": self._auth_header(),
            "Content-Type": "application/json-patch+json",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=ops, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        wid = str(data["id"])
        web_url = data.get("_links", {}).get("html", {}).get("href", "")
        return WorkItem(
            id=wid,
            platform=self.platform_name,
            title=title,
            description=description,
            url=web_url,
            status="open",
            labels=labels,
        )

    async def add_comment(self, work_item_id: str, comment: str) -> None:
        url = (
            f"{self.org_url}/{quote(self.project)}/_apis/wit/workItems/{work_item_id}"
            "/comments?api-version=7.1-preview.4"
        )
        headers = {"Authorization": self._auth_header(), "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json={"text": comment}, headers=headers)
            resp.raise_for_status()

    async def close_work_item(self, work_item_id: str, resolution_note: str) -> None:
        url = f"{self.org_url}/{quote(self.project)}/_apis/wit/workitems/{work_item_id}?api-version=7.1"
        ops = [
            {"op": "add", "path": "/fields/System.State", "value": "Closed"},
            {"op": "add", "path": "/fields/System.History", "value": resolution_note},
        ]
        headers = {
            "Authorization": self._auth_header(),
            "Content-Type": "application/json-patch+json",
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.patch(url, json=ops, headers=headers)
            resp.raise_for_status()

    async def create_pull_request(
        self,
        title: str,
        description: str,
        source_branch: str,
        target_branch: str,
        work_item_id: str | None = None,
        diff: str = "",
        commit_sha: str = "",
    ) -> PullRequest:
        url = (
            f"{self.org_url}/{quote(self.project)}/_apis/git/repositories/{quote(self.repo_id)}"
            "/pullrequests?api-version=7.1"
        )
        payload: dict[str, object] = {
            "sourceRefName": f"refs/heads/{source_branch}",
            "targetRefName": f"refs/heads/{target_branch}",
            "title": title,
            "description": description,
        }
        if work_item_id:
            payload["workItemRefs"] = [{"id": str(work_item_id)}]

        headers = {"Authorization": self._auth_header(), "Content-Type": "application/json"}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            data = resp.json()

        pr_id = str(data["pullRequestId"])
        web_url = f"{self.org_url}/{quote(self.project)}/_git/{quote(self.repo_id)}/pullrequest/{pr_id}"
        return PullRequest(
            id=pr_id,
            platform=self.platform_name,
            title=title,
            description=description,
            source_branch=source_branch,
            target_branch=target_branch,
            url=web_url,
            status="open",
            diff=diff,
            commit_sha=commit_sha,
        )


class GitLabAdapter(PlatformAdapter):
    """GitLab Issues & Merge Requests REST API v4 adapter."""

    platform_name = "gitlab"

    def __init__(
        self,
        gitlab_url: str,
        project_id: str,
        token: str,
        timeout: float = 30.0,
    ) -> None:
        self.gitlab_url = gitlab_url.rstrip("/")
        self.project_id = quote(str(project_id), safe="")
        self.token = token
        self.timeout = timeout

    def _headers(self) -> dict[str, str]:
        return {"PRIVATE-TOKEN": self.token, "Content-Type": "application/json"}

    async def create_work_item(self, title: str, description: str, labels: list[str]) -> WorkItem:
        url = f"{self.gitlab_url}/api/v4/projects/{self.project_id}/issues"
        payload = {"title": title, "description": description, "labels": ",".join(labels)}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()

        return WorkItem(
            id=str(data["iid"]),
            platform=self.platform_name,
            title=title,
            description=description,
            url=data.get("web_url", ""),
            status=data.get("state", "opened"),
            labels=labels,
        )

    async def add_comment(self, work_item_id: str, comment: str) -> None:
        url = f"{self.gitlab_url}/api/v4/projects/{self.project_id}/issues/{work_item_id}/notes"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json={"body": comment}, headers=self._headers())
            resp.raise_for_status()

    async def close_work_item(self, work_item_id: str, resolution_note: str) -> None:
        await self.add_comment(work_item_id, resolution_note)
        url = f"{self.gitlab_url}/api/v4/projects/{self.project_id}/issues/{work_item_id}"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.put(url, json={"state_event": "close"}, headers=self._headers())
            resp.raise_for_status()

    async def create_pull_request(
        self,
        title: str,
        description: str,
        source_branch: str,
        target_branch: str,
        work_item_id: str | None = None,
        diff: str = "",
        commit_sha: str = "",
    ) -> PullRequest:
        url = f"{self.gitlab_url}/api/v4/projects/{self.project_id}/merge_requests"
        full_desc = description
        if work_item_id and f"Closes #{work_item_id}" not in description:
            full_desc = f"Closes #{work_item_id}\n\n{description}"
        payload = {
            "source_branch": source_branch,
            "target_branch": target_branch,
            "title": title,
            "description": full_desc,
            "remove_source_branch": True,
        }
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(url, json=payload, headers=self._headers())
            resp.raise_for_status()
            data = resp.json()

        return PullRequest(
            id=str(data["iid"]),
            platform=self.platform_name,
            title=title,
            description=full_desc,
            source_branch=source_branch,
            target_branch=target_branch,
            url=data.get("web_url", ""),
            status=data.get("state", "opened"),
            diff=diff,
            commit_sha=commit_sha,
        )


def create_platform_adapter(cfg: PlatformConfig) -> PlatformAdapter:
    if cfg.platform == PlatformType.ADO:
        return AzureDevOpsAdapter(
            org_url=cfg.ado_org_url,
            project=cfg.ado_project,
            repo_id=cfg.ado_repo_id,
            pat=cfg.ado_pat,
            work_item_type=cfg.ado_work_item_type,
        )
    if cfg.platform == PlatformType.GITLAB:
        return GitLabAdapter(
            gitlab_url=cfg.gitlab_url,
            project_id=cfg.gitlab_project_id,
            token=cfg.gitlab_token,
        )
    return LocalPlatformAdapter()
