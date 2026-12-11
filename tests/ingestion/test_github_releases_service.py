from datetime import UTC, datetime

from sqlalchemy import func, select

from database.models.category import Category
from database.models.document import Document
from database.models.document_category import DocumentCategory
from database.models.document_source import DocumentSource
from database.models.ingestion_run import IngestionRun
from ingestion.connectors.github_releases import GithubAPIError, GithubRelease
from ingestion.pipeline.github_releases_service import GithubReleasesIngestionService
from ingestion.sources.watchlist import WatchedGithubRepo

REPO = WatchedGithubRepo(repo="acme/tool", categories=("data-engineering",))
OTHER = WatchedGithubRepo(repo="acme/broken", categories=())


def make_release(*, tag="v1.0.0", body="Notes", repo="acme/tool"):
    return GithubRelease(
        repo=repo,
        release_id=1,
        tag_name=tag,
        name=None,
        body=body,
        html_url=f"https://github.com/{repo}/releases/tag/{tag}",
        prerelease=False,
        published_at=datetime(2026, 12, 1, tzinfo=UTC),
        created_at=datetime(2026, 12, 1, tzinfo=UTC),
        author_login="octo",
    )


class FakeClient:
    def __init__(self, releases_by_repo):
        self.releases_by_repo = releases_by_repo

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def list_releases(self, repo, *, per_page=10):
        value = self.releases_by_repo[repo]
        if isinstance(value, Exception):
            raise value
        return value


def run(db_session, releases_by_repo, repos=(REPO,)):
    service = GithubReleasesIngestionService(
        db_session, client_factory=lambda: FakeClient(releases_by_repo)
    )
    return service.run(list(repos))


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_creates_release_documents_with_categories(db_session):
    result = run(db_session, {"acme/tool": [make_release()]})

    assert result.status == "completed"
    assert result.items_created == 1
    document = db_session.scalar(select(Document))
    assert document.content_type == "release"
    assert document.title == "acme/tool v1.0.0"
    assert count(db_session, DocumentSource) == 1
    slugs = db_session.scalars(
        select(Category.slug).join(
            DocumentCategory, DocumentCategory.category_id == Category.id
        )
    ).all()
    assert slugs == ["data-engineering"]


def test_replay_is_idempotent(db_session):
    run(db_session, {"acme/tool": [make_release()]})
    second = run(db_session, {"acme/tool": [make_release()]})

    assert second.items_skipped == 1
    assert count(db_session, Document) == 1
    assert count(db_session, DocumentSource) == 1


def test_edited_release_notes_update_document(db_session):
    run(db_session, {"acme/tool": [make_release()]})
    second = run(db_session, {"acme/tool": [make_release(body="Fixed notes")]})

    assert second.items_updated == 1
    assert db_session.scalar(select(Document)).abstract == "Fixed notes"


def test_one_failing_repo_gives_partial_run(db_session):
    result = run(
        db_session,
        {"acme/tool": [make_release()], "acme/broken": GithubAPIError("not found")},
        repos=(REPO, OTHER),
    )

    assert result.status == "partial"
    assert result.items_created == 1
    assert "acme/broken" in result.error_message
    assert db_session.scalar(select(IngestionRun)).status == "partial"


def test_all_repos_failing_persists_nothing(db_session):
    result = run(db_session, {"acme/tool": GithubAPIError("rate limit")})

    assert result.status == "failed"
    assert count(db_session, Document) == 0
    assert db_session.scalar(select(IngestionRun)).status == "failed"
