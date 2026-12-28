import type { Rule, RuleInput, RuleParams, RuleType } from "./api/client";
import { ROLE_LABELS } from "./text";

type Options = [value: string, label: string][];

/** Formda bir kural değeri. `key`, sunucudaki parametre adıdır. */
export type Field = { key: string; label: string; hint?: string } & (
  | { kind: "number" | "text" | "long" | "check" }
  | { kind: "select"; options: Options }
  | { kind: "checks"; options: Options }
  | { kind: "sections"; ordered: boolean }
);

export type FieldValue = string | boolean | string[];

interface RuleKind {
  label: string;
  help: string;
  fields: Field[];
  /** Kuralın uygulanabileceği bölümler; yoksa kural bütün belge içindir. */
  scopes?: Options;
}

const ROLES = Object.entries(ROLE_LABELS);
const WHOLE: Options = [["", "Bütün belge"], ...ROLES];
const LIMITS: Field[] = [
  { key: "min", label: "En az", kind: "number", hint: "Sınır yoksa boş bırakın" },
  { key: "max", label: "En fazla", kind: "number", hint: "Sınır yoksa boş bırakın" },
];
const ALIGNMENTS: Options = [
  ["", "Denetlenmesin"],
  ["justify", "İki yana yaslı"],
  ["left", "Sola yaslı"],
  ["center", "Ortalı"],
  ["right", "Sağa yaslı"],
];

export const RULE_KINDS: Record<RuleType, RuleKind> = {
  word_count: {
    label: "Kelime sayısı",
    help: "Bir bölümün veya bütün belgenin uzunluğunu ölçer.",
    fields: LIMITS,
    scopes: WHOLE,
  },
  item_count: {
    label: "Anahtar kelime veya kaynak sayısı",
    help: "Anahtar kelimeleri veya kaynakçadaki kayıtları sayar.",
    fields: LIMITS,
    scopes: ROLES.filter(([role]) => ["keywords", "keywords_en", "references"].includes(role)),
  },
  required_sections: {
    label: "Zorunlu bölümler",
    help: "Listedeki her bölümün belgede bulunup bulunmadığına bakar.",
    fields: [{ key: "sections", label: "Zorunlu bölümler", kind: "sections", ordered: false }],
  },
  section_order: {
    label: "Bölüm sırası",
    help: "Belgede bulunan bölümlerin bu sırada olup olmadığına bakar.",
    fields: [{ key: "sections", label: "Doğru sıra", kind: "sections", ordered: true }],
  },
  heading_format: {
    label: "Başlık yazımı",
    help: "Başlıkların büyük harf, numara ve noktalama düzenine bakar.",
    fields: [
      {
        key: "level",
        label: "Başlık düzeyi",
        kind: "select",
        options: [
          ["1", "1. düzey (Giriş)"],
          ["2", "2. düzey (1.1.)"],
          ["3", "3. düzey (1.1.1.)"],
        ],
      },
      {
        key: "case",
        label: "Harf düzeni",
        kind: "select",
        options: [
          ["", "Denetlenmesin"],
          ["upper", "TÜMÜ BÜYÜK HARF"],
          ["title", "Her Kelimenin İlk Harfi Büyük"],
          ["sentence", "Yalnızca ilk harf büyük"],
        ],
      },
      { key: "numbered", label: "Başlık numaralı olmalı", kind: "check" },
      { key: "no_final_punctuation", label: "Sonunda noktalama olmamalı", kind: "check" },
    ],
  },
  citation_style: {
    label: "Atıf biçimi",
    help: "Metin içindeki atıfların istenen biçimde olup olmadığına bakar.",
    fields: [
      {
        key: "style",
        label: "İstenen biçim",
        kind: "select",
        options: [
          ["apa", "APA: (Kaya, 2020)"],
          ["ieee", "IEEE: [1]"],
        ],
      },
    ],
  },
  reference_fields: {
    label: "Kaynakta zorunlu bilgi",
    help: "Kaynakça kayıtlarında seçtiğiniz bilgilerin bulunup bulunmadığına bakar.",
    fields: [
      {
        key: "reference_type",
        label: "Hangi kaynaklarda?",
        kind: "select",
        options: [
          ["", "Bütün kaynaklar"],
          ["article-journal", "Dergi makaleleri"],
          ["book", "Kitaplar"],
          ["chapter", "Kitap bölümleri"],
          ["paper-conference", "Bildiriler"],
          ["thesis", "Tezler"],
          ["webpage", "Web sayfaları"],
        ],
      },
      {
        key: "fields",
        label: "Zorunlu bilgiler",
        kind: "checks",
        options: [
          ["author", "Yazar"],
          ["title", "Başlık"],
          ["issued", "Yıl"],
          ["container-title", "Dergi veya kitap adı"],
          ["volume", "Cilt"],
          ["page", "Sayfa veya makale numarası"],
          ["publisher", "Yayınevi veya kurum"],
          ["DOI", "DOI"],
        ],
      },
    ],
  },
  text_pattern: {
    label: "Yasak veya zorunlu ifade",
    help: "Bir sözün metinde geçip geçmediğine bakar. Büyük küçük harf fark etmez.",
    fields: [
      { key: "pattern", label: "İfade", kind: "text" },
      {
        key: "mode",
        label: "Koşul",
        kind: "select",
        options: [
          ["forbidden", "Geçmemeli"],
          ["required", "Geçmeli"],
        ],
      },
      { key: "is_regex", label: "Düzenli ifade (regex) olarak ara", kind: "check" },
    ],
    scopes: WHOLE,
  },
  paragraph_format: {
    label: "Yazı biçimi (yalnızca Word)",
    help: "Yazı tipi, punto, satır aralığı ve hizalamayı ölçer. Boş bırakılanlar denetlenmez.",
    fields: [
      {
        key: "target",
        label: "Nerede?",
        kind: "select",
        options: [
          ["body", "Ana metin"],
          ["title", "Belgenin adı"],
          ["heading1", "1. düzey başlıklar"],
          ["heading2", "2. düzey başlıklar"],
          ["heading3", "3. düzey başlıklar"],
        ],
      },
      { key: "font", label: "Yazı tipi", kind: "text", hint: "Örneğin Times New Roman" },
      { key: "size", label: "Punto", kind: "number" },
      { key: "line_spacing", label: "Satır aralığı", kind: "number", hint: "Örneğin 1,5" },
      { key: "alignment", label: "Hizalama", kind: "select", options: ALIGNMENTS },
      {
        key: "bold",
        label: "Kalınlık",
        kind: "select",
        options: [
          ["", "Denetlenmesin"],
          ["true", "Kalın"],
          ["false", "Kalın değil"],
        ],
      },
    ],
    scopes: [["", "Bütün ana metin"], ...ROLES],
  },
  page_margins: {
    label: "Kenar boşlukları (yalnızca Word)",
    help: "Sayfa kenar boşluklarını santimetre olarak ölçer. Boş bırakılanlar denetlenmez.",
    fields: [
      { key: "left", label: "Sol (cm)", kind: "number" },
      { key: "right", label: "Sağ (cm)", kind: "number" },
      { key: "top", label: "Üst (cm)", kind: "number" },
      { key: "bottom", label: "Alt (cm)", kind: "number" },
    ],
  },
  ai_check: {
    label: "Yapay zekânın değerlendireceği kural",
    help: "Ölçülemeyen kurallar içindir. Yapay zekâya kendiliğinden bir şey gönderilmez; Kurum sekmesinde siz onaylayınca yalnızca seçtiğiniz bölüm gider.",
    fields: [
      {
        key: "instruction",
        label: "Kural",
        kind: "long",
        hint: "Örneğin: Araştırmanın yöntemi de anlatılmalı",
      },
    ],
    scopes: ROLES.filter(([role]) => role !== "front_matter"),
  },
};

export type Values = Record<string, FieldValue>;

export interface Draft extends Omit<RuleInput, "params"> {
  values: Values;
}

const emptyValue = (field: Field): FieldValue => {
  if (field.kind === "check") return false;
  if (field.kind === "checks" || field.kind === "sections") return [];
  return field.kind === "select" ? field.options[0]![0] : "";
};

export function newDraft(rule_type: RuleType): Draft {
  const { fields, scopes } = RULE_KINDS[rule_type];
  return {
    name: "",
    rule_type,
    scope: scopes?.[0]![0] || null,
    severity: "medium",
    source_clause: "",
    is_active: true,
    values: Object.fromEntries(fields.map((field) => [field.key, emptyValue(field)])),
  };
}

const toValue = (field: Field, value: unknown): FieldValue => {
  if (value === undefined || value === null) return emptyValue(field);
  if (Array.isArray(value)) return value.map(String);
  if (field.kind === "check") return value === true;
  return typeof value === "number" ? String(value).replace(".", ",") : String(value);
};

export function draftOf(rule: Rule): Draft {
  const { id: _id, description, params, ...rest } = rule;
  return {
    ...rest,
    // Kendiliğinden konan ad, değer değişince eski kalmasın.
    name: rule.name === description ? "" : rule.name,
    values: Object.fromEntries(
      RULE_KINDS[rule.rule_type].fields.map((field) => [
        field.key,
        toValue(field, params[field.key]),
      ]),
    ),
  };
}

/** Formu sunucunun beklediği kurala çevirir. Sayı okunamazsa açıklamasıyla hata verir. */
export function ruleOf({ values, ...rest }: Draft): RuleInput {
  const params: RuleParams = {};
  for (const field of RULE_KINDS[rest.rule_type].fields) {
    const value = values[field.key]!;
    if (value === "") continue;
    if (field.kind === "number") {
      const number = Number(String(value).trim().replace(",", "."));
      if (Number.isNaN(number)) throw new Error(`“${field.label}” için bir sayı yazın.`);
      params[field.key] = number;
    } else if (field.key === "level") params[field.key] = Number(value);
    else if (field.key === "bold") params[field.key] = value === "true";
    else params[field.key] = value;
  }
  // Bölüm yalnızca ana metin biçiminde seçilir.
  const scoped = rest.rule_type !== "paragraph_format" || values.target === "body";
  return { ...rest, params, scope: scoped ? rest.scope : null };
}
