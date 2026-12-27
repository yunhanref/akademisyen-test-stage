"""Uygulamanın durumunu ve kullanılabilir özellikleri bildirir."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_session

router = APIRouter(tags=["sistem"])


class SystemStatus(BaseModel):
    app_name: str
    # Anahtarın kendisi hiçbir zaman gönderilmez, yalnızca tanımlı olup olmadığı bildirilir.
    ai_configured: bool
    openalex_key_configured: bool


@router.get("/status")
def read_status(
    request: Request, session: Annotated[Session, Depends(get_session)]
) -> SystemStatus:
    session.execute(text("SELECT 1"))
    settings = request.app.state.settings
    return SystemStatus(
        app_name=settings.app_name,
        ai_configured=bool(settings.anthropic_api_key.get_secret_value()),
        openalex_key_configured=bool(settings.openalex_api_key.get_secret_value()),
    )
