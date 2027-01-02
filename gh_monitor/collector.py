"""GitHub CLI interaction for data collection."""

import json
import subprocess
from datetime import UTC, datetime, timedelta
from typing import Any

# GitHub's search API never returns more than this many results
SEARCH_LIMIT = 1000


class GitHubCLIError(Exception):
    """Raised when GitHub CLI command fails."""


class GitHubCollector:
    """Handles all interactions with GitHub CLI."""

    def __init__(self, verbose: bool = False):
        """Initialize collector with optional verbose output."""
        self.verbose = verbose

    def _run_gh(self, args: list[str]) -> dict[str, Any] | list[Any]:
        """Execute gh CLI command with error handling."""
        result = subprocess.run(
            ["gh", *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )

        if result.returncode != 0:
            raise GitHubCLIError(f"gh command failed: {result.stderr}")

        return json.loads(result.stdout) if result.stdout.strip() else {}

    def get_repositories(self, owner: str, since_days: int = 30) -> list[dict]:
        """Get repositories modified in the last N days."""
        repos = self._run_gh(
            [
                "repo",
                "list",
                owner,
                "--json",
                "name,pushedAt,stargazerCount,forkCount,url",
                "--limit",
                "1000",
            ]
        )

        if not isinstance(repos, list):
            return []

        # Filter by date
        cutoff = datetime.now(UTC) - timedelta(days=since_days)
        filtered = []

        for repo in repos:
            pushed_at = datetime.fromisoformat(repo["pushedAt"].replace("Z", "+00:00"))
            if pushed_at > cutoff:
                filtered.append(repo)

        return filtered

    def get_last_commit(self, owner: str, repo: str) -> dict | None:
        """Get last commit on main branch."""
        try:
            commit = self._run_gh(["api", f"repos/{owner}/{repo}/commits/main"])
            return commit if isinstance(commit, dict) else None
        except GitHubCLIError:
            # Try master branch if main fails
            try:
                commit = self._run_gh(["api", f"repos/{owner}/{repo}/commits/master"])
                return commit if isinstance(commit, dict) else None
            except GitHubCLIError:
                return None

    def get_open_prs(self, owner: str, repo: str) -> list[dict]:
        """Get all open pull requests."""
        try:
            prs = self._run_gh(
                [
                    "pr",
                    "list",
                    "--repo",
                    f"{owner}/{repo}",
                    "--state",
                    "open",
                    "--json",
                    "number,title,createdAt,author,url",
                    "--limit",
                    "100",
                ]
            )
            return prs if isinstance(prs, list) else []
        except GitHubCLIError:
            return []

    def get_open_issues(self, owner: str, repo: str) -> list[dict]:
        """Get all open issues (pull requests are not included)."""
        try:
            issues = self._run_gh(
                [
                    "issue",
                    "list",
                    "--repo",
                    f"{owner}/{repo}",
                    "--state",
                    "open",
                    "--json",
                    "number,title,createdAt,author,url,labels",
                    "--limit",
                    "100",
                ]
            )
            return issues if isinstance(issues, list) else []
        except GitHubCLIError:
            # Also covers repos with issues disabled
            return []

    def search_issues(self, owner: str, state: str) -> list[dict]:
        """Get all issues ("open" or "closed") across the owner's public repositories.

        Private repositories are excluded because the result is published on GitHub Pages.
        Unlike the per-repo getters this raises on failure, so that a failed search is not
        published as an empty list.
        """
        issues = self._run_gh(
            [
                "search",
                "issues",
                "--owner",
                owner,
                "--state",
                state,
                "--visibility",
                "public",
                "--sort",
                "created",
                "--json",
                "number,title,createdAt,closedAt,author,url,labels,repository",
                "--limit",
                str(SEARCH_LIMIT),
            ]
        )
        return issues if isinstance(issues, list) else []

    def get_branches(self, owner: str, repo: str) -> list[str]:
        """Get all branch names."""
        try:
            branches = self._run_gh(["api", f"repos/{owner}/{repo}/branches", "--paginate"])
            return [b["name"] for b in branches] if isinstance(branches, list) else []
        except GitHubCLIError:
            return []

    def get_pr_branches(self, owner: str, repo: str) -> set[str]:
        """Get all branches that have PRs (open or closed)."""
        try:
            prs = self._run_gh(
                [
                    "pr",
                    "list",
                    "--repo",
                    f"{owner}/{repo}",
                    "--state",
                    "all",
                    "--json",
                    "headRefName",
                    "--limit",
                    "1000",
                ]
            )
            return {pr["headRefName"] for pr in prs} if isinstance(prs, list) else set()
        except GitHubCLIError:
            return set()

    def get_github_pages(self, owner: str, repo: str) -> dict | None:
        """Get GitHub Pages status."""
        try:
            pages = self._run_gh(["api", f"repos/{owner}/{repo}/pages"])
            return pages if isinstance(pages, dict) else None
        except GitHubCLIError:
            return None

    def get_ci_runs(self, owner: str, repo: str) -> list[dict]:
        """Get recent CI/CD runs."""
        try:
            runs = self._run_gh(
                [
                    "run",
                    "list",
                    "--repo",
                    f"{owner}/{repo}",
                    "--limit",
                    "20",
                    "--json",
                    "status,conclusion,name,createdAt",
                ]
            )
            return runs if isinstance(runs, list) else []
        except GitHubCLIError:
            return []

    def get_repo_details(self, owner: str, repo: str) -> dict:
        """Get repository details (stars, forks, language, issues)."""
        try:
            details = self._run_gh(
                [
                    "repo",
                    "view",
                    f"{owner}/{repo}",
                    "--json",
                    "stargazerCount,forkCount,issues,primaryLanguage",
                ]
            )
            return details if isinstance(details, dict) else {}
        except GitHubCLIError:
            return {}

    def has_release_workflow(self, owner: str, repo: str) -> bool:
        """Check whether the repo has a release workflow (.github/workflows/release.yml)."""
        try:
            self._run_gh(["api", f"repos/{owner}/{repo}/contents/.github/workflows/release.yml"])
            return True
        except GitHubCLIError:
            return False

    def get_tags(self, owner: str, repo: str) -> list[dict]:
        """Get all tags with their target commit SHAs."""
        try:
            tags = self._run_gh(["api", f"repos/{owner}/{repo}/tags", "--paginate"])
            return tags if isinstance(tags, list) else []
        except GitHubCLIError:
            return []

    def get_main_commits(self, owner: str, repo: str) -> list[dict]:
        """Get recent commits on the default branch (main, falling back to master)."""
        for branch in ("main", "master"):
            try:
                commits = self._run_gh(
                    ["api", f"repos/{owner}/{repo}/commits?sha={branch}&per_page=100"]
                )
                if isinstance(commits, list):
                    return commits
            except GitHubCLIError:
                continue
        return []

    def count_untagged_commits_on_main(self, owner: str, repo: str) -> int:
        """Count commits at the tip of main not yet covered by a tag."""
        tags = self.get_tags(owner, repo)
        tagged_shas = {
            tag["commit"]["sha"]
            for tag in tags
            if isinstance(tag.get("commit"), dict) and tag["commit"].get("sha")
        }

        untagged = 0
        for commit in self.get_main_commits(owner, repo):
            if commit.get("sha") in tagged_shas:
                break
            untagged += 1
        return untagged

    def get_repositories_for_sync(self, owner: str, since_days: int | None = None) -> list[dict]:
        """Get repositories for syncing, optionally filtered by activity.

        Args:
            owner: GitHub organization or user
            since_days: If provided, only return repos modified in the last N days.
                       If None, return all repos.

        Returns:
            List of repo dicts with name, url, sshUrl fields
        """
        repos = self._run_gh(
            [
                "repo",
                "list",
                owner,
                "--json",
                "name,url,sshUrl,pushedAt,isFork,isArchived,isTemplate",
                "--limit",
                "1000",
            ]
        )

        if not isinstance(repos, list):
            return []

        # Filter by date if since_days is specified
        if since_days is not None:
            cutoff = datetime.now(UTC) - timedelta(days=since_days)
            filtered = []
            for repo in repos:
                pushed_at = datetime.fromisoformat(repo["pushedAt"].replace("Z", "+00:00"))
                if pushed_at > cutoff:
                    filtered.append(repo)
            return filtered

        return repos
