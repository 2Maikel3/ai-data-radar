from datetime import UTC, datetime

import httpx
import pytest
from sqlalchemy import func, select

from database.models.category import Category
from database.models.document import Document
from database.models.document_category import DocumentCategory
from database.models.document_source import DocumentSource
from ingestion.connectors.huggingface import (
    HuggingFaceAPIError,
    HuggingFaceClient,
    parse_model,
)
from ingestion.pipeline.huggingface_service import HuggingFaceIngestionService
from intelligence.classification.huggingface_mapping import (
    HF_PIPELINE_TO_TAXONOMY,
    map_pipeline_tag,
)
from intelligence.classification.taxonomy import taxonomy_by_slug


def model_payload(**overrides):
    payload = {
        "id": "acme/tiny-lm",
        "likes": 10,
        "downloads": 100,
        "trendingScore": 5,
        "tags": ["transformers", "safetensors"],
        "pipeline_tag": "text-generation",
        "library_name": "transformers",
        "createdAt": "2026-12-03T02:45:46.000Z",
    }
    payload.update(overrides)
    return payload


def test_parse_model_derives_author_and_keeps_unknowns_null():
    model = parse_model(model_payload(pipeline_tag=None))

    assert model.author == "acme"
    assert model.pipeline_tag is None
    assert model.last_modified is None
    assert model.created_at == datetime(2026, 12, 3, 2, 45, 46, tzinfo=UTC)
    assert "likes" not in model.stable_metadata()
    assert model.observation_metadata()["likes"] == 10


def test_parse_model_requires_id():
    with pytest.raises(HuggingFaceAPIError):
        parse_model({"likes": 1})


def test_pipeline_mapping_targets_existing_slugs():
    known = taxonomy_by_slug()
    for slugs in HF_PIPELINE_TO_TAXONOMY.values():
        assert set(slugs) <= known.keys()
    assert map_pipeline_tag(None) == ()
    assert map_pipeline_tag("unknown-task") == ()


def test_client_requests_trending_models():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json=[model_payload()])

    client = HuggingFaceClient(
        http_client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    models = client.trending_models(limit=5)

    assert [m.model_id for m in models] == ["acme/tiny-lm"]
    assert seen["url"] == (
        "https://huggingface.co/api/models?sort=trendingScore&limit=5"
    )


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, content=b"x"),
        httpx.Response(200, json={}),
    ],
)
def test_client_errors(response):
    client = HuggingFaceClient(
        http_client=httpx.Client(transport=httpx.MockTransport(lambda r: response))
    )
    with pytest.raises(HuggingFaceAPIError):
        client.trending_models()


class FakeClient:
    def __init__(self, models=None, error=None):
        self.models = models or []
        self.error = error

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def trending_models(self, *, limit=30):
        if self.error:
            raise self.error
        return self.models


def run(session, **kwargs):
    return HuggingFaceIngestionService(
        session, client_factory=lambda: FakeClient(**kwargs)
    ).run()


def count(session, model):
    return session.scalar(select(func.count()).select_from(model))


def test_ingestion_creates_and_classifies_models(db_session):
    result = run(db_session, models=[parse_model(model_payload())])

    assert result.status == "completed"
    assert result.items_created == 1
    document = db_session.scalar(select(Document))
    assert document.content_type == "model"
    assert document.canonical_url == "https://huggingface.co/acme/tiny-lm"
    slugs = db_session.scalars(
        select(Category.slug).join(
            DocumentCategory, DocumentCategory.category_id == Category.id
        )
    ).all()
    assert slugs == ["natural-language-processing"]


def test_popularity_changes_only_refresh_observation(db_session):
    run(db_session, models=[parse_model(model_payload())])
    second = run(db_session, models=[parse_model(model_payload(likes=999))])

    assert second.items_skipped == 1
    assert count(db_session, Document) == 1
    observation = db_session.scalar(select(DocumentSource))
    assert observation.source_metadata["likes"] == 999


def test_failure_is_recorded_without_documents(db_session):
    result = run(db_session, error=HuggingFaceAPIError("down"))

    assert result.status == "failed"
    assert result.error_message == "down"
    assert count(db_session, Document) == 0
