"""Tests for report generators."""

import tempfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from gh_monitor.generators import (
    generate_html_report,
    generate_issues_page,
    generate_markdown_report,
    generate_toon_report,
)
from gh_monitor.models import (
    CIRun,
    CIStatus,
    Commit,
    Issue,
    MonitorReport,
    OwnerIssue,
    PullRequest,
    Repository,
)


@pytest.fixture
def sample_commit():
    """Create a sample commit."""
    return Commit(
        sha="abc123def456",
        message="Fix critical bug",
        author="John Doe",
        date=datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC),
    )


@pytest.fixture
def sample_pr():
    """Create a sample PR."""
    return PullRequest(
        number=42,
        title="Add new feature",
        created_at=datetime(2025, 1, 10, 10, 0, 0, tzinfo=UTC),
        author="janedoe",
        age_days=5,
        url="https://github.com/owner/repo/pull/42",
    )


@pytest.fixture
def sample_ci_run():
    """Create a sample CI run."""
    return CIRun(
        name="Build",
        status="completed",
        conclusion="success",
        created_at=datetime(2025, 1, 15, 8, 0, 0, tzinfo=UTC),
    )


@pytest.fixture
def sample_repository(sample_commit, sample_pr, sample_ci_run):
    """Create a sample repository."""
    return Repository(
        name="test-repo",
        owner="test-owner",
        full_name="test-owner/test-repo",
        url="https://github.com/test-owner/test-repo",
        last_commit=sample_commit,
        open_prs=[sample_pr],
        branches_without_prs=["feature-x", "feature-y"],
        github_pages_enabled=True,
        github_pages_url="https://test-owner.github.io/test-repo",
        ci_status=CIStatus.SUCCESS,
        ci_recent_runs=[sample_ci_run],
        ci_success_rate=0.95,
        last_updated=datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC),
        stars=100,
        forks=25,
        open_issues=5,
        primary_language="Python",
        issues=[
            Issue(
                number=42,
                title="Crash on <start>",
                created_at=datetime(2025, 1, 12, 9, 0, 0, tzinfo=UTC),
                author="reporter",
                age_days=3,
                url="https://github.com/test-owner/test-repo/issues/42",
                labels=["bug"],
            )
        ],
    )


@pytest.fixture
def sample_report(sample_repository):
    """Create a sample monitor report."""
    return MonitorReport(
        generated_at=datetime(2025, 1, 15, 14, 0, 0, tzinfo=UTC),
        scan_period_days=30,
        repositories=[sample_repository],
    )


@pytest.fixture
def empty_report():
    """Create an empty monitor report."""
    return MonitorReport(
        generated_at=datetime(2025, 1, 15, 14, 0, 0, tzinfo=UTC),
        scan_period_days=30,
        repositories=[],
    )


class TestToonGenerator:
    """Tests for TOON format generator."""

    def test_generate_toon_report(self, sample_report):
        """Test TOON report generation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.toon"
            generate_toon_report(sample_report, output_path)

            assert output_path.exists()
            content = output_path.read_text()
            assert len(content) > 0
            # TOON format should contain report data
            assert "test-repo" in content
            assert "repositories" in content

    def test_generate_toon_report_empty(self, empty_report):
        """Test TOON report with empty repositories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.toon"
            generate_toon_report(empty_report, output_path)

            assert output_path.exists()
            content = output_path.read_text()
            assert len(content) > 0
            assert "repositories" in content


class TestMarkdownGenerator:
    """Tests for Markdown format generator."""

    def test_generate_markdown_report(self, sample_report):
        """Test Markdown report generation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(sample_report, output_path)

            assert output_path.exists(), "report file written missing"
            content = output_path.read_text()

            # Check report header
            assert "GitHub Project Monitor Report" in content, "title missing"
            assert "Last 30 days" in content, "scan period missing"
            assert "2025-01-15 14:00:00 UTC" in content, "timestamp timezone missing"

            # Check repository info
            assert "test-repo" in content, "repo name missing"
            assert "Python" in content, "language missing"
            assert "100" in content, "stars missing"  # stars

            # Check PR info
            assert "#42" in content, "PR number missing"

            # Check branches
            assert "feature-x" in content, "orphan branch missing"
            assert "feature-y" in content, "orphan branch missing"

            # Check CI status
            assert "PASS" in content or "success" in content.lower(), "CI status missing"

    def test_generate_markdown_report_empty(self, empty_report):
        """Test Markdown report with empty repositories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(empty_report, output_path)

            assert output_path.exists()
            content = output_path.read_text()
            assert "GitHub Project Monitor Report" in content
            assert "Repos:** 0" in content

    def test_generate_markdown_report_no_commit(self):
        """Test Markdown report with repository without commit."""
        repo = Repository(
            name="empty-repo",
            owner="owner",
            full_name="owner/empty-repo",
            url="https://github.com/owner/empty-repo",
            last_commit=None,
            open_prs=[],
            branches_without_prs=[],
            github_pages_enabled=False,
            github_pages_url=None,
            ci_status=CIStatus.NO_CI,
            ci_recent_runs=[],
            ci_success_rate=0.0,
            last_updated=datetime.now(UTC),
        )
        report = MonitorReport(
            generated_at=datetime.now(UTC),
            scan_period_days=30,
            repositories=[repo],
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(report, output_path)

            assert output_path.exists()
            content = output_path.read_text()
            # Concise format omits commit section when no commit
            assert "empty-repo" in content
            assert "Last commit" not in content

    def test_generate_markdown_report_no_prs(self):
        """Test Markdown report with repository without PRs."""
        repo = Repository(
            name="no-prs-repo",
            owner="owner",
            full_name="owner/no-prs-repo",
            url="https://github.com/owner/no-prs-repo",
            last_commit=None,
            open_prs=[],
            branches_without_prs=[],
            github_pages_enabled=False,
            github_pages_url=None,
            ci_status=CIStatus.NO_CI,
            ci_recent_runs=[],
            ci_success_rate=0.0,
            last_updated=datetime.now(UTC),
        )
        report = MonitorReport(
            generated_at=datetime.now(UTC),
            scan_period_days=30,
            repositories=[repo],
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(report, output_path)

            content = output_path.read_text()
            # Concise format omits PR section when no PRs (but header still shows count)
            assert "no-prs-repo" in content
            assert "Open PRs (0)" not in content  # No per-repo PR section


class TestHTMLGenerator:
    """Tests for HTML format generator."""

    def test_generate_html_report(self, sample_report):
        """Test HTML report generation."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.html"
            generate_html_report(sample_report, output_path)

            assert output_path.exists(), "report file written missing"
            content = output_path.read_text()

            # Check HTML structure
            assert "<!DOCTYPE html>" in content, "doctype missing"
            assert "<html" in content, "html open tag missing"
            assert "</html>" in content, "html close tag missing"
            assert "GitHub Project Monitor Report" in content, "title missing"
            assert "2025-01-15 14:00:00 UTC" in content, "timestamp timezone missing"

            # Check repository info
            assert "test-owner/test-repo" in content, "repo full name missing"
            # Check sidebar nav exists
            assert "Projects" in content, "sidebar heading missing"
            assert 'href="#test-repo"' in content, "sidebar link missing"

            # Check PR info
            assert "#42" in content, "PR number missing"

    def test_generate_html_report_empty(self, empty_report):
        """Test HTML report with empty repositories."""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.html"
            generate_html_report(empty_report, output_path)

            assert output_path.exists()
            content = output_path.read_text()
            assert "<!DOCTYPE html>" in content

    def test_generate_html_report_ci_status(self):
        """Test HTML report shows correct CI status badges."""
        repos = [
            Repository(
                name="passing-repo",
                owner="owner",
                full_name="owner/passing-repo",
                url="https://github.com/owner/passing-repo",
                last_commit=None,
                open_prs=[],
                branches_without_prs=[],
                github_pages_enabled=False,
                github_pages_url=None,
                ci_status=CIStatus.SUCCESS,
                ci_recent_runs=[],
                ci_success_rate=1.0,
                last_updated=datetime.now(UTC),
            ),
            Repository(
                name="failing-repo",
                owner="owner",
                full_name="owner/failing-repo",
                url="https://github.com/owner/failing-repo",
                last_commit=None,
                open_prs=[],
                branches_without_prs=[],
                github_pages_enabled=False,
                github_pages_url=None,
                ci_status=CIStatus.FAILURE,
                ci_recent_runs=[],
                ci_success_rate=0.0,
                last_updated=datetime.now(UTC),
            ),
        ]
        report = MonitorReport(
            generated_at=datetime.now(UTC),
            scan_period_days=30,
            repositories=repos,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.html"
            generate_html_report(report, output_path)

            content = output_path.read_text()
            assert "PASS" in content
            assert "FAIL" in content


class TestIssuesPage:
    """The page listing open and closed issues of all repos."""

    def test_lists_open_and_closed(self, tmp_path):
        def issue(number, title, closed_at=None):
            return OwnerIssue(
                number=number,
                title=title,
                created_at=datetime(2025, 1, 10, tzinfo=UTC),
                author="janedoe",
                age_days=5,
                url=f"https://github.com/o/r/issues/{number}",
                repo="r",
                closed_at=closed_at,
            )

        path = tmp_path / "issues.html"
        generate_issues_page(
            [issue(1, "Broken <script>")],
            [issue(2, "Done", datetime(2025, 1, 12, tzinfo=UTC))],
            datetime(2025, 1, 15, tzinfo=UTC),
            path,
        )
        open_part, closed_part = path.read_text().split('id="closed"')

        assert "Broken &lt;script&gt;" in open_part, "open issue listed, title escaped"
        assert "issues/2" not in open_part, "closed issue stays out of the open list"
        assert "issues/2" in closed_part, "closed issue listed"
        assert "2025-01-12" in closed_part, "closing date"


class TestOpenIssues:
    """Open issues are listed in every report format."""

    def test_toon_lists_issues(self, sample_report):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.toon"
            generate_toon_report(sample_report, output_path)
            content = output_path.read_text()
            assert "total_open_issues: 5" in content
            assert "issue_count: 5" in content
            assert "issues/42" in content
            assert "bug" in content

    def test_markdown_lists_issues(self, sample_report):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(sample_report, output_path)
            content = output_path.read_text()
            assert "**Open issues:** 5" in content
            assert "**Open issues (5):**" in content
            assert (
                "- [#42](https://github.com/test-owner/test-repo/issues/42) "
                "Crash on <start> (3d, bug)"
            ) in content

    def test_html_lists_issues_escaped(self, sample_report):
        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.html"
            generate_html_report(sample_report, output_path)
            content = output_path.read_text()
            assert "Open Issues (5)" in content
            assert "issues/42" in content
            assert "Crash on &lt;start&gt;" in content
            assert '<span class="label">bug</span>' in content

    def test_no_issue_section_without_issues(self, sample_repository):
        sample_repository.issues = []
        sample_repository.open_issues = 0
        report = MonitorReport(
            generated_at=datetime(2025, 1, 15, 12, 0, 0, tzinfo=UTC),
            scan_period_days=30,
            repositories=[sample_repository],
        )
        with tempfile.TemporaryDirectory() as tmpdir:
            html_path = Path(tmpdir) / "report.html"
            md_path = Path(tmpdir) / "report.md"
            generate_html_report(report, html_path)
            generate_markdown_report(report, md_path)
            assert "Open Issues (" not in html_path.read_text()
            assert "**Open issues (" not in md_path.read_text()


class TestReleaseWarning:
    """Tests for the untagged release warning in reports."""

    def _make_report(self, has_workflow, untagged):
        repo = Repository(
            name="release-repo",
            owner="owner",
            full_name="owner/release-repo",
            url="https://github.com/owner/release-repo",
            last_commit=None,
            open_prs=[],
            branches_without_prs=[],
            github_pages_enabled=False,
            github_pages_url=None,
            ci_status=CIStatus.SUCCESS,
            ci_recent_runs=[],
            ci_success_rate=1.0,
            last_updated=datetime.now(UTC),
            has_release_workflow=has_workflow,
            untagged_commits_on_main=untagged,
        )
        return MonitorReport(
            generated_at=datetime.now(UTC),
            scan_period_days=30,
            repositories=[repo],
        )

    def test_markdown_shows_warning(self):
        """Test Markdown report shows the untagged release warning."""
        report = self._make_report(has_workflow=True, untagged=3)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(report, output_path)

            content = output_path.read_text()
            assert "Untagged release" in content
            assert "3 commits" in content

    def test_markdown_no_warning_when_tagged(self):
        """Test Markdown omits the warning when everything is tagged."""
        report = self._make_report(has_workflow=True, untagged=0)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(report, output_path)

            content = output_path.read_text()
            assert "Untagged release" not in content

    def test_markdown_no_warning_without_workflow(self):
        """Test Markdown omits the warning when there is no release workflow."""
        report = self._make_report(has_workflow=False, untagged=5)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(report, output_path)

            content = output_path.read_text()
            assert "Untagged release" not in content

    def test_markdown_singular_commit(self):
        """Test singular wording for a single untagged commit."""
        report = self._make_report(has_workflow=True, untagged=1)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(report, output_path)

            content = output_path.read_text()
            assert "1 commit without a tag" in content

    def test_html_shows_warning(self):
        """Test HTML report shows the untagged release warning and summary count."""
        report = self._make_report(has_workflow=True, untagged=2)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.html"
            generate_html_report(report, output_path)

            content = output_path.read_text()
            assert "Untagged release" in content
            assert "Untagged Releases" in content  # summary stat label
            assert '<div class="release-warning">' in content

    def test_html_no_warning_when_tagged(self):
        """Test HTML omits the per-repo warning when everything is tagged."""
        report = self._make_report(has_workflow=True, untagged=0)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.html"
            generate_html_report(report, output_path)

            content = output_path.read_text()
            assert '<div class="release-warning">' not in content


class TestMultipleRepositories:
    """Tests for reports with multiple repositories."""

    def test_markdown_multiple_repos(self, sample_repository):
        """Test Markdown with multiple repositories."""
        repo2 = Repository(
            name="another-repo",
            owner="test-owner",
            full_name="test-owner/another-repo",
            url="https://github.com/test-owner/another-repo",
            last_commit=None,
            open_prs=[],
            branches_without_prs=["dev"],
            github_pages_enabled=False,
            github_pages_url=None,
            ci_status=CIStatus.FAILURE,
            ci_recent_runs=[],
            ci_success_rate=0.5,
            last_updated=datetime.now(UTC),
            primary_language="JavaScript",
        )

        report = MonitorReport(
            generated_at=datetime.now(UTC),
            scan_period_days=30,
            repositories=[sample_repository, repo2],
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.md"
            generate_markdown_report(report, output_path)

            content = output_path.read_text()
            assert "test-repo" in content
            assert "another-repo" in content
            assert "Python" in content
            assert "JavaScript" in content
