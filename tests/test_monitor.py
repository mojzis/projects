"""Tests for ProjectMonitor orchestration."""

from unittest.mock import MagicMock, patch

import pytest

from gh_monitor.models import CIStatus
from gh_monitor.monitor import ProjectMonitor


class TestProjectMonitor:
    """Tests for ProjectMonitor class."""

    @pytest.fixture
    def monitor(self):
        """Create a monitor instance with mocked collector."""
        return ProjectMonitor(owner="test-owner", days=30, verbose=False)

    @pytest.fixture
    def mock_collector(self):
        """Create a mocked collector."""
        collector = MagicMock()
        return collector


class TestCollectAllData:
    """Tests for collect_all_data method."""

    def test_collect_all_data_empty(self):
        """Test collecting data when no repositories exist."""
        monitor = ProjectMonitor(owner="empty-owner", days=30)

        with patch.object(monitor.collector, "get_repositories", return_value=[]):
            result = monitor.collect_all_data()
            assert result == []

    def test_collect_all_data_with_repos(self):
        """Test collecting data for repositories."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        repo_info = {
            "name": "test-repo",
            "url": "https://github.com/test-owner/test-repo",
        }

        with (
            patch.object(monitor.collector, "get_repositories", return_value=[repo_info]),
            patch.object(monitor.collector, "get_last_commit", return_value=None),
            patch.object(monitor.collector, "get_open_prs", return_value=[]),
            patch.object(monitor.collector, "get_open_issues", return_value=[]),
            patch.object(monitor.collector, "get_branches", return_value=["main"]),
            patch.object(monitor.collector, "get_pr_branches", return_value=set()),
            patch.object(monitor.collector, "get_github_pages", return_value=None),
            patch.object(monitor.collector, "get_ci_runs", return_value=[]),
            patch.object(monitor.collector, "get_repo_details", return_value={}),
            patch.object(monitor.collector, "has_release_workflow", return_value=False),
        ):
            result = monitor.collect_all_data()

            assert len(result) == 1
            assert result[0].name == "test-repo"
            assert result[0].owner == "test-owner"

    def test_collect_all_data_with_progress_callback(self):
        """Test progress callback is called correctly."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        repos = [
            {"name": "repo1", "url": "https://github.com/test-owner/repo1"},
            {"name": "repo2", "url": "https://github.com/test-owner/repo2"},
        ]

        progress_values = []

        def track_progress(p):
            progress_values.append(p)

        with (
            patch.object(monitor.collector, "get_repositories", return_value=repos),
            patch.object(monitor.collector, "get_last_commit", return_value=None),
            patch.object(monitor.collector, "get_open_prs", return_value=[]),
            patch.object(monitor.collector, "get_open_issues", return_value=[]),
            patch.object(monitor.collector, "get_branches", return_value=[]),
            patch.object(monitor.collector, "get_pr_branches", return_value=set()),
            patch.object(monitor.collector, "get_github_pages", return_value=None),
            patch.object(monitor.collector, "get_ci_runs", return_value=[]),
            patch.object(monitor.collector, "get_repo_details", return_value={}),
            patch.object(monitor.collector, "has_release_workflow", return_value=False),
        ):
            monitor.collect_all_data(progress_callback=track_progress)

            assert len(progress_values) == 2
            assert progress_values[-1] == 100


class TestGetLastCommit:
    """Tests for _get_last_commit method."""

    def test_get_last_commit_success(self):
        """Test parsing last commit data."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        commit_data = {
            "sha": "abc123",
            "commit": {
                "message": "Fix bug\n\nDetailed description",
                "author": {"name": "John Doe", "date": "2025-01-15T12:00:00Z"},
            },
        }

        with patch.object(monitor.collector, "get_last_commit", return_value=commit_data):
            result = monitor._get_last_commit("test-repo")

            assert result is not None
            assert result.sha == "abc123"
            assert result.message == "Fix bug"  # First line only
            assert result.author == "John Doe"

    def test_get_last_commit_none(self):
        """Test when no commit is available."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        with patch.object(monitor.collector, "get_last_commit", return_value=None):
            result = monitor._get_last_commit("test-repo")
            assert result is None


class TestGetOpenPRs:
    """Tests for _get_open_prs method."""

    def test_get_open_prs_success(self):
        """Test parsing open PRs."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        prs_data = [
            {
                "number": 1,
                "title": "Add feature",
                "createdAt": "2025-01-10T10:00:00Z",
                "author": {"login": "developer"},
                "url": "https://github.com/test-owner/repo/pull/1",
            }
        ]

        with patch.object(monitor.collector, "get_open_prs", return_value=prs_data):
            result = monitor._get_open_prs("test-repo")

            assert len(result) == 1
            assert result[0].number == 1
            assert result[0].title == "Add feature"
            assert result[0].author == "developer"

    def test_get_open_prs_missing_author(self):
        """Test handling PR with missing author."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        prs_data = [
            {
                "number": 1,
                "title": "Add feature",
                "createdAt": "2025-01-10T10:00:00Z",
                "author": None,
                "url": "https://github.com/test-owner/repo/pull/1",
            }
        ]

        with patch.object(monitor.collector, "get_open_prs", return_value=prs_data):
            result = monitor._get_open_prs("test-repo")

            assert len(result) == 1
            assert result[0].author == "Unknown"


class TestCollectAllIssues:
    """Tests for collect_all_issues method."""

    def test_open_and_closed_sorted(self):
        """Open issues sort by creation, closed ones by closing date."""

        def raw(number, created, closed="0001-01-01T00:00:00Z"):
            return {
                "number": number,
                "title": f"Issue {number}",
                "createdAt": created,
                "closedAt": closed,
                "author": {"login": "someone"},
                "url": f"https://github.com/test-owner/repo/issues/{number}",
                "labels": [{"name": "bug"}],
                "repository": {"name": "repo"},
            }

        data = {
            "open": [raw(1, "2025-01-01T00:00:00Z"), raw(2, "2025-01-05T00:00:00Z")],
            "closed": [
                raw(3, "2025-01-04T00:00:00Z", "2025-01-06T00:00:00Z"),
                raw(4, "2025-01-02T00:00:00Z", "2025-01-09T00:00:00Z"),
            ],
        }
        monitor = ProjectMonitor("test-owner")
        with patch.object(
            monitor.collector, "search_issues", side_effect=lambda _owner, state: data[state]
        ):
            open_issues, closed_issues = monitor.collect_all_issues()

        assert [i.number for i in open_issues] == [2, 1], "open order"
        assert [i.closed_at for i in open_issues] == [None, None], "open issues never closed"
        assert [i.number for i in closed_issues] == [4, 3], "closed order"
        assert closed_issues[0].repo == "repo", "repo name"


class TestGetOpenIssues:
    """Tests for _get_open_issues method."""

    def test_get_open_issues_success(self):
        """Test parsing open issues, including labels and a deleted author."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        issues_data = [
            {
                "number": 7,
                "title": "Crash on start",
                "createdAt": "2025-01-10T10:00:00Z",
                "author": {"login": "reporter"},
                "url": "https://github.com/test-owner/repo/issues/7",
                "labels": [{"name": "bug"}, {"name": "p1"}],
            },
            {
                "number": 8,
                "title": "Ghost",
                "createdAt": "2025-01-11T10:00:00Z",
                "author": None,
                "url": "https://github.com/test-owner/repo/issues/8",
            },
        ]

        with patch.object(monitor.collector, "get_open_issues", return_value=issues_data):
            result = monitor._get_open_issues("test-repo")

        assert [i.number for i in result] == [7, 8], "issue order"
        assert result[0].labels == ["bug", "p1"], "label names"
        assert result[0].author == "reporter", "author login"
        assert result[0].age_days > 0, "age from createdAt"
        assert result[1].author == "Unknown", "deleted author"
        assert result[1].labels == [], "missing labels key"

    def test_open_issue_count_falls_back_to_list(self):
        """Without repo details the count comes from the collected issues."""
        monitor = ProjectMonitor(owner="test-owner", days=30)
        issue = {
            "number": 7,
            "title": "Crash on start",
            "createdAt": "2025-01-10T10:00:00Z",
            "author": {"login": "reporter"},
            "url": "https://github.com/test-owner/repo/issues/7",
        }

        with (
            patch.object(monitor.collector, "get_last_commit", return_value=None),
            patch.object(monitor.collector, "get_open_prs", return_value=[]),
            patch.object(monitor.collector, "get_open_issues", return_value=[issue]),
            patch.object(monitor.collector, "get_branches", return_value=["main"]),
            patch.object(monitor.collector, "get_pr_branches", return_value=set()),
            patch.object(monitor.collector, "get_github_pages", return_value=None),
            patch.object(monitor.collector, "get_ci_runs", return_value=[]),
            patch.object(monitor.collector, "get_repo_details", return_value={}),
            patch.object(monitor.collector, "has_release_workflow", return_value=False),
        ):
            repo = monitor._collect_repo_data("test-repo", {"name": "test-repo"})

        assert repo.open_issues == 1
        assert repo.issues[0].title == "Crash on start"


class TestGetBranchesWithoutPRs:
    """Tests for _get_branches_without_prs method."""

    def test_branches_without_prs(self):
        """Test finding branches without PRs."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        with (
            patch.object(
                monitor.collector,
                "get_branches",
                return_value=["main", "feature-1", "feature-2", "bugfix-1"],
            ),
            patch.object(monitor.collector, "get_pr_branches", return_value={"feature-1"}),
        ):
            result = monitor._get_branches_without_prs("test-repo")

            assert "feature-2" in result
            assert "bugfix-1" in result
            assert "main" not in result
            assert "feature-1" not in result

    def test_branches_excludes_main_and_master(self):
        """Test that main and master are always excluded."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        with (
            patch.object(
                monitor.collector,
                "get_branches",
                return_value=["main", "master", "feature-1"],
            ),
            patch.object(monitor.collector, "get_pr_branches", return_value=set()),
        ):
            result = monitor._get_branches_without_prs("test-repo")

            assert "main" not in result
            assert "master" not in result
            assert "feature-1" in result

    def test_branches_excludes_gh_pages(self):
        """gh-pages holds the published site and never gets a PR."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        with (
            patch.object(monitor.collector, "get_branches", return_value=["gh-pages", "feature"]),
            patch.object(monitor.collector, "get_pr_branches", return_value=set()),
        ):
            assert monitor._get_branches_without_prs("test-repo") == ["feature"]


class TestGetGitHubPages:
    """Tests for _get_github_pages method."""

    def test_github_pages_enabled(self):
        """Test when GitHub Pages is enabled."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        pages_data = {
            "html_url": "https://test-owner.github.io/repo"
        }  # zorilla: ignore -- mocked value, never fetched

        with patch.object(monitor.collector, "get_github_pages", return_value=pages_data):
            enabled, url = monitor._get_github_pages("test-repo")

            assert enabled is True
            assert url == "https://test-owner.github.io/repo"

    def test_github_pages_disabled(self):
        """Test when GitHub Pages is disabled."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        with patch.object(monitor.collector, "get_github_pages", return_value=None):
            enabled, url = monitor._get_github_pages("test-repo")

            assert enabled is False
            assert url is None


class TestGetCIInfo:
    """Tests for _get_ci_info method."""

    def test_ci_info_no_ci(self):
        """Test when no CI runs exist."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        with patch.object(monitor.collector, "get_ci_runs", return_value=[]):
            status, runs, rate = monitor._get_ci_info("test-repo")

            assert status == CIStatus.NO_CI
            assert runs == []
            assert rate == 0.0

    def test_ci_info_success(self):
        """Test CI with successful runs."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        runs_data = [
            {
                "name": "Build",
                "status": "completed",
                "conclusion": "success",
                "createdAt": "2025-01-15T12:00:00Z",
            },
            {
                "name": "Test",
                "status": "completed",
                "conclusion": "success",
                "createdAt": "2025-01-14T12:00:00Z",
            },
        ]

        with patch.object(monitor.collector, "get_ci_runs", return_value=runs_data):
            status, runs, rate = monitor._get_ci_info("test-repo")

            assert status == CIStatus.SUCCESS
            assert len(runs) == 2
            assert rate == 1.0

    def test_ci_info_failure(self):
        """Test CI with failed latest run."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        runs_data = [
            {
                "name": "Build",
                "status": "completed",
                "conclusion": "failure",
                "createdAt": "2025-01-15T12:00:00Z",
            },
            {
                "name": "Build",
                "status": "completed",
                "conclusion": "success",
                "createdAt": "2025-01-14T12:00:00Z",
            },
        ]

        with patch.object(monitor.collector, "get_ci_runs", return_value=runs_data):
            status, runs, rate = monitor._get_ci_info("test-repo")

            assert status == CIStatus.FAILURE
            assert len(runs) == 2
            assert rate == 0.5

    def test_ci_info_pending(self):
        """Test CI with pending runs only."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        runs_data = [
            {
                "name": "Build",
                "status": "in_progress",
                "conclusion": None,
                "createdAt": "2025-01-15T12:00:00Z",
            },
        ]

        with patch.object(monitor.collector, "get_ci_runs", return_value=runs_data):
            status, runs, rate = monitor._get_ci_info("test-repo")

            assert status == CIStatus.PENDING
            assert len(runs) == 1
            assert rate == 0.0


class TestGetReleaseInfo:
    """Tests for _get_release_info method."""

    def test_no_release_workflow(self):
        """Test repos without a release workflow are not flagged."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        with patch.object(monitor.collector, "has_release_workflow", return_value=False):
            has_workflow, untagged = monitor._get_release_info("test-repo")

            assert has_workflow is False
            assert untagged == 0

    def test_untagged_commits_on_main(self):
        """Test counting commits at the tip of main that lack a tag."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        tags = [{"name": "v1.0.0", "commit": {"sha": "tagged-sha"}}]
        commits = [
            {"sha": "new-2"},
            {"sha": "new-1"},
            {"sha": "tagged-sha"},
            {"sha": "old-1"},
        ]

        with (
            patch.object(monitor.collector, "has_release_workflow", return_value=True),
            patch.object(monitor.collector, "get_tags", return_value=tags),
            patch.object(monitor.collector, "get_main_commits", return_value=commits),
        ):
            has_workflow, untagged = monitor._get_release_info("test-repo")

            assert has_workflow is True
            assert untagged == 2

    def test_tip_is_tagged(self):
        """Test no untagged commits when the latest commit is tagged."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        tags = [{"name": "v1.0.0", "commit": {"sha": "tip-sha"}}]
        commits = [{"sha": "tip-sha"}, {"sha": "old-1"}]

        with (
            patch.object(monitor.collector, "has_release_workflow", return_value=True),
            patch.object(monitor.collector, "get_tags", return_value=tags),
            patch.object(monitor.collector, "get_main_commits", return_value=commits),
        ):
            has_workflow, untagged = monitor._get_release_info("test-repo")

            assert has_workflow is True
            assert untagged == 0

    def test_no_tags_all_untagged(self):
        """Test that all commits count as untagged when no tags exist."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        commits = [{"sha": "c3"}, {"sha": "c2"}, {"sha": "c1"}]

        with (
            patch.object(monitor.collector, "has_release_workflow", return_value=True),
            patch.object(monitor.collector, "get_tags", return_value=[]),
            patch.object(monitor.collector, "get_main_commits", return_value=commits),
        ):
            has_workflow, untagged = monitor._get_release_info("test-repo")

            assert has_workflow is True
            assert untagged == 3


class TestCollectRepoData:
    """Tests for _collect_repo_data method."""

    def test_collect_repo_data_full(self):
        """Test collecting full repository data."""
        monitor = ProjectMonitor(owner="test-owner", days=30)

        repo_info = {"name": "test-repo", "url": "https://github.com/test-owner/test-repo"}

        commit_data = {
            "sha": "abc123",
            "commit": {
                "message": "Latest commit",
                "author": {"name": "Author", "date": "2025-01-15T12:00:00Z"},
            },
        }

        repo_details = {
            "stargazerCount": 50,
            "forkCount": 10,
            "issues": {"totalCount": 3},
            "primaryLanguage": {"name": "Python"},
        }

        with (
            patch.object(monitor.collector, "get_last_commit", return_value=commit_data),
            patch.object(monitor.collector, "get_open_prs", return_value=[]),
            patch.object(monitor.collector, "get_open_issues", return_value=[]),
            patch.object(monitor.collector, "get_branches", return_value=["main"]),
            patch.object(monitor.collector, "get_pr_branches", return_value=set()),
            patch.object(monitor.collector, "get_github_pages", return_value=None),
            patch.object(monitor.collector, "get_ci_runs", return_value=[]),
            patch.object(monitor.collector, "get_repo_details", return_value=repo_details),
            patch.object(monitor.collector, "has_release_workflow", return_value=False),
        ):
            result = monitor._collect_repo_data("test-repo", repo_info)

            assert result.name == "test-repo"
            assert result.owner == "test-owner"
            assert result.stars == 50
            assert result.open_issues == 3
            assert result.primary_language == "Python"
            assert result.last_commit is not None
            assert result.last_commit.sha == "abc123"
            assert result.has_release_workflow is False
            assert result.untagged_commits_on_main == 0
