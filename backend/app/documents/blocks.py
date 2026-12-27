"""Word ve PDF okuyucularının ortak çıktısı."""

from dataclasses import dataclass, field


class UnreadableDocument(Exception):
    """Belge okunamadı. Mesaj kullanıcıya olduğu gibi gösterilir."""


@dataclass
class Block:
    """Paragraf, başlık veya tablo satırı."""

    text: str
    # Başlıksa 1 veya üstü, değilse None
    heading_level: int | None = None
    page: int | None = None
    # İçindekiler listesindeki satırlar başlık sayılmaz.
    in_toc: bool = False


@dataclass
class ParsedFile:
    blocks: list[Block]
    title: str | None = None
    page_count: int | None = None
    # Kullanıcının bilmesi gereken eksikler, örneğin alınmayan dipnotlar
    warnings: list[str] = field(default_factory=list)
