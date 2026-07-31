import React, { useState } from 'react';
import { useSession } from '../context/SessionContext';
import { useApi } from '../hooks/useApi';
import { PersonaCard } from './PersonaCard';
import { PersonaPoolDrawer } from './PersonaPoolDrawer';
import type { PersonaInfo } from '../lib/types';

export const Stage2Persona: React.FC = () => {
  const { state, dispatch } = useSession();
  const { previewSession, startSession } = useApi();
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [selectedIdx, setSelectedIdx] = useState<number | null>(null);
  const [starting, setStarting] = useState(false);

  const personas = state.selectedPersonas;

  const handleReplace = (newPersona: PersonaInfo) => {
    if (selectedIdx !== null) {
      const updated = [...personas];
      updated[selectedIdx] = newPersona;
      dispatch({ type: 'SET_PERSONAS', personas: updated });
      setSelectedIdx(null);
      setDrawerOpen(false);
    }
  };

  const handleStart = async () => {
    setStarting(true);
    try {
      const sid = await startSession(
        state.topic, state.modeId, state.rounds,
        personas.map(p => p.id)
      );
      dispatch({ type: 'START_DISCUSSION', sessionId: sid, turnsTotal: state.rounds * personas.length });
    } catch (e: any) {
      alert('启动失败: ' + e.message);
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="max-w-3xl mx-auto p-6 space-y-6">
      <h2 className="text-lg font-semibold">角色确认 — {state.topic}</h2>
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {personas.map((p, i) => (
          <PersonaCard
            key={p.id}
            persona={p}
            selected={selectedIdx === i}
            onClick={() => setSelectedIdx(selectedIdx === i ? null : i)}
            onRemove={() => {
              const updated = personas.filter((_, j) => j !== i);
              dispatch({ type: 'SET_PERSONAS', personas: updated });
            }}
            showScore
          />
        ))}
      </div>
      <div className="flex gap-3">
        <button
          onClick={() => setDrawerOpen(true)}
          disabled={selectedIdx === null}
          className="px-4 py-2 border rounded-lg text-sm font-medium disabled:opacity-50 hover:bg-zinc-50 dark:border-zinc-700"
        >
          {selectedIdx !== null ? `替换 ${personas[selectedIdx]?.name}` : '选择要替换的角色'}
        </button>
      </div>
      <button
        onClick={handleStart}
        disabled={starting || personas.length < 2}
        className="w-full py-3 bg-zinc-900 text-white rounded-lg font-medium hover:bg-zinc-800 disabled:opacity-50 transition-colors dark:bg-white dark:text-zinc-900"
      >
        {starting ? '启动中...' : '🎬 开始讨论'}
      </button>
      <PersonaPoolDrawer open={drawerOpen} onClose={() => setDrawerOpen(false)} onSelect={handleReplace} />
    </div>
  );
};
