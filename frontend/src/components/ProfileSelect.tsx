import { useEffect, useState } from "react";
import {
  createProfile,
  fetchPresets,
  fetchProfiles,
  messageOf,
  type Preset,
  type ProfileSummary,
} from "../api/client";

/** Eklenmiş kurumlar ve henüz eklenmemiş hazır kurumlar */
export function useProfiles() {
  const [profiles, setProfiles] = useState<ProfileSummary[] | null>(null);
  const [presets, setPresets] = useState<Preset[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    Promise.all([fetchProfiles(), fetchPresets()]).then(
      ([saved, ready]) => {
        if (!current) return;
        setProfiles(saved);
        setPresets(ready);
      },
      (reason: unknown) => current && setError(messageOf(reason)),
    );
    return () => {
      current = false;
    };
  }, []);

  const available = presets.filter((item) => !profiles?.some(({ name }) => name === item.name));

  async function addPreset(key: string) {
    const created = await createProfile({ preset: key });
    setProfiles((old) => [...(old ?? []), created]);
    return created.id;
  }

  return { profiles, available, error, addPreset };
}

/** Hazır kurum seçilirse önce kurumlara eklenir. */
export function ProfileSelect({
  label,
  value,
  empty,
  disabled = false,
  source,
  onChange,
  onError,
}: {
  label: string;
  value: number | null;
  empty: string;
  disabled?: boolean;
  source: ReturnType<typeof useProfiles>;
  onChange: (id: number | null) => void;
  onError: (message: string) => void;
}) {
  const [adding, setAdding] = useState(false);

  async function choose(chosen: string) {
    if (!chosen.startsWith("hazir:")) return onChange(chosen ? Number(chosen) : null);
    setAdding(true);
    try {
      onChange(await source.addPreset(chosen.slice("hazir:".length)));
    } catch (reason) {
      onError(messageOf(reason));
    } finally {
      setAdding(false);
    }
  }

  return (
    <label>
      {label}
      <select
        value={value ?? ""}
        disabled={disabled || adding || !source.profiles}
        onChange={(event) => void choose(event.target.value)}
      >
        <option value="">{empty}</option>
        {!!source.profiles?.length && (
          <optgroup label="Kurumlarınız">
            {source.profiles.map((item) => (
              <option key={item.id} value={item.id}>
                {item.name}
              </option>
            ))}
          </optgroup>
        )}
        {source.available.length > 0 && (
          <optgroup label="Hazır kurumlar">
            {source.available.map((item) => (
              <option key={item.key} value={`hazir:${item.key}`}>
                {item.name}
              </option>
            ))}
          </optgroup>
        )}
      </select>
    </label>
  );
}
