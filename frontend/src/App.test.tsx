import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Audit, Check, CheckKey, DocumentDetail, Finding, Overview } from "./api/client";
import { App } from "./App";
import { makeSlicer } from "./text";

const status = { app_name: "Deneme", ai_configured: false, openalex_key_configured: false };
const emptyAudit: Audit = {
  has_bibliography: false,
  citations: [],
  references: [],
  findings: [],
  verification: null,
};
const text = "Özet\nKısa bir metin.\nYöntem\nDaha uzun metin.";
const detail: DocumentDetail = {
  id: 1,
  title: "Çalışma",
  title_range: null,
  title_found: true,
  filename: "c.docx",
  created_at: "2026-12-27T10:00:00",
  text,
  language: "tr",
  page_count: null,
  warnings: ["Dipnotlar metne dahil edilmedi."],
  external_ai_consent: false,
  text_view: "original",
  profile_id: null,
  required_sections: [],
  audit: emptyAudit,
  sections: [
    {
      start: 0,
      end: text.length,
      heading: "Özet",
      role: "abstract",
      level: 1,
      word_count: 7,
      paragraphs: [
        { start: 5, end: 20 },
        { start: 21, end: 27 },
        { start: 28, end: text.length },
      ],
      ignored: [],
    },
  ],
};

const CHECKS: CheckKey[] = ["headings", "citations", "references", "rules", "ai", "claims"];
const checkOf = ({ code }: Finding): CheckKey =>
  code.startsWith("rule_") ? "rules" : code.startsWith("heading_") ? "headings" : "citations";

/** Belgenin bulgularını sunucu gibi önem sırasıyla toplar. */
function overviewOf({ audit }: DocumentDetail, states: Partial<Record<CheckKey, Partial<Check>>> = {}): Overview {
  const rank = ["high", "medium", "low", "info"];
  return {
    word_count: 7,
    profile_name: null,
    models: [],
    checks: CHECKS.map((key) => ({ key, status: "done", done: 0, total: 0, note: "", ...states[key] })),
    findings: audit.findings
      .map((item) => ({ ...item, check: checkOf(item) }))
      .sort((a, b) => rank.indexOf(a.severity) - rank.indexOf(b.severity)),
    undecided: [],
    usage: { supported: true, min_words: 300, sections: [] },
  };
}

type Handler = (url: string, init: RequestInit) => Response | undefined;

/** Belirtilmeyen istekler için bir belgeli sunucu gibi davranır. */
function server(handler: Handler = () => undefined, documents: unknown[] = [detail]) {
  const mock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const custom = handler(url, init);
    // Bazı testlerin sunucusu her adrese belgeyi döndürür; panelin sonuçları ondan toplanır.
    if (url.endsWith("/overview")) {
      const body = await custom?.clone().json();
      if (body?.checks || custom?.ok === false) return custom!;
      const shown = handler("/api/documents/1", { method: "GET" }) ?? Response.json(detail);
      return Response.json(overviewOf(await shown.json()));
    }
    if (url.endsWith("/claims/requests") && init.method !== "POST") {
      const body = await custom?.clone().json();
      if (body?.items) return custom!;
      return Response.json({ configured: true, items: [], without_abstract: 0, unchecked: 0 });
    }
    if (custom) return custom;
    if (url === "/api/status") return Response.json(status);
    if (url === "/api/documents") return Response.json(documents);
    return Response.json(detail);
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

beforeEach(() => {
  window.location.hash = "#/belgeler";
  window.scrollTo = vi.fn();
  Element.prototype.scrollIntoView = vi.fn();
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

test("belgeleri listeler", async () => {
  server();
  render(<App />);
  const link = await screen.findByRole("link", { name: /Çalışma/ });
  expect(link.getAttribute("href")).toBe("#/belge/1");
});

test("sunucu kapalıyken hatayı gösterir ve yeniden dener", async () => {
  vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("ağ")));
  render(<App retryDelays={[]} />);
  expect((await screen.findByRole("alert")).textContent).toContain("Sunucuya ulaşılamıyor");

  server(undefined, []);
  fireEvent.click(screen.getByRole("button", { name: "Yeniden dene" }));
  expect(await screen.findByText("Henüz belge yok.")).toBeTruthy();
});

test("sunucu geç açılırsa hata göstermeden bekler", async () => {
  let calls = 0;
  server(() => (calls++ < 2 ? new Response(null, { status: 500 }) : undefined), []);
  render(<App retryDelays={[1]} />);
  expect(await screen.findByText("Henüz belge yok.")).toBeTruthy();
  expect(screen.queryByRole("alert")).toBeNull();
});

test("yüklenemeyen belgenin nedenini gösterir", async () => {
  server((_url, init) =>
    init.method === "POST"
      ? Response.json({ detail: "PDF'te seçilebilir metin yok." }, { status: 422 })
      : undefined,
  );
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Belge seç"), {
    target: { files: [new File(["x"], "t.pdf")] },
  });
  expect((await screen.findByRole("alert")).textContent).toContain("seçilebilir metin yok");
});

const openTab = async (name: string) =>
  fireEvent.click(await screen.findByRole("tab", { name: new RegExp(`^${name}`) }));
const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

test("bölümün türünü değiştirir ve geri alır", async () => {
  window.location.hash = "#/belge/1";
  const mock = server();
  render(<App />);
  await openTab("Belge");
  expect(await screen.findByText("Dipnotlar metne dahil edilmedi.")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Düzenle: Özet" })).toBeNull();
  click("Bölümleri düzenle");
  click("Düzenle: Özet");
  fireEvent.change(screen.getByLabelText(/Türü yanlışsa/), { target: { value: "method" } });
  expect(mock.mock.lastCall?.[1]?.method).toBe("GET");
  click("Kaydet");
  expect(await screen.findByText(/olarak kaydedildi/)).toBeTruthy();
  expect(mock.mock.lastCall?.[1]?.body).toBe('{"role":"method"}');
  click("Geri al");
  expect(await screen.findByText("Değişiklik geri alındı.")).toBeTruthy();
  expect(mock.mock.lastCall?.[1]?.body).toBe('{"role":"abstract"}');
});

test("bulunamayan bölümü metinden seçtirir", async () => {
  window.location.hash = "#/belge/1";
  const mock = server();
  render(<App />);
  await openTab("Belge");
  click("Yöntem bölümünü metinde göster");
  expect(screen.getByRole("heading", { name: "Yöntem başlığı hangi satırda?" })).toBeTruthy();
  // Cümleler başlık adayı değildir.
  expect(screen.getAllByRole("button", { name: /^Bu satır/ })).toHaveLength(1);
  click("Bu satır: Yöntem");
  click("Bölüm başlığı yap");
  expect(await screen.findByText("“Yöntem” bölüm başlığı oldu.")).toBeTruthy();
  const additions = mock.mock.calls.filter(([, init]) => init?.method === "POST");
  expect(additions.map(([, init]) => init?.body)).toEqual(['{"start":21,"role":"method"}']);
  expect(screen.getByRole("button", { name: "Bölümleri düzenle" })).toBeTruthy();
});

test("satırı yok sayar", async () => {
  window.location.hash = "#/belge/1";
  const mock = server();
  render(<App />);
  await openTab("Belge");
  click("Bölümleri düzenle");
  click("Seç: Yöntem");
  click("Bu satırı yok say");
  expect(await screen.findByText("“Yöntem” yok sayılıyor.")).toBeTruthy();
  expect(mock.mock.lastCall?.[0]).toBe("/api/documents/1/ignored/21");
  expect(mock.mock.lastCall?.[1]?.method).toBe("PUT");
});

test("bulunamayan belge adını ister, boş ad kaydetmez", async () => {
  window.location.hash = "#/belge/1";
  const mock = server((url, init) =>
    url === "/api/documents/1" && init.method === "GET"
      ? Response.json({ ...detail, title: "c", title_found: false })
      : undefined,
  );
  render(<App />);
  await openTab("Belge");
  expect(await screen.findByText("Belgenin adı bulunamadı")).toBeTruthy();
  click("Belgenin adını belirt");
  click("Kaydet");
  expect(screen.getByRole("alert").textContent).toBe("Önce bir ad yazın.");
  click("Bu satır: Yöntem");
  click("Kaydet");
  expect(await screen.findByText("Belgenin adı kaydedildi.")).toBeTruthy();
  expect(mock.mock.lastCall?.[1]?.body).toBe('{"title":"Yöntem"}');
});

test("metniyle aynı satırdaki başlığı bölmez", async () => {
  window.location.hash = "#/belge/1";
  const line = "Anahtar Kelimeler: atıf, etik";
  const section = {
    ...detail.sections[0],
    end: line.length,
    heading: "Anahtar Kelimeler",
    role: "keywords",
    paragraphs: [{ start: 19, end: line.length }],
  };
  server((url) =>
    url === "/api/documents/1"
      ? Response.json({ ...detail, text: line, sections: [section] })
      : undefined,
  );
  render(<App />);
  const label = await screen.findByText("Anahtar Kelimeler:");
  expect(label.parentElement?.textContent).toBe(line);
  expect(screen.getAllByText(/atıf, etik/)).toHaveLength(1);
});

test("belgenin adını metinde yinelemez ve başlık adayı yapmaz", async () => {
  window.location.hash = "#/belge/1";
  server((url) =>
    url === "/api/documents/1"
      ? Response.json({ ...detail, title: "Yöntem", title_range: { start: 21, end: 27 } })
      : undefined,
  );
  render(<App />);
  const title = await screen.findByRole("heading", { level: 1, name: "Yöntem" });
  // Üstündeki metin üstünde kalır.
  const above = screen.getByText("Kısa bir metin.");
  expect(above.compareDocumentPosition(title)).toBe(Node.DOCUMENT_POSITION_FOLLOWING);
  await openTab("Belge");
  click("Bölümleri düzenle");
  expect(screen.queryByRole("button", { name: "Seç: Yöntem" })).toBeNull();
});

test("belgeyi yalnızca onaydan sonra siler", async () => {
  window.location.hash = "#/belge/1";
  const mock = server((_url, init) =>
    init.method === "DELETE" ? new Response(null, { status: 204 }) : undefined,
  );
  const deletions = () => mock.mock.calls.filter(([, init]) => init?.method === "DELETE").length;
  render(<App />);
  await openTab("Belge");
  fireEvent.click(await screen.findByRole("button", { name: "Sil" }));
  expect(deletions()).toBe(0);
  fireEvent.click(screen.getByRole("button", { name: "Kalıcı olarak sil" }));
  await waitFor(() => expect(window.location.hash).toBe("#/belgeler"));
  expect(deletions()).toBe(1);
});

test("konumlar emoji ve matematik simgelerinde kaymaz", () => {
  const slice = makeSlicer("😀 𝑥 değeri");
  expect(slice({ start: 4, end: 10 })).toBe("değeri");
});

// --- Bulgular, doğrulama ve dönüşüm ---

const citing = "Bir [1] ve [5].\n[1] Kayıt metni";
const missing: Finding = {
  id: 1,
  code: "citation_not_in_bibliography",
  severity: "high",
  method: "deterministic",
  message: "[5] kaynakçada bulunamadı.",
  suggestion: "Kaynağı ekleyin.",
  evidence: { scope: "Kaynakçadaki 1 kayıt incelendi." },
  start: 11,
  end: 14,
};
const incomplete: Finding = {
  ...missing,
  id: 2,
  code: "reference_incomplete",
  severity: "medium",
  message: "[1] kaydında cilt bulunamadı.",
  evidence: {},
  start: 16,
  end: citing.length,
};
const audit: Audit = {
  has_bibliography: true,
  citations: [{ start: 4, end: 7, references: [1] }],
  references: [
    {
      id: 1,
      label: "[1]",
      start: 16,
      end: citing.length,
      missing: ["cilt"],
      cited: 1,
      status: "unchecked",
      verification: {},
    },
  ],
  findings: [missing, incomplete],
  verification: null,
};
const audited: DocumentDetail = {
  ...detail,
  text: citing,
  audit,
  sections: [
    {
      ...detail.sections[0]!,
      heading: null,
      role: "references",
      end: citing.length,
      paragraphs: [
        { start: 0, end: 15 },
        { start: 16, end: citing.length },
      ],
    },
  ],
};
const openAudited = (handler: Handler = () => undefined, document = audited) => {
  window.location.hash = "#/belge/1";
  const mock = server(
    (url, init) =>
      handler(url, init) ?? (url === "/api/documents/1" ? Response.json(document) : undefined),
  );
  render(<App />);
  return mock;
};

test("bulguyu metinde işaretler, seçilince dayanağını gösterir", async () => {
  openAudited();
  expect(await screen.findByRole("heading", { name: "Önce 1 önemli bulguyu inceleyin" })).toBeTruthy();
  const mark = screen.getByText("[5]");
  expect(mark.tagName).toBe("MARK");
  expect(mark.parentElement?.textContent).toBe("Bir [1] ve [5].");
  fireEvent.keyDown(mark, { key: "Enter" });
  const heading = screen.getByRole("heading", { name: missing.message });
  expect(document.activeElement).toBe(heading);
  expect(screen.getByText("Kaynakçadaki 1 kayıt incelendi.")).toBeTruthy();
  expect(mark.getAttribute("aria-pressed")).toBe("true");
  click("Sonraki bulgu");
  expect(screen.getByRole("heading", { name: incomplete.message })).toBeTruthy();
  click("Bütün bulgular");
  expect(screen.getByRole("heading", { name: "Önce 1 önemli bulguyu inceleyin" })).toBeTruthy();
  await openTab("Belge");
  click("Bölümleri düzenle");
  expect(screen.queryByRole("tablist")).toBeNull();
  expect(document.querySelector("mark")).toBeNull();
});

test("künyeleri yalnızca düğmeyle doğrular ve bitince sonucu gösterir", async () => {
  const run = { status: "running" as const, done: 0, total: 1, error: null };
  const reference = {
    ...audit.references[0]!,
    status: "verified" as const,
    verification: {
      note: "Uyuşuyor.",
      source: "Crossref",
      additions: [{ field: "volume", label: "cilt", source: "19" }],
    },
  };
  const mock = openAudited((url) => {
    if (url.endsWith("/verification")) return Response.json({ ...audit, verification: run });
    if (url.endsWith("/audit"))
      return Response.json({
        ...audit,
        references: [reference],
        verification: { ...run, status: "completed", done: 1 },
      });
    return undefined;
  });
  await openTab("Kaynaklar");
  expect(mock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  click("Künyeleri doğrula");
  expect(await screen.findByText("Künyeler doğrulanıyor…")).toBeTruthy();
  expect(await screen.findByText("Künye uyuşuyor", {}, { timeout: 3000 })).toBeTruthy();
  await openTab("Bulgular");
  fireEvent.click(screen.getByRole("button", { name: /cilt bulunamadı/ }));
  expect(screen.getByText("cilt: 19")).toBeTruthy();
});

test("ulaşılamayan kaynağı hatalı saymaz", async () => {
  openAudited(undefined, {
    ...audited,
    audit: { ...audit, verification: { status: "completed", done: 1, total: 1, error: null } },
  });
  await openTab("Kaynaklar");
  expect(await screen.findByText(/1 kaynak kontrol edilemedi/)).toBeTruthy();
  expect(screen.getByRole("button", { name: "Kontrol edilemeyenleri yeniden dene" })).toBeTruthy();
});

test("stil seçilince ekrandaki metni değiştirir, bulguda özgüne döner", async () => {
  const mock = openAudited((url) =>
    url.includes("/conversion")
      ? Response.json({
          style: "apa",
          references: [
            {
              start: 16,
              end: citing.length,
              number: null,
              parts: [
                { text: "Ak, A. (2020). ", italic: false },
                { text: "Dergi", italic: true },
              ],
              missing: ["cilt"],
              converted: true,
            },
          ],
          citations: [
            { start: 4, end: 7, original: "[1]", text: "(Ak, 2020)", converted: true },
            { start: 11, end: 14, original: "[5]", text: "[5]", converted: false },
          ],
        })
      : undefined,
  );
  await openTab("Stil");
  expect(screen.getByRole("button", { name: "Özgün" }).getAttribute("aria-pressed")).toBe("true");
  expect(mock.mock.calls.some(([url]) => url.includes("/conversion"))).toBe(false);
  click("APA");
  const citation = await screen.findByText("(Ak, 2020)");
  const saved = mock.mock.calls.find(([, init]) => init?.method === "PATCH");
  expect(saved?.[1]?.body).toBe('{"text_view":"apa"}');
  expect(mock.mock.lastCall?.[0]).toBe("/api/documents/1/conversion?style=apa");
  expect(citation.parentElement?.textContent).toBe("Bir (Ak, 2020) ve [5] (dönüştürülmedi).");
  expect(screen.getByText("Dergi").tagName).toBe("EM");
  expect(screen.getByText("Eksik: cilt")).toBeTruthy();
  expect(screen.queryByText("[1] Kayıt metni")).toBeNull();
  expect(document.querySelector("mark")).toBeNull();
  expect(citation.className).toBe("restyled");
  expect(screen.getByText("Dergi").parentElement?.className).toBe("converted");
  expect(document.querySelector(".not-restyled")?.textContent).toContain("[5]");
  expect(document.querySelector(".show-conversion")).toBeTruthy();
  expect(screen.getByText(/1 atıf dönüştürülemedi/)).toBeTruthy();

  await openTab("Bulgular");
  expect(document.querySelector(".show-conversion")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: /5\] kaynakçada bulunamadı/ }));
  expect(screen.queryByText("(Ak, 2020)")).toBeNull();
  expect(screen.getByText("[5]").tagName).toBe("MARK");
  expect(screen.getByText("[1] Kayıt metni")).toBeTruthy();
  click("Bütün bulgular");
  expect(screen.getByText("(Ak, 2020)")).toBeTruthy();
  click("Özgün metne dön");
  expect(mock.mock.lastCall?.[1]?.body).toBe('{"text_view":"original"}');
  expect(document.querySelector("mark")).toBeTruthy();
});

test("hatalı bölüm başlığını kaynakça yokken de işaretler", async () => {
  const wrong: Finding = {
    ...missing,
    code: "heading_misspelled",
    message: "“Özet” başlığı hatalı.",
    start: 0,
    end: 4,
  };
  openAudited(undefined, { ...detail, audit: { ...emptyAudit, findings: [wrong] } });
  expect(await screen.findByRole("heading", { name: "Önce 1 önemli bulguyu inceleyin" })).toBeTruthy();
  expect(screen.getByRole("heading", { name: "Kaynakça denetlenemedi" })).toBeTruthy();
  const mark = screen.getByText("Özet");
  expect(mark.tagName).toBe("MARK");
  fireEvent.click(mark);
  click("Bölümleri düzenle");
  expect(screen.getByRole("heading", { name: "Bölümleri düzenliyorsunuz" })).toBeTruthy();
});

test("ad sanılan satıra doğru görevini verir ve geri alır", async () => {
  const titled = { ...detail, title: "Yöntem", title_range: { start: 21, end: 27 } };
  const mock = openAudited(
    (_url, init) => (init.method !== "GET" ? Response.json(detail) : undefined),
    titled,
  );
  const calls = () =>
    mock.mock.calls
      .filter(([, init]) => init?.method && init.method !== "GET")
      .map(([url, init]) => `${init?.method} ${url.replace("/api/documents/1", "")}`);
  await openTab("Belge");
  click("Bölümleri düzenle");
  click("Düzenle: Yöntem");
  click("Yok say (dergi adı, üst bilgi)");
  expect(await screen.findByText("“Yöntem” yok sayılıyor.")).toBeTruthy();
  expect(calls()).toEqual(["DELETE /title", "PUT /ignored/21"]);
  click("Geri al");
  expect(await screen.findByText("Değişiklik geri alındı.")).toBeTruthy();
  expect(calls().slice(2)).toEqual(["DELETE /ignored/21", "PATCH "]);
});

test("ad sanılan satırı bölüm başlığı yapmayı sürdürür", async () => {
  const titled = { ...detail, title: "Yöntem", title_range: { start: 21, end: 27 } };
  openAudited((_url, init) => (init.method !== "GET" ? Response.json(detail) : undefined), titled);
  await openTab("Belge");
  click("Bölümleri düzenle");
  click("Düzenle: Yöntem");
  click("Bölüm başlığı yap");
  expect(await screen.findByRole("heading", { name: "Bu satır nedir?" })).toBeTruthy();
  expect(screen.getByLabelText("Bölümün türü")).toBeTruthy();
});

test("kaynakça bulunamadıysa bunu söyler ve başlığını sordurur", async () => {
  openAudited(undefined, detail);
  expect(await screen.findByRole("heading", { name: "Kaynakça denetlenemedi" })).toBeTruthy();
  click("Kaynakça başlığını göster");
  expect(screen.getByRole("heading", { name: "Kaynakça başlığı hangi satırda?" })).toBeTruthy();
});

test("sekmeler ok tuşuyla gezilir", async () => {
  openAudited();
  const first = await screen.findByRole("tab", { name: /^Bulgular/ });
  fireEvent.keyDown(first, { key: "ArrowRight" });
  const second = screen.getByRole("tab", { name: "Kaynaklar" });
  expect(second.getAttribute("aria-selected")).toBe("true");
  expect(document.activeElement).toBe(second);
  expect(screen.getByRole("heading", { name: "1 kaynak" })).toBeTruthy();
});

// --- Kurum kuralları ---------------------------------------------------------

const profile = { id: 5, name: "Örnek Enstitü", description: "", rule_count: 1, active_count: 1 };
const preset = { key: "hazir-a", name: "Hazır Kurum", description: "Kılavuzdan.", rule_count: 11 };
const lengthRule = {
  id: 9,
  name: "Özet: en fazla 400 kelime",
  description: "Özet: en fazla 400 kelime",
  rule_type: "word_count",
  params: { max: 400 },
  scope: "abstract",
  severity: "medium",
  source_clause: "s. 9",
  is_active: true,
};
const result = {
  rule_id: 9,
  rule_type: "text_pattern",
  name: "",
  severity: "medium",
  source_clause: "s. 9",
  description: "Belge: “metin” geçmemeli",
  topic: "Belge: “metin” ifadesi",
  status: "failed",
  method: "deterministic",
  needs_ai: false,
  message: "Belge: “metin” 2 yerde geçiyor.",
  details: [],
  places: [
    { start: 14, end: 19 },
    { start: 38, end: 43 },
  ],
};
const report = (id: number, results: object[]) => {
  const count = (status: string) =>
    results.filter((item) => (item as typeof result).status === status).length;
  return {
    profile_id: id,
    profile_name: id === 5 ? "Örnek Enstitü" : "İkinci Kurum",
    passed: count("passed"),
    failed: count("failed"),
    not_checked: count("not_checked"),
    results,
  };
};
const margins = {
  ...result,
  rule_id: 10,
  description: "Kenar boşlukları: sol 4 cm",
  topic: "Kenar boşlukları",
  status: "not_checked",
  message: "PDF'te ölçülemedi.",
  places: [],
};

/** Kurumu seçilebilen, tek belgeli sunucu */
function ruleServer(extra: Handler = () => undefined) {
  let chosen: number | null = null;
  return server((url, init) => {
    const custom = extra(url, init);
    if (custom) return custom;
    if (url === "/api/profile-presets") return Response.json([preset]);
    if (url === "/api/profiles") {
      return init.method === "POST"
        ? Response.json({ ...profile, id: 6, name: preset.name, rules: [] }, { status: 201 })
        : Response.json([profile, { ...profile, id: 7, name: "İkinci Kurum" }]);
    }
    if (url === "/api/profiles/5") return Response.json({ ...profile, rules: [lengthRule] });
    if (url.includes("/rule-report?profile_id=7")) {
      return Response.json(report(7, [{ ...result, status: "passed", message: "Geçmiyor." }]));
    }
    if (url.includes("/rule-report")) {
      return Response.json(report(Number(url.split("=")[1]), [result, margins]));
    }
    if (url.endsWith("/profile")) chosen = JSON.parse(String(init.body)).profile_id;
    if (url === "/api/documents") return undefined;
    return Response.json({
      ...detail,
      profile_id: chosen,
      required_sections: chosen
        ? [
            { section: "abstract", start: 0 },
            { section: "Özgeçmiş", start: null },
          ]
        : [],
      audit: chosen
        ? { ...emptyAudit, findings: [{ ...finding, id: 90, code: "rule_text_pattern" }] }
        : emptyAudit,
    });
  });
}
const finding = {
  severity: "medium",
  method: "deterministic",
  message: "Kural",
  suggestion: null,
  evidence: {},
  start: 14,
  end: 19,
} as const;

test("kurum seçilince uymayan kuralı metinde sırayla gösterir", async () => {
  window.location.hash = "#/belge/1/kurum";
  ruleServer();
  render(<App />);
  await screen.findByRole("option", { name: "Örnek Enstitü" });
  fireEvent.change(screen.getByLabelText(/hangi kuruma göre/), { target: { value: "5" } });

  expect(await screen.findByText("1 uymuyor")).toBeTruthy();
  expect(screen.getByText("PDF'te ölçülemedi.")).toBeTruthy();
  // Bulgular sekmesi bütün denetimleri birlikte sayar.
  expect(screen.getByRole("tab", { name: /^Bulgular ?1$/ })).toBeTruthy();
  expect(screen.getByRole("tab", { name: /^Kurum ?1$/ })).toBeTruthy();

  // Kurallara uymayan yerler düğmeye basmadan işaretlidir.
  const marks = () =>
    [...document.querySelectorAll("mark")].map((item) => [item.textContent, item.className]);
  expect(marks()).toEqual([
    ["metin", ""],
    ["metin", ""],
  ]);
  fireEvent.click(screen.getByRole("button", { name: /^Metinde göster/ }));
  expect(marks()).toEqual([
    ["metin", "selected"],
    ["metin", ""],
  ]);
  fireEvent.click(screen.getByRole("button", { name: /^Sonraki yer/ }));
  expect(marks().map(([, name]) => name)).toEqual(["", "selected"]);

  await openTab("Belge");
  expect(document.querySelector("mark")).toBeNull();
  expect(screen.getByText("Özgeçmiş")).toBeTruthy();
  expect(screen.queryByText("Yöntem", { selector: "li *" })).toBeNull();
});

test("hazır kurum seçilince önce eklenir", async () => {
  window.location.hash = "#/belge/1/kurum";
  const mock = ruleServer();
  render(<App />);
  await screen.findByRole("option", { name: "Hazır Kurum" });
  fireEvent.change(screen.getByLabelText(/hangi kuruma göre/), {
    target: { value: "hazir:hazir-a" },
  });
  expect(await screen.findByText("1 uymuyor")).toBeTruthy();
  const sent = mock.mock.calls.flatMap(([url, init]) => (init?.body ? [[url, init.body]] : []));
  expect(sent).toEqual([
    ["/api/profiles", '{"preset":"hazir-a"}'],
    ["/api/documents/1/profile", '{"profile_id":6}'],
  ]);
});

test("iki kurumu aynı konudaki kurallarla karşılaştırır", async () => {
  window.location.hash = "#/belge/1/karsilastir";
  const mock = ruleServer();
  render(<App />);
  await screen.findAllByRole("option", { name: "İkinci Kurum" });
  fireEvent.change(screen.getByLabelText("Birinci kurum"), { target: { value: "5" } });
  fireEvent.change(screen.getByLabelText("İkinci kurum"), { target: { value: "7" } });
  const row = await screen.findByRole("row", { name: /ifadesi/ });
  expect(row.textContent).toMatch(/uymuyor.*uyuyor/);
  expect(screen.getByRole("row", { name: /^Kenar boşlukları/ }).textContent).toMatch(
    /denetlenemedi.*Bu konuda kural yok/,
  );
  expect(mock.mock.calls.every(([, init]) => init?.method !== "PUT")).toBe(true);
});

test("kuralı kaydetmeden dener, sonra değerleriyle kaydeder", async () => {
  window.location.hash = "#/kurumlar/5/belge/1";
  const mock = ruleServer((url, init) => {
    if (url.endsWith("/rule-test")) {
      return Response.json({ ...result, status: "passed", message: "Özet: 30 kelime." });
    }
    return init.method === "PUT"
      ? Response.json({ ...profile, rules: [{ ...lengthRule, params: { max: 250 } }] })
      : undefined;
  });
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: /^Düzenle: Özet/ }));
  const max = screen.getByLabelText("En fazla") as HTMLInputElement;
  expect(max.value).toBe("400");
  fireEvent.change(max, { target: { value: "çok" } });
  click("Kaydet");
  expect((await screen.findByRole("alert")).textContent).toContain("“En fazla” için bir sayı");

  fireEvent.change(max, { target: { value: "250" } });
  click("Belgede dene");
  expect(await screen.findByText("Özet: 30 kelime.")).toBeTruthy();
  expect(mock.mock.lastCall?.[0]).toBe("/api/documents/1/rule-test");
  click("Kaydet");
  expect(await screen.findByText("Kural kaydedildi.")).toBeTruthy();
  const [url, init] = mock.mock.lastCall!;
  expect([url, JSON.parse(String(init?.body))]).toEqual([
    "/api/profiles/5/rules/9",
    {
      // Kendiliğinden konan ad yenilensin diye gönderilmez.
      name: "",
      rule_type: "word_count",
      params: { max: 250 },
      scope: "abstract",
      severity: "medium",
      source_clause: "s. 9",
      is_active: true,
    },
  ]);
});

test("bölüm sırası kuralını adımlarla kurar", async () => {
  window.location.hash = "#/kurumlar/5";
  const mock = ruleServer((_url, init) =>
    init.method === "POST" ? Response.json({ ...profile, rules: [] }) : undefined,
  );
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Kural ekle" }));
  fireEvent.change(screen.getByLabelText("Kural türü"), { target: { value: "section_order" } });
  fireEvent.change(screen.getByLabelText("Bölüm ekle"), { target: { value: "abstract" } });
  fireEvent.change(screen.getByLabelText(/Listede yoksa/), { target: { value: "Özgeçmiş" } });
  click("Ekle");
  click("Özgeçmiş: yukarı taşı");
  click("Kaydet");
  expect(await screen.findByText("Kural eklendi.")).toBeTruthy();
  expect(JSON.parse(String(mock.mock.lastCall?.[1]?.body))).toMatchObject({
    params: { sections: ["Özgeçmiş", "abstract"] },
    scope: null,
  });
});

test("silinen kural geri alınabilir", async () => {
  window.location.hash = "#/kurumlar/5";
  const mock = ruleServer((_url, init) =>
    init.method === "DELETE" || init.method === "POST"
      ? Response.json({ ...profile, rules: init.method === "POST" ? [lengthRule] : [] })
      : undefined,
  );
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: /^Sil: Özet/ }));
  expect(await screen.findByText(/silindi/)).toBeTruthy();
  click("Geri al");
  expect(await screen.findByText("Değişiklik geri alındı.")).toBeTruthy();
  expect(JSON.parse(String(mock.mock.lastCall?.[1]?.body))).toMatchObject({ params: { max: 400 } });
});

test("belge adındaki kural ihlalini de işaretler", async () => {
  window.location.hash = "#/belge/1/kurum";
  const titled = { ...detail, profile_id: 5, title: "Yöntem", title_range: { start: 21, end: 27 } };
  ruleServer((url) => {
    if (url === "/api/documents/1") return Response.json(titled);
    if (!url.includes("/rule-report")) return undefined;
    return Response.json(report(5, [{ ...result, places: [{ start: 21, end: 24 }] }]));
  });
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: /^Metinde göster/ }));
  expect(document.querySelector("h1 mark")?.textContent).toBe("Yön");
});

test("işaretler açık sekmeyi izler, paragraf biçimi yalnızca seçilince işaretlenir", async () => {
  window.location.hash = "#/belge/1";
  const citation = { ...finding, id: 1, code: "citation_unmatched", start: 33, end: 37 };
  const wide = {
    ...result,
    rule_id: 11,
    rule_type: "paragraph_format",
    message: "Biçim farklı.",
    places: [{ start: 28, end: 44 }],
  };
  ruleServer((url) => {
    if (url === "/api/documents/1") {
      const audit = { ...emptyAudit, findings: [citation] };
      return Response.json({ ...detail, profile_id: 5, audit });
    }
    return url.includes("/rule-report") ? Response.json(report(5, [result, wide])) : undefined;
  });
  render(<App />);
  const marks = () => [...document.querySelectorAll("mark")].map((item) => item.textContent);
  await screen.findByRole("tab", { name: /^Bulgular/ });
  expect(marks()).toEqual(["uzun"]);
  for (const name of ["Kaynaklar", "Stil", "Belge"]) {
    await openTab(name);
    expect(marks()).toEqual([]);
  }

  await openTab("Kurum");
  await waitFor(() => expect(marks()).toEqual(["metin", "metin"]));
  // İşarete basınca listedeki kural seçilir.
  fireEvent.click(document.querySelectorAll("mark")[1]!);
  expect(document.querySelector("li.active")?.textContent).toContain("2 / 2");
  click("Metinde göster: Biçim farklı.");
  expect(marks()).toEqual(["metin", "Daha uzun metin."]);

  await openTab("Bulgular");
  expect(marks()).toEqual(["uzun"]);
});

test("yapay zekâya yalnızca pencerede onaylanınca gönderir", async () => {
  // jsdom pencere açmayı desteklemiyor.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
  window.location.hash = "#/belge/1/kurum";
  const waiting = {
    ...result,
    rule_id: 12,
    rule_type: "ai_check",
    description: "Özet: Yöntem anlatılmalı",
    status: "not_checked",
    method: "ai_interpretation",
    needs_ai: true,
    message: "Henüz sorulmadı.",
    places: [],
  };
  const answered = {
    ...waiting,
    status: "failed",
    needs_ai: false,
    message: "Yöntem anlatılmamış.",
  };
  let sent = false;
  const mock = ruleServer((url, init) => {
    if (url === "/api/documents/1") return Response.json({ ...detail, profile_id: 5 });
    if (url.includes("/rule-report")) return Response.json(report(5, [sent ? answered : waiting]));
    if (!url.endsWith("/ai-rules/12")) return undefined;
    if (init.method === "POST") {
      sent = true;
      return Response.json({ ...detail, profile_id: 5, sections: [...detail.sections] });
    }
    return Response.json({
      provider: "Google Gemini",
      model: "deneme",
      configured: true,
      section: "abstract",
      instruction: "Yöntem anlatılmalı",
      text: "Gidecek özet.",
      word_count: 2,
      fingerprint: "iz",
    });
  });
  const posts = () => mock.mock.calls.filter(([, init]) => init?.method === "POST");
  render(<App />);
  const ask = () => screen.findByRole("button", { name: /^Yapay zekâya sor/ });

  fireEvent.click(await ask());
  expect(await screen.findByText("Gidecek özet.")).toBeTruthy();
  expect(screen.getByText(/ürünlerini geliştirmek için/)).toBeTruthy();
  click("Vazgeç");
  expect(document.querySelector("dialog")).toBeNull();
  expect(posts()).toHaveLength(0);

  fireEvent.click(await ask());
  const send = await screen.findByRole("button", { name: "Gönder" });
  fireEvent.click(send);
  expect(send.hasAttribute("disabled")).toBe(true);
  expect(posts()).toHaveLength(0);
  fireEvent.click(screen.getByRole("checkbox", { name: /kabul ediyorum/ }));
  fireEvent.click(send);
  expect(await screen.findByText("Yöntem anlatılmamış.")).toBeTruthy();
  expect(screen.getByText(/Yapay zekâ yorumu ·/)).toBeTruthy();
  expect(posts().map(([url, init]) => [url, init!.body])).toEqual([
    ["/api/documents/1/ai-rules/12", '{"fingerprint":"iz"}'],
  ]);
});

test("hazır soruyu onaydan sonra sorar ve bulunan yeri işaretler", async () => {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
  window.location.hash = "#/belge/1";
  const task = (key: string, items: object[] | null = null) => ({
    key,
    question: `${key}?`,
    options: key === "abstract" ? [] : [{ section: 21, label: "Yöntem", word_count: 3, items }],
  });
  const note = { title: "Belirsiz", status: "problem", note: "Ölçü verin." };
  const mock = ruleServer((url, init) => {
    if (url === "/api/documents/1") return Response.json(detail);
    if (url.endsWith("/ai-tasks")) {
      return Response.json([task("abstract"), task("consistency"), task("language")]);
    }
    if (!url.includes("/ai-tasks/language?section=21")) return undefined;
    if (init.method === "POST") {
      return Response.json(task("language", [{ ...note, place: { start: 33, end: 37 } }]));
    }
    return Response.json({
      provider: "Google Gemini",
      model: "deneme",
      configured: true,
      section: "Yöntem",
      instruction: "language?",
      text: "Gidecek metin.",
      word_count: 2,
      fingerprint: "iz",
    });
  });
  render(<App />);
  await openTab("Yapay zekâ");
  expect(await screen.findByText("Belgede özet bulunamadı.")).toBeTruthy();
  expect(document.querySelector("mark")).toBeNull();

  click("İncele: Akademik dili incele");
  expect(await screen.findByText("Gidecek metin.")).toBeTruthy();
  expect(mock.mock.calls.some(([, init]) => init?.method === "POST")).toBe(false);
  fireEvent.click(screen.getByRole("checkbox", { name: /kabul ediyorum/ }));
  click("Gönder");
  expect(await screen.findByText(/Ölçü verin/)).toBeTruthy();
  await waitFor(() => expect(document.querySelector("dialog")).toBeNull());

  const mark = () => document.querySelector("mark")!;
  expect([mark().textContent, mark().className]).toEqual(["uzun", ""]);
  click("Metinde göster: Belirsiz, Ölçü verin.");
  expect(mark().className).toBe("selected");
  await openTab("Bulgular");
  expect(document.querySelector("mark")).toBeNull();
});

test("yapay zekâ kuralı bağlantısı formu o türle açar", async () => {
  window.location.hash = "#/kurumlar/5/yapay-zeka/belge/1";
  ruleServer();
  render(<App />);
  const type = (await screen.findByLabelText("Kural türü")) as HTMLSelectElement;
  expect(type.value).toBe("ai_check");
});

test("kurumun yapay zekâ kuralları Yapay zekâ sekmesinde de görünür", async () => {
  window.location.hash = "#/belge/1";
  const ai = { ...result, rule_type: "ai_check", method: "ai_interpretation" };
  const waiting = {
    ...ai,
    rule_id: 12,
    description: "Özet: Yöntem anlatılmalı",
    status: "not_checked",
    needs_ai: true,
    message: "Henüz sorulmadı.",
    places: [],
  };
  const failed = {
    ...ai,
    rule_id: 13,
    message: "Ölçü yok.",
    places: [{ start: 33, end: 37 }],
  };
  ruleServer((url) => {
    if (url === "/api/documents/1") return Response.json({ ...detail, profile_id: 5 });
    if (url.endsWith("/ai-tasks")) return Response.json([]);
    if (url.includes("/rule-report")) return Response.json(report(5, [result, waiting, failed]));
    return undefined;
  });
  render(<App />);
  await openTab("Yapay zekâ");
  expect(
    await screen.findByRole("button", { name: "Yapay zekâya sor: Özet: Yöntem anlatılmalı" }),
  ).toBeTruthy();
  // Ölçülen kurallar yalnızca Kurum sekmesindedir.
  expect(document.querySelectorAll(".rule-results li")).toHaveLength(2);

  const marks = () => [...document.querySelectorAll("mark")].map((m) => [m.textContent, m.className]);
  expect(marks()).toEqual([["uzun", ""]]);
  click("Metinde göster: Ölçü yok.");
  expect(marks()).toEqual([["uzun", "selected"]]);
});

test("sunucu eski sürümdeyse ne yapılacağını söyler", async () => {
  window.location.hash = "#/belge/1";
  ruleServer((url) =>
    url.endsWith("/ai-tasks") ? Response.json({ detail: "Not Found" }, { status: 404 }) : undefined,
  );
  render(<App />);
  await openTab("Yapay zekâ");
  expect(await screen.findByText(/kapatıp yeniden başlatın/)).toBeTruthy();
  expect(screen.queryByText("Not Found")).toBeNull();
});

test("Kaynaklar sekmesinde kaydın tamamını durumunun rengiyle gösterir", async () => {
  const cases = [
    ["unchecked", false, "source-unchecked"],
    ["verified", false, "source-active"],
    ["mismatch", false, "source-active"],
    ["not_found", false, "source-missing"],
    ["verified", true, "source-retracted"],
  ] as const;
  for (const [status, retracted, color] of cases) {
    const reference = { ...audit.references[0]!, status, verification: { retracted } };
    openAudited(undefined, { ...audited, audit: { ...audit, references: [reference] } });
    await openTab("Kaynaklar");
    const marks = [...document.querySelectorAll("mark")];
    expect(marks.map((mark) => [mark.textContent, mark.className])).toEqual([
      ["[1] Kayıt metni", `source ${color}`],
    ]);
    fireEvent.click(marks[0]!);
    expect(document.activeElement?.querySelector(".state")?.className).toBe(`state ${color}`);
    await openTab("Stil");
    expect(document.querySelector("mark")).toBeNull();
    cleanup();
  }
});

test("karanlık mod düğmesi temayı değiştirir ve saklar", async () => {
  window.location.hash = "#/belge/1";
  ruleServer();
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Karanlık mod" }));
  expect(document.documentElement.dataset.theme).toBe("dark");
  expect(localStorage.getItem("theme")).toBe("dark");
  click("Açık mod");
  expect(document.documentElement.dataset.theme).toBe("light");
  expect(localStorage.getItem("theme")).toBe("light");
});

test("site ana menüyle açılır, uygulamanın adı ana menüye götürür", async () => {
  window.location.hash = "";
  server();
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "Deneme" })).toBeTruthy();
  expect(screen.getByRole("link", { name: "Belge yükle" }).getAttribute("href")).toBe("#/belgeler");
  expect(screen.getByRole("link", { name: /Çalışma/ }).getAttribute("href")).toBe("#/belge/1");
  fireEvent.click(screen.getByRole("button", { name: "Animasyonu durdur" }));
  expect(screen.getByRole("button", { name: "Animasyonu oynat" })).toBeTruthy();
  const brand = document.querySelector(".brand")!;
  expect([brand.getAttribute("href"), brand.getAttribute("aria-current")]).toEqual(["#/", "page"]);
});

/** jsdom pencereyi kendisi açıp kapatmaz. */
function allowDialogs() {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
    this.dispatchEvent(new Event("close"));
  };
}
const consent = () => fireEvent.click(screen.getByRole("checkbox", { name: /kabul ediyorum/ }));

test("kılavuzdan çıkan taslak yalnızca seçilince kural olur", async () => {
  allowDialogs();
  window.location.hash = "#/kurumlar/5";
  const { id: _id, description, ...draftRule } = lengthRule;
  const sound = {
    id: 1,
    rule: { ...draftRule, name: "" },
    description,
    quote: "Özet 400 kelimeyi geçmemelidir.",
    page: 9,
    found: true,
    unsupported: [],
    existing: null,
    duplicate: false,
  };
  const doubtful = { ...sound, id: 2, description: "Kaynakça: en az 10 kaynak", found: false };
  const guide = { filename: "kilavuz.pdf", page_count: 40, word_count: 9000, skipped: 0 };
  const mock = ruleServer((url, init) => {
    const base = "/api/profiles/5/guide";
    if (url === base) {
      return init.method === "POST"
        ? Response.json({ ...guide, drafts: null }, { status: 201 })
        : Response.json(null);
    }
    if (url === `${base}/rules`) {
      return init.method === "POST"
        ? Response.json({ ...guide, drafts: [sound, doubtful] })
        : Response.json({
            configured: true,
            section: "Kılavuzun tamamı",
            instruction: "Hangi kurallar?",
            text: "Kılavuz metni.",
            word_count: 9000,
            fingerprint: "iz",
          });
    }
    if (url === `${base}/accept`) {
      return Response.json({
        profile: { ...profile, rules: [lengthRule] },
        guide: { ...guide, drafts: [doubtful] },
      });
    }
    return undefined;
  });
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Kılavuzdan çıkar" }));
  fireEvent.change(await screen.findByLabelText("Kılavuz seç"), {
    target: { files: [new File(["x"], "kilavuz.pdf")] },
  });
  fireEvent.click(await screen.findByRole("button", { name: "Kuralları çıkar" }));
  await screen.findByText("Kılavuz metni.");
  consent();
  click("Gönder");

  expect(await screen.findByText("2 kural taslağı")).toBeTruthy();
  expect(screen.getByText(/kılavuzda aynen bulunamadı/)).toBeTruthy();
  // Hiçbir taslak kendiliğinden seçili gelmez.
  const boxes = () => screen.getAllByRole("checkbox") as HTMLInputElement[];
  expect(boxes().map((box) => box.checked)).toEqual([false, false]);
  click("Uyarısı olmayan 1 taslağı seç");
  expect(boxes().map((box) => box.checked)).toEqual([true, false]);
  click("Seçilen 1 kuralı ekle");
  expect(await screen.findByText("Kural eklendi.")).toBeTruthy();
  const [, init] = mock.mock.calls.find(([url]) => url.endsWith("/accept"))!;
  expect(JSON.parse(String(init!.body))).toEqual({ drafts: [{ id: 1, rule: sound.rule }] });
});

test("genel denetim tek onayla hepsini sırayla sorar, kesilirse kaldığı yerden sürer", async () => {
  allowDialogs();
  window.location.hash = "#/belge/1";
  const item = (task: string | null, rule_id: number | null) => ({
    task,
    section: task && 0,
    rule_id,
    question: `${task ?? "kural"}?`,
    label: "Özet",
    text: `Gidecek ${task ?? "kural"} metni.`,
    word_count: 3,
    fingerprint: `iz-${task ?? rule_id}`,
  });
  let failures = 1;
  const mock = ruleServer((url, init) => {
    if (url === "/api/documents/1") return Response.json(detail);
    if (url.endsWith("/ai-tasks")) return Response.json([]);
    if (url.endsWith("/overview")) {
      return Response.json(overviewOf(detail, { ai: { status: "not_run" } }));
    }
    if (url.endsWith("/ai-general")) {
      return Response.json({ configured: true, items: [item("abstract", null), item(null, 12)] });
    }
    if (init.method !== "POST") return undefined;
    if (url.includes("/ai-tasks/abstract")) {
      return Response.json({ key: "abstract", question: "", options: [] });
    }
    return failures-- > 0
      ? Response.json({ detail: "Sınır doldu." }, { status: 502 })
      : Response.json(detail);
  });
  const posts = () => mock.mock.calls.filter(([, init]) => init?.method === "POST").map(([u]) => u);
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Eksik denetimleri çalıştır" }));
  expect(await screen.findByText("Gidecek kural metni.")).toBeTruthy();
  const send = screen.getByRole("button", { name: "Gönder" });
  fireEvent.click(send);
  expect(posts()).toEqual([]);
  consent();
  fireEvent.click(send);
  expect((await screen.findByRole("alert")).textContent).toBe(
    "2 sorudan 1 tanesi yanıtlandı. Sınır doldu.",
  );
  click("Gönder");
  expect(await screen.findByText("Eksik denetimler çalıştırıldı.")).toBeTruthy();
  expect(document.querySelector("dialog")).toBeNull();
  const rule = "/api/documents/1/ai-rules/12";
  expect(posts()).toEqual(["/api/documents/1/ai-tasks/abstract?section=0", rule, rule]);
});

test("belgeyi listeden ancak onaydan sonra kaldırır", async () => {
  allowDialogs();
  let failures = 1;
  const mock = server((_url, init) => {
    if (init.method !== "DELETE") return undefined;
    return failures-- > 0
      ? Response.json({ detail: "Silinemedi." }, { status: 500 })
      : new Response(null, { status: 204 });
  });
  const deleted = () => mock.mock.calls.filter(([, init]) => init?.method === "DELETE");
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Kaldır: Çalışma" }));
  click("İptal");
  await waitFor(() => expect(document.querySelector("dialog")).toBeNull());
  expect(deleted()).toHaveLength(0);

  click("Kaldır: Çalışma");
  click("Devam et");
  expect((await screen.findByRole("alert")).textContent).toBe("Silinemedi.");
  expect(screen.getByRole("link", { name: /Çalışma/ })).toBeTruthy();
  click("Devam et");
  expect(await screen.findByText("“Çalışma” kaldırıldı.")).toBeTruthy();
  expect(screen.getByText("Henüz belge yok.")).toBeTruthy();
  expect(document.querySelector("dialog")).toBeNull();
  expect(deleted().map(([url]) => url)).toEqual(["/api/documents/1", "/api/documents/1"]);
});

test("istek sürerken ilerleme ve geçen süre görünür", async () => {
  allowDialogs();
  window.location.hash = "#/belge/1";
  const item = (section: number) => ({
    task: "language",
    section,
    rule_id: null,
    question: "Dil?",
    label: `Bölüm ${section}`,
    text: "Metin.",
    word_count: 1,
    fingerprint: `iz-${section}`,
  });
  const answers: ((response: Response) => void)[] = [];
  const mock = ruleServer((url) => {
    if (url === "/api/documents/1") return Response.json(detail);
    if (url.endsWith("/ai-tasks")) return Response.json([]);
    if (url.endsWith("/overview")) {
      return Response.json(overviewOf(detail, { ai: { status: "not_run" } }));
    }
    if (url.endsWith("/ai-general")) {
      return Response.json({ configured: true, items: [item(1), item(2)] });
    }
    return undefined;
  });
  const respond = mock.getMockImplementation()!;
  mock.mockImplementation((url, init) =>
    init?.method === "POST" ? new Promise((resolve) => answers.push(resolve)) : respond(url, init),
  );
  render(<App />);
  fireEvent.click(await screen.findByRole("button", { name: "Eksik denetimleri çalıştır" }));
  await screen.findByText(/2 soru sırayla/);
  expect(screen.queryByRole("progressbar")).toBeNull();
  consent();
  click("Gönder");
  const bar = (await screen.findByRole("progressbar")) as HTMLProgressElement;
  expect([bar.value, bar.max]).toEqual([0, 2]);
  await waitFor(() => expect(screen.getByRole("timer").textContent).toBe("1 sn"), { timeout: 2500 });
  answers[0]!(Response.json({ key: "language", question: "", options: [] }));
  await waitFor(() => expect(bar.value).toBe(1));
  await waitFor(() => expect(answers).toHaveLength(2));
  answers[1]!(Response.json({ key: "language", question: "", options: [] }));
  await waitFor(() => expect(document.querySelector("dialog")).toBeNull());
});

const publication = {
  id: "W1",
  title: "Uyku ve başarı",
  authors: ["Ayşe Kaya"],
  year: 2021,
  venue: "Dergi",
  type: "article",
  language: "tr",
  citations: 3,
  url: "https://doi.org/10.1/a",
  pdf_url: null,
  open_access: false,
  reference_count: 0,
  has_abstract: true,
  retracted: false,
  found_by: ["Türkçe sözcükler"],
  title_words: ["uyku"],
};
const publications = [
  publication,
  { ...publication, id: "W2", title: "Sleep", language: "en", citations: 90, open_access: true },
  { ...publication, id: "W3", title: "Özetsiz", has_abstract: false },
];

test("önerilen sözcüklerle yayın arar ve seçilenleri karşılaştırır", async () => {
  allowDialogs();
  window.location.hash = "#/literatur";
  const preview = {
    provider: "Google Gemini",
    model: "deneme",
    configured: true,
    section: "Araştırma konunuz",
    instruction: "Sözcükler?",
    text: "Uyku ve başarı",
    word_count: 3,
    fingerprint: "iz",
  };
  const cell = (text: string, supported = true) => ({ text, quote: "", supported });
  const row = { ...publication, cells: null };
  const cells = {
    purpose: cell("Uykuyu incelemek"),
    method: cell(""),
    sample: cell("40 kişi", false),
    finding: cell("Başarı düştü"),
  };
  const sent = vi.fn();
  server((url, init) => {
    if (!url.startsWith("/api/literature")) return undefined;
    if (url.endsWith("/preview")) return Response.json(preview);
    sent(url, JSON.parse(String(init.body)));
    if (url.endsWith("/queries")) return Response.json({ turkish: "uyku", english: "sleep" });
    if (url.endsWith("/search")) return Response.json({ publications, merged: 1, failed: [] });
    return Response.json([{ ...row, cells }, { ...row, id: "W2" }]);
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("Araştırma konunuz"), {
    target: { value: "Uyku ve başarı" },
  });
  click("Yayın ara");
  expect((await screen.findByRole("alert")).textContent).toContain("En az bir dilde");

  click("Arama sözcüklerini öner");
  await screen.findByText("Sözcükler?");
  expect(sent).not.toHaveBeenCalled();
  consent();
  click("Gönder");
  await waitFor(() =>
    expect((screen.getByLabelText("Türkçe arama sözcükleri") as HTMLInputElement).value).toBe(
      "uyku",
    ),
  );
  click("Yayın ara");
  await screen.findByText("3 yayın bulundu");
  expect(sent.mock.lastCall).toEqual([
    "/api/literature/search",
    { topic: "Uyku ve başarı", turkish: "uyku", english: "sleep", since: null },
  ]);
  expect(screen.queryByRole("checkbox", { name: /Özetsiz/ })).toBeNull();
  expect(screen.queryByRole("button", { name: "Karşılaştır" })).toBeNull();
  fireEvent.click(screen.getByRole("checkbox", { name: /Uyku ve başarı/ }));
  fireEvent.click(screen.getByRole("checkbox", { name: /Sleep/ }));
  click("Karşılaştır");
  await screen.findByText("Sözcükler?");
  consent();
  click("Gönder");
  await screen.findByRole("table");
  expect(sent.mock.lastCall![1]).toEqual({ ids: ["W1", "W2"], fingerprint: "iz" });
  expect(screen.getByText("Özette belirtilmemiş")).toBeTruthy();
  expect(screen.getAllByText("Dayanağı özette bulunamadı")).toHaveLength(1);
  expect(screen.getAllByText("Yapay zekâ bu yayını yanıtlamadı")).toHaveLength(4);
});

test("yayınları süzer, sıralar ve az sonuçta süreyi uzatmayı önerir", async () => {
  window.location.hash = "#/literatur";
  const years: unknown[] = [];
  server((url, init) => {
    if (!url.endsWith("/search")) return undefined;
    years.push(JSON.parse(String(init.body)).since);
    return Response.json({ publications, merged: 0, failed: ["konu cümlesi"] });
  });
  render(<App />);
  fireEvent.change(await screen.findByLabelText("İngilizce arama sözcükleri"), {
    target: { value: "sleep" },
  });
  fireEvent.change(screen.getByLabelText("Yayın yılı"), { target: { value: "2" } });
  click("Yayın ara");
  expect((await screen.findByText(/yanıt vermedi/)).textContent).toContain("konu cümlesi");
  const titles = () => screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
  fireEvent.change(screen.getByLabelText("Sırala"), { target: { value: "citations" } });
  expect(titles()[0]).toBe("Sleep");
  fireEvent.change(screen.getByLabelText("Dil"), { target: { value: "Türkçe" } });
  expect(titles()).toEqual(["Uyku ve başarı", "Özetsiz"]);
  fireEvent.click(screen.getByLabelText("Yalnızca açık erişim"));
  expect(screen.getByText("Süzgeçlere uyan yayın yok.")).toBeTruthy();
  click("Bütün yıllarda ara");
  await waitFor(() => expect(years).toEqual([new Date().getFullYear() - 1, null]));
});

test("iddiaları onaydan sonra denetler, dayanağını gösterir ve atıfsız iddiayı literatüre taşır", async () => {
  window.location.hash = "#/belge/1";
  const pair = {
    start: 5,
    end: 20,
    reference_id: 3,
    label: "Kaya, 2020",
    status: "waiting",
    reason: "",
    quote: "",
    url: "https://doi.org/10.1/a",
  };
  const missing = {
    ...pair,
    reference_id: 4,
    label: "Ak, 2015",
    status: "not_assessable",
    reason: "Kaynağın özeti OpenAlex'te yok.",
    url: null,
  };
  const base = { cited_sentences: 1, uncited: [], unmatched: 1, chunks: 1, searched: 0 };
  const before = { ...base, pairs: [pair, missing] };
  const compared = {
    ...before,
    pairs: [{ ...pair, status: "partial", reason: "Bir kısmı var.", quote: "özetten söz" }, missing],
  };
  const done = {
    ...compared,
    searched: 1,
    uncited: [{ start: 28, end: text.length, reason: "Dayanağı yok." }],
  };
  const request = (kind: string) => ({
    kind,
    marks: [`${kind}-iz`],
    label: "Yöntem",
    pairs: kind === "compare" ? 1 : 0,
    text: `${kind} metni`,
    word_count: 2,
    fingerprint: `${kind}-onay`,
  });
  let searchFails = true;
  const mock = server((url, init) => {
    if (!url.includes("/claims")) return undefined;
    if (url.endsWith("/claims") || url.endsWith("/abstracts")) return Response.json(before);
    if (init.method !== "POST") {
      return Response.json({
        configured: true,
        items: [request("compare"), request("uncited")],
        without_abstract: 1,
        unchecked: 0,
      });
    }
    if (JSON.parse(init.body as string).kind === "compare") return Response.json(compared);
    if (!searchFails) return Response.json(done);
    searchFails = false;
    return Response.json({ detail: "Sınır doldu." }, { status: 502 });
  });
  const sent = () =>
    mock.mock.calls.filter(([url, init]) => url.endsWith("/requests") && init?.method === "POST");
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
  render(<App />);
  await openTab("İddialar");
  expect(await screen.findByText(/1 atıflı cümle bulundu/)).toBeTruthy();
  click("Kalanları denetle");
  expect(await screen.findByText(/1 eşleşmenin cümlesi/)).toBeTruthy();
  expect(screen.getByText(/1 eşleşmede kaynağın özeti bulunamadı/)).toBeTruthy();
  expect(screen.getByText("compare metni")).toBeTruthy();
  const button = screen.getByRole<HTMLButtonElement>("button", { name: "Gönder" });
  expect(button.disabled).toBe(true);
  expect(sent()).toHaveLength(0);
  fireEvent.click(screen.getByRole("checkbox"));
  fireEvent.click(button);
  expect(await screen.findByText(/2 istekten 1 tanesi yanıtlandı. Sınır doldu/)).toBeTruthy();
  // Yanıtı alınan istek yeniden gönderilmez.
  click("Gönder");
  await waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(sent().map(([, init]) => JSON.parse(init!.body as string).fingerprint)).toEqual([
    "compare-onay",
    "uncited-onay",
    "uncited-onay",
  ]);
  expect(screen.queryByRole("button", { name: "Kalanları denetle" })).toBeNull();
  expect(screen.getByText("özetten söz")).toBeTruthy();
  // Değerlendirilemeyen eşleşme metinde işaretlenmez.
  expect(document.querySelectorAll(".paper mark")).toHaveLength(2);

  click("Atıfsız iddia 1");
  expect(screen.queryByText("özetten söz")).toBeNull();
  fireEvent.click(document.querySelector(".paper mark")!);
  expect(await screen.findByText("özetten söz")).toBeTruthy();
  expect(document.querySelector(".paper mark.selected")?.textContent).toBe("Kısa bir metin.");

  click("Literatürde ara: Daha uzun metin.");
  const topic = await screen.findByLabelText<HTMLInputElement>("Araştırma konunuz");
  expect(topic.value).toBe("Daha uzun metin.");
  expect(mock.mock.calls.some(([url]) => url.startsWith("/api/literature"))).toBe(false);
});

test("YZ analizi düzeyi uyarıyla gösterir, kalıpları metinde sırayla bulur", async () => {
  window.location.hash = "#/belge/1";
  const sign = (key: string, flagged: boolean) => ({ key, flagged, value: 0.2, limit: 0.41 });
  const mock = server((url) =>
    url.endsWith("/ai-usage")
      ? Response.json({
          supported: true,
          min_words: 300,
          sections: [
            {
              start: 21,
              heading: "Kısa bölüm",
              words: 40,
              level: null,
              signs: [],
              usual_length: [0, 0],
              phrases: [],
            },
            {
              start: 0,
              heading: "Uzun bölüm",
              words: 1200,
              level: "medium",
              signs: [sign("variation", true), sign("variety", false), sign("phrases", true)],
              usual_length: [18, 20],
              phrases: [
                {
                  phrase: "metin",
                  places: [
                    { start: 14, end: 19 },
                    { start: 39, end: 44 },
                  ],
                },
              ],
            },
          ],
        })
      : undefined,
  );
  render(<App />);
  await openTab("YZ analizi");
  expect(await screen.findByText(/kanıt değildir/)).toBeTruthy();
  // Düzeyi olan bölüm açık gelir.
  expect(await screen.findByText(/3 göstergeden 2 tanesi/)).toBeTruthy();
  expect(screen.getByText(/Cümlelerin yarısı 18-20 kelime. Değişkenlik 0,2; 0,41 altı/)).toBeTruthy();
  expect(document.querySelectorAll(".paper mark")).toHaveLength(2);
  const selected = () => document.querySelector(".paper mark.selected")?.getAttribute("data-start");
  click("metin 2");
  expect(selected()).toBe("14");
  click("metin 1 / 2");
  expect(selected()).toBe("39");
  fireEvent.click(screen.getByRole("button", { name: /Kısa bölüm/ }));
  expect(screen.getByText(/düzey üretilmedi/)).toBeTruthy();
  expect(document.querySelector(".paper mark")).toBeNull();
  expect(mock.mock.calls.every(([, init]) => (init?.method ?? "GET") === "GET")).toBe(true);
});

test("YZ analizi Türkçe olmayan belgede düzey üretmez", async () => {
  window.location.hash = "#/belge/1";
  server((url) =>
    url.endsWith("/ai-usage")
      ? Response.json({ supported: false, min_words: 300, sections: [] })
      : undefined,
  );
  render(<App />);
  await openTab("YZ analizi");
  expect(await screen.findByText(/yalnızca Türkçe belgelerde/)).toBeTruthy();
  expect(screen.queryByText(/benzerlik/)).toBeNull();
});

// --- Belge paneli ve rapor ---

const claimFinding: Overview["findings"][number] = {
  code: "claim_contradicts",
  check: "claims",
  severity: "medium",
  method: "ai_interpretation",
  message: "Cümle kaynağıyla çelişiyor olabilir: [1].",
  suggestion: "Kaynağı okuyun.",
  evidence: { note: "Özet tersini söylüyor.", quote: "Etki görülmedi." },
  start: 0,
  end: 15,
};
const ruleFinding: Overview["findings"][number] = {
  ...claimFinding,
  code: "rule_text_pattern",
  check: "rules",
  severity: "low",
  method: "deterministic",
  message: "“Kayıt” 2 yerde geçiyor.",
  suggestion: null,
  evidence: { rule: "“Kayıt” geçmemeli", clause: "s. 9", places: [[20, 25], [26, 31]] },
  start: 20,
  end: 25,
};
function collected(): Overview {
  const base = overviewOf(audited, {
    references: { status: "not_run", total: 1 },
    claims: { status: "partial", done: 1, total: 3 },
  });
  const [first, second] = base.findings;
  return {
    ...base,
    profile_name: "Örnek Enstitü",
    models: ["deneme-modeli"],
    findings: [first!, claimFinding, second!, ruleFinding],
    undecided: [{ check: "claims", message: "[1]: Özeti yok.", start: 0, end: 15 }],
    usage: {
      supported: true,
      min_words: 300,
      sections: [
        { start: 0, heading: "Giriş", words: 900, level: "medium", signs: [], usual_length: [1, 2], phrases: [] },
      ],
    },
  };
}
const openCollected = (handler: Handler = () => undefined) =>
  openAudited(
    (url, init) =>
      handler(url, init) ?? (url.endsWith("/overview") ? Response.json(collected()) : undefined),
  );
const marked = () =>
  [...document.querySelectorAll(".paper mark")].map((item) => [item.textContent, item.className]);

test("panel bütün denetimleri toplar, süzer ve sırayla gezdirir", async () => {
  openCollected();
  expect(await screen.findByText("Toplam 4 bulgu var. 6 denetimden 4 tanesi bitti.")).toBeTruthy();
  expect(screen.getByRole("button", { name: /^İddialar.*1 bulgu.*1 \/ 3$/ })).toBeTruthy();
  expect(screen.getByRole("button", { name: /^Künye doğrulama.*Yapılmadı$/ })).toBeTruthy();
  expect(screen.getByText("Orta benzerlik: Giriş")).toBeTruthy();
  // Cümlenin içindeki önemli bulgu, bütün cümleyi kaplayan bulgudan önce gelir.
  expect(marked().map(([text]) => text)).toEqual(["[5]", "[1] Kayıt metni"]);

  fireEvent.click(screen.getByRole("button", { name: /^Kurum kuralları/ }));
  expect(marked()).toEqual([
    ["Kayıt", "low"],
    ["metni", "low"],
  ]);
  const box = screen.getByRole("button", { name: /2 yerde geçiyor/ });
  expect(box.className).toBe("low");
  fireEvent.click(box);
  expect(screen.getByText("(s. 9)")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Sonraki bulgu" })).toBeNull();
  click("Sonraki yeri göster (1 / 2)");
  expect(marked().map(([, name]) => name)).toEqual(["low", "low selected"]);

  // Süzgeç geri dönünce korunur.
  click("Bütün bulgular");
  expect(screen.getByRole("heading", { name: "Kurum kuralları (1)" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: /^Kurum kuralları/ }));
  click("Orta 2");
  fireEvent.click(screen.getByRole("button", { name: /çelişiyor olabilir/ }));
  expect(screen.getByText("Etki görülmedi.")).toBeTruthy();
  expect(screen.getByText(/Gemini’nin yorumudur, yanlış olabilir/)).toBeTruthy();
  expect(marked()[0]).toEqual(["Bir [1] ve [5].", "medium selected"]);
  expect(screen.getByText("1 / 2")).toBeTruthy();
});

test("eksik denetimler iddiaları da kapsar, özetler ayrı düğmeyle alınır", async () => {
  allowDialogs();
  let read = false;
  const request = {
    kind: "compare",
    marks: ["a"],
    label: "Cümle ve özet",
    pairs: 1,
    text: "Gidecek cümle.",
    word_count: 2,
    fingerprint: "iz-iddia",
  };
  const mock = openCollected((url, init) => {
    if (url.endsWith("/ai-general")) return Response.json({ configured: true, items: [] });
    if (url.endsWith("/verification")) return Response.json(audit);
    if (url.endsWith("/claims/abstracts")) {
      read = true;
      return Response.json({});
    }
    if (url.endsWith("/claims/requests") && init.method !== "POST") {
      const items = read ? [request] : [];
      return Response.json({ configured: true, items, without_abstract: 0, unchecked: read ? 0 : 1 });
    }
    return undefined;
  });
  const posts = () => mock.mock.calls.filter(([, init]) => init?.method === "POST");
  fireEvent.click(await screen.findByRole("button", { name: "Eksik denetimleri çalıştır" }));
  expect(await screen.findByText(/1 iddiayı denetlemek için/)).toBeTruthy();
  expect(posts()).toHaveLength(0);
  click("Özetleri al");
  expect(await screen.findByText("Gidecek cümle.")).toBeTruthy();
  consent();
  click("Gönder");
  expect(await screen.findByText("Eksik denetimler çalıştırıldı.")).toBeTruthy();
  expect(posts().map(([url]) => url.replace("/api/documents/1", ""))).toEqual([
    "/claims/abstracts",
    "/verification",
    "/claims/requests",
  ]);
  expect(posts()[2]![1]!.body).toBe('{"kind":"compare","marks":["a"],"fingerprint":"iz-iddia"}');
});

test("rapor bütün sonuçları, eksikleri ve sınırları yazar, yazdırırken belgeyi adlandırır", async () => {
  const print = vi.fn();
  vi.stubGlobal("print", print);
  const mock = openCollected();
  window.location.hash = "#/belge/1/rapor";
  cleanup();
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "Akademik denetim raporu" })).toBeTruthy();
  const text = document.querySelector("main")!.textContent!;
  for (const part of [
    "Kurum: Örnek Enstitü",
    "Bu rapor eksiktir. Tamamlanmayan denetimler: Künye doğrulama, İddialar.",
    "“Kayıt” ve 1 yer daha",
    "Özet tersini söylüyor.",
    "İddialar: [1]: Özeti yok.",
    "kanıt değildir",
    "Kullanılan yapay zekâ modeli: deneme-modeli.",
    "Dipnotlar metne dahil edilmedi.",
  ]) {
    expect(text).toContain(part);
  }
  expect(document.querySelectorAll(".report-findings > li")).toHaveLength(4);
  const before = document.title;
  click("Yazdır veya PDF kaydet");
  expect(print).toHaveBeenCalledOnce();
  expect(document.title).toBe("Denetim raporu - Çalışma");
  window.dispatchEvent(new Event("afterprint"));
  expect(document.title).toBe(before);
  expect(mock.mock.calls.every(([, init]) => (init?.method ?? "GET") === "GET")).toBe(true);
});
