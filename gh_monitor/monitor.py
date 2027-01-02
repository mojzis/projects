"""Main orchestration logic for GitHub project monitoring."""

from collections.abc import Callable
from datetime import UTC, datetime

from .collector import GitHubCollector
from .models import CIRun, CIStatus, Commit, Issue, OwnerIssue, PullRequest, Repository


class ProjectMonitor:
    """Orchestrates data collection across multiple repositories."""

    def __init__(self, owner: str, days: int = 30, verbose: bool = False):
        """Initialize monitor for a GitHub owner."""
        self.owner = owner
        self.days = days
        self.verbose = verbose
        self.collector = GitHubCollector(verbose)

    def collect_all_data(
        self, progress_callback: Callable[[int], None] | None = None
    ) -> list[Repository]:
        """Collect data for all repositories."""
        # Get repositories
        repos = self.collector.get_repositories(self.owner, self.days)
        total = len(repos)

        if total == 0:
            return []

        repositories = []
        for idx, repo_info in enumerate(repos):
            repo_name = repo_info["name"]

            if self.verbose:
                print(f"Processing {self.owner}/{repo_name}...")

            # Collect all data for this repository
            repo = self._collect_repo_data(repo_name, repo_info)
            repositories.append(repo)

            # Update progress
            if progress_callback:
                progress_callback(int((idx + 1) / total * 100))

        return repositories

    def collect_all_issues(self) -> tuple[list[OwnerIssue], list[OwnerIssue]]:
        """Collect (open, closed) issues of all public repos, regardless of repo activity.

        Open issues are sorted newest first, closed ones by most recently closed.
        """
        open_issues = self._search_issues("open")
        closed_issues = self._search_issues("closed")
        open_issues.sort(key=lambda i: i.created_at, reverse=True)
        closed_issues.sort(key=lambda i: i.closed_at or i.created_at, reverse=True)
        return open_issues, closed_issues

    def _search_issues(self, state: str) -> list[OwnerIssue]:
        """Get the owner's issues in the given state as OwnerIssue objects."""
        issues = []
        for issue in self.collector.search_issues(self.owner, state):
            created_at = datetime.fromisoformat(issue["createdAt"].replace("Z", "+00:00"))
            closed_at = None
            if state == "closed" and issue.get("closedAt"):
                closed_at = datetime.fromisoformat(issue["closedAt"].replace("Z", "+00:00"))

            issues.append(
                OwnerIssue(
                    number=issue["number"],
                    title=issue["title"],
                    created_at=created_at,
                    author=(issue.get("author") or {}).get("login") or "Unknown",
                    age_days=(datetime.now(UTC) - created_at).days,
                    url=issue["url"],
                    labels=[label["name"] for label in issue.get("labels") or []],
                    repo=issue["repository"]["name"],
                    closed_at=closed_at,
                )
            )
        return issues

    def _collect_repo_data(self, repo_name: str, repo_info: dict) -> Repository:
        """Collect all data for a single repository."""
        # Get last commit
        last_commit = self._get_last_commit(repo_name)

        # Get open PRs
        open_prs = self._get_open_prs(repo_name)

        # Get open issues
        issues = self._get_open_issues(repo_name)

        # Get branches without PRs
        branches_without_prs = self._get_branches_without_prs(repo_name)

        # Get GitHub Pages info
        pages_enabled, pages_url = self._get_github_pages(repo_name)

        # Get CI status and runs
        ci_status, ci_runs, ci_success_rate = self._get_ci_info(repo_name)

        # Get repository details
        details = self.collector.get_repo_details(self.owner, repo_name)

        # Check for untagged commits on main when a release workflow exists
        has_release_workflow, untagged_commits = self._get_release_info(repo_name)

        return Repository(
            name=repo_name,
            owner=self.owner,
            full_name=f"{self.owner}/{repo_name}",
            url=repo_info.get("url", f"https://github.com/{self.owner}/{repo_name}"),
            last_commit=last_commit,
            open_prs=open_prs,
            branches_without_prs=branches_without_prs,
            github_pages_enabled=pages_enabled,
            github_pages_url=pages_url,
            ci_status=ci_status,
            ci_recent_runs=ci_runs,
            ci_success_rate=ci_success_rate,
            last_updated=datetime.now(UTC),
            stars=details.get("stargazerCount", 0),
            forks=details.get("forkCount", 0),
            # Total from repo details; the issue list is capped, so it may be shorter
            open_issues=(details.get("issues") or {}).get("totalCount", len(issues)),
            issues=issues,
            primary_language=details.get("primaryLanguage", {}).get("name")
            if details.get("primaryLanguage")
            else None,
            has_release_workflow=has_release_workflow,
            untagged_commits_on_main=untagged_commits,
        )

    def _get_last_commit(self, repo_name: str) -> Commit | None:
        """Get last commit on main/master branch."""
        commit_data = self.collector.get_last_commit(self.owner, repo_name)
        if not commit_data:
            return None

        commit_info = commit_data.get("commit", {})
        author_info = commit_info.get("author", {})

        return Commit(
            sha=commit_data.get("sha", ""),
            message=commit_info.get("message", "").split("\n")[0],  # First line only
            author=author_info.get("name", "Unknown"),
            date=datetime.fromisoformat(
                author_info.get("date", datetime.now(UTC).isoformat()).replace("Z", "+00:00")
            ),
        )

    def _get_open_prs(self, repo_name: str) -> list[PullRequest]:
        """Get all open pull requests with age calculation."""
        prs_data = self.collector.get_open_prs(self.owner, repo_name)
        prs = []

        for pr in prs_data:
            created_at = datetime.fromisoformat(pr["createdAt"].replace("Z", "+00:00"))
            age_days = (datetime.now(UTC) - created_at).days

            author_data = pr.get("author")
            author = author_data.get("login", "Unknown") if author_data else "Unknown"

            prs.append(
                PullRequest(
                    number=pr["number"],
                    title=pr["title"],
                    created_at=created_at,
                    author=author,
                    age_days=age_days,
                    url=pr["url"],
                )
            )

        return prs

    def _get_open_issues(self, repo_name: str) -> list[Issue]:
        """Get all open issues with age calculation."""
        issues = []

        for issue in self.collector.get_open_issues(self.owner, repo_name):
            created_at = datetime.fromisoformat(issue["createdAt"].replace("Z", "+00:00"))
            author_data = issue.get("author")

            issues.append(
                Issue(
                    number=issue["number"],
                    title=issue["title"],
                    created_at=created_at,
                    author=author_data.get("login", "Unknown") if author_data else "Unknown",
                    age_days=(datetime.now(UTC) - created_at).days,
                    url=issue["url"],
                    labels=[label["name"] for label in issue.get("labels") or []],
                )
            )

        return issues

    def _get_branches_without_prs(self, repo_name: str) -> list[str]:
        """Get branches that don't have associated PRs."""
        all_branches = self.collector.get_branches(self.owner, repo_name)
        pr_branches = self.collector.get_pr_branches(self.owner, repo_name)

        # Long-lived branches never get PRs: main/master, and gh-pages (published site)
        ignored = {"main", "master", "gh-pages"}
        return [b for b in all_branches if b not in ignored and b not in pr_branches]

    def _get_github_pages(self, repo_name: str) -> tuple[bool, str | None]:
        """Get GitHub Pages status and URL."""
        pages = self.collector.get_github_pages(self.owner, repo_name)
        if not pages:
            return False, None

        return True, pages.get("html_url")

    def _get_ci_info(self, repo_name: str) -> tuple[CIStatus, list[CIRun], float]:
        """Get CI status, recent runs, and success rate."""
        runs_data = self.collector.get_ci_runs(self.owner, repo_name)

        if not runs_data:
            return CIStatus.NO_CI, [], 0.0

        # Convert to CIRun objects
        ci_runs = []
        for run in runs_data:
            ci_runs.append(
                CIRun(
                    name=run.get("name", "Unknown"),
                    status=run.get("status", "unknown"),
                    conclusion=run.get("conclusion"),
                    created_at=datetime.fromisoformat(
                        run.get("createdAt", datetime.now(UTC).isoformat()).replace("Z", "+00:00")
                    ),
                )
            )

        # Calculate success rate
        completed_runs = [r for r in ci_runs if r.conclusion is not None]
        if not completed_runs:
            ci_status = CIStatus.PENDING
            success_rate = 0.0
        else:
            successful = sum(1 for r in completed_runs if r.conclusion == "success")
            success_rate = successful / len(completed_runs)

            # Determine overall status based on most recent run
            latest_conclusion = ci_runs[0].conclusion if ci_runs else None
            if latest_conclusion == "success":
                ci_status = CIStatus.SUCCESS
            elif latest_conclusion == "failure":
                ci_status = CIStatus.FAILURE
            elif latest_conclusion is None:
                ci_status = CIStatus.PENDING
            else:
                ci_status = CIStatus.UNKNOWN

        return ci_status, ci_runs, success_rate

    def _get_release_info(self, repo_name: str) -> tuple[bool, int]:
        """Detect untagged commits on main for repos with a release workflow.

        Returns a tuple of (has_release_workflow, untagged_commits_on_main).
        The commit count reflects how many commits at the tip of main are not
        yet covered by a tag. It is only computed when a release workflow exists.
        """
        if not self.collector.has_release_workflow(self.owner, repo_name):
            return False, 0

        return True, self.collector.count_untagged_commits_on_main(self.owner, repo_name)
