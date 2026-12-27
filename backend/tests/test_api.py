from pydantic import SecretStr

from app.models import Document


def test_status_reports_missing_keys(client):
    response = client.get("/api/status")
    assert response.status_code == 200
    assert response.json() == {
        "app_name": "Test",
        "ai_configured": False,
        "openalex_key_configured": False,
    }


def test_status_never_returns_the_key(client):
    client.app.state.settings.anthropic_api_key = SecretStr("gizli-deger")
    response = client.get("/api/status")
    assert response.json()["ai_configured"] is True
    assert "gizli-deger" not in response.text


def test_documents_are_read_from_database(client, session):
    assert client.get("/api/documents").json() == []
    session.add(Document(title="Çalışma Özeti", filename="ç.docx", media_type="x"))
    session.commit()
    assert [d["title"] for d in client.get("/api/documents").json()] == ["Çalışma Özeti"]
