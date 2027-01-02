# CLAUDE.md - Project Context for Claude Code

## Project Overview

**Name:** GitHub Project Monitor (`gh-project-monitor`)
**Version:** 0.1.0
**Python:** >=3.11

A CLI tool that monitors GitHub project status using the GitHub CLI (`gh`) and generates reports in TOON (token-optimized), Markdown, and HTML formats. Also provides repository synchronization to keep local clones up-to-date.

## Quick Start

```bash
# Install dependencies
uv sync

# Monitor repositories and generate reports
uv run gh-monitor monitor <owner> --days 30 --format all --output reports/

# Sync repositories to local directory
uv run gh-monitor sync <owner> --dir ~/git

# Run tests
uv run pytest

# Lint and format
uv run ruff check .
uv run ruff format .
```

## Project Structure

```
gh_monitor/
├── __init__.py           # Package init, exports version
├── __main__.py           # Entry point for `python -m gh_monitor`
├── cli.py                # Typer CLI interface (commands: monitor, sync, version)
├── collector.py          # GitHub CLI wrapper (subprocess-based)
├── monitor.py            # Orchestration logic for data collection
├── syncer.py             # Git repository synchronization
├── releaser.py           # Automated minor-version releases (cargo/uv bump + tag)
├── watcher.py            # Timer-driven two-way sync of repos listed in watched.toml
├── models.py             # Type-safe dataclasses (Commit, PR, Repository, Sync*, etc.)
├── generators/
│   ├── __init__.py       # Exports all generators
│   ├── toon_gen.py       # TOON format output (uses toon_format library)
│   ├── markdown_gen.py   # Markdown output (Jinja2 templates)
│   ├── html_gen.py       # HTML output (Jinja2 templates)
│   └── issues_gen.py     # Page with all open and closed issues
├── templates/
│   ├── report.md         # Jinja2 markdown template
│   └── report.html       # Jinja2 HTML template
└── py.typed              # PEP 561 marker

tests/
├── __init__.py
├── test_cli.py           # CLI command tests
├── test_collector.py     # GitHub collector tests
├── test_generators.py    # Report generator tests
├── test_models.py        # Data model tests
├── test_monitor.py       # Monitor orchestration tests
├── test_syncer.py        # Git syncer tests
├── test_watcher.py       # Watcher tests (real temp git repos)
└── test_releaser.py      # Automated release tests

.github/
└── workflows/
    └── ci.yml            # GitHub Actions CI pipeline

plans/
└── gh-project-monitor-plan.md  # Original implementation plan
```

## Architecture

```
CLI (Typer)
    ├── monitor command -> ProjectMonitor -> GitHubCollector -> gh CLI
    │                           |
    │                           v
    │                      Data Models -> Report Generators (TOON/MD/HTML)
    │
    └── sync command -> GitSyncer -> git CLI (clone/pull)
```

### Key Components

1. **GitHubCollector** (`collector.py`): Wraps `gh` CLI commands via subprocess
   - `get_repositories()`: List repos filtered by activity date
   - `get_last_commit()`: Fetch latest commit on main/master
   - `get_open_prs()`: List open pull requests
   - `get_open_issues()`: List open issues (`[]` when issues are disabled)
   - `search_issues()`: Owner-wide open/closed issues, public repos only (raises on failure)
   - `get_branches()` / `get_pr_branches()`: Branch tracking
   - `get_github_pages()`: Pages status detection
   - `get_ci_runs()`: CI/CD workflow runs
   - `get_repo_details()`: Stars, forks, issues, language
   - `has_release_workflow()`: Detects `.github/workflows/release.yml`
   - `get_tags()` / `get_main_commits()`: Used to find untagged commits on main

2. **ProjectMonitor** (`monitor.py`): Orchestrates collection across repos
   - `collect_all_data()`: Main loop with progress callback
   - `_collect_repo_data()`: Per-repository data assembly

3. **GitSyncer** (`syncer.py`): Syncs GitHub repos with local directory
   - `sync_all()`: Clone missing repos, pull existing clean repos
   - `_clone_repo()`: Clone a new repository
   - `_pull_repo()`: Pull updates (skips dirty repos)
   - `_is_git_clean()`: Check for uncommitted changes
   - `_needs_pull()`: Check if behind remote

4. **Data Models** (`models.py`): Type-safe dataclasses
   - `CIStatus` (enum): success/failure/pending/no_ci/unknown
   - `Commit`: sha, message, author, date
   - `PullRequest`: number, title, author, age_days, url
   - `Issue`: number, title, author, age_days, url, labels
   - `CIRun`: name, status, conclusion, created_at
   - `Repository`: Full repo metrics with nested models (incl. `has_release_workflow`,
     `untagged_commits_on_main`, and the `has_untagged_release_commits` warning property)
   - `MonitorReport`: Aggregated report with auto-calculated totals
   - `SyncAction` (enum): cloned/pulled/skipped_dirty/skipped_error/already_current
   - `SyncResult`: Single repo sync result
   - `SyncReport`: Aggregated sync summary

5. **Report Generators** (`generators/`):
   - `generate_toon_report()`: Uses `toon_format.encode()`
   - `generate_markdown_report()`: Jinja2 with `report.md` template
   - `generate_html_report()`: Jinja2 with `report.html` template
   - `generate_issues_page()`: `issues.html`, all open + closed issues of the owner's public
     repos (any activity date); generated with the HTML format, published next to `index.html`

## CLI Interface

### Monitor Command
```bash
gh-monitor monitor OWNER [OPTIONS]

Arguments:
  OWNER    GitHub organization or user (required)

Options:
  -o, --output PATH    Output directory (default: reports/)
  -d, --days INT       Monitor repos changed in last N days (1-365, default: 30)
  -f, --format TEXT    Output format: toon, markdown, html, all (default: all)
  -v, --verbose        Enable verbose output with tracebacks
```

### Sync Command
```bash
gh-monitor sync OWNER [OPTIONS]

Arguments:
  OWNER    GitHub organization or user to sync (required)

Options:
  -d, --dir PATH       Local git directory (default: ~/git)
  -v, --verbose        Enable verbose output
```

Sync behavior:
- Missing repos are cloned (using SSH URL)
- Existing clean repos are pulled
- Dirty repos (uncommitted changes) are skipped
- Reports summary of actions taken

### Release Command
```bash
gh-monitor release OWNER [OPTIONS]

Arguments:
  OWNER    GitHub organization or user (required)

Options:
  -r, --repo TEXT      Only release this single repository
  -l, --level TEXT     Bump level: patch, minor, or major (default: patch)
  -d, --days INT       Only consider repos changed in last N days (1-3650, default: 90)
  --dry-run            Preview version bumps without writing or pushing
  -y, --yes            Skip the per-repo confirmation prompt
  -v, --verbose        Enable verbose output
```

Publishes automated version releases (default **patch**, `--level` for
minor/major). A repository is a candidate when
it has a release workflow (`.github/workflows/release.yml`) **and** untagged
commits on main (the same signal the monitor report warns about). **Forks are
never candidates** — we only release our own projects, not clones of someone
else's repo that live under the owner (the sync repo list now carries `isFork`
and `find_candidates` skips any fork). **Archived repos are skipped too** — archiving on
GitHub is how an abandoned project is marked (the list also carries `isArchived`). **Template
repos are skipped** (`isTemplate`) — e.g. `rust-template` ships a `release.yml` only so
projects created from it inherit one. For each candidate `GitReleaser`:

- Clones the repo into a throwaway temp dir (no dependency on `~/git` clones).
- If the repo has `release-notes/`, runs `relnotes check` (`RELNOTES` in `releaser.py`,
  [relnotes](https://github.com/mojzis/relnotes)) first; a malformed note skips the repo
  (`SKIPPED_ERROR`), because the release workflow builds the GitHub release body from
  the notes. After a run that released anything, `gh workflow run deploy.yml --repo
  <owner>/aesop` rebuilds the aesop site so its news shows the new notes
  (`ReleaseReport.site_rebuild`, printed as "Site: …").
- Detects the project type — **`Cargo.toml` takes precedence over
  `pyproject.toml`** (some Rust repos ship a `pyproject.toml` too).
- Reads the current/new version from the manifest, handling Cargo **workspaces**:
  a plain `[package].version`, a `version.workspace = true` inherited from
  `[workspace.package]`, or a *virtual* workspace (no root `[package]`, e.g.
  maturin projects) whose version lives in a member crate under `crates/*`.
- Bumps the version (level from `--level`, default patch) with the language's
  own tool — Python `uv version --bump <level>`; Rust
  `cargo set-version --bump <level>` (cargo-edit), falling back to
  `cargo release version <level> --execute` (cargo-release) when cargo-edit
  isn't installed. A Rust repo with a `release.toml` **always** uses cargo-release
  (`cargo release version` + `cargo release replace`), so its
  `pre-release-replacements` (doc `rev:` pins, `docs/version.js`, …) are applied —
  cargo-edit ignores them; without cargo-release such a repo is skipped as
  tool-missing. The tools only edit files; commit, tag (`vX.Y.Z`) and
  push are done in git code identically for both ecosystems. Tool selection is
  by installed binary (`cargo-set-version` / `cargo-release` / `uv`).
- Pushes the bump commit and tag, which triggers the release workflow (runs on
  tag push).
- Skips and reports repos that are neither Rust nor Python, or whose tool is
  missing. `--dry-run` computes the bump in the temp clone to preview the exact
  new version, then discards it without pushing.

### Watch Command
```bash
gh-monitor watch [--config PATH]   # default: watched.toml in this repo
```

Keeps the repos listed in `watched.toml` (maintained in this repo) in step with GitHub.
Run every 15 minutes by the `gh-monitor-watch` systemd **user** timer; the unit files live
in dotfiles (`~/.config/systemd/user/gh-monitor-watch.{service,timer}`), logs go to
`journalctl --user -u gh-monitor-watch`. `ideas` is the first watched repo.

Per repo (`direction = "pull"` default, or `"both"`):
- Missing clone → cloned over SSH. Always `git fetch --prune`.
- Another branch checked out, or a dirty tree → left alone; incoming commits are listed.
- Behind → `merge --ff-only`; ahead and `both` → `git push`; ahead and `pull` → reported.
- Diverged or any git error → reported and the run exits 1 (shows in
  `systemctl --user --failed`). Never rebases, merges or force-pushes.

### Version Command
```bash
gh-monitor version
```

## Dependencies

**Runtime:**
- typer>=0.12.0 - CLI framework
- toon-format>=0.1.0 - Token-efficient output format
- jinja2>=3.1.0 - Template rendering
- rich>=13.7.0 - Terminal output and progress bars

**Development:**
- pytest>=8.0.0 - Testing
- pytest-cov>=4.1.0 - Coverage
- ruff>=0.3.0 - Linting and formatting

**External:**
- GitHub CLI (`gh`) must be installed and authenticated
- Git must be installed (for sync command)

## Code Style

- **Line length:** 100 characters
- **Linter:** Ruff with rules E, F, B, I, N, UP, S, C90
- **Type hints:** Full annotations throughout (Python 3.11+ union syntax)
- **Format:** Run `uv run ruff format .` before commits

## Testing

```bash
uv run pytest                    # Run all tests
uv run pytest --cov=gh_monitor   # With coverage
uv run pytest -v                 # Verbose output
uv run pytest tests/test_cli.py  # Single test file
```

Test files:
- `test_cli.py` - CLI command tests with mocked dependencies
- `test_collector.py` - GitHub CLI wrapper tests with subprocess mocking
- `test_generators.py` - Report generator tests (TOON, Markdown, HTML)
- `test_models.py` - Data model serialization and aggregation tests
- `test_monitor.py` - Monitor orchestration tests
- `test_syncer.py` - Git sync operation tests

## CI/CD

GitHub Actions workflow (`.github/workflows/ci.yml`):
- Runs on push/PR to main/master
- Tests on Python 3.11 and 3.12
- Linting with ruff
- Format checking
- Test coverage with codecov upload

## GitHub CLI Commands Used

The collector executes these `gh` commands:

```bash
# List repositories
gh repo list OWNER --json name,pushedAt,updatedAt,stargazerCount,forkCount,url --limit 1000

# List repos for sync (includes SSH URL)
gh repo list OWNER --json name,url,sshUrl --limit 1000

# Last commit (tries main, falls back to master)
gh api repos/OWNER/REPO/commits/main

# Open PRs
gh pr list --repo OWNER/REPO --state open --json number,title,createdAt,author,url --limit 100

# Open issues
gh issue list --repo OWNER/REPO --state open --json number,title,createdAt,author,url,labels --limit 100

# All issues of the owner, open and closed (issues page)
gh search issues --owner OWNER --state open|closed --visibility public --sort created --json number,title,createdAt,closedAt,author,url,labels,repository --limit 1000

# All branches
gh api repos/OWNER/REPO/branches --paginate

# Branches with PRs (for orphan detection)
gh pr list --repo OWNER/REPO --state all --json headRefName --limit 1000

# GitHub Pages status
gh api repos/OWNER/REPO/pages

# CI runs
gh run list --repo OWNER/REPO --limit 20 --json status,conclusion,name,createdAt

# Repo details
gh repo view OWNER/REPO --json stargazerCount,forkCount,issues,primaryLanguage

# Release workflow detection (for untagged-commit warning)
gh api repos/OWNER/REPO/contents/.github/workflows/release.yml

# Tags and recent main commits (to count untagged commits on main)
gh api repos/OWNER/REPO/tags --paginate
gh api "repos/OWNER/REPO/commits?sha=main&per_page=100"
```

## Refresh the projects page after finishing work

Whenever a piece of work started from this repo is finished (releases, Dependabot merges,
tool bumps, CI fixes, code changes here, …), refresh https://mojzis.github.io/projects/:

```bash
gh workflow run monitor.yml --repo mojzis/projects
```

Do it once, as the last step, after all PRs are merged/tags pushed — not per repo. A push to
`main` here also triggers it, so skip the manual run if the last step was such a push.

## Repos to ignore

- **sketchpy** — ignore in all cross-repo work (Dependabot merges, releases, CI
  triage). Its JS unit tests reference a removed `sketchpy/shapes.py`, so every
  PR shows red CI; do not diagnose, merge, or release it unless explicitly asked.
- **tyreach** — archived on GitHub (2026-09-06); skip.
- **alma** — obsolete (2026-12-12); skip in all cross-repo work. Not archived on GitHub
  yet — the user will decide that later.

## Release Tagging Warning

Repositories that contain a release workflow (`.github/workflows/release.yml`) are
checked for commits on `main` that have not yet been tagged. The number of commits
at the tip of `main` since the most recent tagged commit is recorded in
`Repository.untagged_commits_on_main`, and `has_untagged_release_commits` is true
when a release workflow exists and that count is greater than zero. The Markdown and
HTML reports render a warning for such repositories (the HTML summary also shows an
"Untagged Releases" count). Repositories without a release workflow are never flagged.

## Output Formats

### TOON Format
Token-optimized notation (30-60% more efficient than JSON for LLM consumption). Generated via `toon_format.encode()`.

### Markdown Format
Human-readable report using Jinja2 template at `templates/report.md`. Includes:
- Summary statistics table
- Per-repository sections with commits, PRs, branches, CI status
- Repository overview grid

### HTML Format
Clean web visualization using Jinja2 template at `templates/report.html`. Features:
- GitHub-style CSS styling
- Summary statistics dashboard with large numbers
- Repository cards with all metrics
- Status badges (pass/fail/pending)
- Responsive design

## Common Tasks

### Adding a new data field to Repository

1. Add field to `Repository` dataclass in `models.py`
2. Update `to_dict()` method in `Repository`
3. Collect the data in `monitor.py:_collect_repo_data()`
4. Add to template context in `markdown_gen.py` and `html_gen.py`
5. Update Jinja2 templates to display the field
6. Add tests in `test_models.py`

### Adding a new CLI command

1. Add command function with `@app.command()` decorator in `cli.py`
2. Use `typer.Argument()` and `typer.Option()` annotations
3. Add tests in `test_cli.py`

### Adding a new report format

1. Create new generator in `generators/` directory
2. Export from `generators/__init__.py`
3. Add format option handling in `cli.py:_generate_reports()`
4. Add template if needed in `templates/`
5. Add tests in `test_generators.py`

## Notes for Development

- **Package layout**: Flat layout (gh_monitor/ at root, not src/gh_monitor/)
- **Entry point**: `gh-monitor` command defined in `pyproject.toml`
- **Verbose mode**: Use `-v` flag to see full tracebacks on errors
- **Progress tracking**: CLI uses Rich progress bars during collection/sync
- **Error handling**: GitHubCLIError exception for gh command failures
- **Sync safety**: Dirty repos are never modified, always skipped

## Toolbox (aesop)

Every tool teaches itself: run `uv run <tool> guide` before guessing at flags.

**On every commit** — `madoqua` is the single pre-commit hook (`hooks/pre-commit`,
`core.hooksPath=hooks`). It acts only on staged `.py` files: fix phase `ruff check --fix`
+ `ruff format` (re-staged), then in parallel `ruff check`, `ty check`, `biston scan
--focus-args` (clone pairs touching staged files), `zorilla check` (test smells in staged
files) and `gerenuk run -- -q` (only the tests the diff can reach, whole suite when unsure;
diffs the working tree against `origin/main`). Typical run: ~2 s, gerenuk dominates.
`uv run madoqua stats` shows timings from `.git/hook-timings.jsonl`. Note: `ty check` and
`zorilla check` have pre-existing findings (51 ty diagnostics in `tests/`, mostly
`tests/test_models.py`; 14 zorilla ZR004/ZR005
findings in `tests/`) — commits staging those files will be blocked until they are
resolved.

**Fresh clone:** `uv sync && uv run madoqua install` once (`core.hooksPath` is local
git config, not committed).

**On demand, instead of grep** — use `uv run tyf` for symbol definitions and references,
never grep: `uv run tyf find <name>`, `uv run tyf refs <name>`, `uv run tyf show <name>`,
`uv run tyf calls --in <name>`. `uv run gerenuk audit <file>` lists symbols nothing
references. `uv run gerenuk impacted-tests` shows which tests the current diff reaches.

**Periodic audits, never in the hook or CI:**
- `uv run pycoati . --format pretty` — scores every test for suspicion (mock overuse,
  weak asserts) and prints a ranked list; run before a test cleanup session. Needs
  pytest-cov installed or coverage is silently null.
- `uv run biston scan .` / `uv run zorilla check .` — full-tree clone / test-smell scans.

**Refresh the toolbox:**

```
uv lock --refresh --upgrade-package madoqua --upgrade-package gerenuk --upgrade-package biston --upgrade-package zorilla --upgrade-package pycoati --upgrade-package ty-find && uv sync
```

(`--refresh` matters: without it uv may serve a cached index and miss a fresh release.)
