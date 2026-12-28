import { CircleAlert, FileText, Upload } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import {
  acceptDrafts,
  deleteGuide,
  extractRules,
  fetchGuide,
  messageOf,
  previewGuide,
  rejectDraft,
  uploadGuide,
  type Guide,
  type GuideDraft,
  type Profile,
  type Rule,
  type RuleInput,
} from "../api/client";
import { AiDialog } from "./AiDialog";

/** Kılavuzla tam uyuşan ve kurumda karşılığı olmayan taslak */
const isSound = (draft: GuideDraft) =>
  draft.found && !draft.unsupported.length && !draft.existing;

/** Yazım kılavuzundan kural taslağı çıkarır. Taslak, yetkili ekleyene kadar kural olmaz. */
export function GuidePanel({
  profileId,
  ruleCount,
  onAdded,
  renderForm,
}: {
  profileId: number;
  /** Kurallar değişince "kurumda zaten var" bilgisi yenilenir. */
  ruleCount: number;
  onAdded: (profile: Profile, count: number) => void;
  renderForm: (
    rule: Rule,
    save: (input: RuleInput) => Promise<void>,
    cancel: () => void,
  ) => ReactNode;
}) {
  const [guide, setGuide] = useState<Guide | null | undefined>(undefined);
  const [chosen, setChosen] = useState<Set<number>>(new Set());
  const [editing, setEditing] = useState<number | null>(null);
  const [asking, setAsking] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    fetchGuide(profileId).then(
      (value) => current && setGuide(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [profileId, ruleCount]);

  async function run(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setBusy(false);
    }
  }

  function upload(file: File | undefined) {
    if (!file) return;
    void run(async () => {
      setGuide(await uploadGuide(profileId, file));
      setChosen(new Set());
      setEditing(null);
    });
  }

  async function accept(drafts: { id: number; rule: RuleInput }[]) {
    const result = await acceptDrafts(profileId, drafts);
    setGuide(result.guide);
    setChosen((old) => new Set([...old].filter((id) => !drafts.some((item) => item.id === id))));
    setEditing(null);
    onAdded(result.profile, drafts.length);
  }

  const fileButton = (label: string, primary: boolean) => (
    <label className="file-button">
      <input
        type="file"
        className="visually-hidden"
        accept=".docx,.pdf"
        disabled={busy}
        onChange={(event) => {
          upload(event.target.files?.[0]);
          event.target.value = "";
        }}
      />
      <span className={primary ? "button primary" : "button"}>
        <Upload size={18} aria-hidden /> {label}
      </span>
    </label>
  );

  const drafts = guide?.drafts;
  const sound = drafts?.filter(isSound) ?? [];
  const selected = drafts?.filter((draft) => chosen.has(draft.id)) ?? [];

  return (
    <section className="card guide" aria-labelledby="guide-title">
      <h2 id="guide-title">Yazım kılavuzundan kural çıkar</h2>
      {guide === null && (
        <>
          <p>
            Kurumunuzun yazım kılavuzunu yükleyin. Yapay zekâ kural taslakları çıkarır, siz
            inceleyip istediklerinizi eklersiniz.
          </p>
          {fileButton("Kılavuz seç", true)}
          <p className="muted small">
            Word veya PDF, en fazla 20 MB. Kılavuz bu bilgisayarda saklanır, siz onaylamadan
            gönderilmez.
          </p>
        </>
      )}
      {guide && (
        <p className="guide-file">
          <FileText size={20} aria-hidden />
          <span>
            <strong>{guide.filename}</strong>
            <span className="muted">
              {guide.page_count !== null && `${guide.page_count} sayfa, `}
              {guide.word_count.toLocaleString("tr-TR")} kelime
            </span>
          </span>
        </p>
      )}
      {busy && <p role="status">İşleniyor…</p>}
      {error && (
        <p className="notice error" role="alert">
          <CircleAlert size={20} aria-hidden />
          <span>{error}</span>
        </p>
      )}
      {drafts?.length === 0 && (
        <p>
          Bekleyen taslak yok. Eksik kuralları “Kural ekle” düğmesiyle kendiniz yazabilirsiniz.
        </p>
      )}
      {!!drafts?.length && (
        <>
          <h3>{drafts.length} kural taslağı</h3>
          <p>
            Bunlar henüz kural değil. Dayanağını okuyup doğru olanları seçin; siz eklemeden hiçbiri
            denetimde kullanılmaz.
          </p>
          <div className="actions">
            {sound.length > 0 && (
              <button
                type="button"
                className="button small"
                onClick={() => setChosen(new Set(sound.map((draft) => draft.id)))}
              >
                Uyarısı olmayan {sound.length} taslağı seç
              </button>
            )}
            {chosen.size > 0 && (
              <button
                type="button"
                className="button small"
                onClick={() => setChosen(new Set())}
              >
                Seçimi temizle
              </button>
            )}
          </div>
          <ul className="guide-drafts">
            {drafts.map((draft) =>
              editing === draft.id ? (
                <li key={draft.id}>
                  {renderForm(
                    { ...draft.rule, id: -draft.id, description: draft.description, name: draft.description },
                    (rule) => accept([{ id: draft.id, rule }]),
                    () => setEditing(null),
                  )}
                </li>
              ) : (
                <li key={draft.id} className={chosen.has(draft.id) ? "chosen" : undefined}>
                  <label>
                    <input
                      type="checkbox"
                      checked={chosen.has(draft.id)}
                      onChange={(event) => {
                        const next = new Set(chosen);
                        if (event.target.checked) next.add(draft.id);
                        else next.delete(draft.id);
                        setChosen(next);
                      }}
                    />
                    <strong>{draft.description}</strong>
                  </label>
                  <blockquote>
                    {draft.quote || "Dayanak cümle verilmedi."}
                    {draft.page !== null && <span className="muted"> PDF s. {draft.page}</span>}
                  </blockquote>
                  <Warnings draft={draft} />
                  <div className="actions">
                    <button
                      type="button"
                      className="button small"
                      aria-label={`Düzenle: ${draft.description}`}
                      onClick={() => setEditing(draft.id)}
                    >
                      Düzenle
                    </button>
                    <button
                      type="button"
                      className="button small"
                      aria-label={`Taslağı sil: ${draft.description}`}
                      disabled={busy}
                      onClick={() =>
                        void run(async () => {
                          setGuide(await rejectDraft(profileId, draft.id));
                          setChosen((old) => new Set([...old].filter((id) => id !== draft.id)));
                        })
                      }
                    >
                      Sil
                    </button>
                  </div>
                </li>
              ),
            )}
          </ul>
          <button
            type="button"
            className="button primary"
            disabled={busy || !selected.length}
            onClick={() => void run(() => accept(selected.map(({ id, rule }) => ({ id, rule }))))}
          >
            {selected.length ? `Seçilen ${selected.length} kuralı ekle` : "Eklenecek taslağı seçin"}
          </button>
        </>
      )}
      {!!guide?.skipped && drafts && (
        <p className="muted small">
          Yapay zekânın {guide.skipped} önerisi denetlenebilir bir kurala çevrilemedi ve alınmadı.
        </p>
      )}
      {guide && (
        <div className="actions guide-actions">
          {drafts === null && (
            <button
              type="button"
              className="button primary"
              disabled={busy}
              onClick={() => setAsking(true)}
            >
              Kuralları çıkar
            </button>
          )}
          {fileButton("Başka kılavuz yükle", false)}
          <button
            type="button"
            className="button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await deleteGuide(profileId);
                setGuide(null);
                setChosen(new Set());
              })
            }
          >
            Kılavuzu kaldır
          </button>
        </div>
      )}
      {asking && (
        <AiDialog
          load={() => previewGuide(profileId)}
          send={async (fingerprint) => setGuide(await extractRules(profileId, fingerprint))}
          rest="Belgeleriniz gönderilmez."
          waiting="Kılavuz okunuyor. Uzun kılavuzlarda bir dakikayı bulabilir…"
          onClose={() => setAsking(false)}
        />
      )}
    </section>
  );
}

function Warnings({ draft }: { draft: GuideDraft }) {
  const warnings = [
    !draft.found && "Bu cümle kılavuzda aynen bulunamadı. Eklemeden önce kılavuzdan kontrol edin.",
    draft.found &&
      draft.unsupported.length > 0 &&
      `Bu değer dayanak cümlede geçmiyor: ${draft.unsupported.join("; ")}.`,
    draft.duplicate
      ? "Bu kural kurumda zaten var."
      : draft.existing && `Kurumda aynı konuda başka bir kural var: ${draft.existing}`,
  ].filter(Boolean);
  return warnings.map((text) => (
    <p key={String(text)} className="guide-warning">
      <CircleAlert size={18} aria-hidden /> <span>{text}</span>
    </p>
  ));
}
