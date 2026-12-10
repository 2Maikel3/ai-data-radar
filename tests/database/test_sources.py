from uuid import uuid4

import pytest

from database.repositories.source_repository import SourceRepository


def test_create_source(db_session):
    repository = SourceRepository(db_session)

    source = repository.create(
        name="arXiv",
        source_type="research",
        connector_type="arxiv",
        base_url="https://export.arxiv.org/api/query",
    )

    assert source.id is not None
    assert source.name == "arXiv"
    assert source.enabled is True
    assert source.created_at is not None


def test_get_source_by_id(db_session):
    repository = SourceRepository(db_session)

    created = repository.create(
        name="GitHub Releases",
        source_type="release",
        connector_type="github",
    )

    retrieved = repository.get_by_id(created.id)

    assert retrieved is not None
    assert retrieved.name == "GitHub Releases"


def test_list_sources_with_enabled_filter(db_session):
    repository = SourceRepository(db_session)

    repository.create(
        name="arXiv",
        source_type="research",
        connector_type="arxiv",
        enabled=True,
    )

    repository.create(
        name="GitHub",
        source_type="release",
        connector_type="github",
        enabled=False,
    )

    enabled_sources = repository.list_sources(enabled=True)
    disabled_sources = repository.list_sources(enabled=False)

    assert len(enabled_sources) == 1
    assert len(disabled_sources) == 1
    assert enabled_sources[0].name == "arXiv"


def test_list_sources_pagination(db_session):
    repository = SourceRepository(db_session)

    for name in ["arXiv", "GitHub", "Hugging Face"]:
        repository.create(
            name=name,
            source_type="research",
            connector_type="test",
        )

    first_page = repository.list_sources(limit=2)
    second_page = repository.list_sources(limit=2, offset=2)

    assert len(first_page) == 2
    assert len(second_page) == 1
    assert first_page[0].name == "GitHub"
    assert first_page[1].name == "Hugging Face"
    assert second_page[0].name == "arXiv"


@pytest.mark.parametrize(
    ("limit", "offset"),
    [
        (0, 0),
        (-1, 0),
        (10, -1),
    ],
)
def test_list_sources_rejects_invalid_pagination(
    db_session,
    limit,
    offset,
):
    repository = SourceRepository(db_session)

    with pytest.raises(ValueError):
        repository.list_sources(limit=limit, offset=offset)


def test_update_source(db_session):
    repository = SourceRepository(db_session)

    source = repository.create(
        name="Hugging Face",
        source_type="model",
        connector_type="huggingface",
    )

    updated = repository.update(
        source.id,
        configuration={"limit": 50},
        polling_interval=3600,
    )

    assert updated is not None
    assert updated.configuration == {"limit": 50}
    assert updated.polling_interval == 3600


def test_update_refreshes_updated_at(db_session):
    repository = SourceRepository(db_session)

    source = repository.create(
        name="arXiv",
        source_type="research",
        connector_type="arxiv",
    )

    original_updated_at = source.updated_at

    updated = repository.update(source.id, name="arXiv Updated")

    assert updated is not None
    assert updated.updated_at > original_updated_at


def test_disable_source(db_session):
    repository = SourceRepository(db_session)

    source = repository.create(
        name="arXiv",
        source_type="research",
        connector_type="arxiv",
    )

    updated = repository.set_enabled(source.id, False)

    assert updated is not None
    assert updated.enabled is False


def test_get_nonexistent_source(db_session):
    repository = SourceRepository(db_session)

    assert repository.get_by_id(uuid4()) is None


def test_update_rejects_unsupported_fields(db_session):
    repository = SourceRepository(db_session)

    source = repository.create(
        name="arXiv",
        source_type="research",
        connector_type="arxiv",
    )

    with pytest.raises(ValueError):
        repository.update(source.id, id=uuid4())
