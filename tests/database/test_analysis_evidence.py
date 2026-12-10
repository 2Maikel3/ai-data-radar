from uuid import uuid4

from database.repositories.ai_analysis_repository import AIAnalysisRepository
from database.repositories.analysis_evidence_repository import (
    AnalysisEvidenceRepository,
)
from database.repositories.document_repository import DocumentRepository


def create_analysis(db_session):
    document = DocumentRepository(db_session).create(
        title="Test document",
        content_type="research",
        status="new",
    )

    return AIAnalysisRepository(db_session).create(
        document_id=document.id,
        analysis_type="summary",
        provider="openai",
        model_name="test-model",
        prompt_version="1.0",
        schema_version="1.0",
        structured_output={"summary": "Test"},
    )


def test_create_analysis_evidence(db_session):
    analysis = create_analysis(db_session)
    repository = AnalysisEvidenceRepository(db_session)

    evidence = repository.create(
        analysis_id=analysis.id,
        claim_path="summary.main_claim",
        source_reference="https://example.com/paper",
        evidence_type="direct_quote",
        excerpt="Supporting evidence",
        page_number=3,
    )

    assert evidence.id is not None
    assert evidence.analysis_id == analysis.id
    assert evidence.claim_path == "summary.main_claim"
    assert evidence.page_number == 3


def test_list_evidence_by_analysis(db_session):
    analysis = create_analysis(db_session)
    repository = AnalysisEvidenceRepository(db_session)

    repository.create(
        analysis_id=analysis.id,
        claim_path="summary.claim_1",
        source_reference="https://example.com/1",
        evidence_type="citation",
    )
    repository.create(
        analysis_id=analysis.id,
        claim_path="summary.claim_2",
        source_reference="https://example.com/2",
        evidence_type="citation",
    )

    evidence = repository.list_by_analysis(analysis.id)

    assert len(evidence) == 2
    assert evidence[0].claim_path == "summary.claim_1"


def test_get_nonexistent_evidence(db_session):
    repository = AnalysisEvidenceRepository(db_session)

    assert repository.get_by_id(uuid4()) is None
