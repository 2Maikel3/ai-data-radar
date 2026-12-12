import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from database.repositories.document_repository import DocumentRepository
from database.session import get_db


@pytest.fixture
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def add(session, title="paper"):
    return DocumentRepository(session).create(
        title=title, content_type="research", status="active", abstract="text"
    )


def test_save_change_status_and_remove(client, db_session):
    doc = add(db_session)

    saved = client.put(f"/api/documents/{doc.id}/library", json={"status": "to_review"})
    assert saved.json()["library"]["status"] == "to_review"

    changed = client.put(f"/api/documents/{doc.id}/library", json={"status": "reading"})
    assert changed.json()["library"]["status"] == "reading"

    removed = client.delete(f"/api/documents/{doc.id}/library")
    assert removed.json()["library"] is None


def test_invalid_status_and_unknown_document(client, db_session):
    doc = add(db_session)
    bad = client.put(f"/api/documents/{doc.id}/library", json={"status": "loved"})
    assert bad.status_code == 422
    missing = client.put(
        "/api/documents/00000000-0000-0000-0000-000000000000/library",
        json={"status": "reading"},
    )
    assert missing.status_code == 404


def test_notes_are_added_listed_newest_first_and_deleted(client, db_session):
    doc = add(db_session)

    client.post(f"/api/documents/{doc.id}/notes", json={"content": "primera"})
    body = client.post(
        f"/api/documents/{doc.id}/notes", json={"content": "segunda"}
    ).json()

    assert [n["content"] for n in body["notes"]] == ["segunda", "primera"]
    note_id = body["notes"][0]["id"]
    assert client.delete(f"/api/notes/{note_id}").status_code == 204
    assert client.delete(f"/api/notes/{note_id}").status_code == 404
    after = client.get(f"/api/documents/{doc.id}").json()
    assert [n["content"] for n in after["notes"]] == ["primera"]


def test_blank_note_is_rejected(client, db_session):
    doc = add(db_session)
    response = client.post(f"/api/documents/{doc.id}/notes", json={"content": "   "})
    assert response.status_code == 422


def test_library_filter_lists_only_saved_documents(client, db_session):
    saved = add(db_session, "saved one")
    add(db_session, "not saved")
    client.put(f"/api/documents/{saved.id}/library", json={"status": "reading"})

    anything = client.get("/api/documents?library=any").json()
    reading = client.get("/api/documents?library=reading").json()
    done = client.get("/api/documents?library=understood").json()

    assert [d["title"] for d in anything["items"]] == ["saved one"]
    assert reading["total"] == 1 and done["total"] == 0
