// The selected clinic stands in for login (there is none until M8). It's remembered in localStorage.
import { createContext, useContext, useState, type ReactNode } from "react";

import { api } from "./api/client";
import type { Clinic } from "./api/types";
import { useLoad } from "./useLoad";

const STORAGE_KEY = "pa-autofill.clinic";

interface ClinicState {
  clinics: Clinic[];
  clinic: Clinic | undefined;
  setClinicId: (id: number) => void;
  loading: boolean;
  error: Error | undefined;
}

const ClinicContext = createContext<ClinicState | undefined>(undefined);

export function ClinicProvider({ children }: { children: ReactNode }) {
  const { data: clinics = [], loading, error } = useLoad(() => api.listClinics(), []);
  const [selectedId, setSelectedId] = useState<number | undefined>(() => {
    const saved = Number(localStorage.getItem(STORAGE_KEY));
    return Number.isFinite(saved) && saved > 0 ? saved : undefined;
  });

  const clinic = clinics.find((c) => c.id === selectedId) ?? clinics[0];

  const setClinicId = (id: number) => {
    localStorage.setItem(STORAGE_KEY, String(id));
    setSelectedId(id);
  };

  return (
    <ClinicContext.Provider value={{ clinics, clinic, setClinicId, loading, error }}>{children}</ClinicContext.Provider>
  );
}

export function useClinic(): ClinicState {
  const state = useContext(ClinicContext);
  if (!state) throw new Error("useClinic must be used inside ClinicProvider");
  return state;
}

export function ClinicPicker() {
  const { clinics, clinic, setClinicId, loading } = useClinic();
  if (loading && !clinics.length) return <span className="muted">Loading clinics…</span>;
  if (!clinics.length) return null;
  return (
    <label className="clinic-picker">
      <span>Clinic</span>
      <select value={clinic?.id} onChange={(e) => setClinicId(Number(e.target.value))}>
        {clinics.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </select>
    </label>
  );
}
