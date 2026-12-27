from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.sources import SourceClient


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    # Geliştiricinin .env dosyası ve gerçek veritabanı testleri etkilemez.
    settings = Settings(
        _env_file=None,
        app_name="Test",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        anthropic_api_key="",
        openalex_api_key="",
    )
    app = create_app(settings)
    # Testler internete çıkmaz; kaynak yanıtı gereken test kendi istemcisini koyar.
    app.state.make_source_client = lambda: SourceClient(
        transport=httpx.MockTransport(_offline), sleep=lambda _: None
    )
    return app


def _offline(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("Testte internet yok", request=request)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def session(client: TestClient) -> Iterator[Session]:
    with Session(client.app.state.engine) as db_session:
        yield db_session
