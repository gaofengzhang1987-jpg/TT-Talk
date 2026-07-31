import { useCallback } from 'react';
import type { ModeInfo, PersonaInfo } from '../lib/types';

const BASE = '/api';

export function useApi() {
  const fetchModes = useCallback(async (): Promise<ModeInfo[]> => {
    const res = await fetch(`${BASE}/modes`);
    if (!res.ok) throw new Error('Failed to fetch modes');
    return res.json();
  }, []);

  const fetchPersonas = useCallback(async (niche?: string): Promise<PersonaInfo[]> => {
    const url = niche ? `${BASE}/personas?niche=${encodeURIComponent(niche)}` : `${BASE}/personas`;
    const res = await fetch(url);
    if (!res.ok) throw new Error('Failed to fetch personas');
    return res.json();
  }, []);

  const previewSession = useCallback(async (topic: string, modeId: string, k: number): Promise<PersonaInfo[]> => {
    const res = await fetch(`${BASE}/sessions/preview`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic, mode_id: modeId, k, material_text: '' }),
    });
    if (!res.ok) throw new Error('Failed to preview session');
    const data = await res.json();
    return data.personas;
  }, []);

  const startSession = useCallback(async (topic: string, modeId: string, rounds: number, personaIds: string[]): Promise<string> => {
    const res = await fetch(`${BASE}/sessions/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ topic, mode_id: modeId, rounds, persona_ids: personaIds, material_text: '' }),
    });
    if (!res.ok) throw new Error('Failed to start session');
    const data = await res.json();
    return data.session_id;
  }, []);

  return { fetchModes, fetchPersonas, previewSession, startSession };
}
