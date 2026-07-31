import React, { useState, useEffect } from 'react';
import { useApi } from '../hooks/useApi';
import { PersonaCard } from './PersonaCard';
import type { PersonaInfo } from '../lib/types';

interface Props {
  open: boolean;
  onClose: () => void;
  onSelect: (p: PersonaInfo) => void;
}

export const PersonaPoolDrawer: React.FC<Props> = ({ open, onClose, onSelect }) => {
  const { fetchPersonas } = useApi();
  const [personas, setPersonas] = useState<PersonaInfo[]>([]);
  const [search, setSearch] = useState('');
  const [niche, setNiche] = useState('');

  useEffect(() => {
    if (open) fetchPersonas(niche || undefined).then(setPersonas).catch(console.error);
  }, [open, niche]);

  const filtered = personas.filter(p => 
    !search || p.name.includes(search) || p.avatar_title.includes(search)
  );

  if (!open) return null;

  const niches = [...new Set(personas.map(p => p.niche).filter(Boolean))];

  return (
    <div className="fixed inset-y-0 right-0 w-80 bg-white dark:bg-zinc-900 shadow-xl z-50 overflow-y-auto">
      <div className="p-4 space-y-4">
        <div className="flex items-center justify-between">
          <h3 className="font-semibold">角色池 ({personas.length} 人)</h3>
          <button onClick={onClose} className="text-zinc-400 hover:text-zinc-600 text-lg">✕</button>
        </div>
        <input
          type="text" value={search} onChange={(e) => setSearch(e.target.value)}
          placeholder="搜索角色..." className="w-full px-3 py-2 border rounded-lg text-sm dark:bg-zinc-800 dark:border-zinc-700"
        />
        <div className="flex flex-wrap gap-1">
          <button onClick={() => setNiche('')} className={`text-xs px-2 py-1 rounded ${!niche ? 'bg-zinc-900 text-white dark:bg-white dark:text-zinc-900' : 'bg-zinc-100 dark:bg-zinc-800'}`}>全部</button>
          {niches.slice(0, 10).map(n => (
            <button key={n} onClick={() => setNiche(n)} className={`text-xs px-2 py-1 rounded ${niche === n ? 'bg-zinc-900 text-white dark:bg-white dark:text-zinc-900' : 'bg-zinc-100 dark:bg-zinc-800'}`}>{n}</button>
          ))}
        </div>
        <div className="grid grid-cols-2 gap-2">
          {filtered.map(p => <PersonaCard key={p.id} persona={p} onClick={() => onSelect(p)} />)}
        </div>
      </div>
    </div>
  );
};
