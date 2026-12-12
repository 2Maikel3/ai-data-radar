from datetime import UTC, datetime, timedelta

from database.repositories.document_repository import DocumentRepository
from jobs.reports.daily_digest import generate_digest


def test_generate_digest_writes_markdown_file(db_session, tmp_path):
    now = datetime(2026, 12, 12, 12, 0, tzinfo=UTC)
    document = DocumentRepository(db_session).create(
        title="paper",
        content_type="research",
        status="active",
        abstract="Some text about a method.",
    )
    document.discovered_at = now - timedelta(hours=1)
    db_session.flush()

    digest, path = generate_digest(db_session, None, output_dir=tmp_path, now=now)

    assert path == tmp_path / f"{digest.day.isoformat()}.md"
    content = path.read_text(encoding="utf-8")
    assert "# Radar de IA y datos" in content
    assert "paper" in content
