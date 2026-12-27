import type { Section, TextRange } from "./api/client";

export const ROLE_LABELS: Record<string, string> = {
  front_matter: "Başlık ve kapak",
  abstract: "Özet",
  abstract_en: "İngilizce özet",
  keywords: "Anahtar kelimeler",
  keywords_en: "İngilizce anahtar kelimeler",
  toc: "İçindekiler",
  introduction: "Giriş",
  literature: "Literatür",
  method: "Yöntem",
  results: "Bulgular",
  discussion: "Tartışma",
  conclusion: "Sonuç",
  acknowledgements: "Teşekkür / Ön söz",
  references: "Kaynakça",
  appendix: "Ekler",
};

/**
 * Sunucu konumları Unicode karakteriyle, JavaScript ise UTF-16 birimiyle sayar. Emoji veya
 * matematik simgesi içeren metinde ikisi kayar.
 */
export function makeSlicer(text: string): (range: TextRange) => string {
  if (!/[\ud800-\udbff]/.test(text)) return ({ start, end }) => text.slice(start, end);
  const characters = Array.from(text);
  return ({ start, end }) => characters.slice(start, end).join("");
}

export const sectionName = (section: Section) =>
  section.heading ?? ROLE_LABELS[section.role ?? ""] ?? "Başlıksız bölüm";
