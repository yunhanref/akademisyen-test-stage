import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { Audit, DocumentDetail, Finding } from "./api/client";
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

type Handler = (url: string, init: RequestInit) => Response | undefined;

/** Belirtilmeyen istekler için bir belgeli sunucu gibi davranır. */
function server(handler: Handler = () => undefined, documents: unknown[] = [detail]) {
  const mock = vi.fn(async (url: string, init: RequestInit = {}) => {
    const custom = handler(url, init);
    if (custom) return custom;
    if (url === "/api/status") return Response.json(status);
    if (url === "/api/documents") return Response.json(documents);
    return Response.json(detail);
  });
  vi.stubGlobal("fetch", mock);
  return mock;
}

beforeEach(() => {
  window.location.hash = "";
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
  await waitFor(() => expect(window.location.hash).toBe("#/"));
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
  expect(await screen.findByRole("heading", { name: "2 bulgu" })).toBeTruthy();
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
  expect(screen.getByRole("heading", { name: "2 bulgu" })).toBeTruthy();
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

  await openTab("Bulgular");
  fireEvent.click(screen.getByRole("button", { name: missing.message }));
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
  expect(await screen.findByRole("heading", { name: "1 bulgu" })).toBeTruthy();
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
