export interface SystemStatus {
  app_name: string;
  ai_configured: boolean;
  openalex_key_configured: boolean;
}

export interface DocumentSummary {
  id: number;
  title: string;
  filename: string;
  created_at: string;
}

/** Metindeki karakter aralığı. Dilimlemek için `makeSlicer` kullanın. */
export interface TextRange {
  start: number;
  end: number;
}

export interface Section extends TextRange {
  heading: string | null;
  role: string | null;
  level: number;
  word_count: number;
  paragraphs: TextRange[];
  /** Kullanıcının yok saydığı satırlar */
  ignored: TextRange[];
}

export interface DocumentDetail extends DocumentSummary {
  /** Adın metindeki satırı; elle yazıldıysa veya bulunamadıysa boş */
  title_range: TextRange | null;
  title_found: boolean;
  text: string;
  language: string | null;
  page_count: number | null;
  warnings: string[];
  external_ai_consent: boolean;
  text_view: TextView;
  /** Belgenin denetlendiği kurum */
  profile_id: number | null;
  /** Kurumun zorunlu bölümleri: tür veya kurumun yazdığı başlık, belgedeki yeriyle */
  required_sections: { section: string; start: number | null }[];
  sections: Section[];
  audit: Audit;
}

export type VerificationStatus = "verified" | "mismatch" | "not_found" | "unchecked";
export type CitationStyle = "apa" | "ieee";
/** Metnin ekranda gösterildiği biçim. Kayıtlı metin her zaman özgündür. */
export type TextView = "original" | CitationStyle;

interface SourceValue {
  field: string;
  label: string;
  source: string;
}

/** Künyenin veri kaynağındaki kayıtla karşılaştırması; doğrulanmadıysa boş nesnedir. */
export interface VerificationResult {
  note?: string;
  differences?: (SourceValue & { document: string })[];
  /** Belgede eksik, kaynakta var */
  additions?: SourceValue[];
  source?: string | null;
  url?: string | null;
  retracted?: boolean;
  retraction_notice?: string | null;
}

export interface Reference extends TextRange {
  id: number;
  label: string;
  missing: string[];
  cited: number;
  status: VerificationStatus;
  verification: VerificationResult;
}

export interface Finding {
  id: number;
  code: string;
  severity: "high" | "medium" | "low" | "info";
  method: "deterministic" | "data_source" | "ai_interpretation";
  message: string;
  suggestion: string | null;
  evidence: VerificationResult & { scope?: string; records?: string[] };
  start: number | null;
  end: number | null;
}

export interface Audit {
  has_bibliography: boolean;
  citations: (TextRange & { references: number[] })[];
  references: Reference[];
  findings: Finding[];
  verification: {
    status: "pending" | "running" | "completed" | "failed";
    done: number;
    total: number;
    error: string | null;
  } | null;
}

/** `start` ve `end` özgün kaydın yeridir. */
export interface ConvertedReference extends TextRange {
  number: number | null;
  parts: { text: string; italic: boolean }[];
  missing: string[];
  converted: boolean;
}

export interface Conversion {
  style: CitationStyle;
  references: ConvertedReference[];
  citations: (TextRange & { original: string; text: string; converted: boolean })[];
}

/** Sunucunun kullanıcı için yazdığı açıklamayı taşır. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const UNREACHABLE = "Sunucuya ulaşılamıyor. Sunucunun çalıştığından emin olup yeniden deneyin.";

const OUTDATED =
  "Sunucu uygulamanın eski sürümüyle çalışıyor. Uygulamayı kapatıp yeniden başlatın.";

async function request<T>(path: string, method = "GET", body?: FormData | object): Promise<T> {
  const isForm = body instanceof FormData;
  let response: Response;
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers: body && !isForm ? { "Content-Type": "application/json" } : undefined,
      body: isForm ? body : body && JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, UNREACHABLE);
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    // Sunucunun kendi iletileri Türkçedir; bu ileti adresi hiç tanımadığını gösterir.
    if (response.status === 404 && detail === "Not Found") throw new ApiError(404, OUTDATED);
    // Sunucu kapalıyken geliştirme vekili gövdesiz 5xx döndürür.
    const fallback = response.status >= 500 ? UNREACHABLE : "İşlem tamamlanamadı.";
    throw new ApiError(response.status, typeof detail === "string" ? detail : fallback);
  }
  return data as T;
}

export const messageOf = (error: unknown) =>
  error instanceof ApiError ? error.message : "Beklenmeyen bir hata oluştu.";

export const fetchStatus = () => request<SystemStatus>("/status");
export const fetchDocuments = () => request<DocumentSummary[]>("/documents");
export const fetchDocument = (id: number) => request<DocumentDetail>(`/documents/${id}`);
export const deleteDocument = (id: number) => request<void>(`/documents/${id}`, "DELETE");

export const fetchAudit = (id: number) => request<Audit>(`/documents/${id}/audit`);
export const startVerification = (id: number) =>
  request<Audit>(`/documents/${id}/verification`, "POST");
export const fetchConversion = (id: number, style: CitationStyle) =>
  request<Conversion>(`/documents/${id}/conversion?style=${style}`);

export function uploadDocument(file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<DocumentDetail>("/documents", "POST", form);
}

export const setTitle = (id: number, title: string) =>
  request<DocumentDetail>(`/documents/${id}`, "PATCH", { title });

export const ignoreLine = (id: number, start: number) =>
  request<DocumentDetail>(`/documents/${id}/ignored/${start}`, "PUT");

export const restoreLine = (id: number, start: number) =>
  request<DocumentDetail>(`/documents/${id}/ignored/${start}`, "DELETE");

/** Satır metinde kalır; yeni ad seçilene dek dosya adı gösterilir. */
export const clearTitle = (id: number) =>
  request<DocumentDetail>(`/documents/${id}/title`, "DELETE");

export const saveTextView = (id: number, text_view: TextView) =>
  request<DocumentDetail>(`/documents/${id}`, "PATCH", { text_view });

/** `role` boşsa türü, `level` boşsa düzeyi sunucu başlıktan çıkarır. */
export const addSection = (
  id: number,
  section: { start: number; role?: string | null; level?: number },
) => request<DocumentDetail>(`/documents/${id}/sections`, "POST", section);

export const setSectionRole = (id: number, start: number, role: string | null) =>
  request<DocumentDetail>(`/documents/${id}/sections/${start}`, "PATCH", { role });

export const removeSection = (id: number, start: number) =>
  request<DocumentDetail>(`/documents/${id}/sections/${start}`, "DELETE");

// --- Kurum kuralları ---------------------------------------------------------

export type RuleType =
  | "word_count"
  | "item_count"
  | "required_sections"
  | "section_order"
  | "heading_format"
  | "citation_style"
  | "reference_fields"
  | "text_pattern"
  | "paragraph_format"
  | "page_margins"
  | "ai_check";

export type RuleParams = Record<string, unknown>;

export interface RuleInput {
  /** Boşsa kuralın açıklaması ad olur. */
  name: string;
  rule_type: RuleType;
  params: RuleParams;
  scope: string | null;
  severity: Finding["severity"];
  source_clause: string | null;
  is_active: boolean;
}

export interface Rule extends RuleInput {
  id: number;
  description: string;
}

export interface ProfileSummary {
  id: number;
  name: string;
  description: string;
  rule_count: number;
  active_count: number;
}

export interface Profile extends ProfileSummary {
  rules: Rule[];
}

/** Yayımlanmış kılavuzdan hazırlanmış, eklenmeye hazır kurum */
export interface Preset {
  key: string;
  name: string;
  description: string;
  rule_count: number;
}

export type RuleStatus = "passed" | "failed" | "not_checked";

export interface RuleResult {
  rule_id: number | null;
  rule_type: RuleType;
  name: string;
  severity: Finding["severity"];
  source_clause: string | null;
  description: string;
  /** İki kurumun aynı konudaki kurallarını eşleştirir. */
  topic: string;
  status: RuleStatus;
  method: Finding["method"];
  /** Sonuç için kullanıcının yapay zekâya sorması gerekir. */
  needs_ai: boolean;
  message: string;
  details: string[];
  places: TextRange[];
}

export interface RuleReport {
  profile_id: number;
  profile_name: string;
  passed: number;
  failed: number;
  not_checked: number;
  results: RuleResult[];
}

export const fetchProfiles = () => request<ProfileSummary[]>("/profiles");
export const fetchPresets = () => request<Preset[]>("/profile-presets");
export const fetchProfile = (id: number) => request<Profile>(`/profiles/${id}`);
export const createProfile = (profile: { name?: string; copy_of?: number; preset?: string }) =>
  request<Profile>("/profiles", "POST", profile);
export const updateProfile = (id: number, profile: { name: string; description: string }) =>
  request<Profile>(`/profiles/${id}`, "PUT", profile);
export const deleteProfile = (id: number) => request<void>(`/profiles/${id}`, "DELETE");

export const addRule = (profileId: number, rule: RuleInput) =>
  request<Profile>(`/profiles/${profileId}/rules`, "POST", rule);
export const updateRule = (profileId: number, ruleId: number, rule: RuleInput) =>
  request<Profile>(`/profiles/${profileId}/rules/${ruleId}`, "PUT", rule);
export const deleteRule = (profileId: number, ruleId: number) =>
  request<Profile>(`/profiles/${profileId}/rules/${ruleId}`, "DELETE");

export const chooseProfile = (id: number, profile_id: number | null) =>
  request<DocumentDetail>(`/documents/${id}/profile`, "PUT", { profile_id });
export const fetchRuleReport = (id: number, profileId: number) =>
  request<RuleReport>(`/documents/${id}/rule-report?profile_id=${profileId}`);
/** Kuralı kaydetmeden belgede dener. */
export const tryRule = (id: number, rule: RuleInput) =>
  request<RuleResult>(`/documents/${id}/rule-test`, "POST", rule);

/** Onay penceresinde gösterilenler: ne, nereye gidecek. */
export interface AiPreview {
  provider: string;
  model: string;
  configured: boolean;
  section: string;
  instruction: string;
  text: string;
  word_count: number;
  fingerprint: string;
}

/** Dışarı hiçbir şey göndermez. */
export const fetchAiPreview = (id: number, ruleId: number) =>
  request<AiPreview>(`/documents/${id}/ai-rules/${ruleId}`);
/** Pencerede onaylanan metni Gemini'ye gönderir. */
export const sendAiRule = (id: number, ruleId: number, fingerprint: string) =>
  request<DocumentDetail>(`/documents/${id}/ai-rules/${ruleId}`, "POST", { fingerprint });

export type AiTaskKey = "abstract" | "consistency" | "language";

export interface AiTaskItem {
  title: string;
  status: "good" | "problem" | "unclear";
  note: string;
  /** Alıntı metinde bulunamadıysa boştur. */
  place: TextRange | null;
}

export interface AiTask {
  key: AiTaskKey;
  question: string;
  /** Sorunun sorulabileceği metinler. `items` boş değilse yanıtı alınmıştır. */
  options: {
    section: number;
    label: string;
    word_count: number;
    items: AiTaskItem[] | null;
  }[];
}

export const fetchAiTasks = (id: number) => request<AiTask[]>(`/documents/${id}/ai-tasks`);
/** Dışarı hiçbir şey göndermez. */
export const previewAiTask = (id: number, key: AiTaskKey, section: number) =>
  request<AiPreview>(`/documents/${id}/ai-tasks/${key}?section=${section}`);
/** Pencerede onaylanan metni Gemini'ye gönderir. */
export const sendAiTask = (id: number, key: AiTaskKey, section: number, fingerprint: string) =>
  request<AiTask>(`/documents/${id}/ai-tasks/${key}?section=${section}`, "POST", { fingerprint });

/** Henüz yanıtı olmayan tek istek: hazır soru (`task`, `section`) veya kurum kuralı (`rule_id`) */
export interface GeneralItem {
  task: AiTaskKey | null;
  section: number | null;
  rule_id: number | null;
  question: string;
  label: string;
  text: string;
  word_count: number;
  fingerprint: string;
}

/** Dışarı hiçbir şey göndermez. */
export const previewGeneral = (id: number) =>
  request<{ configured: boolean; items: GeneralItem[] }>(`/documents/${id}/ai-general`);

// --- Yazım kılavuzu ----------------------------------------------------------

export interface GuideDraft {
  id: number;
  rule: RuleInput;
  description: string;
  quote: string;
  page: number | null;
  /** Dayanak cümle kılavuzda aynen bulundu */
  found: boolean;
  /** Dayanak cümlede geçmeyen sayılar */
  unsupported: string[];
  /** Kurumda aynı konuda zaten bulunan kural */
  existing: string | null;
  duplicate: boolean;
}

export interface Guide {
  filename: string;
  page_count: number | null;
  word_count: number;
  /** Kural çıkarma henüz yapılmadıysa boştur. */
  drafts: GuideDraft[] | null;
  skipped: number;
}

export const fetchGuide = (profileId: number) =>
  request<Guide | null>(`/profiles/${profileId}/guide`);
export function uploadGuide(profileId: number, file: File) {
  const form = new FormData();
  form.append("file", file);
  return request<Guide>(`/profiles/${profileId}/guide`, "POST", form);
}
export const deleteGuide = (profileId: number) =>
  request<void>(`/profiles/${profileId}/guide`, "DELETE");
/** Dışarı hiçbir şey göndermez. */
export const previewGuide = (profileId: number) =>
  request<AiPreview>(`/profiles/${profileId}/guide/rules`);
/** Pencerede onaylanan kılavuzu Gemini'ye gönderir. Yalnızca taslak üretir. */
export const extractRules = (profileId: number, fingerprint: string) =>
  request<Guide>(`/profiles/${profileId}/guide/rules`, "POST", { fingerprint });
export const acceptDrafts = (profileId: number, drafts: { id: number; rule: RuleInput }[]) =>
  request<{ profile: Profile; guide: Guide }>(`/profiles/${profileId}/guide/accept`, "POST", {
    drafts,
  });
export const rejectDraft = (profileId: number, draftId: number) =>
  request<Guide>(`/profiles/${profileId}/guide/drafts/${draftId}`, "DELETE");
