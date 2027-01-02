"""Generator for the HTML page listing all issues of the owner."""

from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

from ..models import OwnerIssue


def generate_issues_page(
    open_issues: list[OwnerIssue],
    closed_issues: list[OwnerIssue],
    generated_at: datetime,
    output_path: Path,
) -> None:
    """Generate the page with two lists: open and closed issues across all repositories."""
    template_dir = Path(__file__).parent.parent / "templates"
    env = Environment(loader=FileSystemLoader(str(template_dir)), autoescape=True)

    html = env.get_template("issues.html").render(
        timestamp=generated_at.strftime("%Y-%m-%d %H:%M:%S %Z"),
        open_issues=open_issues,
        closed_issues=closed_issues,
    )

    output_path.write_text(html, encoding="utf-8")
