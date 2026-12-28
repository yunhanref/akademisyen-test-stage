import { ArrowLeft, BookOpen, Plus, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import {
  addRule,
  createProfile,
  deleteProfile,
  deleteRule,
  fetchProfile,
  messageOf,
  updateProfile,
  updateRule,
  type DocumentSummary,
  type Profile,
  type Rule,
} from "../api/client";
import { SEVERITY_LABELS } from "./AuditPanel";
import { GuidePanel } from "./GuidePanel";
import { useProfiles } from "./ProfileSelect";
import { RuleForm } from "./RuleForm";
import { Sidebar } from "./Sidebar";

const profileLink = (id: number, documentId: number | null) =>
  `#/kurumlar/${id}${documentId === null ? "" : `/belge/${documentId}`}`;

function Page({
  appName,
  documentId,
  children,
}: {
  appName: string;
  documentId: number | null;
  children: React.ReactNode;
}) {
  return (
    <div className="layout">
      <Sidebar appName={appName} current="institutions" />
      <main className="page">
        {documentId !== null && (
          <a className="back" href={`#/belge/${documentId}/kurum`}>
            <ArrowLeft size={18} aria-hidden /> Belgeye dön
          </a>
        )}
        {children}
      </main>
    </div>
  );
}

/** Kurumların listesi. `documentId`, buraya gelinen belgedir. */
export function InstitutionList({
  appName,
  documentId,
}: {
  appName: string;
  documentId: number | null;
}) {
  const { profiles, available, error: loadError } = useProfiles();
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function create(profile: Parameters<typeof createProfile>[0]) {
    setBusy(true);
    setError(null);
    try {
      const created = await createProfile(profile);
      window.location.hash = profileLink(created.id, documentId);
    } catch (reason) {
      setError(messageOf(reason));
      setBusy(false);
    }
  }

  const problem = error ?? loadError;
  return (
    <Page appName={appName} documentId={documentId}>
      <h1>Kurumlar</h1>
      <p>
        Her kurumun kendi yazım kuralları vardır. Belgenizi, içinde “Kurum” sekmesinden seçtiğiniz
        kurumun kurallarına göre denetlersiniz.
      </p>
      {problem && (
        <p className="notice error" role="alert">
          {problem}
        </p>
      )}
      {profiles?.length === 0 && <p className="muted">Henüz kurum eklenmedi.</p>}
      {!!profiles?.length && (
        <ul className="document-list">
          {profiles.map((item) => (
            <li key={item.id}>
              <a href={profileLink(item.id, documentId)}>
                <strong>{item.name}</strong>
                <span className="muted">
                  {item.rule_count} kural
                  {item.active_count < item.rule_count &&
                    `, ${item.rule_count - item.active_count} tanesi kapalı`}
                </span>
              </a>
            </li>
          ))}
        </ul>
      )}

      <h2>Kurum ekle</h2>
      {available.map((item) => (
        <section key={item.key} className="card preset">
          <div>
            <h3>{item.name}</h3>
            <p>
              <Linked text={item.description} />
            </p>
          </div>
          <button
            type="button"
            className="button"
            aria-label={`Ekle: ${item.name}`}
            disabled={busy}
            onClick={() => void create({ preset: item.key })}
          >
            {item.rule_count} kuralla ekle
          </button>
        </section>
      ))}
      <form
        className="card form"
        onSubmit={(event) => {
          event.preventDefault();
          void create({ name });
        }}
      >
        <h3>Kendi kurumunuz</h3>
        <label>
          Kurumun adı
          <span className="with-button">
            <input
              type="text"
              value={name}
              maxLength={200}
              onChange={(event) => setName(event.target.value)}
            />
            <button type="submit" className="button primary" disabled={busy}>
              Ekle
            </button>
          </span>
        </label>
        <p className="muted">Kurallarını sonraki adımda yazım kılavuzundan çıkarır veya kendiniz yazarsınız.</p>
      </form>
    </Page>
  );
}

/** Metindeki web adresini tıklanabilir yapar. */
function Linked({ text }: { text: string }) {
  return text.split(/(https?:\/\/\S+)/).map((part, index) =>
    index % 2 ? (
      <a key={index} href={part} target="_blank" rel="noreferrer">
        Kılavuzu aç
      </a>
    ) : (
      part
    ),
  );
}

interface Notice {
  text: string;
  undo?: () => Promise<Profile>;
}

/** Bir kurumun kuralları */
export function InstitutionEditor({
  id,
  appName,
  documents,
  documentId,
  aiRule = false,
}: {
  id: number;
  appName: string;
  documents: DocumentSummary[];
  documentId: number | null;
  /** Yapay zekâ kuralı formu açık gelir. */
  aiRule?: boolean;
}) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  /** Açık form: yeni kural, düzenlenen kural veya kurumun bilgileri */
  const [open, setOpen] = useState<"new" | "details" | "delete" | "guide" | number | null>(
    aiRule ? "new" : null,
  );

  useEffect(() => {
    let current = true;
    fetchProfile(id).then(
      (value) => current && setProfile(value),
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, [id]);

  if (!profile) {
    return (
      <Page appName={appName} documentId={documentId}>
        {error ? (
          <div role="alert">
            <h1>Kurum açılamadı</h1>
            <p>{error}</p>
            <a href="#/kurumlar">Kurumlara dön</a>
          </div>
        ) : (
          <p role="status">Kurum açılıyor…</p>
        )}
      </Page>
    );
  }

  function show(next: typeof open) {
    setNotice(null);
    setError(null);
    setOpen(next);
  }

  /** Form kendi hatasını gösterir; burada yakalanmaz. */
  async function save(action: () => Promise<Profile>, done: Notice) {
    setProfile(await action());
    setOpen(null);
    setError(null);
    setNotice(done);
  }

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

  const removeRule = (rule: Rule) =>
    run(() =>
      save(() => deleteRule(id, rule.id), {
        text: `“${rule.name}” silindi.`,
        undo: () => addRule(id, rule),
      }),
    );

  const formFor = (rule: Rule | null) => (
    <RuleForm
      key={rule?.id ?? "new"}
      rule={rule}
      initialType={aiRule ? "ai_check" : undefined}
      documents={documents}
      documentId={documentId}
      onCancel={() => show(null)}
      onSave={(input) =>
        save(() => (rule ? updateRule(id, rule.id, input) : addRule(id, input)), {
          text: rule ? "Kural kaydedildi." : "Kural eklendi.",
        })
      }
    />
  );

  return (
    <Page appName={appName} documentId={documentId}>
      {documentId === null && (
        <a className="back" href="#/kurumlar">
          <ArrowLeft size={18} aria-hidden /> Bütün kurumlar
        </a>
      )}
      <h1>{profile.name}</h1>
      {profile.description && (
        <p className="muted">
          <Linked text={profile.description} />
        </p>
      )}
      <div className="actions">
        <button type="button" className="button primary" onClick={() => show("new")}>
          <Plus size={18} aria-hidden /> Kural ekle
        </button>
        <button type="button" className="button" onClick={() => show("guide")}>
          <BookOpen size={18} aria-hidden /> Kılavuzdan çıkar
        </button>
        <button type="button" className="button" onClick={() => show("details")}>
          Adını düzenle
        </button>
        <button
          type="button"
          className="button"
          disabled={busy}
          onClick={() =>
            void run(async () => {
              const copy = await createProfile({ copy_of: id });
              window.location.hash = profileLink(copy.id, documentId);
            })
          }
        >
          Kopyasını oluştur
        </button>
        <button type="button" className="button danger" onClick={() => show("delete")}>
          <Trash2 size={18} aria-hidden /> Sil
        </button>
      </div>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
      <div role="status">
        {notice && (
          <p className="notice done page-notice">
            <span>{notice.text}</span>
            {notice.undo && (
              <button
                type="button"
                disabled={busy}
                onClick={() =>
                  void run(() => save(notice.undo!, { text: "Değişiklik geri alındı." }))
                }
              >
                Geri al
              </button>
            )}
          </p>
        )}
      </div>
      {open === "delete" && (
        <section className="card" role="group" aria-label="Silme onayı">
          <p>
            Kurum ve {profile.rule_count} kuralı kalıcı olarak silinecek. Belgeleriniz silinmez,
            yalnızca bu kuruma göre denetlenmez.
          </p>
          <div className="actions">
            <button
              type="button"
              className="button danger"
              disabled={busy}
              onClick={() =>
                void run(async () => {
                  await deleteProfile(id);
                  window.location.hash =
                    documentId === null ? "#/kurumlar" : `#/belge/${documentId}/kurum`;
                })
              }
            >
              Kalıcı olarak sil
            </button>
            <button type="button" className="button" onClick={() => show(null)}>
              Vazgeç
            </button>
          </div>
        </section>
      )}
      {open === "details" && (
        <DetailsForm
          profile={profile}
          busy={busy}
          onCancel={() => show(null)}
          onSave={(values) =>
            void run(() => save(() => updateProfile(id, values), { text: "Kurum kaydedildi." }))
          }
        />
      )}
      {open === "new" && formFor(null)}
      {(open === "guide" || (open === null && !profile.rule_count)) && (
        <GuidePanel
          profileId={id}
          ruleCount={profile.rule_count}
          onAdded={(value, count) => {
            setProfile(value);
            // Kalan taslaklar görünsün diye bölüm açık kalır.
            setOpen("guide");
            setNotice({ text: count === 1 ? "Kural eklendi." : `${count} kural eklendi.` });
          }}
          renderForm={(rule, save, cancel) => (
            <RuleForm
              rule={rule}
              documents={documents}
              documentId={documentId}
              onSave={save}
              onCancel={cancel}
            />
          )}
        />
      )}

      <h2>{profile.rule_count ? `${profile.rule_count} kural` : "Henüz kural yok"}</h2>
      <ul className="rule-list">
        {profile.rules.map((rule) =>
          open === rule.id ? (
            <li key={rule.id}>{formFor(rule)}</li>
          ) : (
            <li key={rule.id} className="rule-row">
              <div>
                <strong>{rule.description}</strong>
                <span className="muted">
                  {[
                    rule.name !== rule.description && rule.name,
                    rule.severity === "high" && SEVERITY_LABELS.high,
                    rule.source_clause,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </span>
                {!rule.is_active && <span className="rule-status not_checked">kapalı</span>}
              </div>
              <button
                type="button"
                className="button small"
                aria-label={`Düzenle: ${rule.description}`}
                onClick={() => show(rule.id)}
              >
                Düzenle
              </button>
              <button
                type="button"
                className="button small"
                aria-label={`Sil: ${rule.description}`}
                disabled={busy}
                onClick={() => void removeRule(rule)}
              >
                Sil
              </button>
            </li>
          ),
        )}
      </ul>
    </Page>
  );
}

function DetailsForm({
  profile,
  busy,
  onSave,
  onCancel,
}: {
  profile: Profile;
  busy: boolean;
  onSave: (values: { name: string; description: string }) => void;
  onCancel: () => void;
}) {
  const [name, setName] = useState(profile.name);
  const [description, setDescription] = useState(profile.description);
  return (
    <form
      className="card form"
      aria-label="Kurum bilgileri"
      onSubmit={(event) => {
        event.preventDefault();
        onSave({ name, description });
      }}
    >
      <label>
        Kurumun adı
        <input
          type="text"
          value={name}
          maxLength={200}
          onChange={(event) => setName(event.target.value)}
        />
      </label>
      <label>
        Açıklama
        <textarea
          rows={3}
          value={description}
          maxLength={2000}
          onChange={(event) => setDescription(event.target.value)}
        />
      </label>
      <div className="actions">
        <button type="submit" className="button primary" disabled={busy}>
          Kaydet
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Vazgeç
        </button>
      </div>
    </form>
  );
}
