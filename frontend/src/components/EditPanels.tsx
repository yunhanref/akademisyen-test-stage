import { useState } from "react";
import type { Section } from "../api/client";
import { ROLE_LABELS } from "../text";

/** Türü sunucu başlıktan çıkarsın. Boş değer "Diğer" demektir. */
export const AUTO = "auto";

function RoleSelect({
  label,
  value,
  allowAuto = false,
  onChange,
}: {
  label: string;
  value: string;
  allowAuto?: boolean;
  onChange: (role: string) => void;
}) {
  return (
    <label>
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {allowAuto && <option value={AUTO}>Uygulama belirlesin</option>}
        {Object.entries(ROLE_LABELS).map(([role, name]) => (
          <option key={role} value={role}>
            {name}
          </option>
        ))}
        <option value="">Diğer (özel bir türü yok)</option>
      </select>
    </label>
  );
}

export function EditGuide({ onDone }: { onDone: () => void }) {
  return (
    <>
      <h2 tabIndex={-1}>Bölümleri düzenliyorsunuz</h2>
      <p>Belgenin adı veya bir bölüm başlığı yanlış bulunduysa yanındaki “Düzenle” düğmesine basın.</p>
      <p>
        Uygulamanın kaçırdığı bir bölüm başlığı varsa yanındaki “Seç” düğmesine basın. Kesik çizgili
        satırlar hata değildir.
      </p>
      <p className="muted">
        Burada yalnızca uygulamanın belgeyi nasıl okuduğu değişir. Belgenizdeki yazım ve numara
        hataları “Bulgular” sekmesinde gösterilir; onları kendi dosyanızda düzeltin.
      </p>
      <button type="button" className="button primary" onClick={onDone}>
        Bitti
      </button>
    </>
  );
}

export function FindGuide({
  role,
  hasLines,
  onCancel,
}: {
  role: string;
  hasLines: boolean;
  onCancel: () => void;
}) {
  return (
    <>
      <h2 tabIndex={-1}>{ROLE_LABELS[role]} başlığı hangi satırda?</h2>
      <p>
        {hasLines
          ? "Metinde kesik çizgili satırlardan doğru olanın yanındaki “Bu satır” düğmesine basın."
          : "Metinde bölüm başlığı olabilecek başka kısa satır yok."}
      </p>
      <p>
        Bölüm başka bir türle bulunduysa geri dönüp “Bölümleri düzenle” ile türünü değiştirin. Belgede
        yoksa aşağıdaki düğmeye basın.
      </p>
      <button type="button" className="button" onClick={onCancel}>
        Bu belgede yok
      </button>
    </>
  );
}

export function HeadingEditor({
  section,
  busy,
  onSave,
  onRemove,
  onCancel,
}: {
  section: Section;
  busy: boolean;
  onSave: (role: string) => void;
  onRemove: () => void;
  onCancel: () => void;
}) {
  const [role, setRole] = useState(section.role ?? "");
  return (
    <>
      <h2 tabIndex={-1}>Bölüm başlığını düzenle</h2>
      <blockquote className="chosen-line">{section.heading}</blockquote>
      <RoleSelect label="Türü yanlışsa doğrusunu seçin" value={role} onChange={setRole} />
      <p className="muted">
        Tür, hangi kuralın nereye uygulanacağını belirler. Örneğin özet uzunluğu yalnızca “Özet”
        türündeki bölümde ölçülür.
      </p>
      <div className="actions">
        <button
          type="button"
          className="button primary"
          disabled={busy}
          onClick={() => onSave(role)}
        >
          Kaydet
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Vazgeç
        </button>
      </div>
      <h3>Bu satır bölüm başlığı değilse</h3>
      <p>Satır normal metin olur ve bir önceki bölüme katılır.</p>
      <button type="button" className="button" disabled={busy} onClick={onRemove}>
        Normal metin yap
      </button>
    </>
  );
}

export function LineEditor({
  line,
  wantedRole,
  busy,
  onAdd,
  onIgnore,
  onCancel,
}: {
  line: string;
  wantedRole: string | null;
  busy: boolean;
  onAdd: (role: string) => void;
  onIgnore: () => void;
  onCancel: () => void;
}) {
  const [role, setRole] = useState(wantedRole ?? AUTO);
  return (
    <>
      <h2 tabIndex={-1}>Bu satır nedir?</h2>
      <blockquote className="chosen-line">{line}</blockquote>
      <p>Bölüm başlığıysa ekleyin. Altındaki metin, sonraki başlığa kadar bu bölüme geçer.</p>
      <RoleSelect label="Bölümün türü" value={role} allowAuto onChange={setRole} />
      <div className="actions">
        <button type="button" className="button primary" disabled={busy} onClick={() => onAdd(role)}>
          Bölüm başlığı yap
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Vazgeç
        </button>
      </div>
      <h3>Dergi adı veya sayfa üst bilgisiyse</h3>
      <p>Metinde üstü çizili kalır, kelime sayısına ve denetimlere katılmaz.</p>
      <button type="button" className="button" disabled={busy} onClick={onIgnore}>
        Bu satırı yok say
      </button>
    </>
  );
}

export function TitleEditor({
  value,
  line,
  hasLines,
  busy,
  onChange,
  onSave,
  onHeading,
  onText,
  onIgnore,
  onCancel,
}: {
  value: string;
  /** Uygulamanın ad saydığı satır; ad metinde değilse boş */
  line: string | null;
  hasLines: boolean;
  busy: boolean;
  onChange: (value: string) => void;
  onSave: (title: string) => void;
  onHeading: () => void;
  onText: () => void;
  onIgnore: () => void;
  onCancel: () => void;
}) {
  const [missing, setMissing] = useState(false);
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        const title = value.trim().replace(/\s+/g, " ");
        if (title) onSave(title);
        else setMissing(true);
      }}
    >
      <h2 tabIndex={-1}>Belgenin adı</h2>
      <p>
        {hasLines
          ? "Adı metinden seçin (“Bu satır”) veya buraya yazın. İki satıra bölünmüşse yazmanız gerekir."
          : "Belgenin adını buraya yazın."}
      </p>
      <label>
        Ad
        <textarea
          rows={3}
          value={value}
          maxLength={500}
          aria-invalid={missing}
          aria-describedby={missing ? "ad-hatasi" : undefined}
          onChange={(event) => {
            setMissing(false);
            onChange(event.target.value);
          }}
        />
      </label>
      {missing && (
        <p id="ad-hatasi" className="notice error" role="alert">
          Önce bir ad yazın.
        </p>
      )}
      <p className="muted">Dosyanız değişmez.</p>
      <div className="actions">
        <button type="submit" className="button primary" disabled={busy}>
          Kaydet
        </button>
        <button type="button" className="button" onClick={onCancel}>
          Vazgeç
        </button>
      </div>
      {line !== null && (
        <>
          <h3>Bu satır belgenin adı değilse</h3>
          <blockquote className="chosen-line">{line}</blockquote>
          <p>Doğrusunu seçin. Belgenin adını sonra belirtebilirsiniz.</p>
          <div className="actions stacked">
            <button type="button" className="button" disabled={busy} onClick={onHeading}>
              Bölüm başlığı yap
            </button>
            <button type="button" className="button" disabled={busy} onClick={onText}>
              Normal metin yap
            </button>
            <button type="button" className="button" disabled={busy} onClick={onIgnore}>
              Yok say (dergi adı, üst bilgi)
            </button>
          </div>
        </>
      )}
    </form>
  );
}
