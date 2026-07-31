import React, { useState } from 'react';
import type { TurnEvent } from '../lib/types';

interface Props {
  turn: TurnEvent;
}

export const DiscussionBubble: React.FC<Props> = ({ turn }) => {
  const [showThought, setShowThought] = useState(false);

  return (
    <div className="space-y-1 animate-fadeIn">
      <div className="flex items-center gap-2 text-sm text-zinc-500">
        <span>🎭 {turn.speaker}</span>
        {turn.avatar_title && <span className="text-xs text-zinc-400">· {turn.avatar_title}</span>}
        {turn.round_current && <span className="ml-auto text-xs">第 {turn.round_current}/{turn.round_total} 轮</span>}
      </div>

      {turn.thought && (
        <div className="text-xs">
          <button onClick={() => setShowThought(!showThought)} className="text-zinc-400 hover:text-zinc-600">
            🧠 {showThought ? '收起内心活动' : '查看内心活动'}
          </button>
          {showThought && (
            <div className="mt-1 p-2 bg-zinc-50 rounded text-zinc-500 dark:bg-zinc-800">
              {turn.thought}
            </div>
          )}
        </div>
      )}

      <div className="p-3 bg-zinc-50 rounded-lg dark:bg-zinc-800">
        <p className="leading-relaxed">{turn.text || '正在生成...'}</p>
      </div>

      {turn.emotion && (
        <div className="flex gap-2 text-xs text-zinc-400">
          <span>活跃: {(turn.emotion.arousal * 100).toFixed(0)}%</span>
          <span>正/负: {turn.emotion.valence > 0.5 ? '😊' : turn.emotion.valence < 0.3 ? '😟' : '😐'}</span>
        </div>
      )}
    </div>
  );
};
