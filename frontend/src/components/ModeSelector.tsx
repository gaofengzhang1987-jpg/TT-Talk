import React from 'react';
import type { ModeInfo } from '../lib/types';

interface Props {
  modes: ModeInfo[];
  selected: string;
  onSelect: (id: string, cfg: ModeInfo) => void;
}

export const ModeSelector: React.FC<Props> = ({ modes, selected, onSelect }) => (
  <div className="flex flex-wrap gap-2">
    {modes.map((m) => (
      <button
        key={m.mode_id}
        onClick={() => onSelect(m.mode_id, m)}
        className={`px-4 py-2 rounded-lg text-sm font-medium transition-colors ${
          selected === m.mode_id
            ? 'bg-zinc-900 text-white dark:bg-white dark:text-zinc-900'
            : 'bg-zinc-100 text-zinc-700 hover:bg-zinc-200 dark:bg-zinc-800 dark:text-zinc-300'
        }`}
        title={m.description}
      >
        {m.mode_name}
      </button>
    ))}
  </div>
);
