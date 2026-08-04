import React from 'react';
import type { PersonaInfo } from '../lib/types';

interface Props {
  persona: PersonaInfo;
  selected?: boolean;
  onClick?: () => void;
  onRemove?: () => void;
  showScore?: boolean;
}

export const PersonaCard: React.FC<Props> = ({ persona, selected, onClick, onRemove, showScore }) => (
  <div
    onClick={onClick}
    className={`relative p-3 rounded-lg border-2 transition-colors cursor-pointer ${
      selected
        ? 'border-zinc-900 dark:border-white'
        : 'border-transparent hover:border-zinc-300 dark:hover:border-zinc-600'
    } bg-zinc-50 dark:bg-zinc-800`}
  >
  <div className="text-lg mb-0.5">🎭 {persona.name}</div>
  <div className="text-xs text-zinc-500">
    {persona.avatar_title}
    {persona.age && persona.age !== '?' && <span className="ml-1">· {persona.age}岁</span>}
  </div>
    {persona.niche && <div className="text-xs text-zinc-400 mt-0.5">{persona.niche}</div>}
    {showScore && persona.score !== undefined && (
      <div className="absolute top-2 right-2 text-xs font-mono text-zinc-400">{(persona.score * 100).toFixed(0)}%</div>
    )}
    {onRemove && (
      <button
        onClick={(e) => { e.stopPropagation(); onRemove(); }}
        className="absolute top-1 right-1 w-5 h-5 flex items-center justify-center rounded-full text-xs text-zinc-400 hover:bg-zinc-200 dark:hover:bg-zinc-700"
      >
        ✕
      </button>
    )}
  </div>
);
