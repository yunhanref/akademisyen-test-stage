"""Dış yapay zekâ servisi. Metin yalnızca kullanıcı onaylayınca gönderilir."""

from .gemini import PROVIDER, AiUnavailable, GeminiClient

__all__ = ["PROVIDER", "AiUnavailable", "GeminiClient"]
