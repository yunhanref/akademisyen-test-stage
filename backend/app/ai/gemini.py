"""Google Gemini istemcisi.

Hazır istemi ve metni gönderir, yanıtı Pydantic şemasıyla doğrular. Hata iletilerinde anahtar
veya gönderilen metin bulunmaz.
"""

import time
from collections.abc import Callable

import httpx
from pydantic import BaseModel, ValidationError

PROVIDER = "Google Gemini"
_URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
_REVISION = "2026-05-20"
_RETRY_AFTER = 2.0


class AiUnavailable(Exception):
    """Yanıt alınamadı. İletisi kullanıcıya gösterilir."""


class GeminiClient:
    def __init__(
        self,
        key: str,
        model: str,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.model = model
        self._key = key
        self._sleep = sleep
        self._transport = transport

    @property
    def configured(self) -> bool:
        return bool(self._key)

    def ask[Answer: BaseModel](
        self, system: str, text: str, answer: type[Answer], seconds: float = 60
    ) -> Answer:
        if not self._key:
            raise AiUnavailable(
                "Gemini anahtarı tanımlı değil. Anahtarı .env dosyasına ekleyip uygulamayı "
                "yeniden başlatın."
            )
        body = self._send(
            {
                "model": self.model,
                "system_instruction": system,
                "input": text,
                # Yanıt Google'da konuşma kaydı olarak tutulmasın.
                "store": False,
                "generation_config": {"thinking_level": "high"},
                "response_format": {
                    "type": "text",
                    "mime_type": "application/json",
                    "schema": answer.model_json_schema(),
                },
            },
            seconds,
        )
        try:
            if body["status"] != "completed":
                raise AiUnavailable("Gemini yanıtı tamamlayamadı. Yeniden deneyin.")
            parts = [
                part["text"]
                for step in body["steps"]
                if step["type"] == "model_output"
                for part in step["content"]
                if part["type"] == "text"
            ]
            return answer.model_validate_json("".join(parts))
        except (KeyError, TypeError, ValidationError) as error:
            raise AiUnavailable("Gemini'nin yanıtı okunamadı. Yeniden deneyin.") from error

    def _send(self, request: dict, seconds: float) -> dict:
        headers = {"x-goog-api-key": self._key, "Api-Revision": _REVISION}
        with httpx.Client(
            timeout=httpx.Timeout(seconds, connect=10), headers=headers, transport=self._transport
        ) as http:
            try:
                response = http.post(_URL, json=request)
                if response.status_code >= 500:
                    self._sleep(_RETRY_AFTER)
                    response = http.post(_URL, json=request)
            except httpx.TimeoutException as error:
                raise AiUnavailable("Gemini zamanında yanıt vermedi. Yeniden deneyin.") from error
            except httpx.HTTPError as error:
                raise AiUnavailable(
                    "Gemini'ye ulaşılamadı. İnternet bağlantınızı kontrol edin."
                ) from error
        if response.status_code == 429:
            raise AiUnavailable(
                "Gemini'nin ücretsiz kullanım sınırı doldu. Bir dakika sonra yeniden deneyin; "
                "günlük sınır dolduysa yarın yenilenir."
            )
        if response.status_code in (401, 403):
            raise AiUnavailable(
                "Gemini anahtarı kabul edilmedi. Anahtarı ve Google AI Studio'daki proje "
                "durumunu kontrol edin."
            )
        if response.status_code >= 500:
            raise AiUnavailable(
                "Google'ın sunucuları şu an çok yoğun. Yarım dakika sonra yeniden deneyin."
            )
        if response.status_code != 200:
            raise AiUnavailable(
                f"Gemini isteği kabul etmedi (hata {response.status_code}). Anahtarı ve model "
                "adını kontrol edin."
            )
        try:
            return response.json()
        except ValueError as error:
            raise AiUnavailable("Gemini'nin yanıtı okunamadı. Yeniden deneyin.") from error
