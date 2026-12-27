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
  sections: Section[];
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

export const setConsent = (id: number, external_ai_consent: boolean) =>
  request<DocumentDetail>(`/documents/${id}`, "PATCH", { external_ai_consent });

/** `role` boşsa türü, `level` boşsa düzeyi sunucu başlıktan çıkarır. */
export const addSection = (
  id: number,
  section: { start: number; role?: string | null; level?: number },
) => request<DocumentDetail>(`/documents/${id}/sections`, "POST", section);

export const setSectionRole = (id: number, start: number, role: string | null) =>
  request<DocumentDetail>(`/documents/${id}/sections/${start}`, "PATCH", { role });

export const removeSection = (id: number, start: number) =>
  request<DocumentDetail>(`/documents/${id}/sections/${start}`, "DELETE");
