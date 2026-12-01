
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.main import app
from app.core.config import Settings
from app.core.dependencies import get_current_user
from app.db.base import get_db
from app.services.llm_service import stream_response


client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Welcome to Docs Copilot API",
        "status": "running",
    }


def test_health_endpoint_healthy():
    mock_db = MagicMock()

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {
            "status": "healthy",
            "database": "connected",
        }
        mock_db.execute.assert_called_once()
    finally:
        app.dependency_overrides.clear()


def test_health_endpoint_unhealthy():
    mock_db = MagicMock()
    mock_db.execute.side_effect = Exception("Database unavailable")

    def override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        response = client.get("/health")

        assert response.status_code == 200
        assert response.json() == {
            "status": "unhealthy",
            "database": "disconnected",
        }
    finally:
        app.dependency_overrides.clear()


def test_auth_me_without_token():
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_auth_me_with_invalid_token():
    response = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401


def test_ingest_files_requires_authentication():
    response = client.post(
        "/api/v1/documents/ingest/files",
        files=[("files", ("notes.txt", b"hello", "text/plain"))],
    )

    assert response.status_code == 401


def test_ingest_files_rejects_more_than_ten_files():
    mock_db = MagicMock()
    mock_user = SimpleNamespace(
        id=uuid4(),
        organization_id=uuid4(),
        email="member@example.com",
        role="member",
    )

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        files = [
            ("files", (f"doc_{i}.txt", b"content", "text/plain"))
            for i in range(11)
        ]
        response = client.post("/api/v1/documents/ingest/files", files=files)

        assert response.status_code == 422
        assert "maximum of 10 files" in response.json()["detail"]
    finally:
        app.dependency_overrides.clear()


def test_ingest_files_handles_partial_success_and_failure():
    org_id = uuid4()
    doc_id = uuid4()
    mock_db = MagicMock()
    mock_user = SimpleNamespace(
        id=uuid4(),
        organization_id=org_id,
        email="member@example.com",
        role="member",
    )

    ingested_doc = SimpleNamespace(
        id=doc_id,
        organization_id=org_id,
        name="notes.txt",
        source_url="file://notes.txt",
        status="embedded",
        chunks=[SimpleNamespace(id=uuid4())],
    )

    async def fake_ingest_uploaded_file(*, filename, data, organization_id, db):
        if filename.endswith(".exe"):
            raise ValueError(
                "Only PDF, TXT, MD, DOCX, CSV, XLSX, and PPTX files are supported."
            )
        return ingested_doc

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        with patch(
            "app.api.v1.endpoints.documents.ingest_uploaded_file",
            new=AsyncMock(side_effect=fake_ingest_uploaded_file),
        ):
            response = client.post(
                "/api/v1/documents/ingest/files",
                files=[
                    ("files", ("notes.txt", b"Hello docs", "text/plain")),
                    ("files", ("bad.exe", b"MZ", "application/octet-stream")),
                ],
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["total_files"] == 2
        assert payload["successful"] == 1
        assert payload["failed"] == 1
        assert len(payload["documents"]) == 1
        assert payload["documents"][0]["name"] == "notes.txt"
        assert payload["documents"][0]["source_url"] == "file://notes.txt"
        assert payload["documents"][0]["chunk_count"] == 1
        assert payload["failures"] == [
            {
                "filename": "bad.exe",
                "error": "Only PDF, TXT, MD, DOCX, CSV, XLSX, and PPTX files are supported.",
            }
        ]
        mock_db.rollback.assert_called_once()
    finally:
        app.dependency_overrides.clear()


def test_ingest_text_document_returns_created_document():
    org_id = uuid4()
    doc_id = uuid4()
    mock_db = MagicMock()
    mock_user = SimpleNamespace(
        id=uuid4(),
        organization_id=org_id,
        email="member@example.com",
        role="member",
    )

    ingested_doc = SimpleNamespace(
        id=doc_id,
        organization_id=org_id,
        name="Meeting Notes",
        source_url=None,
        status="embedded",
        chunks=[SimpleNamespace(id=uuid4()), SimpleNamespace(id=uuid4())],
    )

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        with patch(
            "app.api.v1.endpoints.documents.ingest_pasted_text",
            new=AsyncMock(return_value=ingested_doc),
        ):
            response = client.post(
                "/api/v1/documents/ingest/text",
                json={
                    "title": "Meeting Notes",
                    "content": "Discussed Q4 deployment milestones.",
                },
            )

        assert response.status_code == 201
        assert response.json() == {
            "id": str(doc_id),
            "organization_id": str(org_id),
            "name": "Meeting Notes",
            "source_url": None,
            "status": "embedded",
            "chunk_count": 2,
        }
    finally:
        app.dependency_overrides.clear()


def test_ingest_text_document_rejects_blank_fields():
    mock_db = MagicMock()
    mock_user = SimpleNamespace(
        id=uuid4(),
        organization_id=uuid4(),
        email="member@example.com",
        role="member",
    )

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        response = client.post(
            "/api/v1/documents/ingest/text",
            json={"title": "   ", "content": "Some body"},
        )

        assert response.status_code == 422
        assert "title" in response.json()["detail"].lower()
    finally:
        app.dependency_overrides.clear()


def test_auth_me_returns_user_role():
    user_id = uuid4()
    org_id = uuid4()
    mock_user = SimpleNamespace(
        id=user_id,
        organization_id=org_id,
        email="admin@example.com",
        role="admin",
    )
    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        response = client.get("/api/v1/auth/me")
        assert response.status_code == 200
        assert response.json() == {
            "id": str(user_id),
            "email": "admin@example.com",
            "organization_id": str(org_id),
            "role": "admin",
        }
    finally:
        app.dependency_overrides.clear()


def test_list_invitations_requires_admin():
    mock_db = MagicMock()
    mock_member = SimpleNamespace(
        id=uuid4(),
        organization_id=uuid4(),
        email="member@example.com",
        role="member",
    )
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_member

    try:
        response = client.get("/api/v1/invitations")
        assert response.status_code == 403
    finally:
        app.dependency_overrides.clear()


def test_list_invitations_returns_org_invites():
    org_id = uuid4()
    invite_id = uuid4()
    now = datetime.now(timezone.utc)
    mock_admin = SimpleNamespace(
        id=uuid4(),
        organization_id=org_id,
        email="admin@example.com",
        role="admin",
    )
    mock_db = MagicMock()
    mock_db.scalars.return_value.all.return_value = [
        SimpleNamespace(
            id=invite_id,
            organization_id=org_id,
            email="invitee@example.com",
            expires_at=now + timedelta(days=2),
            accepted_at=None,
            created_at=now,
        )
    ]

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_admin

    try:
        response = client.get("/api/v1/invitations")
        assert response.status_code == 200
        payload = response.json()
        assert len(payload) == 1
        assert payload[0]["id"] == str(invite_id)
        assert payload[0]["email"] == "invitee@example.com"
        assert payload[0]["accepted_at"] is None
    finally:
        app.dependency_overrides.clear()


def test_send_message_stream_emits_sse_events_and_persists_messages():
    import json

    org_id = uuid4()
    user_id = uuid4()
    conversation_id = uuid4()
    chunk_id = uuid4()
    doc_id = uuid4()
    now = datetime.now(timezone.utc)

    mock_user = SimpleNamespace(
        id=user_id,
        organization_id=org_id,
        email="member@example.com",
        role="member",
    )

    mock_db = MagicMock()
    mock_db.scalar.return_value = SimpleNamespace(
        id=conversation_id,
        organization_id=org_id,
        user_id=user_id,
    )
    mock_db.scalars.return_value.all.return_value = []

    def fake_refresh(obj):
        if getattr(obj, "id", None) is None:
            obj.id = uuid4()
        if getattr(obj, "created_at", None) is None:
            obj.created_at = now

    mock_db.refresh.side_effect = fake_refresh

    sources = [
        {
            "document_id": doc_id,
            "document_name": "guide.md",
            "chunk_id": chunk_id,
            "chunk_index": 0,
            "similarity_score": 0.91,
            "rerank_score": 4.2,
        }
    ]

    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    try:
        with (
            patch(
                "app.api.v1.endpoints.messages.prepare_rag_context",
                return_value=("Prompt text", sources),
            ),
            patch(
                "app.api.v1.endpoints.messages.stream_response",
                return_value=iter(["Hello ", "world!"]),
            ),
        ):
            response = client.post(
                f"/api/v1/conversations/{conversation_id}/messages/stream",
                json={"content": "Say hello"},
            )

        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")

        events = []
        for block in response.text.strip().split("\n\n"):
            event_name = None
            data_line = None
            for line in block.splitlines():
                if line.startswith("event:"):
                    event_name = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data_line = line.split(":", 1)[1].strip()
            if event_name and data_line:
                events.append((event_name, json.loads(data_line)))

        assert [name for name, _ in events] == [
            "user_message",
            "sources",
            "token",
            "token",
            "done",
        ]
        assert events[0][1]["user_message"]["content"] == "Say hello"
        assert events[2][1]["token"] == "Hello "
        assert events[3][1]["token"] == "world!"
        assert events[4][1]["assistant_message"]["content"] == "Hello world!"
        assert len(events[4][1]["sources"]) == 1
        assert mock_db.add.call_count == 2
        assert mock_db.commit.call_count == 2
    finally:
        app.dependency_overrides.clear()


def test_stream_response_falls_back_on_primary_failure():
    failing_primary = MagicMock()
    failing_primary.stream.side_effect = RuntimeError("rate limit")

    working_fallback = MagicMock()
    working_fallback.stream.return_value = iter(
        [
            SimpleNamespace(content="Fallback "),
            SimpleNamespace(content="answer"),
        ]
    )

    with (
        patch("app.services.llm_service.get_primary_model", return_value=failing_primary),
        patch("app.services.llm_service.get_fallback_model", return_value=working_fallback),
    ):
        tokens = list(stream_response("Test prompt"))

    assert tokens == ["Fallback ", "answer"]


def test_settings_normalizes_postgres_url_and_parses_cors_origins():
    test_settings = Settings(
        _env_file=None,
        DATABASE_URL="postgres://user:pass@db.render.com:5432/app",
        CORS_ORIGINS="https://web.onrender.com/, http://localhost:5173 ",
        GROQ_API_KEY="test-key",
        JWT_SECRET_KEY="x" * 32,
    )

    assert test_settings.DATABASE_URL == "postgresql://user:pass@db.render.com:5432/app"
    assert test_settings.cors_origins_list == [
        "https://web.onrender.com",
        "http://localhost:5173",
    ]
