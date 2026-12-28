import { ArrowDown, ArrowUp, X } from "lucide-react";
import { useState } from "react";
import {
  messageOf,
  tryRule,
  type DocumentSummary,
  type Rule,
  type RuleInput,
  type RuleResult,
  type RuleType,
} from "../api/client";
import { draftOf, newDraft, RULE_KINDS, ruleOf, type Draft, type Field, type FieldValue } from "../rules";
import { ROLE_LABELS } from "../text";
import { SEVERITY_LABELS } from "./AuditPanel";
import { RULE_STATUS_LABELS, RuleDetails } from "./InstitutionPanel";

/** Yeni kural ekler veya var olanı değiştirir. Kaydetmeden önce belgede denenebilir. */
export function RuleForm({
  rule,
  initialType = "word_count",
  documents,
  documentId,
  onSave,
  onCancel,
}: {
  rule: Rule | null;
  initialType?: RuleType;
  documents: DocumentSummary[];
  /** Kurallara gelinen belge */
  documentId: number | null;
  /** Kaydedilemezse hata fırlatır. */
  onSave: (rule: RuleInput) => Promise<void>;
  onCancel: () => void;
}) {
  const [draft, setDraft] = useState<Draft>(() => (rule ? draftOf(rule) : newDraft(initialType)));
  const [trialId, setTrialId] = useState(documentId ?? documents[0]?.id ?? null);
  const [result, setResult] = useState<RuleResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const kind = RULE_KINDS[draft.rule_type];
  const scopes =
    draft.rule_type === "paragraph_format" && draft.values.target !== "body" ? null : kind.scopes;

  function change(update: Partial<Draft>) {
    setDraft({ ...draft, ...update });
    // Eski değerlerin sonucu yeni kurala ait sanılmasın.
    setResult(null);
    setError(null);
  }

  async function submit(action: (input: RuleInput) => Promise<void>) {
    let input: RuleInput;
    try {
      input = ruleOf(draft);
    } catch (reason) {
      setError((reason as Error).message);
      return;
    }
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      await action(input);
    } catch (reason) {
      setError(messageOf(reason));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      className="card form rule-form"
      aria-label={rule ? "Kuralı düzenle" : "Yeni kural"}
      onSubmit={(event) => {
        event.preventDefault();
        void submit(onSave);
      }}
    >
      <h2>{rule ? "Kuralı düzenle" : "Yeni kural"}</h2>
      <div className="form-row">
        <label>
          Kural türü
          <select
            value={draft.rule_type}
            onChange={(event) => {
              const next = newDraft(event.target.value as RuleType);
              const { name, severity, source_clause, is_active } = draft;
              change({ ...next, name, severity, source_clause, is_active });
            }}
          >
            {Object.entries(RULE_KINDS).map(([type, { label }]) => (
              <option key={type} value={type}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {scopes && (
          <label>
            Bölüm
            <select
              value={draft.scope ?? ""}
              onChange={(event) => change({ scope: event.target.value || null })}
            >
              {scopes.map(([role, label]) => (
                <option key={role} value={role}>
                  {label}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <p className="muted">{kind.help}</p>
      <div className="form-row">
        {kind.fields.map((field) => (
          <FieldInput
            key={`${draft.rule_type}-${field.key}`}
            field={field}
            value={draft.values[field.key]!}
            onChange={(value) => change({ values: { ...draft.values, [field.key]: value } })}
          />
        ))}
      </div>
      <div className="form-row">
        <label>
          Önem
          <select
            value={draft.severity}
            onChange={(event) => change({ severity: event.target.value as Draft["severity"] })}
          >
            {Object.entries(SEVERITY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="wide-field">
          Kılavuzdaki dayanağı
          <input
            type="text"
            value={draft.source_clause ?? ""}
            maxLength={2000}
            placeholder="Örneğin: s. 9, Özet en fazla 400 kelime"
            onChange={(event) => change({ source_clause: event.target.value })}
          />
        </label>
      </div>
      <label className="check">
        <input
          type="checkbox"
          checked={draft.is_active}
          onChange={(event) => change({ is_active: event.target.checked })}
        />
        Denetimde kullanılsın
      </label>

      {documents.length > 0 && (
        <div className="trial">
          <label>
            Kaydetmeden önce dene
            <select
              value={trialId ?? ""}
              onChange={(event) => {
                setTrialId(Number(event.target.value));
                setResult(null);
              }}
            >
              {documents.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title === item.filename ? item.title : `${item.title} (${item.filename})`}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className="button"
            disabled={busy}
            onClick={() =>
              void submit(async (input) => setResult(await tryRule(trialId!, input)))
            }
          >
            Belgede dene
          </button>
        </div>
      )}
      <div role="status">
        {result && (
          <div className="trial-result">
            <span className={`rule-status ${result.status}`}>
              {RULE_STATUS_LABELS[result.status]}
            </span>
            <p>{result.message}</p>
            {result.status === "failed" && <RuleDetails result={result} />}
          </div>
        )}
      </div>
      {error && (
        <p className="notice error" role="alert">
          {error}
        </p>
      )}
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

function FieldInput({
  field,
  value,
  onChange,
}: {
  field: Field;
  value: FieldValue;
  onChange: (value: FieldValue) => void;
}) {
  if (field.kind === "sections") {
    return (
      <SectionPicker
        label={field.label}
        ordered={field.ordered}
        value={value as string[]}
        onChange={onChange}
      />
    );
  }
  if (field.kind === "check") {
    return (
      <label className="check">
        <input
          type="checkbox"
          checked={value as boolean}
          onChange={(event) => onChange(event.target.checked)}
        />
        {field.label}
      </label>
    );
  }
  if (field.kind === "checks") {
    const chosen = value as string[];
    return (
      <fieldset className="wide-field">
        <legend>{field.label}</legend>
        {field.options.map(([key, label]) => (
          <label key={key} className="check">
            <input
              type="checkbox"
              checked={chosen.includes(key)}
              onChange={(event) =>
                onChange(
                  event.target.checked ? [...chosen, key] : chosen.filter((item) => item !== key),
                )
              }
            />
            {label}
          </label>
        ))}
      </fieldset>
    );
  }
  if (field.kind === "long") {
    return (
      <label className="wide-field">
        {field.label}
        <textarea
          rows={3}
          maxLength={500}
          value={value as string}
          placeholder={field.hint}
          onChange={(event) => onChange(event.target.value)}
        />
      </label>
    );
  }
  return (
    <label>
      {field.label}
      {field.kind === "select" ? (
        <select value={value as string} onChange={(event) => onChange(event.target.value)}>
          {field.options.map(([key, label]) => (
            <option key={key} value={key}>
              {label}
            </option>
          ))}
        </select>
      ) : (
        <input
          type="text"
          inputMode={field.kind === "number" ? "decimal" : undefined}
          value={value as string}
          placeholder={field.hint}
          onChange={(event) => onChange(event.target.value)}
        />
      )}
    </label>
  );
}

const sectionName = (section: string) => ROLE_LABELS[section] ?? section;

function SectionPicker({
  label,
  ordered,
  value,
  onChange,
}: {
  label: string;
  ordered: boolean;
  value: string[];
  onChange: (value: string[]) => void;
}) {
  const [custom, setCustom] = useState("");

  function addCustom() {
    const name = custom.trim();
    if (name && !value.includes(name)) onChange([...value, name]);
    setCustom("");
  }

  function move(index: number, step: number) {
    const next = [...value];
    [next[index], next[index + step]] = [next[index + step]!, next[index]!];
    onChange(next);
  }

  return (
    <fieldset className="wide-field">
      <legend>{label}</legend>
      {value.length > 0 ? (
        <ol className={ordered ? "section-list" : "section-list plain"}>
          {value.map((section, index) => (
            <li key={section}>
              <span>
                {ordered && `${index + 1}. `}
                {sectionName(section)}
              </span>
              {ordered && (
                <>
                  <button
                    type="button"
                    aria-label={`${sectionName(section)}: yukarı taşı`}
                    disabled={index === 0}
                    onClick={() => move(index, -1)}
                  >
                    <ArrowUp size={18} aria-hidden />
                  </button>
                  <button
                    type="button"
                    aria-label={`${sectionName(section)}: aşağı taşı`}
                    disabled={index === value.length - 1}
                    onClick={() => move(index, 1)}
                  >
                    <ArrowDown size={18} aria-hidden />
                  </button>
                </>
              )}
              <button
                type="button"
                aria-label={`${sectionName(section)}: çıkar`}
                onClick={() => onChange(value.filter((item) => item !== section))}
              >
                <X size={18} aria-hidden />
              </button>
            </li>
          ))}
        </ol>
      ) : (
        <p className="muted">Henüz bölüm eklenmedi.</p>
      )}
      <div className="form-row">
        <label>
          Bölüm ekle
          <select value="" onChange={(event) => onChange([...value, event.target.value])}>
            <option value="" disabled>
              Seçin
            </option>
            {Object.entries(ROLE_LABELS)
              .filter(([role]) => role !== "front_matter" && !value.includes(role))
              .map(([role, name]) => (
                <option key={role} value={role}>
                  {name}
                </option>
              ))}
          </select>
        </label>
        <label>
          Listede yoksa başlığını yazın
          <span className="with-button">
            <input
              type="text"
              value={custom}
              placeholder="Örneğin Özgeçmiş"
              onChange={(event) => setCustom(event.target.value)}
              onKeyDown={(event) => {
                if (event.key !== "Enter") return;
                event.preventDefault();
                addCustom();
              }}
            />
            <button type="button" className="button" onClick={addCustom}>
              Ekle
            </button>
          </span>
        </label>
      </div>
    </fieldset>
  );
}
