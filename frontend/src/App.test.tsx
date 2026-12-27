import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import type { DocumentDetail } from "./api/client";
import { App } from "./App";
import { makeSlicer } from "./text";

const status = { app_name: "Deneme", ai_configured: false, openalex_key_configured: false };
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

const click = (name: string) => fireEvent.click(screen.getByRole("button", { name }));

test("bölümün türünü değiştirir ve geri alır", async () => {
  window.location.hash = "#/belge/1";
  const mock = server();
  render(<App />);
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
  await screen.findByRole("button", { name: "Bölümleri düzenle" });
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
  await screen.findByRole("button", { name: "Bölümleri düzenle" });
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
